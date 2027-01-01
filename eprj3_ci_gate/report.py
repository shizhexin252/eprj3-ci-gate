"""报告渲染：Markdown（人读 / PR 评论）、JSON（机器读）与 HTML（单文件自包含，适合截图与 CI 产物）。"""
from __future__ import annotations

import json

from .rules import RULE_TITLES


def render_json(result, explanation=None) -> str:
    data = result.to_dict()
    if explanation:
        data["ai_explanation"] = explanation
    return json.dumps(data, ensure_ascii=False, indent=2)


def render_markdown(result, explanation=None) -> str:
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
    if stats.get("project_index_error"):
        lines.append(
            "- ⚠️ 工程索引问题（未启用 require_project_index，"
            f"仅提示）：{stats['project_index_error']}")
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
    else:
        lines += ["| 级别 | 规则 | 位号 | 说明 |", "|---|---|---|---|"]
        for issue in result.issues:
            level = "❌ 错误" if issue.level == "error" else "⚠️ 警告"
            title = RULE_TITLES.get(issue.rule, issue.rule)
            lines.append(
                f"| {level} | {title} | {issue.designator} | {issue.message} |"
            )
    if explanation:
        lines += ["", "## AI 修复建议", "", explanation.strip()]
    return "\n".join(lines) + "\n"


def _md_to_html(text) -> str:
    """极简 Markdown 转 HTML（标题/列表/粗体/段落），先转义再转换，
    模型输出里的 HTML 一律按纯文本处理。"""
    import html as _html
    import re

    def inline(s):
        return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)

    out, in_list = [], False
    for raw in text.strip().splitlines():
        line = _html.escape(raw.strip())
        if not line:
            if in_list:
                out.append("</ul>")
                in_list = False
            continue
        heading = re.match(r"^(#{1,4})\s+(.*)$", line)
        item = re.match(r"^(?:[-*]|\d+[.、)])\s+(.*)$", line)
        if heading:
            if in_list:
                out.append("</ul>")
                in_list = False
            level = min(len(heading.group(1)) + 1, 4)
            out.append(f"<h{level}>{inline(heading.group(2))}</h{level}>")
        elif item:
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{inline(item.group(1))}</li>")
        else:
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<p>{inline(line)}</p>")
    if in_list:
        out.append("</ul>")
    return "\n".join(out)


def render_html(result, explanation=None) -> str:
    """单文件自包含 HTML 报告：内嵌 CSS、无外部资源，
    适合浏览器打开、截图或作为 CI 产物（artifact）保存。"""
    import collections
    import html as _html

    esc = _html.escape
    stats = result.stats
    passed = result.passed
    by_rule = collections.Counter(i.rule for i in result.issues)
    rule_rows = "".join(
        "<tr><td>{}</td><td><code>{}</code></td><td>{}</td></tr>".format(
            esc(RULE_TITLES.get(rule, rule)), esc(rule), count)
        for rule, count in sorted(by_rule.items())
    ) or '<tr><td colspan="3">无问题，全部规则通过</td></tr>'
    issue_rows = "".join(
        '<tr class="{}"><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>'.format(
            esc(i.level),
            "❌ 错误" if i.level == "error" else "⚠️ 警告",
            esc(RULE_TITLES.get(i.rule, i.rule)),
            esc(i.designator),
            esc(i.message),
        )
        for i in result.issues
    ) or '<tr><td colspan="4">未发现问题。</td></tr>'
    bom_line = ""
    if stats.get("bom_file"):
        bom_line = ("<li>BOM：已校验 {}（工程生成 {} 行）</li>".format(
            esc(str(stats["bom_file"])), stats.get("bom_rows", 0)))
    elif stats.get("bom_rows") is not None:
        bom_line = ("<li>BOM：工程可生成 {} 行（未发现已提交 bom.csv，"
                    "跳过过期校验）</li>".format(stats.get("bom_rows", 0)))
    explain_block = ""
    if explanation:
        explain_block = "<h2>AI 修复建议</h2>\n" + _md_to_html(explanation)
    dnp_line = ""
    if result.dnp_designators:
        dnp_line = "<li>DNP（不装配）位号（{} 个）：{}</li>".format(
            len(result.dnp_designators),
            esc(", ".join(result.dnp_designators)))
    return """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>eprj3 CI 门禁报告：{name}</title>
<style>
body{{font-family:-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;
margin:2rem auto;max-width:960px;padding:0 1rem;color:#1f2328}}
.banner{{border-radius:8px;padding:1rem 1.25rem;font-size:1.25rem;
font-weight:600}}
.pass{{background:#dafbe1;border:1px solid #2da44e}}
.fail{{background:#ffebe9;border:1px solid #cf222e}}
table{{border-collapse:collapse;width:100%;margin:1rem 0}}
th,td{{border:1px solid #d0d7de;padding:.45rem .6rem;text-align:left;
font-size:.92rem}}
th{{background:#f6f8fa}}
tr.error td:first-child{{color:#cf222e;font-weight:600}}
tr.warning td:first-child{{color:#9a6700;font-weight:600}}
code{{background:#eff1f3;padding:.1rem .3rem;border-radius:4px}}
footer{{color:#656d76;font-size:.85rem;margin-top:2rem}}
</style>
</head>
<body>
<h1>eprj3 CI 门禁报告：{name}</h1>
<div class="banner {cls}">{verdict}（错误 {nerr}，警告 {nwarn}）</div>
<h2>工程概览</h2>
<ul>
<li>原理图：{sch_files} 页，{sch_des} 个位号</li>
<li>PCB：{pcb_files} 个文件，{pcb_des} 个位号</li>
{bom_line}
{dnp_line}
</ul>
<h2>规则分组</h2>
<table><tr><th>规则</th><th>标识</th><th>问题数</th></tr>{rule_rows}</table>
<h2>问题清单</h2>
<table><tr><th>级别</th><th>规则</th><th>位号</th><th>说明</th></tr>
{issue_rows}</table>
{explain_block}
<footer>由 eprj3-ci-gate 生成 · 离线检查，不修改工程文件</footer>
</body>
</html>
""".format(
        name=esc(result.project_name),
        cls="pass" if passed else "fail",
        verdict="✅ 通过" if passed else "❌ 未通过",
        nerr=len(result.errors), nwarn=len(result.warnings),
        sch_files=stats.get("sch_files", 0),
        sch_des=stats.get("sch_designators", 0),
        pcb_files=stats.get("pcb_files", 0),
        pcb_des=stats.get("pcb_designators", 0),
        bom_line=bom_line, dnp_line=dnp_line,
        rule_rows=rule_rows, issue_rows=issue_rows,
        explain_block=explain_block,
    )
