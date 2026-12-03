# W031 实施前方案

起点为 `f3aa67a0c253c19b1b72d937f7b45dee653a01fd`。A1 读取 W030 签入的同一运行 `w030-demo` 的两组实物，分别复算字节长度与 SHA-256。下表列出摘要前八位，完整摘要可在两份回执、验证记录及来源索引中核对。索引里的 `terminal_published=false` 是当时的真实状态。下列终态是根据已冻结证据推导的预期，A5 另存本轮实际发布后的读回。[来源索引](../W030/sample/cases.json) · [任务卡](../W031-stage6-terminal-publication.md)

## 两份记录怎样得出结论

| 依据 | 所有者及读取位置 | 正常 / 错 CDL |
| --- | --- | --- |
| 关闭与运行 | W027 仓库记录 `records/closure.json` 的 `run_record_ref` 指向 `records/run_record.json`；RunRecord 的 `status`、`binding`、`ordered_commit_ids` | 同一 closure 6c4b6e7a，RunRecord 9f540f22，均为 no_change，空 ECO 链 |
| 版图与审计 | W023 已发布的 snapshot、StateHead、初始化事件；W027 RunRecord 绑定的 planning/rule audit；引用在索引的 `source_files` | 同一 v0 快照 613e3a29，head 3002e690，planning c307a66a，rule f8423f80 |
| 聚合规则 | 输入 checkpoint 捕获的 `policies.validation_policy`，来源由 site 的 `validation_policy_ref` 与快照的来源摘要核实；导出要求由同次捕获的 export_policy 给出 | 两例策略均为 eb72ecf8，导出策略 0077a28d；六项本地检查、两份报告为必需，五项外部延期，生产准入为 false |
| 核心产物 | W028 两个 `manifest.json` 的原始字节，`objects` 含 URI、长度和 SHA-256 | 完整清单分别为 273e7a33 / 8bebd393；其中 CDL 均 162 字节，字节摘要为 54bc42aa / ac5e972e |
| 验证 | W029 两份 `*.validation.json` 的 `checks`、`aggregate_disposition`、`stage_failure` | d6d4a57c 有 6 pass、5 deferred，requires_review。62fa7e43 有 4 pass、2 fail、5 deferred，reject |
| 报告 | W030 两份 `*.reporting.json` 的 `validation_sha256`、`validation_failure`、`execution_status` 和按 role 的 `reports` | deb28917 / 0940d765 各自绑定前一行验证；均 pass。人读/机读分别 15648/72129 字节与 16876/69601 字节，各自有 URI 和实际 SHA-256 |
| 失败原因 | W029 原 `stage_failure` 连同 `localized_refs`、`completed_refs`；W030 回执的 `validation_failure` 承接原值，自己的 `stage_failure` 只记录报告错误 | 正常无失败。错 CDL 为 6.validation / SELF_CONSISTENCY_VIOLATION，报告无写入错误 |

正常运行完成两份报告后，五项外部延期仍在，策略给出 **terminal / requires_review**。错 CDL 的 `cdl_semantics.details.expected.value` 为 5，`actual.value` 为 6，`localized_refs` 指向该次导出的 `wrong-cdl/output.cdl:2:23`。同一验证的 fixture_oracle 也失败；两份报告写成后，必需检查失败仍给出 **terminal / reject**。两例各自只在仓库安装该 run 的 terminal pointer 后算结束。[正常验证](../W030/sample/normal.validation.json) · [正常回执](../W030/sample/normal.reporting.json) · [错误验证](../W030/sample/wrong-cdl.validation.json) · [错误回执](../W030/sample/wrong-cdl.reporting.json)

同一正常验证还有一份实际写入失败回执 4cec294a。人读报告写成，机读报告目的路径被占用，`6.reporting / REQUIRED_REPORT_WRITE_FAILED` 使本次交付 reject。若验证已失败且报告也失败，两条原因分别留在对应记录里，成功交付的兄弟文件仍可查。[写入回执](../W030/sample/write-failure.reporting.json) · [同清单的先后两次验证及报告对照](../W030/pm03-integration.json)

