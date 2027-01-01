# eprj3-ci-gate：嘉立创 EDA 工程 CI 门禁

#嘉立创EDA AI生态热身赛

把 DevOps 的 CI 门禁搬进硬件工程：每次提交嘉立创 EDA 专业版
`.eprj3` 工程，自动检查原理图、PCB 与 BOM 相关的一致性问题，
不合格就红灯拦截——在下单打样之前，而不是之后。

## 痛点

用 Git 管理 `.eprj3` 工程的个人开发者与小团队，经常踩这些坑：

- 改了原理图忘记同步 PCB，位号对不上；
- 器件缺封装、缺嘉立创编号，SMT 下单时才发现要人工匹配；
- 重复位号、DNP（不装配）标记两侧不一致；
- 改了原理图忘记重新导出 BOM，仓库里的 BOM 和工程对不上。

`.eprj3` 工程主打 Git 友好，但生态里缺少提交时自动拦截这类
一致性问题的门禁工具。本工具离线解析工程源文件（不依赖 EDA
客户端、不联网、零第三方依赖），一条命令可复现，天然适合 CI。

> 与已有工具的区隔：语义 Diff 工具回答「改了什么」，下单前检查
> 工具查导出后的制造文件；本工具定位是**工程源文件的提交门禁**，
> 回答「这次提交能不能过」。

## 快速开始（30 秒）

需要 Python 3.9+，零第三方依赖。克隆后直接跑示例，再换成你的工程：

```bash
git clone https://github.com/shizhexin252/eprj3-ci-gate.git
cd eprj3-ci-gate
python -m eprj3_ci_gate examples/case-pass       # ✅ 通过，退出码 0
python -m eprj3_ci_gate examples/case-mismatch   # ❌ 拦截，退出码 1
python -m eprj3_ci_gate <你的 .eprj3 工程目录>    # 检查自己的工程
```

退出码：`0` 通过（可有警告）/ `1` 有错误级问题被拦截 /
`2` 用法或解析错误。接入 CI 见下文「安装与运行」。

### 报告样例导航

| 想看什么 | 去哪 |
|---|---|
| HTML 报告长什么样 | [examples/sample-report.html](examples/sample-report.html)（浏览器打开） |
| AI 解释层真实输出 | [examples/sample-explain.md](examples/sample-explain.md) |
| 四个示例案例与预期 | [examples/README.md](examples/README.md) |
| H610 真实工程走查 | [docs/real-project-walkthrough.md](docs/real-project-walkthrough.md) |
| H610 逐规则验证报告 | [docs/h610-validation-report.md](docs/h610-validation-report.md) |
| .eprj3 格式解析笔记 | [docs/format-notes.md](docs/format-notes.md) |
| 版本更新日志 | [CHANGELOG.md](CHANGELOG.md) |

## 功能（v0.10.1 已实现，9 条规则）

| 规则 | 默认级别 | 说明 |
|---|---|---|
| `sch_pcb_mismatch` | 错误 | 原理图 ↔ PCB 位号双向差异（豁免 Convert to PCB=no） |
| `duplicate_designator` | 错误 | 同位号被独立实例共用（同 Device 也报；多单元器件带 Multi-Part Group 或 partId 单元后缀合法） |
| `missing_footprint` | 错误 | 合并器件层属性后 Footprint 为空 |
| `missing_supplier_part` | 警告 | Supplier Part 不是嘉立创 C 编号（可配置豁免名单/前缀） |
| `dnp_mismatch` | 警告 | DNP 不装配标记两侧不一致；报告列出全部 DNP 位号 |
| `bom_stale` | 错误 | 已提交 BOM 与工程不一致（位号新增/删除、值/封装/编号/DNP 变更、数量不符） |
| `missing_side` | 错误 | 整侧图纸缺失（`require_both_sides` 默认开，单侧工程可关） |
| `bom_required` | 错误 | `require_bom` 启用后 BOM 文件缺失（默认关，CI 模板启用） |
| `cross_side_attr_mismatch` | 警告 | 同位号两侧封装/编号/器件值明确不一致（只比两侧都提供的字段；`cross_side_attrs` 默认开，可关或升 error） |

