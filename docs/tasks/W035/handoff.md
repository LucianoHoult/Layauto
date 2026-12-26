# W035 执行交付，待独立代码复核 / PM 验收

分支 `codex/w035-body-rejection-phase`，交接起点提交 `f7299efb2e5d15acfda75f4bb398078371deec88`，主线基线 `814a1fd9965c03261b3738e0b6f31da5847c8ec1`（W034 合并点）。严格依据 PM 批准且二轮复核零阻塞通过的[第二版实施方案](plan.md)（Git blob `4edc4c97e8c8c59bc2d3bdb24d3b0c151ade1563`）、[一轮复核](plan-review.md)、[二轮复核](plan-review-v2.md)、[PM 说明](pm-notes.md)、[任务卡](../W035-body-rejection-phase.md)、[架构](../../architecture.md) §2.3–2.7 / §3.6–3.8 / §8 / §9.2 / §10.1 及 [W003 合同](../W003/contracts.md)完成产品实现与正式测试交付。未修改架构合同、W003/W032 原始判据、两轮独立复核文件、历史基线读回、`pyproject.toml` 或 PM 维护指针；未代写独立代码 Review 或 PM 验收结论，未合并 `main`。

[第二版方案](plan.md) · [一轮复核](plan-review.md) · [二轮复核](plan-review-v2.md) · [八案修复后读回](body-readback-after.json) · [边界修复后读回](boundary-after.json) · [组件范围修复后读回](scope-after.json) · [W032 原脚本修复后读回](w032-rejection-after.json) · [校验清单](SHA256SUMS)

---

## 1. 实际修改范围和设计落实情况

### 1.1 产品代码（9 个文件，均在 `layauto_v2/` 下）

1. [`layauto_v2/domain/publication.py`](../../../layauto_v2/domain/publication.py)
   - 定义 `EXTERNAL_BODY_ISSUES_VERSION = 1`、封闭外部检查集合 `EXTERNAL_BODY_CHECKS`（7 类）、检查到错误码的一一映射 `EXTERNAL_CHECK_CODES`、条目必备字段 `EXTERNAL_ISSUE_FIELDS` 与 `SnapshotDiagnosticError(ValueError)`。
   - 实现 `validate_external_body_issues_structure` 与 `BaselineSnapshot.__post_init__` 结构不变量校验：核验 `schema_version == 1`、非空有序元组、连续求值序号 `0..N-1`、`category == 'binding'`、完整 7 字段 `SourceRef`（含 64 位小写十六进制 `sha256` 与 JSON Pointer `field`）、唯一非空 `object_ids`、对齐的 `device_ids` 与 `association_indices`（仅未关联外部 tap 允许无器件但必须保留 `tap_id` 与 `object_ids`）、5 元物理路径 `path_objects`，以及同次捕获相关对象上的无环因果 DAG `cause_ordinals`。
   - 实现 `order_external_body_issues`：在所选相关子集内以最小序号优先的拓扑排序把直接原因排在派生后果之前，同时保持无关对象的原求值次序；正常无外部问题的快照不增加 `checks.external_body_issues` 键，保持原 `ContentRef` 不变。
2. [`layauto_v2/derive/body_relations.py`](../../../layauto_v2/derive/body_relations.py)
   - 保持 `evaluate_body`、`evaluate_body_operands` 及全部既有 W014 对外接口、只读不变量和诊断相对次序不变；新增两步核验核心 `_evaluate_body_core` 及 `audit_body_relations`、`audit_body_operands`、`audit_body_from_stage2_draft`。
   - **第一步（全量本地独立核验）**：先遍历文档来源/profile/单位、`local_bindings`、唯一 `FRAME`、外部图形越界、本地及外部异型重叠、关联基数与全部器件的通道/active、同型本地 body 唯一包围与 `>= 10 nm` 余量、物理节点/分量定位、本地对象存在性与层类型（`local_rail` 必须为 `M1`，`LI` 不可冒充）、以及每条有效本地 `M1` rail 对受支持 query 长方形的精确有理数比对。因前置本地类型不符而无法执行的 `M1` 核验显式记为 `'blocked'`（`applicable=False`），绝不当作通过；任何外部失败均不跳过同器件或另一器件的本地核验，也不跳过未引用对象。
   - **第二步（外部关系与因果绑定）**：审计全部外部 tap（含未引用 tap）及逐器件外部类型、边界接续、tap 关联匹配与 `expected_semantic_rail` 语义声明对比；仅当 `local_verified` 为真且无 `blocking_issues` 时，生成带同次捕获因果链接 `cause_ordinals` 的不可变 `external_issues`（例如外部错型 `external_object_type` 作为该 tap `external_tap_unique_match` 的直接原因）。
   - 实现冻结前完整性核验 `verify_candidate_body_diagnostics` 与读回独立完整性核验 `verify_snapshot_body_diagnostics`：从绑定的 `body` 原文、工具捕获来源、本地几何记录、物理连通图、通道与网络标注重新求值预期问题并逐项核对六个 `D/G/S` 独立本地定位、两条 `B` 路径、只读标志、`local_graph_union=false`、`production_matched_body_evidence=false` 与 `lvs_status`，不从待验证条目反推完整性。
