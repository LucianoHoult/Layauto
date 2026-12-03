# W031 独立实现复核

**通过，可交 PM 集成。** 复核了从 `f3aa67a` 到 `067371ff0544cb98b21f0c28e1a6bd9a2265ca91` 的产品、接口及测试改动。独立探针实跑于 Linux CPython 3.12.14，产品提交 `54bfa82`。两提交的 `layauto_v2` Git tree 均为 `cea35ce6967fa75aa8e306457f8d4f2b9d6dca21`。W006 旧字节由 `f3aa67a` 的 Git 归档在同一解释器实际生成。[方案复核](plan-review.md) · [本次实测输出](review-results.json)

| 观察 | 独立核验 |
| --- | --- |
| 同一清单、相同处置的两次正常验证 | 在第二次几何读回中延长耗时。两次均为 6 pass、5 deferred、requires_review，选同一报告尝试名。两份实际 W029 记录摘要分别以 50e2c0ea、899af945 开头。交叉搭配在 `/reporting/validation_sha256` 返回 BindingConflict；根、重放表和 terminal pointer 保持原值。 |
| 竞争时可见的内容 | 捕获和输出目录整体迁走后，从第一个写者的 before_switch 注入另一个已备好材料的写者。前一次读取得到 stage5_closed，内层提交后同一读者拿到完整终态，外层得到 RootConflict。代次、重放数各加一；只有一个 PipelineResult。再提交内层请求仍取回同一引用。 |
| 从 run_id 核对实物 | 检查 run 为 review-reader，快照创建 run 为 review-owner。由 `read_terminal(require_current=True)` 追到原 closure、RunRecord、v0 快照、空链及三份 Stage 6 记录。复算两个报告的长度/摘要；机读报告内嵌的验证与赢家的 W029 字节表示一致。 |
| W006 历史读回 | 用同一路径触发旧版 MissingInput。保存 terminal、attempt、closure、RunRecord、StageFailure 五份原始 wire。新读者逐字节重新解码、编码，又比较实际重新运行得到的五个内容地址。旧终态摘要为 f86321f8…，旧 attempt 为 bf44a7d7…，旧失败为 06436716…。 |
| 实际失败对照 | 独立打开九份执行读回。正常为 requires_review，其余八份 reject。两阶段均错误的 run 同时保留 REQUIRED_READER_ERROR 和 REQUIRED_REPORT_WRITE_FAILED；单独的报告错误保留原验证。Stage 4、Stage 5、RunRecord 构造和导出各保留本阶段原因。由错 CDL 的终态、清单、验证三份文件重算引用；CDL 为 162 字节、SHA-256 ac5e972e…，第 2 行第 23 列实际为 NFIN=6，检查期望为 5。 |

代码中每次首次发布在同一个锁定根检查 phase、revision、mode、lineage、closure 和冻结快照。新结果与 W006 的读者入口相同，两种 terminal attempt 和结果分别按各自的 wire 类型编码。回执使用各阶段原始字节寻址。请求摘要包括 closure、revision 及输入回执；同键重放绕过新的 phase/head 守卫。同一次根赋值更新全部内容、attempt 和重放记录。异常恢复先找本请求的重放项，读取失败则返回实际可观察到的 attempt。最新快照检查比较消费时的 lineage 和 snapshot。[仓库](../../../layauto_v2/repository/publication.py) · [绑定与策略](../../../layauto_v2/domain/terminal.py) · [读写竞争合同](../../../tests/contracts/test_w031_publication.py)

在同一产品树上追加复核了 `f86b841` 的两条 pipeline 调用。after_switch 丢失本请求的响应，以该请求的重放引用确认成功。before_switch 由异键竞争者发布 reject 后注入存储错误，原请求返回 PublicationUnavailable，观测到竞争者的 terminal pointer，自己的重放项为空。两例都核代次和重放数仅各加一。对应提交的实跑结果按 A4 工程记录交接。[A4 检查记录](checks/atomic.txt)

## 重跑

在仓库根目录使用具备 dev、gds 依赖的 Python。第一个命令独立从输入跑到读者入口。其余命令先用旧包生成 wire，再用当前包检查原字节。在新目录执行时，捕获路径和耗时都会进入对应内容身份。

```sh
PYTHONPATH=.:tests/contracts python -B docs/tasks/W031/review_probe.py
old=$(mktemp -d)
mkdir "$old/src"
git archive f3aa67a layauto_v2 | tar -x -C "$old/src"
PYTHONPATH="$old/src" python -B docs/tasks/W031/review_legacy.py "$old/records" --write
PYTHONPATH=. python -B docs/tasks/W031/review_legacy.py "$old/records"
```

本次独立实跑覆盖上表，开发的受影响合同、strict typing 和安装冒烟按产品树与对应工程收据采信。改变 publication codec、冻结结果、重试流程或根切换需要补跑对应探针。Python 3.10/3.12 双全量及 Stage 6 合并版组合由 PM 集中验证；进程内故障注入覆盖单进程可见性。[工程记录](checks/)
