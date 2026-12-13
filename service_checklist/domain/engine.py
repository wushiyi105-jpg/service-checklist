"""Orchestration: facts -> runtime model -> gates -> record."""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from . import facts as facts_mod
from . import gate as gate_mod
from . import model as model_mod
from . import render, spec, store

ARTIFACT_KIND = "事项材料清单与办理路径"
MODEL_TASK = "依据事项和个人条件组织办理路径及一次性材料清单"
EDITABLE_KEYS = ("steps", "documents", "summary")

CaseValidationError = facts_mod.CaseValidationError
canonical_digest = facts_mod.canonical_digest
validate_case = facts_mod.validate_case
load_case = facts_mod.load_case
compute_facts = facts_mod.compute_facts


class ReportMissingError(LookupError):
    """Raised when a report id is unknown."""


class AlreadyConfirmedError(RuntimeError):
    """Raised when a confirmed report is changed again."""


class EditRejectedError(ValueError):
    """Raised when an edit breaks the gates."""


class TamperError(RuntimeError):
    """Raised when stored content no longer matches its proof."""


class GateFailure(RuntimeError):
    """Raised when any gate fails; carries the failure list."""

    def __init__(self, gates: dict[str, Any]) -> None:
        self.gates = gates
        super().__init__(f"gates failed: {gates['failed_codes']}")


def _proof(case_digest: str, report: str, package: str) -> str:
    return hashlib.sha256(f"{case_digest}:{report}:{package}".encode()).hexdigest()


def build_draft(case: dict[str, Any]) -> dict[str, Any]:
    facts = facts_mod.compute_facts(case)
    return {
        "schema_version": spec.SCHEMA_VERSION,
        "case_id": case["case_id"].strip(),
        "status": "model_pending",
        "artifact_kind": ARTIFACT_KIND,
        "model_task": MODEL_TASK,
        "input_sha256": facts["case_digest"],
        "hard_fact_summary": {
            "status": facts["status"],
            "counts": facts["counts"],
            "wait_days": facts["prereq"]["wait_days"],
            "finish_date": facts["timeline"]["finish_date"],
            "anchors": facts["anchors"],
        },
        "notice": "阶段 B：结论、材料与步骤由程序计算，模型只写指引与说明，须过 24 项门禁并人工确认后落库。",
    }


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _render(facts: dict[str, Any], output: dict[str, Any]) -> tuple[str, str, dict[str, Any]]:
    """Render once with empty gates to obtain the 24-label probe, then evaluate."""
    case = facts["case"]
    empty = {"passed": 0, "total": len(spec.CHECK_LABELS), "failures": [], "failed_codes": []}
    probe = render.render_report(case, facts, output, empty)
    gates = gate_mod.evaluate(case, facts, output, probe)
    report = render.render_report(case, facts, output, gates)
    package_obj = render.render_package(case, facts, output, gates)
    package = render.render_package_text(package_obj)
    return report, package, gates


def _record_from(
    case: dict[str, Any],
    facts: dict[str, Any],
    output: dict[str, Any],
    gates: dict[str, Any],
    edits: dict[str, Any] | None = None,
) -> dict[str, Any]:
    report = render.render_report(case, facts, output, gates)
    package_obj = render.render_package(case, facts, output, gates)
    package = render.render_package_text(package_obj)
    digest = facts["case_digest"]
    return {
        "report_id": render.report_id(case, facts),
        "case_id": case["case_id"].strip(),
        "title": case["title"].strip(),
        "input_sha256": digest,
        "version": spec.SCHEMA_VERSION,
        "status": "draft",
        "counts": facts["counts"],
        "gates_passed": gates["passed"],
        "gates_total": gates["total"],
        "gates": gates,
        "payload": output,
        "facts": {**facts, "case": case},
        "report": report,
        "package": package,
        "package_obj": package_obj,
        "proof": _proof(digest, report, package),
        "edits": edits or {},
        "updated_at": now_iso(),
    }