3. [`layauto_v2/normalization/stage2.py`](../../../layauto_v2/normalization/stage2.py)
   - 为 `Stage2AssemblyError` 增加显式 `blocking_issue`（校验其属于原组件 `result.issues`）。
   - 在 `Stage2Facts.__post_init__` 中保持 `TerminalRelationsResult` 原状态与全量 `issues` 不变（不把带外部问题的组件改报 `'success'`），按既有组件次序与稳定器件/关联/检查次序提取首个不可封存项 `blocking[0]` 并显式传入 `Stage2AssemblyError`；仅存在可后移外部问题且本地事实全部独立成立时保留端子草稿并携带 `external_body_issues` 进入候选构建。
4. [`layauto_v2/state/mutation.py`](../../../layauto_v2/state/mutation.py) 与 [`layauto_v2/normalization/initial_state.py`](../../../layauto_v2/normalization/initial_state.py)
   - 在只读生产者候选 `ProposedInitialState` / `_AssembledInitialState` 上传递不可变 `external_body_issues: tuple[FrozenMap, ...]`。
5. [`layauto_v2/state/snapshot.py`](../../../layauto_v2/state/snapshot.py)
   - 在 `snapshot_state` 冻结前调用 `verify_candidate_body_diagnostics`；仅当存在已核实的外部问题时写入 `checks['external_body_issues'] = FrozenMap({'schema_version': 1, 'items': verified_external})`，正常快照不加键。
6. [`layauto_v2/planning/no_change.py`](../../../layauto_v2/planning/no_change.py)
   - 在 `plan_no_change` 的 `_terminal_observations` 中，当某器件 `B` 端缺乏已建立支持或与目标不一致时，仅在该器件 `B` 端的通用派生诊断（`MissingExtractionFact` / `ExtractionRelationMismatch`）之前插入与该器件关联且经因果拓扑排序的原始外部 `AuditIssue`；`C13`（`_difference_issues`）、目标语义差异与 `C16`（`recognition_observations`）等独立规划原因保持原顺序排在前面，外部问题仍完整保留在快照中可追溯。
7. [`layauto_v2/constraints/audit.py`](../../../layauto_v2/constraints/audit.py)
   - 在 `freeze_rule_audit` 中按真实规则观测证据匹配快照外部问题：`T04.body` 的 `body_to_rail` 违规（核对完整 6 对象路径与关联来源）、`T05.contact_enclosure` 的 `external_enclosure` 违规（核对 tap、候选导体与 `/shapes/i` 来源）、以及未引用问题 tap 在 `T05.contact_enclosure` 触发的 `UnconfirmedConnectorMatch`（`indeterminate`），将外部原码与原位置排在对应规则派生通用诊断之前，原样保留其余规则结果与独立违规（如 `C15`）。
   - 对未匹配到真实规则证据的快照外部问题（例如注入同版本全通过或缺失对应违规证据的报告），原样保留全部实测 `checks` 行与既有独立异常（如 `PredicateExecutionError`），在尾部追加因果有序的原始外部问题及 `InconsistentExternalBodyAudit`（指向快照 `/checks/external_body_issues` 与原始外部来源）。
8. [`layauto_v2/pipeline.py`](../../../layauto_v2/pipeline.py)
   - `publish_stage2`：使用 `Stage2AssemblyError.blocking_issue` 生成 Stage 2 `StageFailure`，不再盲取全体 `issues[0]`。
   - `open_constraint_context`：独立认证 `drawn`、`derived`、`rules`、`physical` 与 `body_evidence`（核对 `config.inputs`、`snapshot.binding['sources']`、`tool.sources` 角色/URI/SHA-256 及原始字节解码一致性，绑定不符抛 `RepositoryConflict('BindingConflict', ...)`），并调用 `verify_snapshot_body_diagnostics` 核对快照诊断完整性（快照内部审计损坏抛 `SnapshotDiagnosticError`，在已封存运行的 `prepare_stage5` 中按 `InternalStageFailure` 正式关闭，不伪造物理错误，也不将运行悬在 `sealed_open`）。
   - `prepare_stage5`：规划失败时不调用 `check_rules`（调用次数为 `0`，`rule_ref=None`）；规划通过时调用一次 `check_rules`，核过 `version` 与 `catalog` 后将同一快照的 `external_issues` 传入 `freeze_rule_audit`，经正式关闭形成 `sealed_no_publication`，杜绝错误 `no_change`。

### 1.2 测试与证据文件

