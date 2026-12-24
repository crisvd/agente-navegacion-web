# Questions a team adopting this would ask

**Can I point it at our intranet?** Only after changing the practice assumptions: it has no login, no cookies, no JavaScript, and a tuned heuristic written for one fictional site. It would mostly be useful as the *safety harness* (origin allowlist, GET-only, robots, logging) around a model-backed policy.

**Does it follow instructions found on web pages?** No. Page text is data. Sentences that look like instructions to an AI are removed from what the policy sees and logged (`flag` events). That filter is weak; the thing that stops a manipulated policy from leaving the allowed site is the Browser, which does not trust the policy.

**What can a hijacked agent still do?** Read any page on the allowed origin and report a *false* answer it found there; fill in nothing, send nothing, reach no other site. It can also burn its step budget. It cannot be stopped from *believing* a malicious page on an allowed origin (R2).

**How do I know why it answered what it answered?** Every answer carries the URL, the sentence and the page's "Actualizado" date for each slot; `python -m webagent trace <task>` prints every step; superseded and conflicting values are reported, not dropped.

**What does it cost?** Nothing: no model calls. A real LLM policy would add one call per step (≤ 14 by default); `max_steps` bounds it.

**Is it fast?** A task takes 2 to 12 page loads against a local server (seconds). Against a real site, politeness is not implemented (no rate limit, no crawl delay) — add both before pointing it anywhere you do not own.

**Does it respect robots.txt and identify itself?** Yes: `User-Agent: webagent/1.0 (research prototype; ...)`, `Disallow` for `*` honoured. Crawl-delay is not read.

**What is not covered?** JavaScript, cookies/sessions, PDFs, images, forms that need POST, CAPTCHAs, rate limiting, concurrency (one agent, sequential).
