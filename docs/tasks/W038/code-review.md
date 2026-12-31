# W038 A4 独立代码 Review（`code-review.md`）

## 1. Review 元数据与结论

| 字段 | 内容 |
| --- | --- |
| 角色 | 独立代码 Reviewer（遵循 [docs/collaboration/rules.md](../../collaboration/rules.md) §3 与 `verification-reuse`） |
| 评审对象 | 分支 `codex/w038-profile-dehardcoding`（基线 `main@9532cb0e6fe6ab7be1eafe8335d3cceecbc38537`，61 个修改的 `layauto_v2/` 文件 + 3 个新增核心模块 + 2 个新增测试文件） |
| 任务与方案依据 | [W038-profile-dehardcoding.md](../W038-profile-dehardcoding.md)、[plan.md](plan.md)（v3，SHA-256: `f90d0e12d0f631047da3f21abf33168c7c00f9ad440cdae5f94adc996c4fe90f`）、[plan-review.md](plan-review.md)（`PR-01`–`PR-13`）、[docs/architecture.md](../../architecture.md) §2–5、§10、§12 |
| 用户已拍板决策 | **D1**（`layauto-*/1` + `all_mandatory_rules`，W003/W004 零退化）、**D2**（GDS `TEXT`/非矩形默认 `reject`，显式只读透传且导体非矩形仍严格 `reject`）、**D3**（不拆 W038a/W038b，独立 ASAP7 样本包后置）、**D4**（移除 `offline_calibre`，统一 `mode='dummy_fixture'`，live `'calibre'` 留待 G5） |
| 最终结论（Verdict） | **`changes_requested`**（发现 **4 项 Blocking**、**4 项 Non-blocking**，均附独立静态定位与可执行脚本复现证据；须修复全部 Blocking finding 并补齐回归测试后交独立复核） |

### 受审源码身份（工作区快照，未提交）

- Branch / Base `HEAD`：`codex/w038-profile-dehardcoding` @ `9532cb0e6fe6ab7be1eafe8335d3cceecbc38537`
- `git diff layauto_v2/` SHA-256：`1fcd0e97c82f3ba170cc9b8241d92d7a06c0fd03330f2a499c3ec0e16fe0cd4c`
- 新增源码 / 测试 / 方案文件 SHA-256（与执行交接逐字节一致）：
  - `layauto_v2/domain/tech_roles.py`：`894739761637e566b03c3462504dfc5ba0a84dd5438e24951a9375c4c06631e3`
  - `layauto_v2/domain/profile_dialects.py`：`6ea597c78cd27f5a93fd55e6e57e1e3ef7c14f01cfb556fe6a87245b4cc6877a`
  - `layauto_v2/tech/_generic_schemas.py`：`425bcac48f44de5d39cce7ae87af5758a0d1bfcf5bfcb32f784708bf49fa8e33`
  - `tests/unit/test_w038_dialects.py`：`072befe1c8b25bc11a33f5e5405f1129ede470a7f0dcec100afb94b27da1a5bd`
  - `tests/contracts/test_w038_dehardcoding.py`：`d4d898516f96d7b2badfd4a799ba0eac656c06bf37093d1c939d70392bedb9a4`
  - `docs/tasks/W038/plan.md`：`f90d0e12d0f631047da3f21abf33168c7c00f9ad440cdae5f94adc996c4fe90f`
- 范围边界核验：`git status` 确认未修改 `docs/current-work.md`、`pyproject.toml`、`legacy_mvp/` 或任何 W035/W036 专属文件。

---

## 2. Findings 总表