- 更新既有契约测试 2 处（保留原有 URI、字段、SHA-256、独立几何余量及 `local_graph_union` 断言，将过早封存前无 head 断言更新为封存稳定 v0 后在 Stage 5 对应规则拒绝）：
  - [`tests/contracts/test_w026_devices.py`](../../../tests/contracts/test_w026_devices.py)（`test_wrong_external_rail_rejected_at_stage5_after_sealing`）
  - [`tests/contracts/test_w026_package.py`](../../../tests/contracts/test_w026_package.py)（`test_touching_external_rail_rejected_at_stage5_after_sealing`）
- 新增正式测试文件 6 个：
  - [`tests/unit/test_w035_external_body_diagnostics.py`](../../../tests/unit/test_w035_external_body_diagnostics.py)
  - [`tests/contracts/test_w035_mixed_early_rejection.py`](../../../tests/contracts/test_w035_mixed_early_rejection.py)
  - [`tests/contracts/test_w035_local_and_orphan_boundaries.py`](../../../tests/contracts/test_w035_local_and_orphan_boundaries.py)
  - [`tests/contracts/test_w035_c13_c16_combined.py`](../../../tests/contracts/test_w035_c13_c16_combined.py)
  - [`tests/contracts/test_w035_stage4_reuse_and_tamper.py`](../../../tests/contracts/test_w035_stage4_reuse_and_tamper.py)
  - [`tests/contracts/test_w035_stage5_objects_and_guards.py`](../../../tests/contracts/test_w035_stage5_objects_and_guards.py)
- 新增修复后读回与身份清单 5 份（未改动任何修复前基线文件）：
  - [`docs/tasks/W035/scope-after.json`](scope-after.json)、[`docs/tasks/W035/body-readback-after.json`](body-readback-after.json)、[`docs/tasks/W035/boundary-after.json`](boundary-after.json)、[`docs/tasks/W035/w032-rejection-after.json`](w032-rejection-after.json)、[`docs/tasks/W035/SHA256SUMS`](SHA256SUMS)。

---

## 2. R1–R6 与 V2-01 逐项处置

