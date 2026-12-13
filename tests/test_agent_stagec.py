"""Stage C tests: tools, tool-or-final plan, Agent replay, BYOK and page contract."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.routing import APIRoute

from service_checklist.domain import agent, ai_settings, model, store
from service_checklist.domain.facts import full_facts
from service_checklist.domain.plan import PlanError, PlanStepLimitError, run_agent_plan
from service_checklist.domain.tools import ToolArgumentError, ToolRegistry
from service_checklist.iface.web import app
from tests.fixture_model import StubModel, build_output


def _payload(case: dict[str, Any]) -> dict[str, Any]:
    facts = full_facts(case)
    return model.build_payload(case, facts)


def _final(case: dict[str, Any]) -> dict[str, Any]:
    return build_output(_payload(case))


def test_seven_tools_and_stable_overview(sample_case: dict[str, Any]) -> None:
    facts = full_facts(sample_case)
    registry = ToolRegistry(facts)
    tools = registry.describe()
    assert len(tools) == 7
    assert {row["name"] for row in tools} == {
        "checklist_overview", "matter_detail", "document_detail", "step_detail",
        "prereq_detail", "rule_detail", "candidate_docs",
    }
    first = registry.call("checklist_overview")
    second = registry.call("checklist_overview")
    assert first["observation"] == second["observation"]
    assert first["observation_sha256"] == second["observation_sha256"]
    assert first["observation"]["counts"]["doc_total"] == 8


def test_tool_argument_whitelist(sample_case: dict[str, Any]) -> None:
    registry = ToolRegistry(full_facts(sample_case))
    with pytest.raises(Exception) as exc:
        registry.call("document_detail", {"doc_id": "D-03", "extra": 1})
    assert "takes parameters" in str(exc.value)
    with pytest.raises(ToolArgumentError, match="unknown doc_id"):
        registry.call("document_detail", {"doc_id": "D-99"})


def test_final_before_any_tool_rejected(sample_case: dict[str, Any]) -> None:
    facts = full_facts(sample_case)
    with pytest.raises(PlanError, match="before any successful tool"):
        run_agent_plan(facts, facts["sources"], lambda _ctx, _trace: {
            "action": "final", "output": _final(sample_case), "reason": "直接终稿",
        })


def test_final_requires_two_distinct_tools(sample_case: dict[str, Any]) -> None:
    facts = full_facts(sample_case)
    calls = {"n": 0}

    def decide(_ctx: dict[str, Any], _trace: list[dict[str, Any]]) -> dict[str, Any]:
        calls["n"] += 1
        if calls["n"] <= 2:
            return {"action": "tool", "tool": "checklist_overview", "args": {}, "reason": "重复总览"}
        return {"action": "final", "output": _final(sample_case), "reason": "终稿"}

    with pytest.raises(PlanError, match="two distinct"):
        run_agent_plan(facts, facts["sources"], decide)


def test_step_limit(sample_case: dict[str, Any]) -> None:
    facts = full_facts(sample_case)
    with pytest.raises(PlanStepLimitError):
        run_agent_plan(facts, facts["sources"], lambda _ctx, _trace: {
            "action": "tool", "tool": "checklist_overview", "args": {}, "reason": "继续查",
        })


def test_agent_run_and_confirm(sample_case: dict[str, Any], stub_model: StubModel) -> None:
    record = agent.run_agent_report(sample_case)
    assert record["status"] == "model_validated"
    assert record["gates_passed"] == 24
    assert record["agent_summary"] == {"step_count": 4, "tool_calls": 3}
    assert record["plan_sha256"] and record["final_sha256"]
    confirmed = agent.confirm_agent_report(record["report_id"])
    assert confirmed["status"] == "confirmed"
    assert int(confirmed["version"]) == 2


def test_agent_payload_tamper(sample_case: dict[str, Any], stub_model: StubModel) -> None:
    record = agent.run_agent_report(sample_case)
    stored = store.get(record["report_id"])
    assert stored is not None
    stored["payload"]["summary"] = stored["payload"]["summary"] + "被篡改了一句。"
    store.save(stored, "edit")
    with pytest.raises(agent.AgentTamperError):
        agent.confirm_agent_report(record["report_id"])


def test_observation_replay(sample_case: dict[str, Any], stub_model: StubModel) -> None:
    record = agent.run_agent_report(sample_case)
    stored = store.get(record["report_id"])
    assert stored is not None
    plan = stored["agent_plan"]
    plan[0]["observation"]["counts"]["doc_total"] = 99
    stored["plan_sha256"] = agent._sha(plan)
    stored["proof"] = agent._sha({
        "plan": stored["plan_sha256"],
        "final": stored["final_sha256"],
        "facts": stored["facts"],
    })
    store.save(stored, "edit")
    with pytest.raises(agent.AgentReplayError):
        agent.confirm_agent_report(record["report_id"])


def test_byok_encrypt_mask_and_clear(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SERVICE_CHECKLIST_DB", str(tmp_path / "settings.sqlite3"))
    saved = ai_settings.save_settings("https://api.example.com/v1", "demo-model", "sk-secret-abcd")
    assert saved["key_masked"] == "****abcd"
    with ai_settings._connect() as conn:
        raw = conn.execute("SELECT api_key FROM service_settings WHERE id = 1").fetchone()[0]
    assert "sk-secret-abcd" not in raw
    cleared = ai_settings.clear_key()
    assert cleared["key_masked"] == ""


def test_eight_pages_and_route_contract(sample_case: dict[str, Any], stub_model: StubModel, store_db: Path) -> None:
    from fastapi.testclient import TestClient

    record = agent.run_agent_report(sample_case)
    client = TestClient(app)
    pages = ["/", "/workbench", "/reports/page", "/intake/page", "/agent/page", "/settings/page", "/about"]
    for path in pages:
        response = client.get(path)
        assert response.status_code == 200, path
    assert client.get(f"/page?report_id={record['report_id']}").status_code == 200
    custom = [
        route for route in app.routes
        if isinstance(route, APIRoute) and route.path not in {"/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc"}
    ]
    assert len(custom) == 26
    assert len({route.path for route in custom}) == 23
