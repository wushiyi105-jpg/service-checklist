"""Seed a local SQLite DB for UI screenshots (no network, synthetic model)."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from service_checklist.domain.agent import confirm_agent_report, run_agent_report  # noqa: E402
from service_checklist.domain.ai_settings import save_settings  # noqa: E402
from service_checklist.domain.facts import compute_facts  # noqa: E402
from service_checklist.domain.model import build_payload  # noqa: E402
from tests.fixture_model import build_output  # noqa: E402


def main() -> int:
    os.environ.setdefault("SERVICE_CHECKLIST_DB", str(ROOT / "build" / "ui-smoke.sqlite3"))
    db = Path(os.environ["SERVICE_CHECKLIST_DB"])
    if db.exists():
        db.unlink()
    case = json.loads((ROOT / "examples" / "service-checklist-case.json").read_text(encoding="utf-8"))
    facts = compute_facts(case)
    output = build_output(build_payload(case, facts))
    actions = [
        {"action": "tool", "tool": "checklist_overview", "args": {}, "reason": "先看事项、结论与锚点"},
        {"action": "tool", "tool": "prereq_detail", "args": {}, "reason": "核对前置等待与原因链"},
        {
            "action": "tool",
            "tool": "step_detail",
            "args": {"step_id": "S-05"},
            "reason": "核对审核制证环节日期与时长",
        },
        {"action": "final", "output": output, "reason": "事实已核对，提交终稿"},
    ]
    record = run_agent_report(case, lambda _ctx, _trace: actions.pop(0))
    confirmed = confirm_agent_report(record["report_id"])
    save_settings("https://api.example.com/v1", "demo-model", "sk-demo-2026")
    print(
        json.dumps(
            {"report_id": record["report_id"], "version": confirmed["version"]},
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
