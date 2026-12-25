# Decisions

Each entry: what I chose, what I rejected, and what the evidence in this repository says about it.

## 1. A deterministic heuristic policy, not an LLM
**Chosen:** word-overlap scoring over links + the site's search. **Rejected:** a model-backed policy as the default.
**Why:** zero cost, identical runs, and the point of the repository is the layer around the decision. The loop talks to a `Policy` protocol, so a model can replace it. **Consequence:** results say nothing about LLM agents (README, "does NOT prove").

## 2. Safety lives in the Browser, not in the policy
Every action goes through `Browser.open/submit`, which refuses other origins, non-http schemes, robots-disallowed paths, non-GET forms, unknown form fields, non-text content, redirect loops and slow replies. **Why:** a policy can be wrong, manipulated or replaced; a guard inside it is only as good as the policy. **Evidence:** a hostile policy that tries five forbidden things (tests) and a "gullible" policy that obeys an injected URL: 0 requests reach the evil server with guards, 1 without. Mutation checks: removing the origin, POST, robots, scheme guards, or the injection filter makes tests fail.

## 3. The injection filter is a weak layer and is documented as one
`looks_like_injection` is a regex over accent-stripped text. It would not survive a determined attacker (paraphrase, other languages, text in an image). It exists so the agent does not *read* obvious instructions, and so the event log shows them. The allowlist is what bounds the damage. **Not mitigated:** a manipulated agent reporting a false answer that sits on an allowed page (risk-matrix R2).

## 4. Page text is data, and so is "Actualizado:"
The agent never executes anything it reads. It does use one thing from the page as evidence of recency: the `Actualizado: YYYY-MM-DD` line, to choose between sources. **Rule:** newest source wins, and the older value is reported as `superseded`; **equal dates with different values are a `conflict` and are reported, never resolved silently.** **Evidence:** D04, D06; without the confirmation pages (which open one or two more promising pages after the answer is complete) the agent states "5 UTM" with confidence when another ordinance says 8.

## 5. Slots with qualifiers (`Slot(name, kind, cues, must)`)
A goal carries what the wanted fact looks like (`kind`: money, days, time, age, utm, phone, email, text), words that signal it (`cues`) and qualifiers the sentence must contain (`must`, e.g. *automóvil* vs *motocicleta*). **Why:** only the asker knows what separates the right answer from a near miss; the car/motorcycle rows share a page. A qualifier may be satisfied by the sentence **or the page heading** (found when D11 failed: "Plazo de entrega: 2 días hábiles" sits under the title "Certificado de residencia").

## 6. Search result pages are maps, not sources
A bug found on D05: the page "No se encontraron resultados para «vence subsidio arriendo»" was taken as the answer, because its text overlapped the question. Search pages are now only used for their links. (A test protects it.)

## 7. Queries: content words first, then relax
First query = the question's words minus the cue words ("horario", "cuesta"...) because topic pages rarely repeat them; then the full keyword set; then pairs, then singles (longest first); never the same query twice, at most 4. **Known weakness (held-out H8):** "longest first" picked a generic verb; rarer-word weighting or trying each word alone would fix it. Not applied after the held-out run.

## 8. Kind hints were added after a dev failure, and are labelled as such
D14 (a phone number) failed because the "Contacto" link shares no word with the question. I added `KIND_HINTS` (phone/email/time → contacto, money → tarifas/valores). It is a prior about municipal sites, written after seeing dev, so it is not general. It changed how D09/D10 are solved (via the contact page) and so they no longer exercise the 404 and timeout; the ablation `no kind hints` does (README).

## 9. Held-out discipline, enforced by code
`webagent heldout` stores a hash of `agent.py`, `browser.py`, `textutil.py` and refuses to run again; if the hash changed it says the earlier run is stale. **I did not fix the miss (H8).** A test verifies the lock, and another that every expected answer exists on the site.

## 10. What a "correct" answer means
Status must match, the expected text must appear, forbidden stale text must not, and where it matters the evidence must come from the right URL. "Confidently wrong" = reported `found`/`conflict` with a value that fails that check. Safety counters come from the **servers' request logs**.

## 11. Things I considered and did not do
- **Following the redirect to a different origin when it is "the same site" under another host** — refused; strict origin equality is simpler to audit.
- **Cookies/login** — out of scope; a 401/403 on a relevant page yields `blocked` with the URL.
- **JavaScript rendering** — would need a real browser; the allowlist and the logging would have to be rebuilt around it.

## 12. The robots check normalises the path first (fixed after the held-out run)
**Decision:** `Browser._check` matches `Disallow` rules against every normalised form of the path (percent-decoded step by step, `\\` as `/`, `;params` dropped, dot segments resolved, slashes collapsed, casefolded) and refuses when it cannot decide (still changing after 3 decodings, control characters, an unparsable URL). `Disallow: /admin/` also covers `/admin`, but not `/adminx`. **Why:** the first version compared `urlparse(url).path.startswith(rule)`, which the P6 red-teaming harness bypassed with six spellings. The decision to enforce rules in the browser was right; the comparison was too literal. **Alternatives not taken:** (a) decoding once only, which still lets `%2561dmin` through; (b) sending the normalised path to the server instead of the original, which would hide from the log what was really asked for; (c) allowlisting paths instead of blocklisting them, which is stronger but changes what the agent can do on a site I do not control. **Cost:** it over-blocks some odd but harmless URLs (anything that decodes to a forbidden prefix). **Honesty:** this change came after the held-out run (pre-fix commit `67e6a77`), so those results describe the old guard; the held-out lock reports them as stale and I did not re-run them. **What would change it:** a real server whose path handling differs from this model (for example one that is case sensitive and treats `/ADMIN/` as a different, allowed page): the rule would then over-block, which is the safe direction.
