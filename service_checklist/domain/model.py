"""Runtime model contract: payload, strict parsing and HTTP transport."""
from __future__ import annotations

import json
import os
from typing import Any

import httpx

from service_checklist.domain import spec

ENV_BASE_URL = "SERVICE_CHECKLIST_MODEL_BASE_URL"
ENV_API_KEY = "SERVICE_CHECKLIST_MODEL_API_KEY"
ENV_MODEL = "SERVICE_CHECKLIST_MODEL_NAME"
ENV_TIMEOUT = "SERVICE_CHECKLIST_MODEL_TIMEOUT"
LEGACY_URL = "SERVICE_CHECKLIST_MODEL_URL"


class ModelConfigError(RuntimeError):
    """Raised when the runtime model endpoint is not configured."""


class ModelTimeoutError(RuntimeError):
    """Raised when the model call exceeds the configured timeout."""


class ModelHTTPError(RuntimeError):
    """Raised when the model endpoint returns a non-200 response."""


class ModelOutputError(RuntimeError):
    """Raised when the model output does not satisfy the schema."""


SYSTEM_PROMPT = (
    "你是政务服务办事指引助手。程序已给出事项结论、材料清单与办理步骤，你只负责把步骤写清楚、"
    "说明每份待补材料怎么获取、提示风险并写摘要。不得改变结论、金额、日期、步骤顺序与材料范围；"
    "不得承诺办成、不得建议找关系或加急费。"
)

OUTPUT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["status", "steps", "documents", "risks", "summary"],
    "properties": {
        "status": {"type": "string", "enum": list(spec.STATUSES)},
        "steps": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["step_id", "guide"],
                "properties": {"step_id": {"type": "string"}, "guide": {"type": "string"}},
            },
        },
        "documents": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["doc_id", "how_to"],
                "properties": {"doc_id": {"type": "string"}, "how_to": {"type": "string"}},
            },
        },
        "risks": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["level", "text"],
                "properties": {"level": {"type": "string"}, "text": {"type": "string"}},
            },
        },
        "summary": {"type": "string"},
    },
}


def build_payload(case: dict[str, Any], facts: dict[str, Any]) -> dict[str, Any]:
    gap_docs = [row for row in facts["documents"] if row["state"] == "gap"]
    return {
        "rule_version": spec.RULE_VERSION,
        "schema_version": spec.SCHEMA_VERSION,
        "status": facts["status"],
        "status_label": facts["status_label"],
        "counts": facts["counts"],
        "matter": facts["matter"],
        "applicant": facts["applicant"],
        "steps": [
            {
                "step_id": row["step_id"],
                "name": row["name"],
                "channel": row["channel"],
                "owner": row["owner"],
                "date": row["date"],
            }
            for row in facts["steps"]
        ],
        "documents": [
            {"doc_id": row["doc_id"], "name": row["name"], "level": row["level"], "state": row["state"], "note": row["note"]}
            for row in gap_docs
        ],
        "prereq": facts["prereq"],
        "timeline": facts["timeline"],
        "anchors": facts["anchors"],
        "numbers": facts["numbers"],
        "limits": {
            "guide": [spec.GUIDE_MIN, spec.GUIDE_MAX],
            "how_to": [spec.HOWTO_MIN, spec.HOWTO_MAX],
            "risk": [spec.RISK_MIN, spec.RISK_MAX],
            "risk_count": list(spec.RISK_COUNT),
            "summary": [spec.SUMMARY_MIN, spec.SUMMARY_MAX],
        },
        "output_schema": OUTPUT_SCHEMA,
        "sources": [{"name": item["name"].strip(), "version": item["version"].strip()} for item in case["sources"]],
    }


def build_messages(case: dict[str, Any], facts: dict[str, Any]) -> list[dict[str, str]]:
    body = build_payload(case, facts)
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": "以下是已核定的办事事实与输出约束，请严格按 JSON 输出：\n"
            + json.dumps(body, ensure_ascii=False, indent=2),
        },
    ]


def _fail(message: str) -> ModelOutputError:
    return ModelOutputError(message)


