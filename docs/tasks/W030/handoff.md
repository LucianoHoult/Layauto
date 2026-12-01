# W030 交 PM 验收

开发基线为 `888442d07cf39b1c7f311cd9eaaecc7806bf07a6`。A1 的正常与错误片段、字段来源及独立方案签核随 `c626aed` 提交。最终样本出自产品提交 `8775dd899e02bc644442f41b3550150e96802466` 的安装包。公开入口为 `report_success` 与 `report_failure`，两者均使用调用方提供的 W029 结果。[方案与样张](plan.md) · [实施前复核](plan-review.md) · [调用示例](../../../README.md#write-the-human-and-machine-reports)

| 验收项／场景 | 实际观测 | 可打开的证据 |
| --- | --- | --- |
| A1，串用 | 将错误 CDL 的清单与正常验证记录配对，在 `/validation/manifest_ref/uri` 拒绝，写入前结束。独立探针还检查策略 URI、摘要相同而字段位置不同的情况 | [四种调用的结果](sample/cases.json) · [独立复核](code-review.md) |
| A2，正常 | MN0、MP0 当前与目标为 5/5、7/7。版本 0、空 ECO 链、无修改。6 项本地通过，5 项外部延期，验证为 `requires_review`，两个文件写入通过 | [人读报告](sample/outputs/w030-demo/613e3a29a60802cda600d4693f438551283222d420d082f4ad43c67df66edc8d/normal/reports/d6d4a57cedcffff1e52b18b8b4a8e5b691145d3e1d7fa057d591ca05f11c068f/complete/report.md) · [机读报告](sample/outputs/w030-demo/613e3a29a60802cda600d4693f438551283222d420d082f4ad43c67df66edc8d/normal/reports/d6d4a57cedcffff1e52b18b8b4a8e5b691145d3e1d7fa057d591ca05f11c068f/complete/report.json) · [验证记录](sample/normal.validation.json) · [写入回执](sample/normal.reporting.json) |
| A3，错 CDL | 导出清单正确识别了实际的 162 字节 CDL。`cdl_semantics` 与 `fixture_oracle` 均定位到 `MN0.NFIN` 的 `output.cdl:2:23`，期望 5，实读 6。4 项通过，2 项失败，5 项延期。两份报告均写成，原验证 `reject` 和原 StageFailure 保留 | [人读报告](sample/outputs/w030-demo/613e3a29a60802cda600d4693f438551283222d420d082f4ad43c67df66edc8d/wrong-cdl/reports/62fa7e4346f4ed27ade16088d24a554b8d9e228143aeeb268cedc0d6b4655aaf/complete/report.md) · [机读报告](sample/outputs/w030-demo/613e3a29a60802cda600d4693f438551283222d420d082f4ad43c67df66edc8d/wrong-cdl/reports/62fa7e4346f4ed27ade16088d24a554b8d9e228143aeeb268cedc0d6b4655aaf/complete/report.json) · [错误 CDL](sample/outputs/w030-demo/613e3a29a60802cda600d4693f438551283222d420d082f4ad43c67df66edc8d/wrong-cdl/output.cdl) · [W029 原始记录](sample/wrong-cdl.validation.json) · [写入回执](sample/wrong-cdl.reporting.json) |
| A4，必需报告写入失败 | 用带占位文件的目录占住 report.json。原验证仍为 `requires_review`。报告写入为 `error`，策略结论为 `reject`。回执定位失败文件，记有系统原因、已发布 Markdown 的 URI、长度和 SHA-256。操作前后重新核过冻结记录、清单和验证结果 | [失败回执与 StageFailure](sample/write-failure.reporting.json) · [仍可读的 Markdown](sample/outputs/w030-demo/613e3a29a60802cda600d4693f438551283222d420d082f4ad43c67df66edc8d/normal/reports/d6d4a57cedcffff1e52b18b8b4a8e5b691145d3e1d7fa057d591ca05f11c068f/blocked/report.md) · [原清单](sample/outputs/w030-demo/613e3a29a60802cda600d4693f438551283222d420d082f4ad43c67df66edc8d/normal/manifest.json) |
| A5，交接 | 从实际文件复算报告、源 GDS、CDL、冻结记录及清单身份；按安装包和同树源码核对定向检查。独立 reviewer 另在 W029 验证前移走 GDS，验证为错误时人机报告仍可写成 | [独立复核记录](code-review.md) · [复核数据](review-results.json) · [工程记录](checks/) |

正常与错例的 11 条 W029 检查在两种报告中逐项对照，包括验证策略、理由、耗时和四维结论。报告给出最终快照、独立目标、规划观察、十条规则、标注和外部 body 范围、三个核心文件的引用。成功写入两份文件时，回执的 `execution_status` 为 `pass`；即使如此，原验证结论仍可能为 `reject`。真实 EDA 工具的五项检查延期，运行终态留给 Stage 6 集成节点发布。[冻结记录](sample/records/) · [完整样本索引及操作前后摘要](sample/cases.json)

## 复现

从项目根目录使用带 `dev,gds` 依赖的 Python 3.10+。第一条命令在新目录从输入捕获走到报告和回执；第二条直接核对交付样本，第三条执行独立的公开入口反例。

```sh
PYTHONPATH=.:tests/contracts python -B docs/tasks/W030/example.py /tmp/w030-new
python -B docs/tasks/W030/review_probe.py docs/tasks/W030/sample
PYTHONPATH=.:tests/contracts python -B docs/tasks/W030/review_probe.py --public
```

构建与安装使用产品提交的 Git 归档。将下方的 `python` 换为准备好的开发解释器。样本生成命令可带 `--bundle <新目录>` 保存一整套可迁移材料。新运行的捕获目录及实测耗时可能改变记录的摘要。

```sh
release=$(mktemp -d)
mkdir "$release/src"
git archive 8775dd899e02bc644442f41b3550150e96802466 | tar -x -C "$release/src"
python -m build "$release/src" --outdir "$release/dist"
python -m venv "$release/venv"
"$release/venv/bin/python" -m pip install "$release"/dist/*.whl gdstk pytest
"$release/venv/bin/python" -m pip check
"$release/venv/bin/python" -IB "$release/src/docs/tasks/W030/installed_smoke.py" "$release/src"
```

## 验证分工

- **本次实跑**。CPython 3.12.14。新增 W030 定向合同 10 项，已有受影响检查 45 项；项目 strict mypy 检查 138 个源文件。安装冒烟从 wheel 的 site-packages 运行成功与失败入口，再次覆盖四种情况并生成此处样本。[新增检查与 typing](checks/product.txt) · [已有检查及命令](checks/affected.txt) · [归档及安装身份](checks/wheel.json)
- **按身份采信**。W003 fixture、W027 无修改关闭、W028 导出和 W029 六项本地／五项延期检查的合同取自基线；本次实跑它们与报告入口的衔接。三件核心文件和两份验证结果均随本次运行保存，实际摘要可从磁盘重算。
- **补跑条件**。变更冻结引用、目录或写入方式、报告模型、策略或验证 wire 时重跑相应定向检查。双解释器全量由 PM 在 Stage 6 终态集成版本执行。W029 之前的冻结失败诊断报告属后续 M1 失败核验。
