# Service Checklist

Give a public-service matter and the applicant's real conditions, and get **whether it can be done, what is missing, how to proceed and when it finishes**, written as a one-off checklist: what to bring, where to go, and when the certificate is ready.

This repository is the 40th standalone project in the `next40-20261210` batch; it is not a generic chat shell.

## Stage

Stage C: the runtime model takes part in the core task while the program owns every hard decision. The Agent first queries read-only tools, then submits the eight-section final answer. Current version 0.3.0 (Stage B baseline 0.2.0).

- Program computes the four-state verdict (`ready` / `needs_docs` / `needs_prereq` / `not_eligible`), per-document states, gap ids, prerequisite waiting, step dates, timeline and fee, and the digit whitelist.
- Agent gathers evidence through seven read-only tools (`checklist_overview`, `matter_detail`, `document_detail`, `step_detail`, `prereq_detail`, `rule_detail`, `candidate_docs`), at most 5 steps, and at least two distinct tools before final.
- Model writes per-step guidance, document sourcing notes, risks and summary; all must echo the program's facts and pass 24 gates.
- Confirmation replays every tool observation sha256 plus plan/final digests; any mismatch is rejected.
- Missing model, timeout, invalid output or a failed gate fails explicitly and never reaches the store.

## Model task

> Organise the service path and the one-off material list from the matter and the applicant's conditions

Artifact: an eight-section checklist (Markdown) plus a machine package.

## Quick start

```bash
python -m venv .venv
. .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

python -m service_checklist intake --input examples/service-checklist-case.json --out draft.json
python -m service_checklist run --input examples/service-checklist-case.json
python -m service_checklist show SVC-XXXXXXXXXXXX
uvicorn service_checklist.iface.web:app --reload
```

Runtime model configuration (see `.env.example`): `SERVICE_CHECKLIST_MODEL_BASE_URL`,
`SERVICE_CHECKLIST_MODEL_API_KEY`, `SERVICE_CHECKLIST_MODEL_NAME`, `SERVICE_CHECKLIST_MODEL_TIMEOUT`,
`SERVICE_CHECKLIST_DB`. The legacy `SERVICE_CHECKLIST_MODEL_URL` (full `/chat/completions` URL) still works.

## Stage C tool chain

| Tool | Parameter | Returns |
| --- | --- | --- |
| `checklist_overview` | none | Matter, applicant, verdict, four document counts, step count, prerequisite wait, expected finish, five anchors |
| `matter_detail` | none | Matter name, category, region, authority, online support and fee basis |
| `document_detail` | `doc_id` | Document name, level, state, note and source |
| `step_detail` | `step_id` | Step stage, channel, owner, date and duration |
| `prereq_detail` | none | Whether the prerequisite is met, wait days, items, earliest date and rules |
| `rule_detail` | `rule_id` | Rule id, name, effect and whether it fired |
| `candidate_docs` | none | All document states, gaps, all steps and reason chain for the model to check |

The planner accepts only `tool` and `final`; at most 5 steps; at least two distinct tools before final; final must pass 24 gates. Confirmation recomputes every observation sha256 and the plan/final/facts proofs.

## Hard facts

- 8 document templates trimmed by the applicant's conditions; gaps keep stable ids `D-01…D-08`.
- 9 rules: local hukou, age, 12 months of residence registration, 12 months of social insurance, duplicate application, lease with 6 months remaining, photo receipt within 30 days, channel, first-issue fee waiver.
- Prerequisite waiting = shortage months × 30 days; the finish date is derived step by step.
- 6 steps: online booking, window submission, photo capture, payment, review (10 days), collection (3 days).

The verdict priority: any blocker -> `not_eligible`; unmet prerequisite -> `needs_prereq`; any document gap -> `needs_docs`; otherwise `ready`. Dates use whole natural days; money uses integer cents.

## CLI

| Command | Purpose |
| --- | --- |
| `intake` | Validate input and print the program summary only |
| `run` | Call the model, run 24 gates, persist |
| `show` / `export` | Print the checklist; export `report.md` and `package.txt` |
| `revise` | Edit only `steps` / `documents` / `risks` / `summary`; re-gate |
| `confirm` | Verify the proof hash, then lock |
| `history` / `doctor` | Audit trail; version, database, sample, model config |

Exit codes: `2` input / `3` missing model config / `4` timeout / `5` invalid output / `6` edit rejected / `7` unknown report / `8` already confirmed / `9` gate failure / `10` HTTP failure.

## Web