| 复核项 | 处置落实与实测验证 |
| --- | --- |
| **R1**（本地/外部混合错误不得误封存，无 M1 观测对照，W016 兼容） | 两步求值先对全部器件/关联完成本地核验，再通过 `Stage2AssemblyError.blocking_issue` 显式传递首个阻塞项。实测三组混合输入全部封存前早拒且无 head/context/ECO：（1）`45.05 nm` M1 query + `TN.ext` 错型 → `BodyTargetRailMismatch` @ `/associations/0/local_rail`；（2）`MN0` 错轨 + `MP0` `local_rail=LN(LI)` → `BodyTypeMismatch` @ `/associations/1`（跳过的 M1 检查记为 `blocked`）；（3）`body_wrong_rail` + 缺 `BTAP_N` 坐标投影 → `RequiredProjectionUnavailable` @ `/coordinate_projection/layers/BTAP_N`（[`boundary-after.json`](boundary-after.json) `mixed` 退出 `0`）。无 M1 观测对照不虚构错绑，封存 v0 后由 Stage 4 `MissingExtractionFact` 拒绝；W016 `not_selected` 保持只读 `completed` / `B` 端 `indeterminate`。见 [`test_w035_mixed_early_rejection.py`](../../../tests/contracts/test_w035_mixed_early_rejection.py)、[`test_w035_local_and_orphan_boundaries.py`](../../../tests/contracts/test_w035_local_and_orphan_boundaries.py)、[`scope-after.json`](scope-after.json)。 |
| **R2**（本地 active 包围早拒 vs W010 C15 / C13 / C16 后移边界） | 本地 active 缺唯一同型 body（`BodyUniqueMatchFailure` @ `/associations/0/local_body`）或 `< 10 nm`（`BodyActiveEnclosureFailure` @ `/associations/0/local_body`）保留早拒；`C15`（GDS 偏移 `2096`/`1648` 的 VIA0 对 LI 余量 `-3 nm < 1 nm`）单独违规保持封存后 Stage 5 仅 `T05` 违规，叠加 `body_wrong_rail` 时封存 v0 并在 Stage 5 同时保留 `T04.body` 与 `T05.contact_enclosure` 两条独立违规；`C13`、`C16` 单独或叠加外部错型均允许建立 v0 并保持 Stage 4 首因分别为 `UnsupportedTargetAxis`、`ExtractionCountMismatch`（规则调用为 `0`）。见 [`test_w027_cases.py`](../../../tests/contracts/test_w027_cases.py)、[`test_w035_c13_c16_combined.py`](../../../tests/contracts/test_w035_c13_c16_combined.py)、[`test_w035_stage5_objects_and_guards.py`](../../../tests/contracts/test_w035_stage5_objects_and_guards.py)。 |
| **R3**（五案 Stage 4/5 精确分流、因果主因、未引用 tap 与异型重叠） | 错型（`BodyTypeMismatch` @ `/associations/0`，保留 `/shapes/4` 次因及 4 个未计算 `None` 字段）、未接续（`BodyContinuationMismatch` @ `/associations/0`，保留 `0 nm` 边长与可得 tap 余量）、多义（`BodyUniqueMatchFailure` @ `/shapes/4`，保留两个不同候选 ID 及另两条诊断）均在 Stage 4 拒绝，`check_rules` 调用 `0` 次，`rule_ref=None`，`MP0.B` 保持独立 `VDD` 证据；外部包围不足（`BodyTapEnclosureFailure` @ `/shapes/4`，`T05` 余量 `0 < 1 nm`）与错轨（`BodyTargetRailMismatch` @ `/associations/0/expected_semantic_rail`，`T04` 声明 `VDD` vs 实测 `VSS`）均在 Stage 5 拒绝，`check_rules` 调用 `1` 次，另九条规则通过，`T08` 实测与 CDL 均为 `VSS`。外部异型重叠（`BodyOppositeTypeOverlap` @ `/shapes`）保持早拒；未引用 `orphan` tap（`/shapes/6`）在两条 B 路径成立时进入 Stage 5，保留 `T05` 的 `UnconfirmedConnectorMatch`、`indeterminate` 状态及首因 `/shapes/6` `BodyUniqueMatchFailure`。 |
| **R4**（`checks.external_body_issues` 版本 1 快照完整性、防篡改与跨运行复用/重放） | 正常快照无新键、`ContentRef` 不变；异常快照往返编解码 `ContentRef` 一致且冻结后无可写别名。读回从绑定原文与本地状态独立重算预期问题：缺键、空集合、删去次因并重算 SHA-256、重排、同摘要错字段/对象、跨捕获 SHA 替换、未知 `schema_version` 或字段类型错误均被 `SnapshotDiagnosticError` 拦截，已封存运行在 `run_stage5` 中按 `InternalStageFailure` 关闭而不伪造物理错误。对 `body_wrong_type`（Stage 4）与 `body_wrong_rail`（Stage 5）实测捕获后删盘、首次仅建 1 份 v0、复用相对 `InputsReady` 仅增 `attempt` + `sealed_context`、Stage 2/5/6 同键重放零增量、同键异内容 `IdempotencyConflict`、`_fault_injector` 切换故障原子回滚，以及改绑 body 指定旧 head 报 `BindingConflict` 且原 head 与既有终态不变。见 [`test_w035_stage4_reuse_and_tamper.py`](../../../tests/contracts/test_w035_stage4_reuse_and_tamper.py)、[`test_w035_stage5_objects_and_guards.py`](../../../tests/contracts/test_w035_stage5_objects_and_guards.py)、[`boundary-after.json`](boundary-after.json)。 |
| **R5**（真实调用计数、W026 断言更新与 `prepare_stage5` 防伪通过守卫） | 所有 Stage 4/5 分流测试均以 `check_rules` 实际调用计数验证（Stage 4 为 `0`，Stage 5 为 `1`）。更新 W026 两项旧早拒断言并保留全部字段、摘要与几何余量核验。在 `prepare_stage5` / `freeze_rule_audit` 实测注入同版本全通过 `RuleReport` 及注入缺失对应违规观测但带独立 `PredicateExecutionError` 的 `RuleReport`：均原样保留实测 `checks` 行与独立异常，追加原始外部问题及 `InconsistentExternalBodyAudit`，正式关闭为 `sealed_no_publication`，绝不产生 `no_change` 或悬留 `sealed_open`。 |
| **R6**（关闭后终结前公开导出阻断、夹带清单冲突、正常链与 W036 边界） | 对 Stage 4 失败、Stage 5 失败、防伪守卫关闭及跨运行复用失败均在 Stage 5 关闭后、Stage 6 终结前调用公开 `export_core_artifacts`，全部报 `ExportError(code='RunNotExportable')`，仓库快照与 `outputs/` 目录不变；终结时夹带正常三件套回执报 `RepositoryConflict(code='BindingConflict')`；无产物终结读回 `terminal` / `reject`、原 `failure_ref`、稳定 v0、空 ECO、无 `manifest`/`validation`/`reporting`（终态后再试导出报 `RunNotClosed`）。正常对照与 W032 `reproduce.py` 走通 `no_change`、空 ECO、三件核心产物及 `requires_review`。内部 `export_snapshot` / `publish_set` 写盘资格加固按边界留归 [W036](../W036-export-eligibility.md)。 |
| **V2-01**（在修复后的两套真实失败快照上核验完整对象路径、节点/分量归属及错配反例） | 在修复后真实封存并进入 Stage 5 的 `body_wrong_rail` 与 `body_enclosure` 两套失败快照上，独立从原始 `source.gds` 字节偏移、`body/context.json` 局部绑定和物理连通图定位 `MN0` 的 `T04.body` 完整 6 对象路径 `('MN0', local_body_record_id, 'BN.ext', 'TN.ext', 'MN.ext', rail_record_id)` 与 `T08.terminal_graph` 的 4 元组 `('MN0', 'B', body_node_id, body_component_id)` 并验证通过；同时保留整组错配与局部外部对象/分量错配两类反例（保持网络名和来源不变）在两套真实失败快照上均被拒绝。见 [`test_w035_stage5_objects_and_guards.py`](../../../tests/contracts/test_w035_stage5_objects_and_guards.py) 与 [`body-readback-after.json`](body-readback-after.json)。 |

