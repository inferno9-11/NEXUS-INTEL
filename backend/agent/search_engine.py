"""Search & Discovery Engine: Live multi-source public web, news, Wikipedia, Wikidata & site crawler."""

from __future__ import annotations

import concurrent.futures
import logging
import re
import xml.etree.ElementTree as ET
from typing import Any
from urllib.parse import quote_plus, urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from backend.config import CONFIG
from backend.security import is_safe_public_url

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

WIKI_HEADERS = {
    "User-Agent": "NexusIntelRelationshipAgent/1.0 (https://github.com/nexus-intel; research@nexus-intel.local)",
    "Accept": "application/json",
}


class SearchDiscoveryEngine:
    """Executes real live web discovery across multiple public sources without requiring paid keys."""

    def __init__(self, timeout: float = 10.0) -> None:
        self.timeout = timeout

    def _client(self) -> httpx.Client:
        return httpx.Client(headers=HEADERS, timeout=self.timeout, follow_redirects=True)

    # ------------------------------------------------------------------
    # Search Providers
    # ------------------------------------------------------------------
    def search_web(self, query: str, max_results: int = 8) -> list[dict[str, Any]]:
        """Run multi-provider live search concurrently (Tavily/Serper if configured, plus DDG, Google News RSS, Wikipedia)."""
        results: list[dict[str, Any]] = []
        seen_urls: set[str] = set()

        def _push(items: list[dict[str, Any]]) -> None:
            for item in items:
                u = (item.get("url") or "").strip()
                if u and u not in seen_urls:
                    seen_urls.add(u)
                    results.append(item)

        tasks = []
        provider_buckets: list[list[dict[str, Any]]] = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            if CONFIG.tavily_api_key:
                tasks.append(pool.submit(self._search_tavily, query, max_results))
            if CONFIG.serper_api_key:
                tasks.append(pool.submit(self._search_serper, query, max_results))
            tasks.append(pool.submit(self._search_google_news_rss, query, 5))
            tasks.append(pool.submit(self._search_wikipedia, query, 4))
            tasks.append(pool.submit(self._search_duckduckgo, query, max_results))

            try:
                for fut in concurrent.futures.as_completed(tasks, timeout=self.timeout + 1.5):
                    try:
                        res_list = fut.result()
                        if res_list:
                            provider_buckets.append(res_list)
                    except Exception:
                        pass
            except concurrent.futures.TimeoutError:
                pass

        # Round-robin interleave across providers so Wikipedia, News, and Web all appear
        max_len = max((len(b) for b in provider_buckets), default=0)
        for i in range(max_len):
            for bucket in provider_buckets:
                if i < len(bucket):
                    _push([bucket[i]])
                    if len(results) >= max_results:
                        return results[:max_results]

        return results[:max_results]

    def _search_tavily(self, query: str, max_results: int) -> list[dict[str, Any]]:
        try:
            with self._client() as client:
                resp = client.post(
                    "https://api.tavily.com/search",
                    json={
                        "api_key": CONFIG.tavily_api_key,
                        "query": query,
                        "search_depth": "advanced",
                        "max_results": max_results,
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                return [
                    {
                        "title": r.get("title", ""),
                        "url": r.get("url", ""),
                        "snippet": r.get("content", ""),
                        "provider": "tavily",
                    }
                    for r in data.get("results", [])
                ]
        except Exception as exc:
            logger.debug("Tavily search error: %s", exc)
            return []

    def _search_serper(self, query: str, max_results: int) -> list[dict[str, Any]]:
        try:
            with self._client() as client:
                resp = client.post(
                    "https://google.serper.dev/search",
                    headers={"X-API-KEY": CONFIG.serper_api_key},
                    json={"q": query, "num": max_results},
                )
                resp.raise_for_status()
                data = resp.json()
                return [
                    {
                        "title": r.get("title", ""),
                        "url": r.get("link", ""),
                        "snippet": r.get("snippet", ""),
                        "provider": "serper",
                    }
                    for r in data.get("organic", [])
                ]
        except Exception as exc:
            logger.debug("Serper search error: %s", exc)
            return []

    def _search_duckduckgo(self, query: str, max_results: int) -> list[dict[str, Any]]:
        try:
            with self._client() as client:
                resp = client.post(
                    "https://html.duckduckgo.com/html/",
                    data={"q": query},
                )
                if resp.status_code != 200:
                    return []
                soup = BeautifulSoup(resp.text, "html.parser")
                out: list[dict[str, Any]] = []
                for block in soup.select(".result")[:max_results]:
                    link = block.select_one("a.result__a")
                    snip = block.select_one(".result__snippet")
                    if not link:
                        continue
                    href = link.get("href", "")
                    if "uddg=" in href:
                        from urllib.parse import parse_qs

                        parsed = parse_qs(urlparse(href).query)
                        href = parsed.get("uddg", [href])[0]
                    out.append(
                        {
                            "title": link.get_text(" ", strip=True),
                            "url": href,
                            "snippet": snip.get_text(" ", strip=True) if snip else "",
                            "provider": "duckduckgo",
                        }
                    )
                return out
        except Exception as exc:
            logger.debug("DuckDuckGo search error: %s", exc)
            return []

    def _search_google_news_rss(self, query: str, max_results: int = 5) -> list[dict[str, Any]]:
        try:
            url = f"https://news.google.com/rss/search?q={quote_plus(query)}&hl=en-IN&gl=IN&ceid=IN:en"
            with self._client() as client:
                resp = client.get(url)
                if resp.status_code != 200:
                    return []
                root = ET.fromstring(resp.text)
                out: list[dict[str, Any]] = []
                for item in root.findall(".//item")[:max_results]:
                    title = (item.findtext("title") or "").strip()
                    link = (item.findtext("link") or "").strip()
                    pub_date = (item.findtext("pubDate") or "").strip()
                    source_el = item.find("source")
                    source_name = source_el.text.strip() if source_el is not None and source_el.text else "News"
                    out.append(
                        {
                            "title": title,
                            "url": link,
                            "snippet": f"[{source_name} | {pub_date}] {title}",
                            "provider": "google_news_rss",
                        }
                    )
                return out
        except Exception as exc:
            logger.debug("Google News RSS error: %s", exc)
            return []

    def _wiki_client(self) -> httpx.Client:
        return httpx.Client(headers=WIKI_HEADERS, timeout=self.timeout, follow_redirects=True)

    def _search_wikipedia(self, query: str, max_results: int = 4) -> list[dict[str, Any]]:
        clean_q = re.sub(r'["()]|\b(OR|AND|site:\S+)\b', " ", query).strip()
        clean_q = re.sub(r"\s+", " ", clean_q)
        if not clean_q:
            return []
        try:
            with self._wiki_client() as client:
                resp = client.get(
                    "https://en.wikipedia.org/w/api.php",
                    params={
                        "action": "query",
                        "list": "search",
                        "srsearch": clean_q,
                        "srlimit": max_results,
                        "format": "json",
                    },
                )
                if resp.status_code != 200:
                    return []
                data = resp.json()
                out: list[dict[str, Any]] = []
                for hit in data.get("query", {}).get("search", []):
                    title = hit.get("title", "")
                    snippet = BeautifulSoup(hit.get("snippet", ""), "html.parser").get_text(" ", strip=True)
                    wiki_url = f"https://en.wikipedia.org/wiki/{quote_plus(title.replace(' ', '_'))}"
                    out.append(
                        {
                            "title": f"{title} - Wikipedia",
                            "url": wiki_url,
                            "snippet": snippet,
                            "provider": "wikipedia",
                        }
                    )
                return out
        except Exception as exc:
            logger.debug("Wikipedia search error: %s", exc)
            return []

    # ------------------------------------------------------------------
    # Page & Wikipedia Content Fetching
    # ------------------------------------------------------------------
    def fetch_page(self, url: str, max_chars: int = 12000) -> dict[str, Any]:
        """Fetch and extract clean text and metadata from a public webpage or Wikipedia API."""
        safe, reason = is_safe_public_url(url)
        if not safe:
            logger.warning("Blocked unsafe URL fetch (%s): %s", url, reason)
            return {"url": url, "title": "", "text": "", "links": [], "ok": False}

        # Fast structured Wikipedia extraction
        if "en.wikipedia.org/wiki/" in url:
            wiki_res = self._fetch_wikipedia_full(url, max_chars=max_chars)
            if wiki_res.get("ok"):
                return wiki_res

        try:
            with self._client() as client:
                resp = client.get(url)
                final_safe, final_reason = is_safe_public_url(str(resp.url))
                if not final_safe:
                    logger.warning("Blocked unsafe redirect (%s): %s", resp.url, final_reason)
                    return {"url": url, "title": "", "text": "", "links": [], "ok": False}
                if resp.status_code >= 400:
                    return {"url": str(resp.url), "title": "", "text": "", "links": [], "ok": False}
                ctype = resp.headers.get("content-type", "").lower()
                if "html" not in ctype and "text" not in ctype:
                    return {"url": str(resp.url), "title": "", "text": "", "links": [], "ok": False}

                soup = BeautifulSoup(resp.text, "html.parser")
                for tag in soup(["script", "style", "noscript", "svg"]):
                    tag.decompose()
                title = soup.title.get_text(" ", strip=True) if soup.title else ""
                links: list[dict[str, str]] = []
                for a in soup.find_all("a", href=True)[:120]:
                    abs_href = urljoin(str(resp.url), a["href"])
                    label = a.get_text(" ", strip=True)
                    if label and abs_href.startswith("http"):
                        links.append({"text": label[:100], "url": abs_href})
                text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))
                return {
                    "url": str(resp.url),
                    "title": title,
                    "text": text[:max_chars],
                    "links": links,
                    "ok": len(text) > 80,
                }
        except Exception as exc:
            logger.debug("Page fetch failed (%s): %s", url, exc)
            return {"url": url, "title": "", "text": "", "links": [], "ok": False}

    def _fetch_wikipedia_full(self, url: str, max_chars: int = 12000) -> dict[str, Any]:
        try:
            page_title = url.split("/wiki/")[-1].split("#")[0].replace("_", " ")
            from urllib.parse import unquote

            page_title = unquote(page_title)
            with self._wiki_client() as client:
                resp = client.get(
                    "https://en.wikipedia.org/w/api.php",
                    params={
                        "action": "query",
                        "prop": "extracts|extlinks",
                        "explaintext": 1,
                        "titles": page_title,
                        "format": "json",
                        "redirects": 1,
                    },
                )
                if resp.status_code != 200:
                    return {"ok": False}
                pages = resp.json().get("query", {}).get("pages", {})
                for _, page in pages.items():
                    if "missing" in page:
                        return {"ok": False}
                    extract = page.get("extract", "")
                    return {
                        "url": url,
                        "title": page.get("title", page_title),
                        "text": extract[:max_chars],
                        "links": [],
                        "ok": bool(extract),
                    }
        except Exception as exc:
            logger.debug("Wikipedia API error: %s", exc)
        return {"ok": False}

    def fetch_pages_parallel(self, urls: list[str], max_pages: int = 4, max_chars: int = 9500) -> list[dict[str, Any]]:
        """Fetch multiple URLs concurrently with strict timeout safety."""
        clean_urls = [u for u in dict.fromkeys(urls) if u and u.startswith(("http://", "https://"))][:max_pages]
        if not clean_urls:
            return []
        pages: list[dict[str, Any]] = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            futs = [pool.submit(self.fetch_page, u, max_chars) for u in clean_urls]
            try:
                for fut in concurrent.futures.as_completed(futs, timeout=self.timeout + 2.0):
                    try:
                        res = fut.result()
                        if res.get("ok"):
                            pages.append(res)
                    except Exception:
                        pass
            except concurrent.futures.TimeoutError:
                pass
        return pages

    def crawl_company_leadership_pages(self, company_website: str) -> list[dict[str, Any]]:
        """Probe common corporate governance, leadership, board, and contact URLs."""
        if not company_website:
            return []
        base = company_website.rstrip("/")
        if not base.startswith(("http://", "https://")):
            base = f"https://{base}"

        candidate_paths = [
            "",
            "/about-us/",
            "/about/",
            "/our-company/leadership/",
            "/about-us/leadership/",
            "/leadership/",
            "/our-company/board-of-directors/",
            "/investor-relations/corporate-governance/",
            "/contact-us/",
        ]
        pages: list[dict[str, Any]] = []
        seen: set[str] = set()

        # First fetch homepage and discover real leadership/board links
        home = self.fetch_page(base, max_chars=9000)
        candidate_urls: list[str] = []
        if home.get("ok"):
            pages.append(home)
            seen.add(home["url"])
            for lnk in home.get("links", []):
                txt = (lnk["text"] + " " + lnk["url"]).lower()
                if any(
                    k in txt
                    for k in ("leader", "board", "director", "management", "executive", "governance", "contact", "investor")
                ):
                    if lnk["url"] not in seen and urlparse(base).netloc.replace("www.", "") in lnk["url"]:
                        seen.add(lnk["url"])
                        candidate_urls.append(lnk["url"])
                        if len(candidate_urls) >= 3:
                            break

        if len(candidate_urls) < 2:
            for path in candidate_paths[1:5]:
                u = base + path
                if u not in seen:
                    seen.add(u)
                    candidate_urls.append(u)

        pages.extend(self.fetch_pages_parallel(candidate_urls, max_pages=3, max_chars=9500))
        return pages
