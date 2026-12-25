"""v0.6 反例测试：审查问题 1-4 的回归防线（问题 5 为 workflow 本身）。

运行：python -m unittest discover -s tests -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from eprj3_ci_gate.bom import generate_bom_rows
from eprj3_ci_gate.cli import main as cli_main
from eprj3_ci_gate.parser import ParseError, load_project
from eprj3_ci_gate.rules import run_checks
from test_v05_hardening import ProjectCase, comp_lines, device_doc, rec


class TestSideDeviceAttrs(ProjectCase):
    def test_pcb_device_attrs_do_not_mask_sch_missing_footprint(self):
        # 原理图侧 DEVICE 无 Footprint，PCB 侧同 UUID 有：
        # 旧逻辑 PCB 覆盖合并后不报缺封装，v0.6 必须报。
        sch = (comp_lines("e1", "R1", "dev-r")
               + device_doc("dev-r", {"Footprint": ""}))
        pcb = comp_lines("p1", "R1", "dev-r") + device_doc("dev-r")
        result = run_checks(load_project(self.make_project(sch, pcb)))
        self.assertIn("missing_footprint",
                      {i.rule for i in result.errors})

    def test_bom_uses_sch_side_device_attrs(self):
        # BOM 以原理图为准：PCB 侧 DEVICE 改了编号/封装名
        # 不能覆盖 BOM 生成结果。
        sch = (comp_lines("e1", "R1", "dev-r")
               + device_doc("dev-r", {"Supplier Footprint": "0603"}))
        pcb = (comp_lines("p1", "R1", "dev-r")
               + device_doc("dev-r", {"Supplier Part": "C99999",
                                      "Supplier Footprint": "0805"}))
        project = load_project(self.make_project(sch, pcb))
        rows = generate_bom_rows(project)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["嘉立创编号"], "C12345")
        self.assertEqual(rows[0]["封装"], "0603")

    def test_devices_compat_alias_points_to_sch(self):
        path = self.both_sides()
        project = load_project(path)
        self.assertIs(project.devices, project.sch_devices)
        self.assertIn("dev-r", project.pcb_devices)


class TestConvertToPcbExemption(ProjectCase):
    def _project(self, unit_values):
        sch = []
        for i, val in enumerate(unit_values):
            sch += comp_lines(f"e{i}", "U1", "dev-mcu",
                              part_id=f"MCU.{i + 1}",
                              extra_attrs={"Convert to PCB": val,
                                           "Multi-Part Group": ""},
                              ticket0=10 + i * 10)
        # PCB 侧有别的位号（保证两侧非空），但没有 U1
        sch += comp_lines("e9", "R1", "dev-r", ticket0=90)
        sch += device_doc("dev-mcu") + device_doc("dev-r")
        pcb = comp_lines("p1", "R1", "dev-r") + device_doc("dev-r")
        return self.make_project(sch, pcb)

    def test_one_unit_needs_pcb_not_exempt(self):
        result = run_checks(load_project(self._project(["no", "yes"])))
        mismatch = [i.designator for i in result.errors
                    if i.rule == "sch_pcb_mismatch"]
        self.assertEqual(mismatch, ["U1"])

    def test_all_units_no_exempt(self):
        result = run_checks(load_project(self._project(["no", "no"])))
        self.assertNotIn("sch_pcb_mismatch",
                         {i.rule for i in result.issues})


class TestMultiPartGroupValue(ProjectCase):
    def _project(self, groups):
        sch = []
        for i, group in enumerate(groups):
            sch += comp_lines(f"e{i}", "U1", "dev-mcu",
                              part_id=f"MCU.{i + 1}",
                              extra_attrs={"Multi-Part Group": group},
                              ticket0=10 + i * 10)
        sch += device_doc("dev-mcu")
        pcb = comp_lines("p1", "U1", "dev-mcu") + device_doc("dev-mcu")
        return self.make_project(sch, pcb)

    def test_different_groups_same_designator_error(self):
        result = run_checks(load_project(self._project(["G1", "G2"])))
        self.assertIn("duplicate_designator",
                      {i.rule for i in result.errors})

    def test_same_group_passes(self):
        result = run_checks(load_project(self._project(["G1", "G1"])))
        self.assertNotIn("duplicate_designator",
                         {i.rule for i in result.issues})

    def test_empty_group_values_pass(self):
        # H610 实测组值可为空；全空或仅一个非空不误报
        for groups in (["", ""], ["", "G1"]):
            result = run_checks(load_project(self._project(groups)))
            self.assertNotIn("duplicate_designator",
                             {i.rule for i in result.issues}, groups)


class TestHeaderValidation(ProjectCase):
    def test_non_object_header_strict_error(self):
        path = self.both_sides(sch_extra=["[]||{}|"])
        with self.assertRaises(ParseError) as ctx:
            load_project(path)
        self.assertIn("P1.esch2:", str(ctx.exception))
        self.assertEqual(cli_main([path]), 2)

    def test_missing_type_header_strict_error(self):
        path = self.both_sides(sch_extra=['{"ticket": 1, "id": "x"}||{}|'])
        with self.assertRaises(ParseError):
            load_project(path)
        self.assertEqual(cli_main([path]), 2)

    def test_bad_header_relaxable(self):
        path = self.both_sides(sch_extra=["[]||{}|"])
        project = load_project(path, allow_skipped_lines=True)
        self.assertEqual(project.skipped_lines, 1)
        self.assertEqual(cli_main([path, "--allow-skipped-lines"]), 0)


if __name__ == "__main__":
    unittest.main()
