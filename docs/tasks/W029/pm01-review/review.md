# PM-01 独立复核

**反例。** MN0.D 和 MP0.D 的声明网络都是 Y，同属含有 ON.D、OP.D、LY、MY 的四成员分量 C_Y。我仅将 MN0.D 的节点改成 MP0.D 的节点，再经 W028 写入端发布。两条 D 端子的 net、component_refs、分量成员以及节点属于该分量的事实均保持一致。手写 oracle 为 MN0.D 指定 ON.D，其外框为 [62,20,100,70]，对照实物却读到 OP.D 的 [62,110,100,180]。[手写端子和区域](../../../../tests/fixtures/w003_m1/oracle.json) · [独立探针](drain_probe.py)

**实物核法。** 先从 marker 打开 GDS、CDL、layout.json 并逐份核长度与 SHA-256，再从布局的 node_refs 追到图节点及其区域的矩形，把每个节点按层和矩形对照手写 spec 的命名原图或 oracle 的 OD 片段。分量通过这些节点的完整成员名单识别。正常和错接各走同一 validate_core_artifacts 入口，各自的 ValidationResult 可编解码，运行前后仓库快照相等。

| 受测提交 | MN0.D 实物 | json_components | oracle.json / fixture_oracle | 汇总 |
| --- | --- | --- | --- | --- |
| `88d18c8dac9b2a76195b67b54a2fe7d179896896` 正常 | ON.D，C_Y | pass | pass / pass | requires_review |
| 同一旧版，注入错接 | OP.D，C_Y | fail | pass / pass | reject |
| `012864b4e468a40d4766a18ee4186a3d64affc4d` 正常 | ON.D，C_Y | pass | pass / pass | requires_review |
| 同一修订，注入错接 | OP.D，C_Y | fail | fail / fail | reject |

新版结果的 `.../layout.json#/state/terminals/0/node_refs/0` 对应 MN0.D，给出 ON.D 和 OP.D、两边的 C_Y 及完整成员，并链接到 oracle 端子、预期及实读片段、实物节点与分量。两个案例均让 GDS、CDL、audit_readiness、all_mandatory_toy_rules 成功完成。实测清单/JSON 的长度与摘要、RunRecord、snapshot 和具体引用见[修订前](before.json)及[修订后](after.json)。

**Body 语义。** 两组中 MN0.B 均位于本地 BN/C_BN，MP0.B 位于 BP/C_BP；两端本地观测网络列表为空。探针根据 oracle.body_associations 逐段核对两个五段上下文路径、VSS/VDD 供电网，以及所引 rail 分量与本地 body 分量相异。实物保留 local_graph_union=false。

**审查与定向复验。** 已审阅 `88d18c8..012864b` 的产品和测试 diff，核对受测 `layauto_v2` tree 为 `5c7bb6c66a08bc98e05290d06f201b5a104e65d8`，测试 tree 为 `ba2b454e798b8ddcba9ff7e2198d9fe3f41c560f`。审查期间发现，若 oracle 自己把端子指向未声明的分量，早期修订会误归因到实物。独立用原始正确布局分别把 oracle.terminals[0].component 改成 C_typo、region 改成 ON.S，修正后分别得到 error，准确指向 oracle.json#/terminals/0/component、/region。PM 的两种源极对调、缺件及 CDL 场景采用执行方在相同受测源码上的公开入口证据。双解释器全量留在 Stage 6 集成节点。

在仓库根目录，以 CPython 3.12.14 和开发环境依赖运行。旧版在 88d18c8 的独立源码目录执行同一脚本，传入 `--expect-oracle pass`；新版采用如下命令。

```sh
PYTHONPATH=.:tests/contracts python -B docs/tasks/W029/pm01-review/drain_probe.py
git diff --check 88d18c8..012864b
```

**独立结论。** PM-01 指出的分量自证问题已修正。另一组错接即使保持同网、同分量和成员关系，fixture_oracle 仍能指出混淆的 OD 区。修订版两份 JSON 均为 546,535 字节，错接件的实读 SHA-256 为 `7134b04fcb663ac57cd39ded3f3e2ebdb71e9c3d84ceab019aadc4fe7078363f`，与其 marker 相同。此项可以交 PM 复验。
