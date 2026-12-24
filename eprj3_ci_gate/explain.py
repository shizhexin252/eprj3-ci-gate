"""可选 AI 解释层（默认关闭）。

把检查结果组装成中文 prompt，调用 OpenAI 兼容的 chat completions
接口，生成按严重程度排序的修复建议。只用标准库 urllib，零新依赖；
不配置 API key 时本模块不会被调用，离线检查行为与之前版本完全一致。

配置优先级：命令行参数 > 环境变量 > 配置文件 ai 段 > 内置默认。
环境变量：EPRJ3_AI_API_KEY / EPRJ3_AI_BASE_URL / EPRJ3_AI_MODEL。
默认端点为天翼云 TeleAI MaaS，默认模型 Xing4.0-29B-A4B；
换 DeepSeek、通义等任意 OpenAI 兼容端点只需改环境变量。
API key 只放在 Authorization 头里，绝不写入日志、报告或 prompt。
"""
from __future__ import annotations

import collections
import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass

from .rules import RULE_TITLES

DEFAULT_BASE_URL = "https://api-maas.teleai.com.cn/v1"
DEFAULT_MODEL = "Xing4.0-29B-A4B"
DEFAULT_TIMEOUT = 60
DEFAULT_MAX_TOKENS = 1500
MAX_ISSUES_IN_PROMPT = 100

SYSTEM_PROMPT = (
    "你是嘉立创 EDA 硬件工程的资深评审。用户会给你一份 .eprj3 工程"
    "一致性检查报告（原理图/PCB/BOM），请给出结论式的中文修复建议。\n"
    "输出要求（严格遵守）：\n"
    "- 全文中文，600 字以内；第一行必须是「## 总评」，"
    "禁止输出思考过程、分析步骤或模板以外的任何文字。\n"
    "- 严格按下面三段模板输出：\n"
    "## 总评\n"
    "（一句话：这个工程现在能不能下单打样，最大的风险是什么）\n"
    "## 修复方法\n"
    "（按严重程度从高到低；同类问题合并；每条写清位号、"
    "在嘉立创 EDA 专业版里具体点哪里改什么、改完如何验证）\n"
    "## 优先级清单\n"
    "（先改什么、后改什么、哪些可以忽略或豁免）\n"
    "- 只依据报告里的问题，不要编造报告中没有的器件或位号。"
)


class ExplainError(Exception):
    """AI 解释层错误（无 key / 网络 / 接口返回异常）。"""


@dataclass
class AIConfig:
    api_key: str = ""
    base_url: str = DEFAULT_BASE_URL
    model: str = DEFAULT_MODEL
    timeout: int = DEFAULT_TIMEOUT
    max_tokens: int = DEFAULT_MAX_TOKENS
    # Xing 系列默认深度思考，会把输出额度耗在思考过程上；
    # TeleAI 端点默认关思考（chat_template_kwargs），其他端点不发送。
    disable_thinking: bool = True


def resolve_ai_config(config=None, base_url=None, model=None,
                      environ=None) -> AIConfig:
    """合并命令行参数、环境变量与配置文件 ai 段，得到 AI 配置。"""
    environ = os.environ if environ is None else environ
    ai = (config or {}).get("ai") or {}
    resolved_base = (base_url or environ.get("EPRJ3_AI_BASE_URL")
                     or ai.get("base_url") or DEFAULT_BASE_URL).rstrip("/")
    disable = ai.get("disable_thinking")
    if disable is None:
        disable = "teleai.com.cn" in resolved_base
    return AIConfig(
        api_key=environ.get("EPRJ3_AI_API_KEY") or ai.get("api_key", ""),
        base_url=resolved_base,
        model=(model or environ.get("EPRJ3_AI_MODEL")
               or ai.get("model") or DEFAULT_MODEL),
        timeout=int(ai.get("timeout") or DEFAULT_TIMEOUT),
        max_tokens=int(ai.get("max_tokens") or DEFAULT_MAX_TOKENS),
        disable_thinking=bool(disable),
    )


