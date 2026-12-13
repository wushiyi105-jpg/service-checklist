"""Seven read-only tools for the service-checklist stage C agent."""
from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from typing import Any

from . import spec

TOOL_STEP_LIMIT = 5
TOOL_VERSION = "stage-c-v1"


class ToolError(Exception):
    """Base class for evidence tool failures."""


class ToolNotFoundError(ToolError):
    pass


class ToolArgumentError(ToolError):
    pass


class ToolRegistry:
    """Read-only deterministic views over immutable program facts."""

    def __init__(self, facts: dict[str, Any]) -> None:
        self.facts = facts
        self._tools: dict[str, tuple[str, set[str], Callable[[dict[str, Any]], Any]]] = {
            "checklist_overview": (
                "查看事项、申请人、结论、四类材料计数、步骤数、前置等待、预计取证与锚点。",
                set(),
                self._checklist_overview,
            ),
            "matter_detail": (
                "查看事项名称、类别、地区、主管机关、网办支持和收费口径。",
                set(),
                self._matter_detail,
            ),
            "document_detail": (
                "按材料 ID 查看材料名称、级别、状态、说明与获取来源。",
                {"doc_id"},
                self._document_detail,
            ),
            "step_detail": (
                "按步骤 ID 查看环节名称、渠道、责任方、日期与时长。",
                {"step_id"},
                self._step_detail,
            ),
            "prereq_detail": (
                "查看前置条件是否满足、等待天数、具体前置项、最早满足日与相关规则。",
                set(),
                self._prereq_detail,
            ),
            "rule_detail": (
                "按规则编号查看规则名称、效果与是否命中。",
                {"rule_id"},
                self._rule_detail,
            ),
            "candidate_docs": (
                "列出全部材料状态与待补材料、全部步骤和原因链，供模型写清单前核对。",
                set(),
                self._candidate_docs,
            ),
        }

    def describe(self) -> list[dict[str, Any]]:
        return [
            {"name": name, "description": item[0], "parameters": sorted(item[1])}
            for name, item in self._tools.items()
        ]

    def call(self, name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
        if name not in self._tools:
            raise ToolNotFoundError(f"unknown tool: {name}")
        _description, expected, handler = self._tools[name]
        given = set((args or {}).keys())
        if given != expected:
            raise ToolArgumentError(
                f"{name} takes parameters {sorted(expected)}; got {sorted(given)}"
            )
        observation = handler(args or {})
        clean = json.loads(json.dumps(observation, ensure_ascii=False))
        return {
            "tool": name,
            "args": dict(sorted((args or {}).items())),
            "observation": clean,
            "observation_sha256": hashlib.sha256(
                json.dumps(clean, ensure_ascii=False, sort_keys=True).encode("utf-8")
            ).hexdigest(),
        }

    def _doc(self, doc_id: str) -> dict[str, Any]:
        for item in self.facts["documents"]:
            if item["doc_id"] == doc_id:
                return item
        raise ToolArgumentError(f"unknown doc_id: {doc_id}")

    def _step(self, step_id: str) -> dict[str, Any]:
        for item in self.facts["steps"]:
            if item["step_id"] == step_id:
                return item
        raise ToolArgumentError(f"unknown step_id: {step_id}")

    def _checklist_overview(self, _args: dict[str, Any]) -> dict[str, Any]:
        facts = self.facts
        return {
            "case_id": facts["case_id"],
            "title": facts["title"],
            "as_of": facts["as_of"],
            "matter": facts["matter"],
            "applicant": facts["applicant"],
            "status": facts["status"],
            "status_label": facts["status_label"],
            "counts": facts["counts"],
            "prereq": facts["prereq"],
            "timeline": facts["timeline"],
            "anchors": list(facts["anchors"]),
            "sources": list(facts["sources"]),
            "user_preferences": list(facts.get("user_preferences", [])),
        }

    def _matter_detail(self, _args: dict[str, Any]) -> dict[str, Any]:
        facts = self.facts
        return {
            "matter": facts["matter"],
            "authority": facts["matter"]["authority"],
            "online": facts["matter"]["online"],
            "fee": facts["matter"]["fee"],
            "channel_rule": spec.RULES[7],
        }

    def _document_detail(self, args: dict[str, Any]) -> dict[str, Any]:
        item = self._doc(str(args["doc_id"]))
        template = next(row for row in spec.DOC_TEMPLATES if row["doc_id"] == item["doc_id"])
        return {
            "document": item,
            "level": item["level"],
            "source": item["source"],
            "condition": template["condition"],
        }

    def _step_detail(self, args: dict[str, Any]) -> dict[str, Any]:
        item = self._step(str(args["step_id"]))
        template = next(row for row in spec.STEP_TEMPLATES if row["step_id"] == item["step_id"])
        return {
            "step": item,
            "channel": item["channel"],
            "owner": item["owner"],
            "duration_days": item["duration_days"],
            "duration_basis": template["duration_days"],
        }

    def _prereq_detail(self, _args: dict[str, Any]) -> dict[str, Any]:
        facts = self.facts
        prereq_rules = [row for row in spec.RULES if row["code"] in {"R-RES-01", "R-SOC-01"}]
        return {
            "prereq": facts["prereq"],
            "reasons": [
                row for row in facts["reasons"] if row["level"] in {"prereq", "block"}
            ],
            "rules": prereq_rules,
            "wait_basis": "居住登记与社保缴纳按 30 天/月折算，取两项短缺月数的较大值。",
        }

    def _rule_detail(self, args: dict[str, Any]) -> dict[str, Any]:
        rule_id = str(args["rule_id"])
        rule = next((row for row in spec.RULES if row["code"] == rule_id), None)
        if rule is None:
            raise ToolArgumentError(f"unknown rule_id: {rule_id}")
        return {
            "rule": rule,
            "hit": any(item["code"] == rule_id for item in self.facts["reasons"]),
        }

    def _candidate_docs(self, _args: dict[str, Any]) -> dict[str, Any]:
        facts = self.facts
        gaps = [row for row in facts["documents"] if row["state"] == "gap"]
        return {
            "as_of": facts["as_of"],
            "counts": dict(facts["counts"]),
            "documents": [dict(row) for row in facts["documents"]],
            "gaps": [dict(row) for row in gaps],
            "steps": [dict(row) for row in facts["steps"]],
            "reasons": [dict(row) for row in facts["reasons"]],
            "anchors": list(facts["anchors"]),
        }


__all__ = [
    "TOOL_STEP_LIMIT",
    "TOOL_VERSION",
    "ToolArgumentError",
    "ToolError",
    "ToolNotFoundError",
    "ToolRegistry",
]
