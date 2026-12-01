# W030 独立方案复核

**方案通过，可实施 A2–A5。** 复核基线为 `888442d07cf39b1c7f311cd9eaaecc7806bf07a6`，受审方案的 Git blob 为 `3cbf327e3bf89d55c0cb92b21c007177ae330285`。我在产品改动前按架构 §2.7、§10.6、§11.11 核对公开成功与验证失败入口、W003 配置及 W029 结果合同，并用 Python 标准库分别打开仓库中两份验证记录、清单、CDL 与 layout JSON。[实施方案](plan.md) · [任务卡](../W030-stage6-run-reports.md) · [架构](../../architecture.md#106-reportsvisualization-与-debug-artifacts)

| W029 磁盘记录 | 核验的报告摘录 | 取值位置 |
| --- | --- | --- |
| 正常，验证摘要 `47ecec8d…`、清单 `fcad687d…` | 版本 0，MN0 当前/目标为 5/5、MP0 为 7/7，ECO 链为空。六项本地通过，五项外部延期，验证为 `requires_review`。 | 版本取自快照，ECO 链取自 RunRecord。当前/目标对照须从绑定快照、目标或 PlanningAudit 获取，CDL 的实际读回值 5、7 可在 `cdl_semantics.details.fields` 核对。检查数由 `checks[].execution_status` 汇总，延期依据在各行 reason、policy 与 evidence_refs，结论取自 `aggregate_disposition`。 |
| 错 CDL，验证摘要 `61e8a8bf…`、清单 `4de0d73f…` | `output.cdl` 第 2 行第 23 列，`MN0.NFIN` 应为 5，实读 6。`cdl_semantics`、`fixture_oracle` 均失败，四项本地通过，五项延期。原验证为 `reject`，原 StageFailure 为 `6.validation / SELF_CONSISTENCY_VIOLATION`。 | 两个检查的 `localized_refs` 均指该位置，`cdl_semantics.details.expected/actual.value` 为 `5/6`，fixture 的对应 `comparisons` 行也记录两值。错 CDL 为 162 字节，实算 SHA-256 `ac5e972e…` 与清单和 `integrity` 匹配。 |

两个样本共享 `w029-demo`、RunRecord `476dc02b…`、快照 `1418526f…`、空链和策略 `eb72ecf8…`；两份清单的 URI 和字节摘要均不同。[正常验证](../W029/sample/normal.validation.json) · [错误验证](../W029/sample/wrong-cdl.validation.json)

- **来源绑定**：两条入口均先重开 Stage 5 的冻结引用与实际清单，核对 run ID、完整 RunRecord 和快照引用、有序链、清单 URI 和 SHA-256、所选策略的 SourceRef。失败入口还核对传入的 StageFailure 与这份验证记录相同。任一错配先定位再拒绝写入。复用旧快照的检查 run 与快照创建 run 可以不同，按完整引用判断。
- **报告事实**：一次捕获一份 W029 验证记录，两个渲染器共用事实。公开 API 只消费已有检查。读者应能由检查行追到证据和本次清单，分别看到本地 body、外部关联、实际规则、标注覆盖及候选、传播、变化的依据。命令与时间的来源、外部延期原因及运行终态的发布情况须可辨认。错误输入没有语义比较详情时，仍应保留 W029 给出的原始定位与原因。
- **发布与交接**：按清单目录、验证字节摘要和报告尝试区分最终路径，采用冻结配置中的文件名，逐份不可覆盖发布。写入失败保存具体文件、原因、原验证结论、成功文件字节数和摘要，并由 ReportingResult 记本次报告 `reject`。已有文件如作为重试成功，须逐字节核对。两份都写成以及写入失败均以回执为准。独立实物复核须比较两种格式、从磁盘复算摘要并另选串用记录或错误；本轮签核仅覆盖方案。
