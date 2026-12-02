# INV_M1_SYNTH 运行报告

运行 `pm01-review`。版本 **0**，Stage 5 为 **no_change**。W029 验证结论为 **reject**。

本地通过 5 项、检查失败 1 项、执行错误 0 项，按策略延期 5 项。必需检查触发拒绝。请按失败检查的证据定位问题，更正后重新验证。

报告文件的写入状态、字节数及摘要见本次 ReportingResult。运行终态发布状态为 `pending`。

## 目标与无修改依据

当前 FIN 取自最终快照，目标 FIN 取自冻结目标，两者按器件对照。

| 器件 | 当前 FIN | 目标 FIN | 当前值依据 | 目标值依据 | 规划观测 |
| --- | --- | --- | --- | --- | --- |
| MN0 | 5 | 5 | source.cdl:3:23 | target.cdl:3:51 | planning_audit:pm01-review:b949b6f7b133a08d13aad0cf6a26c3d66e67698ed815079773d89b304faed458#/observations/14 |
| MP0 | 7 | 7 | source.cdl:4:23 | target.cdl:4:51 | planning_audit:pm01-review:b949b6f7b133a08d13aad0cf6a26c3d66e67698ed815079773d89b304faed458#/observations/20 |

规划策略 `whole_intent`，共有 70 项观测，目标差异 []，候选选择 —，修复要求 []。传播状态为 No candidate selected. No propagation or rollback recorded.。

ECO 链 `[]`。提交的变化数量为 geometry=0, current_semantic=0, occupancy=0, annotation=0, connectivity=0。派生变化 []，视图刷新 Baseline construction only. The ECO chain is empty.。

## 验证检查

各行来自同一份 ValidationResult。耗时单位为 ms，空值表示该项没有记录此值。

| 检查 | 执行 | 覆盖 | 严重度 | 策略结论 | 耗时 | 返回码 | 原因 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| geometry_readback | pass | complete | info | accept | 5 | — | All declared comparisons matched. |
| cdl_semantics | pass | complete | info | accept | 0 | — | All declared comparisons matched. |
| json_components | fail | degraded | error | reject | 388 | — | unexpected layout field |
| fixture_oracle | pass | complete | info | accept | 38 | — | All declared comparisons matched. |
| audit_readiness | pass | complete | info | accept | 1690 | — | All declared comparisons matched. |
| all_mandatory_toy_rules | pass | complete | info | accept | 381 | — | All declared comparisons matched. |
| calibre_drc | deferred | none | warning | requires_review | — | — | Deferred by the frozen policy: real DRC with bound tool/deck |
| calibre_lvs | deferred | none | warning | requires_review | — | — | Deferred by the frozen policy: matched full semantics with fresh xref |
| production_downstream_open_syntax | deferred | none | warning | requires_review | — | — | Deferred by the frozen policy: independent production tool can open/parse outputs; not local semantic equality |
| virtuoso_dry_run | deferred | none | warning | requires_review | — | — | Deferred by the frozen policy: shape locate/exact match; missing/ambiguity failure and return code; no apply |
| virtuoso_readback | deferred | none | warning | requires_review | — | — | Deferred by the frozen policy: retain original unresolved scope until PM closes MR-074-Q1 after revised review |

**json_components**　unexpected layout field

- 定位　outputs/pm01-review/f52e3e9e390e09debe0f48150e786b0ad8b876e36f3973e1310976cab215864f/nested/layout.json#/linkage/head_ref/review~0~1code=(\udfff),text=(\u005cudfff)
- 来源　`validation.checks[2].details`
- W029 文件读回　584473 字节，SHA-256 `53442aba2368e5655f007c32f36790e71d13d57b6a04969ff66335bba871376f`，与清单匹配 `true`。

原验证 StageFailure 为 `6.validation` / `SELF_CONSISTENCY_VIOLATION`。json_components=fail。详见 `validation.stage_failure`。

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

