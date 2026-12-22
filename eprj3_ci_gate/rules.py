"""检查规则：原理图/PCB/BOM 一致性门禁。

每条规则有默认级别（error / warning），可通过配置文件改为
error / warning / off。error 级问题使 CLI 退出码为 1。
"""
from __future__ import annotations

import collections
import os
import re
from dataclasses import dataclass, field

from .bom import diff_bom, generate_bom_rows
from .parser import ParseError

C_NUMBER = re.compile(r"^C\d+$")
LEVELS = ("error", "warning", "off")

DEFAULT_LEVELS = {
    "sch_pcb_mismatch": "error",
    "duplicate_designator": "error",
    "missing_footprint": "error",
    "missing_supplier_part": "warning",
    "dnp_mismatch": "warning",
    "bom_stale": "error",
}

RULE_TITLES = {
    "sch_pcb_mismatch": "原理图与 PCB 位号不一致",
    "duplicate_designator": "重复位号",
    "missing_footprint": "缺封装",
    "missing_supplier_part": "缺嘉立创编号",
    "dnp_mismatch": "DNP 不装配标记不一致",
    "bom_stale": "BOM 过期（与工程不一致）",
}


@dataclass
class Issue:
    rule: str
    level: str  # error | warning
    designator: str
    message: str

    def to_dict(self):
        return {
            "rule": self.rule,
            "level": self.level,
            "designator": self.designator,
            "message": self.message,
        }


@dataclass
class CheckResult:
    project_name: str
    stats: dict = field(default_factory=dict)
    issues: list = field(default_factory=list)
    dnp_designators: list = field(default_factory=list)

    @property
    def errors(self):
        return [i for i in self.issues if i.level == "error"]

    @property
    def warnings(self):
        return [i for i in self.issues if i.level == "warning"]

    @property
    def passed(self):
        return not self.errors

    def to_dict(self):
        return {
            "project": self.project_name,
            "passed": self.passed,
            "stats": self.stats,
            "dnp_designators": self.dnp_designators,
            "issues": [i.to_dict() for i in self.issues],
        }


def _is_no(value) -> bool:
    return str(value or "").strip().lower() in ("no", "false", "0")


def _by_designator(components):
    out = collections.defaultdict(list)
    for comp in components:
        if comp.designator:
            out[comp.designator].append(comp)
    return out


def _merged_list(project, comps):
    return [project.merged_attrs(c) for c in comps]


