# W038 A1 方案：去硬编码开放配置与第二套 ASAP7 风格合成样本规格

- **基线版本**：`main@9532cb0e6fe6ab7be1eafe8335d3cceecbc38537`（任务分支 `codex/w038-profile-dehardcoding`）
- **适用任务卡**：[W038-profile-dehardcoding.md](../W038-profile-dehardcoding.md)
- **架构依据**：[docs/architecture.md](../../architecture.md) §2.2–2.7、§3.1–3.6、§4.1–4.8、§5.1–5.9、§8.3–8.5、§10.1–10.6、§11.15、§12.1–12.8
- **修订记录**：v3（已落盘用户确认的 D1–D4 决策：D1/D2 采纳推荐项 A；D3 不拆分 W038a/W038b，W038 专注 Gaps 1–4 核心去硬编码与定向单测/合同测及 W003/W004 零退化，独立 ASAP7 合成样本与完整双入口 E2E 后置为独立 `W` 任务；D4 移除，不引入 `offline_calibre` 特殊模式，统一由单一离线读文件模式承接合成与真实预捕获文件、仅以 `classification`/`assurance`/`tool`/`lvs_*_status` 诚实区分来源）。

---

## 1. 目标、治理红线与架构不变量

### 1.1 核心原则（单一链路 + 版本化配置驱动）

1. **单一读入与核心链路**：不新增第二套平行 parser、normalizer、constraint engine 或 validator。旧版 W003/W004（`w003-*` / `w004-*`）与新版通用配置（`layauto-*`）在 `tech/schema.py` 按 `schema_version` 分派校验后，均归一解析为**同一组不可变领域 DTO**（`domain/profile_dialects.py`、`domain/tech_roles.py`），下游全部消费统一数据模型。
2. **既有 W003/W004 零退化**：既有 `w003-*` / `w004-*` `schema_version` 及 `toy_*` / `calibre_like_synthetic/2` profile ID 保留原样严格校验与既有错误码（含负例测试、wire/digest 字节兼容与 `test_w006_publication.py:135`），不改既有样本判据即可 100% 通过。
3. **精确有理数与无损几何**：不引入 binary float；支持亚纳米精确 DBU（如 `1/4 nm = 0.25 nm`、`1/10 nm = 0.1 nm`）时，保持整数 DBU 时返回 `int`（兼容 W003 canonical digest），非整数 DBU 时使用 `Fraction`，全部坐标/间距/包围/轨道运算严格精确。
4. **配置边界（§12.5）**：`site_config` 只选路径、模式与策略，不承载器件/网络/几何/规则真值，不得放宽 tech bundle 单位误差界或禁用 mandatory rules。
5. **治理红线（U01 / W002 G1–G4）**：
   - `synthetic` 配置不得宣称 `tool.executed=true`、`lvs_match_status='matched'`、`production_technology!=null` 或 `production_acceptance=true`。
   - 即使 `tool_captured` 离线样本接入同一文件读入链路，在无 Stage 6 实工具 DRC/LVS signoff 闭环前，`production_acceptance` 仍强制为 `false`，正常终态维持 `requires_review`，外部工具检查维持 `deferred`（`coverage='none'`、`deferred_is_pass=false`）。
   - 合成样本与真实预捕获样本必须遵守同一格式与配置合同（若合成样本不过，说明其格式与真实样本未统一，应修正格式而非分叉模式）；独立 ASAP7 风格合成样本包后置为后续独立 `W` 任务，绝不冒充真实商业 PDK 或关闭 W002 G1–G4。
6. **模块依赖边界（R27）**：新增纯数据解析器与不可变 DTO 置于 `layauto_v2/domain/`（无 IO，不 import `state`/`tech`/`importers`/`repository`/`pipeline`/`tooling`），满足 `test_w006_boundaries.py`、`test_w010_contracts.py`、`test_w023_boundaries.py`、`test_w024_boundaries.py`、`test_w027_boundaries.py`。

### 1.2 版本分派与跨文档版本兼容矩阵

遵循现有 `tech/schema.py:300-318`（`coordinate_projection` 按 `id` 分派）和 `tech/analysis_schema.py`（`layauto-*` 命名）模式，在 `tech/schema.py` 为每个文档 kind 引入 `schema_version` 分派表：

| 文档 kind | 既有严格版本（保留原校验与错误码） | 新增通用版本（开放配置驱动） | 备注 |
| --- | --- | --- | --- |
| `site` | `w003-site/1` | `layauto-site/1` | 保持统一预捕获读文件模式 `mode: dummy_fixture`（live `calibre` 留待 G5）；合成与真实预捕获文件走同一链路、以 `classification`/`assurance`/`tool`/`lvs` 诚实区分来源 |
| `tech` | `w004-tech-bundle/2` | `layauto-tech-bundle/1` | 开放 `classification: synthetic \| tool_captured` 与可选 `production_technology` |
| 6 个 tech owners | `w004-tech-owner/2` | `layauto-tech-owner/1` | `drawn/derived/physical/formats/coordinate/rules` 同一 owner 分区不变（`OWNER_KEYS`） |
| `header`（full） | `w004-query-header/2` | `layauto-query-header/1` | 允许通用 `query_dialect_version`、任意正 `geometry_precision`、任意轴序及诚实 `tool`/`lvs` 状态 |
| `header`（analysis） | `layauto-analysis-query-header/1` | 同版本放开（遵循同一诚实矩阵） | 其 schema 本身已开放，解除 `analysis_reader.py` 复用 `_header_status` 带来的硬编码限制 |
| `dialect` | `w004-calibre-like-dialect/2` | `layauto-calibre-query-dialect/1` | 将自然语言描述改为机器消费的结构化语法声明 |
| `requests` | `w004-query-requests/2` | `layauto-query-requests/1` | 支持配置化 command token 映射 |
| `body` | `w004-synthetic-tapcell-context/2` | `layauto-body-context/1` | 允许与 tech 一致的 `classification`、自定义单位刻度、层名与精确有理 `bbox` |
| `export_policy` | `w003-export-policy/1` | `layauto-export-policy/1` | 允许引用 `gds_real8_exact_rational/1` 与 `layauto_cdl_dialect/1` 等通用合同 ID |
| `validation_policy` | `w003-validation-policy/1` | `layauto-validation-policy/1` | 支持无 `fixture_oracle` 的自一致性策略，引入层中性检查 ID `all_mandatory_rules` |
| `limitations` | `w003-limitations/1` | `layauto-limitations/1` | 按 `classification` 诚实记录 `tool_captured`/`real_tool_executed`/`query_assurance` |
| `rules[*]` | `w003-toy-rule/1`, `w004-toy-rule/2` | `layauto-rule/1` | 层中性 `exact_evaluator_ref` 与显式 `target_layer` 操作数声明 |

#### 跨文档版本兼容矩阵（闭环 PR-10）

| 组合 | 是否允许 | 校验位置与拒绝错误码 |
| --- | --- | --- |
| 全套 `w003-*` / `w004-*`（含 `w004-coordinate-example/2` 或 `layauto-layer-discretization/1`） | **允许（原样严格校验）** | 保持既有 W003/W004 行为与全部负例测试 100% 一致 |
| 全套 `layauto-*/1`（含 `layauto-layer-discretization/1`） | **允许** | 通用数据驱动路径 |
| `tech_bundle` 与 6 个 owner 混代（如 `w004-tech-bundle/2` + 任一 `layauto-tech-owner/1`，或 `layauto-tech-bundle/1` + 任一 `w004-tech-owner/2`） | **拒绝** | `tech/schema.py:validate_tech_payload` + `importers/reader.py` → `OwnerConflict`（tech bundle 内部 6 个 owner 必须同代一致） |
| `w003-site/1` 混搭 `layauto-*`（如 `layauto-tech-bundle/1`、`layauto-query-header/1`、`layauto-validation-policy/1`） | **拒绝** | `importers/reader.py` → `UnsupportedSchema`（保证 `w003-site/1` 严格契约不被绕过） |
| `layauto-site/1` 搭配 `layauto-tech-bundle/1` + `w003-validation-policy/1`（仅当 `classification=='synthetic'` 且有 `expected/`/`oracle.json` 时） | **允许（不推荐，显式受控）** | 若 `validation_policy` 为 `w003-validation-policy/1`，则强制执行 W003 11 项（含 `fixture_oracle`）；`layauto-site/1` + `w004-tech-bundle/2` **拒绝**（`UnsupportedSchema`） |
| `layauto-query-header/1` 混搭 `w004-calibre-like-dialect/2` 或 `w004-query-requests/2`（反之亦然） | **拒绝** | `importers/reader.py` / `importers/analysis_reader.py` → `DependencyClosureMismatch`（query bundle 内部 header/dialect/requests 须同代一致） |
| `layauto-cell-analysis-request/1` + `layauto-analysis-query-header/1` 搭配 `w004-tech-bundle/2` 或 `layauto-tech-bundle/1` | **允许** | 保持 W016/W019 既有 analysis 样本零退化，同时支持 `layauto-tech-bundle/1` 单 cell 分析；其中 query closure 内的 `dialect`/`requests` 须同代一致 |

---

## 2. Gap 1 方案：模式、分类与诚实状态解耦

### 2.1 问题定位（`main@9532cb0` 实查）

- `tech/schema.py`: `site.mode` 锁死 `enum('dummy_fixture')`（:175）；`tech.classification` 锁死 `synthetic`、`production_technology` 锁死 `null`（:185）；`coordinate` 锁死 `synthetic`（:308）；`limitations`/`body`/`validation_policy`/`export_policy`/`dialect` 多处 `literal('synthetic'...)`。
- `importers/reader.py:_header_status`（:111-137）、`_body`（:140-158）及复用的 `importers/analysis_reader.py:78,118,146`：硬锁 `classification='synthetic'`、`assurance='synthetic'`、`tool.executed=False`、`lvs_match_status in (not_run, unknown)`、`query_dialect_version='calibre_like_synthetic/2'`、`geometry_precision=20000`、`axis_order=('y','x')`；**且原代码在加载 closure 中的 `dialect.json` 之前就调用了 `_header_status`（PR-06）**。
- `normalization/geometry_input.py:163-185`：重复硬锁 `body.classification=='synthetic'`、`lvs_status in ('not_run','unknown')`、`unit.name=='nm'`。
- `domain/publication.py:120,316-326`、`pipeline.py:157-158`、`tooling/fixture.py:16,71-72` 与 `repository/publication.py:154,170,315,432,741`：`RunRequest.requested_mode` 未传入 `FixtureCapture` 且未绑定到 `site['mode']`；`ToolRunResult` 锁死 `tool_name='fixture-reader'`、`mode='dummy_fixture'`；且 **`tests/unit/test_w006_publication.py:135` 显式断言 `create_attempt(requested_mode='calibre')` 抛出 `ModeConflict`**（PR-06）。
- `reporting/facts.py:161-166` 与 `reporting/markdown.py:198`：仅输出固定 `command_note`，未向报告透传 `header` 的 `classification`、`assurance`、`tool`、`lvs_*_status` 与 `tech.classification`、`limitations` 摘要。
- `importers/config.py:46-47`、`reader.py:76`、`analysis_reader.py:53,247`、`geometry_input.py:62`：超限校验抛原生 `ValueError` 且 bootstrap 限额分散硬编码（PR-09）。

