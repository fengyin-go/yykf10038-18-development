"""违法线索证据办理包：离线出包、纸面签回登记与正式移交。

业务要点：
- 出包即冻结快照，线路、证据材料、接收方都能按出包当时回查，后续更正不影响旧包。
- 签回结果绑定到具体交接号 / 包版本 / 内容指纹，不能含糊地“签最新一次”。
- 签回登记核验接收单位，同一纸联重复提交只记一次。
- 旧包签回中未修改的材料可按“材料编号 + 版本 + 内容指纹”沿用到新包；
  修改过的材料必须等新包签回，整单未齐前只能维持待补正。
"""
from __future__ import annotations

import copy
import hashlib
import json
from datetime import datetime
from typing import Any

from app.store import store

PACKAGE_PENDING = "待签回"
PACKAGE_PARTIAL = "部分签回"
PACKAGE_SIGNED = "已签回"
PACKAGE_TRANSFERRED = "已移交"

SIGNED = "已签"
UNSIGNED = "未签"
DELIVERED = "已交"
PENDING_CORRECTION = "待补正"


class EvidenceRepository:
    """证据办理包、签回纸联和下载记录的内存仓库。

    刻意独立于通用业务仓库，避免把这些过程性单据混进业务模块清单和概览统计。
    """

    def __init__(self) -> None:
        self.packages: list[dict[str, Any]] = []
        self.signoffs: list[dict[str, Any]] = []
        self.downloads: list[dict[str, Any]] = []
        self._package_seq = 0

    def reset(self) -> None:
        self.packages.clear()
        self.signoffs.clear()
        self.downloads.clear()
        self._package_seq = 0

    def next_handover_no(self) -> str:
        self._package_seq += 1
        return f"EB-{datetime.now().year}-{self._package_seq:04d}"


evidence_repo = EvidenceRepository()


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------

