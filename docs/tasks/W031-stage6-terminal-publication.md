# W031　从仓库读回一次运行的最终结论

## 任务要求（PM）

**阶段为 [PM 已验收，Stage 6 合并版组合与双解释器回归均通过](#pm03-integration)。** 属于 M1 的 Stage 6，承接 [W027 关闭记录](W027-no-change-closure.md)、[W028 核心清单](W028-core-artifact-export.md)、[W029 验证记录](W029-artifact-readback-validation.md) 与 [W030 运行报告](W030-stage6-run-reports.md#pm3-integration)。执行分支为 `codex/w031-stage6-terminal-publication`。交付目标是使调用方在单进程仓库中凭 run id 读到唯一的终态结果，并能沿引用核实为何需要人工复核、为何拒绝，以及哪些文件或记录已经生成。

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

<a id="pm01-policy"></a>

## PM-01　发布时验证策略原件已不可读，终态仍然可见

**待补修，暂缓合并。** PM 在交付提交 `03363a4f0b11ba36a3d7d933c96a51261a92ab8d`、CPython 3.12.14、进程内仓库上，从 W003/W004 样本生成一次真实的 W027 关闭、W028 清单、W029 验证和 W030 报告。三组对照从同一关闭状态、同一份发布请求出发。只在首次发布前模拟仓库中一条捕获记录异常。读者沿执行样例规定的路径，从本次运行的 checkpoint 取 `tool_ref`，在捕获记录中查找终态 `policy_ref` 指向的策略文件。[复现脚本](W031/pm01/policy_probe.py) · [实跑输出](W031/pm01/observed.json) · [既有公开读回示例](W031/example.py)

| 首次发布时的策略捕获记录 | 当前结果 | 从终态回查策略原件 |
| --- | --- | --- |
| 完整 | `terminal / requires_review`，同键重放取回原引用 | `validation_policy.json` 原始字节的 SHA-256 与回执一致，6 项本地通过、5 项外部延期 |
| 缺失 | 发布了同一个终态，仓库代次和重放条目各加一 | `RefConflict`，缺少对应的 `tool_run` |
| 引用下存有另一条记录的字节 | 同样发布并可重放 | `RefConflict`，对应 `tool_run` 摘要不符 |

问题影响 A1/A2 的策略来源追溯及 A4 的首次发布前置条件。正常策略的处置是正确的。两组故障中，终态、验证和报告记录的 URI 与 SHA-256 仍然相符，但按该运行的引用已读不到可核对的策略原件。故障由探针注入在 W030 完成之后；本次没有观察到健康仓库自行丢失数据。[架构 §2.7](../architecture.md#27-stage-6artifact-export-与-validation)

**补修要求。** 对携带验证和报告、准备首次发布的请求，在同一仓库根中确认本次运行捕获的策略可按引用读取，所选 URI 和实际内容摘要与回执一致。缺失或损坏时，冲突应指明实际的捕获引用，运行保持 `stage5_closed`，仓库根、终态指针及重放表保持原值。健康请求继续发布和重放。复用已有版图时，取本次验证运行的策略捕获。沿用冻结的回执和仓库记录，保留同键同请求优先重放语义，避免重新打开现场目录或重复执行验证、报告。该检查限于终态实际引用验证策略的分支。

```sh
PYTHONPATH=.:tests/contracts python -B docs/tasks/W031/pm01/policy_probe.py --require-fixed
```

**执行交接。** 在原分支复现以上三组结果，局部修正并添加定向合同。请独立 reviewer 换一条公开路径验证，例如新运行复用原快照，分别核对旧运行捕获完好而本次捕获不可读、本次捕获完好两种情形。保存受测提交、定向检查与独立复核证据，推回原分支，交 PM 重新验收。

**其余已核对的证据。** PM 检查交付中九份实际读回的结论，一份正常、八份拒绝，验证与报告同时失败的两条原因均在。对错 CDL 重算了终态、清单、验证和 CDL 实物的摘要，162 字节的 CDL 第 2 行第 23 列为 `NFIN=6`，预期为 5。另从 W031 前的 `f3aa67a` 生成 W006 输入失败的五份历史记录，在交付版本上运行 [旧记录读回检查](W031/review_legacy.py)，五份字节与引用均一致。其余开发合同、typing、安装和竞争证据按相同产品树 `cea35ce6967fa75aa8e306457f8d4f2b9d6dca21` 及[工程交接](W031/handoff.md)采信。双版本全量与 Stage 6 组合验证仍在实际合并版执行。

### PM-01 补修交付，待 PM 复验

在 `b7674d5` 上实跑原探针，三组都发布了终态。缺失和损坏两组的重放条目各加一，但从该运行的 checkpoint 读策略原件均报 `RefConflict`。[修前读回](W031/pm01/repair-before.json)

`9e24d60` 将核验放在首次发布验证和报告回执的同一仓库根内。沿检查运行的 checkpoint 读取 `tool_ref`，按回执选定的 URI 找到策略原件。解码原件时从实际字节计算 SHA-256，再与已绑定的两份回执核对。原探针在修订后得到下列结果。[修后读回](W031/pm01/repair-after.json)

| 捕获记录 | 首次发布结果 | 运行和重放 |
| --- | --- | --- |
| 完整 | 策略原件摘要与回执一致，`terminal / requires_review` | 代次和重放条目各加一，同键重试返回原引用 |
| 缺失 | `RefConflict` 指出无法读取的 `tool_run` 引用 | 保持 `stage5_closed`，终态指针为空，仓库根及重放表保持原值 |
| 引用下存有其他字节 | `RefConflict` 指出同一捕获引用及摘要不符 | 同上 |

独立 reviewer 让 `pm01-check` 复用 `pm01-layout` 的第 0 版快照，改选策略文件，并在生成回执后移走现场目录。本次捕获异常即拒绝；只有快照创建者的捕获异常时，本次运行仍凭自己的策略原件发布。健康发布后移走本次捕获，同键重试仍取回原终态。[独立复核](W031/pm01/reviewer.md) · [六组读回](W031/pm01/reviewer-results.json)

定向合同另核 URI 不符、实际字节摘要不符及不引用策略的导出失败收口。补充测试提交 `db7d9d4` 与修复提交的产品树相同。工程收据列出受测提交、实际输出与复跑命令。Python 3.10/3.12 全量与 Stage 6 组合验证留在 PM 合并版。[检查记录](W031/pm01/repair-checks.txt)

<a id="pm02-retest"></a>

## PM2　合并前复验

PM-01 关闭，可以合并。PM 在交付 `ae816f91b8e1c18083a68f1867b389730440b405` 上以 CPython 3.12.14 复跑原 `policy_probe.py --require-fixed`。正常时读到验证策略原件，6 项本地通过、5 项外部延期，结果为 `requires_review`，同键重试取得原引用。模拟本次捕获丢失和引用下字节损坏时，均返回含本次 `tool_run` 引用的 `RefConflict`，仍为 `stage5_closed`，仓库观测一致。[PM 三组实测](W031/pm01/pm-retest.json)

已核对修正实现的产品树 `0dd8ba1b9625991ce3160f76e7cfe206a339388a` 及最终测试树 `47dd979378d166c0032dfd4086905661b17d4303`。首次发布从当前检查运行的 checkpoint 取捕获记录，验证来源后再安装指针；同键重放先查询原结果。按源码身份采信独立 reviewer 在另一组运行中的六组对照、开发侧 30 项定向检查和 142 个文件 typing。阶段验收在实际 main 合并提交上运行 Python 3.10／3.12 的全套用例及 Stage 6 实物组合。[独立读回](W031/pm01/reviewer.md) · [工程记录](W031/pm01/repair-checks.txt)

<a id="pm03-integration"></a>

## PM3　Stage 6 合并版阶段验证

[PR #107](https://github.com/LucianoHoult/Layauto/pull/107) 实际合并提交为 `32e1e8c5415e6058acc65a9c98322b22399c555a`，完整 tree 为 `031f1bcf0e10794febc84d3c2f32b0b121e18846`，与 PM 接收树相同。

PM 从实际样本文件建立两次运行。第一次按原图关闭、导出并验证，两份报告均可读，6 项本地通过、5 项外部延期，处置为 `requires_review`。第二次复用同一 v0 快照，通过真实文件触发一项 JSON 自一致性错误，同时占住必需机读报告路径。终态为 `reject`，可分别追到保留精确字段位置的 `6.validation` 和必需报告写入失败的 `6.reporting`；已写的人读报告摘要可复算。两次均用本次运行自己的策略捕获，各自对读三件实物，首发及同键重放后版图 head 保持原值。[两次终态实测](W031/integration/combination.json) · [组合探针](W031/integration/combination.py)

在受测仓库根目录运行，使用具有项目开发依赖的 Python 3.12。

```sh
PYTHONPATH=.:tests/contracts python -B docs/tasks/W031/integration/combination.py
```

两个解释器在各自干净的合并版 checkout 上完整运行 `tests/`，逐项核对有序收集清单、实际通过的测试 ID 和子测试。两份清单与全部通过记录一致。

| 实际集成环境 | 正式用例通过 | 子测试通过 | 完整运行耗时 |
| --- | ---: | ---: | ---: |
| Python 3.10.22 | 2,263 | 8 | 12,055.49 秒 |
| Python 3.12.14 | 2,263 | 8 | 8,737.60 秒 |

[矩阵摘要与文件哈希](W031/integration/stage-matrix.json) · [完整日志、命令、环境及组合实测](W031/integration/stage-matrix.tar.gz)

PM 验收 W031 及单进程、synthetic、无修改路径的 Stage 6 集成。五项外部检查仍为延期，正常终态要求人工复核。下一节点 [W032](W032-m1-no-change-acceptance.md) 对照路线图清点整个 M1 退出条件和 M2 依赖。
