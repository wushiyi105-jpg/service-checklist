"""Synthetic evidence: two deterministic runs, one gate failure, one config miss."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
os.chdir(REPO)

from service_checklist.domain import engine  # noqa: E402
from service_checklist.domain import facts as facts_mod  # noqa: E402
from service_checklist.domain import model as model_mod  # noqa: E402
from tests.fixture_model import StubModel, build_output  # noqa: E402

CASE_PATH = REPO / "examples" / "service-checklist-case.json"
BUILD = REPO / "build"


def broken_runner(messages: list[dict[str, str]], facts: dict) -> dict:
    payload = json.loads(messages[1]["content"].split("\n", 1)[1])
    output = build_output(payload)
    output["status"] = "ready"
    return output


def main() -> int:
    BUILD.mkdir(parents=True, exist_ok=True)
    evidence = BUILD / "evidence"
    os.environ["SERVICE_CHECKLIST_DB"] = str(BUILD / "ci.sqlite3")
    os.environ["SERVICE_CHECKLIST_SYNTHETIC_EVIDENCE"] = str(evidence)
    case = facts_mod.load_case(CASE_PATH)

    with StubModel() as stub:
        for key, value in (
            ("SERVICE_CHECKLIST_MODEL_URL", stub.base_url),
            ("SERVICE_CHECKLIST_MODEL_API_KEY", "synthetic-key"),
            ("SERVICE_CHECKLIST_MODEL_NAME", "synthetic-model"),
            ("SERVICE_CHECKLIST_MODEL_TIMEOUT", "10"),
        ):
            os.environ[key] = value
        first = engine.run_report(case)
        second = engine.run_report(case)
        requests = len(stub.requests)
        gate_failure: list[str] = []
        try:
            engine.run_report(case, broken_runner)
        except engine.GateFailure as error:
            gate_failure = list(error.gates["failed_codes"])

    (BUILD / "sheet.md").write_text(first["report"], encoding="utf-8", newline="\n")
    (BUILD / "package.txt").write_text(first["package"], encoding="utf-8", newline="\n")
    (BUILD / "draft.json").write_text(
        json.dumps(engine.build_draft(case), ensure_ascii=False, indent=2),
        encoding="utf-8",
        newline="\n",
    )

    for key in (
        "SERVICE_CHECKLIST_MODEL_URL",
        "SERVICE_CHECKLIST_MODEL_API_KEY",
        "SERVICE_CHECKLIST_MODEL_NAME",
    ):
        os.environ.pop(key, None)
    missing_config = ""
    try:
        engine.run_report(case)
    except model_mod.ModelConfigError as error:
        missing_config = type(error).__name__

    summary = {
        "report_id": first["report_id"],
        "counts": first["counts"],
        "status": first["facts"]["status"],
        "wait_days": first["facts"]["prereq"]["wait_days"],
        "resubmit_due": first["facts"]["timeline"]["finish_date"],
        "anchors": first["facts"]["anchors"],
        "gates": {"passed": first["gates_passed"], "total": first["gates_total"]},
        "report_bytes": len(first["report"].encode("utf-8")),
        "package_bytes": len(first["package"].encode("utf-8")),
        "deterministic": first["report"] == second["report"] and first["proof"] == second["proof"],
        "gate_failure": gate_failure,
        "missing_config": missing_config,
        "http_requests": requests,
    }
    (BUILD / "ci-summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
        newline="\n",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