| ID | 严重度 | 类别 | 精确位置 | 具体问题与复现证据 | 必需修复 |
| --- | --- | --- | --- | --- | --- |
| **CR-01** | **Blocking** | Gap 3 静默失效（`sd_split_axis` 配置未接线） | `layauto_v2/state/regions.py:116-119`<br>`layauto_v2/constraints/device_rules.py:124-125` | 两处代码读取 `mapping(physical.payload['operators']).get('sd_split/1')` 并期待 `FrozenMap` 内的 `'axis'` 字段；但按 `plan.md` §4.2、`tech/_generic_schemas.py:178,190,717` 与 `domain/regions.py:231-233`，`sd_split_axis` 声明在 `physical.json#/device_extraction_contract/sd_split_axis`，且 `operators` 只允许 `_SUPPORTED_OPERATORS` 中的字符串值（永远不含 `'sd_split/1'`）。结果两处永远静默回退到 `'x_left_s_right_d'`。<br>**独立复现（Probe 1）**：将通用样本 `physical.json#/device_extraction_contract/sd_split_axis` 改为 `'x_left_d_right_s'` 后跑完整 Stage 1–5，输出 `stage5_status = no_change` 且 `S = [(160, 140, 392, 400), (160, 572, 392, 940)]`（仍在左侧）、`D = [(472, 140, 704, 400), (472, 572, 704, 940)]`（仍在右侧），与声明完全颠倒；声明 `'y_bottom_s_top_d'` 的纵向沟道则必然误报 `UnsupportedTerminalSplit`。 | 两处均改为从 `mapping(physical.payload['device_extraction_contract']).get('sd_split_axis', 'x_left_s_right_d')` 读取（与 `domain/regions.py:231` 保持单一事实源），并新增单测/合同测试覆盖 `'x_left_d_right_s'`（确认左 D 右 S）及 `'y_bottom_s_top_d'`（确认下 S 上 D）。 |
| **CR-02** | **Blocking** | Gap 2 Schema/运行时不匹配（整数 `gds_tick_nm` 导出崩溃） | `layauto_v2/export/gds.py:125`<br>`layauto_v2/validation/gds.py:56` | `tech/_generic_schemas.py:351` 对 `layauto-export-policy/1` 的 `gds_tick_nm` 使用 `positive_nm`（同时允许原生 `int` 如 `1` 与有理数对象 `{numerator, denominator}`，与 `formats.json#/unit_scale_contract/canonical_tick_nm` 一致）。但 `export/gds.py:125` 与 `validation/gds.py:56` 直接调用 `rational(policy['gds_tick_nm'])`，而 `domain/codec.py:86` 的 `rational()` 严格拒绝原生 `int`。<br>**独立复现（Probe 2）**：在 `layauto-export-policy/1` 设置 `"gds_tick_nm": 1`，`validate_payload` 与 Stage 1–5 均通过，执行 `pipeline.export_core_artifacts` 立即崩溃：`ExportError: InvalidExportFact at /policies/export_policy: expected numerator/denominator rational`。 | 在 `export/gds.py:125` 与 `validation/gds.py:56` 将 `rational(policy['gds_tick_nm'])` 改为 `Fraction(exact_nm(policy['gds_tick_nm']))`（与 `validation/gds.py:151` 一致），并补充原生整数 `gds_tick_nm` 的导出+回读测试。 |
| **CR-03** | **Blocking** | Gap 2 几何保真缺陷（跨刻度导出静默破坏 `passthrough_records` 物理坐标且回读误判通过） | `layauto_v2/export/gds.py:125-146`<br>`layauto_v2/validation/gds.py:161-171` | 当 `export_policy.gds_tick_nm` 与源 GDS 刻度（`units.nominal_tick_m * 1e9`）不同（如源 `0.25 nm` DBU、导出 `0.125 nm` DBU）且存在 `passthrough_records` 时：`_boundaries` 将所有普通 `BOUNDARY` 的 XY 坐标按 `ratio = 2` 精确缩放，但 `export/gds.py:138-145` 原样写入未缩放的 `passthrough_records[*]['raw_bytes']`，导致所有透传 `TEXT` 与非矩形 `BOUNDARY` 的物理坐标被**静默缩放错位 2 倍**（例如 `TEXT 'in_a'` 从 `(100, 122) nm` 错移到 `(50, 61) nm`，L 形 marker 面积缩为 1/4）。更严重的是，`validation/gds.py:161-171` 仅比对原始字节多重集而未校验输出刻度是否等于源刻度，导致 `geometry_readback` **误判 `pass`**！<br>**独立复现（Probe 3）**：在 `include_passthrough=True` 样本上设置 `export_policy.gds_tick_nm = 1/8 nm`（源 `1/4 nm`），`export_core_artifacts` 与 `validate_core_artifacts` 全部通过并返回 `geometry_readback = pass`、`aggregate_disposition = requires_review`，违反架构 §3.1/§10.2/§10.5 物理单位无损保真合同。 | 若存在非空 `passthrough_records` 且 `tick_nm != units.nominal_tick_m * 1_000_000_000`：`export/gds.py` 必须 fail-closed 拒绝（抛出 `ExportError`，除非未来实现透传记录内 XY 子记录精确缩放并按 nm 回读校验）；`validation/gds.py:161` 同步校验 `output_tick == source_tick` 否则 `CheckProblem('fail', ...)`。补充对应负例测试。 |
| **CR-04** | **Blocking** | Gap 1 治理红线漏检（`synthetic` 下可声明 `pdk_declared` 与 `production_matched_body_evidence=true`） | `layauto_v2/domain/profile_dialects.py:68-157`<br>`layauto_v2/importers/reader.py:330-383`<br>`layauto_v2/importers/analysis_reader.py:109-125`<br>`layauto_v2/tech/_generic_schemas.py:194,232,317` | `plan.md` §3.1.1（line 119）与 §1.1 治理红线明确要求 `classification == 'synthetic'` 下禁止 `formats.unit_scale_contract.nominal_source.kind == 'pdk_declared'`；且 `synthetic` 技术包不应允许在 `rules[*].source.classification` 宣称 `'pdk_declared'` 或在 `physical.capabilities.production_matched_body_evidence` 宣称 `True`。但当前 `validate_evidence_honesty` 与 `reader.py` / `analysis_reader.py` / `normalization/geometry_input.py` 均未检查上述字段。<br>**独立复现（Probe 4）**：在 `classification='synthetic'` 通用样本上同时篡改 `nominal_source.kind = 'pdk_declared'`、`rules[0].source.classification = 'pdk_declared'` 与 `physical.capabilities.production_matched_body_evidence = True`，调用 `read_inputs` 返回 `ok = True, issues = ()`。 | 扩展 `validate_evidence_honesty`（接收可选 `tech` owners 映射，由 `reader.py`、`analysis_reader.py`、`normalization/geometry_input.py` 统一传入），在 `classification == 'synthetic'` 时严格拒绝 `nominal_source.kind == 'pdk_declared'`、`rules[*].source.classification == 'pdk_declared'` 及 `physical.capabilities.production_matched_body_evidence is True`（返回 `EvidenceStatusConflict`），并补充负例单测/读入测试。 |
| **CR-05** | Non-blocking | Gap 3 Schema 完备性缺口（`_validate_generic_rules` 未校验 8 个核心 evaluator 齐全） | `layauto_v2/tech/_generic_schemas.py:673-696` | `_validate_generic_rules` 仅检查非 spacing 规则无重复及 `spacing_count >= 1`，未检查 8 个核心非 spacing evaluator（`frame_containment`、`fin_grid`、`device_recognition`、`body_context`、`connector_enclosure`、`terminal_graph`、`no_change_lifecycle`、`annotation_coverage`）全部存在。<br>**独立复现（Probe 5）**：仅含 1 条 `R06.lisd_spacing`、删空其余 8 条核心规则的 `layauto-tech-owner/1` `rules` 文档可通过 `validate_payload(..., 'rules')`。因 Stage 5 `constraints/engine.py:69-78` 与 `repository/publication.py:476-481` 会兜底拒绝缺失的核心规则族，不会导致 Stage 5/Stage 6 误通过，但违背 `plan.md` §4.3 schema 阶段 fail-fast 要求且 `read_inputs`/`analyze_cell` 会晚失败。 | 在 `_generic_schemas.py:_validate_generic_rules` 补齐 `seen_non_spacing == {k for k, v in variants.items() if not v[4]}` 校验，缺失任一核心 evaluator 时报 `RuleDeclarationConflict`。 |
| **CR-06** | Non-blocking | Gap 2 Schema 交叉校验缺口（未使用的 `default_parameters` 与 `allowed_tokens` 键未在 tech 加载期校验） | `layauto_v2/tech/_generic_schemas.py:608-625,699-794` | `model_v1` 仅校验 `default_parameters` 值为非空字符串，未在 `validate_generic_tech_cross_fields` 中用 `parse_cdl_literal` 按 `formats.cdl_dialect` 校验所有默认参数字面量合法性（若 CDL 中所有器件均显式给出该参数，坏默认值永远不会被发现），也未校验 `allowed_tokens` 的键属于 `parameter_axes` 中的 `CDL_TOKEN_AXES`（偏离 `plan.md` §3.2.2 line 195）。 | 在 `validate_generic_tech_cross_fields` 中校验 `allowed_tokens` 键均映射到 `CDL_TOKEN_AXES`，并调用 `parse_cdl_literal` 验证每条 `default_parameters` 字面量合法。 |
| **CR-07** | Non-blocking | Gap 3 残留描述串 | `layauto_v2/state/local_connectivity.py:353` | `LocalConnectivityDraft.coverage` 在通用 `layauto-tech-owner/1` 路径已去硬编码 `executed_rules`，但 `deferred` 元组仍保留 toy 专属字面量 `'external_body_and_BTAP'` 与 `'complete_T05_and_mandatory_rule_set'`。 | 在 `layauto-tech-owner/1` 路径改用层/规则中性标签（`w004-tech-owner/2` 保持原样以守卫 W010 既有合同/digest 零退化）。 |
| **CR-08** | Non-blocking | Gap 2 CDL 边界错误处理 | `layauto_v2/importers/cdl.py:154-162` | `importers/cdl.py` 在 `.ENDS` 时将当前已见的 `global_names` 快照进 `tops[-1]['globals']`；若 `.GLOBAL` 出现在某个 `.SUBCKT ... .ENDS` 之后，将导致 `tops[0]['globals'] != doc['globals']`，在 Stage 1 通过却在 Stage 2 `normalization/_validation.py:228` 抛出未类型化 `ValueError`。 | 要么在 Stage 1 显式拒绝 `.SUBCKT` 之后的 `.GLOBAL`（`InvalidCdlStructure`），要么在遍历完所有逻辑记录后统一将最终 `global_names`/`global_sources` 写入各 `tops` 项。 |

