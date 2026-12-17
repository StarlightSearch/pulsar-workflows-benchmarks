"""Run the tau2 retail tickets against a Pulsar workflow through the Workflows API.

    export PULSAR_WORKFLOWS_API_KEY=pk_live_...   # a key of the workflow's project
    python3 bench/run.py --workflow <slug> --k 4 --out results/<name>.jsonl
    python3 bench/grade.py results/<name>.jsonl

Each ticket is sent as the run's input text with data/db.json.gz attached. One
line per finished run is appended to --out, so an interrupted run picks up
where it stopped: (task, trial) pairs already in the file are skipped. Run the
same command again to finish, or with a higher --k to add trials.

Standard library only. Every create carries an idempotency key built from the
workflow, the label, the task and the trial, so a retried create never starts a
second run; pass a new --label to run the same trials again on purpose.
"""
import argparse
import base64
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.environ.get("PULSAR_WORKFLOWS_BASE_URL", "https://workflows.pulsarbot.cloud").rstrip("/")
FINAL = {"completed", "failed", "cancelled", "incomplete"}
RETRY_RUN_CODES = {"interrupted", "stopped_unexpectedly", "sandbox_unavailable"}
write_lock = threading.Lock()


class ApiError(Exception):
    def __init__(self, status, code, message, retry_after=None):
        super().__init__(f"{status} {code}: {message}")
        self.status, self.code, self.retry_after = status, code, retry_after


