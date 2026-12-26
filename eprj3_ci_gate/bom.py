"""标准 BOM 生成与过期校验（零第三方依赖）。

BOM 由原理图器件生成（无原理图时用 PCB 侧），按
「器件值/名称 + 封装 + 嘉立创编号 + DNP」聚合，同组位号合并一行。

封装列：优先用器件的 ``Supplier Footprint`` 属性（真实工程中是
0603、SOT-23 这类封装名）；没有该属性时回退到 ``Footprint``
属性的 UUID（如实输出，不编造名称）；两者都空则留空。

已提交 BOM 的比对容忍 CRLF 行尾、末尾空行、单元格首尾空白，
且按表头名识别列、容忍列序不同；表头缺列/多列/重复列时明确报错。
"""
from __future__ import annotations

import csv
import io
import re

from .parser import ParseError

BOM_HEADERS = ["位号", "数量", "器件值/名称", "封装", "嘉立创编号", "DNP"]

# 表头别名：已提交 BOM 用英文表头也能识别
_HEADER_ALIASES = {
    "位号": "位号", "designator": "位号", "designators": "位号",
    "数量": "数量", "quantity": "数量", "qty": "数量", "count": "数量",
    "器件值/名称": "器件值/名称", "值": "器件值/名称", "名称": "器件值/名称",
    "value": "器件值/名称", "name": "器件值/名称",
    "封装": "封装", "footprint": "封装",
    "嘉立创编号": "嘉立创编号", "supplier part": "嘉立创编号",
    "lcsc part": "嘉立创编号", "c编号": "嘉立创编号",
    "dnp": "DNP", "不装配": "DNP",
}

# 已提交 BOM 的 DNP 列取值（strip + lower 后比对，v0.9）：
# 生成 BOM 只写 "DNP" 或空；手写/外部导出常见中英文值一并接受，
# 其余未知值（如拼错的 DNPP、yse）明确报错带 CSV 行号，
# 不再静默当作「装配」。单字母 t/f 歧义大，不接受。
_DNP_TRUE = frozenset(
    ("dnp", "yes", "y", "true", "1", "是", "不装配", "不焊"))
_DNP_FALSE = frozenset(
    ("", "no", "n", "false", "0", "否", "装配"))


def _parse_dnp(raw, source, lineno):
    value = str(raw or "").strip().lower()
    if value in _DNP_TRUE:
        return True
    if value in _DNP_FALSE:
        return False
    raise ParseError(
        f"BOM 文件 {source} 第 {lineno} 行 DNP 值 {raw!r} 无法识别，"
        f"应为真值 {sorted(_DNP_TRUE)}、假值 "
        f"{sorted(v for v in _DNP_FALSE if v)} 或空（装配）")


_NATURAL = re.compile(r"(\d+)")


def natural_key(designator: str):
    """位号自然序：R2 < R10。"""
    parts = _NATURAL.split(str(designator))
    return tuple(
        (0, int(p), "") if p.isdigit() else (1, 0, p) for p in parts
    )


def _is_no(value) -> bool:
    return str(value or "").strip().lower() in ("no", "false", "0")


def _clean(value) -> str:
    return str(value or "").strip()


def _resolve_name(attrs) -> str:
    """器件值/名称：Value 优先；Name 形如 ={Value} 时解析引用；
    最后回退 DEVICE 标题。"""
    value = _clean(attrs.get("Value"))
    if value:
        return value
    name = _clean(attrs.get("Name"))
    match = re.fullmatch(r"=\{(.+)\}", name)
    if match:
        resolved = _clean(attrs.get(match.group(1)))
        if resolved:
            return resolved
        name = ""
    if name:
        return name
    return _clean(attrs.get("_title"))


def _footprint_display(attrs) -> str:
    """封装名（Supplier Footprint）优先，无则 Footprint UUID。"""
    return _clean(attrs.get("Supplier Footprint")) or _clean(
        attrs.get("Footprint"))


def _designator_records(project):
    """每位号一条记录（多部件同位号合并），返回 {位号: 字段 dict}。"""
    components = project.sch_components or project.pcb_components
    by_des = {}
    for comp in components:
        if comp.designator:
            by_des.setdefault(comp.designator, []).append(comp)
    records = {}
    for des, comps in by_des.items():
        attrs_list = [project.merged_attrs(c) for c in comps]
        # 多部件：各字段取第一个非空值，DNP 任一部件标记即算
        merged = {}
        for attrs in attrs_list:
            for key, val in attrs.items():
                if _clean(val) and not _clean(merged.get(key)):
                    merged[key] = val
        records[des] = {
            "value": _resolve_name(merged),
            "footprint": _footprint_display(merged),
            "supplier_part": _clean(merged.get("Supplier Part")),
            "dnp": any(_is_no(a.get("Add into BOM")) for a in attrs_list),
        }
    return records


def generate_bom_rows(project):
    """生成聚合后的 BOM 行列表（dict，键为 BOM_HEADERS）。"""
    records = _designator_records(project)
    groups = {}
    for des, rec in records.items():
        key = (rec["value"], rec["footprint"],
               rec["supplier_part"], rec["dnp"])
        groups.setdefault(key, []).append(des)
    rows = []
    for (value, footprint, supplier, dnp), designators in groups.items():
        designators.sort(key=natural_key)
        rows.append({
            "位号": ",".join(designators),
            "数量": str(len(designators)),
            "器件值/名称": value,
            "封装": footprint,
            "嘉立创编号": supplier,
            "DNP": "DNP" if dnp else "",
            "_designators": designators,
        })
    rows.sort(key=lambda r: natural_key(r["_designators"][0]))
    return rows


