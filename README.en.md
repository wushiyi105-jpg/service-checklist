# Service Checklist

Say it once: give a public-service matter and the applicant's conditions, the program decides the verdict,
the one-off document list and the service path; the runtime model only phrases the steps, the document
sourcing notes, the risks and the summary.

## Status

Stage B is complete: domain layer, interfaces, sample, 24 gates and synthetic evidence are all in place,
and the same-SHA remote CI is green on Python 3.10 and 3.12.

## Model task

> Organise the service path and the one-off material list from the matter and the applicant's conditions

Artifact: an eight-section checklist (Markdown) plus a machine package.

The program owns: verdict (`ready` / `needs_docs` / `needs_prereq` / `not_eligible`), per-document state
(`ready` / `gap` / `waived` / `na`), gap ids, step order and dates, timeline and fee, anchors and the digit
whitelist. The model owns: per-step guidance, document sourcing notes, risks and summary.

## Domain rules

- 8 document templates trimmed by the applicant's conditions; gaps keep stable ids `D-01…D-08`.
- 9 rules: local hukou, age, 12 months of residence registration, 12 months of social insurance,
  duplicate application, lease with 6 months remaining, photo receipt within 30 days, channel, first-issue fee waiver.
- Prerequisite waiting = shortage months × 30 days; the finish date is derived step by step.
- 6 steps: online booking, window submission, photo capture, payment, review (10 days), collection (3 days).

## Quick start

```bash
python -m venv .venv
. .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

python -m service_checklist intake --input examples/service-checklist-case.json --out draft.json
python -m service_checklist run --input examples/service-checklist-case.json
uvicorn service_checklist.iface.web:app --reload
```

Runtime model configuration (see `.env.example`): `SERVICE_CHECKLIST_MODEL_URL`,
`SERVICE_CHECKLIST_MODEL_API_KEY`, `SERVICE_CHECKLIST_MODEL_NAME`, `SERVICE_CHECKLIST_MODEL_TIMEOUT`,
`SERVICE_CHECKLIST_DB`.

## Failure semantics

Missing config -> `ModelConfigError` (CLI 3 / Web 503); timeout -> `ModelTimeoutError` (4 / 504);
non-200 -> `ModelHTTPError` (10 / 409); invalid output -> `ModelOutputError` (5 / 502);
gate failure -> `GateFailure` (9); unknown report -> 7; already confirmed -> 8; edit rejected -> 6; bad input -> 2.

## Gates

24 checks in seven families: G1 fact echo 5, G2 path 4, G3 documents 4, G4 guidance 3, G5 risks 4,
G6 summary 2, G7 structure 2. Model edits are re-gated; a failed gate never reaches the store.

## Tests and evidence

```bash
ruff check .
python -m compileall -q service_checklist tests scripts
pytest -q --junitxml=junit.xml
python scripts/ci_evidence.py
```

## Sources and disclaimer

The sample is synthetic (Shenzhen residence-permit first issue) and is used for demonstration and tests only.
Real use must follow the local government service guide and cite region, effective date and version.

Genevieve Archer · GitHub @wushiyi105-jpg · JohnAbuhl@outlook.com
