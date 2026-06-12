# Runtime Layer

## Schema Files

- `schema/entities.yaml` — 4 种实体类型：notes（含 kind 字段）、daily、source、topics
- `schema/edges.yaml` — 7 种边类型：relates、supports、contradicts、develops、inspires、answers、references
- `schema/xref.yaml` — 5 条双向链接规则
- `schema/conventions.yaml` — Slug、日期、wikilink、目录、section 约定

## Loader API

`runtime.loader.WikiSchema` 是所有 schema 数据的唯一访问点。

```python
from runtime.loader import WikiSchema
schema = WikiSchema(root_path)

schema.entity_types()           # ["notes", "daily", "source", "topics"]
schema.entity_fields("notes")   # field definitions
schema.enum_values("notes", "kind")  # ["note", "reading", "idea", "question", "howto"]
schema.edge_types()             # ["relates", "supports", ...]
schema.is_symmetric("relates")  # True
schema.render_template("daily", title="...", slug="...", ...)
```

## Templates

- `templates/notes.md.tmpl` — 笔记模板（正文/来源/思考日志/问题）
- `templates/topics.md.tmpl` — 主题模板（概述/笔记地图/学习路径/待探索）
- `templates/daily.md.tmpl` — 日志模板（要点/工作/学习/反思/计划）
- `templates/sources.md.tmpl` — 源文档模板（摘要/引文/观点/关联/评价）
