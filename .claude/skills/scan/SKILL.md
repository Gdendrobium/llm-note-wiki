---
name: scan
description: Scan wiki for new, modified, or deleted notes and update activity log
argument-hint: [--full]
---

# Scan Skill

Detect new, modified, and deleted notes in the wiki and update the activity log.
Run this after writing notes in Obsidian or any external editor to sync wiki state.

## State Files

- **Scan state**: `wiki/graph/scan_state.json` — snapshot of each file's mtime, title, date_created, kind, status
- **Activity log**: `wiki/graph/activity_log.jsonl` — append-only log of all detected changes

## Execution

### Step 1: Get current date

Use Bash to get today's date:
```bash
date +%Y-%m-%d
```

### Step 2: Read previous scan state

Read `wiki/graph/scan_state.json`. If it doesn't exist, treat as first scan (empty state `{}`).

### Step 3: Scan files

Run the following Bash script to collect metadata from all wiki markdown files:

```bash
python3 -c "
import os, json, re

wiki_dir = 'wiki'
prev = json.load(open('wiki/graph/scan_state.json')) if os.path.exists('wiki/graph/scan_state.json') else {}
files = {}
events = []
scan_dirs = ['notes', 'reading', 'daily', 'topics', 'sources', 'inbox', 'projects']

for subdir in scan_dirs:
    d = os.path.join(wiki_dir, subdir)
    if not os.path.isdir(d):
        continue
    for f in os.listdir(d):
        if not f.endswith('.md'):
            continue
        path = os.path.join(d, f)
        try:
            mtime = os.path.getmtime(path)
            with open(path, encoding='utf-8') as fh:
                content = fh.read(4096)
            fm = {}
            m = re.match(r'^---\n(.*?)\n---', content, re.DOTALL)
            if m:
                for line in m.group(1).split('\n'):
                    if ':' in line:
                        k, v = line.split(':', 1)
                        fm[k.strip()] = v.strip().strip('\"').strip(\"'\")
            key = path.replace(os.sep, '/')
            files[key] = {
                'mtime': mtime,
                'title': fm.get('title', f.replace('.md', '')),
                'slug': fm.get('slug', f.replace('.md', '')),
                'date_created': fm.get('date_created', ''),
                'kind': fm.get('kind', ''),
                'log_type': fm.get('log_type', ''),
                'status': fm.get('status', ''),
                'date': fm.get('date', ''),
            }
            if key not in prev:
                events.append({'action': 'created', 'file': key, 'title': files[key]['title'], 'kind': files[key]['kind'] or files[key]['log_type'] or subdir})
            elif prev[key].get('mtime', 0) < mtime:
                events.append({'action': 'modified', 'file': key, 'title': files[key]['title'], 'kind': files[key]['kind'] or files[key]['log_type'] or subdir})
        except Exception:
            continue

for key in prev:
    if key not in files:
        events.append({'action': 'deleted', 'file': key, 'title': prev[key].get('title', ''), 'kind': prev[key].get('kind', '')})

print(json.dumps({'files': files, 'events': events}, ensure_ascii=False, default=str))
"
```

### Step 4: Write updated scan state

Write the `files` dict from Step 3 output to `wiki/graph/scan_state.json` (overwrite).

### Step 5: Append to activity log

For each event from Step 3, append one JSON line to `wiki/graph/activity_log.jsonl`:

```json
{"timestamp": "<ISO-8601>", "date": "YYYY-MM-DD", "action": "created|modified|deleted", "file": "<path>", "title": "<title>", "kind": "<kind>"}
```

Use Bash to get the current timestamp for the `timestamp` field:
```bash
date -u +"%Y-%m-%dT%H:%M:%SZ"
```

All events from one scan share the same timestamp.

### Step 6: Present summary

```
## 扫描完成

- 新建: N 个
- 修改: N 个
- 删除: N 个

### 新建
- **[[slug]]** — <title> (<kind>)
- ...

### 修改
- **[[slug]]** — <title>
- ...

### 删除
- ~~<title>~~
- ...
```

Extract `slug` from the file path: the filename without `.md` extension (e.g. `wiki/notes/my-note.md` → `my-note`).

## First Scan

On first run, all existing files are reported as "新建". This establishes the baseline state.

## No Changes

If no changes detected, report: "扫描完成 — 无变化"

## Edge Cases

- If `wiki/` directory doesn't exist, tell the user to run `python tools/note_wiki.py init` first
- If a file has no frontmatter, use filename (without `.md`) as title, leave kind as empty string
- Skip files in `wiki/graph/` — those are generated data, not user content
