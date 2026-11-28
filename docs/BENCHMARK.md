# UniPlan AI – benchmark

Measured by `scripts/benchmark.py` on the synthetic department (17 groups, 37 teachers, 74 modules, 23 teaching rooms). Nothing in this file is estimated.

Environment: python=3.13.18, platform=Linux-6.18.44-fc-v880-x86_64-with-glibc2.39, cpus=4, ram_gb=15.7, workers=4, date=2026-11-28 15:12

| period | time_limit_s | status | scheduled | required | conflicts | hard_ok | objective | baseline_objective | improvement_pct | baseline_hard_ok | best_bound | room_utilisation_pct | cpsat_wall_s | pipeline_s | process_peak_rss_mb |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| odd | 10.0 | FEASIBLE | 170 | 170 | 0 | True | 474 | 1009 | 53.0 | True | 136.0 | 28.3 | 10.575 | 14.33 | 664.8 |
| odd | 30.0 | FEASIBLE | 170 | 170 | 0 | True | 370 | 1047 | 64.7 | True | 136.0 | 28.3 | 30.449 | 38.9 | 735.4 |
| even | 10.0 | FEASIBLE | 129 | 129 | 0 | True | 352 | 729 | 51.7 | True | 86.0 | 22.0 | 10.149 | 13.64 | 735.4 |
| even | 30.0 | FEASIBLE | 129 | 129 | 0 | True | 258 | 782 | 67.0 | True | 86.0 | 22.0 | 30.133 | 38.16 | 735.4 |

* `objective` / `baseline_objective`: weighted soft-constraint cost from the same independent evaluator (lower is better).
* `baseline`: first-fit greedy heuristic (most-constrained first).
* `best_bound`: CP-SAT lower bound on the soft objective; `pipeline_s` includes data loading, teacher allocation, baseline, validation and storage.
* `process_peak_rss_mb`: peak resident memory of the whole Python process (ru_maxrss).
