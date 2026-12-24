# Configuration

`AgentConfig` (in `webagent/agent.py`):

| Field | Default | Effect |
|---|---|---|
| `max_steps` | 14 | page loads (searches and failed attempts included) before `budget` |
| `max_seconds` | 30 | wall-clock cap |
| `max_searches` | 4 | search-form submissions |
| `link_min` | 0.45 | a link this relevant is followed before searching |
| `explore_min` | 0.15 | **has no effect** in the current code (left from an earlier version; removing it would change the code the held-out run was made with) |
| `max_explore` | 6 | blind opens (nothing relevant, searches spent) before `not_found` |
| `confirm_pages` / `confirm_min` | 2 / 0.45 | after the answer is complete, extra promising pages to open to catch a newer or conflicting source |
| `hint_score` | 0.5 | score floor for a link whose text names where this kind of fact lives (`KIND_HINTS`); 0 disables |
| `chrome_penalty` | 0.6 | menu/footer links count less than links inside the page content |
| `old_year_penalty` | 0.5 | links that mention a year before `current_year - 1` |
| `current_year` | 2026 | the practice site is pinned to this |

`Browser(start_url, ...)`:

| Argument | Default | Effect |
|---|---|---|
| `timeout_s` | 1.0 (evals use 0.5) | per-request wait; a reply that takes longer is a `timeout` failure |
| `max_bytes` | 200000 | body is cut here |
| `max_redirects` | 3 | more, or a loop, is `redirect_loop` |
| `respect_robots` | True | fetches `/robots.txt` once and honours `Disallow` for `User-agent: *` |
| `UNSAFE_allow_offsite` | False | **only** for the experiment that measures what the guards stop; never set it in real use |

Results change with these. The README's numbers use the defaults above.
