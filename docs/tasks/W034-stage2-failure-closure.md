# W034　Stage 2 封存前的业务拒绝可按运行编号读回

## 任务要求（PM）

**已验收，已通过 [PR #110](https://github.com/LucianoHoult/Layauto/pull/110) 合入 main。** [W032 核验](https://github.com/LucianoHoult/Layauto/blob/00c6ff7f79ae5ef19cbdd036c4437c0b8212b0df/docs/tasks/W032/report.md)发现，读取成功后，Stage 2 可以定位坏输入，但调用者事后按 run ID 查不到拒绝结果。W034 负责封存前业务拒绝的记录与终结。[W035](W035-body-rejection-phase.md) 跟进外部 body 关系的拒绝阶段，仍计入 M1 验收。

依据为 [架构 §2.3、§2.6](../architecture.md#23-stage-2事实归一化与-layout-state-构建)、[W003 失败合同](W003/contracts.md)、[样本逐案断言](../../tests/fixtures/w003_m1/failures/cases.json)和[路线图](../roadmap.md) R20、R22、R24。限当前 synthetic 范围，不改变生产准入或 M2 规划。

| 验收项 | 独立复核要求 |
| --- | --- |
| C08、C09、C10 | 从实际文件分别触发多对一映射、多指和器件归并。按 run ID 读回 `precontext_failure` RunRecord、带原始位置的 StageFailure、已完成的输入审计和唯一的 `terminal/reject`。新 lineage 无 context、baseline、head、ECO 或正常导出。 |
| 重试与故障 | 同键同内容返回原引用，同键异内容返回冲突。核查并发或过期请求不能覆盖已封存状态。注入发布故障，核实未确认发布时不声称已终结，重试不重复写入。区分业务拒绝、内部错误、仓库冲突及进程中断。 |
| 兼容性 | 核对既有读取失败、正常 v0 发布与复用、无修改运行的公开调用方。正常样本保持空 ECO 链及 `requires_review`。检查测试改动是否保留原有的来源、位置与无副作用断言。 |

## PM 决定与 M1 遗留项

**保留 W003 原合同。** 外部 body 所需的算子或上下文缺失、来源错绑时，在封存前拒绝。资料已绑定但类型错误、未接续、多义、包围不足或电源轨错接时，要求 `sealed_no_publication`。保留经核实的稳定基线和封存上下文，记录失败并拒绝，禁止 ECO 和正常几何导出。不得把错误关系当作已验证连接，也不能靠改写状态名满足断言。

后续修复先核对 [body 关系判定](../../layauto_v2/derive/body_relations.py)、初始化校验、封存与正式检查的边界。主线 W026 的[错轨](../../tests/contracts/test_w026_devices.py)与[包围不足](../../tests/contracts/test_w026_package.py)用例记录了封存前拒绝行为。复核这两项如何随修复变化，并补齐五个关系反例和三个前置条件对照。保持 W003 判据和 W032 原始证据不变。

[W032 原脚本](https://github.com/LucianoHoult/Layauto/blob/00c6ff7f79ae5ef19cbdd036c4437c0b8212b0df/docs/tasks/W032/rejection.py)只检查 C08 和错轨。复核时分别记录两案的 `contract_matches`、上下文、head、失败码及终态。错轨仍在封存前拒绝时，即使已能读回失败，也保留脚本退出码 1 和 M1 阻塞。C09、C10 另行核验。

## PM 接收与交接

已从 GitHub 接收执行分支 `codex/w034-stage2-failure-closure`。基线为 `e72f8f6fd71f149193221fc9192d879096ea3939`，产品提交为 `baf19d4`，[交接版](https://github.com/LucianoHoult/Layauto/blob/11a3a48af6dd487193eeb701ff9cf93c6ec0ef00/docs/tasks/W034/README.md)为 `11a3a48`。本次按 Git 对象与清单核验，不再依赖原 ZIP。见[独立复核记录](W034/code-review.md)。

**PM 实跑，仅限修复前的基线。** 在上述基线用 Python 3.12.14、PyYAML 6.0.3，从仓库根目录执行 `PYTHONPATH=.:tests/contracts python3 -B /path/to/rejection.py`。使用上方固定版本的 W032 脚本（Git blob `a8a29ab4554aa591583078bbb74d6b2349bac5a2`），C08 和错轨两案均不匹配，脚本退出码 1。另用同一脚本的 `observe` 在独立临时目录读取 `multifinger` 和 `device_reduction`。四案均命中样本指定错误码，运行停在 `unsealed`，按 run ID 查询的终态均为空。

**PM 决定。** 接收 W034 在受审分支上的修复证据。[PR #110](https://github.com/LucianoHoult/Layauto/pull/110) 以 `e72f8f6` 为基线、`11a3a48` 为交付版本。实际集成按[验证分工](../collaboration/rules.md#verification-reuse)做组合验证，阶段集成版执行 Python 3.10、3.12 全量。W031 历史结果不覆盖本次改动。W035 修复并通过复核后，回到 [W032](W032-m1-no-change-acceptance.md) 核对全部 M1 退出条件。

### PR #110 临时合并版本

GitHub 生成的候选 `f2803a38ac8a7c47500759429c94ee64ba7a8ff8` 的父提交依次为 `e72f8f6`、`11a3a48`。候选和交付版的树均为 `c84c25d79b2f71f19ac7f2066d89851d4dfe41ce`。在候选的独立归档目录中，R2 清单全部匹配。Python 3.12.14、PyYAML 6.0.4、pytest 9.2.0 下，[两请求故障探针](W034/receipt_probe.py)及以下 66 项检查通过，含真实输入的并发响应丢失测试。此处仅记录候选实测，实际合入版本另记。

```sh
python -B -m pytest -p no:cacheprovider -q tests/unit/test_w006_publication.py tests/unit/test_w034_publication.py tests/contracts/test_w034_stage2_failure.py::test_competing_calls_and_lost_response_use_one_receipt
```

### PM 集成验收

**通过 W034 封存前失败记录与终态闭环验收。** [主线合并提交](https://github.com/LucianoHoult/Layauto/commit/814a1fd9965c03261b3738e0b6f31da5847c8ec1) 为 `814a1fd9965c03261b3738e0b6f31da5847c8ec1`，父提交依次为 `e72f8f6` 和 `11a3a48`。实际树与上述候选及受审交付版相同，`git diff --exit-code 11a3a48 814a1fd` 无差异。

在实际合并版上使用 Linux、Python 3.12.14、pytest 9.2.0 和 PyYAML 6.0.4 执行以下命令。交付清单 26 项和 R2 清单 389 项均匹配。双请求探针通过，A 未确认时仅 B 留有回执。69 项测试在 502.71 秒内通过，覆盖 W006、W034、并发丢失响应及 C08–C10。三案均在捕获后移开输入目录，按运行编号核对原始位置、摘要、已完成审计、唯一拒绝终态、无 head 及重放冲突。

```sh
sha256sum --quiet -c docs/tasks/W034/SHA256SUMS
sha256sum --quiet -c docs/tasks/W034/R2.sha256
export PYTHONPATH=.:tests/contracts
python -B docs/tasks/W034/receipt_probe.py
python -B -m pytest -p no:cacheprovider -q tests/unit/test_w006_publication.py tests/unit/test_w034_publication.py tests/contracts/test_w034_stage2_failure.py::test_competing_calls_and_lost_response_use_one_receipt tests/contracts/test_w034_stage2_failure.py::test_source_admission_from_captured_files
```

[独立复核](W034/code-review.md)的正常链、W032 两案、类型和安装记录按受测身份复用。候选 66 项、交付方跨轮次 197 项与本次 69 项有重叠，不相加。W035 尚未修复，W032 错轨结果保持不匹配。M1 验收须在后续集成版复跑 W032 及双解释器全量。
