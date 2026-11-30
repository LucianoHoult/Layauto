# W028 实现独立复核

审查区间为 `25e44619602de6313904cb25cef6b41e7a341467..1754fe8c9bc2e3b405db73934be3f39011caef61`。受测提交的 `layauto_v2` tree 为 `edd528e63d22de182bb6ee66cfaabf8481e3b42b`，`tests` tree 为 `834d630980f774cc694abf13d948b0cc8e768050`，`pyproject.toml` blob 为 `27797ba3cd1efba005aba741dc8bcc741b320d42`。独立探针在该提交对应源码上实跑，并以 `git diff --check` 核对改动。

推送前更新提交者邮箱后，原受测提交 `1754fe8c9bc2e3b405db73934be3f39011caef61` 对应分支上的 `a6efd724ee56decfe80f03ab536136a2a7fa3c9a`。独立执行 `git rev-parse <提交>^{tree}`，两者完整 tree 均为 `793e2fe85af5214ae54588edb1d8288ddadecb8e`；`git diff --exit-code` 返回 0。新提交的源码、测试及打包配置对象也逐项与上段一致，本报告实跑结果按该身份复用。[分支上的受审源码](https://github.com/LucianoHoult/Layauto/commit/a6efd724ee56decfe80f03ab536136a2a7fa3c9a)

## Finding IR-01　持久清单缺少类型化读回

初审发现清单只有 `to_bytes`。后续阶段读磁盘时需自行解释版本、三个对象及跨运行的 snapshot 引用。架构的持久 record 编码约定要求显式解码。执行方在受测提交补充 `ArtifactManifest.from_bytes` 和 wire 约束。独立复核使用实物清单读回并重新编码，字节完全相同；加入重复 JSON 键和将 final snapshot 引用类型换为 state_head，均收到 ValueError。已核验关闭。[实现](../../../layauto_v2/domain/artifacts.py) · [回归用例](../../../tests/unit/test_w028_manifest.py)

## 独立实跑

在仓库根目录使用带 `.[dev,gds]` 的开发环境。实测版本为 CPython 3.12.14、PyYAML 6.0.4、gdstk 1.0.2。

```sh
PYTHONPATH=.:tests/contracts python -B -u docs/tasks/W028/review_probe.py
```

[独立探针](review_probe.py) 使用 W027 标准正常样本（LI 横向格宽 20 DBU），用公开 Stage 2、Stage 5 和 Stage 6 入口运行；GDS 由 gdstk 独立读取，并对照手写 spec 和层声明。首个运行的 40 个 BOUNDARY 的层、datatype、矩形和数量逐项一致，单位为 1 nm，M1 线端 X=45。CDL 核过 A/Y/VSS/VDD 引脚顺序、两组 D/G/S/B 网络、模型及各六个显式参数，FIN 分别为 5 和 7。JSON 中 M1 (2,2) 的面积为 130 DBU²，T09 状态为 pass。本次三件文件长度为 2678、162 和 546310 字节，逐件重算 SHA-256 后与清单相等。

另将整套输入复制到第二个站点目录，在同一 lineage 创建 `review-reuse`。第二站点取得自己的 RunRecord、清单路径及 layout linkage，两次运行的 final snapshot 完全相同，均由 `review-origin` 创建。GDS、CDL 逐字节相同，JSON 的两次 run 关联分别准确。两次导出前后的仓库快照相等。

在独立故障例中，第四次写入前确认三个最终对象都已可见，随后仅向清单的临时文件实写前 19 字节，并向 writer 返回 19。公开入口返回带清单位置、原 snapshot 引用的 `ArtifactWriteFailure`。目录中只有三个已有对象，读取者看不到半份清单。换新 export attempt 后正常发布。C14 则在成功解出失败 RunRecord 和稳定 snapshot 后返回 `RunNotExportable`，站点下没有 outputs 目录，仓库保持不变。[本次命令输出](review-results.jsonl)

## 复核结论与范围

A1–A5 的来源、关闭判别、对象创建顺序、文件身份及失败对照通过独立复核。代码中的最终对象均以独占硬链接发布，清单为最后一个链接；本地文件系统声明 best-effort。双解释器全量留至 Stage 6 集成。开发合同测试、类型检查、安装 smoke 由执行方在同一受测源码上记录。源码、配置或输入变化时复跑相关反例；更换存储发布机制时重验完整性与可见性。
