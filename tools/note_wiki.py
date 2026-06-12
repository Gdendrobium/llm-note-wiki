#!/usr/bin/env python3
"""
Note Wiki Engine — CLI tool for managing a note-centric personal learning wiki.

Usage:
    python tools/note_wiki.py <command> [options]

Run with --help for full command list.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys
import unicodedata
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from typing import Any

# Ensure UTF-8 output on Windows (GBK console default breaks on CJK text)
if sys.platform == "win32" and not getattr(sys.stdout, "_note_wiki_utf8_wrapped", False):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")
    sys.stdout._note_wiki_utf8_wrapped = True

# Allow running as `python tools/note_wiki.py` from project root
_project_root = Path(__file__).resolve().parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

import frontmatter  # noqa: E402

from runtime.loader import WikiSchema  # noqa: E402

# --------------------------------------------------------------------------- #
#  Constants                                                                    #
# --------------------------------------------------------------------------- #

WIKILINK_RE = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")
TIMELINE_ENTRY_RE = re.compile(r"^-\s+(\d{4}-\d{2}-\d{2})[:\s](.*)", re.MULTILINE)

CONFIDENCE_WEIGHTS = {"hazy": 3.0, "forming": 2.0, "solid": 1.0, "clear": 0.5}


# --------------------------------------------------------------------------- #
#  WikiRoot — path resolution and file discovery                                #
# --------------------------------------------------------------------------- #


class WikiRoot:
    """Manages all path resolution relative to the wiki project root."""

    def __init__(self, root: Path):
        self.root = root.resolve()
        self.wiki_dir = self.root / "wiki"
        self.notes_dir = self.wiki_dir / "notes"
        self.topics_dir = self.wiki_dir / "topics"
        self.daily_dir = self.wiki_dir / "daily"
        self.inbox_dir = self.wiki_dir / "inbox"
        self.reading_dir = self.wiki_dir / "reading"
        self.projects_dir = self.wiki_dir / "projects"
        self.sources_dir = self.wiki_dir / "sources"
        self.graph_dir = self.wiki_dir / "graph"
        self.raw_dir = self.root / "raw"
        self.edges_file = self.graph_dir / "edges.jsonl"
        self.index_file = self.wiki_dir / "index.md"
        self.log_file = self.wiki_dir / "log.md"

    @classmethod
    def discover(cls, start: Path | None = None) -> "WikiRoot":
        """Walk up from start (or cwd) looking for CLAUDE.md or wiki/ dir."""
        if start is None:
            start = Path.cwd()
        current = start.resolve()
        for parent in [current, *current.parents]:
            if (parent / "CLAUDE.md").exists() or (parent / "wiki").is_dir():
                return cls(parent)
        # Fallback: use start as root
        return cls(start)

    def note_path(self, slug: str) -> Path:
        return self.notes_dir / f"{slug}.md"

    def topic_path(self, slug: str) -> Path:
        return self.topics_dir / f"{slug}.md"

    def all_notes(self) -> list[Path]:
        """Glob all .md files in wiki/notes/."""
        if not self.notes_dir.exists():
            return []
        return sorted(self.notes_dir.glob("*.md"))

    def all_topics(self) -> list[Path]:
        """Glob all .md files in wiki/topics/."""
        if not self.topics_dir.exists():
            return []
        return sorted(self.topics_dir.glob("*.md"))

    def all_daily(self) -> list[Path]:
        if not self.daily_dir.exists():
            return []
        return sorted(self.daily_dir.glob("*.md"))

    def all_sources(self) -> list[Path]:
        if not self.sources_dir.exists():
            return []
        return sorted(self.sources_dir.glob("*.md"))

    def all_inbox(self) -> list[Path]:
        if not self.inbox_dir.exists():
            return []
        return sorted(self.inbox_dir.glob("*.md"))

    def resolve_wikilink(self, link: str) -> Path | None:
        """Resolve [[slug]] to a file path, checking all entity directories."""
        slug = link.strip()
        for directory in [
            self.notes_dir,
            self.topics_dir,
            self.daily_dir,
            self.sources_dir,
            self.reading_dir,
            self.projects_dir,
            self.inbox_dir,
        ]:
            candidate = directory / f"{slug}.md"
            if candidate.exists():
                return candidate
        return None

    def slug_to_path(self, slug: str) -> Path | None:
        """Find the file for a slug across all entity directories."""
        for directory in [
            self.notes_dir,
            self.topics_dir,
            self.daily_dir,
            self.sources_dir,
            self.reading_dir,
            self.projects_dir,
            self.inbox_dir,
        ]:
            candidate = directory / f"{slug}.md"
            if candidate.exists():
                return candidate
        return None


# --------------------------------------------------------------------------- #
#  EdgeStore — JSONL graph database                                             #
# --------------------------------------------------------------------------- #


class EdgeStore:
    """Manages the edges.jsonl file."""

    def __init__(self, edges_file: Path):
        self.edges_file = edges_file
        self._edges: list[dict] | None = None

    def load(self) -> list[dict]:
        """Read all edges from JSONL file."""
        if self._edges is not None:
            return self._edges
        if not self.edges_file.exists():
            self._edges = []
            return self._edges
        self._edges = []
        with open(self.edges_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        self._edges.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
        return self._edges

    def save(self, edges: list[dict] | None = None):
        """Write all edges to JSONL."""
        if edges is not None:
            self._edges = edges
        if self._edges is None:
            return
        self.edges_file.parent.mkdir(parents=True, exist_ok=True)
        with open(self.edges_file, "w", encoding="utf-8") as f:
            for edge in self._edges:
                f.write(json.dumps(edge, ensure_ascii=False) + "\n")

    def add(
        self,
        from_slug: str,
        to_slug: str,
        edge_type: str,
        evidence: str = "",
        symmetric: bool = False,
    ) -> bool:
        """Add an edge. Returns True if added, False if duplicate."""
        edges = self.load()
        # Check for duplicate
        for e in edges:
            if e["from"] == from_slug and e["to"] == to_slug and e["type"] == edge_type:
                return False
        edge = {
            "from": from_slug,
            "to": to_slug,
            "type": edge_type,
            "evidence": evidence,
            "date": date.today().isoformat(),
        }
        edges.append(edge)
        if symmetric:
            # Check reverse duplicate
            for e in edges:
                if e["from"] == to_slug and e["to"] == from_slug and e["type"] == edge_type:
                    self.save()
                    return True
            rev_edge = {
                "from": to_slug,
                "to": from_slug,
                "type": edge_type,
                "evidence": evidence,
                "date": date.today().isoformat(),
            }
            edges.append(rev_edge)
        self.save()
        return True

    def remove(self, from_slug: str, to_slug: str, edge_type: str) -> bool:
        """Remove a specific edge. Returns True if removed."""
        edges = self.load()
        new_edges = [
            e
            for e in edges
            if not (e["from"] == from_slug and e["to"] == to_slug and e["type"] == edge_type)
        ]
        if len(new_edges) == len(edges):
            return False
        self.save(new_edges)
        return True

    def edges_from(self, slug: str) -> list[dict]:
        """All edges where slug is the source."""
        return [e for e in self.load() if e["from"] == slug]

    def edges_to(self, slug: str) -> list[dict]:
        """All edges where slug is the target."""
        return [e for e in self.load() if e["to"] == slug]

    def edges_of_type(self, edge_type: str) -> list[dict]:
        """All edges of a given type."""
        return [e for e in self.load() if e["type"] == edge_type]

    def all_connected_slugs(self, slug: str) -> set[str]:
        """All slugs connected to the given slug."""
        result = set()
        for e in self.load():
            if e["from"] == slug:
                result.add(e["to"])
            if e["to"] == slug:
                result.add(e["from"])
        return result

    def in_degree(self, slug: str) -> int:
        """Number of incoming edges."""
        return len(self.edges_to(slug))

    def out_degree(self, slug: str) -> int:
        """Number of outgoing edges."""
        return len(self.edges_from(slug))

    def neighbors(
        self,
        slug: str,
        max_depth: int = 1,
        edge_types: list[str] | None = None,
    ) -> dict[int, list[str]]:
        """BFS traversal. Returns {depth: [slugs]}."""
        visited = {slug}
        current_level = {slug}
        result: dict[int, list[str]] = {}

        for depth in range(1, max_depth + 1):
            next_level = set()
            for s in current_level:
                for e in self.load():
                    if edge_types and e["type"] not in edge_types:
                        continue
                    neighbor = None
                    if e["from"] == s:
                        neighbor = e["to"]
                    elif e["to"] == s:
                        neighbor = e["from"]
                    if neighbor and neighbor not in visited:
                        visited.add(neighbor)
                        next_level.add(neighbor)
            if next_level:
                result[depth] = sorted(next_level)
            current_level = next_level
            if not current_level:
                break

        return result


# --------------------------------------------------------------------------- #
#  Slug generation                                                              #
# --------------------------------------------------------------------------- #

# Optional pypinyin for Chinese character transliteration
try:
    from pypinyin import pinyin, Style as PinyinStyle

    HAS_PYPINYIN = True
except ImportError:
    HAS_PYPINYIN = False


def generate_slug(title: str) -> str:
    """Generate a URL-friendly slug from a title."""
    text = title

    # Handle Chinese characters
    if HAS_PYPINYIN:
        # Transliterate Chinese to pinyin
        parts = []
        for char in text:
            if "一" <= char <= "鿿":
                py = pinyin(char, style=PinyinStyle.NORMAL)
                parts.append(py[0][0] if py else "")
            else:
                parts.append(char)
        text = "".join(parts)
    else:
        # Strip non-ASCII characters
        text = "".join(
            c if unicodedata.category(c) != "Lo" or c.isascii() else "-"
            for c in text
        )

    # Lowercase
    text = text.lower()
    # Replace & with 'and'
    text = text.replace("&", "and")
    # Replace non-alphanumeric with hyphens
    text = re.sub(r"[^a-z0-9]+", "-", text)
    # Collapse consecutive hyphens
    text = re.sub(r"-+", "-", text)
    # Strip leading/trailing hyphens
    text = text.strip("-")
    # Truncate to 80 characters
    text = text[:80].rstrip("-")

    return text


# --------------------------------------------------------------------------- #
#  Frontmatter helpers                                                          #
# --------------------------------------------------------------------------- #


def read_frontmatter(path: Path) -> tuple[dict, str]:
    """Read a markdown file, returning (metadata_dict, body_text)."""
    post = frontmatter.load(str(path))
    return dict(post.metadata), post.content


def write_frontmatter(path: Path, metadata: dict, body: str):
    """Write a markdown file with frontmatter."""
    post = frontmatter.Post(body)
    post.metadata = metadata
    with open(path, "w", encoding="utf-8") as f:
        f.write(frontmatter.dumps(post))
        f.write("\n")


def update_frontmatter(path: Path, updates: dict) -> dict:
    """Update specific frontmatter fields. Returns updated metadata."""
    meta, body = read_frontmatter(path)
    meta.update(updates)
    write_frontmatter(path, meta, body)
    return meta


def extract_wikilinks(text: str) -> list[tuple[str, str | None]]:
    """Extract [[slug]] and [[slug|display]] from text."""
    return WIKILINK_RE.findall(text)


def coerce_value(value: str, field_type: str | None) -> Any:
    """Coerce a string value to the appropriate Python type."""
    if field_type == "int":
        return int(value)
    if field_type == "date":
        return date.fromisoformat(value)
    if field_type in ("list_str", "list_link"):
        # Split on commas, strip whitespace and quotes
        items = [v.strip().strip("'\"[]") for v in value.split(",")]
        return [i for i in items if i]
    return value


# --------------------------------------------------------------------------- #
#  Subcommand implementations                                                   #
# --------------------------------------------------------------------------- #


def cmd_init(args: argparse.Namespace, wiki: WikiRoot, schema: WikiSchema) -> int:
    """Create wiki directory structure."""
    dirs = [
        wiki.wiki_dir,
        wiki.notes_dir,
        wiki.topics_dir,
        wiki.daily_dir,
        wiki.inbox_dir,
        wiki.reading_dir,
        wiki.projects_dir,
        wiki.sources_dir,
        wiki.graph_dir,
        wiki.raw_dir,
        wiki.raw_dir / "papers",
        wiki.raw_dir / "books",
        wiki.raw_dir / "web",
        wiki.raw_dir / "videos",
        wiki.raw_dir / "tmp",
    ]
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)

    # Create empty edges.jsonl
    if not wiki.edges_file.exists():
        wiki.edges_file.touch()

    # Create index.md
    if not wiki.index_file.exists():
        wiki.index_file.write_text(
            "# Wiki Index\n\n_Auto-generated by `note_wiki.py rebuild-index`_\n",
            encoding="utf-8",
        )

    # Create log.md
    if not wiki.log_file.exists():
        wiki.log_file.write_text(
            "# Wiki Log\n\n",
            encoding="utf-8",
        )

    print("Wiki initialized successfully.")
    print(f"  Root:    {wiki.root}")
    print(f"  Notes:   {wiki.notes_dir}")
    print(f"  Topics:  {wiki.topics_dir}")
    print(f"  Graph:   {wiki.graph_dir}")
    print(f"  Raw:     {wiki.raw_dir}")
    return 0


def cmd_slug(args: argparse.Namespace, wiki: WikiRoot, schema: WikiSchema) -> int:
    """Generate slug from title."""
    slug = generate_slug(args.title)
    print(slug)
    return 0


def cmd_log(args: argparse.Namespace, wiki: WikiRoot, schema: WikiSchema) -> int:
    """Append to wiki log."""
    wiki.log_file.parent.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    line = f"- {timestamp}: {args.message}\n"
    with open(wiki.log_file, "a", encoding="utf-8") as f:
        f.write(line)
    print(f"Logged: {args.message}")
    return 0


def cmd_read_meta(args: argparse.Namespace, wiki: WikiRoot, schema: WikiSchema) -> int:
    """Read frontmatter from a file."""
    path = Path(args.path)
    if not path.is_absolute():
        path = wiki.root / path
    if not path.exists():
        print(f"Error: File not found: {path}", file=sys.stderr)
        return 1
    meta, _ = read_frontmatter(path)
    import yaml

    print(yaml.dump(meta, default_flow_style=False, allow_unicode=True).strip())
    return 0


def cmd_set_meta(args: argparse.Namespace, wiki: WikiRoot, schema: WikiSchema) -> int:
    """Set a frontmatter field."""
    path = Path(args.path)
    if not path.is_absolute():
        path = wiki.root / path
    if not path.exists():
        print(f"Error: File not found: {path}", file=sys.stderr)
        return 1

    meta, body = read_frontmatter(path)

    # Determine entity type from path
    entity_type = None
    try:
        rel = path.relative_to(wiki.root)
        if rel.as_posix().startswith("wiki/notes"):
            entity_type = "notes"
        elif rel.as_posix().startswith("wiki/topics"):
            entity_type = "topics"
    except ValueError:
        pass

    # Coerce value
    field_type = None
    if entity_type:
        field_type = schema.field_type(entity_type, args.field)
        # Validate enums
        enum_vals = schema.enum_values(entity_type, args.field)
        if enum_vals and args.value not in enum_vals:
            print(
                f"Error: Invalid value '{args.value}' for {args.field}. "
                f"Allowed: {', '.join(enum_vals)}",
                file=sys.stderr,
            )
            return 1

    value = coerce_value(args.value, field_type)
    meta[args.field] = value

    # Auto-update date_updated
    if args.field != "date_updated":
        meta["date_updated"] = date.today().isoformat()

    write_frontmatter(path, meta, body)
    print(f"Set {args.field} = {value}")
    return 0


def cmd_add_edge(args: argparse.Namespace, wiki: WikiRoot, schema: WikiSchema) -> int:
    """Add a graph edge."""
    store = EdgeStore(wiki.edges_file)

    # Validate edge type
    if args.edge_type not in schema.edge_types():
        print(
            f"Error: Unknown edge type '{args.edge_type}'. "
            f"Allowed: {', '.join(schema.edge_types())}",
            file=sys.stderr,
        )
        return 1

    # Validate slugs exist
    from_path = wiki.slug_to_path(args.from_slug)
    to_path = wiki.slug_to_path(args.to_slug)
    if not from_path:
        print(f"Error: Source note not found: {args.from_slug}", file=sys.stderr)
        return 1
    if not to_path:
        print(f"Error: Target note not found: {args.to_slug}", file=sys.stderr)
        return 1

    symmetric = schema.is_symmetric(args.edge_type)
    added = store.add(
        args.from_slug,
        args.to_slug,
        args.edge_type,
        evidence=args.evidence or "",
        symmetric=symmetric,
    )

    if added:
        direction = "<->" if symmetric else "->"
        print(f"Edge added: {args.from_slug} {direction} {args.to_slug} [{args.edge_type}]")
    else:
        print("Edge already exists (duplicate).")
    return 0


def cmd_find(args: argparse.Namespace, wiki: WikiRoot, schema: WikiSchema) -> int:
    """Search entities by field value."""
    entity_type = args.entity_type
    if entity_type == "notes":
        files = wiki.all_notes()
    elif entity_type == "topics":
        files = wiki.all_topics()
    elif entity_type == "daily":
        files = wiki.all_daily()
    elif entity_type == "source":
        files = wiki.all_sources()
    elif entity_type == "inbox":
        files = wiki.all_inbox()
    elif entity_type == "reading":
        files = list(wiki.reading_dir.glob("*.md")) if wiki.reading_dir.exists() else []
        files = sorted(files)
    elif entity_type == "project":
        files = list(wiki.projects_dir.glob("*.md")) if wiki.projects_dir.exists() else []
        files = sorted(files)
    else:
        print(f"Error: Unknown entity type: {entity_type}", file=sys.stderr)
        return 1

    results = []
    for f in files:
        meta, _ = read_frontmatter(f)
        if args.field and args.value:
            field_val = meta.get(args.field)
            if field_val is None:
                continue
            # Handle list fields
            if isinstance(field_val, list):
                if args.value not in field_val:
                    continue
            elif str(field_val) != args.value:
                continue
        results.append(meta)

    if not results:
        print("No results found.")
        return 0

    for meta in results:
        slug = meta.get("slug", "?")
        title = meta.get("title", "?")
        status = meta.get("status", "?")
        extra = ""
        if entity_type == "notes":
            extra = f"  kind={meta.get('kind', meta.get('type', '?'))}  confidence={meta.get('confidence', '?')}"
        elif entity_type == "daily":
            extra = f"  log_type={meta.get('log_type', '?')}"
        elif entity_type == "source":
            extra = f"  source_type={meta.get('source_type', '?')}"
        print(f"  {slug:40s}  {status:12s}{extra}  {title}")

    print(f"\n{len(results)} result(s)")
    return 0


def cmd_neighbors(args: argparse.Namespace, wiki: WikiRoot, schema: WikiSchema) -> int:
    """BFS graph traversal from a slug."""
    store = EdgeStore(wiki.edges_file)
    edge_types = None
    if args.types:
        edge_types = [t.strip() for t in args.types.split(",")]

    result = store.neighbors(args.slug, max_depth=args.depth, edge_types=edge_types)

    if not result:
        print(f"No neighbors found for '{args.slug}' within depth {args.depth}.")
        return 0

    for depth, slugs in sorted(result.items()):
        print(f"\nDepth {depth}:")
        for s in slugs:
            # Get edge types connecting to this slug
            connecting = []
            for e in store.load():
                if (e["from"] == args.slug and e["to"] == s) or (
                    e["to"] == args.slug and e["from"] == s
                ):
                    connecting.append(e["type"])
            edge_info = ", ".join(set(connecting)) if connecting else "indirect"
            print(f"  {s}  [{edge_info}]")

    return 0


def cmd_rebuild_index(args: argparse.Namespace, wiki: WikiRoot, schema: WikiSchema) -> int:
    """Rebuild wiki index."""
    lines = ["# Wiki Index\n", f"_Rebuilt: {date.today().isoformat()}_\n"]

    # Notes grouped by type
    notes_by_type: dict[str, list[dict]] = defaultdict(list)
    for f in wiki.all_notes():
        meta, _ = read_frontmatter(f)
        ntype = meta.get("type", "insight")
        notes_by_type[ntype].append(meta)

    if notes_by_type:
        lines.append("\n## Notes\n")
        for ntype in [
            "insight",
            "concept",
            "question",
            "summary",
            "analysis",
            "reflection",
            "howto",
        ]:
            notes = notes_by_type.get(ntype, [])
            if not notes:
                continue
            lines.append(f"\n### {ntype.title()} ({len(notes)})\n")
            # Sort by date_updated descending
            notes.sort(key=lambda m: str(m.get("date_updated", "")), reverse=True)
            for meta in notes:
                slug = meta.get("slug", "?")
                title = meta.get("title", slug)
                confidence = meta.get("confidence", "?")
                lines.append(f"- [[{slug}]] — {title} _({confidence})_")

    # Topics
    topics = []
    for f in wiki.all_topics():
        meta, _ = read_frontmatter(f)
        topics.append(meta)

    if topics:
        lines.append("\n## Topics\n")
        topics.sort(key=lambda m: str(m.get("title", "")))
        for meta in topics:
            slug = meta.get("slug", "?")
            title = meta.get("title", slug)
            status = meta.get("status", "?")
            note_count = len(meta.get("key_notes", []))
            lines.append(f"- [[{slug}]] — {title} _({status}, {note_count} notes)_")

    # Daily logs (sorted by date descending, show last 10)
    daily_files = wiki.all_daily()
    if daily_files:
        lines.append("\n## Daily Logs\n")
        daily_files = sorted(daily_files, reverse=True)
        for f in daily_files[:10]:
            meta, _ = read_frontmatter(f)
            slug = meta.get("slug", f.stem)
            title = meta.get("title", slug)
            log_type = meta.get("log_type", "daily")
            lines.append(f"- [[{slug}]] — {title} _({log_type})_")
        if len(daily_files) > 10:
            lines.append(f"\n_... and {len(daily_files) - 10} more daily logs_")

    # Sources (grouped by status)
    source_files = wiki.all_sources()
    if source_files:
        lines.append("\n## Sources\n")
        sources_by_status: dict[str, list[dict]] = defaultdict(list)
        for f in source_files:
            meta, _ = read_frontmatter(f)
            status = meta.get("status", "unknown")
            sources_by_status[status].append(meta)
        for status in ["active", "completed", "archived", "unknown"]:
            sources = sources_by_status.get(status, [])
            if not sources:
                continue
            lines.append(f"\n### {status.title()} ({len(sources)})\n")
            for meta in sources:
                slug = meta.get("slug", "?")
                title = meta.get("title", slug)
                lines.append(f"- [[{slug}]] — {title}")

    # Inbox (all items needing processing)
    inbox_files = wiki.all_inbox()
    if inbox_files:
        lines.append("\n## Inbox (Needs Processing)\n")
        for f in inbox_files:
            meta, _ = read_frontmatter(f)
            slug = meta.get("slug", f.stem)
            title = meta.get("title", slug)
            created = meta.get("date_created", "?")
            lines.append(f"- [[{slug}]] — {title} _(captured: {created})_")

    # Stats
    store = EdgeStore(wiki.edges_file)
    total_notes = len(wiki.all_notes())
    total_topics = len(wiki.all_topics())
    total_edges = len(store.load())
    total_daily = len(wiki.all_daily())
    total_sources = len(wiki.all_sources())
    total_inbox = len(wiki.all_inbox())
    lines.append(
        f"\n---\n_Stats: {total_notes} notes, {total_topics} topics, "
        f"{total_daily} daily, {total_sources} sources, {total_inbox} inbox, "
        f"{total_edges} edges_"
    )

    wiki.index_file.parent.mkdir(parents=True, exist_ok=True)
    wiki.index_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(
        f"Index rebuilt: {total_notes} notes, {total_topics} topics, "
        f"{total_daily} daily, {total_sources} sources, {total_inbox} inbox, "
        f"{total_edges} edges"
    )
    return 0


def cmd_transition(args: argparse.Namespace, wiki: WikiRoot, schema: WikiSchema) -> int:
    """Lifecycle transition."""
    path = Path(args.path)
    if not path.is_absolute():
        path = wiki.root / path
    if not path.exists():
        print(f"Error: File not found: {path}", file=sys.stderr)
        return 1

    meta, body = read_frontmatter(path)

    # Determine entity type
    entity_type = None
    try:
        rel = path.relative_to(wiki.root)
        if rel.as_posix().startswith("wiki/notes"):
            entity_type = "notes"
        elif rel.as_posix().startswith("wiki/topics"):
            entity_type = "topics"
    except ValueError:
        pass

    if not entity_type:
        print("Error: Cannot determine entity type from path.", file=sys.stderr)
        return 1

    current_status = meta.get("status", "")
    target_status = args.target_status

    if not schema.is_valid_transition(entity_type, current_status, target_status):
        allowed = [
            t["to"]
            for t in schema.lifecycle_transitions(entity_type)
            if t["from"] == current_status
        ]
        print(
            f"Error: Invalid transition: {current_status} -> {target_status}. "
            f"Allowed: {', '.join(allowed) if allowed else 'none'}",
            file=sys.stderr,
        )
        return 1

    meta["status"] = target_status
    meta["date_updated"] = date.today().isoformat()
    write_frontmatter(path, meta, body)
    print(f"Transitioned: {current_status} -> {target_status}")
    return 0


def cmd_stats(args: argparse.Namespace, wiki: WikiRoot, schema: WikiSchema) -> int:
    """Wiki statistics."""
    store = EdgeStore(wiki.edges_file)

    # Notes stats
    notes = wiki.all_notes()
    note_types: dict[str, int] = defaultdict(int)
    note_statuses: dict[str, int] = defaultdict(int)
    note_confidences: dict[str, int] = defaultdict(int)
    for f in notes:
        meta, _ = read_frontmatter(f)
        note_types[meta.get("kind", meta.get("type", "?"))] += 1
        note_statuses[meta.get("status", "?")] += 1
        note_confidences[meta.get("confidence", "?")] += 1

    # Topics stats
    topics = wiki.all_topics()

    # Edge stats
    edges = store.load()
    edge_types: dict[str, int] = defaultdict(int)
    for e in edges:
        edge_types[e.get("type", "?")] += 1

    # Orphan count
    connected = set()
    for e in edges:
        connected.add(e["from"])
        connected.add(e["to"])
    all_slugs = set()
    for f in notes:
        meta, _ = read_frontmatter(f)
        all_slugs.add(meta.get("slug", ""))
    orphans = all_slugs - connected
    # Also check related_notes in frontmatter
    for f in notes:
        meta, _ = read_frontmatter(f)
        slug = meta.get("slug", "")
        related = meta.get("related_notes", [])
        if related:
            orphans.discard(slug)

    daily_count = len(wiki.all_daily())
    source_count = len(wiki.all_sources())
    inbox_count = len(wiki.all_inbox())
    reading_files = list(wiki.reading_dir.glob("*.md")) if wiki.reading_dir.exists() else []
    reading_count = len(reading_files)

    print("=== Wiki Statistics ===\n")
    print(f"Notes:  {len(notes)}")
    print(f"Topics: {len(topics)}")
    print(f"Edges:  {len(edges)}")
    print(f"Orphan notes: {len(orphans)}")
    print(f"Daily logs: {daily_count}")
    print(f"Sources:    {source_count}")
    print(f"Inbox:      {inbox_count}")
    print(f"Reading:    {reading_count}")

    if note_types:
        print("\nNotes by type:")
        for t, c in sorted(note_types.items(), key=lambda x: -x[1]):
            print(f"  {t:12s}  {c}")

    if note_statuses:
        print("\nNotes by status:")
        for s, c in sorted(note_statuses.items(), key=lambda x: -x[1]):
            print(f"  {s:12s}  {c}")

    if note_confidences:
        print("\nNotes by confidence:")
        for cv, c in sorted(note_confidences.items(), key=lambda x: -x[1]):
            print(f"  {cv:12s}  {c}")

    if edge_types:
        print("\nEdges by type:")
        for t, c in sorted(edge_types.items(), key=lambda x: -x[1]):
            print(f"  {t:12s}  {c}")

    return 0


def cmd_review(args: argparse.Namespace, wiki: WikiRoot, schema: WikiSchema) -> int:
    """Mark a note as reviewed."""
    path = wiki.note_path(args.slug)
    if not path.exists():
        print(f"Error: Note not found: {args.slug}", file=sys.stderr)
        return 1

    meta, body = read_frontmatter(path)
    meta["date_last_reviewed"] = date.today().isoformat()
    meta["review_count"] = meta.get("review_count", 0) + 1
    meta["date_updated"] = date.today().isoformat()

    if args.confidence:
        old_conf = meta.get("confidence", "?")
        meta["confidence"] = args.confidence
        print(f"Confidence: {old_conf} -> {args.confidence}")

    write_frontmatter(path, meta, body)
    print(
        f"Reviewed: {args.slug} (review #{meta['review_count']}, "
        f"confidence: {meta.get('confidence', '?')})"
    )
    return 0


def _get_note_meta(wiki: WikiRoot) -> dict[str, dict]:
    """Load all note metadata into a dict keyed by slug."""
    result = {}
    for f in wiki.all_notes():
        meta, body = read_frontmatter(f)
        slug = meta.get("slug", f.stem)
        result[slug] = {**meta, "_body": body, "_path": f}
    return result


def cmd_query(args: argparse.Namespace, wiki: WikiRoot, schema: WikiSchema) -> int:
    """Run queries."""
    store = EdgeStore(wiki.edges_file)

    if args.query_type == "review-queue":
        return _query_review_queue(args, wiki, schema, store)
    elif args.query_type == "questions":
        return _query_questions(args, wiki, schema, store)
    elif args.query_type == "stale":
        return _query_stale(args, wiki, schema, store)
    elif args.query_type == "orphan":
        return _query_orphan(args, wiki, schema, store)
    else:
        print("Error: Specify a query type: review-queue, questions, stale, orphan", file=sys.stderr)
        return 1


def _query_review_queue(
    args: argparse.Namespace, wiki: WikiRoot, schema: WikiSchema, store: EdgeStore
) -> int:
    """Review queue: scored by staleness × confidence weight × connectivity."""
    all_meta = _get_note_meta(wiki)
    today = date.today()
    scored = []

    for slug, meta in all_meta.items():
        status = meta.get("status", "seed")
        if status == "archived":
            continue

        # Staleness factor
        last_reviewed = meta.get("date_last_reviewed")
        if last_reviewed:
            try:
                lr_date = date.fromisoformat(str(last_reviewed))
                days_since = (today - lr_date).days
            except (ValueError, TypeError):
                days_since = 90
        else:
            days_since = 90
        staleness = min(days_since / 30.0, 3.0)

        # Confidence weight
        confidence = meta.get("confidence", "forming")
        conf_weight = CONFIDENCE_WEIGHTS.get(confidence, 1.0)

        # Connectivity bonus
        in_deg = store.in_degree(slug)
        connectivity = min(1.0 + in_deg * 0.1, 2.0)

        score = staleness * conf_weight * connectivity
        scored.append((score, slug, meta))

    scored.sort(key=lambda x: -x[0])
    limit = args.limit if hasattr(args, "limit") and args.limit else 10

    print(f"=== Review Queue (top {limit}) ===\n")
    for score, slug, meta in scored[:limit]:
        title = meta.get("title", slug)
        confidence = meta.get("confidence", "?")
        last_reviewed = meta.get("date_last_reviewed", "never")
        print(f"  {score:5.1f}  {slug}")
        print(f"         {title}  (confidence: {confidence}, last reviewed: {last_reviewed})")

    return 0


def _query_questions(
    args: argparse.Namespace, wiki: WikiRoot, schema: WikiSchema, store: EdgeStore
) -> int:
    """List question-type notes."""
    all_meta = _get_note_meta(wiki)
    questions = [(s, m) for s, m in all_meta.items() if m.get("type") == "question"]

    if hasattr(args, "unanswered") and args.unanswered:
        # Filter to those without incoming develops edge
        answered = set()
        for e in store.load():
            if e["type"] == "develops":
                answered.add(e["to"])
        questions = [(s, m) for s, m in questions if s not in answered]

    if not questions:
        print("No questions found.")
        return 0

    print(f"=== Questions ({len(questions)}) ===\n")
    for slug, meta in sorted(questions, key=lambda x: str(x[1].get("date_created", ""))):
        title = meta.get("title", slug)
        status = meta.get("status", "?")
        created = meta.get("date_created", "?")
        print(f"  {slug}")
        print(f"    {title}  (status: {status}, created: {created})")

    return 0


def _query_stale(
    args: argparse.Namespace, wiki: WikiRoot, schema: WikiSchema, store: EdgeStore
) -> int:
    """List stale notes."""
    all_meta = _get_note_meta(wiki)
    today = date.today()
    days = args.days if hasattr(args, "days") and args.days else 30
    stale = []

    for slug, meta in all_meta.items():
        if meta.get("status") == "archived":
            continue
        updated = meta.get("date_updated")
        if updated:
            try:
                u_date = date.fromisoformat(str(updated))
                age = (today - u_date).days
                if age >= days:
                    stale.append((age, slug, meta))
            except (ValueError, TypeError):
                stale.append((999, slug, meta))
        else:
            stale.append((999, slug, meta))

    stale.sort(key=lambda x: -x[0])

    if not stale:
        print(f"No notes stale (threshold: {days} days).")
        return 0

    print(f"=== Stale Notes ({len(stale)}, >{days} days) ===\n")
    for age, slug, meta in stale:
        title = meta.get("title", slug)
        updated = meta.get("date_updated", "never")
        print(f"  {age:4d}d  {slug}  ({title}, updated: {updated})")

    return 0


def _query_orphan(
    args: argparse.Namespace, wiki: WikiRoot, schema: WikiSchema, store: EdgeStore
) -> int:
    """List orphan notes (no edges)."""
    all_meta = _get_note_meta(wiki)
    orphans = []

    for slug, meta in all_meta.items():
        if meta.get("status") == "archived":
            continue
        # Check edges
        connected = store.all_connected_slugs(slug)
        # Check related_notes in frontmatter
        related = meta.get("related_notes", [])
        related_slugs = set()
        for r in related:
            # Strip [[ and ]]
            m = WIKILINK_RE.search(str(r))
            if m:
                related_slugs.add(m.group(1))
            else:
                related_slugs.add(str(r).strip())

        if not connected and not related_slugs:
            orphans.append((slug, meta))

    if not orphans:
        print("No orphan notes found.")
        return 0

    print(f"=== Orphan Notes ({len(orphans)}) ===\n")
    for slug, meta in sorted(orphans, key=lambda x: x[0]):
        title = meta.get("title", slug)
        created = meta.get("date_created", "?")
        print(f"  {slug}  ({title}, created: {created})")

    return 0


def cmd_rebuild_review_queue(
    args: argparse.Namespace, wiki: WikiRoot, schema: WikiSchema
) -> int:
    """Generate review queue markdown."""
    store = EdgeStore(wiki.edges_file)
    all_meta = _get_note_meta(wiki)
    today = date.today()
    scored = []

    for slug, meta in all_meta.items():
        if meta.get("status") == "archived":
            continue
        last_reviewed = meta.get("date_last_reviewed")
        if last_reviewed:
            try:
                lr_date = date.fromisoformat(str(last_reviewed))
                days_since = (today - lr_date).days
            except (ValueError, TypeError):
                days_since = 90
        else:
            days_since = 90
        staleness = min(days_since / 30.0, 3.0)
        confidence = meta.get("confidence", "forming")
        conf_weight = CONFIDENCE_WEIGHTS.get(confidence, 1.0)
        in_deg = store.in_degree(slug)
        connectivity = min(1.0 + in_deg * 0.1, 2.0)
        score = staleness * conf_weight * connectivity
        scored.append((score, slug, meta))

    scored.sort(key=lambda x: -x[0])

    lines = [
        "# Review Queue",
        f"_Generated: {today.isoformat()}_\n",
    ]
    for score, slug, meta in scored[:20]:
        title = meta.get("title", slug)
        confidence = meta.get("confidence", "?")
        last_reviewed = meta.get("date_last_reviewed", "never")
        lines.append(f"- **{score:.1f}** [[{slug}]] — {title} ({confidence}, reviewed: {last_reviewed})")

    out_path = wiki.graph_dir / "review_queue.md"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Review queue written to {out_path}")
    return 0


def cmd_rebuild_timeline(
    args: argparse.Namespace, wiki: WikiRoot, schema: WikiSchema
) -> int:
    """Generate thinking timeline from all notes' 思考日志 sections."""
    all_meta = _get_note_meta(wiki)
    entries: list[tuple[str, str, str]] = []  # (date, slug, text)

    for slug, meta in all_meta.items():
        body = meta.get("_body", "")
        # Find 思考日志 section
        in_section = False
        for line in body.split("\n"):
            if line.strip().startswith("## 思考日志"):
                in_section = True
                continue
            if line.strip().startswith("## ") and in_section:
                break
            if in_section:
                m = TIMELINE_ENTRY_RE.match(line)
                if m:
                    entry_date = m.group(1)
                    entry_text = m.group(2).strip()
                    entries.append((entry_date, slug, entry_text))

    entries.sort(key=lambda x: x[0], reverse=True)

    lines = ["# Thinking Timeline", f"_Generated: {date.today().isoformat()}_\n"]

    current_month = None
    for entry_date, slug, text in entries:
        month = entry_date[:7]  # YYYY-MM
        if month != current_month:
            current_month = month
            lines.append(f"\n## {month}\n")
        lines.append(f"- {entry_date}: [[{slug}]] {text}")

    out_path = wiki.graph_dir / "thinking_timeline.md"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Timeline written to {out_path} ({len(entries)} entries)")
    return 0


