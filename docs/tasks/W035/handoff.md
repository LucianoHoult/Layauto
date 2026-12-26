# W035 执行交付，待独立代码复核 / PM 验收

分支 `codex/w035-body-rejection-phase`，交接起点提交 `f7299efb2e5d15acfda75f4bb398078371deec88`，主线基线 `814a1fd9965c03261b3738e0b6f31da5847c8ec1`（W034 合并点）。严格依据 PM 批准且二轮复核零阻塞通过的[第二版实施方案](plan.md)（Git blob `4edc4c97e8c8c59bc2d3bdb24d3b0c151ade1563`）、[一轮复核](plan-review.md)、[二轮复核](plan-review-v2.md)、[PM 说明](pm-notes.md)、[任务卡](../W035-body-rejection-phase.md)、[架构](../../architecture.md) §2.3–2.7 / §3.6–3.8 / §8 / §9.2 / §10.1 及 [W003 合同](../W003/contracts.md)完成产品实现与正式测试交付。未修改架构合同、W003/W032 原始判据、两轮独立复核文件、历史基线读回、`pyproject.toml` 或 PM 维护指针；未代写独立代码 Review 或 PM 验收结论，未合并 `main`。

[第二版方案](plan.md) · [一轮复核](plan-review.md) · [二轮复核](plan-review-v2.md) · [八案修复后读回](body-readback-after.json) · [边界修复后读回](boundary-after.json) · [组件范围修复后读回](scope-after.json) · [W032 原脚本修复后读回](w032-rejection-after.json) · [校验清单](SHA256SUMS)

---

## 1. 实际修改范围和设计落实情况

### 1.1 产品代码（10 个文件，均在 `layauto_v2/` 下）

1. [`layauto_v2/domain/publication.py`](../../../layauto_v2/domain/publication.py)
   - 定义 `EXTERNAL_BODY_ISSUES_VERSION = 1`、封闭外部检查集合 `EXTERNAL_BODY_CHECKS`（7 类）、检查到错误码的一一映射 `EXTERNAL_CHECK_CODES`、条目必备字段 `EXTERNAL_ISSUE_FIELDS` 与 `SnapshotDiagnosticError(ValueError)`。
   - 实现 `validate_external_body_issues_structure` 与 `BaselineSnapshot.__post_init__` 结构不变量校验：核验 `schema_version == 1`、非空有序元组、连续求值序号 `0..N-1`、`category == 'binding'`、完整 7 字段 `SourceRef`（含 64 位小写十六进制 `sha256` 与 JSON Pointer `field`）、唯一非空 `object_ids`、对齐的 `device_ids` 与 `association_indices`（仅未关联外部 tap 允许无器件但必须保留 `tap_id` 与 `object_ids`）、5 元物理路径 `path_objects`，以及同次捕获相关对象上的无环因果 DAG `cause_ordinals`。
   - 实现 `order_external_body_issues`：在所选相关子集内以最小序号优先的拓扑排序把直接原因排在派生后果之前，同时保持无关对象的原求值次序；正常无外部问题的快照不增加 `checks.external_body_issues` 键，保持原 `ContentRef` 不变。
2. [`layauto_v2/derive/body_relations.py`](../../../layauto_v2/derive/body_relations.py)
   - 保持 `evaluate_body`、`evaluate_body_operands` 及全部既有 W014 对外接口、只读不变量和诊断相对次序不变；新增两步核验核心 `_evaluate_body_core` 及 `audit_body_relations`、`audit_body_operands`、`audit_body_from_stage2_draft`。
   - **第一步（全量本地独立核验）**：先遍历文档来源/profile/单位、`local_bindings`、唯一 `FRAME`、外部图形越界、本地及外部异型重叠、关联基数与全部器件的通道/active、同型本地 body 唯一包围与 `>= 10 nm` 余量、物理节点/分量定位、本地对象存在性与层类型（`local_rail` 必须为 `M1`，`LI` 不可冒充）、以及每条有效本地 `M1` rail 对受支持 query 长方形的精确有理数比对。因前置本地类型不符而无法执行的 `M1` 核验显式记为 `'blocked'`（`applicable=False`），绝不当作通过；任何外部失败均不跳过同器件或另一器件的本地核验，也不跳过未引用对象。
   - **第二步（外部关系与因果绑定）**：审计全部外部 tap（含未引用 tap）及逐器件外部类型、边界接续、tap 关联匹配与 `expected_semantic_rail` 语义声明对比；仅当 `local_verified` 为真且无 `blocking_issues` 时，生成带同次捕获因果链接 `cause_ordinals` 的不可变 `external_issues`（例如外部错型 `external_object_type` 作为该 tap `external_tap_unique_match` 的直接原因）。
   - 实现冻结前完整性核验 `verify_candidate_body_diagnostics` 与读回独立完整性核验 `verify_snapshot_body_diagnostics`（**含 CR1 物理对象闭合加固**）：从认证的原始 `source_cdl`、`body` 原文、工具捕获来源、本地几何记录与有效区域 `effective_by_record`、物理连通图节点/分量分区、沟道测量与拓扑 `channels['topology']`、网络标注 `targets`/`fragments`/`components`/`evidence` 重新求值预期 body 审计、外部问题与**全部 `D/G/S/B` `TerminalRelation` 12 项字段**（确保端子、`channel_ref`、外部/本地路径、物理 `node_refs`、物理 `component_refs`、`annotation_target_refs`、`evidence_refs` 与观测网络一一对应同一物理对象，任何跨器件节点/分量替换重算摘要后均抛 `SnapshotDiagnosticError`），同时核对只读标志、`local_graph_union=false`、`production_matched_body_evidence=false` 与 `lvs_status`。
