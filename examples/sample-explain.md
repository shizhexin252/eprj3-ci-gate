# AI 修复建议示例（真实调用记录）

> 可复现记录：2026-12-24 用本工具 `explain` 子命令对
> `examples/case-missing` 的真实调用输出，未做人工改写（仅加本说明头）。
> 厂商：天翼云 TeleAI MaaS；模型：Xing4.0-29B-A4B；
> 接口：POST https://api-maas.teleai.com.cn/v1/chat/completions（OpenAI 兼容）；
> 复现命令：`EPRJ3_AI_API_KEY=<你的key> python -m eprj3_ci_gate explain examples/case-missing`
> 无 key 时可用 `--dry-run` 查看将要发送的完整 prompt。

# AI 修复建议：case-missing

- 检查结果：❌ 未通过（错误 1，警告 2）
- 模型：Xing4.0-29B-A4B（OpenAI 兼容接口 https://api-maas.teleai.com.cn/v1）
- token 用量：输入 411，输出 352，合计 763

## 总评

该工程当前**不能直接下单打样**，最大风险是位号X1缺少封装导致无法生成PCB文件，同时U1和X1均缺少嘉立创C编号，SMT下单时会触发人工匹配流程。

## 修复方法

**1. 补全X1的封装（最高优先级，阻塞PCB生成）**
- 在嘉立创EDA专业版原理图中，右键X1→属性→Footprint，选择对应封装的焊盘文件（如0805、0603等），保存后重新检查原理图，确认Footprint字段非空且与PCB一致。
- 验证：原理图检查报告中"缺封装"条目消失，PCB文件可正常导出。

**2. 为U1和X1补充嘉立创C编号（高优先级）**
- 嘉立创EDA专业版中，对U1和X1分别进入属性→Supplier Part，填写嘉立创商城C编号（格式如LCSC C:xxx）。
- 验证：检查报告中"缺嘉立创编号"两条警告均消除，BOM中Supplier Part字段正确填充。

**3. 确认DNP位号无需处理**
- D1标注为DNP（不装配），属正常设计预留，无需修改。

## 优先级清单

- **必须立即修复**：补X1封装 → 为U1、X1填C编号（缺一不可，否则仍无法下单）
- **可后续优化**：若X1同时缺封装和编号，先补封装再补编号，顺序不可颠倒
