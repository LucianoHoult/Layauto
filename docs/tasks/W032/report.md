# W032 独立核验报告：单 cell 无修改交付

**建议 PM 接收正常路径的取证，暂缓完整 M1 验收。** 在产品提交 `32e1e8c5415e6058acc65a9c98322b22399c555a` 上，`INV_M1_SYNTH` 从原始输入发布 v0，经全目标比较与十条必需规则检查，交付了 `no_change` 的三份核心文件和两份报告。按同一 run 读回的终态是 `terminal / requires_review`。另取两个已验收的坏输入，Stage 2 均能定位原因，使用者事后按 run ID 却读不到失败记录或拒绝终态。这阻塞路线图 R22。错接 body 电源轨的实际拒绝阶段也与 W003 合同不同。[本次正常读回](normal/trace.json) · [本次反例读回](rejection.json) · [任务卡 A1–A5](../W032-m1-no-change-acceptance.md)

## 使用者从哪里看

1. 先开**人读报告**。运行名是 `w032-normal`。当前与目标分别为 MN0 5/5 FIN、MP0 7/7 FIN。Stage 4 的 70 项规划观测覆盖完整语义与物理证据，目标差异为空。Stage 5 在同一快照检查 T01–T10，全部通过，以 `no_change` 关闭。初始化事件产生 v0，head 与 RunRecord 的 ECO 链均为空。[人读报告](normal/report.md) · [冻结 RunRecord](normal/run-record.json)
2. 开**终态读回**确定是否可以使用交付物。报告生成时的 `terminal_publication=pending` 描述写报告的时点。随后 `finalize_pipeline` 发布终态，`read_terminal(run, require_current=True)` 读到同一指针，head 为 `current`，部署结论为 `requires_review`。[易读的引用链](normal/trace.json) · [终态记录原字节](normal/terminal.json)
3. 开**机读报告**定位具体检查。`run` 连到 checkpoint、context、目标、快照、初始化事件、规划审计和规则审计。`validation.checks` 逐项列出执行、覆盖、证据、原因和策略结论。两份报告的回执各自列出 `written`、URI、字节数及 SHA-256。[机读报告](normal/report.json) · [ValidationResult](normal/validation.json) · [ReportingResult](normal/reporting.json)
4. 开**清单和三件实物**。按清单的 URI 读回后重算大小及 SHA-256，三项均吻合。GDS 为 2,678 字节，CDL 为 162 字节，布局 JSON 为 546,199 字节。下列短路径保存本次运行的原字节，原始发布路径保留在清单和报告中。[Manifest](normal/manifest.json) · [输出 GDS](normal/output.gds) · [输出 CDL](normal/output.cdl) · [布局 JSON](normal/layout.json)

## 这次读取了哪些输入

正式输入选用 W031 正常路径的 `synthetic_static_fin_context_no_change_v2`。样本准备先复制 W003/W004 的真实文件，选取 W022 全层坐标表，将 LI 的 x 轴设为一个 160 DBU 宽格，重算绑定。与仓库原样本相比，31 份被读文件中只有工艺入口、坐标表和 header 三份不同。三份准备后的实物与 W030 留档逐字节相同。GDS、双方 CDL、九份 raw、body、规则和策略均保持原字节。[输入及逐件 SHA-256](normal/inputs.json) · [准备及捕获入口](inputs.py) · [准备后的工艺入口](../W030/sample/tech.json) · [坐标表](../W030/sample/tech/layer-discretization.yaml) · [header](../W030/sample/query/header.json)