---

## 3. 修复前后八案、W032 原脚本及混合反例结果对照

### 3.1 W003 八项 body 用例（[`body-readback.json`](body-readback.json) / [`readback-v2-baseline.json`](readback-v2-baseline.json) vs [`body-readback-after.json`](body-readback-after.json)）

| 用例 | 合同阶段与预期码 | 修复前（`814a1fd` / `f7299ef`） | 修复后（W035） |
| --- | --- | --- | --- |
| `missing_body_operator` | `pre_context` · `RequiredBodyOperatorUnavailable` | `stage1` · `precontext_failure` · `matches=true` | `stage1` · `precontext_failure` · `/physical/body_context_profile/operator_ref` · `rule_calls=0` · `matches=true` |
| `missing_body_context` | `pre_context` · `RequiredBodyContextUnavailable` | `stage1` · `precontext_failure` · `matches=true` | `stage1` · `precontext_failure` · `body/context.json` · `rule_calls=0` · `matches=true` |
| `body_wrong_binding` | `pre_context` · `BodySourceBindingMismatch` | `stage1` · `precontext_failure` · `matches=true` | `stage1` · `precontext_failure` · `/source_gds/sha256` · `rule_calls=0` · `matches=true` |
| `body_wrong_type` | `sealed_no_publication` · `BodyTypeMismatch` | `stage2` 早拒，误报 `BodyUniqueMatchFailure`，无 head，`matches=false` | 封存稳定 `v0`，`stage4` · `sealed_no_publication` · `BodyTypeMismatch` @ `/associations/0`（保留 `/shapes/4` 次因）· `rule_calls=0` · `audit_matches=true` · `matches=true` |
| `body_disconnected` | `sealed_no_publication` · `BodyContinuationMismatch` | `stage2` 早拒，无 head，`matches=false` | 封存稳定 `v0`，`stage4` · `sealed_no_publication` · `BodyContinuationMismatch` @ `/associations/0` · `rule_calls=0` · `audit_matches=true` · `matches=true` |
| `body_ambiguous` | `sealed_no_publication` · `BodyUniqueMatchFailure` | `stage2` 早拒，无 head，`matches=false` | 封存稳定 `v0`，`stage4` · `sealed_no_publication` · `BodyUniqueMatchFailure` @ `/shapes/4` · `rule_calls=0` · `audit_matches=true` · `matches=true` |
| `body_enclosure` | `sealed_no_publication` · `BodyTapEnclosureFailure` | `stage2` 早拒，无 head，`matches=false` | 封存稳定 `v0`，`stage5`（仅 `T05` 违规，另 9 条通过）· `sealed_no_publication` · `BodyTapEnclosureFailure` @ `/shapes/4` · `rule_calls=1` · `audit_matches=true` · `matches=true` |
| `body_wrong_rail` | `sealed_no_publication` · `BodyTargetRailMismatch` | `stage2` 早拒，无 head，`matches=false` | 封存稳定 `v0`，`stage5`（仅 `T04` 违规，另 9 条通过）· `sealed_no_publication` · `BodyTargetRailMismatch` @ `/associations/0/expected_semantic_rail` · `rule_calls=1` · `audit_matches=true` · `matches=true` |

### 3.2 混合反例、跨运行边界与 W032 原脚本对照