## 发布与读回

1. Pipeline 接收同次导出的清单、本次 ValidationResult 和 ReportingResult，把生产者的不可变表示连同原始绑定传给 PublicationRepository。W031 复用中立记录、现有 codec、已捕获策略和仓库原子发布协议。事实来自冻结字节，收口无需重导出、重跑验证或重写报告。legacy 调试输出只描述可变求解过程，不能作为上述证据源。
2. 以仓库 attempt 所选的 closure→RunRecord→sealed context/head/snapshot 和完整有序链为准。核对每一份的 run、RunRecord、快照、链、清单 URI 与内容摘要、完整策略 SourceRef（含定位字段），以及报告的验证处置与原验证失败。另比对 `sha256(validation.to_bytes()) == reporting.validation_sha256`。同一清单可以先通过后因 GDS 丢失报错，单独比较清单摘要或检查名称无法辨别两次结果。收到不匹配的依据时返回带字段位置的冲突，发布前仓库代次及指针不变。
3. 以已经捕获的 synthetic 策略和这次验证、报告的冻结结论汇总；阶段结论、已写文件及原失败各自可查。stage5_closed 的失败直接消费 Stage5RecordClosure 或 Stage5FreezeFailureClosure。前者保留原 failure RunRecord、stable snapshot 和失败引用；后者保留 freeze/original failure（如有）及 completed 审计。W028 核心导出失败保留关闭与快照，并封存原 ExportError 的阶段、代码、位置、原因及已有 refs。只链接实际生成的结果。缺 GDS 发生在完整清单发布后，保留清单、验证读取 error 和报告。
4. 终态通过 run_id→attempt.terminal_ref→不可变 PipelineResult 读取；从该结果解析仓库保存的阶段证据和上游引用，沿清单与报告 URI、大小和摘要定位文件。Repository 对同一 operation/run/key 的请求先核 canonical digest 并重放，先于 phase、revision 及可变文件系统检查。摘要覆盖本次 closure、版本和所有请求证据。同键异请求冲突。新请求验证 mode、lineage、revision 和 phase，在同一次根切换写齐证据、结果、attempt 的终态指针以及 replay；只提升 attempt revision，head 保持原值。冻结 head 已推进时，按原快照发布并记录 superseded。需要 latest 的读者在同一个锁定根内重新比较，普通读者始终能取回原终态。
5. W006 的输入失败继续用 finalize_precontext_failure；原 PipelineResult 构造参数、`isinstance` 用法、固定字段 wire、旧 terminal attempt、旧内容引用的字节身份及解码均应保留。Stage 6 结果与带封存 context/closure 的 terminal attempt 用可区分的新表示，读者沿原 read_terminal 入口处理两类。用基线生成的原 wire 逐字节解码、重编码并比较旧引用，同时走真实输入失败路径验证。
6. 用 before_switch、after_switch、并发读写、相同/不同请求和终态后新写入检验全有或全无。在切换前读者只见旧根；切换后响应丢失时先观察可见状态，重放得到原引用。存储异常报告已见到的指针/引用；进程内不推断断电恢复。[现有原子发布](../../../layauto_v2/repository/publication.py) · [架构](../../architecture.md#27-stage-6artifact-export-与-validation)

## 交付验证

从 W003/W004 真实输入走公开接口；保存正常、验证失败、报告写入失败的终态读回和一条从 reject 到检查到具体文件位置的链。逐项覆盖 W003 的 pre_context、sealed_no_publication（Stage 4 及 Stage 5）、run_record_freeze、export_failure、check_fail、check_error、reporting_failure、terminal_storage_failure。由独立 reviewer 核计划，实施后从公开读者另选串用或中断反例。开发记录新增与受影响检查、typing、干净安装冒烟及受测源。Stage 6 合并版本的 Python 3.10/3.12 各一次全量与组合验收由 PM 执行。[失败合同与样张](../W003/contracts.md) · [验证分工](../../collaboration/rules.md#verification-reuse)
