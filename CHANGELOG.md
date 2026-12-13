# 变更记录

## 0.3.0

- 阶段 C：新增七个只读工具（`checklist_overview`、`matter_detail`、`document_detail`、`step_detail`、`prereq_detail`、`rule_detail`、`candidate_docs`）与 tool-or-final 计划器；最多 5 步，final 前至少两个不同工具。
- 新增 Agent 运行与确认重放：保存计划、终稿与证明三摘要；确认时重算计划/终稿/证明并逐工具重放 observation 与 sha256，篡改即 `AgentTamperError`。
- 新增 BYOK 单行设置表：SHA-256 派生密钥 + 异或 + Base64 加密，页面仅显示掩码；支持保存、读取、清空与最小连通探测。
- 扩展接口层到 8 页：首页、工作台、台账、录入、Agent、清单全文、设置、边界；26 个自定义路由对象 / 23 个唯一路径。
- 新增 10 例 Agent/页面契约测试（`tests/test_agent_stagec.py`），阶段 B 五组测试保持。
- `SCHEMA_VERSION` 升为 0.3，机器包 schema 同步；报告正文口径不变。
- 新增 `scripts/agent_evidence.py`（4 步 3 工具、确认 v2、篡改链路共 8 次 HTTP）与 `scripts/seed_ui.py` 截图库。
- 新增 10 张页面截图与 CI 的 schema / Agent / 页面路由 / 文档 / 截图守卫，业务步骤扩到 25。
- 修复：合成模型桩对 `build_messages` 引导行的解析，保持阶段 B 报告链路可用。

## 0.2.0

- 实现领域层：事实计算（四态结论、材料状态、前置等待、时间线、数字白名单）、模型调用（OpenAI 兼容 HTTP、超时与错误映射）、24 项门禁、八节报告与机器包渲染、SQLite 存储与历史。
- 实现接口层：CLI 八个命令与退出码体系；Web 十一个路由，含卡页、文档页、步骤页与整页。
- 新增样例 `examples/service-checklist-case.json`，覆盖待补材料与前置等待路径。
- 新增测试五组与 `scripts/ci_evidence.py` 合成证据脚本。
- CI 增加编译、合成证据、结构校验与产物上传。
- 修复：被阻断时前置等待归零；存储读取补齐 `input_sha256`、`counts`、`gates` 派生字段。

## 0.1.0

- 阶段 A：仓库骨架、输入校验、硬事实摘要与 `model_pending` 草稿壳。
