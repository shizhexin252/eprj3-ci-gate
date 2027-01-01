"""配置文件加载与校验（JSON，零依赖）。

示例：
{
  "rules": {"missing_supplier_part": "off", "missing_footprint": "warning"},
  "supplier_part_exempt": ["CPU1"],
  "supplier_part_exempt_prefixes": ["MH", "TP"],
  "bom_path": "hardware/bom.csv",
  "require_both_sides": true,
  "require_bom": false,
  "allow_skipped_lines": false,
  "require_project_index": false,
  "cross_side_attrs": true,
  "ai": {"base_url": "https://api-maas.teleai.com.cn/v1",
         "model": "Xing4.0-29B-A4B"}
}
AI 段可选（explain 子命令用）；api_key 建议走环境变量
EPRJ3_AI_API_KEY，不要把 key 提交进仓库。
"""
from __future__ import annotations

import json

from .parser import ParseError
from .rules import DEFAULT_LEVELS, LEVELS

KNOWN_KEYS = frozenset({
    "rules", "supplier_part_exempt", "supplier_part_exempt_prefixes",
    "bom_path", "require_both_sides", "require_bom",
    "allow_skipped_lines", "require_project_index",
    "cross_side_attrs", "ai",
})


def load_config(path):
    if not path:
        return {}
    try:
        with open(path, encoding="utf-8") as fh:
            config = json.load(fh)
    except OSError as exc:
        raise ParseError(f"无法读取配置文件 {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ParseError(f"配置文件不是合法 JSON {path}: {exc}") from exc
    if not isinstance(config, dict):
        raise ParseError("配置文件顶层必须是 JSON 对象")
    unknown = sorted(set(config) - KNOWN_KEYS)
    if unknown:
        raise ParseError(
            f"未知配置键 {', '.join(unknown)}（拼写错误会被静默忽略，"
            f"故直接报错），可用键: {', '.join(sorted(KNOWN_KEYS))}")
    rules = config.get("rules", {})
    if not isinstance(rules, dict):
        raise ParseError("配置 rules 必须是对象")
    for name, level in rules.items():
        if name not in DEFAULT_LEVELS:
            raise ParseError(
                f"未知规则 {name!r}，可用规则: {', '.join(sorted(DEFAULT_LEVELS))}"
            )
        if level not in LEVELS:
            raise ParseError(
                f"规则 {name} 的级别 {level!r} 不合法，应为 error/warning/off"
            )
    for key in ("supplier_part_exempt", "supplier_part_exempt_prefixes"):
        value = config.get(key, [])
        if not isinstance(value, list) or not all(
            isinstance(v, str) for v in value
        ):
            raise ParseError(f"配置 {key} 必须是字符串数组")
    for key in ("require_both_sides", "require_bom",
                "allow_skipped_lines", "require_project_index",
                "cross_side_attrs"):
        if key in config and not isinstance(config[key], bool):
            raise ParseError(f"配置 {key} 必须是布尔值")
    bom_path = config.get("bom_path")
    if bom_path is not None and not isinstance(bom_path, str):
        raise ParseError("配置 bom_path 必须是字符串路径")
    ai = config.get("ai")
    if ai is not None:
        if not isinstance(ai, dict):
            raise ParseError("配置 ai 必须是对象")
        for key in ("api_key", "base_url", "model"):
            if key in ai and not isinstance(ai[key], str):
                raise ParseError(f"配置 ai.{key} 必须是字符串")
        for key in ("timeout", "max_tokens"):
            if key in ai and not isinstance(ai[key], int):
                raise ParseError(f"配置 ai.{key} 必须是整数")
        if "disable_thinking" in ai and not isinstance(
                ai["disable_thinking"], bool):
            raise ParseError("配置 ai.disable_thinking 必须是布尔值")
    return config


def default_config() -> dict:
    """--init 生成的默认配置：全部规则用默认级别，
    豁免名单留空并给出常见结构件前缀示例（注释见 README）。"""
    return {
        "rules": dict(DEFAULT_LEVELS),
        "supplier_part_exempt": [],
        "supplier_part_exempt_prefixes": ["MH", "TP"],
        "require_both_sides": True,
        "require_bom": False,
        "allow_skipped_lines": False,
        # 默认关保兼容；CI 模板传 --require-project-index 启用，
        # 索引缺失/损坏即红灯。想本地也严格就改 true。
        "require_project_index": False,
        # 跨侧属性比对默认开（warning）：同位号两侧封装/编号/
        # 器件值明确不一致时报；误报多可改 false 或规则 off。
        "cross_side_attrs": True,
        # 不写 bom_path：默认用工程目录下 bom.csv，没有则跳过校验；
        # 需要指定路径时自行添加 "bom_path": "hardware/bom.csv"
    }


def render_default_config() -> str:
    return json.dumps(default_config(), ensure_ascii=False, indent=2) + "\n"
