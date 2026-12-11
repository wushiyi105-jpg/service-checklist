"""Gate tests: every check must fail when its subject is broken."""
from __future__ import annotations

import copy
import json
from typing import Any

import pytest

from service_checklist.domain import gate as gate_mod
from service_checklist.domain import spec


def _eval(case: dict[str, Any], facts: dict[str, Any], output: dict[str, Any], report: str) -> list[str]:
    gates = gate_mod.evaluate(case, facts, output, report)
    assert gates["total"] == 24
    return gates["failed_codes"]


@pytest.fixture()
def broken_report(record: dict[str, Any]) -> str:
    return record["report"]


def test_clean_output_passes_all(sample_case: dict[str, Any], facts: dict[str, Any], output: dict[str, Any], record: dict[str, Any]) -> None:
    gates = gate_mod.evaluate(sample_case, facts, output, record["report"])
    assert gates["passed"] == 24
    assert gates["failed_codes"] == []
    assert gates["failures"] == []


def test_g1_1_verdict_echo(sample_case: dict[str, Any], facts: dict[str, Any], output: dict[str, Any], record: dict[str, Any]) -> None:
    raw = copy.deepcopy(output)
    raw["status"] = "ready"
    assert "G1-1" in _eval(sample_case, facts, raw, record["report"])


def test_g1_1_report_rows(sample_case: dict[str, Any], facts: dict[str, Any], output: dict[str, Any], record: dict[str, Any]) -> None:
    assert "G1-1" in _eval(sample_case, facts, output, record["report"].replace("| D-01 |", "| X-01 |"))


def test_g1_2_gap_count(sample_case: dict[str, Any], facts: dict[str, Any], output: dict[str, Any], record: dict[str, Any]) -> None:
    assert "G1-2" in _eval(sample_case, facts, output, record["report"].replace("待补 4 项", "待补 9 项"))


def test_g1_3_step_rows(sample_case: dict[str, Any], facts: dict[str, Any], output: dict[str, Any], record: dict[str, Any]) -> None:
    assert "G1-3" in _eval(sample_case, facts, output, record["report"].replace("| S-06 |", "| T-06 |"))


def test_g1_4_wait_days(sample_case: dict[str, Any], facts: dict[str, Any], output: dict[str, Any], record: dict[str, Any]) -> None:
    assert "G1-4" in _eval(sample_case, facts, output, record["report"].replace("前置等待 120 天", "前置等待 999 天"))


def test_g1_5_finish_date(sample_case: dict[str, Any], facts: dict[str, Any], output: dict[str, Any], record: dict[str, Any]) -> None:
    assert "G1-5" in _eval(sample_case, facts, output, record["report"].replace("2027-04-25", "2027-05-25"))


def test_g2_1_step_coverage(sample_case: dict[str, Any], facts: dict[str, Any], output: dict[str, Any], record: dict[str, Any]) -> None:
    raw = copy.deepcopy(output)
    raw["steps"] = raw["steps"][:-1]
    assert "G2-1" in _eval(sample_case, facts, raw, record["report"])


def test_g2_2_step_order(sample_case: dict[str, Any], facts: dict[str, Any], output: dict[str, Any], record: dict[str, Any]) -> None:
    raw = copy.deepcopy(output)
    raw["steps"] = [raw["steps"][1], raw["steps"][0], *raw["steps"][2:]]
    assert "G2-2" in _eval(sample_case, facts, raw, record["report"])


def test_g2_3_channel_value(sample_case: dict[str, Any], facts: dict[str, Any], output: dict[str, Any], record: dict[str, Any]) -> None:
    broken = copy.deepcopy(facts)
    broken["steps"][0]["channel"] = "mail"
    assert "G2-3" in _eval(sample_case, broken, output, record["report"])


def test_g2_4_step_id_format(sample_case: dict[str, Any], facts: dict[str, Any], output: dict[str, Any], record: dict[str, Any]) -> None:
    raw = copy.deepcopy(output)
    raw["steps"][0]["step_id"] = "X-1"
    assert "G2-4" in _eval(sample_case, facts, raw, record["report"])


def test_g3_1_gap_coverage(sample_case: dict[str, Any], facts: dict[str, Any], output: dict[str, Any], record: dict[str, Any]) -> None:
    raw = copy.deepcopy(output)
    raw["documents"] = raw["documents"][:-1]
    assert "G3-1" in _eval(sample_case, facts, raw, record["report"])


def test_g3_2_no_ready_doc(sample_case: dict[str, Any], facts: dict[str, Any], output: dict[str, Any], record: dict[str, Any]) -> None:
    raw = copy.deepcopy(output)
    raw["documents"].append({"doc_id": "D-01", "how_to": "到公安窗口办理身份证，当场核验原件并领取回执。"})
    assert "G3-2" in _eval(sample_case, facts, raw, record["report"])


def test_g3_3_channel_word(sample_case: dict[str, Any], facts: dict[str, Any], output: dict[str, Any], record: dict[str, Any]) -> None:
    raw = copy.deepcopy(output)
    raw["documents"][0]["how_to"] = "请自行准备该材料并按平台要求上传原件，注意保留备份扫描件。"
    assert "G3-3" in _eval(sample_case, facts, raw, record["report"])


