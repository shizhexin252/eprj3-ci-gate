"""离线解析嘉立创 EDA 专业版 .eprj3 工程目录（零第三方依赖）。

格式要点（见 docs/format-notes.md）：
- 工程目录含 <名>.eprj3 索引 JSON、sch/**/*.esch2、pcb/*.epcb2。
- 源码文件逐行记录：{header-json}||{body-json}|，header 含 type/ticket/id。
- 一个文件内嵌多个文档，DOCHEAD{docType, uuid} 开启一个文档，后续记录
  归属该文档直到下一个 DOCHEAD。已放置器件只在 SCH_PAGE / PCB 文档里；
  DEVICE 是内嵌器件库文档，其 META.attributes 是器件默认属性。
- ATTR body 的 parentId 是所属 COMPONENT 的 id（同文件、同文档内）；
  parentId 为空的是库模板记录，过滤。
- COMPONENT id 只在文档内唯一，必须以（文件, 文档, id）为键。
- 工程文件是日志式最终一致性：同文档内同 type+id 多条记录保留 ticket
  最大者；删除记录的 body 为空字符串 ""。
"""
from __future__ import annotations

import glob
import json
import os
from dataclasses import dataclass, field


class ParseError(Exception):
    """工程目录不存在、结构不完整等解析级错误（CLI 退出码 2）。"""


@dataclass
class Record:
    type: str
    ticket: int
    id: str
    body: dict
    doc_type: str = ""
    doc_uuid: str = ""


@dataclass
class Component:
    """一个已放置器件实例（原理图或 PCB 侧）。"""

    source: str  # "sch" | "pcb"
    file: str
    comp_id: str
    part_id: str = ""
    attrs: dict = field(default_factory=dict)  # 实例 ATTR（已合并 inline attrs）

    @property
    def designator(self) -> str:
        return str(self.attrs.get("Designator", "") or "").strip()


@dataclass
class Project:
    path: str
    name: str = ""
    sch_components: list = field(default_factory=list)
    pcb_components: list = field(default_factory=list)
    # DEVICE 默认属性按来源分开保存（uuid -> META.attributes +_title）。
    # 两侧内嵌属性可能已不一致，合并成一份会让 PCB 侧覆盖原理图侧，
    # 掩盖原理图缺封装 / BOM 变更（v0.6 修复）。
    sch_devices: dict = field(default_factory=dict)
    pcb_devices: dict = field(default_factory=dict)
    sch_files: list = field(default_factory=list)
    pcb_files: list = field(default_factory=list)
    skipped_lines: int = 0
    skipped_details: list = field(default_factory=list)  # [(文件, 行号)]

    @property
    def devices(self) -> dict:
        """兼容旧字段：指向原理图侧 DEVICE 属性（BOM 以原理图为准）。"""
        return self.sch_devices

    @devices.setter
    def devices(self, value: dict) -> None:
        self.sch_devices = value

    def merged_attrs(self, comp: Component) -> dict:
        """实例属性覆盖本侧 DEVICE 默认属性（实例空值不覆盖）。

        只读器件所在侧（sch/pcb）的 DEVICE 文档，不跨侧借用：
        原理图器件的封装等属性以原理图内嵌库为准，PCB 侧同 UUID
        的属性不同也不能替它补齐。BOM 由原理图组件生成，
        因此 BOM 字段天然以原理图为准。
        """
        side_devices = (self.pcb_devices if comp.source == "pcb"
                        else self.sch_devices)
        dev = side_devices.get(str(comp.attrs.get("Device", "") or ""), {})
        merged = dict(dev)
        merged.update(
            {k: v for k, v in comp.attrs.items() if v not in ("", None)}
        )
        return merged


