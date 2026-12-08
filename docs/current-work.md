# 当前工作入口

单 cell 公开查询见 [W019 单 cell 工艺网格占用查询](tasks/W019-single-cell-occupancy-query.md#pm2-integration)，内核见[W018](tasks/W018-coordinate-occupancy-core.md#pm2-integration)。单 cell 分析入口见[W016 PM3](tasks/W016-single-cell-analysis.md#pm3-integration)，前置方案见[W015 PM1](tasks/W015-single-cell-analysis-entry.md#pm1-acceptance)，已完成节点见[W013 PM2](tasks/W013-net-annotation-coverage.md#pm2-integration)；W012 A2停止决定见[PM7](tasks/W012-capture-wire-performance.md#pm7-a2-stop)。详细决定、证据与review结论归任务文件。

## 当前节点

**当前派发 [W032 M1 无修改闭环里程碑核验](tasks/W032-m1-no-change-acceptance.md)。** 从真实输入跟读一次 synthetic 交付，逐项核对 M1 退出条件、已知限制和进入 M2 所缺资料。执行分支为 `codex/w032-m1-no-change-acceptance`。

**并行工作。** [M1 服务器初测](environment/m1-server-trial.md) 使用固定版本记录反馈；[W033](tasks/W033-m2-first-shrink.md) 在独立 M2 分支开发首个缩减目标判定。W032 继续核验原 M1 基线。

**服务器初测受阻：目标机只有 Python 3.9。** 实测 `layauto_v2` 无法在 3.9 上导入。PM 推荐不改代码：由管理员安装系统 3.12（A1），或上传便携 CPython 3.12（A2，已离线模拟通过样本和 `cell` 入口）。待用户确认 A2 是否符合上传边界，以及服务器的 OS、CPU 和 glibc。[详情与步骤](environment/m1-server-trial.md#python39-server)

**[W031 和 Stage 6 合并版阶段验证已验收](tasks/W031-stage6-terminal-publication.md#pm03-integration)。** PM-01 已关闭。Python 3.10／3.12 各通过 2,263 项正式用例。两次真实输入运行分别读回 `requires_review` 和保留验证、报告两项原因的 `reject`，同键重放返回原引用。

**[W030 已验收并合入 main](tasks/W030-stage6-run-reports.md#pm3-integration)。** 两份报告和回执支持正常、验证失败以及部分写入后的重试。PM-01 已关闭。

**[W029 已验收并合入 main](tasks/W029-artifact-readback-validation.md#pm3-integration)。** PM-01 已关闭。三件实物可对照快照和手写样本验证，错 CDL 及同分量内接错漏极均能定位。

**[W028 已验收并合入 main](tasks/W028-core-artifact-export.md#pm2-integration)。** 合并版已读回 CUT 样本的三份实际文件并核对清单，失败关闭和写入中断的行为已验证。

**[W027 已验收](tasks/W027-no-change-closure.md#pm2-integration)。** Stage 4 判定与 Stage 5 无修改关闭已合入 main，PM-01 关闭，Python 3.10/3.12 各通过 2,142 项正式用例。

**[W026 已验收](tasks/W026-connector-enclosure.md#pm2-integration)，十条规则已合入 main。** T08 现在根据物理图判断两个已声明接到 Y 的漏极是否连通。单独的同名孤岛继续由 T10 披露。

**[W025 已验收](tasks/W025-effective-li-spacing.md#pm2-integration)，经 PR #95 合入 main。** T06 的有效 LI 和 T07 的原始金属 M1 共用最小间距计算。CUT 后 2 nm 等号通过，1 nm 违规；固定 2 nm 几何、将阈值改为 3 nm 时同一对违规。

**[W024 已验收](tasks/W024-stage3-rule-context.md#pm2-integration)，经 PR #91 合入 main。** Stage 3 现在可从已发布的第 0 版实算 M1 金属间距。正常版 5 nm 通过，C14 的 4 nm 违规。PM-01 已关闭。

**[W023 已验收](tasks/W023-atomic-baseline-publication.md#pm2-integration)，经 PR #89 合入 main。** 第 0 版可原子发布、重放和按引用读回。PM-01 已关闭。Python 3.10、3.12 在实际集成提交上各通过 2,051 项测试和 8 个子测试。

**[W022 逐层初始化校验](tasks/W022-layer-initialization-checks.md#pm2-integration) 已通过 PR #87 合入 main。** POLY 按声明的一维或二维坐标核对占用，栅轨号是否可读单独报告。读入与逐层校验停在发布前。

**[W021 初始状态候选](tasks/W021-proposed-initial-state.md#pm2-integration) 已验收并通过 PR #85 合入 main。** PM-01 已关闭。实际合并版通过 5 项组合检查，候选保留独立目标、来源及按层定位的缺项。

**[W020](tasks/W020-stage2-baseline-readiness.md#pm-integration) 已验收并通过 PR #83 合入 main。** 已从完整输入将 GDS、精确占用、物理分量和网络标注串起。该组装步骤保持 attempt 为 unsealed，W023 承接并发布第 0 版。

**W019 已验收，通过 PR #81 合入 main。** PM-01 已关闭。Python 3.10.22、3.12.14 在实际合并版上各通过 2,010 项测试和 8 个子测试。该阶段回归供 W020 按受测版本采信。[PM2 集成核验](tasks/W019-single-cell-occupancy-query.md#pm2-integration)

**W018 已验收并通过 PR #79 合入 main。** PM-01 已关闭。实际合并版本复现了 15 层、40 条原始记录、48 个占用片段，也验证了旧配置、同格 CUT 两块几何和错误字段的准确定位。W019 承接 W016 单 cell 只读分析入口的占用查询。[PM2 集成验收](tasks/W018-coordinate-occupancy-core.md#pm2-integration)

**W017 方案已验收并经 PR #77 合入 main。** S1–S4 在实际合并提交逐字节复现。W018 按用户确认的逐层工艺声明实施坐标和占用内核。生产适配以相同声明方式提供各层参数；公开查询入口及产品默认限额留待后续。[W017 三项决定更新](tasks/W017-coordinate-occupancy-projection.md#pm2-layer-decision) · [W018 首份配置样例](tasks/W018/layer-discretization.example.yaml)

**W016 单 cell 只读分析入口已验收并合入 main。** PM-01 已关闭。缺 tapcell 时可继续核对本地 D/G/S，B 和父级关系标为未知。当前处于 M1。[W016 PM3](tasks/W016-single-cell-analysis.md#pm3-integration)

**W015方案已验收并经PR72集成。** 核11个核心文件受审身份及284个未改产品文件，实际merge候选parser探针通过；[回执](tasks/W015/pm-receipt/README.md)记录采信与限制。新 API 的实现与验收进度见上方 W016。

**W014已验收并通过[PR #70](https://github.com/LucianoHoult/Layauto/pull/70)合入main。** [PM2](tasks/W014-terminal-body-relations.md#pm2-integration)和[集成回执](tasks/W014/integration/receipt.json)记录实际merge三路公开组合及5项边界检查通过，剩余必须项0；原双1889等工程证据按冻结身份采信。六本地端＋两独立body关系已集成，保留FIN差异及本地body unknown。U06仍为设计，reader必填项未改；下一任务为W016实施。

**W013已验收并通过[PR #68](https://github.com/LucianoHoult/Layauto/pull/68)合入main。** [PM2](tasks/W013-net-annotation-coverage.md#pm2-integration)与[集成回执](tasks/W013/integration/receipt.json)记录实际merge三路公开组合和5项边界检查通过，剩余必须项0；R2双1731等工程证据按冻结身份采信。当前具备本地网络区域标注、覆盖与冲突草稿，正常本地body仍未知，007按现行合同拒绝。后续切片已定位W014；A2候选不集成。

**[W012 兼容A1](tasks/W012-capture-wire-performance.md#pm4-a1-integration)已验收，通过[PR #66](https://github.com/LucianoHoult/Layauto/pull/66)合入main `08dd232139918dc97b0a6d255aad237eb844686a`。** merge与已审tree相同，实际合并版本89项合同及完整readback通过，wire/hash保持、峰值约694MiB，剩余必须项0。原三路峰值中位降约89%–90%、耗时降约15%–23%，136.5MB wire和重复重建继续保留。A2后续候选现已按PM7停止，不集成；main已继续集成W013。

**[W011 — 沟道身份匹配与 FIN 计数草稿](tasks/W011-channel-identity-fin-count.md)已验收，并通过[PR #65](https://github.com/LucianoHoult/Layauto/pull/65)合入main `59f2cda44e30779bb3e82346d71a389831314506`。** merge tree与已审head一致，实际6项组合通过，剩余必须项0，见[PM2](tasks/W011-channel-identity-fin-count.md#pm2-integration)。同源query定位channel、几何正常5/7及mismatch 4对5已完成；完整readback约136.5MB/独立进程约6.984GiB、长矩阵约8.83GiB采样高点继续为限制，扩大组合前优先推进W012。

**[W010 — 局部接触与物理连通草稿](tasks/W010-local-contact-connectivity.md)已验收，并通过[PR #64](https://github.com/LucianoHoult/Layauto/pull/64)合入main `84c54857a1b20b9fb29c9b5a73e7b8d686b6e736`。** 合并tree与已审head一致，PM实际15项定向组合及direct/readback主probe通过，剩余必须修正项0，见[PM2](tasks/W010-local-contact-connectivity.md#pm2-integration-20261106)。原双1465/typing48、包及独立review证据继续适用；P3资源摘要已[澄清](tasks/W010/resource-summary.md)。后续W011也已验收集成；完整坐标、外部body/完整器件标注与运行发布继续后置。

**[W009 — 有效几何与沟道、端区草稿](tasks/W009-effective-geometry-terminals.md)已验收，并通过[PR #63](https://github.com/LucianoHoult/Layauto/pull/63)合入main `8c60f6c6183aed79a08ec8bb232a31f918837f68`。** 合并tree与已审head一致，PM实际63项组合验证通过，IPMR-01/FXR-01关闭，剩余必须修正项0；原最终矩阵/包及PM补修证据继续适用，见[PM4](tasks/W009-effective-geometry-terminals.md#pm4-integration-20261104)。局部精确接触及物理连通草稿现已由W010验收集成；完整坐标、body/完整提取、标注、规则与发布继续后置。

**[W008 — 几何事实与基础占用](tasks/W008-geometry-base-occupancy.md)已验收，并通过[PR #62](https://github.com/LucianoHoult/Layauto/pull/62)合入main `16159c7edb2d085ab4987bff27ec11c5b5f53294`。** 合并tree与已审head一致，PM实际集成61项通过；原730项/40模块及包证据保持适用，见[W008 PM2](tasks/W008-geometry-base-occupancy.md#pm2-integration-20261103)。独立合并前review新增finding 0，剩余必须修正项0。内部索引不等于完整工艺坐标空间、物理连通或baseline。

**W007已验收并通过[PR #61](https://github.com/LucianoHoult/Layauto/pull/61)合入main `765ff864f4341b91996f70f25723411eebc0d6c2`。** 合并tree与已审head完全一致，PM实际集成39项通过；原553项/33模块、最终包及独立review证据保持适用，见[W007 PM2](tasks/W007-semantic-identity-normalization.md#pm2-integration-20261102)。已能形成器件/网络语义、独立目标差异与query身份/seeds，语义相同仍不代表整轮成功。

**W006已验收并通过[PR #60](https://github.com/LucianoHoult/Layauto/pull/60)合入main `221492eb72e10cf2e46f1d9c76cb992087806a97`。** 合并tree与已审head一致，实际集成25项通过；IPMR-01已独立关闭，原PM3的405项/21模块及新包证据保持适用，见[W006 PM4](tasks/W006-precontext-run-audit.md#pm4-integration-20261102)。正常输入仍只交接unsealed attempt，未把读取成功变成整轮成功。

**W005已验收，并通过[PR #59](https://github.com/LucianoHoult/Layauto/pull/59)合入main `4db3aa81d6f01496a680bdcb264afe99cd80f3f3`。** 合并内容与已审head完全相同，实际集成21项通过，原284项/typing/独立review证据保持适用，见[PM4](tasks/W005-input-reading-binding.md#pm4-integration-20261102)。IPMR-01/FR1均关闭；W003/W004样本及最小合同的验收和[PR #58](https://github.com/LucianoHoult/Layauto/pull/58)集成事实保留。

- 收口依据：[W003 P10](tasks/W003-m1-fixture-contracts.md#p10-w003-accepted)、[MR-078](tasks/W003/manual-verification.md#mr-078)；原MR答复不改写为用户逐项确认。
- 样本验收：[W004 PM3](tasks/W004-fixture-revision.md#pm3-20261031)，633e3fe实物与完整review/交付身份已核验；D1=A已落实，D2后置，D3身份映射分项保留。
- 独立要求复核与补修：[W004 PM5](tasks/W004-fixture-revision.md#pm5-20261102)接收06821ef的原要求复核；REQ-01的body rail整数截断已改为精确比较，并经定向回归及独立复核关闭。原fixture/答案/交付包与W005范围不变，不重开全量样本修订。
- 已后置：MR-040的配置机制精简；旧Virtuoso readback具体生产scope，分别在对应实现前处理。真实准入G1–G4仍阻塞真实M2，G5最迟M3；不阻塞W005的synthetic读取组件。
- 读取范围：MR-033-Q1/038-Q1所属parser/schema/safe-load检查已在W005组件中验证；完整运行审计、Stage2状态/坐标、CAS及Stage6交付继续按W005后续组合表保留。

## 恢复与版本身份

先读根[AGENTS](../AGENTS.md)、[README](../README.md)、[协作规则](collaboration/rules.md)及W014，回查W011 PM2、W007–W010组件合同、W003/W004现行判据和任务引用的架构原文。不要从已完成的W004–W010实施或补修prompt重新开始；各任务历史finding保留各自关闭依据。

| 用途 | 恢复依据 |
| --- | --- |
| W017 当前恢复 | 从含 [W017 PM1](tasks/W017-coordinate-occupancy-projection.md#pm1-acceptance) 的 main 恢复。方案合并 `20c6f4d`，交付 `4ffec13`；原型及审阅材料留作下一包的验收对照。 |
| W016 验收依据 | 从含 [PM3](tasks/W016-single-cell-analysis.md#pm3-integration) 的最新 main 恢复。产品合并 ef40ac4882c3207a1753723a367c21c331c53388，受审提交 2ef2c463241e7b62eddce5ca70071f61b6185392 |
| W015历史恢复 | 交付a73713bc8ff7e1e2d4cc61ab93fbd3ace178753d；已由PR72及PM1验收集成，原分支保留，不重启方案prompt |
| W014当前恢复 | 接手含PM2验收补记的最新main；产品merge f8280de44beacbca6b657627cbc5eed5f2b67bdd，已审head 39dba6f175fb02edab645756459403614a56b23f，冻结66f5b1e。原任务分支保留历史，后续另建分支，不重启旧prompt |
| W013当前恢复 | 接手含PM2验收补记的最新main；产品merge088ed3c718eb5a0703511ff6b214274f30052ff1，已审head da90a793cc1d1e45ae7f2de26d9e98766191428d，冻结2a45938。原codex/w013-net-annotation-coverage保留历史，不再执行旧prompt；后续任务另建分支 |
| W012 A2停止记录 | 原候选codex/w012-a2-private-typed-pack@6045d8f7e4d80e6d4bb794ed15717767a5e4cde0保留；[PM7](tasks/W012-capture-wire-performance.md#pm7-a2-stop)及停止回执，不作产品验收 |
| W012 A1最终集成 | main `08dd232139918dc97b0a6d255aad237eb844686a`，已审head`1a1459e3179e7bd234e4971c1969a6a78f387fd2`，冻结源`ca1f810c3c97376f71089d8b4054760ff198012f`；[PM4](tasks/W012-capture-wire-performance.md#pm4-a1-integration)及[集成回执](tasks/W012/A1/integration-receipt.json)，接手含验收补记的最新main；原分支保留 |
| W012 P1/P2调查 | 原分支`codex/w012-capture-wire-performance`、交付`5085f994f0bd4b0c39f7ac1ccdbcacc43d281720`及[PM1](tasks/W012-capture-wire-performance.md#pm1-investigation)/[证据回执](tasks/W012/pm-receipt.json)保留；调查本身已验收，现随PR #66集成，A1产品结果另见上行 |
| W011 最终集成 | main `59f2cda44e30779bb3e82346d71a389831314506`，已审head`9791c1e9eb6c7e3e1878067f045abcad4e4d0b7d`、冻结源`e89bdaa6a091f56cfaf7862dced7232d34e22514`；[PM2](tasks/W011-channel-identity-fin-count.md#pm2-integration)及[集成回执](tasks/W011/integration-receipt.json)，接手含验收补记的最新main；原分支保留 |
| 原已验收实物 | `633e3feef8062565019838f2d270e89b7f81c4ed`，原路径fixture/support/合同/报告及[交付附件](tasks/W003/delivery/w004-20261031/)齐全；helper后续补修见下行 |
| REQ-01补修 | 在`06821ef64ac710963dcc947861a374cd0fe9dd6d`上修复body helper并新增持久回归；[独立定向复核](tasks/W003/reviews/w004-req01-fix-review.md)绑定修复文件身份。原633e3fe包保留，不冒记其已含本补修 |
| 原始包身份 | SHA-256 `3cd7bc497391d76656e0327b415ec5c77ce26aa827423dc2b054654977173b39`；8,988项manifest、149路径重建、155文件snapshot及145项r3受审身份已核对 |
| W004历史集成 | `87fe5a5a87d0cbb1f97952f1485dac9a71416369`，PR #58保留原提交历史；合并tree与已审`f82ad14`相同，含REQ-01补修。接收见[W004 PM6](tasks/W004-fixture-revision.md#pm6-20261102) |
| W005产品交付 | `codex/w005-input-reading-binding@51d4d9d7b0d2715a5a2f3fe578615be4c59e74cb`；受审产品发布等价提交`cf35d97478cd78aa7ad707d18c9e37ceda10eafb`，源码/证据清单及发布映射随Git保存 |
| 原PM技术接收 | [PM接收回执](tasks/W005/pm-receipt.json)保存PM1对原交付的3.12测试、typing、重建/干净安装及身份核验；不能覆盖后续补修版本 |
| 当前补修交付 | `c69018dfd1b8eb67705753bb170ec3dcebb88e8f`；最终产品/回归提交`0a6de39e02947e3ae8af64a4dca9487ee8898ca3`，见[补修独立review](tasks/W005/ipmr01-fix-review.md)。原finding及复现保存在[原报告](tasks/W005/independent-premerge-review.md) |
| W005当前集成 | main `4db3aa81d6f01496a680bdcb264afe99cd80f3f3`，合并head `ef31139465d01c170ccaf081484d3bd7cf5ff858`；[集成回执](tasks/W005/integration-receipt.json)与[PM4](tasks/W005-input-reading-binding.md#pm4-integration-20261102)记录最终验收，原[补修接收回执](tasks/W005/ipmr01-pm-receipt.json)保留实际复跑及采用边界 |
| W006当前集成 | main `221492eb72e10cf2e46f1d9c76cb992087806a97`，已审head `2bdf5fa0b0a1004623ab90cf31ba04eca3c6abf5`，产品`f19ac0448a5d0111f799660bd7be043ebfd16e41`；[PM4](tasks/W006-precontext-run-audit.md#pm4-integration-20261102)及[集成回执](tasks/W006/integration-receipt.json)记录最终验收，原[补修接收](tasks/W006/ipmr01-pm-receipt.json)保留验证边界 |
| W007当前集成 | main `765ff864f4341b91996f70f25723411eebc0d6c2`，已审head `26dc70ce5dee76f275530f33ad585b459b2b8b5a`，产品/测试 `0f879f01acbeac033173d0b6c6257c376bb9272a`；[PM2](tasks/W007-semantic-identity-normalization.md#pm2-integration-20261102)与[集成回执](tasks/W007/integration-receipt.json)记录最终验收；原[PM接收回执](tasks/W007/pm-receipt.json)保留实际复跑与采用边界 |
| W008当前集成 | main `16159c7edb2d085ab4987bff27ec11c5b5f53294`，合并head `eb15a666010cf7f5fa82c97880a4d0e8f023fa8f`，产品`aced62b0adda35fe7bcd8284a7354badc5b03649`；[PM2](tasks/W008-geometry-base-occupancy.md#pm2-integration-20261103)与[集成回执](tasks/W008/integration-receipt.json)记录最终验收。接手包含这些合并后补记的最新main；原[PM1接收](tasks/W008/pm-receipt.json)和独立review保留历史事实 |
| W009当前集成 | main `8c60f6c6183aed79a08ec8bb232a31f918837f68`，已审head `218a1b833451d34a5db6cd8b3c6f3089cc9c3dd0`，产品`73e38df8f932bbb5bd9caf074b442ad2f5c286e9`；[PM4](tasks/W009-effective-geometry-terminals.md#pm4-integration-20261104)与[集成回执](tasks/W009/integration-receipt.json)记录最终验收及实际组合验证。接手包含集成补记的最新main；原PM1–PM3与失败材料保留各自历史事实 |
| W010当前集成 | main `84c54857a1b20b9fb29c9b5a73e7b8d686b6e736`，已审head `f99b59abc88305133661dd2a510fbcaf36a9c6c6`，产品`0f5029df935bc0acd106aad1bc2be81304d4f442`；[PM2](tasks/W010-local-contact-connectivity.md#pm2-integration-20261106)与[集成回执](tasks/W010/integration-receipt.json)记录最终验收和实际组合验证。接手包含验收补记的最新main；原PM1及交付/失败材料保留历史身份 |
| 历史材料 | 准备基线9f6735d，原技术实物0153505；MR-001–077、执行/review和旧PM记录保留各自历史事实。原包与既有受审实物不随PM状态整理改写 |

本机PM复核材料原位于`/workspace/work/w004-pm-receipt-kryfgf84/`，关键结果与身份另汇入[PM接收摘要](tasks/W003/delivery/w004-pm-20261031/receipt.json)随Git交接；临时全量目录不自动跨实例共享。W004–W009分支均已合入main并保留；W010亦已验收集成并保留分支；下一任务另建分支。

## 整体进度与下一步

主线仍是M0准入准备→M1保真无变化闭环→M2首次实际shrink→M3多器件整轮覆盖→M4可复现首版验收。**当前在M1内部，样本、读取、运行身份、输入失败记录、语义/目标差异及几何事实/基础占用、有效区域、局部物理图、有限FIN计量、本地网络区域标注和八端/外部body关系已集成；W023 已在 synthetic 样本上发布并读回第 0 版。W026 已在同一已发布快照上实算十条必需规则。W027 已集成全部目标判断及 Stage 5 正式检查和关闭。W028 已交付 GDS、CDL、JSON 和清单。W029 开始正式回读验证，后续节点完成报告和终态。** 不按任务编号或测试数量推算百分比。

| M1内的能力 | 当前结果 / 后续归属 |
| --- | --- |
| 可信样本与独立判据 | W003/W004已在synthetic范围验收 |
| 实际文件读取及来源绑定 | W005已集成 |
| run身份、读取审计与输入失败终结 | W006已集成 |
| 器件/网络语义、目标差异与query身份关联 | W007已集成 |
| 几何事实与基础占用索引 | W008已验收并集成 |
| 按工艺声明构建一维轨道和二维占用 | W018 已集成，当前覆盖 synthetic 样本；W019 已接入 W016 分析入口并通过阶段回归 |
| CUT有效几何与channel/端区 | W009已验收集成，63项组合验证通过 |
| 局部接触/connector/component及局部T05 | W010 已集成本地物理图和包围审计；W026 复用这些事实及 W014 的独立外部证据检查 T05 |
| channel 器件定位与 FIN 实测/有限参数核对 | W011已验收集成；正常5/7、mismatch 4对5、来源/范围及实际merge6项组合通过 |
| 本地网络区域标注/精确覆盖/冲突 | W013已验收集成；实际merge三路公开组合及5项边界检查通过，body未知保持 |
| 器件八端与synthetic外部body关联 | W014已验收集成；实际merge三路组合及5项边界检查通过，生产U06仍为设计 |
| 初始物理事实、逐层校验与第 0 版 | W020–W022 已完成同次捕获、不可变候选及逐层校验。W023 已在 synthetic 范围发布并读回第 0 版，通过阶段回归 |
| 已发布版本上的规则检查 | W026 完成 T01–T10 全套只读检查；T08 以物理分量核实必需互连 |
| 无变化的完整判定、只读GDS/CDL/JSON及报告/terminal | W027 已验收 Stage 4–5 无修改关闭。W028 已验收 Stage 6 文件及清单，W029 接续正式回读。报告和运行终态仍是 M1 的验收条件 |

W010/W011及W012 A1已验收集成，具有局部物理图及有限器件定位/FIN计量，并已降低已定位的hex瞬时峰值；示例coordinate与32×16见证仍不能充当完整运行坐标。A2已停止、不集成；W013网络区域标注与覆盖草稿已验收集成。其资源证据见任务记录，后续继续在方案及最早组合检查序列化/重建成本，资源明显放大时交PM，不无限扩大状态链。W014器件端子/source网络比较与现行synthetic外部body关联已验收集成，U06具体方案已接收但生产入口未实现；W018–W023 已完成 synthetic 第 0 版所需的坐标、逐层核验和原子发布。后续继续核对适用规则、无变化判定及运行输出组合；不把A1效果或FIN计数相等提升为完整M1/no_change。原drawn及W008 raw occupancy保持，外部body图形独立；生产输入/body任务派发前必须回查U06。

W006 处理封存前失败；W023 发布第 0 版，W026 在已封存的运行上提供按需规则查询。C13 的正式目标拒绝、无修改关闭及随后的 Stage 6 文件闭环按上述节点推进。

## 生产 parser 测试与真实缺项

W005已实现声明的synthetic文件读取组件，尚未验证真实生产方言或平台。后续可按实际支持范围准备由用户单向上传隔离服务器的测试包；无需等M1全闭环完成，也不将synthetic通过当正式生产准入。解析已有raw与实际调用Calibre获取query证据分别记录，前者不证明后者。

用户2026-11-02新增的“生产环境不提供body tapcell时应正确处理”已登记为[U06需求](roadmap.md#production-body-evidence)。生产读取测试与body能力任务须区分无本地tap、无外部上下文、可信替代证据、完全缺证明及已提供但错误的资料，明确可继续范围和缺项。W014已交具体场景方案；W015具体合同已接收，W016 的 synthetic 单 cell 分析入口已验收集成，可省略外部 body 资料；原有完整运行入口仍要求 body_context。首次生产测试准备和后续body任务派发前必须回查U06。

2026-11-03用户进一步明确：只提供待修改底层cell、tapcell与全局power rail定义在范围之外是实际使用场景。U06已补充本地已知端口/连接、上层net/电源关联与外部物理路径的区别，以及最小上下文和人工标注的证明边界；后续须考虑单cell分析/修改，不能仅用读取smoke覆盖此需求。开发负责先给出具体方案，当前无需用户逐项决策。

用户确认的隔离边界见 [环境记录](environment/remote-development.md#隔离生产服务器用户确认的边界)：向内只能上传代码，向外只能描述数值脱敏格式。目标机平台/Python/离线依赖、能否携带样本、允许反馈字段及内网真实验收回执尚未明确；PM可继续准备这些条件，不能默认为允许回传raw、结果、日志、hash或pass/fail。未决定公开PDK/VM投入，也未改变真实验收方式。

W002 E3 G1–G4仍阻塞真实M2；G5本系统live acquisition证据最迟M3齐备。Stage6 signoff延期不能消除这些门。真实证据可留内网，但PM不从脱敏格式或本地synthetic通过推断真实matched/live或生产准入。

## 历史验收入口

[W001](tasks/W001-v2-global-plan.md#6-pm-验收与交接pm) 保存独立规划review、PM验收和Git集成事实；[W002](tasks/W002-first-input-admission.md#pm-验收与交接pm) 保存已验收调查方案与后续条件。最小协作规范原稿为 `e57f2ddd3122892ad73f473803f2d16d2f632e87`，其完整验收入口保存在 `6eccdff99a4da64e46921d16a4c339198813bc78:docs/current-work.md`。

现行架构、协作规则、环境文档和任务记录各自承担唯一职责。W005组件证据只覆盖声明的读取范围；完整产品组合、真实工具/PDK及生产正确性仍待实际验证。
