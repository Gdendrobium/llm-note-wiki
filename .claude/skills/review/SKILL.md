---
name: review
description: Guided review session — revisit notes and strengthen understanding
argument-hint: [--limit N] [--topic <slug>]
---

# Review Skill

Run a guided review session to revisit and strengthen understanding.

## Workflow

1. **Get review queue**:
   ```bash
   python tools/note_wiki.py query review-queue --limit <N>
   ```

2. **Present each note**:
   - Title, current confidence, last reviewed, connected notes
   - Read and show 正文 and 思考日志

3. **Review discussion**: For each note:
   - Does the content still seem accurate?
   - Has understanding deepened?
   - New connections to discover?

4. **Update**:
   ```bash
   python tools/note_wiki.py review <slug> --confidence <level>
   ```
   - Append to 思考日志 if understanding changed
   - Add new edges if connections discovered
   - Consider transitioning status

5. **Summary**: After all notes reviewed, summarize changes made

## Scoring

Review priority = staleness x confidence_weight x connectivity
- hazy/forming notes are prioritized
- Old unreviewed notes surface naturally
- Well-connected notes get priority