def _parse_line(line: str):
    """解析一行记录，返回 (header, body_dict_or_None_if_deleted) 或 None。"""
    line = line.strip()
    if not line:
        return None
    head, sep, rest = line.partition("||")
    if not sep:
        return None
    body_text = rest[:-1] if rest.endswith("|") else rest
    body_text = body_text.strip()
    try:
        header = json.loads(head)
    except json.JSONDecodeError:
        return None
    # header 必须是对象且含非空字符串 type。[]||{}| 这类合法 JSON
    # 行若不验证，后续 header.get 会抛未捕获 AttributeError，
    # 绕过严格解析的文件+行号报告与退出码 2（v0.6 修复）。
    if not isinstance(header, dict):
        return None
    if not isinstance(header.get("type"), str) or not header["type"].strip():
        return None
    if body_text in ("", '""'):
        return header, None  # 删除记录
    try:
        body = json.loads(body_text)
    except json.JSONDecodeError:
        return None
    if body == "":
        return header, None
    if not isinstance(body, dict):
        body = {"_value": body}
    return header, body


def parse_source_file_detailed(path: str):
    """解析一个 .esch2/.epcb2 文件，返回去重后的 Record 列表与跳过行数。
    坏行明细（文件/行号）见 parse_source_file_detailed。

    去重键为（文档身份, type, id），保留 ticket 最大者；ticket 最大者
    若是删除记录（空 body），该记录整体消失。
    文档身份优先用 DOCHEAD 的 uuid，无 uuid 时用 docType+出现序号。
    """
    best: dict = {}
    order: list = []
    skipped = 0
    skipped_details = []
    doc_type = ""
    doc_uuid = ""
    doc_seq = -1
    with open(path, encoding="utf-8", errors="replace") as fh:
        for lineno, line in enumerate(fh, 1):
            if not line.strip():
                continue
            parsed = _parse_line(line)
            if parsed is None:
                skipped += 1
                skipped_details.append((path, lineno))
                continue
            header, body = parsed
            rtype = str(header.get("type", ""))
            ticket = header.get("ticket", 0)
            try:
                ticket = int(ticket)
            except (TypeError, ValueError):
                ticket = 0
            if rtype == "DOCHEAD":
                doc_seq += 1
                if body is None:
                    doc_type, doc_uuid = "", ""
                    continue
                doc_type = str(body.get("docType", "") or "")
                doc_uuid = str(body.get("uuid", "") or "")
                # DOCHEAD 本身也保留，便于上层感知文档边界
                rec = Record(rtype, ticket, str(header.get("id", "")),
                             body, doc_type, doc_uuid)
                key = (doc_uuid or f"{doc_type}#{doc_seq}", rtype, rec.id)
                if key not in best:
                    order.append(key)
                if key not in best or ticket >= best[key].ticket:
                    best[key] = rec
                continue
            rid = str(header.get("id", ""))
            doc_key = doc_uuid or f"{doc_type}#{doc_seq}"
            key = (doc_key, rtype, rid)
            if key not in best:
                order.append(key)
                best[key] = None  # 占位保序
            prev = best[key]
            if prev is None or ticket >= prev.ticket:
                if body is None:
                    best[key] = Record(rtype, ticket, rid, {}, doc_type,
                                       doc_uuid)
                    best[key].body = None  # type: ignore[assignment]
                else:
                    best[key] = Record(rtype, ticket, rid, body, doc_type,
                                       doc_uuid)
    records = [best[k] for k in order
               if best[k] is not None and best[k].body is not None]
    return records, skipped, skipped_details


def parse_source_file(path: str):
    records, skipped, _details = parse_source_file_detailed(path)
    return records, skipped


