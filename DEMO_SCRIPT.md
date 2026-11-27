# Two-minute demonstration video – script

Setup: start with a fresh `data/` folder, Wi-Fi off and the desktop app open (`scripts/start.sh --desktop`).
Log in as `admin`.

| Time | Screen | Action and narration |
|---|---|---|
| 0:00–0:10 | Login | "UniPlan AI: a genuine optimisation engine, not a chatbot. It runs offline, with no GPU." Show the Wi-Fi-off icon and the "Offline · 127.0.0.1" badge. |
| 0:10–0:25 | Academic Structure → **Intelligent import** | Drop `samples/enseignants.xlsx`. French headers are recognised automatically; the formula row is rejected. Click **Validate & save**. |
| 0:25–0:35 | Teachers / Rooms | Open a teacher: qualified modules, authorised levels, availability grid. Rooms: equipment, capacity, the 3-teacher office limit. |
| 0:35–1:05 | **AI Timetable Generator** | Leave the weights at their defaults and click **Generate**. Narrate the phases: teacher allocation (CP-SAT), greedy baseline, CP-SAT coverage phase, then the objective curve dropping toward its bound. Result: all sessions scheduled, 0 conflicts, 15/15 hard constraints, about −60% cost vs greedy. |
| 1:05–1:20 | Timetable calendar | Pick a group, then a teacher. Drag a session onto a busy slot: **rejected (H2)**. Click a session: valid alternatives ranked by Δobjective. Apply one: it is re-validated instantly. |
| 1:20–1:30 | Rooms → Occupancy map | Green/red/orange/grey building map. Filter by equipment. |
| 1:30–1:42 | Examination Planning | Generate: 46/46 exams, invigilators balanced, no collision. Export the PDF attendance sheet with signature columns. |
| 1:42–1:50 | Replacement Sessions | Teacher + module + group → ranked valid alternatives → confirm. The occupancy map updates live. |
| 1:50–1:56 | Ramadan Mode | Recalculate: 60-min slots, assignments preserved, validated. |
| 1:56–2:00 | Settings & Security | Integrity verified (SHA-256 + HMAC). Security audit score. "Measurable, explainable, offline." |

Backup plan: if generation is slow on the recording laptop, set the time limit to 15 s. The solver
returns its best solution found, and that solution is still validated.
