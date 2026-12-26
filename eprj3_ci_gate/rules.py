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
    "missing_side": "error",
    "bom_required": "error",
    "cross_side_attr_mismatch": "warning",
}

RULE_TITLES = {
    "sch_pcb_mismatch": "原理图与 PCB 位号不一致",
    "duplicate_designator": "重复位号",
    "missing_footprint": "缺封装",
    "missing_supplier_part": "缺嘉立创编号",
    "dnp_mismatch": "DNP 不装配标记不一致",
    "bom_stale": "BOM 过期（与工程不一致）",
    "missing_side": "整侧图纸缺失（原理图或 PCB）",
    "bom_required": "已纳入 BOM 管理但 BOM 文件缺失",
    "cross_side_attr_mismatch": "原理图与 PCB 同位号器件属性不一致",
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


UUID_LIKE = re.compile(r"^[0-9a-f]{32}(_.+)?$", re.I)

# 跨侧比对字段：(属性名, 中文名, 大小写不敏感?)
# 只比语义字段。Footprint 是 UUID：H610 实测 56 个位号两侧
# UUID 不同（PCB 侧带 _eNNNN 实例后缀的派生副本），其中 46 个
# Supplier Footprint 相同——UUID 不同不等于封装不同，不能作
# 判据。封装以 Supplier Footprint（名称）为准；无此字段时
# 若两侧 Footprint 都是名称形态（非 UUID）才比名称。
CROSS_SIDE_FIELDS = (
    ("Supplier Footprint", "封装", True),
    ("Supplier Part", "嘉立创编号", True),
    ("Manufacturer Part", "制造商型号", True),
    ("Value", "器件值", True),
)


def _norm_attr(value, case_insensitive=True):
    text = str(value or "").strip()
    text = re.sub(r"\s+", " ", text)
    # 全角转半角（中文输入习惯）
    text = "".join(
        chr(ord(ch) - 0xFEE0) if "\uFF01" <= ch <= "\uFF5E" else ch
        for ch in text)
    return text.lower() if case_insensitive else text


def _side_values(project, comps, field_name, case_insensitive):
    return {
        _norm_attr(a.get(field_name), case_insensitive)
        for a in _merged_list(project, comps)
    } - {""}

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
        "project_index_error": project.index_error,
    }

    def emit(rule, designator, message):
        level = levels.get(rule, "error")
        if level != "off":
            result.issues.append(Issue(rule, level, designator, message))

    # 规则 0：整侧缺失。默认要求原理图与 PCB 两侧都存在
    # （require_both_sides，默认 true）：误删整侧文件时位号
    # 一致性无从比较，必须红灯而不是跳过。单侧工程（只画
    # 原理图或只做 PCB）可在配置里设 require_both_sides=false，
    # 或规则 missing_side 设为 warning/off。
    if config.get("require_both_sides", True):
        if not project.sch_files or not sch:
            emit("missing_side", "-",
                 "未找到原理图器件（sch/**/*.esch2 缺失或无位号），"
                 "无法做一致性检查；单侧工程请设 "
                 "require_both_sides=false")
        if not project.pcb_files or not pcb:
            emit("missing_side", "-",
                 "未找到 PCB 器件（pcb/*.epcb2 缺失或无位号），"
                 "无法做一致性检查；单侧工程请设 "
                 "require_both_sides=false")

    # 规则 1：原理图 ↔ PCB 位号双向差异（豁免 Convert to PCB=no）。
    # 豁免按全部单元判定：多单元器件每个单元都标 no 才整位号
    # 豁免，任一单元需要转 PCB 就正常检查（v0.6 修复 any() 漏报）。
    if sch and pcb:
        convert_no = set()
        for des, comps in sch.items():
            if comps and all(_is_no(a.get("Convert to PCB"))
                             for a in _merged_list(project, comps)):
                convert_no.add(des)
        for des in sorted(set(sch) - set(pcb) - convert_no):
            emit("sch_pcb_mismatch", des,
                 "原理图中有此位号，但 PCB 中没有（改了原理图未同步 PCB？）")
        for des in sorted(set(pcb) - set(sch)):
            emit("sch_pcb_mismatch", des,
                 "PCB 中有此位号，但原理图中没有")

    # 规则 2：重复位号。
    # 合法复用只有多单元器件：原理图侧同一物理器件的多个符号
    # 单元共用位号。H610 真实样本中这类实例同 Device、带
    # "Multi-Part Group" 属性（值可为空），且 partId 带 ".N"
    # 单元后缀（如 C_ADL_S_CPU_EXT_7.3）。判定：同 Device 且
    # （全部带 Multi-Part Group 属性、非空组值一致、partId
    # 不重复，或 partId 同前缀不同 ".N" 后缀）才放行；两个
    # 独立实例即使同 Device、同 partId 也报错，不同组误用
    # 同位号也报错（v0.6 补组值核对；组值全空或仅一个非空
    # 视为未提供组信息，不误报，兼容 H610 空值）。PCB 侧
    # 一个位号只应有一个封装实例，多实例一律报错。局限：
    # 若 EDA 导出丢失 Multi-Part Group 且 partId 无单元
    # 后缀，多单元器件会被误报，可将本规则降为 warning。
    def _is_multi_part(comps):
        attrs_list = _merged_list(project, comps)
        if all("Multi-Part Group" in a for a in attrs_list):
            groups = {str(a.get("Multi-Part Group", "") or "").strip()
                      for a in attrs_list}
            groups.discard("")
            if len(groups) > 1:
                return False
            return len({c.part_id for c in comps}) == len(comps)
        bases, suffixes = set(), set()
        for c in comps:
            m = re.match(r"^(.+)\.(\d+)$", c.part_id or "")
            if not m:
                return False
            bases.add(m.group(1))
            suffixes.add(m.group(2))
        return len(bases) == 1 and len(suffixes) == len(comps)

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
            elif side_name == "PCB":
                emit("duplicate_designator", des,
                     f"PCB 中位号 {des} 有 {len(comps)} 个封装实例，"
                     "一个位号只应对应一个封装")
            elif not _is_multi_part(comps):
                emit("duplicate_designator", des,
                     f"原理图中位号 {des} 被 {len(comps)} 个独立实例共用"
                     "（同器件重复放置？多单元器件应带 "
                     "Multi-Part Group 属性或 partId 单元后缀）")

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
    # 逐位号判定可比性：PCB 侧该器件提供了 Add into BOM 属性
    # （合并器件层后存在且非空）才比较——PCB 明确标 yes 而
    # 原理图标 no 也要报；PCB 完全无此属性（部分导出如此）
    # 则跳过该位号，避免误报。
    def _pcb_dnp_comparable(des):
        return any(
            str(a.get("Add into BOM", "") or "").strip()
            for a in _merged_list(project, pcb.get(des, [])))

    for des in sorted(set(sch) & set(pcb)):
        if not _pcb_dnp_comparable(des):
            continue
        if (des in sch_dnp) != (des in pcb_dnp):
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
    elif config.get("require_bom", False):
        # 已纳入 BOM 管理的项目删掉 bom.csv 不能绕过门禁
        emit("bom_required", "-",
             f"require_bom 已启用但 BOM 文件不存在: {resolved_bom}，"
             "请生成并提交 BOM，或关闭 require_bom")
    # 默认 bom.csv 不存在且未启用 require_bom：跳过，不报错


    # 规则 7：跨侧器件属性比对（v0.8，可选，默认 warning）。
    # 同位号两侧都明确提供某语义字段且归一化后不同才报；
    # 一侧缺失/为空不报，避免缺省属性误报。H610 实测
    # 1060 位号四字段零命中，故默认开启但只 warning，
    # 团队可升 error 或 cross_side_attrs=false 关闭。
    # Convert to PCB=no（全部单元）豁免；单侧位号归规则 1，
    # 不重复报；同位号同字段只报一条（多单元聚合集合比对）。
    if config.get("cross_side_attrs", True) and sch and pcb:
        for des in sorted(set(sch) & set(pcb)):
            sch_attrs = _merged_list(project, sch[des])
            if sch_attrs and all(_is_no(a.get("Convert to PCB"))
                                 for a in sch_attrs):
                continue
            for field_name, label, ci in CROSS_SIDE_FIELDS:
                sv = _side_values(project, sch[des], field_name, ci)
                pv = _side_values(project, pcb[des], field_name, ci)
                if sv and pv and sv != pv:
                    emit("cross_side_attr_mismatch", des,
                         f"{label}（{field_name}）两侧不一致："
                         f"原理图 {'/'.join(sorted(sv))}，"
                         f"PCB {'/'.join(sorted(pv))}"
                         "（改了一侧未同步另一侧？）")
            # 封装名称形态兜底：无 Supplier Footprint 时，
            # 两侧 Footprint 都是名称（非 UUID）才比
            if not _side_values(project, sch[des],
                                "Supplier Footprint", True) or \
               not _side_values(project, pcb[des],
                                "Supplier Footprint", True):
                sv = {v for v in _side_values(
                    project, sch[des], "Footprint", True)
                    if not UUID_LIKE.match(v)}
                pv = {v for v in _side_values(
                    project, pcb[des], "Footprint", True)
                    if not UUID_LIKE.match(v)}
                if sv and pv and sv != pv:
                    emit("cross_side_attr_mismatch", des,
                         f"封装（Footprint）两侧不一致："
                         f"原理图 {'/'.join(sorted(sv))}，"
                         f"PCB {'/'.join(sorted(pv))}")

    result.issues.sort(key=lambda i: (i.level != "error", i.rule, i.designator))
    return result
