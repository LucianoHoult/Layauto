# W035 方案复核输入

依据 [W035 任务卡](../W035-body-rejection-phase.md) 和 W034 的受审版本 `11a3a48af6dd487193eeb701ff9cf93c6ec0ef00`。以下是 PM 核对的现状与建议。[实施方案](plan.md)待独立复核。

## 两组实测

Python 3.12.14、PyYAML 6.0.4 下，[八案终态](body-readback.json)有三案符合合同、五案在封存前提前拒绝。[W014 组件对照](body-components.json)中，正常样本与五个外部反例均能读到 14 个本地节点、8 条边、6 个分量、8 个端子。数量一致只能支持继续核实本地事实，不能单凭数量批准封存。

| MN0 的输入 | 组件实测 | 需要保留的区别 |
| --- | --- | --- |
| 正常 | 实测与声明均为 VSS，链路成立，规则通过 | 可作正对照 |
| TN.ext 类型改成 BTAP_P | 先报 `/shapes/4` 匹配失败，再报 `/associations/0` 类型不符 | W034 只读回第一项。W003 要求以类型不符为主因，并保留匹配失败证据 |
| BN.ext 未接续 | 没有观测到网络，链路未确定 | 保留接续失败，不从声明补写 VSS |
| BN.ext 有重复候选 | 三处匹配失败，链路未确定 | 保留多义诊断，不能一律替换为类型错误 |
| TN.ext 包围不足 | 链路成立且观测到 VSS，规则违规 | 不能因电气关系成立而忽略几何违规 |
| 声明改成 VDD | 链路成立且观测到 VSS，声明冲突 | 不能把声明写回实测值，也不能因实测与 CDL 相同而放行 |

## 为什么只调整拒绝时间还不够

- [W014 端子草稿](../../../layauto_v2/derive/terminal_relations.py)把通道、标注和外部 body 问题合成一个列表。[Stage 2](../../../layauto_v2/normalization/stage2.py)遇到任一错误就中止。必须先分清错误来自哪里，且逐项检查是否还存在不允许封存的错误。
- [外部关系计算](../../../layauto_v2/derive/body_relations.py)分别返回关系和问题。[初始状态](../../../layauto_v2/normalization/initial_state.py)和[快照](../../../layauto_v2/state/snapshot.py)保存了关系和来源，未单独保存完整的外部问题列表。仅让程序继续执行，会丢失原始错误与位置。
- [无修改判定](../../../layauto_v2/planning/no_change.py)比较端子实测值与 source、target。若端子缺乏支持，规划可能只留下通用的 `MissingExtractionFact`。若规划已失败，[流水线](../../../layauto_v2/pipeline.py)不会再调用规则检查。若规划通过，[规则审计](../../../layauto_v2/constraints/audit.py)可能只产生 `RuleViolation`。[运行关闭](../../../layauto_v2/repository/publication.py)取首项原因和首个位置创建 StageFailure。两条路径都要验证错误归因。

## 建议执行方案回答的问题

1. **哪些事实足以封存？** 仅在真实来源、版本、单位、算子、对象身份、本地语义和几何等前提成立时，才允许将外部关系违例随 v0 一同记录。保留 W014 组件的失败语义。避免用错误码前缀或样本名放行。比如 `BodyUniqueMatchFailure` 也可能来自本地 active 缺少唯一包围体，须与外部 tap 多义区分。
2. **如何保留诊断？** 从同次捕获的外部观测派生只读诊断，保留错误码、对象、原始 URI、字段和摘要。说明诊断与当前快照如何绑定，以及复用旧 head 时如何验证。正常样本及缺少合法本地事实的情形需分别验证。新增序列化字段时要核查旧读者和内容引用。
3. **哪里作出拒绝决定？** 端子关系不足以判定目标时，在规划审计中保留原始原因。实测端子已知时，检查 T04、T05、T08 的各自范围，不能由电路声明相同推断包围或外部电源声明正确。对同一问题产生的多项诊断，说明如何区分原因与后果并稳定选择主因。由现有关闭和终态接口完成拒绝。
4. **哪些反例可以否定方案？** 错轨叠加独立的封存前错误，验证仍早拒。相同绑定在已有基线上重试不得生成第二个 v0。更换外部文件后不得沿用旧的物理结论。拒绝后尝试导出应失败。缺少外部上下文的 W016 只读分析仍保持未知。

## 复现

