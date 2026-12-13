# 构建状态

阶段 C 完成，版本 0.3.0。

## 已完成

- 领域层：spec / facts / model / gate / render / store / engine
- 阶段 C 领域：tools（7 个只读工具）/ plan（tool-or-final、5 步上限、final 前两个不同工具）/ agent（运行、确认、重放）/ ai_settings（BYOK）
- 接口层：CLI（intake、run、show、export、revise、confirm、history、doctor）、Web（8 页、26 个自定义路由对象 / 23 个唯一路径、BYOK、Agent 运行与确认）
- 样例：`examples/service-checklist-case.json`（深圳市居住证首次申领，虚构数据）
- 测试：契约、事实、模型、门禁、流程五组保持；新增 10 例 Agent 与页面契约测试
- 证据：`scripts/ci_evidence.py` 合成 HTTP 双跑一致性 + 门禁失败注入 + 缺配置探测；`scripts/agent_evidence.py` 4 步 3 工具 + 确认 v2 + 篡改拒绝共 8 次 HTTP
- 截图：`docs/screenshots/01…10`，覆盖 8 页桌面与 2 页移动端
- 文档：README 中英、CHANGELOG、AGENTS、AI 能力说明、`.env.example`
- CI：Linux 双版本（3.10 / 3.12）25 个业务步骤：Lint → Compile → Test → 合成证据 → schema / Agent / facts / determinism / gates / failure modes / sections / package / evidence / CLI / sizes / 页面路由 / docs / screenshots → 四类产物上传

## 样例基线

- 结论 needs_prereq，原因 R-RES-01 / R-PHOTO-01
- 材料 8 项、待补 4 项、步骤 6 步、前置等待 120 天、预计取证 2027-04-25
- 门禁 24/24，报告 5692 字节，包 4428 字节，`report_id=SVC-C5F2955D48DC`

## 未做

- 不覆盖多地区政策差异与线下窗口实时排队；样例仍为单地区合成数据。
- 无远端同步、多人协作与审批流；BYOK 只在本机 SQLite。