def parse_output(raw: str, facts: dict[str, Any]) -> dict[str, Any]:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise _fail(f"output is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise _fail("output root must be an object")
    for key in OUTPUT_SCHEMA["required"]:
        if key not in data:
            raise _fail(f"missing key: {key}")
    if data["status"] not in spec.STATUSES:
        raise _fail("status must be one of the declared values")
    if data["status"] != facts["status"]:
        raise _fail("status must echo the program verdict")

    steps = data["steps"]
    if not isinstance(steps, list) or not steps:
        raise _fail("steps must be a non-empty array")
    for index, row in enumerate(steps):
        if not isinstance(row, dict):
            raise _fail(f"steps[{index}] must be an object")
        if set(row) != {"step_id", "guide"}:
            raise _fail(f"steps[{index}] must contain exactly step_id and guide")
        if not isinstance(row["step_id"], str) or not isinstance(row["guide"], str):
            raise _fail(f"steps[{index}] values must be strings")

    docs = data["documents"]
    if not isinstance(docs, list):
        raise _fail("documents must be an array")
    for index, row in enumerate(docs):
        if not isinstance(row, dict):
            raise _fail(f"documents[{index}] must be an object")
        if set(row) != {"doc_id", "how_to"}:
            raise _fail(f"documents[{index}] must contain exactly doc_id and how_to")
        if not isinstance(row["doc_id"], str) or not isinstance(row["how_to"], str):
            raise _fail(f"documents[{index}] values must be strings")

    risks = data["risks"]
    if not isinstance(risks, list):
        raise _fail("risks must be an array")
    for index, row in enumerate(risks):
        if not isinstance(row, dict):
            raise _fail(f"risks[{index}] must be an object")
        if set(row) != {"level", "text"}:
            raise _fail(f"risks[{index}] must contain exactly level and text")
        if row["level"] not in {"高", "中", "低"}:
            raise _fail(f"risks[{index}].level must be 高/中/低")
        if not isinstance(row["text"], str):
            raise _fail(f"risks[{index}].text must be a string")

    if not isinstance(data["summary"], str) or not data["summary"].strip():
        raise _fail("summary must be a non-empty string")
    return data


def _endpoint() -> tuple[str, str, str, float]:
    base = os.environ.get(ENV_BASE_URL, "").strip()
    legacy = os.environ.get(LEGACY_URL, "").strip()
    if base:
        url = base.rstrip("/") + "/chat/completions"
    else:
        url = legacy
    key = os.environ.get(ENV_API_KEY, "").strip()
    model = os.environ.get(ENV_MODEL, "").strip()
    timeout = float(os.environ.get(ENV_TIMEOUT, "60") or 60)
    if not url or not key or not model:
        raise ModelConfigError(
            "SERVICE_CHECKLIST_MODEL_BASE_URL / SERVICE_CHECKLIST_MODEL_API_KEY / "
            "SERVICE_CHECKLIST_MODEL_NAME 未配置"
        )
    return url, key, model, timeout


def call_model(messages: list[dict[str, str]], facts: dict[str, Any]) -> dict[str, Any]:
    url, key, model, timeout = _endpoint()
    body = {"model": model, "messages": messages, "temperature": 0.2}
    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.post(url, json=body, headers={"Authorization": f"Bearer {key}"})
    except httpx.TimeoutException as exc:
        raise ModelTimeoutError("model call timed out") from exc
    except httpx.HTTPError as exc:
        raise ModelHTTPError(f"model transport error: {exc}") from exc
    if response.status_code != 200:
        raise ModelHTTPError(f"model endpoint returned {response.status_code}")
    try:
        content = response.json()["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ModelOutputError(f"unexpected response envelope: {exc}") from exc
    return parse_output(content, facts)


class HttpTransport:
    """Single-shot OpenAI-compatible transport for Agent decisions and BYOK probe."""

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        name: str | None = None,
        timeout: float | None = None,
    ) -> None:
        self.base_url = (base_url or os.environ.get(ENV_BASE_URL, "")).strip()
        if not self.base_url:
            legacy = os.environ.get(LEGACY_URL, "").strip()
            self.base_url = legacy.rsplit("/chat/completions", 1)[0].rstrip("/") if legacy else ""
        self.api_key = (api_key or os.environ.get(ENV_API_KEY, "")).strip()
        self.name = (name or os.environ.get(ENV_MODEL, "")).strip()
        raw_timeout = timeout or os.environ.get(ENV_TIMEOUT, "").strip()
        self.timeout = float(raw_timeout) if raw_timeout else 45.0
        if not self.base_url or not self.api_key or not self.name:
            raise ModelConfigError(
                "configure SERVICE_CHECKLIST_MODEL_BASE_URL, "
                "SERVICE_CHECKLIST_MODEL_API_KEY and SERVICE_CHECKLIST_MODEL_NAME"
            )
        if self.timeout <= 0:
            raise ModelConfigError("SERVICE_CHECKLIST_MODEL_TIMEOUT must be positive")
        self.requests_made = 0

    def complete(self, messages: list[dict[str, str]]) -> str:
        payload = {
            "model": self.name,
            "messages": messages,
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
        }
        url = self.base_url.rstrip("/") + "/chat/completions"
        self.requests_made += 1
        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(
                    url,
                    json=payload,
                    headers={"Authorization": f"Bearer {self.api_key}"},
                )
        except httpx.TimeoutException as exc:
            raise ModelTimeoutError("model call timed out") from exc
        except httpx.HTTPError as exc:
            raise ModelHTTPError(f"model transport error: {exc}") from exc
        if response.status_code != 200:
            raise ModelHTTPError(f"model endpoint returned {response.status_code}")
        try:
            content = response.json()["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ModelOutputError(f"unexpected response envelope: {exc}") from exc
        if not isinstance(content, str):
            raise ModelOutputError("message content must be a string")
        return content


def probe_model(transport: Any | None = None) -> dict[str, Any]:
    """One minimal request used by the BYOK connectivity check."""
    transport = transport or HttpTransport()
    messages = [
        {"role": "system", "content": "只回复 OK"},
        {"role": "user", "content": "OK"},
    ]
    content = transport.complete(messages)
    requests = getattr(transport, "requests_made", 1)
    return {"status": "ok", "detail": content[:80], "requests": requests}