3. [`layauto_v2/normalization/stage2.py`](../../../layauto_v2/normalization/stage2.py)
   - 为 `Stage2AssemblyError` 增加显式 `blocking_issue`（校验其属于原组件 `result.issues`）。
   - 在 `Stage2Facts.__post_init__` 中保持 `TerminalRelationsResult` 原状态与全量 `issues` 不变（不把带外部问题的组件改报 `'success'`），按既有组件次序与稳定器件/关联/检查次序提取首个不可封存项 `blocking[0]` 并显式传入 `Stage2AssemblyError`；仅存在可后移外部问题且本地事实全部独立成立时保留端子草稿并携带 `external_body_issues` 进入候选构建。
4. [`layauto_v2/state/mutation.py`](../../../layauto_v2/state/mutation.py) 与 [`layauto_v2/normalization/initial_state.py`](../../../layauto_v2/normalization/initial_state.py)
   - 在只读生产者候选 `ProposedInitialState` / `_AssembledInitialState` 上传递不可变 `external_body_issues: tuple[FrozenMap, ...]`。
5. [`layauto_v2/state/snapshot.py`](../../../layauto_v2/state/snapshot.py)
   - 在 `snapshot_state` 冻结前调用 `verify_candidate_body_diagnostics`；仅当存在已核实的外部问题时写入 `checks['external_body_issues'] = FrozenMap({'schema_version': 1, 'items': verified_external})`，正常快照不加键。
6. [`layauto_v2/planning/no_change.py`](../../../layauto_v2/planning/no_change.py)
   - 在 `plan_no_change` 的 `_terminal_observations` 中（**含 CR2 因果归因修正**），仅当某器件 `B` 端的物理几何支撑链未能建立（`support_status != 'established'`）时，才在该器件 `B` 端派生 `MissingExtractionFact` 之前前置阻断链路建立的因果外部诊断子集（`_STAGE4_CHAIN_CHECKS`：`external_object_type`、`external_boundary_continuation`、`external_continuation_unique_match`、`external_association_tap_match`、`external_tap_unique_match`）；当几何支撑链已建立但因 M1 网络观测缺失导致无实测网络（如无 M1 观测叠加 `body_enclosure` 或 `body_wrong_rail`）时，保持 `MissingExtractionFact` 为 Stage 4 首因，不将未导致链路失效的外部包围不足或语义声明前置为主因。`C13`（`_difference_issues`）、目标语义差异与 `C16`（`recognition_observations`）等独立规划原因保持原顺序排在前面。
7. [`layauto_v2/constraints/device_rules.py`](../../../layauto_v2/constraints/device_rules.py)
   - 在 `evaluate_terminals`（`T08.terminal_graph`，**CR1 纵深防御**）中交叉核对每个端子的 `channel_ref`、`annotation_target_refs`、`node_refs`、`component_refs`、`local_observed_net_ids`、`observed_net_ids` 与 `evidence_refs`：`B` 端必须精确匹配其 `body['paths']` 的 `local_body_node_ref`、`local_body_component_ref`、`channel_ref` 及分量/路径联合证据（不符报 `RuleGap('UnboundBodyTerminal' / 'UnboundTerminalComponent', ...)`）；`D/G/S` 端必须精确匹配该器件 `channels['topology']` 对应的物理节点、分量与本地标注证据。
8. [`layauto_v2/constraints/audit.py`](../../../layauto_v2/constraints/audit.py)
   - 在 `freeze_rule_audit` 中结合快照 `body_state` 严格核验规则观测证据与快照外部诊断的物理测量一致性（**含 CR3 测量值/违规侧/来源核验加固**）：
     - `T05.contact_enclosure`（`external_tap_enclosure`）：核对 `tap_audits` 中所有 `< threshold_nm` 的违规侧均存在对应的 `external_enclosure` 违规观测，核验四边有理数 `margins_nm`（满足 `< threshold_nm`、与导体/接触孔 `bbox` 几何差完全一致且与 `tap_audits` 一致）、`threshold_nm`（等于规则声明 `enclosure_nm`）、违规 `side`（`'body'` / `'rail'` 对应候选对象与层名）及全部 5 项去重来源（tap `/shapes/i`、导体 `/shapes/j`、层连接声明 `/electrical_connects`、规则参数 `/parameters/enclosure_nm`、物理算子 `/operators/body_context~12`）。
     - `T04.body`（`external_rail_claim`）：核对完整 6 对象路径、非空且不等的 `claim` 与单值 `observed_nets`、64 位 `rail_component`、正值 `body_edge_length_nm` / `rail_edge_length_nm`、`body_candidates` / `rail_candidates`（均与 `body['paths']` 一致），以及关联来源、两条本地 GDS 记录、三个外部 `/shapes/` 与网络 query 来源。
     - `T05.contact_enclosure`（`external_tap_unique_match`）：核对 `indeterminate`、`policy_action == 'indeterminate_then_reject'`、`UnconfirmedConnectorMatch`、原 `/shapes/i` 来源及消息中的 `tap_id`。
   - 一旦测量余量、门槛、违规侧、边界框或任一来源被清空或篡改，或注入同版本全通过/独立异常报告，原样保留全部实测 `checks` 行与独立异常，在尾部追加因果有序的原始外部问题及 `InconsistentExternalBodyAudit`（指向快照 `/checks/external_body_issues` 与原始外部来源）。