- `checks[0]` geometry_readback　outputs/pm01-review/f52e3e9e390e09debe0f48150e786b0ad8b876e36f3973e1310976cab215864f/nested/output.gds（全部 5 个引用见该行的 `evidence_refs`）
- `checks[1]` cdl_semantics　outputs/pm01-review/f52e3e9e390e09debe0f48150e786b0ad8b876e36f3973e1310976cab215864f/nested/output.cdl（全部 5 个引用见该行的 `evidence_refs`）
- `checks[2]` json_components　run_record:pm01-review:259508edf0f577ea067b62cb22914ed1f7c9048e21044c503cabeab0e4bf4d38#/binding/head_ref/review~0~1code=(\udfff),text=(\u005cudfff)（全部 8 个引用见该行的 `evidence_refs`）
- `checks[3]` fixture_oracle　outputs/pm01-review/f52e3e9e390e09debe0f48150e786b0ad8b876e36f3973e1310976cab215864f/nested/layout.json（全部 6 个引用见该行的 `evidence_refs`）
- `checks[4]` audit_readiness　closure:pm01-review:5179cf757e79a9a15658555cda9f0d06bb629b47680ebccc6529288901bf7734（全部 4 个引用见该行的 `evidence_refs`）
- `checks[5]` all_mandatory_toy_rules　rule_audit:pm01-review:b32ff0a4730c873eb01bf81b9ae35ca3b3d38ffd988f8a6cb2e9f2af80765dd4（全部 4 个引用见该行的 `evidence_refs`）
- `checks[6]` calibre_drc　checkpoint:pm01-review:3e8c59a69bad9825a3baf59cbfb4270c1bbd1b236f5bc649c630fe5ba54bcc01（全部 2 个引用见该行的 `evidence_refs`）
- `checks[7]` calibre_lvs　checkpoint:pm01-review:3e8c59a69bad9825a3baf59cbfb4270c1bbd1b236f5bc649c630fe5ba54bcc01（全部 2 个引用见该行的 `evidence_refs`）
- `checks[8]` production_downstream_open_syntax　checkpoint:pm01-review:3e8c59a69bad9825a3baf59cbfb4270c1bbd1b236f5bc649c630fe5ba54bcc01（全部 2 个引用见该行的 `evidence_refs`）
- `checks[9]` virtuoso_dry_run　checkpoint:pm01-review:3e8c59a69bad9825a3baf59cbfb4270c1bbd1b236f5bc649c630fe5ba54bcc01（全部 2 个引用见该行的 `evidence_refs`）
- `checks[10]` virtuoso_readback　checkpoint:pm01-review:3e8c59a69bad9825a3baf59cbfb4270c1bbd1b236f5bc649c630fe5ba54bcc01（全部 2 个引用见该行的 `evidence_refs`）

## 规则、标注与 body 范围

规则审计 `rule_audit:pm01-review:b32ff0a4730c873eb01bf81b9ae35ca3b3d38ffd988f8a6cb2e9f2af80765dd4`。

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

来源为最终快照 `snapshot:pm01-review:f52e3e9e390e09debe0f48150e786b0ad8b876e36f3973e1310976cab215864f` 的标注、连接与 body 记录。

## 导出清单

清单 URI 为 `outputs/pm01-review/f52e3e9e390e09debe0f48150e786b0ad8b876e36f3973e1310976cab215864f/nested/manifest.json`，SHA-256 为 `4b1e530a1641ef19b6c05b5453b78ac2aaee8fc8846a86a5b062c87b7d28b2d8`。下列 URI 相对于 site 配置目录。

| 类型 | URI | 字节数 | 实际 SHA-256 |
| --- | --- | --- | --- |
| gds | outputs/pm01-review/f52e3e9e390e09debe0f48150e786b0ad8b876e36f3973e1310976cab215864f/nested/output.gds | 2678 | a28379715759a864ee06571fa036c4f80adea5dac476ac8037138e4abafed9d7 |
| cdl | outputs/pm01-review/f52e3e9e390e09debe0f48150e786b0ad8b876e36f3973e1310976cab215864f/nested/output.cdl | 162 | 54bc42aacba5173ca0b5cf2f0afe414f08978184d9e2220cd7422dc91881d7de |
| json | outputs/pm01-review/f52e3e9e390e09debe0f48150e786b0ad8b876e36f3973e1310976cab215864f/nested/layout.json | 584473 | 53442aba2368e5655f007c32f36790e71d13d57b6a04969ff66335bba871376f |

清单未记录产物生成时间。

## 输入与冻结记录

