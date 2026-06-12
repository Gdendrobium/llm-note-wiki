#!/usr/bin/env python3
"""
Note Wiki Lint — structural and learning quality validation.

Usage:
    python tools/lint.py [options]

Options:
    --root PATH    Project root (auto-detected if omitted)
    --fix          Auto-fix what's fixable
    --json         Output machine-readable JSON
    --severity     Minimum severity: error, warning, info (default: info)
    --rules        Comma-separated rule categories: STRUCT, LEARN (default: all)
"""

from __future__ import annotations

import argparse
import io
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path
from typing import Literal

# Ensure UTF-8 output on Windows (GBK console default breaks on CJK text)
if sys.platform == "win32" and not getattr(sys.stdout, "_note_wiki_utf8_wrapped", False):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")
    sys.stdout._note_wiki_utf8_wrapped = True

# Allow running as `python tools/lint.py` from project root
_project_root = Path(__file__).resolve().parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

import frontmatter  # noqa: E402

from runtime.loader import WikiSchema  # noqa: E402

# Reuse core classes from note_wiki
sys.path.insert(0, str(Path(__file__).resolve().parent))
from note_wiki import (  # noqa: E402
    WIKILINK_RE,
    EdgeStore,
    WikiRoot,
    extract_wikilinks,
    read_frontmatter,
    write_frontmatter,
)


# --------------------------------------------------------------------------- #
#  Helpers                                                                      #
# --------------------------------------------------------------------------- #


def _all_entity_files(wiki: WikiRoot) -> list[Path]:
    """Collect all markdown files from all entity directories."""
    files: list[Path] = []
    for dir_path in [
        wiki.notes_dir,
        wiki.topics_dir,
        wiki.daily_dir,
        wiki.sources_dir,
        wiki.reading_dir,
        wiki.projects_dir,
        wiki.inbox_dir,
    ]:
        if dir_path.exists():
            files.extend(dir_path.glob("*.md"))
    return sorted(files)


def _files_for_entity_type(wiki: WikiRoot, schema: WikiSchema, entity_type: str) -> list[Path]:
    """Collect markdown files for a specific entity type using schema config."""
    entity_dir = wiki.root / schema.entity_config(entity_type)["dir"]
    if not entity_dir.exists():
        return []
    return sorted(entity_dir.glob("*.md"))


# --------------------------------------------------------------------------- #
#  LintResult                                                                   #
# --------------------------------------------------------------------------- #


@dataclass
class LintResult:
    severity: Literal["error", "warning", "info"]
    rule_id: str
    message: str
    path: str | None = None
    suggestion: str | None = None

    @property
    def icon(self) -> str:
        return {"error": "[ERR]", "warning": "[WARN]", "info": "[INFO]"}.get(self.severity, "[?]")

    def to_dict(self) -> dict:
        d = asdict(self)
        d["icon"] = self.icon
        return d


# --------------------------------------------------------------------------- #
#  Structural checks                                                            #
# --------------------------------------------------------------------------- #


def check_broken_links(wiki: WikiRoot, schema: WikiSchema) -> list[LintResult]:
    """STRUCT_001: Check for broken [[wikilinks]] in all entity bodies."""
    results = []
    for f in _all_entity_files(wiki):
        meta, body = read_frontmatter(f)
        links = extract_wikilinks(body)
        for slug, _display in links:
            target = wiki.resolve_wikilink(slug)
            if target is None:
                results.append(
                    LintResult(
                        severity="error",
                        rule_id="STRUCT_001",
                        message=f"Broken wikilink: [[{slug}]]",
                        path=str(f.relative_to(wiki.root)),
                        suggestion=f"Create a page with slug '{slug}' or fix the link",
                    )
                )
    return results


def check_orphan_pages(wiki: WikiRoot, schema: WikiSchema) -> list[LintResult]:
    """STRUCT_002: Check for pages with zero incoming links or edges."""
    results = []
    store = EdgeStore(wiki.edges_file)
    all_files = _all_entity_files(wiki)

    # Collect all incoming targets
    incoming: set[str] = set()
    for e in store.load():
        incoming.add(e["to"])

    # Also check related_notes and key_notes
    for f in all_files:
        meta, _ = read_frontmatter(f)
        for field_name in ("related_notes", "key_notes", "extracted_notes"):
            refs = meta.get(field_name, [])
            for ref in refs:
                m = WIKILINK_RE.search(str(ref))
                if m:
                    incoming.add(m.group(1))

    # Check wikilinks in bodies
    for f in all_files:
        _, body = read_frontmatter(f)
        for slug, _ in extract_wikilinks(body):
            incoming.add(slug)

    # Check parent_topic
    for f in all_files:
        meta, _ = read_frontmatter(f)
        pt = meta.get("parent_topic")
        if pt:
            incoming.add(str(pt))

    for f in all_files:
        meta, _ = read_frontmatter(f)
        slug = meta.get("slug", f.stem)
        if slug not in incoming:
            results.append(
                LintResult(
                    severity="warning",
                    rule_id="STRUCT_002",
                    message=f"Orphan page: no incoming links or edges",
                    path=str(f.relative_to(wiki.root)),
                    suggestion="Add wikilinks from other notes, or add edges via add-edge",
                )
            )
    return results


