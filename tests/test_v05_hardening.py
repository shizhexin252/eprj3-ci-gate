"""v0.5 反例测试：审查问题 1-6 的回归防线。

运行：python -m unittest discover -s tests -v
"""
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from eprj3_ci_gate.cli import main as cli_main
from eprj3_ci_gate.parser import ParseError, load_project
from eprj3_ci_gate.rules import run_checks

EXAMPLES = os.path.join(os.path.dirname(__file__), "..", "examples")


def rec(rtype, ticket, rid, body):
    return (json.dumps({"type": rtype, "ticket": ticket, "id": rid})
            + "||" + json.dumps(body) + "|")


def comp_lines(prefix, des, device, part_id=None, extra_attrs=None,
               ticket0=10):
    lines = [rec("COMPONENT", ticket0, prefix,
                 {"partId": part_id or device, "x": 0, "y": 0})]
    attrs = {"Designator": des, "Device": device}
    attrs.update(extra_attrs or {})
    for i, (k, v) in enumerate(attrs.items()):
        lines.append(rec("ATTR", ticket0 + 1 + i, f"{prefix}-a{i}",
                         {"parentId": prefix, "key": k, "value": v}))
    return lines


def device_doc(uuid, attributes=None):
    attrs = {"Footprint": "fp-uuid", "Supplier Part": "C12345"}
    attrs.update(attributes or {})
    return [rec("DOCHEAD", 1000, "", {"docType": "DEVICE", "uuid": uuid}),
            rec("META", 1001, "META",
                {"title": uuid, "attributes": attrs})]


class ProjectCase(unittest.TestCase):
    def make_project(self, sch_lines=None, pcb_lines=None, bom=None):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        if sch_lines is not None:
            os.makedirs(os.path.join(tmp, "sch", "SCH"))
            with open(os.path.join(tmp, "sch", "SCH", "P1.esch2"),
                      "w", encoding="utf-8") as fh:
                fh.write("\n".join(
                    [rec("DOCHEAD", 1, "",
                         {"docType": "SCH_PAGE", "uuid": "s1"})]
                    + sch_lines) + "\n")
        if pcb_lines is not None:
            os.makedirs(os.path.join(tmp, "pcb"))
            with open(os.path.join(tmp, "pcb", "PCB.epcb2"),
                      "w", encoding="utf-8") as fh:
                fh.write("\n".join(
                    [rec("DOCHEAD", 1, "",
                         {"docType": "PCB", "uuid": "p1"})]
                    + pcb_lines) + "\n")
        if bom is not None:
            with open(os.path.join(tmp, "bom.csv"), "w",
                      encoding="utf-8") as fh:
                fh.write(bom)
        return tmp

    def both_sides(self, sch_extra=None, pcb_extra=None, **kw):
        sch = comp_lines("e1", "R1", "dev-r") + device_doc("dev-r")
        pcb = comp_lines("p1", "R1", "dev-r") + device_doc("dev-r")
        return self.make_project(sch + (sch_extra or []),
                                 pcb + (pcb_extra or []), **kw)


class TestStrictSkippedLines(ProjectCase):
    def test_bad_line_exit_2_with_file_and_lineno(self):
        path = self.both_sides(sch_extra=["{bad json}||{}|"])
        with self.assertRaises(ParseError) as ctx:
            load_project(path)
        self.assertIn("P1.esch2:", str(ctx.exception))
        self.assertEqual(cli_main([path]), 2)

    def test_allow_skipped_lines_relaxes(self):
        path = self.both_sides(sch_extra=["not a record"])
        project = load_project(path, allow_skipped_lines=True)
        self.assertEqual(project.skipped_lines, 1)
        self.assertEqual(len(project.skipped_details), 1)
        self.assertEqual(cli_main([path, "--allow-skipped-lines"]), 0)


class TestRequireBothSides(ProjectCase):
    def test_missing_pcb_side_errors_by_default(self):
        path = self.make_project(
            sch_lines=comp_lines("e1", "R1", "dev-r") + device_doc("dev-r"))
        result = run_checks(load_project(path))
        self.assertFalse(result.passed)
        self.assertIn("missing_side", {i.rule for i in result.errors})
        self.assertEqual(cli_main([path]), 1)

    def test_missing_sch_side_errors_by_default(self):
        path = self.make_project(
            pcb_lines=comp_lines("p1", "R1", "dev-r") + device_doc("dev-r"))
        result = run_checks(load_project(path))
        self.assertIn("missing_side", {i.rule for i in result.errors})

    def test_single_side_allowed_when_configured(self):
        path = self.make_project(
            sch_lines=comp_lines("e1", "R1", "dev-r") + device_doc("dev-r"))
        result = run_checks(load_project(path),
                            {"require_both_sides": False})
        self.assertNotIn("missing_side", {i.rule for i in result.issues})
        self.assertEqual(
            cli_main([path, "--no-require-both-sides"]), 0)


