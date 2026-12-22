"""报告渲染：Markdown（人读 / PR 评论）与 JSON（机器读）。"""
from __future__ import annotations

import json

from .rules import RULE_TITLES


def render_json(result) -> str:
    return json.dumps(result.to_dict(), ensure_ascii=False, indent=2)


def render_markdown(result) -> str:
    stats = result.stats
    lines = [
        f"# eprj3 CI 门禁报告：{result.project_name}",
        "",
        f"- 结果：{'✅ 通过' if result.passed else '❌ 未通过'}"
        f"（错误 {len(result.errors)}，警告 {len(result.warnings)}）",
        f"- 原理图：{stats.get('sch_files', 0)} 页，"
        f"{stats.get('sch_designators', 0)} 个位号；"
        f"PCB：{stats.get('pcb_files', 0)} 个文件，"
        f"{stats.get('pcb_designators', 0)} 个位号",
    ]
    if stats.get("bom_file"):
        lines.append(
            f"- BOM：已校验 {stats['bom_file']}"
            f"（工程生成 {stats.get('bom_rows', 0)} 行）"
        )
    if result.dnp_designators:
        lines.append(
            "- DNP（不装配）位号：" + ", ".join(result.dnp_designators)
        )
    lines.append("")
    if not result.issues:
        lines.append("未发现问题。")
        return "\n".join(lines) + "\n"
    lines += ["| 级别 | 规则 | 位号 | 说明 |", "|---|---|---|---|"]
    for issue in result.issues:
        level = "❌ 错误" if issue.level == "error" else "⚠️ 警告"
        title = RULE_TITLES.get(issue.rule, issue.rule)
        lines.append(
            f"| {level} | {title} | {issue.designator} | {issue.message} |"
        )
    return "\n".join(lines) + "\n"
