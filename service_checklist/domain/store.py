"""SQLite persistence for service-checklist reports."""
from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS service_checklists (
    report_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    title TEXT NOT NULL,
    status TEXT NOT NULL,
    version TEXT NOT NULL,
    gates_passed INTEGER NOT NULL,
    gates_total INTEGER NOT NULL,
    payload TEXT NOT NULL,
    facts TEXT NOT NULL,
    report TEXT NOT NULL,
    package TEXT NOT NULL,
    proof TEXT NOT NULL,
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


def connect() -> sqlite3.Connection:
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    return conn


def save(record: dict[str, Any], action: str) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO service_checklists (report_id, case_id, title, status, version, gates_passed,"
            " gates_total, payload, facts, report, package, proof, updated_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)"
            " ON CONFLICT(report_id) DO UPDATE SET status=excluded.status, payload=excluded.payload,"
            " facts=excluded.facts, report=excluded.report, package=excluded.package,"
            " proof=excluded.proof, gates_passed=excluded.gates_passed, updated_at=excluded.updated_at",
            (
                record["report_id"],
                record["case_id"],
                record["title"],
                record["status"],
                record["version"],
                record["gates_passed"],
                record["gates_total"],
                json.dumps(record["payload"], ensure_ascii=False),
                json.dumps(record["facts"], ensure_ascii=False),
                record["report"],
                record["package"],
                record["proof"],
                record["updated_at"],
            ),
        )
        conn.execute(
            "INSERT INTO service_checklist_history (report_id, action, at) VALUES (?,?,?)",
            (record["report_id"], action, record["updated_at"]),
        )


def get(report_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT report_id, case_id, title, status, version, gates_passed, gates_total,"
            " payload, facts, report, package, proof, updated_at FROM service_checklists"
            " WHERE report_id = ?",
            (report_id,),
        ).fetchone()
    if row is None:
        return None
    keys = (
        "report_id", "case_id", "title", "status", "version", "gates_passed", "gates_total",
        "payload", "facts", "report", "package", "proof", "updated_at",
    )
    record = dict(zip(keys, row, strict=True))
    record["payload"] = json.loads(record["payload"])
    record["facts"] = json.loads(record["facts"])
    # 由 facts 还原派生字段，避免调用方再查一次库或漏字段。
    record["input_sha256"] = record["facts"].get("case_digest", "")
    record["counts"] = record["facts"].get("counts", {})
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