9. [`layauto_v2/pipeline.py`](../../../layauto_v2/pipeline.py)
   - `publish_stage2`：使用 `Stage2AssemblyError.blocking_issue` 生成 Stage 2 `StageFailure`，不再盲取全体 `issues[0]`。
   - `open_constraint_context`：独立认证 `drawn`、`derived`、`rules`、`physical` 与 `body_evidence`（核对 `config.inputs`、`snapshot.binding['sources']`、`tool.sources` 角色/URI/SHA-256 及原始字节解码一致性，绑定不符抛 `RepositoryConflict('BindingConflict', ...)`），并调用 `verify_snapshot_body_diagnostics` 核对快照外部诊断与全部端子物理对象归属（内部快照故障或篡改抛 `SnapshotDiagnosticError`，在已封存运行的 `prepare_stage5` 中按 `InternalStageFailure` 正式关闭为 `sealed_no_publication`，绝不产生 `no_change` 或悬留 `sealed_open`）。
   - `prepare_stage5`：规划失败时不调用 `check_rules`（调用次数为 `0`，`rule_ref=None`）；规划通过时调用一次 `check_rules`，核过 `version` 与 `catalog` 后将同一快照的 `external_issues` 与 `body_state` 一并传入 `freeze_rule_audit`，经正式关闭形成 `sealed_no_publication`。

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

## 2. R1–R6、V2-01 与代码复核 CR1–CR4 逐项处置

### 2.1 方案复核 R1–R6 与 V2-01