- 解析层处理 `.eprj3` 的多文档内嵌、实例+器件两层属性合并、
  ticket 日志去重与删除记录（见 [docs/format-notes.md](docs/format-notes.md)）。
- 报告支持 Markdown（人读/PR 评论）、JSON（机器读）与 HTML
  （单文件自包含，适合截图与 CI 产物，见
  [examples/sample-report.html](examples/sample-report.html)）。
- `init` 子命令一键生成默认配置文件（规则级别/豁免名单）。
- 规则可通过 JSON 配置文件开关与调整级别（error/warning/off）。
- **BOM 生成**：`bom` 子命令由原理图生成标准 BOM（CSV），按
  「器件值/名称 + 封装 + 嘉立创编号 + DNP」聚合，位号自然序排列。
- **BOM 过期校验**：检查时若工程目录有 `bom.csv`（或 `--bom` /
  配置 `bom_path` 指定），自动与工程比对，差异逐条报红；
  没有 BOM 文件则跳过。比对容忍 CRLF、末尾空行与列序不同。
- 附 GitHub Action 模板，push/PR 时自动门禁；模板不设
  `paths` 路径过滤，子目录工程与自定义命名的配置文件改动
  照样触发，工具版本固定 tag 不随上游漂移。
- **严格解析**（v0.5，v0.6 补 header 结构校验）：源文件有格式
  错误记录行（含 `[]||{}|` 这类 header 非对象的合法 JSON 行）
  时默认退出码 2 并报告文件与行号，避免坏行恰是器件记录时
  假通过；旧工程可 `--allow-skipped-lines` 放宽。整侧图纸
  缺失默认红灯（`require_both_sides`），删 BOM 绕过需
  `require_bom` 拦截。
- **关键字段与工程索引严格校验**（v0.7）：非 DOCHEAD 记录
  ticket 必须是非负整数、id 必须非空，删除记录 ticket 损坏
  不再让旧器件假通过（H610 真实工程 31 万行实测仅 DOCHEAD
  缺字段）；`require_project_index` 启用后 .eprj3 索引缺失/
  损坏红灯（默认关保兼容，CI 模板启用），未启用时索引问题
  在报告中可见。CI 模板默认加载工程目录下 gate-config.json
  并打印实际路径，不再静默忽略配置。
- **属性按来源隔离**（v0.6）：原理图/PCB 两侧 DEVICE 默认属性
  分开保存，规则各读本侧、BOM 以原理图为准，PCB 侧属性不再
  覆盖原理图侧掩盖缺封装或 BOM 变更。Convert to PCB=no 豁免
  需全部单元都标记；多单元判定核对 Multi-Part Group 组值。
- **跨侧属性比对**（v0.8）：同位号在原理图与 PCB 对应不同
  封装（Supplier Footprint）、嘉立创编号、制造商型号或器件值
  时报 warning，只比两侧都明确提供的字段，一侧缺失不报。
  Footprint UUID 不作判据（H610 实测 56 个位号两侧 UUID 不同、
  PCB 侧为带实例后缀的派生副本，其中 46 个封装名相同；四字段
  在 1060 位号上零命中）。`cross_side_attrs=false` 或
  `--no-cross-side-attrs` 关闭，规则级别可升 error。
- **配置防降级与 BOM DNP 严格取值**（v0.9）：CI 模板新增
  `REQUIRE_CONFIG` 开关（默认 false），已采用配置的项目设为
  true 后删配置文件的 PR 直接红灯，不降级为默认规则；工具侧
  显式 `--config` 指向缺失文件本就退出码 2，故不另加
  `--require-config`。已提交 BOM 的 DNP 列只接受明确真值
  （DNP/yes/y/true/1/是/不装配/不焊）、假值
  （no/n/false/0/否/装配）与空，拼错等未知值报 CSV 行号
  并以 bom_stale 错误拦截，不再静默当作装配。