def render_bom_csv(rows) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(BOM_HEADERS)
    for row in rows:
        writer.writerow([row[h] for h in BOM_HEADERS])
    return buf.getvalue()


def generate_bom_csv(project) -> str:
    return render_bom_csv(generate_bom_rows(project))


def parse_bom_csv(text: str, source: str = "bom.csv"):
    """解析已提交 BOM，返回 {位号: 字段 dict}。

    容忍 CRLF、空行、单元格首尾空白与列序不同；
    表头无法识别时抛 ParseError 并说明原因。
    """
    # v0.10：不再预过滤空行再重新编号（空行会让报错行号偏移，
    # 且按物理行过滤会砍坏引号内嵌换行的多行字段）。逐条读
    # 记录、用 reader.line_num 记原始物理行号（多行字段指向
    # 记录结束行），空行在记录级跳过，行号与编辑器一致。
    reader = csv.reader(io.StringIO(text, newline=""))
    rows = []
    for raw in reader:
        if not any(cell.strip() for cell in raw):
            continue
        rows.append((reader.line_num, raw))
    if not rows:
        raise ParseError(f"BOM 文件 {source} 为空")
    header_lineno, header_row = rows[0]
    header = []
    for cell in header_row:
        canonical = _HEADER_ALIASES.get(cell.strip().lower())
        if canonical is None:
            raise ParseError(
                f"BOM 文件 {source} 第 {header_lineno} 行表头无法识别: "
                f"{cell.strip()!r}，应为 {BOM_HEADERS}（列序可不同）"
            )
        header.append(canonical)
    if sorted(header) != sorted(BOM_HEADERS):
        raise ParseError(
            f"BOM 文件 {source} 第 {header_lineno} 行表头应恰好包含 "
            f"{BOM_HEADERS}，实际为 {header}"
        )
    records = {}
    seen_lineno = {}
    for lineno, raw in rows[1:]:
        if len(raw) != len(header):
            raise ParseError(
                f"BOM 文件 {source} 第 {lineno} 行列数 {len(raw)} "
                f"与表头 {len(header)} 不一致"
            )
        row = {h: cell.strip() for h, cell in zip(header, raw)}
        designators = [d.strip() for d in
                       re.split(r"[,，;；\s]+", row["位号"]) if d.strip()]
        if not designators:
            raise ParseError(f"BOM 文件 {source} 第 {lineno} 行位号为空")
        try:
            quantity = int(row["数量"])
        except ValueError:
            raise ParseError(
                f"BOM 文件 {source} 第 {lineno} 行数量 "
                f"{row['数量']!r} 不是整数"
            ) from None
        dnp = _parse_dnp(row["DNP"], source, lineno)
        for des in designators:
            if des in records:
                raise ParseError(
                    f"BOM 文件 {source} 位号 {des} 重复出现："
                    f"第 {seen_lineno[des]} 行与第 {lineno} 行")
            seen_lineno[des] = lineno
            records[des] = {
                "value": row["器件值/名称"],
                "footprint": row["封装"],
                "supplier_part": row["嘉立创编号"],
                "dnp": dnp,
                "quantity": quantity,
                "row_designators": designators,
            }
    return records


def diff_bom(project, committed_text: str, source: str = "bom.csv"):
    """比对工程生成的 BOM 与已提交 BOM。

    返回 [(位号, 说明), ...]，覆盖新增（工程有、BOM 无）、
    删除（BOM 有、工程无）、变更（值/封装/编号/DNP 不同，
    或数量列与位号个数不一致）三类差异。无差异返回 []。
    """
    generated = _designator_records(project)
    committed = parse_bom_csv(committed_text, source)
    diffs = []

    for des in sorted(set(generated) - set(committed), key=natural_key):
        diffs.append((des, "原理图中有此位号，但已提交 BOM 中没有"
                           "（BOM 过期，需重新生成）"))
    for des in sorted(set(committed) - set(generated), key=natural_key):
        diffs.append((des, "已提交 BOM 中有此位号，但原理图中没有"
                           "（BOM 过期，需重新生成）"))

    field_labels = (("value", "器件值/名称"), ("footprint", "封装"),
                    ("supplier_part", "嘉立创编号"))
    for des in sorted(set(generated) & set(committed), key=natural_key):
        gen, com = generated[des], committed[des]
        changes = [
            f"{label} BOM 为 {com[key]!r}、工程为 {gen[key]!r}"
            for key, label in field_labels if gen[key] != com[key]
        ]
        if gen["dnp"] != com["dnp"]:
            changes.append(
                "DNP 标记 BOM 为 {}、工程为 {}".format(
                    "DNP" if com["dnp"] else "装配",
                    "DNP" if gen["dnp"] else "装配"))
        if changes:
            diffs.append((des, "BOM 与工程不一致：" + "；".join(changes)))

    # 数量列自洽性：同一聚合行只报一次（以首位号为代表）
    reported_rows = set()
    for des in sorted(committed, key=natural_key):
        rec = committed[des]
        row_key = tuple(rec["row_designators"])
        if row_key in reported_rows:
            continue
        reported_rows.add(row_key)
        if rec["quantity"] != len(rec["row_designators"]):
            diffs.append((
                rec["row_designators"][0],
                f"BOM 数量列为 {rec['quantity']}，但该行位号有 "
                f"{len(rec['row_designators'])} 个（{','.join(row_key)}）",
            ))
    diffs.sort(key=lambda d: natural_key(d[0]))
    return diffs
