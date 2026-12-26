"""v0.10 反例测试：模板取消 paths 过滤 + BOM 报错原始行号。

1. CI 模板不设 paths 白名单（自定义 CONFIG_FILE/bom_path
   改动也必然触发），concurrency 减噪，防回退注释在。
2. parse_bom_csv 用 csv.reader.line_num：表头前/行间/尾部
   空行不偏移报错行号；重复位号报两处行号；引号内嵌换行
   字段不被空行过滤砍坏。

运行：python -m unittest discover -s tests -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from eprj3_ci_gate.bom import parse_bom_csv
from eprj3_ci_gate.parser import ParseError
from test_v05_hardening import EXAMPLES

HEADER = "位号,数量,器件值/名称,封装,嘉立创编号,DNP\n"
ROW_C1 = "C1,1,C_100n,0603,C14663,\n"
ROW_R1_BAD_DNP = "R1,1,R_10k,0603,C25804,DNPP\n"


class TestTemplateNoPathsFilter(unittest.TestCase):
    def setUp(self):
        path = os.path.join(EXAMPLES, "github-action", "eprj3-ci.yml")
        with open(path, encoding="utf-8") as fh:
            self.text = fh.read()

    def test_no_paths_whitelist(self):
        self.assertNotIn("paths:", self.text)
        self.assertNotIn("**/bom.csv", self.text)
        self.assertNotIn("**/gate-config.json", self.text)

    def test_anti_regression_comment_and_concurrency(self):
        self.assertIn("不设 paths 路径过滤", self.text)
        self.assertIn("不要为减噪把 paths 加回来", self.text)
        self.assertIn("cancel-in-progress: true", self.text)
        self.assertIn("EPRJ3_CI_GATE_REF: v0.10.0", self.text)

    def test_require_config_reminder_kept(self):
        self.assertIn('REQUIRE_CONFIG: "false"', self.text)
        self.assertIn("已采用配置的项目请把 REQUIRE_CONFIG 改成", self.text)


class TestBomOriginalLineNumbers(unittest.TestCase):
    def test_blank_lines_between_rows_do_not_shift(self):
        # 表头第1行、C1 第2行、空行第3-4行、坏行第5行
        text = HEADER + ROW_C1 + "\n\n" + ROW_R1_BAD_DNP
        with self.assertRaises(ParseError) as ctx:
            parse_bom_csv(text, "bom.csv")
        self.assertIn("第 5 行", str(ctx.exception))

    def test_blank_lines_before_header(self):
        # 空行第1-2行、表头第3行、C1 第4行、坏行第5行
        text = "\n\n" + HEADER + ROW_C1 + ROW_R1_BAD_DNP
        with self.assertRaises(ParseError) as ctx:
            parse_bom_csv(text, "bom.csv")
        self.assertIn("第 5 行", str(ctx.exception))

    def test_header_error_reports_actual_line(self):
        text = "\n位号,数量,器件值/名称,封装,嘉立创编号,备注\n" + ROW_C1
        with self.assertRaises(ParseError) as ctx:
            parse_bom_csv(text, "bom.csv")
        self.assertIn("第 2 行表头无法识别", str(ctx.exception))

    def test_whitespace_and_comma_only_lines_skipped(self):
        text = HEADER + "   \n,,,,\n" + ROW_C1 + "\n"
        rec = parse_bom_csv(text, "bom.csv")
        self.assertEqual(list(rec), ["C1"])

    def test_duplicate_reports_both_lines(self):
        text = HEADER + ROW_C1 + "\n" + ROW_C1
        with self.assertRaises(ParseError) as ctx:
            parse_bom_csv(text, "bom.csv")
        self.assertIn("第 2 行与第 4 行", str(ctx.exception))

    def test_quantity_and_column_errors_original_line(self):
        text = HEADER + "\nR1,x,R_10k,0603,C25804,\n"
        with self.assertRaises(ParseError) as ctx:
            parse_bom_csv(text, "bom.csv")
        self.assertIn("第 3 行数量", str(ctx.exception))
        text = HEADER + ROW_C1 + "\nR1,1,R_10k\n"
        with self.assertRaises(ParseError) as ctx:
            parse_bom_csv(text, "bom.csv")
        self.assertIn("第 4 行列数", str(ctx.exception))

    def test_quoted_multiline_field_not_eaten(self):
        # 引号内嵌换行（含空行）是字段内容，不是空行；
        # 记录结束行 = 第 4 行，后续坏行第 5 行
        text = (HEADER
                + 'R1,1,"R_10k\n\n1%",0603,C25804,\n'
                + ROW_R1_BAD_DNP.replace("R1", "R2"))
        with self.assertRaises(ParseError) as ctx:
            parse_bom_csv(text, "bom.csv")
        self.assertIn("第 5 行", str(ctx.exception))
        rec = parse_bom_csv(
            HEADER + 'R1,1,"R_10k\n\n1%",0603,C25804,\n', "bom.csv")
        self.assertIn("R_10k", rec["R1"]["value"])

    def test_empty_and_blank_only_file(self):
        for text in ("", "\n\n", "  \n,,,\n"):
            with self.assertRaises(ParseError) as ctx:
                parse_bom_csv(text, "bom.csv")
            self.assertIn("为空", str(ctx.exception))

    def test_crlf_with_blank_line(self):
        text = (HEADER + ROW_C1 + "\n" + ROW_R1_BAD_DNP).replace(
            "\n", "\r\n")
        with self.assertRaises(ParseError) as ctx:
            parse_bom_csv(text, "bom.csv")
        self.assertIn("第 4 行", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
