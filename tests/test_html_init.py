"""v0.3：HTML 报告与 init 默认配置。"""
import json
import os
import tempfile
import unittest

from eprj3_ci_gate.cli import main
from eprj3_ci_gate.config import default_config, load_config
from eprj3_ci_gate.parser import load_project
from eprj3_ci_gate.report import render_html
from eprj3_ci_gate.rules import run_checks

ROOT = os.path.join(os.path.dirname(__file__), "..")
EXAMPLES = os.path.join(ROOT, "examples")


def check(case):
    return run_checks(load_project(os.path.join(EXAMPLES, case)))


class HtmlReportTest(unittest.TestCase):
    def test_pass_report(self):
        html = render_html(check("case-pass"))
        self.assertIn("<!DOCTYPE html>", html)
        self.assertIn("✅ 通过", html)
        self.assertIn("工程概览", html)
        self.assertIn("规则分组", html)
        self.assertIn("BOM", html)
        # 自包含：无外部资源引用
        self.assertNotIn("http://", html)
        self.assertNotIn("https://", html)
        self.assertNotIn("<script", html)

    def test_fail_report_groups_issues(self):
        html = render_html(check("case-mismatch"))
        self.assertIn("❌ 未通过", html)
        self.assertIn("原理图与 PCB 位号不一致", html)
        self.assertIn("R2", html)
        self.assertIn("R3", html)

    def test_html_escapes_project_text(self):
        result = check("case-pass")
        result.project_name = "<script>alert(1)</script>"
        html = render_html(result)
        self.assertNotIn("<script>alert", html)
        self.assertIn("&lt;script&gt;", html)

    def test_cli_html_format_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "report.html")
            code = main([os.path.join(EXAMPLES, "case-mismatch"),
                         "--format", "html", "--output", out])
            self.assertEqual(code, 1)
            with open(out, encoding="utf-8") as fh:
                self.assertIn("未通过", fh.read())


class InitConfigTest(unittest.TestCase):
    def test_default_config_is_valid(self):
        cfg = default_config()
        self.assertEqual(cfg["rules"]["bom_stale"], "error")
        self.assertEqual(cfg["rules"]["missing_supplier_part"], "warning")
        # 默认不写 bom_path，避免相对路径误报
        self.assertNotIn("bom_path", cfg)

    def test_init_writes_usable_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "gate-config.json")
            self.assertEqual(main(["init", path]), 0)
            with open(path, encoding="utf-8") as fh:
                json.load(fh)  # 合法 JSON
            load_config(path)  # 能被配置加载器接受
            # 已存在时拒绝覆盖，--force 可覆盖
            self.assertEqual(main(["init", path]), 2)
            self.assertEqual(main(["init", path, "--force"]), 0)
            # 生成的配置可直接用于检查
            code = main([os.path.join(EXAMPLES, "case-pass"),
                         "--config", path])
            self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
