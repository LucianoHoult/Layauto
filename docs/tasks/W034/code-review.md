# W034 独立代码复核

**通过本次封存前拒绝的复核。** PM 会话未参与产品实现，在隔离 checkout 审查 [e72f8f6 至 11a3a48 的改动](https://github.com/LucianoHoult/Layauto/compare/e72f8f6fd71f149193221fc9192d879096ea3939...11a3a48af6dd487193eeb701ff9cf93c6ec0ef00)。本次范围未发现阻塞合入的问题。[W035](../W035-body-rejection-phase.md) 的错轨阶段差异仍阻塞 M1。完整读回见 [review-results.json](review-results.json)。

## 核对依据与结果

- 交付提交 `baf19d4` 相对基线修改 10 个文件、新增 17 个。其后 `11a3a48` 只新增四个交接文件。26 项 SHA256SUMS 均通过。从基线副本应用 source.patch.gz 后，R2 的 389 项摘要全部匹配，163 个产品文件和 223 个测试及夹具与受审树逐文件相同。追加 to-r1.patch.gz 后，R1 的 389 项摘要也匹配。
- 对照[架构 §2.3、§2.6](../../architecture.md#23-stage-2事实归一化与-layout-state-构建)与 [W003](../W003/contracts.md)，检查 StageFailure 取值、组装及初始化异常范围、输入捕获绑定、最小失败记录和仓库切换。只读准备仍保留原诊断。正式拒绝保存一个主因，按原 Stage 2 请求身份重放。共享的失败终结逻辑将写入移出记录构造的异常处理范围，避免把存储失败记成允许缺失 RunRecord 的构造异常。
- 核对 W023、W026 的断言变化。准备期不写库，正式失败允许写入失败链与回执。新测试检查新增内容种类、原 checkpoint、错误位置和不可导出。调用方需先区分 SealedContext、PipelineResult 和 PublicationUnavailable。

## 本次实跑

在受审 R2 上用 Linux、Python 3.12.14 和 PyYAML 6.0.3 运行 [W032 固定脚本](https://github.com/LucianoHoult/Layauto/tree/00c6ff7f79ae5ef19cbdd036c4437c0b8212b0df/docs/tasks/W032)。从产品根目录设置 `PYTHONPATH=.:tests/contracts`，运行 `python3 -B /path/to/rejection.py`，再用其 `observe` 在两个独立临时目录检查 multifinger 和 device_reduction。以 `python3 -B /path/to/reproduce.py /path/to/new-run` 复核正常交付。

| 反例 | 原因 | 合同结果 |
| --- | --- | --- |
| C08 | UnsupportedDeviceCardinality | 符合 |
| C09 | UnsupportedFingerCount | 符合 |
| C10 | UnsupportedDeviceReduction | 符合 |
| body_wrong_rail | BodyTargetRailMismatch | 缺封存上下文与稳定基线，仍不符合 W003 |

四案均可按运行编号读回 `terminal/reject` 和 `precontext_failure`，错误来源摘要匹配。成功捕获的九份证据仍可读，无 head、ECO 或正常清单。W032 原脚本仅检查 C08 和错轨，实际退出码 1。正常运行从 v0 到 `no_change`、空 ECO、三件核心文件、两份报告和 `requires_review` 均通过。十条必需规则通过，交付验证六项通过、五项延期。按各自快照 ID 归一化输出路径后，几何和器件读回与 R1 相同。

在独立虚拟环境用 pytest 9.2.0、PyYAML 6.0.4 运行以下命令。65 项测试通过。[额外探针](receipt_probe.py)在 A 写入切换前让同一运行的 B 用另一个键先完成，再向 A 返回 I/O 错误。A 正确返回未确认，B 独占唯一回执。重复 B 返回原引用，修改预算后冲突，重试 A 也无法覆盖 B。

```sh
python -B -m pytest -p no:cacheprovider -q tests/unit/test_w034_publication.py tests/unit/test_w006_publication.py
PYTHONPATH=. python -B /path/to/receipt_probe.py
```

## 证据复用与限制

对照 [checks.log](https://github.com/LucianoHoult/Layauto/blob/11a3a48af6dd487193eeb701ff9cf93c6ec0ef00/docs/tasks/W034/checks.log) 和 collection.tsv，R1 的 188 项与 R2 的 20 项重叠 11 项，跨版本去重为 197 项。按身份采信原轮次记录，未在 R2 再跑全部 197 项。类型检查、构建和干净安装沿用执行方记录，未独立重建 wheel。未执行双版本全量或生产工具验证。产品、测试、配置或合并结果有变化时复核受影响项，集成验收由 PM 另记。