Eight pages: `/`, `/workbench`, `/reports/page`, `/intake/page`, `/agent/page`, `/page?report_id=`, `/settings/page`, `/about`.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/` | Home: checklist count, confirmed count, gate total, Agent runs / tool calls, latest checklist |
| GET | `/workbench` | Workbench: documents, gaps, steps and prerequisite wait on one screen |
| POST | `/intake` | Program fact summary |
| GET/POST | `/checklists` | Latest records / generate a checklist |
| GET | `/checklists/{report_id}` | Checklist card |
| GET | `/reports/page` | Report ledger page |
| GET | `/page?report_id=` | Full checklist page |
| GET | `/page/{report_id}` | Checklist Markdown as plain text |
| GET | `/package/{report_id}` | Machine package as plain text |
| POST | `/edits` | Edit steps, document notes, risks or summary |
| POST | `/confirm` | Confirm and lock (Stage B path) |
| POST | `/agent/run` | Run the Agent and persist the Agent record |
| GET | `/api/agent` | Agent status, tool count, latest record |
| POST | `/agent/confirm` | Replay tools and digests, then confirm |
| GET | `/runs` | Run stats and latest records |
| GET/POST/DELETE | `/settings` | BYOK read / save / clear |
| POST | `/settings/probe` | Connectivity probe, one minimal request |
| GET | `/settings/page` | Model settings page |
| GET | `/about` | Capabilities and boundaries |
| GET | `/sample` | Sample case |
| GET | `/healthz` | Health check |

## Configuration

| Variable | Required | Note |
| --- | --- | --- |
| `SERVICE_CHECKLIST_MODEL_BASE_URL` | yes | OpenAI-compatible base, without `/chat/completions` |
| `SERVICE_CHECKLIST_MODEL_API_KEY` | yes | Runtime key; never commit or persist in reports |
| `SERVICE_CHECKLIST_MODEL_NAME` | yes | Model name |
| `SERVICE_CHECKLIST_MODEL_TIMEOUT` | no | Seconds, default 60 |
| `SERVICE_CHECKLIST_DB` | no | SQLite path, default `~/.service_checklist/reports.db` |

BYOK settings live in a single-row local SQLite table; the key is encrypted with a SHA-256-derived key + XOR + Base64 and masked on the page; clearing deletes it.

## Gates (24)

- G1 fact echo (5): document count, gap/waived counts, step count, prerequisite wait days, expected finish date.
- G2 verdict coverage (4): verdict matches the program, gap ids complete and unique, step order and offsets match the program, dates consistent.
- G3 documents (4): gap note 24–110 chars, names a place, contains an action verb, digits within the whitelist.
- G4 guidance (3): step guidance 40–140 chars, contains action and channel words, no outcome promise.
- G5 risks (4): 2–4 items, valid level, prerequisite waits must be flagged, digits within the whitelist.
- G6 summary (2): 120–400 chars, contains all five anchors.
- G7 structure (2): eight sections complete and ordered, document/step table row counts match.

Model edits re-run the same gates; a failed gate never reaches the store.

## Sample result

`examples/service-checklist-case.json`: Shenzhen residence-permit first issue, synthetic applicant Lin Xiao.

- Verdict `needs_prereq`; reasons R-RES-01 (8 months of residence registration) / R-PHOTO-01 (photo receipt older than 45 days).
- 8 documents: ready 1 (D-01), gaps 4 (D-02, D-03, D-05, D-06), waived 1 (D-04), not applicable 2 (D-07, D-08).
- 6 steps, prerequisite wait 120 days, base date 2027-04-11, expected finish 2027-04-25, fee 0.00.
- 24/24 gates, report 5692 bytes, package 4428 bytes, `report_id=SVC-C5F2955D48DC`.

## Tests and evidence

```bash
ruff check .
python -m compileall -q service_checklist tests scripts
pytest -q --junitxml=junit.xml
python scripts/ci_evidence.py
python scripts/agent_evidence.py --out build/agent-evidence
```

## Layout

```
service_checklist/domain/  spec / facts / model / gate / render / store / engine
                           tools / plan / agent / ai_settings
service_checklist/iface/   cli.py web.py
service_checklist/templates base + 8 pages
tests/                     contract / facts / model / gate / flows / agent_stagec + synthetic model stub
scripts/ci_evidence.py     determinism, gate failure, missing config evidence
scripts/agent_evidence.py  Agent 4 steps 3 tools, confirmed v2, tamper chain, 8 HTTP requests
scripts/seed_ui.py         local DB for screenshots
docs/screenshots/          10 page screenshots
```

## Sources and disclaimer

The sample is synthetic (Shenzhen residence-permit first issue) and is used for demonstration and tests only.
Real use must follow the local government service guide and cite region, effective date and version.

Genevieve Archer · GitHub @wushiyi105-jpg · JohnAbuhl@outlook.com