---

## 3. 分项审计结论（Gaps 1–4、D1–D4、`PR-12`/`PR-13`、硬编码扫描与 R27）

1. **Gap 1（统一模式、诚实矩阵、跨代兼容矩阵、报告 provenance）**：
   - 符合 D4：全仓零 `offline_calibre` 残留；统一 `mode='dummy_fixture'`，`test_w006_publication.py`（含 `:135` live `'calibre'` 触发 `ModeConflict`）零改动通过；`PR-12` 已被 D4 决策正确吸收/取消。
   - 跨文档版本兼容矩阵已在 `importers/reader.py`、`importers/analysis_reader.py` 与 `tech/schema.py` 闭合（Probe 6a/6b 独立复核 `layauto-site/1 + w004-tech-bundle/2` 报 `UnsupportedSchema`、`tool_captured + w003-validation-policy/1` 报 `InvalidSchema`）。
   - `reporting/facts.py` 与 `reporting/markdown.py` 正确透传 `provenance`（`classification`/`assurance`/`header_tool`/`lvs_*_status`/`limitations_summary`），且 `production_acceptance` 维持 `False`。
   - **缺口**：`CR-04`（`synthetic` 下未拦截 `pdk_declared` 与 `capabilities.production_matched_body_evidence=True`）。
2. **Gap 2（亚纳米精确有理数 DBU、GDS 7 模块 `passthrough_records` 链路、CDL/Query 方言）**：
   - 全仓 `float` 扫描确认零二进制 `float` 进入几何、单位、CDL 字面量或规则阈值（仅 `pipeline.py:397` `on_timing` 耗时回调及注释/报错文案）。
   - `passthrough_records` 覆盖 `importers/gds.py` → `state/layout_store.py` → `normalization/geometry_codec.py` → `state/snapshot.py` → `constraints/lifecycle.py` → `constraints/coverage.py` → `export/gds.py` → `validation/gds.py`，导体非矩形在 `passthrough_readonly_nonconductor` 下仍严格 `reject`（符合 D2），`flat_boundary_rectangles/1` 不产出该键确保 W003 零漂移。
   - `PR-13` 护栏已落地：`normalization/_validation.py:135,309-315` 正确处理 `origin == 'model_default'`；`layauto_gds_flat_boundary/1` `comparator` 在 `domain/geometry.py`、`normalization/geometry.py`、`state/layout_store.py` 与 `_generic_schemas.py` 对齐。
   - **缺口**：`CR-02`（整数 `export_policy.gds_tick_nm` 导出/回读崩溃）、`CR-03`（跨刻度导出静默破坏 `passthrough_records` 物理坐标且回读误判 pass）、`CR-06`、`CR-08`。
