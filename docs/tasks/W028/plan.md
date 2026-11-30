# W028 执行方案

起点 `25e44619602de6313904cb25cef6b41e7a341467`。按[任务卡 A1–A5](../W028-core-artifact-export.md)和[架构 §10.2](../../architecture.md#102-gds--json--cdl-export)处理 synthetic、单 cell、whole-intent 的第 0 版。

## 来源与准入

入口 `export_core_artifacts(repository, run_id, export_attempt_id)` 读取指定 attempt 的 closure 和 RunRecord。要求 stage5_closed、with_run_record、no_change、空 ordered_commit_ids。核对该 RunRecord 绑定的 sealed context、checked head、final snapshot 和 head 的空 ECO 链。复用已有版图时，attempt/closure/record/context/checkpoint 属本次 run；head/snapshot 保留创建 run 的引用。C14 虽有稳定快照和空链，其关闭状态 sealed_no_publication 阻止导出；冻结失败及开放 attempt 在文件 I/O 前返回带位置的 ExportError。

| 文件 | 已冻结的事实与字段 | 序列化与核验 |
| --- | --- | --- |
| output.gds | final snapshot.state.geometry 的 top、units、records[id]（stream_key、raw_xy、canonical rect、来源与层引用）；state.layers 的 policy.declaration 指定 frame_static / preserve_drawn。checkpoint 的 tech.formats 和 export_policy 绑定格式和输出 tick。 | 本地 BOUNDARY 逐条保留，保留相同形状的不同记录。精确分数换算，要求整点和 int32 范围，REAL8 表示独立处理。固定库元数据。仅序列化本地 drawn；外部 tapcell 保持独立作用域。 |
| output.cdl | snapshot.state.current 的 selected_cell、cells、ports、devices 的 model、terminals 和 parameters；source preservation 保留 dialect/原 token/依赖闭包；checking checkpoint 的 tech.formats.cdl_dialect 与 tech.physical.models 提供端序和参数轴映射。 | 依冻结的 current IR 和保真词元逐项写出本例完整模型参数；检查大小写、单位、依赖与 profile。独立对照端子和两器件全参数。 |
| layout.json | snapshot.state 全部几何、单位、坐标、occupancy、annotation、connectivity、current/semantic_assurance、terminals、channels、body/body_sources、layers/checks；RunRecord 的 version refs 和已冻结的 T09.lifecycle 结果。 | 版本化精确 JSON，附 closure/record、snapshot 创建者与本 run、版本/链和 lifecycle 摘要；保留每片坐标和 record/region/piece 引用及外部 body 作用域。样本 expected JSON 只作部分见证。 |

配置读取本 run 的 InputCheckpoint.ready_value.config、policies.export_policy 和 tech（按 owner 分组）。Stage 2/5 既有绑定在仓库读回边界核对。Stage 6 不重读输入文件，不重新计算规则或生成派生几何。legacy dummy GDS writer 使用固定单位；legacy CDL writer 使用固定模型、引脚和参数子集。两个 writer 均无法消费上述冻结合同。

## 字节与发布

从本次 run 的 site 路径确定父目录。验证已绑定的模板、必需文件和策略（无法执行的声明给出字段位置）。相对路径为 `outputs/<run_id>/<final_snapshot_ref.digest>/<export_attempt_id>/<name>`，模板 token 按 ASCII 规则检查。三份内容先在内存构造，逐份写同文件系统临时对象，关闭后读实际字节核长和 SHA-256，用不覆盖的硬链接发布。已有最终路径（含清单）、短写及中途错误返回有类型的失败。最终 manifest.json 同样只可创建一次，作为完整文件集的唯一标记。失败可留下已发布的孤立对象，使用新 export_attempt_id 重试。调用者能取得清单及各对象相对于 site 父目录的 URI。限支持同目录原子硬链接的本地存储，未做掉电持久化保证。W027 仓库不参与此次写入。

## 验证与交接

用正常关闭和 C14 进行开工前小型来源读回。开发测试对照 W003 独立 reader/答案，验证 40 条 GDS、多重性、X=45、单位，CDL 引脚、端序及模型全参数，JSON 的 M1 130 DBU²、LI 独立片及外部作用域。检验复用版图的新 run、开放/冻结失败、既存对象、写入故障、字节哈希与仓库不变性。记录可打开的样本、复现命令、定向测试、严格类型检查、构建和干净安装实测。独立复核读回及失败对照。双版本全量由 Stage 6 集成节点承担。
