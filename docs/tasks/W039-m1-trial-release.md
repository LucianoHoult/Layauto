# W039 — M1 服务器初测全明文源码 Release 组装与 3.13 隔离自检

> 遵循 [协作规则](../collaboration/rules.md)；本任务在 [W037](W037-py313-primary.md) 与 [W038](W038-profile-dehardcoding.md) 验收并合入 `main` 后转为可执行。

## 任务要求（PM）

| 字段 | 内容 |
| --- | --- |
| ID / 目标 | W039；基于已合入 W037 + W038 的 `main`，编写可复现的 Release 组装脚本，产出**全明文源码、零编译包、无合成样本/测试/遗留代码/占位骨架**的 M1 服务器初测目录，并在纯净 Python 3.13 隔离环境中完成导入与链路自检，交付上传隔离生产服务器实测 |
| 里程碑 / 依赖 | M1 服务器初测交付（衔接 [m1-server-trial.md](../environment/m1-server-trial.md) 与 [W002 G1–G4](W002-first-input-admission.md) 现场采样）。**硬前置依赖**：[W037](W037-py313-primary.md)（Python 3.13 回归与主版本切换）与 [W038](W038-profile-dehardcoding.md)（去硬编码开放配置）均已验收合入 `main`。并行进行的 W035/W036 若届时已合入则自动包含，未合入不构成本任务阻塞 |
| 授权依据与范围 | 用户 2026-12-16 / 2026-12-17 / 2026-12-21 确认：① 不等 W035/W036；② 采用方案 2A（服务器已有 Python 3.13 + 纯 Python 明文 `vendor/yaml/`）；③ 全明文源码目录，可点开看底层函数，不编译/不打不可读 pack，剔除合成样本、测试、遗留代码和零引用占位 `.py`；④ 删除合成样本与 fixture 配置，留下待按真实生产 case/环境填补的配置模板与说明，不另写平行读入逻辑 |
| 本次范围 / 非目标 | 范围：Release 组装脚本、明文依赖收集（仅纯 Python `PyYAML`）、薄入口脚本（直接调用 `layauto_v2` 公开接口）、哈希闭包绑定辅助脚本、去硬编码后的空白生产配置模板、逐字段填写指南、服务器冲突排查表及 3.13 隔离自检。非目标：不修改 `layauto_v2/` 核心业务逻辑（发现缺陷回退对应任务修复）、不打包二进制解释器（除非 W037 实测阻塞需切方案 2B）、不把初测 Release 宣称为最终 M1 里程碑签收或生产准入 |
| 架构依据 | [§2.2–2.7](../architecture.md#2-总体数据流与阶段边界)、[§11.10–11.13](../architecture.md#1110-importers)、[§12.1–12.7](../architecture.md#12-配置tech-bundle-与环境边界) 与 [隔离生产服务器边界](../environment/remote-development.md#隔离生产服务器用户确认的边界) |
| 当前阶段 / 阻塞 | 待准备（等待前置依赖 W037 + W038 合入 `main`）；分支建议复用/同步 `codex/m1-server-trial` 或新建 `codex/w039-m1-trial-release` |
| 负责人 | PM 规划；执行与独立 review 在 W037 + W038 合流后派发 |

### Release 目录形态与内容要求

| 项目 | 要求 |
| --- | --- |
| `layauto_v2/` | 保留全部活跃 `.py` 源码文件（目录结构与仓库一致，点开即见底层函数）；组装脚本通过 AST 静态扫描自动剔除**零运行期引用的纯 docstring 占位 `.py` 文件**（如 `main@814a1fd` 上核实的 21 个占位文件；若 W038 实现了其中部分模块则自动保留，绝不硬编码误删），不含 `__pycache__/` 或 `.pyc` |
| `vendor/yaml/` | 仅附带纯 Python 版 `PyYAML` 源码目录（约 18 个 `.py` 文件，零 `.so` C 扩展、零 `.whl`）与 `LICENSE`，并记录上游版本号及文件 SHA-256 清单 |
| 顶层薄入口脚本 | ① `run_cell_analysis.py`：自动挂载 `vendor/`，直接调用 `layauto_v2.analysis.analyze_cell`（首推真实单 cell 无 tapcell 初测）与 `layauto_v2.importers.read_inputs`；② `run_site_no_change.py`：直接串联 `layauto_v2.pipeline` 的 Stage 1→6 公开入口并逐阶段输出诊断摘要；③ `bind_manifest_hashes.py`：辅助按用户填好的现场文件自动重算并回写 `query/header.json` 的 `closure` 与 `raw` SHA-256（只生成清单，不替代读入逻辑） |
| `config_template/` | 彻底不含任何 W003/W004/ASAP7 合成几何、CDL、query 数据或 oracle/expected 答案；按 W038 定稿的去硬编码 schema 提供 `analysis/` 与 `site/` 两套空白模板（以 `<FILL:...>` 占位）+ `FILL_GUIDE.md`（逐字段来源与填法）+ `CONFLICT_CHECKLIST.md`（现场脱敏问题回报模板） |
| `RELEASE_INFO.md` | 记录基线完整 Git Commit SHA、W037 Python 3.13 回归回执引用、纳入/剔除文件清单、运行命令与明确的非生产初测限制 |
| 明确剔除 | 全部 `tests/`（含所有合成样本）、`legacy_mvp/`、`docs/tasks/`、`.git/`、`.DS_Store`、任何 `.whl`/`.pyc`/二进制 pack |

### 验收项

| 验收项 | 输入/条件 → 预期结果 | 正确性依据与限制 | 验证方式 |
| --- | --- | --- | --- |
| A1　可复现组装与纯净清单 | 运行组装脚本生成目标目录 → 目录内全部文件为可读明文（`.py`/`.json`/`.yaml`/`.md`/LICENSE），零 `.so`/`.pyc`/`.whl`/压缩二进制，零 `tests/`/`legacy_mvp/`/合成样本残留，剔除的占位文件均经 AST 核验零引用 | 严格满足用户第 3/4 点要求与内网“向内只上传代码”边界 | 自动化审计脚本检查扩展名、AST 占位清单与禁止路径关键词 |
| A2　Python 3.13 隔离自检 | 将组装出的 Release 目录复制到全新临时目录，在 `env -i` 隔离环境下仅调用纯净 **Python 3.13**（无外部 site-packages、无仓库根目录、`tests/` 不存在）：① 导入 Release 内 `layauto_v2/` 全部活跃模块全部成功；② 三个薄入口脚本 `--help` 与非法路径错误诊断正常；③ 用临时外部测试样本（不进入 Release）走通 `bind_manifest_hashes.py` → `run_cell_analysis.py` → `run_site_no_change.py` | 证明 Release 目录完全自洽、无需 `pip install`、不隐式依赖被剔除的占位模块或测试文件 | 隔离实跑日志与退出码记录 |
| A3　模板与文档准确性 | 对照 W038 最终 schema 逐字段核对 `config_template/`、`FILL_GUIDE.md` 与 `CONFLICT_CHECKLIST.md`：模板无旧 `toy`/`w003` 死字段误导，且按 `FILL_GUIDE.md` 填入合法测试数据时能被 `bind_manifest_hashes.py` 和入口脚本直接消费 | 防止模板与代码漂移导致现场白跑 | 独立 reviewer 按模板实填一份最小临时样例走通核验 |
| A4　独立 Review 与交付 | 独立 reviewer 核查组装脚本、Release 文件清单、A2 隔离实跑日志与 A3 模板一致性；同步更新 [m1-server-trial.md](../environment/m1-server-trial.md) 的实际上传/运行步骤，推回分支交 PM 验收 | 遵循 [verification-reuse](../collaboration/rules.md#verification-reuse)；清晰标注本包为 M1 服务器初测版而非最终生产准入 | 独立 review 记录 + 可复现组装命令 + Release 文件 SHA-256 清单 |

新输入格式、报告/图或 fixture 涉及的未决使用预期：无（所有字段沿用 W038 已验收的公开 schema）。

## 执行指令（待 W037 + W038 合入 `main` 后启用）

> 在基于合入 W037 + W038 后的 `main` 创建执行分支，按项目规范执行 W039（A1–A4）。实现可复现的纯明文 Release 组装脚本、薄入口脚本、`bind_manifest_hashes.py`、纯 Python `vendor/yaml/` 引入与空白生产配置模板及填写说明；不修改 `layauto_v2/` 业务逻辑。在纯净 Python 3.13 `env -i` 隔离环境完成全模块导入与端到端冒烟验证（外部临时样本不得进入 Release 目录），经独立 review 后交 PM 验收发版。

## 方案与决定（执行准备，PM 接收）

- 等待 W037、W038 合入后展开。

## 执行结果（执行）

- 当前状态：未执行（阻塞于 W037、W038）。

## Review 结论（reviewer）

- 当前状态：未复核。

## PM 验收与交接（PM）

- 当前状态：待准备。
