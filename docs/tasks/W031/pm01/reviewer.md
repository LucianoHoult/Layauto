# W031 PM-01 独立复核

**PM-01 独立复核通过，可交 PM 重新验收。** 受测修订为 `9e24d60edebb6d7745b79f0e8a79269ef23bf8dc`，产品 Git tree 为 `0dd8ba1b9625991ce3160f76e7cfe206a339388a`。在 Linux CPython 3.12.14 上运行 Git 归档内的产品和 W003/W004 样本。复核探针 SHA-256 为 `d7ca86d08c1466d5e2be7453d294967cbe4c10556f2b78d0f067bbfae26fe3f0`。[任务卡及 PM 故障](../../W031-stage6-terminal-publication.md#pm01-policy) · [复核探针](reviewer_probe.py) · [实跑读回](reviewer-results.json)

源码中，终态请求先在锁内查询重放记录。首次发布时，从检查运行的 sealed context 取 checkpoint，对照 attempt 的 checkpoint 引用，再取该 checkpoint 的 tool_ref。对已携带验证、报告的分支，仓库先核回执绑定，再按此 tool_ref 在同一根读取 ToolRunResult。SourceFile 解码从 data 复算 SHA-256，codec 同时核 wire 中保存的摘要。查找策略采用完整 URI，随后比较所选文件的摘要与验证策略引用；完成核对才暂存回执、安装终态。其他失败分支的输入要求沿用各自合同。[实现](../../../../layauto_v2/repository/publication.py) · [SourceFile](../../../../layauto_v2/domain/evidence.py)

## 六组观察

`pm01-layout` 建立 v0 版图。随后 `pm01-check` 在该版图上独立捕获、验证和生成报告。两份捕获含相同的策略字节，tool 引用不同。将所选策略改名为 `review-validation.json` 并在合法 JSON 后追加空白，原件变为 3,611 字节，SHA-256 为 `47491242…`。验证回执、报告回执和实物三者均与该值一致。生成回执后移开整个现场目录，再从同一关闭状态进行首次发布。

| 仓库条件 | 读者及重放结果 |
| --- | --- |
| 两份捕获都完好 | 正常发布 terminal / requires_review。读者沿检查者的 checkpoint 找到这份策略原件，验证 6 项通过、5 项延期，报告写成。同键重放同一终态。 |
| 删除检查者的捕获 | RefConflict 定位检查者的 tool 引用 `2b4bff3e…`。运行仍处于 stage5_closed，完整仓库根维持原值，终态与重放项均为空。 |
| 检查者引用下装入创建者的真实捕获 wire | 尽管另一份捕获内有同一策略原件，仍在该检查者引用处得到摘要不匹配的 RefConflict。仓库根、阶段、终态和重放项与上例相同。 |
| 删除创建者的捕获 | 检查者自己的 3,611 字节原件可读，发布与重放得到健康对照的终态。 |
| 创建者引用下装入检查者的真实捕获 wire | 检查者仍由自己的 checkpoint 读回实际策略。发布时仓库代次和重放条目各加一，重放取回同一引用。 |
| 健康发布后移走检查者的捕获 | 同键同请求重放仍返回原有 `pipeline_result:pm01-check:70ae2287…`，没有再次切换根。 |

在已交付分支根目录复跑。下方命令从接受复核的提交提取源码，当前分支提供 reviewer 探针。新的输入工作目录和检查耗时会进入部分内容摘要。

```sh
review_src=$(mktemp -d)
git archive 9e24d60edebb6d7745b79f0e8a79269ef23bf8dc layauto_v2 tests docs/tasks | tar -x -C "$review_src"
PYTHONPATH="$review_src:$review_src/tests/contracts" python -B docs/tasks/W031/pm01/reviewer_probe.py
```

本次独立实跑限于 PM-01 的策略来源、错绑拒绝与重放。前次 W031 正常及失败读回、旧 W006 wire 和发布竞争材料沿用原身份。新提交的定向回归与 typing 见执行交接。策略捕获绑定、首发检查或重放顺序变更时，重跑本探针。Python 3.10/3.12 全量与 Stage 6 合并版组合检查依既定分工由 PM 执行。[W031 初次交接](../handoff.md)