def cmd_compile_context(
    args: argparse.Namespace, wiki: WikiRoot, schema: WikiSchema
) -> int:
    """Compile context brief."""
    store = EdgeStore(wiki.edges_file)
    all_meta = _get_note_meta(wiki)
    today = date.today()
    purpose = args.purpose
    topic_slug = args.topic if hasattr(args, "topic") and args.topic else None

    lines = [
        f"# Context Brief: {purpose}",
        f"_Generated: {today.isoformat()}_\n",
    ]

    if purpose == "review":
        # Current review queue + stale + low-confidence
        scored = []
        for slug, meta in all_meta.items():
            if meta.get("status") == "archived":
                continue
            lr = meta.get("date_last_reviewed")
            days = 90
            if lr:
                try:
                    days = (today - date.fromisoformat(str(lr))).days
                except (ValueError, TypeError):
                    pass
            conf = meta.get("confidence", "forming")
            score = min(days / 30, 3) * CONFIDENCE_WEIGHTS.get(conf, 1)
            scored.append((score, slug, meta))
        scored.sort(key=lambda x: -x[0])

        lines.append("## Priority Review Notes\n")
        for score, slug, meta in scored[:10]:
            lines.append(
                f"- [[{slug}]] — {meta.get('title', slug)} "
                f"(confidence: {meta.get('confidence', '?')})"
            )

        # Low confidence notes
        low_conf = [
            (s, m)
            for s, m in all_meta.items()
            if m.get("confidence") in ("hazy", "forming") and m.get("status") != "archived"
        ]
        if low_conf:
            lines.append(f"\n## Low Confidence Notes ({len(low_conf)})\n")
            for slug, meta in sorted(low_conf, key=lambda x: x[0])[:10]:
                lines.append(
                    f"- [[{slug}]] — {meta.get('title', slug)} "
                    f"({meta.get('confidence', '?')})"
                )

    elif purpose == "writing":
        # Notes for a topic
        if topic_slug:
            topic_path = wiki.topic_path(topic_slug)
            if topic_path.exists():
                topic_meta, _ = read_frontmatter(topic_path)
                key_notes = topic_meta.get("key_notes", [])
                lines.append(f"## Notes for Topic: {topic_meta.get('title', topic_slug)}\n")
                for ref in key_notes:
                    m = WIKILINK_RE.search(str(ref))
                    slug = m.group(1) if m else str(ref).strip()
                    if slug in all_meta:
                        nm = all_meta[slug]
                        lines.append(
                            f"- [[{slug}]] — {nm.get('title', slug)} "
                            f"(type: {nm.get('type', '?')}, confidence: {nm.get('confidence', '?')})"
                        )

                # Gaps: low confidence notes
                gaps = [
                    ref
                    for ref in key_notes
                    if any(
                        all_meta.get(
                            (WIKILINK_RE.search(str(ref)).group(1) if WIKILINK_RE.search(str(ref)) else str(ref)),
                            {},
                        ).get("confidence")
                        in ("hazy", "forming")
                        for _ in [1]
                    )
                ]
                if gaps:
                    lines.append(f"\n## Gaps ({len(gaps)})\n")
                    lines.append("These notes have low confidence and may need development:")
                    for ref in gaps:
                        lines.append(f"- {ref}")
        else:
            lines.append("No topic specified. Use --topic <slug> to scope context.")

    elif purpose == "exploring":
        # Orphans + unanswered questions + potential connections
        orphans = []
        for slug, meta in all_meta.items():
            if meta.get("status") == "archived":
                continue
            connected = store.all_connected_slugs(slug)
            related = meta.get("related_notes", [])
            if not connected and not related:
                orphans.append(slug)

        if orphans:
            lines.append(f"## Orphan Notes ({len(orphans)})\n")
            for slug in sorted(orphans)[:10]:
                lines.append(f"- [[{slug}]] — {all_meta[slug].get('title', slug)}")

        # Unanswered questions
        questions = [
            (s, m) for s, m in all_meta.items() if m.get("type") == "question"
        ]
        answered = {e["to"] for e in store.load() if e["type"] == "develops"}
        unanswered = [(s, m) for s, m in questions if s not in answered]
        if unanswered:
            lines.append(f"\n## Unanswered Questions ({len(unanswered)})\n")
            for slug, meta in sorted(unanswered, key=lambda x: x[0])[:10]:
                lines.append(f"- [[{slug}]] — {meta.get('title', slug)}")

        # Tag-based potential connections
        tag_map: dict[str, list[str]] = defaultdict(list)
        for slug, meta in all_meta.items():
            for tag in meta.get("tags", []):
                tag_map[tag].append(slug)
        potential = []
        for tag, slugs in tag_map.items():
            if len(slugs) >= 2:
                for i, s1 in enumerate(slugs):
                    for s2 in slugs[i + 1 :]:
                        if s2 not in store.all_connected_slugs(s1):
                            related_s1 = all_meta[s1].get("related_notes", [])
                            related_s2 = all_meta[s2].get("related_notes", [])
                            s2_in_related = any(s2 in str(r) for r in related_s1)
                            s1_in_related = any(s1 in str(r) for r in related_s2)
                            if not s2_in_related and not s1_in_related:
                                potential.append((s1, s2, tag))
        if potential:
            lines.append(f"\n## Potential Connections ({len(potential)})\n")
            for s1, s2, tag in potential[:10]:
                lines.append(f"- [[{s1}]] ↔ [[{s2}]] (shared tag: {tag})")

    else:  # general
        # Stats + recent activity + health summary
        lines.append("## Statistics\n")
        notes_count = len(wiki.all_notes())
        topics_count = len(wiki.all_topics())
        edges_count = len(store.load())
        lines.append(f"- Notes: {notes_count}")
        lines.append(f"- Topics: {topics_count}")
        lines.append(f"- Edges: {edges_count}")

        # Recent activity (from log)
        if wiki.log_file.exists():
            log_lines = wiki.log_file.read_text(encoding="utf-8").strip().split("\n")
            recent = [l for l in log_lines if l.startswith("- ")][:5]
            if recent:
                lines.append("\n## Recent Activity\n")
                for l in recent:
                    lines.append(l)

    out_path = wiki.graph_dir / "context_brief.md"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Context brief written to {out_path}")
    return 0