### 2.2 诚实状态不变量矩阵（`domain/profile_dialects.py` 统一校验）

> **统一预捕获模式原则（已由用户确认，移除 D4）**：架构 §12.6 将 `mode='calibre'` 定义为由 `tooling/` 实时运行 Calibre（G5，W038 明确非目标），且既有合同测试 `tests/unit/test_w006_publication.py:135` 显式断言 `requested_mode='calibre'` 必须触发 `ModeConflict`。**不再因“合成 vs 真实”增设 `offline_calibre` 分支模式**——所有磁盘预捕获文件（无论来自合成样本还是真实服务器提前跑好的 Calibre 输出）统一走同一读文件模式（`mode='dummy_fixture'`）与同一解析链路；来源真伪仅通过 `classification`、`assurance`、`header.tool`、`lvs_*_status`、`tech.production_technology` 与 `limitations` 诚实区分。若合成样本在统一格式下无法通过，说明合成样本格式有问题，应与真实样本格式对齐而非制造模式分叉。

所有读取入口（`importers/reader.py`、`importers/analysis_reader.py`、`normalization/geometry_input.py`）共用同一纯函数 `validate_evidence_honesty(site, tech_bundle, header, limitations, body_or_none)`，强制以下不变量：

| 维度 | `classification == "synthetic"` | `classification == "tool_captured"`（离线预捕获） | 违例错误码 |
| --- | --- | --- | --- |
| `site.mode` / `header.mode` | 必须均为 `'dummy_fixture'` | 必须均为 `'dummy_fixture'`（统一预捕获读文件模式；live `'calibre'` 留待 G5） | `EvidenceStatusConflict` |
| `header.classification` / `tech.classification` / `limitations.classification` | 必须一致为 `'synthetic'` | 必须一致为 `'tool_captured'` | `EvidenceStatusConflict` |
| `header.assurance` | 必须为 `'synthetic'` | 必须 ∈ `{'lvs_matched', 'bound_unverified'}` | `EvidenceStatusConflict` |
| `header.tool` | `executed=False, name=None, version=None` | `executed=True`, `name` 与 `version` 非空（记录上游生成该捕获文件的工具） | `EvidenceStatusConflict` |
| `header.query_database_id` | 必须 `None` 且 `absence_reason` 非空 | `assurance=='lvs_matched'` 时必须非空；`bound_unverified` 时可为空但 `absence_reason` 必填 | `EvidenceStatusConflict` |
| `(lvs_completion_status, lvs_match_status)` | 必须 ∈ `{('not_run','not_run'), ('unknown','unknown')}` | `lvs_matched` 须 `('completed','matched')`；`bound_unverified` 须 ∈ `{('completed','matched'), ('completed','unknown'), ('unknown','unknown'), ('not_run','not_run')}`；`failed/error/mismatched/unmatched/incomplete` 一律拒绝 | `EvidenceStatusConflict` |
| `tech.production_technology` | 必须 `None` | 可 `None` 或结构化对象 `{'name': text, 'version': text, 'pdk_ref': maybe(text)}` | `InvalidSchema` / `EvidenceStatusConflict` |
| `limitations.tool_captured` / `real_tool_executed` | 均为 `False` | `tool_captured=True`，`real_tool_executed=True`（声明上游工具捕获），`no_product_acceptance_claim=True` | `EvidenceStatusConflict` |
| `validation_policy.production_acceptance` | 必须 `False` | 必须 `False`（M1 无实工具 Stage 6 signoff 闭环，见 D01） | `InvalidSchema` / `UnsupportedValidationPolicy` |
| `body.classification` / `body.production_matched_body_evidence` | `classification='synthetic'`, `production_matched_body_evidence=False`, `lvs_status in ('not_run','unknown')` | `classification='tool_captured'`；仅当 `lvs_status=='matched'` 且 `header.assurance=='lvs_matched'` 时才允许 `production_matched_body_evidence=True`，否则 `False` | `EvidenceStatusConflict` |

### 2.3 Reader 执行序、`publication` 与 `reporting` 适配

1. **拆分 `_header_status` 执行顺序（`importers/reader.py` & `importers/analysis_reader.py`）**：
   - **Phase 1（closure 加载前）**：校验 `header` 的诚实状态（`mode == site['mode']`、`classification`/`assurance`/`tool`/`lvs_*_status`/`query_database_id`/`header_id`/`query_run_id`、`geometry_unit_contract == formats.unit_scale_contract.id`）。
   - **Phase 2（closure 加载 `query_docs['dialect']` 与 `requests` 后）**：将 `query_docs['dialect']` 解码为共享 `QueryDialectSpec`（见 §3.3），再对照 `QueryDialectSpec` 与 `formats.unit_scale_contract` 校验 `header['query_dialect_version'] == dialect['id']`、`header['parser_contract_version']`、`header['query_unit']`（`geometry_precision`、`axis_order`、`metres_per_unit`、`name`）。
   - `importers/analysis_reader.py:146` 同步扩展 closure 文档版本分派表，支持 `layauto-query-requests/1` 与 `layauto-calibre-query-dialect/1`；`importers/reader.py:140-158` 的 `_body`（被 full run 与 `normalization/analysis.py:188` 共用）接收 `header` 并复用 `validate_evidence_honesty`，移除硬编码 `'synthetic'` / `production_matched_body_evidence is False`。
2. **`RunRequest` / `ToolRunResult` / `repository/publication.py` 保持不变**：
   - `RunRequest.requested_mode` 继续保持 `'dummy_fixture'`（live `'calibre'` 留待 G5，`test_w006_publication.py:135` 与全部 wire/publication 合同零改动通过）。
   - `ToolRunResult` 与 `domain/publication_codec.py` 保持原样，不伪造 live EDA 执行。
3. **`reporting/facts.py` 与 `reporting/markdown.py`**：
   - 在 `report['inputs']` 中保留全部既有 W030 字段，新增 `provenance` 子对象：`classification`、`assurance`、`header_tool`（`executed`/`name`/`version`）、`lvs_completion_status`、`lvs_match_status`、`tech_profile_id`、`tech_classification`、`limitations_ref`、`limitations_summary`（`tool_captured`、`real_tool_executed`、`no_product_acceptance_claim`）。
   - `report.md` 同步输出上述可读字段，明确区分 `synthetic` 与 `tool_captured`、以及 `production_acceptance=false`。
4. **Bootstrap 读取限额统一（闭环 PR-09）**：
   - `importers/config.py:46-47` 超限改为抛出 typed `InputError('config', 'InvalidLimit', ...)`；
   - `importers/config.py`、`importers/reader.py:76-77`、`importers/analysis_reader.py:53-54,247`、`normalization/geometry_input.py:62-63` 在加载 `formats.limits` 之前的 bootstrap 读取统一采用全局安全天花板（`50 MB / depth 64`）；加载 `formats.limits` 后立即按该 profile 声明的 `max_bytes_per_text_file` / `max_json_depth`（且 `w004-tech-owner/2` 维持 `1 MB / 32` 上限）重验全部已读入与外部文档。

---

## 3. Gap 2 方案：GDS / CDL / Calibre Raw Query 方言配置化与亚纳米精确 DBU

### 3.1 GDS 方言、精确有理数刻度与 `passthrough_records` 端到端合同

#### 3.1.1 精确有理数 DBU（解除 1 nm 锁死，闭环 PR-08）
`importers/gds.py:65-103` 的 REAL8 解码与 nearest-56 绑定已支持任意正有理数，改造聚焦于 schema 放开与全链路 `int | Fraction` 刻度兼容：

- **新合同 ID**：`gds_real8_exact_rational/1`（保留 `toy_gds_real8_nm/1` 原有 1 nm / 1 µm 强约束与错误码 `UnitDeclarationConflict`）。
- **`formats.json#/unit_scale_contract`（`layauto-tech-owner/1`）**：
  - `id`: `'gds_real8_exact_rational/1'`（或 `'toy_gds_real8_nm/1'`）
  - `nominal_tick_m`: `positive_exact`（如 `1/4_000_000_000` = 0.25 nm，`1/10_000_000_000` = 0.1 nm）
  - `nominal_user_unit_m`: `positive_exact`（如 `1/1_000_000` = 1 µm）
  - `gds_units_first_nominal`: `positive_exact`，校验 `== nominal_tick_m / nominal_user_unit_m`（否则 `UnitDeclarationConflict`）
  - `canonical_tick_nm`: `positive_exact`（整数或规范 `{numerator, denominator}`），校验 `(nominal_tick_m * 1_000_000_000) / rational(canonical_tick_nm)` 为正整数（确保 `source_to_canonical` 无量化；默认 `== nominal_tick_m * 1e9`，否则 `UnitDeclarationConflict`）
  - `nominal_source.kind`: `enum('hand_authored_test_choice', 'pdk_declared', 'tool_captured_declared')`（与 `classification` 协同校验：`synthetic` 下禁止 `pdk_declared`）
- **`frame_origin_nm` 收敛策略（闭环 PR-08）**：
  - `layauto-layer-discretization/1` 的 `frame_origin_nm` **保持整数 nm 二元组 `(int, int)`**（`tech/schema.py:309`、`state/projection_model.py:42-44,59`、`domain/snapshot_coordinates.py:73` 的 hex 编码 wire 合同零破坏）；亚纳米轨道相位偏移全部由已原生支持 `Fraction` 的 `fin_lower_edge_offset_nm` / `first_centre.lower_edge_nm`（`tech/projection.py:10-16`）表达。
  - 同时修正 `normalization/projection_model.py:31`：`origin_nm % units.canonical_tick_nm` 改为 `(Fraction(origin_nm) / units.canonical_tick_nm).denominator != 1`，使整数 nm 原点与任意亚纳米 `canonical_tick_nm`（如 `1/4 nm`、`1/10 nm`）完全精确整除。
