# Layauto M1 服务器试用版

固定源码提交为 `e72f8f6fd71f149193221fc9192d879096ea3939`。本包供 Linux x86_64、glibc 2.27 或更高、CPython 3.12 使用。服务器需已安装 Python 的 venv 和 pip。产品及全部声明的运行依赖均在 wheelhouse 中，可离线安装。

## 先跑随包样本

从解压目录执行。最后一个参数是一个尚未创建的目录，报告和版图会写到那里。

```sh
sha256sum -c SHA256SUMS
python3.12 -m venv .venv
.venv/bin/python -m pip install --no-index --find-links=wheelhouse 'layauto==0.2.0'
.venv/bin/python -m pip check
.venv/bin/python run_sample.py ../m1-run-01
```

`../m1-run-01/terminal.json` 应显示 `terminal`、`no_change`、`requires_review`、快照版本 0 及 ECO 数 0。6 项本地检查通过，5 项外部检查延期。用结果中的 `files` 找到 GDS、CDL、版图 JSON 和两份报告，路径相对于本次运行目录。完整示例使用合成的单层级 INV cell、独立的外部 body 上下文、已准备好的 query 捕获以及供末端验证读取的四个独立对照文件。

## 用现场输入做初测

`site` 读取完整运行所需的输入并输出诊断。`cell` 只读分析底层 cell，可省略 target 和外部 tapcell。先运行下面两条样例。再复制 `sample/` 作为工作目录，把参数换成自己准备好的清单路径。

```sh
.venv/bin/python m1_server_input.py site sample/site_config.yaml
.venv/bin/python m1_server_input.py cell sample/analysis.json
```

| 文件 | 用途 |
|---|---|
| `site_config.yaml` 或 `analysis.json` | 选择 GDS、源 CDL、query header 和工艺文件。完整运行另选目标 CDL、外部 body 及策略。单 cell 的 `external_body.kind=not_selected` 表示未提供外部 body。 |
| `tech.json` 及 `tech/` | 工艺文件入口、GDS 层号映射、物理定义、规则阈值和各层离散坐标。按现场层号、单位、规则和网格声明核对。 |
| `query/raw/`、`query/requests.json`、`query/dialect.json` | 九份原始响应、请求与受支持方言。包括 iXref/nXref、网络名、器件信息和网络多边形。 |
| `query/header.json`、`query/local-header.json` | 分别绑定完整运行、单 cell 输入的身份、文件路径、字节摘要和来源。更换 GDS、CDL 或工艺文件后，须使用与实际原件对应的捕获。 |
| `expected/`、`oracle.json` | 随包正常样本第 6 阶段读取的四个独立对照文件。这些值只适用于该合成样本。 |

产品可解析随包声明的 synthetic 方言。现场 Calibre query 由现场工具和 runset 运行，原始输出、单位和来源应按实保留；真实生产方言需要适配。Layauto 的十条内部检查和六项本地回读已可运行，真实 Calibre DRC/LVS、生产工具打开、Virtuoso dry-run/readback 仍延期。请保留错误码和首次出错的文件、行或字段。

## 已知限制和反馈

W032 已在固定产品基线上复现两类 Stage 2 错误，其中包括外部 body 接错电源轨。此时能保留输入审计，但可能查不到按运行编号定位的失败终态。正常路径能导出和回读。此版供初测，完整 M1 验收待上述问题处理。

反馈可附 VERSION 中的提交、操作系统/CPU、glibc、Python 版本、所用命令、预期行为、首条错误及文件位置。现场版图、网表及工艺原件可留在内网。

[W032 核验报告](https://github.com/LucianoHoult/Layauto/blob/00c6ff7f79ae5ef19cbdd036c4437c0b8212b0df/docs/tasks/W032/report.md)
