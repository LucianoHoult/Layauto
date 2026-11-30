# W028 导出交接

执行分支 `codex/w028-core-artifact-export`，起点 `25e44619602de6313904cb25cef6b41e7a341467`，产品与测试提交 `a6efd724ee56decfe80f03ab536136a2a7fa3c9a`。实施前先从成功、C14 两个实际关闭记录追到各自快照。[来源读回](source-readback.jsonl) · [方案及字段](plan.md) · [独立方案复核](plan-review.md)

## 可打开的产物

样本 run 为 `w028-demo`，快照版本为 0，ECO 链为空。[实际清单](sample/outputs/w028-demo/98560efaeb1c4c882b9abe8be6980e75fa21669d78a821271f0799a676e05edb/first/manifest.json) 记录各文件 URI、类型、必需性、字节数和 SHA-256。清单本身为 1,359 字节，SHA-256 为 `95e9a119cee0ee5271322b15e8aef56494489edec977f373d09149c1b0a79cd9`。

| 文件 | 字节数 | 实际文件 SHA-256 |
| --- | ---: | --- |
| [output.gds](sample/outputs/w028-demo/98560efaeb1c4c882b9abe8be6980e75fa21669d78a821271f0799a676e05edb/first/output.gds) | 2,678 | `a28379715759a864ee06571fa036c4f80adea5dac476ac8037138e4abafed9d7` |
| [output.cdl](sample/outputs/w028-demo/98560efaeb1c4c882b9abe8be6980e75fa21669d78a821271f0799a676e05edb/first/output.cdl) | 162 | `54bc42aacba5173ca0b5cf2f0afe414f08978184d9e2220cd7422dc91881d7de` |
| [layout.json](sample/outputs/w028-demo/98560efaeb1c4c882b9abe8be6980e75fa21669d78a821271f0799a676e05edb/first/layout.json) | 546,087 | `db3b6ba8863a6d295283d4c44bb80f189d0f1d6607b5326e2ee3a264b34ea6c3` |

GDS 可以用支持 GDSII 的查看器打开，顶层为 INV_M1_SYNTH。用 gdstk 及独立测试 reader 检查了 40 条原图的层、datatype、几何及重数，单位为 1 nm，M1 原线端 X=45。正常原图的几何签名各出现一次；另加一条重合的 MARKER 验证两条记录均写出。CDL 可直接打开，端口顺序为 A、Y、VSS、VDD，两个模型各有六个显式参数，NFIN 为 5、7。

为让同一格出现两个独立 LI 来源，演示样本在捕获前将 LI 的 X 格宽从 20 DBU 调到 160 DBU，重绑后照常通过十条规则。物理输入、M1 工艺格轴沿用正常值。JSON 的 LI (0,3) 两片回指 GDS 偏移 1648 和 1776，各有独立的 region/piece。M1 (2,2) 的范围 (32,48)–(45,58) 为 130 DBU²，回指偏移 2352。另一份 CUT 对照沿用 W025 的输入，验证同一 LI 在同格内分裂成两片各 36 DBU²、相隔 2 nm，来源分别可追到 LI 和 CUT。[CUT 实测读回](cut-readback.json)

## 公开调用与复现

