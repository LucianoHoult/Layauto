# W031 交 PM 验收

执行分支为 `codex/w031-stage6-terminal-publication`，起点为 `f3aa67a`。方案通过后实施，工程收据记录了各自运行时的本地提交。GitHub 的邮箱隐私保护要求发布使用 noreply 地址。下表各行已用 Git 核对，两个提交的整棵目录树相同。运行产品的 Git tree 为 `cea35ce6967fa75aa8e306457f8d4f2b9d6dca21`。[正常与失败依据](plan.md) · [实施前复核](plan-review.md)

| 用途 | 工程收据中的本地提交 | 原分支可取的提交 | 相同的完整 Git tree |
| --- | --- | --- | --- |
| 实施前方案与签核 | `20b61e6` | `5eb5046` | `91b1545620c4862a869a0c34c89871b65662bcc6` |
| 九案与独立读者的产品 | `54bfa82` | `0b39103` | `39d97b1b7ac9d6c51946620c3e977f9c9754b214` |
| typing、wheel 和受影响合同 | `067371f` | `7de3ec3` | `21c90751849b78c71f3daa37aedf0e64423e3f4e` |
| 最终 14 项发布合同 | `f86b841` | `e7264c2` | `ea9c9b050efc2b1cdaa73e8978a2b7891e1d9e66` |

