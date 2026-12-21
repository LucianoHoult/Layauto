# W035 实施方案第二版（待独立复核）

PM 接收 [36ffc62 的 R1–R6](plan-review.md)。[第一版](https://github.com/LucianoHoult/Layauto/blob/d337eb3cd71c5d1b4e696ee9bc737058dcb27c96/docs/tasks/W035/plan.md)停止使用。以下是拟实施行为，尚未修改产品。基线为 [814a1fd](https://github.com/LucianoHoult/Layauto/commit/814a1fd9965c03261b3738e0b6f31da5847c8ec1)。依据 [W003](../W003/contracts.md)、[逐案要求](../../../tests/fixtures/w003_m1/failures/cases.json)、[架构](../../architecture.md) §2.3–2.7、§3.6、§8、§9.2、§10.1 和[任务卡](../W035-body-rejection-phase.md)。范围限 synthetic M1。使用现有 v2 捕获、物理图和原子发布，归档代码没有这套快照及失败审计合同。

## 1. 先证明本地事实，再处理外部关系（R1、R2）

**分两步计算。** 在 [body 关系求值](../../../layauto_v2/derive/body_relations.py)内抽出只依赖同次捕获的本地核验。先遍历全部器件和关联，再让外部类型、接续、tap 判定按前置条件运行。任何外部失败都不得跳过另一个器件、同一器件的本地核验或未被引用的对象。保留 W014 对外接口和已有诊断的相对次序，不把有问题的组件改报成功。W016 未选择 body 上下文时沿用只读未知路径。

1. 核对来源、单位、算子、唯一 frame、对象引用、关联覆盖和绑定。按模型独立定位 active、同型本地 body、声明的本地 rail，核实 GDS 身份、层、物理节点和分量。rail 必须是 M1，读取器允许的 LI 不能冒充。记录每项适用性、实际结果、对象和来源。需要的核验无法执行就保留阻塞原因，禁止把跳过当作通过。
2. 对每条有效 M1 rail 以精确有理数比对受支持的 query 长方形。正面积相交但没有精确匹配时，以 `BodyTargetRailMismatch` 定位到关联的 `local_rail` 并早拒。不能舍入或用 LI 的同分量共识抵消。完全无观测时沿用未知，不能虚构错绑或网络。若其余本地条件成立，继续现有的目标比较，由缺失支持拒绝。精确锚点存在时保留全部分量冲突证据。
3. 检查全部外部 tap、异型对和关联。仅已绑定且本地有效的外部对象类型错误、外部接续失败、外部 tap 或接续的非唯一匹配、外部 tap 包围不足、外部 rail 声明与独立实测不一致可后移。对象缺失、局部类型错误、未列入的异型重叠（含外部）及未知类别沿用原早拒。按生产点和对象分类，同码不同来源分开。禁止根据样本名、错误码前缀或字段字符串单独放行。

| 边界 | 封存与后续行为 |
| --- | --- |
| W014 本地 active 找不到唯一同型包围体，或达不到现有 10 nm 门槛 | 分别沿用 `BodyUniqueMatchFailure`、`BodyActiveEnclosureFailure`，保留 `local_body` 位置，封存前拒绝 |
| W010 已唯一确定 CONTACT、VIA0、GCONTACT 两侧连接区域，但余量不足 | 保留连接边与真实余量。C15 进入 Stage 5，GDS 2096 与 1648 的 VIA0 对 LI 余量 −3 nm，小于 1 nm，只有 T05 违规 |
| C16 有可靠 FIN 测量但与声明不符 | 允许建立 v0，保留 Stage 4 的 `ExtractionCountMismatch`。C13 同理保留 `UnsupportedTargetAxis` |
| 本地证据未成立，或通道、标注、占用预算、投影、生命周期、逐层检查失败 | 沿 W005/W034 既有入口和实际阶段拒绝。保留已完成的 checkpoint 和审计，新 lineage 不生成 context、head 或 ECO |

**明确传递阻塞原因。** 在 [组装](../../../layauto_v2/normalization/stage2.py)中保留原组件结果，内部区分不可封存项与外部问题。按现有组件次序和稳定的器件、关联、检查次序选择首个阻塞项。通过 Stage2AssemblyError 显式传递该原始问题，[publish_stage2](../../../layauto_v2/pipeline.py)使用它构造失败，不能继续盲取全体问题的首项。保留其他组件的旧路径、内部异常和仓库冲突语义。仅有外部问题时仍要求端子草稿存在，完成 [候选构建](../../../layauto_v2/normalization/initial_state.py)和[全部初始化校验](../../../layauto_v2/transactions/initialization.py)，校验成功才原子发布。

## 2. 快照如何证明诊断完整（R4）

- 在求值时为每条外部问题生成不可变记录，经候选传至 [snapshot_state](../../../layauto_v2/state/snapshot.py)。拟用 `checks.external_body_issues`，内容为版本 1 与非空有序条目。条目含原序号、产生的检查、类别、原码、消息、完整 SourceRef、对象 ID、涉及的器件及关联索引、相关 tap 或路径、直接原因引用。未关联对象允许无器件，不能缺对象。按原求值次序存储，因果引用须指向同次捕获中实际相关的条目且无环。原始次因不删除。无外部问题的正常快照不加键。
- 冻结前从同次捕获核对全量 W014 诊断、关联、路径、所有 tap 和异型对。逐一比对对象及顺序，包括未引用 tap、重复候选、两侧余量、路径状态和未计算字段。保留六个 D/G/S 的定位、独立 BN/BP、原始几何、只读标志、`production_matched_body_evidence=false` 与 `lvs_status=not_run`。外部对象不进入本地连通图。
- 读回以绑定的 body 原文、工具来源、局部记录和物理审计重新核对预期问题，不从待验证的问题序列反推完整性。检查角色、URI、SHA-256、原字段实际指向的对象、关联及其派生原因。旧快照无键仅在未发现需保存的问题时兼容。缺项、空集合、重复、错序、同摘要错对象、跨捕获替换、未知版本或字段类型不符均不得放行。生产时未能证明完整性禁止发布。读取时若是绑定冲突按原冲突处理，若为已封存运行的内部审计异常按原内部失败关闭，不能伪造物理错误。
- 验证候选冻结后无可写别名、正常内容引用不变、异常快照编解码前后引用一致。删除一条次因后重新计算摘要也要检出。复用 head 绕过组装，必须从同一已核实快照读回，不用新请求或磁盘重建诊断。新旧 checkpoint 的绑定仍由仓库独立核实。

## 3. 按观测和实际执行阶段归因（R3、R5）

[规划](../../../layauto_v2/planning/no_change.py)完整比较 source、target 和实测。B 端缺乏支持时，在对应器件的通用缺事实诊断之前插入导致它的原始问题，保留其余证据。已有 C13、C16 等独立规划原因保持原顺序，外部问题仍可从快照追溯。规划失败时检查器调用次数为零，无规则审计。规划通过时只调用一次正式检查器，在 [规则审计](../../../layauto_v2/constraints/audit.py)中保留原始测量、违规、未判定、异常及其他独立问题。

**主因只在相关对象内选择。** 用同一捕获的器件、关联、tap 和实际违规观测关联次因。错误 tap 类型导致该 tap 匹配失败时，将该类型问题作为这一组首因。保留另一对象或独立问题的原顺序。外部原码及原位置排在其派生的通用诊断之前。[仓库](../../../layauto_v2/repository/publication.py)仍从首项及首来源生成 StageFailure。按 run ID 追到 closure、记录、审计及原文件，逐项核对绑定、错误码、消息、字段和摘要。

| 指定实物 | 主因与字段 | 预期证据 |
| --- | --- | --- |
| 错型 | BodyTypeMismatch · /associations/0 | Stage 4，保留 TN.ext 在 /shapes/4 的次因，未计算的接续长度和余量留空 |
| 未接续 | BodyContinuationMismatch · /associations/0 | Stage 4，BN.ext 右界 −1 nm，保留实际边长和可得测量 |
| 多义 | BodyUniqueMatchFailure · /shapes/4 | Stage 4，保留重复候选的不同 ID 及另外两项诊断 |
| 外部包围不足 | BodyTapEnclosureFailure · /shapes/4 | Stage 5，T05 的 TN.ext 对 MN.ext 余量为 0，门槛 1 nm |
| 错轨 | BodyTargetRailMismatch · /associations/0/expected_semantic_rail | Stage 5，T04 保留声明 VDD 与实测 VSS |

前三案 MN0.B 路径未确定、观测为空，MP0 仍有独立证据。后两案各自只有一条规则违规，另九条通过，T08 实测和 CDL 均为 VSS。表中分流只针对这五份文件。未引用 tap 若缺少唯一候选但两条 B 路径成立，应走规则检查，保留 T05 的 `UnconfirmedConnectorMatch`、未判定状态和原始 /shapes/6 问题。C15 叠加错轨须同时保留 T04、T05 的独立违规。

**防止错误成功。** 在 [prepare_stage5](../../../layauto_v2/pipeline.py)核过版本及 catalog 后、签发 PreparedStage5 前，核对同一快照的外部问题与规则证据。注入同版本全通过或缺少对应证据的报告时，原样保留实测行，追加原始外部问题和不一致说明。不得把通过行改为违规，不得覆盖独立异常或将运行留在 sealed_open。通过既有正式关闭形成 `sealed_no_publication`，禁止生成 `no_change`。

## 4. 复验与交接（R1–R6）

1. 用[组件对照](scope-baseline.json)构造完整运行。45.05 nm 与错型叠加仍以本地 `/associations/0/local_rail` 早拒。MN0 错轨加 MP0 选 LI，以 MP0 的 `BodyTypeMismatch` 和 `/associations/1` 早拒。错轨加缺投影仍应读回 `RequiredProjectionUnavailable` 和实际 BTAP_N 坐标摘要。对照无 M1 观测、未引用 tap、异型重叠和 W016 未选上下文。
2. 跑三项读取、五个外部反例及上述混合输入。保留 W014、W026 的来源、字段和独立测量，改正错轨与外部包围两项过早拒绝的断言。核对 W023 初始化、W027 的 C13–C16、W028 导出、W034 C08–C10。使用[八案探针](check_body.py)和实际调用计数，不依赖规则行数推断已执行。另做快照破坏及全通过注入。
3. 选错型和错轨各做首次封存及同绑定跨 run 复用。捕获后移走输入。首次原子发布一次 v0、事件、head、context。复用相对 InputsReady 只新增 attempt 版本和 context，原 head、事件、target、快照不变。新 checkpoint、审计、失败和终态属于本次运行。重放 Stage 2、5、6 不新增内容，同键异内容冲突。注入切换故障。另改绑 body 指定旧 head，须为 BindingConflict，两个原终态及 head 均不变。
4. 每个已封存失败都在关闭后、终结前尝试公开导出，要求 RunNotExportable，仓库和文件目录不变。夹带成功清单应冲突。无产物终结读回 terminal/reject、同一失败和稳定 v0、空 ECO，无 manifest、validation 或正常报告。终态后的 RunNotClosed 不能替代前一检查。内部写盘防护另由 [W036](../W036-export-eligibility.md) 跟进。
5. 正常对照走通 no_change、空 ECO、三件核心实物及 requires_review。复跑 [W032 原脚本](https://github.com/LucianoHoult/Layauto/blob/00c6ff7f79ae5ef19cbdd036c4437c0b8212b0df/docs/tasks/W032/rejection.py)，两案必须均匹配且退出 0。记录受测版本、定向验证、类型检查、成本及未覆盖项。独立代码复核后交 PM，按[验证分工](../../collaboration/rules.md#verification-reuse)在阶段集成版做双解释器全量。
