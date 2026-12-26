"""v0.9 反例测试：REQUIRE_CONFIG 与 BOM 未知 DNP 值。

1. CI 模板 REQUIRE_CONFIG 开关（模板文本断言）。
2. BOM DNP 真/假值集、未知值报 CSV 行号（bom_stale error）。

运行：python -m unittest discover -s tests -v
"""
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from eprj3_ci_gate.bom import parse_bom_csv
from eprj3_ci_gate.cli import main as cli_main
from eprj3_ci_gate.parser import ParseError
from test_v05_hardening import EXAMPLES

HEADER = "位号,数量,器件值/名称,封装,嘉立创编号,DNP\n"


def bom_with_dnp(value):
    return HEADER + f"R1,1,R_10k,0603,C25804,{value}\n"


class TestRequireConfigTemplate(unittest.TestCase):
    def test_template_has_require_config_switch(self):
        path = os.path.join(EXAMPLES, "github-action", "eprj3-ci.yml")
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn('REQUIRE_CONFIG: "false"', text)
        self.assertIn("REQUIRE_CONFIG 已启用但配置文件不存在", text)
        self.assertIn("[Tt][Rr][Uu][Ee]|1|[Yy][Ee][Ss]", text)
        self.assertIn("EPRJ3_CI_GATE_REF: v0.10.0", text)


class TestBomDnpValues(unittest.TestCase):
    def test_true_values(self):
        for value in ("DNP", "dnp", "yes", "Y", "true", "1", "是",
                      "不装配", "不焊", " DNP "):
            rec = parse_bom_csv(bom_with_dnp(value), "bom.csv")
            self.assertTrue(rec["R1"]["dnp"], value)

    def test_false_values(self):
        for value in ("", "no", "N", "false", "0", "否", "装配"):
            rec = parse_bom_csv(bom_with_dnp(value), "bom.csv")
            self.assertFalse(rec["R1"]["dnp"], value)

    def test_unknown_value_reports_line_number(self):
        text = HEADER + "C1,1,C_100n,0603,C14663,\n" \
               "R1,1,R_10k,0603,C25804,DNPP\n"
        with self.assertRaises(ParseError) as ctx:
            parse_bom_csv(text, "bom.csv")
        self.assertIn("第 3 行", str(ctx.exception))
        self.assertIn("DNPP", str(ctx.exception))

    def test_ambiguous_values_rejected(self):
        for value in ("yse", "t", "f", "n/a", "待定", "-"):
            with self.assertRaises(ParseError, msg=value):
                parse_bom_csv(bom_with_dnp(value), "bom.csv")

    def test_unknown_dnp_fails_gate_as_bom_stale(self):
        # 端到端：case-pass 复制后把 DNP 改拼错，退出码 1
        # （bom_stale error，与表头/数量等 BOM 格式错误一致）。
        with tempfile.TemporaryDirectory() as tmp:
            case = os.path.join(tmp, "case")
            shutil.copytree(os.path.join(EXAMPLES, "case-pass"), case)
            bom_path = os.path.join(case, "bom.csv")
            with open(bom_path, encoding="utf-8") as fh:
                text = fh.read()
            with open(bom_path, "w", encoding="utf-8") as fh:
                fh.write(text.replace("C14663,\n", "C14663,yse\n"))
            self.assertEqual(cli_main([case]), 1)


if __name__ == "__main__":
    unittest.main()
