"""Build tasks/expected.json: the gold answer for every tau2 retail task.

Replays each task's gold actions (from tau2's tasks.json) through the same
retail.py the workflow runs, on a fresh copy of the database, and records the
final database hash and the successful writes.

    python3 bench/expected.py

Gold calls that fail are reported. Most are deliberate (tau2's gold includes a
wrong-id lookup the agent is expected to recover from); a task whose gold WRITE
fails is marked "broken" and left out of the suite.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ["RETAIL_SEED"] = os.path.join(ROOT, "data", "db.json.gz")
sys.path.insert(0, os.path.join(ROOT, "workflow", "scripts"))
import retail  # noqa: E402


def main():
    tasks = json.load(open(os.path.join(ROOT, "data", "tau2_tasks.json")))
    split = json.load(open(os.path.join(ROOT, "data", "tau2_split_tasks.json")))
    test = set(split["test"])
    seed = retail.load_seed()
    seed_text = json.dumps(seed)
    expected = {}
    for task in tasks:
        store = retail.Store(json.loads(seed_text))
        writes, broken = [], False
        for action in task["evaluation_criteria"].get("actions") or []:
            ok, result = retail.call(store, action["name"], action["arguments"])
            is_write = action["name"] in retail.WRITE_TOOLS
            if not ok:
                print(f"task {task['id']}: gold {action['name']} failed: {result}")
                broken = broken or is_write
            elif is_write:
                writes.append({"tool": action["name"], "arguments": action["arguments"]})
        expected[task["id"]] = {
            "split": "test" if task["id"] in test else "train",
            "db_hash": retail.db_hash(store.db),
            "writes": writes,
            "communicate_info": task["evaluation_criteria"].get("communicate_info") or [],
            "broken": broken,
        }
    out = os.path.join(ROOT, "tasks", "expected.json")
    with open(out, "w") as f:
        json.dump(expected, f, indent=1, sort_keys=True)
        f.write("\n")
    broken = sorted((k for k, v in expected.items() if v["broken"]), key=int)
    print(f"{len(expected)} tasks, initial hash {retail.db_hash(seed)}")
    print(f"broken (gold write fails, excluded): {', '.join(broken) or 'none'}")


if __name__ == "__main__":
    main()
