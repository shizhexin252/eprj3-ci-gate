"""v0.7 反例测试：审查问题 1-3 的回归防线。

1. CI 模板加载配置（模板文本断言 + 配置实际生效）。
2. 严格解析关键字段：非法 ticket / 缺失 id 走坏行机制。
3. 工程索引 require_project_index：缺失/损坏红灯。

运行：python -m unittest discover -s tests -v
"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from eprj3_ci_gate.cli import main as cli_main
from eprj3_ci_gate.config import default_config, load_config
from eprj3_ci_gate.parser import ParseError, load_project
from eprj3_ci_gate.report import render_markdown
from eprj3_ci_gate.rules import run_checks
from test_v05_hardening import EXAMPLES, ProjectCase, comp_lines, device_doc, rec


def raw_rec(header, body):
    return json.dumps(header) + "||" + json.dumps(body) + "|"


class TestCiTemplateLoadsConfig(unittest.TestCase):
    def test_template_passes_config_and_require_index(self):
        path = os.path.join(EXAMPLES, "github-action", "eprj3-ci.yml")
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("CONFIG_FILE: gate-config.json", text)
        self.assertIn('--config "$CONFIG_PATH"', text)
        self.assertIn("--require-project-index", text)
        self.assertIn("EPRJ3_CI_GATE_REF: v0.10.0", text)

    def test_config_actually_changes_result(self):
        # 配置不是摆设：关掉 missing_footprint 后 case-missing
        # 带配置退出 0（与模板传 --config 的路径一致）。
        case = os.path.join(EXAMPLES, "case-missing")
        self.assertEqual(cli_main([case]), 1)
        self.assertEqual(
            cli_main([case, "--config",
                      os.path.join(case, "config.json")]), 0)


class TestStrictTicketAndId(ProjectCase):
    def test_corrupt_ticket_on_delete_record_exit_2(self):
        # 较新删除记录 ticket 损坏：旧逻辑当 0，旧器件继续
        # 生效假通过；v0.7 必须坏行退出码 2 并报行号。
        sch = comp_lines("e1", "R1", "dev-r") + device_doc("dev-r")
        sch.append(raw_rec({"type": "COMPONENT", "ticket": "损坏",
                            "id": "e1"}, ""))
        pcb = comp_lines("p1", "R1", "dev-r") + device_doc("dev-r")
        path = self.make_project(sch, pcb)
        with self.assertRaises(ParseError) as ctx:
            load_project(path)
        self.assertIn("P1.esch2:", str(ctx.exception))
        self.assertEqual(cli_main([path]), 2)

    def test_missing_ticket_and_missing_id_are_bad_lines(self):
        for header in ({"type": "COMPONENT", "id": "e9"},
                       {"type": "COMPONENT", "ticket": 99},
                       {"type": "COMPONENT", "ticket": 99, "id": ""},
                       {"type": "COMPONENT", "ticket": True, "id": "e9"},
                       {"type": "COMPONENT", "ticket": -1, "id": "e9"},
                       {"type": "COMPONENT", "ticket": "99", "id": "e9"}):
            sch = (comp_lines("e1", "R1", "dev-r") + device_doc("dev-r")
                   + [raw_rec(header, {"partId": "dev-r"})])
            pcb = comp_lines("p1", "R1", "dev-r") + device_doc("dev-r")
            with self.assertRaises(ParseError, msg=str(header)):
                load_project(self.make_project(sch, pcb))

    def test_allow_skipped_lines_relaxes_and_counts(self):
        sch = (comp_lines("e1", "R1", "dev-r") + device_doc("dev-r")
               + [raw_rec({"type": "COMPONENT", "id": "e9"},
                          {"partId": "dev-r"})])
        pcb = comp_lines("p1", "R1", "dev-r") + device_doc("dev-r")
        project = load_project(self.make_project(sch, pcb),
                               allow_skipped_lines=True)
        self.assertEqual(project.skipped_lines, 1)

    def test_dochead_missing_fields_and_ticket_zero_ok(self):
        # DOCHEAD 缺 id/ticket 是真实工程常态（H610 实测），
        # 显式 ticket=0 合法，都不能误报。
        sch = [raw_rec({"type": "DOCHEAD"},
                       {"docType": "SCH_PAGE", "uuid": "s2"})]
        sch += comp_lines("e1", "R1", "dev-r", ticket0=0)
        sch += device_doc("dev-r")
        pcb = comp_lines("p1", "R1", "dev-r") + device_doc("dev-r")
        project = load_project(self.make_project(sch, pcb))
        self.assertEqual(project.skipped_lines, 0)
        self.assertEqual(len(project.sch_components), 1)

    def test_dochead_invalid_ticket_still_bad(self):
        # DOCHEAD 只豁免缺失，存在但非法仍算坏行。
        sch = [raw_rec({"type": "DOCHEAD", "ticket": "x", "id": ""},
                       {"docType": "SCH_PAGE", "uuid": "s2"})]
        sch += comp_lines("e1", "R1", "dev-r") + device_doc("dev-r")
        pcb = comp_lines("p1", "R1", "dev-r") + device_doc("dev-r")
        with self.assertRaises(ParseError):
            load_project(self.make_project(sch, pcb))


class TestRequireProjectIndex(ProjectCase):
    def _write_index(self, path, name, content):
        with open(os.path.join(path, name), "w", encoding="utf-8") as fh:
            fh.write(content)

    def test_missing_index_red_when_required(self):
        path = self.both_sides()
        load_project(path)  # 默认关：兼容旧行为
        with self.assertRaises(ParseError) as ctx:
            load_project(path, require_project_index=True)
        self.assertIn(".eprj3", str(ctx.exception))
        self.assertEqual(cli_main([path, "--require-project-index"]), 2)
        self.assertEqual(
            cli_main([path, "--no-require-project-index"]), 0)

    def test_corrupt_index_red_when_required_visible_otherwise(self):
        path = self.both_sides()
        self._write_index(path, "board.eprj3", "{不是JSON")
        with self.assertRaises(ParseError) as ctx:
            load_project(path, require_project_index=True)
        self.assertIn("board.eprj3", str(ctx.exception))
        # 未启用：不红灯，但报告统计可见，不再静默。
        project = load_project(path)
        self.assertIn("board.eprj3", project.index_error)
        result = run_checks(project)
        self.assertIn("board.eprj3",
                      result.stats["project_index_error"])
        self.assertIn("工程索引问题", render_markdown(result))

    def test_non_object_and_second_corrupt_index_red(self):
        path = self.both_sides()
        self._write_index(path, "a.eprj3", '{"name": "board"}')
        self._write_index(path, "b.eprj3", '["不是对象"]')
        with self.assertRaises(ParseError) as ctx:
            load_project(path, require_project_index=True)
        self.assertIn("b.eprj3", str(ctx.exception))

    def test_valid_index_passes_and_names_project(self):
        path = self.both_sides()
        self._write_index(path, "board.eprj3", '{"name": "my-board"}')
        project = load_project(path, require_project_index=True)
        self.assertEqual(project.name, "my-board")
        self.assertEqual(project.index_error, "")
        self.assertEqual(cli_main([path, "--require-project-index"]), 0)

    def test_config_and_init_default(self):
        self.assertFalse(default_config()["require_project_index"])
        path = self.both_sides()
        cfg = os.path.join(path, "gate-config.json")
        with open(cfg, "w", encoding="utf-8") as fh:
            json.dump({"require_project_index": True}, fh)
        self.assertEqual(cli_main([path, "--config", cfg]), 2)
        with open(cfg, "w", encoding="utf-8") as fh:
            json.dump({"require_project_index": "yes"}, fh)
        with self.assertRaises(ParseError):
            load_config(cfg)


if __name__ == "__main__":
    unittest.main()
