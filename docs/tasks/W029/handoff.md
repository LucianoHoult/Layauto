# W029 交 PM 验收

开发起点为 `b05f4f07bd7901023084f6c22887afeb5340c9ba`，最终受测源码为 `ec51b6e8b731efe804eb129839299d59f9b0e1b5`，源码提交的完整 tree 为 `df2dc6bd6d88c53e4f2a0971baced0648f285918`。范围为 synthetic 单 cell 成功无修改路径。报告生成、terminal 发布及双解释器全量回归由后续 Stage 6 集成节点接续。[真实清单与逐项依据](plan.md) · [独立方案复核](plan-review.md) · [独立实物复核](code-review.md)

## 从实物复现

在项目根目录、带项目开发依赖的 Python 3.10+ 环境中执行。第一条命令使用一个新目录，从输入准备、阶段关闭、W028 双导出走到 W029 验证。第二条直接复核已交付文件。

```sh
PYTHONPATH=.:tests/contracts python -B docs/tasks/W029/example.py /tmp/w029-new
python -B docs/tasks/W029/review_probe.py \
    docs/tasks/W029/sample/outputs/*/*/normal/manifest.json \
    docs/tasks/W029/sample/outputs/*/*/wrong-cdl/manifest.json
```

公开入口为 `layauto_v2.pipeline.validate_core_artifacts(repository, run_id, manifest_uri)`。它从本次捕获的 site 目录读 marker、三件文件和 fixture 依据，以本次关闭选中的快照、规则审计和冻结策略评估。新运行可复用已有快照，使用自己的 RunRecord 和 manifest。身份不一致或 marker 读取失败抛出带 code、location 和已有 refs 的 ValidationPrerequisiteError。完整 marker 成立后，任何单件失败均返回包含独立检查结果的 ValidationResult，可用 `ValidationResult.from_bytes(path.read_bytes())` 读取。[公开调用示例](../../../README.md#validate-the-published-gds-cdl-and-json)

## 同一入口的两个结果

两次发布共用同一 checking run、RunRecord、第 0 版快照和空 ECO 链。反例仅在 W028 写入端把 MN0 的 NFIN 从 5 改为 6。两件 CDL 都有 162 字节，正常文件的 SHA-256 为 `54bc42aacba5173ca0b5cf2f0afe414f08978184d9e2220cd7422dc91881d7de`，反例为 `ac5e972e3051bc7a169a5b924fb3d764aefb34b698819f5ddb9a72f81a356cab`。两份 marker 的三行长度、摘要都与各自实际文件相符。[正常记录](sample/normal.validation.json) · [失败记录](sample/wrong-cdl.validation.json) · [两份清单路径、散列及时间](wheel-smoke.json)

| 检查 | 正常 | 反例 | 实物或依据 |
| --- | --- | --- | --- |
| geometry_readback | pass | pass | 40 个本地 BOUNDARY，M1 线端 x=45 nm，两个 UNITS、层/datatype、物理 XY 和重数匹配。另用 1/3 nm 输出将所有坐标乘 3，除以 3 后 40 个图形逐点相同。 |
| cdl_semantics | pass | fail | INV_M1_SYNTH/MN0/parameters/NFIN 位于 output.cdl:2:23。冻结值 5，反例实读 6。MP0 的 NFIN 为 7。 |
| json_components | pass | pass | 与受检快照的 13 个 state owner、binding、所属运行和 T09 正式审计相符。M1(2,2) 的实际片段面积为 (45−32)×(58−48)=130 DBU²。 |
| fixture_oracle | pass | fail | 与独立 golden CDL 对照也定位到 MN0.NFIN；保存其余 GDS、JSON、oracle 比较结果。四个 OD 占用见证各自核到区域、物理分量和网络。 |
| audit_readiness | pass | pass | 核本次输入捕获、解析、evidence、规划、关闭及版本引用。 |
| all_mandatory_toy_rules | pass | pass | 从 checking RunRecord.rule_ref 读回同版正式 RuleAudit。十条必需规则逐项给出 ID、状态、来源及审计位置。 |
| 五项外部义务 | deferred | deferred | calibre_drc、calibre_lvs、production_downstream_open_syntax、virtuoso_dry_run、virtuoso_readback。各项 coverage=none，runtime 和 return code 为 null。 |
| 验证汇总 | requires_review | reject | 反例两项在首个 CDL 差异处停止，保留 degraded；其余可做的检查继续。原 RunRecord、manifest 与 Stage 6 failure 可追溯。 |

本次运行是 `w029-demo`，RunRecord 为 `476dc02bfb24aa8d301a9809728528e3686154f1734b0771c7fc4d44941db095`，final snapshot 为 `1418526fadc218443c3f70cb210a6347cdce8bac264bbafe2cba260539ac4894`。marker 的 SHA-256 分别为 `fcad687d7bf008d35c62df405af32753b357ff6d2adb475cafba9a58a2beec8b` 和 `4de0d73ff4a6ae1529ad8d2e787634ab39dd3bb775310494d5ab64a20585a8d1`。[正常磁盘清单](sample/outputs/w029-demo/1418526fadc218443c3f70cb210a6347cdce8bac264bbafe2cba260539ac4894/normal/manifest.json) · [反例磁盘清单](sample/outputs/w029-demo/1418526fadc218443c3f70cb210a6347cdce8bac264bbafe2cba260539ac4894/wrong-cdl/manifest.json)

## 实跑范围

新增 49 项、受影响 66 项，共 115 个不同测试通过。复验重复运行的用例只计一次。

| 范围 | 受测版本与结果 |
| --- | --- |
| W029 完整性、记录 wire、CDL 与 JSON | 最终版 25 项通过，181.87 秒。覆盖文件丢失、截短、等长度错误摘要、摘要正确但语法坏，以及可解析的语义差异。 |
| W029 fixture 与正式规则 | 最终版 7 项通过，106.27 秒。覆盖 fixture 单项缺失、OD 的错误 net/component、仍能执行的其他检查，以及错误或不可读取的 W027 审计。 |
| W029 前置及 W028 导出/清单 | 首轮受测版 W029 的 12 项及 W028 的 24 项均通过，合计 506.62 秒。包含同快照跨运行、错 RunRecord/manifest、失败关闭、冻结失败和缺失 marker；最终版保持这两处入口和绑定实现。 |
| W029 GDS | 首轮受测版 5 项通过，170.21 秒。独立 1/3 nm 实物核对 40 条、M1 线端 45 nm；受控的 44 nm 反例两项 fail。GDS 读者与这组测试在最终版同源，fixture 覆盖度修正另于最终版实跑。 |
| W027 正常关闭、规则/wire、W005 格式与 W006/W023 依赖边界 | 42 项通过，226.77 秒；本次涉及的上游生产者、读者及测试在最终版同源。 |
| 项目 strict mypy | 最终版 133 个源文件通过，7.79 秒。 |
| 归档构建与安装 | 最终 wheel 的 154 个包文件（含 py.typed）与受测源码逐字节相等。新 venv 的 pip check 通过；隔离解释器从 site-packages 运行示例，含建样、关闭、两次导出和验证，用时 91.49 秒。 |

环境为 Linux、CPython 3.12.14、pytest 9.2.0 和 mypy 2.4.1。下列命令给出全部定向范围，实际按文件分组运行。归档安装、模块来源、wheel 与 sdist 的完整 SHA、各步骤耗时见[安装冒烟记录](wheel-smoke.json)。

```sh
python -m pytest -q tests/contracts/test_w029_*.py
python -m pytest -q tests/contracts/test_w028_export.py tests/unit/test_w028_manifest.py
python -m pytest -q \
    tests/contracts/test_w027_cases.py::test_equal_normalized_semantics_and_measured_layout \
    tests/unit/test_w027_rule_audit.py tests/unit/test_w027_wire_compatibility.py \
    tests/contracts/test_w006_boundaries.py tests/contracts/test_w023_boundaries.py \
    tests/unit/test_w005_formats.py
python -m mypy
```

- **开发与修复复验。** 首轮受测公开提交为 `f806bfa81e0fecd7192479cc4fcdab0b666b4716`，完整 tree 为 `2f20471021a2a3e20a541e996eeaa478986669f9`。本地归档所用 `8a525ede449623126ea9babbb154f4e99743c7a3` 与其同 tree。最终修订仅涉及 fixture 子比较的覆盖度、汇总和相应断言。最终源码与本地修复提交 `3e7d9349e6e189aed6676264190485bad1ab05e6` 同 tree。公开提交沿用项目的 noreply 元数据。
- **按身份采信。** W027 的正式规则证明、W028 的写入合同以及 W003 fixture 来自任务基线。本次实跑其受影响的关闭、导出、读者与依赖边界。对照没有重用导出编码器来判定实际字节的语义正确性。独立 reviewer 的标准库探针和原始实测数据另有记录。[复核命令与发现](code-review.md) · [实测数据](review-results.json)
- **后续触发条件。** 若提交改变了 reader、关闭绑定、制品路径/编码、fixture 策略或验证 wire，应重跑相应定向组。PM 在实际 Stage 6 集成版本安排双解释器全量，并验收后续报告与运行终态。
