"""Full deterministic rendering: eight-section checklist and machine package."""
from __future__ import annotations

import json
from typing import Any

from service_checklist.domain import spec


def _reason_lines(facts: dict[str, Any]) -> list[str]:
    if not facts["reasons"]:
        return ["- 未触发限制性规则，按常规路径办理。"]
    return [f"- `{row['code']}` {row['say']}" for row in facts["reasons"]]


def render_report(
    case: dict[str, Any],
    facts: dict[str, Any],
    output: dict[str, Any],
    gates: dict[str, Any],
) -> str:
    steps = {row["step_id"]: row for row in facts["steps"]}
    lines: list[str] = []
    lines.append(f"# 事项材料清单与办理路径：{facts['matter']['name']}")
    lines.append("")
    lines.append(f"- 报告号：{report_id(case, facts)}")
    lines.append(f"- 事项：{facts['matter']['name']}（{facts['matter']['region']}／{facts['matter']['authority']}）")
    lines.append(f"- 申请人：{facts['applicant']['name']}，户籍 {facts['applicant']['hukou']}，{facts['applicant']['age']} 岁")
    lines.append(f"- 规则版本：{spec.RULE_VERSION}")

    lines.append("")
    lines.append("## 一、办理结论")
    lines.append(f"结论：**{facts['status_label']}**（`{facts['status']}`）")
    lines.append("")
    lines.extend(_reason_lines(facts))

    lines.append("")
    lines.append("## 二、事项与申请人基线")
    lines.append("| 项目 | 取值 |")
    lines.append("| --- | --- |")
    lines.append(f"| 事项类别 | {facts['matter']['category']} |")
    lines.append(f"| 是否支持网办 | {'是' if facts['matter']['online'] else '否'} |")
    lines.append(f"| 基准日 | {facts['timeline']['as_of']} |")
    lines.append(f"| 居住登记月数 | {case['applicant']['residence_registered_months']} |")
    lines.append(f"| 社保缴纳月数 | {case['applicant']['social_security_months']} |")
    lines.append(f"| 相片回执天数 | {case['applicant']['photo_receipt_days']} |")

    lines.append("")
    lines.append("## 三、一次性材料清单")
    lines.append(f"共 {facts['counts']['doc_total']} 项：已具备 {facts['counts']['ready_count']}、"
                 f"待补 {facts['counts']['gap_count']}、可免交 {facts['counts']['waived_count']}、"
                 f"不适用 {facts['counts']['na_count']}。")
    lines.append("")
    lines.append("| 编号 | 材料 | 级别 | 状态 | 说明 |")
    lines.append("| --- | --- | --- | --- | --- |")
    for row in facts["documents"]:
        lines.append(
            f"| {row['doc_id']} | {row['name']} | {row['level']} | "
            f"{spec.DOC_STATE_LABELS[row['state']]} | {row['note']} |"
        )

    lines.append("")
    lines.append("## 四、办理路径")
    lines.append(f"共 {facts['counts']['step_count']} 步，含前置等待后预计 {facts['timeline']['finish_date']} 取证。")
    lines.append("")
    lines.append("| 步骤 | 环节 | 渠道 | 责任方 | 日期 |")
    lines.append("| --- | --- | --- | --- | --- |")
    for row in facts["steps"]:
        lines.append(
            f"| {row['step_id']} | {row['name']} | {spec.CHANNEL_LABELS[row['channel']]} | "
            f"{row['owner']} | {row['date']} |"
        )
    lines.append("")
    for row in output["steps"]:
        lines.append(f"- {row['step_id']}（{steps[row['step_id']]['name']}）：{row['guide'].strip()}")

    lines.append("")
    lines.append("## 五、缺口与补件")
    gap_docs = [row for row in facts["documents"] if row["state"] == "gap"]
    lines.append(f"- 缺口 {facts['counts']['gap_count']} 项，均须在提交前补齐或按规定容缺受理。")
    if facts["prereq"]["required"]:
        for label in facts["prereq"]["labels"]:
            lines.append(f"- 前置：{label}（需等待 {facts['prereq']['wait_days']} 天，最早 {facts['prereq']['due_date']}）")
    how_to = {row["doc_id"]: row["how_to"].strip() for row in output["documents"]}
    for row in gap_docs:
        lines.append(f"- {row['doc_id']} {row['name']}：{how_to.get(row['doc_id'], '待补说明')}")

    lines.append("")
    lines.append("## 六、时限与费用")
    lines.append(f"- 前置等待 {facts['prereq']['wait_days']} 天，办理周期 {facts['timeline']['total_days']} 天。")
    lines.append(f"- 预计取证日期 {facts['timeline']['finish_date']}。")
    lines.append(f"- 收费 {facts['matter']['fee']} 元（首次申领按 R-FEE-01 免收工本费）。")

    lines.append("")
    lines.append("## 七、风险提示")
    for row in output["risks"]:
        lines.append(f"- [{row['level']}] {row['text'].strip()}")

    lines.append("")
    lines.append("## 八、规则与门禁")
    for row in spec.RULES:
        lines.append(f"- `{row['code']}` {row['name']}：{row['effect']}")
    lines.append("")
    lines.append(f"- 门禁：{gates['passed']}/{gates['total']}")
    lines.append(f"- 摘要：{output['summary'].strip()}")
    lines.append("")
    return "\n".join(lines)


def report_id(case: dict[str, Any], facts: dict[str, Any]) -> str:
    seed = facts["case_digest"][:12].upper()
    return f"{spec.REPORT_PREFIX}{seed}"


def render_package(
    case: dict[str, Any],
    facts: dict[str, Any],
    output: dict[str, Any],
    gates: dict[str, Any],
) -> dict[str, Any]:
    return {
        "schema_version": spec.SCHEMA_VERSION,
        "rule_version": spec.RULE_VERSION,
        "report_id": report_id(case, facts),
        "case_id": case["case_id"].strip(),
        "status": facts["status"],
        "counts": facts["counts"],
        "timeline": facts["timeline"],
        "anchors": facts["anchors"],
        "gates": {"passed": gates["passed"], "total": gates["total"], "failed_codes": gates["failed_codes"]},
        "documents": [
            {"doc_id": row["doc_id"], "state": row["state"], "how_to": next(
                (item["how_to"] for item in output["documents"] if item["doc_id"] == row["doc_id"]), "")
             }
            for row in facts["documents"]
        ],
        "steps": [
            {"step_id": row["step_id"], "name": row["name"], "date": row["date"], "guide": next(
                (item["guide"] for item in output["steps"] if item["step_id"] == row["step_id"]), "")
             }
            for row in facts["steps"]
        ],
        "risks": output["risks"],
        "summary": output["summary"],
    }


def render_package_text(package: dict[str, Any]) -> str:
    return f"package: {package['report_id']}\n" + json.dumps(package, ensure_ascii=False, indent=2) + "\n"
