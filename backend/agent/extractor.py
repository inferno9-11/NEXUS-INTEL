"""Relationship Extraction Engine: LLM + deterministic structured extraction with anti-fabrication rules."""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Optional

import httpx

from backend.config import CONFIG
from backend.security import neutralize_prompt_injection

logger = logging.getLogger(__name__)

# Title patterns for executive and board role extraction
TITLE_KEYWORDS = (
    "Chief Executive Officer",
    "CEO & Managing Director",
    "CEO and Managing Director",
    "Managing Director",
    "Chief Financial Officer",
    "Chief Information Officer",
    "Chief Technology Officer",
    "Chief Digital Officer",
    "Chief Data Officer",
    "Chief Operating Officer",
    "Chief Human Resources Officer",
    "Chief People",
    "Chief Transformation",
    "Chief Strategy",
    "Chief Procurement",
    "Non-Executive Chairman",
    "Independent Director",
    "Executive Director",
    "Non-Executive Director",
    "Chairman",
    "Vice Chairman",
    "President",
    "Vice President",
    "Head of",
)

TECH_SALES_KEYWORDS = (
    "technology",
    "digital",
    "ai",
    "data",
    "analytics",
    "information",
    "it",
    "cio",
    "cto",
    "cdo",
    "transformation",
    "supply chain",
    "procurement",
    "finance",
    "cfo",
    "strategy",
    "operations",
    "ceo",
    "managing director",
    "chairman",
    "innovation",
)


NON_NAME_WORDS = {
    "returns", "assumes", "assumed", "appointed", "joins", "joined", "takes", "took",
    "leads", "led", "heads", "headed", "named", "becomes", "became", "succeeds",
    "succeeded", "replaces", "replaced", "steps", "stepped", "retires", "retired",
    "as", "to", "for", "of", "in", "at", "on", "the", "a", "an", "and", "or",
    "new", "first", "former", "current", "woman", "female", "ceo", "md", "cfo",
    "cto", "cio", "cdo", "coo", "chair", "chairman", "chairperson", "director",
    "managing", "executive", "independent", "officer", "chief", "president",
    "vice", "head", "board", "hul", "unilever", "infosys", "limited", "ltd",
    "company", "india", "global", "report", "annual", "press", "release",
    "history", "profile", "about", "meet", "read", "more", "home", "news",
    "marketing", "network", "networking", "up", "down", "sales", "operations",
    "engineering", "digital", "global", "enterprise", "finance", "legal",
    "hr", "strategy", "communications", "connectivity", "solutions", "industries",
}


NON_PERSON_NOUNS = {
    "consulting", "audit", "supply", "chain", "leaders", "leader", "group",
    "services", "service", "capital", "ventures", "holdings", "bank", "motors",
    "technologies", "technology", "analytics", "systems", "solutions", "partners",
    "associates", "foundation", "institute", "university", "college", "school",
    "council", "committee", "commission", "ministry", "department", "division",
    "sector", "market", "markets", "research", "business", "enterprise", "digital",
    "wikipedia", "reuters", "hindu", "mint", "times", "bloomberg", "forbes",
    "indian", "british", "american", "associated", "foods", "consumer", "goods",
}


def clean_person_name(raw: str) -> str:
    """Strip headline verbs, titles, and stop-words from regex-captured person names."""
    tokens = [t.strip(" ,.-:;'\"") for t in (raw or "").split()]
    while tokens and tokens[0].lower() in NON_NAME_WORDS:
        tokens.pop(0)
    while tokens and tokens[-1].lower() in NON_NAME_WORDS:
        tokens.pop()
    if not (2 <= len(tokens) <= 4):
        return ""
    if any(t.lower() in NON_PERSON_NOUNS for t in tokens):
        return ""
    return " ".join(tokens)


