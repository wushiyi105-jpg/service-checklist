# 办事清单（service-checklist）

给一个政务事项与申请人的真实条件，算出**能不能办、缺什么、怎么走、多久拿证**，再把每一步要带什么、去哪里、何时能拿证写成可执行的一次性清单。

本仓是 `next40-20261210` 批次第 40 个独立项目，不做通用聊天壳。

## 阶段

阶段 C：运行时模型真实参与核心任务，程序负责所有硬判定；Agent 先查只读工具，再交八节终稿。当前版本 0.3.0（阶段 B 基线 0.2.0）。

- 程序算：四态结论（可直接办理 / 需补材料 / 需先办前置 / 不适用）、材料逐项状态、缺口编号、前置等待、步骤顺序与日期、时限与费用、数字白名单。
- Agent 取证：七个只读工具（`checklist_overview`、`matter_detail`、`document_detail`、`step_detail`、`prereq_detail`、`rule_detail`、`candidate_docs`），最多 5 步，final 前至少两个不同工具。
- 模型写：逐步办理指引、待补材料获取说明、风险提示与总摘要，必须回显程序判定，24 项门禁逐项校验。
- 确认重放：重新计算每个工具 observation 的 sha256、计划与终稿摘要；任一项不一致即拒绝。
- 无模型、超时、非法输出、门禁不过一律显式失败，不落库。

## 核心模型任务

> 依据事项和个人条件组织办理路径及一次性材料清单

正式产物：事项材料清单与办理路径（八节 Markdown ＋ 机器包）。

## 快速开始

```bash
python -m venv .venv
. .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

python -m service_checklist intake --input examples/service-checklist-case.json --out draft.json
python -m service_checklist run --input examples/service-checklist-case.json
python -m service_checklist show SVC-XXXXXXXXXXXX
uvicorn service_checklist.iface.web:app --reload
```

运行时模型通过环境变量接入（见 `.env.example`）：

- `SERVICE_CHECKLIST_MODEL_BASE_URL`：OpenAI 兼容基址，不含 `/chat/completions`
- `SERVICE_CHECKLIST_MODEL_API_KEY`：密钥（不要提交真实 Key）
- `SERVICE_CHECKLIST_MODEL_NAME`：模型名
- `SERVICE_CHECKLIST_MODEL_TIMEOUT`：超时秒数，默认 60
- `SERVICE_CHECKLIST_DB`：SQLite 路径，默认 `~/.service_checklist/reports.db`

兼容旧变量 `SERVICE_CHECKLIST_MODEL_URL`（完整 `/chat/completions` 地址）。

## 阶段 C 工具链

| 工具 | 参数 | 返回 |
| --- | --- | --- |
| `checklist_overview` | 无 | 事项、申请人、结论、四类材料计数、步骤数、前置等待、预计取证与五项锚点 |
| `matter_detail` | 无 | 事项名称、类别、地区、主管机关、网办支持与收费口径 |
| `document_detail` | `doc_id` | 材料名称、级别、状态、说明与获取来源 |
| `step_detail` | `step_id` | 步骤环节、渠道、责任方、日期与时长 |
| `prereq_detail` | 无 | 前置条件是否满足、等待天数、具体前置项、最早满足日与相关规则 |
| `rule_detail` | `rule_id` | 规则编号、名称、效果与是否命中 |
| `candidate_docs` | 无 | 全部材料状态、待补材料、全部步骤与原因链，供模型写清单前核对 |

计划器只接受 `tool` 与 `final` 两种动作；最多 5 步；final 前至少两个不同工具；final 输出必须过 24 项门禁。确认时逐工具重算 observation 与 sha256，并对计划、终稿、事实三摘要做证明校验。

## 硬事实口径

| 判定 | 口径 | 依据 |
| --- | --- | --- |
| 户籍适用 | 深户或符合居住证申领条件 | R-HUK-01 |
| 年龄适用 | 16 周岁以上 | R-AGE-01 |
| 居住登记 | 满 12 个月；不足按月折算 30 天等待 | R-RES-01 |
| 社保 | 满 12 个月；不足按月折算 30 天等待 | R-SOC-01 |
| 重复申领 | 已有有效居住证 → 不适用首次申领 | R-DUP-01 |
| 住所证明 | 租赁合同剩余租期 ≥ 6 个月 | R-LEASE-01 |
| 相片回执 | 回执 30 天内有效 | R-PHOTO-01 |
| 办理渠道 | 支持网办或窗口 | R-CHAN-01 |
| 工本费 | 首次申领免费 → 0.00 | R-FEE-01 |

判定优先级：有阻断项即「不适用」；有前置未满足即「需先办前置」；有材料缺口即「需补材料」；都没有为「可直接办理」。日期一律按自然日整数计算，金额用「分」整数计算。

## CLI

| 命令 | 用途 |
| --- | --- |
| `intake` | 只做输入校验与程序摘要，不调模型 |
| `run` | 调模型 + 跑 24 门禁 + 落库 |
| `show` / `export` | 打印清单；导出 `report.md` 与 `package.txt` |
| `revise` | 只允许改 `steps` / `documents` / `risks` / `summary`，改后重跑门禁 |
| `confirm` | 校验证明哈希后锁定 |
| `history` / `doctor` | 审计轨迹；版本、库、样例、模型配置检查 |

退出码：`2` 输入 / `3` 模型未配置 / `4` 超时 / `5` 输出不合规 / `6` 编辑被拒 / `7` 报告不存在 / `8` 已确认 / `9` 门禁未过 / `10` HTTP 失败。

## Web