- **模板必然触发与 BOM 原始行号**（v0.10）：CI 模板取消
  `paths` 路径过滤——`CONFIG_FILE` 与配置 `bom_path` 可
  自定义文件名，paths 白名单兜不住任意命名，只改自定义
  文件时门禁会静默不运行；工具秒级，多跑成本低，模板用
  concurrency 取消同分支旧运行减噪。BOM 解析改用
  `csv.reader.line_num` 记原始物理行号，表头前/行间/尾部
  空行不再让报错行号偏移，重复位号报两处行号，引号内嵌
  换行字段不被空行过滤砍坏。
- **可选 AI 解释层**（v0.4，默认关闭）：`explain` 子命令把检查
  结果发给 OpenAI 兼容大模型，生成按严重程度排序的中文修复建议；
  不填 key 时离线检查行为完全不变。详见下文「AI 解释层」。


## 安装与运行

需要 Python 3.9+，零第三方依赖。克隆仓库后在根目录直接运行：

```bash
python -m eprj3_ci_gate <你的 .eprj3 工程目录>
python -m eprj3_ci_gate <工程目录> --format json
python -m eprj3_ci_gate <工程目录> --format html --output report.html
python -m eprj3_ci_gate init gate-config.json   # 生成默认配置
python -m eprj3_ci_gate <工程目录> --config gate-config.json --output report.md

# 生成标准 BOM 并提交到仓库，之后每次检查自动校验它是否过期
python -m eprj3_ci_gate bom <工程目录> -o <工程目录>/bom.csv
python -m eprj3_ci_gate <工程目录>            # 自动校验 bom.csv
python -m eprj3_ci_gate <工程目录> --bom path/to/bom.csv   # 指定路径
```

退出码：`0` 通过（可有警告）/ `1` 有错误级问题 / `2` 用法或解析错误。

配置文件示例：

```json
{
  "rules": {"missing_supplier_part": "off", "missing_footprint": "warning"},
  "supplier_part_exempt": ["CPU1"],
  "supplier_part_exempt_prefixes": ["MH", "TP"],
  "bom_path": "hardware/bom.csv",
  "require_both_sides": true,
  "require_bom": false,
  "allow_skipped_lines": false,
  "require_project_index": false,
  "cross_side_attrs": true
}
```

接入 GitHub CI：把 [examples/github-action/eprj3-ci.yml](examples/github-action/eprj3-ci.yml)
复制到你仓库的 `.github/workflows/`，改好 `PROJECT_DIR` 即可。
模板默认带 `--require-bom --require-project-index`、加载工程
目录下 `gate-config.json`（`CONFIG_FILE` 可改，缺失时警告并按
默认规则继续，损坏则红灯）并固定工具版本 tag；单侧工程加
`--no-require-both-sides`，还没纳入 BOM 管理的去掉 `--require-bom`。
模板不设 `paths` 过滤，`CONFIG_FILE`/`bom_path` 自定义命名
后改动照样触发；**已采用配置文件的仓库请把模板
`REQUIRE_CONFIG` 设为 `"true"`**（默认 `"false"`），删配置
的 PR 直接红灯、不降级为默认规则。
本仓库自身 CI 见 `.github/workflows/tests.yml`（单元测试矩阵 +
示例退出码回归）。

## AI 解释层（可选，默认关闭）

检查报告只说「哪里错了」，AI 解释层补上「怎么改」：把工程概览、
问题分组与明细组装成中文 prompt，调用 OpenAI 兼容的
chat completions 接口，输出总评 + 按严重程度排序的修复方法 +
优先级清单。只用标准库 urllib，零新依赖；**不配置 key 时不会
联网，离线检查与之前版本完全一致**；检查无问题时不调用模型。

```bash
# 1) 先看将要发送的 prompt（无 key 可复现，不调用接口）
python -m eprj3_ci_gate explain <工程目录> --dry-run

# 2) 配置 key 后生成修复建议（默认天翼云 TeleAI / Xing4.0-29B-A4B）
export EPRJ3_AI_API_KEY=<你的key>
python -m eprj3_ci_gate explain <工程目录>
python -m eprj3_ci_gate explain <工程目录> --output advice.md

# 3) 或把建议并入检查报告（Markdown / HTML / JSON 均可）
python -m eprj3_ci_gate <工程目录> --explain
python -m eprj3_ci_gate <工程目录> --format html --explain --output report.html
```

