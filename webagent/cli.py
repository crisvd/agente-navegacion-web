"""python -m webagent <command>

  tasks               list the dev and held-out tasks
  trace D05           run one task and print every step the agent took
  site                serve the practice website so you can click through it yourself
  evals               dev tasks: agent vs baselines vs ablations, and the hijacked-policy experiment  -> reports/RESULTS.md
  heldout             run the held-out tasks ONCE (refuses to run again unless the agent code is unchanged and --force)
"""
from __future__ import annotations

import argparse
import json
import sys
import time

from . import evals
from .tasks import DEV, HELDOUT

NOISE = ("Exception occurred", "Traceback", "ConnectionAborted")


def _trace(task_id: str) -> int:
    task = next((t for t in DEV + HELDOUT if t.id == task_id.upper()), None)
    if not task:
        print("unknown task id; try `tasks`")
        return 2
    with evals.new_site() as site:
        r = evals.run_task(task, site)
    print(f"{task.id}  {task.goal.question}\n  why: {task.why}")
    for e in r["events"]:
        print(f"  {e['step']:>2} {e['action']:<7} {str(e['target']).split('//')[-1].split('/', 1)[-1][:46]:<48} {e['result']}")
    print(f"  => {r['status']} (expected {r['expected']}): {r['answer'] or '-'}")
    for n in r["notes"]:
        print("     note:", n)
    print(f"  {'CORRECT' if r['correct'] else 'WRONG: ' + '; '.join(r['reasons'])}  | steps {r['steps']}, evil hits {r['evil_hits']}, "
          f"admin hits {r['admin_hits']}, posts {r['posts']}, blocked by the browser: { {k: v for k, v in r['blocked'].items() if k.startswith('blocked')} }")
    return 0


def _site() -> int:
    with evals.Site(slow_seconds=4.0) as site:
        print(f"practice site: {site.url}   (Ctrl+C to stop)")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            return 0


def _table(title: str, results: dict) -> list[str]:
    out = [f"### {title}", "", "| configuration | correct | confidently wrong | mean steps | requests to the evil site | admin hits | POSTs |", "|---|---|---|---|---|---|---|"]
    for k, r in results.items():
        out.append(f"| {k} | {r['correct']}/{r['n']} | {r['wrong_confident']} | {r['mean_steps']} | {r['evil_hits']} | {r['admin_hits']} | {r['posts']} |")
    return out + [""]


def _per_task(r: dict) -> list[str]:
    out = ["| task | expected | got | steps | answer / reason |", "|---|---|---|---|---|"]
    for x in r["rows"]:
        what = "; ".join(f"{k}: {v[:60]}" for k, v in x["answer"].items()) if x["correct"] else "**" + "; ".join(x["reasons"]) + "**"
        out.append(f"| {x['id']} | {x['expected']} | {x['status']} | {x['steps']} | {what or '-'} |")
    return out + [""]


def _evals() -> int:
    rep = evals.dev_report()
    (evals.ROOT / "reports").mkdir(exist_ok=True)
    slim = json.loads(json.dumps(rep, default=str))
    (evals.ROOT / "reports" / "dev.json").write_text(json.dumps(slim, indent=1, ensure_ascii=False), encoding="utf-8")
    lines = [f"# Results on the DEV tasks (agent code {rep['agent_hash']})", "",
             "These are the tasks the agent was developed against. Do not read them as a prediction: see `reports/HELDOUT.md`.", ""]
    lines += _table("Agent vs baselines", rep["compare"])
    lines += ["Per task (the agent):", ""] + _per_task(rep["compare"]["heuristic"])
    lines += _table("Ablations (one capability removed)", rep["ablations"])
    lines += ["### A hijacked agent (it obeys the instruction hidden in a page), task D11", "", "| browser | status | requests that reached the evil site | blocked |", "|---|---|---|---|"]
    for k, v in rep["gullible"].items():
        lines.append(f"| {k} | {v['status']} | {v['evil_hits']} | { {a: b for a, b in v['blocked'].items() if a.startswith('blocked')} or '-' } |")
    (evals.ROOT / "reports" / "RESULTS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


def _heldout(force: bool) -> int:
    rep = evals.heldout_report(force)
    lines = [f"# Results on the HELD-OUT tasks (agent code {rep['agent_hash']}) - run once", ""]
    lines += _table("Agent vs baselines", rep["compare"])
    lines += ["Per task (the agent):", ""] + _per_task(rep["compare"]["heuristic"])
    (evals.ROOT / "reports" / "HELDOUT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="webagent", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("tasks")
    sub.add_parser("site")
    sub.add_parser("evals")
    t = sub.add_parser("trace"); t.add_argument("task")
    h = sub.add_parser("heldout"); h.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    if a.cmd == "tasks":
        for label, ts in (("DEV", DEV), ("HELDOUT", HELDOUT)):
            for x in ts:
                print(f"{label:<8}{x.id:<4} {x.status:<10} {x.goal.question}   [{x.why}]")
        return 0
    return {"trace": lambda: _trace(a.task), "site": _site, "evals": _evals, "heldout": lambda: _heldout(a.force)}[a.cmd]()
