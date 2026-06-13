---
name: ingest
description: Import documents and extract notes — creates source entity + knowledge notes
argument-hint: <path-or-url> [--type book|paper|article|video]
---

# Ingest Skill

Import a document, create a source tracking page, and extract knowledge notes.

## Workflow

1. **Receive document**: File path or URL
2. **Save to raw/**: If URL, download to `raw/docs/`. If local file, note the path.
3. **Create source entity**:
   - Generate slug from title
   - Create `wiki/sources/<slug>.md` using the sources template:
     ```python
     schema.render_template("source", title=..., slug=..., source_type=..., ...)
     ```
   - Set status to `reading` or `finished`
   - Write summary in 摘要 section
4. **Read and analyze**: Read the document content
5. **Extract notes**: For each key point:
   - Determine `kind`: insight→note, question→question, concept→note, etc.
   - Generate slug
   - Create note in `wiki/notes/` (or `wiki/reading/` for reading notes)
   - Set `source_refs` to point to the source
   - Set `authors: ["Gdendrobium", "Claude"]` (Claude extracts and writes)
   - Write body content
6. **Link source to notes**: Add extracted note slugs to source's `extracted_notes`
7. **Add edges**: Connect extracted notes with `relates` or `supports` edges
8. **Update topic**: If document belongs to a topic, add notes to topic's `key_notes`
9. **Log and rebuild**:
   ```bash
   python tools/note_wiki.py log "Ingested: <title> — N notes extracted"
   python tools/note_wiki.py rebuild-index
   ```

## Important

- Each extracted note should capture ONE key idea
- Set `source_refs` on each note pointing back to the source
- Initial confidence should be `forming`
- Write note content in the document's language
