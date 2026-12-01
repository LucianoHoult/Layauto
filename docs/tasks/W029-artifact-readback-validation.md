# W029 回读已发布的三份文件，记录 Stage 6 验证结果

## 任务要求（PM）

**阶段为已验收并完成 [main 合并版组合验证](#pm3-integration)。** W028 已在 [main 合并版完成组合验证](W028-core-artifact-export.md#pm2-integration)。执行分支为 `codex/w029-artifact-readback-validation`。 目标是让调用者能回答“清单里的文件拿得到吗，实际文件忠于哪一版，哪些检查真正做过”。范围为当前 synthetic 单 cell 的成功无修改路径。正式报告和 terminal 在验证结果之后接入。[W028 文件与清单](W028-core-artifact-export.md) · [架构 §2.7](../architecture.md#27-stage-6artifact-export-与-validation) · [§10.5 验证模型](../architecture.md#105-validation-model)

| 验收项 | 可观察结果 |
| --- | --- |
| A1 输入及依据 | 先从 W027 成功关闭记录和 W028 对应的磁盘清单列出 run、final snapshot、空 ECO 链、manifest 与策略、可用 fixture 预期的来源，独立复核方案。缺少完整已发布清单或收到失败关闭时返回相应前置失败。不同运行复用同一快照时仍核对本次 RunRecord 和清单。 |
| A2 三份真实文件 | 从清单列出的 URI 读取文件，核对长度与实际字节摘要，再从内容独立解读。GDS 比较 top、两个单位、按单位还原的精确几何、层和 datatype、原图重数；CDL 比较引脚、D/G/S/B、模型及全部参数；JSON 对照受检快照的组件、来源、引用、占用和本次运行关联。复用项目已有可靠 reader 或算子，不调用导出编码器重造一份“预期”。 |
| A3 验证结果 | 按现有 fixture 策略和记录合同实现 ValidationResult 与逐项 CheckResult。覆盖三项文件回读、fixture_oracle、audit_readiness 和 all_mandatory_toy_rules。最后一项读取同一受检版的 W027 正式规则审计。区分 execution_status、coverage、finding_severity、policy_disposition，保存来源、位置、原因及耗时。按冻结策略逐项列出 deferred 的外部工具，正常 synthetic 样本汇总为 requires_review。human_report、machine_report 的实际生成和失败归后续 ReportingResult。 |
| A4 正反对照 | 正常例独立查回 40 条本地原图、M1 线端、FIN 5/7 与 M1 末格 130 DBU²，再用 1/3 nm 输出证明物理坐标相等。分别验证文件缺失或摘要不符、可解析但几何/CDL/JSON 语义不符、错误 run/manifest 的拒绝或失败。把完整性与内容比较分别走通，例如在受控测试写入端生成与错误内容摘要一致的一组文件。核实可独立完成的其他检查、局部原因及仓库只读性。 |
| A5 交付 | 提供公开调用、可直接读的正常和失败记录、执行时间、受测版本及命令。开发跑新增和受影响测试、typing、必要的安装入口 smoke，交独立 reviewer 从实物复核至少一项匹配与一项不匹配，修正后定向复验，推回执行分支。双解释器全量留到 Stage 6 集成节点。 |

按[当前验证策略](../../tests/fixtures/w003_m1/validation_policy.json)、[W003 成功及失败合同](W003/contracts.md)及[既有预期记录](W003/examples/records.json)区分各类结果。fixture 预期只作独立对照，其中 expected/layout.json 仅覆盖部分占用样张。文件语义不一致与无法完成解析分别保留 fail / error；已发布的有效清单和其后某件文件的读取失败需能区分。W029 交付点为可读取、可追溯的验证结果，M1 最终验收仍需报告、终态和阶段组合验证。[验证分工](../collaboration/rules.md#verification-reuse)

## 执行指令

> 在 PM 派发的 `codex/w029-artifact-readback-validation` 分支按 A1–A5 实施。从 W028 的实际清单读 GDS、CDL 和 JSON，对照同次运行所选快照与 fixture 预期。让一个正常样本和一个“文件摘要正确、内容却与快照不符”的对照经过同一验证入口，逐项给出可定位的结果。先独立复核方案，再实现并复核，提交实物证据和完整 SHA，交 PM 验收。

## 执行交付

公开入口从磁盘清单核三件实物，并出具 11 项检查记录。正常样本为 requires_review。摘要正确的 CDL 反例在第 2 行第 23 列定位到 MN0.NFIN 的 5→6，汇总为 reject。开发和独立复核证据已备 PM 验收。[逐项依据](W029/plan.md) · [公开调用、样本与受测版本](W029/handoff.md) · [独立复核](W029/code-review.md)

<a id="pm01"></a>

## PM-01　独立样本对调源极分量后仍报通过

PM 在交付提交 `75a44e7b0ae890bc5bb16cad2f8aa67a8a71378a` 上复核。该版产品、测试和打包配置与受测提交 `ec51b6e8b731efe804eb129839299d59f9b0e1b5` 一致。A2 的快照对照能准确定位本例。A3/A4 中独立的 fixture 端子对照有一项 P2 必须修正，修复后重新验收。

| 同一成功关闭、同一快照 | 从实物读回的事实 | 公开验证结果 |
| --- | --- | --- |
| 正常 | MN0.S 的分量包含下方源区 ON.S，MP0.S 的分量包含上方源区 OP.S，各有 3 个节点 | 六项本地通过、五项延期，汇总 `requires_review` |
| 只对调两个源极的分量引用 | 两个端子的网络仍分别写 VSS 和 VDD，但引用的物理分量与对应源区相反 | JSON 快照检查指出端子 2 的 `component_refs/0/sha256`；独立 `fixture_oracle` 仍报 `pass/complete`，汇总 `reject` |
| 同时对调节点和分量引用 | 每个节点都属于其所引分量，但仍指向另一个器件的源区 | 同样只有 JSON 快照检查报错，独立端子对照仍报通过 |
| 单独移走已发布的 GDS | marker、CDL 和 JSON 仍可读取 | GDS 和依赖它的 fixture 项报 `error`，其余四项本地检查通过，fixture 内其余三个对照也通过 |

正常及两个对调案例的 JSON 长度一致，各自实物摘要均匹配各自清单。PM 从磁盘文件的分量成员、节点和区域坐标得到 ON.S 的外框 `[20,20,58,70]`，OP.S 的外框 `[20,110,58,180]`。独立样本为 MN0.S、MP0.S 分别指定这两个源区和 C_VSS、C_VDD。当前 `oracle_relations` 用正在受检的端子引用给分量命名，后面仅核对成员数。两个分量都有 3 个成员，交换后它仍把两条关系记录为匹配。错误输出在本例中被快照检查拦下；fixture 项对端子关系给出的通过结论有误。[手写样本](../../tests/fixtures/w003_m1/oracle.json) · [受检逻辑](../../layauto_v2/validation/fixture_layout.py) · [四组实测](W029/pm01-results.json)

在仓库根目录用下列命令复跑。探针使用临时站点、W028 发布器和 W029 公开验证入口，比较前后仓库内容并检查结果记录可读。PM 另用既有实物探针重核交付的两份清单、六件文件及 CDL 的 5→6 差异。原 115 项定向测试、typing、构建及安装按相同受测源码采信。双解释器全量仍在 Stage 6 集成节点执行。[公开复现脚本](W029/pm_terminal_components.py) · [原交付证据](W029/handoff.md)

```sh
PYTHONPATH=.:tests/contracts python -B docs/tasks/W029/pm_terminal_components.py
```

### 补修交接

> 在原 W029 分支处理 PM-01。先复跑上述两个对调例。从磁盘 layout 的节点、区域和分量成员出发，与手写样本的命名区域及端子关系独立核对，给出出错端子、预期和实读的依据。两个对调例均须让 `oracle.json` 分项和 `fixture_oracle` 报 `fail`，保留 JSON 快照检查、其他可执行结果及整包 `reject`。正常、缺件和原 CDL 反例按各自原预期返回。保持本地物理分量与外部 body 关联的现有语义。补定向回归，请独立 reviewer 用另一组等大小分量或另一种错接复验，记录实际命令、证据和受测提交，推回原分支交 PM。仅跑新增及受影响检查。

### PM-01 执行补修

开发先在 `88d18c8dac9b2a76195b67b54a2fe7d179896896` 原样运行上面的 PM 探针，确认两种对调均出现 `json_components=fail`、`oracle.json=pass` 和 `fixture_oracle=pass`。受测修订为 `012864b4e468a40d4766a18ee4186a3d64affc4d`。[修前实测](W029/pm01-fix/before.json) · [修正与测试](https://github.com/LucianoHoult/Layauto/commit/012864b4e468a40d4766a18ee4186a3d64affc4d)

验证器沿 layout.json 的端子 node_refs 找到实际节点、几何区域、图层与矩形。分割的 OD 区域按手写 oracle.fragments 命名，其余区域取 spec.shapes 的层和矩形；仅提供原四个 fixture 文件时，可从 expected/layout.json 已读取的 geometry 取得同一组原图名称。每个分量用实际成员的完整区域名单与 oracle.components 相配，然后核对端子所属器件、端子角色、节点区域、所引分量及成员关系。结果记录两侧的名称、成员、实物引用与手写依据。Body 的本地 BN/BP 和经外部上下文关联的电源网分别核验。

| 公开入口输入 | 独立端子对照的实读 | oracle.json | fixture_oracle | 汇总 |
| --- | --- | --- | --- | --- |
| 正常 | MN0.S 接 ON.S / C_VSS，MP0.S 接 OP.S / C_VDD | pass | pass | requires_review |
| 只换源极分量 | MN0.S 的节点仍为 ON.S，所引 C_VDD 含 OP.S、LP、MP；MP0.S 的节点仍为 OP.S，所引 C_VSS 含 ON.S、LN、MN。两节点均不属于所引分量 | fail | fail | reject |
| 同时换节点和分量 | MN0.S 实接 OP.S / C_VDD，MP0.S 实接 ON.S / C_VSS。两个节点都属于所引分量，仍与手写端子规定相反 | fail | fail | reject |
| 缺 GDS | GDS 读回和 fixture 的 GDS 分项报 error，fixture 内 CDL、layout、oracle 三项通过 | pass | error | reject |
| 原 CDL 反例 | 实物 MN0.NFIN 为 6，快照及独立 CDL 期望均为 5，定位 output.cdl:2:23 | pass | fail | reject |

两个错接样本的实际 JSON 长度与 SHA-256 均符合各自 marker。每份记录保留 11 项检查和四个 fixture 分项。错接样本的 JSON 快照检查也各自给出 fail，GDS、CDL、审计就绪及十条正式规则检查通过。五项外部检查仍为 deferred。[全部实测](W029/pm01-fix/results.json) · [仅换分量的完整记录](W029/pm01-fix/records/pm-swapped.json) · [同时换节点和分量的完整记录](W029/pm01-fix/records/pm-swapped-node-and-component.json)

独立 reviewer 另将 MN0.D 的节点换成 MP0.D 的节点。两者都在 C_Y，网络同为 Y；新版从矩形辨出实读 OP.D，期望 ON.D。正常和错接两组都保留了本地 body 分量与上下文电源关联。[独立复核与复跑命令](W029/pm01-review/review.md)

**验证范围与复跑。** 在仓库根目录使用 CPython 3.12.14、pytest 9.2.0 和 mypy 2.4.1。取证脚本的两个参数分别是新的临时站点父目录和证据输出目录。它调用原 PM 探针和原 CDL 正反样本生成器，重算实际字节的长度与 SHA-256，并核对仓库只读性。

```sh
PYTHONPATH=.:tests/contracts python -B docs/tasks/W029/pm01-fix/evidence.py /tmp/w029-pm01-sites /tmp/w029-pm01-evidence
python -B -m pytest -p no:cacheprovider -q tests/contracts/test_w029_fixture_policy.py --tb=short
python -m pytest -q tests/contracts/test_w029_readback.py \
    tests/contracts/test_w029_gds.py::test_one_third_nm_preserves_all_physical_coordinates \
    tests/contracts/test_w029_gds.py::test_shorter_m1_with_published_digest_is_located \
    tests/contracts/test_w029_cdl_layout.py::test_json_with_matching_digest_but_wrong_version_reaches_public_validation
python -m mypy
```

新增及受影响测试共 **22 项通过**。fixture 策略组 14 项（7 项新增）耗时 93.56 秒，公开读回组合 8 项耗时 230.33 秒。严格类型检查 133 个源文件通过。六次公开入口取证含建样、关闭、导出和验证，耗时 150.83 秒。独立复核提交为 `7d06d5503395c93452e79ad46d2d16f0246165bc`，实测证据提交为 `a0bea5b4b1d1d488dd48d2487276bba12e7c6399`。本次沿用原交付的打包配置、安装入口和上游导出证据，双解释器全量保留在 Stage 6 集成节点。PM-01 补修交 PM 重新验收。

<a id="pm2-receipt"></a>

## PM2　补修复验及合并前接收

PM 在交付提交 `db17ca6a22306ca8be51769d10edf71d90211aff` 上，以 CPython 3.12.14 从临时站点重跑[原四组探针](W029/pm_terminal_components.py)。同一个第 0 版快照中，正常样本六项本地通过、五项延期，汇总为 `requires_review`。只换两个源极的分量时，独立样本比较定位到端子 2 的 `component_refs/0`。把节点和分量一起换时，比较定位到该端子的 `node_refs/0`。两例均由 JSON 快照检查和独立 fixture 检查分别报错，整包 `reject`；其余四项本地检查通过。单独移走 GDS 时，GDS 回读及其 fixture 比较报 `error`，三项独立 fixture 对照仍通过。仓库观测前后一致。[PM 本次实测](W029/pm02-receipt.json)

PM 另用 `ValidationResult.from_bytes` 解读执行方的两份完整错接记录，逐件核对 11 项结果及 MN0.S、MP0.S 的预期与实读区域、分量和成员关系。独立 reviewer 的同网同分量漏极反例在相同产品树上成立。产品、测试和构建配置均与受测提交 `012864b4e468a40d4766a18ee4186a3d64affc4d` 相同。补修的 22 项定向检查及 133 文件 typing 采信该受测版，原交付证据按所覆盖且未变的范围采信。[执行证据](W029/pm01-fix/results.json) · [独立复核](W029/pm01-review/review.md)

**PM-01 关闭，A1–A5 通过合并前验收。** 合并版将组合运行 W028 导出、W029 回读和验证结果解码，双解释器全量在 Stage 6 阶段验收时执行。范围为当前 synthetic 单 cell 无修改流程。

<a id="pm3-integration"></a>

## PM3　main 合并版组合验证

[PR #103](https://github.com/LucianoHoult/Layauto/pull/103) 合并提交为 `acbb42314df51cf5e077e8ddf4166d465ab9f499`，与 PM2 验收头 `501dfac3679c4062cf59cf8b42bdf2ff5417b15e` 的完整树相同。以下两组在合并提交的独立工作区各从实际样本建版，经 W027 关闭、W028 导出、W029 验证，再解码 ValidationResult。两组的仓库观测均前后一致。

| 环境 | 比较 | 实物与结果 |
| --- | --- | --- |
| Python 3.10.22 | 同快照的正常与错误 CDL | 正常六项本地通过、五项延期，汇总 requires_review。40 条原图、M1 端点 X=45 nm、末格 130 DBU²、FIN 5/7 可从产物读出。仅把导出 CDL 的 MN0.NFIN 改为 6 后，162 字节与清单摘要仍正确。快照和 fixture 均在 output.cdl:2:23 报 5→6，整包 reject。 |
| Python 3.12.14 | 同属网络 Y、同属分量 C_Y 的两个漏极 | 正常件中 MN0.D 引用 ON.D。将该节点换为 OP.D，节点仍属于 C_Y，快照检查与独立样本检查均报错。oracle 定位到端子 0 的 node_refs/0，保留两侧区域及完整分量成员。其余四项本地检查通过。两个本地 body 分量与外部电源支持可以分别追溯。 |

[实际合并版的运行引用、文件摘要与定位](W029/pm03-integration.json)。在仓库根目录、对应版本的开发环境中分别执行：

```sh
PYTHONPATH=.:tests/contracts python -B docs/tasks/W029/example.py "$(mktemp -d)"
PYTHONPATH=.:tests/contracts python -B docs/tasks/W029/pm01-review/drain_probe.py
```

**W029 集成验收通过。** [W030](W030-stage6-run-reports.md) 接续两份运行报告与 ReportingResult。双版本全量回归在 Stage 6 终态集成时执行，本次为合并版定向组合检查。
