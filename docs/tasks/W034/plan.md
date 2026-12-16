# W034 执行方案（实施前）

基线 e72f8f6，核验材料 00c6ff7，依据[架构](../../architecture.md) §2.1/2.3/2.6–7、§3、§9.2、§10.1、§11.13，[路线图](../../roadmap.md) R20/R22/R24 与 [W003](../W003/contracts.md)。仅 synthetic、进程内。PM 尚未建卡。

## 最小改动

* W006 的 inputs_ready 保存成功捕获，不能重写成 parser failure。W023 publish_stage2 目前在 assemble 或 prepare 拒绝时越过发布，W006 finalize 又要求 failure checkpoint。保留原 checkpoint 和全部 completed 引用，attempt 从 unsealed revision 1 一次到 terminal revision 2。无 context、snapshot、head、初始化事件、ECO 或正常导出。read_terminal(run) → closure → RunRecord(precontext_failure) → StageFailure，或 freeze closure 的两条失败引用。
* pipeline 仅在新 lineage 的组装与 prepare 捕获 Stage2AssemblyError（geometry/effective/occupancy/local_connectivity/terminal_relations）、GeometryInputError、ProjectionConfigError、InitializationRejected。按组件顺序取首个实际 EvidenceIssue（逐层还可能只有投影诊断，保留实际 status 和来源），预算不足记录 required/budget 和首次超限记录。沿用 W006 单主因，保留 category/code、原 message 加组件位置、完整 SourceRef。扩展 StageFailure.stage 允许 stage2，completed 限输入审计，旧 wire 不变。无有效诊断的内部错误、跨对象混用、普通异常、进程中断及 RepositoryConflict 原样传播，不伪造业务拒绝。只读 assemble 和 prepare 仍抛原异常且不写库，成功发布、已有 head 相容性校验、下游语义不动。
* 仓库增加仅供编排的私有拒绝入口，不向调用者开放任意 failure 终结。锁内先查原 initialize / run / key + 完整 Stage2Request digest（含 budget 与 checkpoint），同请求返回原引用，异内容冲突。首次要求 initialize，重验 _stage2_base、_capture_binding、run/stage、来源 URI/SHA 和 completed。拒绝和成功共用一次请求身份；直接 initialize/seal 不能把失败回执当 context。锁内暂存 StageFailure，抽取 W006 同一最小记录、closure、terminal、_commit 单根 CAS，登记原请求回执；不放开 W006 finalize 的 checkpoint 守卫。
* 仅 RunRecord 构造失败（含 finalize.freeze 故障点）走唯一 freeze variant，保留原原因与构造原因。内容存储、切换失败不当作 freeze，冲突、中断传播。切换后丢响应只用同请求 replay 确认；无法确认返回 PublicationUnavailable（保留可得原失败、审计和二次异常），同请求从捕获重试，无磁盘重读。成功发布的基础设施异常保持 W023 传播行为。
* publish_stage2 返回 SealedContext | PipelineResult | PublicationUnavailable，调用者只在第一个分支继续。README 更新。W023/W026 原拒绝用例保留对原诊断、来源和无状态泄漏的检查，正式入口改查失败闭环，只有失败链和回执允许增量。覆盖真实 C08/09/10、W032 错轨、其他拒绝、读回、重试、争用、注错、正常 v0 与 M1 全链。按 verification-reuse 跑相关检查，PM 安排集成双全量。

## 阶段分歧

W014 已在 terminal_relations 判错，W026 验证错轨无 head，且明确包围不足早拒。按实际 pre-context 闭环，不绕过 gate 或伪装 sealed。W003 的 sealed_no_publication 仍未满足。保留该合同需要把可信本地状态与外部关系违例分离，证明能合法封存，再经正式检查和关闭拒绝。另一选择是明确修订这些样本的阶段。两者影响已确认要求，交 PM 决定。
