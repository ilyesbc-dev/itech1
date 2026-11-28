# UniPlan AI – optimisation model

UniPlan AI is a **constraint-programming optimiser**, not a chatbot. Every timetable is computed by
Google OR-Tools **CP-SAT** from the records in the local SQLite database, then re-checked by an
independent verifier.

## Pipeline (`backend/app/optimizer/engine.py`)

1. **Problem building** (`problem.py`) – database records → plain data. Each *teaching unit* is
   `n` weekly sessions of one type of one module for one audience: a whole section for COURSE/ONLINE,
   a single group for TD/TP. Candidate teachers (qualified for the module **and** session type, authorised
   for the level) and candidate rooms (type, capacity ≥ audience, equipment ⊇ required, in service,
   department pool or shared) are pre-computed. Teacher/room unavailability and weekly reservations are
   converted to blocked time indices by interval overlap, so they survive slot reconfiguration (Ramadan).
2. **Stage 1 – teacher allocation (CP-SAT)** (`teacher_assignment.py`): `a[u,k] ∈ {0,1}`, one teacher
   per unit (all occurrences of a unit share the teacher). Hard: weekly capacity, available slots,
   maximum TD/TP groups. Objective: workload balance relative to capacity, fewer distinct modules per
   teacher, lecturer-also-teaches-TD continuity. Uncoverable units are reported with a reason.
3. **Pre-solve feasibility analysis** (`diagnostics.py`): pigeonhole bounds per group, teacher and room
   type; missing rooms/qualifications are explained with suggestions before any search.
4. **Greedy baseline** (`baseline.py`): first-fit, most-constrained-first. Used as a benchmark and a
   warm-start hint.
5. **Stage 2 – timetable optimisation (CP-SAT)** (`timetable_solver.py`), detailed below.
6. **Independent validation** (`evaluate.py`): hard constraints H1–H15 and every soft term are
   recomputed from first principles. The same evaluator scores the baseline, which keeps the comparison fair.
7. **Explanation**: each unscheduled session gets the reason that blocks it at every time slot, and
   counterfactual re-solves (relaxing one constraint family at a time) show which family causes the
   infeasibility. Relaxed solutions are never stored.

## Stage 2 model

Decision variables: `x[s,t,r] ∈ {0,1}`, where session `s` is placed at time `t = day·S + slot` in room
`r`. Online sessions have no room dimension. Variables are only created for times when the assigned
teacher is available, and for rooms that are compatible and free.

Hard constraints (never traded against soft ones):

| Code | Constraint | Encoding |
|---|---|---|
| H11 | weekly requirements | `Σ_{t,r} x[s,t,r] + miss[s] = 1` (strict mode: `= 1`) |
| H3 | room no-overlap | `AtMostOne(x[·,t,r])` |
| H2/H12 | group no-overlap (all session types) | `G[g,t] = Σ x` with `G` Boolean |
| H1 | teacher no-overlap | `T[k,t] = Σ x` with `T` Boolean |
| H9 | exactly 5 study days, 1 rest day | `study[g,d] = max_s G[g,(d,s)]`, `Σ_d study = 5`; fixed rest day removes that day's variables |
| – | max sessions/day | `Σ_s G[g,(d,s)] ≤ max` |
| H4–H8, H10, H13, H14 | capacity, qualification, level, room type/equipment, Friday, hours, availability, resource pool | domain filtering, then verified by the validator |

Soft objective (configurable integer weights `w`):
student gaps and teacher gaps (an idle slot `j` with sessions before and after it: `gap ≥ pre_j + suf_j − occ_j − 1`),
daily overload above `⌈demand/5⌉`, runs longer than `L` consecutive sessions, heavy days, extra rooms per group-day,
empty seats (best fit), early/late slots, teacher "avoid" periods, studying on the preferred rest day,
and changes against a reference timetable (stability, used by Ramadan mode).

**Lexicographic solve.** Phase 1 minimises `Σ miss` and stops as soon as every session is placed (zero
missing is provably optimal). Phase 2 adds `Σ miss ≤ best` and minimises the weighted soft objective,
warm-started from the phase-1 solution. The reported lower bound is therefore a real bound on the soft
objective. Light presolve (`max_presolve_iterations=1`, `cp_model_probing_level=0`) was measured to reach
full coverage about 3× faster on the demo instance.

## Other optimisers

* **Examinations** (`exam_solver.py`): stage A uses `y[e,p]` for exam × period and `z[e,p,r]` for room use, with
  seats ≥ students, one exam per room-period, group no-overlap, and a maximum number of exams per day. It
  minimises back-to-back days, rooms used and empty seats. Stage B assigns invigilators `v[j,k]`, with
  exactly n per room, one room per period, availability and a daily limit, and minimises the maximum load
  and its deviation, preferring the module's own teachers. Seating is alphabetical, group by group.
* **Replacements** (`replacement.py`): an exhaustive search over date × start × room against the dated
  occupancy (weekly timetable, other replacements, reservations, unavailability), ranked by an explicit
  and explainable suitability score.
* **Manual corrections** (`alternatives.py`): every candidate move is validated against the whole
  timetable. A change that would add a hard-constraint violation is rejected with HTTP 409.
