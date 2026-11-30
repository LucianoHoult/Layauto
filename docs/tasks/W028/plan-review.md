# W028 实施前独立复核

在基线 `25e44619602de6313904cb25cef6b41e7a341467` 审阅 [执行方案](plan.md)（Git blob `78d21d5239381ac81ac8a716438ca37d6f44a042`）、[来源读回脚本](source_readback.py)、任务卡 A1–A5、W003 合同及架构 §2.7、§10.1–10.2。此时 W028 尚未改动产品代码。结论为同意实施。

1. **关闭记录决定版本。** W027 的 `Stage5RunRecord.binding` 允许本次 run 的 context 指向原 run 的 head 和 snapshot。新运行要使用自己 checkpoint 绑定的策略、自己的 run ID 和原始 snapshot ref。`sealed_no_publication` 也可能带同类型稳定快照和空链，因此必须检查 closure 类型和 RunRecord 状态。读回示例从 `attempt.closure_ref` 追溯这条链，含正常与 C14 两种关闭。开放和冻结失败在本阶段均无正常导出入口。[仓库关闭校验](../../../layauto_v2/repository/publication.py) · [W027 类型合同](../../../layauto_v2/domain/publication.py)
2. **文件各有事实来源。** GDS 使用 `geometry.records` 的带身份原图，核对每个 element/layer/datatype、两套坐标单位和输出范围，分别处理坐标整除和 REAL8 单位表示。CDL 的引脚、模型、有序端子及所有参数来自 `state.current`，对应保真字段保留源 token 和原 lexeme。JSON 须完整传输已提交 state 并保留精确数；`layers[*].policy`、`checks` 和本次同快照的 T09 审计可解释生命周期。`body` 和其来源继续单列。[冻结各 owner 的实现](../../../layauto_v2/state/snapshot.py) · [已绑定配置及策略的生产者](../../../layauto_v2/importers/reader.py)
3. **清单的唯一可见时刻。** 使用 site 父目录下的策略路径和不可覆写的同目录硬链接合理。应以各临时文件写完、关闭并读回后的实际长度及 SHA-256 发布文件身份，三份对象成功链接后才链接清单。文件占位、路径冲突、短写或异常必须保留旧对象；失败后允许版本目录留下孤立对象。当前方案的保证限于支持原子硬链接的本地文件系统，无掉电持久性。[导出策略](../../../tests/fixtures/w003_m1/export_policy.json)
4. **验证依据。** 原样本 M1 的末格 (2,2) 可按 `(45−32)×(58−48)` 独立算出 130 DBU²。若在正常成功样例中展示两个不同 LI 原图的同格引用，可在捕获前明确声明 LI 横向格宽为 160 DBU 并重绑；原 W022 样本格宽为 20 DBU。交接时记录这个测试配置，沿用原始 GDS、CDL 和 M1 格轴，复用运行采用与首个运行相同的配置。实施后另做一次独立实物读回和失败对照。[W022 坐标样本](../W022/layer-discretization.synthetic.yaml)
