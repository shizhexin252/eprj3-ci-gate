# .eprj3 格式笔记（解析依据）

本工具离线解析嘉立创 EDA 专业版 `.eprj3` 工程目录，零第三方依赖。
以下结构为实测结论（官方样本工程验证，样本不随本仓库分发）。

## 工程目录

```
<工程名>/
├── <工程名>.eprj3        # 索引 JSON（name 等元数据）
├── sch/<原理图>/<图页>.esch2
└── pcb/<PCB名>.epcb2
```

## 记录格式

源码文件逐行记录，每行两个 JSON 以 `||` 分隔、行尾 `|`：

```
{"type":"COMPONENT","ticket":3,"id":"e4294"}||{"partId":"...","x":350,...}|
{"type":"ATTR","ticket":5,"id":"e4298"}||{"parentId":"e4294","key":"Designator","value":"CPU1",...}|
```

关键结构：

1. **一个文件内嵌多个文档**：`DOCHEAD{docType, uuid}` 开启一个文档，
   后续记录归属该文档直到下一个 DOCHEAD。docType 包括 SCH_PAGE、PCB、
   DEVICE、SYMBOL、FOOTPRINT 等。已放置器件只在 SCH_PAGE / PCB 文档里；
   DEVICE 是内嵌器件库文档。
2. **ATTR 关联**：ATTR 的 `parentId` 是所属 COMPONENT 的 id（同文件、
   同文档内）。parentId 为空的是库模板记录，须过滤。
3. **ID 只在文档内唯一**：COMPONENT id 跨图页重复，必须以
   （文件， 文档， id）为键。
4. **属性分两层**：实例 ATTR（Designator、Supplier Part、Device 等）+
   内嵌 DEVICE 文档 `META.attributes`（Footprint、Add into BOM、
   Convert to PCB 等默认值），实例通过 `Device` 属性的 uuid 引用
   DEVICE 文档。合并规则：实例非空值覆盖器件默认值。只看实例层会
   大量误报缺封装。
5. **Footprint 是 UUID** 不是封装名；封装名在器件的
   `Supplier Footprint` 属性里（0603、SOT-23 等，官方大样本
   1060 个位号中 1004 个有此属性）。BOM 封装列优先用它，
   没有时回退 UUID。缺失检查对 Footprint 判空。
6. **日志式最终一致性**：同文档内同 type+id 多条记录保留 ticket
   最大者；删除记录的 body 为空字符串 `""`。不处理去重会读到已删器件。
7. 无 Designator 属性的 COMPONENT 是电源/地/网络端口/图纸符号，
   不算器件，过滤。

## 字段映射

| 目标字段 | 来源 |
|---|---|
| 位号 | 实例 ATTR `Designator`（多部件器件共享位号，按位号去重） |
| 封装 | `Supplier Footprint`（封装名）优先；`Footprint`（UUID）回退 |
| 嘉立创编号 | `Supplier Part`，形如 `C25879` |
| DNP 不装配 | `Add into BOM` = no |
| 不转 PCB | `Convert to PCB` = no（一致性检查豁免） |
| 器件身份 | 实例 ATTR `Device`（uuid）；同位号多部件应同 Device |
| 器件值/名称 | `Value` 优先；`Name` 形如 `={Manufacturer Part}` 时解析引用；回退 DEVICE 标题 |