- **全链路 `canonical_tick_nm: int | Fraction` 改造清单（含 PR-08 全部位置）**：
  - `domain/geometry.py:187-219`：`UnitBinding.canonical_tick_nm` 底层为 `int` 时返回 `int`（**保持 W003 `semantic_digest` 与 codec 编码字节 100% 不变**），为有理数对象时返回 `Fraction`；`source_to_nm` / `nm_to_canonical` / `canonical_to_nm` / `canonical_to_source` 全部走 `Fraction` 精确算术。
  - `domain/net_annotation.py:384,473,481,804`（含 `TargetEvidence.__post_init__` 与 `validate_binding_operands`）、`domain/analysis_annotation.py:20`、`annotation/channel_identity.py:42`、`derive/fin_count.py:15`、`state/discrete_occupancy.py:149`：统一 `tick_nm` / `scale: int | Fraction`，正值校验为 `(type(t) is int and t > 0) or (type(t) is Fraction and t > 0)`。
  - `constraints/operands.py:35,46`、`constraints/result.py:33-57`、`constraints/drawn.py:39,64-66,76,91`、`constraints/enclosure.py:76,161`、`constraints/device_rules.py:216`、`state/local_connectivity.py:190`、`validation/gds.py:134`：统一使用 `exact_nm(value) -> int | Fraction`；`PairMeasurement.distance_squared_nm2` 为精确 `int | Fraction`，`distance_nm` 支持完全平方有理数精确开方；`RuleParameters` 中 `margin_nm` / `active_enclosure_nm` / `enclosure_nm` / `min_distance_nm` 及 `fin_count_profile` 中 `fin_width_nm` / `fin_pitch_nm` / `fin_lower_edge_offset_nm` 在 `layauto-tech-owner/1` 支持 `nonnegative_exact` / `positive_exact` / `exact`（整数优先保持原类型，非整数用 `Fraction`）。
  - **PR-10 澄清**：`annotation_match_tolerance_nm` 在 W038 仍仅支持精确 `0`（整数 `0` 或有理 `0/1`），非零容差空间匹配算法留待后续能力，不在 schema 层静默放行非零值。

#### 3.1.2 GDS 能力配置、`max_records` 限额与 `passthrough_records` 全链路合同（闭环 PR-07）
- **新能力 ID**：`layauto_gds_flat_boundary/1`（保留 `flat_boundary_rectangles/1` 严格行为与错误码）。
- **`formats.json#/geometry_capability`（`layauto-tech-owner/1`）**：
  - `id`: `'layauto_gds_flat_boundary/1'`，`stream`: `'GDSII'`，`top`: `'one_reachable_flat_cell'`
  - `allowed_versions`: 非空正整数数组（如 `[5, 6, 7, 600]`），`output_version`: 必属于 `allowed_versions`（或 `'preserve_source'`，默认取源 GDS 实际版本号，确保导出必在允许集内并可回读！）
  - `supported_elements`: `('BOUNDARY',)` 或 `('BOUNDARY', 'TEXT')`
  - `text_policy`: `enum('reject', 'passthrough_readonly')`（**推荐默认 `'reject'`，见 D2**）
  - `nonrectangle_policy`: `enum('reject', 'passthrough_readonly_nonconductor')`（**推荐默认 `'reject'`，见 D2**；仅允许 `role == 'marker'` 层保留原始多边形字节与顶点，导体/器件/frame/cut/via/contact 层非矩形仍严格 typed-fail `UnsupportedNonrectangle`）
  - `unknown_stream_key_policy`: `enum('reject', 'passthrough_readonly')`（默认 `'reject'`；为 `'passthrough_readonly'` 时须提供显式 `passthrough_stream_keys` 白名单，白名单外仍严格 `UnknownStreamKey`——绝不静默丢弃）
- **`passthrough_records` 端到端全链路合同（覆盖 7 个模块）**：
  1. **`importers/gds.py`**：仅在 `layauto_gds_flat_boundary/1` 下产出 `'passthrough_records'` 键（`flat_boundary_rectangles/1` **不产出该键**，保证 W003 `gds.payload` 字节完全不变！）。每条记录含：`{'kind': 'TEXT' | 'NONRECT_BOUNDARY' | 'UNKNOWN_STREAM_KEY', 'element': str, 'layer': int, 'subtype': int, 'raw_bytes': bytes, 'byte_offset': int, 'record_index': int, 'record_count': int, 'byte_length': int, 'text_string': str | None}`，同时校验 `TEXT` / 非矩形 `BOUNDARY` 完整子记录结构（含 `ENDEL`）且 `raw_bytes == source.data[byte_offset:byte_offset + byte_length]`。
  2. **`state/layout_store.py:33-78`**：
     - 当 `capability['id'] == 'flat_boundary_rectangles/1'` 时，保留原精确键集（无 `'passthrough_records'`）与 `stream_record_count == 8 + 5 * len(elements)`、`ordinal == 6 + 5 * i`。
     - 当 `capability['id'] == 'layauto_gds_flat_boundary/1'` 时，接受 `'passthrough_records'`，校验 `stream_record_count == 8 + 5 * len(elements) + sum(r['record_count'] for r in passthrough_records)`，并校验所有 `elements` 与 `passthrough_records` 的 `(record_index, record_count)` 区间从 `6` 起连续无重叠覆盖至 `stream_record_count - 2`、且每条 `raw_bytes` 与 `raw_document` 切片逐字节相等；`LayoutDraft` 增加只读字段 `passthrough_records: tuple[FrozenMap, ...] = ()`（W003 默认空且不改变 `to_value()` 旧键，仅非空或 `layauto_gds_flat_boundary/1` 时序列化）。
  3. **`state/snapshot.py`**：在 `geometry` 节点仅当 `layauto_gds_flat_boundary/1` 时保存 `passthrough_records`（每条保留 `kind/element/layer/subtype/raw_bytes_sha256/raw_bytes/source`），不参与 `records`/占用/连通图。
  4. **`export/core.py:31` & `export/gds.py:104-105,117,128`**：
     - `export/core.py:31` 同时支持 `'w003-export-policy/1'` 与 `'layauto-export-policy/1'`；
     - `export/gds.py` 支持 `layauto_gds_flat_boundary/1` 与任意已注册 `unit_scale_contract.id`，按 `output_version` 写 HEADER 记录，在排序后的 `BOUNDARY` 之后、`ENDSTR` 之前按确定性顺序（`sorted(r['raw_bytes'])`）无损回写全部 `passthrough_records` 原始字节！
  5. **`constraints/lifecycle.py`（`T09` / `R10`）**：核验捕获的每条 `passthrough_records` 的 `raw_bytes` 签名在已发布 snapshot 中 100% 无损保留、无增删改。
  6. **`constraints/coverage.py`（`T10` / `R11`）**：对每条 `passthrough_records` 输出独立 `passthrough_disclosed` 观测（标注 `kind/layer/subtype/source`），不混入导体 `classifications`/`targets` 集合，不破坏既有 `captured == set(records) == set(classifications)` 对物理 `BOUNDARY` 记录的校验。
  7. **`validation/gds.py:90-144`**：回读导出 GDS 时，分别比对 `BOUNDARY` 精确几何多重集与 `passthrough_records` 原始字节多重集（二者均须与 snapshot 完全一致，遗漏或篡改任一条 `TEXT`/非矩形即 `fail`）。
- **`formats.json#/limits` 限额配置化**：
  - `w004-tech-owner/2` 保留原硬上限 `(max_records <= 1000, max_bytes_per_text_file <= 1_000_000, max_json_depth <= 32)`（确保 `test_w005_config.py:171-179` 零改动通过）。
  - `layauto-tech-owner/1` 提升安全天花板至 `(max_records <= 500_000, max_bytes_per_text_file <= 50_000_000, max_json_depth <= 64)`。

### 3.2 CDL 方言配置化（闭环 PR-04 全部 7 处耦合）

#### 3.2.1 `formats.json#/cdl_dialect`（`layauto_cdl_dialect/1`）
将 `toy_literal_cdl/1` 的散文描述改为机器驱动结构化配置（旧 `toy_literal_cdl/1` 原样保留）：

```json
{
  "id": "layauto_cdl_dialect/1",
  "case_sensitivity": "sensitive",
  "directive_case": "insensitive",
  "identifier_charset": "standard_spice",
  "device_prefixes": ["M", "X"],
  "continuation": "leading_plus",
  "comments": {
    "full_line_star": true,
    "inline_dollar": true,
    "pininfo_comment": true
  },
  "supported_directives": [".SUBCKT", ".ENDS"],
  "optional_readonly_directives": [".GLOBAL"],
  "numeric_suffixes": {
    "f": {"numerator": "1", "denominator": "1000000000000000"},
    "p": {"numerator": "1", "denominator": "1000000000000"},
    "n": {"numerator": "1", "denominator": "1000000000"},
    "u": {"numerator": "1", "denominator": "1000000"},
    "m": {"numerator": "1", "denominator": "1000"}
  },
  "allow_decimal_literals": true,
  "allow_scientific_notation": true,
  "parameter_key_case": "insensitive",
  "ends_name_policy": "optional_or_matching",
  "dependency_closure": "empty_only",
  "semantic_comparator": "layauto_cdl_semantic/1",
  "models_ref": "physical.json#/models"
}
```

#### 3.2.2 全链路模型与参数合同（逐一闭合 PR-04 的 7 处位置）
1. **模型参数轴与类型（`physical.json#/models`）**：
   - `terminal_order`：4 端无重复排列（`set == {'D','G','S','B'}`）；`importers/cdl.py:160-161`、`normalization/_validation.py:197`、`derive/terminal_relations.py:101` 全部改按 `model['terminal_order']` 动态索引，不再写死 `('D','G','S','B')`。
   - `parameter_axes`：映射至闭集轴枚举 `{'fins_per_finger', 'finger_count', 'multiplicity', 'channel_length', 'fin_width', 'threshold_token', 'area_metric', 'perimeter_metric', 'stress_metric', 'opaque_token'}`（核心 5 轴必填，不再强制 `VT`/`threshold_token`）。
   - `required_parameters`、`optional_parameters`、`default_parameters`：须满足 `required ∩ optional == ∅`、`default_parameters` 键仅允许出现在 `optional_parameters` 且值通过同类型精确校验；`normalization/semantic.py:55`、`normalization/_validation.py:207` 与 `export/cdl.py:59` 改为校验 `set(required) <= set(explicit_params) <= set(axes)` 且应用 `default_parameters` 后 `set(effective_params) >= set(required) | set(default_parameters)`（`toy_literal_cdl/1` 保持 `== set(axes)` 严格检查）。
   - 精确十进制/科学计数法转有理数（禁止 `float`）：纯字符串十进制展开构造 `Fraction` 再乘 `numeric_suffixes[suffix]`；`domain/circuit.py:91-94` 扩展支持单位 `('count', 'metres', 'square_metres', 'dimensionless', 'token')`，对 `area_metric`/`perimeter_metric`/`stress_metric` 允许 `exact >= 0`，对核心 5 轴保持 `exact > 0`。
