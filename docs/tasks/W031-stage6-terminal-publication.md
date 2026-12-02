# W031　从仓库读回一次运行的最终结论

## 任务要求（PM）

**阶段为可执行。** 属于 M1 的 Stage 6，承接 [W027 关闭记录](W027-no-change-closure.md)、[W028 核心清单](W028-core-artifact-export.md)、[W029 验证记录](W029-artifact-readback-validation.md) 与 [W030 运行报告](W030-stage6-run-reports.md#pm3-integration)。执行分支为 `codex/w031-stage6-terminal-publication`。交付目标是使调用方在单进程仓库中凭 run id 读到唯一的终态结果，并能沿引用核实为何需要人工复核、为何拒绝，以及哪些文件或记录已经生成。

| 验收项 | 观测与对照 |
| --- | --- |
| A1　冻结哪些证据 | 用一组真实 W027–W030 输出列出 closure、RunRecord、最终快照、空 ECO 链、策略、manifest、ValidationResult、ReportingResult 和已有的 StageFailure，各自标明所有者和内容身份。对照 W006 已有的 pre-context 终态、旧 wire 与读者，给出兼容方案。终态发布归 PublicationRepository，pipeline 只编排公开入口。先复核方案。 |
| A2　正常收口 | 用 W003/W004 样本从实际输入走到公开的终态发布和读回。从同一 terminal pointer 读回不可变 PipelineResult 及配套证据。正常 no_change 样本为 terminal / requires_review，五项外部检查延期，两份报告写成，ECO 链为空，版图仍是原来的第 0 版。按冻结策略得出结论；“已结束”和“可用于生产”是两个独立字段。 |
| A3　失败收口 | 让错 CDL、缺 GDS、必需报告写入失败分别得到 terminal / reject。验证与报告各自的状态、原因和已有文件可读；两阶段都失败时同时保留两份原因。另核 Stage 4/5 失败关闭、RunRecord 冻结失败和核心导出失败。三者均为 reject，只引用实际存在的结果。冻结失败保留已完成的审计，导出失败保留原 RunRecord 和已发布快照。W006 输入失败路径及历史记录继续可读。逐项对照 W003 的失败样张。 |
| A4　绑定、原子发布与重试 | 同一清单的两次验证可能得到不同摘要，混用验证与报告回执应在发布前定位拒绝。也核错误 run、快照或 closure。复用仓库现有的单次原子切换，检查 phase、revision、执行模式及 lineage。终态只推进运行记录，记录当时 head 为 current 或 superseded；若收口前 head 已推进，仍可按原快照收口。覆盖发布前中断、切换后响应丢失、同键重放、同键不同请求、竞争及终态后再次写入。成功重放返回原引用；存储失败给出实际可见状态。 |
| A5　实物与阶段交接 | 给出一条从真实输入到 terminal 读回的复现命令，以及正常、验证失败、报告失败三份精简读回记录。一个样本保留“最终结论 → 检查 → 产物或位置”的完整实例。独立 reviewer 从读者入口核对，并换一组串用或发布中断场景。开发只跑新增及受影响检查、typing 和安装入口冒烟。交 PM 集成后，在实际合并版本集中运行 Python 3.10/3.12 各一次全量及 Stage 6 组合验证。 |

架构依据为 [§2.6](../architecture.md#26-stage-5可行性检查事务提交与派生刷新)、[§2.7](../architecture.md#27-stage-6artifact-export-与-validation) 和 [§11.13](../architecture.md#1113-pipelinepy)。使用现有 [成功与失败合同](W003/contracts.md)、[失败样张](W003/examples/failures.json) 和 [synthetic 验证策略](../../tests/fixtures/w003_m1/validation_policy.json)。从已冻结的字节和引用完成收口。收口直接使用本次已经生成的验证和报告，复核引用及摘要；同键重试先取回原结果。要求最新版本的消费须与当时的仓库 head 原子核对；本样本的处置范围为 requires_review 或 reject。后续 M1 总体验收还须对照路线图清点覆盖及未决项。[验证分工](../collaboration/rules.md#verification-reuse)

已有入口见 [pipeline](../../layauto_v2/pipeline.py)、[仓库的 read_terminal 和 finalize_precontext_failure](../../layauto_v2/repository/publication.py)、[W030 的同清单正反对照](W030/pm_same_manifest.py)。W006 的 PipelineResult 已用于输入失败，必须兼容已有调用方与旧记录。

## 执行指令

> 按 A1–A5 实现 W031。先用实际正常和失败记录说明“何时算结束、原因归哪一步、能查到哪些实物”，复核既有仓库协议与 W006 兼容性。接通公开发布和读回入口，用正常、错 CDL、缺件和报告失败验证策略汇总，用混用回执和中断验证原子性。保存复现命令、读回实物、受测提交与独立复核，推回执行分支交 PM。双版本全量由 PM 在 Stage 6 合并版运行。

## 执行交付

实施前核过 W030 两组记录的内容身份。实现后从公开入口读回九次运行。正常样本为 `terminal / requires_review`，验证、报告及更早阶段失败的八个样本均为 `terminal / reject`。调用方可从同一指针追到相应快照、运行记录、已完成的阶段证据和各自的失败原因。[方案与来源](W031/plan.md) · [方案独立复核](W031/plan-review.md) · [实际读回](W031/sample/)

同一清单的两次验证和报告混用会在发布前被拒绝；中断、并发和重放验证只观察到一个完整终态。受测产品、复跑命令、工程检查和独立复核已交 PM，双版本全量及 Stage 6 合并版组合验证由 PM 执行。[交接及复跑](W031/handoff.md) · [实现独立复核](W031/code-review.md)
