"""v0.10.1：审计修复反例测试。

1. HTML 报告无已提交 BOM 时行数输出字面量 {}（拼接优先级 bug）。
2. check --explain 失败改写退出码，违反 README 降级原则；
   干净工程 --explain 还会索要 key/调用模型。
3. 配置未知顶层键静默忽略（拼写错误无声失效）。
4. bom --require-project-index 是死开关，未传入 load_project。
"""
import io
import json
import os
import re
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from eprj3_ci_gate.cli import main
from eprj3_ci_gate.config import load_config
from eprj3_ci_gate.parser import ParseError, load_project
from eprj3_ci_gate.report import render_html
from eprj3_ci_gate.rules import run_checks

ROOT = os.path.join(os.path.dirname(__file__), "..")
EXAMPLES = os.path.join(ROOT, "examples")


def run_cli(argv, env=None):
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.dict(os.environ, env or {}, clear=False):
        for key in ("EPRJ3_AI_API_KEY", "EPRJ3_AI_BASE_URL",
                    "EPRJ3_AI_MODEL"):
            if not env or key not in env:
                os.environ.pop(key, None)
        with redirect_stdout(out), redirect_stderr(err):
            code = main(argv)
    return code, out.getvalue(), err.getvalue()


class HtmlNoBomLineTest(unittest.TestCase):
    def test_bom_line_contains_number_not_literal_braces(self):
        # case-mismatch 无 bom.csv，走「工程可生成 N 行」分支
        result = run_checks(load_project(
            os.path.join(EXAMPLES, "case-mismatch")))
        html = render_html(result)
        line = next(l for l in html.splitlines() if "工程可生成" in l)
        self.assertNotIn("{}", line)
        self.assertRegex(line, r"工程可生成 \d+ 行")


class CheckExplainDegradeTest(unittest.TestCase):
    def test_explain_failure_keeps_gate_exit_code(self):
        # 有错误级问题 + 无 key：门禁结论 1，不被 AI 失败改成 2
        code, out, err = run_cli(
            [os.path.join(EXAMPLES, "case-mismatch"), "--explain"])
        self.assertEqual(code, 1)
        self.assertIn("警告", err)
        self.assertIn("未通过", out)  # 离线报告照常产出

    def test_explain_failure_on_warning_only_stays_zero(self):
        # 只有警告（case-missing 带配置）+ 无 key：仍为 0
        code, _out, err = run_cli(
            [os.path.join(EXAMPLES, "case-missing"), "--explain",
             "--config",
             os.path.join(EXAMPLES, "case-missing", "config.json")])
        self.assertEqual(code, 0)
        self.assertIn("警告", err)

    def test_clean_project_explain_no_key_no_call(self):
        # 干净工程 --explain：不索要 key、不调用模型
        def boom(*a, **k):
            raise AssertionError("干净工程不应调用模型")
        with mock.patch("eprj3_ci_gate.explain.urllib.request.urlopen",
                        boom):
            code, out, err = run_cli(
                [os.path.join(EXAMPLES, "case-pass"), "--explain"],
                env={"EPRJ3_AI_API_KEY": "sk-test"})
        self.assertEqual(code, 0)
        self.assertNotIn("警告", err)
        self.assertIn("通过", out)


class ConfigUnknownKeyTest(unittest.TestCase):
    def test_unknown_top_level_key_raises_with_available_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "cfg.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"require_bomm": True}, fh)  # 拼写错误
            with self.assertRaises(ParseError) as ctx:
                load_config(path)
        msg = str(ctx.exception)
        self.assertIn("require_bomm", msg)
        self.assertIn("require_bom", msg)  # 列出可用键
        self.assertIn("cross_side_attrs", msg)


class BomRequireProjectIndexTest(unittest.TestCase):
    def test_bom_flag_actually_enforced(self):
        with tempfile.TemporaryDirectory() as tmp:
            case = os.path.join(tmp, "case")
            shutil.copytree(os.path.join(EXAMPLES, "case-pass"), case)
            os.remove(os.path.join(case, "case-pass.eprj3"))
            # 不加开关：照常生成 BOM
            code, out, _ = run_cli(["bom", case])
            self.assertEqual(code, 0)
            self.assertIn("位号", out)
            # 加开关：索引缺失退出码 2，不再是死开关
            code, _out, err = run_cli(
                ["bom", case, "--require-project-index"])
            self.assertEqual(code, 2)
            self.assertIn("索引", err)


if __name__ == "__main__":
    unittest.main()
