"""Gate checks: the runtime model may only phrase what the program has decided."""
from __future__ import annotations

import re
from typing import Any

from service_checklist.domain import spec
from service_checklist.domain.facts import numbers_in


def _lines(text_value: str, prefix: str) -> int:
    return sum(1 for line in text_value.splitlines() if line.startswith(prefix))


def _in_range(text_value: str, low: int, high: int) -> bool:
    return low <= len(text_value.strip()) <= high


def _step_checks(facts: dict[str, Any], output: dict[str, Any], add) -> None:
    ids = [row["step_id"] for row in output["steps"]]
    expect = [row["step_id"] for row in facts["steps"]]
    if set(ids) != set(expect) or len(ids) != len(expect):
        add("G2-1", f"步骤集合不一致：{ids} != {expect}")
    if ids != expect:
        add("G2-2", f"步骤顺序不一致：{ids} != {expect}")
    if any(row["channel"] not in spec.CHANNELS for row in facts["steps"]):
        add("G2-3", "程序步骤渠道取值非法")
    if not all(re.fullmatch(r"S-\d{2}", item) for item in ids):
        add("G2-4", "步骤编号格式非法")
    if len(output["steps"]) != facts["counts"]["step_count"]:
        add("G4-1", "并非每个步骤都有且仅有一条指引")


def _guide_checks(facts: dict[str, Any], output: dict[str, Any], add) -> None:
    allowed = set(facts["numbers"])
    for row in output["steps"]:
        guide = row["guide"].strip()
        if not _in_range(guide, spec.GUIDE_MIN, spec.GUIDE_MAX):
            add("G4-2", f"{row['step_id']} 指引长度 {len(guide)} 越界")
        if not any(word in guide for word in spec.ACTION_WORDS):
            add("G4-3", f"{row['step_id']} 指引缺少动作词")
        if numbers_in(guide) - allowed:
            add("G4-3", f"{row['step_id']} 指引出现白名单外数字 {sorted(numbers_in(guide) - allowed)}")


def _doc_checks(facts: dict[str, Any], output: dict[str, Any], add) -> None:
    gap_ids = [row["doc_id"] for row in facts["documents"] if row["state"] == "gap"]
    got = [row["doc_id"] for row in output["documents"]]
    if set(got) != set(gap_ids) or len(got) != len(gap_ids):
        add("G3-1", f"待补材料未覆盖：{got} != {gap_ids}")
    banned = [row["doc_id"] for row in facts["documents"] if row["state"] != "gap"]
    if set(got) & set(banned):
        add("G3-2", f"写出了不适用/已具备材料 {sorted(set(got) & set(banned))}")
    for row in output["documents"]:
        how_to = row["how_to"].strip()
        if not _in_range(how_to, spec.HOWTO_MIN, spec.HOWTO_MAX):
            add("G3-4", f"{row['doc_id']} 说明长度 {len(how_to)} 越界")
        if not any(word in how_to for word in spec.DOC_CHANNEL_WORDS):
            add("G3-3", f"{row['doc_id']} 说明缺少获取渠道")


def _risk_checks(facts: dict[str, Any], output: dict[str, Any], add) -> None:
    risks = output["risks"]
    low, high = spec.RISK_COUNT
    if not low <= len(risks) <= high:
        add("G5-1", f"风险条数 {len(risks)} 不在 {low}-{high}")
    if any(row["level"] not in {"高", "中", "低"} for row in risks):
        add("G5-2", "风险等级非法")
    if any(not _in_range(row["text"], spec.RISK_MIN, spec.RISK_MAX) for row in risks):
        add("G5-3", "风险条目长度越界")
    if facts["prereq"]["required"]:
        text_all = "".join(row["text"] for row in risks)
        if not any(word in text_all for word in ("前置", "登记", "社保", "等待", "补足")):
            add("G5-4", "前置未满足但风险未提示")


def _summary_checks(facts: dict[str, Any], output: dict[str, Any], add) -> None:
    summary = output["summary"].strip()
    if not _in_range(summary, spec.SUMMARY_MIN, spec.SUMMARY_MAX):
        add("G6-1", f"摘要长度 {len(summary)} 越界")
    missing = [anchor for anchor in facts["anchors"] if anchor not in summary]
    if missing:
        add("G6-2", f"摘要缺锚点 {missing}")
    bad = [word for word in spec.BANNED_TERMS + spec.FABRICATION_TERMS if word in summary]
    if bad:
        add("G6-2", f"摘要含禁用词 {bad}")
    if numbers_in(summary) - set(facts["numbers"]):
        add("G6-2", f"摘要出现白名单外数字 {sorted(numbers_in(summary) - set(facts['numbers']))}")


def _structure_checks(facts: dict[str, Any], report: str, add) -> None:
    cursor = 0
    for section in spec.REPORT_SECTIONS:
        found = report.find(section, cursor)
        if found < 0:
            add("G7-1", f"缺少或错序章节：{section}")
            return
        cursor = found + len(section)
    if _lines(report, "| D-") != facts["counts"]["doc_total"]:
        add("G7-2", f"材料表行数 {_lines(report, '| D-')} != {facts['counts']['doc_total']}")
    if _lines(report, "| S-") != facts["counts"]["step_count"]:
        add("G7-2", f"步骤表行数 {_lines(report, '| S-')} != {facts['counts']['step_count']}")


def evaluate(case: dict[str, Any], facts: dict[str, Any], output: dict[str, Any], report: str) -> dict[str, Any]:
    failures: list[dict[str, str]] = []

    def add(code: str, detail: str) -> None:
        failures.append({"code": code, "label": spec.CHECK_LABELS[code], "detail": detail})

    if output.get("status") != facts["status"]:
        add("G1-1", "结论未回显程序判定")
    report_counts = {
        "G1-1": _lines(report, "| D-"),
        "G1-2": report.count("待补"),
    }
    if report_counts["G1-1"] != facts["counts"]["doc_total"]:
        add("G1-1", f"材料表行数 {report_counts['G1-1']} != {facts['counts']['doc_total']}")
    if _lines(report, "| S-") != facts["counts"]["step_count"]:
        add("G1-3", "步骤表行数与程序不一致")
    if facts["counts"]["gap_count"] and f"待补 {facts['counts']['gap_count']} 项" not in report:
        add("G1-2", "报告中待补数量与程序不一致")
    if f"前置等待 {facts['prereq']['wait_days']} 天" not in report:
        add("G1-4", "报告未回显前置等待天数")
    if facts["timeline"]["finish_date"] not in report:
        add("G1-5", "报告未回显预计取证日期")

    _step_checks(facts, output, add)
    _guide_checks(facts, output, add)
    _doc_checks(facts, output, add)
    _risk_checks(facts, output, add)
    _summary_checks(facts, output, add)
    _structure_checks(facts, report, add)

    codes = sorted({item["code"] for item in failures})
    return {
        "passed": spec_total() - len(codes),
        "total": spec_total(),
        "failures": failures,
        "failed_codes": codes,
    }


def spec_total() -> int:
    return len(spec.CHECK_LABELS)