def check_missing_required_fields(
    wiki: WikiRoot, schema: WikiSchema
) -> list[LintResult]:
    """STRUCT_003: Check for missing required frontmatter fields."""
    results = []
    for entity_type in schema.entity_types():
        required = schema.required_fields(entity_type)
        files = _files_for_entity_type(wiki, schema, entity_type)
        for f in files:
            meta, _ = read_frontmatter(f)
            for field_name in required:
                val = meta.get(field_name)
                if val is None or (isinstance(val, str) and val.strip() == ""):
                    results.append(
                        LintResult(
                            severity="error",
                            rule_id="STRUCT_003",
                            message=f"Missing required field: {field_name}",
                            path=str(f.relative_to(wiki.root)),
                            suggestion=f"Add '{field_name}' to frontmatter",
                        )
                    )
    return results


def check_invalid_enums(wiki: WikiRoot, schema: WikiSchema) -> list[LintResult]:
    """STRUCT_004: Check for invalid enum values."""
    results = []
    for entity_type in schema.entity_types():
        fields = schema.entity_fields(entity_type)
        enum_fields = {
            name: cfg.get("values", [])
            for name, cfg in fields.items()
            if cfg.get("type") == "enum"
        }
        files = _files_for_entity_type(wiki, schema, entity_type)
        for f in files:
            meta, _ = read_frontmatter(f)
            for field_name, valid_values in enum_fields.items():
                val = meta.get(field_name)
                if val is not None and val not in valid_values:
                    results.append(
                        LintResult(
                            severity="error",
                            rule_id="STRUCT_004",
                            message=(
                                f"Invalid enum value '{val}' for {field_name}. "
                                f"Allowed: {', '.join(valid_values)}"
                            ),
                            path=str(f.relative_to(wiki.root)),
                            suggestion=f"Change to one of: {', '.join(valid_values)}",
                        )
                    )
    return results


def check_xref_asymmetry(wiki: WikiRoot, schema: WikiSchema) -> list[LintResult]:
    """STRUCT_005: Check xref rule symmetry."""
    results = []

    # Rule: related_notes should be symmetric
    notes_meta: dict[str, dict] = {}
    for f in wiki.all_notes():
        meta, _ = read_frontmatter(f)
        slug = meta.get("slug", f.stem)
        notes_meta[slug] = meta

    for slug, meta in notes_meta.items():
        related = meta.get("related_notes", [])
        for ref in related:
            m = WIKILINK_RE.search(str(ref))
            target_slug = m.group(1) if m else str(ref).strip()
            if target_slug in notes_meta:
                target_related = notes_meta[target_slug].get("related_notes", [])
                target_slugs = set()
                for tr in target_related:
                    tm = WIKILINK_RE.search(str(tr))
                    if tm:
                        target_slugs.add(tm.group(1))
                    else:
                        target_slugs.add(str(tr).strip())
                if slug not in target_slugs:
                    results.append(
                        LintResult(
                            severity="warning",
                            rule_id="STRUCT_005",
                            message=(
                                f"Xref asymmetry: [[{slug}]] lists [[{target_slug}]] "
                                f"in related_notes, but not vice versa"
                            ),
                            path=str(wiki.note_path(slug).relative_to(wiki.root)),
                            suggestion=f"Add [[{slug}]] to {target_slug}'s related_notes",
                        )
                    )
    return results


