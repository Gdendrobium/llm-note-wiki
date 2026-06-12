"""
Schema access API for the Note Wiki system.

Usage:
    from runtime.loader import WikiSchema
    schema = WikiSchema(root_path)
    schema.entity_types()  # ["notes", "topics"]
    schema.edge_types()    # ["supports", "contradicts", ...]
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

try:
    from jinja2 import Environment, FileSystemLoader
except ImportError:
    Environment = None  # type: ignore[assignment,misc]
    FileSystemLoader = None  # type: ignore[assignment,misc]


class WikiSchema:
    """Loads and provides access to all schema definitions."""

    def __init__(self, root: Path | None = None):
        if root is None:
            root = Path(__file__).resolve().parent.parent
        self.root = root.resolve()
        self._schema_dir = Path(__file__).resolve().parent / "schema"
        self._policy_dir = Path(__file__).resolve().parent / "policy"
        self._template_dir = Path(__file__).resolve().parent / "templates"

        # Load all schema files eagerly
        self._entities = self._load_yaml(self._schema_dir / "entities.yaml")
        self._edges = self._load_yaml(self._schema_dir / "edges.yaml")
        self._xref = self._load_yaml(self._schema_dir / "xref.yaml")
        self._conventions = self._load_yaml(self._schema_dir / "conventions.yaml")
        self._writers = self._load_yaml(self._policy_dir / "writers.yaml")

        # Jinja2 environment for template rendering
        if Environment is not None and self._template_dir.exists():
            self._jinja_env = Environment(
                loader=FileSystemLoader(str(self._template_dir)),
                keep_trailing_newline=True,
            )
        else:
            self._jinja_env = None

    # ------------------------------------------------------------------ #
    #  Internal helpers                                                    #
    # ------------------------------------------------------------------ #

    def _load_yaml(self, path: Path) -> dict:
        with open(path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}

    # ------------------------------------------------------------------ #
    #  Entity access                                                       #
    # ------------------------------------------------------------------ #

    def entity_types(self) -> list[str]:
        """Returns: ["notes", "topics"]"""
        return list(self._entities.get("entities", {}).keys())

    def entity_config(self, entity_type: str) -> dict:
        """Returns full entity config dict."""
        entities = self._entities.get("entities", {})
        if entity_type not in entities:
            raise KeyError(f"Unknown entity type: {entity_type}")
        return entities[entity_type]

    def entity_dir(self, entity_type: str) -> Path:
        """Returns the directory for this entity type (relative to root)."""
        return self.root / self.entity_config(entity_type)["dir"]

    def entity_fields(self, entity_type: str) -> dict:
        """Returns field definitions dict for the entity type."""
        return self.entity_config(entity_type).get("fields", {})

    def required_fields(self, entity_type: str) -> list[str]:
        """Returns field names where required=true."""
        fields = self.entity_fields(entity_type)
        return [name for name, cfg in fields.items() if cfg.get("required", False)]

    def field_default(self, entity_type: str, field: str) -> Any:
        """Returns default value for a field, or None."""
        fields = self.entity_fields(entity_type)
        if field not in fields:
            return None
        return fields[field].get("default")

    def field_type(self, entity_type: str, field: str) -> str | None:
        """Returns the type string for a field."""
        fields = self.entity_fields(entity_type)
        if field not in fields:
            return None
        return fields[field].get("type")

    def enum_values(self, entity_type: str, field: str) -> list[str] | None:
        """Returns enum values if field is enum type, else None."""
        fields = self.entity_fields(entity_type)
        if field not in fields:
            return None
        fcfg = fields[field]
        if fcfg.get("type") == "enum":
            return fcfg.get("values")
        return None

    def lifecycle_stages(self, entity_type: str) -> list[str]:
        """Returns lifecycle stages."""
        lc = self.entity_config(entity_type).get("lifecycle", {})
        return lc.get("stages", [])

    def lifecycle_transitions(self, entity_type: str) -> list[dict]:
        """Returns allowed lifecycle transitions."""
        lc = self.entity_config(entity_type).get("lifecycle", {})
        return lc.get("transitions", [])

    def is_valid_transition(self, entity_type: str, from_status: str, to_status: str) -> bool:
        """Check if a lifecycle transition is allowed."""
        for t in self.lifecycle_transitions(entity_type):
            if t["from"] == from_status and t["to"] == to_status:
                return True
        return False

    # ------------------------------------------------------------------ #
    #  Edge access                                                         #
    # ------------------------------------------------------------------ #

    def edge_types(self) -> list[str]:
        """Returns all edge type names."""
        return list(self._edges.get("edges", {}).keys())

    def edge_config(self, edge_type: str) -> dict:
        """Returns config for a specific edge type."""
        edges = self._edges.get("edges", {})
        if edge_type not in edges:
            raise KeyError(f"Unknown edge type: {edge_type}")
        return edges[edge_type]

    def edge_direction(self, edge_type: str) -> str:
        """Returns 'directed' or 'symmetric'."""
        return self.edge_config(edge_type).get("direction", "directed")

    def edge_endpoints(self, edge_type: str) -> dict:
        """Returns {"from": "notes", "to": "notes"}."""
        return self.edge_config(edge_type).get("endpoints", {})

    def edge_attributes(self, edge_type: str) -> dict:
        """Returns attribute definitions for an edge type."""
        return self.edge_config(edge_type).get("attributes", {})

    def is_symmetric(self, edge_type: str) -> bool:
        """Check if an edge type is symmetric."""
        return self.edge_direction(edge_type) == "symmetric"

    # ------------------------------------------------------------------ #
    #  Xref access                                                         #
    # ------------------------------------------------------------------ #

    def xref_rules(self) -> list[dict]:
        """Returns all xref rule definitions."""
        return self._xref.get("xref_rules", [])

    # ------------------------------------------------------------------ #
    #  Conventions access                                                  #
    # ------------------------------------------------------------------ #

    def conventions(self) -> dict:
        """Returns full conventions dict."""
        return self._conventions.get("conventions", {})

    def slug_rules(self) -> dict:
        return self.conventions().get("slug", {})

    def date_format(self) -> str:
        return self.conventions().get("dates", {}).get("format", "YYYY-MM-DD")

    def wikilink_syntax(self) -> dict:
        return self.conventions().get("wikilinks", {})

    def required_sections(self, entity_type: str) -> list[str]:
        sections = self.conventions().get("sections", {})
        return sections.get(entity_type, {}).get("required_sections", [])

    def optional_sections(self, entity_type: str) -> list[str]:
        sections = self.conventions().get("sections", {})
        return sections.get(entity_type, {}).get("optional_sections", [])

    # ------------------------------------------------------------------ #
    #  Policy access                                                       #
    # ------------------------------------------------------------------ #

    def writers_for_path(self, path: str) -> list[str]:
        """Returns list of writers allowed for a given path."""
        import fnmatch

        rules = self._writers.get("writers", {}).get("rules", [])
        for rule in rules:
            if fnmatch.fnmatch(path, rule.get("path", "")):
                return rule.get("writers", [])
        return []

    # ------------------------------------------------------------------ #
    #  Template rendering                                                  #
    # ------------------------------------------------------------------ #

    def render_template(self, entity_type: str, **kwargs: Any) -> str:
        """Render a note or topic file from template with given variables."""
        if self._jinja_env is None:
            raise RuntimeError("Jinja2 is not installed. Install with: pip install Jinja2")

        # Map entity type to template file
        template_map = {
            "notes": "notes.md.tmpl",
            "topics": "topics.md.tmpl",
            "daily": "daily.md.tmpl",
            "source": "sources.md.tmpl",
        }
        tmpl_name = template_map.get(entity_type)
        if tmpl_name is None:
            raise ValueError(f"No template for entity type: {entity_type}")

        tmpl = self._jinja_env.get_template(tmpl_name)
        return tmpl.render(**kwargs)
