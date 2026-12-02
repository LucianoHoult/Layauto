# W030 实现独立复核

## 初次发现与复验依据

| 编号 | 首次观测 | 复验方法 |
| --- | --- | --- |
| IR-01 | 首轮人读和机读报告均缺架构 §10.6 要求的输入 GDS 包围框。对 40 个本地图形实算为 `[0, 0, 160, 200]` 源 tick。首版补修把已解码的 `Fraction` 再当成映射读取，独立调用 `report_failure` 在 `metres['exact']` 抛出 `ValueError`。 | 用标准库从实际 source.gds 解析每条 XY 记录的有符号整数与 UNITS 的 REAL8，核对两种报告中的包围框、范围、精确单位和快照引用。另走真正的 GDS 缺失验证失败入口。 |
| IR-02 | 首轮 `cases.json` 把四个 normalized query cache 的本机绝对路径当成 fixture 定位。`FIXTURE / source.uri` 被绝对路径覆盖，内容比较变成文件自比，换机器无法按此映射复核输入。 | 保留原采集 URI 作为记录身份；检查每项映射均指向仓库 fixture 或交接样本中的相对路径，再逐项读取所有捕获文件并核对长度和 SHA-256。 |

## 审查版本与范围

受审区间为 `888442d07cf39b1c7f311cd9eaaecc7806bf07a6..8775dd899e02bc644442f41b3550150e96802466`，包源码树为 `ba593a097a9e2f0bcaedcb655f5b1f2cc8550af0`。我核对了两个 pipeline 入口、绑定、公共事实、Markdown 渲染、单文件发布及重试、ReportingResult 编解码、执行示例和回归测试。`git diff --check` 对上述区间通过。两个入口在写文件前对照实际 marker 的 URI 和字节摘要以及捕获的策略引用；失败入口另核原 StageFailure。渲染只使用已提供的验证记录，写入成功与失败按文件留证。

复验使用仓库根目录和 CPython 3.12.14。下列两个命令分别检验磁盘交付和公开 API，输出可与[复验记录](review-results.json)逐项比较。

```sh
PYTHONPATH=. python -B docs/tasks/W030/review_probe.py docs/tasks/W030/sample
PYTHONPATH=.:tests/contracts python -B docs/tasks/W030/review_probe.py --public
```

独立反例先让 W028 正常发布一套文件，再移开输出 GDS。W029 `geometry_readback` 报无法读取，汇总有 2 项 error、4 项 pass、5 项 deferred。原故障是 `6.validation / REQUIRED_READER_ERROR`。没有期望/实读对的检查也能从 `report_failure` 写成两个文件，报告保留缺失 GDS 的 URI。在这份冻结验证上另把 `policy_ref.field` 指向 `/deferred/0`，其余 URI、策略 SHA-256 和清单身份全部保留。入口拒绝并定位 `/validation/policy_ref`，该报告尝试目录没有产生。探针还核对了仓库根记录前后相同。[独立探针](review_probe.py)

## 最终实物与结论

**IR-01、IR-02 均已关闭。独立复核通过，可交 PM 验收。** 最终磁盘样本由提交 `8775dd8` 的归档 wheel 生成，我复算该 wheel 的 SHA-256 为 `d44da0f68462092f10486e26d98fc6abb96e15a51df84764aaf0914431ab9601`。直接打开两套报告，逐格对照 11 行验证的状态、覆盖、严重度、结论、耗时、返回码和原因，并把 JSON 中整份 validation 与原 W029 记录对比。三件核心产物和各份已写报告的实际长度和 SHA-256 均与回执一致。[逐项实测值](review-results.json) · [安装回执](checks/wheel.json)

| 样本 | 直接从文件复得的事实 | 写入结论 |
| --- | --- | --- |
| 正常 | 6 项本地通过、5 项外部延期，W029 为 requires_review。MD 15,648 字节、JSON 72,129 字节。 | 两份 written；回执 pass。 |
| 错 CDL | 文件第 2 行第 23 列 token 为 NFIN=6，两条失败行均指该位置。当前/目标仍为 5，两份报告保留原 SELF_CONSISTENCY_VIOLATION，另有 4 项通过、5 项延期。 | MD 16,876 字节、JSON 69,601 字节。两份 written，回执 pass，验证 reject。 |
| 写失败 | 必需 report.json 路径被目录占用，回执给出失败路径、原因和 6.reporting / REQUIRED_REPORT_WRITE_FAILED；同次成功的 MD 与正常报告字节相同。 | 本项 error/reject，原验证 requires_review；先前清单、实物、RunRecord、快照和验证记录字节均可按冻结摘要核对。 |

两套报告的 FIN 引用经源/目标 CDL 核为 MN0 5/5、MP0 7/7，定位的规划观测取值相同。冻结的 9 个记录摘要、31 个捕获输入、10 条正式规则、12 行标注面积覆盖均能从交接物读回核对。40 个本地图形、8 条连接边、6 个物理分量与 6 个外部形状、2 项只读 body 关联各有来源。直接解析输入 GDS 的 40 条 XY 记录得源 tick 范围 [0, 0, 160, 200]；UNITS 的 REAL8 精确值与两种报告一致。四个缓存的相对定位值均能从 fixture 或样本取回，原始绝对采集 URI 仅作历史身份。[样本索引](sample/cases.json)

按产品版本与代码范围采信执行方的 10 项 W030、45 项受影响检查、138 个源文件 typing 和安装入口冒烟。独立复核复跑了上述读盘与公开反例，双解释器全量归 Stage 6 终态集成。[产品检查](checks/product.txt) · [受影响检查](checks/affected.txt)
