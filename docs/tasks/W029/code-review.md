# W029 实现独立复核

审查区间为 `b05f4f07bd7901023084f6c22887afeb5340c9ba..ec51b6e8b731efe804eb129839299d59f9b0e1b5`。受审提交的 `layauto_v2` tree 为 `00d40b2ccaf7c75b90c180b1392202d2d70874c8`，测试 tree 为 `a9863d22e14578ff02ce70c2bb560f538cdb2ebf`，打包配置 blob 为 `f855cded4110cd5cf5145f02c24dc4421ab1c55e`。已审阅公开入口、关闭绑定、文件读取、各格式比较、fixture、审计、记录编解码、测试和安装调用，`git diff --check` 通过。[受审提交](https://github.com/LucianoHoult/Layauto/commit/ec51b6e8b731efe804eb129839299d59f9b0e1b5)

## 实现及修复复验

- **IR-01　缺少外部义务的记录曾能解码。** 对正常记录保留原 policy_ref，仅删掉五项 deferred 后，首次解码仍返回六项。修订后独立对正常、失败记录各删一项或全部 external，四次解码均拒绝；原记录各自保留 11 项。profile 也核该版本冻结的 external ID 集。[记录约束](../../../layauto_v2/validation/result.py) · [测试](../../../tests/contracts/test_w029_readback.py)
- **IR-02　fixture 缺项的来源定位。** 初版 generic exception 把 golden JSON 的缺字段指到正常输出。定向以相同 marker 调用公开入口，仅删除 expected/layout.json 的 geometry。修订后 fixture_oracle 为 error，定位 expected/layout.json#/geometry，json_components 仍 pass。所需 fixture 见证在读取期校验。[fixture 读取](../../../layauto_v2/validation/fixture_layout.py) · [定向测试](../../../tests/contracts/test_w029_fixture_policy.py)
- **IR-03　OD 见证曾漏核网络及分量归属。** 初版将见证零的 VSS 改为 UNRELATED，fixture_oracle 仍 pass。修订后独立拿磁盘 layout 的实际 region、图分量与注解核四个 OD 见证；分别改 net 与 component，得到 fail，精确定位 expected/layout.json#/occupancy_fragment_witnesses/0/net 和 /component，实际值 VSS 与 C_VSS 可回查。上述修复均保留原完整快照与本次 RunRecord 的比较。[实现和回归](../../../tests/contracts/test_w029_fixture_policy.py)
- **IR-04　fixture 汇总曾丢弃部分覆盖。** 首轮实物反例的 CDL 在首个 NFIN 差异处停止，fixture_oracle 仍记 complete。修订后四项 fixture 对照分别记录执行状态和覆盖。已知差异仍为 fail，未执行完的比较保留 degraded。[覆盖逻辑](../../../layauto_v2/validation/golden.py)

## 实物复核

在仓库根目录使用 CPython 3.12.14，以标准库直接打开正常与失败目录中的两份 marker 及其 GDS/CDL/JSON，再核对同目录对应的公开验证结果。探针按记录长度解开两份 GDS，用精确分数检验 UNITS 两个 REAL8；用几何多重集与独立 fixture 的 40 个矩形逐个比较。CDL 的数字直接从文件第 2 行读回，与同次 layout 的 current 及 fixture CDL 各做一次对照。结果保留了两组实物 URI、摘要和运行身份。[独立探针](review_probe.py) · [实测数据](review-results.json)

```sh
python -B docs/tasks/W029/review_probe.py \
    docs/tasks/W029/sample/outputs/*/*/normal/manifest.json \
    docs/tasks/W029/sample/outputs/*/*/wrong-cdl/manifest.json
```

两份清单同指 RunRecord `476dc02bfb24aa8d301a9809728528e3686154f1734b0771c7fc4d44941db095` 与快照 `1418526fadc218443c3f70cb210a6347cdce8bac264bbafe2cba260539ac4894`。各自的三件长度、摘要都匹配。正常及反例的 CDL 均为 162 字节，正常 SHA-256 为 `54bc42aacba5173ca0b5cf2f0afe414f08978184d9e2220cd7422dc91881d7de`，反例为 `ac5e972e3051bc7a169a5b924fb3d764aefb34b698819f5ddb9a72f81a356cab`。两组 GDS 均匹配 40 条期望矩形，M1 (2,2) 末格实算 130 DBU²。反例在 output.cdl 的第 2 行第 23 列读到 MN0.NFIN=6，而 JSON current 和期望 CDL 均为 5。公开记录的 cdl_semantics 和 fixture_oracle 同为 fail/degraded，四个独立本地项 pass/complete，汇总 reject。正常例六项 pass/complete，两份各有五项 deferred；正常汇总 requires_review。[正常结果](sample/normal.validation.json) · [反例结果](sample/wrong-cdl.validation.json)

仓库样本的十个文件与干净安装 wheel 冒烟的磁盘产物逐字节相同。wheel SHA-256 为 `1703711725c943d4d97396a84298856a55e51c1b725a064977841b30028125f5`。两份随附记录均可用公开的 ValidationResult.from_bytes 直接读回。独立核了修复后的实物、差异、覆盖和记录约束，IR-01 至 IR-04 均已关闭，可交 PM 验收。开发测试、typing 和安装环境采用同源的[执行回执](handoff.md)。双解释器全量、报告生成、terminal 与生产工具仍在后续阶段；若源码、输入、策略或测试身份发生变化，应按影响补验。