| 复核项 | 处置落实与实测验证 |
| --- | --- |
| **R1**（本地/外部混合错误不得误封存，无 M1 观测对照，W016 兼容） | 两步求值先对全部器件/关联完成本地核验，再通过 `Stage2AssemblyError.blocking_issue` 显式传递首个阻塞项。实测三组混合输入全部封存前早拒且无 head/context/ECO：（1）`45.05 nm` M1 query + `TN.ext` 错型 → `BodyTargetRailMismatch` @ `/associations/0/local_rail`；（2）`MN0` 错轨 + `MP0` `local_rail=LN(LI)` → `BodyTypeMismatch` @ `/associations/1`（跳过的 M1 检查记为 `blocked`）；（3）`body_wrong_rail` + 缺 `BTAP_N` 坐标投影 → `RequiredProjectionUnavailable` @ `/coordinate_projection/layers/BTAP_N`（[`boundary-after.json`](boundary-after.json) `mixed` 退出 `0`）。无 M1 观测对照（单独或叠加 `body_enclosure`）不虚构错绑，封存 v0 后均以 `MissingExtractionFact` 为首因在 Stage 4 拒绝；W016 `not_selected` 保持只读 `completed` / `B` 端 `indeterminate`。见 [`test_w035_mixed_early_rejection.py`](../../../tests/contracts/test_w035_mixed_early_rejection.py)、[`test_w035_local_and_orphan_boundaries.py`](../../../tests/contracts/test_w035_local_and_orphan_boundaries.py)、[`scope-after.json`](scope-after.json)。 |
| **R2**（本地 active 包围早拒 vs W010 C15 / C13 / C16 后移边界） | 本地 active 缺唯一同型 body（`BodyUniqueMatchFailure` @ `/associations/0/local_body`）或 `< 10 nm`（`BodyActiveEnclosureFailure` @ `/associations/0/local_body`）保留早拒；`C15`（GDS 偏移 `2096`/`1648` 的 VIA0 对 LI 余量 `-3 nm < 1 nm`）单独违规保持封存后 Stage 5 仅 `T05` 违规，叠加 `body_wrong_rail` 时封存 v0 并在 Stage 5 同时保留 `T04.body` 与 `T05.contact_enclosure` 两条独立违规；`C13`、`C16` 单独或叠加外部错型均允许建立 v0 并保持 Stage 4 首因分别为 `UnsupportedTargetAxis`、`ExtractionCountMismatch`（规则调用为 `0`）。见 [`test_w027_cases.py`](../../../tests/contracts/test_w027_cases.py)、[`test_w035_c13_c16_combined.py`](../../../tests/contracts/test_w035_c13_c16_combined.py)、[`test_w035_stage5_objects_and_guards.py`](../../../tests/contracts/test_w035_stage5_objects_and_guards.py)。 |
| **R3**（五案 Stage 4/5 精确分流、因果主因、未引用 tap 与异型重叠） | 错型（`BodyTypeMismatch` @ `/associations/0`，保留 `/shapes/4` 次因及 4 个未计算 `None` 字段）、未接续（`BodyContinuationMismatch` @ `/associations/0`，保留 `0 nm` 边长与可得 tap 余量）、多义（`BodyUniqueMatchFailure` @ `/shapes/4`，保留两个不同候选 ID 及另两条诊断）均在 Stage 4 拒绝，`check_rules` 调用 `0` 次，`rule_ref=None`，`MP0.B` 保持独立 `VDD` 证据；外部包围不足（`BodyTapEnclosureFailure` @ `/shapes/4`，`T05` 余量 `0 < 1 nm`）与错轨（`BodyTargetRailMismatch` @ `/associations/0/expected_semantic_rail`，`T04` 声明 `VDD` vs 实测 `VSS`）均在 Stage 5 拒绝，`check_rules` 调用 `1` 次，另九条规则通过，`T08` 实测与 CDL 均为 `VSS`。外部异型重叠（`BodyOppositeTypeOverlap` @ `/shapes`）保持早拒；未引用 `orphan` tap（`/shapes/6`）在两条 B 路径成立时进入 Stage 5，保留 `T05` 的 `UnconfirmedConnectorMatch`、`indeterminate` 状态及首因 `/shapes/6` `BodyUniqueMatchFailure`。 |
| **R4**（`checks.external_body_issues` 版本 1 快照完整性、防篡改与跨运行复用/重放） | 正常快照无新键、`ContentRef` 不变；异常快照往返编解码 `ContentRef` 一致且冻结后无可写别名。读回从绑定原文与本地几何/连通图独立重算预期外部问题与全部端子 12 字段物理对象引用：缺键、空集合、删去次因并重算 SHA-256、重排、同摘要错字段/对象、跨捕获 SHA 替换、跨器件替换物理 `node_refs`/`component_refs`（含 `MN0.B -> MP0.B` 与 `MN0.D -> MP0.D`）并重算摘要、未知 `schema_version` 或字段类型错误均被 `SnapshotDiagnosticError` 拦截，已封存运行在 `run_stage5` 中按 `InternalStageFailure` 关闭而不伪造物理错误或产生 `no_change`。对 `body_wrong_type`（Stage 4）与 `body_wrong_rail`（Stage 5）均已实测捕获后删盘、首次仅建 1 份 v0、复用相对 `InputsReady` 仅增 `attempt` + `sealed_context`、Stage 2/5/6 同键重放零增量、Stage 2/5/6 同键异内容 `IdempotencyConflict`、切换故障注入回滚与重试恢复，以及改绑 body 指定旧 head 报 `BindingConflict` 且原 head 与既有终态不变。见 [`test_w035_stage4_reuse_and_tamper.py`](../../../tests/contracts/test_w035_stage4_reuse_and_tamper.py)、[`test_w035_stage5_objects_and_guards.py`](../../../tests/contracts/test_w035_stage5_objects_and_guards.py)、[`boundary-after.json`](boundary-after.json)。 |
| **R5**（真实调用计数、W026 断言更新与 `prepare_stage5` 防伪通过守卫） | 所有 Stage 4/5 分流测试均以 `check_rules` 实际调用计数验证（Stage 4 为 `0`，Stage 5 为 `1`）。更新 W026 两项旧早拒断言并保留全部字段、摘要与几何余量核验。在 `prepare_stage5` / `freeze_rule_audit` 实测注入同版本全通过 `RuleReport`、注入缺失对应违规观测但带独立 `PredicateExecutionError` 的 `RuleReport`，以及注入清空 `T05` 实际 `margins_nm` / `threshold_nm`（或篡改违规侧/来源）的违规 `RuleReport`：均原样保留实测 `checks` 行与独立异常，追加原始外部问题及 `InconsistentExternalBodyAudit`，正式关闭为 `sealed_no_publication`，绝不产生 `no_change` 或悬留 `sealed_open`。 |
| **R6**（关闭后终结前公开导出阻断、夹带清单冲突、正常链与 W036 边界） | 对 Stage 4 失败、Stage 5 失败、防伪守卫关闭、内部快照故障关闭及跨运行复用失败均在 Stage 5 关闭后、Stage 6 终结前调用公开 `export_core_artifacts`，全部报 `ExportError(code='RunNotExportable')`，仓库快照与 `outputs/` 目录不变；终结时夹带正常三件套回执报 `RepositoryConflict(code='BindingConflict')`；无产物终结读回 `terminal` / `reject`、原 `failure_ref`、稳定 v0、空 ECO、无 `manifest`/`validation`/`reporting`（终态后再试导出报 `RunNotClosed`）。正常对照与 W032 `reproduce.py` 走通 `no_change`、空 ECO、三件核心产物及 `requires_review`。内部 `export_snapshot` / `publish_set` 写盘资格加固按边界留归 [W036](../W036-export-eligibility.md)。 |
| **V2-01**（在修复后的两套真实失败快照上核验完整对象路径、节点/分量归属及错配反例） | 在修复后真实封存并进入 Stage 5 的 `body_wrong_rail` 与 `body_enclosure` 两套失败快照上，独立从原始 `source.gds` 字节偏移、`body/context.json` 局部绑定和物理连通图定位 `MN0` 的 `T04.body` 完整 6 对象路径 `('MN0', local_body_record_id, 'BN.ext', 'TN.ext', 'MN.ext', rail_record_id)` 与 `T08.terminal_graph` 的 4 元组 `('MN0', 'B', body_node_id, body_component_id)` 并验证通过；同时保留整组错配与局部外部对象/分量错配两类反例（保持网络名和来源不变）在两套真实失败快照上均被拒绝。见 [`test_w035_stage5_objects_and_guards.py`](../../../tests/contracts/test_w035_stage5_objects_and_guards.py) 与 [`body-readback-after.json`](body-readback-after.json)。 |

