"""命令行入口。

用法：
  python -m eprj3_ci_gate <工程目录> [--format markdown|json]
      [--config 配置文件] [--bom 已提交BOM路径] [--output 报告文件]
  python -m eprj3_ci_gate check <工程目录> [同上]   # 显式检查子命令
  python -m eprj3_ci_gate bom <工程目录> [-o bom.csv]  # 生成标准 BOM

无子命令时保持 v0.1 检查行为。检查时若工程目录存在 bom.csv
（或 --bom / 配置 bom_path 指定），自动做 BOM 过期校验。
退出码：0 通过（可有警告）/ 1 有错误级问题 / 2 用法或解析错误。
"""
from __future__ import annotations

import argparse
import sys

from .bom import generate_bom_csv
from .config import load_config
from .parser import ParseError, load_project
from .report import render_json, render_markdown
from .rules import run_checks


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="eprj3-ci-gate",
        description="嘉立创 EDA .eprj3 工程 CI 门禁："
                    "原理图/PCB/BOM 一致性自动检查",
    )
    parser.add_argument("project", help=".eprj3 工程目录路径")
    parser.add_argument(
        "--format", choices=("markdown", "json"), default="markdown",
        help="报告格式（默认 markdown）",
    )
    parser.add_argument("--config", help="JSON 配置文件路径（规则开关/级别/豁免）")
    parser.add_argument(
        "--bom", help="已提交 BOM 的 CSV 路径（默认工程目录下 bom.csv，"
                      "不存在则跳过过期校验）",
    )
    parser.add_argument("--output", help="把报告写到文件而不是标准输出")
    return parser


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
    return parser


def _run_check(argv) -> int:
    args = build_arg_parser().parse_args(argv)
    try:
        config = load_config(args.config)
        project = load_project(args.project)
        result = run_checks(project, config, bom_path=args.bom)
    except ParseError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 2
    text = render_json(result) if args.format == "json" \
        else render_markdown(result)
    if args.output:
        try:
            with open(args.output, "w", encoding="utf-8") as fh:
                fh.write(text)
        except OSError as exc:
            print(f"错误: 无法写入报告 {args.output}: {exc}", file=sys.stderr)
            return 2
    else:
        sys.stdout.write(text)
    return 0 if result.passed else 1


def _run_bom(argv) -> int:
    args = build_bom_arg_parser().parse_args(argv)
    try:
        project = load_project(args.project)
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


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "bom":
        return _run_bom(argv[1:])
    if argv and argv[0] == "check":
        argv = argv[1:]
    return _run_check(argv)


if __name__ == "__main__":
    sys.exit(main())
