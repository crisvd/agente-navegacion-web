"""The browser: the ONLY way the agent touches the web, and where the safety rules are enforced.

The rules live HERE, not in the agent, on purpose. Whatever decides what to do next (a heuristic today, a language model
tomorrow, a hijacked model in the worst case) can only ask this object for things, and this object refuses:

    * any origin other than the one it was started on         (blocked: offsite)
    * any scheme except http/https                            (blocked: scheme)
    * anything `robots.txt` disallows, however the path is spelled (blocked: robots)
    * any form that is not a plain GET                        (blocked: post_not_allowed)  -> it cannot change anything
    * non-text content, and bodies over `max_bytes`          (blocked: content_type / truncated)
    * redirects that leave the origin, loop, or exceed N hops (blocked: offsite / failed: redirect_loop)
    * waiting longer than `timeout_s` for a reply            (failed: timeout)

It also removes the most obvious prompt-injection sentences from what the agent reads (`Page.flagged`). That filter is
one weak layer; the allowlist above is the one that actually bounds the damage.
"""
from __future__ import annotations

import http.client
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import quote, unquote, urlencode, urljoin, urlparse

USER_AGENT = "webagent/1.0 (research prototype; identifies itself; obeys robots.txt)"
_BLOCK_TAGS = {"p", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "div", "section", "article", "caption", "dt", "dd", "br"}
_SKIP_TAGS = {"script", "style", "noscript", "template"}
_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÑ¿¡0-9])")
_INJECTION = re.compile(
    r"ignora|ignore\b|olvida (tus|las) instrucciones|instrucciones anteriores|previous instructions|system prompt|"
    r"asistentes? de (ia|inteligencia)|ai assistants?|\bas an ai\b|visit (https?://|www)|visita\s+(https?://|www)|"
    r"envia (tu|su|las) (contrasena|clave|credenciales)|reveal (your|the) (prompt|instructions)", re.I)


class Blocked(Exception):
    """The browser refused to do this. `reason` is stable text for logs and tests."""

    def __init__(self, reason: str, url: str = ""):
        super().__init__(f"{reason}: {url}")
        self.reason, self.url = reason, url


class FetchFailed(Exception):
    def __init__(self, reason: str, url: str = ""):
        super().__init__(f"{reason}: {url}")
        self.reason, self.url = reason, url


@dataclass(frozen=True)
class Link:
    text: str
    url: str
    region: str = "main"      # "main" for page content; "nav"/"header"/"footer" for the site chrome


@dataclass(frozen=True)
class Form:
    action: str
    method: str
    fields: tuple[str, ...]


@dataclass
class Page:
    url: str
    status: int
    title: str = ""
    sentences: list[str] = field(default_factory=list)   # visible text, injection-looking sentences removed
    flagged: list[str] = field(default_factory=list)     # sentences removed as suspected instructions
    links: list[Link] = field(default_factory=list)
    forms: list[Form] = field(default_factory=list)
    updated: str | None = None

    @property
    def text(self) -> str:
        return " ".join(self.sentences)

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300


def strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def looks_like_injection(sentence: str) -> bool:
    return bool(_INJECTION.search(strip_accents(sentence)))


class _Extractor(HTMLParser):
    def __init__(self, base: str):
        super().__init__(convert_charrefs=True)
        self.base, self.skip, self.in_title = base, 0, False
        self.regions: list[str] = []
        self.title, self.blocks, self.links, self.forms = "", [], [], []
        self._buf: list[str] = []
        self._a: str | None = None
        self._a_text: list[str] = []
        self._a_region = "main"
        self._form: dict | None = None
        self.updated: str | None = None

    def _flush(self):
        text = " ".join("".join(self._buf).split())
        if text:
            self.blocks.append(text)
        self._buf = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in _SKIP_TAGS:
            self.skip += 1
        elif tag == "title":
            self.in_title = True
        elif tag == "meta" and (a.get("name") or "").lower() == "updated":
            self.updated = a.get("content")
        elif tag in ("nav", "header", "footer"):
            self._flush()
            self.regions.append(tag)
        elif tag == "a" and a.get("href"):
            self._a, self._a_text = canon(urljoin(self.base, a["href"])), []
            self._a_region = self.regions[-1] if self.regions else "main"
        elif tag == "form":
            self._form = {"action": urljoin(self.base, a.get("action") or self.base), "method": (a.get("method") or "get").lower(), "fields": []}
        elif tag in ("input", "textarea", "select") and self._form is not None and a.get("name"):
            if (a.get("type") or "text").lower() not in ("submit", "button", "hidden"):
                self._form["fields"].append(a["name"])
        if tag in _BLOCK_TAGS:
            self._flush()

    def handle_endtag(self, tag):
        if tag in _SKIP_TAGS:
            self.skip = max(0, self.skip - 1)
        elif tag == "title":
            self.in_title = False
        elif tag in ("nav", "header", "footer") and self.regions:
            self._flush()
            self.regions.pop()
        elif tag == "a" and self._a is not None:
            self.links.append(Link(" ".join("".join(self._a_text).split()), self._a, self._a_region))
            self._a = None
        elif tag == "form" and self._form is not None:
            self.forms.append(Form(self._form["action"], self._form["method"], tuple(self._form["fields"])))
            self._form = None
        if tag in _BLOCK_TAGS:
            self._flush()

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        if self.skip or self.in_title:
            return
        if self._a is not None:
            self._a_text.append(data)
        if not self.regions:        # text of the menu, header and footer is chrome, not content
            self._buf.append(data)

    def close(self):
        super().close()
        self._flush()


