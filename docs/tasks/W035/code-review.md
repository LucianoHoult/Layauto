# W035 独立代码复核（Round 4：R3-01–R3-03 整改与全量交付）

**结论｜需整改后复核（Changes Requested），暂不建议合入 `main`。**

- **R3-01（`T05` 共用篡改图层来源）与 R3-02（`_STAGE2_BINDING_CACHE` 致跨调用校验不一致）均已验证闭合**，并经独立扩展反例复验通过。
- **R3-03（架构 §2.4：Stage 3 不得重建 Stage 2 状态）的“消除重建”部分已落实**（运行时 monkeypatch 与 AST 静态检查均确认 Stage 3 不再调用或导入 Stage 2 布局/分区/占用/有效几何/连通图构建器），**但 R3-03 替换实现引入了两项可复现的阻塞缺陷**：
  1. **R4-01（高 · 阻塞 — R2-01 实质回退）**：[`verify_snapshot_body_diagnostics`](../../../layauto_v2/derive/body_relations.py) 直接采信快照内未锚定的 `connectivity['binding_id']`、`body['binding']['local_ref']` 与 `annotation['binding_id']`，且以未校验的 `local_ref` 作为根输入推导 `expected_channel_binding_ref` 和 `expected_terminal_binding_ref`。在 Python 3.13.18 上实测三组全零绑定伪造并同步重算下游引用后，三案均通过 `open_constraint_context` 并正式关闭为 **`no_change`**。
  2. **R4-02（中 · 阻塞 — 图连通分量与标注片段完整性缺口）**：[`verify_snapshot_body_diagnostics`](../../../layauto_v2/derive/body_relations.py) 仅核对 `connectivity['components']` 是 `nodes` 的一个划分且摘要自洽，未核对 `components` 是否等于 `(nodes, edges)` 诱导的真实连通分量（且未核对 `annotation['fragments']` 的键摘要及几何覆盖）。在正常快照上将毫无连接边的 `BODY_N` 与 `BODY_P` 合并为同一分量并重算摘要后，运行通过 `open_constraint_context` 并正式关闭为 **`no_change`**。
- **W035 业务主链路与 Python 3.13.18 组合检查全部通过**：W035 全部单测/AST 边界（32/32）、W032 原 `rejection.py`（2/2 `contract_matches=true`，rc=0）、W026 更新断言、R1 混合早拒与 `check_boundaries.py mixed`、Stage 5 `body_enclosure` V2-01/CR3/R2-02/R3-01 + `C15` 叠加错轨、W024 跨运行复用与重命名 owner、`check_probe.py` 及 wheel 构建在 Python 3.13.18 上均通过；与 `main@c6dea1d`（W037）可零冲突合并。

独立 Reviewer · 2026-12-31 · `LucianoHoult/Layauto` · 分支 `codex/w035-body-rejection-phase`

---

## 1. 受审范围与版本身份

