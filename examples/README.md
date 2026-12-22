# 测试案例

三个自造的最小 `.eprj3` 工程案例（手写记录，非官方样本），
在仓库根目录运行：

## case-pass：一致，通过

原理图与 PCB 均为 R1、R2、C1，封装与嘉立创编号齐全。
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

## github-action

`github-action/eprj3-ci.yml` 是给使用者仓库的 GitHub Action 模板，
复制到自己仓库的 `.github/workflows/` 并改 `PROJECT_DIR` 即可。