def check_edge_consistency(wiki: WikiRoot, schema: WikiSchema) -> list[LintResult]:
    """STRUCT_006: Check edges reference existing slugs and valid types."""
    results = []
    store = EdgeStore(wiki.edges_file)
    valid_types = set(schema.edge_types())

    all_slugs = set()
    for f in _all_entity_files(wiki):
        meta, _ = read_frontmatter(f)
        all_slugs.add(meta.get("slug", f.stem))

    for e in store.load():
        if e["type"] not in valid_types:
            results.append(
                LintResult(
                    severity="error",
                    rule_id="STRUCT_006",
                    message=f"Invalid edge type: '{e['type']}'",
                    suggestion=f"Use one of: {', '.join(sorted(valid_types))}",
                )
            )
        if e["from"] not in all_slugs:
            results.append(
                LintResult(
                    severity="error",
                    rule_id="STRUCT_006",
                    message=f"Edge references non-existent source: '{e['from']}'",
                    suggestion=f"Create a page with slug '{e['from']}' or remove the edge",
                )
            )
        if e["to"] not in all_slugs:
            results.append(
                LintResult(
                    severity="error",
                    rule_id="STRUCT_006",
                    message=f"Edge references non-existent target: '{e['to']}'",
                    suggestion=f"Create a page with slug '{e['to']}' or remove the edge",
                )
            )
    return results


# --------------------------------------------------------------------------- #
#  Learning quality checks                                                      #
# --------------------------------------------------------------------------- #


def check_isolated_notes(wiki: WikiRoot, schema: WikiSchema) -> list[LintResult]:
    """LEARN_001: Notes with no related_notes and no edges."""
    results = []
    store = EdgeStore(wiki.edges_file)

    for f in wiki.all_notes():
        meta, _ = read_frontmatter(f)
        slug = meta.get("slug", f.stem)
        if meta.get("status") == "archived":
            continue

        connected = store.all_connected_slugs(slug)
        related = meta.get("related_notes", [])
        related_slugs = set()
        for r in related:
            m = WIKILINK_RE.search(str(r))
            related_slugs.add(m.group(1) if m else str(r).strip())

        if not connected and not related_slugs:
            results.append(
                LintResult(
                    severity="warning",
                    rule_id="LEARN_001",
                    message="Isolated note: no connections to other notes",
                    path=str(f.relative_to(wiki.root)),
                    suggestion="Add related_notes or edges to connect this note to your knowledge graph",
                )
            )
    return results


def check_dangling_questions(wiki: WikiRoot, schema: WikiSchema) -> list[LintResult]:
    """LEARN_002: Question notes >30 days old with no develops edge."""
    results = []
    store = EdgeStore(wiki.edges_file)
    today = date.today()

    answered = {e["to"] for e in store.load() if e["type"] == "develops"}

    for f in wiki.all_notes():
        meta, _ = read_frontmatter(f)
        if meta.get("type") != "question":
            continue
        slug = meta.get("slug", f.stem)
        if slug in answered:
            continue

        created = meta.get("date_created")
        if created:
            try:
                c_date = date.fromisoformat(str(created))
                age = (today - c_date).days
                if age > 30:
                    results.append(
                        LintResult(
                            severity="warning",
                            rule_id="LEARN_002",
                            message=f"Dangling question: {age} days old, unanswered",
                            path=str(f.relative_to(wiki.root)),
                            suggestion="Create an answer note and connect it with a 'develops' edge",
                        )
                    )
            except (ValueError, TypeError):
                pass
    return results


def check_weak_notes(wiki: WikiRoot, schema: WikiSchema) -> list[LintResult]:
    """LEARN_003: Seed notes not updated for >14 days."""
    results = []
    today = date.today()

    for f in wiki.all_notes():
        meta, _ = read_frontmatter(f)
        if meta.get("status") != "seed":
            continue
        updated = meta.get("date_updated")
        if updated:
            try:
                u_date = date.fromisoformat(str(updated))
                age = (today - u_date).days
                if age > 14:
                    results.append(
                        LintResult(
                            severity="info",
                            rule_id="LEARN_003",
                            message=f"Weak note: seed for {age} days without development",
                            path=str(f.relative_to(wiki.root)),
                            suggestion="Develop the note further or archive it if no longer relevant",
                        )
                    )
            except (ValueError, TypeError):
                pass
    return results


def check_confident_but_isolated(
    wiki: WikiRoot, schema: WikiSchema
) -> list[LintResult]:
    """LEARN_004: High confidence but no connections."""
    results = []
    store = EdgeStore(wiki.edges_file)

    for f in wiki.all_notes():
        meta, _ = read_frontmatter(f)
        slug = meta.get("slug", f.stem)
        if meta.get("status") == "archived":
            continue
        if meta.get("confidence") != "clear":
            continue

        connected = store.all_connected_slugs(slug)
        related = meta.get("related_notes", [])

        if not connected and not related:
            results.append(
                LintResult(
                    severity="info",
                    rule_id="LEARN_004",
                    message="Confident but isolated: clear confidence but no connections",
                    path=str(f.relative_to(wiki.root)),
                    suggestion="Connect this well-understood note to related knowledge",
                )
            )
    return results


