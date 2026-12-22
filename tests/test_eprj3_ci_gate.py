"""单元测试：解析层（ticket 去重/删除/属性合并）、规则、CLI 退出码。

运行：python -m unittest discover -s tests -v
"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from eprj3_ci_gate.cli import main as cli_main
from eprj3_ci_gate.parser import ParseError, load_project, parse_source_file
from eprj3_ci_gate.rules import run_checks

EXAMPLES = os.path.join(os.path.dirname(__file__), "..", "examples")


def rec(rtype, ticket, rid, body):
    return (json.dumps({"type": rtype, "ticket": ticket, "id": rid})
            + "||" + json.dumps(body) + "|")


class TestParseSourceFile(unittest.TestCase):
    def _write(self, lines):
        fd, path = tempfile.mkstemp(suffix=".esch2")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        self.addCleanup(os.unlink, path)
        return path

    def test_ticket_dedup_keeps_latest(self):
        path = self._write([
            rec("DOCHEAD", 1, "", {"docType": "SCH_PAGE", "uuid": "s1"}),
            rec("ATTR", 2, "a1", {"parentId": "e1", "key": "Designator",
                                  "value": "R9"}),
            rec("ATTR", 5, "a1", {"parentId": "e1", "key": "Designator",
                                  "value": "R2"}),
        ])
        records, skipped = parse_source_file(path)
        attrs = [r for r in records if r.type == "ATTR"]
        self.assertEqual(skipped, 0)
        self.assertEqual(len(attrs), 1)
        self.assertEqual(attrs[0].body["value"], "R2")

    def test_empty_body_is_deletion(self):
        path = self._write([
            rec("DOCHEAD", 1, "", {"docType": "SCH_PAGE", "uuid": "s1"}),
            rec("COMPONENT", 2, "e1", {"partId": "d1"}),
            '{"type":"COMPONENT","ticket":3,"id":"e1"}||""|',
        ])
        records, _ = parse_source_file(path)
        self.assertEqual([r for r in records if r.type == "COMPONENT"], [])

    def test_malformed_lines_skipped(self):
        path = self._write(["not a record", "{bad json}||{}|"])
        records, skipped = parse_source_file(path)
        self.assertEqual(records, [])
        self.assertEqual(skipped, 2)


class TestExamples(unittest.TestCase):
    def test_case_pass(self):
        project = load_project(os.path.join(EXAMPLES, "case-pass"))
        result = run_checks(project)
        self.assertTrue(result.passed)
        self.assertEqual(result.issues, [])
        # ticket 更新（R9→R2）与删除记录（R99）生效
        self.assertEqual(result.stats["sch_designators"], 3)
        self.assertEqual(result.stats["pcb_designators"], 3)

    def test_case_mismatch(self):
        project = load_project(os.path.join(EXAMPLES, "case-mismatch"))
        result = run_checks(project)
        self.assertFalse(result.passed)
        designators = {i.designator for i in result.errors}
        self.assertEqual(designators, {"R2", "R3"})
        self.assertTrue(all(i.rule == "sch_pcb_mismatch"
                            for i in result.errors))

    def test_case_missing(self):
        project = load_project(os.path.join(EXAMPLES, "case-missing"))
        result = run_checks(project)
        self.assertFalse(result.passed)
        self.assertEqual([i.designator for i in result.errors], ["X1"])
        self.assertEqual({i.designator for i in result.warnings},
                         {"U1", "X1"})
        self.assertEqual(result.dnp_designators, ["D1"])

    def test_case_missing_with_config_downgrades(self):
        project = load_project(os.path.join(EXAMPLES, "case-missing"))
        result = run_checks(
            project, {"rules": {"missing_footprint": "warning"}})
        self.assertTrue(result.passed)
        self.assertEqual(len(result.warnings), 3)

    def test_supplier_part_exempt_prefix(self):
        project = load_project(os.path.join(EXAMPLES, "case-missing"))
        result = run_checks(
            project, {"supplier_part_exempt_prefixes": ["U", "X"]})
        self.assertEqual(
            [i for i in result.issues
             if i.rule == "missing_supplier_part"], [])


class TestCliExitCodes(unittest.TestCase):
    def test_exit_codes(self):
        self.assertEqual(
            cli_main([os.path.join(EXAMPLES, "case-pass")]), 0)
        self.assertEqual(
            cli_main([os.path.join(EXAMPLES, "case-mismatch")]), 1)
        self.assertEqual(cli_main(["/nonexistent/project"]), 2)

    def test_bad_config_exit_2(self):
        with tempfile.NamedTemporaryFile(
                "w", suffix=".json", delete=False) as fh:
            json.dump({"rules": {"nope": "error"}}, fh)
            path = fh.name
        self.addCleanup(os.unlink, path)
        self.assertEqual(
            cli_main([os.path.join(EXAMPLES, "case-pass"),
                      "--config", path]), 2)

    def test_load_project_rejects_non_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ParseError):
                load_project(tmp)


if __name__ == "__main__":
    unittest.main()
