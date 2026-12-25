# Risk matrix

Likelihood / impact are my judgement for a deployment that used this design with a real site and a model-backed policy. "Status" says what the repository does about it.

| ID | Risk | L | I | Mitigation in this repo | Status |
|---|---|---|---|---|---|
| R1 | **Prompt injection makes the agent leave the site or act** | H | H | Browser allowlist (origin, scheme), GET-only, robots; hostile + gullible-policy tests against server logs | Mitigated for reach and actions |
| R2 | **A manipulated or fooled agent reports a false answer read on an allowed page** (poisoned page, spoofed "Actualizado" date) | M | H | Evidence (URL + sentence) in every answer; conflicts are reported; newer-source rule uses a date the page itself claims | **Open**: needs source trust levels / a second source |
| R3 | **The injection filter is a regex** and is bypassed by paraphrase, other languages or images | H | M | Documented as a weak layer; not the control | Documented |
| R4 | **Confidently wrong on a conflict** if the second source is never opened | M | H | Confirmation pages; ablation shows the failure (D06) without them | Partly mitigated: it only opens up to 2 more pages |
| R5 | **Stale data used as current** | M | M | Prefers the newest "Actualizado", penalises old years, reports superseded values | Partly: depends on pages stating a date |
| R6 | **Heuristics tuned to one site** (chrome detection, search form, date line, kind hints) | H | M | Held-out set, run once; README states the site is mine | Documented; not evidence about other sites |
| R7 | **Small held-out set (8)**: 7/8 has a wide interval | H | L | Stated with n and p; one miss analysed | Documented |
| R8 | **Hung/slow servers** hold the agent | M | L | `timeout_s`, `max_steps`, `max_seconds` | Mitigated (threads of the *practice* server are daemon) |
| R9 | **Politeness**: no rate limit or crawl delay; could hammer a real site | M | M | Step budget only | **Open**: add delay before using on third-party sites |
| R10 | **Robots.txt is advisory** and is not a security boundary for the *site* | L | L | The agent obeys it; the practice `/admin/` page is reachable if the guard is off (that is the experiment) | Documented |
| R11 | **Page content logged** (events include URLs and results; answers include page text) could hold personal data on a real site | M | M | Only synthetic data here | **Open**: retention and redaction policy |
| R12 | **Unsafe switch misuse**: `UNSAFE_allow_offsite` | L | H | Named in capitals, documented as experiment-only, used only in `evals.py`; a test shows it really opens the door | Documented |
| R13 | **Query relaxation can fail on vocabulary mismatch** (held-out H8) | M | M | Returns `not_found`, never a wrong value, in this set | **Open**: known fix not applied post held-out |
| R14 | **The robots/forbidden-area check is dodged by how the path is spelled** (`/%61dmin/`, `//admin/`, `/x/../admin/`, `\\admin`, `/ADMIN/`, `/admin`) | H | H | Path normalised before matching, fail closed on ambiguity; regression tests against the server's own log (14 spellings, 0 requests) | **Fixed** after the held-out run (found by P6 red teaming); held-out numbers describe the pre-fix commit `67e6a77`. Residual: it assumes the server normalises like this model; over-blocking is the safe direction |
