"""命令行入口。

用法：
  python -m eprj3_ci_gate <工程目录> [--format markdown|json]
      [--config 配置文件] [--bom 已提交BOM路径] [--output 报告文件]
  python -m eprj3_ci_gate check <工程目录> [同上]   # 显式检查子命令
  python -m eprj3_ci_gate bom <工程目录> [-o bom.csv]  # 生成标准 BOM
  python -m eprj3_ci_gate init [配置文件路径]          # 生成默认配置

无子命令时保持 v0.1 检查行为。检查时若工程目录存在 bom.csv
（或 --bom / 配置 bom_path 指定），自动做 BOM 过期校验。
退出码：0 通过（可有警告）/ 1 有错误级问题 / 2 用法或解析错误。
"""
from __future__ import annotations

import argparse
import sys

from .bom import generate_bom_csv
from .config import load_config, render_default_config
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
    text = {"json": render_json, "html": render_html}.get(
        args.format, render_markdown)(result)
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
    if argv and argv[0] == "check":
        argv = argv[1:]
    return _run_check(argv)


if __name__ == "__main__":
    sys.exit(main())
