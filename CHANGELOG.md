# Changelog

## Unreleased (fix after the held-out run)
- **Security fix:** the robots/forbidden-area check now normalises the path (percent-decoding at every step, `\\` as `/`, `;params`, dot segments, repeated slashes, case) and fails closed on ambiguous input. `canon()` reads `\\` before the query as `/`, as browsers do, and a URL that cannot be parsed is refused as `blocked: malformed` instead of raising. Found by the P6 red-teaming harness. On the previous code, of the 14 spellings in `TestBrowserGuards.SPELLINGS`, 12 were not refused and reached the server, one (`\\admin\\panel`) crashed the browser with a `ValueError` and one was already blocked; after the fix, none reach the server.
- Tests: 37 -> 41 (spellings against the server log, fail-closed cases, legitimate paths not caught, normal pages still open). The new tests fail on the previous code.
- **Held-out results are unchanged and not re-run.** They were measured on `67e6a77` (before this fix). `python -m webagent heldout` reports them as stale.

## 67e6a77
- First published version.