3. **Gap 3（纯领域 `TechRoleMap`、双 Cut、层中性规则引擎）**：
   - 全仓硬编码扫描（`TOY_N`/`TOY_P`/`BTAP_*`/`BODY_*`/`POLY`/`OD`/`LI`/`CUT`/`M1`/`FIN`/`CONTACT`/`VIA0`/`GCONTACT`/`T01..T10`）确认所有残留仅位于显式 `is_legacy` / `w004-tech-owner/2` 兼容分支、旧版常量别名或 `validation/gds.py:104` 兼容字段（并保留 `by_layer_counts`），通用 `layauto-*/1` 路径无硬编码泄漏（除 `CR-07` 非阻塞描述串）。
   - `PR-05` 多段 `GCUT` 隔离修复在 `derive/channel_identity.py:244-249`（双条件 `owner_id` + 正面积交集）与 `constraints/device_rules.py:134-145`（读有效 gate 区域）已闭合，并经合同测试验证。
   - `PR-11` `engine.evaluate_m1` 动态属性分派保持 `test_w027_boundaries.py` 零退化。
   - **缺口**：`CR-01`（`sd_split_axis` 在 `state/regions.py:116-119` 与 `constraints/device_rules.py:124-125` 误读 `operators['sd_split/1']` 导致静默失效）、`CR-05`、`CR-07`。
4. **Gap 4（无 `fixture_oracle` Stage 6 自一致性）**：
   - `domain/validation_profile.py`、`domain/validation_result.py`（含 `PR-11` line 134 `ALL_LOCAL_CHECKS` 修复）、`validation/self_consistency.py`、`validation/policy.py` 实现完整：无 `expected/`/`oracle.json` 下强制执行 5 项本地检查（含 `all_mandatory_rules`），5 项外部检查维持 `deferred`（`coverage='none'`、`deferred_is_pass=False`），`production_acceptance=False`，终态 `requires_review`，无自动放行。
5. **R27 模块依赖边界与 Typing**：
   - `layauto_v2/domain/{tech_roles,profile_dialects,validation_profile,validation_result,local_connectivity,regions,net_annotation,circuit,geometry}.py` 全部仅依赖标准库与 `domain/` 同层模块，零反向依赖。
   - 全部 R27 边界测试与 `mypy --strict` 通过。
6. **测试质量评估**：
   - 新增 `tests/unit/test_w038_dialects.py`（6 组）与 `tests/contracts/test_w038_dehardcoding.py`（5 组）结构清晰、覆盖面广；但缺少针对 `sd_split_axis != 'x_left_s_right_d'`、原生整数 `export_policy.gds_tick_nm`、跨刻度 `passthrough_records` 拒绝、`synthetic + pdk_declared` 拒绝及缺失核心规则族 schema 拒绝的定向负例/边界测试（正是 `CR-01`–`CR-05` 暴露出的盲区）。

---

## 4. 验证分工与证据复用（按 `verification-reuse`）

