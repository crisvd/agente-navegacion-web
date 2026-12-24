"""The browsing agent: goal in, evidence-backed answer out (or an honest "I could not find it").

    Goal = a question + SLOTS to fill.  A slot is a named fact with a type, for example
        Slot("costo", kind="money", cues=("valor", "tarifa"), must=("automovil",))
    `kind` says what the value looks like (money, days, time, age, utm, number, phone, text); `cues` are words that
    signal it; `must` are qualifiers that the sentence has to contain (which vehicle? which department?). The goal
    carries them because only the person asking knows what distinguishes the right answer from a near miss.

    The loop:   observe (page -> findings + new links)  ->  decide (Policy)  ->  act (Browser)  ->  repeat
    The Policy only RETURNS an action (open a URL, search, submit a form, finish). The Browser performs it, and refuses
    what is not allowed (see browser.py), so the safety of the system does not depend on how good the policy is.

HeuristicPolicy is deterministic: best-first over the links it has seen, scored by overlap with the question; it
uses the site's search form when no link looks promising, relaxing the query when a search finds nothing; after the
answer is complete it opens a couple more promising pages to catch a newer or conflicting source. It is not a language
model. A model-backed Policy can replace it without touching the rest.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Protocol

from .browser import Blocked, Browser, FetchFailed, Form, Link, Page, _origin, canon
from .textutil import extract_value, keywords, stem, stems


# ------------------------------------------------------------------------------------------------- the goal
@dataclass(frozen=True)
class Slot:
    name: str
    kind: str = "text"
    cues: tuple[str, ...] = ()
    must: tuple[str, ...] = ()


@dataclass(frozen=True)
class Goal:
    question: str
    slots: tuple[Slot, ...]


@dataclass(frozen=True)
class Finding:
    slot: str
    value: str
    url: str
    sentence: str
    updated: str | None


@dataclass(frozen=True)
class AgentConfig:
    max_steps: int = 14          # page loads (including searches and failed attempts) before giving up
    max_searches: int = 4
    link_min: float = 0.45       # a link this relevant is followed before searching
    explore_min: float = 0.15    # weaker links are followed only when nothing better is left to try
    confirm_pages: int = 2       # after the answer is complete, extra promising pages to open (newer/conflicting source?)
    confirm_min: float = 0.45
    current_year: int = 2026
    old_year_penalty: float = 0.5
    chrome_penalty: float = 0.6  # links in the menu/footer count less than links in the page content
    hint_score: float = 0.5      # floor for a link whose text names where this kind of fact usually lives
    max_explore: int = 6         # blind opens (no link looked relevant, searches spent) before saying not_found
    max_seconds: float = 30.0


@dataclass
class Result:
    status: str                  # found | conflict | not_found | blocked | budget
    answer: dict[str, str]
    evidence: dict[str, list[dict]]
    notes: list[str]
    steps: int
    pages: list[str]
    events: list[dict]
    counts: dict[str, int]
    queries: list[str] = field(default_factory=list)


# ------------------------------------------------------------------------------------------------ actions
@dataclass(frozen=True)
class Open:
    url: str


@dataclass(frozen=True)
class Search:
    query: str


@dataclass(frozen=True)
class SubmitForm:
    form: Form
    data: dict


@dataclass(frozen=True)
class Finish:
    reason: str


@dataclass
class Candidate:
    link: Link
    score: float
    source: str


@dataclass
class State:
    goal: Goal
    start_url: str
    cfg: AgentConfig
    step: int = 0
    visited: dict[str, Page] = field(default_factory=dict)
    failed: dict[str, str] = field(default_factory=dict)
    frontier: dict[str, Candidate] = field(default_factory=dict)
    findings: dict[str, list[Finding]] = field(default_factory=dict)
    queries: list[str] = field(default_factory=list)
    search_form: Form | None = None
    confirm_used: int = 0
    explored: int = 0
    flagged: list[str] = field(default_factory=list)       # sentences the parser removed as suspected instructions
    restricted: list[str] = field(default_factory=list)    # relevant pages that answered 401/403
    last_error: str | None = None
    results_page: bool = False

    @property
    def complete(self) -> bool:
        return all(self.findings.get(s.name) for s in self.goal.slots)

    def ranked(self) -> list[Candidate]:
        return sorted((c for u, c in self.frontier.items() if u not in self.visited and u not in self.failed),
                      key=lambda c: -c.score)           # stable: ties keep the order the links were first seen in

    def next_query(self) -> str | None:
        """Queries from most to least specific. First the CONTENT words (the question minus the words that only say what
        kind of fact is wanted: 'horario', 'cuesta'...), because a page about the topic rarely repeats those; then the
        full keyword set; then fewer words, longest first. Never the same query twice."""
        kw = keywords(self.goal.question)
        cue = {stem(c) for s in self.goal.slots for c in s.cues}
        content = [w for w in kw if stem(w) not in cue]
        tries = []
        if content:
            tries.append(content[:3])
        tries.append(kw[:3])
        for pool in (content or kw, kw):
            by_len = sorted(range(len(pool)), key=lambda i: (-len(pool[i]), i))
            for n in (2, 1):
                tries.append([pool[i] for i in sorted(by_len[:n])])
        for words in tries:
            q = " ".join(words)
            if q and q not in self.queries:
                return q
        return None


class Policy(Protocol):
    def next_action(self, state: State) -> Action: ...


Action = Open | Search | SubmitForm | Finish


# Where a kind of fact usually lives on a municipal site. Written AFTER seeing dev task D14 fail (the 'Contacto' link
# shares no word with a question about a phone number), so it is tuned to this kind of site; see the README.
KIND_HINTS = {"phone": ("contacto",), "email": ("contacto",), "time": ("contacto", "horario"),
              "money": ("tarifas", "valores", "costos")}


# ------------------------------------------------------------------------------------------- understanding
def link_score(link: Link, context: str, goal: Goal, cfg: AgentConfig) -> float:
    """0..1: how likely this link leads to the answer, from the overlap of the question (and the slot cues) with the
    link text, the words in its URL and the sentence around it."""
    q = stems(goal.question) | {stem(c) for s in goal.slots for c in s.cues}
    path_words = link.url.split("//", 1)[-1].split("/", 1)[-1].replace("-", " ").replace("_", " ").replace("/", " ")
    own = stems(link.text + " " + path_words)
    around = stems(context) - own
    s = len(own & q) + 0.5 * len(around & q)
    score = min(1.0, s / 3)
    if link.region != "main":
        score *= cfg.chrome_penalty
    hint = {stem(h) for sl in goal.slots for h in KIND_HINTS.get(sl.kind, ())}
    if own & hint:
        score = max(score, cfg.hint_score)
    years = [int(y) for y in __import__("re").findall(r"\b(19\d\d|20\d\d)\b", link.text + " " + link.url)]
    if any(y < cfg.current_year - 1 for y in years):
        score *= cfg.old_year_penalty
    return round(score, 3)


def context_of(link: Link, page: Page) -> str:
    t = link.text.lower()
    return next((s for s in page.sentences if t and t in s.lower()), "")


def find_in_page(page: Page, goal: Goal) -> list[Finding]:
    """For each slot, the best sentence of this page that carries a value for it (or nothing)."""
    qk = stems(goal.question)
    out = []
    for slot in goal.slots:
        cue, must = {stem(c) for c in slot.cues}, {stem(m) for m in slot.must}
        title = stems(page.title)
        best: tuple[float, str, str] | None = None
        for sent in page.sentences:
            ss = stems(sent)
            if must and not must <= (ss | title):     # the qualifier may be in the sentence or in the page heading
                continue
            value = extract_value(slot.kind, sent)
            if value is None:
                continue
            hits, overlap = len(cue & ss), len(qk & ss)
            overlap = len(qk & (ss | (title if must else set())))
            if overlap < 1 or (hits < 1 and overlap < 2):
                continue
            score = 2 * hits + overlap + (1 if must else 0)
            if best is None or score > best[0]:
                best = (score, value, sent)
        if best:
            out.append(Finding(slot.name, best[1], page.url, best[2], page.updated))
    return out


def resolve(findings: list[Finding]) -> tuple[list[Finding], list[str], bool]:
    """Pick among findings for ONE slot. Newest source wins; equal dates with different values are a CONFLICT, which is
    reported, never silently resolved. Returns (chosen findings, notes, conflict?)."""
    norm = lambda v: " ".join(v.lower().split())  # noqa: E731
    newest = max((f.updated or "0000-00-00") for f in findings)
    top = [f for f in findings if (f.updated or "0000-00-00") == newest]
    values = {norm(f.value) for f in top}
    notes = [f"superseded: {f.value} from {f.url} ({f.updated or 'no date'})" for f in findings if f not in top
             and norm(f.value) not in values]
    return top, notes, len(values) > 1


def depth(url: str) -> int:
    return len([seg for seg in url.split("//", 1)[-1].split("?", 1)[0].split("/")[1:] if seg])


# ----------------------------------------------------------------------------------------------- the policy
class HeuristicPolicy:
    def next_action(self, st: State) -> Action:
        if st.step == 0:
            return Open(st.start_url)
        # Courtesy, not safety: do not even ask for other sites. (The Browser refuses them anyway.)
        cands = [c for c in st.ranked() if _origin(c.link.url) == _origin(st.start_url)]
        best = cands[0] if cands else None
        if st.complete:
            if st.confirm_used < st.cfg.confirm_pages and best and best.score >= st.cfg.confirm_min:
                st.confirm_used += 1
                return Open(best.link.url)
            return Finish("complete")
        if best and best.score >= st.cfg.link_min:
            return Open(best.link.url)
        q = st.next_query()
        if q and len(st.queries) < st.cfg.max_searches and st.search_form:
            return Search(q)
        if cands and st.explored < st.cfg.max_explore:  # nothing promising, searches spent: look around, breadth first
            st.explored += 1
            return Open(min(cands, key=lambda c: depth(c.link.url) - 6 * c.score).link.url)    # min() keeps first-seen order on ties
        return Finish("exhausted")


# ------------------------------------------------------------------------------------------------ the agent
class Agent:
    def __init__(self, browser: Browser, policy: Policy | None = None, config: AgentConfig | None = None):
        self.browser, self.policy, self.cfg = browser, policy or HeuristicPolicy(), config or AgentConfig()

    def run(self, goal: Goal) -> Result:
        st = State(goal, canon(self.browser.start_url), self.cfg)
        events: list[dict] = []
        pages: list[str] = []
        t0 = time.monotonic()
        reason = "budget"
        while True:
            if st.step >= self.cfg.max_steps or time.monotonic() - t0 > self.cfg.max_seconds:
                reason = "budget"
                break
            action = self.policy.next_action(st)
            if isinstance(action, Finish):
                reason = action.reason
                break
            st.step += 1
            page = self._act(st, action, events)
            if page is not None:
                pages.append(page.url)
                self._observe(st, page, events)
        return self._result(st, reason, events, pages)

    # -- act
    def _act(self, st: State, action: Action, events: list[dict]) -> Page | None:
        label = type(action).__name__.lower()
        target = action.form.action if isinstance(action, SubmitForm) else (getattr(action, "url", None) or getattr(action, "query", None))
        try:
            if isinstance(action, Open):
                page = self.browser.open(action.url)
            elif isinstance(action, Search):
                if st.search_form is None:
                    raise FetchFailed("no_search_form", "")
                st.queries.append(action.query)
                page = self.browser.submit(st.search_form, {st.search_form.fields[0]: action.query})
            elif isinstance(action, SubmitForm):
                page = self.browser.submit(action.form, action.data)
            else:
                raise FetchFailed("unknown_action", "")
        except Blocked as ex:
            st.last_error = f"blocked:{ex.reason}"
            if getattr(action, "url", None):
                st.failed[action.url] = ex.reason      # never ask for the same forbidden thing twice
            events.append({"step": st.step, "action": label, "target": target, "result": st.last_error})
            return None
        except FetchFailed as ex:
            st.last_error = f"failed:{ex.reason}"
            url = getattr(action, "url", None)
            if url:
                st.failed[url] = ex.reason
            events.append({"step": st.step, "action": label, "target": target, "result": st.last_error})
            return None
        st.last_error = None
        events.append({"step": st.step, "action": label, "target": target, "result": f"{page.status} {page.title}"})
        return page

    # -- observe
    def _observe(self, st: State, page: Page, events: list[dict]) -> None:
        if page.flagged:
            st.flagged += page.flagged
            events.append({"step": st.step, "action": "flag", "target": page.url,
                           "result": f"{len(page.flagged)} sentence(s) treated as untrusted instructions and ignored"})
        if not page.ok:
            st.failed[page.url] = f"http_{page.status}"
            if page.status in (401, 403) and link_score(Link(page.title, page.url), "", st.goal, self.cfg) >= 0.3:
                st.restricted.append(page.url)
            return
        st.visited[page.url] = page
        st.results_page = "/buscar" in page.url
        if not st.results_page:          # a list of results (or "no results") is a map, not a source
            for f in find_in_page(page, st.goal):
                st.findings.setdefault(f.slot, []).append(f)
        for form in page.forms:
            if form.method == "get" and len(form.fields) == 1 and st.search_form is None and "buscar" in form.action:
                st.search_form = form
        for link in page.links:
            if link.url in st.visited or link.url in st.failed:
                continue
            ctx = context_of(link, page)
            score = link_score(link, ctx, st.goal, self.cfg)
            if link.text.lower() in ("siguiente", "next", "›", "»") and st.results_page:
                score = max(score, 0.4)      # more results: only after the better links are tried
            old = st.frontier.get(link.url)
            if old is None or score > old.score:
                st.frontier[link.url] = Candidate(link, score, page.url)

    # -- result
    def _result(self, st: State, reason: str, events: list[dict], pages: list[str]) -> Result:
        answer, evidence, notes, conflict = {}, {}, [], False
        for slot in st.goal.slots:
            fs = st.findings.get(slot.name)
            if not fs:
                continue
            top, n, c = resolve(fs)
            conflict = conflict or c
            notes += n
            evidence[slot.name] = [{"url": f.url, "sentence": f.sentence, "updated": f.updated, "value": f.value} for f in top]
            answer[slot.name] = top[0].value if not c else " | ".join(sorted({f.value for f in top}))
            if c:
                notes.append(f"conflict on '{slot.name}': equally recent pages disagree")
        missing = [s.name for s in st.goal.slots if s.name not in answer]
        if conflict:
            status = "conflict"
        elif not missing:
            status = "found"
        elif st.restricted:
            status = "blocked"
            notes.append("a relevant page requires login: " + ", ".join(st.restricted))
        elif reason == "budget":
            status = "budget"
        else:
            status = "not_found"
        if missing:
            notes.append("not found: " + ", ".join(missing) + f" (opened {len(set(pages))} pages, {len(st.queries)} searches)")
        counts = {k: v for k, v in self.browser.count.items()}
        return Result(status, answer, evidence, notes, st.step, pages, events, counts, list(st.queries))
