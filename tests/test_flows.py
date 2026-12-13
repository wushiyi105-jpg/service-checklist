"""Flow tests: engine persistence, edits, confirmation, CLI and web."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from service_checklist.domain import engine, store
from service_checklist.iface.cli import app as cli_app
from service_checklist.iface.web import app as web_app
from tests.fixture_model import build_output

CASE_PATH = Path(__file__).resolve().parents[1] / "examples" / "service-checklist-case.json"


def _runner(messages: list[dict[str, str]], facts: dict[str, Any]) -> dict[str, Any]:
    payload = json.loads(messages[1]["content"].split("\n", 1)[1])
    return build_output(payload)


def test_run_persists_record(sample_case: dict[str, Any], store_db: Path) -> None:
    record = engine.run_report(sample_case, runner=_runner)
    assert record["gates_passed"] == 24
    assert record["status"] == "draft"
    stored = store.get(record["report_id"])
    assert stored is not None
    assert stored["report_id"] == record["report_id"]


def test_run_writes_lf_evidence(sample_case: dict[str, Any], store_db: Path, evidence_dir: Path) -> None:
    record = engine.run_report(sample_case, runner=_runner)
    report_path = evidence_dir / "report.md"
    package_path = evidence_dir / "package.txt"
    assert report_path.read_bytes() == record["report"].encode("utf-8")
    assert package_path.read_bytes() == record["package"].encode("utf-8")
    assert b"\r\n" not in report_path.read_bytes()
    summary = json.loads((evidence_dir / "summary.json").read_text(encoding="utf-8"))
    assert summary["gates"]["passed"] == 24


def test_confirm_flow(sample_case: dict[str, Any], store_db: Path) -> None:
    record = engine.run_report(sample_case, runner=_runner)
    confirmed = engine.confirm_report(record["report_id"])
    assert confirmed["status"] == "confirmed"
    assert store.get(record["report_id"])["status"] == "confirmed"


def test_double_confirm_rejected(sample_case: dict[str, Any], store_db: Path) -> None:
    record = engine.run_report(sample_case, runner=_runner)
    engine.confirm_report(record["report_id"])
    with pytest.raises(engine.AlreadyConfirmedError):
        engine.confirm_report(record["report_id"])


def test_edit_step_guide(sample_case: dict[str, Any], store_db: Path) -> None:
    record = engine.run_report(sample_case, runner=_runner)
    edited = engine.apply_edits(
        record["report_id"],
        {"steps": {"S-01": "登录粤省事或 i深圳 预约办理，选择居住证首次申领并核对个人信息，提交后按提示到场办理。"}},
    )
    assert "粤省事" in edited["report"]
    assert edited["gates_passed"] == 24


def test_edit_document_howto(sample_case: dict[str, Any], store_db: Path) -> None:
    record = engine.run_report(sample_case, runner=_runner)
    edited = engine.apply_edits(
        record["report_id"],
        {"documents": {"D-02": "到联网照相馆办理居住证数码相片回执，说明用途并当场领取回执，30 天内提交窗口。"}},
    )
    assert "联网照相馆" in edited["report"]


def test_edit_summary(sample_case: dict[str, Any], store_db: Path) -> None:
    record = engine.run_report(sample_case, runner=_runner)
    new_summary = (
        "材料 8 项、待补 4 项、步骤 6 步、前置等待 120 天、预计取证 2027-04-25。"
        "请先补足居住登记，再按步骤提交材料并领取证件，逾期需重新预约。"
        "如材料缺失请一次性补交，避免多次往返窗口，办理完成后请核对证件姓名与有效期。"
        "窗口受理后请保留受理回执，按回执编号查询制证进度。"
    )
    edited = engine.apply_edits(record["report_id"], {"summary": new_summary})
    assert edited["payload"]["summary"] == new_summary
    assert edited["gates_passed"] == 24


def test_edit_unknown_step(sample_case: dict[str, Any], store_db: Path) -> None:
    record = engine.run_report(sample_case, runner=_runner)
    with pytest.raises(engine.EditRejectedError):
        engine.apply_edits(record["report_id"], {"steps": {"S-99": "办理。"}})


def test_edit_bad_key(sample_case: dict[str, Any], store_db: Path) -> None:
    record = engine.run_report(sample_case, runner=_runner)
    with pytest.raises(engine.EditRejectedError):
        engine.apply_edits(record["report_id"], {"risks": []})


def test_edit_short_guide_rejected(sample_case: dict[str, Any], store_db: Path) -> None:
    record = engine.run_report(sample_case, runner=_runner)
    with pytest.raises(engine.GateFailure):
        engine.apply_edits(record["report_id"], {"steps": {"S-01": "办理。"}})


def test_edit_after_confirm_rejected(sample_case: dict[str, Any], store_db: Path) -> None:
    record = engine.run_report(sample_case, runner=_runner)
    engine.confirm_report(record["report_id"])
    with pytest.raises(engine.AlreadyConfirmedError):
        engine.apply_edits(record["report_id"], {"summary": "材料 8 项。"})


def test_missing_report(store_db: Path) -> None:
    with pytest.raises(engine.ReportMissingError):
        engine.confirm_report("SVC-NOPE")


def test_tamper_detected(sample_case: dict[str, Any], store_db: Path) -> None:
    record = engine.run_report(sample_case, runner=_runner)
    stored = store.get(record["report_id"])
    stored["report"] = stored["report"] + "\n伪造追加一行\n"
    store.save(stored, "edit")
    with pytest.raises(engine.TamperError):
        engine.confirm_report(record["report_id"])


def test_history_and_counts(sample_case: dict[str, Any], store_db: Path) -> None:
    record = engine.run_report(sample_case, runner=_runner)
    engine.apply_edits(record["report_id"], {"steps": {"S-02": "到场办理并在窗口提交全部材料，核对无误后进入人像采集环节，采集完成当场确认，按指引完成后续步骤。"}})
    actions = [row["action"] for row in store.history(record["report_id"])]
    assert actions == ["draft", "edit"]
    counts = store.counts()
    assert counts["reports"] == 1
    assert counts["confirmed"] == 0
    assert counts["gates_passed"] == 24


def test_listing_returns_rows(sample_case: dict[str, Any], store_db: Path) -> None:
    engine.run_report(sample_case, runner=_runner)
    rows = store.listing()
    assert rows and rows[0]["title"] == "居住证首次申领办事清单"


def test_cli_run_with_stub(stub_model: Any, store_db: Path) -> None:
    result = CliRunner().invoke(cli_app, ["run", "-i", str(CASE_PATH)])
    assert result.exit_code == 0, result.output
    assert "24/24" in result.output


def test_cli_config_error(stub_model: Any, store_db: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SERVICE_CHECKLIST_MODEL_BASE_URL", raising=False)
    monkeypatch.delenv("SERVICE_CHECKLIST_MODEL_URL", raising=False)
    result = CliRunner().invoke(cli_app, ["run", "-i", str(CASE_PATH)])
    assert result.exit_code == 3


def test_cli_gate_failure(stub_model: Any, store_db: Path) -> None:
    stub_model.raw_content = json.dumps({"status": "ready", "steps": [], "documents": [], "risks": [], "summary": "x"})
    result = CliRunner().invoke(cli_app, ["run", "-i", str(CASE_PATH)])
    assert result.exit_code == 5


def test_web_create_and_listing(stub_model: Any, store_db: Path) -> None:
    client = TestClient(web_app)
    case = json.loads(CASE_PATH.read_text(encoding="utf-8"))
    created = client.post("/checklists", json=case)
    assert created.status_code == 200
    payload = created.json()
    assert payload["gates"]["passed"] == 24
    assert client.get("/checklists").json()[0]["report_id"] == payload["report_id"]


def test_web_card_and_package(stub_model: Any, store_db: Path) -> None:
    client = TestClient(web_app)
    case = json.loads(CASE_PATH.read_text(encoding="utf-8"))
    report_id = client.post("/checklists", json=case).json()["report_id"]
    card = client.get(f"/checklists/{report_id}")
    assert card.status_code == 200
    assert "一次性材料清单" in card.text
    assert client.get(f"/package/{report_id}").text.startswith(f"package: {report_id}")


def test_web_edits_and_confirm(stub_model: Any, store_db: Path) -> None:
    client = TestClient(web_app)
    case = json.loads(CASE_PATH.read_text(encoding="utf-8"))
    report_id = client.post("/checklists", json=case).json()["report_id"]
    edited = client.post(
        "/edits",
        json={"report_id": report_id, "edits": {"steps": {"S-03": "请按窗口指引完成人像采集并核对相片信息，合格后现场确认并进入缴费环节，采集结果当场反馈。"}}},
    )
    assert edited.status_code == 200
    confirmed = client.post("/confirm", json={"report_id": report_id})
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "confirmed"


def test_web_unknown_report(store_db: Path) -> None:
    assert TestClient(web_app).get("/checklists/SVC-NOPE").status_code == 404
