# Note-Centric Wiki

个人知识 Wiki —— 在 Obsidian 中做笔记，通过 Claude 技能同步状态、生成报告、综合知识。

## Quick Start

```bash
pip install -e .
python tools/note_wiki.py init
```

用 Obsidian 打开 `wiki/` 目录作为工作区，然后在 Claude Code 中使用技能。

## 核心工作流

```
在 Obsidian 中写笔记
        ↓
    /scan          ← 检测新建/修改/删除的笔记，更新活动日志
        ↓
    /report        ← 自动生成日报/周报
    /journal       ← 或手动补充反思和计划
        ↓
    /synthesize    ← 选中多篇笔记，生成综合洞察
```

## 目录结构

```
wiki/               ← 你的所有知识（gitignored）
├── daily/          ← 日志（日报/周报/月报）
├── inbox/          ← 快速捕获
├── notes/          ← 知识笔记
├── reading/        ← 阅读笔记
├── topics/         ← 主题索引
├── projects/       ← 项目笔记
├── sources/        ← 源文档追踪
└── graph/          ← 图数据（scan_state.json, activity_log.jsonl, edges.jsonl）

raw/                ← 源文档（gitignored）
runtime/            ← Schema + 模板 + 加载器（tracked）
tools/              ← CLI 工具（tracked，由技能内部调用）
.claude/skills/     ← Claude Code 技能（tracked）
```

## 4 种实体类型

| 类型 | 用途 | 示例 |
|------|------|------|
| **notes** | 通用知识笔记 | 概念、洞察、想法、问题、教程 |
| **daily** | 日志 | 日报、周报、月报 |
| **source** | 源文档追踪 | 读过的书、论文、文章 |
| **topics** | 主题索引 | "Transformer 架构"、"认知偏误" |

## 技能（Claude Code Skills）

| 技能 | 描述 |
|------|------|
| `/note` | 创建或发展笔记 |
| `/scan` | 扫描 wiki 状态，检测新建/修改/删除的笔记 |
| `/report` | 从活动数据生成日报/周报/月报 |
| `/journal` | 手动写日志（日报/周报/月报） |
| `/synthesize` | 选中多篇笔记生成综合笔记 |
| `/ingest` | 导入文档、创建 source、提取笔记 |
| `/ask` | 向 wiki 提问、搜索、探索连接 |
| `/review` | 复习会话 |
| `/check` | 健康检查 |

## License

Personal use.
