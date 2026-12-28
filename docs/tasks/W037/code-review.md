# W037 独立代码与证据复核报告（A4）

> 依据 [协作规则](../../collaboration/rules.md)（§3 Review 角色与 [默认验证分工与证据复用](../../collaboration/rules.md#verification-reuse)）及 [W037 任务要求](../W037-py313-primary.md) 独立完成。本 reviewer 未参与 W037 实现，仅审阅实际 diff、原始证据归档并执行独立探针。

## 1. 复核结论

- **结论**：**通过（Approved）** — 无阻塞项（0 Critical / 0 High / 0 Medium / 0 Low 缺陷），记录 3 条非阻塞说明性观察（O1–O3）。可交 PM 验收与后续集成。
- **被审对象身份**：
  - 仓库与分支：`/home/antigravity/LucianoHoult/Layauto`，分支 `codex/w037-py313-primary`
  - 基线提交：`9532cb0e6fe6ab7be1eafe8335d3cceecbc38537`（经 `git diff 814a1fd..9532cb0 --stat` 核实，相对 `main@814a1fd` 仅增加 PR #111 的 4 个规划/采样文档，`layauto_v2/`、`tests/`、`pyproject.toml` 源码树完全一致）
  - 被审执行提交：`bb47d4c985d2ba5a344cebbbdd6cdb5a8c771fa6`
  - 根 Tree：`7dad479df27290b2294e9ebae793e47e2ec582e6`
  - `layauto_v2/` Tree：`ccc0650979cbb74bd06dea1b38627ab6ac31de44`
  - 复核前工作区状态：干净（无预存 staged/unstaged/untracked 改动）
- **复核环境**：Linux x86_64（Ubuntu 24.04.5 LTS，glibc 2.39），独立使用既有 venv `/home/antigravity/.virtualenvs/w037-py313/bin/python`（Python 3.13.18）、`/home/antigravity/.virtualenvs/w037-py310/bin/python`（Python 3.10.22）及裸解释器 `uv python find 3.13`（`/home/antigravity/.local/share/uv/python/cpython-3.13-linux-x86_64-gnu/bin/python3.13`）。

## 2. 范围、架构边界与文档一致性核验

1. **变更清单与非目标合规**：
   - `git diff --stat 9532cb0..bb47d4c` 共 20 个文件（+3,246 / -32）：
     - 产品代码（2）：`layauto_v2/importers/reader.py`、`layauto_v2/pipeline.py`
     - 测试（5）：4 处合同断言适配（`tests/contracts/test_w022_layer_checks.py`、`test_w023_publication.py`、`test_w024_context.py`、`test_w027_boundaries.py`）+ 新增回归 `tests/unit/test_w037_py313_compat.py`
     - 元数据与文档（4）：`pyproject.toml`、`docs/environment/local-setup.md`、`docs/environment/m1-server-trial.md`、`docs/collaboration/rules.md`
     - 任务记录与证据（9）：`docs/tasks/W037-py313-primary.md` 及 `docs/tasks/W037/` 下 8 个证据文件
   - 非目标严格保持未修改：`docs/current-work.md`、W035/W036、W038、W039、`legacy_mvp/` 均零改动；无业务或物理语义修改。
2. **选项 A 打包与架构边界（[architecture.md §11.1](../../architecture.md#111-建议-package-layout)、[§11.15](../../architecture.md#1115-模块依赖方向与边界测试)）**：
   - `pyproject.toml` 保留 `requires-python = ">=3.10"`、`[tool.mypy]` `strict = true` 与 `python_version = "3.10"`，仅新增 `Programming Language :: Python :: 3` / `3.10` / `3.13` classifiers。
   - 独立 AST 扫描 `layauto_v2/` 全部 162 个 `.py` 文件，确认唯一非标准库三方 import 为 `layauto_v2/importers/config.py:7-11` 中的 `yaml`，且其 `_SafeLoader` 显式继承纯 Python `yaml.SafeLoader`（不依赖 `_yaml` C 扩展、不导入 `legacy_mvp` 或任何其它三方库）。
3. **跨文档一致性与相对链接检查**：
   - `pyproject.toml`、`docs/environment/local-setup.md`、`docs/environment/m1-server-trial.md`、`docs/collaboration/rules.md` 与 `docs/tasks/W037-py313-primary.md` 均统一声明：主解释器 **Python 3.13**、兼容底线 **Python 3.10**、阶段/里程碑双解释器回归矩阵 **Python 3.13（主）+ Python 3.10（兼容底线）**，并准确界定方案 2A 边界与 W039 分工。
   - `docs/collaboration/rules.md` 仅在两处既有“双解释器全量回归”处补充括号清单，未越权改写协作流程。
   - 独立解析上述 4 篇修改文档中的全部 **39 条相对 Markdown 链接与锚点**：0 死链、0 缺失锚点。

## 3. 代码正确性与边界审计

### 3.1 `layauto_v2/importers/reader.py`（`_resolve` 与 `read_inputs`）及 `layauto_v2/pipeline.py`（`_drive`）

- **`mypy==2.5.0` `[no-any-return]` 修复**：
  - `reader.py:411-412`（`read_inputs`）与 `pipeline.py:47-48`（`_drive`）改为 `completed: ParseResult = done.value; return completed`，属于纯静态类型标注，零运行期语义变化。
  - 独立全库排查 `layauto_v2/` 全部 `StopIteration` 处理位点（另 3 处：`importers/analysis_reader.py:214,244`、`normalization/analysis_input.py:45`），确认无遗漏。
- **`_resolve()` 符号链接循环修复**：
  - 经对照 CPython 3.10.22 与 3.13.18 标准库源码核实：CPython 3.13 在 `pathlib.Path.resolve(strict=False)` 中移除了原本调用 `p.stat()` 检查 `ELOOP` 并抛 `RuntimeError('Symlink loop from ...')` 的逻辑，改为直接返回 `os.path.realpath(..., strict=False)` 的未展开路径。
  - W037 实现保留 `resolved = path.resolve(strict=False)` 后追加 `resolved.resolve(strict=True)` 并在 `exc.errno == errno.ELOOP` 时重抛；其它非循环 `OSError`（`ENOENT`、`ENOTDIR`、`EACCES` 等）忽略并按既有合同交由 acquisition/probe 报 `MissingInput` / `InputReadError`；同时 Python 3.10–3.12 的 `RuntimeError('Symlink loop from ...')` 统一转为 `OSError(errno.ELOOP, ...)` 且透传无关 `RuntimeError`。
  - 全库检索 `.resolve(` / `realpath` / `abspath` / `readlink`：`_resolve()` 是 `layauto_v2/` 中唯一的路径解析入口（`read_inputs` 与 `analyze_cell` 经 `_Files` / `AnalysisFiles` 共用）。
  - 在 Python 3.13.18 与 3.10.22 上独立对比 24 种符号链接/权限拓扑（自循环、嵌套循环、互相循环、经别名指向循环、`missing/../loop`、增长型循环 `grow -> grow/x`、带缺失尾段循环 `mc -> md/missing`、跨目录相对循环 `dir_b/rel_loop -> ../dir_a/loop`、`loop/a/..`、3 跳及 45 跳合法链接链、悬空链接、非目录父段、无权限目录 `0o000` 及无权限目录内循环），**两解释器 `_resolve()` 行为逐项 100% 一致**。

### 3.2 4 处 `dataclasses.replace()` 合同断言与新增回归测试

- 独立检索全库所有 `InitVar` 与 `init=False` 声明及全部 `dataclasses.replace()` 调用：
  - `layauto_v2/` 中仅 3 个 dataclass 使用 `InitVar`（`PreparedBaseline`、`ConstraintContext`、`PreparedStage5`，均为 `_issuer: InitVar[object]`），分别对应 `test_w023_publication.py:79`、`test_w024_context.py:171`、`test_w027_boundaries.py:75`；`LayerInitializationChecks.layers`（`init=False`）对应 `test_w022_layer_checks.py:108`。
  - 产品代码中的所有 `replace()` 均用于合法 DTO 字段更新，无误捕 `ValueError` 或替换 `init=False`/`InitVar` 的遗漏点。
  - 4 处测试断言按 `TypeError if sys.version_info >= (3, 13) else ValueError` 并附 `match='init=False'` / `match='_issuer'` 约束，比修改前更精确，不会吞掉无关异常。
- 新增 `tests/unit/test_w037_py313_compat.py`（9 项）覆盖 5 类循环路径、3 类非循环缺失路径、`errno.ELOOP` 与无关 `RuntimeError` 透传，结构清晰。

## 4. Findings 与非阻塞观察

| 编号 | 级别 | 位置 | 说明、复现与影响 | 处置建议 |
| --- | --- | --- | --- | --- |
| — | 阻塞/缺陷 | — | **无（0 项）** | — |
| O1 | 观察（Info / 非阻塞） | `layauto_v2/importers/reader.py:25-36` | 当路径中 `..` 在词法上直接抵消循环组件时（如 `loop/../real.txt`、`self_up -> self_up/..`），`path.resolve(strict=False)` 在 **Python 3.10 与 3.13 上均**会先折叠 `..` 得到 `real.txt` / `.`，导致 `_resolve()` 返回 `OK` 而非 `ELOOP`（内核 `open()` 会报 `ELOOP`）。这是既有 Python 3.10 `Path.resolve(strict=False)` 行为的精确延续，W037 未引入退化，且 3.13/3.10 完全等价。 | 无需本任务改动；若未来需要按 POSIX 内核语义拒绝 `loop/..`，需在独立任务中专门评审（注意不可破坏 `missing/../loop` 等非 strict 语义）。 |
| O2 | 观察（Info / 非阻塞） | `layauto_v2/importers/reader.py:28-35` | `resolved.resolve(strict=True)` 在 Python 3.10–3.12 上也会对非循环路径执行一次额外 `lstat` 路径遍历。由于 `_Files.paths` 按 URI 缓存，单次会话仅对每个唯一 URI 执行一次，耗时微秒级且换来无版本分支的统一逻辑。 | 无需改动。 |
| O3 | 观察（Info / 非阻塞） | `docs/tasks/W037-py313-primary.md:38` | 4 处测试行号引用中 `test_w022:108`、`test_w023:79` 对应修改前 `replace(...)` 行（恰好与修改后 `with pytest.raises` 行同号），而 `test_w024:170`、`test_w027:74` 为修改前 `with pytest.raises` 行（加入 `import sys` 后现为 `:171`、`:75`）。 | 纯记录性细节，不影响定位或验收。 |

## 5. A1–A3 证据完整性与独立探针实测结果

| 检查项 | 独立执行方法 | 实测结果 |
| --- | --- | --- |
| 源码清单校验 | `sha256sum -c docs/tasks/W037/source.sha256` + 全目录文件集比对 | **392/392 OK**；覆盖 100% `layauto_v2/`（0 遗漏）与 100% `tests/`（0 遗漏）+ `pyproject.toml` + 3 篇文档 + `probe_plan2a.py` |
| 全量收集一致性 | 在 Python 3.13.18 与 3.10.22 分别实跑 `pytest --collect-only -q tests` 并比对 `docs/tasks/W037/collection.tsv` | 两版本均收集 **2,297 项**，与 `collection.tsv` 逐字节一致（SHA-256 `c322e0f73b99908220421e3c8d1ff08ecf031c72514a1b6af33e214e70d09e5a`） |
| A1 归档日志独立解析 | 核对 `docs/tasks/W037/py313-full-evidence.tar.gz` SHA-256（`7f6fbbc5...`），解析全部 151 份 `py313` 通过日志（135 chunks + 15 units + `w037_compat.log`）及 `W031/integration/stage-matrix.tar.gz` 基线 | 151 份日志全部来自 `Python 3.13.18 / pytest-9.2.0`、`rc=0`；解析出 **2,297 个唯一 PASSED 节点**（与 `collection.tsv` 集合与重数严格相等）、**8 subtests passed**、0 failed/error/skipped/xfailed；对比 W031 基线增量准确（2,263 → +27/-2 W034 → 2,288 → +9 W037 → 2,297）；6 项修复前失败用例均在通过日志中确认 PASSED |
| 双版本 `mypy` | 在 Python 3.13.18 与 3.10.22 分别实跑 `python -m mypy`（独立临时 `--cache-dir`） | 两版本均为 `mypy 2.5.0`、`Success: no issues found in 142 source files`（rc=0） |
| 双版本定向 `pytest` | 在 Python 3.13.18 与 3.10.22 分别实跑 `tests/unit/test_w037_py313_compat.py`、`tests/contracts/test_w006_boundaries.py`、`tests/contracts/test_w005_inputs.py -k "symlink or permission or nul"` | 两版本均 **11 passed** + **5 passed (66 deselected)**，退出码 0 |
| 双版本独立边界探针 | 独立脚本在 Python 3.13.18 与 3.10.22 实测：① `analyze_cell` 符号链接循环（manifest 本身、父目录、跨目录相对 `tech_ref`、`external_body` 循环同时保留 `local` 事实）；② `read_inputs` 无权限目录 `0o000`、合法 3 跳链接链、相对互相循环；③ `dataclasses.replace` 在 `init=False` 与 `InitVar('_issuer')` 的精确异常类型与产品类声明 | 两版本全部断言通过（3.13 抛 `TypeError`，3.10 抛 `ValueError`；`analyze_cell` 与 `read_inputs` 路径错误码完全一致） |
| PyYAML 明文校验 | 核对 `pure_yaml_vendor` 目录文件列表及 `pyyaml-6.0.5.tar.gz` 与 `docs/tasks/W037/pyyaml-6.0.5.sha256` | sdist + 18 个纯 Python 文件（`LICENSE` + 17 个 `yaml/*.py`）全部 **OK**，零 `.so`/C 扩展 |
| A2 方案 2A 独立复跑 | `env -i <raw-py313> -IB docs/tasks/W037/probe_plan2a.py <repo> <vendor>` | **rc=0，stderr=0 字节**，输出 JSON 与 `docs/tasks/W037/plan2a-summary.json` 逐字节一致（`yaml.__with_libyaml__ == False`，162 模块全导入，`terminal / requires_review`） |
| 独立新鲜 wheel 构建核验 | 在 Python 3.13.18 用 `python -m build --wheel` 构建至临时目录并比对内容与已归档 3.13/3.10 wheel | 167 项（含全部 163 个 `layauto_v2/` 文件与 `py.typed`，零 `legacy_mvp/`/`tests/`/`docs/`）；`layauto_v2/` 文件内容及 `METADATA`（`Requires-Python: >=3.10`、classifiers `3`/`3.10`/`3.13`）与执行记录的两个 wheel 逐字节一致 |

## 6. 验证分工与证据复用说明（按 [verification-reuse](../../collaboration/rules.md#verification-reuse)）

- **本次独立实跑**：
  - 全量 diff、AST 依赖扫描、39 条文档相对链接与锚点审计、`source.sha256`（392 文件）与 `pyyaml-6.0.5.sha256`（sdist + 18 文件）独立核验；
  - `py313-full-evidence.tar.gz`（151 份通过日志 + 基线失败日志 + py310 wave 日志）与 `W031/stage-matrix.tar.gz` 独立解析核对；
  - Python 3.13.18 与 Python 3.10.22 双版本全量收集比对（2,297 项）、`mypy`（142 文件）、定向 `pytest`（16 项/版本）、独立边界探针（24 种 `_resolve` 拓扑 + `analyze_cell`/`read_inputs`/`dataclasses.replace`）；
  - `env -i` 裸 Python 3.13.18 + 纯 Python `PyYAML` 的 A2 方案 2A 完整隔离复跑；
  - Python 3.13.18 临时目录新鲜 wheel 构建与 `METADATA`/内容比对。
- **按身份采信**：
  - 基于受测提交 `bb47d4c985d2ba5a344cebbbdd6cdb5a8c771fa6`（tree `7dad479df27290b2294e9ebae793e47e2ec582e6`，`source.sha256` 392/392 闭合）及独立解析 `py313-full-evidence.tar.gz` 核实通过的 151 份原始日志，按身份采信 Python 3.13.18 全量 2,297 项（+ 8 subtests）的其余未重跑分片、Python 3.10.22 受影响 Wave 1/Wave 2（534 项 + 8 subtests）执行日志，以及双版本干净 wheel 安装后 `W034/installed_smoke.py` 冒烟结果。不因切换 reviewer 机械重跑 2,297 项全量。
- **未覆盖与限制**：
  - Python 3.10.22 上未执行全量 2,297 项（仅收集 2,297 项一致 + 执行侧 534 项受影响集 + 本次独立定向/边界探针；合入 `main` 后的双解释器阶段全量回归按规则由 PM 集成验收执行）；
  - 本次验证均在 Ubuntu 24.04 x86_64（glibc 2.39）容器环境下完成，不替代目标隔离生产服务器真实 OS/glibc/PDK/Calibre/Virtuoso 实测。
- **补跑触发条件**：
  - 若合入前修改 `layauto_v2/`、`tests/`、`pyproject.toml` 或升级任何依赖版本，需按改动范围补跑受影响测试、双版本 `mypy`、wheel 构建及方案 2A 隔离探针；
  - 本分支合入 `main` 后，PM 在最终合并提交上安排 **Python 3.13（主）+ Python 3.10（兼容底线）** 阶段双解释器全量回归。