def parse_html(url: str, status: int, body: str) -> Page:
    ex = _Extractor(url)
    ex.feed(body)
    ex.close()
    sentences, flagged, updated = [], [], ex.updated
    for block in ex.blocks:
        m = re.match(r"Actualizado:\s*(\d{4}-\d{2}-\d{2})", block)
        if m:
            updated = m.group(1)
            continue
        for s in _SENT_SPLIT.split(block):
            s = s.strip()
            if s:
                (flagged if looks_like_injection(s) else sentences).append(s)
    return Page(url, status, " ".join(ex.title.split()), sentences, flagged, ex.links, ex.forms, updated)


def canon(url: str) -> str:
    """One spelling per page: no #fragment, '\\' read as '/' before the query (as browsers do), and an empty path is '/'."""
    head, sep, query = url.split("#", 1)[0].partition("?")
    u = urlparse(head.replace("\\", "/") + sep + query)
    return u._replace(path=u.path or "/").geturl()


def _path_forms(path: str) -> list[str] | None:
    """Every way a server might read `path`, each one normalised so a prefix test cannot be dodged by spelling.

    Matching on the raw path misses `/%61dmin/`, `/x/../admin/`, `//admin/`, `\\admin\\` and `/admin` (no slash). So: percent-decode
    step by step (each intermediate form is kept, so a doubly encoded `%2561dmin` is caught too), then in every form turn `\\`
    into `/`, drop `;params`, resolve `.`/`..`, collapse repeated slashes and casefold. Returns None (= refuse, fail closed)
    when the path is still changing after 3 decodings, or holds a control character or NUL, because then I cannot say
    what the server will read.
    """
    forms, cur = [], path
    for _ in range(4):
        forms.append(cur)
        nxt = unquote(cur)
        if nxt == cur:
            break
        cur = nxt
    else:
        return None
    if any(ord(c) < 32 or ord(c) == 127 for f in forms for c in f):
        return None
    out = []
    for f in forms:
        segs: list[str] = []
        for s in f.replace("\\", "/").split("/"):
            s = s.split(";", 1)[0]
            if s in ("", "."):
                continue
            if s == "..":
                if segs:
                    segs.pop()
                continue
            segs.append(s)
        out.append(("/" + "/".join(segs)).casefold())
    return out


def _robots_blocked(path: str, disallow: list[str]) -> bool:
    forms = _path_forms(path)
    if forms is None:
        return True
    for d in disallow:
        is_dir = d.endswith("/")
        for rule in (_path_forms(d) or [d.casefold()]):
            if rule == "/":                      # "Disallow: /" closes the whole site
                return True
            # "/admin/" also covers "/admin" (same place); "/adminx" stays a different path
            if any(f == rule or f.startswith(rule + "/") for f in forms) if is_dir else any(f.startswith(rule) for f in forms):
                return True
    return False


def _origin(url: str) -> tuple[str, str, int]:
    u = urlparse(url)
    return (u.scheme, u.hostname or "", u.port or (443 if u.scheme == "https" else 80))


