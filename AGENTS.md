# AGENTS

给接手本仓的代理与协作者。

## 事实与文本的边界

- 结论、材料状态、缺口数、等待天数、日期、费用、锚点、数字白名单一律由 `service_checklist/domain/facts.py` 算出。
- 模型只写步骤指引、材料获取说明、风险与摘要；改这些字段后必须重跑 `gate.evaluate`。
- 阶段 C 的 Agent 只通过 `domain/tools.py` 的 7 个只读工具取证；`domain/plan.py` 只接受 `tool` 与 `final`，最多 5 步，final 前至少两个不同工具。
- `domain/agent.py` 的确认必须重放全部工具的 observation 与 sha256，并校验计划/终稿/事实摘要；不通过即 `AgentTamperError`。
- 出现新的业务数字时，同步 `tests/test_facts.py`、`scripts/ci_evidence.py` 的期望值与 README 基线。

## 本地自检顺序

1. `ruff check .`
2. `python -m compileall -q service_checklist tests scripts`
3. `python scripts/ci_evidence.py`（合成 HTTP，不接真实模型）
4. `python scripts/agent_evidence.py --out build/agent-evidence`（合成 HTTP，验证 4 步 3 工具、确认 v2 与篡改拒绝）
5. 纯函数重放核对测试断言；项目 pytest 只在远端 CI 跑。

## 改动禁区

- 不要改 `RULE_VERSION`、`SCHEMA_VERSION` 之外的契约字段名；包结构对下游是契约。
- 不要移动已发布版本号；改内容发新版本并在 CHANGELOG 注明。
- 不要引入真实 Key；`.env.example` 只放占位；BYOK 只落本机 SQLite，不入仓。
- 证据文件必须 `newline="\n"` 写出，否则与 Linux CI 字节不一致。
- 页面与截图必须保持 8 页与 10 张；截图文件名 `01-…10-` 不得改前缀。
