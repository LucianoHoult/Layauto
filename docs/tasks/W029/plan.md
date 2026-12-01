# W029 开发前清单

基线为 `b05f4f07bd7901023084f6c22887afeb5340c9ba`。W027 [正常关闭实例](../W027/sample-results.jsonl) 的 run 为 normal，关闭类型为 no_change，第 0 版、两条 ECO 序列均为空。以下选取 W028 自己的关闭记录及[该次发布的磁盘 marker](../W028/sample/outputs/w028-demo/98560efaeb1c4c882b9abe8be6980e75fa21669d78a821271f0799a676e05edb/first/manifest.json) 作逐项清点。同目录 layout.json 的 linkage 给出了这些旧实物的跨记录引用。执行时从本次仓库解引用，以本次实物出具结果。

| W028 first 实物或引用 | 大小或值 | SHA-256 或内容引用 digest |
| --- | --- | --- |
| run / closure | w028-demo / Stage5RecordClosure | e0c022245d4c1e5d6af42061a06721ded5060135ccc74f0a6f7217462a22d1a8 |
| RunRecord / ECO chain | no_change / [] | fcf1f5b4a9ebaf7290342e18ab9fd77d3c3a83e3facf435a4fa36d6f002fd910 |
| final snapshot | version 0，owner w028-demo | 98560efaeb1c4c882b9abe8be6980e75fa21669d78a821271f0799a676e05edb |
| W027 RuleAudit | 同一受检版本 | f7337e91bde89f4cfe492a443be7fc1a4f60f17d924f5add332d4bf27d4ca35b |
| manifest.json | 三项 required | 95e9a119cee0ee5271322b15e8aef56494489edec977f373d09149c1b0a79cd9 |
| output.gds | 2678 B | a28379715759a864ee06571fa036c4f80adea5dac476ac8037138e4abafed9d7 |
| output.cdl | 162 B | 54bc42aacba5173ca0b5cf2f0afe414f08978184d9e2220cd7422dc91881d7de |
| layout.json | 546087 B | db3b6ba8863a6d295283d4c44bb80f189d0f1d6607b5326e2ee3a264b34ea6c3 |

## 比较与判定

