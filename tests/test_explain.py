"""v0.4：可选 AI 解释层（mock 接口，不真调用、不需 key）。"""
import io
import json
import os
import unittest
import urllib.error
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from eprj3_ci_gate.cli import main
from eprj3_ci_gate.explain import (
    AIConfig, ExplainError, build_user_prompt, call_chat, explain_result,
    render_dry_run, resolve_ai_config,
)
from eprj3_ci_gate.parser import load_project
from eprj3_ci_gate.report import render_html, render_json, render_markdown
from eprj3_ci_gate.rules import run_checks

ROOT = os.path.join(os.path.dirname(__file__), "..")
EXAMPLES = os.path.join(ROOT, "examples")


def check(case):
    return run_checks(load_project(os.path.join(EXAMPLES, case)))


def fake_response(payload):
    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.close()

    return Resp(json.dumps(payload).encode("utf-8"))


OK_PAYLOAD = {
    "choices": [{"message": {"content": "先同步 PCB，再补封装。"}}],
    "usage": {"prompt_tokens": 100, "completion_tokens": 20,
              "total_tokens": 120},
}


class PromptTest(unittest.TestCase):
    def test_prompt_has_overview_groups_and_issues(self):
        prompt = build_user_prompt(check("case-mismatch"))
        self.assertIn("未通过", prompt)
        self.assertIn("问题分组统计", prompt)
        self.assertIn("sch_pcb_mismatch", prompt)
        self.assertIn("R2", prompt)
        self.assertIn("R3", prompt)

    def test_prompt_pass_case(self):
        prompt = build_user_prompt(check("case-pass"))
        self.assertIn("未发现任何问题", prompt)

    def test_dry_run_hides_key(self):
        ai = AIConfig(api_key="sk-secret-123")
        text = render_dry_run(check("case-mismatch"), ai)
        self.assertIn("/chat/completions", text)
        self.assertIn("Xing4.0-29B-A4B", text)
        self.assertNotIn("sk-secret-123", text)


class ConfigTest(unittest.TestCase):
    def test_defaults(self):
        ai = resolve_ai_config(environ={})
        self.assertEqual(ai.base_url, "https://api-maas.teleai.com.cn/v1")
        self.assertEqual(ai.model, "Xing4.0-29B-A4B")
        self.assertEqual(ai.api_key, "")

    def test_disable_thinking_default_by_endpoint(self):
        self.assertTrue(resolve_ai_config(environ={}).disable_thinking)
        ai = resolve_ai_config(
            environ={"EPRJ3_AI_BASE_URL": "https://api.deepseek.com/v1"})
        self.assertFalse(ai.disable_thinking)
        ai = resolve_ai_config({"ai": {"disable_thinking": True}},
                               environ={"EPRJ3_AI_BASE_URL": "https://x/v1"})
        self.assertTrue(ai.disable_thinking)

    def test_env_overrides_config_and_cli_overrides_env(self):
        config = {"ai": {"model": "cfg-model", "base_url": "https://cfg/v1"}}
        env = {"EPRJ3_AI_API_KEY": "k", "EPRJ3_AI_MODEL": "env-model"}
        ai = resolve_ai_config(config, environ=env)
        self.assertEqual((ai.api_key, ai.model, ai.base_url),
                         ("k", "env-model", "https://cfg/v1"))
        ai = resolve_ai_config(config, model="cli-model", environ=env)
        self.assertEqual(ai.model, "cli-model")


class CallChatTest(unittest.TestCase):
    def test_success_parses_content_and_usage(self):
        seen = {}

        def opener(request, timeout=None):
            seen["url"] = request.full_url
            seen["auth"] = request.get_header("Authorization")
            seen["body"] = json.loads(request.data.decode("utf-8"))
            return fake_response(OK_PAYLOAD)

        ai = AIConfig(api_key="sk-test")
        text, usage = explain_result(check("case-mismatch"), ai, opener=opener)
        self.assertEqual(text, "先同步 PCB，再补封装。")
        self.assertEqual(usage["total_tokens"], 120)
        self.assertTrue(seen["url"].endswith("/v1/chat/completions"))
        self.assertEqual(seen["auth"], "Bearer sk-test")
        self.assertEqual(seen["body"]["model"], "Xing4.0-29B-A4B")
        self.assertEqual(seen["body"]["max_completion_tokens"], 1500)
        self.assertEqual(seen["body"]["chat_template_kwargs"],
                         {"enable_thinking": False})

    def test_no_key_raises_clear_error(self):
        with self.assertRaises(ExplainError) as ctx:
            call_chat(AIConfig(api_key=""), [])
        self.assertIn("EPRJ3_AI_API_KEY", str(ctx.exception))

    def test_http_error(self):
        def opener(request, timeout=None):
            raise urllib.error.HTTPError(
                request.full_url, 401, "unauthorized", None,
                io.BytesIO(b'{"error":"invalid api key"}'))

        with self.assertRaises(ExplainError) as ctx:
            call_chat(AIConfig(api_key="bad"), [], opener=opener)
        self.assertIn("401", str(ctx.exception))
        self.assertNotIn("Bearer", str(ctx.exception))

    def test_network_error_and_bad_json(self):
        def boom(request, timeout=None):
            raise urllib.error.URLError("no route")

        with self.assertRaises(ExplainError):
            call_chat(AIConfig(api_key="k"), [], opener=boom)

        def garbage(request, timeout=None):
            return fake_response_raw(b"not json")

        with self.assertRaises(ExplainError):
            call_chat(AIConfig(api_key="k"), [], opener=garbage)

    def test_empty_content(self):
        def opener(request, timeout=None):
            return fake_response({"choices": [{"message": {"content": ""}}]})

        with self.assertRaises(ExplainError):
            call_chat(AIConfig(api_key="k"), [], opener=opener)