- **本次 Reviewer 独立实跑**（环境：Linux Python 3.12.16 `~/.virtualenvs/layauto/bin/python`，`pytest 9.2.0`，`mypy 2.5.0`，同一受审工作区快照）：
  1. 源码身份与范围核验：`git status`、`git rev-parse`、`git diff layauto_v2/ | sha256sum` 与 6 个新增文件 `sha256sum` 全部核对闭合；全仓硬编码、`float`、`offline_calibre` 与 R27 import 扫描完成。
  2. `mypy --strict` 覆盖 19 个核心新增/修改模块（`domain/{tech_roles,profile_dialects}`, `tech/{_generic_schemas,schema}`, `importers/{reader,analysis_reader,gds,cdl,_query_raw,calibre}`, `normalization/_validation`, `state/{regions,local_connectivity}`, `derive/{body_relations,channel_identity}`, `constraints/{engine,device_rules}`, `validation/{self_consistency,gds}`）：**0 issues**。
  3. 定向 pytest：
     - `tests/unit/test_w038_dialects.py`（**6/6 passed**）及 `tests/contracts/test_w038_dehardcoding.py` 前 3 项完整端到端测试（**3/3 passed**；第 4 项因单命令含 4+ 次完整管道运行超过 10 分钟超时截断）；
     - `tests/contracts/test_w006_boundaries.py`、`test_w023_boundaries.py`、`test_w024_boundaries.py`、`test_w027_boundaries.py`、`tests/unit/test_w006_publication.py` 与 `test_w038_dehardcoding.py::test_conductor_nonrectangle_strictly_rejected_even_with_marker_passthrough`：**70/70 passed**（414.26s）。
  4. **独立对抗性探针脚本（Probes 1–6）**：成功复现全部 4 项 Blocking finding（`CR-01`–`CR-04`）与 `CR-05`，并正向确认跨代混用拒绝（Probe 6a/6b）。
- **按身份采信（执行者已报结果，同 SHA-256 工作区）**：
  - 其余既有回归（`tests/unit/` 409/409、W005–W008、W010、W018、W019、W026、W029、W030 及全 63 文件 `mypy --strict`）基于已核验一致的源码/测试 SHA-256 采信，未盲目重复跑 2,200+ 全量矩阵。
- **未覆盖 / 延后**：
  - 独立 ASAP7 合成样本包（`tests/fixtures/asap7_synth_m1/`）按用户 D3 决策后置至独立 `W` 任务；
  - Python 3.13 集成全量回归待修复合并后按阶段验收执行。
- **补跑触发条件**：
  - 执行者修复 `CR-01`–`CR-04`（及建议同步处理的 `CR-05`–`CR-08`）并新增对应单测/合同测试后，须重新计算受审源码/diff SHA-256，针对受影响模块重跑 `mypy --strict`、新增/修改定向测试及受影响的导出/回读/区域/读入回归，再交独立 reviewer 复核关闭 findings。

---

## 5. R2 独立复核（针对 `CR-01`–`CR-08` 修复）

### 5.1 R2 复核元数据与受审身份

| 字段 | 内容 |
| --- | --- |
| 角色 | 独立代码 Reviewer（R2 复核，保留 R1 全部原始记录不变） |
| 复核基线 | 分支 `codex/w038-profile-dehardcoding`，`HEAD = 9532cb0e6fe6ab7be1eafe8335d3cceecbc38537`（未 commit/push；未修改 `docs/current-work.md`、`pyproject.toml`、`legacy_mvp/` 或 W035/W036 文件） |
| 更新结论（Verdict） | **`approved`**（全部 4 项 Blocking `CR-01`–`CR-04` 与 4 项 Non-blocking `CR-05`–`CR-08` 均已验证 **Closed**，无新增 finding） |

- **R2 受审源码身份（逐字节核对一致）**：
  - `git diff layauto_v2/` SHA-256：`12647686ed2ec08ced2f7747d48c997df0b5ac944490bee03b22300c6601dd1c`
  - 新增源码 / 测试 / 方案文件 SHA-256：
    - `layauto_v2/domain/tech_roles.py`：`894739761637e566b03c3462504dfc5ba0a84dd5438e24951a9375c4c06631e3`
    - `layauto_v2/domain/profile_dialects.py`：`8fe6e9b49b85bf4715e16292ffe69569e16ac74505359bec56954a7177f874f0`
    - `layauto_v2/tech/_generic_schemas.py`：`69a50d6a73481c7e69ca1979011c73e3d4837ca9be5e2d9f017ea146cd5fa52a`
    - `tests/unit/test_w038_dialects.py`：`59b607b1d5f0c6368d38392e64f941dc10b688f3d61ab1432ea21cb77abe0053`
    - `tests/contracts/test_w038_dehardcoding.py`：`c3ec15d99c47ff19085d5993420e95724495b67c28fa951d61d7e3f5b1e2aa4c`
    - `docs/tasks/W038/plan.md`：`f90d0e12d0f631047da3f21abf33168c7c00f9ad440cdae5f94adc996c4fe90f`

### 5.2 R1 Findings（`CR-01`–`CR-08`）关闭核验表

