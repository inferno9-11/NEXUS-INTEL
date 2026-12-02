"""Configuration management for the Autonomous AI Relationship Intelligence Agent."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("DATA_DIR", str(BASE_DIR / "data")))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = Path(os.environ.get("RELATIONSHIP_AGENT_DB", str(DATA_DIR / "relationship_intel.db")))
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()


@dataclass
class AgentConfig:
    """Runtime configuration for search, LLM reasoning, and research budgets."""

    gemini_api_key: str = field(default_factory=lambda: os.environ.get("GEMINI_API_KEY", ""))
    openai_api_key: str = field(default_factory=lambda: os.environ.get("OPENAI_API_KEY", ""))
    tavily_api_key: str = field(default_factory=lambda: os.environ.get("TAVILY_API_KEY", ""))
    serper_api_key: str = field(default_factory=lambda: os.environ.get("SERPER_API_KEY", ""))
    llm_model: str = field(default_factory=lambda: os.environ.get("AGENT_LLM_MODEL", "gemini-2.5-flash"))
    allow_runtime_key_edit: bool = field(
        default_factory=lambda: os.environ.get("ALLOW_RUNTIME_KEY_EDIT", "false").lower() in ("1", "true", "yes")
    )
    max_concurrent_jobs: int = field(default_factory=lambda: int(os.environ.get("MAX_CONCURRENT_JOBS", "3")))
    rate_limit_per_minute: int = field(default_factory=lambda: int(os.environ.get("RATE_LIMIT_PER_MINUTE", "12")))
    request_timeout: float = 5.5
    max_pages_per_entity: int = 4
    default_depth_budgets: dict[str, dict[str, float | int]] = field(
        default_factory=lambda: {
            "level_1": {"max_depth": 1, "max_nodes": 30, "min_relevance": 0.25},
            "level_2": {"max_depth": 2, "max_nodes": 65, "min_relevance": 0.28},
            "level_3": {"max_depth": 3, "max_nodes": 110, "min_relevance": 0.35},
            "deep": {"max_depth": 4, "max_nodes": 160, "min_relevance": 0.40},
        }
    )

    def to_safe_dict(self) -> dict:
        """Return configuration status without exposing raw API keys."""
        return {
            "has_gemini_key": bool(self.gemini_api_key),
            "has_openai_key": bool(self.openai_api_key),
            "has_tavily_key": bool(self.tavily_api_key),
            "has_serper_key": bool(self.serper_api_key),
            "llm_model": self.llm_model,
            "mode": self.active_reasoning_mode(),
            "allow_runtime_key_edit": self.allow_runtime_key_edit,
            "storage_backend": "postgresql" if DATABASE_URL else "sqlite",
        }

    def active_reasoning_mode(self) -> str:
        if self.gemini_api_key:
            return "live_web + gemini_llm"
        if self.openai_api_key:
            return "live_web + openai_llm"
        return "live_web + deterministic_nlp"

    def update_keys(
        self,
        gemini_api_key: Optional[str] = None,
        openai_api_key: Optional[str] = None,
        tavily_api_key: Optional[str] = None,
        serper_api_key: Optional[str] = None,
        llm_model: Optional[str] = None,
    ) -> None:
        if gemini_api_key is not None:
            self.gemini_api_key = gemini_api_key.strip()
        if openai_api_key is not None:
            self.openai_api_key = openai_api_key.strip()
        if tavily_api_key is not None:
            self.tavily_api_key = tavily_api_key.strip()
        if serper_api_key is not None:
            self.serper_api_key = serper_api_key.strip()
        if llm_model:
            self.llm_model = llm_model.strip()


CONFIG = AgentConfig()