def check_missing_sources(wiki: WikiRoot, schema: WikiSchema) -> list[LintResult]:
    """LEARN_005: Reading notes (kind=reading) without source_refs."""
    results = []

    for f in wiki.all_notes():
        meta, _ = read_frontmatter(f)
        kind = meta.get("kind", "")
        if kind != "reading":
            continue
        source_refs = meta.get("source_refs", [])
        if not source_refs:
            results.append(
                LintResult(
                    severity="info",
                    rule_id="LEARN_005",
                    message=f"Missing sources: reading note without source_refs",
                    path=str(f.relative_to(wiki.root)),
                    suggestion="Add source_refs pointing to the documents this is based on",
                )
            )
    return results


def check_unresolved_contradictions(
    wiki: WikiRoot, schema: WikiSchema
) -> list[LintResult]:
    """LEARN_006: Contradicts edges where neither note was recently updated."""
    results = []
    store = EdgeStore(wiki.edges_file)
    today = date.today()

    contradicts = store.edges_of_type("contradicts")
    seen = set()

    for e in contradicts:
        pair = tuple(sorted([e["from"], e["to"]]))
        if pair in seen:
            continue
        seen.add(pair)

        from_path = wiki.note_path(e["from"])
        to_path = wiki.note_path(e["to"])

        if not from_path.exists() or not to_path.exists():
            continue

        from_meta, from_body = read_frontmatter(from_path)
        to_meta, to_body = read_frontmatter(to_path)

        # Check if either note's 思考日志 was updated recently (within 14 days)
        from_recent = False
        to_recent = False

        from_updated = from_meta.get("date_updated")
        to_updated = to_meta.get("date_updated")

        if from_updated:
            try:
                from_recent = (today - date.fromisoformat(str(from_updated))).days <= 14
            except (ValueError, TypeError):
                pass
        if to_updated:
            try:
                to_recent = (today - date.fromisoformat(str(to_updated))).days <= 14
            except (ValueError, TypeError):
                pass

        if not from_recent and not to_recent:
            results.append(
                LintResult(
                    severity="warning",
                    rule_id="LEARN_006",
                    message=(
                        f"Unresolved contradiction: [[{e['from']}]] ↔ [[{e['to']}]] "
                        f"neither updated recently"
                    ),
                    suggestion="Review the contradiction and update one or both notes' thinking log",
                )
            )
    return results


def check_dead_source_links(wiki: WikiRoot, schema: WikiSchema) -> list[LintResult]:
    """LEARN_007: source_refs pointing to non-existent files."""
    results = []

    for f in wiki.all_notes():
        meta, _ = read_frontmatter(f)
        source_refs = meta.get("source_refs", [])
        for ref in source_refs:
            ref_path = wiki.root / str(ref).strip('"').strip("'")
            if not ref_path.exists():
                results.append(
                    LintResult(
                        severity="info",
                        rule_id="LEARN_007",
                        message=f"Dead source link: {ref} does not exist",
                        path=str(f.relative_to(wiki.root)),
                        suggestion=f"Add the file to {ref} or remove the source_ref",
                    )
                )
    return results


def check_inbox_staleness(wiki: WikiRoot, schema: WikiSchema) -> list[LintResult]:
    """LEARN_008: Inbox items older than 7 days should be processed."""
    results = []
    today = date.today()
    for f in wiki.all_inbox():
        meta, _ = read_frontmatter(f)
        created = meta.get("date_created")
        if created:
            try:
                c_date = date.fromisoformat(str(created))
                age = (today - c_date).days
                if age > 7:
                    results.append(
                        LintResult(
                            severity="info",
                            rule_id="LEARN_008",
                            message=f"Inbox item {age} days old — consider processing",
                            path=str(f.relative_to(wiki.root)),
                            suggestion="Move to notes/, reading/, or archive it",
                        )
                    )
            except (ValueError, TypeError):
                pass
    return results


# --------------------------------------------------------------------------- #
#  Runner                                                                       #
# --------------------------------------------------------------------------- #


ALL_CHECKS = {
    "STRUCT": [
        check_broken_links,
        check_orphan_pages,
        check_missing_required_fields,
        check_invalid_enums,
        check_xref_asymmetry,
        check_edge_consistency,
    ],
    "LEARN": [
        check_isolated_notes,
        check_dangling_questions,
        check_weak_notes,
        check_confident_but_isolated,
        check_missing_sources,
        check_unresolved_contradictions,
        check_dead_source_links,
        check_inbox_staleness,
    ],
}


