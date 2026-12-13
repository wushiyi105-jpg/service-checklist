"""Model contract tests: payload, strict parsing and transport mapping."""
from __future__ import annotations

import copy
import json
from typing import Any

import pytest

from service_checklist.domain import engine, model
from tests.fixture_model import build_output


def test_payload_shape(sample_case: dict[str, Any], facts: dict[str, Any]) -> None:
    payload = model.build_payload(sample_case, facts)
    assert payload["rule_version"] == "SVC-RULE-2026.1"
    assert payload["schema_version"] == "0.3"
    assert payload["status"] == "needs_prereq"
    assert [row["doc_id"] for row in payload["documents"]] == ["D-02", "D-03", "D-05", "D-06"]
    assert [row["step_id"] for row in payload["steps"]] == ["S-01", "S-02", "S-03", "S-04", "S-05", "S-06"]
    assert payload["steps"][0]["owner"] == "申请人"
    assert payload["limits"]["guide"] == [40, 140]
    assert "output_schema" in payload


def test_messages_roles(sample_case: dict[str, Any], facts: dict[str, Any]) -> None:
    messages = model.build_messages(sample_case, facts)
    assert [row["role"] for row in messages] == ["system", "user"]
    assert "不得改变结论" in messages[0]["content"]
    assert json.loads(messages[1]["content"].split("\n", 1)[1])["status"] == "needs_prereq"


def test_parse_accepts_stub_output(facts: dict[str, Any], payload: dict[str, Any]) -> None:
    parsed = model.parse_output(json.dumps(build_output(payload), ensure_ascii=False), facts)
    assert parsed["status"] == "needs_prereq"
    assert len(parsed["steps"]) == 6


def test_parse_rejects_status_mismatch(facts: dict[str, Any], output: dict[str, Any]) -> None:
    raw = copy.deepcopy(output)
    raw["status"] = "ready"
    with pytest.raises(model.ModelOutputError):
        model.parse_output(json.dumps(raw, ensure_ascii=False), facts)


def test_parse_rejects_missing_key(facts: dict[str, Any], output: dict[str, Any]) -> None:
    raw = copy.deepcopy(output)
    raw.pop("summary")
    with pytest.raises(model.ModelOutputError):
        model.parse_output(json.dumps(raw, ensure_ascii=False), facts)


def test_parse_rejects_extra_step_key(facts: dict[str, Any], output: dict[str, Any]) -> None:
    raw = copy.deepcopy(output)
    raw["steps"][0]["channel"] = "online"
    with pytest.raises(model.ModelOutputError):
        model.parse_output(json.dumps(raw, ensure_ascii=False), facts)


def test_parse_rejects_bad_risk_level(facts: dict[str, Any], output: dict[str, Any]) -> None:
    raw = copy.deepcopy(output)
    raw["risks"][0]["level"] = "紧急"
    with pytest.raises(model.ModelOutputError):
        model.parse_output(json.dumps(raw, ensure_ascii=False), facts)


def test_parse_rejects_invalid_json(facts: dict[str, Any]) -> None:
    with pytest.raises(model.ModelOutputError):
        model.parse_output("{not json", facts)


def test_call_model_success(stub_model: Any, sample_case: dict[str, Any], facts: dict[str, Any]) -> None:
    messages = model.build_messages(sample_case, facts)
    output = model.call_model(messages, facts)
    assert output["status"] == "needs_prereq"
    assert len(stub_model.requests) == 1
    assert stub_model.requests[0]["temperature"] == 0.2


def test_http_error_mapped(stub_model: Any, sample_case: dict[str, Any], facts: dict[str, Any]) -> None:
    stub_model.fail_status = 503
    with pytest.raises(model.ModelHTTPError):
        model.call_model(model.build_messages(sample_case, facts), facts)


def test_timeout_mapped(stub_model: Any, sample_case: dict[str, Any], facts: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    stub_model.delay = 2.0
    monkeypatch.setenv("SERVICE_CHECKLIST_MODEL_TIMEOUT", "0.5")
    with pytest.raises(model.ModelTimeoutError):
        model.call_model(model.build_messages(sample_case, facts), facts)


def test_missing_config(monkeypatch: pytest.MonkeyPatch, sample_case: dict[str, Any], facts: dict[str, Any]) -> None:
    monkeypatch.delenv("SERVICE_CHECKLIST_MODEL_BASE_URL", raising=False)
    monkeypatch.delenv("SERVICE_CHECKLIST_MODEL_URL", raising=False)
    monkeypatch.delenv("SERVICE_CHECKLIST_MODEL_API_KEY", raising=False)
    with pytest.raises(model.ModelConfigError):
        model.call_model(model.build_messages(sample_case, facts), facts)


def test_bad_envelope_raises(stub_model: Any, sample_case: dict[str, Any], facts: dict[str, Any]) -> None:
    stub_model.raw_content = "plain text"
    with pytest.raises(model.ModelOutputError):
        model.call_model(model.build_messages(sample_case, facts), facts)


def test_engine_runner_injection(sample_case: dict[str, Any], store_db: Any) -> None:
    record = engine.run_report(sample_case, runner=lambda messages, facts: build_output(json.loads(messages[1]["content"].split("\n", 1)[1])))
    assert record["gates_passed"] == 24
