"""Entity Resolution Engine: Disambiguates people and organizations across sources."""

from __future__ import annotations

import re
import uuid
from difflib import SequenceMatcher
from typing import Any, Optional

from backend.models import EntityNode

HONORIFICS = {"mr", "ms", "mrs", "dr", "prof", "sir", "shri", "smt", "mx"}


def normalize_name(name: str) -> str:
    tokens = re.sub(r"[^\w\s]", " ", (name or "").lower()).split()
    cleaned = [t for t in tokens if t not in HONORIFICS]
    return " ".join(cleaned)


def make_entity_id(inv_id: str, node_type: str, name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", normalize_name(name)).strip("_")[:40]
    short = uuid.uuid5(uuid.NAMESPACE_DNS, f"{inv_id}:{node_type}:{normalize_name(name)}").hex[:8]
    return f"{node_type[:3]}_{slug}_{short}"


class EntityResolutionEngine:
    """Resolves entity identities, avoids homonym collisions, and merges verified aliases."""

    def __init__(self, similarity_threshold: float = 0.86) -> None:
        self.similarity_threshold = similarity_threshold

    def _name_similarity(self, a: str, b: str) -> float:
        na, nb = normalize_name(a), normalize_name(b)
        if not na or not nb:
            return 0.0
        if na == nb:
            return 1.0
        # Handle initials (e.g. "B. P. Biddappa" vs "BP Biddappa")
        if na.replace(" ", "") == nb.replace(" ", ""):
            return 0.98
        return SequenceMatcher(None, na, nb).ratio()

    def _org_overlap(self, candidate_company: str, existing_node: dict[str, Any], career_history: list[dict]) -> bool:
        c_norm = normalize_name(candidate_company)
        if not c_norm:
            return True  # No company signal to contradict
        existing_orgs = [normalize_name(existing_node.get("current_company", ""))]
        for h in existing_node.get("career_history", []):
            existing_orgs.append(normalize_name(h.get("company", "")))
        for b in existing_node.get("board_memberships", []):
            existing_orgs.append(normalize_name(b.get("organization", "")))
        for h in career_history:
            c_h = normalize_name(h.get("company", ""))
            if c_h and any(c_h in eo or eo in c_h for eo in existing_orgs if eo):
                return True
        return any(c_norm in eo or eo in c_norm for eo in existing_orgs if eo)

    def resolve_existing_node(
        self,
        existing_nodes: list[dict[str, Any]],
        name: str,
        node_type: str,
        current_company: str = "",
        career_history: Optional[list[dict]] = None,
    ) -> Optional[dict[str, Any]]:
        """Find a matching entity while protecting against homonyms at unrelated organizations."""
        career_history = career_history or []
        best_match = None
        best_score = 0.0

        for node in existing_nodes:
            if node["node_type"] != node_type:
                continue
            names_to_check = [node["name"]] + list(node.get("aliases", []))
            sim = max(self._name_similarity(name, candidate) for candidate in names_to_check)
            if sim < self.similarity_threshold:
                continue

            if node_type == "person" and current_company and node.get("current_company"):
                if not self._org_overlap(current_company, node, career_history):
                    # Different organizations with no shared career/board history -> likely homonym
                    continue

            if sim > best_score:
                best_score = sim
                best_match = node

        return best_match

    def build_or_resolve_node(
        self,
        existing_nodes: list[dict[str, Any]],
        inv_id: str,
        name: str,
        node_type: str,
        current_title: str = "",
        current_company: str = "",
        career_history: Optional[list[dict]] = None,
        **kwargs: Any,
    ) -> EntityNode:
        career_history = career_history or []
        match = self.resolve_existing_node(
            existing_nodes=existing_nodes,
            name=name,
            node_type=node_type,
            current_company=current_company,
            career_history=career_history,
        )
        node_id = match["id"] if match else make_entity_id(inv_id, node_type, name)
        aliases = list(kwargs.pop("aliases", []))
        if match and normalize_name(name) != normalize_name(match["name"]):
            aliases.append(name)

        return EntityNode(
            id=node_id,
            investigation_id=inv_id,
            name=match["name"] if match else name.strip(),
            node_type=node_type,
            current_title=current_title,
            current_company=current_company,
            career_history=career_history,
            aliases=aliases,
            **kwargs,
        )