对已经由 W027 成功关闭的运行，调用 `export_core_artifacts(repository, run_id, export_attempt_id)`。所有 URI 均相对于**本次运行实际捕获的 site 文件父目录**，包括在另一目录复用相同快照的情况。先把三份不可覆写的对象写完，逐件读回实际字节，最后以本地原子硬链接公开 `manifest.json`。使用 `ArtifactManifest.from_bytes` 可从磁盘恢复有类型的清单并检查版本、引用、文件集及路径；独立重算文件 SHA-256 可验证实际交付内容。文件系统需支持同目录硬链接，存储能力为 local_filesystem_best_effort，无掉电持久性保证。失败后已完整写出的孤立文件可保留，用新的 export_attempt_id 重试。[API 示例](../../../README.md#export-the-closed-layout)

在仓库根目录、已安装项目开发依赖的 Python 3.10+ 环境执行。第一条命令只用标准库读取已提交的样本，后两条从原始 fixture 启动一个新运行，生成新清单并读回。每次实际捕获会绑定输入所在目录，新的快照和 RunRecord 引用可以不同。

```sh
python -B docs/tasks/W028/inspect_sample.py docs/tasks/W028/sample \
  outputs/w028-demo/98560efaeb1c4c882b9abe8be6980e75fa21669d78a821271f0799a676e05edb/first/manifest.json
sample_parent=$(mktemp -d)
manifest=$(PYTHONPATH=.:tests/contracts python -B docs/tasks/W028/example.py "$sample_parent")
python -B docs/tasks/W028/inspect_sample.py "$sample_parent/input" "${manifest#"$sample_parent/input/"}"
```

使用 `example.py <新目录> --split-li` 生成 CUT 对照，读回时也传入 `--split-li`。前置来源检查与独立代码探针分别用以下命令重现。后者另需 `pip install '.[gds]'`。

```sh
PYTHONPATH=.:tests/contracts python -B docs/tasks/W028/source_readback.py
PYTHONPATH=.:tests/contracts python -B docs/tasks/W028/review_probe.py
```

## 验证命令

```sh
python -B -m pytest -p no:cacheprovider -q tests/unit/test_w028_manifest.py tests/contracts/test_w028_export.py
python -B -m pytest -p no:cacheprovider -q tests/contracts/test_w027_boundaries.py tests/contracts/test_w027_cases.py tests/unit/test_w027_wire_compatibility.py
python -B -m pytest -p no:cacheprovider -q tests/contracts/test_w023_boundaries.py tests/unit/test_w006_publication.py::test_dependency_direction_and_no_builtin_hash_as_content_identity tests/unit/test_w005_formats.py
python -m mypy
```

以下命令从干净源码构建 sdist 和 wheel，在全新环境安装 wheel。隔离解释器先从 site-packages 加载公开 API，再使用仓库内样本准备器实际生成三个文件并验摘要。[安装冒烟脚本](installed_smoke.py)

```sh
checkout=$PWD
pack=$(mktemp -d)
mkdir "$pack/src"
git archive a6efd724ee56decfe80f03ab536136a2a7fa3c9a | tar -x -C "$pack/src"
python -m build "$pack/src" --outdir "$pack/dist"
python -m venv "$pack/venv"
"$pack/venv/bin/python" -m pip install "$pack"/dist/*.whl pytest
"$pack/venv/bin/python" -m pip check
"$pack/venv/bin/python" -IB "$checkout/docs/tasks/W028/installed_smoke.py" "$checkout"
```

GitHub 首次推送触发邮箱隐私保护（GH007）。改用本仓库已有的 Codex noreply 地址后，受测提交从 `1754fe8c9bc2e3b405db73934be3f39011caef61` 映射到上列公开产品提交。两者完整 Git tree 均为 `793e2fe85af5214ae54588edb1d8288ddadecb8e`，安装冒烟及独立复核据此采信。

## 实跑与采信范围

新增及受影响的定向测试合计 76 项通过。Linux、CPython 3.12.14，pytest 9.2.0、mypy 2.4.1、PyYAML 6.0.4；独立 GDS reader 为 gdstk 1.0.2。产品提交的源、测试和配置 tree/blob 身份另见[独立代码复核](code-review.md)。

| 实测范围 | 结果 |
| --- | --- |
| W028 公开合同 | 13 项通过。正常读回时移开 GDS、两份输入 CDL 和 export_policy，并禁止读取 live head。逐项核对整份 JSON state；第二个 run 持自己的 context/RunRecord、保留原 snapshot。C14、未封存、已封存且开放、RunRecord 冻结失败均有定位的错误。预占对象和清单均保留原字节。第二份文件实写 7 字节后注入异常，仅第一份最终对象可见；新尝试成功。 |
| W028 清单 wire | 11 项通过。覆盖跨运行引用的类型化读回、错误版本、缺件、重复类型/URI、错误摘要/大小/必需性和错链。独立复核另验重复 JSON 键、错误 snapshot ref 类型。 |
| W027 受影响回归 | 20 项通过（804.04 秒）。覆盖正常关闭、C14、冻结失败、复用、重放、并发及旧 wire，来源为上列两份 W027 合同和一份 wire 单测。 |
| 上游格式与模块边界 | W005 格式与独立答案、W006 依赖方向、W023 初始化边界共 32 项通过。 |
| 项目严格类型检查 | 120 个源文件，0 项错误。 |
| 构建与干净安装 | 从产品提交的 git archive 构建。sdist SHA-256 为 `78d4cc7bfc7d66f0595902b9e337cb00d63298095da2da707345fbcc08301a43`，wheel 为 `7fccb0108edd7f97152f544ebb5bf3c790d04878e07a7be1821607019c22036d`。新环境依赖检查通过，147 份 Python 源文件及类型标记逐字节符合受审源码。隔离解释器实际发布三个对象，重算文件长度及 SHA-256，仓库状态前后一致。[安装读回](wheel-smoke.json) |
| 独立代码复核 | 在标准 20 DBU LI 网格上实跑正常、跨站点复用、C14；第四次写清单只写入 19 字节，目录中仅有三份完整文件。初审发现的清单解码问题已修复并独立复验。[独立结果](review-results.jsonl) |

W027 已合入的规则证明、快照发布及旧 wire 以起点及其阶段验收记录为依据。此任务沿用原有生产者；原 pipeline 的 12 个函数定义经 AST 对照一致。样本导出后，清单读回修正保持三件序列化和清单编码，已用最终读回器重新核验交付实物。后续如存储、编码、输入或关闭绑定发生变化，应重跑相应合同和失败探针。双解释器全量验证在 Stage 6 实际集成版执行。后续正式 validation、reporting 和 terminal disposition 由各自任务验收。