八个页面：`/`、`/workbench`、`/reports/page`、`/intake/page`、`/agent/page`、`/page?report_id=`、`/settings/page`、`/about`。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/` | 首页：清单数、已确认数、累计门禁、Agent 运行 / 工具调用、最近清单 |
| GET | `/workbench` | 工作台：材料、缺口、步骤与前置等待一屏盘点 |
| POST | `/intake` | 程序事实摘要 |
| GET/POST | `/checklists` | 最近记录 / 生成清单 |
| GET | `/checklists/{report_id}` | 清单卡页 |
| GET | `/reports/page` | 台账页 |
| GET | `/page?report_id=` | 清单全文页 |
| GET | `/page/{report_id}` | 清单 Markdown 纯文本 |
| GET | `/package/{report_id}` | 机器包纯文本 |
| POST | `/edits` | 改步骤、材料说明、风险或摘要 |
| POST | `/confirm` | 确认锁定（阶段 B 路径） |
| POST | `/agent/run` | 运行 Agent，落 Agent 记录 |
| GET | `/api/agent` | Agent 状态、工具数、最近记录 |
| POST | `/agent/confirm` | 重放工具与摘要后确认 |
| GET | `/runs` | 运行统计与最近记录 |
| GET/POST/DELETE | `/settings` | BYOK 读取 / 保存 / 清空 |
| POST | `/settings/probe` | 测试连通，一条最小请求 |
| GET | `/settings/page` | 模型设置页 |
| GET | `/about` | 能力与边界 |
| GET | `/sample` | 样例案件 |
| GET | `/healthz` | 健康检查 |

## 配置

| 变量 | 必填 | 说明 |
| --- | --- | --- |
| `SERVICE_CHECKLIST_MODEL_BASE_URL` | 是 | OpenAI 兼容基址，不含 `/chat/completions` |
| `SERVICE_CHECKLIST_MODEL_API_KEY` | 是 | 运行时密钥，禁止入库入仓 |
| `SERVICE_CHECKLIST_MODEL_NAME` | 是 | 模型名 |
| `SERVICE_CHECKLIST_MODEL_TIMEOUT` | 否 | 秒，默认 60 |
| `SERVICE_CHECKLIST_DB` | 否 | SQLite 路径，默认 `~/.service_checklist/reports.db` |

BYOK 设置存本机 SQLite 单行表，密钥经 SHA-256 派生密钥 + 异或 + Base64 加密，页面只显示掩码；清空即删除。

## 门禁（24 项）

- G1 事实回显（5）：材料数、待补与可免交计数、步骤数、前置等待天数、预计取证日。
- G2 结论覆盖（4）：结论与程序一致、缺口编号齐全且去重、步骤顺序与程序一致、日期与偏移一致。
- G3 材料（4）：待补说明长度 24–110、点名可去地点、含动作词、数字在白名单内。
- G4 指引（3）：步骤指引长度 40–140、含动作词与渠道词、不得承诺结果。
- G5 风险（4）：2–4 条、等级合法、存在前置等待时必须提示、数字在白名单内。
- G6 摘要（2）：长度 120–400、含五项锚点。
- G7 结构（2）：八节齐全有序、材料表与步骤表行数匹配。

模型改写后重跑同一套门禁，不通过不落库。

## 样例实算

`examples/service-checklist-case.json`：深圳市居住证首次申领，虚构申请人林晓。

- 结论 `needs_prereq`，原因 R-RES-01（居住登记仅 8 个月）/ R-PHOTO-01（相片回执超 45 天）
- 材料 8 项：已具备 1（D-01）、待补 4（D-02、D-03、D-05、D-06）、可免交 1（D-04）、不适用 2（D-07、D-08）
- 步骤 6 步，前置等待 120 天，基准日 2027-04-11，预计取证 2027-04-25，收费 0.00
- 24/24 门禁通过，报告 5692 字节，包 4428 字节，`report_id=SVC-C5F2955D48DC`

## 测试与证据

```bash
ruff check .
python -m compileall -q service_checklist tests scripts
pytest -q --junitxml=junit.xml
python scripts/ci_evidence.py
python scripts/agent_evidence.py --out build/agent-evidence
```

`scripts/ci_evidence.py` 用合成 HTTP 桩跑两次一致性、一次门禁失败注入、一次缺配置探测，输出 `build/sheet.md`、`build/package.txt`、`build/draft.json`、`build/ci-summary.json` 与 `build/evidence/*`。
`scripts/agent_evidence.py` 合成 HTTP 运行 Agent 4 步 3 工具、确认 v2、篡改拒绝，共 8 次请求，输出 `build/agent-evidence/agent-summary.json`。
`scripts/seed_ui.py` 生成截图库：一条 confirmed v2 Agent 记录 + demo BYOK。

## 目录

```
service_checklist/domain/  spec / facts / model / gate / render / store / engine
                           tools / plan / agent / ai_settings
service_checklist/iface/   cli.py web.py
service_checklist/templates base + 8 页
tests/                     contract / facts / model / gate / flows / agent_stagec + 合成模型桩
scripts/ci_evidence.py     确定性、门禁失败、未配置三类证据
scripts/agent_evidence.py  Agent 4 步 3 工具、确认 v2、篡改链路共 8 次 HTTP
scripts/seed_ui.py         截图用本地库
docs/screenshots/          10 张页面截图
```

## 来源与免责

样例为虚构合成数据（深圳市居住证首次申领），仅用于演示与测试；真实办理请以属地政务公开的办事指南为准，并标注地区、生效日期与版本。

Genevieve Archer · GitHub @wushiyi105-jpg · JohnAbuhl@outlook.com