| 材料 | 本次怎样使用 |
| --- | --- |
| 设计和电路 | `source.gds` 是单 top 的 40 个 BOUNDARY。source CDL 产生当前电路，target CDL 单独产生不可变目标。两者的 MN0 行参数次序不同。外部 body 关系另有只读实物。[源 GDS](../../../tests/fixtures/w003_m1/source.gds) · [源 CDL](../../../tests/fixtures/w003_m1/source.cdl) · [目标 CDL](../../../tests/fixtures/w003_m1/target.cdl) · [body 输入](../../../tests/fixtures/w003_m1/body/context.json) |
| Stage 1 捕获 | `fixture-reader / dummy_fixture` 的 ToolRun 记录了 17 份 closure 文件、9 份 raw、header 和 4 份 normalized 缓存，共 31 份。四类 raw 分别是 instance xref、net xref、device regions、net regions。正式 parser 从 raw 解析后才核对缓存。复现逐件对照磁盘、捕获字节、读取事件和 header 中适用的摘要。工艺入口关联 drawn、derived、physical、formats、coordinate、rules，site 选取输出与验证策略。[捕获清单与四类 raw 映射](normal/inputs.json) · [原始 query](../../../tests/fixtures/w003_m1/query/raw) · [site](../../../tests/fixtures/w003_m1/site_config.yaml) |
| 独立答案和生成工具 | `spec.json` 给出构图配方，`oracle.json` 是另外编写的端子、分量及规则答案，`independent-design-answer.json` 是生成前的独立计算。本次样本从已验收的原始文件重走。夹具复制与坐标重绑在产品调用前完成，生成器及 W003 的示例 RunRecord/Snapshot 均未参与建版。[样本说明](../../../tests/fixtures/w003_m1/README.md) · [生成器](../../../tests/support/w003_generate.py) · [W003 记录样张](../W003/examples) |
| Stage 6 的 fixture 比较 | 导出完成后，`fixture_oracle` 另读 `expected/output.gds`、`expected/output.cdl`、`expected/layout.json` 和 `oracle.json`。本例还读取 `spec.json` 以将手写名称映射到矩形。实际参与比较的源摘要保存在 `validation.checks[3].details.source_refs`。其余检查独立读产物、当前语义与冻结引用。[本次验证](normal/validation.json) · [比较入口](../../../layauto_v2/validation/golden.py) |

单次调用顺序为 `prepare_inputs → publish_stage2 → run_stage5 → export_core_artifacts → validate_core_artifacts → report_success → finalize_pipeline → read_terminal`。每一步消费上一步的对象或引用。清单、验证、回执和终态均指向同一 RunRecord 和快照，最终引用与原文件摘要可交叉核对。[复现代码](reproduce.py) · [逐步引用](normal/trace.json)

## 两项实物核对

