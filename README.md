# Pulsar Workflows benchmarks

Public benchmarks run against [Pulsar Workflows](https://workflows.pulsarbot.cloud), each ported so a workflow run can be graded the way the original benchmark grades it.

| Benchmark | What it measures | Status |
|---|---|---|
| [tau2-retail](tau2-retail/) | Customer support under a written policy, with 14 store tools: τ²-bench's retail domain, graded on the final database state | All 39 tickets run: Baseline 4 of 39, Baseline plus the confirmation rule 17 of 39, Pulsar Workflows 34 of 39 |

![tau2-retail: Baseline 4 of 39, Baseline plus confirmation rule 17 of 39, Pulsar Workflows 34 of 39](tau2-retail/results/chart.svg)

Each benchmark folder has its own README: how to run it, how it was adapted, and the results so far.

This repo is MIT licensed (see [LICENSE](LICENSE)). Third-party benchmark data keeps its own licence, in the benchmark's `data/` folder (τ²-bench is also MIT).
