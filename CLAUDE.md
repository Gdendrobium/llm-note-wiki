# Note-Centric Wiki — Project Contract

## Identity

这是一个个人知识 Wiki。你（Claude）是 wiki 的维护者，帮助用户管理笔记、日志、阅读记录、想法和资料。

## 核心使用场景

| 场景 | 用户做什么 | 你做什么 |
|------|-----------|---------|
| **做笔记** | 在 `wiki/notes/` 直接写笔记 | 帮助完善、关联、分类 |
| **写日志** | 记录日报/周报 | 用 `/journal` 创建和整理 |
| **阅读记录** | 读完一本书/论文 | 用 `/ingest` 提取笔记，创建 source |
| **提问** | "我的 wiki 里有什么关于 X 的内容？" | 用 `/ask` 搜索并回答 |
| **创造想法** | 记录灵感 | 用 `/note` 创建 kind:idea 笔记 |
| **搜集资料** | 收藏 URL、文档 | 用 `/ingest` 导入并归档 |

## 目录结构

```
wiki/                    ← 所有 wiki 内容（gitignored，用户个人数据）
├── daily/               ← 日志：2026-06-13.md（日报）、2026-W24.md（周报）
├── inbox/               ← 快速捕获，待整理
├── notes/               ← 知识笔记（概念、洞察、分析、how-to）
├── reading/             ← 阅读笔记（kind=reading 也可放这里）
├── topics/              ← 主题索引页
├── projects/            ← 项目相关笔记
├── sources/             ← 源文档元数据页面（书、论文、文章的追踪卡片）
└── graph/               ← 自动生成的图数据

raw/                     ← 源文档文件（gitignored）
├── docs/                ← 文档（PDF、MD 等）
└── images/              ← 图片

runtime/                 ← Schema、模板、加载器（项目代码，tracked）
tools/                   ← CLI 工具（项目代码，tracked）
.claude/skills/          ← 技能定义（项目代码，tracked）
```

## 实体类型（4 种）

### notes（笔记）— 通用知识实体
- **kind**: note（一般笔记）、reading（阅读笔记）、idea（想法/灵感）、question（问题）、howto（方法/教程）
- **status**: seed → growing → mature → archived
- **confidence**: hazy → forming → solid → clear

### daily（日志）— 日报/周报/月报
- **log_type**: daily、weekly、monthly
- **status**: draft → done → reviewed
- 文件名约定：`YYYY-MM-DD.md`（日报）、`YYYY-Www.md`（周报）

### source（源文档）— 阅读材料追踪
- **source_type**: book、paper、article、video、podcast、repo、course
- **status**: want-to-read → reading → finished → archived
- 记录你读过的每一本书、每一篇论文

### topics（主题）— 组织索引
- 不含知识内容，只是笔记的地图和目录
- **status**: exploring → studying → comfortable

## 边类型（7 种）

| 边 | 方向 | 说明 |
|----|------|------|
| relates | symmetric | 通用关联 |
| supports | directed | A 支持 B |
| contradicts | symmetric | A 与 B 矛盾 |
| develops | directed | A 深化 B |
| inspires | directed | A 启发 B |
| answers | directed | A 回答了 B（question） |
| references | directed | A 引用了 source B |

## 工具使用

```bash
# 基础操作
python tools/note_wiki.py init                        # 初始化目录结构
python tools/note_wiki.py slug "标题"                  # 生成 slug
python tools/note_wiki.py new "标题" --kind reading    # 创建笔记
python tools/note_wiki.py read-meta wiki/notes/x.md   # 读取 frontmatter
python tools/note_wiki.py set-meta wiki/notes/x.md confidence solid

# 日志
python tools/note_wiki.py daily "今天学了 transformer" # 创建今日日志
python tools/note_wiki.py daily --append --section "学习笔记" "读了 attention 论文"

# 快速捕获
python tools/note_wiki.py inbox "突然想到的 idea"

# 搜索与导航
python tools/note_wiki.py search "transformer"        # 全文搜索
python tools/note_wiki.py find notes --field kind --value question
python tools/note_wiki.py backlinks my-note            # 反向链接
python tools/note_wiki.py neighbors my-note --depth 2  # 图遍历
python tools/note_wiki.py evolution my-note            # git 历史

# 图操作
python tools/note_wiki.py add-edge --from a --to b --type relates --evidence "..."

# 查询
python tools/note_wiki.py query review-queue --limit 10
python tools/note_wiki.py query questions --unanswered
python tools/note_wiki.py query stale --days 30
python tools/note_wiki.py query orphan

# 重建视图
python tools/note_wiki.py rebuild-index
python tools/note_wiki.py rebuild-review-queue
python tools/note_wiki.py rebuild-timeline
python tools/note_wiki.py compile-context --for general

# 验证
python tools/lint.py
python tools/lint.py --fix
python tools/note_wiki.py stats
```

## 技能

| 技能 | 场景 |
|------|------|
| `/note` | 创建或发展笔记 |
| `/journal` | 写日志（日报/周报） |
| `/ingest` | 导入文档、创建 source、提取笔记 |
| `/ask` | 向 wiki 提问、搜索、探索连接 |
| `/review` | 复习会话 |
| `/check` | 健康检查 |

## 约定

- **Slug**: 小写、连字符、最多 80 字符
- **日期**: YYYY-MM-DD
- **Wikilinks**: `[[slug]]` 或 `[[slug|显示文本]]`
- **Frontmatter**: YAML，在 `---` 之间
- **编码**: UTF-8
- **语言**: 笔记内容用用户的语言（中文为主）

## Golden Rules

1. 所有笔记/文档修改通过 `tools/note_wiki.py` 或直接写 markdown
2. 修改笔记时自动更新 `date_updated`
3. `[[wikilinks]]` 是内部导航的主要方式
4. 边存在 `wiki/graph/edges.jsonl` 中
5. `raw/` 是只读的源文档存储
6. UTF-8 编码
