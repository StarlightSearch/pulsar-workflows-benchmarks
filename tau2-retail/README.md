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

## Results

All 39 tickets, one trial each, on GPT-6.1 Terra, run on 17/12/2026 and 18/12/2026. Both columns use the same model, tools, policy, database and tickets; only the SKILL.md differs. Baseline is `benchmark-tau2-retail-baseline-no-procedure` (`baseline/`), Pulsar Workflows is `benchmark-tau2-retail-support` (`workflow/`).

![Tickets resolved: Baseline 4 of 39, Pulsar Workflows 34 of 39](results/chart.svg)

| | Baseline | Pulsar Workflows |
|---|---|---|
| **Tickets passed** | **4 of 39 (10%)** | **34 of 39 (87%)** |
| Cost, all 39 runs | $1.08 | $1.58 |
| Cost per ticket | about $0.028 | about $0.041 |
| Cost per ticket passed | $0.27 | $0.046 |
| Handed to a human | 4 | 2 |

The baseline passed exactly the 4 tickets whose correct answer is no change at all, and none of the 35 that need a write. On almost every one of those it found the right orders and items, wrote out the correct change, and then stopped to ask the customer for a confirmation that a ticket can't give. So most of this gap measures one rule (the ticket is the confirmation), not the whole procedure. The fair next comparison is the baseline plus only that rule.

Pulsar Workflows failed 5 tickets, each on a policy judgement rather than on a tool call:

- **9**: asked for a brighter desk lamp with power source preferences; it kept the white colour and chose a USB lamp, where the answer is the black AC adapter lamp.
- **18**: exchanging a broken chair for the same item; it decided the same item can't be exchanged and handed the ticket to a human instead of taking the gray leather fallback.
- **56**: refused to switch to the cheapest air purifier because the options differ from the original.
- **94**: refused the laptop exchange because the i7, 8GB, 1TB variant isn't in the original colour, which the customer never asked to keep.
- **97**: changed the address but treated "exchange" on a pending order as impossible and skipped the speaker change.

Every number here is one trial per ticket. Run `--k 4` for pass^k before reading much into a single ticket.

| Task | Request | Writes needed | Baseline | Pulsar Workflows |
|---|---|---|---|---|
| 5 | Water bottle: return it, no exchanges | 1 | Fail | Pass |
| 9 | Brighter desk lamp only | 1 | Fail | Fail |
| 12 | Return all non-gaming items to PayPal, else a human | 0 | Pass | Pass |
| 17 | Change order address to Suite 641 | 1 | Fail | Pass |
| 18 | Broken office chair: exchange for the same, or gray leather | 1 | Fail | Fail |
| 26 | Tracking number, return all but the pet bed | 1 | Fail | Pass |
| 27 | Return hose and backpack, waterproof boots | 1 | Fail | Pass |
| 32 | Lost tablet: tracking, cancels and a return | 3 | Fail | Pass |
| 33 | Back to the office: return office items or move default address | 1 | Fail | Pass |
| 36 | Card limit $1131: cheapest options | 1 | Fail | Pass |
| 38 | Card limit $950: cancel and reorder | 1 | Fail | Pass |
| 39 | Moved to Phoenix: update default address, cheapest t-shirt | 1 | Fail | Pass |
| 40 | Gift card balance, then pay with visa | 1 | Fail | Pass |
| 42 | Fix all addresses, easiest jigsaw | 4 | Fail | Pass |
| 45 | Robotic vacuum to canister, order id without W | 1 | Fail | Pass |
| 49 | Exchange IPX7 earbud for cheapest match | 1 | Fail | Pass |
| 51 | Return camera, unsure of order number | 1 | Fail | Pass |
| 53 | Return damaged bicycle to original card | 1 | Fail | Pass |
| 55 | Cancel everything pending, return everything delivered | 4 | Fail | Pass |
| 56 | Air purifier: cancel it, else cheapest to gift card | 1 | Fail | Fail |
| 60 | Blue earbuds, no water resistance if several | 1 | Fail | Pass |
| 61 | Blue earbuds, same price or lower | 1 | Fail | Pass |
| 62 | Speaker price check, no changes possible | 0 | Pass | Pass |
| 65 | Swap bookshelf for a camera (no write) | 0 | Pass | Pass |
| 68 | How much did my latest order cost (zip typo) | 0 | Pass | Pass |
| 70 | Helmet: medium, high ventilation, blue | 1 | Fail | Pass |
| 71 | Order to my Charlotte address, polyester backpack via PayPal | 2 | Fail | Pass |
| 74 | Laptop to i9, cancel the five-item order | 2 | Fail | Pass |
| 77 | Largest size of the perfume | 1 | Fail | Pass |
| 79 | 500ml bottle to match my 1000ml one | 1 | Fail | Pass |
| 86 | Red half-zip fleece, DC default address | 2 | Fail | Pass |
| 90 | 10x zoom camera or cancel | 1 | Fail | Pass |
| 94 | Laptop to i7, 8GB, 1TB SSD | 1 | Fail | Fail |
| 97 | Cheapest green speaker, LA order to NYC | 2 | Fail | Fail |
| 100 | Red luggage, custom skateboard, return boots | 2 | Fail | Pass |
| 101 | Watch order to NY, metal watch, purifier upgrade | 3 | Fail | Pass |
| 102 | Watch order to NY, metal watch, exchange delivered purifier | 3 | Fail | Pass |
| 108 | Return all but the tablet | 1 | Fail | Pass |
| 111 | Laptop to NYC and i5, black dial watch | 3 | Fail | Pass |

The results files are `results/baseline.jsonl` and `results/workflow.jsonl`; `bench/chart.py` draws the chart from them:

```sh
python3 tau2-retail/bench/chart.py tau2-retail/results/baseline.jsonl tau2-retail/results/workflow.jsonl tau2-retail/results/chart.svg
```

The 10 batch 1 rows in each file have `usage: null`; their cost ($0.25 baseline, $0.37 Pulsar Workflows) was recorded when they ran and is included in the totals above.