| 复核对象 | 输入、输出和独立对照 |
| --- | --- |
| M1 金属 MN 的面积 | 按独立设计表找到 `INV_M1_SYNTH` 的 stream key 9/0。独立 GDS 字节读取器在原件和输出中各找到一个闭合矩形，五个 XY 点均为 (0,48)、(45,48)、(45,58)、(0,58)、(0,48)。两份 GDS 的 REAL8 单位均支持 nominal 1 nm/DBU。由顶点求得 **45 × 10 = 450 nm²**。布局 JSON 的对应记录回指原 GDS 偏移 2352，XY 数据从 2372 开始。设计表是较早的独立设计计算，此处只用其 MN 坐标。该次输入字节身份取自实际捕获。[坐标答案](../../../tests/fixtures/w003_m1/independent-design-answer.json) · [GDS 实物](normal/output.gds) · [原 XY、单位和 JSON 指针](normal/trace.json) |
| MN0 的器件身份和 FIN 数 | 实际 raw iXref 第 9 行将 Q17 对到 MN0。源 CDL 第 3 行第 23 列、目标 CDL 第 3 行第 51 列与输出 CDL 第 2 行第 23 列均给出 **NFIN=5**，模型均为 TOY_N，D/G/S/B 依次为 Y/A/VSS/VSS。布局 JSON 的 `/state/channels/comparisons/1/fields` 保存物理测得的 5/1 和源字段位置。手写 oracle 对该器件给出相同的参数与端序。B 到电源轨的物理依据见下文 body 范围。[iXref 原件](../../../tests/fixtures/w003_m1/query/raw/iXref.temp#L9) · [输出 CDL](normal/output.cdl#L2) · [手写 oracle](../../../tests/fixtures/w003_m1/oracle.json) · [独立读取代码](facts.py) |

## M1 退出条件逐项核对

按路线图 §3 的 M1 行和共同验收门判断，§4 的 R 编号只计本次切片承诺的部分。下表的产品受测版统一为 `32e1e8c5415e6058acc65a9c98322b22399c555a`。历史阶段材料注明当时的实测或集成版本，供核对比较方法、反例及原因。W003 P10 接收的是 `633e3fe` 的 synthetic 样本、独立答案及拒绝见证。样张中的状态只是预期，产品状态以仓库读回为准。[路线图 §3](../../roadmap.md#3-里程碑与依赖) · [路线图 §4](../../roadmap.md#4-首版要求到验收的覆盖) · [W003 P10](../W003-m1-fixture-contracts.md#p10-w003-accepted) · [W003 正常与失败合同](../W003/contracts.md#正常与失败组合)

| 退出条件 / 架构、路线图 | 已核到的事实、判定范围 | 可复核证据 |
| --- | --- | --- |
| 工程输入准备与独立答案，R01/R08/R29 | 满足本例的 M0 工程前置。W004 对正常样本以独立整数/有理数计算、GDS/CDL 读回、器件端子及规则表验答案，并核了 116 份再生成文件。完整运行要显式选用 W022 逐层坐标、重绑 header。W028 正例另选 LI 单宽格。手写 oracle、spec、示例快照与生成器不进入产品状态构造。 | [W004 技术验收](../W004-fixture-revision.md#pm3-20261031) · [独立答案与合成范围](../../../tests/fixtures/w003_m1/README.md) · [完整坐标来源](../W022/layer-discretization.synthetic.yaml) · [W028 样本准备](../W028/example.py) |
| §2.2 实际读取、单位及同源绑定，R02–R06/R08 | 已满足所选 flat BOUNDARY、toy CDL 与 dummy query 子集。先登记 attempt，实际读入原始 GDS、双方 CDL、四类九份 raw、工艺和策略。坐标来自 GDS integer ticks 与 REAL8。raw 经 parser 后才与可选缓存核对。坏终止符可沿 ParseResult 找到失败输入。 | [架构 §2.2](../../architecture.md#22-stage-1输入证据获取) · [W005 原始输入、坏 raw 与第二合法样本，`4db3aa8`](../W005-input-reading-binding.md#pm4-integration-20261102) · [W006 失败引用断言](../../../tests/contracts/test_w006_pipeline.py) |
| §2.3 当前事实、分层初始化和 v0，R06/R07/R09–R13/R18/R20 | 正常路径满足。从 GDS 和工艺算子得到原图、有效区域、占用与局部连接，再结合 CDL/query 确定器件和网络身份。两个外部 body 关联另有同源的只读 context 作证。当前电路与独立目标分开。15 层各有声明，10 层保留原图、5 层固定外框，显式跳过投影的原图仍保留。初始化事务一次发布 v0、事件、head 和上下文。新 run 可复用同版，重绑不同输入会拒绝。 | [架构 §2.3](../../architecture.md#23-stage-2事实归一化与-layout-state-构建) · [W020 事实与来源](../W020/readiness.md) · [W022 分层验收](../W022-layer-initialization-checks.md#pm2-integration) · [W023 发布、复用及 1 DBU 反例，`1a18b1f`](../W023-atomic-baseline-publication.md#pm2-integration) |
| §2.4–2.6 全目标判定、必需规则及关闭，R14/R16/R20/R21 | 正常路径满足。Stage 4 逐项对照目标、当前语义与物理提取，C13 的目标长度改变，C16 的声明为 5 FIN 而实计 4 FIN，两者都不能关闭为 no_change。Stage 5 在同版正式检查 T01–T10，再比较 head 并关闭。C14 的 4 nm 间距低于 5 nm，C15/T05 包围也单独有反例。正常 `no_change` 保持 v0，空 ECO 链，无虚构提交。 | [架构 §2.4–2.6](../../architecture.md#24-stage-3约束上下文初始化) · [W026 十条规则](../W026-connector-enclosure.md#pm2-integration) · [W027 分例实测](../W027/sample-results.jsonl) · [关闭集成与缺测量对反例，`7802d9c`](../W027-no-change-closure.md#pm2-integration) |
| §2.7 三件只读导出、独立回读、自一致性与审计，R23–R25 | 正常路径满足。清单绑定 GDS/CDL/JSON 的实际字节。ValidationResult 对齐 run、快照、链、清单及本次验证策略，自一致性、fixture 与审计可分别定位。W029 错 CDL 反例的清单摘要仍正确，但电路语义和独立样本两项失败。相同网络的漏极错接亦能定位。 | [架构 §2.7](../../architecture.md#27-stage-6artifact-export-与-validation) · [W028 导出中断，`8d1b3b6`](../W028-core-artifact-export.md#pm2-integration) · [W029 两组实物反例，`acbb423`](../W029/pm03-integration.json) |
| §2.7 两份报告及终态，R24–R26 | 正常路径满足。报告回执记录两件文件各自的 URI、大小与摘要。机读报告能逐项对应冻结的验证。通过 run id 从同一 terminal pointer 追到 closure、原 v0、RunRecord、清单、验证与两份报告。策略把本例汇总为 `requires_review`。必需检查或报告故障为 `reject`。 | [W030 实际报告及失败保留，`419db08`](../W030/pm03-integration.json) · [W031 同版两次终态，`32e1e8c`](../W031/integration/combination.json) |
| 单进程竞争、幂等与失败收口，R20/R22/R24 | 初始化、关闭和终态的竞争与同键重放有证据。切换前存储失败能保留已关闭状态，同键异内容冲突，要求最新时在读时核对 live head。**失败生命周期仍有缺口**。W006 对 parser 失败可冻结记录并发布拒绝。输入已就绪后，Stage 2 拒绝可留下未封存 attempt 和输入审计，未形成 W003 要求的失败终态。错接 body rail 的实际拒绝阶段也与 W003 约定不符。这一项阻塞完整 M1。 | [本次两案读回](rejection.json) · [W003 失败合同](../W003/contracts.md#正常与失败组合) · [W023 失败后只有输入审计的合同](../../../tests/contracts/test_w023_publication.py#L232-L252) · [W027 关闭、重试和竞争](../../../tests/contracts/test_w027_boundaries.py) · [W031 存储/竞争/最新读取](../../../tests/contracts/test_w031_publication.py#L226-L407) |
| 工程验证与复现，R27–R29 | M1 已有模块所有权检查、样本生成与独立答案、阶段 typing/安装记录及该合并版全量。双解释器全量的来源和环境见本报告的复用记录。M4 负责声明环境的最终安装/CI/跨环境复现。 | [W021 模块依赖复核](../W021-proposed-initial-state.md#pm1-receipt) · [W031 工程交接](../W031/handoff.md#复跑与分工) · [W031 矩阵](../W031/integration/stage-matrix.json) |

Stage 2 的分项证据可沿依赖回查。W007–W011 从源语义和原始图形建立有效几何、局部连通、器件身份和 FIN 计量，W012 核对输入捕获与 wire 重建，W013–W014 完成标注与端子关系。W015–W019 的单 cell 分析和工艺占用查询提供独立读法，W020–W023 才将完整运行的事实装入同一基线。W024–W026 的检查器由 W027 在该版本上调用。[W011 器件和 FIN](../W011-channel-identity-fin-count.md) · [W012 捕获与重建](../W012-capture-wire-performance.md) · [W014 端子与 body](../W014-terminal-body-relations.md) · [W019 单 cell 占用](../W019-single-cell-occupancy-query.md) · [W020 事实组装](../W020/readiness.md) · [W025 有效 LI 间距](../W025-effective-li-spacing.md)

## 失败时使用者还能读到什么

W003/W004 冻结了两组答案。一组是 22 个编号反例及 7 个外部 body 补例，规定输入应触发什么问题。另一组是 8 种失败记录组合，规定从 run 能找回什么。下表引用阶段实测、实物或已纳入 W031 全量的合同断言。历史运行各有自己的 run ID。Stage 2 的两项 W032 反例在表后给出。[输入与预期阶段](../../../tests/fixtures/w003_m1/failures/cases.json) · [八类记录合同](../W003/contracts.md#正常与失败组合) · [样本验收范围](../W003-m1-fixture-contracts.md#p10-w003-accepted)

| W003 失败类 | 阶段、触发条件与实测后果 |
| --- | --- |
| `pre_context` | Stage 1 的 C02 缺 `END OF RESPONSE`。能按 run 读到成功读取坏 raw 的 ToolRun、失败 Parse、已完成 evidence、带位置的 `MissingTerminator`、最小 failure RunRecord、closure 和 `terminal/reject`。此时尚无 context、baseline 或产物。C01–07、C11–12、C17–18、C21–22、缺 body 文件及 body 来源错绑均有读取层反例。Stage 2 才能识别的 C08–10 见表后实测。[W006 原实跑与命令](../W006/integration-receipt.json) · [按文件的读取断言](../../../tests/contracts/test_w005_inputs.py) |
| `sealed_no_publication` | C13 在 Stage 4 找到 MN0 的 L 从 4n 到 5n，留规划审计。C16 电路声明 5 FIN、几何实计 4，也在 Stage 4 拒绝。C14 的 M1 间距 4 nm 小于 5 nm、C15 的包围余量 −3 nm 小于 1 nm，均在 Stage 5 留规划和规则两份审计。C13/C14 的终态读回为 reject，原 v0 可读、ECO 链为空，无正常导出。外部 body 几何补例另见下文。[C13 终态](../W031/sample/stage4.json) · [C14 终态](../W031/sample/stage5.json) · [C13–16 实物断言](../../../tests/contracts/test_w027_cases.py) |
| `run_record_freeze` | Stage 5 关闭时注入 RunRecord 构造失败，得到 `run_record_freeze_failure` closure 和 `terminal/reject`。仍能读到 StageFailure、稳定 v0 及两份审计。RunRecord 为空，无正常清单、验证或报告。[冻结失败读回](../W031/sample/freeze-failure.json) |
| `export_failure` | Stage 6 的输出单位导致一个坐标变成 165/2 tick。终态为 reject，沿关闭记录可读原 `no_change`、v0、空链及出错矩形的位置。成功清单、正常验证和报告均缺席。W028 编码测试采用 C19 的 2 nm/tick 和 C20 的 10⁻⁹ nm/tick，分别检出非整数和 signed 32 位溢出。此处复用相同策略参数的编码结果及 W031 的公开导出终态，两种原 overlay 的整轮运行未单独复测。[导出失败读回](../W031/sample/export-failure.json) · [精确转换及越界断言](../../../tests/contracts/test_w028_export.py) |
| `check_fail` | Stage 6 注入错 CDL，实物第 2 行 MN0 的 NFIN 为 6，预期 5。原 `no_change`、清单、验证及两份报告均可读。4 pass、2 fail、5 deferred，因 `SELF_CONSISTENCY_VIOLATION` 终态 reject。[错误 CDL](../W031/sample/wrong-cdl-trace/output.cdl) · [验证 wire](../W031/sample/wrong-cdl-trace/validation.json) · [运行读回](../W031/sample/wrong-cdl.json) |
| `check_error` | Stage 6 清单发布后移走 GDS。原 RunRecord、清单、两份报告可读，验证为 4 pass、2 error、5 deferred。`REQUIRED_READER_ERROR` 导致 reject。清单中的 URI 仍能说明哪份文件消失了。[缺件读回](../W031/sample/missing-gds.json) |
| `reporting_failure` | Stage 6 必需 JSON 报告路径被占用。验证仍为 `requires_review`，Markdown 实写成功，回执分别记载两文件的状态。终态因 `REQUIRED_REPORT_WRITE_FAILED` 拒绝。缺 GDS 并同时阻挡报告时，终态保留验证和报告两个原因。[单项失败](../W031/sample/report-failure.json) · [两项失败](../W031/sample/both-failures.json) · [32e1e8c 组合读回](../W031/integration/combination.json) |
| `terminal_storage_failure` | 进程内仓库切换前注入 I/O 错误，调用者收到 `PublicationUnavailable`，原 Stage 5 关闭记录及 attempt 仍可读，本次没有终态指针。恢复后同请求可再发布。切换后丢响应，同一请求可重放已发布根。竞争者先发布时，诊断可见竞争者的根。断电恢复留给持久化 profile。[故障注入与读者断言](../../../tests/contracts/test_w031_publication.py) · [14 项发布合同实测](../W031/checks/atomic.txt) · [独立并发读回](../W031/review-results.json) |

## Stage 2 失败记录的缺口

在干净的 `32e1e8c` 工作树，分别把 W003 实际替换文件应用到原样本，补齐 W022 坐标并重绑。两个独立 run 都完成 `prepare_inputs`。调用 `publish_stage2` 后，整个仓库观测与调用前完全相同。共同可读的是 ToolRun、成功的 Parse 和九类 evidence。attempt 均为 `unsealed`、revision 1，head 及终态指针均为空。两案都没有发布 ECO 或产物。[两例复现入口](rejection.py) · [本次仓库读回](rejection.json) · [架构对 seal 前失败的要求](../../architecture.md#L324)

| 本次输入 | 独立合同 | 本次公开入口的实际结果 |
| --- | --- | --- |
| C08 `mapping_many_to_one` | `pre_context`，有失败 RunRecord、StageFailure 和 `terminal/reject` | `query/raw/iXref.temp:10` 的 Q93 与 Q17 均对到 MN0，使 MP0 缺少一对一关联。调用抛出 `Stage2AssemblyError / UnsupportedDeviceCardinality`。调用者能从异常读取此处位置，仓库中只有成功的输入审计。 |
| `body_wrong_rail` | `sealed_no_publication`，有稳定 baseline、失败记录和拒绝终态 | `body/context.json#/associations/0/expected_semantic_rail` 与独立观测的 rail 不符，`terminal_relations` 在 seal 前抛出 `BodyTargetRailMismatch`。既无 baseline，又无可按 run 找回的失败。 |

- **C08–C10 的 source 准入。** W003 要求 pre-context 的失败记录与终态。多对一、multi-finger、归并输入在 Stage 1 语法读取后交给 Stage 2。W007 分别验证了 `UnsupportedDeviceCardinality`、`UnsupportedFingerCount`、`UnsupportedDeviceReduction`，其交接明确把 RunRecord/终态留给后续集成。`publish_stage2` 在组装失败时直接抛出异常。`finalize_precontext_failure` 只接受已冻结为 failure 的 checkpoint，Stage 1 成功留下的则是 inputs_ready。使用者按 run 查不到这次拒绝。最小修订是将 seal 前的 Stage 2 拒绝连同原始位置、已完成的捕获及审计原子关闭为失败，保持重试幂等，避免产生任何版图或清单。[W007 边界及实跑](../W007-semantic-identity-normalization.md#pm2-integration-20261102) · [公开发布入口](../../../layauto_v2/pipeline.py#L240-L275) · [仓库关闭前置条件](../../../layauto_v2/repository/publication.py#L622-L648)
- **已提供但不成立的外部 body 关系。** W003 将错类型、未接续、多义、包围不足、接错 rail 五案列为 `sealed_no_publication`。W014 的组件合同逐案保留对应的错误和来源。W026 在正式发布入口实测包围和错 rail 两案，实际停在 seal 前的 `terminal_relations`，能读到捕获，未发布 head。本次没有发布含错误关系的版图，合同要求的失败记录与拒绝终态仍然缺失。建议由 PM 裁定失败阶段，可以按现行合同保留经认证的本地事实、在封存后正式拒绝外部关系，也可明确修订合同为 seal 前拒绝。两者均须能按 run 查到真实阶段和原因，错误 body 不能获验证通过。[W003 body 约定](../W003/contracts.md#w004-bodyowner与检查范围补充) · [五个组件反例](../../../tests/contracts/test_w014_relations.py) · [错 rail](../../../tests/contracts/test_w026_devices.py) · [包围不足](../../../tests/contracts/test_w026_package.py)

## 单 cell 的 body 与外部验证

W016 的只读输入可省略外部 body。正常读回有 14 个本地节点、8 条边、6 个本地分量，MN0/MP0 分别量得 5/7 FIN，六个 D/G/S 可与 source 对上。两个 B 的 observed net 为空，比较为 `indeterminate`。父级连接为 `unknown`。手工声明只记录预期。此入口不做 target 比较、baseline、ECO 或导出。正式 M1 输入选用了绑定同一 source GDS、top、frame 和工艺算子的六图形只读 `body/context.json`。它支持 MN0.B → VSS、MP0.B → VDD 两个外部关联。本地 BN/BP 仍是独立分量，外部图形不并入本地图或导出。这个证据来自合成样本。[W016 验收](../W016-single-cell-analysis.md#pm3-integration) · [无 body 与有 body 的并列断言](../../../tests/unit/test_analysis_api.py) · [正式输入](../../../tests/fixtures/w003_m1/body/context.json) · [独立答案](../../../tests/fixtures/w003_m1/oracle.json)

正常运行的六个本地检查通过、两份报告写成。冻结策略中以下五项均为 `deferred`、coverage `none`，耗时和返回码为 null。生产准入字段为 false，终态处置为 `requires_review`。[冻结的策略原件](../../../tests/fixtures/w003_m1/validation_policy.json) · [本次终态](normal/trace.json) · [本次逐项验证](normal/validation.json)

| 延期项 | 尚缺的外部证据 |
| --- | --- |
| `calibre_drc` | 绑定实际 GDS、Calibre build 和 PDK/deck 的 DRC 执行与结果。 |
| `calibre_lvs` | 同源 GDS / CDL、目标、deck 及新 xref 的 LVS 匹配回执。 |
| `production_downstream_open_syntax` | 独立生产工具和所选 profile 对真实交付文件的打开、语法读回。 |
| `virtuoso_dry_run` | Virtuoso 环境中按快照定位 shape，验证匹配、歧义、缺失和返回码的 dry-run。 |
| `virtuoso_readback` | 旧生产 readback 的实际操作及判据仍待明确，真实回执缺失。与 dry-run 分列。 |

## W031 证据复用范围

W032 原分支起点为 `367ca0b42d356a2c9d16c0bcd4829c792688d029`。相对指定产品基线只增加或变更八份文档和阶段证据。已核 `layauto_v2` 树为 `0dd8ba1b9625991ce3160f76e7cfe206a339388a`、`tests` 树为 `47dd979378d166c0032dfd4086905661b17d4303`、`pyproject.toml` 为 `b0051b76abd86c85f61f0c46094b6bbd0143d8e9`。下表直接采用 W031 在产品基线完整树 `031f1bcf0e10794febc84d3c2f32b0b121e18846` 上的记录。[阶段验收](../W031-stage6-terminal-publication.md#pm03-integration) · [矩阵收据](../W031/integration/stage-matrix.json) · [完整日志归档](../W031/integration/stage-matrix.tar.gz)

| W031 环境和命令范围 | 历史结果 |
| --- | --- |
| Python 3.10.22，`pytest tests` | 2,263 项正式测试、8 项子测试通过，退出码 0 |
| Python 3.12.14，同一范围 | 2,263 项正式测试、8 项子测试通过，退出码 0 |

两环境记录的 pytest 9.2.0、PyYAML 6.0.4、gdstk 1.0.2、KLayout 0.30.14 一致。本次重算了归档和全部 16 个成员摘要，逐项比对两份有序收集清单、通过的测试 ID 和 8 个子测试。有序清单 SHA-256 为 `cc9c72f4d4cb05131879d4dab0128504380ac06957c227cbf4b6ce905c8bdf0b`。W031 的两次组合运行已证明同版快照、同键重放、head 保持以及双失败原因保留。本次额外执行仅覆盖同一正常 run 的原始文件到终态跟读，以及两个 Stage 2 拒绝的记录去向。历史全量验证了已有断言，W003 对失败终态的期望仍须从公开读取入口核验。[W031 组合脚本](../W031/integration/combination.py) · [组合结果](../W031/integration/combination.json)

## M2 首次 shrink 的真实资料与准入

当前可访问的正式材料只支持该 synthetic 无修改样本。W002 的真实 profile 准入仍未关闭。建议 PM 对同一小 cell 按下表索取一套可共享的材料，逐件登记版本、来源、hash 和相互绑定关系，再决定是否能采用候选 `explicit_static_fin_plus_active_window`。[W002 E2 候选准入矩阵](../W002-first-input-admission.md#e2-具名候选准入矩阵) · [W002 E3 最小索取包](../W002-first-input-admission.md#e3-真实证据缺项与最小索取包)

| W002 条目 | 缺少的实物与核准条件 |
| --- | --- |
| G1 设计 baseline | 设计持有人提供同源 source GDS、source CDL、目标意图或 target CDL、top/层级，以及 include、library、model、preprocess 的递归闭包（为空也记录）。逐件 hash、核 top、可完整解析。目标版图 golden 可选。 |
| G2 model 与工艺 | 工艺持有人提供版本化 model、工艺和 deck。解释 NFIN/NF/M 各轴、默认值、单位、D/G/S/B 顺序及 S/D 对称条件。给出 finger/reduction 设置、层映射及 derived/trim、精确 nominal DBU 与规则来源。要能证明单指、版图与电路一一对应、无器件归并。 |
| G3 匹配的真实 query | LVS 运行者提供与 G1 相同的源文件、query DB/run id、工具版本、deck/map/runset/options 闭包、完成和匹配日志、四类原始输出。保留命令/模板、单位、精度、质量、转义与终止条件，能从 raw 重解析并校验 header。同一 profile 名不能建立这组绑定。 |
| G4 可执行物理操作 | 工艺/单元设计者提供 effective FIN/active/channel、器件/体区提取配方、计数器与独立答案、LI/VIA0/M1 修补及宽度/间距/包围/延伸规则，逐层 lifecycle、固定 frame、body 和 halo。须可验证不触 halo，或有完整邻接上下文及对应检查。 |
| G5、G6 的后续归属 | G5 为 M3 的 Stage 1 现场 Calibre adapter 门，需有授权主机/DB/license、模板和实际执行记录。取得 G3 可先验证真实捕获的来源和重解析。G6 仅在出现 top 改名、opaque directive 等实际消费需求时，以真实调用确认输出约定。 |

M2 依赖 PM 接收 M1 并关闭 G1–G4 的真实准入。首个候选可取一个 required `fins_per_finger` 缩小，例如 5→4，尺寸以真实资料为准。核准时须分别从 parent/candidate 提取 before/after，验证其他轴、器件、端子、frame/body/halo 保持。对 OD 与必要 LI/VIA0/M1/marking 修补给出具体操作，在变化范围及其依赖上做精确必需检查，最终刷新后复检，整轮只发布一次，再读回 GDS/CDL/JSON。缺操作、规则、独立判据或范围闭包就拒绝该候选，保留零 ECO。R15/R17/R19 和 R14/R16/R18/R20 的“实际修改”义务自 M2 起核。[W002 E4 操作、范围与反例](../W002-first-input-admission.md#e4-m2-物理依赖与可复核边界) · [路线图 M2 出口](../../roadmap.md#3-里程碑与依赖)

## PM 复现

从 W032 分支的仓库根目录运行下列命令。用独立工作树固定产品、夹具和历史准备脚本。W032 只提供编排与独立读回。这里使用 Python 3.12.14 和 PyYAML 6.0.4，与本次 Linux 实测一致。

```sh
review_dir="$(pwd)/docs/tasks/W032"
trial="$(mktemp -d)"
git worktree add --detach "$trial/product" 32e1e8c5415e6058acc65a9c98322b22399c555a
python3.12 -m venv "$trial/venv"
"$trial/venv/bin/python" -m pip install PyYAML==6.0.4
cd "$trial/product"
export PYTHONPATH="$PWD:$PWD/tests/contracts"
"$trial/venv/bin/python" -B "$review_dir/reproduce.py" "$trial/run"
"$trial/venv/bin/python" -B "$review_dir/rejection.py" > "$trial/rejections.json"
```

正常入口退出码为 0。打开 `$trial/run/normal/trace.json`，按 `run_links`、`facts` 查记录。准备后的 31 份输入及原路径产物均在 `$trial/run/input/`。新的绝对输入目录进入捕获记录，检查耗时也进入验证记录，所以复现应比对本轮引用自洽、字节与本轮收据吻合、物理量及处置一致。独立反例入口在本基线的预期退出码为 **1**，两例均有 `contract_matches=false`。原始输出是 JSON。使用者可从新目录另起一轮复核。[正常入口](reproduce.py) · [失败入口](rejection.py) · [本次失败输出](rejection.json)

**交 PM 的决定。** 正常合成无修改交付、五项外部延期的披露、已有并发与幂等证据均可单独接收。建议先派发 Stage 2 拒绝记录与 W003 body 失败阶段的修订，再以这两个小反例复核终态、来源和无 ECO 的承诺，并按修订实际影响补测。M2 的真实材料可并行收集。完整 M1 是否验收由 PM 决定。
