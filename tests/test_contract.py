"""Contract tests: schema, report sections, CLI and web entry points."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from typer.testing import CliRunner

from service_checklist import __version__
from service_checklist.domain import engine, spec
from service_checklist.iface.cli import app as cli_app
from service_checklist.iface.web import app as web_app
from tests.fixture_model import build_output

CASE_PATH = Path(__file__).resolve().parents[1] / "examples" / "service-checklist-case.json"


def test_sample_case_validates(sample_case: dict[str, Any]) -> None:
    engine.validate_case(sample_case)
    assert len(engine.canonical_digest(sample_case)) == 64


def test_draft_shape(sample_case: dict[str, Any]) -> None:
    draft = engine.build_draft(sample_case)
    assert draft["status"] == "model_pending"
    assert draft["schema_version"] == spec.SCHEMA_VERSION
    assert draft["artifact_kind"] == engine.ARTIFACT_KIND
    assert draft["hard_fact_summary"]["counts"]["doc_total"] == 8
    assert draft["hard_fact_summary"]["status"] == "needs_prereq"


def test_report_has_eight_sections_in_order(record: dict[str, Any]) -> None:
    text_value = record["report"]
    cursor = 0
    for section in spec.REPORT_SECTIONS:
        found = text_value.find(section, cursor)
        assert found >= 0, section
        cursor = found + len(section)
    assert text_value.startswith("# 事项材料清单与办理路径：居住证首次申领")


def test_package_roundtrip(record: dict[str, Any]) -> None:
    assert record["package"].startswith(f"package: {record['report_id']}\n")
    body = record["package"].split("\n", 1)[1]
    parsed = json.loads(body)
    assert parsed["report_id"] == record["report_id"]
    assert parsed["counts"]["doc_total"] == 8
    assert len(parsed["documents"]) == 8
    assert len(parsed["steps"]) == 6


def test_gate_labels_cover_spec() -> None:
    assert len(spec.CHECK_LABELS) == 24
    assert len(spec.RULES) == 9
    assert spec.SCHEMA_VERSION == "0.3"


def test_cli_intake_and_doctor(tmp_path: Path) -> None:
    runner = CliRunner()
    out = tmp_path / "draft.json"
    result = runner.invoke(cli_app, ["intake", "-i", str(CASE_PATH), "-o", str(out)])
    assert result.exit_code == 0, result.output
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["status"] == "model_pending"

    doctor = runner.invoke(cli_app, ["doctor"])
    assert doctor.exit_code == 0, doctor.output
    assert f"version={__version__}" in doctor.output


def test_cli_rejects_bad_input(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"case_id": "x"}), encoding="utf-8")
    result = CliRunner().invoke(cli_app, ["intake", "-i", str(bad), "-o", str(tmp_path / "o.json")])
    assert result.exit_code == 2


def test_web_healthz_and_sample() -> None:
    client = TestClient(web_app)
    assert client.get("/healthz").json()["status"] == "ok"
    sample = client.get("/sample").json()
    assert sample["matter"]["category"] == "residence"
    assert sample["case_id"] == "SVC-2026-1212"


def test_web_index_renders() -> None:
    client = TestClient(web_app)
    response = client.get("/")
    assert response.status_code == 200
    assert "办事清单" in response.text


def test_report_contains_model_text(record: dict[str, Any], output: dict[str, Any]) -> None:
    for row in output["steps"]:
        assert row["guide"] in record["report"]
    for row in output["risks"]:
        assert row["text"] in record["report"]


def test_stub_output_builds_from_payload(sample_case: dict[str, Any], facts: dict[str, Any]) -> None:
    payload = engine.model_mod.build_payload(sample_case, facts)
    out = build_output(payload)
    assert out["status"] == "needs_prereq"
    assert len(out["steps"]) == 6
    assert len(out["documents"]) == 4
