# W035 实施方案独立复核

**结论｜需修订后复核，暂不建议按原文实施。** 同意在本地基线可信时封存 v0，再按实际到达的阶段拒绝。两处封存边界需要 PM 先明确。外部类型错误会跳过本地 rail 核验，仅筛选已产生的问题可能误封存。对全部局部包围违规提前拒绝则会破坏 C15。以下意见针对[方案](plan.md)，保留[任务卡](../W035-body-rejection-phase.md)和原始判据。

独立 Reviewer · 2026-12-18 · `LucianoHoult/Layauto` · `codex/w035-body-rejection-phase`

- [主线基线](https://github.com/LucianoHoult/Layauto/commit/814a1fd9965c03261b3738e0b6f31da5847c8ec1)是[交接提交](https://github.com/LucianoHoult/Layauto/commit/d337eb3cd71c5d1b4e696ee9bc737058dcb27c96)的直接父提交。方案 Git blob 为 `550291e3c819576834a2abf13edd0014d30396fb`。下文行号均指交接提交。
- 依据[架构](../../architecture.md) §2.2–2.7、§3.6、§8.1/8.5/8.8、§9.2、§10.1，[W003 合同](../W003/contracts.md) 48–68 行、[逐案判据](../../../tests/fixtures/w003_m1/failures/cases.json)、[物理算子](../../../tests/fixtures/w003_m1/tech/physical.json)和[规则声明](../../../tests/fixtures/w003_m1/tech/rules.json)。范围为 M1 synthetic、整轮无修改路径。具体分流到 Stage 4 或 5 是方案选择，W003 约束封存状态、原码和交付后果。

## 需要先处理的 findings

### R1 · 高 · 外部类型错误会跳过封存前的本地核验

[方案 9–11 行](plan.md)要求逐项检查问题。[读取器 158–191 行](../../../layauto_v2/importers/reader.py)先查引用和层角色。[body 求值 376–392、417–449 行](../../../layauto_v2/derive/body_relations.py)把本地和外部对象合在一个 `typed` 条件中，失败即跳过该器件余下计算。独立的本地错误可能根本不会进入诊断列表。

- 在正常副本把 `n_lo` 的 M1 右界从 45 改成 45.05 nm，LI 不变。单改这一处时，组件报告 `BodyTargetRailMismatch`，定位到 `/associations/0/local_rail`。再把 TN.ext 改为 BTAP_P，实测只剩与单独错型相同的两项诊断，精确比对被跳过。若只看到两个可后移的外部诊断就封存，本地错绑将被掩盖。
- 即使独立错误已入列，[组装 53–60 行](../../../layauto_v2/normalization/stage2.py)抛出的仍是完整组件结果，[pipeline 275–298 行](../../../layauto_v2/pipeline.py)直接取 `exc.result.issues[0]`。例如在 MN0 错轨基础上，将 MP0 的 `local_rail` 指向本地 LI 记录 LN。读取器允许 LI 的 interconnect 角色，组件依次报 MN0 声明冲突和 MP0 的本地 `BodyTypeMismatch`（`/associations/1`）。只改“是否抛出”仍会把首个外部问题写成早拒主因。W014 的 [EvidenceIssue](../../../layauto_v2/domain/results.py) 本身也没有对象、作用域或因果关系，body 问题均用 `binding` 分类。

**建议**　在同次捕获上独立核对本地对象、类型、唯一 active 包围体、节点/分量和 rail 的精确 query 证据。先记录每个检查的适用性、结果和来源，再判定哪些外部失败可后移。不可从跳过的分支推导本地通过。保留 W014 原序列，显式把首个阻塞项交给 W034 关闭。区分部分重叠但不精确与完全没有观测。单独删除 `n_lo` 的 M1 证据、保留 LI 时，实测无 body 诊断，几何链成立而 B 为 `unknown`。不能补写网络或凭空造出错绑。维持 [W016 共用入口](../../../layauto_v2/normalization/analysis.py) 未选上下文时的未知状态。

仅有允许后移的外部问题时继续走[初始候选](../../../layauto_v2/normalization/initial_state.py)和[逐层检查及事务](../../../layauto_v2/transactions/initialization.py) 45–65 行。缺草稿、来源/单位/算子/身份不成立、通道或标注错误、投影/预算/生命周期失败仍早拒。错轨叠加缺 BTAP_N 声明应从初始化读回 `RequiredProjectionUnavailable`、`/coordinate_projection/layers/BTAP_N` 和实际坐标文件摘要。新 lineage 无 head/context，成功的输入 checkpoint 和已完成审计保留，同键重放无新增内容。

### R2 · 高 · “局部包围”需限定对象，避免把规则违规当成基线缺失

[方案 10 行](plan.md)的表述过宽。W014 的本地 active 无唯一同型包围体（`BodyUniqueMatchFailure`）或未达到 10 nm（`BodyActiveEnclosureFailure`）见 [body 求值 349–365 行](../../../layauto_v2/derive/body_relations.py)。按当前边界保留早拒。若 W010 已唯一确定 CONTACT/VIA0/GCONTACT 两侧的连接区域，即使包围不足，也应保留边和测量，交 T05 判定。两者不能用同一条“包围不通过”判断。

**反例和建议**　[原案 C15](../../../tests/fixtures/w003_m1/failures/cases.json) 明定封存后拒绝。[W027 实物断言](../../../tests/contracts/test_w027_cases.py)从 GDS 偏移 2096、1648 算出 VIA0 对 LI 的最小余量 −3 nm，门槛 1 nm。本次单独运行 C15，确认 `sealed_no_publication`、Stage 5、仅 T05 违规，另九项通过。建议再验 C15 叠加错轨，完整目标比较成立时应保留 v0，同时读回 T04 和本地 T05 的独立证据。C16 的 FIN 数量有可靠测量但与声明不符，应保留规划拒绝。不能把“本地事实完整”解释成“所有实测均符合目标”。

## 其余风险与定向复验建议

### R3 · 中 · 按实际观测分流，保留所有外部对象和原始主因

[方案 23–29 行](plan.md)的分组适用于五份指定文件。反例是在正常 `shapes` 末尾加入未引用的 BTAP_N，范围为 `[-18,92,-16,94]` nm。两条 B 路径仍成立且匹配，W014 对 `/shapes/6` 报 `BodyUniqueMatchFailure`。[T05 119–154 行](../../../layauto_v2/constraints/enclosure.py)遍历全部 tap，候选不唯一会引发 `UnconfirmedConnectorMatch`，由[规则引擎](../../../layauto_v2/constraints/engine.py)记录为 `indeterminate`。只扫描器件路径会漏掉该问题，按“多义”固定走规划拒绝又会错报阶段。另见 [W014 未引用对象及异型重叠对照](../../../tests/contracts/test_w014_body_scope.py)。

**建议**　保留每个 tap 的候选、各侧实际余量及全部异型对检查。对方案没有列明的外部异型重叠应明确处置，不自动扩大可封存范围。完整比较 source、target、提取后，按受影响端子的物理支持决定规划能否成立。若有独立的 C13/C16 规划失败，保留该原因及快照中的外部诊断，不生成规则审计。规划通过时按实际规则结果关闭，保留未判定、异常和其他违规。用同一捕获中的对象 ID、关联记录及字段区分原因与后果，不能全局提升某个错误码。

| 五案 | 应读回的首因及 body/context.json 字段 | 方案所需的真实证据 |
| --- | --- | --- |
| 类型不符 | `BodyTypeMismatch` · `/associations/0` | Stage 4。保留同一 TN.ext 在 `/shapes/4` 的匹配失败 |
| 未接续 | `BodyContinuationMismatch` · `/associations/0` | Stage 4。BN.ext 右界为 −1 nm，未接到 x=0 |
| 多义 | `BodyUniqueMatchFailure` · `/shapes/4` | Stage 4。保留 BN.ext 与不同 ID 的重复候选及另两处诊断 |
| 包围不足 | `BodyTapEnclosureFailure` · `/shapes/4` | Stage 5。TN.ext 与 MN.ext 下边均为 48 nm，正面积接触仍在，T05 余量 0 < 1 nm |
| 错轨 | `BodyTargetRailMismatch` · `/associations/0/expected_semantic_rail` | Stage 5。T04 比较外部声明 VDD 与独立实测 VSS，不能互相覆盖 |

前三案 MN0.B 观测为空，路径未确定，MP0 的独立证明仍有效。错型时未计算的接续长度和余量保持缺省。未接续时可以保存实际边长与 tap 测量，不能由局部接触推出整条链成立。后两案 MN0.B 实测均为 VSS，[T08](../../../layauto_v2/constraints/device_rules.py)与 CDL 比较可通过，不能替代 T04 声明核对或 T05 包围。五案都不把外部对象并入本地物理图。快照保留原始几何、六个 D/G/S 的定位和观测、独立 BN/BP、只读标志、`production_matched_body_evidence=false` 和 `lvs_status=not_run`。节点、边和分量数相同不足以证明各自绑定正确。

[规划 116–129、156–192 行](../../../layauto_v2/planning/no_change.py)会产生 `MissingExtractionFact`，[规则审计 46–61 行](../../../layauto_v2/constraints/audit.py)的 `RuleViolation` 首来源是规则声明。[仓库关闭 489–519 行](../../../layauto_v2/repository/publication.py)只取首问题及首来源。建议在对应审计里把原始问题放在其派生诊断之前，保留原消息、URI、字段、实际 SHA-256 和次因。用 run ID 沿 terminal → closure → RunRecord → 审计及 StageFailure 核对同一引用、阶段和来源。不要把所有独立错误重排成 body 优先。

### R4 · 中 · 快照能往返，仍需证明诊断完整且属于该对象

[方案 15–17 行](plan.md)的可选 `checks` 子项能保持正常样本结构，但“缺省兼容”与“异常快照漏写”要分开。[当前候选](../../../layauto_v2/state/mutation.py)和[快照 75–114 行](../../../layauto_v2/state/snapshot.py)没有完整外部问题序列。[BaselineSnapshot 683–694 行](../../../layauto_v2/domain/publication.py)只核顶层键，[wire 102–155 行](../../../layauto_v2/domain/publication_codec.py)会传递嵌套 FrozenMap。实测在 C14 快照的内存副本中增加 `checks.external_issues="bad"`（仅作探针的键），编解码往返相等且摘要改变。未写回仓库。内容摘要可以证明读到的是原字节，不能证明生产者没有漏项、错配同一文件下的另一器件或丢掉次因。

- 建议为子项明确版本、字段和顺序。在候选冻结前核对 W014 全量外部问题与对象、路径、tap/pair 审计的对应关系。读回时校验 body 文档角色、URI、SHA-256、字段指向的对象及关联。旧正常快照可无此键。出现矛盾却缺项、空序列、同摘要错字段、跨捕获替换或格式异常时均不能当作正常通过。验证正常表示不变、异常快照无可写别名、编解码前后内容引用一致。
- [发布入口 255–270 行](../../../layauto_v2/pipeline.py)复用时绕过组装。[仓库 289–410 行](../../../layauto_v2/repository/publication.py)已核原始及新 checkpoint 的完整绑定。保留新 lineage 一次原子创建 v0、事件、head、context 的路径。第二个 run 只做 seal。相对其 InputsReady，Stage 2 只新增 attempt 版本和 context，原 head、事件、快照和 target 引用不变。创建者的快照与检查者的 checkpoint、审计、失败、终态分别归属各自 run。
- 实测应覆盖一条规划失败和一条规则失败的两次运行。捕获后移走输入，再核对同一外部诊断，禁止重读。分别重放 Stage 2、5、6，同键同请求返回原引用且仓库不变，同键异内容冲突。改绑 body 后新 run 指定旧 head 应得 `BindingConflict`，原 head 和两次终态不变。参考 [W023](../../../tests/contracts/test_w023_publication.py) 和 [W027](../../../tests/contracts/test_w027_boundaries.py) 的跨运行、切换失败及重放对照。

### R5 · 中 · 八案脚本可能把未求值的规则计入完整检查

[check_body.py 24–50、97–114 行](check_body.py)核对十个 ID 和一条指定违规。独立调用 `sealed_evidence`，模拟错轨首因、来源和关联引用均匹配，十个 ID 各一行，仅 T04 为 `violation`，其余九条均 `pending`，无测量。函数返回 `True`。这是对脚本判断条件的反例，未向仓库提交模拟记录。前三案 `rule_ref=None` 也无法单独证明检查器从未被调用。

**建议**　沿用 [W027 调用计数](../../../tests/contracts/test_w027_cases.py)。前三案规则调用为零，包围和错轨各调用一次，核对版本、十项实际状态及 T04/T05/T08 的观测和来源。保留 [W026 错轨](../../../tests/contracts/test_w026_devices.py)与[包围](../../../tests/contracts/test_w026_package.py)的字段、摘要及独立几何断言。两案本地事实可独立建立，应把旧的“无 head”和组装阶段前缀断言改为核对稳定 v0 和实际拒绝阶段，另用 R1 反例保留早拒覆盖。

[规则审计](../../../layauto_v2/constraints/audit.py)只接收 binding 和 report。若检查器错误地报十项全通过，[关闭校验](../../../layauto_v2/repository/publication.py) 448–519 行并不比对快照中的外部违例，可能生成可导出的 `no_change`。建议在 [prepare_stage5](../../../layauto_v2/pipeline.py) 已核对版本且仍持有同一快照时、签发 PreparedStage5 前检查一致性。注入同版本的全通过报告，保留原报告、外部原因和矛盾说明，按失败关闭。不能只抛冲突使运行悬在 sealed_open，也不能伪造违规观测。

### R6 · 中 · 公开导出会拒绝失败记录，内部写盘函数可直接产出清单

[公开入口](../../../layauto_v2/pipeline.py)经 [open_closed_run 42–84 行](../../../layauto_v2/closed_run.py)要求阶段为 `stage5_closed`、记录为 `no_change` 且 ECO 链为空。失败和成功都可指向稳定 v0 并有空链。若误报成功，[JSON 导出](../../../layauto_v2/export/json.py)只检查必备键和 T09，随后会序列化整个 state。终态拒绝不能撤回已经写出的文件。

**独立实测**　在临时站点用 W027 的 C14 真实失败运行，T07 违规，T09 通过。公开导出返回 `RunNotExportable`，无 outputs。随后直接调用 [export_snapshot 65–82 行](../../../layauto_v2/export/core.py)，传入同站点、全新导出 ID、该运行原快照、失败 RunRecord、closure 和 record 引用、checkpoint.ready_value 及原 T09 行。[写盘函数](../../../layauto_v2/export/store.py)实际写出 GDS、CDL、JSON 和 manifest，四个路径均存在。未伪造记录，未改变产品或向外发布产物。

当前产品内仅 pipeline 调用该函数。本次 C14 公开入口的检查有效。错轨案目前不能封存，尚无法实测其关闭后导出。建议 PM 评估在写盘前再次核对记录资格，或限定只能消费经公开入口核验的关闭记录。可单列加固，不扩大 W035 的原验收范围。

**复验建议**　对规划拒绝、规则拒绝和复用 run 均在关闭后、终结前调用 `export_core_artifacts`，核对 `RunNotExportable`、仓库和输出目录前后不变。按 [Stage 6 终结](../../../layauto_v2/repository/publication.py) 776–855 行，无产物请求应读回 `terminal/reject`、原 failure 引用、空 ECO、无 manifest/validation/正常报告。夹带正常清单应冲突。终态再试导出会先得 `RunNotClosed`，单测这个时点验证不到关闭记录检查。正常对照仍要走到 `no_change`、空 ECO、三件实物、`requires_review`。

## 证据、复现和交回 PM

**受审身份与复用**　独立工作树起始 staged、unstaged、untracked 均为空。`git diff --stat 814a1fd d337eb3` 的 15 个文件均在 docs 下。`11a3a48` 与 `814a1fd` 的根树同为 `c84c25d79b2f71f19ac7f2066d89851d4dfe41ce`。交接版 `layauto_v2`、`tests`、`pyproject.toml` 的 Git 对象依次为 `fceab7db1b0e1f0190c863c9b3e181223ac58a68`、`d3cd123f50d44e6d058a4af11610ebc6fae171f6`、`b0051b76abd86c85f61f0c46094b6bbd0143d8e9`。按相同受测源采信 [W034 独立读回](../W034/code-review.md)中 C09、C10 及正常交付的修复前事实。[PM 说明](pm-notes.md)、[组件](body-components.json)、[八案](body-readback.json)及[边界](boundary-baseline.json)作为基线对照。PM 记录 PyYAML 6.0.4，本次为 6.0.3，结果分开核对。

**本次实跑**　Linux，Python 3.12.14，PyYAML 6.0.3。使用交接版源码、W003/W004 真实合成文件的临时副本。八案脚本对五个物理反例使用 W022 完整投影并重绑，三案读取错误保留原替换和删除。组件脚本沿用 W014 准备方式。以下命令从交接提交根目录分别运行，W032 用[固定提交的原脚本](https://github.com/LucianoHoult/Layauto/blob/00c6ff7f79ae5ef19cbdd036c4437c0b8212b0df/docs/tasks/W032/rejection.py)，Git blob `a8a29ab4554aa591583078bbb74d6b2349bac5a2`。

```sh
export PYTHONPATH=.:tests/contracts
python -B docs/tasks/W035/inspect_relations.py
python -B docs/tasks/W035/check_body.py --jobs 2
python -B docs/tasks/W035/check_boundaries.py mixed
python -B docs/tasks/W035/check_boundaries.py control
python -B docs/tasks/W035/check_boundaries.py wrong-rail
review_dir=$(mktemp -d)
git show 00c6ff7f79ae5ef19cbdd036c4437c0b8212b0df:docs/tasks/W032/rejection.py > "$review_dir/rejection.py"
python -B "$review_dir/rejection.py"
```

| 探针 | 修复前读回 |
| --- | --- |
| W014 组件 | 退出 0。六组 `cases` 与 PM 记录逐项相同。正常 MN0 的声明与实测均为 VSS，接续成立。错轨和未接续的区别见 R3 |
| 八案 | 退出 1。八组 `cases` 与 PM 记录逐项相同。缺算子、缺上下文、错绑分别为 Stage 1 的 `RequiredBodyOperatorUnavailable`、`RequiredBodyContextUnavailable`、`BodySourceBindingMismatch`。其余五案均在 Stage 2 提前拒绝，错型另误报 `BodyUniqueMatchFailure`。八案均能定位、终态拒绝、无 head/context、空 ECO、无清单 |
| W032 原脚本 | 退出 1。C08 的 `UnsupportedDeviceCardinality` 匹配。错轨原码匹配，记录为 `precontext_failure`，封存状态不匹配 |
| mixed | 退出 1。未封存且输入 checkpoint 保留，实报 `BodyTargetRailMismatch`，定位到声明字段，掩盖了 R1 中的坐标错误 |
| control | 退出 0。C14 两个 run 复用一个 v0，均由 Stage 5 以 `RuleViolation` 拒绝。公开导出被拒，三阶段重放不改仓库，改绑为错轨后得 `BindingConflict`。只证明 C14 既有通路 |
| wrong-rail | 退出 1。首个 run 已 terminal，报告 `no sealed context`。未到第二次复用、重放、改绑或关闭后导出 |

**独立反例的复现方法**　R1、R3 使用 [stage_sample](../W027/example.py) 的 normal 副本，去掉可选缓存，以 [build_local](../../../tests/contracts/w010_cases.py) 取得同一份未改动的本地几何。各变体按上文改 body 后用 [rebind](../../../tests/contracts/w005_cases.py) 更新绑定。LN 的 local_bindings 行取层 LI、矩形 `[28,30,34,55]`。query 变体用 [rewrite_net_response](../../../tests/contracts/w013_cases.py) 保留上述 toy_li，修改或删去 toy_m1。用 [neutral 和 relation_map](../../../tests/contracts/w014_cases.py) 重读语义、body 与 query，核对诊断顺序和 B 端状态。另将 TN.ext 错型叠加 MN0 本地 LI 选错，得到与纯错型相同的两条码和字段。这些组件反例说明方案存在误封存风险。当前实现仍在封存前拒绝五案。

R2 用 `inspect_sample(stage_sample(parent, 'c15'), 'c15')`。R4、R6 用同一 [W027 示例](../W027/example.py) 的 `publish_sample` 发布 c14 后调用 `run_stage5`，从仓库解引用关闭记录、审计与快照。R5 仅模拟脚本的读取对象，未模拟产品成功。

**未覆盖与补跑**　未跑双解释器全量、类型检查、构建安装或真实 PDK/EDA。以上均为方案复核和修复前验证。W035 的失败快照往返、五案封存后关闭、混合输入优先级修复及错轨复用均待实现后实测。若实现、测试、输入、配置、依赖或集成结果变化，应按[验证分工](../../collaboration/rules.md#verification-reuse)重核受影响结论。保留 W014/W016、W023/W026/W027/W028、W034 C08–C10 和正常链对照。W032 原脚本两案均匹配并退出 0 才满足原要求。

**交回 PM**　R1、R2 待明确处理方式并复核。R3–R5 建议纳入执行与独立代码复核，R6 的内部写盘风险请 PM 单列处置。各项尚无修订版本或关闭证据。任务阶段、方案修订和集成验收由对应负责人维护，本次仅交付本文件。
