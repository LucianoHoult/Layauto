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
| 当前阶段 / 阻塞 | 可执行；分支建议 `codex/w037-py313-primary`；阻塞：无 |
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

- 待执行阶段填写。

## 执行结果（执行）

- 当前状态：未执行。

## Review 结论（reviewer）

- 当前状态：未复核。

## PM 验收与交接（PM）

- 当前状态：可执行（用户已确认方案与任务卡，待执行会话认领）。
