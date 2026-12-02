# W030 实施前方案与两段样张

起点 `888442d07cf39b1c7f311cd9eaaecc7806bf07a6`。以下数值来自 W029 已签入的两次导出和验证。另在同一源码运行 W029 的 example.py，从新目录复得相同的检查结论。运行位置及本地检查耗时会影响新记录的摘要。

**正常。** INV_M1_SYNTH 的 MN0 当前／目标 FIN 为 5/5，MP0 为 7/7。版本 0，no_change，ECO 链为空。本地 6 项通过，外部 5 项按策略延期，仍需人工复核（requires_review）。[正常 ValidationResult](../W029/sample/normal.validation.json)

**错误 CDL。** MN0.NFIN 期望 5，实读 6，位置为 wrong-cdl/output.cdl 第 2 行第 23 列。该文件有 162 字节，磁盘摘要和清单一致。cdl_semantics 和 fixture_oracle 失败，另有 4 项本地通过、5 项延期；验证结论 reject，保留原 6.validation / SELF_CONSISTENCY_VIOLATION。[错误 ValidationResult](../W029/sample/wrong-cdl.validation.json)

| 报告值 | 冻结来源及查找位置 |
| --- | --- |
| 运行、版本、无修改、空链 | RunRecord 的 status、binding、final_snapshot_ref 和 ordered_commit_ids；snapshot.version 与初始化事件 |
| 两器件当前、目标 FIN | 最终 snapshot.state.current、独立 BaselineTarget 和 PlanningAudit 的器件观察；正常 cdl_semantics.details.fields 是输出实读的佐证 |
| 输入、候选、传播、变化、覆盖、body 范围 | 检查运行的 checkpoint、acquisition tool、RunRecord 引用的 planning/rule audit、snapshot.state 中的 annotation、terminals、body、connectivity；无 ECO 时按空链披露变化 |
| 三件核心文件 | 各自 ArtifactManifest.objects 中的类型、URI、size_bytes、actual_byte_sha256 |
| 6/5 或 4/2/5、原因、结论和错误位置 | 同一 ValidationResult.checks 的 execution_status、reason、localized_refs、details 与 aggregate_disposition。错误字段取 cdl_semantics.details.expected.value/actual.value，fixture_oracle.details.comparisons 中的 expected/output.cdl 给出第二处证据。原错误取 stage_failure |
| 时间、命令与生产范围 | 各检查自身的 runtime_ms、return_code，冻结工具记录与 manifest。无记录的生成时间明确披露；延期义务来自 validation_policy |
| 报告交付 | ReportingResult 分文件记录写入状态、URI、实际长度与 SHA-256 或失败原因及 StageFailure。此次运行终态由后续节点发布 |

正常和错误 ValidationResult 的 SHA-256 分别始于 47ecec8d、61e8a8bf，manifest 的磁盘摘要分别始于 fcad687d、4de0d73f。两组共用 RunRecord（476dc02b）、快照（1418526f）、空链和策略（eb72ecf8）。

公开的成功和验证失败入口均接收本次 run id、manifest URI、已有的 W029 ValidationResult 和报告尝试 ID。失败入口另核对原 StageFailure。先通过已有 open_validation 读取关闭记录及清单，再对照完整 run、record、snapshot、链、清单 URI、清单实际字节摘要与捕获策略的完整身份。串用在任何写入前返回带字段位置的错误。一次取得的验证记录同时供应机读和人读视图，两份报告共用事实模型。

从已捕获配置取两份报告的文件名及必需义务。沿用 W028 的目录描述符与先暂存、核字节、再独占链接的单文件发布；报告目录按导出、ValidationResult 字节摘要及报告尝试隔离。可读取的兄弟文件保留，部分失败具有独立报告阶段原因与 reject 结论。报告正文不预告写入结果。失败前后的 RunRecord、快照、清单和 ValidationResult 可逐字核对。既有 export.reports 是占位模块，reporting.analysis 服务单 cell 视图，legacy CSP 调试报告消费可变求解过程；本次复用已冻结的中立记录和磁盘发布实现。

实跑正常、错 CDL、两次导出串用和单件写入失败，留下产物、命令和逐项对照。独立 reviewer 从磁盘核对两种视图并追加不同反例；开发运行影响范围、typing、构建及干净安装入口检查。双解释器全量归 Stage 6 终态集成。[任务要求](../W030-stage6-run-reports.md)
