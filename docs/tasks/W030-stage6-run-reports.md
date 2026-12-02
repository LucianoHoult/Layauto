# W030　把一次运行的验证结果写成人读和机读报告

## 任务要求（PM）

**阶段为已验收并完成 [main 合并版组合验证](#pm3-integration)。** 本项接续 [W029 实物回读](W029-artifact-readback-validation.md#pm3-integration)，属于 M1 的 Stage 6。执行分支为 `codex/w030-stage6-run-reports`。目标是从同一次运行的冻结记录生成配置指定的 `report.md`、`report.json` 和可读取的 `ReportingResult`。读者应能看明白这次为什么无需修改、实际检查了什么、哪一项要求人工处理，以及从哪里核实。下一节点负责汇总并发布运行终态。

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

<a id="pm01"></a>

## PM-01　部分已冻结的 W029 文本诊断无法生成失败报告

PM 在交付提交 `10c9ad15d312136de4e02ebdefcb9c000d29e532` 用 Python 3.12.14 核验。产品、正式测试和打包配置与受测提交 `8775dd899e02bc644442f41b3550150e96802466` 相同。A3 的失败报告公开入口存在一项 P2 必须修正，修复后再合并。

同一份第 0 版快照产生三套导出。在临时样本的 W028 写入端只改变 layout.json 中的一个文本值或键，三份 JSON 都由 ASCII 字节组成，每份的实测长度和 SHA-256 都匹配自己的清单。三次 W029 均完成了 11 项记录，指出 JSON 差异，汇总为 `reject`。每份 ValidationResult 都可从规范字节解码，携带原 `6.validation` 失败，再交给公开的 `report_failure`。

| 写进导出 JSON 的差异 | W029 定位 | W030 实测 |
| --- | --- | --- |
| 版本字段写成含有效字符 📐 的错误值 | `/schema_version` | 两份 UTF-8 报告写成。回执可解码，机读报告中的 validation 与原记录相等。 |
| 同一字段值含一个孤立的 UTF-16 高代理码位 U+D800，以 JSON 转义写入 | `/schema_version` | 抛出 `UnicodeEncodeError: surrogates not allowed`，未生成报告或 ReportingResult。 |
| 一个额外键名中含同样的转义 | 指向该键的 JSON Pointer，码位也进入原 StageFailure 的位置 | 同一异常，两份报告和回执均缺失。 |

这影响接续 W029 的失败诊断。W029 的规范字节已经能够无损保存这些文本，报告应能把诊断以可读转义展示，并保留可还原的原始证据。数据链和操作前后的仓库观测见[PM 实测](W030/pm01-results.json)。[公开复现](W030/pm01_text.py)使用临时站点、实际清单与公开 API。

PM 另从交付目录对读正常和错误 CDL 的报告，核对了四份文件的摘要。新做的[同清单组合对照](W030/pm_same_manifest.py)先正常验证，再移走 GDS 重新验证。两次结论分别为 requires_review 和 reject。第二次占住 Markdown 路径，回执同时保留 `6.validation` 和 `6.reporting`，列出的 JSON 长度及摘要与磁盘一致。释放路径后重试补齐 Markdown，原报告 JSON 的 inode 和字节相同。执行侧 10 项新增、45 项受影响回归、138 文件 typing 和安装冒烟按受测身份采信；双解释器全量仍在 Stage 6 终态集成时执行。

在仓库根目录使用带项目开发依赖的解释器复跑。修正后给第一条命令加 `--require-fixed`，应当三个案例都得到可读的报告及回执。

```sh
PYTHONPATH=.:tests/contracts python -B docs/tasks/W030/pm01_text.py
PYTHONPATH=.:tests/contracts python -B docs/tasks/W030/pm_same_manifest.py
```

### 补修交接

> 在原 W030 分支修复 PM-01。保持 W029 冻结字节、摘要、原始位置和 reject 结论。人读报告对孤立码位给出清楚且可区分的转义；机读报告解码后要能还原原始 validation，ReportingResult 也要能编码、解码并保留原 StageFailure。三个案例均检查磁盘文件、长度和实际摘要。若另有真实的报告写入失败，回执继续分别说明上游验证和报告失败。复跑定向对照，请独立 reviewer 换一个文本位置或低代理码位从公开入口复验。保存证据和完整 SHA，推回原分支交 PM。

### PM-01 补修结果（交 PM 复验）

产品提交为 `defb0e8f6ca77843af076b264cfa66c36600c70f`，tree 为 `ef6ea359158d3f8fdf229ca05c1649935efcb5fb`。在基线 `b143f36ef2e138cd649351b3bcb48c81e77193a9` 先运行了任务卡原探针，复得普通字符成功、两个孤立码位案例均抛出 UnicodeEncodeError 的结果。[修前实测](W030/pm01-fix/before.json)

| 公开入口复验 | 磁盘观测 |
| --- | --- |
| 错值含 📐、错值含 U+D800、额外键含 U+D800 | `--require-fixed` 三例均写成 report.md 和 report.json。机读报告解码后与 W029 整份 validation 相等，原定位及 SHA-256 可回查。ReportingResult 也能写入、读回，报告写入为 pass，验证仍为 reject。[三例结果](W030/pm01-fix/fixed.json) · [安装实跑的逐文件长度与完整 SHA-256](W030/pm01-fix/wheel.json) |
| 部分写入和原尝试重试 | 同一清单在缺 GDS 后验证为 reject。占住 Markdown 路径，回执同时记录原 6.validation 和本次 6.reporting。释放路径后补齐 Markdown，已有 64,261 字节的 JSON 保持原 inode、字节和摘要，原验证 SHA-256 也相同。[实测回执摘要](W030/pm01-fix/retry.json) |
| 独立低代理码位反例 | Reviewer 在嵌套键中放入 U+DFFF 与字面文本 `\udfff`，经 GitHub 风格 Markdown 渲染，前者显示为 `\udfff`，后者为 `\u005cudfff`。从磁盘重开两份报告和回执，核对原错误位置、摘要和 reject。[独立复核、实物与命令](W030/pm01-review/README.md) |

补修只涉及 W030 输出编码。原始反斜线引入转义时，Markdown 用其码位 `\u005c` 显示；机器 JSON 和回执沿用原 UTF-8 格式，对孤立代理码位使用 JSON 转义。基线保存的三份回执都能读回并逐字节再编码。

在仓库根目录使用 Python 3.12.14 复验。W030 合同 11 项通过（含新加的 U+DCAB 用例），strict mypy 的 138 个源文件通过。干净安装从产品提交的归档构建，159 个包文件与 wheel 及源码一致，公开入口完成三例。W029 的记录和检查实现沿用基线，双解释器全量归 Stage 6 集成。若改动报告编码、验证 wire 或重试发布逻辑，应再跑相应对照。

```sh
PYTHONPATH=.:tests/contracts python -B docs/tasks/W030/pm01_text.py --require-fixed
PYTHONPATH=.:tests/contracts python -B docs/tasks/W030/pm_same_manifest.py
python -B -m pytest -p no:cacheprovider -q tests/contracts/test_w030_reporting.py
python -m mypy
```

<a id="pm2-receipt"></a>

## PM2　合并前复验

PM 在交付提交 `21456e5dc63895bfc51bf611acc042a1f8047831` 以 Python 3.12.14 运行原探针 `pm01_text.py --require-fixed`。三个案例都从同一第 0 版快照导出。有效字符 📐、值中的孤立 U+D800 和键名中的孤立 U+D800 均得到两份可读的 UTF-8 报告。W029 的 11 项检查、原始错误定位和 reject 均保留；回执编码、解码成功，报告写入状态为 pass。三次调用前后仓库观测一致。[本次运行及定位](W030/pm02-receipt.json)

另从独立 reviewer 的交付目录直接读四份文件，用 Pandoc 以 GFM 渲染人读报告定位行，辨出孤立低代理码位与原始六个普通字符。机器报告的 validation 与原记录逐字段相等，原验证字节的 SHA-256 与回执一致，回执逐字节重编码一致。实读 Markdown 16,408 字节、JSON 72,992 字节，两件的 SHA-256 与回执相符。另核修前样本的三份回执仍可逐字节重编码。[可复核实物](W030/pm01-review/README.md)

产品、测试与打包配置和受测提交 `defb0e8f6ca77843af076b264cfa66c36600c70f` 一致。针对该修正的 11 项合同测试、138 文件 typing、干净安装冒烟采信执行记录。**PM-01 关闭，A1–A5 通过合并前验收。** 合并后将核对同一清单的两次验证、报告部分写入和重试，双解释器全量留到 Stage 6 终态集成节点。

<a id="pm3-integration"></a>

## PM3　main 合并版验收

[PR #105](https://github.com/LucianoHoult/Layauto/pull/105) 已合并为 `419db084bba806741703685bf8c6575be1739f72`。合并提交和已验收分支头 `71572a522ff6de9afeba93e74c19308c7d8d6082` 的完整 Git 树相同。PM 在合并提交的独立工作区从实际 W003/W004 输入运行了以下两组公开流程。

| 环境 | 从磁盘和仓库读到的结果 |
| --- | --- |
| Python 3.10.22 | 同一清单在 GDS 齐全、GDS 被移走后各验证一次，分别得到 requires_review 和 reject。两份冻结观察可各自出报告。对后者占住 Markdown 路径，回执同时保留 6.validation 与 6.reporting，JSON 仍可读。释放该路径后，同尝试补齐 Markdown，JSON 的原 inode、字节和摘要一致，验证仍为 reject。 |
| Python 3.12.14，Pandoc 3.1.11.1 | 从实际导出件生成带嵌套错误键的 W029 记录和两份报告。将定位行按 GFM 渲染，孤立 U+DFFF 和同名的字面转义可区分。两份文件长度和真实摘要匹配回执，机读 validation 与冻结记录逐字段相等，原失败定位可读。报告写入 pass，验证 reject。 |

[本次运行的清单、摘要及结果](W030/pm03-integration.json)。下列命令在仓库根目录分别用相应解释器运行；低代理码位探针需要 Pandoc。

```sh
PYTHONPATH=.:tests/contracts python -B docs/tasks/W030/pm_same_manifest.py
PYTHONPATH=.:tests/contracts python -B docs/tasks/W030/pm01-review/low_surrogate.py "$(mktemp -d)/low"
```

**W030 集成验收通过，PM-01 已关闭。** [W031](W031-stage6-terminal-publication.md) 负责发布可按 run id 读回的唯一终态。Stage 6 的双解释器全量留到终态实现合入后的实际版本。