def _write_evidence(record: dict[str, Any], root: Path) -> None:
    """Write with LF so local bytes equal Linux CI bytes."""
    root.mkdir(parents=True, exist_ok=True)
    (root / "report.md").write_text(record["report"], encoding="utf-8", newline="\n")
    (root / "package.txt").write_text(record["package"], encoding="utf-8", newline="\n")
    (root / "summary.json").write_text(
        json.dumps(
            {
                "report_id": record["report_id"],
                "case_id": record["case_id"],
                "counts": record["counts"],
                "gates": {"passed": record["gates_passed"], "total": record["gates_total"]},
                "anchors": record["facts"]["anchors"],
                "proof": record["proof"],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
        newline="\n",
    )


def run_report(case: dict[str, Any], runner: Any | None = None) -> dict[str, Any]:
    facts_mod.validate_case(case)
    facts = facts_mod.compute_facts(case)
    messages = model_mod.build_messages(case, facts)
    if runner is None:
        output = model_mod.call_model(messages, facts)
    else:
        output = runner(messages, facts)
    probe = _record_from(case, facts, output, {"passed": 0, "total": len(spec.CHECK_LABELS), "failures": [], "failed_codes": []})
    gates = gate_mod.evaluate(case, facts, output, probe["report"])
    if gates["failures"]:
        raise GateFailure(gates)
    record = _record_from(case, facts, output, gates)
    store.save(record, "draft")
    evidence_root = os.environ.get("SERVICE_CHECKLIST_SYNTHETIC_EVIDENCE", "").strip()
    if evidence_root:
        _write_evidence(record, Path(evidence_root))
    return record


def _apply(facts: dict[str, Any], output: dict[str, Any], edits: dict[str, Any]) -> dict[str, Any]:
    merged = json.loads(json.dumps(output))
    guides = edits.get("steps") or {}
    if guides:
        known = {row["step_id"] for row in merged["steps"]}
        for step_id, text_value in guides.items():
            if step_id not in known:
                raise EditRejectedError(f"unknown step_id: {step_id}")
            if not isinstance(text_value, str) or not text_value.strip():
                raise EditRejectedError(f"guide for {step_id} must be non-empty text")
            for row in merged["steps"]:
                if row["step_id"] == step_id:
                    row["guide"] = text_value.strip()
    how_tos = edits.get("documents") or {}
    if how_tos:
        known_docs = {row["doc_id"] for row in merged["documents"]}
        for doc_id, text_value in how_tos.items():
            if doc_id not in known_docs:
                raise EditRejectedError(f"unknown doc_id: {doc_id}")
            if not isinstance(text_value, str) or not text_value.strip():
                raise EditRejectedError(f"how_to for {doc_id} must be non-empty text")
            for row in merged["documents"]:
                if row["doc_id"] == doc_id:
                    row["how_to"] = text_value.strip()
    summary = edits.get("summary")
    if summary is not None:
        if not isinstance(summary, str) or not summary.strip():
            raise EditRejectedError("summary must be non-empty text")
        merged["summary"] = summary.strip()
    return merged


def apply_edits(report_id: str, edits: dict[str, Any]) -> dict[str, Any]:
    unknown = set(edits) - set(EDITABLE_KEYS)
    if unknown:
        raise EditRejectedError(f"unsupported edit keys: {sorted(unknown)}")
    record = store.get(report_id)
    if record is None:
        raise ReportMissingError(f"unknown report: {report_id}")
    if record["status"] == "confirmed":
        raise AlreadyConfirmedError(f"report {report_id} is already confirmed")

    case = record["facts"]["case"]
    facts = facts_mod.compute_facts(case)
    merged = _apply(facts, record["payload"], edits)
    probe = _record_from(case, facts, merged, {"passed": 0, "total": len(spec.CHECK_LABELS), "failures": [], "failed_codes": []})
    gates = gate_mod.evaluate(case, facts, merged, probe["report"])
    if gates["failures"]:
        raise GateFailure(gates)
    updated = _record_from(case, facts, merged, gates, edits)
    store.save(updated, "edit")
    return updated


def confirm_report(report_id: str) -> dict[str, Any]:
    record = store.get(report_id)
    if record is None:
        raise ReportMissingError(f"unknown report: {report_id}")
    if record["status"] == "confirmed":
        raise AlreadyConfirmedError(f"report {report_id} is already confirmed")
    expected = _proof(record["input_sha256"], record["report"], record["package"])
    if expected != record["proof"]:
        raise TamperError(f"report {report_id} content no longer matches its proof")
    if record["gates_passed"] != record["gates_total"]:
        raise GateFailure(record["gates"])
    record["status"] = "confirmed"
    store.save(record, "confirm")
    return record
