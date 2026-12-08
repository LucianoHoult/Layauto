# M1 服务器初测

第一轮用服务器自己的 Python 在新目录跑已验收的 Stage 6 样本；第二轮用现场输入的只读副本，定位第一个格式、绑定或能力差异。首轮依据是[实际合并版的双解释器和实物验证](../tasks/W031-stage6-terminal-publication.md#pm03-integration)。M1 里程碑整体核验由 [W032](../tasks/W032-m1-no-change-acceptance.md) 继续。

## 取得并运行基线

产品来源是 `32e1e8c5415e6058acc65a9c98322b22399c555a`；整合验收记录后的 `367ca0b42d356a2c9d16c0bcd4829c792688d029` 与它的产品、测试和打包配置相同。试用分支为 `codex/m1-server-trial`，包含本说明和只读调用示例。每次交付给服务器时固定并记录完整 commit。可从 GitHub 下载该 commit 的源码 ZIP 并复制到内网，解压后进入含 `pyproject.toml` 的根目录。保留 `docs/` 和 `tests/`，样本命令会读取其中的文件。Git checkout 用 `git rev-parse HEAD` 记版本，ZIP 用下载链接中的完整 SHA 记版本。

在 Linux 上选择 Python 3.10 或 3.12，以下以 3.12 为例；服务器只有 3.9 时先看[目标机只有 Python 3.9](#python39-server)。在允许安装依赖的环境运行：

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install '.[gds,drc,test]'
python -m pip check
```

离线服务器可在相同 Python 小版本、操作系统、CPU 架构和兼容 glibc 的联网机器上，从同一份源码将项目和依赖构建到新的空目录。例如运行 `python -m pip wheel -w wheelhouse '.[gds,drc,test]'`，把 `wheelhouse/` 与同一 SHA 的源码一起传入。在目标 venv 执行 `python -m pip install --no-index --find-links=wheelhouse 'layauto[gds,drc,test]==0.2.0'` 及 `python -m pip check`。wheel 文件名中的包版本不足以区分不同 Git 提交，保留该批次的 SHA。

```sh
out=$(mktemp -d)
printf '%s\n' "$out"
python -VV > "$out/python.txt"
python -m pip freeze > "$out/packages.txt"
PYTHONPATH=.:tests/contracts python -B docs/tasks/W031/example.py \
  "$out/run" normal --records "$out/records" > "$out/terminal.json" 2> "$out/stderr.log"
```

查看 `$out/records/normal.json`。预期为 `lifecycle_status=terminal`、`deployment_disposition=requires_review`、快照版本 0、空 ECO 链；验证中 6 项通过、5 项外部检查延期，两份报告均写成。GDS、CDL、JSON 和两份报告的实际路径可从记录和清单查回。若未生成正常记录，先看退出码和 `$out/stderr.log`。该命令准备并运行仓库自带的合成输入。

<a id="python39-server"></a>

## 目标机只有 Python 3.9

2026-12-07 用户反馈：代码上传到生产服务器后只有 Python 3.9。产品声明 `requires-python >= 3.10`，阶段验收只覆盖 3.10/3.12。PM 在 `e72f8f6` 上用 CPython 3.9.25 实测：源码能编译，但 `layauto_v2` 的 66 个模块导入时在 `typing.TypeAlias` 处失败。补掉这一层后，又在 18 个模块的 `field(kw_only=...)`、4 个模块的 `dataclass(slots=True)` 及运行期的 `X | None` 处失败；另有 `zip(strict=True)`。因此不能直接用 3.9 运行，也不应绕过 `requires-python` 强装。

可选路径，按推荐顺序：

| 路径 | 做法 | 影响 |
| --- | --- | --- |
| A1 系统 3.12 | 请服务器管理员从 OS 发行版仓库安装 `python3.12`（如 RHEL/Rocky 8.10、9.4 及以上的 AppStream）或现有的 3.10+ 模块，然后按上文流程建 venv | 不改代码，测试的就是已验收基线。需要管理员操作 |
| A2 便携 3.12 | 上传预编译、可重定位的 CPython 3.12（python-build-standalone `install_only` 包），解压到普通用户目录，无需 root，不改系统 Python | 不改代码，已在下方模拟验证。需确认上传解释器二进制包符合“向内只上传代码”的边界 |
| B 移植到 3.9 | 改写约 25 个以上模块，把 3.9 加入支持矩阵和每次阶段的全量回归，并约束 M2 后续开发 | 改变平台支持合同，需用户决定；3.9 已于 2025-10 停止上游维护；现场测试的不再是已验收版本，需重新验收。不推荐 |

先在服务器上确认平台：`uname -m`、`ldd --version | head -1`、`cat /etc/os-release`，并用 `ls /usr/bin/python3*` 查看是否已有 3.10+。A2 所用的 x86_64/aarch64 构建要求 glibc ≥ 2.17。

**A2 离线步骤。** 在联网机器上准备与服务器 CPU 架构一致的三件物品，连同 `SHA256SUMS` 中对应的行一起传入：

```sh
rel=20261201; py=cpython-3.12.16+${rel}-x86_64-unknown-linux-gnu-install_only.tar.gz   # aarch64 机器换架构名
curl -LO "https://github.com/astral-sh/python-build-standalone/releases/download/${rel}/${py/+/%2B}"
curl -L "https://github.com/astral-sh/python-build-standalone/releases/download/${rel}/SHA256SUMS" | grep " ${py}\$" > python.sha256
mkdir -p build && tar -xzf "$py" -C build   # 用同一解释器下载 wheel，保证 ABI 一致
build/python/bin/python3 -m pip download --only-binary=:all: -d wheelhouse pyyaml   # 需要时加 pytest
# 源码：GitHub 上固定 SHA 的 ZIP，或 git archive <SHA>
```

服务器上（普通用户，无需联网）：

```sh
sha256sum -c python.sha256
mkdir -p "$HOME/opt" && tar -xzf "$py" -C "$HOME/opt"
cd Layauto            # 已解压的固定 SHA 源码根目录
"$HOME/opt/python/bin/python3.12" -m venv .venv
. .venv/bin/activate
python -m pip install --no-index --find-links=/path/to/wheelhouse pyyaml
python -m pip check
```

随后按上文命令运行样本；`m1_server_input.py` 也以 `PYTHONPATH=.` 运行。产品运行期只导入标准库和 PyYAML；`numpy`、`matplotlib` 虽列在 `dependencies` 中，样本和两个只读入口均未导入。`gdstk`、`klayout` 仅用于测试辅助和 DRC extra。若需执行 `pip install .`，wheelhouse 须另含这些依赖。

**模拟验证（2026-12-07，PM）。** 环境为 Ubuntu 24.04 x86_64。用 `env -i` 清空环境、`PATH` 中不含任何其他 Python，按上述步骤从 `git archive e72f8f6fd71f149193221fc9192d879096ea3939` 的源码包运行，`--no-index` 离线安装。解释器 `cpython-3.12.16+20261201-x86_64-unknown-linux-gnu-install_only.tar.gz` 的 SHA-256 与官方 `SHA256SUMS` 一致；wheelhouse 只含 `pyyaml-6.0.4`，`pip check` 无问题。W031 正常样本退出码 0，stderr 为空。记录为 `lifecycle_status=terminal`、`deployment_disposition=requires_review`、快照版本 0、`eco_commits=[]`，验证 6 项通过、5 项延期，报告状态为 pass，`report.json`/`report.md` 均已写出。W015 正常清单的 `cell` 入口退出码 0：`completed`，读入 23 个文件，`external_body=not_selected`，`parent_global=unknown`，`source_comparison=indeterminate`，与 [W016 A1](../tasks/W016-single-cell-analysis.md) 的要求一致。三件物品的 SHA-256：解释器 `ed82eead6b80ced86c75b6c7ecaa204e2dc4cb5b780eea0475f68414595afe55`，PyYAML wheel `93bfb2459195406a518e2f487a9bbf01df240175f31e06f5a252ac6734c7bbf0`，源码包（`git archive --prefix=Layauto/`）`bf582e7dc169d216e597d011bfb617975aa3d2839c8e2029c722ac3146dbec20`。这只证明打包和运行路径可行，不代表目标服务器的 OS、glibc 或现场输入已经验证。

## 读取现场文件

同一代码可直接调用两个只读入口。将下列命令的路径换成现场实际准备的清单。从源码根目录、已激活上述 venv 的 shell 运行。要留档，可将 stdout、stderr 分别重定向到本次测试目录。

```sh
python -B docs/environment/m1_server_input.py site /path/to/site_config.yaml
python -B docs/environment/m1_server_input.py cell /path/to/analysis.json
```

- `site` 调用 `read_inputs`，查看完整运行的输入能否按声明读入。包括 source/target、GDS、raw query/header、工艺和策略。返回 `success` 表示完成读取。
- `cell` 调用 `analyze_cell`，适合只有待分析的底层 cell、没有 target 或外部 tapcell 的场景。需要 source GDS/CDL、工艺、raw query、匹配的分析 header 等。显式选择 `external_body.kind=not_selected` 后，本地事实可单独分析，父级和全局连接保持未知。正常对照清单在 `docs/tasks/W015/evidence/candidate-input/analysis.json`。[输入合同与范围](../../README.md#read-only-single-cell-analysis)
- 当前产品支持声明的 synthetic、flat 子集。保留现场 query 的实际来源、header、单位和摘要；不匹配时记录 `rejected`、`unsupported` 或具体读取错误。遇到真实 profile 尚未支持时，把缺项交回适配。完整的 no-change 导出和只读分析用途不同。
- 小脚本退出码 0 表示该入口完成，2 表示请求被拒绝或能力不支持。已完成的分析仍可含测量差异，须结合 `issues` 和各范围状态。生产工具结果以现场实测为准；本轮软件样本的五项外部检查均延期。

## 反馈和合并

反馈一条可重跑的现象即可：完整 commit、系统/CPU 与 Python 版本、所用入口及命令、输入类型及是否有外部 body、预期、实测状态、首个错误和文件/字段位置。环境问题可附 `pip check` 和相关包版本；有最小脱敏片段时附上。受限的版图、网表、PDK 与完整日志可留在内网，用现场编号和摘要关联。

确认属于 M1 的问题后，在 `codex/m1-server-trial` 上分项复现、修复、定向回归，发布新的固定 SHA 回现场复测。PM 将通过复验的通用修复以 PR 合入 `main`，再将该 `main` 合入 `codex/m2-first-shrink`，让 M2 尽早带上同一修复。站点专有的工艺值或路径放在相应的本站配置中。接口冲突用同一个现场反例检查 M1 的无修改路径，并检查 M2 的缩减路径。M2 达到自己的验收条件后再向 `main` 提 PR。阶段或里程碑在实际集成版跑双版本全量，各次小修验证新增及受影响范围。
