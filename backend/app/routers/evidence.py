"""违法线索证据办理包 API：出包、离线下载、签回登记与移交核对。

前缀：/api/evidence
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.services.evidence import (
    download_package,
    get_package,
    handover_readiness,
    issue_package,
    list_download_records,
    list_materials,
    list_packages,
    list_signoffs,
    register_signoff,
    revise_material,
)

router = APIRouter(prefix="/api/evidence", tags=["证据办理包"])


class IssuePayload(BaseModel):
    clue_id: int
    receiver_unit: str
    operator: str = ""
    remark: str = ""


class RevisePayload(BaseModel):
    clue_id: int
    description: str
    operator: str = ""
    reason: str = ""


class SignoffEntryPayload(BaseModel):
    material_no: str
    signed: bool = True
    physical: str = "已交"


class SignoffPayload(BaseModel):
    handover_no: str
    slip_no: str
    receiver_unit: str
    entries: list[SignoffEntryPayload] = Field(default_factory=list)
    operator: str = ""
    remark: str = ""


@router.post("/packages")
def create_package(payload: IssuePayload) -> dict[str, Any]:
    """为线索出具离线证据办理包，冻结线路、证据和接收方快照。"""
    package, message = issue_package(
        payload.clue_id, payload.receiver_unit,
        operator=payload.operator, remark=payload.remark,
    )
    if package is None:
        raise HTTPException(status_code=400, detail=message)
    return {"ok": True, "message": message, "package": package}


@router.get("/packages")
def get_packages(
    clue_id: int | None = Query(default=None),
    route_id: int | None = Query(default=None),
    receiver: str | None = Query(default=None),
    handover_no: str | None = Query(default=None),
    latest_only: bool = Query(default=False),
) -> dict[str, Any]:
    """查询证据办理包；路线取证列表页可按 route_id 或 clue_id 过滤。"""
    packages, message = list_packages(
        clue_id=clue_id, route_id=route_id, receiver=receiver,
        handover_no=handover_no, latest_only=latest_only,
    )
    return {"ok": True, "message": message, "packages": packages}


@router.get("/packages/{handover_no}/download")
def download_package_file(
    handover_no: str,
    operator: str = Query(default=""),
) -> Response:
    """按出包快照下载离线交接文件；文件内容稳定，重复下载得到同一份原件。"""
    content, package, message = download_package(handover_no, operator=operator)
    if content is None or package is None:
        raise HTTPException(status_code=404, detail=message)
    return Response(
        content=content.encode("utf-8"),
        media_type="text/plain; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{handover_no}.txt"',
            "ETag": package.get("snapshot_hash", ""),
            "X-Handover-No": handover_no,
            "X-Package-Version": str(package.get("package_version", "")),
        },
    )


@router.get("/packages/{handover_no}")
def get_package_detail(handover_no: str) -> dict[str, Any]:
    """按交接号回查出包当时的线路、证据和接收方快照。"""
    package, message = get_package(handover_no)
    if package is None:
        raise HTTPException(status_code=404, detail=message)
    return {"ok": True, "message": message, "package": package}


@router.get("/downloads")
def get_downloads(
    handover_no: str | None = Query(default=None),
    slip_no: str | None = Query(default=None),
    clue_id: int | None = Query(default=None),
) -> dict[str, Any]:
    """离线包下载记录；接收窗口可用纸联上的交接号或纸联编号找回原出包文件。"""
    lookup_handover = handover_no
    if slip_no:
        matched = [
            s for s in list_signoffs()[0] if s.get("纸联编号") == slip_no
        ]
        if not matched:
            return {"ok": True, "message": f"纸联「{slip_no}」尚无签收登记，无法定位原出包文件", "records": []}
        lookup_handover = matched[-1].get("交接号")
    records, message = list_download_records(handover_no=lookup_handover, clue_id=clue_id)
    if slip_no and lookup_handover:
        message = (
            f"纸联「{slip_no}」对应交接号「{lookup_handover}」，"
            f"{message}；可按交接号重新下载未修改的原出包文件"
        )
    return {
        "ok": True,
        "message": message,
        "handover_no": lookup_handover,
        "records": records,
    }


@router.get("/materials")
def get_materials(clue_id: int = Query(...)) -> dict[str, Any]:
    """查看线索当前取证材料及其内容指纹（含更正后的版本）。"""
    materials, message = list_materials(clue_id)
    return {"ok": True, "message": message, "materials": materials}


@router.post("/materials/{material_no}/revise")
def revise(
    material_no: str,
    payload: RevisePayload,
) -> dict[str, Any]:
    """更正取证材料说明；已出包快照不变，更正后材料须随新包重新签回。"""
    material, message = revise_material(
        payload.clue_id, material_no, payload.description,
        operator=payload.operator, reason=payload.reason,
    )
    if material is None:
        raise HTTPException(status_code=400, detail=message)
    return {"ok": True, "message": message, "material": material}


@router.post("/signoffs")
def create_signoff(payload: SignoffPayload) -> dict[str, Any]:
    """接收窗口登记纸面签回；重复提交同一纸联只记一次。"""
    signoff, message, duplicate, error = register_signoff(
        payload.handover_no,
        payload.slip_no,
        payload.receiver_unit,
        [entry.model_dump() for entry in payload.entries],
        operator=payload.operator,
        remark=payload.remark,
    )
    if error == "not_found":
        raise HTTPException(status_code=404, detail=message)
    if error == "forbidden":
        raise HTTPException(status_code=403, detail=message)
    if error == "invalid" or signoff is None:
        raise HTTPException(status_code=400, detail=message)
    return {
        "ok": True,
        "message": message,
        "duplicate": duplicate,
        "signoff": signoff,
    }


@router.get("/signoffs")
def get_signoffs(
    handover_no: str | None = Query(default=None),
    clue_id: int | None = Query(default=None),
) -> dict[str, Any]:
    """查询签回记录，明确每份纸联签的是哪一次出包文件。"""
    signoffs, message = list_signoffs(handover_no=handover_no, clue_id=clue_id)
    return {"ok": True, "message": message, "signoffs": signoffs}


@router.get("/clues/{clue_id}/readiness")
def get_readiness(clue_id: int) -> dict[str, Any]:
    """核对线索最新办理包能否办理审核移交，逐份说明沿用或待补正。"""
    readiness, message = handover_readiness(clue_id)
    if readiness is None:
        raise HTTPException(status_code=404, detail=message)
    return {"ok": True, "message": message, "readiness": readiness}
