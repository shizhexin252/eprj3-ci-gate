"""v0.8 测试：跨侧器件属性比对 cross_side_attr_mismatch。

只比两侧都明确提供的语义字段（Supplier Footprint /
Supplier Part / Manufacturer Part / Value），Footprint UUID
不作判据（H610 实测派生副本 UUID 不同但封装相同）。
默认开启、warning；cross_side_attrs=false 或规则 off 关闭。

运行：python -m unittest discover -s tests -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from eprj3_ci_gate.cli import main as cli_main
from eprj3_ci_gate.config import default_config
from eprj3_ci_gate.parser import load_project
from eprj3_ci_gate.rules import run_checks
from test_v05_hardening import ProjectCase, comp_lines, device_doc

UUID_A = "a" * 32
UUID_B = "b" * 32


def issues(path, config=None):
    result = run_checks(load_project(path), config or {})
    return [i for i in result.issues
            if i.rule == "cross_side_attr_mismatch"]


class TestCrossSideAttrs(ProjectCase):
    def project(self, sch_dev, pcb_dev, sch_extra=None, pcb_extra=None):
        sch = comp_lines("e1", "R1", "dev-r", extra_attrs=sch_extra)
        sch += device_doc("dev-r", sch_dev)
        pcb = comp_lines("p1", "R1", "dev-r", extra_attrs=pcb_extra)
        pcb += device_doc("dev-r", pcb_dev)
        return self.make_project(sch, pcb)

    def test_supplier_footprint_diff_reported(self):
        path = self.project({"Supplier Footprint": "0402"},
                            {"Supplier Footprint": "0603"})
        found = issues(path)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].level, "warning")
        self.assertIn("0402", found[0].message)
        self.assertIn("0603", found[0].message)

    def test_supplier_part_diff_reported(self):
        path = self.project({"Supplier Part": "C11111"},
                            {"Supplier Part": "C22222"})
        self.assertEqual(len(issues(path)), 1)

    def test_value_diff_reported(self):
        path = self.project({"Value": "10k"}, {"Value": "1k"})
        self.assertEqual(len(issues(path)), 1)

    def test_one_side_missing_not_reported(self):
        path = self.project({"Supplier Footprint": "0402",
                             "Value": "10k"}, {})
        self.assertEqual(issues(path), [])

    def test_uuid_vs_name_not_reported(self):
        # 一侧 Footprint 是 UUID、另一侧是名称：不可比，不报
        path = self.project({"Footprint": UUID_A},
                            {"Footprint": "R0402"})
        self.assertEqual(issues(path), [])

    def test_uuid_diff_same_supplier_footprint_not_reported(self):
        # H610 形态：PCB 派生副本 UUID 带实例后缀，
        # Supplier Footprint 相同 → 不报
        path = self.project(
            {"Footprint": UUID_A, "Supplier Footprint": "0402"},
            {"Footprint": UUID_B + "_e1234",
             "Supplier Footprint": "0402"})
        self.assertEqual(issues(path), [])

    def test_footprint_name_diff_reported(self):
        path = self.project({"Footprint": "R0402"},
                            {"Footprint": "R0603"})
        self.assertEqual(len(issues(path)), 1)

    def test_normalization_case_space_fullwidth(self):
        path = self.project({"Supplier Part": " c12345 ",
                             "Value": "１０Ｋ"},
                            {"Supplier Part": "C12345",
                             "Value": "10k"})
        self.assertEqual(issues(path), [])

    def test_switch_off(self):
        path = self.project({"Supplier Footprint": "0402"},
                            {"Supplier Footprint": "0603"})
        self.assertEqual(issues(path, {"cross_side_attrs": False}), [])
        self.assertEqual(
            issues(path, {"rules": {"cross_side_attr_mismatch": "off"}}),
            [])
        self.assertEqual(cli_main([path, "--no-cross-side-attrs"]), 0)

    def test_level_error_blocks(self):
        path = self.project({"Supplier Footprint": "0402"},
                            {"Supplier Footprint": "0603"})
        found = issues(
            path, {"rules": {"cross_side_attr_mismatch": "error"}})
        self.assertEqual(found[0].level, "error")
        self.assertEqual(cli_main([path]), 0)  # 默认 warning 不阻断

    def test_convert_to_pcb_no_exempt(self):
        path = self.project(
            {"Supplier Footprint": "0402"},
            {"Supplier Footprint": "0603"},
            sch_extra={"Convert to PCB": "no"})
        self.assertEqual(issues(path), [])

    def test_default_config_has_switch(self):
        self.assertTrue(default_config()["cross_side_attrs"])
        self.assertEqual(
            default_config()["rules"]["cross_side_attr_mismatch"],
            "warning")


if __name__ == "__main__":
    unittest.main()
