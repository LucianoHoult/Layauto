# W027 核对全部目标，在受检版本上记录无修改结果

## 任务要求（PM）

**W027 已验收并合入 main。** [PM-01 补修已核验关闭](#pm2-integration)。 在 `codex/w027-no-change-closure` 承接 M1 的 Stage 4 和 Stage 5 无修改路径。用户交给程序正常样本后，应能读到本次运行为什么无需改图、实际在哪一版上查过哪十条规则，以及最终的 Stage 5 记录。若目标不符或规则违规，应能定位到对应器件、图形和输入。

执行方已提交[PM-01 补修、复现命令和独立复核](#pm01-delivery)，待 PM 重新验收。

Stage 4 消费已封存的当前电路、独立目标、全部归一化差异及所需版图提取事实，绑定判定所使用的版本。证实目标已满足才返回 `NoChangePlanningResult`。Stage 5 在同一版本正式调用 [W026 的整包检查](W026-connector-enclosure.md#pm2-integration)。十条必需规则均通过、该运行的 ECO 链为空，且关闭时仓库 head 仍匹配受检 head，才冻结 `no_change`。Stage 6 随后从关闭记录读出受检版本，在后续任务实现导出、回读和 terminal。当前范围为进程内仓库、synthetic 单 cell、whole-intent。[架构 §2.5–2.7、§7.1](../architecture.md#stage5-rule-invocation) · [W003 记录合同](W003/contracts.md)

### 从实际文件验证的样本

用 W003/W004 原文件、W022 完整坐标及现有 header 重绑步骤建立第 0 版。[原始失败案例及预期](../../tests/fixtures/w003_m1/failures/cases.json) · [Stage 2 发布与复用](W023-atomic-baseline-publication.md#pm2-integration)

| 输入 | 要验证的结果 |
| --- | --- |
| 正常 source/target CDL 的空白及参数顺序不同，几何实测 MN0/MP0 为 5/7 | Stage 4 按规范化语义与实际提取事实确认全部目标已满足；Stage 5 在绑定快照上实算 T01–T10，关闭后从仓库引用读回本次结果、十条状态、原快照与空 ECO 链。 |
| C13 `unsupported_target`，FIN 相同，MN0 长度从 4n 变为 5n | 全部目标准入能找到这一项不支持的变化，保留 `UnsupportedTargetAxis` 和双方 CDL 位置，记录失败。再用同一输入包含多项差异的对照核对完整性。 |
| C16 `extraction_mismatch`，MN0 几何只计 4，source 仍写 5 | 保留 `ExtractionCountMismatch`、几何与 CDL 来源。即使 source 和 target 声明相符，实际计量差异也阻止无修改结果。按实际到达阶段记录失败。 |
| C14 与 C15，以及 W026 已有的双违规组合 | 电路目标满足，仍须在 Stage 5 执行必需规则。C14 报 T07 的 4/5 nm；C15 报 T05 的 −3 nm 包围余量；组合版从同一次正式检查中读回两项独立原因。原 head、快照及空 ECO 链可读。 |
| 删除 T07 声明并重绑工艺的已知可发布对照 | 从 W026 的合同取样。Stage 5 记录缺少 T07、规则目录位置和阻止成功关闭的策略；其他可求值规则保留独立结论。[已有公开检查](../../tests/contracts/test_w026_policy.py) |

PM 在 W026 合并版 `176326e` 以 Python 3.12.14 实跑 C16。该输入能发布第 0 版，源与目标之间有 0 项归一化差异，MN0 从实际版图提取到 4 条 FIN，两份 CDL 第 3 行均要求 5 条。这个输入可直接检验 Stage 4 是否同时使用语义和提取证据。复跑命令为 `PYTHONPATH=.:tests/contracts python -B docs/tasks/W027/pm_c16.py`。[输入准备和读回](W027/pm_c16.py)

### 验收项

| 项 | 可观察结果 |
| --- | --- |
| A1 方案与独立复核 | 先画清从已发布输入、目标与原始证据到判定、规则报告和仓库关闭记录的路径。逐项注明已有生产者、事实不足或冲突时的处理、进入成功分支的条件。审阅现有 W006 失败记录与 W023 身份/重放合同，先独立复核再实施。 |
| A2 Stage 4 | 从真实发布入口接入；选定 cell 全部规范化目标及其有依据的物理量须得到明确判断。空 diff、单独的 FIN 计数或旧规则报告均不足以证明全部满足。返回绑定本次 run/context、目标和基础快照的只读判定；无需修改时，候选与修改操作均为空。未支持、已有提取矛盾或缺少必需事实分别保留原因。 |
| A3 Stage 5 | 用现有整包入口在同一受检版本显式求值，冻结可定位的逐条结果及来源。违规、必需项缺失、待求值、不确定或执行错误都阻止成功；保留可独立取得的原因。用组合违规和至少一个无法判定或出错的对照验收。Stage 4 已拒绝时，记录实际完成的工作。 |
| A4 关闭与重试 | 按架构的 `close_stage5` 由仓库在同一原子操作中冻结 RunRecord、Stage5Closure 和 attempt 更新，`sealed_open → stage5_closed`；成功与失败均保持已发布版图，成功记录指向实际受检快照。测试过期 head/attempt、跨 run 或错配引用、重复请求、同键改内容及关闭前后中断；丢失响应时同一请求可读回原结果。RunRecord 冻结失败沿用规定的独立失败分支。验证已有 W006/W023 记录可读和单进程边界。 |
| A5 交付 | 用公开入口交付正常与失败样本的可运行示例，从仓库读回状态和证据；记录目标判定、规则求值、关闭的耗时。复用已绑定输入与已有算子，避免每条规则重新发布。独立代码复核、修正后定向复验；开发及交付运行新增和受影响测试、typing 及必要的安装入口 smoke。PM 在本节点实际集成版本上运行 Python 3.10/3.12 双全量和组合验收。[验证分工](../collaboration/rules.md#verification-reuse) |

## 执行指令

> 沿用独立执行 session，在 `codex/w027-no-change-closure` 按 A1–A5 交付正常无修改和对应失败路径。先独立复核方案，复用已发布事实和 W026 十条检查，按绑定版本原子关闭本次运行，并独立复核实现。把实现、复现命令、实测范围、证据及完整 SHA 推回原分支，交 PM 集成。真实修改及候选传播在 M2；导出产物与运行终态在 Stage 6。

## 执行交付

分支从 `b94c03e83fe16b7037a103e1c76e24e14a5a2f56` 开始。A1 的独立复核在实施前完成。A2–A4 的最终实现与测试提交为 `86cafe8f06b622d22f80b4b8f35d4ec50beb7579`。正常样本从仓库读回 `stage5_closed`、受检的第 0 版、十条通过及空 ECO 链。目标拒绝和规则拒绝各自保留实际到达阶段的审计。PM 可依照交接中的命令在实际合并版验收。

| 验收项 | 分支内材料 |
| --- | --- |
| A1 | [方案](W027/plan.md) · [实施前独立复核](W027/plan-review.md) |
| A2、A3 | [正常和失败样例](W027/example.py) · [按原始 CDL 和 GDS 独立核值的合同](../../tests/contracts/test_w027_cases.py) · [规划边界](../../tests/contracts/test_w027_planning.py) |
| A4 | [版本、竞争、存储、冻结与重放合同](../../tests/contracts/test_w027_boundaries.py) · [旧记录内容地址](../../tests/unit/test_w027_wire_compatibility.py) |
| A5 | [复现命令、检查范围及耗时](W027/handoff.md) · [仓库读回证据](W027/sample-results.jsonl) · [独立代码复核与问题复验](W027/code-review.md) |

<a id="pm01"></a>

## PM-01　间距报告缺一对图形时，Stage 5 仍能记录无修改

**PM 判定为 P2，阻止本次合并。** 核验版本为 `f1324ea4fc4c86ce9e829d80ce34fdd2d21de957`。当前 C14 的测距实现会计算全部六对。问题出在测量结果不完整时，Stage 5 仍会据此冻结成功记录，重试也会返回这份记录。T07 的工艺声明明确要求检查所有 M1 矩形对。[工艺原文](../../tests/fixtures/w003_m1/tech/rules.json#L118) · [PM 复现脚本](W027/pm01_spacing_evidence.py)

三次运行使用同一 C14 样本的临时副本。GDS 偏移 2480、2544 对应的线端相距 4 nm，门槛为 5 nm。两项故障注入均保留四个原始 M1 对象和其余九条规则的求值，只改变测距函数返回的一个结果。规则状态由原实现计算，最终状态从仓库的关闭引用读回。

| 测距返回 | 报告中总对数 / 不同对数 | T07 | 仓库读回 |
| --- | --- | --- | --- |
| 完整对照 | 6 / 6 | 4 nm 违规 | `sealed_no_publication` |
| 去掉这对线端 | 5 / 5 | 通过 | `no_change`，规则审计无错误 |
| 用已有的合格对替换这对线端 | 6 / 5 | 通过 | `no_change`，规则审计无错误 |

两项注入均已走到 `stage5_closed`，head 仍是受检版本，同键重试返回原回执。交付中的八份样例按其原有条件采信。独立复核已修正的“通过状态与保留下来的违规证据冲突”另有既有回归。本次审查的是同一份报告内已声明对象和实际测量覆盖之间的矛盾。

在仓库根目录用已装开发依赖的 Python 3.12.14 复现。

```sh
PYTHONPATH=.:tests/contracts python -B docs/tasks/W027/pm01_spacing_evidence.py control
PYTHONPATH=.:tests/contracts python -B docs/tasks/W027/pm01_spacing_evidence.py omit
PYTHONPATH=.:tests/contracts python -B docs/tasks/W027/pm01_spacing_evidence.py duplicate
```

**给原执行 session 的补修指令**

1. 在 W027 原分支复现上述对照。对共用间距检查，依据报告中已经绑定的对象身份，核对每个不同的无序对象对恰有一项测量。M1 使用原图对象，LI 使用 CUT 后的有效区域；同一 LI 原图的不同区域仍可形成一对。复用原测量与 GDS 来源，控制检查开销。
2. 若覆盖不完整，Stage 5 应记录 `sealed_no_publication`，指出规则和缺失或重复的对象对，保留另外九条可读结果、受检快照和重放行为。保留完整 C14 的 4/5 nm 违规、正常样本的成功结果，以及合法空对集合的语义。
3. 运行新增与受影响的定向检查和涉及模块的 typing。请独立 reviewer 用不同的对象对复核，随后将修正、命令、证据和受测 SHA 推回原分支。阶段双解释器全量由 PM 在实际合并版执行。

PM 在交付版复跑了未注入的 C14 原示例、两种测量故障和 W027 规则审计及旧编码的 3 项单测。另试验在 C16 中缩短一条 FIN 使其只穿过部分沟道，该输入在 Stage 2 以 `PartialFinCrossing` 停止，没有产生 Stage 4/5 结果。PM 已核对产品、正式测试、打包配置及原示例和受检提交 `86cafe8` 一致，八例输出文件的 SHA-256 与交接记录一致。

<a id="pm01-delivery"></a>

## PM-01 补修交付

在 PM 起点 `0bbf8a3f10bb423f23b4d10db415be222bc0383d` 复现了两次错误的 `no_change`。产品修正为 `d64d7906963ff0ebeecccb28e553a2ed34bd7b5d`，含回归测试的受检提交为 `d5092cfa757ac76f6a0dfad7185876573024350b`。

Stage 5 冻结规则审计时，从 T07 绑定的 M1 原图 ID、T06 绑定的 CUT 后有效区域 ID 建立应检对象集合。每条既有测量的两个端点须匹配集合中的原始见证，再按无序对象对计数。同一区域的多个矩形片共用一个区域 ID。第二次见到同一对即记录重复；不同有效对数少于应有数时才枚举缺失项。零个或一个对象对应合法空集。整个核对直接使用 W026 已算出的距离、见证和来源。[规则审计](../../layauto_v2/constraints/audit.py) · [单元边界](../../tests/unit/test_w027_rule_audit.py)

| 仓库读回样本 | T07 测量项 / 不同对象对 | Stage 5 记录 |
| --- | ---: | --- |
| 正常样本 | 6 / 6 | 最近距离 5 nm，门槛 5 nm，十条通过，`no_change` |
| 完整 C14 | 6 / 6 | 最近距离 4 nm，门槛 5 nm，保留 T07 `RuleViolation`，`sealed_no_publication` |
| C14 去掉违规线端对 | 5 / 5 | `MissingSpacingPair`，`sealed_no_publication` |
| C14 用已有合格对顶替违规线端对 | 6 / 5 | `DuplicateSpacingPair` 和 `MissingSpacingPair`，`sealed_no_publication` |

在两种故障中，求值器按收到的测量报告 T07 通过。冻结的审计同时保留这行原始报告和阻止成功的覆盖诊断。回归从仓库核对了缺失线端对的两个对象 ID 和 GDS 字节偏移 2480、2544；替代用例还核对了重复对的 ID 和偏移 2352、2416。诊断带有工艺声明位置和输入文件哈希。其余九条规则均通过，关闭时仍指向受检快照，ECO 链为空，同键重试读回同一份关闭记录。[六条 C14 探针输出及补版正常样本的关闭记录摘要](W027/pm01-results.jsonl) · [正常样本、完整 C14 和故障注入合同](../../tests/contracts/test_w027_spacing_coverage.py)

独立 reviewer 换用 T06。在同一条 LI 经两处 CUT 产生的三个区域中，省略中右区域间的 1 nm 违规对，再用反向的左中 2 nm 合格对顶替。两次均从仓库读到失败，区域 ID、原 LI 与两处 CUT 的位置均可追溯，另九项通过。[独立复核、复现命令及实际引用](W027/pm01-code-review.md)

从仓库根目录使用已装开发依赖的 Python 执行以下定向检查。PM 的三条 C14 探针命令见[原反例](#pm01)。

```sh
PYTHONPATH=.:tests/contracts python -B docs/tasks/W027/example.py normal
python -B -m pytest -q tests/unit/test_w024_spacing.py tests/unit/test_w025_spacing.py tests/unit/test_w027_rule_audit.py tests/unit/test_w027_wire_compatibility.py
python -B -m pytest -q tests/contracts/test_w027_spacing_coverage.py
python -B -m pytest -q tests/contracts/test_w027_cases.py -k 'equal_normalized_semantics or rule_violations or rule_gaps'
python -B -m pytest -q tests/contracts/test_w027_boundaries.py::test_formal_report_must_belong_to_this_run_and_cover_every_obligation
python -m mypy
```

本次在 Linux、CPython 3.12.14 上实跑。相对 PM 起点，产品仅修改规则审计。测距算子、C14 输入、Stage 4、记录编码、仓库原子关闭和安装配置沿用原受检版本；有关记录的身份与重放另由此次 Stage 5 合同直接核验。先前的发布与安装证据见[原交接](W027/handoff.md)。如果合并改变绑定对象、测距算子、规则声明或关闭入口，应在合并版重跑上述故障对照。Python 3.10 和 3.12 的双全量由 PM 在 W027 实际合并版执行。

本次实跑的 31 个不同测试全部通过，包括 21 项间距、审计与旧编码单测，3 项新增文件到仓库合同，6 项既有正常、违规与规则缺失或出错合同，以及 1 项正式报告绑定合同。严格 mypy 的 109 个源文件全部通过。pytest 输出一项来自环境中 anyio 插件的弃用提示。

<a id="pm2-integration"></a>

## PM2　合并及阶段验证

**PM-01 已关闭。** PM 确认 GitHub 交付分支为 `ca082c9476bc5fd72dd4e5d93bf1a5b04517dce3`。合并前，用 Python 3.12.14 在此提交运行原 PM 的顶替反例：用一对合格结果替换唯一的违规线端对。T07 仍返回 6 条测量，其中只有 5 个不同的对象对。Stage 5 同时记录 `DuplicateSpacingPair` 与 `MissingSpacingPair`，关闭为 `sealed_no_publication`，其他九条通过，head 和重放回执一致。另跑完整 `test_w027_spacing_coverage.py` 的 3 项公开入口检查，覆盖正常、完整 C14、漏回和替换。Python 3.10.22 的 W027 审计及旧编码单测 8 项通过。LI 同源多区域及反向顶替按受测实现和[独立复核](W027/pm01-code-review.md)采信。

[PR #99](https://github.com/LucianoHoult/Layauto/pull/99) 已合入 main，实际合并提交为 `7802d9c328a2090ff97fc28fd6213a0aaa6a7e6a`，完整 Git tree 为 `39e11d461f7094bc49ec1bf131ab81c198f7c223`，与交付树一致。两份干净 checkout 分别用 Python 3.10.22 和 3.12.14 跑整个 `tests/`，每边均收集 2,142 项。PM 逐项核对了两个解释器的有序收集清单、实际通过的用例和子测试。

**合并版组合验证。** 将正常样本第 0 版交给第二个运行，并在关闭前移开临时输入目录。第二个运行仍从冻结内容完成十条检查、记录 `no_change` 并指向创建者的快照。原运行仍是 `sealed_open`。双违规版读回 `sealed_no_publication`，只报 T05 和 T07。两例的 M1 末格均为 130 DBU²，同键重放均返回原回执。两条指定线端在正常与双违规例分别为 5 nm 和 4 nm。[组合探针](W027/pm_integration.py)

| 实际集成解释器 | 正式用例通过 | 子测试通过 | 本次全量耗时 |
| --- | ---: | ---: | ---: |
| Python 3.10.22 | 2,142 | 8 | 9,151.96 秒 |
| Python 3.12.14 | 2,142 | 8 | 6,779.66 秒 |

[阶段结果和摘要](W027/integration/stage-matrix.json) · [完整日志、命令、环境及组合输出](W027/integration/stage-matrix.tar.gz)

验收范围为 M1 synthetic 单 cell 的 Stage 4/5 关闭。Stage 6 从已闭合的引用读取版本并按策略导出。[W028 三份核心产物及清单](W028-core-artifact-export.md)承接首个导出切片，正式文件验证、报告和 terminal 后续交付。
