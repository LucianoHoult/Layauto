# W034 验证与复现

## 受测身份

工作区以 `e72f8f6fd71f149193221fc9192d879096ea3939` 为基线。与 W031 的 `32e1e8c5415e6058acc65a9c98322b22399c555a` 和 W032 的 `00c6ff7f79ae5ef19cbdd036c4437c0b8212b0df` 相比，原 layauto_v2 树为 `0dd8ba1b9625991ce3160f76e7cfe206a339388a`、tests 树为 `47dd979378d166c0032dfd4086905661b17d4303`、pyproject.toml 为 `b0051b76abd86c85f61f0c46094b6bbd0143d8e9`，均一致。

* R2 是本次交付。[源码补丁](source.patch.gz) 相对上述基线，含 README、产品、全部变更和新增测试、安装探针，未暂存。按 [SHA256SUMS](SHA256SUMS) 核对当前文件、输入补丁、方案和证据。已在独立目录用 git apply 重建并逐文件回比。
* R1 是首轮实跑版本。从 R2 追加[回到 R1 的差分](to-r1.patch.gz) 可还原受测产品和测试。pipeline.py SHA-256 为 `5a620e27a724afa095e26247920f3f6bf19ea5c1544b0cd06ca57bce47f018f1`。R2 仅将该文件中的拒绝写入与 I/O 恢复提取为函数，将异常捕获收窄至 OSError，防止程序错误被屏蔽，诊断读回失败也保留已知审计，严格确认拒绝回执类型。测试新增四个仓库故障检查和一个投影拒绝检查。原有测试函数未变。
* [W032 原反例读回](after.json) 来自 R2，R1 也得到相同的两项判定。[正常链 trace](normal.json) 来自 R1。脚本原样记录的 source_revision 仅为 git HEAD，必须连同上述补丁识别。临时绝对路径、审计时间会影响各次引用，不应逐字节比对不同运行的 ID。
* Linux x86_64，CPython 3.12.14，隔离 venv，editable 安装 `.[dev,all]`，[确切依赖](environment.txt)。首次安装和构建因沙箱无法取构建依赖失败，在允许联网的临时环境重试成功。安装前后均未更改项目依赖声明。

以下命令从本次工作区根执行。可在本地新建的基线目录上用补丁恢复，不能把补丁重复应用到已经修改的工作区。若无 W032 对象，先从核验分支取回并核对提交。

```bash
base=e72f8f6fd71f149193221fc9192d879096ea3939
review=00c6ff7f79ae5ef19cbdd036c4437c0b8212b0df
git diff --exit-code "$base" "$review" -- layauto_v2 tests pyproject.toml
git diff --exit-code "$base" 32e1e8c -- layauto_v2 tests pyproject.toml
sha256sum -c docs/tasks/W034/SHA256SUMS
metadata="$(git rev-parse --absolute-git-dir)"
evidence="$PWD/docs/tasks/W034"
trial="$(mktemp -d)"
mkdir "$trial/check" "$trial/probe"
git archive "$base" README.md layauto_v2 tests pyproject.toml docs | tar xf - -C "$trial/check"
git archive "$review" docs/tasks/W032/{inputs,facts,reproduce,rejection}.py |
  tar xf - -C "$trial/probe" --strip-components=3
python3.12 -m venv "$trial/venv"
source "$trial/venv/bin/activate"
cd "$trial/check"
python -m pip install -c "$evidence/environment.txt" -e '.[dev,all]'
export PYTHONPATH="$PWD:$PWD/tests/contracts:$trial/probe"
```

## 原反例和正常路径

先在未修复的基线执行。W032 原脚本退出 1，两例 false。[原输出](before.json) 和 [通过同一 observe 追加 C09/C10 的输出](before-extra.json) 均保留原诊断。

```bash
GIT_DIR="$metadata" python -B "$trial/probe/rejection.py" > "$trial/before.json"
python -B - <<'PY' > "$trial/before-extra.json"
from pathlib import Path
from tempfile import TemporaryDirectory
import json
from rejection import observe
with TemporaryDirectory() as tmp:
    print(json.dumps([observe(Path(tmp) / name, name)
                      for name in ('multifinger', 'device_reduction')], indent=2))
PY
```

恢复 R2 后可直接重跑下列两条 W032 命令。要重建首轮 R1 证据，可另取基线副本、应用 source.patch.gz 再应用 to-r1.patch.gz。W032 脚本使用 git rev-parse HEAD，需从有基线 Git 元数据的工作区运行。下例只让子进程读原仓库的 HEAD，源码、测试及 fixture 来自独立目录。

```bash
gzip -dc "$evidence/source.patch.gz" | git apply -
GIT_DIR="$metadata" python -B "$trial/probe/rejection.py" > "$trial/after.json"
GIT_DIR="$metadata" python -B "$trial/probe/reproduce.py" "$trial/normal-run"
```

修复后原拒绝脚本仍退出 1。C08 符合 pre_context，错轨因阶段不符仍 false。两例皆有 stage2、located=true、零 ECO、无 manifest。正常脚本退出 0，31 份源文件核对，v0、no_change、10 条规则通过、空 ECO，实际 GDS/CDL/JSON 为 2678/162/546199 字节。6 项验证通过、5 项延期，双报告写入，终态 current / requires_review。实物由脚本在临时目录重建，本目录仅保存精简读回，不复制 W032 原留档。