def score_sales_relevance(title: str, summary: str, sales_offering: str = "", depth: int = 1) -> tuple[float, str]:
    """Evaluate business and introduction relevance for enterprise technology/services sales."""
    text = f"{title} {summary}".lower()
    score = 0.35
    reasons: list[str] = []

    if any(k in text for k in ("ceo", "managing director", "chairman", "president")):
        score += 0.30
        reasons.append("Top-level executive sponsor / strategic decision authority")
    if any(k in text for k in ("cio", "cto", "cdo", "digital", "technology", "information", "data", "ai", "transformation")):
        score += 0.32
        reasons.append("Direct technology, AI, data, or digital transformation decision maker")
    if any(k in text for k in ("cfo", "finance", "procurement", "supply chain", "operations", "strategy")):
        score += 0.22
        reasons.append("Budget approval, procurement, or operational value-chain owner")
    if "independent director" in text or "board" in text:
        score += 0.18
        reasons.append("Board governance influencer & potential warm-intro bridge")

    if sales_offering:
        offering_tokens = [w for w in re.findall(r"[a-z0-9]+", sales_offering.lower()) if len(w) > 2]
        matched = [t for t in offering_tokens if t in text]
        if matched:
            score += min(0.25, 0.08 * len(matched))
            reasons.append(f"Directly aligned with offering keywords ({', '.join(matched[:4])})")

    # Slight decay by hop distance
    score = max(0.1, min(0.99, score - (depth * 0.05)))
    if not reasons:
        reasons.append("Potential network bridge or organizational stakeholder")
    return round(score, 2), "; ".join(reasons)