从受测产品根目录运行，设 `probe_dir=docs/tasks/W035`，如单独放置脚本，请保留同目录的探针依赖。在受审的 W034 上验证修复前行为，在 W035 上复跑时另存结果。第一条命令检查端子组件，第二条按运行编号回读，任一合同不符时退出 1。

```sh
PYTHONPATH=.:tests/contracts python -B "$probe_dir/inspect_relations.py" > components.json
PYTHONPATH=.:tests/contracts python -B "$probe_dir/check_body.py" --jobs 2 > body-readback.json
```

三项读取反例保留原始替换文件，避免重绑时修复故意错误的 GDS 摘要。五项物理关系反例使用 W022 完整坐标声明并重新绑定。组件检查沿用 W014 的样本准备方式，仅用于解释保留下来的本地和外部事实。脚本输出用于核对八案，不能代替 W032 原脚本、混合反例、重放与导出检查。


## 合并版边界实测

实际主线 `814a1fd` 与 `11a3a48` 的树一致。使用 [check_boundaries.py](check_boundaries.py) 运行以下两组，见[原始读回与退出码](boundary-baseline.json)。

```sh
export PYTHONPATH=.:tests/contracts
python -B docs/tasks/W035/check_boundaries.py control
python -B docs/tasks/W035/check_boundaries.py mixed
```

- **C14 对照通过，退出 0。** 两个不同运行复用同一个 v0，均以 Stage 5 的 `RuleViolation` 关闭。逐次尝试导出均为 `RunNotExportable`，没有新增产物。每次封存、关闭、终结的同键重放都保持仓库不变。更换 body 文件后第三个运行复用原 head 触发 `BindingConflict`，拒绝操作没有改写原状态。这项结果仅证明 C14 的既有通路。
- **错轨与缺坐标混合反例未通过，退出 1。** 删除 BTAP_N 坐标声明并将外部声明改为 VDD。合并版未封存，保留输入审计，但只读回 `BodyTargetRailMismatch`。单独缺坐标的[既有测试](../../../tests/contracts/test_w023_publication.py)要求 `RequiredProjectionUnavailable`，定位到 `/coordinate_projection/layers/BTAP_N`。按 W035 方案，错轨不再独自阻止封存后，仍应由缺少坐标阻止封存，且必须能查到该原因。

修复后重跑以上两组及 `python -B docs/tasks/W035/check_boundaries.py wrong-rail`，三组都应退出 0。第三组对真正的错轨重复 C14 对照的复用、重放、导出和改绑检查。旧版不具备错轨封存条件，本轮未用 C14 的结果替代此组。