def cmd_daily(args: argparse.Namespace, wiki: WikiRoot, schema: WikiSchema) -> int:
    """Create or append to a daily log entry."""
    today = date.today()
    if args.date:
        target_date = date.fromisoformat(args.date)
    else:
        target_date = today

    slug = target_date.isoformat()  # 2026-06-13
    path = wiki.daily_dir / f"{slug}.md"

    if path.exists():
        # Append mode: add content to existing daily log
        if args.append:
            meta, body = read_frontmatter(path)
            section = args.section or "工作记录"
            body += f"\n\n### {section}\n\n{args.content}"
            meta["status"] = "draft"
            write_frontmatter(path, meta, body)
            print(f"Appended to daily log: {slug} (section: {section})")
        else:
            print(f"Daily log already exists: {slug}. Use --append to add content.")
            return 1
    else:
        # Create mode
        log_type = args.log_type or "daily"
        title = f"{target_date.isoformat()} {'日报' if log_type == 'daily' else '周报' if log_type == 'weekly' else '月报'}"
        content = schema.render_template(
            "daily",
            title=title,
            slug=slug,
            date=target_date.isoformat(),
            log_type=log_type,
            tags=[],
            status="draft",
            highlights=args.content or "",
            work="",
            learning="",
            reflections="",
            next_plan="",
        )
        wiki.daily_dir.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        print(f"Created daily log: {slug}")
    return 0