采集模式 `dummy_fixture`，工具 `fixture-reader`，记录 `tool_run:pm01-review:25815624aeb8a8cd3f2561be9af2980732f5d6580ce3b4fbd880962dd655b47a`。命令 —。The fixture reader acquired the inputs in process.

技术包 byte_offset=—, column=—, field=—, line=—, record_index=—, sha256=76f35abfecab7efd9872519582cdf05b8c9bf528bd339027246c9e433cdfd821, uri=tech.json，坐标模型 240c0ea4f8b1901887666bd625a3d7e8f581248c0aecccb450f32cc46546b0ad，单位 2daa4c4c1aa6a76dcd9c967761fafa1b6f21a5dcdaaf5d7b763f76b9f2b82d8e。下表按输入 URI 和 SHA-256 查回 checkpoint 中的捕获。

源 GDS `source.gds` 共 40 个本地图形。包围框 (x_min, y_min, x_max, y_max) 为 (0, 0, 160, 200)，单位为源整数 tick。每 tick 标称 1/1000000000 m，REAL8 解码值 19342813113834067/19342813113834066795298816 m。几何见 `snapshot:pm01-review:f52e3e9e390e09debe0f48150e786b0ad8b876e36f3973e1310976cab215864f#/state/geometry`，单位见 `tech/formats.json#/unit_scale_contract`。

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
| /tmp/tmpjj841tul/input/query/normalized/instance_xref.yaml | 577851e1edda1eeec9028378de9a921456703426ebe582ee297071cdd252a37e |
| /tmp/tmpjj841tul/input/query/normalized/net_xref.yaml | f339bcad09632663fb3efb8f3fddb46b77de862a9d070c5e24076b2d9e4210d6 |
| /tmp/tmpjj841tul/input/query/normalized/device_regions.yaml | 0f74f9117800b8fa1a3755acd220c3c9b8b8c31676deefceee996f24a7876b73 |
| /tmp/tmpjj841tul/input/query/normalized/net_regions.yaml | ee658f343f8aac86af6d358a6cbff7eaf277015c8d188423ef88da51871a95df |

验证记录的 SHA-256 为 `c16422a6b8755866f7573da20d589f2d9785bc11ed62b62b832af2c83c3f01ba`。策略 `validation_policy.json` 的 SHA-256 为 `eb72ecf8a5b5c2e9796d6195cb3059b069a92488e3ec0fa44c192b1b3bc3b000`。

| 冻结记录 | 引用 |
| --- | --- |
| run_record_ref | run_record:pm01-review:259508edf0f577ea067b62cb22914ed1f7c9048e21044c503cabeab0e4bf4d38 |
| closure_ref | closure:pm01-review:5179cf757e79a9a15658555cda9f0d06bb629b47680ebccc6529288901bf7734 |
| final_snapshot_ref | snapshot:pm01-review:f52e3e9e390e09debe0f48150e786b0ad8b876e36f3973e1310976cab215864f |
| initialization_event_ref | initialization_event:pm01-review:593cf96ced1627c46141c7ddb2b2092fe4f678fc790b7d7bc0c39aa2df97498e |
| head_ref | state_head:pm01-review:97aad612e4e93c012d7e3ca1009c2890d4b9ac30e13f4bd2a4af484dfb859019 |
| context_ref | sealed_context:pm01-review:c8253f53c56ec35541ed05f98cbb5d7cca4685fc8344434c02df42a5066b52fe |
| checkpoint_ref | checkpoint:pm01-review:3e8c59a69bad9825a3baf59cbfb4270c1bbd1b236f5bc649c630fe5ba54bcc01 |
| snapshot_checkpoint_ref | checkpoint:pm01-review:3e8c59a69bad9825a3baf59cbfb4270c1bbd1b236f5bc649c630fe5ba54bcc01 |
| target_ref | target_intent:pm01-review:a05c3fd6991cfd72fd5bf78842873eb0552263a3ef388af7659cd64716b92d97 |
| planning_ref | planning_audit:pm01-review:b949b6f7b133a08d13aad0cf6a26c3d66e67698ed815079773d89b304faed458 |
| rule_ref | rule_audit:pm01-review:b32ff0a4730c873eb01bf81b9ae35ca3b3d38ffd988f8a6cb2e9f2af80765dd4 |

诊断文本中，孤立代理码位显示为 \uXXXX，转义前的原始反斜线显示为 \u005c。
