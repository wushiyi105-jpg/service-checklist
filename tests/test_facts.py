"""Facts tests: eligibility, document states, timeline and whitelist."""
from __future__ import annotations

import copy
from typing import Any

import pytest

from service_checklist.domain.facts import CaseValidationError, compute_facts, numbers_in


def test_counts(sample_case: dict[str, Any]) -> None:
    facts = compute_facts(sample_case)
    assert facts["counts"] == {
        "doc_total": 8,
        "ready_count": 1,
        "gap_count": 4,
        "waived_count": 1,
        "na_count": 2,
        "step_count": 6,
    }


def test_status_and_reasons(sample_case: dict[str, Any]) -> None:
    facts = compute_facts(sample_case)
    assert facts["status"] == "needs_prereq"
    codes = [row["code"] for row in facts["reasons"]]
    assert codes == ["R-RES-01", "R-PHOTO-01"]


def test_prereq_wait_and_dates(sample_case: dict[str, Any]) -> None:
    facts = compute_facts(sample_case)
    assert facts["prereq"]["wait_days"] == 120
    assert facts["prereq"]["due_date"] == "2027-04-11"
    assert facts["timeline"]["finish_date"] == "2027-04-25"
    assert facts["timeline"]["total_days"] == 14


def test_document_order_and_states(sample_case: dict[str, Any]) -> None:
    facts = compute_facts(sample_case)
    assert [row["doc_id"] for row in facts["documents"]] == [
        "D-02", "D-03", "D-05", "D-06", "D-01", "D-04", "D-07", "D-08",
    ]
    states = {row["doc_id"]: row["state"] for row in facts["documents"]}
    assert states["D-01"] == "ready"
    assert states["D-04"] == "waived"
    assert states["D-07"] == "na"
    assert states["D-02"] == "gap"


def test_anchors(sample_case: dict[str, Any]) -> None:
    facts = compute_facts(sample_case)
    assert facts["anchors"] == [
        "材料 8 项",
        "待补 4 项",
        "步骤 6 步",
        "前置等待 120 天",
        "预计取证 2027-04-25",
    ]


def test_numbers_whitelist(sample_case: dict[str, Any]) -> None:
    facts = compute_facts(sample_case)
    for token in ("8", "4", "6", "120", "14", "0.00", "2027-04-25"):
        assert token in facts["numbers"]
    assert numbers_in("材料 8 项，待补 4 项") <= set(facts["numbers"])


def test_local_hukou_is_not_eligible(sample_case: dict[str, Any]) -> None:
    case = copy.deepcopy(sample_case)
    case["applicant"]["hukou"] = "本市户籍"
    facts = compute_facts(case)
    assert facts["status"] == "not_eligible"
    assert "R-HUK-01" in [row["code"] for row in facts["reasons"]]
    assert facts["prereq"]["wait_days"] == 0


def test_existing_permit_blocks(sample_case: dict[str, Any]) -> None:
    case = copy.deepcopy(sample_case)
    case["applicant"]["existing_permit"] = True
    facts = compute_facts(case)
    assert facts["status"] == "not_eligible"


def test_minor_requires_guardian_doc(sample_case: dict[str, Any]) -> None:
    case = copy.deepcopy(sample_case)
    case["applicant"]["age"] = 14
    facts = compute_facts(case)
    states = {row["doc_id"]: row["state"] for row in facts["documents"]}
    assert states["D-07"] == "gap"
    assert "R-AGE-01" in [row["code"] for row in facts["reasons"]]


def test_short_lease_is_gap(sample_case: dict[str, Any]) -> None:
    case = copy.deepcopy(sample_case)
    case["applicant"]["lease_months_left"] = 3
    facts = compute_facts(case)
    row = next(item for item in facts["documents"] if item["doc_id"] == "D-05")
    assert row["state"] == "gap"
    assert "剩余租期" in row["note"]


def test_no_rent_contract_marks_not_applicable(sample_case: dict[str, Any]) -> None:
    case = copy.deepcopy(sample_case)
    case["applicant"]["has_rent_contract"] = False
    facts = compute_facts(case)
    row = next(item for item in facts["documents"] if item["doc_id"] == "D-05")
    assert row["state"] == "na"


def test_fresh_photo_is_ready(sample_case: dict[str, Any]) -> None:
    case = copy.deepcopy(sample_case)
    case["applicant"]["photo_receipt_days"] = 10
    facts = compute_facts(case)
    row = next(item for item in facts["documents"] if item["doc_id"] == "D-02")
    assert row["state"] == "ready"


def test_full_residence_waives_doc(sample_case: dict[str, Any]) -> None:
    case = copy.deepcopy(sample_case)
    case["applicant"]["residence_registered_months"] = 14
    facts = compute_facts(case)
    row = next(item for item in facts["documents"] if item["doc_id"] == "D-03")
    assert row["state"] == "waived"
    assert facts["status"] == "needs_docs"


def test_ready_when_all_docs_present(sample_case: dict[str, Any]) -> None:
    case = copy.deepcopy(sample_case)
    case["applicant"].update(
        {
            "residence_registered_months": 14,
            "photo_receipt_days": 5,
            "has_rent_contract": False,
            "married": False,
            "age": 30,
        }
    )
    case["documents_provided"] = ["D-01"]
    facts = compute_facts(case)
    assert facts["status"] == "ready"
    assert facts["counts"]["gap_count"] == 0
    assert facts["prereq"]["required"] is False


@pytest.mark.parametrize(
    "mutate",
    [
        lambda c: c["matter"].update({"category": "unknown"}),
        lambda c: c["applicant"].update({"age": -1}),
        lambda c: c.update({"as_of": "2026/12/12"}),
        lambda c: c.update({"documents_provided": ["D-99"]}),
        lambda c: c.update({"sources": []}),
    ],
)
def test_invalid_inputs(sample_case: dict[str, Any], mutate: Any) -> None:
    case = copy.deepcopy(sample_case)
    mutate(case)
    with pytest.raises(CaseValidationError):
        compute_facts(case)


def test_sources_capped(sample_case: dict[str, Any]) -> None:
    case = copy.deepcopy(sample_case)
    case["sources"] = [{"name": f"s{i}", "version": "2026"} for i in range(7)]
    with pytest.raises(CaseValidationError):
        compute_facts(case)
