"""命令行入口。

用法：
  python -m eprj3_ci_gate <工程目录> [--format markdown|json|html]
      [--config 配置文件] [--bom 已提交BOM路径] [--output 报告文件]
  python -m eprj3_ci_gate check <工程目录> [同上]   # 显式检查子命令
  python -m eprj3_ci_gate bom <工程目录> [-o bom.csv]  # 生成标准 BOM
  python -m eprj3_ci_gate init [配置文件路径]          # 生成默认配置
  python -m eprj3_ci_gate explain <工程目录> [--dry-run]  # AI 修复建议
  python -m eprj3_ci_gate <工程目录> --explain        # 报告附 AI 建议

无子命令时保持 v0.1 检查行为。检查时若工程目录存在 bom.csv
（或 --bom / 配置 bom_path 指定），自动做 BOM 过期校验。
AI 解释层默认关闭：仅 explain 子命令或 --explain 时才调用模型，
需环境变量 EPRJ3_AI_API_KEY（可选 EPRJ3_AI_BASE_URL/EPRJ3_AI_MODEL）；
--dry-run 只打印 prompt 不调用，无 key 也可复现。
退出码：0 通过（可有警告）/ 1 有错误级问题 / 2 用法或解析错误；
explain 子命令单独调用失败（无 key/网络/接口错误）退出码 2，
check --explain 失败只警告、不改变门禁退出码（降级原则）；
检查无问题时不调用模型、不索要 key。
"""
from __future__ import annotations

import argparse
import sys

from .bom import generate_bom_csv
from .config import load_config, render_default_config
from .explain import (ExplainError, explain_result, render_dry_run,
                      render_explain_markdown, resolve_ai_config)
from .parser import ParseError, load_project
from .report import render_html, render_json, render_markdown
from .rules import run_checks


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="eprj3-ci-gate",
        description="嘉立创 EDA .eprj3 工程 CI 门禁："
                    "原理图/PCB/BOM 一致性自动检查",
    )
    parser.add_argument("project", help=".eprj3 工程目录路径")
    parser.add_argument(
        "--format", choices=("markdown", "json", "html"),
        default="markdown",
        help="报告格式（默认 markdown；html 为单文件自包含报告）",
    )
    parser.add_argument("--config", help="JSON 配置文件路径（规则开关/级别/豁免）")
    parser.add_argument(
        "--bom", help="已提交 BOM 的 CSV 路径（默认工程目录下 bom.csv，"
                      "不存在则跳过过期校验）",
    )
    parser.add_argument("--output", help="把报告写到文件而不是标准输出")
    parser.add_argument(
        "--explain", action="store_true",
        help="报告附带 AI 修复建议（需 EPRJ3_AI_API_KEY，默认关闭）")
    parser.add_argument("--ai-model", help="AI 模型名（覆盖 EPRJ3_AI_MODEL）")
    parser.add_argument(
        "--ai-base-url",
        help="AI 接口 base_url（覆盖 EPRJ3_AI_BASE_URL，OpenAI 兼容）")
    parser.add_argument(
        "--require-bom", action=argparse.BooleanOptionalAction,
        default=None,
        help="要求 BOM 文件必须存在（覆盖配置 require_bom）")
    parser.add_argument(
        "--require-both-sides", action=argparse.BooleanOptionalAction,
        default=None,
        help="要求原理图与 PCB 两侧都存在（默认开，"
             "--no-require-both-sides 放宽单侧工程）")
    parser.add_argument(
        "--allow-skipped-lines", action=argparse.BooleanOptionalAction,
        default=None,
        help="放宽格式错误记录行（默认严格，坏行退出码 2）")
    parser.add_argument(
        "--require-project-index",
        action=argparse.BooleanOptionalAction, default=None,
        help="要求 .eprj3 工程索引存在且完好（覆盖配置 "
             "require_project_index，CI 模板默认启用）")
    parser.add_argument(
        "--cross-side-attrs", action=argparse.BooleanOptionalAction,
        default=None,
        help="跨侧器件属性比对（默认开 warning，"
             "--no-cross-side-attrs 关闭）")
    return parser


def _apply_gate_flags(config, args):
    """CLI 门禁开关覆盖配置（None 表示未指定）。"""
    config = dict(config)
    for key in ("require_bom", "require_both_sides",
                "allow_skipped_lines", "require_project_index",
                "cross_side_attrs"):
        value = getattr(args, key, None)
        if value is not None:
            config[key] = value
    return config


def build_bom_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="eprj3-ci-gate bom",
        description="由 .eprj3 工程原理图生成标准 BOM（CSV）",
    )
    parser.add_argument("project", help=".eprj3 工程目录路径")
    parser.add_argument(
        "-o", "--output",
        help="BOM 写到文件（如 工程目录/bom.csv）；缺省输出到标准输出",
    )
    parser.add_argument(
        "--allow-skipped-lines", action="store_true",
        help="放宽格式错误记录行（默认严格，坏行退出码 2）")
    parser.add_argument(
        "--require-project-index",
        action=argparse.BooleanOptionalAction, default=None,
        help="要求 .eprj3 工程索引存在且完好（覆盖配置 "
             "require_project_index，CI 模板默认启用）")
    return parser


def _write_output(text, path, what="报告") -> bool:
    if not path:
        sys.stdout.write(text)
        return True
    try:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
    except OSError as exc:
        print(f"错误: 无法写入{what} {path}: {exc}", file=sys.stderr)
        return False
    return True


