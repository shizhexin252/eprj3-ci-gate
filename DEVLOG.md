# 开发日志
## 2026-12-22 · v0.1 首版

- 立项：嘉立创 EDA AI 工具生态热身赛「工具生态」赛道，
  选题 eprj3 工程 CI 门禁（原理图/PCB/BOM 一致性提交门禁）。
- 技术探针（立项前）：用官方样本工程验证 .eprj3 可纯脚本离线解析——
  多文档内嵌（DOCHEAD 切分）、ATTR parentId 关联、实例+DEVICE
  两层属性合并、ticket 日志去重与空 body 删除。样本 1060 个位号
  原理图/PCB 完全一致，人工改位号可准确检出差异。
- v0.1 实现（Python 标准库，零依赖）：
  - 解析层 `eprj3_ci_gate/parser.py`
  - 5 条检查规则 `rules.py`：位号双向差异、重复位号、缺封装、
    缺嘉立创编号（警告）、DNP 一致性
  - CLI `python -m eprj3_ci_gate`，Markdown/JSON 报告，
    退出码 0/1/2，JSON 配置文件调规则级别与豁免
  - GitHub Action 模板 + 本仓库 CI（跑单元测试与三案例）
  - 自造 3 个最小案例工程：case-pass / case-mismatch / case-missing
  - 单元测试 11 个，全部离线可跑
- 验证：三案例退出码与预期一致；官方大样本工程（34 页原理图、
  1060 位号）本地复跑：通过，64 条缺编号警告、27 个 DNP，
  与探针数字一致（样本不随仓库分发）。
- 下一步 v0.2：BOM 生成与过期校验、封装名解析。

## 2026-12-22 · v0.2 BOM 生成与过期校验

- 新增 `eprj3_ci_gate/bom.py`：由原理图生成标准 BOM（CSV，
  位号/数量/器件值/名称/封装/嘉立创编号/DNP），按
  值+封装+编号+DNP 聚合、位号自然序（R2 < R10）。
- 封装名解析结论：器件 `Supplier Footprint` 属性即封装名
  （0603、SOT-23 等），优先使用；没有时回退 `Footprint` UUID
  如实输出，不编造名称。
- 新增规则 `bom_stale`（默认错误，可配置级别）：检查时自动
  比对工程目录 `bom.csv`（或 `--bom` / 配置 `bom_path`），
  位号新增/删除、字段变更、数量不符逐条报红；无 BOM 文件跳过。
  比对容忍 CRLF、末尾空行、列序不同，表头无法识别时明确报错。
- CLI 新增 `bom` 子命令生成 BOM、`check` 显式子命令；
  无子命令保持 v0.1 检查行为，退出码语义不变。
- 案例：case-pass 补一致的 bom.csv；新增 case-bom-stale
  （增/删/改三类差异，退出码 1，重新生成 BOM 后通过）。
- 单元测试增至 28 个（BOM 聚合、DNP 分组、过期三类差异、
  CRLF/列序容忍、无 BOM 跳过、CLI 子命令）。
- 大样本验证（官方 H610，本地复跑，样本不分发）：生成 BOM
  175 行、数量合计 1060、DNP 27 个、无嘉立创编号 64 个，
  与探针数字一致；1004 个位号有封装名、56 个回退 UUID；
  用生成 BOM 回校验通过（警告 64）。
- 下一步：演示视频、真实工程走查；可选 AI 解释层（默认关闭）。

## 2026-12-24 · v0.3 HTML 报告、init 与真实工程走查

- 报名审核通过后继续开发。
- 新增 HTML 报告（`--format html`）：单文件自包含（内嵌 CSS、
  无外部资源、无脚本），中文界面，含通过/失败横幅、工程概览、
  规则分组计数、问题清单、BOM 摘要与 DNP 清单；全部文本转义。
  示例输出 `examples/sample-report.html`（case-mismatch）。
- 新增 `init` 子命令生成默认配置文件（全部规则默认级别、
  常见结构件豁免前缀 MH/TP；不写 bom_path，避免相对路径误报）；
  已存在时拒绝覆盖，`--force` 覆盖。
