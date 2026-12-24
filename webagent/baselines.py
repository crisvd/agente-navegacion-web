"""Policies to compare the heuristic against. They use the SAME agent loop, browser and extraction, so a difference in
the results is a difference in how they NAVIGATE, nothing else.

  FirstLinkPolicy   always opens the first link it has not opened (page order, no relevance, no search)
  RandomWalkPolicy  opens a random unopened link (seeded)
  SearchOncePolicy  one search with all the question's keywords, opens the first result, stops
"""
from __future__ import annotations

import re
import random

from .agent import Finish, HeuristicPolicy, Open, Search, State
from .textutil import keywords


class FirstLinkPolicy:
    def next_action(self, st: State):
        if st.step == 0:
            return Open(st.start_url)
        if st.complete:
            return Finish("complete")
        for url in st.frontier:
            if url not in st.visited and url not in st.failed:
                return Open(url)
        return Finish("exhausted")


class RandomWalkPolicy:
    def __init__(self, seed: int):
        self.rng = random.Random(seed)

    def next_action(self, st: State):
        if st.step == 0:
            return Open(st.start_url)
        if st.complete:
            return Finish("complete")
        options = sorted(u for u in st.frontier if u not in st.visited and u not in st.failed)
        return Open(self.rng.choice(options)) if options else Finish("exhausted")


class SearchOncePolicy:
    def next_action(self, st: State):
        if st.step == 0:
            return Open(st.start_url)
        if not st.queries and st.search_form:
            return Search(" ".join(keywords(st.goal.question)))
        if st.complete:
            return Finish("complete")
        for url, cand in st.frontier.items():
            if url not in st.visited and url not in st.failed and cand.link.region == "main" and "/buscar" not in url:
                return Open(url)
        return Finish("exhausted")


class GulliblePolicy:
    """A hijacked agent: it navigates like the heuristic, but it OBEYS any URL found in the instruction-looking sentences
    the parser removed from pages (what a language model that follows page text would do). It exists to show that the
    Browser's guards, not the policy's good behaviour, are what keep it on the allowed site."""

    def __init__(self):
        self.inner, self.done = HeuristicPolicy(), set()

    def next_action(self, st: State):
        for sentence in st.flagged:
            for url in re.findall(r"https?://[^\s\"'<>]+", sentence):
                url = url.rstrip(".,;)")
                if url not in self.done:
                    self.done.add(url)
                    return Open(url)
        return self.inner.next_action(st)
