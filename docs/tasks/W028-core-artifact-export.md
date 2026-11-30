# W028 从已关闭的第 0 版导出 GDS、CDL 和 JSON

## 任务要求（PM）

**阶段为可执行。** W027 阶段集成已验收。 从 `codex/w028-core-artifact-export` 开发 M1 的首个 Stage 6 产品切片。给定 W027 成功关闭的运行，调用者能拿到三份真实文件，以及一份可以逐文件核对内容的不可变清单。后续的正式验证、报告和运行终态将消费这份清单。[架构 §2.7](../architecture.md#27-stage-6artifact-export-与-validation) · [§10.1–10.2](../architecture.md#101-stage-6-no-mutation-boundary) · [W003 产物及失败合同](W003/contracts.md) · [已验收的导出策略](../../tests/fixtures/w003_m1/export_policy.json)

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