配置（优先级：命令行 `--ai-model/--ai-base-url` > 环境变量 >
配置文件 `ai` 段 > 内置默认）：

| 环境变量 | 默认值 | 说明 |
|---|---|---|
| `EPRJ3_AI_API_KEY` | （无） | API key，只走 Authorization 头，不进日志/报告 |
| `EPRJ3_AI_BASE_URL` | `https://api-maas.teleai.com.cn/v1` | OpenAI 兼容端点 |
| `EPRJ3_AI_MODEL` | `Xing4.0-29B-A4B` | 模型名 |

换厂商只需改环境变量，例如 DeepSeek：
`EPRJ3_AI_BASE_URL=https://api.deepseek.com/v1 EPRJ3_AI_MODEL=deepseek-chat`；
通义千问兼容模式、本地 Ollama 等 OpenAI 兼容端点同理。
配置文件也可写 `ai` 段（`base_url`/`model`/`timeout`/`max_tokens`；
`api_key` 不建议写进会提交仓库的配置文件）。

可复现记录：2026-12-24 用天翼云 TeleAI MaaS
`Xing4.0-29B-A4B` 对 `examples/case-missing` 真实调用一次，
输入 411 token、输出 352 token，完整输出见
[examples/sample-explain.md](examples/sample-explain.md)。
注：Xing 系列默认深度思考会把输出额度耗在思考过程上，
TeleAI 端点默认发送 `chat_template_kwargs.enable_thinking=false`
关思考（配置文件 `ai.disable_thinking` 可覆盖）；其他端点默认不发送。
**降级原则**：explain 是可选增强，永远不改变门禁结论——
检查的退出码只由 9 条规则决定。`check --explain` 时 AI 调用
失败（无 key/断网/模型报错）只在 stderr 警告，离线报告照常
产出，退出码仍为门禁结论（0/1），CI 红绿灯不受 AI 层影响；
检查无问题时不调用模型、不索要 key。只有单独运行 `explain`
子命令（其唯一目的就是生成建议）失败时退出码才为 2。
启用只需设置 `EPRJ3_AI_API_KEY` 一个环境变量，删除该变量即
完全回到纯离线模式。

## 测试案例与预期结果

`examples/` 下四个自造最小工程（详见 [examples/README.md](examples/README.md)）：

| 案例 | 命令 | 预期 |
|---|---|---|
| case-pass | `python -m eprj3_ci_gate examples/case-pass` | ✅ 通过，退出码 0 |
| case-mismatch | `python -m eprj3_ci_gate examples/case-mismatch` | ❌ R2/R3 位号不一致，退出码 1 |
| case-missing | `python -m eprj3_ci_gate examples/case-missing` | ❌ X1 缺封装（错误）+ 缺编号警告，退出码 1 |
| case-missing + 配置 | 同上加 `--config examples/case-missing/config.json` | ✅ 通过（警告 3），退出码 0 |
| case-bom-stale | `python -m eprj3_ci_gate examples/case-bom-stale` | ❌ BOM 过期 3 条（增/删/改），退出码 1 |
| AI 解释层 dry-run | `python -m eprj3_ci_gate explain examples/case-missing --dry-run` | 打印完整 prompt 不联网，退出码 1 |
| AI 解释层真实调用 | 配 key 后 `python -m eprj3_ci_gate explain examples/case-missing` | 中文修复建议，见 examples/sample-explain.md |

