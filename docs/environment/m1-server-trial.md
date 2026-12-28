# M1 服务器初测

第一轮用服务器自己的 Python 在新目录跑已验收的 Stage 6 样本；第二轮用现场输入的只读副本，定位第一个格式、绑定或能力差异。首轮依据是[实际合并版的双解释器和实物验证](../tasks/W031-stage6-terminal-publication.md#pm03-integration)。M1 里程碑整体核验由 [W032](../tasks/W032-m1-no-change-acceptance.md) 继续。

## 取得并运行基线

产品来源是 `32e1e8c5415e6058acc65a9c98322b22399c555a`；整合验收记录后的 `367ca0b42d356a2c9d16c0bcd4829c792688d029` 与它的产品、测试和打包配置相同。试用分支为 `codex/m1-server-trial`，包含本说明和只读调用示例。每次交付给服务器时固定并记录完整 commit。可从 GitHub 下载该 commit 的源码 ZIP 并复制到内网，解压后进入含 `pyproject.toml` 的根目录。保留 `docs/` 和 `tests/`，样本命令会读取其中的文件。Git checkout 用 `git rev-parse HEAD` 记版本，ZIP 用下载链接中的完整 SHA 记版本。

在 Linux 上主推 **Python 3.13**，同时保留 **Python 3.10** 兼容底线；以下以 Python 3.13 为例。在允许安装依赖的环境运行：

```sh
python3.13 -m venv .venv
. .venv/bin/activate
python -m pip install '.[gds,drc,test]'
python -m pip check
```

**无编译/离线极简运行边界（方案 2A）。** [W037](../tasks/W037-py313-primary.md) 已在 `env -i` 隔离环境下验证：仅依赖 **Python 3.13 标准库 + 纯 Python 版 `PyYAML` 源码目录**（无 `_yaml` C 扩展、不安装 `numpy`/`matplotlib`/`gdstk`/`klayout`），即可全量导入 `layauto_v2/` 全部活跃模块并运行 `read_inputs`、`analyze_cell`（含/不含外部 body）及 W031 正常 `no_change` Stage 1→6 闭环。面向隔离服务器上传的完整纯明文 Release 目录组装脚本与空白配置模板归 [W039](../tasks/W039-m1-trial-release.md)；本项验证不替代隔离服务器真实 OS/glibc/PDK 实测。

离线服务器如需完整测试依赖，可在相同 Python 小版本、操作系统、CPU 架构和兼容 glibc 的联网机器上，从同一份源码将项目和依赖构建到新的空目录。例如运行 `python -m pip wheel -w wheelhouse '.[gds,drc,test]'`，把 `wheelhouse/` 与同一 SHA 的源码一起传入。在目标 venv 执行 `python -m pip install --no-index --find-links=wheelhouse 'layauto[gds,drc,test]==0.2.0'` 及 `python -m pip check`。wheel 文件名中的包版本不足以区分不同 Git 提交，保留该批次的 SHA。

```sh
out=$(mktemp -d)
printf '%s\n' "$out"
python -VV > "$out/python.txt"
python -m pip freeze > "$out/packages.txt"
PYTHONPATH=.:tests/contracts python -B docs/tasks/W031/example.py \
  "$out/run" normal --records "$out/records" > "$out/terminal.json" 2> "$out/stderr.log"
```

查看 `$out/records/normal.json`。预期为 `lifecycle_status=terminal`、`deployment_disposition=requires_review`、快照版本 0、空 ECO 链；验证中 6 项通过、5 项外部检查延期，两份报告均写成。GDS、CDL、JSON 和两份报告的实际路径可从记录和清单查回。若未生成正常记录，先看退出码和 `$out/stderr.log`。该命令准备并运行仓库自带的合成输入。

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

确认属于 M1 的问题后，在 `codex/m1-server-trial` 上分项复现、修复、定向回归，发布新的固定 SHA 回现场复测。PM 将通过复验的通用修复以 PR 合入 `main`，再将该 `main` 合入 `codex/m2-first-shrink`，让 M2 尽早带上同一修复。站点专有的工艺值或路径放在相应的本站配置中。接口冲突用同一个现场反例检查 M1 的无修改路径，并检查 M2 的缩减路径。M2 达到自己的验收条件后再向 `main` 提 PR。阶段或里程碑在实际集成版跑双版本全量（Python 3.13 主版本 + Python 3.10 兼容底线），各次小修验证新增及受影响范围。