def build_user_prompt(result) -> str:
    """把检查结果组装成给模型的中文 prompt（工程概览+问题分组+明细）。"""
    stats = result.stats
    lines = [
        f"工程：{result.project_name}",
        f"检查结果：{'通过' if result.passed else '未通过'}"
        f"（错误 {len(result.errors)} 条，警告 {len(result.warnings)} 条）",
        f"原理图 {stats.get('sch_files', 0)} 页 / "
        f"{stats.get('sch_designators', 0)} 个位号；"
        f"PCB {stats.get('pcb_files', 0)} 个文件 / "
        f"{stats.get('pcb_designators', 0)} 个位号",
    ]
    if stats.get("bom_file"):
        lines.append(f"BOM：已校验 {stats['bom_file']}"
                     f"（工程生成 {stats.get('bom_rows', 0)} 行）")
    if result.dnp_designators:
        lines.append("DNP（不装配）位号：" + ", ".join(result.dnp_designators))
    if not result.issues:
        lines.append("")
        lines.append("未发现任何问题。请简要说明下单前还值得人工复核什么。")
        return "\n".join(lines)
    by_rule = collections.Counter(i.rule for i in result.issues)
    lines.append("")
    lines.append("问题分组统计：")
    for rule, count in sorted(by_rule.items()):
        lines.append(f"- {RULE_TITLES.get(rule, rule)}（{rule}）：{count} 条")
    lines.append("")
    lines.append("问题明细（已按错误优先排序）：")
    shown = result.issues[:MAX_ISSUES_IN_PROMPT]
    for idx, issue in enumerate(shown, 1):
        level = "错误" if issue.level == "error" else "警告"
        lines.append(
            f"{idx}. [{level}] {RULE_TITLES.get(issue.rule, issue.rule)}"
            f" 位号 {issue.designator}：{issue.message}")
    if len(result.issues) > len(shown):
        lines.append(f"（其余 {len(result.issues) - len(shown)} 条同类问题省略，"
                     "请按类别给修复方法）")
    return "\n".join(lines)


def build_messages(result) -> list:
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_prompt(result)},
    ]


def render_dry_run(result, ai: AIConfig) -> str:
    """--dry-run 输出：将要发送的请求概览与完整 prompt（不含 key）。"""
    lines = [
        f"POST {ai.base_url}/chat/completions",
        f"model: {ai.model}",
        f"max_completion_tokens: {ai.max_tokens}",
        "Authorization: Bearer <EPRJ3_AI_API_KEY>（dry-run 不发送）",
        "",
        "----- system -----",
        SYSTEM_PROMPT,
        "",
        "----- user -----",
        build_user_prompt(result),
    ]
    return "\n".join(lines) + "\n"


def _extract_content(payload) -> str:
    try:
        message = payload["choices"][0]["message"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ExplainError(
            f"接口返回结构异常，缺少 choices[0].message：{str(payload)[:200]}"
        ) from exc
    content = (message.get("content") or "").strip()
    if not content:
        raise ExplainError("模型返回了空内容，请重试或换一个模型")
    # 部分模型会在正文前带思考过程；prompt 已要求以「## 总评」开头，
    # 这里再兜底截掉标记之前的内容。
    marker = content.find("## 总评")
    if marker > 0:
        content = content[marker:].strip()
    return content


def call_chat(ai: AIConfig, messages, opener=None) -> tuple:
    """调用 OpenAI 兼容 chat completions，返回 (建议文本, usage dict)。"""
    if not ai.api_key:
        raise ExplainError(
            "未配置 API key：请设置环境变量 EPRJ3_AI_API_KEY"
            "（可选 EPRJ3_AI_BASE_URL / EPRJ3_AI_MODEL），"
            "或用 explain --dry-run 只看 prompt 不调用接口")
    payload = {
        "model": ai.model,
        "messages": messages,
        "max_completion_tokens": ai.max_tokens,
        "temperature": 0.3,
    }
    if ai.disable_thinking:
        payload["chat_template_kwargs"] = {"enable_thinking": False}
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        ai.base_url + "/chat/completions", data=body, method="POST")
    request.add_header("Content-Type", "application/json")
    request.add_header("Authorization", f"Bearer {ai.api_key}")
    open_fn = opener or urllib.request.urlopen
    try:
        with open_fn(request, timeout=ai.timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise ExplainError(
            f"AI 接口返回 HTTP {exc.code}：{detail}"
            "（请检查 key、模型名与 base_url 是否匹配）") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ExplainError(
            f"无法连接 AI 接口 {ai.base_url}：{exc}"
            "（检查网络与 EPRJ3_AI_BASE_URL）") from exc
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ExplainError(
            f"AI 接口返回的不是合法 JSON：{raw[:200]!r}") from exc
    if isinstance(payload, dict) and payload.get("error"):
        raise ExplainError(f"AI 接口报错：{str(payload['error'])[:300]}")
    return _extract_content(payload), payload.get("usage") or {}


def explain_result(result, ai: AIConfig, opener=None) -> tuple:
    """对检查结果生成 AI 修复建议，返回 (建议文本, usage dict)。"""
    return call_chat(ai, build_messages(result), opener=opener)


def render_explain_markdown(result, text, ai: AIConfig, usage=None) -> str:
    """explain 子命令的 Markdown 输出（含可复现的厂商/模型记录）。"""
    lines = [
        f"# AI 修复建议：{result.project_name}",
        "",
        f"- 检查结果：{'✅ 通过' if result.passed else '❌ 未通过'}"
        f"（错误 {len(result.errors)}，警告 {len(result.warnings)}）",
        f"- 模型：{ai.model}（OpenAI 兼容接口 {ai.base_url}）",
    ]
    if usage:
        lines.append(
            f"- token 用量：输入 {usage.get('prompt_tokens', '?')}，"
            f"输出 {usage.get('completion_tokens', '?')}，"
            f"合计 {usage.get('total_tokens', '?')}")
    lines += ["", text.strip(), ""]
    return "\n".join(lines)
