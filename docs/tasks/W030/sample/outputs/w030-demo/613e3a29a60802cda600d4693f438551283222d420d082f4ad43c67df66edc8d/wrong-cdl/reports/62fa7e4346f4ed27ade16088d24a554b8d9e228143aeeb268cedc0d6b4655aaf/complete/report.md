# INV_M1_SYNTH 运行报告

运行 `w030-demo`。版本 **0**，Stage 5 为 **no_change**。W029 验证结论为 **reject**。

本地通过 4 项、检查失败 2 项、执行错误 0 项，按策略延期 5 项。必需检查触发拒绝。请按失败检查的证据定位问题，更正后重新验证。

报告文件的写入状态、字节数及摘要见本次 ReportingResult。运行终态发布状态为 `pending`。

## 目标与无修改依据

当前 FIN 取自最终快照，目标 FIN 取自冻结目标，两者按器件对照。

| 器件 | 当前 FIN | 目标 FIN | 当前值依据 | 目标值依据 | 规划观测 |
| --- | --- | --- | --- | --- | --- |
| MN0 | 5 | 5 | source.cdl:3:23 | target.cdl:3:51 | planning_audit:w030-demo:c307a66a2f686594afb9389192909cdf57cb1961bcb68a401173d91326a19063#/observations/14 |
| MP0 | 7 | 7 | source.cdl:4:23 | target.cdl:4:51 | planning_audit:w030-demo:c307a66a2f686594afb9389192909cdf57cb1961bcb68a401173d91326a19063#/observations/20 |

规划策略 `whole_intent`，共有 70 项观测，目标差异 []，候选选择 —，修复要求 []。传播状态为 No candidate selected. No propagation or rollback recorded.。

ECO 链 `[]`。提交的变化数量为 geometry=0, current_semantic=0, occupancy=0, annotation=0, connectivity=0。派生变化 []，视图刷新 Baseline construction only. The ECO chain is empty.。

## 验证检查

各行来自同一份 ValidationResult。耗时单位为 ms，空值表示该项没有记录此值。

| 检查 | 执行 | 覆盖 | 严重度 | 策略结论 | 耗时 | 返回码 | 原因 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| geometry_readback | pass | complete | info | accept | 5 | — | All declared comparisons matched. |
| cdl_semantics | fail | degraded | error | reject | 0 | — | CDL field INV_M1_SYNTH/MN0/parameters/NFIN differs |
| json_components | pass | complete | info | accept | 459 | — | All declared comparisons matched. |
| fixture_oracle | fail | degraded | error | reject | 65 | — | CDL field INV_M1_SYNTH/MN0/parameters/NFIN differs |
| audit_readiness | pass | complete | info | accept | 1714 | — | All declared comparisons matched. |
| all_mandatory_toy_rules | pass | complete | info | accept | 484 | — | All declared comparisons matched. |
| calibre_drc | deferred | none | warning | requires_review | — | — | Deferred by the frozen policy: real DRC with bound tool/deck |
| calibre_lvs | deferred | none | warning | requires_review | — | — | Deferred by the frozen policy: matched full semantics with fresh xref |
| production_downstream_open_syntax | deferred | none | warning | requires_review | — | — | Deferred by the frozen policy: independent production tool can open/parse outputs; not local semantic equality |
| virtuoso_dry_run | deferred | none | warning | requires_review | — | — | Deferred by the frozen policy: shape locate/exact match; missing/ambiguity failure and return code; no apply |
| virtuoso_readback | deferred | none | warning | requires_review | — | — | Deferred by the frozen policy: retain original unresolved scope until PM closes MR-074-Q1 after revised review |

**cdl_semantics**　CDL field INV_M1_SYNTH/MN0/parameters/NFIN differs

- 定位　outputs/w030-demo/613e3a29a60802cda600d4693f438551283222d420d082f4ad43c67df66edc8d/wrong-cdl/output.cdl:2:23
- 来源　`validation.checks[1].details`
- 字段 INV_M1_SYNTH/MN0/parameters/NFIN，期望 5（axis=fins_per_finger, unit=count, value=5），实读 6（axis=fins_per_finger, unit=count, value=6）。
- W029 文件读回　162 字节，SHA-256 `ac5e972e3051bc7a169a5b924fb3d764aefb34b698819f5ddb9a72f81a356cab`，与清单匹配 `true`。

**fixture_oracle**　CDL field INV_M1_SYNTH/MN0/parameters/NFIN differs

