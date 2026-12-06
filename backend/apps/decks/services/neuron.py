"""Best-effort import of a publicly shared deck page.

Safety rules: https only, host must be on the operator-configured allowlist, public IPs only (no SSRF),
robots.txt respected, no cookies/credentials, no redirects followed, size-capped. If the page is not
plain readable text (e.g. rendered by JavaScript or behind a login) we stop and ask for a screenshot
or pasted list instead of trying to get around anything.
"""
import ipaddress
import socket
from html.parser import HTMLParser
from urllib import robotparser
from urllib.parse import urlparse

import requests
from django.conf import settings

MAX_BYTES = 2_000_000
UA = "DuelLabAI/0.1 (personal deck tool)"


class NeuronImportError(Exception):
    def __init__(self, message, code="failed"):
        super().__init__(message)
        self.code = code


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.skip, self.chunks = 0, []

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self.skip += 1
        elif tag in ("br", "li", "tr", "p", "div"):
            self.chunks.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript") and self.skip:
            self.skip -= 1
        elif tag in ("li", "tr", "p", "div"):
            self.chunks.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.chunks.append(data)


def validate_url(url: str) -> str:
    u = urlparse(url)
    if u.scheme != "https" or not u.hostname:
        raise NeuronImportError("Only https URLs are accepted", "invalid_url")
    if u.username is not None or u.password is not None:
        raise NeuronImportError("URLs containing credentials are not accepted", "invalid_url")
    try:
        port = u.port
    except ValueError as exc:
        raise NeuronImportError("URL contains an invalid port", "invalid_url") from exc
    allowed = [h.lower() for h in settings.NEURON_ALLOWED_HOSTS]
    if not allowed:
        raise NeuronImportError("URL import is disabled: set NEURON_ALLOWED_HOSTS to the verified share-link host(s). "
                                "Use a screenshot or pasted decklist instead.", "disabled")
    if u.hostname.lower() not in allowed:
        raise NeuronImportError(f"Host {u.hostname} is not in NEURON_ALLOWED_HOSTS", "host_not_allowed")
    try:
        infos = socket.getaddrinfo(u.hostname, port or 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise NeuronImportError("Host could not be resolved", "dns") from exc
    for info in infos:
        if not ipaddress.ip_address(info[4][0]).is_global:
            raise NeuronImportError("Host resolves to a non-public address", "blocked_address")
    return url


def _robots_allows(url: str) -> bool:
    u = urlparse(url)
    robots_url = f"{u.scheme}://{u.netloc}/robots.txt"
    try:
        r = requests.get(robots_url, timeout=10, headers={"User-Agent": UA}, allow_redirects=False)
    except requests.RequestException:
        return False
    if r.status_code == 404:
        return True
    if r.status_code != 200:
        return False
    rp = robotparser.RobotFileParser()
    rp.parse(r.text.splitlines())
    return rp.can_fetch(UA, url)


def fetch_public_deck_text(url: str) -> str:
    validate_url(url)
    if not _robots_allows(url):
        raise NeuronImportError("robots.txt does not allow automated access to this URL", "robots")
    try:
        r = requests.get(url, timeout=20, headers={"User-Agent": UA}, allow_redirects=False, stream=True)
    except requests.RequestException as exc:
        raise NeuronImportError(f"Could not reach the page: {exc}", "network") from exc
    if r.status_code in (401, 403):
        raise NeuronImportError("The deck is not publicly accessible", "access_restricted")
    if r.status_code != 200:
        raise NeuronImportError(f"Page returned HTTP {r.status_code}", "http_error")
    body = r.raw.read(MAX_BYTES + 1, decode_content=True)
    if len(body) > MAX_BYTES:
        raise NeuronImportError("Page too large", "too_large")
    parser = _Text()
    parser.feed(body.decode(r.encoding or "utf-8", errors="replace"))
    text = "\n".join(l.strip() for l in "".join(parser.chunks).splitlines() if l.strip())
    if len(text) < 20:
        raise NeuronImportError("No readable deck text found (the page is probably rendered by JavaScript)", "no_text")
    return text
