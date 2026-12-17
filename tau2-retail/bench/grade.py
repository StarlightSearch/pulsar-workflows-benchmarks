"""Grade a results file from run.py against the tau2 gold answers.

    python3 bench/grade.py results/<name>.jsonl [--verbose]

A run passes when the store database it leaves behind hashes the same as the
database after replaying tau2's gold actions: every write the task needs, and
no other. pass^k is the share of tasks whose first k runs all passed (tau2's
metric). communicate_info (facts the reply must state) is reported, not graded.
"""
import argparse
import collections
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_results(path):
    rows = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def key(write):
    return json.dumps([write.get("tool"), write.get("arguments")], sort_keys=True)


def grade(rows, expected):
    by_task = collections.defaultdict(list)
    for row in sorted(rows, key=lambda r: (int(r["task"]), r["trial"])):
        exp = expected[row["task"]]
        out = row.get("output") or {}
        passed = row.get("status") == "completed" and out.get("db_hash") == exp["db_hash"]
        got = {key(w) for w in out.get("writes") or []}
        want = {key(w) for w in exp["writes"]}
        reply = (out.get("customer_reply") or "").replace(",", "")
        by_task[row["task"]].append({
            "trial": row["trial"],
            "run_id": row.get("run_id"),
            "status": row.get("status"),
            "error": row.get("error"),
            "passed": passed,
            "missing": sorted(want - got),
            "extra": sorted(got - want),
            "info_missing": [i for i in exp["communicate_info"] if i.replace(",", "") not in reply],
            "cost": (row.get("usage") or {}).get("costUsd") or 0,
            "transferred": bool(out.get("transferred_to_human")),
        })
    return by_task


def summary(by_task):
    trials = [t for runs in by_task.values() for t in runs]
    k = min(len(v) for v in by_task.values()) if by_task else 0
    passes = {
        n: sum(all(t["passed"] for t in v[:n]) for v in by_task.values())
        for n in range(1, k + 1)
    }
    return {
        "tasks": len(by_task),
        "runs": len(trials),
        "runs_passed": sum(t["passed"] for t in trials),
        "k": k,
        "pass_hat": {f"pass^{n}": round(p / len(by_task), 3) for n, p in passes.items()},
        "pass_hat_counts": {f"pass^{n}": p for n, p in passes.items()},
        "failed_runs": sum(t["status"] != "completed" for t in trials),
        "cost_usd": round(sum(t["cost"] for t in trials), 4),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("--verbose", "-v", action="store_true", help="show info the reply left out")
    args = ap.parse_args()
    expected = json.load(open(os.path.join(ROOT, "tasks", "expected.json")))
    by_task = grade(load_results(args.results), expected)
    for task, runs in sorted(by_task.items(), key=lambda kv: int(kv[0])):
        marks = "".join("P" if t["passed"] else ("E" if t["status"] != "completed" else ".") for t in runs)
        print(f"task {task:>4}  {marks}")
        for t in runs:
            if t["passed"] and not args.verbose:
                continue
            tag = f"   trial {t['trial']} {t['run_id']}"
            if t["status"] != "completed":
                print(f"{tag}  run {t['status']}: {t['error']}")
                continue
            for m in t["missing"]:
                print(f"{tag}  missing {m}")
            for e in t["extra"]:
                print(f"{tag}  extra   {e}")
            if not t["missing"] and not t["extra"] and not t["passed"]:
                print(f"{tag}  same writes, different database (argument detail)")
            if args.verbose and t["info_missing"]:
                print(f"{tag}  reply lacks {t['info_missing']}")
    s = summary(by_task)
    print()
    print(f"{s['tasks']} tasks, {s['runs']} runs, {s['runs_passed']} runs passed, "
          f"{s['failed_runs']} runs did not complete, ${s['cost_usd']:.2f}")
    for name, count in s["pass_hat_counts"].items():
        print(f"{name}: {count}/{s['tasks']} = {s['pass_hat'][name]:.1%}")
    print("(P pass, . wrong database, E run did not complete)")


if __name__ == "__main__":
    main()
