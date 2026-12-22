# 隔离服务器只读脱敏格式采样清单（可选，供 W038 方案参考）

> **零上传可用**：本清单用于在上传任何代码之前，由用户在隔离生产服务器通过只读查看记录**数值脱敏后的格式特征**，直接反哺 [W038 去硬编码开放配置](../tasks/W038-profile-dehardcoding.md) 的方案设计，减少 [W039 初测 Release](../tasks/W039-m1-trial-release.md) 上机后的二次返工。
>
> 严格遵守 [隔离生产服务器边界](remote-development.md#隔离生产服务器用户确认的边界)：**不回传**真实坐标/版图/网表数值、真实 PDK 名称、设计名、规则阈值或原始日志，只描述**语法结构、单位刻度、元素种类与角色映射关系**。

---

## 1. 运行环境（约 5 秒）

```sh
python3.13 -VV
uname -m
ldd --version | head -1
cat /etc/os-release | grep -E '^(NAME|VERSION_ID)='
```

- [ ] `python3.13` 精确版本（如 `3.13.x`）：`________`
- [ ] CPU 架构 / OS 发行版：`________`
- [ ] `python3.13` 标准库完整性确认（`python3.13 -c "import json, fractions, dataclasses, pathlib, hashlib, struct; print('OK')"`）：`OK / 异常`

---

## 2. 单 Cell 样本 GDS 格式特征（脱敏）

挑一个最简单的目标标准单元（如反相器 INV / 缓冲器 BUF）：

- [ ] **层级**：纯 flat 单 cell，还是含 `SREF`/`AREF` 子单元？
- [ ] **GDS `UNITS`**：1 user unit = `___` um，1 DBU = `___` nm（例如 0.001 um = 1 nm、0.0005 um = 0.5 nm 或 0.0001 um = 0.1 nm）？
- [ ] **版本号**：GDS HEADER version（常见 `600` 或 `5`/`6`/`7`）？
- [ ] **元素种类**：除 `BOUNDARY` 外，是否含 `TEXT`（端口 label）、`PATH`、`BOX`、`PROPATTR`/`PROPVALUE`？
- [ ] **多边形形状**：`BOUNDARY` 是否全为 5 点闭合轴对齐矩形，还是含 L/T 形、notch 或 >5 顶点多边形？
- [ ] **单 cell 规模**：大约多少条 `BOUNDARY` / 多少个 `(layer, datatype)` 组合（是否超过 200 个图形）？

---

## 3. Source CDL 网表格式特征（脱敏）

只需看一个器件行及 `.SUBCKT` 头尾的结构样式（把名称与数值全部替换为占位符 `CELL_A` / `NET_1` / `MODEL_N` / `XX`）：

- [ ] **关键字大小写**：`.SUBCKT` / `.ENDS` 是大写、小写还是混合？
- [ ] **额外指令**：是否含 `.GLOBAL`、`*.PININFO`、`*.BUSDELIMITER`、`.INCLUDE`、`.LIB`、`.PARAM`、`$ ` 行内注释？
- [ ] **续行符**：器件参数行是否使用 `+` 换行？
- [ ] **标识符字符**：网名/端口名/器件名是否含 `<0>`、`[0]`、`/`、`$`、`!`、`.` 等字符？
- [ ] **器件前缀与端子数**：MOS 器件以 `M` 还是 `X`（子电路调用）开头？端子顺序是否为 `D G S B`？
- [ ] **参数键名与单位写法**：例如：
  - fin 数/指数/倍率叫什么？（如 `nfin` / `NFIN`、`nf` / `NF`、`m` / `M`，是否必写或有默认值？）
  - 沟长/沟宽单位怎么写？（如 `l=14n`、`l=0.014u`、`l=1.4e-8`？）
  - 是否有独立 `VT=` 参数，还是直接体现在模型名里（如 `nch_svt`）？
  - 器件行通常还带哪些额外参数（如 `sa/sb/sd`、`ad/as/pd/ps`、温度/应力参数）？

---

## 4. Calibre Query 输出格式特征（脱敏）

只核对文件头与单条记录语法结构（坐标与名字全部用 `Y1 X1` / `NET_A` 脱敏）：

- [ ] **iXref / nXref 文件头**：前 8 行结构是否与 `# SVDB: ...` 类似？第 6 行实际前缀样式（脱敏版本号）？摘要行和每行数据有几列、有无 `X`（S/D swap）或其他标记？
- [ ] **NET NAMES / DEVICE INFO / NET SHAPES 响应格式**：
  - 开头行是否是 `<Command> <precision>`？实际 `precision` 是多少（如 `1000` / `2000` / `10000` / `20000`）？
  - 结尾是否有精确的 `END OF RESPONSE`？
  - 坐标顺序是 `y x` 还是 `x y`？
  - 多边形记录是固定 `p 1 4`（4 点矩形），还是存在 `p 1 N`（N>4 顶点数）或多段/其他几何 token？
  - `DEVICE INFO` / `NET SHAPES` 头部 metadata 有几行？是否存在空行、缩进或 CRLF？

---

## 5. 工艺层栈与 Body 情况（脱敏角色列表，不需要真实层号/规则数值）

- [ ] **Fin 表示方式**：GDS 中是否有显式静态 `FIN` 层？还是仅靠 `OD`/active 宽度与 pitch 推导？
- [ ] **局部互连与接触层栈**（勾选或改写实际层级关系）：
  - 扩散到第一层互连：`OD → [接触层名角色] → [本地互连层角色]`
  - 栅极到金属：`POLY → [栅接触是否直连金属，还是先经中间层再过孔？]`
  - 切分层（Cut）：仅切本地互连，还是同时有 **Gate Cut** / **Metal Cut**？
  - 金属层：单元内最高用到 `M0`、`M1` 还是 `M2`？
- [ ] **Body / Tapcell**：待测单 cell 内部是否自带 tapcell？还是如 U06 场景那样 tapcell 与全局 power rail 位于外部（首测使用 `analyze_cell` 且 `external_body = not_selected`）？

---

*记录完毕后，直接将上述脱敏摘要发给 PM，即可直接纳入 [W038](../tasks/W038-profile-dehardcoding.md) 的 A1 方案输入（不替代 [W002 G1–G4](../tasks/W002-first-input-admission.md) 正式内网真实验收）。*