- 定位　outputs/w030-demo/613e3a29a60802cda600d4693f438551283222d420d082f4ad43c67df66edc8d/wrong-cdl/output.cdl:2:23
- 来源　`validation.checks[3].details`
- fixture 对照　expected/output.cdl，详见该检查的 `details.comparisons`。
- 字段 INV_M1_SYNTH/MN0/parameters/NFIN，期望 5（axis=fins_per_finger, unit=count, value=5），实读 6（axis=fins_per_finger, unit=count, value=6）。

原验证 StageFailure 为 `6.validation` / `SELF_CONSISTENCY_VIOLATION`。cdl_semantics=fail, fixture_oracle=fail。详见 `validation.stage_failure`。

### 策略义务与核查依据

冻结策略中列出的各项义务如下。

| 检查 | 输入 | 应证明的内容 | 原义务 |
| --- | --- | --- | --- |
| geometry_readback | expected/output.gds, source.gds | exact local tagged geometry, units, top and original XY | self_consistency: local GDS semantics |
| cdl_semantics | source.cdl, target.cdl, expected/output.cdl | full ordered pins/globals/models/DGSB/parameters | self_consistency: CDL |
| json_components | expected/layout.json, oracle.json | listed components, scope and refs; incomplete snapshot disclosed | self_consistency: JSON |
| production_downstream_open_syntax | production GDS/CDL artifacts, independent downstream tool profile | independent production tool can open/parse outputs; not local semantic equality | architecture 10.5 downstream readability gate; separated from legacy readback |
| virtuoso_dry_run | frozen snapshot, ordered export edits, future SKILL, Virtuoso context | shape locate/exact match; missing/ambiguity failure and return code; no apply | records virtuoso_dry_run / architecture 10.3 and 10.5 |
| virtuoso_readback | unresolved legacy production readback inputs | retain original unresolved scope until PM closes MR-074-Q1 after revised review | old policy/report virtuoso_readback retained; neither deleted nor assumed alias |
| calibre_drc | production GDS, PDK/deck | real DRC with bound tool/deck | real_calibre_drc explicit identity mapping |
| calibre_lvs | production GDS/CDL, target, PDK/deck | matched full semantics with fresh xref | real_calibre_lvs explicit identity mapping |

各项观测、证据及定位见机读报告的 `validation.checks`。表中的下标对应同一份 W029 记录。

- `checks[0]` geometry_readback　outputs/w030-demo/613e3a29a60802cda600d4693f438551283222d420d082f4ad43c67df66edc8d/wrong-cdl/output.gds（全部 5 个引用见该行的 `evidence_refs`）
- `checks[1]` cdl_semantics　snapshot:w030-demo:613e3a29a60802cda600d4693f438551283222d420d082f4ad43c67df66edc8d#/state/current/cells/0/devices/0/parameters/3（全部 6 个引用见该行的 `evidence_refs`）
- `checks[2]` json_components　rule_audit:w030-demo:f8423f80afc6dd901b0fbcfb6ec542246d79e91ac3628f7b6e204a863d5eb77c（全部 7 个引用见该行的 `evidence_refs`）
- `checks[3]` fixture_oracle　spec.json@sha256:607d0e53169160d988a36749d18f09bb3adeefe5303dee1dc42657e97f6eda31（全部 14 个引用见该行的 `evidence_refs`）
- `checks[4]` audit_readiness　closure:w030-demo:6c4b6e7a4ef00fe4cf97f09a7658ec97ed83ae60c873e401b993c51005a5382d（全部 4 个引用见该行的 `evidence_refs`）
- `checks[5]` all_mandatory_toy_rules　rule_audit:w030-demo:f8423f80afc6dd901b0fbcfb6ec542246d79e91ac3628f7b6e204a863d5eb77c（全部 4 个引用见该行的 `evidence_refs`）
- `checks[6]` calibre_drc　checkpoint:w030-demo:b12505563f56798b63013ef4d15973a62c11cbd03bc7831d03bddfb40c1b6dc4（全部 2 个引用见该行的 `evidence_refs`）
- `checks[7]` calibre_lvs　checkpoint:w030-demo:b12505563f56798b63013ef4d15973a62c11cbd03bc7831d03bddfb40c1b6dc4（全部 2 个引用见该行的 `evidence_refs`）
- `checks[8]` production_downstream_open_syntax　checkpoint:w030-demo:b12505563f56798b63013ef4d15973a62c11cbd03bc7831d03bddfb40c1b6dc4（全部 2 个引用见该行的 `evidence_refs`）
- `checks[9]` virtuoso_dry_run　checkpoint:w030-demo:b12505563f56798b63013ef4d15973a62c11cbd03bc7831d03bddfb40c1b6dc4（全部 2 个引用见该行的 `evidence_refs`）
- `checks[10]` virtuoso_readback　checkpoint:w030-demo:b12505563f56798b63013ef4d15973a62c11cbd03bc7831d03bddfb40c1b6dc4（全部 2 个引用见该行的 `evidence_refs`）