- 新增真实工程走查 `docs/real-project-walkthrough.md`：官方
  H610 样本（34 页、1060 位号、约 6 秒、64 条缺编号警告、
  27 DNP、BOM 175 行）完整命令与解读，含警告豁免处理方法；
  样本文件不随仓库分发。
- 单元测试增至 34 个（HTML 通过/失败/转义/CLI、init 生成与
  覆盖保护）；四案例退出码回归无变化（0/1/1/1，带配置 0）。
- 下一步：演示视频（提交前）；可选 AI 解释层（默认关闭）。

## 2026-12-24 · v0.4 可选 AI 解释层

- 新增 `eprj3_ci_gate/explain.py` 与 `explain` 子命令：把检查结果
  （工程概览+问题分组+明细，上限 100 条）组装成中文 prompt，
  调用 OpenAI 兼容 chat completions，输出总评+按严重程度排序的
  修复方法+优先级清单。只用标准库 urllib，零新依赖。
- 默认关闭：不配置 `EPRJ3_AI_API_KEY` 时不联网，离线行为与
  v0.3 完全一致；检查无问题时不调用模型。`--dry-run` 只打印
  prompt，无 key 可复现。`check --explain` 可把建议并入
  Markdown/HTML/JSON 报告（HTML 含极简 Markdown 渲染+转义）。
- 配置：环境变量 EPRJ3_AI_API_KEY/BASE_URL/MODEL，或配置文件
  `ai` 段；默认天翼云 TeleAI MaaS + Xing4.0-29B-A4B，
  换 DeepSeek/通义等只改环境变量。key 只走 Authorization 头，
  不进日志/报告；无 key/网络/接口错误中文报错、退出码 2。
- 实测发现 Xing 系列默认深度思考会把输出额度耗在思考过程上
  （1500 token 截断）；TeleAI 端点默认发送
  `chat_template_kwargs.enable_thinking=false` 关思考，
  其他端点不发送（`ai.disable_thinking` 可覆盖）。
- 真实验证：2026-12-24 TeleAI Xing4.0-29B-A4B 对
  case-missing 调用成功（输入 411、输出 352、合计 763 token），
  输出存 `examples/sample-explain.md` 作可复现记录（无 key）。
- 单元测试增至 53 个（prompt 组装、mock 成功/HTTP 错误/网络错误/
  坏 JSON/空内容、无 key 退出码 2、dry-run、报告并入、关思考
  参数）；四案例退出码回归无变化。
- 下一步：演示视频（提交前录制），然后正式提交。

## 2026-12-25 · v0.5 门禁防绕过（审查问题修复）

- 严格解析：格式错误记录行默认退出码 2 并报告文件与行号，
  `--allow-skipped-lines` / 配置 `allow_skipped_lines` 可放宽。
- 整侧缺失：`require_both_sides` 默认开，新规则 `missing_side`；
  单侧工程可关。删 BOM 拦截：`require_bom`（默认关，CI 模板
  启用）+ 新规则 `bom_required`。CLI 开关覆盖配置。
- 重复位号：同 Device 独立实例也报；多单元器件凭
  Multi-Part Group 属性或 partId ".N" 后缀放行（H610 样本
  CPU1/PCH1/DIMM 实测信号）；PCB 多封装实例一律报。
- DNP 改逐位号可比性：PCB 提供 Add into BOM 属性才比对，
  明确 yes vs 原理图 no 不再漏报，无属性位号跳过防误报。
- CI 模板：触发路径覆盖子目录 sch/pcb/bom/配置，clone 固定
  tag v0.5.0，默认 --require-bom；新增本仓库
  .github/workflows/tests.yml（Python 3.10/3.12 矩阵）。
- 单元测试增至 67 个（新增 test_v05_hardening.py 14 个反例）；
  四案例退出码回归无变化，H610 样本复跑无回归。

## 2026-12-25 · v0.6 属性来源隔离（审查问题修复）