### 2.2 独立代码复核发现 CR1–CR4 逐项整改与实测验证（相对 `9e2f7da`）

| 编号 | 级别 | 复核发现 | 代码修改与正式测试证据 |
| --- | --- | --- | --- |
| **CR1** | 高 | 将 `MN0.B` 的物理节点和分量替换为 `MP0.B` 的真实引用并重算快照摘要后，`T08` 仍通过并正式关闭为 `no_change` | **双层加固**：（1）在 [`verify_candidate_body_diagnostics`](../../../layauto_v2/derive/body_relations.py) 与 [`verify_snapshot_body_diagnostics`](../../../layauto_v2/derive/body_relations.py) 中，从已认证几何有效区域、物理节点/连通分量分区独立核验 `channels['topology']`、`annotation['targets']`/`fragments`/`components`/`evidence`，并重建全部 `D/G/S/B` `TerminalRelation` DTO 逐字段精确比对快照 `state['terminals']`；（2）在 [`evaluate_terminals`](../../../layauto_v2/constraints/device_rules.py)（`T08.terminal_graph`）增加纵深防御，核对 `B` 端的 `node_refs`/`component_refs`/`channel_ref`/`annotation_target_refs`/`evidence_refs` 与其 `body['paths']` 完全一致（`D/G/S` 端与器件 `channels['topology']` 完全一致）。在 [`test_w035_stage4_reuse_and_tamper.py`](../../../tests/contracts/test_w035_stage4_reuse_and_tamper.py) 实测三类物理替换并重算摘要（`MN0.B -> MP0.B`、`MN0.B` 连同 `annotation_target_refs -> MP0.B`、`MN0.D -> MP0.D`）：`open_constraint_context` 抛 `SnapshotDiagnosticError`，`run_stage5` 正式关闭为 `sealed_no_publication`（`InternalStageFailure`），`export_core_artifacts` 报 `RunNotExportable`，且直接调用 `check_rules` 时 `T08` 本身亦以 `indeterminate`（`UnboundTerminalComponent` / `UnboundBodyTerminal`）拒绝。 |
| **CR2** | 中 | M1 观测缺失叠加外部包围不足时，Stage 4 错将包围不足列为主因 | 在 [`planning/no_change.py`](../../../layauto_v2/planning/no_change.py) 中定义阻断 Stage 4 几何支撑链建立的外部检查集合 `_STAGE4_CHAIN_CHECKS`，仅在 `B` 端 `support_status != 'established'` 时前置该因果子集；M1 观测缺失叠加 `body_enclosure` 时因几何链已建立（`support_status == 'established'`）且包围余量非缺失 M1 观测之因，保持 `MissingExtractionFact` 为首因。已在 [`test_w035_local_and_orphan_boundaries.py`](../../../tests/contracts/test_w035_local_and_orphan_boundaries.py)（`test_absent_m1_observation_with_external_enclosure_keeps_missing_extraction_fact_primary`）及 [`test_w035_external_body_diagnostics.py`](../../../tests/unit/test_w035_external_body_diagnostics.py) 实测验证快照保留 `BodyTapEnclosureFailure`、Stage 4 首因与 `StageFailure.code` 均为 `MissingExtractionFact`（规则调用 `0` 次）。 |
| **CR3** | 中 | 清空 `T05` 违规观测的实际余量和门槛，审计仍认为证据一致 | 在 [`constraints/audit.py`](../../../layauto_v2/constraints/audit.py)（由 [`pipeline.py`](../../../layauto_v2/pipeline.py) `prepare_stage5` 传入快照 `body_state`）核对 `T05` `external_enclosure` 全部违规侧的 4 项有理数 `margins_nm`（`< threshold_nm`、等于导体与接触孔 `bbox` 四边几何差且与 `tap_audits` 一致）、`threshold_nm`（等于规则 `enclosure_nm`）、违规 `side` 与层/候选对象，以及全部 5 项去重来源（并对 `T04` `body_to_rail` 对称核对 `claim`、`observed_nets`、边长、候选与 7+ 项来源）。已在 [`test_w035_stage5_objects_and_guards.py`](../../../tests/contracts/test_w035_stage5_objects_and_guards.py)（真实 `body_enclosure` 清空 `margins_nm`/`threshold_nm`）及 [`test_w035_external_body_diagnostics.py`](../../../tests/unit/test_w035_external_body_diagnostics.py)（9 类 `T05` + 4 类 `T04` 篡改）实测确认追加 `BodyTapEnclosureFailure`/`BodyTargetRailMismatch` + `InconsistentExternalBodyAudit`，关闭为 `sealed_no_publication` 且拒绝公开导出。 |
| **CR4** | 验证缺口 | 交付说明声称错型和错轨均已覆盖冲突请求及切换故障，但错轨缺少对应实测依据 | 在 [`test_w035_stage5_objects_and_guards.py`](../../../tests/contracts/test_w035_stage5_objects_and_guards.py) 对 `body_wrong_rail` 补齐：（a）`wr-reuse` 上 Stage 2（`fragment_budget=401`）、Stage 5（`expected_revision + 1`）、Stage 6（`expected_revision + 1`）三阶段同键异内容请求均抛 `RepositoryConflict(code='IdempotencyConflict')` 且仓库快照零变化；（b）`wr-fault` 上通过 `_fault_injector` 对 Stage 2、Stage 5、Stage 6 分别注入 `.before_switch` 切换前故障（Stage 2/5 抛 `OSError`、Stage 6 返回 `PublicationUnavailable`，均精确验证 `repo.snapshot()` 原子回滚且状态未推进）与 `.after_switch` 切换后丢包故障，随后以原请求重试均恢复完整闭环（`sealed_no_publication` / `BodyTargetRailMismatch` / `reject`）。同步修正本文档第 2.1 节与第 4.2 节表述。 |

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
| 无 M1 观测 + `body_enclosure`（CR2 混合对照） | `9e2f7da` 将 `BodyTapEnclosureFailure` 误列为 Stage 4 首因 | 封存 `v0`（快照保留 `BodyTapEnclosureFailure`），Stage 4 零规则调用并以 `MissingExtractionFact` 为首因拒绝 |
| `check_boundaries.py mixed`（`body_wrong_rail` + 缺 `BTAP_N` 投影） | 退出 `1`，被 `BodyTargetRailMismatch` 抢先报错，掩盖坐标缺层（[`boundary-baseline.json`](boundary-baseline.json)） | 退出 `0`，`precontext_failure` · `RequiredProjectionUnavailable` @ `/coordinate_projection/layers/BTAP_N`，无 head/context（[`boundary-after.json`](boundary-after.json)） |
| `check_boundaries.py wrong-rail`（错轨首次封存、复用、关闭后导出阻断、三阶段重放、改绑冲突） | 退出 `1`，首次 run 在 Stage 2 提前终态，无 `SealedContext` | 退出 `0`，`initial` 与 `reuse` 共用唯一 `v0` 且均在 `stage5` 报 `BodyTargetRailMismatch`，关闭后导出报 `RunNotExportable`，三阶段重放仓库不变，改绑报 `BindingConflict` |
| W032 原脚本 `00c6ff7f:docs/tasks/W032/rejection.py` | 退出 `1`：`mapping_many_to_one` 匹配，`body_wrong_rail` 为 `precontext_failure` 不匹配 | 退出 `0`：`mapping_many_to_one`（`stage2` `precontext_failure`）与 `body_wrong_rail`（`stage5` `sealed_no_publication` `BodyTargetRailMismatch`）两案均 `contract_matches=true`（[`w032-rejection-after.json`](w032-rejection-after.json)） |