def cmd_inbox(args: argparse.Namespace, wiki: WikiRoot, schema: WikiSchema) -> int:
    """Quick capture to inbox."""
    wiki.inbox_dir.mkdir(parents=True, exist_ok=True)
    slug = generate_slug(args.content[:60]) or f"capture-{datetime.now().strftime('%Y%m%d%H%M%S')}"
    # Ensure unique slug
    path = wiki.inbox_dir / f"{slug}.md"
    if path.exists():
        slug = f"{slug}-{datetime.now().strftime('%H%M%S')}"
        path = wiki.inbox_dir / f"{slug}.md"

    content = f"""---
title: "{args.content[:80]}"
slug: {slug}
tags: []
status: inbox
date_created: {date.today().isoformat()}
---

{args.content}
"""
    path.write_text(content, encoding="utf-8")
    print(f"Captured to inbox: {slug}")
    return 0


def cmd_search(args: argparse.Namespace, wiki: WikiRoot, schema: WikiSchema) -> int:
    """Full-text search across all wiki content."""
    query = args.query.lower()
    results = []

    # Search all entity directories
    search_dirs = [
        ("note", wiki.notes_dir),
        ("reading", wiki.reading_dir),
        ("daily", wiki.daily_dir),
        ("source", wiki.sources_dir),
        ("topic", wiki.topics_dir),
        ("project", wiki.projects_dir),
        ("inbox", wiki.inbox_dir),
    ]

    for dir_type, dir_path in search_dirs:
        if not dir_path.exists():
            continue
        for f in dir_path.glob("*.md"):
            try:
                text = f.read_text(encoding="utf-8")
                if query in text.lower():
                    meta, body = read_frontmatter(f)
                    title = meta.get("title", f.stem)
                    # Find matching lines for context
                    context_lines = []
                    for i, line in enumerate(text.split("\n")):
                        if query in line.lower():
                            context_lines.append(line.strip()[:100])
                            if len(context_lines) >= 2:
                                break
                    results.append(
                        {
                            "type": dir_type,
                            "slug": meta.get("slug", f.stem),
                            "title": title,
                            "path": str(f.relative_to(wiki.root)),
                            "context": context_lines,
                        }
                    )
            except Exception:
                continue

    if not results:
        print(f"No results for '{args.query}'")
        return 0

    print(f"=== Search: '{args.query}' ({len(results)} results) ===\n")
    for r in results:
        print(f"  [{r['type']}] {r['slug']}")
        print(f"    {r['title']}")
        for ctx in r["context"]:
            print(f"    > {ctx}")
        print()

    return 0