class TestRequireBom(ProjectCase):
    def test_bom_deleted_passes_by_default_but_not_when_required(self):
        path = self.both_sides()  # 无 bom.csv
        self.assertTrue(run_checks(load_project(path)).passed)
        result = run_checks(load_project(path), {"require_bom": True})
        self.assertFalse(result.passed)
        self.assertIn("bom_required", {i.rule for i in result.errors})
        self.assertEqual(cli_main([path, "--require-bom"]), 1)

    def test_require_bom_satisfied_by_existing_bom(self):
        src = os.path.join(EXAMPLES, "case-pass")
        self.assertEqual(cli_main([src, "--require-bom"]), 0)


class TestDuplicateDesignator(ProjectCase):
    def test_same_device_independent_instances_error(self):
        sch = (comp_lines("e1", "R1", "dev-r", ticket0=10)
               + comp_lines("e2", "R1", "dev-r", ticket0=20)
               + device_doc("dev-r"))
        pcb = comp_lines("p1", "R1", "dev-r") + device_doc("dev-r")
        result = run_checks(load_project(self.make_project(sch, pcb)))
        dups = [i for i in result.errors
                if i.rule == "duplicate_designator"]
        self.assertEqual([i.designator for i in dups], ["R1"])

    def test_multi_part_group_units_pass(self):
        sch = (comp_lines("e1", "U1", "dev-mcu", part_id="MCU.1",
                          extra_attrs={"Multi-Part Group": ""},
                          ticket0=10)
               + comp_lines("e2", "U1", "dev-mcu", part_id="MCU.2",
                            extra_attrs={"Multi-Part Group": ""},
                            ticket0=20)
               + device_doc("dev-mcu"))
        pcb = comp_lines("p1", "U1", "dev-mcu") + device_doc("dev-mcu")
        result = run_checks(load_project(self.make_project(sch, pcb)))
        self.assertEqual(
            [i for i in result.issues
             if i.rule == "duplicate_designator"], [])

    def test_part_id_unit_suffix_passes_without_group_attr(self):
        sch = (comp_lines("e1", "U1", "dev-mcu", part_id="MCU.1",
                          ticket0=10)
               + comp_lines("e2", "U1", "dev-mcu", part_id="MCU.2",
                            ticket0=20)
               + device_doc("dev-mcu"))
        pcb = comp_lines("p1", "U1", "dev-mcu") + device_doc("dev-mcu")
        result = run_checks(load_project(self.make_project(sch, pcb)))
        self.assertEqual(
            [i for i in result.issues
             if i.rule == "duplicate_designator"], [])

    def test_pcb_duplicate_footprint_instances_error(self):
        sch = comp_lines("e1", "R1", "dev-r") + device_doc("dev-r")
        pcb = (comp_lines("p1", "R1", "dev-r", ticket0=10)
               + comp_lines("p2", "R1", "dev-r", ticket0=20)
               + device_doc("dev-r"))
        result = run_checks(load_project(self.make_project(sch, pcb)))
        self.assertIn("duplicate_designator",
                      {i.rule for i in result.errors})


class TestDnpComparable(ProjectCase):
    def _project(self, sch_bom, pcb_bom):
        sch = (comp_lines("e1", "R1", "dev-r",
                          extra_attrs={"Add into BOM": sch_bom})
               + device_doc("dev-r"))
        pcb_attrs = {} if pcb_bom is None else {"Add into BOM": pcb_bom}
        pcb = (comp_lines("p1", "R1", "dev-r", extra_attrs=pcb_attrs)
               + device_doc("dev-r"))
        return self.make_project(sch, pcb)

    def test_pcb_yes_vs_sch_no_reported(self):
        # 旧逻辑：PCB 侧无任一 DNP 标记时整侧跳过，此差异被漏掉
        result = run_checks(load_project(self._project("no", "yes")))
        self.assertIn("dnp_mismatch", {i.rule for i in result.issues})

    def test_pcb_without_attribute_not_reported(self):
        result = run_checks(load_project(self._project("no", None)))
        self.assertNotIn("dnp_mismatch", {i.rule for i in result.issues})

    def test_both_dnp_consistent(self):
        result = run_checks(load_project(self._project("no", "no")))
        self.assertNotIn("dnp_mismatch", {i.rule for i in result.issues})
        self.assertEqual(result.dnp_designators, ["R1"])


if __name__ == "__main__":
    unittest.main()
