"""证据办理包：出包快照、跨单位核验、重复纸联、旧包签回沿用与正式移交。"""
from __future__ import annotations

import copy

import pytest
from fastapi.testclient import TestClient

from app.seed import SEED_ROWS
from app.services import evidence as evidence_service
from app.services.evidence import evidence_repo
from app.store import store


@pytest.fixture(autouse=True)
def reset_evidence_state():
    evidence_repo.reset()
    store._tables["illegal_clue"] = [copy.deepcopy(row) for row in SEED_ROWS["illegal_clue"]]
    yield
    evidence_repo.reset()
    store._tables["illegal_clue"] = [copy.deepcopy(row) for row in SEED_ROWS["illegal_clue"]]


def _issue(client: TestClient, clue_id: int = 2, receiver: str = "XX森林公安分局", operator: str = "保护站刘涛"):
    resp = client.post(
        "/api/evidence/packages",
        json={"clue_id": clue_id, "receiver_unit": receiver, "operator": operator},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["ok"] is True
    return body["package"]


def _sign_all(client: TestClient, handover_no: str, slip_no: str, receiver: str, *, physical: str = "已交"):
    package = client.get(f"/api/evidence/packages/{handover_no}").json()["package"]
    entries = [
        {"material_no": m["材料编号"], "signed": True, "physical": physical}
        for m in package["materials"]
    ]
    return client.post(
        "/api/evidence/signoffs",
        json={
            "handover_no": handover_no,
            "slip_no": slip_no,
            "receiver_unit": receiver,
            "entries": entries,
            "operator": "接收窗口",
        },
    )


class TestIssuePackageSnapshot:
    def test_package_freezes_route_evidence_and_receiver(self, client: TestClient):
        package = _issue(client)
        assert package["交接号"].startswith("EB-")
        assert package["package_version"] == 1
        assert package["接收单位"] == "XX森林公安分局"
        assert package["snapshot"]["线路"]["路线名称"] == "东岭实验区拓展线"
        assert package["snapshot"]["接收方"]["单位"] == "XX森林公安分局"
        assert len(package["snapshot"]["证据材料"]) == 3
        assert package["snapshot_hash"]

    def test_package_requires_route(self, client: TestClient):
        clue = store.find("illegal_clue", 2)
        clue["linked_route_id"] = None
        resp = client.post(
            "/api/evidence/packages",
            json={"clue_id": 2, "receiver_unit": "XX森林公安分局"},
        )
        assert resp.status_code == 400
        assert "路线" in resp.json()["detail"]

    def test_package_requires_receiver(self, client: TestClient):
        resp = client.post("/api/evidence/packages", json={"clue_id": 2, "receiver_unit": "  "})
        assert resp.status_code == 400

    def test_snapshot_survives_material_revision(self, client: TestClient):
        package = _issue(client)
        handover_no = package["交接号"]
        resp = client.post(
            "/api/evidence/materials/EV-002-01/revise",
            json={"clue_id": 2, "description": "更正：伐桩为11处，其中3处近景", "operator": "巡护员王永康"},
        )
        assert resp.status_code == 200
        assert resp.json()["material"]["版本"] == 2
        # 按出包当时回查，线路、证据、接收方都不变
        detail = client.get(f"/api/evidence/packages/{handover_no}").json()["package"]
        assert detail["snapshot_hash"] == package["snapshot_hash"]
        assert detail["snapshot"]["证据材料"][0]["说明"] == "12处新鲜伐桩，选取3处近景拍摄并放置比例尺"
        assert detail["materials"][0]["说明"] == "12处新鲜伐桩，选取3处近景拍摄并放置比例尺"
        # 当前线索材料已升版
        materials = client.get("/api/evidence/materials", params={"clue_id": 2}).json()["materials"]
        assert materials[0]["版本"] == 2


class TestSignoff:
    def test_signoff_records_which_package_file(self, client: TestClient):
        package = _issue(client)
        resp = _sign_all(client, package["交接号"], "PAPER-001", "XX森林公安分局")
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["duplicate"] is False
        signoff = body["signoff"]
        assert signoff["交接号"] == package["交接号"]
        assert signoff["package_version"] == 1
        assert signoff["snapshot_hash"] == package["snapshot_hash"]
        assert signoff["签收单位"] == "XX森林公安分局"
        assert all(e["签字"] == "已签" for e in signoff["entries"])

    def test_cross_unit_cannot_sign(self, client: TestClient):
        package = _issue(client)
        resp = _sign_all(client, package["交接号"], "PAPER-001", "XX县林业局")
        assert resp.status_code == 403
        assert "接收单位不符" in resp.json()["detail"]

    def test_duplicate_slip_recorded_once(self, client: TestClient):
        package = _issue(client)
        first = _sign_all(client, package["交接号"], "PAPER-001", "XX森林公安分局")
        second = _sign_all(client, package["交接号"], "PAPER-001", "XX森林公安分局")
        assert first.status_code == 200 and second.status_code == 200
        assert second.json()["duplicate"] is True
        signoffs = client.get(
            "/api/evidence/signoffs", params={"handover_no": package["交接号"]}
        ).json()["signoffs"]
        assert len(signoffs) == 1

    def test_unsigned_material_can_be_completed_in_second_submission(self, client: TestClient):
        package = _issue(client)
        partial = client.post(
            "/api/evidence/signoffs",
            json={
                "handover_no": package["交接号"],
                "slip_no": "PAPER-002",
                "receiver_unit": "XX森林公安分局",
                "entries": [
                    {"material_no": "EV-002-01", "signed": True, "physical": "已交"},
                    {"material_no": "EV-002-02", "signed": False, "physical": "待补正"},
                    {"material_no": "EV-002-03", "signed": False, "physical": "待补正"},
                ],
            },
        )
        assert partial.status_code == 200
        # 未签材料可以继续办理，用同一纸联补登记
        complete = _sign_all(client, package["交接号"], "PAPER-002", "XX森林公安分局")
        assert complete.status_code == 200
        readiness = client.get("/api/evidence/clues/2/readiness").json()["readiness"]
        assert readiness["可办理移交"] is True
        assert readiness["需整单待补正"] is False


class TestDownloadAndLookup:
    def test_download_is_reproducible_and_recorded(self, client: TestClient):
        package = _issue(client)
        handover_no = package["交接号"]
        first = client.get(f"/api/evidence/packages/{handover_no}/download")
        second = client.get(f"/api/evidence/packages/{handover_no}/download")
        assert first.status_code == 200 and second.status_code == 200
        assert first.content == second.content
        assert handover_no.encode() in first.content
        records = client.get(
            "/api/evidence/downloads", params={"handover_no": handover_no}
        ).json()["records"]
        assert len(records) == 2
        assert records[0]["文件指纹"] == records[1]["文件指纹"]

    def test_download_lookup_by_slip_number(self, client: TestClient):
        package = _issue(client)
        client.get(f"/api/evidence/packages/{package['交接号']}/download")
        _sign_all(client, package["交接号"], "PAPER-007", "XX森林公安分局")
        body = client.get("/api/evidence/downloads", params={"slip_no": "PAPER-007"}).json()
        assert body["handover_no"] == package["交接号"]
        assert body["records"]
        # 凭纸联找回交接号后仍能下载原件
        again = client.get(f"/api/evidence/packages/{body['handover_no']}/download")
        assert again.status_code == 200

    def test_unknown_handover_download_404(self, client: TestClient):
        assert client.get("/api/evidence/packages/EB-0000/download").status_code == 404

    def test_unknown_handover_detail_404(self, client: TestClient):
        assert client.get("/api/evidence/packages/EB-0000").status_code == 404


class TestLateOldSignoffAndNewPackage:
    def _prepare(self, client: TestClient):
        old = _issue(client)
        # 出包后巡护员更正一张照片说明
        client.post(
            "/api/evidence/materials/EV-002-01/revise",
            json={"clue_id": 2, "description": "更正：伐桩11处，近景3处", "operator": "巡护员王永康"},
        )
        new = _issue(client, receiver="XX森林公安分局", operator="保护站刘涛")
        assert new["package_version"] == 2
        assert new["交接号"] != old["交接号"]
        return old, new

    def test_old_package_still_queryable_after_new_issue(self, client: TestClient):
        old, new = self._prepare(client)
        old_detail = client.get(f"/api/evidence/packages/{old['交接号']}").json()["package"]
        assert old_detail["is_latest"] is False
        assert old_detail["superseded_by"] == new["交接号"]
        assert old_detail["snapshot"]["证据材料"][0]["说明"] == "12处新鲜伐桩，选取3处近景拍摄并放置比例尺"
        new_detail = client.get(f"/api/evidence/packages/{new['交接号']}").json()["package"]
        assert new_detail["is_latest"] is True
        assert new_detail["snapshot"]["证据材料"][0]["版本"] == 2

    def test_late_old_signoff_records_old_file(self, client: TestClient):
        old, new = self._prepare(client)
        resp = _sign_all(client, old["交接号"], "OLD-PAPER-01", "XX森林公安分局")
        assert resp.status_code == 200
        signoff = resp.json()["signoff"]
        assert signoff["交接号"] == old["交接号"]
        assert signoff["package_version"] == 1
        assert "新包" in resp.json()["message"]

    def test_old_signoff_alone_cannot_transfer_due_to_revised_photo(self, client: TestClient):
        old, new = self._prepare(client)
        _sign_all(client, old["交接号"], "OLD-PAPER-01", "XX森林公安分局")
        readiness = client.get("/api/evidence/clues/2/readiness").json()["readiness"]
        assert readiness["最新交接号"] == new["交接号"]
        assert readiness["可办理移交"] is False
        assert readiness["需整单待补正"] is True
        by_no = {item["材料编号"]: item for item in readiness["材料核对"]}
        # 两份未改材料可从旧包签回沿用
        assert by_no["EV-002-02"]["来源"] == "旧包沿用"
        assert by_no["EV-002-03"]["来源"] == "旧包沿用"
        # 更正过的照片必须等新签回
        assert by_no["EV-002-01"]["来源"] == "未签"
        assert "更正" in {p["材料编号"]: p for p in readiness["待补正材料"]}["EV-002-01"]["待补正原因"]

    def test_transfer_blocked_when_only_old_slip(self, client: TestClient):
        old, new = self._prepare(client)
        _sign_all(client, old["交接号"], "OLD-PAPER-01", "XX森林公安分局")
        resp = client.post("/api/illegal_clue/2/actions", json={"action": "审核移交"})
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is False
        assert "待补正" in body["message"]
        assert store.find("illegal_clue", 2)["status"] == "待审核"

    def test_new_package_reflects_carried_old_signoff_right_after_issue(self, client: TestClient):
        old = _issue(client)
        _sign_all(client, old["交接号"], "OLD-PAPER-01", "XX森林公安分局")
        client.post(
            "/api/evidence/materials/EV-002-01/revise",
            json={"clue_id": 2, "description": "更正：伐桩11处，近景3处", "operator": "巡护员王永康"},
        )
        new = _issue(client)
        detail = client.get(f"/api/evidence/packages/{new['交接号']}").json()["package"]
        assert detail["status"] == "部分签回"
        readiness = client.get("/api/evidence/clues/2/readiness").json()["readiness"]
        by_no = {item["材料编号"]: item for item in readiness["材料核对"]}
        assert by_no["EV-002-02"]["来源"] == "旧包沿用"
        assert by_no["EV-002-03"]["来源"] == "旧包沿用"

    def test_only_revised_material_needs_new_signoff(self, client: TestClient):
        old = _issue(client)
        _sign_all(client, old["交接号"], "OLD-PAPER-01", "XX森林公安分局")
        client.post(
            "/api/evidence/materials/EV-002-01/revise",
            json={"clue_id": 2, "description": "更正：伐桩11处，近景3处", "operator": "巡护员王永康"},
        )
        new = _issue(client)
        resp = client.post(
            "/api/evidence/signoffs",
            json={
                "handover_no": new["交接号"],
                "slip_no": "NEW-PAPER-01",
                "receiver_unit": "XX森林公安分局",
                "entries": [
                    {"material_no": "EV-002-01", "signed": True, "physical": "已交"},
                ],
            },
        )
        assert resp.status_code == 200, resp.text
        readiness = client.get("/api/evidence/clues/2/readiness").json()["readiness"]
        assert readiness["可办理移交"] is True
        assert readiness["需整单待补正"] is False
        resp = client.post("/api/illegal_clue/2/actions", json={"action": "审核移交"})
        assert resp.json()["ok"] is True

    def test_new_package_signoff_enables_transfer(self, client: TestClient):
        old, new = self._prepare(client)
        _sign_all(client, old["交接号"], "OLD-PAPER-01", "XX森林公安分局")
        # 新包只补签更正后的照片也可以，另外两份沿用旧包签回
        resp = client.post(
            "/api/evidence/signoffs",
            json={
                "handover_no": new["交接号"],
                "slip_no": "NEW-PAPER-01",
                "receiver_unit": "XX森林公安分局",
                "entries": [
                    {"material_no": "EV-002-01", "signed": True, "physical": "已交"},
                    {"material_no": "EV-002-02", "signed": True, "physical": "已交"},
                    {"material_no": "EV-002-03", "signed": True, "physical": "已交"},
                ],
            },
        )
        assert resp.status_code == 200
        readiness = client.get("/api/evidence/clues/2/readiness").json()["readiness"]
        assert readiness["可办理移交"] is True
        transfer = client.post("/api/illegal_clue/2/actions", json={"action": "审核移交"})
        assert transfer.status_code == 200, transfer.text
        body = transfer.json()
        assert body["ok"] is True
        clue = store.find("illegal_clue", 2)
        assert clue["status"] == "已移交"
        assert clue["生效交接号"] == new["交接号"]
        assert clue["移交记录"][-1]["内容指纹"] == new["snapshot_hash"]

    def test_cross_unit_old_signoff_is_not_carried_over(self, client: TestClient):
        old, new = self._prepare(client)
        # 先把线索移交单位改到另一单位，再让该单位签旧包
        store.find("illegal_clue", 2)["移交单位"] = "XX县林业局"
        cross = client.post(
            "/api/evidence/signoffs",
            json={
                "handover_no": old["交接号"],
                "slip_no": "OTHER-PAPER-01",
                "receiver_unit": "XX县林业局",
                "entries": [
                    {"material_no": "EV-002-02", "signed": True, "physical": "已交"},
                    {"material_no": "EV-002-03", "signed": True, "physical": "已交"},
                ],
            },
        )
        assert cross.status_code == 403
        # 恢复线索后，另一单位签过的纸联也不能被新包沿用
        store.find("illegal_clue", 2)["移交单位"] = new["接收单位"]
        client.post(
            "/api/evidence/signoffs",
            json={
                "handover_no": old["交接号"],
                "slip_no": "OTHER-PAPER-02",
                "receiver_unit": "XX县林业局",
                "entries": [
                    {"material_no": "EV-002-02", "signed": True, "physical": "已交"},
                ],
            },
        )
        readiness = client.get("/api/evidence/clues/2/readiness").json()["readiness"]
        by_no = {item["材料编号"]: item for item in readiness["材料核对"]}
        assert by_no["EV-002-02"]["来源"] == "未签"

    def test_cross_unit_cannot_transfer(self, client: TestClient):
        old, new = self._prepare(client)
        _sign_all(client, new["交接号"], "NEW-PAPER-01", "XX森林公安分局")
        # 模拟另一个单位试图用同一份签回文件办理移交
        clue = store.find("illegal_clue", 2)
        clue["移交单位"] = "XX县林业局"
        resp = client.post("/api/illegal_clue/2/actions", json={"action": "审核移交"})
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is False
        assert "其他单位" in body["message"]
        assert store.find("illegal_clue", 2)["status"] == "待审核"


class TestReadinessBeforeIssue:
    def test_no_package_blocks_transfer(self, client: TestClient):
        readiness = client.get("/api/evidence/clues/2/readiness").json()["readiness"]
        assert readiness["最新交接号"] is None
        assert readiness["可办理移交"] is False
        resp = client.post("/api/illegal_clue/2/actions", json={"action": "审核移交"})
        assert resp.json()["ok"] is False
        assert "尚未出具" in resp.json()["message"]

    def test_clue_detail_carries_packages_and_readiness(self, client: TestClient):
        package = _issue(client)
        detail = client.get("/api/illegal_clue/2").json()
        assert detail["evidence_packages"][0]["交接号"] == package["交接号"]
        assert detail["handover_readiness"]["最新交接号"] == package["交接号"]
        assert detail["handover_summary"]
