"""Evidence & Verification Engine: Source scoring, tenure overlap, and conflict checks."""

from __future__ import annotations

import re
from typing import Any, Optional
from urllib.parse import urlparse

from backend.models import CONFIDENCE_LEVELS, SOURCE_RELIABILITY_TIERS


def classify_source_type(url: str, company_website: str = "") -> str:
    """Classify the authority tier of a source URL."""
    if not url:
        return "web_mention"
    host = urlparse(url).netloc.lower()
    comp_host = urlparse(company_website).netloc.lower() if company_website else ""

    if comp_host and (comp_host.replace("www.", "") in host):
        if any(k in url.lower() for k in ("annual-report", "governance", "investor", "bse", "nse", "sec.gov")):
            return "annual_report_filing"
        if any(k in url.lower() for k in ("press", "news", "media", "release")):
            return "official_press_release"
        return "official_company"

    if any(d in host for d in ("sec.gov", "bseindia.com", "nseindia.com", "mca.gov.in", "companieshouse.gov.uk")):
        return "exchange_disclosure"
    if any(d in host for d in ("wikipedia.org", "wikidata.org")):
        return "wikipedia_wikidata"
    if any(
        d in host
        for d in (
            "reuters.com",
            "bloomberg.com",
            "ft.com",
            "wsj.com",
            "economictimes.indiatimes.com",
            "livemint.com",
            "thehindu.com",
            "business-standard.com",
            "moneycontrol.com",
            "forbes.com",
            "cnbc.com",
            "bbc.com",
        )
    ):
        return "reputable_news"
    if any(d in host for d in ("linkedin.com", "crunchbase.com", "marketscreener.com")):
        return "public_profile"
    if any(k in url.lower() for k in ("annual-report", "investor", "board-of-directors", "leadership")):
        return "official_company"
    return "web_mention"


def check_tenure_overlap(
    career_a: list[dict[str, Any]],
    career_b: list[dict[str, Any]],
    company: str,
) -> tuple[bool, str]:
    """Verify whether two people worked at the same company during overlapping years."""
    comp_clean = re.sub(r"[^a-z0-9]+", " ", company.lower()).strip()
    if not comp_clean:
        return False, ""

    def _periods_for(history: list[dict[str, Any]]) -> list[tuple[int, int]]:
        out: list[tuple[int, int]] = []
        for entry in history:
            e_comp = re.sub(r"[^a-z0-9]+", " ", str(entry.get("company", "")).lower()).strip()
            if not e_comp or (comp_clean not in e_comp and e_comp not in comp_clean):
                continue
            start = entry.get("start_year")
            end = entry.get("end_year") or (2026 if entry.get("is_current") else None)
            if isinstance(start, int):
                out.append((start, end if isinstance(end, int) else start + 2))
        return out

    pa = _periods_for(career_a)
    pb = _periods_for(career_b)
    if not pa or not pb:
        return False, ""

    for s1, e1 in pa:
        for s2, e2 in pb:
            overlap_start = max(s1, s2)
            overlap_end = min(e1, e2)
            if overlap_start <= overlap_end:
                return True, f"{overlap_start} – {overlap_end}"
    return False, ""


class EvidenceVerificationEngine:
    """Evaluates evidence strength, flags conflicts, and assigns confidence levels."""

    def score_confidence(
        self,
        source_url: str,
        evidence_text: str,
        company_website: str = "",
        overlap_verified: bool = False,
        category: str = "current_company",
        explicitly_inferred: bool = False,
    ) -> tuple[str, bool, str]:
        """Return (confidence_level, is_confirmed, source_type)."""
        source_type = classify_source_type(source_url, company_website)
        reliability = SOURCE_RELIABILITY_TIERS.get(source_type, 0.6)
        has_evidence = len((evidence_text or "").strip()) >= 15

        if explicitly_inferred:
            return "possible_inferred", False, source_type

        # Strictly guard against inferring personal friendships or unverified former-colleague claims
        if category == "public_social" and reliability < 0.80:
            return "possible_inferred", False, source_type

        if category == "career_former" and not overlap_verified and reliability < 0.85:
            return "medium", False, source_type

        if reliability >= 0.90 and has_evidence:
            return "confirmed", True, source_type
        if reliability >= 0.80 and has_evidence:
            return "high", True, source_type
        if reliability >= 0.65 and has_evidence:
            return "medium", False, source_type
        return "possible_inferred", False, source_type

    def detect_title_conflicts(
        self,
        existing_title: str,
        new_title: str,
        source_url: str = "",
    ) -> Optional[str]:
        """Detect conflicting current titles across sources so uncertain claims are flagged."""
        a = (existing_title or "").strip().lower()
        b = (new_title or "").strip().lower()
        if not a or not b or a == b:
            return None
        if a in b or b in a:
            return None
        # Ignore minor punctuation/abbreviation differences
        a_norm = re.sub(r"\b(and|&|the|of)\b", "", re.sub(r"[^\w\s]", " ", a)).split()
        b_norm = re.sub(r"\b(and|&|the|of)\b", "", re.sub(r"[^\w\s]", " ", b)).split()
        if set(a_norm) == set(b_norm):
            return None
        return f"Title variation observed: '{existing_title}' vs '{new_title}' (source: {source_url or 'web'})"

    def confidence_label(self, level: str) -> str:
        return str(CONFIDENCE_LEVELS.get(level, CONFIDENCE_LEVELS["medium"])["label"])
