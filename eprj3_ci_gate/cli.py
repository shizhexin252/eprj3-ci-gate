"""命令行入口。

用法：python -m eprj3_ci_gate <工程目录> [--format markdown|json]
      [--config 配置文件] [--output 报告文件]
退出码：0 通过（可有警告）/ 1 有错误级问题 / 2 用法或解析错误。
"""
from __future__ import annotations

import argparse
import sys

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
    parser.add_argument("--output", help="把报告写到文件而不是标准输出")
    return parser


def main(argv=None) -> int:
    args = build_arg_parser().parse_args(argv)
    try:
        config = load_config(args.config)
        project = load_project(args.project)
    except ParseError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 2
    result = run_checks(project, config)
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


if __name__ == "__main__":
    sys.exit(main())
