# 构建状态

阶段 B 完成。

## 已完成

- 领域层：spec / facts / model / gate / render / store / engine
- 接口层：CLI（intake、run、show、export、revise、confirm、history、doctor）、Web（首页、创建、列表、卡页、文档页、步骤页、整页、包、编辑、确认、样例、健康检查）
- 样例：`examples/service-checklist-case.json`（深圳市居住证首次申领，虚构数据）
- 测试：契约、事实、模型、门禁、流程五组，纯函数重放 94 项全过
- 证据：`scripts/ci_evidence.py` 合成 HTTP 双跑一致性 + 门禁失败注入 + 缺配置探测
- 文档：README 中英、CHANGELOG、AGENTS、AI 能力说明、`.env.example`
- CI：Linux 双版本（3.10 / 3.12）Lint → Compile → Test → 合成证据 → 结构/包校验 → 产物上传

## 样例基线

- 结论 needs_prereq，原因 R-RES-01 / R-PHOTO-01
- 材料 8 项、待补 4 项、步骤 6 步、前置等待 120 天、预计取证 2027-04-25
- 门禁 24/24，报告 5692 字节，包 4428 字节，`report_id=SVC-C5F2955D48DC`

## 未做

- 阶段 C：四能力补强（故障注入面、部署说明、性能口径、审计样例）与 85 分自检
