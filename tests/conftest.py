"""Shared fixtures for service_checklist tests."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from service_checklist.domain import engine
from service_checklist.domain import facts as facts_mod
from service_checklist.domain import gate as gate_mod
from service_checklist.domain import model as model_mod
from tests.fixture_model import StubModel, build_output

CASE_PATH = Path(__file__).resolve().parents[1] / "examples" / "service-checklist-case.json"


@pytest.fixture()
def sample_case() -> dict[str, Any]:
    return json.loads(CASE_PATH.read_text(encoding="utf-8"))


@pytest.fixture()
def facts(sample_case: dict[str, Any]) -> dict[str, Any]:
    return facts_mod.compute_facts(sample_case)


@pytest.fixture()
def payload(sample_case: dict[str, Any], facts: dict[str, Any]) -> dict[str, Any]:
    return model_mod.build_payload(sample_case, facts)


@pytest.fixture()
def output(payload: dict[str, Any]) -> dict[str, Any]:
    return build_output(payload)


@pytest.fixture()
def gates(sample_case: dict[str, Any], facts: dict[str, Any], output: dict[str, Any]) -> dict[str, Any]:
    probe = engine._record_from(
        sample_case, facts, output,
        {"passed": 0, "total": len(engine.spec.CHECK_LABELS), "failures": [], "failed_codes": []},
    )
    return gate_mod.evaluate(sample_case, facts, output, probe["report"])


@pytest.fixture()
def record(sample_case: dict[str, Any], facts: dict[str, Any], output: dict[str, Any], gates: dict[str, Any]) -> dict[str, Any]:
    return engine._record_from(sample_case, facts, output, gates)


@pytest.fixture()
def stub_model(monkeypatch: pytest.MonkeyPatch) -> Any:
    with StubModel() as stub:
        monkeypatch.setenv("SERVICE_CHECKLIST_MODEL_BASE_URL", stub.base_url)
        monkeypatch.delenv("SERVICE_CHECKLIST_MODEL_URL", raising=False)
        monkeypatch.setenv("SERVICE_CHECKLIST_MODEL_API_KEY", "synthetic-key")
        monkeypatch.setenv("SERVICE_CHECKLIST_MODEL_NAME", "synthetic-model")
        monkeypatch.setenv("SERVICE_CHECKLIST_MODEL_TIMEOUT", "5")
        yield stub


@pytest.fixture()
def store_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db = tmp_path / "reports.db"
    monkeypatch.setenv("SERVICE_CHECKLIST_DB", str(db))
    return db


@pytest.fixture()
def evidence_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "evidence"
    monkeypatch.setenv("SERVICE_CHECKLIST_SYNTHETIC_EVIDENCE", str(root))
    return root
