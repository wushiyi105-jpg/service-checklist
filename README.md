# 办事清单

办事一次说清：给一个政务事项和个人条件，程序先算出结论、材料清单与办理路径，运行时模型再写清每一步怎么办、每份补件去哪儿取。

## 当前阶段

阶段 B 已完成：领域层、接口层、样例、24 项门禁与合成证据齐备，同 SHA 远端 CI 双版本全绿。

## 核心模型任务

> 依据事项和个人条件组织办理路径及一次性材料清单

正式产物：事项材料清单与办理路径（八节 Markdown ＋ 机器包）。

程序负责的部分：结论定态（可直接办理／需补材料／需先办前置／不适用）、材料逐项状态（已具备／待补／可免交／不适用）、缺口编号、步骤顺序与日期、时限与费用、锚点与数字白名单。模型只负责：逐步办理指引、待补材料获取说明、风险提示、摘要。

## 业务口径

- 8 项材料模板，按申请人条件裁剪；缺口按 `D-01…D-08` 固定编号。
- 9 条规则：户籍适用、年龄适用、居住登记满 12 个月、社保满 12 个月、重复申领、住所证明剩余租期满 6 个月、相片回执 30 天内、办理渠道、首次申领免工本费。
- 前置等待按「短缺月数 × 30 天」计算，取证日期逐步骤顺推。
- 6 个步骤：线上预约 → 窗口提交 → 人像采集 → 缴费 → 审核制证（10 天）→ 领取（3 天）。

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

- `SERVICE_CHECKLIST_MODEL_URL`：OpenAI 兼容的 `/chat/completions` 地址
- `SERVICE_CHECKLIST_MODEL_API_KEY`：密钥（不要提交真实 Key）
- `SERVICE_CHECKLIST_MODEL_NAME`：模型名
- `SERVICE_CHECKLIST_MODEL_TIMEOUT`：超时秒数，默认 60
- `SERVICE_CHECKLIST_DB`：SQLite 路径，默认 `~/.service_checklist/reports.db`

## 失败语义

未配置模型 → `ModelConfigError`（CLI 3 / Web 503）；超时 → `ModelTimeoutError`（4 / 504）；
HTTP 非 200 → `ModelHTTPError`（10 / 409）；输出不合规 → `ModelOutputError`（5 / 502）；
门禁不过 → `GateFailure`（9）；报告不存在 → 7；已确认 → 8；编辑被拒 → 6；输入非法 → 2。

## 门禁

24 项，分七族：G1 事实回显 5、G2 路径 4、G3 材料 4、G4 指引 3、G5 风险 4、G6 摘要 2、G7 结构 2。
模型改写指引或材料说明后重跑同一套门禁，门禁不过不落库。

## 测试与证据

```bash
ruff check .
python -m compileall -q service_checklist tests scripts
pytest -q --junitxml=junit.xml
python scripts/ci_evidence.py
```

`scripts/ci_evidence.py` 用合成 HTTP 桩跑两次一致性、一次门禁失败注入、一次缺配置探测，输出 `build/sheet.md`、`build/package.txt`、`build/draft.json`、`build/ci-summary.json` 与 `build/evidence/*`。

## 来源与免责

样例为虚构合成数据（深圳市居住证首次申领），仅用于演示与测试；真实办理请以属地政务公开的办事指南为准，并标注地区、生效日期与版本。

Genevieve Archer · GitHub @wushiyi105-jpg · JohnAbuhl@outlook.com
