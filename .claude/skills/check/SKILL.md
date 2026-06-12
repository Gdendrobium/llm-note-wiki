---
name: check
description: Health check — run lint and report issues
argument-hint: [--fix] [--json]
---

# Check Skill

Run a comprehensive health check on the wiki.

## Workflow

1. **Run lint**:
   ```bash
   python tools/lint.py [--fix] [--json]
   ```

2. **Present results** grouped by severity:
   - [ERR] Errors: broken links, missing fields, invalid enums
   - [WARN] Warnings: orphan pages, xref asymmetry, dangling questions, isolated notes
   - [INFO] Info: weak notes, confident-but-isolated, missing sources, dead links, stale inbox

3. **Stats overview**:
   ```bash
   python tools/note_wiki.py stats
   ```

4. **Action items**: Prioritized list of what to fix

## Lint Rules

| Rule | Severity | Description |
|------|----------|-------------|
| STRUCT_001 | ERR | Broken wikilinks |
| STRUCT_002 | WARN | Orphan pages |
| STRUCT_003 | ERR | Missing required fields |
| STRUCT_004 | ERR | Invalid enum values |
| STRUCT_005 | WARN | Xref asymmetry |
| STRUCT_006 | ERR | Edge references non-existent slugs |
| LEARN_001 | WARN | Isolated notes |
| LEARN_002 | WARN | Dangling questions (>30 days) |
| LEARN_003 | INFO | Weak notes (seed >14 days) |
| LEARN_004 | INFO | Confident but isolated |
| LEARN_005 | INFO | Missing sources |
| LEARN_006 | WARN | Unresolved contradictions |
| LEARN_007 | INFO | Dead source links |
| LEARN_008 | INFO | Stale inbox items (>7 days) |
