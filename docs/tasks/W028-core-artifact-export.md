# W028 从已关闭的第 0 版导出 GDS、CDL 和 JSON

## 任务要求（PM）

**W028 已验收并合入 main。** [合并前实测](#pm1)及[合并版组合验证](#pm2-integration)均已通过。本任务从 `codex/w028-core-artifact-export` 开发 M1 的首个 Stage 6 产品切片。给定 W027 成功关闭的运行，调用者能拿到三份真实文件，以及一份可以逐文件核对内容的不可变清单。后续的正式验证、报告和运行终态将消费这份清单。[架构 §2.7](../architecture.md#27-stage-6artifact-export-与-validation) · [§10.1–10.2](../architecture.md#101-stage-6-no-mutation-boundary) · [W003 产物及失败合同](W003/contracts.md) · [已验收的导出策略](../../tests/fixtures/w003_m1/export_policy.json)

| 验收项 | 具体做法及可复核结果 |
| --- | --- |
| A1　冻结导出依据 | 从公开入口读取仓库中已关闭 attempt 的 closure、RunRecord、final snapshot、空 ECO 链及绑定的配置。先列出 GDS、CDL、JSON 每项事实的 owner 和现有字段，拿正常样本做一次小型读回并独立复核方案。区别本次 run 与创建版图的 run。缺少必需事实时，定位到缺项并返回有类型的错误。 |
| A2　三份实物 | 按当前 synthetic 策略写出 `output.gds`、`output.cdl`、`layout.json`。GDS 只用应导出的本地原图，保留 layer/datatype、重复记录、精确坐标及单位。CDL 使用冻结的 current 电路及保真信息。JSON 完整表达当前几何、离散占用、标注、连通、生命周期及版本关联。外部 tapcell 依据仍在其自身作用域。生产代码从相应冻结事实生成产物，测试使用独立样本答案。 |
| A3　实际字节与清单 | 按已绑定的路径、禁止覆写和发布策略处理三份文件，全部可寻址后再公开一份 ArtifactManifest。清单记录 run、final snapshot、链及各文件的类型、URI、必需性、字节数和 SHA-256。向调用者明确当前存储实现能够保证的范围。用已存在的最终对象以及中途写入失败验证完整清单的可见性。 |
| A4　正反例 | 从正常运行导出，用独立 reader 逐项复核 GDS 的 40 条原图，含 M1 线端 X=45、单位与重复数；读回 CDL 的引脚顺序、端子、模型及全部参数，含 FIN 5/7；从 JSON 查回 M1 末格 130 DBU² 与同格两块 LI 的独立来源。另用复用第 0 版的新运行验证 run/snapshot 关联。C14 失败关闭、缺 RunRecord 的冻结失败和仍开放的 attempt 均不能发布正常产物；三份输出的实际长度与摘要可独立重算。验证前后仓库中的版图及 W027 记录保持一致。 |
| A5　交接 | 交付公开调用示例、产物查看方式、复现命令及实测证据。无需让执行和 reviewer 重复整套捕获。开发跑新增和受影响测试、typing、干净安装入口 smoke；独立复核一个正常读回和一个失败对照，修正后定向复验。双解释器全量留至 Stage 6 集成节点。[验证分工](../collaboration/rules.md#verification-reuse) |

[测试用参考 GDS、CDL、JSON](../../tests/fixtures/w003_m1/expected)用于对照。该目录的 layout.json 只列了部分占用见证。当前运行的整份快照决定输出范围。导出覆盖为 synthetic 单 cell、whole-intent、no_change。正式 ValidationResult、ReportingResult 和 terminal disposition 由后续任务承接。

## 执行指令

> 在 `codex/w028-core-artifact-export` 按 A1–A5 实施。先用正常关闭和失败关闭讲清楚“能导出哪一版、会写哪些文件、何时可见”，独立复核后写产品代码。以正常发布、复用原版、C14 失败和中途写入失败证明行为，提供能实际打开的三份产物与清单。推送原分支，附完整提交 SHA、复现命令和独立复核，交 PM 验收。

## 执行交付

已在任务分支完成 A1–A5，提交 PM 验收。入口为 `layauto_v2.pipeline.export_core_artifacts`。正常版发布三份文件后可按清单读回。第二次运行能引用创建者的快照，同时保留自己的关闭记录与输出目录。C14、仍开放的 attempt 和缺 RunRecord 的关闭均拒绝导出；写第二份文件或最后写清单时失败，均无完整清单可见。

- [实施前的来源核对与方案](W028/plan.md) · [正常及 C14 实测记录](W028/source-readback.jsonl) · [独立方案复核](W028/plan-review.md)
- [导出样例、三件实物、摘要和复现命令](W028/handoff.md) · [独立代码复核](W028/code-review.md)

本次交付覆盖 synthetic 单 cell、whole-intent、no_change 和本地文件系统。双解释器全量回归由 PM 在 Stage 6 集成版本执行。

<a id="pm1"></a>

## PM1　交付版验收

**PM 同意接收并建议合并** `ccbb84fd2f4b7da637a04ef38f83152443650a69`。[PR #101](https://github.com/LucianoHoult/Layauto/pull/101) 的基线为 `25e44619602de6313904cb25cef6b41e7a341467`。该交付的产品、正式测试与打包配置和独立复核版本 `a6efd724ee56decfe80f03ab536136a2a7fa3c9a` 一致，IR-01 已关闭。

- 实物与新运行均经核对。提交的 GDS、CDL、JSON 分别为 2,678、162、546,087 字节。PM 在 Python 3.12.14 的新临时站点经 W027 成功关闭再调用公开导出入口，按新清单逐件重算长度与 SHA-256。JSON 的 M1 (2,2) 矩形为 (32,48)–(45,58)，对应 130 DBU²。演示样本以 160 DBU 作为 LI 的横向格宽。标准 LI 格宽的独立读回和同一 LI 被 CUT 切开的两片沿用[原复核](W028/code-review.md)与[CUT 读回证据](W028/cut-readback.json)。
- PM 用 W027 标准正常输入另做两份对照。两例只改实际输出策略并重绑，均通过 Stage 5。选 1/3 nm 时，独立解码两个 GDS REAL8 单位，均在已声明的半个 ULP 范围内，40 条原图的全部顶点坐标变为原整数的三倍，图层、datatype、顶点序列及重复次数一致。三份文件都能从清单解析并重新计算摘要。选 2/3 nm 时，公开入口返回 `OutputCoordinateNotRepresentable` 并定位到受检图形的 `rect`，携带 RunRecord 与快照引用。没有发布清单。这两次导出的仓库观测都与导出前相等。[逐顶点和清单复现脚本](W028/pm_output_ticks.py)
- PM 重跑第二个文件短写的公开合同，一项通过。Python 3.10.22 的清单编解码检查共 11 项通过。执行侧 76 项定向、120 个文件 typing 和干净 wheel smoke 按上述 Git 身份采信。写清单 19 字节中断、异站点复用和失败关闭的证据见[独立复核](W028/code-review.md)。存储能力为本地 best-effort。Stage 6 的正式产物验证、报告、终态和双解释器全量仍按后续节点安排。

从仓库根目录在已装开发依赖的解释器复现。

```sh
PYTHONPATH=.:tests/contracts python -B docs/tasks/W028/pm_output_ticks.py 1
PYTHONPATH=.:tests/contracts python -B docs/tasks/W028/pm_output_ticks.py 2
python -B -m pytest -p no:cacheprovider -q tests/contracts/test_w028_export.py::test_interruption_during_second_write_leaves_no_manifest
python -B -m pytest -p no:cacheprovider -q tests/unit/test_w028_manifest.py
```

<a id="pm2-integration"></a>

## PM2　实际合并版验收

[PR #101](https://github.com/LucianoHoult/Layauto/pull/101) 已按用户确认的交付版 `ccbb84fd2f4b7da637a04ef38f83152443650a69` 合入 main。合并提交为 `8d1b3b637f8104c7f420877ecce9f482c380156f`，与交付版的完整树相同。PM 在合并提交的独立 checkout 用 Python 3.12.14 运行以下组合检查。

| 检查 | 结果 |
| --- | --- |
| W025 CUT 样本，从 W027 关闭到 W028 实际文件 | 三份文件的长度、实际 SHA-256 与清单一致。源 GDS 和导出 GDS 的 top、42 条本地原图的 layer、datatype、全部顶点和重数一致，两个 UNITS 字段符合 1 nm 输出的精确刻度合同。CDL 的引脚、器件端子、模型与全部显式参数读回一致。 |
| JSON 占用与来源 | M1 (2,2) 末格为 130 DBU²。LI (4,1) 两片各为 36 DBU²，相隔 2 nm，分别可追至同一 LI 原图偏移 2672 和 CUT 偏移 2736。 |
| C14 失败关闭 | 公开入口以 `RunNotExportable` 拒绝，未创建该运行的输出目录。 |
| 第二份文件写入中断 | 公开入口保留 `ArtifactWriteFailure` 和受检引用，最终清单不可见，仓库观测一致。使用新导出尝试能发布完整清单。 |

[本次读回记录及三个文件摘要](W028/pm-integration.json)。在仓库根目录可用以下命令复跑导出、清单检查和两个失败合同。新临时站点会产生自己的捕获和运行引用。

```sh
dest=$(mktemp -d)
manifest=$(PYTHONPATH=.:tests/contracts python -B docs/tasks/W028/example.py "$dest" --split-li)
python -B docs/tasks/W028/inspect_sample.py "$dest/input" "${manifest#"$dest/input/"}" --split-li
python -B -m pytest -p no:cacheprovider -q tests/contracts/test_w028_export.py::test_c14_cannot_export_its_stable_snapshot tests/contracts/test_w028_export.py::test_interruption_during_second_write_leaves_no_manifest
```

**A1–A5 验收通过。** 两个失败合同在合并版均通过。执行侧 76 项定向、120 个源文件 typing、wheel 安装与独立复核继续按受测身份采信。当前范围为 synthetic 单 cell 无修改与本地文件系统 best-effort。[W029](W029-artifact-readback-validation.md) 接续正式的文件回读与验证结果。报告、运行终态及双解释器全量留至 Stage 6 相应节点。