def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _fingerprint(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def material_fingerprint(material: dict[str, Any]) -> str:
    """材料内容指纹：编号、名称、类型、说明、版本共同决定。"""
    return _fingerprint({
        "材料编号": material.get("材料编号"),
        "名称": material.get("名称"),
        "类型": material.get("类型"),
        "说明": material.get("说明"),
        "版本": material.get("版本", 1),
    })


def _clue_or_error(clue_id: int) -> tuple[dict[str, Any] | None, str]:
    clue = store.find("illegal_clue", clue_id)
    if clue is None:
        return None, f"线索 {clue_id} 不存在或已归档"
    return clue, ""


def _material_entry(material: dict[str, Any], *, signed: bool, physical: str) -> dict[str, Any]:
    return {
        "材料编号": material.get("材料编号"),
        "材料名称": material.get("名称"),
        "版本": material.get("版本", 1),
        "内容指纹": material_fingerprint(material),
        "签字": SIGNED if signed else UNSIGNED,
        "实物": physical,
    }


def _package_by_handover(handover_no: str) -> dict[str, Any] | None:
    for package in evidence_repo.packages:
        if package.get("交接号") == handover_no:
            return package
    return None


def _latest_package(clue_id: int) -> dict[str, Any] | None:
    packages = [p for p in evidence_repo.packages if p.get("clue_id") == clue_id]
    if not packages:
        return None
    return max(packages, key=lambda p: (int(p.get("package_version", 0)), int(p.get("id", 0))))


def _public_package(package: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(package)
    latest = _latest_package(int(package.get("clue_id", 0)))
    result["is_latest"] = bool(latest and latest.get("id") == package.get("id"))
    result["download_url"] = f"/api/evidence/packages/{package.get('交接号')}/download"
    return result


# ---------------------------------------------------------------------------
# 出包
# ---------------------------------------------------------------------------

def _route_snapshot(clue: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
    route_id = clue.get("linked_route_id")
    if not route_id:
        return None, "线索未关联巡护路线，无法出具带线路的证据办理包"
    route = store.find("patrol_route", int(route_id))
    if route is None:
        return None, f"线索关联的路线 {route_id} 已失效"
    return {
        "id": route.get("id"),
        "路线名称": route.get("路线名称"),
        "覆盖区域": route.get("覆盖区域"),
        "路线长度": route.get("路线长度"),
        "起止点位": route.get("起止点位"),
        "负责人": route.get("负责人"),
        "路线状态": route.get("路线状态"),
    }, ""


def issue_package(
    clue_id: int,
    receiver_unit: str,
    *,
    operator: str = "",
    remark: str = "",
) -> tuple[dict[str, Any] | None, str]:
    """为违法线索出具一份离线证据办理包，并冻结本次出包快照。"""
    clue, error = _clue_or_error(clue_id)
    if clue is None:
        return None, error
    if clue.get("status") in {"已移交", "已反馈"}:
        return None, f"线索「{clue.get('线索编号')}」已移交，不能重复出包"
    receiver = str(receiver_unit or "").strip()
    if not receiver:
        return None, "请填写证据办理包的接收单位"
    materials = copy.deepcopy(clue.get("evidence_materials") or [])
    if not materials:
        return None, "线索没有可移交的取证材料，无法出包"
    route, route_error = _route_snapshot(clue)
    if route is None:
        return None, route_error

    previous = _latest_package(clue_id)
    package_version = int(previous.get("package_version", 0)) + 1 if previous else 1
    handover_no = evidence_repo.next_handover_no()
    issued_at = _now()

    snapshot = {
        "线索": {
            "id": clue.get("id"),
            "线索编号": clue.get("线索编号"),
            "违法类型": clue.get("违法类型"),
            "发现地点": clue.get("发现地点"),
            "发现时间": clue.get("发现时间"),
            "取证情况": clue.get("取证情况"),
        },
        "线路": copy.deepcopy(route),
        "证据材料": copy.deepcopy(sorted(materials, key=lambda m: str(m.get("材料编号")))),
        "接收方": {"单位": receiver},
        "出包信息": {
            "交接号": handover_no,
            "包版本": package_version,
            "出包人": operator,
            "出包时间": issued_at,
            "备注": remark,
        },
    }
    snapshot_hash = _fingerprint(snapshot)

    package = {
        "id": max((int(p.get("id", 0)) for p in evidence_repo.packages), default=0) + 1,
        "交接号": handover_no,
        "package_version": package_version,
        "clue_id": clue.get("id"),
        "线索编号": clue.get("线索编号"),
        "接收单位": receiver,
        "移交单位": clue.get("移交单位"),
        "出包人": operator,
        "出包时间": issued_at,
        "备注": remark,
        "status": PACKAGE_PENDING,
        "route_id": route.get("id"),
        "route_name": route.get("路线名称"),
        "materials": copy.deepcopy(snapshot["证据材料"]),
        "material_count": len(snapshot["证据材料"]),
        "snapshot": snapshot,
        "snapshot_hash": snapshot_hash,
        "superseded_by": None,
        "supersedes": previous.get("交接号") if previous else None,
        "signoff_ids": [],
        "transferred_at": None,
    }
    if previous:
        previous["superseded_by"] = handover_no
    evidence_repo.packages.append(package)
    # 未被更正的材料可能已在旧包签回，可直接沿用，出包时就反映真实签收状态。
    _refresh_package_status(package)

    # 出包即确定本次线索的移交去向，后续签回、移交都以此接收方为准。
    clue["移交单位"] = receiver
    return _public_package(package), (
        f"已出具证据办理包「{handover_no}」第{package_version}版，"
        f"接收单位：{receiver}，共 {len(snapshot['证据材料'])} 份材料待纸面签收"
    )


# ---------------------------------------------------------------------------
# 材料更正与查询
# ---------------------------------------------------------------------------

def revise_material(
    clue_id: int,
    material_no: str,
    description: str,
    *,
    operator: str = "",
    reason: str = "",
) -> tuple[dict[str, Any] | None, str]:
    """更正取证材料说明。内容变化会递增版本，已出包快照保持不动。"""
    clue, error = _clue_or_error(clue_id)
    if clue is None:
        return None, error
    if clue.get("status") in {"已移交", "已反馈"}:
        return None, "线索已移交，不能再更正取证材料"
    materials = clue.get("evidence_materials") or []
    material = next(
        (m for m in materials if str(m.get("材料编号")) == str(material_no)),
        None,
    )
    if material is None:
        return None, f"线索「{clue.get('线索编号')}」没有材料 {material_no}"
    new_description = str(description or "").strip()
    if not new_description:
        return None, "更正后的材料说明不能为空"
    if new_description == str(material.get("说明", "")).strip():
        return copy.deepcopy(material), f"材料「{material_no}」说明未变化，版本保持第{material.get('版本', 1)}版"

    old_version = int(material.get("版本", 1))
    history = material.setdefault("修订记录", [])
    history.append({
        "版本": old_version,
        "原说明": material.get("说明", ""),
        "修改人": operator,
        "修改原因": reason,
        "修改时间": _now(),
    })
    material["说明"] = new_description
    material["版本"] = old_version + 1
    material["最近修改人"] = operator
    material["最近修改时间"] = _now()
    return copy.deepcopy(material), (
        f"材料「{material_no}」说明已更正，版本由第{old_version}版升为第{material['版本']}版；"
        "已出具的历史办理包快照不受影响，更正后的材料须随新包重新签回"
    )


def list_materials(clue_id: int) -> tuple[list[dict[str, Any]], str]:
    clue, error = _clue_or_error(clue_id)
    if clue is None:
        return [], error
    materials = copy.deepcopy(clue.get("evidence_materials") or [])
    for material in materials:
        material["内容指纹"] = material_fingerprint(material)
    return materials, f"线索「{clue.get('线索编号')}」现有 {len(materials)} 份取证材料"


def list_packages(
    *,
    clue_id: int | None = None,
    route_id: int | None = None,
    receiver: str | None = None,
    handover_no: str | None = None,
    latest_only: bool = False,
) -> tuple[list[dict[str, Any]], str]:
    packages = list(evidence_repo.packages)
    if clue_id is not None:
        packages = [p for p in packages if int(p.get("clue_id", 0)) == int(clue_id)]
    if route_id is not None:
        packages = [p for p in packages if int(p.get("route_id") or 0) == int(route_id)]
    if receiver:
        packages = [
            p for p in packages
            if receiver.strip().casefold() == str(p.get("接收单位", "")).casefold()
        ]
    if handover_no:
        packages = [p for p in packages if p.get("交接号") == handover_no]
    if latest_only:
        latest_ids = {
            _latest_package(int(p.get("clue_id", 0))).get("id")  # type: ignore[union-attr]
            for p in packages
        }
        packages = [p for p in packages if p.get("id") in latest_ids]
    packages.sort(key=lambda p: (int(p.get("clue_id", 0)), int(p.get("package_version", 0))))
    return [_public_package(p) for p in packages], f"共找到 {len(packages)} 个证据办理包"


def get_package(handover_no: str) -> tuple[dict[str, Any] | None, str]:
    package = _package_by_handover(handover_no)
    if package is None:
        return None, f"交接号「{handover_no}」对应的出包文件不存在"
    return _public_package(package), (
        f"交接号「{handover_no}」第{package.get('package_version')}版，"
        f"接收单位：{package.get('接收单位')}，出包时间：{package.get('出包时间')}"
    )


# ---------------------------------------------------------------------------
# 离线文件与下载记录
# ---------------------------------------------------------------------------

def render_package_file(handover_no: str) -> tuple[str | None, str]:
    """按出包快照生成内容稳定的离线交接文件。

    文件只依赖快照，不依赖当前线索或当前时间，因此登记中断后重试下载，
    仍然得到与首次出包完全一致的原始文件。
    """
    package = _package_by_handover(handover_no)
    if package is None:
        return None, f"交接号「{handover_no}」对应的出包文件不存在"
    snapshot = package["snapshot"]
    clue = snapshot["线索"]
    route = snapshot["线路"]
    receiver = snapshot["接收方"]["单位"]
    info = snapshot["出包信息"]
    lines: list[str] = [
        "生态巡护协同台 · 违法线索证据办理包（离线移交）",
        "=" * 48,
        f"交接号：{handover_no}",
        f"包版本：第{package.get('package_version')}版",
        f"出包时间：{info.get('出包时间')}",
        f"出包人：{info.get('出包人') or '—'}",
        "",
        "一、线索信息",
        f"线索编号：{clue.get('线索编号')}",
        f"违法类型：{clue.get('违法类型')}",
        f"发现地点：{clue.get('发现地点')}",
        f"发现时间：{clue.get('发现时间')}",
        f"取证情况：{clue.get('取证情况')}",
        "",
        "二、关联巡护线路（按出包当时冻结）",
        f"路线名称：{route.get('路线名称')}",
        f"覆盖区域：{route.get('覆盖区域')}",
        f"起止点位：{route.get('起止点位')}",
        f"路线负责人：{route.get('负责人')}",
        "",
        "三、证据材料清单（请接收单位逐份签名）",
    ]
    for index, material in enumerate(snapshot["证据材料"], start=1):
        lines.extend([
            f"{index}. [{material.get('材料编号')}] {material.get('名称')}（{material.get('类型')}，第{material.get('版本', 1)}版）",
            f"   说明：{material.get('说明')}",
            f"   材料指纹：{material_fingerprint(material)}",
            "   接收签名：________________    签名日期：____________",
            "",
        ])
    lines.extend([
        "四、交接确认",
        f"接收单位：{receiver}",
        "接收人（签名）：________________    单位盖章：________________",
        "接收日期：________________",
        "",
        f"文件内容指纹：{package.get('snapshot_hash')}",
        "本文件由出包快照生成，内容不随后续材料更正而变化。",
    ])
    return "\n".join(lines) + "\n", f"交接号「{handover_no}」离线文件已生成"


def _record_download(package: dict[str, Any], operator: str) -> None:
    content, _ = render_package_file(package["交接号"])
    evidence_repo.downloads.append({
        "id": max((int(d.get("id", 0)) for d in evidence_repo.downloads), default=0) + 1,
        "交接号": package.get("交接号"),
        "package_id": package.get("id"),
        "package_version": package.get("package_version"),
        "线索编号": package.get("线索编号"),
        "接收单位": package.get("接收单位"),
        "下载人": operator,
        "下载时间": _now(),
        "文件指纹": _fingerprint(content),
        "结果": "成功",
    })


def download_package(handover_no: str, *, operator: str = "") -> tuple[str | None, dict[str, Any] | None, str]:
    package = _package_by_handover(handover_no)
    if package is None:
        return None, None, f"交接号「{handover_no}」对应的出包文件不存在"
    content, message = render_package_file(handover_no)
    if content is None:
        return None, None, message
    _record_download(package, operator)
    return content, _public_package(package), message


def list_download_records(
    *,
    handover_no: str | None = None,
    clue_id: int | None = None,
) -> tuple[list[dict[str, Any]], str]:
    records = list(evidence_repo.downloads)
    if handover_no:
        records = [r for r in records if r.get("交接号") == handover_no]
    if clue_id is not None:
        records = [r for r in records if int(r.get("package_id") or 0) in {
            int(p.get("id", 0)) for p in evidence_repo.packages
            if int(p.get("clue_id", 0)) == int(clue_id)
        }]
    records.sort(key=lambda r: int(r.get("id", 0)), reverse=True)
    return records, f"共 {len(records)} 条离线包下载记录"


# ---------------------------------------------------------------------------
# 签回登记
# ---------------------------------------------------------------------------

def _normalise_entry(entry: dict[str, Any]) -> dict[str, Any]:
    material_no = str(
        entry.get("material_no") or entry.get("材料编号") or entry.get("编号") or ""
    ).strip()
    signed_value = entry.get("signed", entry.get("签字", True))
    if isinstance(signed_value, str):
        signed = signed_value.strip() not in {"未签", "false", "False", "否", ""}
    else:
        signed = bool(signed_value)
    physical = str(
        entry.get("physical") or entry.get("实物") or (DELIVERED if signed else PENDING_CORRECTION)
    ).strip()
    if physical in {"已交", "delivered", "done"}:
        physical = DELIVERED
    elif physical in {"待补正", "pending", "pending_correction", "未交"}:
        physical = PENDING_CORRECTION
    return {"材料编号": material_no, "signed": signed, "physical": physical}


def _package_effective_materials(package: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """统计某一份包当前有效的签收材料（只看直接签回该包的纸联）。"""
    effective: dict[str, dict[str, Any]] = {}
    signoffs = [
        s for s in evidence_repo.signoffs
        if int(s.get("package_id", 0)) == int(package.get("id", 0))
    ]
    signoffs.sort(key=lambda s: int(s.get("id", 0)))
    for signoff in signoffs:
        for entry in signoff.get("entries", []):
            effective[str(entry.get("材料编号"))] = entry
    return effective


def _refresh_package_status(package: dict[str, Any]) -> None:
    if package.get("status") == PACKAGE_TRANSFERRED:
        return
    effective = _package_effective_materials(package)
    materials = package.get("materials", [])
    satisfied: dict[str, bool] = {}
    for material in materials:
        material_no = str(material.get("材料编号"))
        direct = effective.get(material_no)
        if direct and direct.get("签字") == SIGNED and direct.get("实物") == DELIVERED:
            satisfied[material_no] = True
            continue
        _, carried = _find_carried_signoff(package, material)
        satisfied[material_no] = bool(
            carried
            and carried.get("签字") == SIGNED
            and carried.get("实物") == DELIVERED
        )
    signed_all = bool(materials) and all(satisfied.values())
    any_signed = bool(effective) or any(satisfied.values())
    if signed_all:
        package["status"] = PACKAGE_SIGNED
    elif any_signed:
        package["status"] = PACKAGE_PARTIAL
    else:
        package["status"] = PACKAGE_PENDING


def register_signoff(
    handover_no: str,
    slip_no: str,
    receiver_unit: str,
    entries: list[dict[str, Any]],
    *,
    operator: str = "",
    remark: str = "",
) -> tuple[dict[str, Any] | None, str, bool, str]:
    """登记一份纸质签字联的签回结果。

    返回 (签回记录, 消息, 是否重复提交, 错误类型)。错误类型为空表示成功；
    "not_found" / "forbidden" / "invalid" 供路由层映射 HTTP 状态。
    """
    package = _package_by_handover(handover_no)
    if package is None:
        return None, f"交接号「{handover_no}」对应的出包文件不存在", False, "not_found"
    submitted_unit = str(receiver_unit or "").strip()
    if not submitted_unit:
        return None, "签收登记必须填写接收单位", False, "invalid"
    if submitted_unit.casefold() != str(package.get("接收单位", "")).casefold():
        return None, (
            f"接收单位不符：交接号「{handover_no}」的出包接收方为"
            f"「{package.get('接收单位')}」，其他单位不得用同一文件办理签收或审核移交"
        ), False, "forbidden"
    slip = str(slip_no or "").strip()
    if not slip:
        return None, "签收登记必须填写纸联编号", False, "invalid"

    # 同一交接号 + 同一纸联只保留一条登记：完全相同的重复提交不再记录，
    # 补充签收未签材料时合并进同一条记录，未签材料仍可继续办理。
    existing = next(
        (
            s for s in evidence_repo.signoffs
            if s.get("交接号") == handover_no and s.get("纸联编号") == slip
        ),
        None,
    )

    material_map = {
        str(m.get("材料编号")): m for m in package.get("materials", [])
    }
    normalised = [_normalise_entry(entry) for entry in entries]
    seen: set[str] = set()
    for entry in normalised:
        material_no = entry["材料编号"]
        if not material_no or material_no not in material_map:
            return None, f"材料「{material_no or '（空）'}」不在交接号「{handover_no}」的出包清单内", False, "invalid"
        if material_no in seen:
            return None, f"材料「{material_no}」在同一张纸联中重复提交", False, "invalid"
        seen.add(material_no)

    if existing is not None:
        unchanged = all(
            any(
                saved.get("材料编号") == entry["材料编号"]
                and saved.get("签字") == (SIGNED if entry["signed"] else UNSIGNED)
                and saved.get("实物") == entry["physical"]
                for saved in existing.get("entries", [])
            )
            for entry in normalised
        )
        if unchanged:
            return _public_signoff(existing), (
                f"纸联「{slip}」已登记过，本次未重复记录；"
                f"该纸联签的是交接号「{handover_no}」第{package.get('package_version')}版文件"
            ), True, ""
        merged: dict[str, dict[str, Any]] = {
            str(saved.get("材料编号")): saved for saved in existing.get("entries", [])
        }
        for entry in normalised:
            merged[entry["材料编号"]] = _material_entry(
                material_map[entry["材料编号"]],
                signed=entry["signed"],
                physical=entry["physical"],
            )
        existing["entries"] = [
            merged[str(m.get("材料编号"))]
            for m in package.get("materials", [])
            if str(m.get("材料编号")) in merged
        ]
        existing.setdefault("补登记录", []).append({
            "登记人": operator,
            "登记时间": _now(),
            "补登材料": [entry["材料编号"] for entry in normalised],
        })
        existing["登记时间"] = _now()
        _refresh_package_status(package)
        return _public_signoff(existing), (
            f"纸联「{slip}」已有登记，本次补签 {len(normalised)} 份材料合并到同一纸联，"
            f"仍对应交接号「{handover_no}」第{package.get('package_version')}版文件"
        ), False, ""

    recorded_entries = []
    for entry in normalised:
        material = material_map[entry["材料编号"]]
        recorded_entries.append(
            _material_entry(material, signed=entry["signed"], physical=entry["physical"])
        )

    signoff = {
        "id": max((int(s.get("id", 0)) for s in evidence_repo.signoffs), default=0) + 1,
        "交接号": handover_no,
        "package_id": package.get("id"),
        "package_version": package.get("package_version"),
        "snapshot_hash": package.get("snapshot_hash"),
        "线索编号": package.get("线索编号"),
        "clue_id": package.get("clue_id"),
        "纸联编号": slip,
        "签收单位": submitted_unit,
        "登记人": operator,
        "登记时间": _now(),
        "备注": remark,
        "entries": recorded_entries,
        "状态": "已登记",
        "已办理移交": False,
        "移交时间": None,
        "is_latest_package": package.get("交接号") == (_latest_package(int(package.get("clue_id", 0))) or {}).get("交接号"),
    }
    evidence_repo.signoffs.append(signoff)
    package.setdefault("signoff_ids", []).append(signoff["id"])
    # 同线索的其他包也可能因“旧包签回沿用”而改变签收状态，一并刷新。
    for candidate in evidence_repo.packages:
        if int(candidate.get("clue_id", 0)) == int(package.get("clue_id", 0)):
            _refresh_package_status(candidate)

    message = (
        f"已登记纸联「{slip}」：签的是交接号「{handover_no}」第{package.get('package_version')}版文件，"
        f"本次签收 {sum(1 for e in recorded_entries if e['签字'] == SIGNED)} 份，"
        f"待补正 {sum(1 for e in recorded_entries if e['实物'] != DELIVERED)} 份"
    )
    latest = _latest_package(int(package.get("clue_id", 0)))
    if latest and latest.get("id") != package.get("id"):
        message += (
            f"；注意：新包「{latest.get('交接号')}」第{latest.get('package_version')}版已经出具，"
            "旧包签回只对原出包文件有效，修改过的材料须在新包重新签回"
        )
    return _public_signoff(signoff), message, False, ""


def _public_signoff(signoff: dict[str, Any]) -> dict[str, Any]:
    return copy.deepcopy(signoff)


def list_signoffs(
    *,
    handover_no: str | None = None,
    clue_id: int | None = None,
) -> tuple[list[dict[str, Any]], str]:
    signoffs = list(evidence_repo.signoffs)
    if handover_no:
        signoffs = [s for s in signoffs if s.get("交接号") == handover_no]
    if clue_id is not None:
        signoffs = [s for s in signoffs if int(s.get("clue_id", 0)) == int(clue_id)]
    signoffs.sort(key=lambda s: int(s.get("id", 0)))
    return [_public_signoff(s) for s in signoffs], f"共 {len(signoffs)} 份签回记录"


# ---------------------------------------------------------------------------
# 移交条件核对
# ---------------------------------------------------------------------------

def _find_carried_signoff(
    package: dict[str, Any],
    material: dict[str, Any],
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """在旧包签回中寻找与新材料完全一致（编号/版本/指纹）的签收记录。

    只认同一接收单位的历史签回：其他单位的纸联不能沿用到本包。
    """
    fingerprint = material_fingerprint(material)
    receiver = str(package.get("接收单位", "")).casefold()
    candidates: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for signoff in evidence_repo.signoffs:
        if int(signoff.get("clue_id", 0)) != int(package.get("clue_id", 0)):
            continue
        if int(signoff.get("package_version", 0)) >= int(package.get("package_version", 0)):
            continue
        if str(signoff.get("签收单位", "")).casefold() != receiver:
            continue
        for entry in signoff.get("entries", []):
            if (
                str(entry.get("材料编号")) == str(material.get("材料编号"))
                and int(entry.get("版本", 0)) == int(material.get("版本", 1))
                and entry.get("内容指纹") == fingerprint
            ):
                candidates.append((signoff, entry))
    if not candidates:
        return None, None
    candidates.sort(key=lambda item: int(item[0].get("id", 0)))
    return candidates[-1]


def _material_was_revised(package: dict[str, Any], material: dict[str, Any]) -> bool:
    """判断材料是否在本包出包后又被更正过（版本或内容指纹与历史签回不一致）。"""
    material_no = str(material.get("材料编号"))
    fingerprint = material_fingerprint(material)
    for signoff in evidence_repo.signoffs:
        if int(signoff.get("clue_id", 0)) != int(package.get("clue_id", 0)):
            continue
        for entry in signoff.get("entries", []):
            if str(entry.get("材料编号")) != material_no:
                continue
            if (
                int(entry.get("版本", 0)) != int(material.get("版本", 1))
                or entry.get("内容指纹") != fingerprint
            ):
                return True
    return False


def handover_readiness(clue_id: int) -> tuple[dict[str, Any] | None, str]:
    clue, error = _clue_or_error(clue_id)
    if clue is None:
        return None, error
    package = _latest_package(clue_id)
    if package is None:
        return {
            "clue_id": clue.get("id"),
            "线索编号": clue.get("线索编号"),
            "最新交接号": None,
            "包版本": None,
            "接收单位": None,
            "可办理移交": False,
            "需整单待补正": True,
            "材料核对": [],
            "待补正材料": [],
            "旧包签回": [],
            "说明": "尚未出具证据办理包，不能办理审核移交",
        }, "尚未出包"

    effective = _package_effective_materials(package)
    checks: list[dict[str, Any]] = []
    pending: list[dict[str, Any]] = []
    for material in package.get("materials", []):
        material_no = str(material.get("材料编号"))
        direct = effective.get(material_no)
        entry: dict[str, Any] | None = direct
        source = "本包签回"
        origin_handover = package.get("交接号")
        if not (entry and entry.get("签字") == SIGNED and entry.get("实物") == DELIVERED):
            carried_signoff, carried_entry = _find_carried_signoff(package, material)
            if carried_signoff and carried_entry:
                if carried_entry.get("签字") == SIGNED and carried_entry.get("实物") == DELIVERED:
                    entry = carried_entry
                    source = "旧包沿用"
                    origin_handover = carried_signoff.get("交接号")
        check = {
            "材料编号": material_no,
            "材料名称": material.get("名称"),
            "版本": material.get("版本", 1),
            "内容指纹": material_fingerprint(material),
            "签字状态": (entry or {}).get("签字", UNSIGNED),
            "实物状态": (entry or {}).get("实物", "未登记"),
            "来源": source if entry else "未签",
            "原交接号": origin_handover if entry else package.get("交接号"),
        }
        checks.append(check)
        if check["签字状态"] != SIGNED or check["实物状态"] != DELIVERED:
            if direct and direct.get("签字") == SIGNED:
                reason = "实物待补正"
            elif _material_was_revised(package, material):
                reason = "材料已更正，旧包签回不能沿用，须等新包重新签回"
            else:
                reason = "尚未签回"
            pending.append({**check, "待补正原因": reason})

    old_signoffs = [
        _public_signoff(s) for s in evidence_repo.signoffs
        if int(s.get("clue_id", 0)) == int(clue_id)
        and int(s.get("package_version", 0)) < int(package.get("package_version", 0))
    ]
    receiver_match = (
        str(clue.get("移交单位", "")).casefold() == str(package.get("接收单位", "")).casefold()
    )
    can_transfer = not pending and receiver_match and package.get("status") != PACKAGE_TRANSFERRED
    if package.get("status") == PACKAGE_TRANSFERRED:
        summary = "该线索已按本包签回办理正式移交"
    elif not receiver_match:
        summary = (
            f"线索移交单位「{clue.get('移交单位')}」与办理包接收方"
            f"「{package.get('接收单位')}」不一致，其他单位不得办理审核移交"
        )
    elif pending:
        summary = (
            f"整单待补正：交接号「{package.get('交接号')}」尚有 {len(pending)} 份材料未生效，"
            "未修改的材料可沿用旧包签回，更正过的材料须等新签回"
        )
    else:
        summary = "全部材料已按本包签回，可办理正式移交"
    return {
        "clue_id": clue.get("id"),
        "线索编号": clue.get("线索编号"),
        "最新交接号": package.get("交接号"),
        "包版本": package.get("package_version"),
        "接收单位": package.get("接收单位"),
        "移交单位": clue.get("移交单位"),
        "可办理移交": can_transfer,
        "需整单待补正": bool(pending),
        "材料核对": checks,
        "待补正材料": pending,
        "旧包签回": old_signoffs,
        "说明": summary,
    }, summary


# ---------------------------------------------------------------------------
# 正式移交（由违法线索服务调用）
# ---------------------------------------------------------------------------

def approve_transfer(clue_id: int) -> tuple[dict[str, Any] | None, str]:
    clue, error = _clue_or_error(clue_id)
    if clue is None:
        return None, error
    if clue.get("status") == "已反馈":
        return None, f"线索「{clue.get('线索编号')}」已反馈结案，无需重复移交"
    package = _latest_package(clue_id)
    if package is None:
        return None, "尚未出具证据办理包，不能审核移交"
    if str(clue.get("移交单位", "")).casefold() != str(package.get("接收单位", "")).casefold():
        return None, (
            f"其他单位不得用同一文件办理审核移交：包接收方为「{package.get('接收单位')}」，"
            f"线索移交单位为「{clue.get('移交单位')}」"
        )
    readiness, summary = handover_readiness(clue_id)
    if not readiness or not readiness.get("可办理移交"):
        if clue.get("status") == "已移交" and package.get("status") == PACKAGE_TRANSFERRED:
            return clue, f"线索「{clue.get('线索编号')}」已按交接号「{package.get('交接号')}」办理移交"
        return None, f"不能办理审核移交：{summary}"

    transferred_at = _now()
    clue["status"] = "已移交"
    clue["pending"] = True
    clue["移交单位"] = package.get("接收单位")
    clue["线索状态"] = "已移交待反馈"
    clue["生效交接号"] = package.get("交接号")
    clue["生效包版本"] = package.get("package_version")
    clue["生效内容指纹"] = package.get("snapshot_hash")
    clue["移交时间"] = transferred_at
    history = clue.setdefault("移交记录", [])
    history.append({
        "交接号": package.get("交接号"),
        "包版本": package.get("package_version"),
        "接收单位": package.get("接收单位"),
        "内容指纹": package.get("snapshot_hash"),
        "办理时间": transferred_at,
        "材料": copy.deepcopy(readiness.get("材料核对", [])),
    })
    package["status"] = PACKAGE_TRANSFERRED
    package["transferred_at"] = transferred_at
    for signoff in evidence_repo.signoffs:
        if int(signoff.get("package_id", 0)) == int(package.get("id", 0)):
            signoff["状态"] = "已办理移交"
            signoff["已办理移交"] = True
            signoff["移交时间"] = transferred_at
    return clue, (
        f"线索「{clue.get('线索编号')}」已按交接号「{package.get('交接号')}」"
        f"第{package.get('package_version')}版签回办理正式移交，接收单位：{package.get('接收单位')}"
    )
