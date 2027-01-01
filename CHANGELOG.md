# 更新日志

## v0.10.1（2027-01-01）
- 审计修复：HTML 报告无已提交 BOM 时行数不再输出字面量 {}，
  examples/sample-report.html 已重生。
- `check --explain` 失败只警告、不改门禁退出码（降级原则）；
  检查无问题时不调用模型、不索要 key。
- 配置未知顶层键报错并列出可用键，不再静默忽略拼写错误。
- `bom --require-project-index` 真正生效（此前是死开关）。
- 文档对齐（模板不设 paths 过滤、配置示例补 cross_side_attrs、
  DEVLOG 顺序理顺）；单元测试 126 个。

## v0.10（2026-12-26）
- CI 模板取消 `paths` 路径过滤：自定义 `CONFIG_FILE`/`bom_path`
  文件名改动也能必然触发门禁，模板用 concurrency 减噪。
- BOM 报错改原始 CSV 物理行号（`csv.reader.line_num`），空行不再
  让行号偏移，重复位号报两处行号。
- 单元测试 120 个。

## v0.9（2026-12-26）
- CI 模板新增 `REQUIRE_CONFIG` 开关，删配置文件不能降级门禁。
- 已提交 BOM 的 DNP 列严格取值，未知值报 CSV 行号拦截。
- 模拟使用者仓库验证配置缺失/损坏/BOM DNP 拼错三种情形。

## v0.8（2026-12-26）
- 新增 `cross_side_attr_mismatch` 规则：同位号两侧封装/嘉立创
  编号/制造商型号/器件值明确不一致时报警告，只比两侧都提供的
  字段；H610 样本 1060 位号零命中。

## v0.7（2026-12-26）
- CI 模板真正加载工程目录 `gate-config.json` 并打印实际路径。
- ticket/id 关键字段严格校验（H610 31 万行实测）。
- `require_project_index` 工程索引校验（CI 模板启用）。

## v0.6（2026-12-25）
- 原理图/PCB DEVICE 属性按来源隔离，互不掩盖。
- Convert to PCB=no 豁免改全部单元判定；多单元组值核对。
- header 结构校验；CI 精确断言退出码并补测 Python 3.9。

## v0.5（2026-12-25）
- 严格解析：格式错误行退出码 2 并报文件与行号。
- `require_both_sides` 默认开；`require_bom` 防删 BOM 绕过。
- 重复位号同 Device 漏检修复；DNP 逐位号比对。
- CI 模板子目录触发、工具版本固定 tag；本仓库测试工作流上线。

## v0.4（2026-12-24）
- 可选 AI 解释层：`explain` 子命令 / `check --explain`，默认
  关闭，OpenAI 兼容端点，`--dry-run` 可复现 prompt；
  TeleAI Xing4.0-29B-A4B 真实调用记录见 examples/sample-explain.md。

## v0.3（2026-12-24）
- HTML 单文件报告；`init` 生成默认配置；
  官方 H610 样本真实工程走查（1060 位号）。

## v0.2（2026-12-23）
- BOM 生成（`bom` 子命令）与过期校验（`bom_stale` 规则）。

## v0.1（2026-12-22）
- `.eprj3` 离线解析层（多文档/两层属性/ticket 去重/删除记录）。
- 5 条一致性规则、Markdown/JSON 报告、退出码 0/1/2、
  GitHub Action 模板、3 个示例案例。
