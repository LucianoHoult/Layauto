# M1 离线包 · 现场 INV 入口

打开 [inv-trial/填写说明.md](inv-trial/填写说明.md)，编辑 [inv-trial/现场输入.yaml](inv-trial/现场输入.yaml)。原 CPython 3.13 离线包的程序、wheel、安装脚本及样本均沿用上一版。已经安装过时，只需把新增的 `inv-trial/` 复制到原包目录下。

从含 `install.sh` 的目录运行。第一次安装时，先执行 `sh install.sh`。

```sh
./.venv313/bin/python inv-trial/check_inv.py --out inv-trial/prepared-01
```

工具给出待补字段、可读原件的路径与摘要，以及供生产格式适配使用的资料。表单允许分次填写。
