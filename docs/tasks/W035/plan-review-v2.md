# W035 第二版实施方案独立复核

**允许 W035 按第二版进入实施。方案阻塞项为 0。** 首轮 R1、R2 的封存边界已明确。R3–R5 的设计可执行，尚需产品证据。独立复现一处校验器漏检（V2-01），实施时须用实物对照补足。R6 的内部写盘风险仍开放，由 W036 跟进。此结论仅放行方案，W035 产品验收和 W032 退出条件仍待验证。

独立 Reviewer · 2026-12-21 · `LucianoHoult/Layauto` · `codex/w035-body-rejection-phase`

## 受审范围

同步并核对远端后，在干净的独立工作树审阅[首轮提交](https://github.com/LucianoHoult/Layauto/commit/36ffc62c18ec7112459208e50618529b56d5d91c)至[第二版提交](https://github.com/LucianoHoult/Layauto/commit/2c6ff23d28e6bbc330450f4ec5c3675efd92d9e1)的直接父子差异。下文行号均指 `2c6ff23`。

- 10 个文件，新增 569 行、删除 48 行。修改当前工作入口、[任务卡](../W035-body-rejection-phase.md)、[方案](plan.md)、[PM 说明](pm-notes.md)及[八案脚本](check_body.py)，新增两个探针、两份读回及 [W036](../W036-export-eligibility.md)。逐段比对确认任务卡原验收项未改。[首轮复核](plan-review.md)、产品、正式测试、配置和原判据均未改。
- 依据[架构](../../architecture.md) §2.3、§2.6–2.7、§3.6、§8、§9.2、§10.1，[W003 合同](../W003/contracts.md) 54–68 行与[逐案判据](../../../tests/fixtures/w003_m1/failures/cases.json)。限 M1 synthetic。合同规定失败类别、可信事实及交付边界。五案具体落到 Stage 4 或 5，取决于方案中实际能建立的端子观测。

## R1–R6 处置复核及实施后验证

### R1 · 原高风险阻塞解除

[现有求值](../../../layauto_v2/derive/body_relations.py) 379–391、417–449 行仍可因外部错型跳过本地精确比对。[组装](../../../layauto_v2/normalization/stage2.py) 53–60 行把整个结果抛出，[关闭入口](../../../layauto_v2/pipeline.py) 275–298 行取首项。两种失效均由本次组件探针复现。

方案 7–20 行先覆盖全部器件、关联及本地对象，独立核实来源、唯一 frame、层、active、节点、分量及 M1 精确观测。必要检查跳过即阻塞，外部问题仅按产生位置、对象和限定类别后移。缺引用、异型重叠和未知类别仍早拒。保留 W014 原序，在阻塞项内按组件、器件、关联、检查次序选首因，经 `Stage2AssemblyError` 显式传递。只有草稿存在且[初始化](../../../layauto_v2/transactions/initialization.py)全部通过才原子发布。这同时解决漏查和选错首因。

| 实物组合 | 当前独立读回或基线 | 实施后从公开入口核对 |
| --- | --- | --- |
| 45.05 nm + TN.ext 错型 | 单独偏移报本地错绑，叠加后与单独错型相同 | `BodyTargetRailMismatch` · `/associations/0/local_rail`，不舍入、不借 LI 抵消 |
| MN0 错轨 + MP0 选 LI | 外部声明冲突排在本地类型错误之前 | `BodyTypeMismatch` · `/associations/1` |
| 错轨 + 缺 BTAP_N 投影 | 首轮完整运行被错轨提前截断 | `RequiredProjectionUnavailable` · `/coordinate_projection/layers/BTAP_N` 及坐标文件真实摘要 |

三组均须保留已完成的 checkpoint 和审计，新 lineage 无 context、head、ECO。另测完全没有 M1 观测时 B 保持 `unknown`，本地条件成立则在目标比较时因缺事实拒绝。保留 W016 未选上下文的只读路径。

### R2 · 原高风险阻塞解除

方案 15–18、43、50–53 行区分本地基线缺失和有可信测量的违规。W014 的 active 无唯一同型包围体或达不到 10 nm 仍在封存前拒绝。W010 已唯一定位两侧的连接边及余量保留。按 [W027 实物断言](../../../tests/contracts/test_w027_cases.py)回验 C15 的 GDS 偏移 2096、1648，VIA0 对 LI 最小余量 −3 nm，门槛 1 nm。单案仅 T05 违规，叠加错轨且规划通过时同时保留 T04、T05，不能套用单案九项通过。

C16 有可靠 FIN 计数，保留 v0 和 Stage 4 的 `ExtractionCountMismatch`。C13 保留 `UnsupportedTargetAxis`。混入外部问题时核对独立规划原因顺序、规则零调用及快照次因。另回验 C14、W034 C08–C10，正常路径须读回 `no_change`、空 ECO、三件核心实物和 `requires_review`。

### R3 · 归因与外部物理事实处置充分

[规划](../../../layauto_v2/planning/no_change.py)会产生通用缺事实诊断，[仓库](../../../layauto_v2/repository/publication.py) 489–519 行取首问题的首来源。方案 31–43 行只在同一捕获、关联和对象内把原始问题置于派生诊断之前，保留独立问题的相对次序。实施后按 run ID 从终态经 closure、RunRecord 追到审计和 StageFailure，逐项核对原码、消息、URI、字段、摘要与次因。

- Stage 4 三案均缺 MN0.B 支持，MP0 证据独立。错型首因为 `BodyTypeMismatch`（`/associations/0`），保留 `/shapes/4` 匹配失败，未计算值留空。未接续保留 `BodyContinuationMismatch`（`/associations/0`）和 BN.ext 右界 −1 nm。真多义保留 `BodyUniqueMatchFailure`（`/shapes/4`）、不同候选 ID 及另两项诊断。
- Stage 5 两案的 T08 实测与 CDL 均为 VSS。错轨由 T04 比对声明 VDD 和实测 VSS，保留 `BodyTargetRailMismatch` 及 `/associations/0/expected_semantic_rail`。包围由 T05 保留 TN.ext 对 MN.ext 下侧 0 nm、`BodyTapEnclosureFailure` 及 `/shapes/4`。
- 独立复跑未引用 tap 时两条 B 均 `equal`，仍有 `/shapes/6` 匹配失败。按 [T05](../../../layauto_v2/constraints/enclosure.py) 119–154 行与[规则引擎](../../../layauto_v2/constraints/engine.py)，须同时留下原始问题及 `UnconfirmedConnectorMatch` 的 `indeterminate`，不能按错误码一律提前到规划。

### R4 · 完整性校验和复用设计可行，待破坏性对照

[现有快照](../../../layauto_v2/state/snapshot.py)和[顶层校验](../../../layauto_v2/domain/publication.py)不能证明嵌套诊断无漏项。[复用入口](../../../layauto_v2/pipeline.py)绕过组装。方案 24–27、51 行在冻结与读回分别核对，读回从绑定原文、工具来源、本地记录及物理审计独立确定应有问题。正常快照缺键兼容有明确条件。

- 验证版本 1 非空有序记录覆盖全部路径、tap、异型对及无环次因。删次因后重算摘要、同摘要换对象、错序、重复、跨捕获替换及未知版本均不能通过。确认冻结后无可写别名、编解码前后内容引用一致、正常快照不变。保留六个 D/G/S、独立 BN/BP 和只读标记，外部对象不入本地图，生产匹配为假，LVS 未运行。
- 错型与错轨各做首次封存和同绑定第二次运行。捕获后移走输入，验证诊断不依赖磁盘。首次只发布一次 v0。复用的 Stage 2 相对 InputsReady 仅新增 attempt 版本和 context，原 head、事件、target、快照不变。新 checkpoint、审计、失败和终态均属当前 run。
- 按 [W023](../../../tests/contracts/test_w023_publication.py) 及 [W027](../../../tests/contracts/test_w027_boundaries.py) 检查 Stage 2、5、6 重放、同键异内容、切换故障。改绑后指定旧 head 应为 `BindingConflict`，原两次终态不变。已封存的内部审计异常按内部失败关闭，避免误报物理错误。

### R5 · 方案可实施，校验器仍有一处验证缺口

[八案脚本](check_body.py) 34–92、107–117 行已要求十个不同的必需 ID、指定单项违规、其余九项通过，并核对三类见证、来源、独立余量、调用次数及 v0 绑定。当前 [pipeline](../../../layauto_v2/pipeline.py) 在运行时导入检查器，计数覆盖 `run_stage5` 内的实际入口。前三案应为零调用且无规则审计，后两案各一次。计数窗口不覆盖封存前和终结，状态行也不能单独证明各算子求值。

**V2-01 · 中 · 对象错配仍可通过探针，非方案阻塞。** [脚本 48–59 行](check_body.py)按对象 ID 前缀选取 T04、T08 见证。[生产者](../../../layauto_v2/constraints/device_rules.py) 279–294、349–379 行还写入完整路径、节点和分量。保留正确的字段、摘要及网络值就可能把别的对象当成本案证据。

独立复现方法为截取 [check_probe.exercise](check_probe.py) 传给 `check_calls` 的两组正常模拟行，每次深复制一份，仅改下列一项，再调用 `check_body.rule_evidence`。错轨和包围两组结果相同。

| 单次改动 | 返回值 |
| --- | --- |
| T08 改为 pending、全体改为 pass、复制 T05 见证、删除 T08 见证，分别测试 | 均为 `False` |
| T04 的 `object_ids` 换成 `('MN0','BN','BP.ext','TP.ext','MP.ext','MP')` | `True` |
| T08 的 `object_ids` 换成 `('MN0','B','other_node','other_component')` | `True` |

以上只证明模拟校验存在漏检。方案另有同对象核对和 W026 实物对照，故可在实施测试中补足。建议从同次捕获的关联、GDS 和物理图核对完整路径、节点归属及分量，保留上述错配负例。另核首因消息和全部次因，不能只依赖脚本的首码及首来源。脚本还要读磁盘并直接终结，移走输入与终结前导出需另做公开入口测试。

**防止错误成功仍属 W035。** [当前规则审计](../../../layauto_v2/constraints/audit.py)只凭绑定与报告不能证明外部问题已处理。方案 45 行选择在版本和 catalog 核过后、签发 `PreparedStage5` 前比对同一快照，位置合适。实施后分别注入同版本全通过和缺对应证据的报告，核实保留原测量行、独立异常、外部原因及不一致说明。必须正式关闭为 `sealed_no_publication`，不能改写通过行、悬在 `sealed_open` 或误发 `no_change`。

### R6 · 分工可接受，内部写盘风险未关闭

[公开入口](../../../layauto_v2/closed_run.py) 42–84 行会检查关闭阶段和成功资格。若上游误签成功，单靠导出资格检查无法挽回。W035 仍须对规划失败、规则失败及复用运行，在**关闭后、终结前**尝试公开导出，核对 `RunNotExportable`、仓库及目录不变。夹带成功清单应冲突。再以空产物请求[终结](../../../layauto_v2/repository/publication.py)，读回 `terminal/reject`、同一失败引用、稳定 v0、空 ECO，无清单、验证或正常报告。终态后得到 `RunNotClosed` 验证不到该资格检查。

当前产品经 pipeline 调用[内部导出](../../../layauto_v2/export/core.py)。首轮 C14 直接调用可写出三件实物和清单的风险仍在。[W036](../W036-export-eligibility.md)已覆盖内部调用及[最终写盘](../../../layauto_v2/export/store.py)前的拒绝、跨运行错配和正常对照。若实施新增绕开公开检查的调用，须在 W035 交付前重新评估。

## 验证记录与 PM 交接

**本次实跑**　Linux，Python 3.12.14，PyYAML 6.0.3。受审版工作树起始 staged、unstaged、untracked 均为空。除 V2-01 的内存对照外，从仓库根目录执行下列检查。

```sh
git diff --check 36ffc62 2c6ff23
sha256sum --quiet -c docs/tasks/W034/R2.sha256
export PYTHONPATH=.:tests/contracts
python -B docs/tasks/W035/check_probe.py
python -B docs/tasks/W035/probe_scope.py
```

差异检查通过，清单 389 项匹配。[校验器自测](check_probe.py)五案调用对照通过，两个规则案各拒绝九组变造审计。[组件探针](probe_scope.py)用临时样本共用未改变的 W010 几何，六组 `cases` 与[基线](scope-baseline.json)逐项相同，仅证明 W014 现状。核对[新版八案记录](readback-v2-baseline.json)的预期阶段及原码与 W003 一致，去掉 `rule_calls` 后逐案与[原记录](body-readback.json)一致。

**按身份采信**　[主线基线](https://github.com/LucianoHoult/Layauto/commit/814a1fd9965c03261b3738e0b6f31da5847c8ec1)至受审版的 `layauto_v2`、`tests`、`pyproject.toml` 对象分别为 `fceab7db1b0e1f0190c863c9b3e181223ac58a68`、`d3cd123f50d44e6d058a4af11610ebc6fae171f6`、`b0051b76abd86c85f61f0c46094b6bbd0143d8e9`。沿用[首轮独立证据](https://github.com/LucianoHoult/Layauto/blob/36ffc62c18ec7112459208e50618529b56d5d91c/docs/tasks/W035/plan-review.md)的 W032、混合坐标、C15、C14 复用及写盘对照和 [W034](../W034/code-review.md) 的既有正常路径。按[PM 记录](https://github.com/LucianoHoult/Layauto/blob/2c6ff23d28e6bbc330450f4ec5c3675efd92d9e1/docs/tasks/W035/pm-notes.md)区分受测产品 `36ffc62` 与脚本提交 `2c6ff23`。PM 使用 PyYAML 6.0.4。八案退出 1，三案 Stage 1 相符，五案仍在 Stage 2 早拒，错型首因仍错。八个零计数均未进入封存后分支。

**未覆盖及补跑触发条件**　本轮未重复八案整跑、双解释器全量、类型检查、构建或安装。上述实施后行为尚无通过证据。请 PM 按第二版派发实施，代码交回时按上述风险做定向复验，并要求 [W032 原脚本](https://github.com/LucianoHoult/Layauto/blob/00c6ff7f79ae5ef19cbdd036c4437c0b8212b0df/docs/tasks/W032/rejection.py) 两案均匹配、退出 0。源码、测试、配置、依赖、输入绑定或调用关系变化，证据不完整或集成冲突时补跑受影响组合。独立代码复核后，PM 按[验证分工](../../collaboration/rules.md#verification-reuse)在阶段集成版安排双解释器全量。
