# W030　把一次运行的验证结果写成人读和机读报告

## 任务要求（PM）

**阶段为可执行。** 本项接续 [W029 实物回读](W029-artifact-readback-validation.md#pm3-integration)，属于 M1 的 Stage 6。执行分支为 `codex/w030-stage6-run-reports`。目标是从同一次运行的冻结记录生成配置指定的 `report.md`、`report.json` 和可读取的 `ReportingResult`。读者应能看明白这次为什么无需修改、实际检查了什么、哪一项要求人工处理，以及从哪里核实。下一节点负责汇总并发布运行终态。

格式和信息来源见[人读预期样张](W003/examples/report.expected.md)、[机读预期样张](W003/examples/report.expected.json)、[成功与失败合同](W003/contracts.md)、[样本输出配置](../../tests/fixtures/w003_m1/site_config.yaml)及[冻结验证策略](../../tests/fixtures/w003_m1/validation_policy.json)。架构依据为[§2.7](../architecture.md#27-stage-6artifact-export-与-validation)、[§10.6](../architecture.md#106-reportsvisualization-与-debug-artifacts)及[§11.11](../architecture.md#1111-export)。

| 验收项 | 用户能看到的结果及验证方法 |
| --- | --- |
| A1 来源与绑定 | 先用 W029 的正常、错误 CDL 两组真实输出列出报告字段、来源和一段预期展示。两者可共享 run、快照和空 ECO 链；报告仍须核对本次 RunRecord、清单的 URI 与实际摘要、ValidationResult 及策略身份。把其中一组的验证结果配给另一组清单，应定位并拒绝。报告直接消费 W029 已生成的检查记录；同一次运行写两份报告只读取一份验证结果。先独立复核方案。 |
| A2 正常报告 | 实际生成并重新打开两个文件。从报告查回输入及依据、两器件当前与目标 FIN 5/7、版本 0、无修改及空 ECO 链、规则和标注覆盖、本地 body 与外部关联范围、三件核心产物的 URI/摘要。展示六项本地通过、五项外部延期及原因，说明为什么验证结论是 requires_review。两份报告用同一组事实，提供可回查引用。候选、传播、变化、命令、时间等按实际发生情况及来源填写。 |
| A3 验证失败也能出报告 | 通过对应的失败报告入口，对摘要正确但 MN0.NFIN 实为 6 的 CDL 生成两份报告。定位应到 output.cdl 第 2 行第 23 列，期望 5、实读 6；保留两项失败、四项本地通过、五项延期和原 StageFailure。报告须能同时表达“文件已写成”与“本次验证 reject”。 |
| A4 写报告失败 | 在一次本可正常出报告的运行中，让一份必需报告写入失败。ReportingResult 和关联的 StageFailure 要能说明哪份失败、原因、已有可读取的文件、原验证结论及本项 reject。复核之前的 ValidationResult、Manifest、RunRecord 和快照保持一致。报告引用及实际文件的长度、摘要可从磁盘复算，已发布的文件可继续读取。 |
| A5 实物与交接 | 提供正常与验证失败各一套可下载的人读、机读报告，以及一份写入失败记录、复现命令和产品提交。独立 reviewer 从磁盘对读两份报告，并换一种错误或串用记录验证来源绑定。开发与补修只跑新增及受影响检查、typing、公开安装入口 smoke。双解释器全量在 Stage 6 终态集成时进行。 |

本次覆盖已有 W029 结果的 synthetic 无修改路径，包括其验证失败及报告写入失败。尚未到 W029 的诊断报告路径记入后续 M1 失败场景核验；运行终态发布、真实 EDA 和可选可视化各有后续归属。报告对终态只陈述已经发布的事实。文件名及报告义务已有配置，先调查可复用的只读记录、文件写入与报告实现。需要改变现有对外合同的选择应附样例交 PM。[验证分工](../collaboration/rules.md#verification-reuse)

## 执行指令

> 在原分支按 A1–A5 开发 W030。先展示正常报告的一段和错误 CDL 的一段，标出每个值来自哪份冻结记录，完成独立方案复核。再实现报告生成与 ReportingResult，用同一公开流程跑正常、错 CDL、两组输入串用和一份必需报告写入失败。保存实际报告、逐项对照和复现命令。独立复核通过后推回执行分支，交 PM 验收。

## 执行交接

A1 的两段实物样张和字段来源已在开发前提交独立复核。成功与验证失败各有公开报告入口，均绑定同一份 W029 验证结果。四种实际调用、两套报告、部分写入回执及逐项验证归入交接材料，供 PM 验收。[实施前方案](W030/plan.md) · [方案复核](W030/plan-review.md) · [实物与复现命令](W030/handoff.md) · [独立实物复核](W030/code-review.md)