- **目标分支与受审提交**：`codex/w035-body-rejection-phase` @ [`ddc3ddf222284d1240199d910ff1354847d69fbe`](https://github.com/LucianoHoult/Layauto/commit/ddc3ddf222284d1240199d910ff1354847d69fbe)（工作区初始 `staged`/`unstaged`/`untracked` 均为空）。
- **对比基线**：
  - 主线基线（W034 合并点）：`814a1fd9965c03261b3738e0b6f31da5847c8ec1`
  - 方案放行/执行起点：`f7299efb2e5d15acfda75f4bb398078371deec88`
  - 上一轮提交（二轮整改）：`db69380f44eaeb286682e196b5324104efc043de`
  - 当前 `main`（含 W037 Python 3.13 主版本）：`c6dea1d51aa6fa6523a3f2a4c218ec1d5a9a379f`
- **受审树哈希**：
  - 根树：`c343a28226b9398773bfe63c64436010f91343fa`
  - `layauto_v2/`：`0c086f9253f5c1ae44e4921efa257165f5fe90eb`
  - `tests/`：`07de56cffd738848a355bfc07355f63f5b8f432b`
  - `pyproject.toml`：`b0051b76abd86c85f61f0c46094b6bbd0143d8e9`（SHA-256 `f41dc08656e31363fae5e4188a629bf8a892300c3d74e562d20f32173721f061`，未修改）
- **改动核对**：
  - `ddc3ddf` 相对 `db69380` 修改 13 个文件（+930 / −361），产品代码集中于 `layauto_v2/derive/body_relations.py`、`layauto_v2/constraints/audit.py`、`layauto_v2/constraints/enclosure.py`、`layauto_v2/pipeline.py`。
  - `f7299ef..ddc3ddf` 全量实施改动 25 个文件：11 个产品文件（均在 `layauto_v2/` 下）、2 个既有 W026 契约测试、6 个新增 W035 测试文件、6 个 `docs/tasks/W035/` 交付/证据文件。
  - `sha256sum -c docs/tasks/W035/SHA256SUMS`：**24/24 OK**。
  - `sha256sum -c docs/tasks/W034/R2.sha256`：除 W035 声明修改的 11 个产品文件与 2 个 W026 测试文件外，其余 376 项既有源码、测试、配置与 W003 夹具逐字节一致；未改动架构合同、两轮方案复核文档、修复前基线读回、`pyproject.toml` 或 `legacy_mvp/`。
  - `git merge-tree --write-tree main HEAD`：返回干净树 `b5a8bd59187ff455566c9fc1a7b7565c016f1782`（rc=0，与 `main@c6dea1d` 零冲突）。
- **审阅依据**：[架构](../../architecture.md) §2.3–2.7、§3.6、§8、§9.2、§10.1，[W003 失败合同](../W003/contracts.md)，[逐案判据](../../../tests/fixtures/w003_m1/failures/cases.json)，[W035 任务卡](../W035-body-rejection-phase.md)，[第二版方案](plan.md)，[一轮复核](plan-review.md)，[二轮复核](plan-review-v2.md)，[交付说明](handoff.md)，以及 [协作规则](../../collaboration/rules.md#verification-reuse) 与 [本地环境策略](../../environment/local-setup.md)（Python 3.13 主版本）。

---

## 2. R3-01–R3-03 专项整改复核

| 编号 | 原问题 | 复核状态 | 代码审计与独立实测依据 |
| --- | --- | --- | --- |
| **R3-01**（高） | `T05` 生成与核验共用 `snapshot.state['layers']` 中被篡改的 `BTAP_N -> BTAP_P` 图层来源，导致正常样本仍返回 `no_change` | **已闭合** | 三层防线均直接锚定认证 `drawn` owner：（1）[`body_relations.py`](../../../layauto_v2/derive/body_relations.py) 1598–1605、1767–1775 行在冻结前与读回时逐层比对 `state['layers']` 与 `_expected_layer_policies(drawn)`；（2）[`enclosure.py`](../../../layauto_v2/constraints/enclosure.py) 27–54 行 `_pairs` 直接从 `context.inputs['tech']['drawn']` + `tech_bundle` + `snapshot.binding['sources']` 独立推导全量图层声明与 `/layers/{idx}` 来源，不符抛 `RuleGap('InvalidSnapshotOperand')` 令 `T05` 返回 `indeterminate_then_reject`；（3）[`audit.py`](../../../layauto_v2/constraints/audit.py) 245–309、486–499 行与 [`pipeline.py`](../../../layauto_v2/pipeline.py) 607–624 行将认证 `drawn_owner` 传入 `freeze_rule_audit`，对全部 `local_enclosure`/`external_enclosure` 观测（含正常 `pass` 样本）核验 `obs.sources[2]` 与 `snapshot_state['layers'][layer]['policy']`。Python 3.13.18 除通过既有 `BTAP_N -> BTAP_P` 单测与契约测试外，独立扩展反例将本地连接层 `VIA0` 来源替换为 `CONTACT`：`open_constraint_context` 抛 `SnapshotDiagnosticError`，`run_stage5` 正式关闭为 `sealed_no_publication`（`InternalStageFailure`），绕过读回直接调用 `check_rules` 时 `T05` 亦以 `indeterminate` / `InvalidSnapshotOperand` 拒绝。 |
| **R3-02**（高） | 进程级 `_STAGE2_BINDING_CACHE` 导致同一份错误 `formats.json` 绑定首次报 `BindingConflict`、读取正常快照后再次打开却通过 | **已闭合** | [`pipeline.py`](../../../layauto_v2/pipeline.py) 已彻底删除 `_STAGE2_BINDING_CACHE` 与 `_STAGE2_BINDING_CACHE_LIMIT`；检索 `pipeline.py`、`body_relations.py`、`audit.py`、`enclosure.py` 确认零残留缓存。`open_constraint_context`（513–518 行）与 `_authenticated_capture_facts_for_snapshot`（420–425 行）每次无状态调用 `_constraint_owner`（`drawn`/`derived`/`rules`/`physical`/`formats`）与 `_body_evidence_owner`。Python 3.13.18 除通过既有 `formats.json` 契约测试外，独立扩展反例对全部 6 类 owner（`drawn`、`derived`、`rules`、`physical`、`formats`、`body_context`）分别在读取正常快照前后测试，6/6 均两次一致返回 `BindingConflict`。 |
| **R3-03**（中） | Stage 3 打开已有快照时重建布局、分区、占用与连通状态，违反架构 §2.4 | **重建已消除，但引入阻塞回退 R4-01 与缺口 R4-02** | [`pipeline.py`](../../../layauto_v2/pipeline.py) 367–468 行已改为 `_authenticated_capture_facts_for_snapshot`（仅认证 Stage 1 捕获材料与轻量语义归一化），[`body_relations.py`](../../../layauto_v2/derive/body_relations.py) 已删除全部 Stage 2 草稿构建器导入；Python 3.13.18 运行时 monkeypatch 与 AST 静态检查均确认 `open_constraint_context` 与 `prepare_stage5` 零调用 Stage 2 构建器。**但** 替换后的 `verify_snapshot_body_diagnostics` 直接采信未锚定的三处 Stage 2 绑定摘要且未校验图连通分量一致性，导致下节 R4-01 与 R4-02 可在正常样本上伪造通过并关闭为 `no_change`。 |

---

## 3. 本轮独立复核 Findings 与非阻塞观察

### 3.1 阻塞项（Blocking Findings）

#### R4-01 · 高 · R3-03 改造导致 R2-01 全零/伪造绑定校验回退，三类自洽全零绑定均可通过并关闭为 `no_change`

- **位置**：
  - [`layauto_v2/derive/body_relations.py`](../../../layauto_v2/derive/body_relations.py) 1838–1840 行（`conn_binding_id`）
  - [`layauto_v2/derive/body_relations.py`](../../../layauto_v2/derive/body_relations.py) 1922–1937、2049–2081 行（`local_ref_val`）
  - [`layauto_v2/derive/body_relations.py`](../../../layauto_v2/derive/body_relations.py) 1968–1975 行（`ann_binding_id`）
- **根因**：
  `verify_snapshot_body_diagnostics` 移除 Stage 2 重建后，对三处核心 Stage 2 绑定摘要只做了格式/局部自洽检查，未将其锚定到认证输入或不可变发布原像：
  1. `connectivity['binding_id']` 仅校验 `sha(conn_binding_id)`（64 位十六进制），未核对 [`LocalContactBinding`](../../../layauto_v2/domain/local_connectivity.py) 摘要；
  2. `body['binding']['local_ref']` 仅校验 `LocalRef('draft', sha256)` 形态，**未与 `connectivity` 做任何摘要核对**，随后反而把这份未验证的 `local_ref_val` 直接喂给 `expected_channel_binding_ref(...)`、`expected_terminal_binding_ref(...)` 与 `_evaluate_body_core(...)`；
  3. `annotation['binding_id']` 仅校验 `sha(ann_binding_id)` 及 `body['binding']['annotation_binding_ref'] == ann_binding_ref_val`，未核对 [`AnnotationBinding`](../../../layauto_v2/domain/net_annotation.py) 摘要。
  既有 R2-01 测试（[`test_w035_stage4_reuse_and_tamper.py`](../../../tests/contracts/test_w035_stage4_reuse_and_tamper.py) 589–620 行）的 `(3)` 未同步更新 `nodes`/`channels`/`terminals`，`(4)` 未同步更新 `annotation['targets']` 键 `t_sha`，仅命中局部自洽检查，未能检出锚定缺失。
- **独立复现（Python 3.13.18，正常 W026 样本，`ddc3ddf`）**：
  在已发布的正常快照上，仅改写 `snapshot.state` 并通过现有 `_replace_snapshot_in_repo` 模式重算 `snapshot`/`event`/`head`/`sealed_context`/`attempt` 引用：
  - **Probe 1A（`1A_zero_local_ref_recomputed`）**：不改 `connectivity`，仅将 `body['binding']['local_ref']['sha256']` 置为 `'0' * 64`，并据此重算 `channel_binding_ref`（含 `channels` 表）与 `terminals[*]['target']['binding_ref']` → `open_constraint_context` **通过**，`run_stage5` 正式关闭为 **`no_change`**（`failure_code=None`）。
  - **Probe 1B（`1B_zero_ann_binding_recomputed`）**：将 `annotation['binding_id']` 与 `body['binding']['annotation_binding_ref']['sha256']` 置为 `'0' * 64`，重算 `AnnotationTargetId` 键并同步更新 `targets`/`fragments[*].target_ref`/`components[*].target_refs`/`terminals[*].annotation_target_refs`（甚至无需重算 `fragments` 字典键）→ `open_constraint_context` **通过**，`run_stage5` 正式关闭为 **`no_change`**（`failure_code=None`）。
  - **Probe 1C（`1C_zero_conn_binding_recomputed`）**：将 `connectivity['binding_id']` 置为 `'0' * 64`，按同一公式重算 `nodes`/`edges`/`enclosure`/`components` 摘要及下游 `channels`/`annotation`/`body`/`terminals` 节点/分量引用 → `open_constraint_context` **通过**，`run_stage5` 正式关闭为 **`no_change`**（`failure_code=None`）。
- **影响**：直接回退二轮复核高风险项 **R2-01**（伪造/全零绑定仍可获得 `no_change` 且进入可导出状态）。
- **整改方向与架构 §2.4 收敛建议（请 PM 拍板边界）**：
  `LocalContactBinding.ref`、`LocalConnectivityDraft.ref` 与 `AnnotationBinding.ref` 均哈希了 Stage 2 中间草稿引用（`layout.ref`/`partition.ref`/`base.ref`/`effective.ref`），而这些原像未随发布记录留存，导致 Stage 3 在不重建 Stage 2（§2.4）的前提下无法仅凭 Stage 1 字节反推上述 SHA-256。建议 PM 在以下两条严格遵守 §2.4（零 Stage 2 重建）的路径中择一明确：
  - **路径 A（推荐：保留强防篡改且遵守 §2.4）**：在 Stage 2 冻结发布时，将经 `verify_candidate_body_diagnostics` 核实的 Stage 2 根引用锚点（`geometry_ref`/`partition_ref`/`effective_ref`/`local_binding_id`/`local_ref`/`annotation_binding_id` 等）写入不可变发布记录（如 `InitializationEvent` 的独立字段，不向正常 `snapshot.state` 增键）；Stage 3 读取该锚点，结合已发布 `snapshot.state` 与认证 Stage 1 `capture_facts` 纯密码学重算并闭合 `LocalContactBinding.ref`、`LocalConnectivityDraft.ref`、`AnnotationBinding.ref`、`ChannelRef`、`TerminalRef`，并补齐 Probe 1A/1B/1C 回归。
  - **路径 B（若 PM 明确不扩展发布记录结构）**：在任务记录中显式界定 R2-01 威胁边界（确认 Stage 2 冻结前由 `verify_candidate_body_diagnostics` 做全链路绑定验证，冻结后由仓库内容寻址 `snapshot_ref`/`event_ref` 承保整体快照不可变，不再要求 Stage 3 在零重建条件下抵御“同时伪造仓库内 `snapshot` + `event` + `head` + `sealed_context` 全链”），但即便采纳路径 B，仍须闭合下述 **R4-02**。

#### R4-02 · 中 · 读回未核对 `connectivity['components']` 与 `connectivity['edges']` 的连通分量一致性及 `annotation['fragments']` 摘要

- **位置**：
  - [`layauto_v2/derive/body_relations.py`](../../../layauto_v2/derive/body_relations.py) 1872–1918 行（`edges` 与 `components`）
  - [`layauto_v2/derive/body_relations.py`](../../../layauto_v2/derive/body_relations.py) 2002–2017 行（`annotation['fragments']`）
- **根因**：
  1. 1872–1918 行仅检查每条 `edge` 的自身摘要和端点存在性、每个 `component` 是 `nodes` 的不交覆盖且成员摘要自洽，**完全未核对 `components` 是否等于由 `(nodes, edges)` 诱导的连通分量**（也未校验 `edges` 两端为不同节点且按规范排序）。
  2. 2002–2017 行对 `annotation['fragments']` 仅校验 `sha(text(f_key))` 格式与 `f_nets == exp_f_nets`，未校验 `f_key == AnnotationFragment.ref.sha256`（导致 Probe 1B 改写 `target_ref` 而不重算 `f_key` 仍通过），也未核对 `f_row['rectangles']` 与对应 target 区域及 `evidence_by_sha[e_s].rectangle` 的几何一致性。
- **独立复现（Python 3.13.18，正常 W026 样本，`ddc3ddf`）**：
  - **Probe 5（`5_merge_disconnected_BODY_N_and_BODY_P_components_no_edge`）**：在正常快照上，不向 `connectivity['edges']` 添加任何边，将物理隔离的 `MN0.B`（`BODY_N`）分量与 `MP0.B`（`BODY_P`）分量合并为单一 `ContactComponent`，同步更新 `annotation['targets']`/`annotation['components']`/`body['paths']`/`terminals` 的分量引用并重算快照/头/上下文 → `open_constraint_context` **通过**，`run_stage5` 正式关闭为 **`no_change`**（`failure_code=None`）。
- **整改建议（零 Stage 2 重建，完全符合 §2.4）**：
  1. 在 `verify_snapshot_body_diagnostics` 内直接对已发布的 `connectivity['nodes']` 与 `connectivity['edges']` 做纯只读 BFS/并查集，断言 `connectivity['components']` 与边集诱导的连通分量严格一致（同时检查边端点为 2 个不同且有序的节点）。
  2. 校验 `annotation['fragments']` 的 `f_key` 等于按 [`AnnotationFragment`](../../../layauto_v2/domain/net_annotation.py) 重建的规范摘要，并核对每条 fragment 的 `rectangles` 落在对应 target 区域内且与每条 `evidence_refs` 对应的 `NetEvidence.rectangle` 正面积相交。
  3. 为上述两类篡改补充正式负例测试（合并无边分量、改写 `fragments` 键/证据均不得关闭为 `no_change`）。

### 3.2 非阻塞观察（Non-blocking Observations）

| 编号 | 级别 | 位置 | 说明与建议 |
| --- | --- | --- | --- |
| **O1** | 观察 | [`docs/tasks/W035/handoff.md`](handoff.md) 143、171、198 行 | 交付说明基于 Python 3.12.16 执行，并将阶段双解释器矩阵仍写作 `Python 3.10 + Python 3.12`；当前 `main@c6dea1d`（W037）已将项目主解释器切换为 **Python 3.13（主）+ Python 3.10（兼容底线）**。整改更新 `handoff.md` 时一并同步说明，PM 集成验收按 3.13 + 3.10 执行。 |
| **O2** | 观察 | [`body-readback-after.json`](body-readback-after.json)、[`boundary-after.json`](boundary-after.json)、[`scope-after.json`](scope-after.json)、[`w032-rejection-after.json`](w032-rejection-after.json) | 4 份 JSON 读回文件内 `"commit"` / `"source_revision"` 记录为 `db69380f44eaeb286682e196b5324104efc043de`（提交 `ddc3ddf` 前在脏工作区运行产物）；因 [`SHA256SUMS`](SHA256SUMS) 已将 24 个文件摘要全部闭合，且本轮已在 `ddc3ddf` 上以 Python 3.13.18 复跑 `W032 rejection.py` 与 `check_boundaries.py mixed`（输出 `commit=ddc3ddf...`），属可追溯的预提交生成现象；下次补修重生成证据时建议先提交或另注明工作区快照身份。 |
| **O3** | 观察 | `layauto_v2/importers/reader.py:402`、`layauto_v2/pipeline.py:48` | 在 Python 3.13.18 + `mypy 2.5.0` 下全仓 `mypy` 仅报此 2 处 `[no-any-return]`，均属 W035 未修改的基线 `814a1fd` 遗留代码，且已在 `main@c6dea1d`（W037）修复；W035 全部 11 个修改文件在 `mypy 2.5.0` 下为 **0 错误**。合入 `main` 后自动消除。 |
| **O4** | 观察 | `tests/contracts/test_w035_local_and_orphan_boundaries.py:161`、`test_w035_stage4_reuse_and_tamper.py:843`、`tests/unit/test_w035_external_body_diagnostics.py:1063` | `git diff --check 814a1fd..ddc3ddf` 提示此 3 处新增测试文件末尾多 1 个空行，整改时可顺手清理。 |

---

## 4. 全量交付核对（R1–R6、V2-01、CR1–CR4、R2-01–R2-02）

- **R1 / R2（两步本地核验与封存边界）**：[`body_relations.py`](../../../layauto_v2/derive/body_relations.py) 450–936 行先完成全量本地核验（文档、单位、唯一 `FRAME`、异型重叠、active 唯一包围与 `>= 10 nm`、物理节点/分量、本地 `M1` rail 类型与精确有理数 query 比对），再评估外部对象并生成因果 `external_issues`；[`stage2.py`](../../../layauto_v2/normalization/stage2.py) 通过 `Stage2AssemblyError.blocking_issue` 显式传递首个阻塞项，不再盲取 `issues[0]`。Python 3.13.18 实测 R1 混合早拒、`check_boundaries.py mixed` 与 `C15` 叠加错轨均通过。
- **R3 / CR2（Stage 4/5 因果归因与未引用 tap）**：[`planning/no_change.py`](../../../layauto_v2/planning/no_change.py) 106–177 行仅在 `B` 端 `support_status != 'established'` 时前置 `_STAGE4_CHAIN_CHECKS` 因果子集，无 M1 观测叠加 `body_enclosure` 保持 `MissingExtractionFact` 为首因；未引用 `orphan` tap 走 Stage 5 保留 `T05` `UnconfirmedConnectorMatch` 与 `/shapes/6` 首因；W032 原 `rejection.py` 在 Python 3.13.18 上两案均 `contract_matches=true` 且退出 `0`。
- **R4 / CR1 / R2-01**：[`domain/publication.py`](../../../layauto_v2/domain/publication.py) 680–881 行结构校验与最小序号拓扑排序严谨；[`constraints/device_rules.py`](../../../layauto_v2/constraints/device_rules.py) 316–420 行 `T08` 纵深防御有效；**但** R3-03 改造后的读回路径存在上述 **R4-01**（回退 R2-01 全零绑定）与 **R4-02**（未核对图连通分量与 `fragments` 键/几何），须整改后复验。
- **R5 / CR3 / R2-02 / V2-01**：[`constraints/audit.py`](../../../layauto_v2/constraints/audit.py) 对 `T05` 两侧观测的余量/门槛/几何差/5 元来源（含认证 `drawn` owner）及 `T04` 的 6 对象路径/边长/完整有序来源核对严格；V2-01 在真实失败快照上的完整对象路径及负例对照通过。
- **R6 / CR4 / W036 边界**：关闭后终结前公开导出 `export_core_artifacts` 拒绝 `RunNotExportable` 且不写盘、错轨三阶段冲突与切换故障恢复已补齐测试；未新增绕过公开检查的导出调用方，内部写盘资格继续归 [W036](../W036-export-eligibility.md)。

---

## 5. 本轮 Python 3.13.18 独立实跑、反例与证据复用说明

### 5.1 运行环境

- 主机：`Linux x86_64`（Ubuntu 24.04，4 vCPU）
- 独立虚拟环境：`/tmp/layauto-py313`（`uv venv --python 3.13` + editable 安装 `.[gds,drc,test,dev]`）
- 关键版本：`Python 3.13.18`、`pytest 9.2.0`、`mypy 2.5.0`、`PyYAML 6.0.5`、`build 1.6.1`、`klayout 0.30.14`、`gdstk 1.0.3`

### 5.2 本次实跑清单（全部绑定 `ddc3ddf222284d1240199d910ff1354847d69fbe`）

| 检查类别 | 命令 / 方法 | 实测结果 | 退出码 |
| --- | --- | --- | --- |
| 身份、链接与合并检查 | `sha256sum -c docs/tasks/W035/SHA256SUMS`、`W034/R2.sha256`、`git merge-tree --write-tree main HEAD`、W035 文档相对链接扫描、`git diff --check 814a1fd..ddc3ddf` | `SHA256SUMS` **24/24 OK**；`R2.sha256` 仅 13 处预期改动不同；与 `main@c6dea1d` 干净合并树 `b5a8bd59...`；184/184 相对链接有效；3 处测试文件 EOF 多 1 空行（O4） | `0`（diff-check `2`） |
| Python 3.13.18 全量收集与构建 | `python -B -m pytest -p no:cacheprovider --collect-only -q tests` + `uv build --out-dir /tmp/layauto-w035-rev-build --python /tmp/layauto-py313/bin/python` | 收集 **2,324 项**（2.88s）；成功构建 sdist/wheel，wheel 共 167 项（0 项 `legacy_mvp/`/`tests/`/`docs/`） | `0` |
| Python 3.13.18 严格 `mypy` | `/tmp/layauto-py313/bin/python -B -m mypy`（`mypy 2.5.0`） | 检查 142 源文件：W035 修改的 11 文件 **0 错误**；仅 2 处基线遗留 `[no-any-return]`（`reader.py:402`、`pipeline.py:48`，已在 `main@c6dea1d` 修复，见 O3） | `1`（仅基线 2 处） |
| 独立对抗探针（`probe_r4.py`） | Python 3.13.18 实跑 5 组独立反例：1A 全零 `local_ref`+重算、1B 全零 `annotation.binding_id`+重算、1C 全零 `connectivity.binding_id`+重算、3 本地 `VIA0 -> CONTACT` 图层来源篡改、4 无 `same_layer` 边对照 | **1A、1B、1C 全部通过 `open_constraint_context` 并关闭为 `no_change`（检出 R4-01）**；Probe 3 被 `SnapshotDiagnosticError` 拦截并关闭为 `InternalStageFailure`（验证 R3-01） | `0`（暴露阻塞缺陷） |
| 独立对抗探针（`probe_r4_more.py`） | Python 3.13.18 实跑：5 合并无边 `BODY_N`+`BODY_P` 分量；6 全部 6 类 owner 错误绑定在读正常快照前后一致性；7 直接 `check_rules` 测本地 `VIA0` 来源替换 | **Probe 5 通过 `open_constraint_context` 并关闭为 `no_change`（检出 R4-02）**；Probe 6 全部 6/6 owner 两次均报 `BindingConflict`（验证 R3-02）；Probe 7 直接 `T05` 返回 `indeterminate`/`InvalidSnapshotOperand`（验证 R3-01） | `0`（暴露阻塞缺陷） |
| W035 / W027 单测与架构边界 | `pytest -p no:cacheprovider -q tests/unit/test_w035_external_body_diagnostics.py tests/unit/test_w027_rule_audit.py tests/contracts/test_w024_boundaries.py tests/contracts/test_w023_boundaries.py` + `test_w007_contracts.py` / `test_w014_contracts.py` AST 边界 | **32 passed**（40.40s）+ **2 passed**（27.53s） | `0` |
| W035 探针与 W032 原脚本 | `check_probe.py`、`check_boundaries.py mixed`、`git show 00c6ff7f:docs/tasks/W032/rejection.py \| python -B -` | `check_probe.py` 全部通过；`mixed` 报 `RequiredProjectionUnavailable` @ `/coordinate_projection/layers/BTAP_N`（`matches=true`）；`W032 rejection.py` 两案均 `contract_matches=true`（`ddc3ddf`，Python 3.13.18） | `0` |
| Python 3.13.18 组合契约回归 | （1）`test_w035_stage4_reuse_and_tamper.py::test_cr1_and_r2_01_snapshot_object_and_binding_tamper_never_closes_no_change`；（2）`test_w026_devices.py` 错轨 + `test_w026_package.py` 包围 + `test_w035_mixed_early_rejection.py` 45.05 nm 混错型；（3）`test_w035_stage5_objects_and_guards.py` 包围/CR3/R2-02 + `C15` 叠加错轨；（4）`test_w024_context.py` 复用只读一次 + 重命名 owner；（5）`test_w035_local_and_orphan_boundaries.py` CR2 混包围 + orphan tap | （1）**1 passed**（155.97s）；（2）**3 passed**（170.91s）；（3）**2 passed**（134.87s）；（4）**2 passed**（189.71s）；（5）**2 passed**（115.80s）；共 **10 passed** | `0` |

### 5.3 按 [`verification-reuse`](../../collaboration/rules.md#verification-reuse) 的证据分工

- **本次实跑**：上表 5.2 全部项目（在 Python 3.13.18 上实跑 10 项独立对抗探针、44 项核心单测/契约组合测试、W032 原 `rejection.py`、`check_probe.py`、`check_boundaries.py mixed`、全量收集、严格 `mypy`、wheel 构建、文件哈希与 `main` 合并检查）。
- **按身份采信**：在 [`SHA256SUMS`](SHA256SUMS) 24/24 匹配且其余 376 文件与 `W034/R2.sha256` 一致的前提下，按源码身份参考执行方在 Python 3.12.16 上实跑的其余未重跑长链路分片（`check_body.py` 八案、`check_boundaries.py control/wrong-rail`、`probe_scope.py`、`check_objects.py`、`W032 reproduce.py`、W035 其余契约用例及 `test_w021_initial_state.py` / `test_w024_context.py` 其余用例），不因换 reviewer 重复全套矩阵；上述采信不覆盖本轮独立探针暴露的 **R4-01** 与 **R4-02**。
- **未覆盖范围**：未执行 Python 3.13 + Python 3.10 双解释器 2,324 项全量回归（按规范留待整改并通过独立复核后，由 PM 在与 `main` 合并的集成版本上执行）；未覆盖 W036 内部写盘加固；未覆盖真实 PDK / 商用 EDA。
- **补跑触发条件**：执行方针对 **R4-01**、**R4-02** 修改产品与测试代码后，须对修改文件及受影响的 `test_w035_stage4_reuse_and_tamper.py`、`test_w035_stage5_objects_and_guards.py`、`test_w035_external_body_diagnostics.py`、`test_w024_context.py`、W032 `rejection.py`、`check_body.py`、`check_boundaries.py`、`mypy` 及本轮 4 组失败反例（Probe 1A/1B/1C/5）在 Python 3.13 上重验；合入 `main` 时由 PM 在最终合并提交上执行 Python 3.13 + Python 3.10 双解释器全量验收。

---

## 6. 交回 PM 下一步

1. 请 PM 审阅 **R4-01**（与架构 §2.4 之间的收敛路径 A / 路径 B）和 **R4-02**，确认 **R4-01** 采用路径 A（推荐，保留强防篡改且遵守 §2.4 零重建）或路径 B（显式收敛读回威胁边界）。
2. 派发执行会话在同一分支 `codex/w035-body-rejection-phase` 上按 PM 决定整改 **R4-01** 与 **R4-02**，补齐 Probe 1A/1B/1C/5 正式回归测试，顺手同步非阻塞观察 **O1–O4**，更新 `SHA256SUMS` 与 `handoff.md` 后交回独立复核。
3. 本轮未修改被审实现代码、`W035-body-rejection-phase.md` 或 `docs/current-work.md`，仅交付本复核报告并推回原分支。