[首版八案脚本](https://github.com/LucianoHoult/Layauto/blob/d337eb3cd71c5d1b4e696ee9bc737058dcb27c96/docs/tasks/W035/check_body.py)在取得封存结果后还会核对审计引用、问题位置和实际阶段。按待复核方案，未接续、多义、类型错误不得声称已执行规则，错轨与包围不足要读回完整的十条规则及对应的 T04 或 T05 违规。新增判断用五组模拟记录做过正反检查。基线上的五案均未封存，须在修复后用实际运行验证该分支。此检查用于评估方案，不变更 W003 判据。


## 第二版复核准备

在 GitHub 分支核实 `36ffc62` 只新增[首轮复核](plan-review.md)。产品、测试和 pyproject.toml 的 Git 对象仍为 `fceab7d`、`d3cd123`、`b0051b7`。本次在该提交上仅修改文档和 PM 探针。实跑环境为 Linux、Python 3.12.14、PyYAML 6.0.4、pytest 9.2.0。

```sh
export PYTHONPATH=.:tests/contracts
python -B docs/tasks/W035/probe_scope.py
python -B -m pytest -p no:cacheprovider -q tests/contracts/test_w027_cases.py::test_rule_violations_retain_independently_measurable_shapes -k c15
python -B docs/tasks/W035/check_probe.py
python -B docs/tasks/W035/check_body.py --jobs 2
```

**R1、R3 复现。** [输入变换](probe_scope.py)使用 W027 正常样本的临时副本，移除可选缓存。各案只共享未改变的 W010 本地几何，query 和 body 经实际读取与归一化。见[六案原始读回](scope-baseline.json)。该脚本只采集 W014 组件现状，退出 0 不表示满足 W035。

| 变体 | 实际读回 |
| --- | --- |
| partial | 45.05 nm 右界触发指向 local_rail 的 BodyTargetRailMismatch |
| type、partial+type | 两案均只见匹配失败和类型错误，后者漏掉独立的本地错误 |
| claim+li | MN0 声明冲突排在 MP0 的本地类型错误之前，关闭直接取第一项会误报 |
| absent | 仅保留 LI，MN0.B 为 unknown，无错绑诊断 |
| orphan | 两条 B 端均 equal，仍报告 /shapes/6 未引用 tap 的匹配失败 |

**R2 实物对照。** C15 用例 1 项通过，另两个参数未选。它从 GDS 读取偏移 2096、1648 的两个图形，核实 −3 nm 余量、1 nm 门槛和 T05 单项违规，并从运行读回 Stage 5 失败。C15 叠加错轨须待 W035 实施后另验。

**R5 脚本复验。** [校验器自测](check_probe.py)只使用内存中的读取对象和输入文件副本。五案的模拟调用次数对照均通过。错轨和外部包围各拒绝九组变造审计，覆盖其余规则未执行、未判定、异常、额外违规、无观测、三处摘要不符和余量错误。两案还会拒绝漏调、重复调用及错版本。这些结果仅证明校验器能识别所列反例，不能证明产品已经封存这五案。

**八案复跑。** 使用第二版 [check_body.py](check_body.py) 在 `36ffc62` 的产品树运行，退出码 1。[本次读回](readback-v2-baseline.json)新增的 rule_calls 八案均为 0，均未到达规则检查。逐案剔除该新增字段后，八项记录与[原始读回](body-readback.json)完全一致。三项 Stage 1 拒绝符合合同，五项外部反例仍在 Stage 2 提前拒绝，其中错型主因仍有偏差。实际封存后的调用计数与物理观测须待产品实施后核验。

**复用范围。** R2 清单 389 项仍匹配。按相同受测源采用首轮独立复核的 W032、混合坐标、C14 和内部写盘反例，未重复这些探针、双解释器全量、构建或安装。产品、测试、依赖或绑定规则有变化时复跑受影响组合。R6 的内部资格问题由 [W036](../W036-export-eligibility.md) 另行验证。

## 二次复核接收与实施准备

[90d5a27](plan-review-v2.md) 相对 `2c6ff23` 仅新增独立复核报告，方案、产品、测试及配置未变。PM 接受方案放行结论。实施要求及交付位置以[任务卡](../W035-body-rejection-phase.md#实施交接)为准。两轮复核文档和送审方案保留原文。

**V2-01。** 在 `90d5a27` 用独立复核报告的方式，分别在错轨和包围不足的模拟审计中替换 T04、T08 的对象，其余字段不变。四次都误报通过。原校验器只验证了对象前缀。新版 [check_body.py](check_body.py) 先按关联中的本地 ID 查找 body 和 rail 的边界，再用 [W022 的独立读取器](../W022/review_probe.py) 核对源 GDS 图层、矩形、字节偏移和文件摘要。从同版快照查得唯一的本地记录、有效区域、物理节点及其分量后，逐项比对 T04、T05 和 T08 的完整对象序列。这个检查限于 W003 的 MN0、1 nm DBU 和已知图层。其读取实物文件的流程与移走输入后的复用测试分开运行。

```sh
sha256sum --quiet -c docs/tasks/W034/R2.sha256
export PYTHONPATH=.:tests/contracts
python -B docs/tasks/W035/check_probe.py
python -B docs/tasks/W035/check_objects.py
```

在 `90d5a27` 产品树加本次 PM 脚本，使用 Linux、Python 3.12.14 和 PyYAML 6.0.4。R2 的 389 项摘要匹配。[校验器自测](check_probe.py)的两个模拟规则案各拒绝 11 组变造记录，包括前述两种错配。三个模拟规划案仍要求零调用。

[正常实物对照](check_objects.py)从 W027 正常样本的临时副本捕获、发布、检查并关闭，读回 no_change。首次运行发现 BODY_N 的记录未列入 effective_by_record。修正脚本后通过 geometry.regions 的 owner_id 与物理图节点的 region_id 反查，原样审计通过。随后分别替换完整 T04 路径、只换外部段、替换 T08 节点和分量、只换分量。四份副本均被拒绝，仓库内原审计不变。未在此对照中执行 Stage 6。

本轮沿用相同产品树上的八案早拒、混合错误、C15 和 W032 修复前证据，未重复全量。V2-01 在 PM 探针中的漏检已修正，产品当前仍无法生成错轨和包围不足两案的封存后审计。实施后须在两个真实失败快照上各自复验，补齐首因消息和次因检查，由独立代码复核确认。此前不得将 V2-01 或 W035 标为验收通过。
