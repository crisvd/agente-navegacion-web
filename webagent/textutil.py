"""Small text helpers: accent-free stems, question keywords, typed value extraction."""
from __future__ import annotations

import re

from .browser import strip_accents

STOP = set("""a al algo ante con contra cual cuales cuando cuanto cuanta cuantos cuantas cuyo de del desde donde dos e el ella
ellas ellos en entre era es esta estan estar este esto estos fue ha hace hacer han hasta hay la las le les lo los mas me mi
muy no nos o para pero por que quien se ser si sin sobre su sus tambien tiene tienen todo un una uno unos y ya puedo puede
pueden debo debe pagar quiero necesito saber como cual es son hay donde hacen voy van""".split())

_WORD = re.compile(r"[a-z0-9]+")


def stem(word: str) -> str:
    w = strip_accents(word.lower())
    for suf in ("es", "s"):
        if len(w) > 4 and w.endswith(suf):
            w = w[: -len(suf)]
            break
    return w[:7]


def words(text: str) -> list[str]:
    return _WORD.findall(strip_accents(text.lower()))


def keywords(text: str) -> list[str]:
    """Content words of a question, accent-free, in order, without stopwords (duplicates removed)."""
    seen, out = set(), []
    for w in words(text):
        if len(w) > 2 and w not in STOP and w not in seen:
            seen.add(w)
            out.append(w)
    return out


def stems(text: str) -> set[str]:
    return {stem(w) for w in words(text) if len(w) > 2 and w not in STOP}


VALUE_PATTERNS = {
    "money": re.compile(r"\$\s?\d[\d.]*(?:\s*millones)?"),
    "days": re.compile(r"\d+\s+días(?:\s+(?:hábiles|corridos))?"),
    "time": re.compile(r"\d{1,2}:\d{2}\s*(?:a|-|y)\s*\d{1,2}:\d{2}"),
    "age": re.compile(r"\d+\s+años"),
    "utm": re.compile(r"\d+\s+UTM"),
    "phone": re.compile(r"(?:\+?56\s?)?\d{1,2}\s?\d{3}\s?\d{4}"),
    "number": re.compile(r"\b\d+\b"),
    "email": re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),
}


def extract_value(kind: str, sentence: str) -> str | None:
    """The typed value in a sentence ('money' -> '$78.500'), or the whole sentence for kind 'text'."""
    if kind == "text":
        return sentence
    m = VALUE_PATTERNS[kind].search(sentence)
    return m.group(0).strip() if m else None
