"""Domain models and constants for the Relationship Intelligence Graph."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Optional

RELATIONSHIP_CATEGORIES: dict[str, dict[str, str]] = {
    "current_company": {
        "code": "A",
        "label": "Current Company Leadership & Teams",
        "color": "#38bdf8",
    },
    "board": {
        "code": "B",
        "label": "Board & Governance",
        "color": "#a855f7",
    },
    "investor_parent": {
        "code": "C",
        "label": "Investor & Parent Company",
        "color": "#f59e0b",
    },
    "career_former": {
        "code": "D",
        "label": "Career & Former Colleagues",
        "color": "#10b981",
    },
    "education_institutional": {
        "code": "E",
        "label": "Education & Institutions",
        "color": "#6366f1",
    },
    "public_social": {
        "code": "F",
        "label": "Publicly Documented Associations",
        "color": "#ec4899",
    },
}

NODE_TYPES = ("person", "company", "board", "institution", "investor")

CONFIDENCE_LEVELS: dict[str, dict[str, Any]] = {
    "confirmed": {"rank": 4, "weight": 1.0, "label": "Confirmed", "is_confirmed": True},
    "high": {"rank": 3, "weight": 0.85, "label": "High Confidence", "is_confirmed": True},
    "medium": {"rank": 2, "weight": 0.6, "label": "Medium Confidence", "is_confirmed": False},
    "possible_inferred": {
        "rank": 1,
        "weight": 0.3,
        "label": "Possible / Inferred",
        "is_confirmed": False,
    },
}

SOURCE_RELIABILITY_TIERS: dict[str, float] = {
    "official_company": 0.98,
    "annual_report_filing": 0.96,
    "exchange_disclosure": 0.95,
    "official_press_release": 0.93,
    "wikipedia_wikidata": 0.86,
    "reputable_news": 0.84,
    "public_profile": 0.78,
    "web_mention": 0.62,
}


@dataclass
class CareerEntry:
    company: str
    title: str
    start_year: Optional[int] = None
    end_year: Optional[int] = None
    is_current: bool = False
    verified: bool = True
    source_url: str = ""
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class EducationEntry:
    institution: str
    degree: str = ""
    field_of_study: str = ""
    graduation_year: Optional[int] = None
    year_verified: bool = False
    source_url: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ContactChannel:
    channel_type: str  # official_email, contact_page, public_profile, office_phone, inferred_email
    value: str
    label: str
    verified: bool = False
    is_inferred: bool = False
    source_url: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class EntityNode:
    id: str
    investigation_id: str
    name: str
    node_type: str  # person | company | board | institution | investor
    current_title: str = ""
    current_company: str = ""
    location: str = ""
    summary: str = ""
    responsibilities: list[str] = field(default_factory=list)
    career_history: list[dict[str, Any]] = field(default_factory=list)
    education: list[dict[str, Any]] = field(default_factory=list)
    board_memberships: list[dict[str, Any]] = field(default_factory=list)
    contact_channels: list[dict[str, Any]] = field(default_factory=list)
    aliases: list[str] = field(default_factory=list)
    sales_relevance_score: float = 0.0
    sales_relevance_reason: str = ""
    depth: int = 0
    is_target: bool = False
    expanded: bool = False
    verification_status: str = "verified"  # verified | needs_review | unverified
    conflicts: list[str] = field(default_factory=list)
    source_urls: list[str] = field(default_factory=list)
    last_verified_date: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RelationshipEdge:
    id: str
    investigation_id: str
    source_id: str
    target_id: str
    category: str  # current_company | board | investor_parent | career_former | education_institutional | public_social
    description: str
    time_period: str = ""
    evidence: str = ""
    source_url: str = ""
    source_type: str = "reputable_news"
    confidence_level: str = "confirmed"  # confirmed | high | medium | possible_inferred
    is_confirmed: bool = True
    overlap_verified: bool = False
    last_verified_date: str = ""
    weight: float = 1.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