## 规则、标注与 body 范围

规则审计 `rule_audit:w030-demo:f8423f80afc6dd901b0fbcfb6ec542246d79e91ac3628f7b6e204a863d5eb77c`。

| 规则 | 结果 | 声明来源 |
| --- | --- | --- |
| T01.frame | pass | tech/rules.json#/rules/0 |
| T02.fin_grid | pass | tech/rules.json#/rules/1 |
| T03.recognition | pass | tech/rules.json#/rules/2 |
| T04.body | pass | tech/rules.json#/rules/3 |
| T05.contact_enclosure | pass | tech/rules.json#/rules/4 |
| T06.li_spacing | pass | tech/rules.json#/rules/5 |
| T07.m1_spacing | pass | tech/rules.json#/rules/6 |
| T08.terminal_graph | pass | tech/rules.json#/rules/7 |
| T09.lifecycle | pass | tech/rules.json#/rules/8 |
| T10.coverage | pass | tech/rules.json#/rules/9 |

本地图形 40 个，连接边 8 条，物理分量 6 个。网络区域 8 个，器件区域 2 个。

标注范围 `source_evidence_local_net_annotation/1`，有效性 `source_evidence`，记录问题 0 项。分类数量为 backdrop=18, target_conductor=12, connector=8, marker=1, boundary=1。片段状态为 unknown=6, annotated=8，片段有效性为 source_evidence=14。

| 层 | 已覆盖面积 | 未覆盖面积 | 冲突面积 | 单位 |
| --- | --- | --- | --- | --- |
| BODY_N | 0 | 10800 | 0 | nm2 |
| BODY_P | 0 | 12000 | 0 | nm2 |
| BOUNDARY | 0 | 0 | 0 | nm2 |
| CONTACT | 0 | 0 | 0 | nm2 |
| FIN | 0 | 0 | 0 | nm2 |
| GCONTACT | 0 | 0 | 0 | nm2 |
| LI | 1110 | 0 | 0 | nm2 |
| M1 | 1340 | 0 | 0 | nm2 |
| MARKER | 0 | 0 | 0 | nm2 |
| OD | 0 | 9120 | 0 | nm2 |
| POLY | 720 | 0 | 0 | nm2 |
| VIA0 | 0 | 0 | 0 | nm2 |

未标注图形可按以下记录回查。

| 层 | 分类 | 几何记录 |
| --- | --- | --- |
| MARKER | marker | 721a69a03302c17807f9b84f271cb1ae20154b7b38d059cdb6f0e61168b9b2b4 |

外部上下文提供 6 个图形、2 项关联。上下文只读 `true`，导出外部图形 `false`，并入本地图 `false`。生产匹配的 body 证据 `false`，LVS 状态 `not_run`。

| 器件 | 本地 body | 外部 body | tap | 外部电源轨 | 关联声明 | 连接状态 | 来源 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| MN0 | BN | BN.ext | TN.ext | MN.ext | VSS | established | body/context.json#/associations/0 |
| MP0 | BP | BP.ext | TP.ext | MP.ext | VDD | established | body/context.json#/associations/1 |

来源为最终快照 `snapshot:w030-demo:613e3a29a60802cda600d4693f438551283222d420d082f4ad43c67df66edc8d` 的标注、连接与 body 记录。

## 导出清单

清单 URI 为 `outputs/w030-demo/613e3a29a60802cda600d4693f438551283222d420d082f4ad43c67df66edc8d/wrong-cdl/manifest.json`，SHA-256 为 `8bebd3932797d060e2cd5cf4d6d9e25bbb046b20f683348011409edf2f484c82`。下列 URI 相对于 site 配置目录。

