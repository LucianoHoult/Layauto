# W034 实施前独立方案 Review

**结论：可按[执行方案](plan.md)实施预期拒绝闭环。未发现阻塞实施的设计问题。** 此次只审方案，不代替代码复核、PM 裁定或验收。审查人是未参与实现的独立 Review 子会话 `design_review`。

## 输入与实查

在 `codex/w034-stage2-failure-closure` 核对 `git status -sb`、`git ls-files --others --exclude-standard` 及 `git rev-parse HEAD`。基线 `e72f8f6fd71f149193221fc9192d879096ea3939` 无已跟踪改动，审查开始时仅新增 plan.md，其 SHA-256 为 `424ebc691cf8a7968164a758023150af3e5ad961a3f7e404c096f2c7088d5387`。

`git diff --exit-code 00c6ff7 -- layauto_v2 tests pyproject.toml` 无差异。核验分支提交 `00c6ff7f79ae5ef19cbdd036c4437c0b8212b0df` 的 `docs/tasks/W032/rejection.json`（经 git show 读取，SHA-256 为 `6cefa6e30228b31d2e51fe399050be2bf2bbfc4550533f8fd85f6771cad34cde`）只作为原始反例。实查其脚本、[架构](../../architecture.md) §2.1、§2.6–7、§11、[W003](../W003/contracts.md)、[W023](../W023-atomic-baseline-publication.md)、[W026](../W026-connector-enclosure.md) 与基线实现。

* pipeline.py 中成功读取与 Stage 2 发布是两个调用。Stage2Facts 把终端关系中的语义准入、物理关联错误上抛。W006 finalize 只接受失败 checkpoint 的原请求。单独补 catch 或再次调用 prepare_inputs 不能生成合规终态。
* 架构要求 unsealed 失败由仓库原子终结。保留成功捕获、复用最小记录与终态切换、以旧 Stage2Request 查回对应结果可满足本次要求。必须区分回执的请求身份与状态迁移。失败仍走 pre-context 终结，不能给 initialize 添加半成品或空上下文。
* 错轨的独立观测与声明冲突见 derive/body_relations.py 的 claim_status 检查，随后经 derive/terminal_relations.py 汇入 issues。W026 错轨用例要求无 head，包围不足也明确早拒。赞成先如实记录 Stage 2 拒绝。W003 的 sealed_no_publication 仍不匹配，保留原预期交 PM 决定，不以本次闭环取消阶段差异。

## 实现与后续复核条件

1. 只在准备边界消费有原始定位的拒绝。逐层检查须过滤通过行，区分投影诊断与内部不一致。对 C08–10 和错轨用真实文件复核字段、行号、来源字节与已完成审计。未识别异常按本次范围透传，不能当业务拒绝。W003 关于 InternalStageFailure 的总入口义务需单列边界。
2. 锁内回执先于 guard。只认同 operation、run、key、digest 的结果，不能把任意 read_terminal 命中当确认。Stage6PipelineResult 继承 PipelineResult，检查回执时需排除非本操作类型。检查重放、改预算、不同键、已有 head 变化及直接 initialize 调用。首次应核对同源捕获和完整来源摘要，不能沿用允许无摘要的宽校验。
3. 旧 finalize 的 try 包含 _put。抽取共用逻辑时必须将存储移到构造异常域之外，连同 freeze 钩子与响应恢复中的 RepositoryConflict 一起检查。注入构造失败、写入失败、切换前后丢响应与中断，区分唯一 freeze 例外、未确认、可确认重放。原只读诊断和无副作用断言应保留，正式入口须验证新增内容白名单。
4. 本次为静态方案审查，未运行产品测试，未将历史全量计为修复后验证。独立代码 review 应核实际 diff、未提交源码身份、上述反例和真实 no_change；方案、发布边界或相关源身份变化时复核受影响结论。阶段双解释器全量由 PM 安排。