def cmd_backlinks(args: argparse.Namespace, wiki: WikiRoot, schema: WikiSchema) -> int:
    """Find all pages that link to a given slug."""
    target_slug = args.slug
    results = []

    all_dirs = [
        wiki.notes_dir,
        wiki.reading_dir,
        wiki.daily_dir,
        wiki.sources_dir,
        wiki.topics_dir,
        wiki.projects_dir,
        wiki.inbox_dir,
    ]

    for dir_path in all_dirs:
        if not dir_path.exists():
            continue
        for f in dir_path.glob("*.md"):
            try:
                meta, body = read_frontmatter(f)
                # Check body wikilinks
                links = extract_wikilinks(body)
                for link_slug, _ in links:
                    if link_slug == target_slug:
                        results.append(
                            {
                                "slug": meta.get("slug", f.stem),
                                "title": meta.get("title", f.stem),
                                "path": str(f.relative_to(wiki.root)),
                                "via": "body wikilink",
                            }
                        )
                        break
                # Check related_notes frontmatter
                for ref in meta.get("related_notes", []):
                    m = WIKILINK_RE.search(str(ref))
                    if m and m.group(1) == target_slug:
                        if not any(r["slug"] == meta.get("slug") for r in results):
                            results.append(
                                {
                                    "slug": meta.get("slug", f.stem),
                                    "title": meta.get("title", f.stem),
                                    "path": str(f.relative_to(wiki.root)),
                                    "via": "related_notes",
                                }
                            )
                        break
            except Exception:
                continue

    if not results:
        print(f"No backlinks found for '{target_slug}'")
        return 0

    print(f"=== Backlinks to [[{target_slug}]] ({len(results)}) ===\n")
    for r in results:
        print(f"  {r['slug']} — {r['title']}  (via {r['via']})")

    return 0