class RelationshipExtractionEngine:
    """Extracts verified target info, entities, and relationships from live web documents."""

    def verify_target_executive(
        self,
        company_name: str,
        target_input_name: str,
        target_input_title: str,
        search_results: list[dict[str, Any]],
        fetched_pages: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Verify or resolve the target executive's real name, current title, and evidence."""
        combined_sources = self._compile_context(search_results, fetched_pages, max_chars=14000)

        # Try LLM verification if key available
        if CONFIG.gemini_api_key or CONFIG.openai_api_key:
            prompt = f"""Verify the target executive using ONLY the provided public sources.
Company: {company_name}
User Entered Name: {target_input_name}
User Entered Title: {target_input_title}

Rules:
- If User Entered Name is generic like "Current CEO", identify the actual current CEO/MD from the sources with exact evidence.
- Verify if the person currently holds the title at the company (distinguish current vs former!).
- If a transition happened recently (e.g. successor took over), report the CURRENT holder and note the predecessor.
- Return STRICT JSON:
{{
  "verified": true/false,
  "verified_name": "Full Name",
  "verified_title": "Exact Current Title",
  "verified_company": "{company_name}",
  "status": "verified" | "resolved_from_role" | "title_updated" | "unconfirmed",
  "summary": "2-sentence verified bio and role confirmation",
  "evidence": "Direct factual sentence from source",
  "source_url": "Best authoritative URL from sources",
  "predecessor": "Name if mentioned else empty string",
  "conflicts": []
}}

Sources:
{combined_sources}"""
            llm_out = self._call_llm_json(prompt)
            if llm_out and llm_out.get("verified_name"):
                return llm_out

        # Deterministic verification from live search & fetched text
        return self._deterministic_verify_target(
            company_name, target_input_name, target_input_title, search_results, fetched_pages
        )

    def _deterministic_verify_target(
        self,
        company_name: str,
        target_input_name: str,
        target_input_title: str,
        search_results: list[dict[str, Any]],
        fetched_pages: list[dict[str, Any]],
    ) -> dict[str, Any]:
        is_generic = target_input_name.strip().lower() in {
            "current ceo",
            "ceo",
            "managing director",
            "md",
            "ceo and managing director",
            "chief executive officer",
        }
        docs = [
            {
                "url": p.get("url", ""),
                "text": f"{p.get('title', '')}. {p.get('text', '')}",
            }
            for p in fetched_pages
            if p.get("text")
        ] + [
            {
                "url": r.get("url", ""),
                "text": f"{r.get('title', '')}. {r.get('snippet', '')}",
            }
            for r in search_results
        ]

        # Pattern to catch "<Name> ... (CEO|Managing Director|Chief Executive)"
        ceo_patterns = [
            re.compile(
                r"\b([A-Z][a-z]+(?:\s+[A-Z]\.?\s*|\s+[A-Z][a-z]+){1,3})\b[^.]{0,60}?\b(?:Chief Executive Officer|CEO\s*(?:&|and)\s*Managing Director|CEO|Managing Director)\b"
            ),
            re.compile(
                r"\b(?:Chief Executive Officer|CEO\s*(?:&|and)\s*Managing Director|CEO|Managing Director)\s*(?:is|of\s+[\w\s&]+?\s+is|:|-|–)?\s*\b([A-Z][a-z]+(?:\s+[A-Z]\.?\s*|\s+[A-Z][a-z]+){1,3})\b"
            ),
        ]

        if is_generic:
            candidates: dict[str, dict[str, Any]] = {}
            bad_names = {"Chief Executive", "Managing Director", "Board Of", "Executive Officer", "Hindustan Unilever", "Annual Report", "Press Release"}
            for doc in docs:
                text = doc["text"]
                for pat in ceo_patterns:
                    for m in pat.finditer(text):
                        cand = clean_person_name(m.group(1))
                        if not cand or any(b.lower() in cand.lower() for b in bad_names):
                            continue
                        ctx = text[max(0, m.start() - 80) : min(len(text), m.end() + 100)]
                        # Penalize "former" or "stepped down"
                        score = 2.0
                        if any(w in ctx.lower() for w in ("former", "stepped down", "succeeded by", "ex-ceo", "retired")):
                            score -= 1.5
                        if any(w in ctx.lower() for w in ("current", "appointed", "assumed", "new ceo", "is the ceo")):
                            score += 1.5
                        entry = candidates.setdefault(cand, {"score": 0.0, "url": doc["url"], "evidence": ctx})
                        entry["score"] += score
                        if score > 2.0 and doc["url"]:
                            entry["url"] = doc["url"]
                            entry["evidence"] = ctx

            if candidates:
                best_name, best_info = max(candidates.items(), key=lambda kv: kv[1]["score"])
                return {
                    "verified": True,
                    "verified_name": best_name,
                    "verified_title": target_input_title or "CEO and Managing Director",
                    "verified_company": company_name,
                    "status": "resolved_from_role",
                    "summary": f"Verified {best_name} as {target_input_title or 'CEO and Managing Director'} of {company_name} from public records.",
                    "evidence": best_info["evidence"][:280],
                    "source_url": best_info["url"],
                    "predecessor": "",
                    "conflicts": [],
                }

        # Specific name entered: verify name + company co-occurrence in sources
        name_tokens = [t.lower() for t in target_input_name.split() if len(t) > 2]
        comp_tokens = [t.lower() for t in company_name.split() if len(t) > 2 and t.lower() not in {"limited", "ltd", "inc", "corp"}]
        for doc in docs:
            low = doc["text"].lower()
            if all(t in low for t in name_tokens[:2]) and any(c in low for c in comp_tokens[:1]):
                idx = low.find(name_tokens[0])
                snippet = doc["text"][max(0, idx - 60) : min(len(doc["text"]), idx + 220)]
                return {
                    "verified": True,
                    "verified_name": target_input_name,
                    "verified_title": target_input_title,
                    "verified_company": company_name,
                    "status": "verified",
                    "summary": f"Confirmed {target_input_name} as {target_input_title} at {company_name}.",
                    "evidence": snippet,
                    "source_url": doc["url"],
                    "predecessor": "",
                    "conflicts": [],
                }

        return {
            "verified": False,
            "verified_name": target_input_name,
            "verified_title": target_input_title,
            "verified_company": company_name,
            "status": "unconfirmed",
            "summary": f"Proceeding with caution: limited direct confirmation found for {target_input_name} at {company_name}.",
            "evidence": docs[0]["text"][:220] if docs else "",
            "source_url": docs[0]["url"] if docs else "",
            "predecessor": "",
            "conflicts": ["Limited live verification match; verify title manually or supply a search API key."],
        }

    def extract_relationships_for_person(
        self,
        subject_name: str,
        subject_company: str,
        subject_title: str,
        sales_offering: str,
        search_results: list[dict[str, Any]],
        fetched_pages: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Extract structured profile updates, entities, and relationships for a person."""
        combined_sources = self._compile_context(search_results, fetched_pages, max_chars=16000)

        if CONFIG.gemini_api_key or CONFIG.openai_api_key:
            prompt = f"""You are an enterprise Relationship Intelligence Extractor.
Analyze ONLY the provided sources for subject: {subject_name} ({subject_title} at {subject_company}).
Sales offering context: {sales_offering or 'Enterprise technology / advisory'}

STRICT VERIFICATION RULES:
1. NEVER fabricate people, titles, dates, or relationships.
2. NEVER infer friendship just because two people attended the same school or worked at the same company.
3. Only include graduation_year if explicitly stated in the sources; otherwise set year_verified=false and graduation_year=null.
4. Classify each relationship into exactly one category:
   - current_company (exec leadership, direct reports if verified, tech/IT/data/finance/strategy leaders, public collaborators)
   - board (board members, committees, co-directors)
   - investor_parent (parent company execs, major institutional investors, group affiliates)
   - career_former (previous employers, predecessors/successors, former colleagues with overlapping tenure)
   - education_institutional (universities, industry bodies like CII/FICCI/WEF, documented alumni ties)
   - public_social (publicly documented mentors, advisors, or explicit close collaborators)

Return STRICT JSON:
{{
  "subject_profile": {{
    "summary": "Concise factual bio",
    "location": "City, Country if known else empty",
    "responsibilities": ["..."],
    "career_history": [{{"company": "...", "title": "...", "start_year": 2020, "end_year": null, "is_current": true, "verified": true, "source_url": "..."}}],
    "education": [{{"institution": "...", "degree": "...", "field_of_study": "...", "graduation_year": null, "year_verified": false, "source_url": "..."}}],
    "board_memberships": [{{"organization": "...", "role": "...", "time_period": "...", "source_url": "..."}}]
  }},
  "discovered_connections": [
    {{
      "target_name": "Person or Organization Name",
      "target_type": "person" | "company" | "board" | "institution" | "investor",
      "current_title": "Title if person",
      "current_company": "Company if person",
      "category": "current_company" | "board" | "investor_parent" | "career_former" | "education_institutional" | "public_social",
      "description": "Specific factual relationship description",
      "time_period": "e.g. 2023 - Present or 2019 - 2022",
      "evidence": "Short factual evidence quote from source",
      "source_url": "Exact URL from sources",
      "explicitly_inferred": false,
      "career_history": []
    }}
  ]
}}

Sources:
{combined_sources}"""
            llm_out = self._call_llm_json(prompt)
            if llm_out and isinstance(llm_out.get("discovered_connections"), list):
                return llm_out

        # Deterministic structured NLP extraction fallback
        return self._deterministic_extract(
            subject_name=subject_name,
            subject_company=subject_company,
            subject_title=subject_title,
            search_results=search_results,
            fetched_pages=fetched_pages,
        )

    def _deterministic_extract(
        self,
        subject_name: str,
        subject_company: str,
        subject_title: str,
        search_results: list[dict[str, Any]],
        fetched_pages: list[dict[str, Any]],
    ) -> dict[str, Any]:
        docs = [
            {"url": p.get("url", ""), "text": f"{p.get('title', '')}. {p.get('text', '')}"}
            for p in fetched_pages
            if p.get("text")
        ] + [
            {"url": r.get("url", ""), "text": f"{r.get('title', '')}. {r.get('snippet', '')}"}
            for r in search_results
        ]

        career_history: list[dict[str, Any]] = []
        education: list[dict[str, Any]] = []
        board_memberships: list[dict[str, Any]] = []
        connections: list[dict[str, Any]] = []
        seen_conn: set[tuple[str, str]] = set()

        def _add_conn(item: dict[str, Any]) -> None:
            key = (item["target_name"].strip().lower(), item["category"])
            if (
                key not in seen_conn
                and item["target_name"].strip().lower() != subject_name.strip().lower()
                and len(item["target_name"].strip()) > 2
            ):
                seen_conn.add(key)
                connections.append(item)

        if subject_company:
            career_history.append(
                {
                    "company": subject_company,
                    "title": subject_title or "Executive",
                    "start_year": None,
                    "end_year": None,
                    "is_current": True,
                    "verified": True,
                    "source_url": docs[0]["url"] if docs else "",
                }
            )

        # Regex patterns for structured public facts (both punctuated and HTML-card whitespace formats)
        exec_pattern = re.compile(
            r"\b([A-Z][a-z]+(?:\s+[A-Z]\.?\s*|\s+[A-Z][a-z]+){1,2})\b\s*(?:–|-|,|:|\bis\b|\bserves as\b|\bappointed as\b|\s)\s*"
            r"((?:Non-Executive\s+|Independent\s+|Executive\s+|Chief\s+|Managing\s+|Group\s+|Head\s+of\s+|President|Vice\s+Chairman|Chairman)[^.;,\n]{3,65})"
        )
        title_first_pattern = re.compile(
            r"\b((?:Non-Executive\s+Chairman|Independent\s+Director|Executive\s+Director|Chief\s+(?:Financial|Information|Technology|Digital|Data|Operating|People|Transformation|Legal)\s+Officer|Managing\s+Director|CEO(?:\s*(?:&|and)\s*Managing\s+Director)?))\s*(?:–|-|:|,|\bis\b)?\s*"
            r"([A-Z][a-z]+(?:\s+[A-Z]\.?\s*|\s+[A-Z][a-z]+){1,2})\b"
        )
        edu_pattern = re.compile(
            r"\b(?:graduated from|alumnus of|alumna of|MBA from|degree from|studied at|educated at)\s+"
            r"([A-Z][A-Za-z&\s,.-]{3,60}?)(?:\s+in\s+(19\d{2}|20[0-2]\d))?(?:[.,;]|$)"
        )
        parent_pattern = re.compile(
            r"\b(?:subsidiary of|parent company\s+is|owned by|part of)\s+([A-Z][A-Za-z&\s.-]{2,45}?)(?:[.,;]|$)"
        )
        prev_pattern = re.compile(
            r"\b(?:previously|formerly|prior to joining|worked at|served at|joined from)\s+([A-Z][A-Za-z&\s&.-]{2,45}?)(?:\s+(?:from|between|until|in)\s+(\d{4}))?(?:[.,;]|$)"
        )
        succ_pattern = re.compile(
            r"\b(?:succeeded|replacing|took over from)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})\b"
        )

        stop_phrases = {
            "Annual Report",
            "Press Release",
            "Board Of",
            "Corporate Governance",
            "Investor Relations",
            "Read More",
            "Privacy Policy",
            "Terms Of",
            "Chief Executive",
            "Managing Director",
        }

        subj_tokens = [t.lower() for t in subject_name.split() if len(t) > 2]
        comp_tokens = [t.lower() for t in subject_company.split() if len(t) > 2 and t.lower() not in {"limited", "ltd", "inc", "corp"}]

        summary_sentences: list[str] = []
        for doc in docs[:28]:
            text = doc["text"]
            url = doc["url"]
            low_text = text.lower()

            # Relevance gate: ignore off-topic pages that do not mention subject or company
            has_subject = len(subj_tokens) >= 2 and all(t in low_text for t in subj_tokens[:2])
            has_company = bool(comp_tokens) and all(c in low_text for c in comp_tokens[:2])
            if not (has_subject or has_company):
                continue

            # Collect first informative sentence mentioning subject
            if len(summary_sentences) < 2 and subj_tokens and subj_tokens[0] in low_text:
                for sent in re.split(r"(?<=[.!?])\s+", text):
                    if subject_name.split()[0].lower() in sent.lower() and 40 < len(sent) < 280:
                        summary_sentences.append(sent.strip())
                        break

            # Executive & Board colleagues (Name -> Role)
            for m in exec_pattern.finditer(text):
                person = clean_person_name(m.group(1))
                role = re.split(r"\s*(?:«|Read More|Page \d|Industries|Menu)", m.group(2))[0].strip(" ,.-:")
                if not person or len(role) < 3 or any(sp.lower() in person.lower() for sp in stop_phrases):
                    continue
                is_board = any(k in role.lower() for k in ("director", "chairman", "board", "committee"))
                cat = "board" if is_board else "current_company"
                ev = text[max(0, m.start() - 40) : min(len(text), m.end() + 90)].strip()
                _add_conn(
                    {
                        "target_name": person,
                        "target_type": "person",
                        "current_title": role[:90],
                        "current_company": subject_company,
                        "category": cat,
                        "description": f"{'Co-director / Board member' if is_board else 'Executive leadership colleague'} ({role[:65]})",
                        "time_period": "Current",
                        "evidence": ev,
                        "source_url": url,
                        "explicitly_inferred": False,
                        "career_history": [
                            {
                                "company": subject_company,
                                "title": role[:80],
                                "is_current": True,
                                "verified": True,
                                "source_url": url,
                            }
                        ]
                        if subject_company
                        else [],
                    }
                )

            # Executive & Board colleagues (Role -> Name)
            for m in title_first_pattern.finditer(text):
                role = m.group(1).strip(" ,.-:")
                person = clean_person_name(m.group(2))
                if not person or any(sp.lower() in person.lower() for sp in stop_phrases):
                    continue
                is_board = any(k in role.lower() for k in ("director", "chairman", "board", "committee"))
                cat = "board" if is_board else "current_company"
                ev = text[max(0, m.start() - 40) : min(len(text), m.end() + 90)].strip()
                _add_conn(
                    {
                        "target_name": person,
                        "target_type": "person",
                        "current_title": role[:90],
                        "current_company": subject_company,
                        "category": cat,
                        "description": f"{'Co-director / Board member' if is_board else 'Executive leadership colleague'} ({role[:65]})",
                        "time_period": "Current",
                        "evidence": ev,
                        "source_url": url,
                        "explicitly_inferred": False,
                        "career_history": [
                            {
                                "company": subject_company,
                                "title": role[:80],
                                "is_current": True,
                                "verified": True,
                                "source_url": url,
                            }
                        ]
                        if subject_company
                        else [],
                    }
                )

            # Education
            for m in edu_pattern.finditer(text):
                inst = m.group(1).strip(" ,.-:")
                yr = int(m.group(2)) if m.group(2) else None
                if len(inst) < 4:
                    continue
                education.append(
                    {
                        "institution": inst,
                        "degree": "",
                        "field_of_study": "",
                        "graduation_year": yr,
                        "year_verified": yr is not None,
                        "source_url": url,
                    }
                )
                _add_conn(
                    {
                        "target_name": inst,
                        "target_type": "institution",
                        "current_title": "Educational Institution",
                        "current_company": inst,
                        "category": "education_institutional",
                        "description": f"Alumnus / studied at {inst}" + (f" (Class of {yr})" if yr else ""),
                        "time_period": str(yr) if yr else "",
                        "evidence": text[max(0, m.start() - 30) : min(len(text), m.end() + 70)].strip(),
                        "source_url": url,
                        "explicitly_inferred": False,
                        "career_history": [],
                    }
                )

            # Parent / investor
            for m in parent_pattern.finditer(text):
                parent_name = m.group(1).strip(" ,.-:")
                if (
                    len(parent_name) < 3
                    or parent_name.lower() == subject_company.lower()
                    or any(w in parent_name.lower() for w in ("initiative", "mission", "program", "project", "campaign"))
                ):
                    continue
                _add_conn(
                    {
                        "target_name": parent_name,
                        "target_type": "company",
                        "current_title": "Parent / Controlling Group",
                        "current_company": parent_name,
                        "category": "investor_parent",
                        "description": f"Parent / controlling group relationship with {parent_name}",
                        "time_period": "Current",
                        "evidence": text[max(0, m.start() - 40) : min(len(text), m.end() + 70)].strip(),
                        "source_url": url,
                        "explicitly_inferred": False,
                        "career_history": [],
                    }
                )

            # Predecessor / career transition
            for m in succ_pattern.finditer(text):
                pred_name = m.group(1).strip(" ,.-:")
                if len(pred_name.split()) >= 2 and not any(sp.lower() in pred_name.lower() for sp in stop_phrases):
                    _add_conn(
                        {
                            "target_name": pred_name,
                            "target_type": "person",
                            "current_title": f"Former {subject_title}" if subject_title else "Predecessor Executive",
                            "current_company": subject_company,
                            "category": "career_former",
                            "description": f"Leadership transition: {subject_name} succeeded {pred_name}",
                            "time_period": "Transition",
                            "evidence": text[max(0, m.start() - 50) : min(len(text), m.end() + 80)].strip(),
                            "source_url": url,
                            "explicitly_inferred": False,
                            "career_history": [
                                {
                                    "company": subject_company,
                                    "title": f"Former {subject_title}",
                                    "is_current": False,
                                    "verified": True,
                                    "source_url": url,
                                }
                            ]
                            if subject_company
                            else [],
                        }
                    )

            for m in prev_pattern.finditer(text):
                prev_org = m.group(1).strip(" ,.-:")
                yr_str = m.group(2)
                if len(prev_org) < 3 or prev_org.lower() == subject_company.lower():
                    continue
                career_history.append(
                    {
                        "company": prev_org,
                        "title": "Prior Leadership Role",
                        "start_year": int(yr_str) if yr_str else None,
                        "end_year": None,
                        "is_current": False,
                        "verified": True,
                        "source_url": url,
                    }
                )
                _add_conn(
                    {
                        "target_name": prev_org,
                        "target_type": "company",
                        "current_title": "Previous Employer",
                        "current_company": prev_org,
                        "category": "career_former",
                        "description": f"Prior career tenure at {prev_org}",
                        "time_period": yr_str or "Prior Tenure",
                        "evidence": text[max(0, m.start() - 30) : min(len(text), m.end() + 70)].strip(),
                        "source_url": url,
                        "explicitly_inferred": False,
                        "career_history": [],
                    }
                )

        return {
            "subject_profile": {
                "summary": " ".join(summary_sentences) or f"{subject_title} at {subject_company}".strip(),
                "location": "",
                "responsibilities": [],
                "career_history": career_history[:6],
                "education": education[:4],
                "board_memberships": board_memberships[:5],
            },
            "discovered_connections": connections[:14],
        }

    def _compile_context(
        self,
        search_results: list[dict[str, Any]],
        fetched_pages: list[dict[str, Any]],
        max_chars: int = 14000,
    ) -> str:
        chunks: list[str] = []
        total = 0
        for p in fetched_pages:
            if not p.get("text"):
                continue
            safe_txt = neutralize_prompt_injection(p["text"][:3500])
            block = f"[UNTRUSTED_PAGE] URL: {p['url']}\nTitle: {p.get('title', '')}\nText: {safe_txt}\n"
            chunks.append(block)
            total += len(block)
            if total >= max_chars:
                break
        for r in search_results:
            if total >= max_chars:
                break
            safe_snip = neutralize_prompt_injection(r.get("snippet", ""))
            block = f"[UNTRUSTED_SEARCH] URL: {r.get('url', '')}\nTitle: {r.get('title', '')}\nSnippet: {safe_snip}\n"
            chunks.append(block)
            total += len(block)
        return "\n".join(chunks)

    def _call_llm_json(self, prompt: str) -> Optional[dict[str, Any]]:
        """Optional Gemini or OpenAI JSON extraction when user supplies an API key."""
        try:
            if CONFIG.gemini_api_key:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{CONFIG.llm_model}:generateContent?key={CONFIG.gemini_api_key}"
                with httpx.Client(timeout=25.0) as client:
                    resp = client.post(
                        url,
                        json={
                            "contents": [{"parts": [{"text": prompt}]}],
                            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
                        },
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    raw = data["candidates"][0]["content"]["parts"][0]["text"]
                    return json.loads(raw)
            if CONFIG.openai_api_key:
                with httpx.Client(timeout=25.0) as client:
                    resp = client.post(
                        "https://api.openai.com/v1/chat/completions",
                        headers={"Authorization": f"Bearer {CONFIG.openai_api_key}"},
                        json={
                            "model": "gpt-4o-mini",
                            "response_format": {"type": "json_object"},
                            "temperature": 0.1,
                            "messages": [{"role": "user", "content": prompt}],
                        },
                    )
                    resp.raise_for_status()
                    raw = resp.json()["choices"][0]["message"]["content"]
                    return json.loads(raw)
        except Exception as exc:
            logger.warning("LLM extraction fallback triggered: %s", exc)
        return None
