"""Production security utilities: SSRF protection, rate limiting, and input/output sanitization."""

from __future__ import annotations

import ipaddress
import re
import socket
import threading
import time
from collections import defaultdict, deque
from urllib.parse import urlparse

BLOCKED_HOSTS = {
    "localhost",
    "127.0.0.1",
    "0.0.0.0",
    "::1",
    "metadata.google.internal",
    "metadata",
}


def is_safe_public_url(url: str) -> tuple[bool, str]:
    """Validate that a URL uses HTTP(S) and does not resolve to private/loopback/metadata IPs."""
    if not url or not isinstance(url, str):
        return False, "Empty URL"
    raw = url.strip()
    if len(raw) > 2048:
        return False, "URL exceeds maximum length"
    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https"):
        return False, "Only http:// and https:// URLs are permitted"
    host = (parsed.hostname or "").strip().lower()
    if not host:
        return False, "Missing hostname"
    if host in BLOCKED_HOSTS or host.endswith(".local") or host.endswith(".internal"):
        return False, "Private or internal hostnames are blocked"

    # Check if host is a literal IP
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified:
            return False, "Private or reserved IP addresses are blocked"
        return True, ""
    except ValueError:
        pass

    # Resolve hostname and verify all returned IPs are public
    try:
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
        for info in infos:
            addr = info[4][0]
            ip = ipaddress.ip_address(addr.split("%")[0])
            if (
                ip.is_private
                or ip.is_loopback
                or ip.is_link_local
                or ip.is_multicast
                or ip.is_reserved
                or ip.is_unspecified
            ):
                return False, f"Hostname resolves to non-public address"
    except socket.gaierror:
        # Allow if DNS temporarily unavailable only when not an obvious internal literal;
        # actual httpx request will fail safely if unresolvable.
        return True, ""
    return True, ""


def sanitize_text(value: str, max_len: int = 300) -> str:
    """Remove ASCII control characters and bound string length."""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", (value or "")).strip()
    return cleaned[:max_len]


def neutralize_prompt_injection(text: str) -> str:
    """Strip common instruction-override patterns from untrusted scraped webpages."""
    if not text:
        return ""
    patterns = (
        r"(?i)ignore\s+(all\s+)?previous\s+instructions",
        r"(?i)system\s+prompt\s*:",
        r"(?i)you\s+are\s+now\s+a",
        r"(?i)disregard\s+(all\s+)?above",
    )
    out = text
    for pat in patterns:
        out = re.sub(pat, "[filtered-text]", out)
    return out


class SlidingWindowRateLimiter:
    """Thread-safe in-memory per-key sliding-window rate limiter."""

    def __init__(self, max_requests: int = 12, window_seconds: int = 60) -> None:
        self.max_requests = max(1, max_requests)
        self.window_seconds = max(1, window_seconds)
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            q = self._hits[key]
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= self.max_requests:
                retry_after = max(1, int(self.window_seconds - (now - q[0])))
                return False, retry_after
            q.append(now)
            return True, 0