def cmd_evolution(args: argparse.Namespace, wiki: WikiRoot, schema: WikiSchema) -> int:
    """Show git-based change history for a note."""
    import subprocess

    slug = args.slug
    path = wiki.slug_to_path(slug)
    if not path:
        print(f"Error: Note not found: {slug}", file=sys.stderr)
        return 1

    rel_path = str(path.relative_to(wiki.root))

    try:
        result = subprocess.run(
            [
                "git",
                "log",
                "--follow",
                "--pretty=format:%h|%ad|%s",
                "--date=short",
                "--",
                rel_path,
            ],
            capture_output=True,
            text=True,
            cwd=wiki.root,
            encoding="utf-8",
        )
        if result.returncode != 0:
            print("Error: git log failed. Is this a git repository?", file=sys.stderr)
            return 1

        lines = [l for l in result.stdout.strip().split("\n") if l]
        if not lines:
            print(f"No git history for {slug}")
            return 0

        print(f"=== Evolution: {slug} ({len(lines)} commits) ===\n")
        for line in lines[:20]:  # Show last 20 commits
            parts = line.split("|", 2)
            if len(parts) == 3:
                commit_hash, commit_date, message = parts
                print(f"  {commit_date}  {commit_hash}  {message}")

        if len(lines) > 20:
            print(f"\n  ... and {len(lines) - 20} more commits")

    except FileNotFoundError:
        print("Error: git not found. Install git to use evolution tracking.", file=sys.stderr)
        return 1

    return 0