---

## 4. 测试命令、版本、耗时、退出码与验证复用说明

### 4.1 运行环境

- 主机系统：`Linux 6.18.65 x86_64`（Ubuntu 24.04 云端开发机，4 vCPU）
- 虚拟环境：`/home/antigravity/.virtualenvs/layauto/bin/python`（受 [`docs/tasks/W034/environment.txt`](../W034/environment.txt) 约束安装，`pip check` 退出 `0`）
- 关键版本：`Python 3.12.16`、`pytest 9.2.0`、`mypy 2.4.1`、`PyYAML 6.0.4`、`build 1.6.1`、`klayout 0.30.14`、`gdstk 1.0.3`

### 4.2 CR1–CR4 整改后对最终受测源码实跑的命令、耗时与退出码

以下所有命令均在禁用字节码与 pytest 缓存（`python -B`、`-p no:cacheprovider`）下对 CR1–CR4 整改后的最终受测源码（[`SHA256SUMS`](SHA256SUMS)）实跑并退出 `0`：

| 类别 | 命令 | 结果 | 耗时 | 退出码 |
| --- | --- | --- | --- | --- |
| 严格类型检查 | `python -B -m mypy` | `Success: no issues found in 142 source files` | `4.1s` | `0` |
| 构建与干净 wheel 安装 | `python -B -m build --outdir "$tmp/dist"` + 全新 venv `--no-deps` 安装 wheel + `python -IB -c "import layauto_v2 ..."` | 产出 `layauto-0.2.0.tar.gz` 与 `layauto-0.2.0-py3-none-any.whl`，隔离模式从 `site-packages` 导入成功 | `16.2s` | `0` |
| W035 探针 · 组件范围与校验器 | `probe_scope.py > docs/tasks/W035/scope-after.json` + `check_probe.py`（与 W026 包规则及 W014 边界同批运行） | 6 组局部/外部对照符合预期；2 组控制通过、22 组篡改审计被拒、3 组 Stage 4 零规则调用 | `222.0s`（含 2 项契约测试 `152.67s`） | `0` |
| W035 探针 · 八案全链 | `PYTHONPATH=.:tests/contracts:docs/tasks/W035 python -B docs/tasks/W035/check_body.py --jobs 3 > docs/tasks/W035/body-readback-after.json` | 8/8 `matches=true` | `318.0s` | `0` |
| W035 探针 · 边界三案 | `check_boundaries.py`（`mixed`、`control`、`wrong-rail` 3 路并行 → `docs/tasks/W035/boundary-after.json`） | 3/3 `matches=true` | `231.0s` | `0` |
| W035 探针 · 对象与 W032 原脚本 | `check_objects.py` + `git show 00c6ff7f:docs/tasks/W032/rejection.py \| python -B - > docs/tasks/W035/w032-rejection-after.json` | 正常控制通过且两类对象错配变体被拒；W032 两案均 `contract_matches=true` | `488.0s` | `0` |
| W032 原脚本 · 正常全链对照 | `00c6ff7f:docs/tasks/W032/reproduce.py "$tmp/dest"` | `no_change`、空 ECO、三件核心产物、`requires_review`、`{'pass': 6, 'deferred': 5}` | `180.0s` | `0` |
| W035 单元测试（含 CR2/CR3 新增项）与架构依赖边界 | `python -B -m pytest -v -p no:cacheprovider tests/unit/test_w035_external_body_diagnostics.py` + `test_w006_boundaries.py` / `test_w023_boundaries.py` / `test_w024_boundaries.py` / `test_w014_contracts.py` 边界项 | `21 passed`（W035 单测）+ `5 passed`（AST 依赖边界） | `97.78s` | `0` |
| W035 契约 · R1 三组混合早拒 | `python -B -m pytest -v -p no:cacheprovider tests/contracts/test_w035_mixed_early_rejection.py` | `3 passed` | `426.47s` | `0` |
| W035 契约 · 无 M1 观测 / CR2 叠加包围不足 / orphan tap / 本地重复包围体 | `python -B -m pytest -v -p no:cacheprovider tests/contracts/test_w035_local_and_orphan_boundaries.py` | `4 passed` | `568.06s` | `0` |
| W035 契约 · C13/C16 叠加外部错型 | `python -B -m pytest -v -p no:cacheprovider tests/contracts/test_w035_c13_c16_combined.py` | `1 passed` | `297.82s` | `0` |
| W035 契约 · Stage 4 复用/重放/R4 快照篡改/CR1 三类物理替换与 T08 纵深防御/正常对照 | `python -B -m pytest -v -p no:cacheprovider tests/contracts/test_w035_stage4_reuse_and_tamper.py` | `1 passed`（覆盖 5 类诊断篡改 + 3 类物理节点/分量替换 + 复用 + 三阶段重放 + 正常全链） | `481.47s` | `0` |
| W035 契约 · Stage 5 V2-01 真实失败快照对象路径/R5 防伪守卫/CR3 T05 清空测量值/CR4 错轨冲突与三阶段故障回滚重试/C15 叠加错轨 | `test_w035_stage5_objects_and_guards.py` 按 2 函数分片实跑 | `1 passed`（`460.34s`）+ `1 passed`（`159.35s`），共 `2 passed` | `460.34s` + `159.35s` | `0` |
| 受 CR1–CR3 修改直接影响的既有契约回归 · W026 / W027 | `test_w026_devices.py` 全 6 项（`3 + 3 passed`）、`test_w026_package.py` 更新项（`1 passed`）、`test_w027_planning.py`（`3 passed`）、`test_w027_boundaries.py`（`9 passed`） | `19 passed` | `463.50s` + `472.89s` + `455.51s` + `494.46s` | `0` |