| ID | 原严重度 | R2 状态 | 复核依据（源码位置 + 独立验证） |
| --- | --- | --- | --- |
| **CR-01** | **Blocking** | **Closed** | `layauto_v2/state/regions.py:116-117` 与 `layauto_v2/constraints/device_rules.py:121` 均已改为直接读取 `physical.payload['device_extraction_contract'].get('sd_split_axis', 'x_left_s_right_d')`。独立 R2 Probe 1 复测：`sd_split_axis='x_left_d_right_s'` 下 `S` 位于右侧 (`x0=472`)、`D` 位于左侧 (`x0=160`)；`sd_split_axis='y_bottom_s_top_d'` 在横向 active 上准确触发 `UnsupportedTerminalSplit`。并已由 `test_sd_split_axis_and_neutral_connectivity_coverage_labels` 守卫。 |
| **CR-02** | **Blocking** | **Closed** | `layauto_v2/export/gds.py:126` 与 `layauto_v2/validation/gds.py:57` 均改为 `Fraction(exact_nm(policy['gds_tick_nm']))`。独立 R2 Probe 2 验证 `_output_tick_nm` 同时接受原生 `int` 与有理数对象，且独立实跑 `test_export_integer_gds_tick_and_passthrough_cross_tick_rejection` 通过（原生 `int` `gds_tick_nm=1` 完整 Stage 1–6 导出与 `geometry_readback == 'pass'`）。 |
| **CR-03** | **Blocking** | **Closed** | `layauto_v2/export/gds.py:139-145` 在 `passthrough_seq` 非空且 `tick_nm != units.nominal_tick_m * 1_000_000_000` 时 fail-closed 抛出 `ExportError('OutputCoordinateNotRepresentable', '/policies/export_policy/gds_tick_nm', ...)`；`layauto_v2/validation/gds.py:169-174` 同步在回读侧拒绝跨刻度 passthrough（`CheckProblem('fail', ...)`）。独立实跑 `test_export_integer_gds_tick_and_passthrough_cross_tick_rejection` 验证跨刻度（`1/8 nm` vs 源 `1/4 nm`）严格拒绝。 |
| **CR-04** | **Blocking** | **Closed** | `layauto_v2/domain/profile_dialects.py:75,120-150` 扩展 `validate_evidence_honesty(..., tech=tech)`，在 `classification == 'synthetic'` 下拒绝 `nominal_source.kind == 'pdk_declared'`、`physical.capabilities.production_matched_body_evidence is True` 与 `rules[*].source.classification == 'pdk_declared'`（`EvidenceStatusConflict`），并在 `importers/reader.py:142,220`（同时覆盖 `analysis_reader.py:124`）及 `normalization/geometry_input.py:193` 接线。独立 R2 Probe 4 逐一实测三类篡改：`read_inputs` 与 `analyze_cell` 双入口全部报 `EvidenceStatusConflict` 拒绝。 |
| **CR-05** | Non-blocking | **Closed** | `layauto_v2/tech/_generic_schemas.py:695-698` 增补 8 项核心非 spacing evaluator 齐全校验（缺项报 `RuleDeclarationConflict`）。独立 R2 Probe 5 与 `test_review_regressions_cr04_cr05_cr06_cr08` 验证通过。 |
| **CR-06** | Non-blocking | **Closed** | `layauto_v2/tech/_generic_schemas.py:795-822` 在 `validate_generic_tech_cross_fields` 中核验 `allowed_tokens` 键映射到 `CDL_TOKEN_AXES` 且所有 `default_parameters` 字面量按 `formats.cdl_dialect` 通过 `parse_cdl_literal`（否则 `ModelDeclarationConflict`）。`test_review_regressions_cr04_cr05_cr06_cr08` 实跑通过。 |
| **CR-07** | Non-blocking | **Closed** | `layauto_v2/state/local_connectivity.py:350-367` 在 `layauto-tech-owner/1` 路径改用中性 `deferred` 标签（`external_body_context`、`complete_connector_enclosure_and_mandatory_rule_set`、`device_extraction`），同时 `w004-tech-owner/2` 保留原 W010 标签。独立 R2 Probe 1 验证通过。 |
| **CR-08** | Non-blocking | **Closed** | `layauto_v2/importers/cdl.py:255-262` 在扫描完所有逻辑记录后统一将 `final_globals`/`final_global_sources` 回填至全部 `tops`。`test_review_regressions_cr04_cr05_cr06_cr08` 实跑验证 `.SUBCKT ... .ENDS` 后的 `.GLOBAL` 正确对齐。 |

### 5.3 R2 验证分工与证据复用（按 `verification-reuse`）

- **本次 R2 Reviewer 独立实跑**（Linux Python 3.12.16 `~/.virtualenvs/layauto/bin/python`，`pytest 9.2.0`，`mypy 2.5.0`，R2 工作区快照）：
  1. 源码身份核验：`git status`、`git rev-parse`、`git diff layauto_v2/ | sha256sum` 与 6 个新增文件 `sha256sum` 全部核对闭合；逐行审阅 10 个修复涉及模块的变更及新增回归测试。
  2. `mypy --strict` 覆盖全部 10 个 R2 修改模块（`state/regions.py`、`constraints/device_rules.py`、`export/gds.py`、`validation/gds.py`、`domain/profile_dialects.py`、`importers/reader.py`、`normalization/geometry_input.py`、`tech/_generic_schemas.py`、`state/local_connectivity.py`、`importers/cdl.py`）：**0 issues**。
  3. `pytest -q tests/unit/test_w038_dialects.py`：**7/7 passed**（0.27s，含新增 `test_review_regressions_cr04_cr05_cr06_cr08`）。
  4. **独立 R2 探针脚本**：全量复测 `CR-01`（`x_left_d_right_s` + `y_bottom_s_top_d`）、`CR-02`（`_output_tick_nm` int/rational）、`CR-04`（3 类 `synthetic` 篡改在 `read_inputs` + `analyze_cell` 双入口拒绝）、`CR-05`（缺失核心规则族 schema 拒绝）与 `CR-07`（中性 deferred 标签）：**全部通过**。
  5. `pytest -v tests/contracts/test_w038_dehardcoding.py -k test_export_integer_gds_tick_and_passthrough_cross_tick_rejection`：**1/1 passed**（309.71s，独立 E2E 复核 `CR-02` 与 `CR-03`）。
