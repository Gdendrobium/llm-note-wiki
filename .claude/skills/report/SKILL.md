---
name: report
description: Generate daily or weekly report from wiki activity data
argument-hint: [--daily|--weekly|--monthly] [--date <date>]
---

# Report Skill

Generate daily, weekly, or monthly reports from wiki activity data.
Requires `/scan` to have been run first — reads from `wiki/graph/activity_log.jsonl`.

## Report Types

| Type | Flag | Filename | Content source |
|------|------|----------|----------------|
| Daily | `--daily` (default) | `wiki/daily/YYYY-MM-DD.md` | Today's activity + note content |
| Weekly | `--weekly` | `wiki/daily/YYYY-Www.md` | Week's daily logs + activity |
| Monthly | `--monthly` | `wiki/daily/YYYY-MM.md` | Month's weekly reports |

## Execution

### Daily Report

1. **Get today's date**:
   ```bash
   date +%Y-%m-%d
   ```

2. **Read activity log**: Read `wiki/graph/activity_log.jsonl`, filter entries where `date` matches the target date.

3. **Read today's notes**: For each note created or modified today (from activity log), Read the note file to understand its content.

4. **Synthesize report**: Create a daily log at `wiki/daily/YYYY-MM-DD.md` with these sections:

   ```yaml
   ---
   title: "YYYY-MM-DD 日报"
   slug: YYYY-MM-DD
   date: YYYY-MM-DD
   log_type: daily
   tags: []
   status: draft
   ---
   ```

   Sections:
   - **今日要点** — Key highlights of the day (2-3 bullet points)
   - **工作记录** — What was done: notes created, notes modified, topics explored
   - **学习笔记** — What was learned, extracted from note content
   - **思考与反思** — Patterns, connections, insights across today's work
   - **明日计划** — Suggested next steps based on today's activity

5. **If already exists**: Read the existing daily log, merge new activity data into it (don't overwrite user-written content).

6. **Rules**:
   - Reference notes with `[[slug]]` wikilinks
   - Focus on insights, not just file lists
   - If no activity, write "今日无新活动" and suggest reviewing stale notes

### Weekly Report

1. **Determine this week's number**:
   ```bash
   date +%G-W%V
   ```

2. **Read daily logs** from this week: Glob `wiki/daily/YYYY-MM-DD.md` for dates in the current week (Monday to Sunday).

3. **Read weekly activity**: Filter `wiki/graph/activity_log.jsonl` for this week's date range.

4. **Synthesize weekly report** at `wiki/daily/YYYY-Www.md`:

   ```yaml
   ---
   title: "YYYY-Www 周报"
   slug: YYYY-Www
   date: YYYY-MM-DD
   log_type: weekly
   tags: []
   status: draft
   ---
   ```

   Sections:
   - **本周完成** — What was accomplished across the week
   - **本周学习** — Key learnings and knowledge gained
   - **知识连接** — New connections discovered between notes
   - **遇到的问题与收获** — Challenges and how they were resolved
   - **下周计划** — Goals for next week

5. **If already exists**: Merge, don't overwrite.

### Monthly Report

1. Create at `wiki/daily/YYYY-MM.md`
2. Read all weekly reports from the month
3. Structure:
   - **本月概览** — Stats: notes created, modified, reviewed
   - **学习主题** — Major topics explored
   - **知识成长** — Confidence/status changes across notes
   - **改进建议** — Based on patterns observed

## Presentation

- **Synthesize, don't list**: "深入研究了 transformer 架构，创建了 3 篇笔记并发现了 attention 与 memory 的联系" beats "创建了 a.md, b.md, c.md"
- **Use wikilinks**: Reference every mentioned note with `[[slug]]`
- **Highlight patterns**: If the user worked on related topics across multiple days, point out the thread
- **Empty periods**: If no activity in the period, say so and suggest reviewing notes or exploring new topics
