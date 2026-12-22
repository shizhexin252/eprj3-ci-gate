# eprj3-ci-gate：嘉立创 EDA 工程 CI 门禁

#嘉立创EDA AI生态热身赛

把 DevOps 的 CI 门禁搬进硬件工程：每次提交嘉立创 EDA 专业版
`.eprj3` 工程，自动检查原理图、PCB 与 BOM 相关的一致性问题，
不合格就红灯拦截——在下单打样之前，而不是之后。

## 痛点

用 Git 管理 `.eprj3` 工程的个人开发者与小团队，经常踩这些坑：

- 改了原理图忘记同步 PCB，位号对不上；
- 器件缺封装、缺嘉立创编号，SMT 下单时才发现要人工匹配；
- 重复位号、DNP（不装配）标记两侧不一致。

`.eprj3` 工程主打 Git 友好，但生态里缺少提交时自动拦截这类
一致性问题的门禁工具。本工具离线解析工程源文件（不依赖 EDA
客户端、不联网、零第三方依赖），一条命令可复现，天然适合 CI。

> 与已有工具的区隔：语义 Diff 工具回答「改了什么」，下单前检查
> 工具查导出后的制造文件；本工具定位是**工程源文件的提交门禁**，
> 回答「这次提交能不能过」。

## 功能（v0.1 已实现）

| 规则 | 默认级别 | 说明 |
|---|---|---|
| `sch_pcb_mismatch` | 错误 | 原理图 ↔ PCB 位号双向差异（豁免 Convert to PCB=no） |
| `duplicate_designator` | 错误 | 同位号被不同器件共用（多部件器件同 Device 合法） |
| `missing_footprint` | 错误 | 合并器件层属性后 Footprint 为空 |
| `missing_supplier_part` | 警告 | Supplier Part 不是嘉立创 C 编号（可配置豁免名单/前缀） |
| `dnp_mismatch` | 警告 | DNP 不装配标记两侧不一致；报告列出全部 DNP 位号 |

- 解析层处理 `.eprj3` 的多文档内嵌、实例+器件两层属性合并、
  ticket 日志去重与删除记录（见 [docs/format-notes.md](docs/format-notes.md)）。
- 报告支持 Markdown（人读/PR 评论）与 JSON（机器读）。
- 规则可通过 JSON 配置文件开关与调整级别（error/warning/off）。
- 附 GitHub Action 模板，push/PR 时自动门禁。

### 计划中（未实现）

- v0.2：由工程生成标准 BOM，并与仓库内已提交 BOM 做差异校验
  （防 BOM 过期）；封装名解析。
- 后续：PR 评论报告、可选的 AI 解释层（默认关闭，不接模型也能完整使用）。

## 安装与运行

需要 Python 3.9+，零第三方依赖。克隆仓库后在根目录直接运行：

```bash
python -m eprj3_ci_gate <你的 .eprj3 工程目录>
python -m eprj3_ci_gate <工程目录> --format json
python -m eprj3_ci_gate <工程目录> --config gate-config.json --output report.md
```

退出码：`0` 通过（可有警告）/ `1` 有错误级问题 / `2` 用法或解析错误。

配置文件示例：

```json
{
  "rules": {"missing_supplier_part": "off", "missing_footprint": "warning"},
  "supplier_part_exempt": ["CPU1"],
  "supplier_part_exempt_prefixes": ["MH", "TP"]
}
```

接入 GitHub CI：把 [examples/github-action/eprj3-ci.yml](examples/github-action/eprj3-ci.yml)
复制到你仓库的 `.github/workflows/`，改好 `PROJECT_DIR` 即可。

## 测试案例与预期结果

`examples/` 下三个自造最小工程（详见 [examples/README.md](examples/README.md)）：

| 案例 | 命令 | 预期 |
|---|---|---|
| case-pass | `python -m eprj3_ci_gate examples/case-pass` | ✅ 通过，退出码 0 |
| case-mismatch | `python -m eprj3_ci_gate examples/case-mismatch` | ❌ R2/R3 位号不一致，退出码 1 |
| case-missing | `python -m eprj3_ci_gate examples/case-missing` | ❌ X1 缺封装（错误）+ 缺编号警告，退出码 1 |
| case-missing + 配置 | 同上加 `--config examples/case-missing/config.json` | ✅ 通过（警告 3），退出码 0 |

单元测试：

```bash
python -m unittest discover -s tests -v
```

## 目标验收表

| 目标 | 验收方式 | 状态 |
|---|---|---|
| 离线解析 .eprj3 工程（多文档/两层属性/ticket 去重/删除） | 单元测试 + case-pass（含更新与删除记录） | ✅ v0.1 |
| 原理图↔PCB 位号一致性检查 | case-mismatch 报红、退出码 1 | ✅ v0.1 |
| 重复位号 / 缺封装 / 缺嘉立创编号 / DNP 检查 | case-missing 报告与预期一致 | ✅ v0.1 |
| 规则可配置（开关/级别/豁免） | case-missing 带配置退出码 0 | ✅ v0.1 |
| Markdown/JSON 报告与退出码 | CLI 两种格式均可输出 | ✅ v0.1 |
| GitHub Action 模板 | examples/github-action 模板 + 本仓库 CI | ✅ v0.1 |
| BOM 生成与过期校验 | 案例工程验证 | ⏳ v0.2 计划 |
| 演示视频 | 不露脸录屏，展示三案例与异常处理 | ⏳ 提交前 |

## 开发计划

- v0.1（当前）：解析层 + 5 条规则 + CLI + 报告 + Action 模板 + 3 案例。
- v0.2：BOM 生成与差异校验、封装名解析。
- 提交前：演示视频、README 案例截图、真实工程走查。

## 限制说明

- 只读检查，不修改工程文件；不做 DRC、不做语义 Diff。
- 装配变体（variant）文件暂未解析。
- Footprint 目前只有 UUID，缺失检查判空；封装名将在 BOM 功能中解决。
- PCB 侧常不带 Add into BOM 属性，此时 DNP 只列清单不做双向比较，
  避免误报。

## 许可证

MIT