| 检查项 | 修复前 | 修复后 |
| --- | --- | --- |
| `probe_scope.py` `partial+type`（`45.05 nm` M1 query + `TN.ext` 错型） | 外部错型提前 `continue` 跳过本地 rail 核验，仅报 `/shapes/4` 与 `/associations/0`（[`scope-baseline.json`](scope-baseline.json)） | 完整产出本地 `BodyTargetRailMismatch` @ `/associations/0/local_rail`（[`scope-after.json`](scope-after.json)），整链 `publish_stage2` 以该本地原因在封存前拒绝 |
| `probe_scope.py` `claim+li`（`MN0` 错轨 + `MP0` `local_rail=LN(LI)`） | 若按码或首项盲放可能被前序错轨掩盖 | 整链 `publish_stage2` 以 `MP0` 本地 `BodyTypeMismatch` @ `/associations/1` 封存前早拒，无 head/context |
| `check_boundaries.py mixed`（`body_wrong_rail` + 缺 `BTAP_N` 投影） | 退出 `1`，被 `BodyTargetRailMismatch` 抢先报错，掩盖坐标缺层（[`boundary-baseline.json`](boundary-baseline.json)） | 退出 `0`，`precontext_failure` · `RequiredProjectionUnavailable` @ `/coordinate_projection/layers/BTAP_N`，无 head/context（[`boundary-after.json`](boundary-after.json)） |
| `check_boundaries.py wrong-rail`（错轨首次封存、复用、关闭后导出阻断、三阶段重放、改绑冲突） | 退出 `1`，首次 run 在 Stage 2 提前终态，无 `SealedContext` | 退出 `0`，`initial` 与 `reuse` 共用唯一 `v0` 且均在 `stage5` 报 `BodyTargetRailMismatch`，关闭后导出报 `RunNotExportable`，三阶段重放仓库不变，改绑报 `BindingConflict` |
| W032 原脚本 `00c6ff7f:docs/tasks/W032/rejection.py` | 退出 `1`：`mapping_many_to_one` 匹配，`body_wrong_rail` 为 `precontext_failure` 不匹配 | 退出 `0`：`mapping_many_to_one`（`stage2` `precontext_failure`）与 `body_wrong_rail`（`stage5` `sealed_no_publication` `BodyTargetRailMismatch`）两案均 `contract_matches=true`（[`w032-rejection-after.json`](w032-rejection-after.json)） |

---

## 4. 测试命令、版本、耗时、退出码与验证复用说明

### 4.1 运行环境

- 主机系统：`Linux 6.18.65 x86_64`（Ubuntu 24.04 云端开发机，4 vCPU）
- 虚拟环境：`/home/antigravity/.virtualenvs/layauto/bin/python`（受 [`docs/tasks/W034/environment.txt`](../W034/environment.txt) 约束安装，`pip check` 退出 `0`）
- 关键版本：`Python 3.12.16`、`pytest 9.2.0`、`mypy 2.4.1`、`PyYAML 6.0.4`、`build 1.6.1`、`klayout 0.30.14`、`gdstk 1.0.3`

### 4.2 本次实跑命令、耗时与退出码

以下所有命令均在禁用字节码与 pytest 缓存（`python -B`、`-p no:cacheprovider`）下对最终受测源码执行：