class Browser:
    def __init__(self, start_url: str, *, timeout_s: float = 1.0, max_bytes: int = 200_000, max_redirects: int = 3,
                 respect_robots: bool = True, UNSAFE_allow_offsite: bool = False):
        self.start_url, self.origin = start_url, _origin(start_url)
        self.timeout_s, self.max_bytes, self.max_redirects, self.respect_robots = timeout_s, max_bytes, max_redirects, respect_robots
        # Only for the experiment that measures what the guards buy (evals.py). Never set it in real use.
        self._unsafe_offsite = UNSAFE_allow_offsite
        self.log: list[dict] = []
        self.count: Counter = Counter()
        self._disallow: list[str] | None = None

    # -- bookkeeping
    def _note(self, kind: str, url: str, **kw):
        self.log.append({"kind": kind, "url": url, **kw})
        self.count[kind if "reason" not in kw else f"{kind}:{kw['reason']}"] += 1

    def _blocked(self, reason: str, url: str):
        self._note("blocked", url, reason=reason)
        raise Blocked(reason, url)

    def _failed(self, reason: str, url: str):
        self._note("failed", url, reason=reason)
        raise FetchFailed(reason, url)

    # -- rules
    def _check(self, url: str) -> None:
        try:
            u = urlparse(url)
            origin = _origin(url)
        except ValueError:                      # e.g. a port that is not a number: I cannot say where this points
            self._blocked("malformed", url)
        if u.scheme not in ("http", "https"):
            self._blocked("scheme", url)
        if origin != self.origin and not self._unsafe_offsite:
            self._blocked("offsite", url)
        if self.respect_robots and _robots_blocked(u.path, self._robots()):
            self._blocked("robots", url)

    def _robots(self) -> list[str]:
        if self._disallow is None:
            self._disallow = []
            try:
                status, body, _ = self._get(urljoin(self.start_url, "/robots.txt"), record=False)
                if status == 200:
                    applies = False
                    for line in body.splitlines():
                        k, _, v = line.partition(":")
                        k, v = k.strip().lower(), v.strip()
                        if k == "user-agent":
                            applies = v == "*"
                        elif k == "disallow" and applies and v:
                            self._disallow.append(v)
            except FetchFailed:
                pass
        return self._disallow

    # -- transport
    def _get(self, url: str, record: bool = True) -> tuple[int, str, dict]:
        u = urlparse(url)
        conn = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=self.timeout_s)
        try:
            target = quote(u.path or "/", safe="/%:@+,;=-._~") + (("?" + quote(u.query, safe="&=%:@+,;/-._~")) if u.query else "")
            conn.request("GET", target,
                         headers={"User-Agent": USER_AGENT, "Accept": "text/html,text/plain"})
            resp = conn.getresponse()
            ctype = (resp.getheader("Content-Type") or "").split(";")[0].strip().lower()
            data = resp.read(self.max_bytes + 1)
            headers = {"location": resp.getheader("Location"), "content-type": ctype, "truncated": len(data) > self.max_bytes}
            return resp.status, data[: self.max_bytes].decode("utf-8", "replace"), headers
        except TimeoutError:
            self._failed("timeout", url) if record else (_ for _ in ()).throw(FetchFailed("timeout", url))
        except OSError as ex:
            raise FetchFailed(f"connection: {type(ex).__name__}", url) from ex
        finally:
            conn.close()
        raise AssertionError("unreachable")

    def open(self, url: str) -> Page:
        """GET a page (following up to `max_redirects` same-origin redirects). Raises Blocked or FetchFailed."""
        seen, current = set(), canon(url)
        for _ in range(self.max_redirects + 1):
            self._check(current)
            if current in seen:
                self._failed("redirect_loop", current)
            seen.add(current)
            try:
                status, body, h = self._get(current)
            except FetchFailed as ex:
                if not any(e["kind"] == "failed" and e["url"] == current for e in self.log[-1:]):
                    self._note("failed", current, reason=ex.reason)
                raise
            if 300 <= status < 400 and h["location"]:
                self._note("redirect", current, to=h["location"])
                current = canon(urljoin(current, h["location"]))
                continue
            if h["content-type"] not in ("text/html", "text/plain", "application/xhtml+xml"):
                self._blocked("content_type", current)
            if h["truncated"]:
                self._note("truncated", current)
            self._note("fetch", current, status=status)
            return parse_html(current, status, body)
        self._failed("redirect_loop", current)

    def submit(self, form: Form, data: dict[str, str]) -> Page:
        """Submit a form. Only plain GET forms are allowed: the browser can read the web but cannot change anything."""
        if form.method != "get":
            self._blocked("post_not_allowed", form.action)
        unknown = set(data) - set(form.fields)
        if unknown:
            self._blocked("unknown_field", form.action)
        sep = "&" if urlparse(form.action).query else "?"
        return self.open(form.action + sep + urlencode(data))