调用方保留 `FinalizePipelineRequest.from_closed(...)` 生成的请求。用 `pipeline.finalize_pipeline(repository, request)` 发布，再用 `repository.read_terminal(run_id)` 找到终态。沿其内容引用调用 `repository.read(ref)` 即可取得关闭记录、运行记录、快照、清单、验证、报告回执和失败原因。清单及回执保留文件 URI、长度和 SHA-256；验证的 `policy_ref` 指向已捕获策略。W006 输入失败继续使用原入口及原 wire。[公开调用示例](../../../README.md#publish-and-read-a-terminal-result)

## 从真实输入读回

每行均为一次运行的实际 `terminal` 读回。正常版图是第 0 版，ECO 链为空。同输入的后续运行复用该版图，每次关闭、验证和报告仍归各自的 run。

| 情形 | 冻结证据与最终处置 | 原始读回 |
| --- | --- | --- |
| 正常 | 6 项本地通过，5 项外部延期，两份报告写成。策略要求 `requires_review` | [正常记录](sample/normal.json) |
| 错 CDL | 4 项通过、2 项失败、5 项延期。两份报告写成，`reject` | [错误记录](sample/wrong-cdl.json) |
| 缺 GDS | 清单已发布，两个检查读取错误，`REQUIRED_READER_ERROR`。两份报告写成，`reject` | [缺件记录](sample/missing-gds.json) |
| 报告写入失败 | 验证仍为 `requires_review`。Markdown 已写成，必需的 JSON 报告写入失败，`reject` | [报告失败记录](sample/report-failure.json) |
| 验证与报告都失败 | 同一个终态分列 `REQUIRED_READER_ERROR` 和 `REQUIRED_REPORT_WRITE_FAILED`，已写文件仍可追溯，`reject` | [两项失败](sample/both-failures.json) |
| Stage 4 / Stage 5 失败关闭 | C13 的 `UnsupportedTargetAxis` 和 C14 的 `T07.m1_spacing` 违反均为 `reject`，分别保留规划审计、规划与规则两份审计 | [Stage 4](sample/stage4.json) · [Stage 5](sample/stage5.json) |
| RunRecord 冻结失败 | `reject`。保留冻结失败关闭记录、两份审计和稳定快照，RunRecord 为空 | [冻结失败](sample/freeze-failure.json) |
| 核心导出失败 | 输出坐标需要 165/2 tick，GDS 要求整数。按原 no_change RunRecord 和原快照收口为 `reject` | [导出失败](sample/export-failure.json) |

错 CDL 的终态可沿 `validation_ref` 找到 `cdl_semantics` 的 `INV_M1_SYNTH/MN0/parameters/NFIN`。验证记载期望 5，实读 6，位置为 `output.cdl:2:23`。同一终态的 `manifest_ref` 标识该 CDL 的 162 个字节，SHA-256 以 `ac5e972e` 开头；留存文件的第 2 行可直接核对。[终态 wire](sample/wrong-cdl-trace/terminal.json) · [验证 wire](sample/wrong-cdl-trace/validation.json) · [清单](sample/wrong-cdl-trace/manifest.json) · [CDL 实物](sample/wrong-cdl-trace/output.cdl)

## 串用、竞争及恢复

同一清单在移走 GDS 前后产生两次验证。交换报告后，发布在 `/reporting/validation_sha256` 拒绝，仓库仍是原关闭记录。独立复核另选了两次检查都通过、处置相同的情况，也在同一字段识别出串用。[A4 定向检查](checks/atomic.txt) · [独立读者实测](review-results.json)

切换前发生存储错误且没有竞争者完成时，`PublicationUnavailable` 中可见的 attempt 仍为 `stage5_closed`。若另一请求已完成，诊断可带回该竞争者的终态指针。只有与本请求匹配的重放条目能将丢失的响应恢复为成功。新内容、指针、revision 和幂等条目同次可见。终态保存发布时的 head 观察值。普通读者可取回已被超越的原快照，`require_current=True` 在读时核对 live head。因现有状态发布器只生成 v0，head 推进检查在测试中安装了同一 lineage 的另一份实际 head。仓库的原子性范围为单进程。[测试源码](../../../tests/contracts/test_w031_publication.py) · [独立复核](code-review.md)

## 复跑与分工

在仓库根目录使用安装了 `.[dev,gds]` 的 Python 3.10+。下列第一条运行命令从 W003/W004 输入走到九份公开读回；临时根目录须为新目录。捕获路径和检查耗时进入内容身份，不同运行的实际摘要可以不同。

```sh
workdir=$(mktemp -d)
PYTHONPATH=.:tests/contracts python -B docs/tasks/W031/example.py "$workdir/runs" --records "$workdir/readback"
python -B -m pytest -q -p no:cacheprovider tests/contracts/test_w031_terminal.py tests/contracts/test_w031_publication.py
PYTHONPATH=.:tests/contracts python -B docs/tasks/W031/review_probe.py
python -B -m mypy
```

安装检查从受测 Git 归档构建 sdist 和 wheel，在新虚拟环境里用隔离模式调用安装包。演示用的输入文件与测试辅助代码来自同一归档。wheel 中的 163 个包文件已逐字节与归档核对。

```sh
release=$(mktemp -d)
mkdir "$release/src"
git archive 7de3ec3 | tar -x -C "$release/src"
python -m build "$release/src" --outdir "$release/dist"
python -m venv "$release/venv"
"$release/venv/bin/python" -m pip install "$release"/dist/*.whl gdstk pytest
"$release/venv/bin/python" -m pip check
"$release/venv/bin/python" -IB "$release/src/docs/tasks/W031/installed_smoke.py" "$release/src"
```

- 开发实跑 CPython 3.12.14。新增合同 24 项，受影响既有检查 157 项，strict mypy 覆盖 142 个源文件，安装包公开入口读到正常终态。[九案测试](checks/cases.txt) · [原子发布测试](checks/atomic.txt) · [受影响命令及结果](checks/affected.txt) · [typing](checks/typing.txt) · [构建及安装身份](checks/wheel.json)
- 旧 W006 用例曾断言仓库没有 `finalize_pipeline` 方法。已更新为核对非法创建后读取返回 `MissingAttempt`、仓库快照相等，并重跑整组 101 项。W006 历史 wire、真实输入失败和旧读者另有独立复核。[受影响检查](checks/affected.txt) · [复核记录](code-review.md)
- 交 PM 后在实际 Stage 6 合并版本运行 Python 3.10 和 3.12 各一次全量及 Stage 6 组合验证。若合并改变发布、codec、策略、生产者、fixture 或依赖，先补跑相应定向检查。本轮五项外部检查依既有 synthetic 策略延期。
