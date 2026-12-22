# 测试案例

四个自造的最小 `.eprj3` 工程案例（手写记录，非官方样本），
在仓库根目录运行：

## case-pass：一致，通过

原理图与 PCB 均为 R1、R2、C1，封装与嘉立创编号齐全，
且目录内 `bom.csv` 与工程一致（BOM 过期校验通过）。
案例内含一条 ticket 更新记录（位号 R9→R2，以 ticket 大者为准）
和一条删除记录（R99 已删），验证日志式去重。

```bash
python -m eprj3_ci_gate examples/case-pass
# 预期：✅ 通过（错误 0，警告 0），退出码 0
```

## case-mismatch：位号不一致，报红

原理图 R1、R2、C1；PCB R1、R3、C1（改了原理图未同步 PCB 的典型翻车）。

```bash
python -m eprj3_ci_gate examples/case-mismatch
# 预期：❌ 未通过，R2/R3 两条错误，退出码 1
```

## case-missing：缺封装/缺编号

R1 正常；U1 缺嘉立创编号；X1 缺封装且缺编号；D1 为 DNP（不装配，
两侧一致，报告中列出）。

```bash
python -m eprj3_ci_gate examples/case-missing
# 预期：❌ 未通过（X1 缺封装为错误，U1/X1 缺编号为警告），退出码 1

python -m eprj3_ci_gate examples/case-missing --config examples/case-missing/config.json
# config 把 missing_footprint 降为 warning
# 预期：✅ 通过（警告 3），退出码 0
```

## case-bom-stale：BOM 过期，报红

工程与 case-pass 相同（R1、R2、C1，器件带 Supplier Footprint
封装名 0603），但已提交的 `bom.csv` 是旧版本，三类差异齐全：
R2 是原理图新增、BOM 里没有；D1 是 BOM 里有、原理图已删；
C1 的嘉立创编号对不上（BOM 为 C99999、工程为 C14663）。

```bash
python -m eprj3_ci_gate examples/case-bom-stale
# 预期：❌ 未通过，3 条 bom_stale 错误（C1/D1/R2），退出码 1

# 修复方式：重新生成 BOM 后再检查即通过
python -m eprj3_ci_gate bom examples/case-bom-stale -o examples/case-bom-stale/bom.csv
python -m eprj3_ci_gate examples/case-bom-stale
# 预期：✅ 通过，退出码 0（演示后请还原 bom.csv 以保留案例）
```

## github-action

`github-action/eprj3-ci.yml` 是给使用者仓库的 GitHub Action 模板，
复制到自己仓库的 `.github/workflows/` 并改 `PROJECT_DIR` 即可。