| 检查 | 实际读什么 | 比较依据与定位 |
| --- | --- | --- |
| 准入及发布身份 | checking run 的 attempt、closure、RunRecord、context、head、snapshot、checkpoint、首次 site read；由 site parent 打开指定相对 URI 的 marker | 校验闭合、成功、快照引用及空 ECO、checkpoint/binding、W028 canonical manifest、marker 自身 URI、策略路径/三件名字类型、本次 run 与 RunRecord。另一 run 可合法使用原快照 owner。缺 marker / 失败关闭 / 错身份用带已有 refs 的前置失败。 |
| 三件的完整性 | 每个 URI 各自实际读取一份 bytes | 对同一 bytes 计算长度及 SHA-256，对照磁盘清单；记录声明值、实测值与 URI。缺文件给 error，完整性不符给 fail，止于该件，继续其他独立检查。 |
| geometry_readback | W005 GDS reader 解 UNITS、top、全部五点 BOUNDARY 及层/datatype | 输出 tick 取冻结 export policy，用户单位取冻结 geometry.units。用 REAL8 有限精度绑定两者；用精确有理数还原实际点与 snapshot records 的原序 XY、stream key、多重集逐项比。正常 40 个，M1(9,0) 从 (0,48) 到 (45,58)，XY payload byte 2178。 |
| cdl_semantics | W005 reader 解 .SUBCKT、globals、引脚顺序、设备、D/G/S/B、模型、全部参数 | snapshot.state.current 和 checking checkpoint 的模型/轴；按设备/参数定位原文和冻结字段，比较归一化精确值与单位。正常 MN0/MP0 各六个参数，NFIN 5/7。 |
| json_components | 严格解码 layout.json 的对象、数组、精确值与链接 | 与 snapshot 的 13 个 state owner、binding、版本逐字段比较，包括来源、几何引用、每片占用；与 checking RunRecord/closure/head/context/rules、snapshot owner/checkpoint 和同版 T09 审计比。类型也须一致，定位 JSON Pointer。 |
| fixture_oracle | 独立读 W003 正常样本的 expected/output.gds、expected/output.cdl、expected/layout.json、oracle.json，记录实际来源与 SHA | 直接将各件已核完整性的实际字节解读后与各自 golden 比较，逐件保留来源、结果和差异。GDS golden 用精确矩形的层、datatype、物理坐标及重数（fixture 顶点绕向可不同）；实际 CDL 与 golden CDL 的全语义；实际 JSON 状态与 oracle/布局样张核几何、通道 FIN、端子和局部占用。expected/layout 仅含四个 OD 占用见证。W028 M1(2,2) 130 DBU² 另从导出物实算。某件无法读取或 golden 缺失时仍做其他可执行的 fixture 分项，记录 degraded/error；有已知语义差异时保留 fail 与该字段的期望/实测。两个层次均通过才可称该件忠于快照且符合样本。 |
| audit_readiness | 解引用本次 closure、RunRecord、checkpoint/tool/parse/evidence、planning、context/head/target 与 snapshot | 核所有权、引用关系、阶段证据可读取及其来源身份。 |
| all_mandatory_toy_rules | checking RunRecord.rule_ref 指向的正式 W027 RuleAudit | 核 binding 与本次受检版相等，对冻结 tech.rules 的所有必需 ID 逐项核身份、唯一性和状态，保留十项定位。 |
| 五项外部检查 | 本次 checkpoint 的 validation_policy.deferred、check_obligations | calibre_drc、calibre_lvs、production_downstream_open_syntax、virtuoso_dry_run、virtuoso_readback 逐项 deferred/none/warning/requires_review，runtime 与 return code 为 null。human_report、machine_report 归 ReportingResult。 |

W003 基线实际 SHA-256 依次为 validation_policy.json `eb72ecf8a5b5c2e9796d6195cb3059b069a92488e3ec0fa44c192b1b3bc3b000`，expected/output.gds `02023f9fc7c7f01827d46885d8ab2729dd1ea8b046543ff97da53fbf182d5417`，expected/output.cdl `95caea218b0f36905b55ed366df7a543c5e0318f2d89e94d95531a4f3e1bf16b`，expected/layout.json `5889c38b2f21b2308321afa0cd600c73ba0070fb8766d634de2a5346eb67b04d`，oracle.json `cd328ff61f048c94f8903f84f00bc26e5944438020cd519dd60c3a7ce97e93d5`。CheckResult 分开记录执行、覆盖、严重度及策略处置、本地耗时、证据、位置、原因。语义比较发现差异为 fail，无法完成读取/解析为 error。汇总按 reject > requires_review > accept。required 失败保留原 RunRecord、manifest、ValidationResult 和 Stage 6 failure。所有读取均不改变仓库。

## 验收路径

1. 在同一 W027 成功关闭上经 W028 发布两份清单，在受控写入端仅改反例的 MN0 NFIN 5→6。两份均调用公开入口 validate_core_artifacts(repository, run_id, manifest_uri)。逐项留存证据，显示反例的实测摘要与其清单相等，CDL self-consistency 与 fixture CDL golden 均定位到 NFIN 差异。
2. 测真实缺件、字节摘要错误、解析失败及三格式各自可解析的差异，测跨 run 复用同快照、错 RunRecord/清单、其他项继续与只读性。用 1/3 nm 输出和独立 reader 再核 40 条的物理坐标。
3. 新增及受影响的 W027/W028 合同和公开入口测试、strict mypy、从受测提交建 wheel 并于干净环境调用公开入口。独立 reviewer 直接读取两份实物至少各验证一例，修复后定向复验。提交开发/复核证据和完整 SHA，原执行分支交 PM。双解释器全量在 Stage 6 集成节点执行。