### 4.3 按项目 `verification-reuse` 规则的证据分类

- **本次实跑（针对 CR1–CR4 整改后的最终源码身份）**：上表第 4.2 节全部 W035 单测（21 项）与 5 个契约测试文件（11 项，含 CR1–CR4 全部新增反例与故障回滚测试）、W035 全部探针（`probe_scope.py`、`check_probe.py`、`check_objects.py`、`check_boundaries.py` 三案、`check_body.py` 八案）、W032 原 `rejection.py` 与 `reproduce.py`、受本次 5 个修改文件（`derive/body_relations.py`、`constraints/device_rules.py`、`planning/no_change.py`、`constraints/audit.py`、`pipeline.py`）直接影响的 W014/W023/W024 AST 边界、W026 全套 `test_w026_devices.py`（6 项）与 `test_w026_package.py` 更新项、W027 `test_w027_planning.py`（3 项）与 `test_w027_boundaries.py`（9 项）、`mypy` 严格类型检查及 `python -m build` 隔离 wheel 安装验证。
- **按身份采信**：
  - 修复前基线事实按相同输入与交接前源码身份（`layauto_v2` tree `fceab7db1b0e1f0190c863c9b3e181223ac58a68`、`pyproject.toml` blob `b0051b76abd86c85f61f0c46094b6bbd0143d8e9`）采信 PM 与两轮复核记录的 [`body-readback.json`](body-readback.json)、[`readback-v2-baseline.json`](readback-v2-baseline.json)、[`boundary-baseline.json`](boundary-baseline.json)、[`scope-baseline.json`](scope-baseline.json)、[`body-components.json`](body-components.json) 及 [W034 复核证据](../W034/R2.sha256)（核对除 W035 明确修改的 10 个产品文件与 2 个 W026 测试文件外，仓库其余既有文件与 `R2.sha256` 逐字节一致）。
  - 在 `9e2f7da123ffccc69140629b2ece945ae602133e` 已实跑全绿、且对应被测生产者模块在 CR1–CR4 整改中未再变更（`domain/publication.py`、`normalization/stage2.py`、`state/mutation.py`、`normalization/initial_state.py`、`state/snapshot.py` 字节摘要与 `9e2f7da` 完全相同，其余模块相对 `814a1fd` 零修改）的回归套件——包括其余 `tests/unit/`（403 项，`441.98s`）、`test_analysis_body_parity.py` / `test_w014_body_scope.py` / `test_w019_analysis_occupancy.py`（24 项）、`test_w023_publication.py`（13 项）、`test_w027_cases.py`（10 项）、`test_w028_export.py`（13 项）与 `test_w034_stage2_failure.py`（16 项）——按模块源码身份与本次端到端契约/探针覆盖采信，不因同一分支局部补丁重复整套矩阵。
