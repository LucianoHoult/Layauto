# W034 执行交付，待独立 Review / PM 验收

本地执行分支 `codex/w034-stage2-failure-closure`，起点是无改动的 work，HEAD 与当时远端 main 均为 `e72f8f6fd71f149193221fc9192d879096ea3939`。已核对本地记录、远端 w03 系列分支和 W032 资料，未见 W034 占用或任务卡。仅保留工作区修改，未提交、推送或合并。正式任务卡和验收状态由 PM 维护。

[实施前方案](plan.md) · [独立方案复核](plan-review.md) · [实跑、复现及源码身份](verification.md) · [校验清单](SHA256SUMS)

## 从 Run ID 读回

`prepare_inputs` 成功后保留 `Stage2Request.from_ready(...)`。调用 `publish_stage2` 得到 SealedContext 才继续后续阶段。得到 PipelineResult 即可按下列路径读回。收到 PublicationUnavailable 时保存现场并用原请求重试，同一个进程里的同一仓库才有这些记录。[公开示例](../../../README.md#publish-or-reuse-a-stage-2-baseline)

```python
terminal = repository.read_terminal(run_id)
assert terminal is not None and terminal.deployment_disposition == "reject"
closure = repository.read(terminal.closure_ref)
failure = repository.read(closure.failure_ref)
checkpoint = repository.load_checkpoint(run_id)
assert checkpoint.completed == closure.completed == failure.completed
tool = repository.read(checkpoint.tool_ref)
print(failure.stage, failure.code, failure.source, failure.message)
if closure.closure_kind == "with_run_record":
    record = repository.read(closure.run_record_ref)
    assert record.failure_ref == closure.failure_ref
else:
    print(repository.read(closure.freeze_failure_ref))
```

## A1 实测与根因

原 W032 核验分支 `codex/w032-m1-no-change-acceptance@00c6ff7f79ae5ef19cbdd036c4437c0b8212b0df`，只读运行其脚本。四例从 W003/W004 临时副本应用原有替换文件，选取 W022 全层坐标并重绑，预算 400。逐项输入来源、行列、摘要及仓库内容种类见[原两例](before.json)和[扩展两例](before-extra.json)。修复后见[同一 W032 脚本](after.json)、[C08–10 合同检查](../../../tests/contracts/test_w034_stage2_failure.py)及[错轨检查](../../../tests/contracts/test_w026_devices.py)。

| 真实输入 | 原 Stage2AssemblyError / terminal_relations 及位置 | 修复后 StageFailure 与合同 |
| --- | --- | --- |
| C08 mapping_many_to_one | UnsupportedDeviceCardinality，query/raw/iXref.temp 第 10 行，MP0 缺一一关联 | stage2，原 code 和位置，符合 pre_context |
| C09 multifinger | UnsupportedFingerCount，source.cdl 第 3 行第 30 列，字节偏移 134 | stage2，原 code 和位置，符合 pre_context |
| C10 device_reduction | UnsupportedDeviceReduction，query/raw/iXref.temp 第 11 行 | stage2，原 code 和位置，符合 pre_context |
| body_wrong_rail | BodyTargetRailMismatch，body/context.json 的 /associations/0/expected_semantic_rail | stage2，原 code 和字段，仍与 sealed_no_publication 不符 |

| 按 run 观察 | 修复前 | 正常写入失败证据后 |
| --- | --- | --- |
| 输入 | inputs_ready，ToolRun completed、Parse success、9 份 evidence，无 failure_ref/finalize_request | 同一 checkpoint，全部捕获字节、摘要、事件、Parse 与 9 份 evidence 可读，不改写 Stage 1 |
| attempt | unsealed revision 1，抛错前后 repository.snapshot 相等 | terminal revision 2，保持原 checkpoint_ref，无 context |
| 新增内容 | 无 RunRecord，无 PipelineResult | 一次根切换，新增 attempt、stage_failure、run_record、closure、pipeline_result 各 1 和一条幂等回执。RunRecord.status 为 precontext_failure，终态 reject |
| 布局和产物 | 无 head、无 baseline、无 ECO、无产物 | 仍无，require_current 因无快照报 HeadConflict，正常导出报 RunNotClosed |

原因在编排和发布的衔接。W007 的语义准入在 terminal_relations 内执行，物理关联也汇入同一结果。W020 在组件拒绝或预算超限时抛出带原结果的异常。W023 的逐层准备还可抛 InitializationRejected。旧 publish_stage2 未处理这些结果，正常发布从未执行。W006 的 finalize_precontext_failure 只接受原先已判失败的 checkpoint，成功捕获没有这份请求。重复 prepare_inputs 只会再次交付 InputsReady。W031 正常终结又要求已有 Stage 5 关闭记录。

## A2–A3 方案落地与边界

* Pipeline 仅在新 lineage 的组装及准备边界识别下表的带位置拒绝，随后以中立 StageFailure 调用仓库。实际 stage 为 stage2，message 带组件名。沿用 W006 单主因记录，按原组件或逐层检查顺序取第一条可定位问题，保留原类别、原因、SourceRef 和已完成输入审计。未持久化所有私有中间草稿及次要问题。只读 assemble_stage2 和 InitializationTransaction.prepare 继续抛出原组件异常。
* 私有 _reject_stage2 复用 Stage2Request 的 initialize/run/key 和 canonical digest。仓库先查回执，首次再校验 phase、mode、revision、lineage、head、checkpoint 与捕获链，要求失败的来源 URI/SHA 和 completed 匹配。一次 CAS 同时写入失败证据、attempt 指针和回执。W006 与此路径共享 _close_precontext，原 Stage 1 finalize 仍需原 failure checkpoint。未开放任意业务方关闭 unsealed 的入口。
* 同请求先重放原引用，不依赖文件或当前 head。改预算同键报 IdempotencyConflict，终态后新键报 TransitionConflict。换输入或提高预算需另建 run。成功 initialize 和已有 head 的 seal_context 仍返回 SealedContext。Stage 6 结果不可用作 Stage 2 回执。新行为只作用于正式发布入口，历史 W026 pm_inputs.py 中捕捉异常及要求整个仓库不变的探针限原版本。
* 仅 RunRecord 构造失败触发 run_record_freeze_failure，保留原 StageFailure 和独立构造原因。run_record 实际写入已移出构造异常域。写入或切换出现 OSError 后只凭同请求回执确认，无法确认则返回 PublicationUnavailable，保留 pending_failure、已知 completed 和基础设施异常链。即使诊断读取也不可用，仍保留这些已知引用。根切换前无局部证据可见，切换后丢响应可幂等恢复。只承诺进程内原子可见性。

| 路径 | 处置 |
| --- | --- |
| GeometryInputError、ProjectionConfigError | 使用原 issue，分别标示 geometry_input、projection |
| Stage2AssemblyError | geometry、effective、local_connectivity、terminal_relations 取原 issue，包含 C08–10、身份和物理关联等拒绝。occupancy 的 resource_limit 记 FragmentBudgetExceeded、需求/预算与首次超限图形 |
| InitializationRejected | 仅失败层的 drawn、lifecycle、frame、projection 问题或投影 diagnostic 的实际 status 与原图形位置。无定位的内部不一致透传 |
| 内部异常与中断 | 不把普通 ValueError、断言、跨对象 ProjectionBindingError 或其他未识别异常当输入拒绝。KeyboardInterrupt/SystemExit 传播。架构 §11 与 W003 的总入口 InternalStageFailure 义务未在本轮扩展到所有意外异常 |
| 仓库冲突与正常发布故障 | RepositoryConflict 透传，既有 head 的绑定差异仍报 BindingConflict。正常发布的存储异常沿用 W023 传播语义，不能冒充业务拒绝 |

## A4 请 PM 裁定外部 body 阶段

反例只改 MN0 声明为 VDD，独立轨观测仍为 VSS。[body 判定](../../../layauto_v2/derive/body_relations.py) 先保存独立观测和 claim mismatch，再经 [terminal_relations](../../../layauto_v2/normalization/terminal_relations.py) 汇总为 issue，[Stage2Facts](../../../layauto_v2/normalization/stage2.py) 在准备 v0 前拒绝。[架构](../../architecture.md) §2.1、§2.3、§2.6 规定 Stage 1/2 完成才可 seal，新 lineage 的 v0 和 seal 同步；§3 的物理图不能由标注改写。当前缺合法 seal，不能伪造 sealed 状态或放宽准入。

[W003](../W003/contracts.md) 的 W004 补充规定缺算子、上下文或绑定错误早拒，外部几何、类型、歧义、包围和 rail 失败应 sealed_no_publication，保留稳定 baseline。[W026](../W026-connector-enclosure.md) 的包围用例明确早拒，错轨用例也要求无 head。W034 按现有行为补真实失败链，W032 的原判据仍报 false。

1. **推荐保留 W003，单列协调 W014、W023、W026 和 W027 的任务。** 先证明本地状态、捕获与外部观测本身完整可信，把外部声明违例作为独立、可冻结的未通过证据。仅在能合法建版时原子发布 v0 和 seal，正式目标或规则检查保留 T04/T05/T08 的原 code 和精确字段，Stage 5 关闭为 sealed_no_publication，W031 无导出终结。不能仅留通用 RuleViolation。需复核五类反例、已有 head 复用、后续误用阻断和所有依赖已认证 body 的消费者，调整已确认的早拒行为须先裁定。
2. **替代方案** 由 PM 提请确认修改 W003 相关阶段为 pre_context，保留当前物理准入、无 head 和拒绝记录。影响是使用方没有稳定 v0 可查，原阶段对照及相应合同需正式更新。不能以当前读回替代该决定。

## 修改范围和下一步

产品修改 [domain/publication.py](../../../layauto_v2/domain/publication.py)、[pipeline.py](../../../layauto_v2/pipeline.py)、[repository/publication.py](../../../layauto_v2/repository/publication.py)、[transactions/initialization.py](../../../layauto_v2/transactions/initialization.py) 及根 README。测试变更为 tests/contracts 下 test_w023_publication、test_w026_devices、test_w026_drawn、test_w026_lifecycle、test_w026_package，新增 w034_cases、test_w034_stage2_failure 和 tests/unit/test_w034_publication。其余仅本目录执行证据。未动 W032、fixture、验收答案、架构、生产适配、legacy 或 M2。

独立代码 Review 建议优先核查共享 freeze 的构造/存储分界、幂等身份与竞争者终态区分、同源审计和来源摘要、预算与逐层诊断、原 W023/W026 拒绝断言在新接口上的等价性、异常传播、旧调用者分支及未决 body 合同。PM 负责正式任务卡、阶段裁定、集成版组合及双解释器全量。本文不构成 M1 验收。