2. **`+` 续行与 `$` 行内注释（闭合 `domain/circuit.py:168-171` 与 `normalization/_validation.py:209-218`）**：
   - `importers/cdl.py` 在 `continuation == 'leading_plus'` 下将紧邻 `+` 物理行并入当前逻辑记录，对每条器件在 preservation 中记录 `lines: tuple[int, ...]`（有序物理行号，仅 `layauto_cdl_dialect/1` 产出，避免改变 `toy_literal_cdl/1` 的既有 digest），且每个参数 token 保留其真实物理 `(line, column, byte_offset)`。
   - `domain/circuit.py:168-171` 改为取 `allowed_lines = raw.get('lines', (line,))`，校验 `field_sources[*].line in allowed_lines` 与 `parameter.source.line in allowed_lines`（单行记录自动退化为 `== line`）。
   - `normalization/_validation.py:209-218` 复用共享逻辑行重建辅助函数（按 `lines` 拼接续行、剥离续行首 `+` 与已启用的 `$` 行内注释），对完整逻辑记录核验全部字段覆盖与行覆盖集合 `covered_lines`（确保续行既不漏审也不重复计数）。
3. **大小写策略与参数键规范化（闭合 `domain/circuit.py:98-99`、`export/cdl.py:27`、`channel_identity.py:155`、`device_rules.py:79`）**：
   - 当 `parameter_key_case == 'insensitive'` 时：`Parameter.token` 存储模型声明的规范键名（如 `nfin`），`field_evidence['lexeme']` 存储原始拼写（如 `NFIN=3` 或 `nfin=3`）；`domain/circuit.py:98` 与 `export/cdl.py:27` 校验 `raw_key.lower() == token.lower()` 且 `raw_val == lexeme`（`sensitive` 模式下保持精确相等）。下游 `channel_identity.py:155`、`device_rules.py:79`、`planning/no_change.py:88` 统一按键规范名查 `axes`，零冲突。
4. **`default_parameters` 溯源与导出回读闭环（闭合 `validation/cdl.py:58-60` 与 `export/cdl.py`）**：
   - 由 `model.default_parameters` 填充的 `Parameter`：携带 `origin='model_default'` 标记于 `field_evidence`（显式参数为 `origin='explicit'` 或旧版省略），其 `source` 绑定到该器件首行 `(device.line, 1)`（满足 `validation/cdl.py:60` 整数 `line/column` 约束），`field_evidence['lexeme']` 记录规范值。
   - `export/cdl.py` 仅按 `(source.line, source.column)`（单行时等价于原 `column` 排序，多行 `+` 续行时严格保持原始物理先后顺序！）输出显式参数（跳过 `origin == 'model_default'`），不伪造源文本未写出的 token；`validation/cdl.py` 用同一 `parse_cdl` 回读输出 CDL 时自动按同一冻结 `model.default_parameters` 重建默认值，实现 100% 语义等价回读闭环！
   - `export/cdl.py:30-38,71` 移除 `'toy'` 硬编码与单 `'n'` 后缀限制，复用共享 `domain/profile_dialects.py:parse_cdl_literal` 校验原词素与当前 `exact` 一致性。
5. **`.GLOBAL` 只读透传（闭合 `domain/circuit.py:248-260` 与 `normalization/_validation.py:521`）**：
   - 当 `'.GLOBAL'` 位于 `cdl_dialect.optional_readonly_directives` 时：`importers/cdl.py` 解析 `.GLOBAL <net...>` 写入 `globals` 与 `global_sources`；`domain/circuit.py:248-260` 允许 `layauto_cdl_dialect/1` 下非空有序唯一 `globals`（`toy_literal_cdl/1` 仍强制为空）；`normalization/_validation.py:521` 按 `cdl_dialect` 校验；`export/cdl.py` 在 `.SUBCKT` 前原样回写 `.GLOBAL` 行。
6. **标识符字符集与 `domain/identifiers.py`**：
   - `domain/identifiers.py:_name` 放开至 `standard_spice` 安全子集（`[A-Za-z_$!][A-Za-z0-9_$!<>[\]/.-]*`，禁用空白/控制字符/`=(){}*+'"`）；`toy_literal_cdl/1` 在 importer/normalization 边界继续强制 `legacy_alnum`（`[A-Za-z_][A-Za-z0-9_]*`）。

### 3.3 Calibre Raw Query 方言配置化（闭环 PR-03）

- **新方言 schema**：`layauto-calibre-query-dialect/1`（旧 `w004-calibre-like-dialect/2` 与 `calibre_like_synthetic/2` 原样保留，在 `domain/profile_dialects.py` 中归一解码为同一 `QueryDialectSpec` DTO）。
- **`query/dialect.json` 结构化字段**：
  ```json
  {
    "schema_version": "layauto-calibre-query-dialect/1",
    "id": "asap7_synth_query/1",
    "classification": "synthetic",
    "tool_version": null,
    "production_verified": false,
    "encoding": {
      "charset": "ascii",
      "line_endings": "lf",
      "allow_blank_lines": false,
      "allow_leading_trailing_whitespace": false
    },
    "xref": {
      "format_version": 1,
      "header_prefix": "# SVDB:",
      "layout_system": "GDSII",
      "source_system": "SPICE",
      "generator_line_prefix": "# SVDB: Generated by Calibre LVS",
      "end_of_header": "# SVDB: End of header.",
      "net_summary_prefix": "%",
      "identifier_charset": "standard_spice"
    },
    "net_names": {
      "command_token": "Net_Names",
      "opener_precision_mode": "match_geometry_precision",
      "section_header": "Nets:",
      "terminator": "END OF RESPONSE"
    },
    "response": {
      "device_command_token": "Device_Info",
      "net_command_token": "Net_Shapes",
      "request_device_intent": "DEVICE INFO",
      "request_net_intent": "NET SHAPES",
      "info_header": "Info:",
      "device_metadata_lines": 2,
      "net_metadata_lines": 1,
      "section_tuple": ["1", "1", "0"],
      "geometry_token": "p",
      "vertex_count": 4,
      "terminator": "END OF RESPONSE"
    },
    "geometry": {
      "raw_axis_order": ["x", "y"],
      "precision": 4000,
      "raw_unit": "micrometres / precision",
      "metres_per_unit": {"numerator": "1", "denominator": "1000000"},
      "raw_tick_nm": {"numerator": "1", "denominator": "4"},
      "rectangle_proof": "four_distinct_orthogonal_corners",
      "quality": "exact"
    }
  }
  ```
- **全链路消费端（含 PR-03 全部遗漏点）**：
  - `importers/_query_raw.py`：`Text.read`、`parse_xref`、`parse_net_names`、`parse_response` 全部接收 `QueryDialectSpec`——第 6 行按 `generator_line_prefix`（旧 `calibre_like_synthetic/2` 保留精确全串匹配）、`Net_Names <precision>`、metadata 行数、`section_tuple`、terminator 及坐标轴序 `('x','y')` vs `('y','x')` 全部数据驱动。
  - `importers/calibre.py:20,153-166,190,212,229`：移除 `DIALECT`、`'# SVDB:'`、`'DEVICE INFO'`/`'NET SHAPES'`、`('y','x')`、`1e-6` 写死；全部由 `QueryDialectSpec` 驱动，校验 `raw_tick_nm == metres_per_unit * 1e9 / precision` 与 `derived_registry[*].source == dialect.id`。
  - **`normalization/_validation.py:289,295,318,321,356-358,383,398-404,432,562`（PR-03 核心修复）**：从已捕获的 `query_sources[2]` 解码 `dialect.json` 为同一 `QueryDialectSpec`（与现有 `query_sources[1]` 解码 `requests` 同构），全面驱动 `_validate_query` 中的 `raw_axis_order` 坐标 token 映射（`('x','y')` 时 token 0 为 x、token 1 为 y；`('y','x')` 时反序）、`metres_per_unit * 1e9 / precision`、xref/net_names/response 起始行号与 metadata 行数、多边形步长（`3 + vertex_count`）以及命令 intent 校验。

---

## 4. Gap 3 方案：工艺层名、连接器对、模型名与规则操作数数据驱动

### 4.1 统一纯领域解析器：`layauto_v2/domain/tech_roles.py`

为严格遵守 R27（`domain/` 不得 import `tech`/`state`），在 `layauto_v2/domain/tech_roles.py` 定义纯冻结 DTO `TechRoleMap` 与 `resolve_tech_roles(drawn_payload: FrozenMap, physical_payload: FrozenMap | None = None, rules_payload: FrozenMap | None = None) -> TechRoleMap`：

| 派生字段 | 数据来源 | 规则与校验不变量 |
| --- | --- | --- |
| `frame_layer: str` | `drawn.layers` 中 `role == 'boundary'` | 必须恰好 1 层（否则 `FrameRoleMismatch` / `LayerMapConflict`） |
| `diffusion_layers: frozenset[str]` | `role == 'diffusion'` | ≥ 1 层 |
| `gate_layers: frozenset[str]` | `role == 'gate'` | ≥ 1 层 |
| `fin_layers: frozenset[str]` | `role == 'fin'` | 当 `fin_representation == 'explicit_static_fin_plus_active_window'` 时必须恰好 1 层 |
| `interconnect_layers: frozenset[str]` | `role == 'interconnect'` | ≥ 1 层（支持任意多层如 `LISD`/`LIG`/`M1_MET`） |
| `body_layers: frozenset[str]` | `role == 'body'` | well/substrate 层集合 |
| `conductor_layers: frozenset[str]` | `diffusion \| gate \| interconnect \| body` | 取代硬编码 `CONDUCTOR_LAYERS` |
| `cut_targets` & `cuts_by_target` | `role == 'cut'` 及其 `cut_target` | 支持**多个 cut 层**（如 `LISDCUT -> LISD` 且 `GCUT -> GATE`）；新增校验：`cut_target` 必须指向 `conductor_layers`，不得指向 `cut`/`marker`/`boundary`（否则 `LayerMapConflict`） |
| `local_connector_pairs` | `role in ('contact', 'via')` 及其 `electrical_connects` | 取代硬编码 `CONNECTOR_PAIRS`；新增校验：两端均必须在 `conductor_layers` 中（否则 `LayerMapConflict`） |
| `body_connector_pairs` | `role == 'body_contact'` 及其 `electrical_connects` | 新增校验：一端为 `role=='body'`，另一端为 `role=='interconnect'`；取代 `BTAP_N/BTAP_P` 与 `'M1'` |
| `connector_enclosure_rules` | `role in ('contact','via','body_contact')` 的 `enclosure_rule` | 绑定各 connector 所用的包围规则 ID |
| `marker_layers: frozenset[str]` | `role == 'marker'` | 非导体保留披露层 |
| `body_types_by_model` | `physical.body_context_profile.types` | `model_name -> (body_layer, tap_layer)`，取代 `TOY_N`/`TOY_P` |

