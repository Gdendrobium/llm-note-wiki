# Note-Centric Wiki

个人知识 Wiki —— 做笔记、写日志、记录阅读、提问、创造想法、搜集资料。

## Quick Start

```bash
pip install -e .
python tools/note_wiki.py init
```

然后在 Claude Code 中使用技能：
- `/note` — 创建笔记
- `/journal` — 写日志
- `/ingest` — 导入文档
- `/ask` — 向 wiki 提问

## 目录结构

```
wiki/               ← 你的所有知识（gitignored）
├── daily/          ← 日志（日报/周报）
├── inbox/          ← 快速捕获
├── notes/          ← 知识笔记
├── reading/        ← 阅读笔记
├── topics/         ← 主题索引
├── projects/       ← 项目笔记
├── sources/        ← 源文档追踪
└── graph/          ← 图数据

raw/                ← 源文档（gitignored）
runtime/            ← Schema + 模板 + 加载器（tracked）
tools/              ← CLI 工具（tracked）
.claude/skills/     ← Claude Code 技能（tracked）
```

## 4 种实体类型

| 类型 | 用途 | 示例 |
|------|------|------|
| **notes** | 通用知识笔记 | 概念、洞察、想法、问题、教程 |
| **daily** | 日志 | 日报、周报、月报 |
| **source** | 源文档追踪 | 读过的书、论文、文章 |
| **topics** | 主题索引 | "Transformer 架构"、"认知偏误" |

## CLI 工具

```bash
# 笔记操作
python tools/note_wiki.py new "Attention 机制" --kind note
python tools/note_wiki.py slug "Attention 本质上是软查询"
python tools/note_wiki.py read-meta wiki/notes/my-note.md
python tools/note_wiki.py set-meta wiki/notes/my-note.md confidence solid

# 日志
python tools/note_wiki.py daily "今天学了 transformer"
python tools/note_wiki.py daily --append --section "学习笔记" "读了 attention 论文"

# 快速捕获
python tools/note_wiki.py inbox "突然想到的 idea"

# 搜索
python tools/note_wiki.py search "transformer"
python tools/note_wiki.py find notes --field kind --value question
python tools/note_wiki.py backlinks my-note
python tools/note_wiki.py neighbors my-note --depth 2
python tools/note_wiki.py evolution my-note

# 图操作
python tools/note_wiki.py add-edge --from a --to b --type relates

# 查询
python tools/note_wiki.py query review-queue
python tools/note_wiki.py query questions --unanswered
python tools/note_wiki.py query stale --days 30
python tools/note_wiki.py query orphan

# 重建视图
python tools/note_wiki.py rebuild-index
python tools/note_wiki.py rebuild-review-queue
python tools/note_wiki.py rebuild-timeline
python tools/note_wiki.py stats

# 验证
python tools/lint.py [--fix] [--json]
```

## 技能（Claude Code Skills）

| 技能 | 描述 |
|------|------|
| `/note` | 创建或发展笔记 |
| `/journal` | 写日志（日报/周报/月报） |
| `/ingest` | 导入文档、创建 source、提取笔记 |
| `/ask` | 向 wiki 提问、搜索、探索连接 |
| `/review` | 复习会话 |
| `/check` | 健康检查 |

## License

Personal use.
