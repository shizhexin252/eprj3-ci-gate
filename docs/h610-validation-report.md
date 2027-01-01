# H610 真实工程验证报告

用嘉立创 EDA 官方公开的大型样本工程（H610 主板）验证
eprj3-ci-gate 在真实规模工程上的表现。样本工程本身不随本仓库
分发（版权与体积原因），本文记录环境、命令、真实输出数字与
逐规则命中情况，读者可用自己的 `.eprj3` 工程按同样步骤复现。
走查细节见 [real-project-walkthrough.md](real-project-walkthrough.md)。

## 验证对象与方式

| 项 | 值 |
|---|---|
| 样本 | 嘉立创 EDA 官方 H610 主板样本，34 页原理图 |
| 规模 | 原理图 1060 个位号，PCB 1060 个位号 |
| 工具版本 | v0.3 首测，v0.5–v0.10 每版回归复测无变化 |
| 运行方式 | `python -m eprj3_ci_gate <H610 工程目录>`，离线、零第三方依赖 |
| 耗时 | 约 6 秒（本地实测） |
| 结果 | ✅ 通过，错误 0，警告 64，退出码 0 |

## 逐规则命中情况

| 规则 | 命中 | 说明 |
|---|---|---|
| `sch_pcb_mismatch` | 0 | 原理图/PCB 位号双向差异 0（1060/1060） |
| `duplicate_designator` | 0 | 无独立实例共用位号 |
| `missing_footprint` | 0 | 合并器件层属性后无缺封装 |
| `missing_supplier_part` | 64（警告） | 连接器、CPU 座、安装孔等结构件为主，本就不走 SMT；可配置豁免 |
| `dnp_mismatch` | 0 | DNP 位号 27 个，两侧一致，报告完整列出 |
| `bom_stale` | 0 | 生成 BOM 回校验通过（见下） |
| `missing_side` | 0 | 两侧图纸齐全 |
| `bom_required` | — | 默认关；生成 BOM 后满足 |
| `cross_side_attr_mismatch` | 0 | v0.8 新增规则在 1060 位号上零命中（只比两侧都提供的封装名/编号/型号/器件值；Footprint UUID 不作判据，56 个位号两侧 UUID 为派生副本不同，其中 46 个封装名相同） |

## BOM 生成与回校验

```bash
python -m eprj3_ci_gate bom <H610 工程目录> -o <H610 工程目录>/bom.csv
python -m eprj3_ci_gate <H610 工程目录>   # 自动校验 bom.csv
```

- 生成 BOM 175 行，数量合计 1060，与位号数一致；
- DNP 27 个、无嘉立创编号 64 个，与检查报告数字互相印证；
- 封装列 1004 个位号有封装名（0603、SOT-23 等，来自
  `Supplier Footprint`），56 个回退输出封装 UUID（如实输出，
  不编造名称，多为 CPU、连接器、安装孔）；
- 用生成 BOM 回校验：通过（警告 64），`bom_stale` 零命中。

## 解析层压力验证

- v0.7 严格字段校验前实测样本全部 313,529 行记录：仅 DOCHEAD
  记录缺 ticket/id，其余记录 ticket 为非负整数、id 非空，
  据此定下「DOCHEAD 豁免缺字段、其余严格」的规则，样本不误报。
- 异常注入验证：把样本 PCB 中一个位号改名（模拟改原理图未
  同步 PCB），`sch_pcb_mismatch` 双向报红、退出码 1；
  最小复现见 `examples/case-mismatch`。

## 结论与边界

- 1060 位号真实工程全量离线检查约 6 秒，零依赖、不联网、
  不启动 EDA 客户端，适合 push 后 CI 秒级红/绿灯。
- 64 条警告是结构件缺编号的正常情况，配置豁免后警告即待办清单。
- 本报告数字均为本地实测；样本未随仓库分发，复现需自备
  `.eprj3` 工程。装配变体（variant）文件暂未解析，见 README
  「限制说明」。