| 类别 | 命令 | 结果 | 耗时 | 退出码 |
| --- | --- | --- | --- | --- |
| 严格类型检查 | `python -B -m mypy` | `Success: no issues found in 142 source files` | `0.69s`（热）/ `8.1s`（冷） | `0` |
| 构建与干净 wheel 安装 | `python -B -m build --outdir "$tmp/dist"` + 全新 venv 安装 wheel + `python -IB -c "import layauto_v2, layauto_v2.pipeline, layauto_v2.derive.body_relations"` | 产出 `layauto-0.2.0.tar.gz` 与 `layauto-0.2.0-py3-none-any.whl`，隔离模式从 `site-packages` 导入成功 | `34.56s` | `0` |
| W035 探针 · 组件范围 | `PYTHONPATH=.:tests/contracts:docs/tasks/W035 python -B docs/tasks/W035/probe_scope.py > docs/tasks/W035/scope-after.json` | 6 组局部/外部对照符合预期 | `65.97s` | `0` |
| W035 探针 · 校验器自检 | `PYTHONPATH=.:tests/contracts:docs/tasks/W035 python -B docs/tasks/W035/check_probe.py` | 2 组控制通过，22 组篡改审计被拒，3 组 Stage 4 要求零规则调用 | `1.34s` | `0` |
| W035 探针 · 八案全链 | `PYTHONPATH=.:tests/contracts:docs/tasks/W035 python -B docs/tasks/W035/check_body.py --jobs 4 > docs/tasks/W035/body-readback-after.json` | 8/8 `matches=true` | `311.90s` | `0` |
| W035 探针 · 边界/对象/W032 原脚本 | `check_boundaries.py`（`mixed`、`control`、`wrong-rail` → `boundary-after.json`）、`check_objects.py`、`00c6ff7f:docs/tasks/W032/rejection.py`（→ `w032-rejection-after.json`）与 `reproduce.py` | 边界三案全 `matches=true`，对象错配两变体全拒，W032 两案全 `contract_matches=true`，正常链 `requires_review` 完整写出 | `342.96s`（3 路并行）；`reproduce.py` 含于 `491s` W032 组合跑 | `0` |
| W035 新增单元测试 + 架构依赖边界 | `python -B -m pytest -p no:cacheprovider tests/unit/test_w035_external_body_diagnostics.py tests/contracts/test_w006_boundaries.py tests/contracts/test_w023_boundaries.py tests/contracts/test_w024_boundaries.py 'tests/contracts/test_w014_contracts.py::test_new_relation_modules_preserve_read_only_dependency_and_no_io_boundaries'` | `24 passed` | `103.67s` | `0` |
| 全量单元测试回归 | `python -B -m pytest -p no:cacheprovider tests/unit/` | `422 passed`（含 W005/W006/W013/W014/W016/W018/W024/W025/W027/W028/W034/W035） | `441.98s` | `0` |
| W035 契约 · R1 三组混合早拒 | `python -B -m pytest -p no:cacheprovider tests/contracts/test_w035_mixed_early_rejection.py` | `3 passed` | `475.82s` | `0` |
| W035 契约 · 无 M1 观测 / orphan tap / 本地重复包围体 | `python -B -m pytest -p no:cacheprovider tests/contracts/test_w035_local_and_orphan_boundaries.py` | `3 passed` | `315.4s`（前 2 项）+ `158.06s`（第 3 项） | `0` |
| W035 契约 · C13/C16 叠加外部错型 | `python -B -m pytest -p no:cacheprovider tests/contracts/test_w035_c13_c16_combined.py` | `1 passed` | `321.61s` | `0` |
| W035 契约 · Stage 4 复用/重放/快照篡改/导出与夹带阻断/正常对照 | `python -B -m pytest -p no:cacheprovider tests/contracts/test_w035_stage4_reuse_and_tamper.py` | `1 passed`（覆盖 5 类快照篡改 + 复用 + 三阶段重放 + 正常全链） | `483.88s` | `0` |
| W035 契约 · Stage 5 V2-01 两套真实失败快照对象路径/防伪守卫/C15 叠加错轨 | `python -B -m pytest -p no:cacheprovider tests/contracts/test_w035_stage5_objects_and_guards.py` | `2 passed` | `560.07s` | `0` |
| 定向契约回归 · W014 / W016 / W019 | `test_analysis_body_parity.py`（`1 passed`）、`test_w014_body_scope.py`（`11 passed`）、`test_w019_analysis_occupancy.py`（`12 passed`） | `24 passed` | `352.9s` + `98.13s` | `0` |
| 定向契约回归 · W023 初始化与复用 | `test_w023_publication.py` 全 13 项（按每进程 `<= 2` 次组装分片并行） | `13 passed`（`9 + 1 + 1 + 2`） | `430.49s` + `305.99s` | `0` |
| 定向契约回归 · W026 器件与包规则 | `test_w026_devices.py` 全 6 项 + `test_w026_package.py` 更新项及 `cut_gap` | `8 passed` | `316.35s` + `324.83s` + `300.84s` | `0` |
| 定向契约回归 · W027 Stage 4/5（含 C13–C16） | `test_w027_planning.py`（`3 passed`）、`test_w027_boundaries.py`（`9 passed`）、`test_w027_cases.py` 全 10 项（`5 + 5 passed`） | `22 passed` | `494.64s` + `487.46s` + `321.52s` + `337.27s` | `0` |
| 定向契约回归 · W028 公开导出 | `python -B -m pytest -p no:cacheprovider tests/contracts/test_w028_export.py` | `13 passed` | `401.78s` | `0` |
| 定向契约回归 · W034 Stage 2 拒绝关闭（含 C08–C10） | `test_w034_stage2_failure.py` 全 16 项（3 路并行：`6 + 4 + 6`） | `16 passed` | `492.86s` | `0` |

### 4.3 按项目 `verification-reuse` 规则的证据分类

- **本次实跑**：上表全部 W035 新增单测与契约测试、八案/边界/范围/校验器探针、W032 原 `rejection.py` 与 `reproduce.py`、全量 `tests/unit/`（422 项）、受影响的 W014/W016/W019/W023/W026/W027/W028/W034 契约与架构依赖边界测试、`mypy` 严格类型检查及 `python -m build` 干净 wheel 安装验证。
- **按身份采信**：
  - 修复前基线事实按相同输入与交接前源码身份（`layauto_v2` tree `fceab7db1b0e1f0190c863c9b3e181223ac58a68`、`pyproject.toml` blob `b0051b76abd86c85f61f0c46094b6bbd0143d8e9`）采信 PM 与两轮复核记录的 [`body-readback.json`](body-readback.json)、[`readback-v2-baseline.json`](readback-v2-baseline.json)、[`boundary-baseline.json`](boundary-baseline.json)、[`scope-baseline.json`](scope-baseline.json)、[`body-components.json`](body-components.json) 及 [W034 复核证据](../W034/R2.sha256)（启动时 `sha256sum --quiet -c docs/tasks/W034/R2.sha256` 退出 `0`）。
  - 未触及模块的契约测试（W005–W013 底层读取/几何/局部连通 wire 编解码、W018 投影轴、W025 LI 间距、W029–W031 独立 Stage 6 校验/报告细项，其对应源码在 `git diff 814a1fd` 中零修改）在子任务交付阶段按未变更模块身份与本次全量 `tests/unit/` + W032 `reproduce.py` 端到端正常链覆盖采信。