def test_g3_4_howto_length(sample_case: dict[str, Any], facts: dict[str, Any], output: dict[str, Any], record: dict[str, Any]) -> None:
    raw = copy.deepcopy(output)
    raw["documents"][0]["how_to"] = "到窗口办理"
    assert "G3-4" in _eval(sample_case, facts, raw, record["report"])


def test_g4_1_one_guide_per_step(sample_case: dict[str, Any], facts: dict[str, Any], output: dict[str, Any], record: dict[str, Any]) -> None:
    raw = copy.deepcopy(output)
    raw["steps"] = raw["steps"][:-1]
    assert "G4-1" in _eval(sample_case, facts, raw, record["report"])


def test_g4_2_guide_length(sample_case: dict[str, Any], facts: dict[str, Any], output: dict[str, Any], record: dict[str, Any]) -> None:
    raw = copy.deepcopy(output)
    raw["steps"][0]["guide"] = "预约办理。" + "请按窗口要求准备材料并到场办理。" * 10
    assert "G4-2" in _eval(sample_case, facts, raw, record["report"])


def test_g4_3_guide_action_and_numbers(sample_case: dict[str, Any], facts: dict[str, Any], output: dict[str, Any], record: dict[str, Any]) -> None:
    raw = copy.deepcopy(output)
    raw["steps"][0]["guide"] = "该环节由窗口负责处理，请留意后续通知并保持电话畅通，完成后进入下一环节。"
    assert "G4-3" in _eval(sample_case, facts, raw, record["report"])


def test_g5_1_risk_count(sample_case: dict[str, Any], facts: dict[str, Any], output: dict[str, Any], record: dict[str, Any]) -> None:
    raw = copy.deepcopy(output)
    raw["risks"] = raw["risks"][:1]
    assert "G5-1" in _eval(sample_case, facts, raw, record["report"])


def test_g5_2_risk_level(sample_case: dict[str, Any], facts: dict[str, Any], output: dict[str, Any], record: dict[str, Any]) -> None:
    raw = copy.deepcopy(output)
    raw["risks"][0]["level"] = "紧急"
    assert "G5-2" in _eval(sample_case, facts, raw, record["report"])


def test_g5_3_risk_length(sample_case: dict[str, Any], facts: dict[str, Any], output: dict[str, Any], record: dict[str, Any]) -> None:
    raw = copy.deepcopy(output)
    raw["risks"][0]["text"] = "太短"
    assert "G5-3" in _eval(sample_case, facts, raw, record["report"])


def test_g5_4_prereq_hint(sample_case: dict[str, Any], facts: dict[str, Any], output: dict[str, Any], record: dict[str, Any]) -> None:
    raw = copy.deepcopy(output)
    raw["risks"] = [
        {"level": "中", "text": "请按窗口要求准备材料并按时到场提交，避免被退回重排。"},
        {"level": "低", "text": "领取证件时请核对姓名与有效期，发现错误当场更正。"},
    ]
    assert "G5-4" in _eval(sample_case, facts, raw, record["report"])


def test_g6_1_summary_length(sample_case: dict[str, Any], facts: dict[str, Any], output: dict[str, Any], record: dict[str, Any]) -> None:
    raw = copy.deepcopy(output)
    raw["summary"] = "材料 8 项。"
    assert "G6-1" in _eval(sample_case, facts, raw, record["report"])


def test_g6_2_summary_anchor(sample_case: dict[str, Any], facts: dict[str, Any], output: dict[str, Any], record: dict[str, Any]) -> None:
    raw = copy.deepcopy(output)
    raw["summary"] = "材料 8 项、待补 4 项、步骤 6 步、前置等待 120 天，按程序提交即可，保证办成。" + "后续按窗口通知办理并领取证件。" * 3
    assert "G6-2" in _eval(sample_case, facts, raw, record["report"])


def test_g7_1_sections(sample_case: dict[str, Any], facts: dict[str, Any], output: dict[str, Any], record: dict[str, Any]) -> None:
    broken = record["report"].replace("## 七、风险提示", "## 七、其他")
    assert "G7-1" in _eval(sample_case, facts, output, broken)


def test_g7_2_table_rows(sample_case: dict[str, Any], facts: dict[str, Any], output: dict[str, Any], record: dict[str, Any]) -> None:
    lines = [line for line in record["report"].splitlines() if not line.startswith("| D-06 |")]
    assert "G7-2" in _eval(sample_case, facts, output, "\n".join(lines))


def test_failure_list_carries_labels(sample_case: dict[str, Any], facts: dict[str, Any], output: dict[str, Any], record: dict[str, Any]) -> None:
    raw = copy.deepcopy(output)
    raw["status"] = "ready"
    gates = gate_mod.evaluate(sample_case, facts, raw, record["report"])
    assert gates["failures"]
    assert all(item["label"] == spec.CHECK_LABELS[item["code"]] for item in gates["failures"])
    assert json.dumps(gates["failed_codes"], ensure_ascii=False)