- DEVICE 默认属性按来源分开保存（sch_devices/pcb_devices），
  merged_attrs 只读器件所在侧，BOM 以原理图为准；旧 devices
  字段保留为原理图侧别名。PCB 侧属性不再掩盖原理图缺封装
  或 BOM 变更。
- Convert to PCB=no 豁免改全部单元判定（any 改 all）；
  多单元判定核对 Multi-Part Group 非空组值一致（全空或仅
  一个非空不误报，兼容 H610 空值），不同组同位号报错。
- 严格解析补 header 结构校验：header 非对象或 type 非空
  字符串不合规时走文件+行号、退出码 2 路径，不再抛
  AttributeError。
- CI 工作流示例改精确断言退出码 1，矩阵补 Python 3.9；
  CI 模板 clone 固定 tag 更新为 v0.6.0。
- 单元测试增至 78 个（新增 test_v06_hardening.py 11 个反例）；
  四案例退出码回归无变化，H610 样本复跑无回归
  （1060/1060 位号、64 警告、27 DNP、BOM 175 行）。

## 2026-12-26 · v0.7 配置加载与索引校验（审查问题修复）

- CI 模板新增 CONFIG_FILE（默认工程目录下 gate-config.json，
  相对 PROJECT_DIR）：存在则传 --config 并打印实际路径，
  不存在打印警告按默认规则继续，存在但损坏红灯；此前触发
  路径含配置文件但命令没传 --config，配置被静默忽略。
- 严格解析补关键字段：非 DOCHEAD 记录 ticket 必须是非负
  JSON 整数、id 必须非空字符串，坏行走文件+行号退出码 2
  （--allow-skipped-lines 可放宽）。H610 真实工程 313,529
  行实测仅 DOCHEAD 缺 id/部分缺 ticket，故 DOCHEAD 只豁免
  缺失、存在但非法仍算坏；数字字符串 ticket 算坏。
- 新增 require_project_index（默认关保兼容，init 默认配置
  写入 false，CI 模板传 --require-project-index 启用）：
  顶层无 .eprj3 索引、任一索引读取失败/JSON 损坏/非对象
  即退出码 2 并报告路径与原因；未启用时索引问题记入报告
  统计可见，不再静默忽略。
- 单元测试增至 90 个（新增 test_v07_hardening.py 12 个
  反例）；四案例退出码回归无变化，H610 样本复跑无回归
  （1060/1060 位号、64 警告、27 DNP、BOM 175 行）。
  CI 模板 clone 固定 tag 更新为 v0.7.0。

## 2026-12-26 · v0.8 跨侧器件属性比对

- 新规则 cross_side_attr_mismatch（默认开启、warning；
  配置 cross_side_attrs / CLI --no-cross-side-attrs 关闭，
  级别可升 error）：同位号两侧都明确提供 Supplier
  Footprint（封装）/ Supplier Part（嘉立创编号）/
  Manufacturer Part（制造商型号）/ Value（器件值）且
  归一化（空白折叠、全角转半角、大小写不敏感）后不同
  才报，一侧缺失不报；Convert to PCB=no 豁免，多单元
  按位号聚合每字段一条。
- Footprint UUID 不作判据：H610 实测 56 个位号两侧 UUID
  不同（PCB 侧带 _eNNNN 实例后缀的派生副本），其中 46 个
  Supplier Footprint 相同、10 个一侧无封装名；UUID 不同
  不等于封装不同。无 Supplier Footprint 时两侧 Footprint
  都是名称形态才比名称，UUID vs 名称不可比不报。
- H610 实测：四字段两侧都有值的位号分别为 1004/996/
  995/1054，差异均为 0；开启新规则复跑警告仍 64 条
  （跨侧零命中），1060/1060 位号、27 DNP、BOM 175 行
  无回归。故默认开启但只 warning，误报风险低又不阻断。
- 单元测试增至 102 个（新增 test_v08_cross_side.py 12 个
  反例）；四案例退出码回归无变化。CI 模板 clone 固定
  tag 更新为 v0.8.0。

## 2026-12-26 · v0.9 配置防降级与 BOM DNP 严格取值