def _run_check(argv) -> int:
    args = build_arg_parser().parse_args(argv)
    try:
        config = _apply_gate_flags(load_config(args.config), args)
        project = load_project(
            args.project,
            allow_skipped_lines=config.get("allow_skipped_lines", False),
            require_project_index=config.get(
                "require_project_index", False))
        result = run_checks(project, config, bom_path=args.bom)
    except ParseError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 2
    explanation = None
    if args.explain and result.issues:
        ai = resolve_ai_config(config, base_url=args.ai_base_url,
                               model=args.ai_model)
        try:
            explanation, _usage = explain_result(result, ai)
        except ExplainError as exc:
            # 降级原则：AI 层是可选增强，失败只警告，
            # 离线报告照常产出，门禁退出码只由规则决定。
            print(f"警告: AI 解释层调用失败，已跳过建议: {exc}",
                  file=sys.stderr)
    text = {"json": render_json, "html": render_html}.get(
        args.format, render_markdown)(result, explanation=explanation)
    if not _write_output(text, args.output):
        return 2
    return 0 if result.passed else 1


def _run_explain(argv) -> int:
    parser = argparse.ArgumentParser(
        prog="eprj3-ci-gate explain",
        description="运行检查并调用 AI 模型生成中文修复建议"
                    "（默认关闭，需 EPRJ3_AI_API_KEY）",
    )
    parser.add_argument("project", help=".eprj3 工程目录路径")
    parser.add_argument("--config", help="JSON 配置文件路径（含可选 ai 段）")
    parser.add_argument("--bom", help="已提交 BOM 的 CSV 路径")
    parser.add_argument(
        "--dry-run", action="store_true",
        help="只打印将要发送的 prompt，不调用接口（无 key 可复现）")
    parser.add_argument("--ai-model", help="AI 模型名（覆盖 EPRJ3_AI_MODEL）")
    parser.add_argument(
        "--ai-base-url",
        help="AI 接口 base_url（覆盖 EPRJ3_AI_BASE_URL，OpenAI 兼容）")
    parser.add_argument("--output", help="把建议写到文件而不是标准输出")
    parser.add_argument(
        "--require-bom", action=argparse.BooleanOptionalAction,
        default=None, help="要求 BOM 文件必须存在")
    parser.add_argument(
        "--require-both-sides", action=argparse.BooleanOptionalAction,
        default=None, help="要求原理图与 PCB 两侧都存在（默认开）")
    parser.add_argument(
        "--allow-skipped-lines", action=argparse.BooleanOptionalAction,
        default=None, help="放宽格式错误记录行（默认严格）")
    parser.add_argument(
        "--cross-side-attrs", action=argparse.BooleanOptionalAction,
        default=None, help="跨侧器件属性比对（默认开 warning）")
    args = parser.parse_args(argv)
    try:
        config = _apply_gate_flags(load_config(args.config), args)
        project = load_project(
            args.project,
            allow_skipped_lines=config.get("allow_skipped_lines", False),
            require_project_index=config.get(
                "require_project_index", False))
        result = run_checks(project, config, bom_path=args.bom)
    except ParseError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 2
    ai = resolve_ai_config(config, base_url=args.ai_base_url,
                           model=args.ai_model)
    if args.dry_run:
        if not _write_output(render_dry_run(result, ai), args.output, "建议"):
            return 2
        return 0 if result.passed else 1
    if not result.issues:
        text = (f"# AI 修复建议：{result.project_name}\n\n"
                "检查未发现问题，无需 AI 建议（未调用模型，不消耗额度）。\n")
        return 0 if _write_output(text, args.output, "建议") else 2
    try:
        text, usage = explain_result(result, ai)
    except ExplainError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 2
    rendered = render_explain_markdown(result, text, ai, usage)
    if not _write_output(rendered, args.output, "建议"):
        return 2
    return 0 if result.passed else 1


def _run_bom(argv) -> int:
    args = build_bom_arg_parser().parse_args(argv)
    try:
        project = load_project(
            args.project, allow_skipped_lines=args.allow_skipped_lines,
            require_project_index=bool(args.require_project_index))
    except ParseError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 2
    text = generate_bom_csv(project)
    if args.output:
        try:
            with open(args.output, "w", encoding="utf-8", newline="") as fh:
                fh.write(text)
        except OSError as exc:
            print(f"错误: 无法写入 BOM {args.output}: {exc}", file=sys.stderr)
            return 2
        print(f"BOM 已写入 {args.output}", file=sys.stderr)
    else:
        sys.stdout.write(text)
    return 0


def _run_init(argv) -> int:
    parser = argparse.ArgumentParser(
        prog="eprj3-ci-gate init",
        description="生成默认配置文件（规则级别/豁免名单/BOM 路径）",
    )
    parser.add_argument(
        "path", nargs="?", default="gate-config.json",
        help="配置文件路径（默认 gate-config.json，已存在则拒绝覆盖）",
    )
    parser.add_argument("--force", action="store_true", help="覆盖已有文件")
    args = parser.parse_args(argv)
    import os
    if os.path.exists(args.path) and not args.force:
        print(f"错误: {args.path} 已存在，加 --force 覆盖", file=sys.stderr)
        return 2
    try:
        with open(args.path, "w", encoding="utf-8") as fh:
            fh.write(render_default_config())
    except OSError as exc:
        print(f"错误: 无法写入配置 {args.path}: {exc}", file=sys.stderr)
        return 2
    print(f"默认配置已写入 {args.path}，检查时加 --config {args.path} 使用")
    return 0


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "init":
        return _run_init(argv[1:])
    if argv and argv[0] == "bom":
        return _run_bom(argv[1:])
    if argv and argv[0] == "explain":
        return _run_explain(argv[1:])
    if argv and argv[0] == "check":
        argv = argv[1:]
    return _run_check(argv)


if __name__ == "__main__":
    sys.exit(main())
