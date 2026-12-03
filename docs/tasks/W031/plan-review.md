# W031 独立方案复核

**通过，可以实施 A2–A5。** 产品基线为 `f3aa67a0c253c19b1b72d937f7b45dee653a01fd`。受审方案的 SHA-256 为 `93cec651be98c5654270c1336a8562a5a107935610beaf2b9cfe9dfd0520a350`。本次签核覆盖实施方案。产品读回、竞争与故障注入须在实现后实测。[实施方案](plan.md) · [任务卡](../W031-stage6-terminal-publication.md)

独立用标准库打开 W030 实物，对两份原始验证计算 SHA-256，逐份比对报告回执的 `validation_sha256`。从验证记录的 `manifest_ref` 打开清单并核原字节摘要；从回执的 `reports` 打开四份报告并核字节数和 SHA-256。共享的 closure、RunRecord、快照和验证策略实际摘要依次以 6c4b6e7a、9f540f22、613e3a29、eb72ecf8 开头。[原始样本](../W030/sample/)

| 实际记录 | 验证依据 | 报告及预期终态 |
| --- | --- | --- |
| 正常 | 6 项 pass、5 项 deferred，验证为 requires_review | 两份写成，冻结策略要求人工复核。安装 terminal pointer 后得到 terminal / requires_review |
| 错 CDL | 4 项 pass、2 项 fail、5 项 deferred；两个失败检查均定位到 output.cdl 第 2 行第 23 列。cdl_semantics 的 expected.value/actual.value 为 5/6 | 两份写成。必需验证失败给出 terminal / reject，读者仍能追到原验证失败与 CDL |

阶段依据与最终结论分开保存；错 CDL、缺 GDS 与报告写失败分别对应检查违反、读取错误和必需文件错误。RunRecord 冻结失败保留已完成审计，前序 Stage 4/5 原因若已生成也应可查。Stage 6 的失败继续引用各阶段已经产生的对象。此设计与 W003 失败样张及架构 §2.6–2.7 相符。[W003 合同](../W003/contracts.md) · [架构](../../architecture.md#27-stage-6artifact-export-与-validation)

实现复核将集中在三个边界：

- 新终态使用同一根安装内容、run pointer、重放引用。首发校验 phase/revision/mode/lineage；重放须用原请求身份，允许在文件丢失或 head 已变化后读回。消费时需要最新快照的入口在一个锁定根内比较 live head。
- 完整 SourceRef、RunRecord、跨创建运行的快照、空 ECO 链、清单 URI/摘要、原失败与验证字节摘要均参与绑定判断。将另测同一清单且处置相同的两次验证，或切换时重入竞争，避免仅按处置或清单识别回执。
- W006 原构造器、旧 wire 和旧内容地址保持可读。Repository 保持中立 DTO 边界，继续满足现有依赖检查。此次实现只承诺单进程可见性；PM 在合并版本核双解释器全量。[W006 codec](../../../layauto_v2/domain/publication_codec.py) · [既有仓库协议](../../../layauto_v2/repository/publication.py)