# --------------------------------------------------------------------------- #
#  Argparse setup                                                               #
# --------------------------------------------------------------------------- #


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="note_wiki",
        description="Note Wiki Engine — manage a note-centric personal learning wiki",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="Project root (auto-detected if omitted)",
    )
    sub = parser.add_subparsers(dest="command", help="Available commands")

    # init
    sub.add_parser("init", help="Create wiki directory structure")

    # slug
    p_slug = sub.add_parser("slug", help="Generate slug from title")
    p_slug.add_argument("title", type=str, help="Title to generate slug from")

    # log
    p_log = sub.add_parser("log", help="Append to wiki log")
    p_log.add_argument("message", type=str, help="Log message")

    # read-meta
    p_rm = sub.add_parser("read-meta", help="Read frontmatter from a file")
    p_rm.add_argument("path", type=str, help="Path to markdown file")

    # set-meta
    p_sm = sub.add_parser("set-meta", help="Set a frontmatter field")
    p_sm.add_argument("path", type=str, help="Path to markdown file")
    p_sm.add_argument("field", type=str, help="Field name")
    p_sm.add_argument("value", type=str, help="Field value")

    # add-edge
    p_ae = sub.add_parser("add-edge", help="Add a graph edge")
    p_ae.add_argument("--from", dest="from_slug", required=True, help="Source slug")
    p_ae.add_argument("--to", dest="to_slug", required=True, help="Target slug")
    p_ae.add_argument(
        "--type",
        dest="edge_type",
        required=True,
        choices=["supports", "contradicts", "develops", "relates", "questions", "inspires", "answers", "references"],
        help="Edge type",
    )
    p_ae.add_argument("--evidence", type=str, default="", help="Evidence text")

    # find
    p_find = sub.add_parser("find", help="Search entities")
    p_find.add_argument(
        "entity_type",
        choices=["notes", "topics", "daily", "source", "inbox", "reading", "project"],
        help="Entity type",
    )
    p_find.add_argument("--field", type=str, default=None, help="Filter field name")
    p_find.add_argument("--value", type=str, default=None, help="Filter field value")

    # neighbors
    p_nb = sub.add_parser("neighbors", help="BFS graph traversal")
    p_nb.add_argument("slug", type=str, help="Starting slug")
    p_nb.add_argument("--depth", type=int, default=2, help="Max traversal depth")
    p_nb.add_argument("--types", type=str, default=None, help="Comma-separated edge types")

    # rebuild-index
    sub.add_parser("rebuild-index", help="Rebuild wiki index")

    # transition
    p_tr = sub.add_parser("transition", help="Lifecycle transition")
    p_tr.add_argument("path", type=str, help="Path to markdown file")
    p_tr.add_argument("--to", dest="target_status", required=True, help="Target status")

    # stats
    sub.add_parser("stats", help="Wiki statistics")

    # review
    p_rev = sub.add_parser("review", help="Mark note as reviewed")
    p_rev.add_argument("slug", type=str, help="Note slug")
    p_rev.add_argument(
        "--confidence",
        choices=["hazy", "forming", "solid", "clear"],
        default=None,
        help="Updated confidence level",
    )

    # query
    p_query = sub.add_parser("query", help="Run queries")
    qsub = p_query.add_subparsers(dest="query_type", help="Query types")

    p_qr = qsub.add_parser("review-queue", help="Review recommendations")
    p_qr.add_argument("--limit", type=int, default=10, help="Max results")

    p_qq = qsub.add_parser("questions", help="List question notes")
    p_qq.add_argument("--unanswered", action="store_true", help="Only unanswered questions")

    p_qs = qsub.add_parser("stale", help="List stale notes")
    p_qs.add_argument("--days", type=int, default=30, help="Staleness threshold")

    qsub.add_parser("orphan", help="List orphan notes")

    # rebuild-review-queue
    sub.add_parser("rebuild-review-queue", help="Generate review queue markdown")

    # rebuild-timeline
    sub.add_parser("rebuild-timeline", help="Generate thinking timeline")

    # compile-context
    p_cc = sub.add_parser("compile-context", help="Compile context brief")
    p_cc.add_argument(
        "--for",
        dest="purpose",
        required=True,
        choices=["review", "writing", "exploring", "general"],
        help="Context purpose",
    )
    p_cc.add_argument("--topic", type=str, default=None, help="Scope to topic slug")

    # daily
    p_daily = sub.add_parser("daily", help="Create or append to daily log")
    p_daily.add_argument("content", nargs="?", default=None, help="Content to add")
    p_daily.add_argument("--date", type=str, default=None, help="Date (YYYY-MM-DD, default: today)")
    p_daily.add_argument("--log-type", choices=["daily", "weekly", "monthly"], default="daily")
    p_daily.add_argument("--append", action="store_true", help="Append to existing log")
    p_daily.add_argument("--section", type=str, default=None, help="Section to append to")

    # inbox
    p_inbox = sub.add_parser("inbox", help="Quick capture to inbox")
    p_inbox.add_argument("content", type=str, help="Content to capture")

    # search
    p_search = sub.add_parser("search", help="Full-text search across all wiki content")
    p_search.add_argument("query", type=str, help="Search query")

    # backlinks
    p_bl = sub.add_parser("backlinks", help="Find all pages linking to a slug")
    p_bl.add_argument("slug", type=str, help="Target slug to find backlinks for")

    # evolution
    p_evo = sub.add_parser("evolution", help="Show git history for a note")
    p_evo.add_argument("slug", type=str, help="Note slug")

    return parser


