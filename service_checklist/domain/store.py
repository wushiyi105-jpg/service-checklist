"""SQLite persistence for service-checklist reports."""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS service_checklists (
    report_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    title TEXT NOT NULL,
    status TEXT NOT NULL,
    version TEXT NOT NULL,
    input_sha256 TEXT NOT NULL DEFAULT '',
    gates_passed INTEGER NOT NULL,
    gates_total INTEGER NOT NULL,
    payload TEXT NOT NULL,
    facts TEXT NOT NULL,
    gates TEXT NOT NULL DEFAULT '{}',
    report TEXT NOT NULL,
    package TEXT NOT NULL,
    proof TEXT NOT NULL,
    edits TEXT NOT NULL DEFAULT '{}',
    agent_plan TEXT NOT NULL DEFAULT '[]',
    plan_sha256 TEXT NOT NULL DEFAULT '',
    final_sha256 TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS service_checklist_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    report_id TEXT NOT NULL,
    action TEXT NOT NULL,
    at TEXT NOT NULL
);
"""


def _db_path() -> Path:
    raw = os.environ.get("SERVICE_CHECKLIST_DB", "").strip()
    if raw:
        return Path(raw)
    return Path.home() / ".service_checklist" / "reports.db"


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(service_checklists)")}
    for name, ddl in (
        ("input_sha256", "TEXT NOT NULL DEFAULT ''"),
        ("gates", "TEXT NOT NULL DEFAULT '{}'"),
        ("edits", "TEXT NOT NULL DEFAULT '{}'"),
        ("agent_plan", "TEXT NOT NULL DEFAULT '[]'"),
        ("plan_sha256", "TEXT NOT NULL DEFAULT ''"),
        ("final_sha256", "TEXT NOT NULL DEFAULT ''"),
    ):
        if name not in columns:
            conn.execute(f"ALTER TABLE service_checklists ADD COLUMN {name} {ddl}")
    return conn


def save(record: dict[str, Any], action: str) -> None:
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO service_checklists (
                report_id, case_id, title, status, version, input_sha256, gates_passed,
                gates_total, payload, facts, gates, report, package, proof, edits,
                agent_plan, plan_sha256, final_sha256, updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(report_id) DO UPDATE SET
                status=excluded.status, version=excluded.version,
                input_sha256=excluded.input_sha256,
                gates_passed=excluded.gates_passed, gates_total=excluded.gates_total,
                payload=excluded.payload, facts=excluded.facts, gates=excluded.gates,
                report=excluded.report, package=excluded.package, proof=excluded.proof,
                edits=excluded.edits, agent_plan=excluded.agent_plan,
                plan_sha256=excluded.plan_sha256, final_sha256=excluded.final_sha256,
                updated_at=excluded.updated_at
            """,
            (
                record["report_id"],
                record["case_id"],
                record["title"],
                record["status"],
                record["version"],
                record.get("input_sha256", ""),
                record["gates_passed"],
                record["gates_total"],
                json.dumps(record["payload"], ensure_ascii=False),
                json.dumps(record["facts"], ensure_ascii=False),
                json.dumps(record.get("gates", {}), ensure_ascii=False),
                record["report"],
                record["package"],
                record["proof"],
                json.dumps(record.get("edits", {}), ensure_ascii=False),
                json.dumps(record.get("agent_plan", []), ensure_ascii=False),
                record.get("plan_sha256", ""),
                record.get("final_sha256", ""),
                record["updated_at"],
            ),
        )
        conn.execute(
            "INSERT INTO service_checklist_history (report_id, action, at) VALUES (?,?,?)",
            (record["report_id"], action, _now()),
        )


def get(report_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM service_checklists WHERE report_id = ?", (report_id,)
        ).fetchone()
    if row is None:
        return None
    record = {
        "report_id": row["report_id"],
        "case_id": row["case_id"],
        "title": row["title"],
        "status": row["status"],
        "version": row["version"],
        "input_sha256": row["input_sha256"] or "",
        "gates_passed": row["gates_passed"],
        "gates_total": row["gates_total"],
        "payload": json.loads(row["payload"]),
        "facts": json.loads(row["facts"]),
        "gates": json.loads(row["gates"] or "{}"),
        "report": row["report"],
        "package": row["package"],
        "proof": row["proof"],
        "edits": json.loads(row["edits"] or "{}"),
        "agent_plan": json.loads(row["agent_plan"] or "[]"),
        "plan_sha256": row["plan_sha256"] or "",
        "final_sha256": row["final_sha256"] or "",
        "updated_at": row["updated_at"],
    }
    # 由 facts 还原派生字段，避免调用方再查一次库或漏字段。
    record["input_sha256"] = record["input_sha256"] or record["facts"].get("case_digest", "")
    record["counts"] = record["facts"].get("counts", {})
    if not record["gates"]:
        record["gates"] = {
            "passed": record["gates_passed"],
            "total": record["gates_total"],
            "failures": [],
            "failed_codes": [],
        }
    return record


def listing(limit: int = 20) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT report_id, title, status, gates_passed, gates_total, updated_at"
            " FROM service_checklists ORDER BY updated_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    keys = ("report_id", "title", "status", "gates_passed", "gates_total", "updated_at")
    return [dict(zip(keys, row, strict=True)) for row in rows]


def counts() -> dict[str, int]:
    with connect() as conn:
        total = conn.execute("SELECT COUNT(*) FROM service_checklists").fetchone()[0]
        confirmed = conn.execute(
            "SELECT COUNT(*) FROM service_checklists WHERE status = 'confirmed'"
        ).fetchone()[0]
        passed = conn.execute("SELECT COALESCE(SUM(gates_passed), 0) FROM service_checklists").fetchone()[0]
    return {"reports": total, "confirmed": confirmed, "gates_passed": passed}


def history(report_id: str) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT action, at FROM service_checklist_history WHERE report_id = ? ORDER BY id",
            (report_id,),
        ).fetchall()
    return [{"action": action, "at": at} for action, at in rows]


def agent_stats() -> dict[str, Any]:
    with connect() as conn:
        runs = conn.execute(
            "SELECT COUNT(*) FROM service_checklist_history WHERE action = 'agent_run'"
        ).fetchone()[0]
        confirms = conn.execute(
            "SELECT COUNT(*) FROM service_checklist_history WHERE action = 'agent_confirm'"
        ).fetchone()[0]
        plans = conn.execute(
            "SELECT agent_plan FROM service_checklists WHERE agent_plan != '[]'"
        ).fetchall()
    tool_calls = 0
    for row in plans:
        try:
            trace = json.loads(row["agent_plan"] or "[]")
        except json.JSONDecodeError:
            continue
        tool_calls += sum(1 for item in trace if item.get("action") == "tool")
    return {"agent_runs": runs, "agent_confirms": confirms, "tool_calls": tool_calls}
