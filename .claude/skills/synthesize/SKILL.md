---
name: synthesize
description: Select multiple notes and generate a synthesis note connecting them
argument-hint: <slug1> <slug2> [slug3 ...]
---

# Synthesize Skill

Read multiple selected notes and generate a new synthesis note that connects, summarizes, and builds upon them.

## Use Cases

- Combine related notes into a comprehensive overview
- Create a study guide from scattered topic notes
- Write a literature review from multiple reading notes
- Generate a project summary from research notes
- Discover hidden connections between seemingly unrelated notes

## Execution

### Step 1: Collect input notes

The user provides multiple note slugs or file paths. Resolve each to a file:
- `my-note` → search in `wiki/notes/`, `wiki/reading/`, `wiki/projects/`
- `wiki/notes/my-note.md` → use directly

If fewer than 2 notes are provided, ask the user to select more.

### Step 2: Read all notes

For each note, Read the full file content. Collect:
- Title, slug, kind, tags, confidence
- Body content (正文 section)
- Sources (来源与证据 section)
- Thinking log (思考日志 section)
- Existing connections (related_notes, edges)

### Step 3: Analyze and synthesize

Identify across all input notes:
- **Common themes**: What topics or ideas appear in multiple notes?
- **Connections**: How do these notes relate to each other? (support, contradict, complement, extend)
- **Gaps**: What's missing from the picture these notes paint together?
- **Insights**: What new understanding emerges from combining them?
- **Patterns**: Recurring ideas, evolving concepts, contradictions

### Step 4: Generate synthesis note

Create a new note at `wiki/notes/<slug>.md`.

**Slug generation**: Derive from the synthesis title. Ask the user for a title, or suggest one based on the common theme.

**Frontmatter**:
```yaml
---
title: "<synthesis title>"
slug: <slug>
kind: note
tags: [<union of input note tags>]
status: seed
confidence: forming
authors: ["Gdendrobium", "Claude"]
source_refs: []
related_notes: [<all input note slugs>]
parent_topic: <if input notes share a topic>
date_created: <today>
date_updated: <today>
date_last_reviewed: null
review_count: 0
---
```

**Body sections**:

#### 正文
The synthesis itself:
- **概述**: What these notes collectively represent (2-3 sentences)
- **核心主题**: Key themes that emerge across the notes
- **连接与关系**: How the notes relate to each other — support, contradict, extend, complement
- **综合洞察**: New understanding that emerges from the combination (this is the most valuable part)
- **知识缺口**: What's still missing, questions to explore

#### 来源与证据
Reference each input note with a brief summary of its contribution:
```
- [[slug-1]]: <one-line summary of what this note contributes>
- [[slug-2]]: <one-line summary>
- ...
```

#### 思考日志
```
- <today>: 从 N 篇笔记综合生成，涉及主题: <theme1>, <theme2>, ...
```

#### 相关问题
List questions that emerged during synthesis, especially gaps.

### Step 5: Add edges

For each input note, add a `develops` edge from the synthesis to the source:
```
synthesis-slug --develops--> input-note-slug
```

If input notes don't already have edges between them, suggest adding `relates` edges where appropriate.

### Step 6: Present result

Show the user:
1. The generated synthesis note content
2. New edges created
3. Suggested next steps (fill gaps, adjust confidence, connect to topics)

## Synthesis Quality Guidelines

- **Don't just concatenate**: A synthesis is NOT a copy-paste of all notes. Extract the essence.
- **Add value**: The synthesis should contain insights not present in any single input note.
- **Be honest about contradictions**: If input notes contradict each other, highlight it rather than papering over it.
- **Use wikilinks**: Reference every input note with `[[slug]]` throughout the synthesis.
- **Match the user's language**: Write in the same language as the input notes.
