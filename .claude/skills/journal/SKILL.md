---
name: journal
description: Create or update daily logs, weekly reports, monthly reviews
argument-hint: [--date YYYY-MM-DD] [--type daily|weekly|monthly]
---

# Journal Skill

Write daily logs, weekly reports, or monthly reviews.
User can write manually in Obsidian or ask Claude to help compose.

## Daily Log

1. **Create or open today's log**:
   - Create `wiki/daily/YYYY-MM-DD.md` using the daily template structure
   - If already exists, Read the existing content and append new entries

2. **Organize content** into sections based on what the user shares:
   - **今日要点**: Key highlights of the day
   - **工作记录**: What was accomplished
   - **学习笔记**: What was learned
   - **思考与反思**: Reflections and insights
   - **明日计划**: Plans for tomorrow

3. **Extract knowledge**: If the user mentions learning something significant:
   - Suggest creating a separate note with `/note`
   - Link the daily log to the note with `[[slug]]`

4. **Connect to topics**: If daily work relates to a topic, update the topic's key_notes

## Weekly Report

Recommend the user run `/report --weekly` instead, which auto-generates from activity data.

If the user wants to write manually:
1. Create `wiki/daily/YYYY-Www.md` with log_type: weekly
2. Read daily logs from the week and summarize
3. Structure: 本周完成, 本周学习, 遇到的问题, 下周计划

## Monthly Review

Recommend the user run `/report --monthly` instead.

If the user wants to write manually:
1. Create `wiki/daily/YYYY-MM.md` with log_type: monthly
2. Review all weekly reports from the month
3. Identify patterns and suggest confidence updates

## Recommended Workflow

1. User writes notes in Obsidian throughout the day
2. Run `/scan` to update wiki state (detects new/modified notes)
3. Run `/report` to auto-generate daily/weekly report from activity
4. Or run `/journal` to manually write reflections and plans

## Difference from /report

- `/journal`: User **writes** the log content (Claude helps organize)
- `/report`: **Auto-generates** report from activity data (scan results)
- They complement each other — use `/report` for facts, `/journal` for reflections