def _extract(records_by_file, wanted_doc_types, source):
    """从多文件记录中提取已放置器件与 DEVICE 默认属性。"""
    components = []
    devices = {}
    for path, records in records_by_file:
        fname = os.path.basename(path)
        pending_attrs: dict = {}  # (doc_uuid, comp_id) -> {key: value}
        comps_in_file = []
        for rec in records:
            if rec.type == "META" and rec.doc_type == "DEVICE" and rec.doc_uuid:
                attrs = dict(rec.body.get("attributes", {}) or {})
                attrs.setdefault("_title", rec.body.get("title", ""))
                devices[rec.doc_uuid] = attrs
            elif rec.doc_type in wanted_doc_types and rec.type == "COMPONENT":
                comp = Component(
                    source=source,
                    file=fname,
                    comp_id=rec.id,
                    part_id=str(rec.body.get("partId", "") or ""),
                    attrs=dict(rec.body.get("attrs", {}) or {}),
                )
                comps_in_file.append((rec.doc_uuid, comp))
            elif rec.doc_type in wanted_doc_types and rec.type == "ATTR":
                parent = str(rec.body.get("parentId", "") or "")
                if not parent:
                    continue  # 库模板记录
                key = str(rec.body.get("key", "") or "")
                if key:
                    pending_attrs.setdefault((rec.doc_uuid, parent), {})[key] = \
                        rec.body.get("value", "")
        for doc_uuid, comp in comps_in_file:
            extra = pending_attrs.get((doc_uuid, comp.comp_id), {})
            merged = dict(comp.attrs)
            merged.update(extra)
            comp.attrs = merged
            components.append(comp)
    return components, devices


def load_project(path: str, allow_skipped_lines: bool = False) -> Project:
    """加载 .eprj3 工程目录。结构不完整时抛 ParseError。

    默认严格：任一源文件存在格式错误的记录行即抛 ParseError
    （报告文件与行号，CLI 退出码 2），避免坏行恰是器件/属性
    记录时检查假通过。旧工程迁移可传 allow_skipped_lines=True
    或配置 allow_skipped_lines / CLI --allow-skipped-lines 放宽，
    此时坏行计入 skipped_lines 并在报告统计中可见。
    """
    if not os.path.isdir(path):
        raise ParseError(f"工程目录不存在或不是目录: {path}")
    sch_files = sorted(
        glob.glob(os.path.join(path, "sch", "**", "*.esch2"), recursive=True)
    )
    pcb_files = sorted(glob.glob(os.path.join(path, "pcb", "*.epcb2")))
    if not sch_files and not pcb_files:
        raise ParseError(
            f"在 {path} 下未找到 sch/**/*.esch2 或 pcb/*.epcb2，"
            "请确认这是 .eprj3 工程目录"
        )
    project = Project(path=path, sch_files=sch_files, pcb_files=pcb_files)

    index_files = sorted(glob.glob(os.path.join(path, "*.eprj3")))
    if index_files:
        try:
            with open(index_files[0], encoding="utf-8", errors="replace") as fh:
                index = json.load(fh)
            project.name = str(index.get("name", "") or "")
        except (OSError, json.JSONDecodeError):
            pass
    if not project.name:
        project.name = os.path.basename(os.path.abspath(path))

    sch_records, pcb_records = [], []
    for f in sch_files:
        records, skipped, details = parse_source_file_detailed(f)
        project.skipped_lines += skipped
        project.skipped_details.extend(details)
        sch_records.append((f, records))
    for f in pcb_files:
        records, skipped, details = parse_source_file_detailed(f)
        project.skipped_lines += skipped
        project.skipped_details.extend(details)
        pcb_records.append((f, records))
    if project.skipped_details and not allow_skipped_lines:
        shown = "、".join(
            f"{os.path.basename(f)}:{n}"
            for f, n in project.skipped_details[:10])
        more = (f" 等共 {len(project.skipped_details)} 处"
                if len(project.skipped_details) > 10 else "")
        raise ParseError(
            f"工程源文件存在 {len(project.skipped_details)} 行格式错误"
            f"记录（{shown}{more}），已拒绝放行；确认无害后可用"
            " --allow-skipped-lines 或配置 allow_skipped_lines 放宽")

    sch_comps, sch_devices = _extract(sch_records, {"SCH_PAGE"}, "sch")
    pcb_comps, pcb_devices = _extract(pcb_records, {"PCB"}, "pcb")
    project.sch_components = sch_comps
    project.pcb_components = pcb_comps
    project.sch_devices = sch_devices
    project.pcb_devices = pcb_devices
    return project
