---
name: note
description: Create a new note or develop an existing one
argument-hint: [--kind note|reading|idea|question|howto] [--topic <slug>]
---

# Note Skill

Create or develop knowledge notes.

## Create Mode

1. **Clarify**: Understand what the user wants to capture. Ask:
   - What kind? (note/reading/idea/question/howto)
   - What topic?
   - How detailed?
2. **Generate slug**: `python tools/note_wiki.py slug "<title>"`
3. **Create note**: Use the notes template:
   ```python
   schema.render_template("notes", title=..., slug=..., kind=..., ...)
   ```
   Write to `wiki/notes/<slug>.md` (or `wiki/reading/` if kind=reading)
4. **Set frontmatter**: kind, tags, status=seed, confidence=forming
5. **Set authors** (use `user_name` and `ai_name` from CLAUDE.md 用户配置):
   - If Claude writes the body content: `authors: ["Gdendrobium", "Claude"]`
   - If the user provides the content and Claude only formats: `authors: ["Gdendrobium"]`
6. **Write body**: Capture the user's knowledge in 正文 section
6. **Connect**: Suggest edges to related existing notes
7. **Log**: `python tools/note_wiki.py log "Created note: <slug>"`

## Develop Mode

1. **Read**: `python tools/note_wiki.py read-meta wiki/notes/<slug>.md`
2. **Discuss**: What new understanding to add?
3. **Update body**: Edit 正文 section
4. **Update authors**: If Claude contributed content, ensure `ai_name` (Claude) is in the `authors` list
5. **Update thinking log**: Append to 思考日志
5. **Update confidence**: If understanding deepened
6. **Add edges**: Connect to related notes
7. **Log**: `python tools/note_wiki.py log "Developed: <slug>"`

## Kind-specific guidance

| kind | Focus sections | Typical source |
|------|---------------|----------------|
| note | 正文, 思考日志 | User's own thinking |
| reading | 正文, 来源与证据 | A book/paper/article |
| idea | 正文 (can be brief) | Sudden insight |
| question | 正文 (the question), 相关问题 | Knowledge gap |
| howto | 正文 (steps), 来源与证据 | Learning a skill |
