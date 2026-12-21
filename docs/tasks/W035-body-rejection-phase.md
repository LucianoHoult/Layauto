# W035　外部 body 关系错误在封存后拒绝

## 任务要求（PM）

**[第二版方案](W035/plan.md)待独立复核，尚未修改产品。** 开发分支为 `codex/w035-body-rejection-phase`，基线为 W034 合并版 `814a1fd9965c03261b3738e0b6f31da5847c8ec1`。承接 [W034](W034-stage2-failure-closure.md)。对同一份已正确绑定的输入，使用者应能查到可信的本地基线、错误的外部关系及其来源，运行不得交付正常版图。范围限 M1 合成样本。沿用 [W003 失败合同](W003/contracts.md)、[逐案断言](../../tests/fixtures/w003_m1/failures/cases.json)和[架构](../architecture.md) §2.3、§2.6–2.7、§3、§8、§9。W016 缺少 tapcell 的只读分析仍可保留外部关系未知。

### PM 修复前实测

在 `11a3a48` 运行[首版八案脚本](https://github.com/LucianoHoult/Layauto/blob/d337eb3cd71c5d1b4e696ee9bc737058dcb27c96/docs/tasks/W035/check_body.py)，[终态读回](W035/body-readback.json)中三项读取反例符合合同，五项外部关系反例都在 Stage 2 提前拒绝。八案均可按运行编号读回拒绝记录，无正常导出。脚本实际退出码为 1。

**另一个必须核对的差异。** 把 TN.ext 从 BTAP_N 改为 BTAP_P 后，`body_wrong_type` 最终记录的是 `BodyUniqueMatchFailure`，样本要求 `BodyTypeMismatch`。修复后须同时核对主因和封存阶段，并证明真实多义的 `body_ambiguous` 仍报告 `BodyUniqueMatchFailure`。见[方案复核输入](W035/pm-notes.md)。

**[合并版混合反例](W035/pm-notes.md#合并版边界实测)。** 错轨掩盖了必需坐标缺失。修复后须由坐标错误阻止封存，并读回对应的字段和摘要。C14 在同一 head 上的复用、重放、改绑冲突和禁止导出已通过，仍需改用错轨实物验证。

### 首轮复核处置（PM）

接受 [36ffc62 的六项意见](W035/plan-review.md)。原方案不进入实施。以下是 PM 处置，复核结论由独立 reviewer 维护。见[复现记录与命令](W035/pm-notes.md#第二版复核准备)。

| 编号 | 处理与复核要求 |
| --- | --- |
| R1 高 | 先完成本地 rail 及其他本地核验，显式传递阻塞项。错型叠加 45.05 nm 局部错绑和跨器件混合反例均须早拒。无观测保持未知 |
| R2 高 | 限定 active 包围的早拒范围。C15 保留 v0 和 T05 独立测量，叠加错轨时保留两项违规 |
| R3 中 | 按实际端子支持和因果关系归因，检查未被关联的 tap。保留异型重叠早拒及独立规划失败 |
| R4 中 | 冻结与读回分别证明诊断完整性，补同摘要错对象、漏项、跨运行复用和重放反例 |
| R5 中 | [八案脚本](W035/check_body.py)已加强。产品须在签发正式关闭材料前核查规则报告与外部问题的一致性 |
| R6 中 | W035 验收关闭后、终结前的公开导出拒绝。内部写盘问题由 [W036](W036-export-eligibility.md) 独立跟进，尚未修复 |

### 复核依据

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

> 在 `codex/w035-body-rejection-phase` 独立复核 W035 第二版。以 `36ffc62` 为首轮结论，对照其后差异、任务卡、方案、PM 证据、W003、架构与实际代码。逐项复核 R1–R6，重点检验早拒主因、C15 及其混合反例、快照完整性和规则假通过。核对 W036 分工是否留下公开路径缺口。只新增 `docs/tasks/W035/plan-review-v2.md`，记录受审 SHA、逐项结论、仍阻塞实施的问题、需在实现后验证的断言及能否进入实施。保留首轮复核，不改产品和方案，按证据身份复用已有结果，无需双全量。

### 执行会话启动指令

> 按 Layauto 规范在 `codex/w035-body-rejection-phase` 执行 W035。核对基线含 `814a1fd`，阅读任务卡、方案、PM 实测、W003 和架构原文。先确认 `docs/tasks/W035/plan-review-v2.md` 明确允许实施，核对首轮和复核阻塞项的处置，再按通过复核的方案实施。保留 W034 早拒、W014 只读和 W026 定位断言，交付八案、混合错误、正常交付与重放对照。不得修改原始判据或直接合并 main。
