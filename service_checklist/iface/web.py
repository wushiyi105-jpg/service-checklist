"""FastAPI entry point for service_checklist."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.templating import Jinja2Templates

from service_checklist import __version__
from service_checklist.domain import engine, model, spec, store
from service_checklist.domain.engine import CaseValidationError, GateFailure, ReportMissingError

app = FastAPI(title="办事清单", version=__version__)
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parents[1] / "templates"))
SAMPLE = Path(__file__).resolve().parents[2] / "examples" / "service-checklist-case.json"


def _record(report_id: str) -> dict[str, Any]:
    record = store.get(report_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"unknown report: {report_id}")
    return record


def _status(exc: Exception) -> HTTPException:
    if isinstance(exc, model.ModelConfigError):
        return HTTPException(status_code=503, detail=str(exc))
    if isinstance(exc, model.ModelTimeoutError):
        return HTTPException(status_code=504, detail=str(exc))
    if isinstance(exc, model.ModelHTTPError):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, (model.ModelOutputError, GateFailure)):
        return HTTPException(status_code=502, detail=str(exc))
    if isinstance(exc, CaseValidationError):
        return HTTPException(status_code=422, detail=str(exc))
    return HTTPException(status_code=400, detail=str(exc))


@app.get("/", response_class=HTMLResponse)
def index(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "title": "办事清单",
            "difference": "一次说清材料与路径",
            "model_task": engine.MODEL_TASK,
            "artifact": engine.ARTIFACT_KIND,
            "version": __version__,
            "rule_version": spec.RULE_VERSION,
            "counts": store.counts(),
            "items": store.listing(),
            "report_sections": spec.REPORT_SECTIONS,
        },
    )


@app.post("/intake")
def intake(case: dict[str, Any]) -> dict[str, Any]:
    try:
        return engine.build_draft(case)
    except CaseValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/checklists")
def list_checklists() -> list[dict[str, Any]]:
    return store.listing()


@app.post("/checklists")
def create_checklist(case: dict[str, Any]) -> dict[str, Any]:
    try:
        record = engine.run_report(case)
    except Exception as exc:  # noqa: BLE001
        raise _status(exc) from exc
    return {
        "report_id": record["report_id"],
        "status": record["facts"]["status"],
        "gates": {"passed": record["gates_passed"], "total": record["gates_total"]},
        "report": record["report"],
    }


@app.get("/checklists/{report_id}", response_class=HTMLResponse)
def card(request: Request, report_id: str) -> HTMLResponse:
    record = _record(report_id)
    return templates.TemplateResponse(
        request=request,
        name="card.html",
        context={
            "title": record["title"],
            "record": record,
            "facts": record["facts"],
            "counts": record["counts"],
            "documents": record["facts"]["documents"],
            "steps": record["facts"]["steps"],
            "risks": record["payload"]["risks"],
            "anchors": record["facts"]["anchors"],
            "gates": record["gates"],
            "doc_states": spec.DOC_STATE_LABELS,
            "channel_labels": spec.CHANNEL_LABELS,
            "status_labels": spec.STATUS_LABELS,
            "check_labels": spec.CHECK_LABELS,
        },
    )


@app.get("/docs/{report_id}")
def documents(report_id: str) -> list[dict[str, Any]]:
    record = _record(report_id)
    return record["facts"]["documents"]


@app.get("/steps/{report_id}")
def steps(report_id: str) -> list[dict[str, Any]]:
    record = _record(report_id)
    return record["facts"]["steps"]


@app.get("/page/{report_id}", response_class=PlainTextResponse)
def page(report_id: str) -> str:
    return _record(report_id)["report"]


@app.get("/package/{report_id}", response_class=PlainTextResponse)
def package(report_id: str) -> str:
    return _record(report_id)["package"]


@app.post("/edits")
def edits(payload: dict[str, Any]) -> dict[str, Any]:
    report_id = str(payload.get("report_id", "")).strip()
    body = payload.get("edits") or {}
    if not report_id:
        raise HTTPException(status_code=422, detail="report_id is required")
    try:
        record = engine.apply_edits(report_id, body)
    except ReportMissingError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise _status(exc) from exc
    return {"report_id": record["report_id"], "gates": record["gates"], "status": record["status"]}


@app.post("/confirm")
def confirm(payload: dict[str, Any]) -> dict[str, Any]:
    report_id = str(payload.get("report_id", "")).strip()
    if not report_id:
        raise HTTPException(status_code=422, detail="report_id is required")
    try:
        record = engine.confirm_report(report_id)
    except ReportMissingError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise _status(exc) from exc
    return {"report_id": record["report_id"], "status": record["status"], "proof": record["proof"]}


@app.get("/sample")
def sample() -> dict[str, Any]:
    return json.loads(SAMPLE.read_text(encoding="utf-8"))


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {
        "status": "ok",
        "version": __version__,
        "rules": spec.RULE_VERSION,
        "db": os.environ.get("SERVICE_CHECKLIST_DB", ""),
    }
