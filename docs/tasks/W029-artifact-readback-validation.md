# W029 回读已发布的三份文件，记录 Stage 6 验证结果

## 任务要求（PM）

**阶段为可执行。** W028 已在 [main 合并版完成组合验证](W028-core-artifact-export.md#pm2-integration)。执行分支为 `codex/w029-artifact-readback-validation`。 目标是让调用者能回答“清单里的文件拿得到吗，实际文件忠于哪一版，哪些检查真正做过”。范围为当前 synthetic 单 cell 的成功无修改路径。正式报告和 terminal 在验证结果之后接入。[W028 文件与清单](W028-core-artifact-export.md) · [架构 §2.7](../architecture.md#27-stage-6artifact-export-与-validation) · [§10.5 验证模型](../architecture.md#105-validation-model)

| 验收项 | 可观察结果 |
| --- | --- |
| A1 输入及依据 | 先从 W027 成功关闭记录和 W028 对应的磁盘清单列出 run、final snapshot、空 ECO 链、manifest 与策略、可用 fixture 预期的来源，独立复核方案。缺少完整已发布清单或收到失败关闭时返回相应前置失败。不同运行复用同一快照时仍核对本次 RunRecord 和清单。 |
| A2 三份真实文件 | 从清单列出的 URI 读取文件，核对长度与实际字节摘要，再从内容独立解读。GDS 比较 top、两个单位、按单位还原的精确几何、层和 datatype、原图重数；CDL 比较引脚、D/G/S/B、模型及全部参数；JSON 对照受检快照的组件、来源、引用、占用和本次运行关联。复用项目已有可靠 reader 或算子，不调用导出编码器重造一份“预期”。 |
| A3 验证结果 | 按现有 fixture 策略和记录合同实现 ValidationResult 与逐项 CheckResult。覆盖三项文件回读、fixture_oracle、audit_readiness 和 all_mandatory_toy_rules。最后一项读取同一受检版的 W027 正式规则审计。区分 execution_status、coverage、finding_severity、policy_disposition，保存来源、位置、原因及耗时。按冻结策略逐项列出 deferred 的外部工具，正常 synthetic 样本汇总为 requires_review。human_report、machine_report 的实际生成和失败归后续 ReportingResult。 |
| A4 正反对照 | 正常例独立查回 40 条本地原图、M1 线端、FIN 5/7 与 M1 末格 130 DBU²，再用 1/3 nm 输出证明物理坐标相等。分别验证文件缺失或摘要不符、可解析但几何/CDL/JSON 语义不符、错误 run/manifest 的拒绝或失败。把完整性与内容比较分别走通，例如在受控测试写入端生成与错误内容摘要一致的一组文件。核实可独立完成的其他检查、局部原因及仓库只读性。 |
| A5 交付 | 提供公开调用、可直接读的正常和失败记录、执行时间、受测版本及命令。开发跑新增和受影响测试、typing、必要的安装入口 smoke，交独立 reviewer 从实物复核至少一项匹配与一项不匹配，修正后定向复验，推回执行分支。双解释器全量留到 Stage 6 集成节点。 |

按[当前验证策略](../../tests/fixtures/w003_m1/validation_policy.json)、[W003 成功及失败合同](W003/contracts.md)及[既有预期记录](W003/examples/records.json)区分各类结果。fixture 预期只作独立对照，其中 expected/layout.json 仅覆盖部分占用样张。文件语义不一致与无法完成解析分别保留 fail / error；已发布的有效清单和其后某件文件的读取失败需能区分。W029 交付点为可读取、可追溯的验证结果，M1 最终验收仍需报告、终态和阶段组合验证。[验证分工](../collaboration/rules.md#verification-reuse)

## 执行指令

> 在 PM 派发的 `codex/w029-artifact-readback-validation` 分支按 A1–A5 实施。从 W028 的实际清单读 GDS、CDL 和 JSON，对照同次运行所选快照与 fixture 预期。让一个正常样本和一个“文件摘要正确、内容却与快照不符”的对照经过同一验证入口，逐项给出可定位的结果。先独立复核方案，再实现并复核，提交实物证据和完整 SHA，交 PM 验收。

## 执行交付

公开入口从磁盘清单核三件实物，并出具 11 项检查记录。正常样本为 requires_review。摘要正确的 CDL 反例在第 2 行第 23 列定位到 MN0.NFIN 的 5→6，汇总为 reject。开发和独立复核证据已备 PM 验收。[逐项依据](W029/plan.md) · [公开调用、样本与受测版本](W029/handoff.md) · [独立复核](W029/code-review.md)