## 定向检查

采用 [verification-reuse](../../collaboration/rules.md#verification-reuse)。下列是用于复跑的命令，工作目录为仓库根。开发时按组执行，进程并发共享 2 个 CPU，耗时只描述本次实跑。R1 和 R2 共有 11 个重复用例，按 pytest node ID 去重共 197 项，全部通过。R1 进程在 R2 补强前已加载产品和收集用例，后续只追加测试函数。复跑 R2 时第一组将多收 4 项，W034 合同将多收 1 项。原始分组摘要和逐项输出见[检查记录](checks.log)。

```bash
# 共享守卫、W006、W007、只读组装错误、仓库边界及 W031 旧读者
python -B -m pytest -p no:cacheprovider -q tests/unit/test_w034_publication.py tests/unit/test_w006_publication.py tests/contracts/test_w006*.py tests/contracts/test_w007_inputs.py tests/contracts/test_w023_boundaries.py tests/contracts/test_w031_publication.py::test_w006_terminal_attempt_content_address_and_old_reader tests/contracts/test_w020_stage2.py::test_unsupported_operators_preserve_located_issues
# W023 准备期只读断言和正式拒绝
python -B -m pytest -p no:cacheprovider -v tests/contracts/test_w023_publication.py::test_failed_layer_preparation_keeps_only_input_audits
# W026 错轨、包围、越框、lifecycle
python -B -m pytest -p no:cacheprovider -v tests/contracts/test_w026_devices.py::test_wrong_external_rail_rejected_at_terminal_assembly tests/contracts/test_w026_package.py::test_touching_external_rail_refused_before_publication tests/contracts/test_w026_drawn.py::test_outside_frame_rejected_at_stage2 tests/contracts/test_w026_lifecycle.py::test_unimplemented_lifecycle_operator_is_located_before_publication
# C08–10、预算、实际输入重放、异常与故障
python -B -m pytest -p no:cacheprovider -v tests/contracts/test_w034_stage2_failure.py
# R2 定向复核故障边界及投影
python -B -m pytest -p no:cacheprovider -q tests/unit/test_w034_publication.py
python -B -m pytest -p no:cacheprovider -v tests/contracts/test_w034_stage2_failure.py -k 'projection_declaration or write_fault or lost_response or freeze_retains'
# 成功竞争、相容重用与重绑冲突
python -B -m pytest -p no:cacheprovider -v tests/contracts/test_w023_publication.py -k 'competition_guards or new_run_seals or existing_head_rejects'
python -m mypy
```

| 受测身份和范围 | 实跑结果 |
| --- | --- |
| R1 共享检查，含 W034 首批 5 个单元检查 | 167 passed，547.91 s |
| R1 W023 准备和拒绝 | 2 passed，1104.37 s |
| R1 W026 既有反例 | 4 passed，1137.17 s |
| R1 W034 合同 | 15 passed，1154.03 s |
| R2 W034 单元和故障/投影合同 | 9 passed，2.76 s；7 passed，9 deselected，289.58 s |
| R2 W023 成功和冲突 | 4 passed，9 deselected，755.09 s |
| R1 和 R2 strict mypy | 两次均为 142 个源文件无问题，配置目标 Python 3.10 |

## 构建和安装

```bash
python -m pip check
python -m build --outdir "$trial/dist"
python -m venv "$trial/clean"
"$trial/clean/bin/python" -m pip install "$trial/dist/layauto-0.2.0-py3-none-any.whl"
cd "$trial"
"$trial/clean/bin/python" -I -m pip check
"$trial/clean/bin/python" -I -B "$trial/check/docs/tasks/W034/installed_smoke.py"
```

R2 使用 setuptools 84.2.1 隔离构建，sdist SHA-256 为 `40bfecc2ad7e8aa229428b4f1d7ecc04556eb44f0413c9a2f7fdb1bee9f69e18`，wheel 为 `0013873e4971d98dd384f6c4e2b5ebd329d01af5c3ca14f4a94a69f541d48557`。逐文件比对 wheel 内产品 Python 源码和 py.typed 与 R2 相同。两环境 pip check 通过。[源码外 smoke](installed_smoke.py) 读取临时 W003/W004 真实副本的工艺 comparator 反例，输出 `precontext_failure stage2 UnsupportedGeometryComparator reject`，检查所有已导入产品模块来自干净环境。

## 采信和补跑

[W031 双全量矩阵](../W031/integration/stage-matrix.json) 的 3.10.22、3.12.14 各 2,263 项及 8 个 subtests 仅作历史参照，本次开发环境部分依赖版本不同。R1 中仓库、领域、准备、证据归因和正常路径与 R2 对应部分一致。R2 对变动的失败发布、响应确认和诊断保留边界补测。未执行双解释器全量、生产 EDA、真实 PDK、持久化恢复或 M2。后续修改失败映射、状态、接口、fixture、依赖、合并冲突或来源无法闭合时，重新核验受影响项。阶段集成双全量和实际合并版的组合验收交 PM。
