# W037 独立代码与证据复核报告（Round 2 A4 — 取代已退回的 Round 1）

> 依据 [协作规则](../../collaboration/rules.md)（§3 Review 角色与 [默认验证分工与证据复用](../../collaboration/rules.md#verification-reuse)）及 [W037 任务要求](../W037-py313-primary.md) 独立完成。本 reviewer 未参与 W037 实现，亦未参与首轮复核（`c156260`）；本报告显式取代合并前被退回的 Round 1 复核结论，针对二轮修复与双版本全量证据进行完全独立的对抗性审计。

## 1. 复核结论与 Round 1 退回项闭合状态

- **结论**：**通过（Approved）** — **零阻塞缺陷**（0 Critical / 0 High / 0 Medium / 0 Low），Round 1 合并前退回的两项阻塞问题 **R1** 与 **R2** 均已在统一受测修复提交 `1c48610ed9123228459134a2cea59b28819e9d7c` 上完全闭合；另记录 3 条非阻塞说明性观察（O1–O3）。可交 PM 验收与后续合入 `main`。
- **Round 1 退回项闭合核验**：
  - **R1（High — Python 3.13 符号链接循环逃逸路径误接受）**：**已闭合（Verified Closed）**。`layauto_v2/importers/reader.py` 引入版本无关的确定性 POSIX 逐段解析 `_resolve_posix()`（基于 `os.lstat`/`os.readlink` 与活跃循环表 `seen`），在任何后续 `..` 词法折叠发生前即于活跃循环重入点直接抛出 `OSError(errno.ELOOP, ...)`。经独立 41 项 `_resolve` 边界 + 7 项三入口（`read_inputs`/`prepare_inputs`/`analyze_cell`）对抗差分探针实测，Python 3.13.18 与 Python 3.10.22 行为 **0 差异**，18 类符号链接循环/循环逃逸全部以 `ELOOP` / `InvalidInputPath` 拒绝，既有合法路径与非循环缺失路径语义完整保留。
  - **R2（Acceptance Gap — 共享基础路径解析变动需在同提交双解释器全量验证）**：**已闭合（Verified Closed）**。独立校验并逐份解析 [dual-full-evidence.tar.gz](dual-full-evidence.tar.gz) 中全部 **411 份**分片原始 `.log` 与 `.json`（`py313/` 139 片 + `py310/` 272 片），全部严格绑定同一修复提交 `1c48610`（`layauto_v2/`、`tests/`、`pyproject.toml` 哈希与 `HEAD` 一致、`dirty=""`、`rc=0`），双解释器均独立闭合 **2,307 唯一 PASSED + 8 subtests passed、0 failed/error/skipped**，与实时收集清单逐字节一致。
- **被审对象身份**：
  - 仓库与分支：`/home/antigravity/LucianoHoult/Layauto`，分支 `codex/w037-py313-primary`
  - 基线提交：`9532cb0e6fe6ab7be1eafe8335d3cceecbc38537`（经 `git diff --stat 814a1fd..9532cb0` 核实，相对 `main@814a1fd` 仅增加 PR #111 的 4 个规划/采样文档，`layauto_v2/`、`tests/`、`pyproject.toml` 树完全一致）
  - 被审当前 HEAD：`947be56fc0387954cbd674bf190784b7d8fb6257`（根 tree `98fabee46409e3e374f5e35968551132d62fa817`）
  - 统一受测修复提交：`1c48610ed9123228459134a2cea59b28819e9d7c`（根 tree `9709dde24886a52ffeb1e918371e8e860c364c19`）
  - 共享源码身份（`1c48610` 与 `HEAD` 逐字节一致）：
    - `layauto_v2/` tree：`f5d887885ceaa89f74ecf1e3ff24bfddb3e6cc46`
    - `tests/` tree：`73d719de87a04d93b1d0ded5b3ff5d63e6955689`
    - `pyproject.toml` blob：`096197caca723b44e2adb2b46348685af968d3af`
  - 复核前工作区状态：干净（无预存 staged/unstaged/untracked 改动）
- **复核环境**：Linux x86_64（Ubuntu 24.04.5 LTS，glibc 2.39），独立使用 `/home/antigravity/.virtualenvs/w037-py313/bin/python`（Python 3.13.18）、`/home/antigravity/.virtualenvs/w037-py310/bin/python`（Python 3.10.22）及裸解释器 `/home/antigravity/.local/share/uv/python/cpython-3.13-linux-x86_64-gnu/bin/python3.13`（Python 3.13.18）。

## 2. 范围、架构边界与文档一致性核验

1. **变更清单与非目标合规（`9532cb0..947be56`）**：
   - `git diff --stat 9532cb0..947be56` 共 21 个文件（+3,536 / -33）：
     - 产品代码（2）：`layauto_v2/importers/reader.py`、`layauto_v2/pipeline.py`
     - 测试（5）：4 处合同断言适配（`tests/contracts/test_w022_layer_checks.py`、`test_w023_publication.py`、`test_w024_context.py`、`test_w027_boundaries.py`）+ 新增回归 `tests/unit/test_w037_py313_compat.py`（19 项）
     - 元数据与文档（4）：`pyproject.toml`、`docs/environment/local-setup.md`、`docs/environment/m1-server-trial.md`、`docs/collaboration/rules.md`
     - 任务记录与证据（10）：`docs/tasks/W037-py313-primary.md` 及 `docs/tasks/W037/` 下 9 个证据文件（含 `dual-full-evidence.tar.gz`，已移除旧 `py313-full-evidence.tar.gz`）
   - 非目标严格保持零改动：`docs/current-work.md`、W035/W036、W038、W039、`legacy_mvp/` 均未触碰；无任何业务或物理语义变更。
2. **选项 A 打包与架构边界（[architecture.md §11.1](../../architecture.md#111-建议-package-layout)、[§11.15](../../architecture.md#1115-模块依赖方向与边界测试)）**：
   - `pyproject.toml` 保留 `requires-python = ">=3.10"`、`[tool.mypy]` `strict = true` 与 `python_version = "3.10"`，补充 `Programming Language :: Python :: 3` / `3.10` / `3.13` classifiers。
   - 独立 AST 扫描 `layauto_v2/` 全部 162 个 `.py` 文件，唯一非标准库三方 import 为 `layauto_v2/importers/config.py:7-11` 中的 `yaml`（仅依赖纯 Python `yaml.SafeLoader`，零 `_yaml`/C 扩展、`legacy_mvp` 或其它三方库依赖）。
3. **跨文档一致性与相对链接检查**：
   - `pyproject.toml`、`docs/environment/local-setup.md`、`docs/environment/m1-server-trial.md`、`docs/collaboration/rules.md` 与 `docs/tasks/W037-py313-primary.md` 均一致声明主解释器 **Python 3.13**、兼容底线 **Python 3.10**、阶段双解释器回归矩阵 **Python 3.13（主）+ Python 3.10（兼容底线）** 及方案 2A 与 W039 边界。
   - 独立校验上述 4 篇修改文档中的全部 **42 条相对 Markdown 链接与锚点**：0 死链、0 缺失锚点。

## 3. 代码正确性与对抗性审计（重点：R1 `_resolve_posix` 与 `_resolve`）

### 3.1 `layauto_v2/importers/reader.py`（`_resolve_posix` / `_resolve` / `read_inputs`）与 `layauto_v2/pipeline.py`（`_drive`）

- **终止性与算法正确性审计（`_resolve_posix`，lines 27–77）**：
  - 全库检索确认 `_resolve()` 是 `layauto_v2/` 中唯一的路径解析入口，`read_inputs`、`prepare_inputs` 与 `analyze_cell`（经 `_Files` / `AnalysisFiles`）统一经由此处解析路径（`analysis_reader.py:207-209,238,255` 亦全部通过 `files.read`/`files.path` 调用 `_resolve`）。
  - **循环检测与不可绕过性**：`seen: dict[str, str | None]` 对正在展开的规范符号链接路径写入活跃哨兵 `None`，直至该链接自身全部目标分量展开完毕并弹出 `None` 标记后才回填解析结果 `seen[marker] = resolved`。因此，只要任意符号链接在展开期间直接或间接重入自身（无论后续是否带有 `..`、多跳相对/绝对目标、`a/../b/...`、`c -> c/..`、增长型 `grow -> grow/x`、借由不存在目录 `ghost/../cycle` 或借由父目录链接 `sub/up -> ..` 绕回），都会在任何后续 `..` 折叠前立即触发 `OSError(errno.ELOOP, ...)`。
  - **线性复杂度与防指数爆炸**：每个已完成展开的规范符号链接结果被缓存在 `seen[newpath]` 中，避免对形如 `dag_i -> dag_{i+1}/../dag_{i+1}` 的 30 层无环 DAG 产生 $2^{30}$ 指数级展开（独立探针验证 30 层 DAG 瞬时完成）。
  - **不变量核验**：`resolved` 始终以 `'/'` 开头，故 `name == '..'` 分支中 `resolved[:resolved.rindex(sep)] or sep` 永不抛 `ValueError` 且正确将 `/..`、`/../../..` 锚定在 `'/'`；嵌套目录符号链接 + `..`（如 `link_sub -> dir_a/sub`，路径 `link_sub/../sibling.txt`）按物理目标先展开再执行 `..`，正确解析至 `dir_a/sibling.txt` 而非词法折叠到根目录；非循环 `OSError`（`ENOENT`/`ENOTDIR`/`EACCES`）按既有合同保留路径交由 acquisition/probe 报 `MissingInput`/`InputReadError`，嵌入式 NUL 字节触发 `ValueError` 转为 `InvalidInputPath`，无关 `RuntimeError` 完整透传。
- **独立对抗差分探针结果（41 项 `_resolve` + 7 项三入口 + 1 项 `external_body` 符号链接逃逸）**：
  - 在 Python 3.13.18 与 Python 3.10.22 上运行同一份独立对抗脚本，全部 **48 项结果 0 差异**：
    - **18 类循环/循环逃逸**（`a/../b/real.txt`、`a/../real.txt`、`c/real.txt`、`m1/../real.txt`、`m1/x/../../real.txt`、绝对路径目标 `abs_self/../real.txt` & `abs_esc/real.txt`、跨目录相对循环 `dir_a/r1/real.txt` & `dir_a/r1/../real.txt`、`grow` & `grow/../real.txt`、`ghost_cycle/../real.txt`、父目录回绕 `dir_a/sub/p_cycle/../real.txt`、尾部斜杠 `slash_loop/../real.txt`、双斜杠与点段 `./dot_loop//../real.txt`、合法链进入内部循环 `v1/inner_loop/../../real.txt`、Unicode 循环 `目录_α/loop_u/../real_u.txt`、相对 cwd 循环）：两版本均 100% 抛出 `OSError(errno=40/ELOOP)`。
    - **23 类非循环边界**（嵌套目录链接 + `..`、`/..`、`/../../..`、`//etc/../etc/hosts`、尾部 `/`、不存在父目录 + `..`、不存在路径、文件当目录 `plain_file/missing.txt` 与 `plain_file/../real.txt`、悬空链接与悬空 + `..`/尾部 `/`、文件链接尾部 `/`、不存在中间段目标链接、45 跳超 `MAXSYMLINKS` 合法链、30 层 DAG、Unicode 合法链接、相对 cwd 合法路径、`0o000` 无权限目录、NUL 字节）：两版本 100% 一致，且与既有 Python 3.10 `Path.resolve(strict=False)` 历史语义完全兼容（同时在 `a/../real.txt` 上比历史 3.10 更严格一致地拒绝循环逃逸）。
    - **三公开入口（`read_inputs`、`prepare_inputs`、`analyze_cell`）**：4 类代表性逃逸前缀（`a/../b`、`abs_esc`、`d1/r1`、`c`）在三入口均以 `InvalidInputPath` 拒绝；合法 `link_sub/..` 在三入口均成功；`analyze_cell` 的 `external_body.uri` 符号链接逃逸与 `body_context.json#/source_gds/uri` 循环逃逸均在保留 `local` 本地认证事实的同时对外部 body 报 `InvalidInputPath`（符合 W016 独立故障隔离合同）。
- **`mypy==2.5.0` `[no-any-return]` 与 `dataclasses.replace()` 合同断言**：
  - `reader.py:470-471`（`read_inputs`）与 `pipeline.py:47-48`（`_drive`）的 `completed: ParseResult = done.value; return completed` 为纯静态标注，零运行期变化；4 处 `dataclasses.replace()` 合同断言（`test_w022_layer_checks.py:108`、`test_w023_publication.py:79`、`test_w024_context.py:171`、`test_w027_boundaries.py:75`）按解释器版本精确断言 `TypeError`/`ValueError` 并附 `match='init=False'`/`match='_issuer'`。

## 4. Findings 与非阻塞观察

| 编号 | 级别 | 位置 | 说明、复现与影响 | 处置建议 |
| --- | --- | --- | --- | --- |
| — | 阻塞/缺陷 | — | **无（0 项）；Round 1 阻塞项 R1、R2 均已验证闭合** | — |
| O1 | 观察（Info / 非阻塞） | `docs/tasks/W037-py313-primary.md:36` | 执行方案记录中引用 `layauto_v2/importers/reader.py:451`（`read_inputs` 第二个 `StopIteration` 分支）；二轮加入 `_resolve_posix()` 后实际位于 `:470-471`。 | 纯文档行号漂移，不影响代码、测试或证据身份，无需返工。 |
| O2 | 观察（Info / 非阻塞） | `layauto_v2/importers/reader.py:80-101` | 非 POSIX 平台（`os.name != 'posix'`）保留 `Path.resolve(strict=True/False)` 兜底而非手动逐段解析；目标开发与服务器环境均为 Linux/macOS POSIX，已在任务方案中明确说明。 | 无需本任务改动；若未来支持 Windows 符号链接安全边界可另立任务。 |
| O3 | 观察（Info / 非阻塞） | `layauto_v2/importers/reader.py:27-77` | `_resolve_posix()` 未对无环合法长链（如 45 跳 > Linux `SYMLOOP_MAX=40`）强加跳数上限，且对 `0o000` 无权限目录的 `EACCES` 延迟至读取阶段报错；经实测与既有 Python 3.10 `Path.resolve(strict=False)` 行为一致且在 3.13/3.10 上完全等价。 | 无需改动，保留为已知边界记录。 |

## 5. A1–A3 证据完整性与独立实跑核验表

| 检查项 | 独立执行方法 | 实测结果 |
| --- | --- | --- |
| 源码与树哈希校验 | `sha256sum -c docs/tasks/W037/source.sha256` + 全目录文件覆盖比对 + `git rev-parse` 核对 `1c48610` 与 `HEAD` | **392/392 OK**；覆盖 163/163 `layauto_v2/` 文件与 224/224 `tests/` 文件（0 遗漏）+ `pyproject.toml` + 3 篇文档 + `probe_plan2a.py`；`1c48610` 与 `HEAD` 共享同一源码/测试/配置树哈希 |
| 实时双版本全量收集 | 在 Python 3.13.18 与 Python 3.10.22 实跑 `pytest --collect-only -q tests` 并 `cmp` 比对 `docs/tasks/W037/collection.tsv` | 两版本均收集 **2,307 项**，与 `collection.tsv` **逐字节一致**（SHA-256 `efd8ed8206d2d64b6ce42d6f82930a268d30a41b02e43d148f81411ec7785904`） |
| R2 双全量归档独立解析 | 核对 `docs/tasks/W037/dual-full-evidence.tar.gz` SHA-256（`a50b8cca...`），逐份解析 `py313/chunks/`（139 份）与 `py310/chunks/`（272 份）原始 `.log` + `.json` 及 `W031/integration/stage-matrix.tar.gz` | 411/411 分片全部绑定 `commit=1c48610...`、`layauto_v2_tree=f5d88788...`、`tests_tree=73d719de...`、`pyproject_blob=096197ca...`、`dirty=""`、`rc=0`，解释器头严格对应 `Python 3.13.18` / `Python 3.10.22`；原始 `.log` PASSED 行、pytest 摘要与 `.json` 三方完全一致：两版本均闭合 **2,307 唯一 PASSED + 8 subtests passed、0 failed/error/skipped**（与 `collection.tsv` 严格相等；W031→W034→W037 增量 `2263 - 2 + 27 + 19 = 2307` 完全闭合）；`eng_checks/` 内 `plan2a-summary.json`、`plan2a.stderr`（0 字节）与双版本干净 wheel 冒烟日志全部核实 |
| 实时双版本 `mypy` | Python 3.13.18 与 3.10.22 分别实跑 `python -m mypy --cache-dir=/tmp/w037-r2-rev-mypy-...` | 两版本均为 `Success: no issues found in 142 source files`（rc=0） |
| 实时双版本定向 `pytest` | Python 3.13.18 与 3.10.22 分别实跑 `tests/unit/test_w037_py313_compat.py`（19）+ `tests/contracts/test_w005_inputs.py`（71）+ `tests/contracts/test_w006_boundaries.py`（2） | Python 3.13.18：**92 passed**（45.45s，rc=0）；Python 3.10.22：**92 passed**（93.94s，rc=0） |
| 独立对抗差分探针（R1） | 自编脚本在 Python 3.13.18 与 3.10.22 实测 41 项 `_resolve` 边界 + 7 项三入口场景 + `external_body` 符号链接逃逸 + 与原始 Python 3.10 `Path.resolve` 行为对照 | 两版本 **0 差异**；18/18 循环与循环逃逸报 `ELOOP`，三入口全拒 `InvalidInputPath`，`external_body` 循环逃逸保留 `local` 事实并报 `InvalidInputPath` |
| PyYAML 明文与 A2 实时复跑 | 校验 `pyyaml-6.0.5.sha256`（sdist + 18 文件）；`env -i <raw-py313> -IB docs/tasks/W037/probe_plan2a.py "$PWD" <vendor>` | sdist + 18 纯 Python 文件（`LICENSE` + 17 个 `yaml/*.py`）全部 **OK**；A2 实时复跑 **rc=0、stderr=0 字节**，stdout（1,609 字节）与 `docs/tasks/W037/plan2a-summary.json` **逐字节一致** |
| AST 依赖、链接与新鲜构建 | AST 扫描 `layauto_v2/` 162 文件；4 篇修改文档链接/锚点检查；`python -m build --outdir /tmp/w037-r2-rev-build` 检查 wheel 内容与 `METADATA` | 仅 `layauto_v2/importers/config.py:7-11` 导入 `yaml`；42/42 相对链接与锚点全部有效；新鲜 wheel 共 167 项（163 个 `layauto_v2/` 文件含 `py.typed`，零 `legacy_mvp/`/`tests/`/`docs/`），`METADATA` 含 `Requires-Python: >=3.10` 及 `3`/`3.10`/`3.13` classifiers |

## 6. 验证分工与证据复用说明（按 [verification-reuse](../../collaboration/rules.md#verification-reuse)）

- **本次独立实跑（Round 2 Reviewer，绑定 `1c48610` / `947be56`）**：
  - 全量 diff（`9532cb0..947be56` 与 `c156260..947be56`）、非目标范围检查、AST 162 文件三方依赖扫描、42 条文档相对链接与锚点核验；
  - `source.sha256`（392/392 OK）与 `pyyaml-6.0.5.sha256`（sdist + 18 文件 OK）校验；
  - `dual-full-evidence.tar.gz`（SHA-256 `a50b8cca...`）中全部 **411 份**分片原始 `.log` + `.json`（`py313` 139 片 + `py310` 272 片）与 `W031/stage-matrix.tar.gz` 基线增量独立解析；
  - Python 3.13.18 与 Python 3.10.22 双版本实时 `pytest --collect-only` 逐字节比对（2,307 项）、`mypy`（142 文件 0 错误）、定向 `pytest`（92 项/版本）、48 项独立对抗差分探针（41 `_resolve` + 7 三入口 + `external_body` 逃逸 + 原始 3.10 对照）；
  - `env -i` 裸 Python 3.13.18 + 纯 Python `PyYAML 6.0.5` 的 A2 方案 2A 隔离探针实时复跑（`rc=0`、`stderr=0`、输出逐字节一致）；
  - Python 3.13.18 新鲜 `python -m build` 至 `/tmp/w037-r2-rev-build` 并核验 `METADATA` 与 wheel 内容（已清理临时构建副产物）。
- **按身份采信**：
  - 基于统一修复提交 `1c48610ed9123228459134a2cea59b28819e9d7c`（与 `HEAD@947be56` 共享完全一致的 `layauto_v2/`、`tests/`、`pyproject.toml` 哈希，`source.sha256` 392/392 闭合）及独立解析通过的 411 份原始分片日志，按身份采信 Python 3.13.18 与 Python 3.10.22 双全量 2,307 项（+ 8 subtests）中除本次实时重跑 92 项外的其余分片结果，以及归档内双版本干净 wheel 安装后 `W034/installed_smoke.py` 冒烟结果。不因切换 reviewer 机械重跑 2 × 2,307 全量矩阵。
- **未覆盖与限制**：
  - 本次验证均在 Ubuntu 24.04 x86_64（glibc 2.39）容器环境下完成，不替代目标隔离生产服务器真实 OS/glibc/PDK/Calibre/Virtuoso 实测；
  - 非 POSIX 平台（如 Windows）分支未在真实非 POSIX OS 上实跑（仅 POSIX 主路径实测）。
- **补跑触发条件**：
  - 若合入前修改 `layauto_v2/`、`tests/`、`pyproject.toml` 或升级任何依赖版本，须按改动范围补跑受影响测试、双版本 `mypy`/构建与 A2 隔离探针；若再次改动共享路径解析基础，须在同提交上补跑双解释器全量矩阵；
  - 若合入 `main` 时发生非快进合并或与并行分支（如 W035/W036）产生组合变化，PM 在最终合并提交上按 [verification-reuse](../../collaboration/rules.md#verification-reuse) 安排双解释器集成验证。