| 类型 | URI | 字节数 | 实际 SHA-256 |
| --- | --- | --- | --- |
| gds | outputs/w030-demo/613e3a29a60802cda600d4693f438551283222d420d082f4ad43c67df66edc8d/wrong-cdl/output.gds | 2678 | a28379715759a864ee06571fa036c4f80adea5dac476ac8037138e4abafed9d7 |
| cdl | outputs/w030-demo/613e3a29a60802cda600d4693f438551283222d420d082f4ad43c67df66edc8d/wrong-cdl/output.cdl | 162 | ac5e972e3051bc7a169a5b924fb3d764aefb34b698819f5ddb9a72f81a356cab |
| json | outputs/w030-demo/613e3a29a60802cda600d4693f438551283222d420d082f4ad43c67df66edc8d/wrong-cdl/layout.json | 546087 | fdc01e01aceb45644e57bf75d28d03901d2ab46864bcb08c479a3d012b42cef3 |

清单未记录产物生成时间。

## 输入与冻结记录

采集模式 `dummy_fixture`，工具 `fixture-reader`，记录 `tool_run:w030-demo:baf4ed53d6ce51fc3964641cdf2f10fc50a76adb1e915808d9791362238d6ad9`。命令 —。The fixture reader acquired the inputs in process.

技术包 byte_offset=—, column=—, field=—, line=—, record_index=—, sha256=76f35abfecab7efd9872519582cdf05b8c9bf528bd339027246c9e433cdfd821, uri=tech.json，坐标模型 240c0ea4f8b1901887666bd625a3d7e8f581248c0aecccb450f32cc46546b0ad，单位 2daa4c4c1aa6a76dcd9c967761fafa1b6f21a5dcdaaf5d7b763f76b9f2b82d8e。下表按输入 URI 和 SHA-256 查回 checkpoint 中的捕获。

源 GDS `source.gds` 共 40 个本地图形。包围框 (x_min, y_min, x_max, y_max) 为 (0, 0, 160, 200)，单位为源整数 tick。每 tick 标称 1/1000000000 m，REAL8 解码值 19342813113834067/19342813113834066795298816 m。几何见 `snapshot:w030-demo:613e3a29a60802cda600d4693f438551283222d420d082f4ad43c67df66edc8d#/state/geometry`，单位见 `tech/formats.json#/unit_scale_contract`。

| 输入 URI | SHA-256 |
| --- | --- |
| site_config.yaml | 63c498d5b18bf4e49a9e73efff5b32447f1dd63b9d4966f82caec41105584a40 |
| tech.json | 76f35abfecab7efd9872519582cdf05b8c9bf528bd339027246c9e433cdfd821 |
| tech/drawn.json | 29b675eefb2e957f2519ffa1a9ec0eed57a6055ccfa3b0bbe85d7d00e8382428 |
| tech/derived.json | 0806468843e018c9dda461dc7c6c583773f63453392143ce6b6a92259a7ec1d9 |
| tech/physical.json | b2e28e8464c450f0eed55d5e03464bfea1c6502ba29256d3376eb3d158c659af |
| tech/formats.json | 6ccf919d844b7336af97ab68f7e58c34908802ee79ef7cf3071e937a5396ec87 |
| tech/layer-discretization.yaml | c0d2e4092750fcd4c31b3ab24849a498b46e545606e60c35463975d94541ba7e |
| tech/rules.json | 40ce0b76abb28c07ab734734a19d61e1259bc5aee42a8cf2c02fabb9e4457480 |
| export_policy.json | 0077a28df12a5c6e5ecb30e85e26322cff6455183c9a97982795632cb0e809c7 |
| validation_policy.json | eb72ecf8a5b5c2e9796d6195cb3059b069a92488e3ec0fa44c192b1b3bc3b000 |
| limitations.json | 89367994f10953fe9d4694048ad88b8fc4210d2b5a3ed7d0fe49c9cf4899be05 |
| source.gds | 97cf8d88771ff97f2cf189f6ae6a2fdcce585fc14f93c93d0ecf32326b415429 |
| source.cdl | c71f40728a979c918e083b924a3045cf53bece51dd837f9ae2834cf242776fa4 |
| target.cdl | ddfd4713579743f578170efede62ce978a02680b42e5e2a6faeeb99016cff8db |
| query/header.json | cca56262a40da846bdadb3be2298de7098d32af6b7e52e136b466ed41d8a6cab |
| body/context.json | bfeec36baf831f7c4e8ffe9cb7d37470807176afcb39ebb386ae786cf43aa039 |
| query/dialect.json | c07bba5e95ac83d5f9e72b5e5e9b134893bf70b8881fa76dbb5ab3cb28ca1666 |
| query/requests.json | 57f5f38cb3ec450fd1815ef88c618c03a9703690672348b313fa35fbce97bc62 |
| query/raw/iXref.temp | 36bdbfb105e5e953740ea475b38a7022c671532990838c6040efcbf4dd92d074 |
| query/raw/nXref.temp | 0ad811405e3fc0893b5d97eba2a786dcbe97ba55b699480e8013734db7da80ad |
| query/raw/net_names.txt | 6cc3977d84a42a43df548dd65b30b2d05d07b7aa32ab327b38f5f6b2fead06ab |
| query/raw/device_info_Q17.txt | 0f530a0a0b11fdcae759eebc0d8efd989b9442add651e0ac79d74d0ab9a8c7a5 |
| query/raw/device_info_Q93.txt | 3966dc3d7339ca98cf9b4e0c24a563a0ada8b2d7f7a896ea8bed4df200a53efe |
| query/raw/net_shapes_n_a.txt | 38fdc36e1fcf3fe8651567b91d1ba7fd061b23d09e485da718d40b9e394ac339 |
| query/raw/net_shapes_n_y.txt | ccf7d35dc5d9340970737d9e94497fefaa2428af3780a92b59c1cd839dd479c3 |
| query/raw/net_shapes_n_lo.txt | 930681f091fa835ceac3948a44d629a086a0b38b65ad786b47eec6fe9ced3e44 |
| query/raw/net_shapes_n_hi.txt | 9a24daf5ceb930fc38406e8b6957c6b2618ba2b35f3b1e110dbea4278fe1199d |
| /tmp/tmpgnhby2j0/input/query/normalized/instance_xref.yaml | 577851e1edda1eeec9028378de9a921456703426ebe582ee297071cdd252a37e |
| /tmp/tmpgnhby2j0/input/query/normalized/net_xref.yaml | f339bcad09632663fb3efb8f3fddb46b77de862a9d070c5e24076b2d9e4210d6 |
| /tmp/tmpgnhby2j0/input/query/normalized/device_regions.yaml | 0f74f9117800b8fa1a3755acd220c3c9b8b8c31676deefceee996f24a7876b73 |
| /tmp/tmpgnhby2j0/input/query/normalized/net_regions.yaml | ee658f343f8aac86af6d358a6cbff7eaf277015c8d188423ef88da51871a95df |