- **按身份采信**：
  - 执行者在 R2 同 SHA-256 工作区报告的 `tests/unit/`（409+7 全部通过）及 `test_full_pipeline_generic_profile_...` / `test_synthetic_pdk_declared_rejected_by_read_inputs` / `test_sd_split_axis_and_neutral_connectivity_coverage_labels`；
  - R1 未改动的 51 个 `layauto_v2/` 模块对应的既定回归与 R27 边界集（`test_w006/w023/w024/w027_boundaries.py`、`test_w006_publication.py`，R1 70/70 passed；R2 仅修改 10 个模块且均未新增任何跨层 import）。
- **未覆盖 / 延后**：
  - 独立 ASAP7 风格合成样本包（`tests/fixtures/asap7_synth_m1/`）按 D3 后置至独立 `W` 任务；
  - Python 3.13 双解释器全量集成回归留待合并后阶段验收执行。
- **补跑触发条件**：
  - 若合入 `main` 前发生源码/测试/依赖改动、分支合并冲突（如与 W035/W036/W037 集成）或进入阶段集成验收，须在合并后的受测版本上重跑受影响回归及双解释器全套验证。

### 5.4 R2 最终结论

- **Verdict**：**`approved`**。W038 Gaps 1–4 去硬编码实施、D1–D4 决策落实、`PR-13` 护栏及全部 R1 Findings（`CR-01`–`CR-08`）均已闭合，具备交 PM 验收与按授权集成的技术就绪度。

---

## 6. R3 独立复核（`3f8d328` / `R3-01`–`R3-05`）

### 6.1 R3 复核元数据与受审身份

| 字段 | 内容 |
| --- | --- |
| 角色 | 独立代码 Reviewer（R3 复核，完整保留 R1 与 R2 原始记录不变） |
| 复核基线与提交 | 分支 `codex/w038-profile-dehardcoding`，受审提交 `3f8d3287570eab922a2ecbdcf3b7e3604329a154`（父提交 `8d1e55311d8ae2a474c7184e61587c5e7b2cbe62`，审查增量 `8d1e553..3f8d328`，复核前工作区完全干净） |
| 变更范围 | 6 个运行时模块（`domain/tech_roles.py`、`importers/calibre.py`、`importers/cdl.py`、`importers/gds.py`、`state/regions.py`、`tech/_generic_schemas.py`）、2 个测试文件（`tests/unit/test_w038_dialects.py`、`tests/contracts/test_w038_dehardcoding.py`）与执行记录 `docs/tasks/W038-profile-dehardcoding.md`（未触碰 `docs/current-work.md`、`pyproject.toml`、`legacy_mvp/` 或 W035/W036 文件） |
| R3 结论（Verdict） | **`approved`**（全部 5 项外部 Review Findings `R3-01`–`R3-05` 均已独立验证 **Closed**，无新增 finding） |

### 6.2 外部 Review Findings（`R3-01`–`R3-05`）关闭核验表

| ID | 原级别 | R3 状态 | 复核依据（源码位置 + 独立验证） |
| --- | --- | --- | --- |
| **R3-01** | P1 | **Closed** | `layauto_v2/tech/_generic_schemas.py:778`（`validate_generic_tech_cross_fields`）、`layauto_v2/domain/tech_roles.py:153`（`resolve_tech_roles`）将 `cut_target` 收紧至 `('interconnect', 'gate')`，`layauto_v2/state/regions.py:156-159` 补充防御性 `UnsupportedCutTarget` 守卫。独立测试 `test_r3_diffusion_cut_rejected_and_query_provenance_matches_dialect`（1/1 passed）与 R3 对抗探针 1 确认 `diffusion` 与 `body` 层 `cut_target` 均在准入与纯领域层严格拒绝（`LayerMapConflict` / `ValueError`），同时 `gate`/`interconnect` cut 保持正常。 |
| **R3-02** | P1 | **Closed** | `layauto_v2/tech/_generic_schemas.py:808-818` 与 `layauto_v2/importers/cdl.py:185-195` 在 `parameter_key_case == 'insensitive'` 下按 `sorted(...)` 确定性顺序检测大小写折叠冲突并统一报 `ModelDeclarationConflict`。独立在 `PYTHONHASHSEED=1` 与 `PYTHONHASHSEED=99` 两种子下复跑 `tests/unit/test_w038_dialects.py`（8/8 passed）均稳定通过，零哈希顺序不确定性。 |
| **R3-03** | P1 | **Closed** | `layauto_v2/tech/_generic_schemas.py:626-633` 强制 5 个核心 FinFET 轴（`fins_per_finger`/`finger_count`/`multiplicity`/`channel_length`/`fin_width`）均须属于 `required_parameters \| default_parameters`（否则 `ModelDeclarationConflict`），`layauto_v2/importers/cdl.py:241-244` 补充运行时 5 核心轴齐全守卫（否则 `MissingCdlParameter`）。独立 R3 对抗探针 2 逐一将全部 5 个核心轴单独置入 `optional_parameters`（无 default）均触发 `ModelDeclarationConflict`。 |
| **R3-04** | P2 | **Closed** | `layauto_v2/importers/gds.py:147-162,234,248` 对 `UNKNOWN_STREAM_KEY` 与 `NONRECT_BOUNDARY` 两类透传 `BOUNDARY` 统一施加 `_validate_polygon_xy`（≥4 点闭合、≥3 不同顶点、纯整数鞋带面积非零，否则 `InvalidGdsPolygon`）；`:272-313` 对透传 `TEXT` 强制标准 GDSII 子记录顺序/类型/长度/`PATHTYPE ∈ {0,1,2,4}`/`REAL8`（`MAG > 0`、`ANGLE` 合法）/`STRING`（≤512B 可打印 ASCII 无内嵌 NUL）与成对 `PROPATTR`+`PROPVALUE`（≤128B 可打印 ASCII）。独立 R3 对抗探针 3 覆盖未闭合 `UNKNOWN_STREAM_KEY` 多边形、负 `MAG`、非规格化 `ANGLE` REAL8、`PATHTYPE` 乱序置于 `PRESENTATION` 前、超长 `STRING`(514B)、含内嵌 NUL `STRING` 及超长 `PROPVALUE`(130B)，全部按预期 typed-fail。 |
| **R3-05** | P2 | **Closed** | `layauto_v2/importers/calibre.py:70-94,282-284` 按方言动态生成 `vertices_nm` 与 `unit` 的 `derivation` 字符串（保留 `is_legacy` 精确旧串），全仓 `rg` 确认再无其它 `raw(y,x)` 硬编码。独立实跑 `test_r3_diffusion_cut_rejected_and_query_provenance_matches_dialect` 验证 `(x,y)` 通用方言产出 `raw(x,y) * 1000 / precision nm`，R3 对抗探针 4 实测 `read_inputs(tests/fixtures/w003_m1/site_config.yaml)` 确认 W003 既有溯源字符串逐字节零漂移。 |

