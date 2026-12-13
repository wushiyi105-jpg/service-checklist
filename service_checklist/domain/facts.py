"""Deterministic facts for service_checklist: eligibility, documents, path, timeline."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, timedelta
from typing import Any

from service_checklist.domain import spec

REQUIRED_CASE_FIELDS = ("case_id", "title", "context", "matter", "applicant", "documents_provided", "sources", "as_of")


class CaseValidationError(ValueError):
    """Raised when an input case is missing or carries invalid facts."""


def canonical_digest(case: dict[str, Any]) -> str:
    payload = json.dumps(case, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def load_case(path: Any) -> dict[str, Any]:
    data = json.loads(re_path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise CaseValidationError("case root must be a JSON object")
    validate_case(data)
    return data


def re_path(value: Any) -> Any:
    from pathlib import Path as _Path

    return value if isinstance(value, _Path) else _Path(value)


def text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise CaseValidationError(f"{field} must be a non-empty string")
    return value.strip()


def integer(value: Any, field: str, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise CaseValidationError(f"{field} must be an integer")
    if not low <= value <= high:
        raise CaseValidationError(f"{field} must be between {low} and {high}")
    return value


def flag(value: Any, field: str) -> bool:
    if not isinstance(value, bool):
        raise CaseValidationError(f"{field} must be a boolean")
    return value


def to_date(value: Any, field: str) -> date:
    raw = text(value, field)
    try:
        return date.fromisoformat(raw)
    except ValueError as exc:
        raise CaseValidationError(f"{field} must be YYYY-MM-DD") from exc


def validate_case(case: dict[str, Any]) -> None:
    for field in REQUIRED_CASE_FIELDS:
        if field not in case:
            raise CaseValidationError(f"missing field: {field}")
    for field in ("case_id", "title", "context"):
        text(case[field], field)

    matter = case["matter"]
    if not isinstance(matter, dict):
        raise CaseValidationError("matter must be an object")
    text(matter.get("name"), "matter.name")
    if matter.get("category") not in spec.CATEGORIES:
        raise CaseValidationError(f"matter.category must be one of {spec.CATEGORIES}")
    text(matter.get("region"), "matter.region")
    text(matter.get("authority"), "matter.authority")
    flag(matter.get("online"), "matter.online")
    fee = matter.get("fee")
    if isinstance(fee, bool) or not isinstance(fee, int) or fee < 0:
        raise CaseValidationError("matter.fee must be a non-negative integer (yuan)")

    applicant = case["applicant"]
    if not isinstance(applicant, dict):
        raise CaseValidationError("applicant must be an object")
    text(applicant.get("name"), "applicant.name")
    text(applicant.get("hukou"), "applicant.hukou")
    integer(applicant.get("age"), "applicant.age", 0, 120)
    integer(applicant.get("residence_registered_months"), "applicant.residence_registered_months", 0, 600)
    integer(applicant.get("social_security_months"), "applicant.social_security_months", 0, 600)
    integer(applicant.get("photo_receipt_days"), "applicant.photo_receipt_days", 0, 3650)
    integer(applicant.get("lease_months_left", 0), "applicant.lease_months_left", 0, 240)
    for key in ("married", "has_rent_contract", "existing_permit", "proxy"):
        flag(applicant.get(key), f"applicant.{key}")

    provided = case["documents_provided"]
    if not isinstance(provided, list):
        raise CaseValidationError("documents_provided must be an array")
    for index, item in enumerate(provided):
        if text(item, f"documents_provided[{index}]") not in {row["doc_id"] for row in spec.DOC_TEMPLATES}:
            raise CaseValidationError(f"documents_provided[{index}] is not a known doc_id")

    sources = case["sources"]
    if not isinstance(sources, list) or not sources:
        raise CaseValidationError("sources must be a non-empty array")
    if len(sources) > spec.MAX_SOURCES:
        raise CaseValidationError(f"sources must not exceed {spec.MAX_SOURCES}")
    for index, source in enumerate(sources):
        if not isinstance(source, dict):
            raise CaseValidationError(f"sources[{index}] must be an object")
        text(source.get("name"), f"sources[{index}].name")
        text(source.get("version"), f"sources[{index}].version")

    to_date(case["as_of"], "as_of")


def _doc_state(row: dict[str, Any], provided: set[str], app: dict[str, Any]) -> tuple[str, str]:
    """返回 (state, note)；state ∈ ready / gap / waived / na。"""
    ident = row["doc_id"]
    cond = row["condition"]
    if ident in provided:
        return "ready", "已提交"
    if cond == "photo_receipt_days":
        if app["photo_receipt_days"] <= spec.PHOTO_VALID_DAYS:
            return "ready", "回执在有效期内"
        return "gap", f"回执已超 {app['photo_receipt_days']} 天，需重拍"
    if cond == "residence_registered_months":
        if app["residence_registered_months"] >= spec.RESIDENCE_REQUIRED_MONTHS:
            return "waived", "系统可核验，免交"
        return "gap", f"登记仅 {app['residence_registered_months']} 个月，未满 {spec.RESIDENCE_REQUIRED_MONTHS} 个月"
    if cond == "social_security_months":
        if app["social_security_months"] >= spec.SOCIAL_REQUIRED_MONTHS:
            return "waived", "社保系统核验，免交"
        return "gap", f"社保仅 {app['social_security_months']} 个月"
    if cond == "has_rent_contract":
        if not app["has_rent_contract"]:
            return "na", "未申报租赁住所"
        if app["lease_months_left"] < spec.LEASE_MIN_MONTHS:
            return "gap", f"剩余租期 {app['lease_months_left']} 个月，不足 {spec.LEASE_MIN_MONTHS} 个月"
        return "gap", "合同未提交"
    if cond == "married":
        return ("gap", "已婚随迁需提交") if app["married"] else ("na", "未婚不适用")
    if cond == "is_minor":
        return ("gap", "未成年人须监护人提交") if app["age"] < spec.MINOR_AGE else ("na", "已成年不适用")
    if cond == "proxy":
        return ("gap", "委托代办须提交") if app["proxy"] else ("na", "本人办理不适用")
    return "gap", "未提交"


def _reasons(app: dict[str, Any]) -> list[dict[str, str]]:
    reasons: list[dict[str, str]] = []
    if app["hukou"].strip() in {"本地", "本市", "本市户籍", "深户"}:
        reasons.append({"code": "R-HUK-01", "level": "block", "say": "本地户籍不适用居住证申领，请按户籍事项办理"})
    if app["existing_permit"]:
        reasons.append({"code": "R-REPEAT-01", "level": "block", "say": "已持有效居住证，重复申领不予受理"})
    if app["age"] < spec.MINOR_AGE:
        reasons.append({"code": "R-AGE-01", "level": "warn", "say": "未满 16 周岁，须监护人陪同并提交监护关系证明"})
    if app["residence_registered_months"] < spec.RESIDENCE_REQUIRED_MONTHS:
        reasons.append({"code": "R-RES-01", "level": "prereq", "say": "居住登记未满 12 个月，须先补足登记时长"})
    if app["social_security_months"] < spec.SOCIAL_REQUIRED_MONTHS:
        reasons.append({"code": "R-SOC-01", "level": "prereq", "say": "社保未满 12 个月，须先补足缴纳月份"})
    if not app["has_rent_contract"] or app["lease_months_left"] < spec.LEASE_MIN_MONTHS:
        reasons.append({"code": "R-DOC-01", "level": "warn", "say": "住所证明不满足剩余租期要求，须补充或更换证明"})
    if app["photo_receipt_days"] > spec.PHOTO_VALID_DAYS:
        reasons.append({"code": "R-PHOTO-01", "level": "warn", "say": "相片回执超过 30 天，须重新采集"})
    return reasons


def compute_facts(case: dict[str, Any]) -> dict[str, Any]:
    validate_case(case)
    app = case["applicant"]
    matter = case["matter"]
    provided = {str(item).strip() for item in case["documents_provided"]}
    as_of = to_date(case["as_of"], "as_of")

    reasons = _reasons(app)
    doc_rows: list[dict[str, Any]] = []
    for row in spec.DOC_TEMPLATES:
        state, note = _doc_state(row, provided, app)
        doc_rows.append(
            {
                "doc_id": row["doc_id"],
                "name": row["name"],
                "level": row["level"],
                "state": state,
                "note": note,
                "source": row["source"],
            }
        )
    doc_rows = spec.sort_docs(doc_rows)

    blocked = any(item["level"] == "block" for item in reasons)
    prereq_items = [item for item in reasons if item["level"] == "prereq"]
    gap_count = sum(1 for row in doc_rows if row["state"] == "gap")

    if blocked:
        status = "not_eligible"
    elif prereq_items:
        status = "needs_prereq"
    elif gap_count:
        status = "needs_docs"
    else:
        status = "ready"

    wait_days = 0
    prereq_labels: list[str] = []
    if prereq_items and not blocked:
        shortage = max(
            max(0, spec.RESIDENCE_REQUIRED_MONTHS - app["residence_registered_months"]),
            max(0, spec.SOCIAL_REQUIRED_MONTHS - app["social_security_months"]),
        )
        wait_days = shortage * spec.DAYS_PER_MONTH
        prereq_labels = [item["say"] for item in prereq_items]

    base = as_of + timedelta(days=wait_days)
    steps: list[dict[str, Any]] = []
    for row in spec.STEP_TEMPLATES:
        due = base + timedelta(days=row["offset_days"])
        steps.append(
            {
                "step_id": row["step_id"],
                "name": row["name"],
                "channel": row["channel"],
                "owner": row["owner"],
                "duration_days": row["duration_days"],
                "date": due.isoformat(),
            }
        )
    total_days = max(row["offset_days"] for row in spec.STEP_TEMPLATES)
    finish_date = (base + timedelta(days=total_days)).isoformat()

    fee_cents = int(matter["fee"]) * 100
    fee_text = f"{fee_cents // 100}.{fee_cents % 100:02d}"

    counts = {
        "doc_total": len(doc_rows),
        "ready_count": sum(1 for row in doc_rows if row["state"] == "ready"),
        "gap_count": gap_count,
        "waived_count": sum(1 for row in doc_rows if row["state"] == "waived"),
        "na_count": sum(1 for row in doc_rows if row["state"] == "na"),
        "step_count": len(steps),
    }
    anchors = [
        f"材料 {counts['doc_total']} 项",
        f"待补 {gap_count} 项",
        f"步骤 {len(steps)} 步",
        f"前置等待 {wait_days} 天",
        f"预计取证 {finish_date}",
    ]

    numbers = {
        str(counts["doc_total"]),
        str(counts["ready_count"]),
        str(counts["gap_count"]),
        str(counts["waived_count"]),
        str(counts["na_count"]),
        str(counts["step_count"]),
        str(wait_days),
        str(total_days),
        str(spec.RESIDENCE_REQUIRED_MONTHS),
        str(spec.SOCIAL_REQUIRED_MONTHS),
        str(spec.PHOTO_VALID_DAYS),
        str(spec.LEASE_MIN_MONTHS),
        str(spec.MINOR_AGE),
        fee_text,
        case["as_of"],
        base.isoformat(),
        finish_date,
    }
    for token in re.findall(r"\d+", case["as_of"] + " " + base.isoformat() + " " + finish_date):
        numbers.add(token)
    for row in doc_rows:
        for token in re.findall(r"\d+", row["note"]):
            numbers.add(token)
    for row in steps:
        numbers.add(row["date"])
        for token in re.findall(r"\d+", row["date"]):
            numbers.add(token)
    numbers.update(str(i) for i in range(0, 10))

    return {
        "status": status,
        "status_label": spec.STATUS_LABELS[status],
        "reasons": reasons,
        "prereq": {
            "required": bool(prereq_items),
            "wait_days": wait_days,
            "labels": prereq_labels,
            "due_date": base.isoformat(),
        },
        "matter": {
            "name": matter["name"].strip(),
            "category": matter["category"],
            "region": matter["region"].strip(),
            "authority": matter["authority"].strip(),
            "online": matter["online"],
            "fee": fee_text,
        },
        "applicant": {
            "name": app["name"].strip(),
            "hukou": app["hukou"].strip(),
            "age": app["age"],
            "region": matter["region"].strip(),
        },
        "documents": doc_rows,
        "counts": counts,
        "steps": steps,
        "timeline": {
            "as_of": case["as_of"],
            "base_date": base.isoformat(),
            "total_days": total_days,
            "finish_date": finish_date,
            "fee": fee_text,
        },
        "anchors": anchors,
        "numbers": sorted(numbers),
        "case_digest": canonical_digest(case),
    }


def full_facts(case: dict[str, Any]) -> dict[str, Any]:
    """程序事实 + 原始 case，供 Agent 工具与重放使用。"""
    facts = compute_facts(case)
    return {
        **facts,
        "case": case,
        "case_id": case["case_id"].strip(),
        "title": case["title"].strip(),
        "as_of": case["as_of"],
        "sources": [
            {"name": row["name"].strip(), "version": row["version"].strip()}
            for row in case["sources"]
        ],
        "user_preferences": list(case.get("user_preferences", [])),
        "policy_refs": list(case.get("policy_refs", [])),
    }


def numbers_in(text_value: str) -> set[str]:
    return set(re.findall(r"\d+", text_value))


def money_text(value: str) -> str:
    return f"{float(value):.2f}"
