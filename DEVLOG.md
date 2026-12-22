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
