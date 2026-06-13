# Note-Centric Wiki — Project Contract

## Identity

这是一个个人知识 Wiki。你（Claude）是 wiki 的维护者，帮助用户管理笔记、日志、阅读记录、想法和资料。

## 用户配置

```yaml
user_name: Gdendrobium
ai_name: Claude
```

- `user_name`: 用户名，用于 `authors` 字段标识用户
- `ai_name`: AI 名称，当 AI 参与写作时追加到 `authors`

## 核心工作流

用户在 **Obsidian** 中直接写笔记，通过技能与 wiki 交互：

1. **写笔记** — 在 Obsidian 中直接编写 markdown 文件
2. **同步状态** — 运行 `/scan` 检测新建和修改的笔记，更新活动日志
3. **生成报告** — 运行 `/report` 从活动数据自动生成日报/周报

## 核心使用场景

| 场景 | 用户做什么 | 你做什么 |
|------|-----------|---------|
| **做笔记** | 在 Obsidian 中直接写笔记 | `/scan` 同步状态，`/note` 协助完善 |
| **写日志** | 记录日报/周报 | `/report` 自动生成，或 `/journal` 手动写 |
| **阅读记录** | 读完一本书/论文 | `/ingest` 提取笔记，创建 source |
| **提问** | "我的 wiki 里有什么关于 X 的内容？" | `/ask` 搜索并回答 |
| **创造想法** | 记录灵感 | `/note` 创建 kind:idea 笔记 |
| **搜集资料** | 收藏 URL、文档 | `/ingest` 导入并归档 |
| **同步状态** | 写完笔记后 | `/scan` 检测变化，更新活动日志 |
| **查看报告** | 想知道今天/本周做了什么 | `/report` 生成日报/周报 |
| **综合笔记** | 选中多篇笔记生成综合 | `/synthesize` 连接、提炼、创造洞察 |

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
    ├── scan_state.json  ← /scan 的文件快照
    ├── activity_log.jsonl ← /scan 的活动日志
    └── edges.jsonl      ← 笔记间的关系边

raw/                     ← 源文档文件（gitignored）
├── docs/                ← 文档（PDF、MD 等）
└── images/              ← 图片

runtime/                 ← Schema、模板、加载器（项目代码，tracked）
tools/                   ← CLI 工具（项目代码，tracked，由技能内部调用）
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
| contradicts | symmetric | A 和 B 矛盾 |
| develops | directed | A 深化 B |
| inspires | directed | A 启发 B |
| answers | directed | A 回答了 B（question） |
| references | directed | A 引用了 source B |

## 技能

| 技能 | 场景 |
|------|------|
| `/note` | 创建或发展笔记 |
| `/scan` | 扫描 wiki 状态，检测新建/修改/删除的笔记 |
| `/report` | 从活动数据生成日报/周报/月报 |
| `/journal` | 手动写日志（日报/周报/月报） |
| `/ingest` | 导入文档、创建 source、提取笔记 |
| `/ask` | 向 wiki 提问、搜索、探索连接 |
| `/review` | 复习会话 |
| `/synthesize` | 选中多篇笔记生成综合笔记 |
| `/lint` | 健康检查 |

## 约定

- **Slug**: 小写、连字符、最多 80 字符
- **日期**: YYYY-MM-DD
- **Wikilinks**: `[[slug]]` 或 `[[slug|显示文本]]`
- **Frontmatter**: YAML，在 `---` 之间
- **编码**: UTF-8
- **语言**: 笔记内容用用户的语言（中文为主）

## Golden Rules

1. 所有操作通过技能驱动，用户不直接调用 CLI 工具
2. 修改笔记时自动更新 `date_updated`
3. `[[wikilinks]]` 是内部导航的主要方式
4. 边存在 `wiki/graph/edges.jsonl` 中
5. `raw/` 是只读的源文档存储
6. UTF-8 编码
7. 用户在 Obsidian 中写笔记后，通过 `/scan` 同步状态
