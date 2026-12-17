# τ²-bench retail, as a Pulsar Workflows benchmark

This benchmark runs the retail domain of [τ²-bench](https://github.com/sierra-research/tau2-bench) (Sierra Research, MIT) against a Pulsar workflow and grades the result the way τ² does: by the state the store database is left in.

Each task is a customer support ticket. The agent has the store's policy, 14 store tools and a database of 500 users, 1000 orders and 50 products. To pass, it has to make every change the task needs (cancel, modify, return, exchange, change an address) with the right arguments, and no other change. A reply that reads well but leaves the wrong database fails.

## What's here

| Path | What |
|---|---|
| `workflow/` | The workflow under test: `SKILL.md` (the procedure), `scripts/retail.py` (the store tools), `references/policy.md` (τ²'s policy, verbatim) and `references/tools.md`. |
| `baseline/SKILL.md` | A minimal SKILL.md for comparison. It uses the same scripts and references, but only tells the agent to follow the policy. |
| `tasks/tickets.json` | One ticket for each of the 39 test-split tasks that can be graded. |
| `tasks/expected.json` | The gold answer for all 114 tasks: the database hash and writes after replaying τ²'s gold actions. Built by `bench/expected.py`. |
| `data/` | τ²'s retail `db.json` (gzipped, byte-identical to upstream), `tasks.json`, `split_tasks.json` and its licence. |
| `bench/run.py` | Runs the tickets against any workflow through the Workflows API, k trials each, and resumes if interrupted. |
| `bench/grade.py` | pass^1 to pass^k, and the missing and extra writes for each failure. |
| `results/` | Results files, one JSON object per run. |

## Run it

The runner uses only Python's standard library and calls the [Workflows API](https://workflows.pulsarbot.cloud). It needs a project API key (`pk_live_...`) for the project the workflow is in. A project admin can create one on the project's Keys page.

```bash
export PULSAR_WORKFLOWS_API_KEY=pk_live_...
```

```bash
python3 tau2-retail/bench/run.py --workflow benchmark-tau2-retail-support --k 4 --out tau2-retail/results/workflow-k4.jsonl
```

```bash
python3 tau2-retail/bench/grade.py tau2-retail/results/workflow-k4.jsonl
```

- `--tasks 17,40` runs only some tasks, and `--dry-run` lists what would start.
- Each create sends an idempotency key made of the workflow, `--label`, the task and the trial. Running the same command again skips finished runs and never starts a duplicate. To repeat trials on purpose, use a new `--label` and a new `--out`.
- Runs go 8 at a time (`--concurrency`, at most 20). A run that ends with `interrupted`, `stopped_unexpectedly` or `sandbox_unavailable` is retried once.
- Cost on GPT-6.1 Terra: about $0.04 per run with the workflow and $0.025 with the baseline. A full pass^4 of the workflow (156 runs) costs about $6.

To test a changed procedure, copy `workflow/` into a new Pulsar workflow (with the Pulsar Workflows MCP tools or in the app), change its SKILL.md, and run the bench against its slug.

## How τ² was adapted to a single ticket

τ² is a conversation: a simulated customer, played by an LLM, chats with the agent and answers its questions. A Pulsar run gets one input and nobody to ask, so this benchmark changes three things:

1. **Each scenario becomes one ticket.** The ticket is the customer's first message, carrying everything the simulated customer would reveal during the chat (identity, the request, preferences, conditions). The tickets were written by hand from τ²'s `user_scenario`. `adaptation` in tickets.json is `direct` for most of them, and `final_intent` for 4 scenarios (5, 9, 18, 71) where the customer changes their mind mid-chat. Those tickets state only the final request.
2. **The ticket counts as the customer's confirmation.** τ²'s policy asks for an explicit "yes" before every write. A one-shot run never gets one, so the workflow's SKILL.md says the ticket is that "yes" for exactly what it asks. The baseline does not say this, which is the main reason it scores low (see below).
3. **Only the database is graded.** τ² also checks `communicate_info` (facts the reply must state). `grade.py -v` reports these but does not grade them.

The single-ticket form is easier than real τ²: the agent never has to ask the right question or cope with a customer who changes course. A score here is not a τ² leaderboard score.

Task 64 is left out because its gold write fails in upstream τ² as well. Task 105 has the same problem, but it is in the train split, so it was never part of the suite.

The tool script is a pure-Python port of τ²'s retail tools. It keeps upstream's behaviour, including the quirk in `modify_pending_order_items` where every modified item takes the last new item's price and options. That keeps gold hashes identical to a replay through τ²'s own code.

## Results so far

Batch 1 covers 10 tickets, one trial each, on GPT-6.1 Terra, run on 17/12/2026. Both columns use the same model, tools, policy, database and tickets; only the SKILL.md differs. Baseline is `benchmark-tau2-retail-baseline-no-procedure` (`baseline/`), Pulsar Workflows is `benchmark-tau2-retail-support` (`workflow/`).

| | Baseline | Pulsar Workflows |
|---|---|---|
| **Tickets passed** | **1 of 10 (10%)** | **10 of 10 (100%)** |
| Cost, all 10 runs | $0.25 | $0.37 |
| Cost per ticket | about $0.025 | about $0.037 |
| Cost per ticket passed | $0.25 | $0.037 |
| Time per run | about 21 s | about 28 s |

| Task | Request | Baseline | Pulsar Workflows |
|---|---|---|---|
| 17 | Change order address | Fail | Pass |
| 40 | Gift card balance, then pay with Visa | Fail | Pass |
| 49 | Exchange earbud for cheapest match | Fail | Pass |
| 53 | Return damaged bicycle | Fail | Pass |
| 61 | Blue earbuds, same price or lower | Fail | Pass |
| 65 | Swap bookshelf for camera (correct answer: no change) | Pass | Pass |
| 77 | Largest perfume size | Fail | Pass |
| 86 | Red fleece, new default address | Fail | Pass |
| 90 | 10x zoom camera or cancel | Fail | Pass |
| 108 | Return all but the tablet | Fail | Pass |

On 9 of the 10 tickets, the baseline found the correct action and then made no change, because it waited for a confirmation that a ticket can't give. So this gap measures mostly one rule (the ticket is the confirmation), not the whole procedure. The fair next comparison is the baseline plus only that rule.

The other 29 tickets have not been run yet. The results files are `results/workflow-batch1.jsonl` and `results/baseline-batch1.jsonl`.
