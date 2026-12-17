# W035　外部 body 关系错误在封存后拒绝

## 任务要求（PM）

**[方案](W035/plan.md)待独立复核，尚未修改产品。** 开发分支为 `codex/w035-body-rejection-phase`，基线为 W034 合并版 `814a1fd9965c03261b3738e0b6f31da5847c8ec1`。承接 [W034](W034-stage2-failure-closure.md)。对同一份已正确绑定的输入，使用者应能查到可信的本地基线、错误的外部关系及其来源，运行不得交付正常版图。范围限 M1 合成样本。沿用 [W003 失败合同](W003/contracts.md)、[逐案断言](../../tests/fixtures/w003_m1/failures/cases.json)和[架构](../architecture.md) §2.3、§2.6–2.7、§3、§8、§9。W016 缺少 tapcell 的只读分析仍可保留外部关系未知。

### PM 修复前实测

在 `11a3a48` 运行[八案核对脚本](W035/check_body.py)，[终态读回](W035/body-readback.json)中三项读取反例符合合同，五项外部关系反例都在 Stage 2 提前拒绝。八案均可按运行编号读回拒绝记录，无正常导出。脚本实际退出码为 1。

**另一个必须核对的差异。** 把 TN.ext 从 BTAP_N 改为 BTAP_P 后，`body_wrong_type` 最终记录的是 `BodyUniqueMatchFailure`，样本要求 `BodyTypeMismatch`。修复后须同时核对主因和封存阶段，并证明真实多义的 `body_ambiguous` 仍报告 `BodyUniqueMatchFailure`。见[方案复核输入](W035/pm-notes.md)。

**[合并版混合反例](W035/pm-notes.md#合并版边界实测)。** 错轨掩盖了必需坐标缺失。修复后须由坐标错误阻止封存，并读回对应的字段和摘要。C14 在同一 head 上的复用、重放、改绑冲突和禁止导出已通过，仍需改用错轨实物验证。

### 先复核方案

从 [W034 合并版](https://github.com/LucianoHoult/Layauto/commit/814a1fd9965c03261b3738e0b6f31da5847c8ec1) 跟读正常、错轨和未接续三案。合并版与受审版本的树相同。方案须由未参与设计者复核，明确以下三处处理。

1. [外部观测](../../layauto_v2/derive/body_relations.py)可能记录完整路径和矛盾声明，也可能只有部分事实。说明哪些本地事实能独立认证，哪些外部字段无法成立。不得伪造路径、连通边、来源或通过状态。
2. [Stage 2](../../layauto_v2/normalization/stage2.py) 当前遇到端子关系错误即中止，[初始状态](../../layauto_v2/normalization/initial_state.py)又要求可读的端子事实。说明如何在不放宽输入和逐层校验的情况下，为合格本地事实建立 v0 并原子封存。若存在独立的封存前错误，仍须早拒。
3. 核查后续规划和 T04、T05、T08 对外部证据的使用。[规则审计](../../layauto_v2/constraints/audit.py)可能汇总为通用违规，[正式关闭](../../layauto_v2/repository/publication.py)取首项原因及首个来源。须让用户按 run ID 查到原始错误码、位置和实际阶段。说明已有 head 复用、失败重放及导出禁止如何验证。

### 验收项

| 实际输入 | 预期结果 |
| --- | --- |
| 缺算子、缺上下文、来源错绑 | 三案分别按样本原码在封存前拒绝。新 lineage 无 context 或 head。C08–C10 的 W034 行为保持。 |
| 类型不符、未接续、多义、包围不足、错轨 | 五案分别读回有效 context、稳定 v0、`sealed_no_publication` RunRecord、原始错误与 `terminal/reject`。无 ECO、无正常导出清单，错误关系不能被后续消费者当作已验证事实。 |
| 正常样本与复用 | 同一绑定下复用已发布版本，不重建或改写旧基线。重绑冲突仍然拒绝。正常运行保持 `no_change`、空 ECO、`requires_review`。 |

使用公开入口跑真实文件副本。保留 W014 组件诊断及 W026 的位置和来源检查，说明错轨和包围两项断言为何随阶段变更。[W032 原脚本](https://github.com/LucianoHoult/Layauto/blob/00c6ff7f79ae5ef19cbdd036c4437c0b8212b0df/docs/tasks/W032/rejection.py)的两案均须匹配并退出 0。其余案例另附读回证据。不得改写原脚本或样本判据。

按[验证分工](../collaboration/rules.md#verification-reuse)交回方案、独立复核、受测版本、定向验证和未覆盖项。PM 在实际集成版核对组合路径与阶段回归，再回到 [W032](W032-m1-no-change-acceptance.md) 复核 M1 退出条件。

### 独立复核会话启动指令

> 在 `codex/w035-body-rejection-phase` 以独立 reviewer 身份复核 W035 方案。核对 [plan.md](W035/plan.md)、W003 逐案合同、[实物读回](W035/body-readback.json)、[组件证据](W035/body-components.json)、[混合反例和对照](W035/boundary-baseline.json)及实际代码。重点找出不应封存却被放行的混合错误、主因丢失、错误 head 复用、未执行规则误报和错误导出风险。将版本、证据、复核结论与具体 findings 写入 `docs/tasks/W035/plan-review.md`，不要修改受审方案或产品。无需重复阶段全量。

### 执行会话启动指令

> 按 Layauto 规范在 `codex/w035-body-rejection-phase` 执行 W035。核对基线含 `814a1fd`，阅读任务卡、方案、PM 实测、W003 和架构原文。先确认 `docs/tasks/W035/plan-review.md` 的结论和阻塞项处置，再按通过复核的方案实施。保留 W034 早拒、W014 只读和 W026 定位断言，交付八案、混合错误、正常交付与重放对照。不得修改原始判据或直接合并 main。