### 4.2 逐模块去硬编码清单（覆盖全部任务卡模块 + PR-02 / PR-05 / PR-11 补全点）

| 模块 | 现有硬编码 | 改造方式 | Digest / 兼容影响 |
| --- | --- | --- | --- |
| `domain/local_connectivity.py` | `CONDUCTOR_LAYERS` (:22)、`CONNECTOR_PAIRS` (:23-24)、`consumed` 写死 `T05` (:126-128)、`ContactNode`/`EnclosureSide` 检查 `in CONDUCTOR_LAYERS` (:146,218)、`margin_ticks <= 0` (:223) | `LocalContactBinding.consumed` 从 `binding.drawn`/`binding.rules` 动态派生 `local_connector_pairs` 与 `local_rule`；`ContactNode`/`EnclosureSide` 校验非空有效层名，并在 `LocalConnectivityDraft.__post_init__` 对照 `roles.conductor_layers` 校验每个 node/audit；:223 改为 `margin_ticks < 0`（支持 `enclosure_nm >= 0`，闭环 PR-05） | W003 派生内容与原常量完全一致，**digest 字节 100% 不变** |
| `domain/regions.py` | `CONSUMED_PHYSICAL` 写死 `toy_fin_crossing/1`/`identity_OD`/散文 (:57-72)；仅认单一 `CUT` (:214) | 区分 `toy_fin_crossing/1`（保留旧散文校验）与 `static_fin_crossing/1`（校验结构化枚举字段）；支持 `0` 个或多个 `role=='cut'` 层（含 `LISDCUT` + `GCUT`） | W003 `CONSUMED_PHYSICAL` 与 digest 不变 |
| `domain/net_annotation.py` | `policy_for_operands` (:790-793) 写死 `LI`/`POLY`/`M1` 与 `trim_operator` | 由 `resolve_tech_roles(drawn_owner.payload)` 驱动：若 `layer in roles.cuts_by_target` 要求 `trim_operator == 'cut_effective_intersection'`；否则若 `layer in (roles.interconnect_layers \| roles.gate_layers)` 要求 `trim_operator == 'identity'`；其余层拒绝 | W003 行为完全等价 |
| `state/regions.py` | `CUT`/`POLY`/`LI`/`OD` (:115-126)；硬编码左 S 右 D (:136-146) | 两阶段精确求值：① 对所有 `target in roles.cuts_by_target` 执行 `slab_difference`（对被 cut 的 `gate` 层先产生有效 `gate` 区域！）；② 对 `diffusion` 层与有效 `gate` 区域（无 cut 时取 drawn `gate`）求沟道与 S/D 切分；③ S/D 方向由 `device_extraction_contract.sd_split_axis`（默认 `'x_left_s_right_d'`，支持 `'x_left_s_right_d' \| 'x_left_d_right_s' \| 'y_bottom_s_top_d'`）驱动 | W003 结果完全一致 |
| `state/local_connectivity.py` | `_ROLES` (:73-74)、`_T05` (:75-83)、`BTAP_N/BTAP_P` (:125,166)、拒收额外导体层 (:127)、写死层名 (:169-172)、**写死 1 nm 包围 margin (:190)** | ① 全部层校验改为 `roles = resolve_tech_roles(binding.drawn.payload)`，支持任意多导体与多连接器层；② `record.layer in roles.body_connector_pairs` 仍报 `UnsupportedLocalBodyContact`；③ 节点区域：在 `roles.diffusion_layers \| roles.cuts_by_target.keys()` 取 `effective.for_record(...)` 非 channel 区域，其余导体层取 drawn 矩形；④ **包围阈值从绑定的 `enclosure_rule` 的 `parameters['enclosure_nm']` 精确读取**（`margin = Fraction(enclosure_nm, canonical_tick_nm)`） | 修复原 W010 写死 1 nm 的缺陷；W003 结果字节一致 |
| **`state/annotation.py`（PR-05 补全）** | **:178-184 写死 `{'LI': ('CUT','cut'), 'OD': ('POLY','gate')}` 与 `cut_target != 'LI'`** | 改由 `resolve_tech_roles(drawn.payload)` 驱动：对 `layer in roles.cuts_by_target` 校验贡献者均来自 `roles.cuts_by_target[layer]`（`role=='cut'`）；对 `layer in roles.diffusion_layers` 校验贡献者来自 `roles.gate_layers`（及可选作用于该 gate 的 `cut` 贡献者） | W003 零退化 |
| `state/layer_checks.py` | `_FRAME_RULE` 写死 `T01.frame` 与 `"sole BOUNDARY"` (:22-28)；`_bound_frame` 写死 `name != 'BOUNDARY'` (:93-96)；:164 写死 `LIFECYCLE_OPERATOR` 散文；:185 未核 `margin_nm > 0` | ① `_frame_rule` 按 `exact_evaluator_ref`（`T01.frame/1` 或 `frame_containment/1`）定位规则；② `_bound_frame` 按 `role == 'boundary'` 唯一解析帧层名；③ :164 支持 `layauto-tech-owner/1` 结构化 `lifecycle/1` 算子（PR-02）；④ :185 对非帧层按声明的 `margin_nm` 精确核对四边余量（`margin_nm == 0` 时与原判断等价，PR-11） | W003 零退化 |
| `derive/fin_count.py` | 写死 `FIN` (:21)、`OD` (:40)、横向 fin 方向 (:51-52)、`tick_nm: int` (:18) | 增加 `fin_layer: str`, `active_layers: frozenset[str]`, `fin_axis: Literal['x', 'y'] = 'y'` 参数，支持 `int \| Fraction` 刻度 | W003 默认参数零退化 |
| **`derive/channel_identity.py`（PR-05 多 Cut 拓扑修复）** | 写死 `toy_*`/`POLY`/`FIN` (:33-47,120,128,175,186-187,291,303)；**且仅用 `node.region.owner_id in channel.contributors` 关联栅节点，若 `GCUT` 将 1 条 drawn `GATE` 切为 ≥2 块有效区域会误并无关 gate 段！** | ① 支持 `toy_fin_crossing/1` 与 `static_fin_crossing/1`；② `roles.fin_layers` / `roles.gate_layers` 数据驱动，`:175,291` 动态构造 `consumed`；③ **关键拓扑修复**：:186-187 改为 `node.layer in roles.gate_layers and node.region.owner_id in channel.contributors and any(piece.intersection(channel.rectangles[0]) is not None for piece in node.region.rectangles)`，彻底杜绝多段 `GCUT` 误连！ | W003 零退化，多 cut 拓扑严谨 |
| **`derive/body_relations.py`（PR-05 全量补全）** | 写死 `_PROFILE`/`TOY_N`/`TOY_P`/`_OPERATOR` (`M1`)/`BTAP_*`/`T04,T05,T08` (:41-78,103-140)；**:222,257-258,270,273,283-287,382,396,423,460,469-470 写死 `'BOUNDARY'`/`'BODY_*'`/`'BTAP_*'`/`'M1'`/`'OD'`/`'T04..T08'`；:473 硬编码 `'production_matched_body_evidence': False`；:145-149 强制整数 `bbox`** | ① 模型→`(body_layer, tap_layer)` 全量读自 `physical.body_context_profile.types`，tap→`(body_layer, rail_layer)` 全量读自 `roles.body_connector_pairs`，frame/active 层名读自 `roles.frame_layer` / `roles.diffusion_layers`；② 规则按 `exact_evaluator_ref` 动态定位，`active_enclosure_nm` / `enclosure_nm` 支持任意非负精确有理数；③ :473 改为取自经 `validate_evidence_honesty` 核验后的 `body` 绑定值（与 §2.2 一致）；④ `tech/schema.py` 新增 `exact_bbox` 供 `layauto-body-context/1` 支持整数或精确有理坐标（`w004-synthetic-tapcell-context/2` 保留整数 `bbox`），`_rectangle` 同步支持精确有理数 | W003 零退化 |
| `constraints/{rules,operands,engine,declarations,drawn,enclosure,device_rules,result}.py` | `operands.py:60,93-94`、`rules.py:83` 写死 `LI`/`CUT`/`M1`；`engine.py:29,80-91` 写死 `T01..T10`；`declarations.py:25` 写死 `active_enclosure_nm=10`；**`device_rules.py:116,146-148` 用 raw drawn gate 校验沟道且 :216 调用 `integer(...)`（PR-05）** | ① `engine.py` 改为按规范 `exact_evaluator_ref` 分派（**动态读取模块属性 `evaluate_m1` 而非静态捕获，保持 `test_w027_boundaries.py:140` monkeypatch 兼容，PR-11**）；② `operands.py` 泛化为 `effective_layer(context, target_layer)`（从 `roles.cuts_by_target[target_layer]` 读 cut 层）与 `raw_layer(context, target_layer)`，支持任意多条 spacing 规则；③ `device_rules.py:116` 对被 cut 的 gate 层从 `geometry['regions']` 取有效 gate 区域校验沟道，:216 改为 `exact_nm`；④ `drawn.py:76` 改为 `Fraction(origin)` + `exact_nm` | W003 10 条规则与 `check_m1_spacing`/`check_spacing` 零退化 |
| **`constraints/audit.py`、`constraints/lifecycle.py`、`pipeline.py`、`export/json.py`、`validation/layout.py`（PR-02 补全）** | `audit.py:11,67,74,123-129` 写死 `REQUIRED_M1_RULES` 与 `LI_SPACING`/`M1_SPACING`；`pipeline.py:488-490`、`export/json.py:99-100`、`validation/layout.py:104-106` 写死 `LIFECYCLE = 'T09.lifecycle'`；`lifecycle.py:90` 写死 `LIFECYCLE_OPERATOR` 散文 | ① `audit.py` 改为按 bound `report.catalog.rules` 核验全覆盖（`w004-tech-owner/2` 仍保留 10 条 `REQUIRED_M1_RULES` 强校验），并按 `declaration['exact_evaluator_ref']` 识别 `effective_spacing/1`（`region_id`）与 `raw_spacing/1`（`record_id`）；② `pipeline.py`、`export/json.py`、`validation/layout.py` 改为按 `exact_evaluator_ref in ('w003-toy-predicate/T09.lifecycle/1', 'layauto-predicate/no_change_lifecycle/1')` 定位唯一 lifecycle 行；③ `lifecycle.py:90` 支持 `layauto-tech-owner/1` 结构化 `lifecycle/1` 算子 | W003/W027–W031 零退化 |
| `validation/gds.py:99` | `if row['canonical_layer'] == 'M1':` | 保留 `m1` 兼容字段（存在 `'M1'` 时填充），同时增加按层计数摘要 `by_layer_counts` | W029 零退化 |