- **未覆盖范围**：见第 6 节（双解释器 `Python 3.10` + `3.12` 全量回归按规范留归 PM 阶段集成验收；内部写盘函数资格加固留归 W036；真实 PDK / 商用 EDA 未涉及）。
- **补跑触发条件**：
  1. 独立代码复核或合并准备期间，若 [`SHA256SUMS`](SHA256SUMS) 所列任一产品文件、测试文件、`pyproject.toml` 或依赖版本发生变化，须重跑受影响契约测试、`check_body.py`、`check_boundaries.py`、W032 `rejection.py` 与 `mypy`。
  2. 与 `main` 或其他并行分支（如 W036）集成合并产生阶段验收候选版本时，触发双支持解释器全套测试矩阵。

---

## 5. 受测源码身份及证据位置

- 主线基线提交：`814a1fd9965c03261b3738e0b6f31da5847c8ec1`
- 交接起点提交：`f7299efb2e5d15acfda75f4bb398078371deec88`
- W032 原脚本来源：`00c6ff7f79ae5ef19cbdd036c4437c0b8212b0df:docs/tasks/W032/rejection.py`（Git blob `a8a29ab4554aa591583078bbb74d6b2349bac5a2`）与 `reproduce.py`（Git blob `a8a6e358615712fa98e95da37ca3a6b822527fd4`）
- `pyproject.toml`：未修改（Git blob `b0051b76abd86c85f61f0c46094b6bbd0143d8e9`，SHA-256 `f41dc08656e31363fae5e4188a629bf8a892300c3d74e562d20f32173721f061`）
- 全部受测产品源码、更新/新增测试与修复后 JSON 读回的逐文件 SHA-256 固定于 [`docs/tasks/W035/SHA256SUMS`](SHA256SUMS)（可通过 `sha256sum --quiet -c docs/tasks/W035/SHA256SUMS` 一键核对）：
  - 八案修复后读回：[`docs/tasks/W035/body-readback-after.json`](body-readback-after.json)
  - 边界与复用修复后读回：[`docs/tasks/W035/boundary-after.json`](boundary-after.json)
  - 组件范围修复后读回：[`docs/tasks/W035/scope-after.json`](scope-after.json)
  - W032 原脚本修复后读回：[`docs/tasks/W035/w032-rejection-after.json`](w032-rejection-after.json)

---

## 6. 未覆盖范围、遗留风险及下一步

1. **未覆盖范围**
   - **双解释器全量回归**：本次在 Linux `Python 3.12.16` 完成了全量 `tests/unit/`、W035 全套契约测试与受影响契约回归；按 [`docs/collaboration/rules.md#verification-reuse`](../../collaboration/rules.md#verification-reuse) 与任务要求，`Python 3.10` + `Python 3.12` 双解释器全套矩阵留给 PM 阶段集成验收执行。
   - **W036 内部写盘入口加固**：公开入口 `pipeline.export_core_artifacts` 在关闭后终结前对所有失败运行（Stage 4、Stage 5、防伪守卫关闭及复用运行）均已核实拒绝（`RunNotExportable`），但内部 `layauto_v2.export.core.export_snapshot` / `publish_set` 的写盘前记录资格独立复核按范围限制由 [W036](../W036-export-eligibility.md) 另行实施，W035 未新增任何绕过公开入口的导出调用方。
   - **单次完整捕获 wire 成本**：`build_terminal_relations` 既有 ~136 MB W010 输入封包校验耗时属历史单次 wire 膨胀问题，按规范不在功能修复任务中混入编码格式变更。
   - **生产范围**：仅覆盖 synthetic M1 profile（`toy_readonly_tapcell_context/2`），不含真实 PDK、商用 Calibre/Pegasus 实机或跨层级物理拼接。
2. **遗留风险与复核关注点**
   - 建议独立代码复核重点核查：（a）`derive/body_relations.py` 两步求值中 `blocking_issues` 与 7 类 `EXTERNAL_BODY_CHECKS` 的闭合边界及 `global_binding_invalid` 对既有 W014 路径字段的兼容性；（b）`verify_snapshot_body_diagnostics` 在跨运行复用与篡改快照下的独立重算闭合性及 `BindingConflict` / `SnapshotDiagnosticError`（转 `InternalStageFailure`）异常分界；（c）`planning/no_change.py` 与 `constraints/audit.py` 因果排序对无关独立问题的顺序保持及 `InconsistentExternalBodyAudit` 守卫行为。
3. **下一步**
   - 本执行结果已提交并推送至 `codex/w035-body-rejection-phase`，现交回 PM 安排独立代码复核（Review），不合并 `main`。
