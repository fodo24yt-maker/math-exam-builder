# Simulations: how the three skills behave with real material

Before release, the three skills were run end to end on a real course: **Cálculo Diferencial e Integral en Varias Variables (CDIVV), FING-UdelaR, 2nd parcial**. Each run was done by a fresh agent ("cold": it only had the skill and the student's folder, not this conversation). The full runs, with the course's PDFs and every generated file, stay out of the repository; this page summarizes what happened, what failed and what was changed. No exam statement from the course is reproduced here.

## visionary: more or less material

| Run | Material | Context read | Result | Problem found → change |
|---|---|---|---|---|
| V1 | 10 past 2nd parciales, 4 prácticos, 175-page notes | ~20k tokens (full text ~198k; no page read as image) | 10 sittings, 3 hold-outs. Blind backtest Brier 0.225 vs 0.220 for the base rate | `extract_text.py` (inventory, statements only, outline of the notes) written for this. The script reported **high** confidence although the backtest did not beat the base rate → confidence is now capped at medium and the report says so. Tuned parameters were used with only one hold-out → tuned parameters only with ≥ 2 hold-outs and when walk-forward is not worse than blind |
| V2 | 5 past exams + prácticos | ~14k | 1 hold-out, same core items as V1, more tier 1 items | Uses default parameters and tells the student the backtest rests on one exam |
| V3 | 2 past exams | ~4k | No backtest, every item low confidence | Noise in tier 1–2 (topics asked once). SKILL now says: no `core` from "2 of 2", list merge decisions |
| V4 | Nothing: "CDIVV at FING, look it up" | ~45k (web pages) | Found the course page with guest access (public): 12 sittings, prácticos, program, notes | A file named like a book was a student list with personal data → SKILL: check first pages, delete such files at once and tell the student, never download grade lists. The page showed this term's 2nd parcial had already taken place → SKILL: check the exam date against the course page |

The core items were the same in all four runs: chain rule with compositions, differentiability of a piecewise function at the origin, limit/continuity at a point, Taylor polynomial, double/triple integrals (polar coordinates, change of order). Lessons are in `skills/visionary/references/reading-strategy.md` and `examples.md`.

### Blind test against a real exam

To check the predictions against reality, the 2025 1st-semester 2nd parcial was hidden and three fresh agents predicted it as if it were 2025-06-20: with everything else (B1), without the notes (B2) and with nothing but the web (B3, told not to use anything dated after the cutoff; its downloads were checked: all 2024 or earlier). The real exam had 9 exercises over 60 points: topology, tangent plane, differentiability at the origin, chain rule, polar integral (5 points each), a short proof (6), a limit (4), a gradient from directional derivatives (10) and a change of the order of integration (15).

| Run | Material | Real points covered by tier 1–2 items | Tier 1 items that appeared | Brier on this exam (model vs base rate) | Context |
|---|---|---|---|---|---|
| B1 | 9 past exams, 4 prácticos, notes | 49/60 (82%) | 4 of 5 | 0.118 vs 0.126 | ~35k material, ~90k total |
| B2 | 9 past exams, 4 prácticos | 39/60 (65%) | 3 of 3 | 0.137 vs 0.153 | ~20k material, ~75k total |
| B3 | nothing: found the program, units and 11 past exams on the course page (guest access) | 54/60 (90%) | 3 of 5 | 0.167 vs 0.166 | ~80k total |

- Every run put the chain rule, the limit at a point and differentiability at the origin at the top, and all three were on the exam.
- B3, with no files at all, did best: the course page had two more past exams than the student's folder (2018 and 2024). B3 got the units from the program and from the headers of past 1st parciales, because the live course pages were already the next year's edition.
- No run predicted the 6-point proof. It is exercise 6a of a práctico ("Probar que si lím f = 0 y g es acotada…"), and the skill only built proof items from the theorems of the notes → reading-strategy now finds "Probar/Demostrar que…" exercises in the prácticos and adds them as proof candidates.
- The blueprint ("most probable exam") left tier 1 items out and filled the proof slot with a 0.13 proof: it matched slots by printed question number only → it now picks the most probable items first (one proof per proof slot) and places them by section, and `--blueprint-sitting` copies the format of a same-semester exam.
- B2's backtest tied the base rate (+0.002) and the confidence cap didn't fire; a 0.002 Brier tie also selected tuned parameters → ties now count as ties (margins 0.01 and 0.002). Rotation wording appeared with the rotation weight at 0, and an unquoted comma in a CSV crashed `validate` → both fixed.

## plan-maker: the student's situation

Each of the four analyses was planned for 9 students: little time (4 days, 3 h/day) or a lot (3 weeks), high level (3) or low level (1, proofs 0), needing 30% (just pass) or 80% (exempt), plus one with unknown levels (`--diagnostic`). The checks: minutes never exceed availability, tier 1 starts first, no in-scope item disappears, the mock is not on the last day, the score needed is compared with what the plan can buy.

| Situation | What the plan does (V1 analysis) |
|---|---|
| Little time, high level, needs little | Already clears it (~80% expected): goal `pass`, all polish and one practice exam |
| Little time, high level, needs a lot | Goal `top`; expected ~84% with this plan vs 90% at targets: warns it is tight |
| Little time, low level, needs a lot | Expected ~28% with this plan vs 80% needed: warns honestly that time is the bottleneck, says how many hours are missing; tier 3 and low items are skimmed in grouped light reviews so tier 1 keeps the time |
| A lot of time, low level, needs little | Learn → practice → interleave, three practice exams, ~53% expected (need 30%) |
| A lot of time, low level, needs a lot | Same structure with goal `top`; ~54% expected vs 80%: tight warning with the hours needed |
| Unknown levels | Opens with a diagnostic practice exam, asks to rebuild after grading |

All 36 runs pass the checks. A conversational run (a cold agent talking to a scripted student with 9 days, 60 h, needing 40 of 60 points) found defects that were fixed: the mock fell on day 3 of 9 (now a variety test with a warning when no later day has room), drills came before the technique session, low items got 20-minute reviews that ate a short plan (now grouped per topic), exam reviews were lost when the next day was full, and several Spanish texts were missing. The session log / errors contract with teacher-math (`session-contract.md`, `study-methods.md`) was written and implemented in this phase.

## teacher-math

The plan from the conversational run (9 days, needs 67%) was followed through the loop **generate → take → grade → replan → generate again**, each step by a fresh agent with only the skill. Every answer was checked two ways: solved again without looking at the agent's solution, and checked numerically (finite differences for derivatives and differentiability, probes along lines and curves for limits, Simpson and Monte Carlo for double and triple integrals).

| Step | What happened | Problem found → change |
|---|---|---|
| Generate T01 (`variety`, difficulty −1) | 5 multiple choice + 3 written, 60 points, the real exam's format (answer grid, −1 per wrong choice, trig table). 9/9 answers correct. ~40k tokens: PDFs read as text, the 175-page notes never opened | The template's labels were English only and had no answer grid or A)–D) letters → template translated labels, `mc-grid`, `options upper`. No place for the wrong-answer penalty or for labels like "1a" → `grading_rules` and `label` in the schema. The skill didn't say how to read PDFs cheaply → it now points to visionary's `extract_text.py` |
| Grade T01 (answers with 7 planted mistakes) | Found all 7, the two conceptual ones with `cause: concept`; 26.5/60. Noticed the student had the review date wrong and said so | `graded` date, negative mc points, blank answers and the exam row's log date were undefined → defined in `history-schema.md` and Grade mode |
| Replan with `history.json` + `session_log.csv` | The 7 mistakes became `errors.csv` rows mapped to the right items, with `weak_points` sessions in the first days | The unreviewed exam's review vanished from the new plan → plan-maker now books it first. The header hid the real score (44%) next to a rough estimate of 23% → it now shows the last graded exam. The "hours missing" counted up to the targets (92 h) instead of up to the score needed → now estimated up to the score needed (48 h) |
| Generate a short reinforce test and a full mock (student requests, no directive left) | Recorded as overrides. Reinforce: 6 items, each on a recorded mistake (wrong Jacobian column, ½ in Taylor, lines vs curves, differentiability by definition, Jacobian in cylindrical coordinates). Mock: 8 items in the real exam's structure. 14/14 answers correct. No statement repeated from T01 (the reinforce test reuses exercise types on purpose; the mock uses new setups) | — |

In total, 23 exam items, all with the right answer, and no solution leaked into any exam PDF.