### 4.3 新增层中性 `exact_evaluator_ref` 与旧版映射表

| 规范 Evaluator Ref（`layauto-rule/1`） | 对应旧版 Evaluator Ref（`w003/w004`） | 结构化参数与操作数 |
| --- | --- | --- |
| `layauto-predicate/frame_containment/1` | `w003-toy-predicate/T01.frame/1` | `parameters: {margin_nm: nonnegative_exact}` |
| `layauto-predicate/fin_grid/1` | `w003-toy-predicate/T02.fin_grid/1` | `profile_ref: 'physical.json#/fin_count_profile'`, `parameters: {}` |
| `layauto-predicate/device_recognition/1` | `w003-toy-predicate/T03.recognition/1` | `profile_ref: 'physical.json#/fin_count_profile'`, `parameters: {}` |
| `layauto-predicate/body_context/1` | `w004-toy-predicate/T04.body/2` | `parameters: {active_enclosure_nm: nonnegative_exact}` |
| `layauto-predicate/connector_enclosure/1` | `w004-toy-predicate/T05.contact_enclosure/2` | `parameters: {enclosure_nm: nonnegative_exact}` |
| `layauto-predicate/effective_spacing/1` | `w003-toy-predicate/T06.li_spacing/1` | `target_layer: text`（须在 `roles.cuts_by_target` 中）, `parameters: {min_distance_nm: nonnegative_exact}` |
| `layauto-predicate/raw_spacing/1` | `w003-toy-predicate/T07.m1_spacing/1` | `target_layer: text`（须在 `roles.conductor_layers` 中）, `parameters: {min_distance_nm: nonnegative_exact}` |
| `layauto-predicate/terminal_graph/1` | `w004-toy-predicate/T08.terminal_graph/2` | `parameters: {terminal_order: array(enum('D','G','S','B'), length=4)}` |
| `layauto-predicate/no_change_lifecycle/1` | `w003-toy-predicate/T09.lifecycle/1` | `parameters: {ordered_eco_commit_count: natural}`（no_change 须为 `0`） |
| `layauto-predicate/annotation_coverage/1` | `w003-toy-predicate/T10.coverage/1` | `parameters: {unknown_nonconductor_policy: 'preserve_disclose', disconnected_label_policy: 'keep_separate_disclose'}` |

> **跨字段校验**：`tech/schema.py:validate_tech_payload` 校验每条 `effective_spacing/1` 的 `target_layer` 必有 `role=='cut'` 指向它、每条 `raw_spacing/1` 的 `target_layer` 必为已声明导体层、`layauto-rule/1` 中除 spacing 规则外各核心 evaluator 须唯一存在且至少含 1 条 spacing 规则；`scope`/`predicate` 为人类可读文档字段，不再逐字匹配层名；`physical.json#/operators` 在 `layauto-tech-owner/1` 校验结构化算子注册集合（旧 `w004-tech-owner/2` 保留原散文校验以守卫 W009–W026 负例测试）。

---

## 5. Gap 4 方案：Stage 6 无 `fixture_oracle` 自一致性验证模式

