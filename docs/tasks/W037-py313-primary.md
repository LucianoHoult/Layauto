# W037 — Python 3.13 全量兼容性回归与主版本切换（选项 A）

> 遵循 [协作规则](../collaboration/rules.md)；验证分工与证据复用按 [默认验证分工与证据复用](../collaboration/rules.md#verification-reuse) 执行。

## 任务要求（PM）

| 字段 | 内容 |
| --- | --- |
| ID / 目标 | W037；以最新 `main@814a1fd` 为基线，在纯净 Python 3.13 环境下完成全量测试、类型检查、构建安装及纯 Python `PyYAML` 隔离运行探针，将项目主解释器切换为 Python 3.13（选项 A：保留 `requires-python >= 3.10` 向下兼容） |
| 里程碑 / 依赖 | M1 服务器初测及后续阶段工程基础（关联 [路线图 R28 / U05](../roadmap.md#4-首版要求到验收的覆盖)）；无前置阻塞，与并行分支 `codex/w035-body-rejection-phase`（W035/W036）互不依赖。为 [W039](W039-m1-trial-release.md) 的发版前置门 |
| 授权依据与范围 | 用户 2026-12-17 / 2026-12-21 确认：采用方案 2A（服务器已有 Python 3.13 + 明文纯 Python `PyYAML`），并将项目转换为以 Python 3.13 为主、保留 `>=3.10` 兼容底线（选项 A）。仅允许修改 3.13 兼容性必要修复、版本/环境文档与打包声明，不改业务物理语义 |
| 本次范围 / 非目标 | 范围：3.13 全量回归、方案 2A 纯 Python `yaml/` 运行期探针、必要 3.13 兼容性小修、`pyproject.toml` 元数据与环境/验证文档更新（`docs/environment/local-setup.md`、`docs/environment/m1-server-trial.md`、`docs/collaboration/rules.md` 若涉及双版本说明仅同步主/底线解释器清单）。非目标：不做去硬编码改造（归 [W038](W038-profile-dehardcoding.md)）、不改 W035/W036 任务或 `docs/current-work.md`（留给 PM 合并集成时统一更新）、不打最终服务器 Release 包（归 [W039](W039-m1-trial-release.md)） |
| 架构依据 | [架构 §11.1](../architecture.md#111-建议-package-layout)、[§11.15](../architecture.md#1115-模块依赖方向与边界测试)、[路线图 R28 / U05](../roadmap.md#4-首版要求到验收的覆盖)（基于 `main@814a1fd`） |
| 当前阶段 / 阻塞 | 已验收；执行分支 `codex/w037-py313-primary`，经 PR 合入 `main`；阻塞：无 |
| 负责人 | PM 规划；执行与独立 review 由独立会话承接 |

### 验收项

| 验收项 | 输入/条件 → 预期结果 | 正确性依据与限制 | 验证方式 |
| --- | --- | --- | --- |
| A1　Python 3.13 全量测试与工程检查 | 在纯净 Python 3.13 虚拟环境中安装 `.[gds,drc,test,dev]`，对 `814a1fd`（含 W034）执行完整 `pytest tests`、`mypy`、`python -m build` 与干净 wheel 安装后导入检查 → 全部用例通过，退出码 0，记录完整收集清单 SHA-256、解释器/依赖版本与测试日志 | 对比 W031 阶段基线（2,263 项）+ W034 新增测试数，核对零静默跳过或收集缺漏；`mypy` 保持 `strict = true` 与 `python_version = "3.10"` 兼容底线 | 实跑命令、保存 `collection.tsv` / `checks.log` / `environment.txt` 与源码树哈希 |
| A2　方案 2A 极简运行期探针（纯 Python 3.13 + 明文 `yaml/`） | 在 `env -i` 隔离环境下，仅使用 Python 3.13 标准库 + 纯 Python 版 `PyYAML` 源码目录（不含 `_yaml` C 扩展，不安装 `numpy`、`matplotlib`、`gdstk`、`klayout`），执行：① 全量导入 `layauto_v2/` 全部活跃模块；② `read_inputs`、`analyze_cell`（含与不含外部 body）及 W031 正常 `no_change` Stage 1→6 闭环 → 全部成功、stderr 为空、终态为 `terminal / requires_review` | 验证方案 2A 运行期零 C 扩展、零隐式三方库依赖；不代表真实生产 PDK 或服务器 OS/glibc 已实测 | 独立隔离脚本复跑并保存输出摘要与 `PyYAML` 源码包 SHA-256 |
| A3　兼容修复与选项 A 合同落点 | 若 A1/A2 暴露 Python 3.13 行为或 typing 差异，做最小可逆修复并在 **Python 3.13（主）+ Python 3.10（底线）** 双版本上复核受影响范围（若改动共享基础则双版本全量）。更新 [pyproject.toml](../../pyproject.toml)（保留 `requires-python = ">=3.10"`，补充 3.13 声明如需要）、[local-setup.md](../environment/local-setup.md) 与 [m1-server-trial.md](../environment/m1-server-trial.md)，明确主解释器切至 **Python 3.13**，阶段双解释器回归矩阵更新为 **Python 3.13（主）+ Python 3.10（兼容底线）** | 保持选项 A 向下兼容，不破坏并发推进的 W035/W036 与既有 3.10+ 声明；不越权修改 `docs/current-work.md` | 核对 diff、链接、两版本环境声明一致性及双版本验证记录 |
| A4　独立复核与交接 | 独立 reviewer 核对受测提交身份、A1 收集清单与日志、A2 隔离探针及 A3 文档/修复 diff；产出复核结论与验证复用说明（实跑 / 采信 / 未覆盖 / 补跑触发条件），推回分支交 PM 验收集成 | 遵循 [verification-reuse](../collaboration/rules.md#verification-reuse)；不以空 CI 或转述摘要替代核验 | 独立 review 记录写入本任务文件或 `docs/tasks/W037/` 证据目录 |

新输入格式、报告/图或 fixture 涉及的未决使用预期：无（仅涉及 Python 主版本支持策略，用户已确认选项 A）。

## 执行指令

> 在 `codex/w037-py313-primary`（基于 `origin/main@814a1fd`）按项目规范执行 W037（A1–A4）。先在纯净 Python 3.13 环境运行全量 `pytest tests`、`mypy`、`python -m build` 及干净安装检查；再在 `env -i` 下仅用 Python 3.13 + 纯 Python `PyYAML` 源码目录（无 `_yaml` 扩展、无 numpy/matplotlib/gdstk/klayout）验证活跃模块全量导入、`read_inputs`、`analyze_cell` 与 W031 正常 `no_change` 闭环。若发现 3.13 兼容问题，做最小修复并确保 Python 3.10 兼容底线不退化。按选项 A 更新相关环境文档与说明（不修改 `docs/current-work.md`、不触碰 W035/W036 范围），完成独立 review 后保存可复核证据并交 PM。

## 方案与决定（执行准备，PM 接收）

- **基线核对**：按用户指令基于 `main@9532cb0e6fe6ab7be1eafe8335d3cceecbc38537` 建立分支 `codex/w037-py313-primary`。经 `git diff 814a1fd..9532cb0 --stat` 核实，两者 `layauto_v2/`、`tests/` 与 `pyproject.toml` 源码树完全一致（`9532cb0` 仅比 `814a1fd` 多合入 PR #111 的 W037–W039 规划与采样文档）。
- **发现的三处兼容性差异与最小可逆修复方案**：
  1. **`mypy==2.5.0` 严格检查 `[no-any-return]`（Python 3.13.18 与 3.10.22 均复现）**：`layauto_v2/importers/reader.py:451`（原 `:402`，`read_inputs`）与 `layauto_v2/pipeline.py:48`（`_drive`）在第二个 `except StopIteration` 分支中复用未重新标注的 `result = done.value`。改为局部显式标注 `completed: ParseResult = done.value; return completed`（纯静态类型标注，零运行期语义变化）。
  2. **Python 3.13 `Path.resolve(strict=False)` 符号链接循环行为变更（含二轮 R1 修复）**：Python 3.13 重写了 `posixpath.realpath(..., strict=False)`，遇循环符号链接时不再抛出 `RuntimeError('Symlink loop from ...')` 也不中止解析，而是跳过当前循环并继续展开后续分量——不仅导致 `test_w005_inputs.py::test_symlink_loop_is_a_typed_input_error[site|tech]` 报错类型退化，还会令首轮 `resolved.resolve(strict=True)` 漏判形如 `a -> a`、`b -> a/..`、输入 `a/../b/site_config.yaml` 等由后续 `..` 词法抹除循环的路径（R1：3.10 拒绝而 3.13 误接受 `read_inputs`/`prepare_inputs`/`analyze_cell`）。二轮在 `layauto_v2/importers/reader.py`（`_resolve_posix`）实现确定性、与 CPython 版本无关的 POSIX 逐段解析（基于 `os.lstat`/`os.readlink` 与活跃解析表 `seen`），在任何后续 `..` 折叠前即于循环重入点直接抛出 `OSError(errno.ELOOP, ...)`，非循环缺失路径继续走原 acquisition/probe 语义，非 POSIX 保留原兜底。扩展 [tests/unit/test_w037_py313_compat.py](../../tests/unit/test_w037_py313_compat.py) 至 **19 项**，覆盖 9 类循环变体、4 类循环逃逸路径在三入口（`read_inputs`/`prepare_inputs`/`analyze_cell`）的一致拒绝、`analyze_cell` 内部 `tech_ref` 循环逃逸、合法链式链接与 `..`、非循环缺失路径及无关 `RuntimeError` 透传；并通过 4,410 种符号链接拓扑差分模糊核验确认 Python 3.13.18 与 Python 3.10.22 零差异（`Diffs=0`，`ELOOP_rejects=2787`）。
  3. **Python 3.13 `dataclasses.replace()` 异常类型变更（`ValueError` → `TypeError`）**：CPython 3.13 对 `init=False` 字段与缺失 `InitVar` 的 `replace()` 改为抛出 `TypeError`（产品代码本身仍严格拒绝非法 `replace()`）。在受影响的 4 处合同测试断言（`tests/contracts/test_w022_layer_checks.py:108`、`test_w023_publication.py:79`、`test_w024_context.py:171`、`test_w027_boundaries.py:75`）按解释器版本精确断言 `TypeError if sys.version_info >= (3, 13) else ValueError` 并附 `match='init=False'` / `match='_issuer'` 约束，防止误捕无关异常。
- **选项 A 元数据与文档落点**：`pyproject.toml` 保留 `requires-python = ">=3.10"` 与 `mypy` `strict = true` / `python_version = "3.10"`，补充 `Programming Language :: Python :: 3` / `3.10` / `3.13` classifiers；同步更新 `docs/environment/local-setup.md`、`docs/environment/m1-server-trial.md` 与 `docs/collaboration/rules.md` 的主/底线解释器清单及方案 2A 边界说明。不修改 `docs/current-work.md`、W035/W036、W038、W039 或任何业务物理语义。

## 执行结果（执行）

- **当前状态**：二轮执行完成（R1 符号链接循环误接受缺陷与 R2 双版本全量验证缺口均已在同一修复提交 `1c48610` 上完全闭合；A1–A3 全部通过），交独立 reviewer 重新复核（A4）。
- **受测版本与源码身份**：
  - 分支：`codex/w037-py313-primary`（基线 `main@9532cb0e6fe6ab7be1eafe8335d3cceecbc38537`）。
  - 统一受测修复提交：`1c48610ed9123228459134a2cea59b28819e9d7c`（`layauto_v2/` tree `f5d887885ceaa89f74ecf1e3ff24bfddb3e6cc46`，`tests/` tree `73d719de87a04d93b1d0ded5b3ff5d63e6955689`，`pyproject.toml` blob `096197caca723b44e2adb2b46348685af968d3af`）。
  - 源码与修改校验清单：[source.sha256](W037/source.sha256)（392 个文件，覆盖全部 `layauto_v2/`、`tests/`、`pyproject.toml`、更新文档与 `probe_plan2a.py`）。
  - 变更范围：产品源码 2 文件（`layauto_v2/importers/reader.py`、`layauto_v2/pipeline.py`）、测试 5 文件（4 处合同断言适配 + 新增 `tests/unit/test_w037_py313_compat.py` 19 项）、元数据与环境/协作文档 4 文件（`pyproject.toml`、`docs/environment/local-setup.md`、`docs/environment/m1-server-trial.md`、`docs/collaboration/rules.md`）及 `docs/tasks/W037/` 证据目录。
- **A1　Python 3.13.18 全量回归与工程检查（提交 `1c48610`）**（详见 [checks.log](W037/checks.log)、[environment.txt](W037/environment.txt)、[collection.tsv](W037/collection.tsv) 与双版本完整日志归档 [dual-full-evidence.tar.gz](W037/dual-full-evidence.tar.gz)）：
  - 纯净 Python 3.13.18 venv 安装 `.[gds,drc,test,dev]`，`pip check` 通过（零额外 runner 包）。
  - 全量收集：Python 3.13.18 与 Python 3.10.22 收集结果逐字节一致，共 **2,307 项**（SHA-256 `efd8ed8206d2d64b6ce42d6f82930a268d30a41b02e43d148f81411ec7785904`）= W031 阶段基线 2,263 项 + W034 净增 25 项（新增 27 项，原 `test_w023_publication.py` 2 项参数化用例重命名）+ W037 新增 19 项回归测试；零跳过、零缺失。
  - 全量执行（受单条命令 600s 超时约束，按互斥节点分片在纯 `.[gds,drc,test,dev]` 环境中完整执行并核验每片源码树哈希绑定至 `1c48610`、节点并集与 `collection.tsv` 严格相等）：**2,307 passed, 8 subtests passed, 0 failed, 0 skipped**，退出码 0（139 份原始通过分片日志与元数据均归档至 `dual-full-evidence.tar.gz`，归档 SHA-256 `a50b8cca67db034c9541f72e6feaf29c7a7f57c103a30ff38ce34e5fe12eada5`）。
  - `mypy`（`strict = true`, `python_version = "3.10"`）：`Success: no issues found in 142 source files`（退出码 0）。
  - `python -m build` 与干净安装：产出 `layauto-0.2.0.tar.gz`（SHA-256 `395ac982...`）与 `layauto-0.2.0-py3-none-any.whl`（SHA-256 `2dfd3643...`），wheel `METADATA` 确认含 `Requires-Python: >=3.10` 及 `3`/`3.10`/`3.13` classifiers；在全新 Python 3.13.18 venv 安装 wheel 后 `pip check`、隔离 `-IB` 导入及 `W034/installed_smoke.py`（输出 `precontext_failure stage2 UnsupportedGeometryComparator reject`）全部通过。
- **A2　方案 2A 纯 Python 3.13 + 明文 `yaml/` 隔离探针（提交 `1c48610`）**（可复跑脚本 [probe_plan2a.py](W037/probe_plan2a.py)、摘要 [plan2a-summary.json](W037/plan2a-summary.json)、上游与明文清单 [pyyaml-6.0.5.sha256](W037/pyyaml-6.0.5.sha256)）：
  - 在 `env -i <raw-python3.13.18> -IB` 下仅挂载官方 `pyyaml-6.0.5.tar.gz`（SHA-256 `0a4ff1cc504d5eb9d6b29df2b701379809d9a98a6d30c09a0ae135feb9b3b5f4`）中提取的 17 个纯 Python `yaml/*.py` + `LICENSE`。
  - 确认 `_yaml`、`numpy`、`matplotlib`、`gdstk`、`klayout`、`plotly`、`pytest` 全程缺失且未加载，`yaml.__with_libyaml__ == False`。
  - `layauto_v2/` 下全部 **162 个模块**（141 个活跃模块 + 21 个纯 docstring 占位模块）全部导入成功；`read_inputs`（`success`，31 源文件 / 9 记录）、`analyze_cell` 无外部 body（`completed` / `not_selected`）、`analyze_cell` 含外部 body（`completed` / `evaluated` / 2 条 body paths）、W031 正常 `no_change` Stage 1→6 闭环（`terminal` / `requires_review` / v0 / 空 ECO / 6 pass + 5 deferred / 两份报告均 `written`）全部通过，退出码 0，**`stderr` 为 0 字节**。
- **A3　Python 3.10.22 兼容底线全量复核（同一提交 `1c48610`，闭合 R2）**：
  - 纯净 Python 3.10.22 venv 安装 `.[gds,drc,test,dev]`，全量收集与 Python 3.13.18 逐字节一致（2,307 项，SHA-256 `efd8ed82...`）。
  - **全量执行**：**2,307 passed, 8 subtests passed, 0 failed, 0 skipped**，退出码 0（272 份互斥通过分片日志与元数据均绑定至同一提交 `1c48610` 的 `layauto_v2`/`tests`/`pyproject.toml` 哈希并归档至 `dual-full-evidence.tar.gz`；其中含单测超 600s 的 `test_w026_package.py::test_normal_and_four_contrasts` 926.11s 与模块级夹具 `test_w031_terminal.py` 10 项 989.48s）。
  - `mypy`（`strict = true`, `python_version = "3.10"`）：142 个源文件 0 问题。
  - `python -m build`（`layauto-0.2.0-py3-none-any.whl` SHA-256 `3f12ec94...`、`layauto-0.2.0.tar.gz` SHA-256 `4ecc639b...`）+ 全新 Python 3.10.22 venv 安装 wheel + `pip check` + 隔离 `-IB` 导入 + `W034/installed_smoke.py` 全部通过。
- **验证分工与证据复用说明（按 [verification-reuse](../collaboration/rules.md#verification-reuse)）**：
  - **本次实跑（全部绑定至 `1c48610`）**：Python 3.13.18 全量 **2,307 项 + 8 subtests**、`mypy`、`build`、干净 wheel 冒烟与 A2 方案 2A 隔离探针；Python 3.10.22 全量 **2,307 项 + 8 subtests**、全量收集逐字节比对、`mypy`、`build`、干净 wheel 冒烟；R1 三入口 19 项回归测试（双版本）及 4,410 种符号链接拓扑双版本差分模糊核验；修复前基线失败日志均已随归档保留。
  - **按身份采信**：无产品/测试运行时跳过项；`PyYAML 6.0.5` 官方源码包与提取的 17 个纯 Python `yaml/*.py` + `LICENSE` 校验清单沿用 [pyyaml-6.0.5.sha256](W037/pyyaml-6.0.5.sha256) 身份。
  - **未覆盖与限制**：本轮运行于 Ubuntu 24.04 x86_64 glibc 2.39，不替代隔离生产服务器真实 OS/glibc/PDK/Calibre 实测。
  - **补跑触发条件**：若后续改动 `layauto_v2/`、`tests/`、`pyproject.toml`、任一依赖版本或合并产生冲突，需补跑受影响范围及双版本 `mypy`/构建/隔离探针；若修改共享基础路径解析或进入 `main` 合并签收时，在合并提交上复核双解释器全量矩阵。

## Review 结论（reviewer）

- **复核结论（Round 2 A4 — 取代已退回的 Round 1 `c156260`）**：**通过（Approved）** — 零阻塞缺陷（0 Critical / 0 High / 0 Medium / 0 Low），Round 1 合并前退回项 **R1**（Python 3.13 符号链接循环逃逸路径误接受）与 **R2**（同提交双解释器全量验证缺口）均已验证完全闭合；另记录 3 条非阻塞说明性观察（O1–O3）。完整复核报告见 [W037/code-review.md](W037/code-review.md)。
- **被审提交与身份**：分支 `codex/w037-py313-primary`，基线 `9532cb0e6fe6ab7be1eafe8335d3cceecbc38537`（与 `main@814a1fd` 产品/测试/配置树一致），当前 `HEAD` 为 `947be56fc0387954cbd674bf190784b7d8fb6257`（根 tree `98fabee46409e3e374f5e35968551132d62fa817`），统一受测修复提交 `1c48610ed9123228459134a2cea59b28819e9d7c`（与 `HEAD` 共享同一 `layauto_v2/` tree `f5d887885ceaa89f74ecf1e3ff24bfddb3e6cc46`、`tests/` tree `73d719de87a04d93b1d0ded5b3ff5d63e6955689`、`pyproject.toml` blob `096197caca723b44e2adb2b46348685af968d3af`）。非目标（`docs/current-work.md`、W035/W036、W038、W039、`legacy_mvp/`）均零改动；`requires-python = ">=3.10"` 与 `mypy` `strict = true` / `python_version = "3.10"` 完整保留。
- **R1 / R2 闭合与 Findings 摘要**：
  - **R1 闭合**：`_resolve_posix()`（`layauto_v2/importers/reader.py:27-77`）基于 `os.lstat`/`os.readlink` 与活跃循环表 `seen` 在任何 `..` 折叠前即抛 `OSError(errno.ELOOP)`，且通过缓存已解析链接保证线性终止。独立 48 项对抗差分探针（41 `_resolve` 边界含 18 类循环逃逸、30 层 DAG、45 跳链、嵌套目录链接 + `..`、`/..`、`//`、`ENOTDIR`、`0o000` 权限、Unicode 等 + 7 项三入口及 `external_body` 循环逃逸）实测 Python 3.13.18 与 Python 3.10.22 **0 差异**，三公开入口（`read_inputs`/`prepare_inputs`/`analyze_cell`）一致以 `InvalidInputPath` 拒绝循环逃逸。
  - **R2 闭合**：独立校验 `dual-full-evidence.tar.gz`（SHA-256 `a50b8cca67db034c9541f72e6feaf29c7a7f57c103a30ff38ce34e5fe12eada5`）并逐份解析全部 **411 份**分片原始 `.log` + `.json`（`py313/` 139 片 + `py310/` 272 片），全部绑定 `1c48610` 源码树、`dirty=""`、`rc=0`，两解释器均独立闭合 **2,307 唯一 PASSED + 8 subtests passed、0 failed/error/skipped**，与 `collection.tsv`（`efd8ed82...`）及 W031→W034→W037 增量（`2263 - 2 + 27 + 19 = 2307`）完全闭合。
  - **阻塞项**：无。**非阻塞观察**：O1（[W037-py313-primary.md](W037-py313-primary.md) 方案段引用 `reader.py:451` 现位于 `:470-471`）、O2（非 POSIX 兜底保留 `Path.resolve`）、O3（`_resolve_posix` 延续历史 3.10 语义，不对无环长链设 40 跳上限、将 `0o000` 目录 `EACCES` 交由读取阶段报错）。
- **验证分工与证据复用（按 [verification-reuse](../collaboration/rules.md#verification-reuse)）**：
  - **本次独立实跑**：全量 diff（`9532cb0..947be56`）、AST 162 文件三方依赖扫描（确认仅 `layauto_v2/importers/config.py:7-11` 导入 `yaml`）、42 条文档相对链接与锚点检查、`source.sha256`（392/392 OK）与 `pyyaml-6.0.5.sha256`（sdist + 18 文件 OK）；`dual-full-evidence.tar.gz` 全部 411 份分片原始日志与元数据独立解析及 W031 基线比对；Python 3.13.18 & 3.10.22 双版本实时 `pytest --collect-only` 逐字节比对（2,307 项）、`mypy`（142 文件 0 错误）、定向 `pytest`（`test_w037_py313_compat` 19 + `test_w005_inputs` 71 + `test_w006_boundaries` 2 = 92 passed/版本）、48 项独立对抗差分探针（`0` 差异）；`env -i` 裸 Python 3.13.18 A2 方案 2A 实时隔离复跑（`rc=0`、`stderr=0` 字节，stdout 与 `plan2a-summary.json` 逐字节一致）；Python 3.13.18 新鲜 `python -m build` 与 wheel `METADATA`/内容核验。
  - **按身份采信**：基于 `1c48610` 与 `HEAD@947be56` 共享同一源码/测试/配置树哈希（`source.sha256` 392/392 闭合）及独立解析通过的 411 份原始日志，按身份采信 Python 3.13.18 与 Python 3.10.22 双全量 2,307 项（+ 8 subtests）其余未重跑分片，以及归档内双版本干净 wheel 安装后 `W034/installed_smoke.py` 冒烟结果。
  - **未覆盖与限制**：运行于 Ubuntu 24.04 x86_64 glibc 2.39，不替代真实隔离服务器 OS/glibc/PDK/Calibre/Virtuoso 实测；非 POSIX 兜底路径未在非 POSIX 操作系统上实测。
  - **补跑触发条件**：合入前改动 `layauto_v2/`、`tests/`、`pyproject.toml` 或依赖版本时补跑受影响测试、双版本 `mypy`/构建与 A2 探针（改动共享路径解析基础时须同提交补跑双全量）；合入 `main` 若产生非快进合并或与并行分支组合变化，在最终合并提交上按规则执行双解释器集成验证。
- **下一步**：交 PM 验收并推进合入 `main`。

## PM 验收与交接（PM）

- **验收状态**：**已验收（2026-12-30）**。受审与交付分支 `codex/w037-py313-primary`（Review 定稿提交 `7f943cf2dc1964c7800f7e74d26256de37501483`，统一受测修复提交 `1c48610ed9123228459134a2cea59b28819e9d7c`）直接基于 `main@9532cb0`，合入前产品/测试/配置树哈希逐字节不变（`layauto_v2/` tree `f5d887885ceaa89f74ecf1e3ff24bfddb3e6cc46`、`tests/` tree `73d719de87a04d93b1d0ded5b3ff5d63e6955689`、`pyproject.toml` blob `096197caca723b44e2adb2b46348685af968d3af`），无合并冲突。
- **要求覆盖与 Findings 处置核对**：
  - **A1–A4 全部满足**：Python 3.13.18 主版本与 Python 3.10.22 兼容底线全量 2,307 项（+ 8 subtests）通过；方案 2A 纯 Python `PyYAML 6.0.5` 隔离探针通过（`rc=0`、`stderr=0` 字节）；选项 A 声明（`requires-python >= 3.10`、主版本 Python 3.13、双解释器阶段矩阵 `Python 3.13（主）+ Python 3.10（兼容底线）`）已同步至 `pyproject.toml`、`docs/environment/local-setup.md`、`docs/environment/m1-server-trial.md` 与 `docs/collaboration/rules.md`。
  - **Findings 处置**：Round 1 阻塞项 **R1**（POSIX 符号链接循环逃逸路径）与 **R2**（同提交双解释器全量矩阵）均经 Round 2 独立 review（[W037/code-review.md](W037/code-review.md)）确认闭合，剩余阻塞项为 **0**；非阻塞观察 O1–O3 接受保留。
  - **非目标保护**：`docs/current-work.md`、W035/W036、W038、W039、`legacy_mvp/` 均未改动，避免与并行分支 `codex/w035-body-rejection-phase` 产生合并冲突。
- **PM 验证分工与证据复用（按 [verification-reuse](../collaboration/rules.md#verification-reuse)）**：
  - **PM 本次实跑**：核对全量 diff 与 `git merge-base main`（`9532cb0`，零分叉）；独立校验 `docs/tasks/W037/source.sha256`（392/392 OK）及 `dual-full-evidence.tar.gz` / `collection.tsv` / `plan2a-summary.json` 摘要；独立脚本解析 `dual-full-evidence.tar.gz` 中全部 411 份分片 `.json` 与原始 `.log`（确认 Python 3.13.18 139 片与 Python 3.10.22 272 片均绑定 `1c48610` 源码树、`dirty=""`、`rc=0`，各闭合 2,307 唯一 PASSED + 8 subtests、0 failed/skipped，且与 `collection.tsv` 严格相等）；校验 5 份相关文档 51 处链接与锚点（0 错误）；在本地环境（Python 3.12.3 + pytest 9.2.0）实跑 `tests/unit/test_w037_py313_compat.py` **19/19 passed**（2.87s），并运行 `mypy` 核验改动模块（`layauto_v2/importers/reader.py`、`layauto_v2/pipeline.py`）0 错误（本地 pipx mypy 环境仅缺未改动文件 `config.py` 的 `types-PyYAML` stub）。
  - **按身份采信**：因合并树与 `1c48610` / `7f943cf` 的 `layauto_v2/`、`tests/`、`pyproject.toml` 逐字节一致，按身份采信受测提交 `1c48610` 上已由执行与 Round 2 独立 reviewer 双向核验的 Python 3.13.18 与 Python 3.10.22 双版本全量 2,307 项测试、`mypy` 142 文件 0 错误、构建/干净 wheel 安装冒烟及 A2 方案 2A 隔离探针结果，不重复机械全量回归。
  - **未覆盖与限制**：隔离生产服务器真实 OS/glibc/PDK/Calibre 实测留待 [W038](W038-profile-dehardcoding.md) 完成后经 [W039](W039-m1-trial-release.md) 上机验证；非 POSIX 路径兜底未在 Windows 实测。
  - **补跑触发条件**：合入 `main` 后若后续再改动 `layauto_v2/`、`tests/`、`pyproject.toml` 或与 W035/W036/W038 合流，按规则在对应合并版本补跑受影响范围或双解释器集成验证。
- **集成安排**：按用户 2026-12-30 明确授权，在 `codex/w037-py313-primary` 提交本 PM 验收记录后创建 PR 并以普通 merge 合入 `main`（保留原分支）；`docs/current-work.md` 留待并行 W035 合并或统一同步时更新以保持零冲突。
- **下一步**：继续推进 [W038](W038-profile-dehardcoding.md)（去硬编码配置化 + ASAP7 风格第二套合成样本），并在其合入 `main` 后以 Python 3.13 主版本推进 [W039](W039-m1-trial-release.md) 服务器初测 Release。