验证记录的 SHA-256 为 `62fa7e4346f4ed27ade16088d24a554b8d9e228143aeeb268cedc0d6b4655aaf`。策略 `validation_policy.json` 的 SHA-256 为 `eb72ecf8a5b5c2e9796d6195cb3059b069a92488e3ec0fa44c192b1b3bc3b000`。

| 冻结记录 | 引用 |
| --- | --- |
| run_record_ref | run_record:w030-demo:9f540f2254a21ed1959c72648a1c65f0cd11b3cc2e22c5feb45fff8a52fe8c94 |
| closure_ref | closure:w030-demo:6c4b6e7a4ef00fe4cf97f09a7658ec97ed83ae60c873e401b993c51005a5382d |
| final_snapshot_ref | snapshot:w030-demo:613e3a29a60802cda600d4693f438551283222d420d082f4ad43c67df66edc8d |
| initialization_event_ref | initialization_event:w030-demo:51facfe20b54cf1364565ba5b86186b49debdfec53a64537192a54f880811624 |
| head_ref | state_head:w030-demo:3002e690466196d7472f6ef13554f4a2392f54ea9ba493b43f96dada92765ec6 |
| context_ref | sealed_context:w030-demo:0cfbd7f1371e8a9c01b4d3d4a6bc37bbefc2986ff6669d3f381d97cb8d2a7658 |
| checkpoint_ref | checkpoint:w030-demo:b12505563f56798b63013ef4d15973a62c11cbd03bc7831d03bddfb40c1b6dc4 |
| snapshot_checkpoint_ref | checkpoint:w030-demo:b12505563f56798b63013ef4d15973a62c11cbd03bc7831d03bddfb40c1b6dc4 |
| target_ref | target_intent:w030-demo:3bd97d6a7fc0727c2708918d643d653aa9b7142decc39a7a22a1e81ca99e3b09 |
| planning_ref | planning_audit:w030-demo:c307a66a2f686594afb9389192909cdf57cb1961bcb68a401173d91326a19063 |
| rule_ref | rule_audit:w030-demo:f8423f80afc6dd901b0fbcfb6ec542246d79e91ac3628f7b6e204a863d5eb77c |
