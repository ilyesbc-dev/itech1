# UniPlan AI – benchmark

Measured by `scripts/benchmark.py` on the synthetic department (17 groups, 37 teachers, 74 modules, 23 teaching rooms). Nothing in this file is estimated.

Environment: python=3.13.18, platform=Linux-6.18.44-fc-v880-x86_64-with-glibc2.39, cpus=4, ram_gb=15.7, workers=4, date=2026-11-27 22:25

| period | time_limit_s | status | scheduled | required | conflicts | hard_ok | objective | baseline_objective | improvement_pct | baseline_hard_ok | best_bound | room_utilisation_pct | cpsat_wall_s | pipeline_s | process_peak_rss_mb |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| odd | 10.0 | FEASIBLE | 163 | 163 | 0 | True | 568 | 926 | 38.7 | True | 124.0 | 27.3 | 10.196 | 14.32 | 628.8 |
| odd | 30.0 | FEASIBLE | 163 | 163 | 0 | True | 333 | 913 | 63.5 | True | 124.0 | 27.3 | 30.209 | 38.63 | 715.9 |
| odd | 60.0 | FEASIBLE | 163 | 163 | 0 | True | 285 | 933 | 69.5 | True | 124.0 | 27.3 | 60.213 | 76.36 | 810.0 |
| even | 10.0 | FEASIBLE | 121 | 121 | 0 | True | 251 | 687 | 63.5 | True | 72.0 | 20.8 | 10.167 | 14.07 | 810.0 |
| even | 30.0 | FEASIBLE | 121 | 121 | 0 | True | 243 | 632 | 61.6 | False | 72.0 | 20.8 | 30.159 | 38.37 | 810.0 |
| even | 60.0 | FEASIBLE | 121 | 121 | 0 | True | 205 | 686 | 70.1 | True | 72.0 | 20.8 | 60.146 | 76.15 | 810.0 |

* `objective` / `baseline_objective`: weighted soft-constraint cost from the same independent evaluator (lower is better).
* `baseline`: first-fit greedy heuristic (most-constrained first).
* `best_bound`: CP-SAT lower bound on the soft objective; `pipeline_s` includes data loading, teacher allocation, baseline, validation and storage.
* `process_peak_rss_mb`: peak resident memory of the whole Python process (ru_maxrss).