# --------------------------------------------------------------------------- #
#  Main                                                                         #
# --------------------------------------------------------------------------- #

COMMANDS = {
    "init": cmd_init,
    "slug": cmd_slug,
    "log": cmd_log,
    "read-meta": cmd_read_meta,
    "set-meta": cmd_set_meta,
    "add-edge": cmd_add_edge,
    "find": cmd_find,
    "neighbors": cmd_neighbors,
    "rebuild-index": cmd_rebuild_index,
    "transition": cmd_transition,
    "stats": cmd_stats,
    "review": cmd_review,
    "query": cmd_query,
    "rebuild-review-queue": cmd_rebuild_review_queue,
    "rebuild-timeline": cmd_rebuild_timeline,
    "compile-context": cmd_compile_context,
    "daily": cmd_daily,
    "inbox": cmd_inbox,
    "search": cmd_search,
    "backlinks": cmd_backlinks,
    "evolution": cmd_evolution,
}


def main():
    parser = build_parser()
    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    # Discover or use specified root
    if args.root:
        wiki = WikiRoot(args.root)
    else:
        wiki = WikiRoot.discover()

    schema = WikiSchema(wiki.root)

    cmd_func = COMMANDS.get(args.command)
    if cmd_func is None:
        print(f"Error: Unknown command '{args.command}'", file=sys.stderr)
        sys.exit(1)

    try:
        exit_code = cmd_func(args, wiki, schema)
        sys.exit(exit_code or 0)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
