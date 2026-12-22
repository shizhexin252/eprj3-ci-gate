"""BOM 生成与过期校验测试（v0.2）。

运行：python -m unittest discover -s tests -v
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from eprj3_ci_gate.bom import (diff_bom, generate_bom_csv,
                               generate_bom_rows, parse_bom_csv)
from eprj3_ci_gate.cli import main as cli_main
from eprj3_ci_gate.parser import Component, ParseError, Project, load_project
from eprj3_ci_gate.rules import run_checks

EXAMPLES = os.path.join(os.path.dirname(__file__), "..", "examples")


def make_project(specs):
    """specs: [(位号, {属性}), ...] 构造最小原理图工程。"""
    project = Project(path="/tmp/fake-project", name="fake")
    for i, (des, attrs) in enumerate(specs):
        merged = {"Designator": des}
        merged.update(attrs)
        project.sch_components.append(Component(
            source="sch", file="P1.esch2", comp_id=f"e{i}", attrs=merged))
    return project


RES = {"Value": "10k", "Supplier Footprint": "0603",
       "Supplier Part": "C25804", "Add into BOM": "yes"}


class TestBomGenerate(unittest.TestCase):
    def test_aggregation_and_natural_order(self):
        project = make_project([
            ("R10", dict(RES)), ("R2", dict(RES)), ("R1", dict(RES)),
            ("C1", {"Value": "100n", "Supplier Footprint": "0603",
                    "Supplier Part": "C14663", "Add into BOM": "yes"}),
        ])
        rows = generate_bom_rows(project)
        self.assertEqual(len(rows), 2)
        # 行按首位号自然序：C1 在 R1 前
        self.assertEqual(rows[0]["位号"], "C1")
        self.assertEqual(rows[1]["位号"], "R1,R2,R10")  # 自然序非字典序
        self.assertEqual(rows[1]["数量"], "3")
        self.assertEqual(rows[1]["封装"], "0603")
        self.assertEqual(rows[1]["嘉立创编号"], "C25804")
        self.assertEqual(rows[1]["DNP"], "")

    def test_dnp_grouped_separately(self):
        dnp = dict(RES, **{"Add into BOM": "no"})
        project = make_project([("R1", dict(RES)), ("R2", dnp)])
        rows = generate_bom_rows(project)
        self.assertEqual(len(rows), 2)
        by_des = {r["位号"]: r for r in rows}
        self.assertEqual(by_des["R1"]["DNP"], "")
        self.assertEqual(by_des["R2"]["DNP"], "DNP")

    def test_footprint_falls_back_to_uuid(self):
        project = make_project([("R1", {
            "Value": "10k", "Footprint": "fp-uuid-123",
            "Supplier Part": "C25804"})])
        rows = generate_bom_rows(project)
        self.assertEqual(rows[0]["封装"], "fp-uuid-123")

    def test_value_name_resolution(self):
        project = make_project([
            ("U1", {"Name": "={Manufacturer Part}",
                    "Manufacturer Part": "STM32F103",
                    "Supplier Footprint": "LQFP-48"}),
            ("U2", {"Name": "CH340", "Supplier Footprint": "SOP-16"}),
        ])
        rows = {r["位号"]: r for r in generate_bom_rows(project)}
        self.assertEqual(rows["U1"]["器件值/名称"], "STM32F103")
        self.assertEqual(rows["U2"]["器件值/名称"], "CH340")

    def test_csv_roundtrip_no_diff(self):
        project = load_project(os.path.join(EXAMPLES, "case-pass"))
        self.assertEqual(diff_bom(project, generate_bom_csv(project)), [])


class TestBomDiff(unittest.TestCase):
    def setUp(self):
        self.project = make_project([("R1", dict(RES)), ("R2", dict(RES))])
        self.good = generate_bom_csv(self.project)

    def test_added_designator(self):
        stale = self.good.replace('"R1,R2",2', "R1,1")
        diffs = diff_bom(self.project, stale)
        self.assertEqual([d for d, _ in diffs], ["R2"])
        self.assertIn("BOM 中没有", diffs[0][1])

    def test_removed_designator(self):
        stale = self.good + "D1,1,LED_Red,0603,C2290,\n"
        diffs = diff_bom(self.project, stale)
        self.assertEqual([d for d, _ in diffs], ["D1"])
        self.assertIn("原理图中没有", diffs[0][1])

    def test_changed_field(self):
        stale = self.good.replace("C25804", "C99999")
        diffs = diff_bom(self.project, stale)
        self.assertEqual({d for d, _ in diffs}, {"R1", "R2"})
        self.assertIn("嘉立创编号", diffs[0][1])

    def test_quantity_mismatch(self):
        stale = self.good.replace('"R1,R2",2', '"R1,R2",5')
        diffs = diff_bom(self.project, stale)
        self.assertEqual(len(diffs), 1)
        self.assertIn("数量列为 5", diffs[0][1])

    def test_crlf_and_blank_lines_tolerated(self):
        crlf = self.good.replace("\n", "\r\n") + "\r\n\r\n"
        self.assertEqual(diff_bom(self.project, crlf), [])

    def test_column_order_tolerated(self):
        reordered = ("数量,位号,DNP,嘉立创编号,封装,器件值/名称\n"
                     '2,"R1,R2",,C25804,0603,10k\n')
        self.assertEqual(diff_bom(self.project, reordered), [])

    def test_bad_header_rejected(self):
        with self.assertRaises(ParseError):
            parse_bom_csv("位号,数量\nR1,1\n")
        with self.assertRaises(ParseError):
            parse_bom_csv("位号,数量,器件值/名称,封装,嘉立创编号,备注\n"
                          "R1,1,10k,0603,C25804,x\n")


class TestBomRuleAndCli(unittest.TestCase):
    def test_missing_bom_skipped(self):
        # case-mismatch 无 bom.csv：不产生 bom_stale 问题
        project = load_project(os.path.join(EXAMPLES, "case-mismatch"))
        result = run_checks(project)
        self.assertEqual(
            [i for i in result.issues if i.rule == "bom_stale"], [])

    def test_case_bom_stale(self):
        project = load_project(os.path.join(EXAMPLES, "case-bom-stale"))
        result = run_checks(project)
        self.assertFalse(result.passed)
        stale = [i for i in result.errors if i.rule == "bom_stale"]
        self.assertEqual({i.designator for i in stale}, {"C1", "D1", "R2"})

    def test_bom_stale_level_configurable(self):
        project = load_project(os.path.join(EXAMPLES, "case-bom-stale"))
        result = run_checks(project, {"rules": {"bom_stale": "warning"}})
        self.assertTrue(result.passed)
        self.assertEqual(len(result.warnings), 3)
        result = run_checks(project, {"rules": {"bom_stale": "off"}})
        self.assertEqual(result.issues, [])

    def test_explicit_missing_bom_is_error(self):
        project = load_project(os.path.join(EXAMPLES, "case-pass"))
        with self.assertRaises(ParseError):
            run_checks(project, bom_path="/nonexistent/bom.csv")
        self.assertEqual(
            cli_main([os.path.join(EXAMPLES, "case-pass"),
                      "--bom", "/nonexistent/bom.csv"]), 2)

    def test_cli_bom_subcommand_and_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "bom.csv")
            self.assertEqual(
                cli_main(["bom", os.path.join(EXAMPLES, "case-pass"),
                          "-o", out]), 0)
            with open(out, encoding="utf-8") as fh:
                self.assertIn("R1,R2", fh.read())
        self.assertEqual(cli_main(["bom", "/nonexistent/project"]), 2)
        self.assertEqual(
            cli_main([os.path.join(EXAMPLES, "case-bom-stale")]), 1)
        # 显式 check 子命令与无子命令行为一致
        self.assertEqual(
            cli_main(["check", os.path.join(EXAMPLES, "case-pass")]), 0)


if __name__ == "__main__":
    unittest.main()