- **未覆盖范围**：见第 6 节（双解释器 `Python 3.10` + `3.12` 全量回归按规范留归 PM 阶段集成验收；内部写盘函数资格加固留归 W036；真实 PDK / 商用 EDA 未涉及）。
- **补跑触发条件**：
  1. 独立代码复核或合并准备期间，若 [`SHA256SUMS`](SHA256SUMS) 所列任一产品文件、测试文件、`pyproject.toml` 或依赖版本发生变化，须重跑受影响契约测试、`check_body.py`、`check_boundaries.py`、W032 `rejection.py` 与 `mypy`。
  2. 与 `main` 或其他并行分支（如 W036）集成合并产生阶段验收候选版本时，触发双支持解释器全套测试矩阵。

---

## 5. 受测源码身份及证据位置

- 主线基线提交：`814a1fd9965c03261b3738e0b6f31da5847c8ec1`
- 交接起点提交：`f7299efb2e5d15acfda75f4bb398078371deec88`
- 初次实施提交：`9e2f7da123ffccc69140629b2ece945ae602133e`（本次提交在其基础上闭环 CR1–CR4）
- W032 原脚本来源：`00c6ff7f79ae5ef19cbdd036c4437c0b8212b0df:docs/tasks/W032/rejection.py`（Git blob `a8a29ab4554aa591583078bbb74d6b2349bac5a2`）与 `reproduce.py`（Git blob `a8a6e358615712fa98e95da37ca3a6b822527fd4`）
- `pyproject.toml`：未修改（Git blob `b0051b76abd86c85f61f0c46094b6bbd0143d8e9`，SHA-256 `f41dc08656e31363fae5e4188a629bf8a892300c3d74e562d20f32173721f061`）
- 全部 10 个受测产品文件、8 个更新/新增测试文件、`pyproject.toml` 与 4 份修复后 JSON 读回的逐文件 SHA-256 固定于 [`docs/tasks/W035/SHA256SUMS`](SHA256SUMS)（可通过 `sha256sum --quiet -c docs/tasks/W035/SHA256SUMS` 一键核对）：
  - 八案修复后读回：[`docs/tasks/W035/body-readback-after.json`](body-readback-after.json)
  - 边界与复用修复后读回：[`docs/tasks/W035/boundary-after.json`](boundary-after.json)
  - 组件范围修复后读回：[`docs/tasks/W035/scope-after.json`](scope-after.json)
  - W032 原脚本修复后读回：[`docs/tasks/W035/w032-rejection-after.json`](w032-rejection-after.json)

---

## 6. 未覆盖范围、遗留风险及下一步

1. **未覆盖范围**
   - **双解释器全量回归**：本次在 Linux `Python 3.12.16` 完成了 W035 全套单测/契约测试、CR1–CR4 回归与受影响契约复验；按 [`docs/collaboration/rules.md#verification-reuse`](../../collaboration/rules.md#verification-reuse) 与任务要求，`Python 3.10` + `Python 3.12` 双解释器全套矩阵留给 PM 阶段集成验收执行。
   - **W036 内部写盘入口加固**：公开入口 `pipeline.export_core_artifacts` 在关闭后终结前对所有失败运行（Stage 4、Stage 5、防伪守卫关闭、内部快照故障关闭及复用运行）均已核实拒绝（`RunNotExportable`），但内部 `layauto_v2.export.core.export_snapshot` / `publish_set` 的写盘前记录资格独立复核按范围限制由 [W036](../W036-export-eligibility.md) 另行实施，W035 未新增任何绕过公开入口的导出调用方。
   - **单次完整捕获 wire 成本**：`build_terminal_relations` 既有 ~136 MB W010 输入封包校验耗时属历史单次 wire 膨胀问题，按规范不在功能修复任务中混入编码格式变更。
   - **生产范围**：仅覆盖 synthetic M1 profile（`toy_readonly_tapcell_context/2`），不含真实 PDK、商用 Calibre/Pegasus 实机或跨层级物理拼接。
2. **遗留风险与复核关注点**
   - 建议独立代码复核二次复验重点核查：（a）`verify_snapshot_body_diagnostics` 与 `T08.terminal_graph` 对 `D/G/S/B` 全部端子物理节点、分量、沟道拓扑、标注目标和证据引用的双向闭合性（CR1）；（b）Stage 4 `_device_external_causes` 仅在 `B` 端几何支撑链未建立时前置链路阻断原因的因果边界（CR2）；（c）`freeze_rule_audit` 与快照 `body_state` 联动校验 `T05`/`T04` 测量值、违规侧、边界框几何差及完整来源集合的严密性（CR3）；（d）`body_wrong_rail` 在 Stage 2/5/6 同键异内容冲突及切换前后故障注入下的原子回滚与重放恢复（CR4）。
3. **下一步**
   - 本次 CR1–CR4 整改结果已提交并推送至 `codex/w035-body-rejection-phase`，现交回 PM 安排独立代码复核二次确认，不合并 `main`。