依据 [架构 §10.5](../../architecture.md#105-validation-model)（:1748），四处强耦合同步改造：

1. **`tech/schema.py`（`validation_policy`）**：
   - 保留 `w003-validation-policy/1` 原样严格校验（强制含 `fixture_oracle` 和 `all_mandatory_toy_rules`）。
   - 新增 `layauto-validation-policy/1`：
     - `classification`: `enum('synthetic_self_consistency', 'synthetic_fixture_regression', 'tool_captured_self_consistency')`
     - `fixture_oracle_required`: `boolean`（必须与 `'fixture_oracle' in required` 一致，否则 `InvalidSchema`）
     - `required`: 必含核心 5 项（`geometry_readback`, `cdl_semantics`, `json_components`, `audit_readiness`, `all_mandatory_rules`）+ 双报告（`human_report`, `machine_report`）；仅当 `fixture_oracle_required == True` 时含 `fixture_oracle`；**任何策略不得移除或降级核心 5 项或双报告**
     - `deferred`: 保持 `EXTERNAL_CHECKS` 5 项；`normal_terminal_disposition`: `'requires_review'`；`required_violation_disposition` / `required_execution_error_disposition`: `'reject'`；`deferred_coverage`: `'none'`；`deferred_is_pass`: `False`；`production_acceptance`: `False`
     - `check_obligations[*].status`: `enum('required_local', 'expected_pass_not_product_run', 'deferred')`
2. **`domain/validation_result.py`（含 PR-11 line 134 修复）**：
   - 定义 `CORE_LOCAL_CHECKS = ('geometry_readback', 'cdl_semantics', 'json_components', 'audit_readiness')`、`RULE_CHECK_IDS = ('all_mandatory_toy_rules', 'all_mandatory_rules')`、`ALL_LOCAL_CHECKS = CORE_LOCAL_CHECKS + RULE_CHECK_IDS + ('fixture_oracle',)`。
   - `ValidationResult.__post_init__`：校验 `ids` 包含全部 `CORE_LOCAL_CHECKS`、恰好 1 个 `RULE_CHECK_IDS`、全部 `EXTERNAL_CHECKS`，其余只允许 `'fixture_oracle'`；**第 134 行同步改为 `if row.check_id in ALL_LOCAL_CHECKS:`**（避免 `'all_mandatory_rules'` 误落入外部检查分支！）；保持 wire schema `'layauto-validation/1'` 向后兼容。
3. **`domain/validation_profile.py`**：
   - `read_profile` 同时支持 `w003-validation-policy/1` 与 `layauto-validation-policy/1`，`ValidationProfile` 新增 `fixture_oracle_required: bool` 与 `mandatory_rules_check_id: str`。
4. **`validation/self_consistency.py` & `validation/policy.py`**：
   - 仅当 `profile.fixture_oracle_required` 时执行 `fixture_oracle(ctx, sources)`，否则完全不触碰 `expected/` 与 `oracle.json`。
   - 规则审计检查写入 `checks[profile.mandatory_rules_check_id]`，底层复用 `all_mandatory_rules(ctx, repository)`（保留 `all_mandatory_toy_rules` 别名），核验 bound `tech/rules.json` 全部 `required: true` 规则均通过。
   - `domain/terminal.py:75` 按 `profile.required + profile.deferred` 动态比对，自动闭合；`reporting/` 按 `validation.checks` 渲染 `5 pass + 5 deferred`。

---

## 6. 第二套 ASAP7 风格合成样本设计规格（A3）

### 6.1 样本定位、目录与治理标识

- **目录**：`tests/fixtures/asap7_synth_m1/`（独立于 `tests/fixtures/w003_m1/`）
- **生成与独立核验脚本**：`tests/support/asap7_synth_generate.py`（确定性生成 GDS、CDL、query raw/normalized、tech、body context、policies）与 `tests/support/asap7_synth_verify.py`（不依赖 `layauto_v2` 的独立精确几何/拓扑核验脚本，防止实现自证）
- **治理红线声明**：`classification: "synthetic"`、`production_technology: null`、`tool_captured: false`、`real_tool_executed: false`、`production_acceptance: false`、`no_product_acceptance_claim: true`。注明参数风格受公开 ASAP7 7nm 文献启发，全部图形、网表、层号、query 与规则均为手工合成，**不是商业 PDK，不替代 W002 G1–G4**。
- **刻意不包含**：`expected/` 与 `oracle.json`（直接验证无 golden 的 Stage 6 自一致性闭环）。

### 6.2 与 W003 的五维全量差异对照

| 维度 | W003/W004（`tests/fixtures/w003_m1`） | 第二套样本（`tests/fixtures/asap7_synth_m1`） | 验证的去硬编码能力 |
| --- | --- | --- | --- |
| ① DBU / 刻度 | `1 nm` 整数 DBU (`1e-9 m`)，`user=1 µm` | **`0.25 nm` (`1/4 nm`) 精细亚纳米 DBU** (`1/4e9 m`)，`user=1 µm`，`gds_units_first_nominal=1/4000`，含非整数 nm 几何（`fin_width=6.5 nm`, `offset=10.25 nm`, `V0_G_A Y=[115.5, 128.5] nm`, `enclosure=1.5 nm`） | REAL8 亚纳米精确绑定、全链路 `Fraction` DBU、无 float |
| ② 层名 / 层号 / 互连栈 | `BOUNDARY/FIN/OD/POLY/LI/CUT/M1/CONTACT/VIA0/GCONTACT/BODY_N/BODY_P/BTAP_N/BTAP_P/MARKER`（1-hop 栅连接、单 cut） | **零同名层**：`PRBOUNDARY(100/0)`、`FIN_STRIPE(2/0)`、`ACT(11/0)`、`GATE(7/0)`、`GCUT(10/0→GATE)`、`SDT(88/0: ACT↔LISD)`、`LISD(17/0)`、`LISDCUT(18/0→LISD)`、`LIG(16/0)`、`V_GATE(15/0: GATE↔LIG)`、`V0_SD(19/0: LISD↔M1_MET)`、`V0_G(20/0: LIG↔M1_MET)`、`M1_MET(21/0)`、`PWELL(1/0)`、`NWELL(3/0)`、`PTAP(31/0)`、`NTAP(32/0)`、`LABEL_AUX(251/0)`（**双 cut 层 + 三互连层 + 2-hop 栅连接**） | 彻底消灭层名/连接器/单 cut/单金属硬编码 |
| ③ 模型 / CDL 语法 | `TOY_N`/`TOY_P`，prefix `M`，`VT=toy`，仅 `n` 整数后缀，无续行，无 `$` 注释 | **`nmos_rvt_synth`/`pmos_rvt_synth`**，prefix **`X`**（`XM_N0`/`XM_P0`），**无 `VT=toy`**，含小数与多后缀（`l=0.02u`, `w=6.5n`）、可选参数（`sa=27n`）、**`+` 续行**与 `$` 行内注释、大小写混合单元格 `INVx1_ASAP7_SYNTH` | 通用 CDL 方言、多后缀精确转有理数、续行溯源、非 M 前缀 |
| ④ Query 方言与精度 | `calibre_like_synthetic/2`，`precision=20000`，轴序 `['y','x']`，写死第 6 行 | **`asap7_synth_query/1`**，`precision=4000`（`raw_tick_nm=1/4 nm`），轴序 **`['x','y']`**，不同第 6 行生成者注释前缀（`# SVDB: Generated by Calibre LVS (asap7-style synthetic fixture)`） | Query dialect 配置化、非 20000 精度、`x y` 轴序 |
| ⑤ 规则 / 网格 / Stage 6 | `T01..T10`，1 nm 包围，10 nm body 包围，2/5 nm 间距，强依赖 `fixture_oracle` + `expected/` | **`R01..R11`**（`layauto-rule/1`），`1.5 nm` 连接器包围，`15 nm` body 包围，**3 条独立 spacing 规则**（`LISD` 有效间距 18 nm、`LIG` 18 nm、`M1_MET` 18 nm），**无 `expected/` / `oracle.json`**，走 `layauto-validation-policy/1` 自一致性闭环 | 层中性规则引擎、非 1 nm 包围、多金属间距、无 golden 验证 |

### 6.3 `INVx1_ASAP7_SYNTH` 完整精确几何规格（闭环 PR-01 & PR-11；已通过 Python `Fraction` 全量验算）

所有坐标均以物理 `nm` 列出，均精确为 `0.25 nm` DBU 整数倍（`ticks = 4 × nm`）；共 **36 个本地 `BOUNDARY` 图形** + **6 个外部只读 `body/context.json` 图形**。

#### A. 本地版图图形表（36 块，全部位于 `PRBOUNDARY = [0, 216] × [0, 270]` nm 内）

| 类别 / 层（stream） | 图形 ID | 精确坐标 `[x0, x1] × [y0, y1]` (nm) | DBU 坐标 (`0.25 nm`) | 物理/规则核验结论 |
| --- | --- | --- | --- | --- |
| `PRBOUNDARY` (100/0) | `FRAME` | `[0, 216] × [0, 270]` | `[0, 864] × [0, 1080]` | `4 CPP × 10 fin pitches`；包含全部 35 块非帧图形（`R01.frame` `margin=0`） |
| `FIN_STRIPE` (2/0) | `FIN_0`..`FIN_9`（10 块） | `[16, 200] × [10.25 + 27i, 16.75 + 27i]` (`i=0..9`) | `[64, 800] × [41 + 108i, 67 + 108i]` | `width=6.5 nm (13/2)`, `pitch=27 nm`, `offset=10.25 nm (41/4)`（`R02.fin_grid` 全通） |
| `ACT` (11/0) | `ACT_N` | `[40, 176] × [35, 100]` | `[160, 704] × [140, 400]` | 完整包围 Fin #1,#2,#3（**NFIN=3**），距 #0/#4 ≥ 18.25 nm |
| `ACT` (11/0) | `ACT_P` | `[40, 176] × [143, 235]` | `[160, 704] × [572, 940]` | 完整包围 Fin #5,#6,#7,#8（**NFIN=4**），距 #4/#9 ≥ 18.25 nm |
| `GATE` (7/0) | `GATE_0` | `[98, 118] × [10, 260]` | `[392, 472] × [40, 1040]` | 宽 `20 nm (0.02u)`；经 `GCUT` 裁切得有效 `GATE = [98, 118] × [22, 248]` nm |
| `GCUT` (10/0) | `GCUT_BOT` | `[90, 126] × [10, 22]` | `[360, 504] × [40, 88]` | 裁切 `GATE` 底端 |
| `GCUT` (10/0) | `GCUT_TOP` | `[90, 126] × [248, 260]` | `[360, 504] × [992, 1040]` | 裁切 `GATE` 顶端 |
| `LISD` (17/0) | `LISD_S_RAW` | `[54, 78] × [32, 238]` | `[216, 312] × [128, 952]` | 经 `LISDCUT_MID` 裁切为 `LISD_SN [54,78]×[32,106]` (`VSS`) 与 `LISD_SP [54,78]×[136,238]` (`VDD`)，Y 间距 **`30 nm ≥ 18 nm`** |
| `LISDCUT` (18/0) | `LISDCUT_MID` | `[50, 82] × [106, 136]` | `[200, 328] × [424, 544]` | 切分 `LISD_S_RAW` |
| `LISD` (17/0) | `LISD_D` | `[142, 166] × [32, 238]` | `[568, 664] × [128, 952]` | 共享漏极 `out_y`；与 `LISD_SN`/`LISD_SP` X 间距 **`64 nm ≥ 18 nm`**（`R06.lisd_spacing` 全通） |
| `LIG` (16/0) | `LIG_A` | `[86, 118] × [114, 130]` | `[344, 472] × [456, 520]` | 输入 `in_a` 栅局部互连（1 块操作数，`R07.lig_spacing` 0 对 pass；负例另加第 2 块测违例） |
| `M1_MET` (21/0) | `M1_VSS` | `[0, 216] × [16, 48]` | `[0, 864] × [64, 192]` | `VSS` 电源轨，触左边界 `x=0` |
| `M1_MET` (21/0) | `M1_VDD` | `[0, 216] × [222, 254]` | `[0, 864] × [888, 1016]` | `VDD` 电源轨，触左边界 `x=0` |
| `M1_MET` (21/0) | `M1_A` | `[84, 118] × [110, 134]` | `[336, 472] × [440, 536]` | `in_a` 引脚金属；与 `M1_Y` X 间距 **`140 - 118 = 22 nm ≥ 18 nm`**（修复 PR-01！） |
| `M1_MET` (21/0) | `M1_Y` | `[140, 172] × [80, 190]` | `[560, 688] × [320, 760]` | `out_y` 引脚金属；全部 6 对 `M1_MET` 间距 `∈ [22, 174] nm ≥ 18 nm`（`R08.m1_spacing` 全通） |
| `SDT` (88/0) | `SDT_NS` | `[58, 74] × [56, 86]` | `[232, 296] × [224, 344]` | `ACT_N.S` 包围 `(18,21,24,14)`、`LISD_SN` 包围 `(4,24,4,20)`，均 `≥ 1.5 nm` |
| `SDT` (88/0) | `SDT_PS` | `[58, 74] × [160, 210]` | `[232, 296] × [640, 840]` | `ACT_P.S` 包围 `(18,17,24,25)`、`LISD_SP` 包围 `(4,24,4,28)`，均 `≥ 1.5 nm` |
| `SDT` (88/0) | `SDT_ND` | `[146, 162] × [56, 86]` | `[584, 648] × [224, 344]` | `ACT_N.D` 包围 `(28,21,14,14)`、`LISD_D` 包围 `(4,24,4,152)`，均 `≥ 1.5 nm` |
| `SDT` (88/0) | `SDT_PD` | `[146, 162] × [160, 210]` | `[584, 648] × [640, 840]` | `ACT_P.D` 包围 `(28,17,14,25)`、`LISD_D` 包围 `(4,24,4,28)`，均 `≥ 1.5 nm` |
| `V_GATE` (15/0) | `V_GATE_A` | `[102, 114] × [118, 126]` | `[408, 456] × [472, 504]` | `eff(GATE)` 包围 `(4,96,4,122)`、`LIG_A` 包围 `(16,4,4,4)`，均 `≥ 1.5 nm` |
| `V0_SD` (19/0) | `V0_SD_VSS` | `[60, 72] × [34, 46]` | `[240, 288] × [136, 184]` | `LISD_SN` 包围 `(6,2,6,60)`、`M1_VSS` 包围 `(60,18,144,2)`，均 `≥ 1.5 nm` |
| `V0_SD` (19/0) | `V0_SD_VDD` | `[60, 72] × [224, 236]` | `[240, 288] × [896, 944]` | `LISD_SP` 包围 `(6,88,6,2)`、`M1_VDD` 包围 `(60,2,144,18)`，均 `≥ 1.5 nm` |
| `V0_SD` (19/0) | `V0_SD_Y` | `[148, 160] × [124, 146]` | `[592, 640] × [496, 584]` | `LISD_D` 包围 `(6,92,6,92)`、`M1_Y` 包围 `(8,44,12,44)`，均 `≥ 1.5 nm` |
| `V0_G` (20/0) | `V0_G_A` | `[90, 100] × [115.5, 128.5]` | `[360, 400] × [462, 514]` | `LIG_A` 包围 **`(4, 1.5, 18, 1.5)`**（精确等号边界 + 亚纳米坐标！）、`M1_A` 包围 `(6, 5.5, 18, 5.5)`，均 `≥ 1.5 nm` |
| `PWELL` (1/0) | `PWELL_0` | `[0, 200] × [16, 118]` | `[0, 800] × [64, 472]` | 包围 `ACT_N` 四边 `(40, 19, 24, 18)` → min **`18 nm ≥ 15 nm`**，触左边界 `x=0` |
| `NWELL` (3/0) | `NWELL_0` | `[0, 200] × [126, 254]` | `[0, 800] × [504, 1016]` | 包围 `ACT_P` 四边 `(40, 17, 24, 19)` → min **`17 nm ≥ 15 nm`**（修正 PR-11），距 `PWELL_0` 8 nm 无重叠，触左边界 `x=0` |
| `LABEL_AUX` (251/0) | `AUX_0` | `[184, 196] × [116, 128]` | `[736, 784] × [464, 512]` | 非导体 marker，由 `R11.coverage` 保留并披露无标注 |

#### B. 外部只读 `body/context.json` 图形表（6 块，`x ≤ 0`，永不导出、不并入本地连通图）

| 层 | 图形 ID | 精确坐标 `[x0, x1] × [y0, y1]` (nm) | 边界延续与包围核验 |
| --- | --- | --- | --- |
| `PWELL` | `PWELL_EXT` | `[-108, 0] × [16, 118]` | 与本地 `PWELL_0` 共享 `x=0, y∈[16,118]`（102 nm 边界边）；与 `NWELL_EXT` 间距 8 nm 无重叠 |
| `NWELL` | `NWELL_EXT` | `[-108, 0] × [126, 254]` | 与本地 `NWELL_0` 共享 `x=0, y∈[126,254]`（128 nm 边界边） |
| `M1_MET` | `M1_VSS_EXT` | `[-108, 0] × [16, 48]` | 与本地 `M1_VSS` 共享 `x=0, y∈[16,48]`（32 nm 边界边） |
| `M1_MET` | `M1_VDD_EXT` | `[-108, 0] × [222, 254]` | 与本地 `M1_VDD` 共享 `x=0, y∈[222,254]`（32 nm 边界边） |
| `PTAP` | `PTAP_EXT` | `[-64, -44] × [22, 42]` | `PWELL_EXT` 包围 `(44, 6, 44, 76)`、`M1_VSS_EXT` 包围 `(44, 6, 44, 6)`，均 `≥ 1.5 nm` |
| `NTAP` | `NTAP_EXT` | `[-64, -44] × [228, 248]` | `NWELL_EXT` 包围 `(44, 102, 44, 6)`、`M1_VDD_EXT` 包围 `(44, 6, 44, 6)`，均 `≥ 1.5 nm` |

### 6.4 CDL 样本样式（`source.cdl` / `target.cdl`）

```spice
* ASAP7-style synthetic inverter (NOT a commercial PDK; classification=synthetic)
.SUBCKT INVx1_ASAP7_SYNTH in_a out_y VSS VDD
XM_N0 out_y in_a VSS VSS nmos_rvt_synth
+ nfin=3 l=0.02u w=6.5n nf=1 m=1 sa=27n $ NMOS 3-fin synthetic
XM_P0 out_y in_a VDD VDD pmos_rvt_synth
+ nfin=4 l=0.02u w=6.5n nf=1 m=1 sa=27n $ PMOS 4-fin synthetic
.ENDS INVx1_ASAP7_SYNTH
```

### 6.5 双入口正反例验证矩阵（A3）

1. **正例（同一公开 API，无特殊分支）**：
   - `read_inputs(asap7_site)` 成功，解析 0.25 nm DBU、`X` 前缀 + 续行 + 多后缀 + 可选参数 CDL、`precision=4000` + `x y` 轴序 query。
   - `analyze_cell`（**无外部 body**：`external_body='not_selected'`，验证 U06 单 cell 场景：本地 D/G/S 全通、B 标未知）成功。
   - `analyze_cell`（**有外部 body**：`external_body='synthetic_context'`）成功。
   - 完整 Stage 1 → 2 → 3/4/5 → 6（`prepare_inputs` → `publish_stage2` → `run_stage5` → `export_core_artifacts` → `validate_core_artifacts` → `report_success` → `finalize_pipeline`）闭环成功：`no_change`、全部 11 条规则 pass、Stage 6 无 `fixture_oracle` 执行 `5 local pass + 5 external deferred`、双报告生成、终态 `requires_review`。
   - 额外合成合同测试验证 `tool_captured` 离线预捕获（统一走 `mode='dummy_fixture'`，而 `classification='tool_captured'`，`assurance='lvs_matched'`，`header.tool.executed=True`）可通过 `read_inputs` 与 `analyze_cell`（`external_body='not_selected'`，因 `trusted_lvs_freeze` 仍为未实现能力，闭环 PR-11）并诚实透传 provenance，且 `production_acceptance` 保持 `False`、`normal_terminal_disposition` 保持 `requires_review`。
2. **反例（基于 ASAP7 风格样本派生，验证放开后仍严格 typed-fail）**：
   - **规则违例（`R06.lisd_spacing` / `R07.lig_spacing` / `R05.enclosure`）**：缩小 `LISD` 间距至 `17.5 nm < 18 nm`、添加第 2 块 `LIG` 距 `LIG_A` `17.5 nm < 18 nm`、或将 `V0_G_A` Y 扩至 `[115.25, 128.75]`（包围 `1.25 nm < 1.5 nm`）→ Stage 5 规则违例并拒收。
   - **多段 `GCUT` 隔离验证（验证 PR-05 拓扑修复）**：将 `GATE` 延伸并用中间 `GCUT` 切出一段独立不接触沟道的 dummy gate，确认该孤立段不被误并入 `ChannelTopology.gate_nodes/gate_components`。
   - **参数不符（`R03.recognition`）**：CDL 改 `nfin=4`（与 3 fin 几何冲突）或 `w=7n`（与 `6.5 nm` 冲突）→ 精准定位参数不符。
   - **单位不符（`UnitScaleMismatch` / `UnitDeclarationConflict`）**：GDS `UNITS` 篡改 1 ULP 或改写为 1 nm 与 `0.25 nm` 合同冲突 → Stage 1 typed-fail。
   - **非法 CDL 表达式/未知后缀/孤立续行**：`l={20n}` → `UnsupportedCdlExpression`；`l=20q` → `InvalidCdlValue`；首行 `+ nfin=3` → `InvalidCdlStructure`。
   - **坏 Query 格式**：改 `precision=20000` 或破坏 `END OF RESPONSE` → `UnitBindingMismatch` / `MissingTerminator`。
   - **伪造治理声明**：在 `synthetic` 样本上声明 `tool.executed=True`、`lvs_match_status='matched'`、`production_acceptance=True`，或在 `layauto-validation-policy/1` 中删去 `geometry_readback` / `all_mandatory_rules` → 严格拒绝。
   - **角色冲突与跨代混用**：`cut_target` 指向 `marker` 层、`electrical_connects` 指向非导体层、或 `tech_bundle` 内混用 `w004-tech-owner/2` 与 `layauto-tech-owner/1` → `LayerMapConflict` / `OwnerConflict`。

---

## 7. 已拍板决策（D1–D4，2026-12-29 用户确认）

| 编号 | 决策项 | 最终结论 |
| --- | --- | --- |
| **D1** | 新增对外通用 profile `schema_version` 与规则检查 ID 命名 | **已采纳推荐项 A**：统一 `layauto-*/1` 与 `all_mandatory_rules`，保留既有 `w003-*`/`w004-*` 样本与测试零退化 |
| **D2** | `layauto_gds_flat_boundary/1` 对 GDS `TEXT` 与非矩形 `BOUNDARY` 的默认策略 | **已采纳推荐项 A**：默认 `reject`，允许 profile 显式开启 `text_policy: passthrough_readonly` 及非导体辅助层 `nonrectangle_policy: passthrough_readonly_nonconductor`（导体/器件非矩形在 M1 仍强制 `reject`） |
| **D3** | 任务边界与拆分 | **已确认：不拆 W038a/W038b，保持 `W` 为最小任务单位；合成样本后置**。W038 专注 Gaps 1–4 核心去硬编码、全放开路径定向单测/合同测、W003/W004 零退化回归与独立代码 review；§6 独立 ASAP7 风格合成样本包（`tests/fixtures/asap7_synth_m1/` + 生成/校验脚本 + 双入口 E2E）后置为后续独立 `W` 任务 |
| **D4** | 离线捕获模式命名 | **已移除**：不引入 `offline_calibre`；所有预捕获文件（合成或真实）统一走 `mode='dummy_fixture'` 与同一格式/解析链路（live `'calibre'` 留待 G5，`test_w006_publication.py:135` 零改动通过），来源通过 `classification`/`assurance`/`header.tool`/`lvs_*_status` 诚实记录 |

---

## 8. W038 实施顺序与验证规划（专注去硬编码）

1. **阶段 1（核心纯 DTO、Schema 与有理刻度）**：
   - 新增 `domain/tech_roles.py`、`domain/profile_dialects.py`；
   - 更新 `tech/schema.py`、`domain/{geometry,identifiers,circuit,local_connectivity,regions,net_annotation,analysis_annotation,validation_profile,validation_result}.py`；
   - 立即跑 `test_w005_config.py`、`test_w006_boundaries.py`、`test_w006_publication.py`、`test_w010_contracts.py`、`test_w023_boundaries.py`、`test_w024_boundaries.py`、`test_w027_boundaries.py` 与 `mypy`。
2. **阶段 2（Gap 1 & Gap 2 读入 / 规范化 / 导出 / 报告）**：
   - 更新 `importers/{config,gds,cdl,_query_raw,calibre,reader,analysis_reader}.py`、`normalization/{_validation,semantic,geometry_input,projection_model}.py`、`state/layout_store.py`、`state/snapshot.py`、`export/{gds,cdl,json,core}.py`、`reporting/{facts,markdown}.py`；
   - 跑 W005–W008、W012、W016、W018–W020、W028、W030、W031 回归。
3. **阶段 3（Gap 3 & Gap 4 有效几何 / 连通 / 推导 / 规则 / Stage 6）**：
   - 更新 `state/{regions,local_connectivity,annotation,layer_checks,coordinate,discrete_occupancy}.py`、`derive/{fin_count,channel_identity,body_relations,terminal_relations}.py`、`annotation/channel_identity.py`、`constraints/{rules,operands,engine,declarations,audit,drawn,enclosure,device_rules,lifecycle,coverage,result}.py`、`pipeline.py`、`validation/{self_consistency,policy,gds,cdl,layout}.py`；
   - 吸收 `PR-13` 护栏（`normalization/_validation.py:211` 排除 `model_default`、`layauto_gds_flat_boundary/1` 对齐 `comparator`）。
4. **阶段 4（去硬编码专项单测/合同测试、全量回归与独立代码 Review）**：
   - 新增 `tests/contracts/test_w038_dehardcoding.py` 与 `tests/unit/test_w038_dialects.py`，在临时测试目录验证全部放开路径与正反例：0.25 nm `Fraction` DBU、非 W003 层名/模型名、双 cut（`GCUT+LISDCUT` + 孤立 gate 段不误连）、多金属 spacing、CDL `+` 续行 / `X` 前缀 / 多后缀小数 / 可选与默认参数 / `.GLOBAL` / 大小写不敏感参数、Query `x y` 轴序与非 20000 精度、`TEXT` 与非导体非矩形 `passthrough_records` 端到端回读、统一读文件模式下的 `tool_captured` 诚实 provenance 透传、以及无 `fixture_oracle` 的 Stage 6 完整自一致性闭环；
   - 跑全套既有测试（W003/W004 零退化）+ `mypy --strict`，完成独立代码 review（`docs/tasks/W038/code-review.md`）。

### 8.1 潜在风险与缓解

- **R1 — W003 既有 digest / wire 字节漂移**：`canonical_tick_nm` 整数时保持 `int`、`frame_origin_nm` 保持 `int`、`LocalContactBinding.consumed` 派生键值与原常量一致、`flat_boundary_rectangles/1` 不产出 `passthrough_records` 键、`toy_literal_cdl/1` 不产出 `lines` 键、`ToolRunResult` / `PublicationRepository` 零改动、`ValidationResult` wire schema 保持 `'layauto-validation/1'`；通过既有 W006–W031 全量合同与 wire 兼容测试守卫。
- **R2 — 多 Cut（`GCUT -> GATE`）引发的拓扑与顺序风险**：`state/regions.py` 严格两阶段求值（先对所有 `cuts_by_target` 求有效区域，再用有效 `gate` 求沟道）；`derive/channel_identity.py` 以 `owner_id` + 空间正面积交集双条件绑定 `gate_nodes`；`constraints/device_rules.py` 对被 cut 的 gate 层采用有效区域校验。
- **R3 — `normalization/_validation.py` 与 `domain/circuit.py` 对续行 CDL 的覆盖审计**：通过 `lines` 物理行元组、共享逻辑行重建与 `covered_lines` 集合校验，确保续行与 `$` 注释既不漏审也不误报。
- **R4 — 并行分支冲突（W035/W036、W037）**：不触碰 `docs/current-work.md`、`pyproject.toml` Python 版本声明（归 W037）与 W035/W036 专属文件；独立 ASAP7 风格合成样本包后置为后续独立 `W` 任务。
