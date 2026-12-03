# plan-maker example (synthetic data)

This folder is a worked example of the `plan-maker` skill. **All data here is invented**: the course, the past exams behind the probabilities and the student are not real. It lives in `docs/` rather than `output/` so teacher-math never mistakes it for a real plan.

| File | What it is |
|---|---|
| `calculo1_P1/predictions.csv` | visionary-style output for a Calculus 1 first midterm (schema_version 1.0): 13 items, with tier 1 items, rotating and hedged items, light-review items, an out-of-level proof and an item the teacher ruled out |
| `calculo1_P1/predictions.json` | the same rows plus `meta` (exam date 2026-12-18) and the blueprint |
| `calculo1_P1/exam_blueprint.csv` | the most probable exam, used by the mock directive |
| `student_profile.csv` | the student's levels: four item rows plus one topic row (`continuity` = 2). The other items are unrated, so the plan assumes level 1 for them |
| `plans/calculo1_P1/plan_2026-12-02.md` | **the generated plan**: priorities, proofs, stages, day by day, Test directives |
| `plans/calculo1_P1/plan_2026-12-02_schedule.csv` | one row per session, with `session_id` and the `method` teacher-math follows |
| `plans/calculo1_P1/plan_2026-12-02.json` | the model's numbers for every item, plus stages, directives and days |
| `plans/calculo1_P1/errors.csv` | open errors (empty here: no practice exam or session has been logged yet) |

Regenerate it from the repository root:

```bash
python3 skills/plan-maker/scripts/plan_maker.py build \
  --predictions docs/examples/plan-maker/calculo1_P1/predictions.csv \
  --profile docs/examples/plan-maker/student_profile.csv \
  --start 2026-12-02 --minutes 150 --weekly sat=240,sun=60 \
  --goal good --exam-minutes 120 --lang en --out docs/examples/plan-maker/plans
```

Things to look for in the plan:
- **Tier 1 first, weakest first.**
  - Day 1 opens with the two tier 1 proofs. They have the largest expected points × gap.
  - The continuity item that the student already rates 3 starts later.
  - It is still in the first practice exam, because a solid item counts as covered.
- **Proofs.** Proof items get `proof_understand` → `proof_recall` sessions, and they come back on the final review day.
- **Hedging.** `PROOF_BOLZANO` is tier 3 with low confidence and a wide interval. It is hedged up to tier 2 ("cover the next tier too").
- **Light review.** The `low` items get a short light review. None of them is dropped.
- **Not scheduled.** `PROOF_DEDEKIND` (out of level) only gets light review. `DERIV_IMPLICIT` is not scheduled, because the teacher ruled it out.
- **Practice exams.**
  - Three exams: `variety` (T01) → `reinforce` (T02) → `mock` (T03, on Dec 15).
  - Each exam gets a review session the next day, so the mock is reviewed on Dec 16.
  - Dec 17, the last day, is final review only.
- **Score header.** The terminal summary reads "rough expected score now ~44%, with this plan ~85%, at targets ~89%": the levels today, what the scheduled minutes can plausibly buy, and the targets. They are rough translations of levels into points.
