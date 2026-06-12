---
name: ask
description: Ask the wiki questions — search, explore connections, find knowledge gaps
argument-hint: <question>
---

# Ask Skill

Query your wiki, discover connections, and identify knowledge gaps.

## Answering Questions

When the user asks "what does my wiki say about X?":

1. **Full-text search**:
   ```bash
   python tools/note_wiki.py search "X"
   ```

2. **Field search** for structured queries:
   ```bash
   python tools/note_wiki.py find notes --field tags --value X
   python tools/note_wiki.py find notes --field kind --value question
   ```

3. **Graph exploration** — if a relevant note is found:
   ```bash
   python tools/note_wiki.py neighbors <slug> --depth 2
   python tools/note_wiki.py backlinks <slug>
   ```

4. **Read and synthesize**: Read the found notes, synthesize an answer citing `[[slugs]]`

5. **Identify gaps**: If the wiki doesn't cover the question:
   - Say so clearly
   - Suggest creating a new question note: kind=question
   - Suggest what to research

## Exploring Connections

When the user asks "what's connected to X?":

1. **Graph neighbors**: `python tools/note_wiki.py neighbors <slug> --depth 2`
2. **Backlinks**: `python tools/note_wiki.py backlinks <slug>`
3. **Tag overlap**: `python tools/note_wiki.py find notes --field tags --value <tag>`
4. **Present findings** with explanations of why each connection exists

## Knowledge Gap Analysis

When the user asks "what don't I know about X?":

1. **Find the topic**: Search for relevant topic page
2. **Check coverage**: What key_notes exist? What's missing?
3. **List unanswered questions**:
   ```bash
   python tools/note_wiki.py query questions --unanswered
   ```
4. **List stale areas**:
   ```bash
   python tools/note_wiki.py query stale --days 60
   ```
5. **Suggest**: Which gaps to fill first, based on connectivity and importance
