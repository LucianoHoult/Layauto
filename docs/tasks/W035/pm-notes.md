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

从受测产品根目录运行，设 `probe_dir=docs/tasks/W035`，如单独放置脚本，需同时保留同目录下的 `body-components.json`。在受审的 W034 上验证修复前行为，在 W035 上复跑时另存结果。第一条命令检查端子组件，第二条按运行编号回读，任一合同不符时退出 1。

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

[八案脚本](check_body.py)在取得封存结果后还会核对审计引用、问题位置和实际阶段。按待复核方案，未接续、多义、类型错误不得声称已执行规则，错轨与包围不足要读回完整的十条规则及对应的 T04 或 T05 违规。新增判断用五组模拟记录做过正反检查。基线上的五案均未封存，须在修复后用实际运行验证该分支。此检查用于评估方案，不变更 W003 判据。