def run_checks(project, config=None, bom_path=None) -> CheckResult:
    """对已加载工程运行全部规则。config 为已校验的配置 dict。

    bom_path 为已提交 BOM 的路径；未指定时用配置 bom_path，
    再未指定时用工程目录下 bom.csv。文件不存在则跳过 BOM
    过期校验；显式指定（参数或配置）但不存在时抛 ParseError。
    """
    config = config or {}
    levels = dict(DEFAULT_LEVELS)
    levels.update(config.get("rules", {}))
    exempt_exact = set(config.get("supplier_part_exempt", []) or [])
    exempt_prefixes = tuple(config.get("supplier_part_exempt_prefixes", []) or [])

    result = CheckResult(project_name=project.name)
    sch = _by_designator(project.sch_components)
    pcb = _by_designator(project.pcb_components)
    result.stats = {
        "sch_files": len(project.sch_files),
        "pcb_files": len(project.pcb_files),
        "sch_designators": len(sch),
        "pcb_designators": len(pcb),
        "skipped_lines": project.skipped_lines,
    }

    def emit(rule, designator, message):
        level = levels.get(rule, "error")
        if level != "off":
            result.issues.append(Issue(rule, level, designator, message))

    # 规则 1：原理图 ↔ PCB 位号双向差异（豁免 Convert to PCB=no）
    if sch and pcb:
        convert_no = set()
        for des, comps in sch.items():
            if any(_is_no(a.get("Convert to PCB"))
                   for a in _merged_list(project, comps)):
                convert_no.add(des)
        for des in sorted(set(sch) - set(pcb) - convert_no):
            emit("sch_pcb_mismatch", des,
                 "原理图中有此位号，但 PCB 中没有（改了原理图未同步 PCB？）")
        for des in sorted(set(pcb) - set(sch)):
            emit("sch_pcb_mismatch", des,
                 "PCB 中有此位号，但原理图中没有")

    # 规则 2：重复位号（同位号多实例须同 Device，多部件器件合法）
    for side_name, side in (("原理图", sch), ("PCB", pcb)):
        for des, comps in sorted(side.items()):
            if len(comps) < 2:
                continue
            device_ids = {
                str(project.merged_attrs(c).get("Device", "") or "")
                for c in comps
            }
            device_ids.discard("")
            if len(device_ids) > 1:
                emit("duplicate_designator", des,
                     f"{side_name}中位号 {des} 被 {len(comps)} 个不同器件共用")

    # 规则 3/4：缺封装 / 缺嘉立创编号（以原理图为准，无原理图时用 PCB）
    primary = sch if sch else pcb
    for des, comps in sorted(primary.items()):
        attrs = _merged_list(project, comps)
        if not any(str(a.get("Footprint", "") or "").strip() for a in attrs):
            emit("missing_footprint", des,
                 "器件无封装（Footprint 为空），无法转 PCB / 下单")
        has_c = any(
            C_NUMBER.match(str(a.get("Supplier Part", "") or "").strip())
            for a in attrs
        )
        exempt = des in exempt_exact or (
            exempt_prefixes and des.startswith(exempt_prefixes)
        )
        if not has_c and not exempt:
            emit("missing_supplier_part", des,
                 "器件无嘉立创编号（Supplier Part 不是 C 编号），"
                 "SMT 下单时需人工匹配")

    # 规则 5：DNP 一致性（Add into BOM=no）
    def dnp_set(side):
        return {
            des for des, comps in side.items()
            if any(_is_no(a.get("Add into BOM"))
                   for a in _merged_list(project, comps))
        }

    sch_dnp, pcb_dnp = dnp_set(sch), dnp_set(pcb)
    result.dnp_designators = sorted(sch_dnp | pcb_dnp)
    # PCB 侧常不带 Add into BOM 属性（官方样本即如此），仅当 PCB 侧
    # 存在任一 DNP 标记时才做双向一致性比较，避免误报。
    if pcb_dnp:
        for des in sorted(sch_dnp ^ pcb_dnp):
            where = "原理图" if des in sch_dnp else "PCB"
            emit("dnp_mismatch", des,
                 f"DNP（不装配）标记仅出现在{where}侧，两侧不一致")

    # 规则 6：BOM 过期校验（与已提交 BOM 比对增/删/改）
    explicit_bom = bom_path or config.get("bom_path")
    resolved_bom = explicit_bom or os.path.join(project.path, "bom.csv")
    result.stats["bom_rows"] = len(generate_bom_rows(project))
    if os.path.isfile(resolved_bom):
        result.stats["bom_file"] = resolved_bom
        try:
            with open(resolved_bom, encoding="utf-8-sig",
                      newline="") as fh:
                committed_text = fh.read()
        except OSError as exc:
            raise ParseError(
                f"无法读取 BOM 文件 {resolved_bom}: {exc}") from exc
        try:
            diffs = diff_bom(project, committed_text, resolved_bom)
        except ParseError as exc:
            emit("bom_stale", "-", str(exc))
        else:
            for des, message in diffs:
                emit("bom_stale", des, message)
    elif explicit_bom:
        raise ParseError(f"指定的 BOM 文件不存在: {explicit_bom}")
    # 默认 bom.csv 不存在：跳过，不报错

    result.issues.sort(key=lambda i: (i.level != "error", i.rule, i.designator))
    return result