def fake_response_raw(raw):
    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.close()

    return Resp(raw)


class CliExplainTest(unittest.TestCase):
    def run_cli(self, argv, env=None):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, env or {}, clear=False):
            for key in ("EPRJ3_AI_API_KEY", "EPRJ3_AI_BASE_URL",
                        "EPRJ3_AI_MODEL"):
                if not env or key not in env:
                    os.environ.pop(key, None)
            with redirect_stdout(out), redirect_stderr(err):
                code = main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_dry_run_no_key_needed(self):
        code, out, _ = self.run_cli(
            ["explain", os.path.join(EXAMPLES, "case-mismatch"), "--dry-run"])
        self.assertEqual(code, 1)  # 检查未通过，退出码与 check 一致
        self.assertIn("----- user -----", out)
        self.assertIn("R2", out)

    def test_no_key_exit_2(self):
        code, _out, err = self.run_cli(
            ["explain", os.path.join(EXAMPLES, "case-mismatch")])
        self.assertEqual(code, 2)
        self.assertIn("EPRJ3_AI_API_KEY", err)

    def test_pass_case_skips_api_call(self):
        code, out, _ = self.run_cli(
            ["explain", os.path.join(EXAMPLES, "case-pass")])
        self.assertEqual(code, 0)
        self.assertIn("无需 AI 建议", out)

    def test_explain_success_with_mock(self):
        def opener(request, timeout=None):
            return fake_response(OK_PAYLOAD)

        with mock.patch("eprj3_ci_gate.explain.urllib.request.urlopen",
                        opener):
            code, out, _ = self.run_cli(
                ["explain", os.path.join(EXAMPLES, "case-mismatch")],
                env={"EPRJ3_AI_API_KEY": "sk-test"})
        self.assertEqual(code, 1)
        self.assertIn("AI 修复建议", out)
        self.assertIn("先同步 PCB", out)
        self.assertIn("合计 120", out)
        self.assertNotIn("sk-test", out)

    def test_check_explain_appends_to_markdown_and_html(self):
        def opener(request, timeout=None):
            return fake_response(OK_PAYLOAD)

        with mock.patch("eprj3_ci_gate.explain.urllib.request.urlopen",
                        opener):
            code, out, _ = self.run_cli(
                [os.path.join(EXAMPLES, "case-mismatch"), "--explain"],
                env={"EPRJ3_AI_API_KEY": "sk-test"})
            self.assertEqual(code, 1)
            self.assertIn("## AI 修复建议", out)
            code, out, _ = self.run_cli(
                [os.path.join(EXAMPLES, "case-mismatch"),
                 "--format", "html", "--explain"],
                env={"EPRJ3_AI_API_KEY": "sk-test"})
            self.assertEqual(code, 1)
            self.assertIn("<h2>AI 修复建议</h2>", out)

    def test_check_without_explain_unchanged(self):
        code, out, _ = self.run_cli(
            [os.path.join(EXAMPLES, "case-mismatch")])
        self.assertEqual(code, 1)
        self.assertNotIn("AI 修复建议", out)


class ReportExplainTest(unittest.TestCase):
    def test_markdown_json_html_include_explanation(self):
        result = check("case-mismatch")
        self.assertIn("## AI 修复建议",
                      render_markdown(result, explanation="建议一"))
        data = json.loads(render_json(result, explanation="建议一"))
        self.assertEqual(data["ai_explanation"], "建议一")
        html = render_html(result, explanation="## 结论\n- **先改** R2\n<script>x</script>")
        self.assertIn("<h2>AI 修复建议</h2>", html)
        self.assertIn("<strong>先改</strong>", html)
        self.assertNotIn("<script>", html)

    def test_no_explanation_no_section(self):
        result = check("case-mismatch")
        self.assertNotIn("AI 修复建议", render_markdown(result))
        self.assertNotIn("ai_explanation", json.loads(render_json(result)))
        self.assertNotIn("AI 修复建议", render_html(result))


if __name__ == "__main__":
    unittest.main()
