"""违法线索领域服务：常规状态流转之外，把“审核移交”绑定到证据办理包的签回。

线索只有在最新证据办理包的全部材料都完成有效签回时，才能由接收单位办理正式移交；
其他单位、未签回、以及被更正后尚未重新签回的材料都会被拒绝。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.evidence import approve_transfer, handover_readiness, list_packages
from app.store import store


class IllegalClueService(BaseModuleService):
    MODULE = "illegal_clue"
    ENTITY = "线索"
    OPERATION_TERM = "审核移交"
    LIST_FIELDS = ["线索编号", "违法类型", "发现地点", "发现时间", "取证情况", "移交单位", "线索状态", "备注说明"]
    REQUIRED_FIELDS = ["线索编号", "违法类型", "发现地点"]
    STATUS_ORDER = ["草稿", "待审核", "已移交", "已反馈"]
    ACTION_RULES = {"审核移交": "已移交", "补充取证": "草稿", "确认反馈": "已反馈"}
    NEGATIVE_ACTIONS = []

    def list_entries(
        self,
        *,
        filters: dict[str, str] | None = None,
        keyword: str | None = None,
        status: str | None = None,
        page: int = 1,
        size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        rows, total = super().list_entries(
            filters=filters, keyword=keyword, status=status, page=page, size=size)
        # 复制行，避免把列表页的派生字段写回业务仓库。
        rows = [dict(row) for row in rows]
        packages, _ = list_packages()
        latest: dict[int, dict[str, Any]] = {}
        for package in packages:
            latest[int(package.get("clue_id", 0))] = package
        for row in rows:
            package = latest.get(int(row.get("id", 0)))
            row["证据办理包"] = package.get("交接号") if package else ""
            row["办理包版本"] = f"第{package.get('package_version')}版" if package else ""
            row["办理包状态"] = package.get("status") if package else "未出包"
            readiness, _ = handover_readiness(int(row.get("id", 0)))
            row["可审核移交"] = bool(readiness and readiness.get("可办理移交"))
        return rows, total

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None
        result = dict(entry)
        packages, _ = list_packages(clue_id=entry_id)
        readiness, summary = handover_readiness(entry_id)
        result["evidence_packages"] = packages
        result["handover_readiness"] = readiness
        result["handover_summary"] = summary
        return result

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        if action == "审核移交":
            return approve_transfer(entry_id)
        return super().run_action(entry_id, action)