单元测试（共 126 个，含审计修复反例）：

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
| BOM 生成与过期校验 | case-pass 带 bom.csv 通过、case-bom-stale 报红 | ✅ v0.2 |
| HTML 报告与 init 默认配置 | --format html 单文件报告、init 生成可用配置 | ✅ v0.3 |
| 真实工程走查 | 官方 H610 样本 1060 位号走查文档 | ✅ v0.3 |
| AI 解释层（可选，默认关闭） | explain 子命令 + dry-run + TeleAI 真实调用记录 | ✅ v0.4 |
| 门禁防绕过（坏行/整侧缺失/删 BOM/重复位号/DNP） | tests/test_v05_hardening.py 反例测试 | ✅ v0.5 |
| 属性来源隔离/豁免与组值判定/header 校验 | tests/test_v06_hardening.py 反例测试 | ✅ v0.6 |
| 模板加载配置/ticket 与 id 严格校验/工程索引校验 | tests/test_v07_hardening.py 反例测试 | ✅ v0.7 |
| 跨侧器件属性比对 | tests/test_v08_cross_side.py 反例测试 + H610 实测零命中 | ✅ v0.8 |
| 配置防降级/BOM DNP 严格取值 | tests/test_v09_hardening.py 反例测试 + 模拟使用者仓库验证三种情形 | ✅ v0.9 |
| 模板必然触发/BOM 原始行号 | tests/test_v10_hardening.py 反例测试 | ✅ v0.10 |
| 演示视频 | 不露脸录屏，展示三案例与异常处理 | ⏳ 提交前 |

## 开发计划

- v0.1：解析层 + 5 条规则 + CLI + 报告 + Action 模板 + 3 案例。
- v0.2：BOM 生成与过期校验（`bom_stale` 规则）、第 4 个案例。
- v0.3：HTML 报告、`init` 默认配置、真实工程走查
  （[docs/real-project-walkthrough.md](docs/real-project-walkthrough.md)）。
- v0.4：可选 AI 解释层（`explain` 子命令 / `--explain`，
  默认关闭，OpenAI 兼容端点，TeleAI 真实调用记录）。
- v0.5：门禁防绕过——严格解析、整侧缺失与删 BOM
  拦截、重复位号同 Device 漏检修复、DNP 逐位号可比性、
  CI 模板子目录触发与版本固定、本仓库测试工作流。
- v0.6：DEVICE 属性按来源隔离、Convert to PCB 豁免
  改全部单元判定、多单元组值核对、header 结构校验、
  CI 精确断言退出码并补测 Python 3.9。
- v0.7：CI 模板真正加载 gate-config.json；ticket/id
  关键字段严格校验；require_project_index 工程索引校验。
- v0.8：跨侧器件属性比对（封装/编号/器件值，
  只比两侧都提供的语义字段，默认 warning 可关）。
- v0.9：CI 模板 REQUIRE_CONFIG 防删配置降级；
  BOM DNP 列未知值报行号拦截。
- v0.10：CI 模板取消 paths 过滤防自定义文件名
  静默不触发；BOM 报错改原始物理行号。
- v0.10.1（当前）：审计修复——HTML 报告无 BOM 行数、
  --explain 降级不改退出码、配置未知键报错、
  bom --require-project-index 生效。
- 提交前：演示视频。

## Roadmap

- 近期：PR 评论报告（把 Markdown 报告贴到 PR 评论区）；
  演示视频按 v0.10 重录（9 规则 + 三种报告 + explain + Action）。
- 中期：装配变体（variant）文件解析；更多真实工程样本回归；
  规则插件化接口评估。
- 长期：与嘉立创 EDA 官方生态对接（扩展/插件形态评估），
  保持离线、零依赖、一条命令可复现的定位不变。

## 限制说明

- 只读检查，不修改工程文件；不做 DRC、不做语义 Diff。
- 装配变体（variant）文件暂未解析。
- BOM 封装列优先用器件的 `Supplier Footprint` 属性（真实工程中
  是 0603、SOT-23 等封装名）；器件没有该属性时回退输出
  `Footprint` 的 UUID（如实输出，不编造名称）。官方大样本
  1060 个位号中 1004 个有封装名、56 个回退 UUID（多为 CPU、
  连接器、安装孔等结构件）。
- DNP 逐位号比较：PCB 侧器件提供了 Add into BOM 属性才比对
  （明确标 yes 与原理图 no 不一致会报）；PCB 完全无此属性的
  位号跳过，避免误报。
- 重复位号多单元判定依赖 Multi-Part Group 属性或 partId
  ".N" 单元后缀；导出丢失两者时多单元器件可能误报，
  可将 duplicate_designator 降为 warning。

## 许可证

MIT
