"""Typer command line for service_checklist."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, Any

import typer
from rich.console import Console
from rich.table import Table

from service_checklist import __version__
from service_checklist.domain import engine, model, spec, store
from service_checklist.domain.engine import (
    AlreadyConfirmedError,
    CaseValidationError,
    EditRejectedError,
    GateFailure,
    ReportMissingError,
    TamperError,
)

app = typer.Typer(help="办事清单：一次说清材料与路径")
console = Console()

EXIT_INPUT = 2
EXIT_CONFIG = 3
EXIT_TIMEOUT = 4
EXIT_OUTPUT = 5
EXIT_EDIT = 6
EXIT_MISSING = 7
EXIT_CONFIRMED = 8
EXIT_GATES = 9
EXIT_HTTP = 10


def _read_case(path: Path) -> dict[str, Any]:
    try:
        return engine.load_case(path)
    except (CaseValidationError, json.JSONDecodeError, OSError) as exc:
        console.print(f"[red]输入无效：{exc}[/red]")
        raise typer.Exit(EXIT_INPUT) from exc


def _fail(exc: Exception) -> None:
    if isinstance(exc, model.ModelConfigError):
        console.print(f"[red]模型未配置：{exc}[/red]")
        raise typer.Exit(EXIT_CONFIG) from exc
    if isinstance(exc, model.ModelTimeoutError):
        console.print("[red]模型超时[/red]")
        raise typer.Exit(EXIT_TIMEOUT) from exc
    if isinstance(exc, model.ModelOutputError):
        console.print(f"[red]模型输出不合规：{exc}[/red]")
        raise typer.Exit(EXIT_OUTPUT) from exc
    if isinstance(exc, model.ModelHTTPError):
        console.print(f"[red]模型调用失败：{exc}[/red]")
        raise typer.Exit(EXIT_HTTP) from exc
    if isinstance(exc, GateFailure):
        console.print(f"[red]门禁未通过：{[item['code'] for item in exc.gates['failures']]}[/red]")
        raise typer.Exit(EXIT_GATES) from exc
    if isinstance(exc, ReportMissingError):
        console.print(f"[red]报告不存在：{exc}[/red]")
        raise typer.Exit(EXIT_MISSING) from exc
    if isinstance(exc, AlreadyConfirmedError):
        console.print(f"[red]报告已确认：{exc}[/red]")
        raise typer.Exit(EXIT_CONFIRMED) from exc
    if isinstance(exc, (EditRejectedError, CaseValidationError, json.JSONDecodeError, OSError)):
        console.print(f"[red]输入或编辑无效：{exc}[/red]")
        raise typer.Exit(EXIT_EDIT) from exc
    raise exc


@app.command()
def intake(
    input_path: Annotated[Path, typer.Option("--input", "-i", exists=True, dir_okay=False)],
    out: Annotated[Path, typer.Option("--out", "-o", dir_okay=False)],
) -> None:
    """校验输入并写出 model_pending 草稿。"""
    case = _read_case(input_path)
    draft = engine.build_draft(case)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(draft, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    console.print(f"[green]已写出草稿：{out}[/green] 状态={draft['status']}")


@app.command()
def run(
    input_path: Annotated[Path, typer.Option("--input", "-i", exists=True, dir_okay=False)],
) -> None:
    """调用运行时模型生成清单，过门禁后落库。"""
    case = _read_case(input_path)
    try:
        record = engine.run_report(case)
    except Exception as exc:  # noqa: BLE001 - mapped to explicit exit codes
        _fail(exc)
    console.print(f"[green]已生成 {record['report_id']}：{record['gates_passed']}/{record['gates_total']} 门禁[/green]")
    console.print(f"结论={record['facts']['status']} 取证={record['facts']['timeline']['finish_date']}")


@app.command()
def show(report_id: str) -> None:
    """打印报告摘要。"""
    record = store.get(report_id)
    if record is None:
        _fail(ReportMissingError(report_id))
    table = Table(title=f"{record['report_id']} {record['title']}")
    table.add_column("项")
    table.add_column("值")
    for key in ("status", "gates_passed", "gates_total", "updated_at"):
        table.add_row(key, str(record[key]))
    console.print(table)
    console.print(f"结论={record['facts']['status']} 取证={record['facts']['timeline']['finish_date']}")
    console.print(f"报告 {len(record['report'].encode('utf-8'))}B 包 {len(record['package'].encode('utf-8'))}B")


@app.command()
def export(
    report_id: str,
    out: Annotated[Path, typer.Option("--out", "-o", dir_okay=True)],
) -> None:
    """导出报告与机器包。"""
    record = store.get(report_id)
    if record is None:
        _fail(ReportMissingError(report_id))
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.md").write_text(record["report"], encoding="utf-8", newline="\n")
    (out / "package.txt").write_text(record["package"], encoding="utf-8", newline="\n")
    console.print(f"[green]已导出到 {out}[/green]")


@app.command()
def revise(
    report_id: str,
    edits_path: Annotated[Path, typer.Option("--edits", "-e", exists=True, dir_okay=False)],
) -> None:
    """按编辑文件改写指引/材料说明并重跑门禁。"""
    try:
        edits = json.loads(edits_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        _fail(EditRejectedError(f"edits must be valid JSON: {exc}"))
    try:
        record = engine.apply_edits(report_id, edits)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print(f"[green]已改写 {record['report_id']}：{record['gates_passed']}/{record['gates_total']} 门禁[/green]")


@app.command()
def confirm(report_id: str) -> None:
    """确认报告，确认前校验内容未被篡改。"""
    try:
        record = engine.confirm_report(report_id)
    except TamperError as exc:
        console.print(f"[red]内容与证明不一致：{exc}[/red]")
        raise typer.Exit(EXIT_GATES) from exc
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print(f"[green]已确认 {record['report_id']}[/green]")


@app.command()
def history(report_id: str) -> None:
    """打印操作轨迹。"""
    rows = store.history(report_id)
    if not rows:
        _fail(ReportMissingError(report_id))
    for row in rows:
        console.print(f"- {row['at']} {row['action']}")


@app.command()
def doctor() -> None:
    """报告包与样例可用性。"""
    sample = Path(__file__).resolve().parents[2] / "examples" / "service-checklist-case.json"
    console.print(f"package=service_checklist version={__version__} rules={spec.RULE_VERSION}")
    console.print(f"sample={'ok' if sample.exists() else 'missing'} path={sample}")
    console.print(f"counts={store.counts()}")
    if not sample.exists():
        raise typer.Exit(1)


if __name__ == "__main__":
    app()
