---
name: journal
description: Create or update daily logs, weekly reports, monthly reviews
argument-hint: [--date YYYY-MM-DD] [--type daily|weekly|monthly]
---

# Journal Skill

Write daily logs, weekly reports, or monthly reviews.

## Daily Log

1. **Create or open today's log**:
   ```bash
   python tools/note_wiki.py daily "<content>"
   ```
   If already exists, append:
   ```bash
   python tools/note_wiki.py daily --append --section "工作记录" "<content>"
   ```

2. **Help the user write**: Based on what they share, organize content into sections:
   - **今日要点**: Key highlights of the day
   - **工作记录**: What was accomplished
   - **学习笔记**: What was learned
   - **思考与反思**: Reflections and insights
   - **明日计划**: Plans for tomorrow

3. **Extract knowledge**: If the user mentions learning something significant:
   - Suggest creating a separate note in `wiki/notes/`
   - Link the daily log to the note with `[[slug]]`

4. **Connect to topics**: If daily work relates to a topic, update the topic's key_notes

## Weekly Report

1. Create with `--log-type weekly`:
   ```bash
   python tools/note_wiki.py daily --log-type weekly --date 2026-W24
   ```

2. **Summarize the week**: Read daily logs from the week:
   ```bash
   python tools/note_wiki.py search "2026-06-"
   ```

3. **Structure**:
   - 本周完成
   - 本周学习
   - 遇到的问题
   - 下周计划

## Monthly Review

1. Create with `--log-type monthly`
2. **Review all weekly reports** from the month
3. **Identify patterns**: What topics came up most? What was learned?
4. **Update confidence**: Review notes created this month, suggest confidence updates
