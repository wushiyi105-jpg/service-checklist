"""Synthetic model stub shared by tests and the evidence script."""
from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from service_checklist.domain import spec

_DOC_CHANNEL = {
    "D-02": "照相馆",
    "D-03": "公安",
    "D-05": "物业",
    "D-06": "民政",
    "D-07": "公安",
    "D-08": "窗口",
}
_ACTION = {"online": "登录办理", "window": "到场办理", "both": "到场办理"}


def _guide(step: dict) -> str:
    return (
        f"{step['name']}：由{step['owner']}负责受理，请按预约时间{_ACTION[step['channel']]}并核对个人信息；"
        "本环节完成后系统推送下一步提醒，无需重复提交材料。"
    )


def _how_to(doc: dict) -> str:
    word = _DOC_CHANNEL.get(doc["doc_id"], "窗口")
    return (
        f"到{word}窗口办理{doc['name']}：说明用途为居住证申领，当场核验并领取回执或纸质件，"
        "缺失时按提示补交，避免重复排队。"
    )


def build_output(payload: dict) -> dict:
    risks: list[dict] = []
    if payload["prereq"]["required"]:
        risks.append(
            {
                "level": "高",
                "text": f"前置条件未满足，需先补足登记或社保满 12 个月，按前置等待 {payload['prereq']['wait_days']} 天安排。",
            }
        )
    else:
        risks.append({"level": "中", "text": "材料不齐会被窗口退回，需重新预约排队并重新计算时限。"})
    risks.append({"level": "中", "text": "相片回执超过 30 天需重新采集，否则窗口不予受理。"})
    summary = (
        f"{payload['matter']['name']}程序结论为{payload['status_label']}。"
        + "、".join(payload["anchors"])
        + "。程序据此生成一次性材料清单与办理路径，模型只补写办理指引、材料获取说明与风险提示；"
        "请按步骤顺序提交材料并按期领取，逾期需重新预约。"
    )
    return {
        "status": payload["status"],
        "steps": [{"step_id": row["step_id"], "guide": _guide(row)} for row in payload["steps"]],
        "documents": [{"doc_id": row["doc_id"], "how_to": _how_to(row)} for row in payload["documents"]],
        "risks": risks,
        "summary": summary,
    }


class StubModel:
    """Threaded OpenAI-compatible stub with failure injection."""

    def __init__(self) -> None:
        self.requests: list[dict] = []
        self.fail_status: int | None = None
        self.raw_content: str | None = None
        self.delay: float = 0.0
        model = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length) or b"{}")
                model.requests.append(body)
                if model.delay:
                    time.sleep(model.delay)
                if model.fail_status:
                    self.send_response(model.fail_status)
                    self.end_headers()
                    self.wfile.write(b"upstream error")
                    return
                messages = body.get("messages", [])
                payload = json.loads(messages[-1]["content"].split("\n", 1)[1])
                content = model.raw_content or json.dumps(build_output(payload), ensure_ascii=False)
                envelope = {"choices": [{"message": {"content": content}}]}
                data = json.dumps(envelope, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args: object) -> None:
                return

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    @property
    def base_url(self) -> str:
        host, port = self.server.server_address[:2]
        return f"http://{host}:{port}/v1"

    def __enter__(self) -> StubModel:
        self.thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.server.shutdown()
        self.server.server_close()


__all__ = ["StubModel", "build_output", "spec"]
