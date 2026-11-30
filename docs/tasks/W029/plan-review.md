# W029 实施前独立复核

首次审查基线为 `b05f4f07bd7901023084f6c22887afeb5340c9ba`，方案提交为 `160dd8f9bd9fdbc274b4edba52f7f8f346f6a331`。审查时该提交相对基线仅新增方案。[方案](plan.md) · [W003 合同](../W003/contracts.md) · [架构 §10.5](../../architecture.md#105-validation-model)

- 从 W028 的 first 目录读取 1,359 字节的 manifest.json，独立执行 `sha256sum docs/tasks/W028/sample/outputs/*/*/*/*`，四份文件实际摘要与方案相同。用 Python 标准库按 GDS 记录长度读取到 40 条 XY，M1 的 (9,0) 下方线端在输出文件偏移 2178 处开始，五个点为 (0,48)、(45,48)、(45,58)、(0,58)、(0,48)。layout.json 中对应源记录在 source.gds 偏移 2352，M1 (2,2) 的片段面积为 (45−32)×(58−48) = 130 DBU²。[原清单与实物](../W028/sample/outputs/w028-demo/98560efaeb1c4c882b9abe8be6980e75fa21669d78a821271f0799a676e05edb/first/manifest.json)
- 关闭本次 run 的 RunRecord 和 creator run 的快照有各自 owner。建议的准入对照包含本次 closure、record、context/checkpoint、head 与 manifest，引入同快照双运行及错误 run/manifest 对照。GDS 的两个 REAL8 与精确坐标比对、CDL 重新解析、JSON 完整 state 与本次 linkage 分别有独立来源。
- 五个外部工具项目可由冻结策略逐项核对。W003 的四个 OD 见证有 fragment/归属语义，正式十项规则从 RunRecord.rule_ref 读取。前置失败、有效发布后单件失败和后续报告的界限与任务合同一致。[冻结样本策略](../../../tests/fixtures/w003_m1/validation_policy.json)

### PR-01　fixture 检查须消费实际产物

首版方案只将 fixture 对照快照。若已发布 CDL 的 MN0.NFIN 改为 6，快照与手写 fixture 仍同为 5，单项可能给出错误的 golden 匹配结果。依照 §10.5 golden regression，fixture 检查须读取实际输出的解析观测并定位受影响的 fixture 期望，保留其它可完成部分。实物或期望缺失使比较无法完成时，要披露局部覆盖及原因。独立快照自洽与 W027 审计照常执行。

**复核结论。** 已核对修订 `c5b5af4b656fe09f4ce9ac85f65950dbbd87211d` 的方案 blob `3da18c849ed8e659de0615819fbe128c2b04bf5e`。fixture_oracle 读取受检三件实物的同批字节并与独立 golden 比较，保存各自可实施的对照；反例对 snapshot 与 fixture 的 NFIN 差异都有覆盖。PR-01 在方案阶段关闭，可以开发。实现阶段另从产物复核上述两条比较。
