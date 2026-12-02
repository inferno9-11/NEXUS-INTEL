"""Contact Discovery Engine: Finds public corporate contact channels and flags any inferred formats."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote_plus, urlparse

from backend.models import ContactChannel

EMAIL_RE = re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b")
PHONE_RE = re.compile(r"(?:\+\d{1,3}[\s-]?)?(?:\(?\d{2,5}\)?[\s-]?)?\d{3,5}[\s-]?\d{4,6}")

# Filter out generic web/asset/junk emails
IGNORE_EMAIL_SUBSTRINGS = ("example.com", "sentry", "wixpress", "noreply", "no-reply", ".png", ".jpg")


class ContactDiscoveryEngine:
    """Extracts legitimate public business contacts and strictly marks unverified patterns."""

    def extract_from_texts(
        self,
        person_name: str,
        company_name: str,
        company_website: str,
        fetched_pages: list[dict[str, Any]],
        search_results: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        channels: list[dict[str, Any]] = []
        seen: set[tuple[str, str]] = set()

        def _add(ch: ContactChannel) -> None:
            key = (ch.channel_type, ch.value.lower().strip())
            if key not in seen and ch.value.strip():
                seen.add(key)
                channels.append(ch.to_dict())

        comp_domain = ""
        if company_website:
            comp_domain = urlparse(company_website).netloc.lower().replace("www.", "")

        # 1. Public professional profiles from search results
        name_tokens = [t.lower() for t in re.findall(r"[a-zA-Z]+", person_name) if len(t) > 2]
        for res in search_results:
            url = res.get("url", "")
            title = (res.get("title", "") + " " + res.get("snippet", "")).lower()
            if not url:
                continue
            host = urlparse(url).netloc.lower()
            if "linkedin.com/in/" in url.lower() and any(t in url.lower() or t in title for t in name_tokens):
                _add(
                    ContactChannel(
                        channel_type="public_profile",
                        value=url,
                        label="Public LinkedIn Profile",
                        verified=True,
                        is_inferred=False,
                        source_url=url,
                    )
                )
            elif comp_domain and comp_domain in host and any(
                k in url.lower() for k in ("leadership", "board", "about", "team", "director", "management")
            ):
                _add(
                    ContactChannel(
                        channel_type="official_bio_page",
                        value=url,
                        label="Official Company Leadership / Bio Page",
                        verified=True,
                        is_inferred=False,
                        source_url=url,
                    )
                )

        # 2. Published corporate emails, contact pages & office phones from fetched pages
        for page in fetched_pages:
            url = page.get("url", "")
            text = page.get("text", "")
            if not text:
                continue
            host = urlparse(url).netloc.lower()
            is_official = bool(comp_domain and comp_domain in host)

            if is_official and any(k in url.lower() for k in ("contact", "investor", "media", "press", "governance")):
                _add(
                    ContactChannel(
                        channel_type="contact_page",
                        value=url,
                        label="Official Corporate Contact / Governance Channel",
                        verified=True,
                        is_inferred=False,
                        source_url=url,
                    )
                )

            for email in EMAIL_RE.findall(text):
                low = email.lower()
                if any(ig in low for ig in IGNORE_EMAIL_SUBSTRINGS):
                    continue
                if comp_domain and comp_domain.split(".")[0] not in low and not is_official:
                    continue
                # Distinguish personal/named corporate vs corporate desk email
                is_named = any(t in low for t in name_tokens)
                label = (
                    "Published Official Business Email"
                    if is_named
                    else "Published Corporate / Office Contact Email"
                )
                _add(
                    ContactChannel(
                        channel_type="official_email",
                        value=email,
                        label=label,
                        verified=True,
                        is_inferred=False,
                        source_url=url,
                    )
                )

            if is_official and any(k in url.lower() for k in ("contact", "registered-office", "investor", "headquarters")):
                for match in PHONE_RE.findall(text[:4000]):
                    digits = re.sub(r"\D", "", match)
                    if 8 <= len(digits) <= 13:
                        _add(
                            ContactChannel(
                                channel_type="office_phone",
                                value=match.strip(),
                                label="Official Corporate / Office Line",
                                verified=True,
                                is_inferred=False,
                                source_url=url,
                            )
                        )
                        break

        # 3. Ensure at least a public profile search link or official site reference if verified domain exists
        if company_website and not any(c["channel_type"] == "contact_page" for c in channels):
            base_url = company_website.rstrip("/")
            _add(
                ContactChannel(
                    channel_type="contact_page",
                    value=base_url,
                    label="Official Company Website",
                    verified=True,
                    is_inferred=False,
                    source_url=base_url,
                )
            )

        # 4. Inferred corporate email format ONLY if no verified personal email was published & domain is known
        has_personal_verified_email = any(
            c["channel_type"] == "official_email" and c["verified"] and any(t in c["value"].lower() for t in name_tokens)
            for c in channels
        )
        if comp_domain and not has_personal_verified_email and len(name_tokens) >= 2:
            inferred = f"{name_tokens[0]}.{name_tokens[-1]}@{comp_domain}"
            _add(
                ContactChannel(
                    channel_type="inferred_email",
                    value=inferred,
                    label="Inferred Corporate Format (Unverified — Do Not Treat as Confirmed)",
                    verified=False,
                    is_inferred=True,
                    source_url=company_website,
                )
            )

        return channels
