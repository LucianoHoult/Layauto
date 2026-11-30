# W027 PM-01 独立复核

同一条 LI 经两处 CUT 分成三个有效区域。独立探针漏掉两个区域之间的 1 nm 违规，再用另一对 2 nm 合格测量反向顶替它。旧版记录 `no_change`；补版从仓库读回 `sealed_no_publication`，分别指出缺失对、重复对及其来源。此次复核通过，可以交 PM 集成验收。

**受检身份。** 起点 `0bbf8a3f10bb423f23b4d10db415be222bc0383d`。产品修正 `d64d7906963ff0ebeecccb28e553a2ed34bd7b5d`，复核至 `d5092cfa757ac76f6a0dfad7185876573024350b` 的后续改动只涉及测试。实跑使用 Linux、CPython 3.12.14 和进程内仓库。PM 使用 T07、两个不同 M1 原图；此处使用 T06、同一 LI 原图的不同有效区域。[PM finding 和复现](../W027-no-change-closure.md#pm01)

## 实际图形和来源

`source.gds` SHA-256 为 `7e88cefd01f3c41d3e4108ab3b850d6e608b9133d4b9f1e4181671b1baede066`。从原始 BOUNDARY 和 XY 记录读取到 LI 矩形 `(130,20)–(150,24)`，字节偏移 2672。两个 CUT 的 x 区间为 `[139,141]`、`[146,147]`，y 区间均为 `[18,26]`，字节偏移分别为 2736、2800。差集的三个区域均继承这条 LI 的原图 ID `aeb060b87bf80b1e24bd48a6868d22fa6c0514cdad993099fec0b68f5f843c8e`。

| 有效区域 | x 区间（nm） | 区域 ID |
| --- | --- | --- |
| 左 | 130–139 | `14f6ecbce4b727c8de5d5373dc03b50b7e609fb10bbe57b7091c1dd1c469bfc9` |
| 中 | 141–146 | `15b5bfb1def403a0ddb203e3ba308a9241b859e4473aae6ed4bc8169143284b8` |
| 右 | 147–150 | `d5b90ea940a5d4560cb16f87b61339910f0bedacd9bcb0d4b2dcb55cb225a5cf` |

中右间距为 `147 − 146 = 1 nm`，小于 T06 的 2 nm 门槛。左中间距为 `141 − 139 = 2 nm`。注入只修改共用测距函数返回的一对，规则状态仍由原求值器计算。补版的每条覆盖诊断包含对应两个区域 ID、`tech/rules.json#/rules/5` 和三个 GDS 偏移。[独立探针](pm01_review_li.py)

## 仓库读回

| 实跑 | 测量项数 / 不同对象对数 | T06 原始行 | Stage 5 审计及关闭 |
| --- | --- | --- | --- |
| 起点，完整对照 | 15 / 15 | `violation` | `RuleViolation`，`sealed_no_publication` |
| 起点，反向顶替 | 15 / 14 | `pass` | 无错误，`no_change` |
| 补版，省略中右对 | 14 / 14 | `pass` | 中右 `MissingSpacingPair`，`sealed_no_publication` |
| 补版，反向顶替 | 15 / 14 | `pass` | 左中 `DuplicateSpacingPair`、中右 `MissingSpacingPair`，`sealed_no_publication` |

四次运行都从引用读回 T01、T02、T03、T04、T05、T07、T08、T09、T10 的 `pass`。每次都核对了本次 `stage5_closed`、检查时和关闭时的 head、版本 0 的原快照、空 ECO 链及同键重放。补版反向顶替的一次实跑返回以下内容引用。临时输入目录参与运行身份，复跑时按同一次运行内引用的相等性核对。

```text
state_head:review-li-replace:8efd71de48d8c8b34bd227b5d0b7cf71d9b97482f5f73300723311503732c858
snapshot:review-li-replace:c84c8dec570447b2343b5a78450e7a89e8191f1d08d726e7969418272df72a41
closure:review-li-replace:d2c3d7eafbe19945330f2eb8d0a189f90e8bd9a12a652dfef45f82e3a215d69a
```

从仓库根目录运行。重现旧结果时，把补版的探针脚本路径传给下列最后一条命令，并在起点的独立工作树中执行。

```sh
PYTHONPATH=.:tests/contracts python -B docs/tasks/W027/pm01_review_li.py control
PYTHONPATH=.:tests/contracts python -B docs/tasks/W027/pm01_review_li.py omit
PYTHONPATH=.:tests/contracts python -B docs/tasks/W027/pm01_review_li.py replace
PYTHONPATH=.:tests/contracts python -B "$REVIEW_PROBE" replace --expect-old
```

## 代码复核与验证范围

冻结审计时，M1 按原图身份、LI 按有效区域身份建立索引。测量的两个端点须按其完整见证匹配已绑定的 piece，正反次序归入同一对。只在不同有效对数不足时枚举缺项；已有距离、最近的 piece 和几何来源直接取自原报告。[审计入口](../../../layauto_v2/constraints/audit.py)

独立小探针另验证了零区域、一个含两块 piece 的区域，两者的合法空集均无覆盖错误。把另一对的一个端点替换为 region ID 相同、piece ID 未绑定的证据时，同时得到 `UnexpectedSpacingPair` 与 `MissingSpacingPair`。复核了开发合同对 PM 原 M1 反例、完整 C14、正常样本及原引用的检查。实跑 `tests/unit/test_w027_rule_audit.py`，7 项通过；补充区域 ID、规则位置和 GDS 哈希断言后，正式 `replace` 探针再次通过。集成版本的双解释器全量由 PM 执行。[开发合同](../../../tests/contracts/test_w027_spacing_coverage.py) · [覆盖边界](../../../tests/unit/test_w027_rule_audit.py)