def run_lint(
    wiki: WikiRoot,
    schema: WikiSchema,
    categories: list[str] | None = None,
    min_severity: str = "info",
) -> list[LintResult]:
    """Run all lint checks and return results."""
    if categories is None:
        categories = list(ALL_CHECKS.keys())

    severity_order = {"info": 0, "warning": 1, "error": 2}
    min_level = severity_order.get(min_severity, 0)

    results: list[LintResult] = []
    for cat in categories:
        checks = ALL_CHECKS.get(cat, [])
        for check_fn in checks:
            results.extend(check_fn(wiki, schema))

    # Filter by severity
    filtered = [r for r in results if severity_order.get(r.severity, 0) >= min_level]
    # Sort: errors first, then warnings, then info
    filtered.sort(key=lambda r: -severity_order.get(r.severity, 0))
    return filtered


def auto_fix(wiki: WikiRoot, schema: WikiSchema, results: list[LintResult]) -> int:
    """Auto-fix what's fixable. Returns count of fixes applied."""
    fixes = 0

    for r in results:
        # Fix xref asymmetry (STRUCT_005)
        if r.rule_id == "STRUCT_005" and r.path:
            # Extract slugs from message
            m = re.search(r"\[\[(\S+?)\]\] lists \[\[(\S+?)\]\]", r.message)
            if m:
                slug_a, slug_b = m.group(1), m.group(2)
                path_b = wiki.note_path(slug_b)
                if path_b.exists():
                    meta_b, body_b = read_frontmatter(path_b)
                    related = meta_b.get("related_notes", [])
                    link_str = f"[[{slug_a}]]"
                    if not any(slug_a in str(r) for r in related):
                        related.append(link_str)
                        meta_b["related_notes"] = related
                        write_frontmatter(path_b, meta_b, body_b)
                        fixes += 1

    return fixes


# --------------------------------------------------------------------------- #
#  CLI                                                                          #
# --------------------------------------------------------------------------- #


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="note_lint",
        description="Note Wiki Lint — structural and learning quality validation",
    )
    parser.add_argument("--root", type=Path, default=None, help="Project root")
    parser.add_argument("--fix", action="store_true", help="Auto-fix what's fixable")
    parser.add_argument("--json", action="store_true", dest="json_output", help="JSON output")
    parser.add_argument(
        "--severity",
        choices=["error", "warning", "info"],
        default="info",
        help="Minimum severity (default: info)",
    )
    parser.add_argument(
        "--rules",
        type=str,
        default=None,
        help="Comma-separated categories: STRUCT, LEARN (default: all)",
    )
    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    if args.root:
        wiki = WikiRoot(args.root)
    else:
        wiki = WikiRoot.discover()

    schema = WikiSchema(wiki.root)

    categories = None
    if args.rules:
        categories = [r.strip().upper() for r in args.rules.split(",")]

    results = run_lint(wiki, schema, categories=categories, min_severity=args.severity)

    if args.fix:
        fixes = auto_fix(wiki, schema, results)
        if fixes:
            print(f"Auto-fixed {fixes} issue(s).\n")
            # Re-run after fix
            results = run_lint(wiki, schema, categories=categories, min_severity=args.severity)

    if args.json_output:
        output = [r.to_dict() for r in results]
        print(json.dumps(output, ensure_ascii=False, indent=2))
    else:
        if not results:
            print("OK: No issues found!")
        else:
            errors = sum(1 for r in results if r.severity == "error")
            warnings = sum(1 for r in results if r.severity == "warning")
            infos = sum(1 for r in results if r.severity == "info")

            for r in results:
                location = f" ({r.path})" if r.path else ""
                print(f"  {r.icon} [{r.rule_id}]{location} {r.message}")
                if r.suggestion:
                    print(f"    → {r.suggestion}")

            print(f"\n{'='*60}")
            print(f"Total: {len(results)} issue(s)")
            if errors:
                print(f"  [ERR] Errors:   {errors}")
            if warnings:
                print(f"  [WARN] Warnings: {warnings}")
            if infos:
                print(f"  [INFO] Info:     {infos}")

    # Exit code: 1 if errors, 2 if warnings only, 0 if clean
    has_errors = any(r.severity == "error" for r in results)
    has_warnings = any(r.severity == "warning" for r in results)
    sys.exit(1 if has_errors else (2 if has_warnings else 0))


if __name__ == "__main__":
    main()
