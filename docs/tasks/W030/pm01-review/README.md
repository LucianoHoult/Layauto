# PM-01 独立复核

**独立复核通过，可交 PM 复验。** 复核区间为 `b143f36ef2e138cd649351b3bcb48c81e77193a9..defb0e8f6ca77843af076b264cfa66c36600c70f`，产品 tree 为 `ef6ea359158d3f8fdf229ca05c1649935efcb5fb`。本次从公开入口重新生成了一套有错误的导出，使用 CPython 3.12.14 和 Pandoc 3.1.11.1。[复核脚本](low_surrogate.py)

在实际 layout JSON 的 `linkage.head_ref` 下添加一个键。键包含波浪号、斜线、一个孤立低代理码位 U+DFFF 及六个普通字符 `\udfff`。W028 在写入后按实际字节计算清单摘要。W029 完成全部 11 条检查，`json_components` 原始位置含 JSON Pointer 的 `~0~1` 和上述两段不同文本，结论为 `reject`。

- **人读文件**。用严格 UTF-8 打开，再用 GFM 渲染实际定位行。孤立码位显示为 `\udfff`，六个普通字符显示为 `\u005cudfff`。定位行保留嵌套路径和转义后的键名。[report.md](sample/report.md)
- **机读文件**。解码后逐字段比较完整 W029 记录，两者相等；对原始 W029 规范字节复算 SHA-256，与报告中的验证摘要一致。[report.json](sample/report.json) · [原始验证](sample/validation.json)
- **回执**。将真实 `report_failure` 返回的回执写入磁盘，用 `ReportingResult.from_bytes` 重读并再编码，得到相同字节。回执保留原 StageFailure 及位置、验证摘要和 `reject`；两份报告的写入均为 `written`，回执执行结果为 `pass`。每份文件的 SHA-256 和长度均由磁盘复算，仓库的运行状态在探针前后相同。[reporting.json](sample/reporting.json) · [本次实测摘要及可视定位行](results.json)

我核对了产品和测试 diff。两处 JSON 序列化先按 JSON 规则引用字符串及反斜线，再在 UTF-8 输出时补写孤立码位的 Unicode 转义，保留已有合法 UTF-8 文本。Markdown 在输出边界区分字面的反斜线及代理码位，覆盖检查值、位置和引用等插入文本。初次代码检查建议限制连续反斜线模式的起点，产品提交已落实。原 W029 wire、引用绑定及报告发布／重试的源码在本次区间相同。

在仓库根目录，用装有项目开发依赖的解释器和可调用的 `pandoc`，将下列命令的输出目录指定为新路径。此前的宽范围测试和安装结果按产品中未变的调用链采信；本次复核专测 PM-01 的诊断值、位置、序列化及读回。如果改变这些格式或写入边界，应复跑相应检查。

```sh
PYTHONPATH=.:tests/contracts python -B docs/tasks/W030/pm01-review/low_surrogate.py /tmp/w030-pm01-readback
```
