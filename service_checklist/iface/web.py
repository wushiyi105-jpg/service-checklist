"""FastAPI entry point for service_checklist."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.templating import Jinja2Templates

from service_checklist import __version__
from service_checklist.domain import agent, ai_settings, engine, model, spec, store
from service_checklist.domain import facts as facts_mod
from service_checklist.domain.engine import CaseValidationError, GateFailure, ReportMissingError
from service_checklist.domain.plan import PlanError, PlanStepLimitError
from service_checklist.domain.tools import ToolRegistry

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
    if isinstance(exc, (agent.AgentTamperError, agent.AgentReplayError)):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, (PlanError, PlanStepLimitError, CaseValidationError)):
        return HTTPException(status_code=422, detail=str(exc))
    return HTTPException(status_code=400, detail=str(exc))


def _sample_case() -> dict[str, Any]:
    return json.loads(SAMPLE.read_text(encoding="utf-8"))


def _latest() -> dict[str, Any] | None:
    rows = store.listing(1)
    return store.get(rows[0]["report_id"]) if rows else None


def _detail_context(request: Request, record: dict[str, Any]) -> dict[str, Any]:
    return {
        "request": request,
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
        "agent_plan": record.get("agent_plan", []),
        "plan_sha256": record.get("plan_sha256", ""),
        "final_sha256": record.get("final_sha256", ""),
    }


@app.get("/", response_class=HTMLResponse)
def index(request: Request) -> HTMLResponse:
    latest = _latest()
    sample = facts_mod.compute_facts(_sample_case())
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
            "agent_stats": store.agent_stats(),
            "items": store.listing(6),
            "latest": latest,
            "sample": sample,
            "report_sections": spec.REPORT_SECTIONS,
            "doc_states": spec.DOC_STATE_LABELS,
            "channel_labels": spec.CHANNEL_LABELS,
            "status_labels": spec.STATUS_LABELS,
        },
    )


@app.get("/workbench", response_class=HTMLResponse)
def workbench(request: Request) -> HTMLResponse:
    sample_case = _sample_case()
    sample = facts_mod.compute_facts(sample_case)
    latest = _latest()
    return templates.TemplateResponse(
        request=request,
        name="workbench.html",
        context={
            "title": "工作台",
            "sample": sample,
            "case": sample_case,
            "latest": latest,
            "counts": store.counts(),
            "agent_stats": store.agent_stats(),
            "doc_states": spec.DOC_STATE_LABELS,
            "channel_labels": spec.CHANNEL_LABELS,
            "status_labels": spec.STATUS_LABELS,
        },
    )


@app.get("/reports/page", response_class=HTMLResponse)
def reports_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request=request,
        name="reports.html",
        context={"title": "核对单台账", "items": store.listing(50), "counts": store.counts()},
    )


@app.get("/intake/page", response_class=HTMLResponse)
def intake_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request=request,
        name="intake.html",
        context={"title": "录入办事条件", "sample": SAMPLE.read_text(encoding="utf-8")},
    )


@app.get("/agent/page", response_class=HTMLResponse)
def agent_page(request: Request, report_id: str = Query(default="")) -> HTMLResponse:
    record = store.get(report_id) if report_id else _latest()
    facts = record["facts"] if record else facts_mod.full_facts(_sample_case())
    registry = ToolRegistry(facts)
    return templates.TemplateResponse(
        request=request,
        name="agent.html",
        context={
            "title": "Agent 工作区",
            "tools": registry.describe(),
            "tool_step_limit": 5,
            "record": record,
            "agent_stats": store.agent_stats(),
            "settings": ai_settings.settings_view(),
        },
    )


@app.get("/about", response_class=HTMLResponse)
def about(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request=request,
        name="about.html",
        context={
            "title": "能力与边界",
            "version": __version__,
            "rule_version": spec.RULE_VERSION,
            "sections": spec.REPORT_SECTIONS,
            "checks": spec.CHECK_LABELS,
            "rules": spec.RULES,
        },
    )


@app.get("/page", response_class=HTMLResponse)
def detail_page(request: Request, report_id: str = Query(default="")) -> HTMLResponse:
    record = _record(report_id) if report_id else _latest()
    if record is None:
        raise HTTPException(status_code=404, detail="no report yet")
    return templates.TemplateResponse(request=request, name="detail.html", context=_detail_context(request, record))


@app.get("/settings/page", response_class=HTMLResponse)
def settings_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request=request,
        name="settings.html",
        context={"title": "模型与密钥设置", "settings": ai_settings.settings_view()},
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


@app.get("/runs")
def runs() -> list[dict[str, Any]]:
    return store.listing(50)


@app.get("/checklists/{report_id}", response_class=HTMLResponse)
def card(request: Request, report_id: str) -> HTMLResponse:
    record = _record(report_id)
    return templates.TemplateResponse(request=request, name="detail.html", context=_detail_context(request, record))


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


@app.post("/agent/run")
def agent_run(payload: dict[str, Any] | None = None) -> dict[str, Any]:
    case = (payload or {}).get("case") or _sample_case()
    try:
        record = agent.run_agent_report(case)
    except Exception as exc:  # noqa: BLE001
        raise _status(exc) from exc
    return {
        "report_id": record["report_id"],
        "status": record["status"],
        "version": record["version"],
        "gates": {"passed": record["gates_passed"], "total": record["gates_total"]},
        "plan_sha256": record["plan_sha256"],
        "final_sha256": record["final_sha256"],
        "agent_summary": record["agent_summary"],
    }


@app.get("/api/agent")
def api_agent(report_id: str = Query(default="")) -> dict[str, Any]:
    record = store.get(report_id) if report_id else _latest()
    if record is None:
        raise HTTPException(status_code=404, detail="no agent report")
    if not record.get("agent_plan"):
        raise HTTPException(status_code=409, detail="latest record has no agent plan")
    return {
        "report_id": record["report_id"],
        "status": record["status"],
        "version": record["version"],
        "agent_summary": record["agent_summary"] if "agent_summary" in record else {
            "step_count": len(record["agent_plan"]),
            "tool_calls": sum(1 for row in record["agent_plan"] if row["action"] == "tool"),
        },
        "plan_sha256": record["plan_sha256"],
        "final_sha256": record["final_sha256"],
        "gates": record["gates"],
        "plan": record["agent_plan"],
    }


@app.post("/agent/confirm")
def agent_confirm(payload: dict[str, Any]) -> dict[str, Any]:
    report_id = str(payload.get("report_id", "")).strip()
    if not report_id:
        raise HTTPException(status_code=422, detail="report_id is required")
    try:
        record = agent.confirm_agent_report(report_id)
    except ReportMissingError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise _status(exc) from exc
    return {"report_id": record["report_id"], "status": record["status"], "version": record["version"]}


@app.get("/settings")
def get_settings() -> dict[str, Any]:
    return ai_settings.settings_view()


@app.post("/settings")
def post_settings(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        return ai_settings.save_settings(
            str(payload.get("base_url", "")),
            str(payload.get("model", "")),
            str(payload.get("api_key", "")),
        )
    except Exception as exc:  # noqa: BLE001
        raise _status(exc) from exc


@app.delete("/settings")
def delete_settings() -> dict[str, Any]:
    return ai_settings.clear_key()


@app.post("/settings/probe")
def settings_probe() -> dict[str, Any]:
    return ai_settings.probe_saved()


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