- CI 模板新增 `REQUIRE_CONFIG`（默认 "false" 保兼容）：设为
  true/1/yes（大小写不敏感）后 gate-config.json 缺失直接
  `::error::` 红灯退出，删配置的 PR 不能降级为默认规则通过；
  空值/其他值按 false 警告继续。工具侧不加 `--require-config`：
  显式 `--config` 指向缺失文件本就 ParseError 退出码 2，
  开关只需决定模板传不传 --config，模板层即可闭环。
- BOM DNP 列严格取值：真值 dnp/yes/y/true/1/是/不装配/不焊，
  假值 no/n/false/0/否/装配，空=装配（生成 BOM 只写 DNP/空）；
  未知值（如 DNPP、yse、t/f、待定）抛 ParseError 带 CSV 行号，
  经既有机制以 bom_stale error 拦截（与表头/数量/重复位号
  等 BOM 格式错误一致，退出码 1），不再静默当装配。
- 模拟使用者仓库验证（本地等价模拟模板 run 块 shell 逻辑，
  工程放子目录 hardware/my-board，工具以本地源码代替 clone）：
  配置缺失+REQUIRE_CONFIG=false → 警告后通过退出 0；
  =true 与 =TRUE → ::error:: 退出 1；空值 → 警告退出 0；
  配置 JSON 损坏 → 退出 2 报解析错误；BOM DNP 拼错 DNPP →
  bom_stale 错误退出 1。三种情形均符合预期（模拟仓库未入库）。
- 新增 tests/test_v09_hardening.py 反例测试。

## 2026-12-26 · v0.10 模板必然触发与 BOM 原始行号

- CI 模板取消 `on.push/pull_request` 的 `paths` 过滤：
  `CONFIG_FILE` 与配置 `bom_path` 可自定义文件名，白名单
  兜不住任意命名，只改自定义文件时门禁静默不运行。取舍：
  漏跑是门禁失效，多跑只是秒级记录（输入未变的提交本来
  就绿）；通配兜底（**/*.csv 等）兜不住改扩展名且误触发
  面大，不采用。模板加防回退注释 + `concurrency`
  cancel-in-progress 减噪。已采用配置文件的仓库仍应把
  `REQUIRE_CONFIG` 设为 "true"（默认 "false"）。
- BOM 解析改用 `csv.reader.line_num`：删「先滤空行再
  enumerate 编号」，逐条记录记原始物理行号（多行字段指向
  记录结束行），空行在记录级跳过。表头前/行间/尾部空行
  不再偏移 DNP 未知值、列数、数量、位号为空等报错行号；
  重复位号升级为报两处行号；引号内嵌换行（含空行）字段
  不再被预过滤砍坏。行号口径由「数据行序号」变「物理
  行号」，与编辑器一致。
- 单元测试增至 120 个（新增 test_v10_hardening.py 12 个
  反例）；四案例退出码回归无变化，H610 样本复跑无回归
  （1060/1060 位号、0 错误 64 警告、27 DNP）。
  CI 模板 clone 固定 tag 更新为 v0.10.0。

## 2027-01-01 · v0.10.1 审计修复

- HTML 报告无已提交 BOM 时行数输出字面量 {}（字符串拼接
  优先级 bug，format 只作用于后半段），修复并重生
  examples/sample-report.html，补断言行内含数字。
- check --explain 失败不再改写门禁退出码（只 stderr 警告，
  与 README 降级原则对齐）；检查无问题时不调用模型、
  不索要 key。explain 子命令单独失败仍退出码 2。
- 配置未知顶层键抛 ParseError 并列出可用键，拼写错误
  不再静默失效。
- bom --require-project-index 传入 load_project，不再是死开关。
- 文档对齐：README 模板不设 paths 过滤旧措辞、配置示例补
  cross_side_attrs、单元测试数；cli docstring 补 html；
  sample-explain 复现命令补全；本日志按 v0.1→v0.10 理顺。
- 单元测试增至 126 个（新增 test_v101_audit_fixes.py 6 个反例）。