def api(method, path, key, body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{BASE}/api/v1{path}", data=data, method=method)
    req.add_header("Authorization", f"Bearer {key}")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    for name, value in (headers or {}).items():
        req.add_header(name, value)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            retry = resp.headers.get("Retry-After")
            return json.loads(resp.read()), float(retry) if retry else None
    except urllib.error.HTTPError as e:
        retry = e.headers.get("Retry-After")
        try:
            err = json.loads(e.read()).get("error", {})
        except Exception:
            err = {}
        raise ApiError(e.code, err.get("code", "http_error"), err.get("message", ""),
                       float(retry) if retry else None) from None


def call(method, path, key, body=None, headers=None, attempts=8):
    """api() with retries on network errors, 429 (not usage_limit) and 5xx."""
    for attempt in range(attempts):
        try:
            return api(method, path, key, body, headers)
        except ApiError as e:
            if e.code == "usage_limit" or not (e.status == 429 or e.status >= 500):
                raise
            wait = e.retry_after or min(60, 5 * 2 ** attempt)
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            wait = min(60, 5 * 2 ** attempt)
        if attempt == attempts - 1:
            raise
        time.sleep(min(wait, 120))


def run_one(ticket, trial, args, key, db_b64, attempt_tag=""):
    body = {
        "workflow": args.workflow,
        "input": [{"role": "user", "content": [
            {"type": "input_text", "text": ticket["ticket"]},
            {"type": "input_file", "filename": "db.json.gz", "file_data": db_b64},
        ]}],
        "metadata": {"benchmark": "tau2-retail", "task": ticket["task"],
                     "trial": str(trial), "label": args.label},
    }
    idem = f"tau2-retail:{args.workflow}:{args.label}:{ticket['task']}:{trial}{attempt_tag}"
    run, _ = call("POST", "/runs", key, body, {"Idempotency-Key": idem})
    deadline = time.time() + args.timeout
    while run["status"] not in FINAL:
        if time.time() > deadline:
            return {"status": "timeout", "run_id": run["id"], "error": {"code": "wait_timeout"}}
        run, retry = call("GET", f"/runs/{run['id']}", key)
        if run["status"] not in FINAL:
            time.sleep(retry or 5)
    return run


def record(ticket, trial, args, key, db_b64):
    run = run_one(ticket, trial, args, key, db_b64)
    if run.get("status") == "failed" and (run.get("error") or {}).get("code") in RETRY_RUN_CODES:
        run = run_one(ticket, trial, args, key, db_b64, attempt_tag=":retry")
    row = {
        "task": ticket["task"],
        "trial": trial,
        "workflow": args.workflow,
        "label": args.label,
        "run_id": run.get("id") or run.get("run_id"),
        "status": run.get("status"),
        "error": run.get("error"),
        "output": run.get("output"),
        "assumptions": run.get("assumptions"),
        "usage": run.get("usage"),
        "model": run.get("model"),
        "started_at": run.get("started_at"),
        "completed_at": run.get("completed_at"),
    }
    with write_lock, open(args.out, "a") as f:
        f.write(json.dumps(row) + "\n")
    return row


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--workflow", required=True, help="the workflow's API slug")
    ap.add_argument("--out", required=True, help="results file (JSON lines), appended to")
    ap.add_argument("--k", type=int, default=1, help="trials per task (default 1)")
    ap.add_argument("--tasks", default="all", help="comma-separated task ids, or all (default)")
    ap.add_argument("--label", default="v1", help="part of the idempotency key; change it to rerun")
    ap.add_argument("--concurrency", type=int, default=8, help="runs in flight (queue limit is 20 per key)")
    ap.add_argument("--timeout", type=int, default=900, help="seconds to wait for one run")
    ap.add_argument("--dry-run", action="store_true", help="list what would run and stop")
    args = ap.parse_args()

    tickets = json.load(open(os.path.join(ROOT, "tasks", "tickets.json")))
    if args.tasks != "all":
        wanted = set(args.tasks.split(","))
        unknown = wanted - {t["task"] for t in tickets}
        if unknown:
            sys.exit(f"no ticket for task(s) {', '.join(sorted(unknown))}")
        tickets = [t for t in tickets if t["task"] in wanted]

    done = set()
    if os.path.exists(args.out):
        with open(args.out) as f:
            for line in f:
                if line.strip():
                    r = json.loads(line)
                    if r.get("workflow") == args.workflow:
                        done.add((r["task"], r["trial"]))
    jobs = [(t, n) for n in range(1, args.k + 1) for t in tickets if (t["task"], n) not in done]
    print(f"{len(jobs)} runs to start ({len(done)} already in {args.out}), workflow {args.workflow}")
    if args.dry_run or not jobs:
        return
    key = os.environ.get("PULSAR_WORKFLOWS_API_KEY")
    if not key:
        sys.exit("set PULSAR_WORKFLOWS_API_KEY to a key of the workflow's project")
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(os.path.join(ROOT, "data", "db.json.gz"), "rb") as f:
        db_b64 = base64.b64encode(f.read()).decode()

    expected = json.load(open(os.path.join(ROOT, "tasks", "expected.json")))
    passed = finished = 0
    with ThreadPoolExecutor(max_workers=min(args.concurrency, 20)) as pool:
        futures = {pool.submit(record, t, n, args, key, db_b64): (t["task"], n) for t, n in jobs}
        for fut in as_completed(futures):
            task, trial = futures[fut]
            finished += 1
            try:
                row = fut.result()
            except ApiError as e:
                print(f"[{finished}/{len(jobs)}] task {task} trial {trial}: {e}")
                if e.code == "usage_limit":
                    print("monthly spend cap reached; stopping")
                    pool.shutdown(cancel_futures=True)
                    break
                continue
            ok = (row["output"] or {}).get("db_hash") == expected[task]["db_hash"]
            passed += ok
            cost = (row.get("usage") or {}).get("costUsd")
            print(f"[{finished}/{len(jobs)}] task {task} trial {trial}: "
                  f"{'PASS' if ok else 'FAIL'} {row['status']} {row['run_id']}"
                  + (f" ${cost:.3f}" if cost else ""))
    print(f"{passed}/{finished} passed this session; grade with: python3 bench/grade.py {args.out}")


if __name__ == "__main__":
    main()