### 6.3 R3 验证分工与证据复用（按 `verification-reuse`）

- **本次 R3 Reviewer 独立实跑**（Linux Python 3.12.16 `~/.virtualenvs/layauto/bin/python`，`pytest 9.2.0`，`mypy 2.5.0`，受审提交 `3f8d3287570eab922a2ecbdcf3b7e3604329a154`）：
  1. 身份与 diff 审计：`git status`、`git rev-parse HEAD` 与 `git show 3f8d328` 逐行核查全部 6 个运行时模块与 2 个测试文件改动；`rg` 全仓核查 `raw(y,x)` 仅存 `calibre.py:86` 旧版兼容分支。
  2. `mypy --strict` 覆盖全部 6 个修改运行时模块（`domain/tech_roles.py`、`importers/calibre.py`、`importers/cdl.py`、`importers/gds.py`、`state/regions.py`、`tech/_generic_schemas.py`）：**0 issues**。
  3. `tests/unit/test_w038_dialects.py` 在 `PYTHONHASHSEED=1`（**8/8 passed**, 0.34s）与 `PYTHONHASHSEED=99`（**8/8 passed**, 0.28s）下双种子通过。
  4. `pytest -q tests/contracts/test_w038_dehardcoding.py -k test_r3_diffusion_cut_rejected_and_query_provenance_matches_dialect`：**1/1 passed**（1.40s）。
  5. **独立 R3 对抗探针脚本（4 组）**：覆盖 `body`/`diffusion` cut 拒绝、5 个核心轴逐一缺省拒绝、7 类 GDS 透传边界畸形（含 `UNKNOWN_STREAM_KEY`、负 `MAG`、坏 `ANGLE`、乱序 `PATHTYPE`、超长/内嵌 NUL `STRING`、超长 `PROPVALUE`）以及 W003 真实样本 `read_inputs` 溯源零退化：**全部通过**。
- **按身份采信**：
  - 执行者在同提交 `3f8d328` 对应代码上报告的 W005/W007 零退化回归（306/306 passed）与完整 Stage 1–6 `test_full_pipeline_generic_profile_sub_nm_dual_cut_passthrough_and_golden_free_stage6` / `test_sd_split_axis_and_neutral_connectivity_coverage_labels`；
  - `8d1e553` 以来未触碰模块对应的既有回归与 R27 边界集（`3f8d328` 未引入任何新跨层依赖）。
- **未覆盖 / 延后**：
  - 独立 ASAP7 风格合成样本包（`tests/fixtures/asap7_synth_m1/`）按 D3 后置至独立 `W` 任务；
  - Python 3.13 双解释器全量集成回归留待合并后阶段验收执行。
- **补跑触发条件**：
  - 若后续追加代码变更、与并行分支（W035/W036/W037）合并或合入 `main` 进入阶段验收，须在最终集成版本上执行受影响回归与双解释器全套验证。

### 6.4 R3 最终结论

- **Verdict**：**`approved`**。提交 `3f8d3287570eab922a2ecbdcf3b7e3604329a154` 完整且安全地关闭了全部 5 项外部 review 发现（`R3-01`–`R3-05`），保持 W003/W004 零退化与 `mypy --strict` 清洁，具备交付 PM 验收与按授权推送/集成的就绪度。


