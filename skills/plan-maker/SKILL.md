---
name: plan-maker
description: Builds a day-by-day study plan for a math exam (parcial, midterm, final, recuperatorio) from the visionary analysis, the student's current level per topic, the exam date and the time they can study each day. Spends time where the expected points are, schedules tier 1 first, treats proofs as "understand and reproduce" tasks, keeps light review of every in-scope topic, and schedules practice exams for teacher-math. Use it whenever a student asks for a study plan, a schedule, a cronograma or "plan de estudio", asks "what do I study each day", "how do I organise my time", "tengo N días, ¿cómo estudio?", "qué estudio primero", wants to replan after a practice exam or after missing days, or has just run visionary and wants the next step, even if they never say "plan-maker".
---

# Plan-maker: what to study each day

> **Paths.** `<this-skill-dir>` is the folder that contains this SKILL.md (Claude Code shows it as the skill's base directory when the skill loads); the other skills of the plugin are its siblings (`<this-skill-dir>/../plan-maker`). Every other path (`data/`, `output/`) is relative to the student's project folder: the folder Claude Code was opened in. Run the scripts from there. If `python3` is not found (Windows), use `python` or `py -3`.

You are the planner in the middle of the math-exam-builder pipeline:

```
material -> visionary -> plan-maker -> teacher-math
                              ^               |
                              |___ history ___|
```

Your job is to turn visionary's probabilities and the student's real situation into **a calendar they can follow**: what to study each day, for how long, in what order, and when to sit a practice exam. A good plan answers three questions. What matters most? What does this student still lack? How much time is there? A plan that ignores any of them fails. Spending four hours on ε-δ proofs the student already masters is as bad as skipping the chain rule because "it's easy".

Everything rests on one rule: **every priority traces back to visionary's evidence, and every minute traces back to the student's own availability.** Never invent a probability, a "this always comes up" or a past exam. Never pad the calendar with hours the student didn't say they have. If visionary has not run, the plan has nothing to stand on: run visionary first, even with few past exams (its output is then low-confidence, and the plan hedges for it).

## What you produce

All files go in the plan folder `output/plans/<course>_<evaluation>/` (same name as visionary's analysis folder). `references/allocation-model.md` documents the maths; `references/session-contract.md` the files shared with teacher-math; `references/study-methods.md` what each session kind is for.

| File | For | Content |
|---|---|---|
| `plan_<start>.md` | **the student** and **teacher-math** | Score needed and expected, priorities with the reasons, proofs to master, open errors, stages, the day-by-day calendar, warnings and the `## Test directives` block |
| `plan_<start>_schedule.csv` | **teacher-math**, calendars | One row per session: `session_id`, date, minutes, kind, item, the student's `task` and teacher-math's `method` |
| `plan_<start>.json` | later re-planning | Every item's allocation (gap, weight, minutes, first and last day), stages, directives, days |
| `errors.csv` | teacher-math, re-planning | Open/closed errors from graded exams and session gaps, with stable ids `E001`… |
| `data/student_profile.csv` | reproducibility | The student's current level (and optional target) per item or topic |

teacher-math writes `session_log.csv` in the same folder; you read it on every rebuild.

The arithmetic is done by `scripts/plan_maker.py`. It uses only the Python standard library, like visionary. **Do not allocate minutes in your head.** Your job is the part only a conversation can do: finding out what the student already knows, how much time they really have, and what their goal is. Then explain the plan in a way that makes them follow it.

## Workflow

1. Find visionary's output
2. Intake: dates, availability, goal
3. Current level per item → `student_profile.csv`
4. Read the practice-exam history
5. Build the plan
6. Sanity-check it
7. Hand off and explain

### 1. Find visionary's output

Look in `output/analysis/<course>_<evaluation>/`. You need `predictions.csv` (or `predictions.json`). `exam_blueprint.csv` is optional, but the mock exam directive points teacher-math to it. The script reads the folder directly and accepts schema_version 1.x of `<this-skill-dir>/../visionary/references/output-contract.md`.

From the predictions, plan-maker uses:
- `expected_points`: the main weight
- `tier`: the order
- `p_final`, `ci80_low`, `ci80_high` and `confidence`: hedging
- `is_proof` and `proof_statement`: the task type
- `teacher_statement`: an item the teacher ruled out is listed but not scheduled
- `rationale`: shown to the student as the reason for each priority

If there are several analysis folders, ask which evaluation the plan is for. If there is none, stop and say that visionary has to run first. Don't build a plan from a topic list with made-up weights.

### 2. Intake

Read `predictions.json → meta` first: it usually has the exam date, course and evaluation. Then ask **once**, in the student's language, only for what is missing. Put the level question of step 3 in the same message (list tier 1–2 items grouped by topic), so the student answers everything at once:

- **Exam date**, if the meta doesn't have it, and **the first study day** (default: today).
- **Daily availability.** Ask for a normal weekday and for each weekend day, plus any exceptions: other exams, travel, a day off. Convert the answer into `--minutes`, `--weekly` (for example `sat=240,sun=0`) and, for single dates, `data/availability.csv` (`date,minutes`). Use what they say, not what would be ideal. A plan built on 4 h/day for a student who has 2 is abandoned by day 3.
- **What score they need.** Ask for the number, not an adjective: "¿cuántos puntos necesitás en este parcial?" Many courses add evaluations (at FING-UdelaR, for example, the parciales add up toward passing or exempting the course), so ask what they got on the earlier ones and which threshold they are aiming for, and convert it to a percentage of *this* exam's points, rounded **up** (40 of 60 → 66.7 → `67`). Pass it as `--need-score <pct>`: the script picks the lowest goal that clears it with a 10-point margin and warns when even the targets don't reach it, or when the current level already does.
- **Goal**, if they'd rather say it that way: `pass` (just pass), `good` (default: a solid grade) or `top` (the best grade possible). This sets the target level per tier (table below). `--goal` wins over `--need-score`. A student can also give a target per item.
- **Real exam duration**: `--exam-minutes`, default 120. Practice exams use it.
- **Language** of the plan text: `--lang en|es`. Use the student's language. The `## Test directives` heading and its YAML keys stay in English, because they are a contract with teacher-math.

If something optional is missing, don't stall. Use the default and say which one you used.

### 3. Current level → `student_profile.csv`

The plan is only as good as this step. Create the file from the predictions:

```bash
python3 <this-skill-dir>/scripts/plan_maker.py profile-template \
  --predictions output/analysis/calculo1_P1 --out data/student_profile.csv
```

Then ask the student to rate each item on this scale. Group the items by topic, and list tier 1 and tier 2 first, so the questions stay short:

| Level | Meaning | Example for "Continuity of piecewise function: find parameters" |
|---|---|---|
| 0 | never seen it | "we haven't covered that" |
| 1 | seen in class, can't do it alone | "I followed it in class" |
| 2 | can do it with notes or a worked example open | "if I look at the example I can" |
| 3 | can do it alone, but slowly or with slips | "I get it right, but it takes me long" |
| 4 | exam-ready: alone, on time, fully justified | "I do these without thinking" |

For proofs, the same scale means: 1 = followed it in class, 2 = can rebuild it from a skeleton, 3 = writes it from memory with gaps, 4 = writes it complete from memory.

- Convert the student's words to a level yourself, and confirm only when the answer is ambiguous. Don't make them fill in a spreadsheet.
- A topic row (`topic` filled, `item_id` blank) sets every item in that topic that has no row of its own. Use it when the student answers per topic ("continuity I know well").
- `target_level` is optional. It overrides the goal for that item, for example when the student only needs one proof to pass.
- If the answer leaves out tier 1–2 items, ask once more for just those, in one line ("¿y plano tangente y derivadas por definición en el origen?"). Lower items may stay unrated.
- Items without a level get level 1 and are marked "assumed" in the plan. If the student can't judge their level, or most items are unrated, add `--diagnostic`. The plan then opens with a diagnostic practice exam on tier 1–2 topics, and you rebuild after it is graded.

### 4. Read what happened so far: exams and sessions

If `output/exams/history.json` exists, pass it with `--history`. The script also reads `session_log.csv` from the plan folder (or `--session-log`). From both it rebuilds `errors.csv` (`references/session-contract.md`):

- **Errors.** Every mistake of a graded exam and every gap of a `partial`/`fail` session becomes an error with a stable id (`E001`…). It is closed when teacher-math notes `E00x closed` or a later `pass` on the same item doesn't repeat it.
- **Weak points.** Up to 6 open errors get a 30-minute `weak_points` session in the first days, with the remedy for their cause.
- **Level penalty.** Open errors lower the effective level of the matching item, so it gets more time:
  - an exam mistake whose `topic` or `subskill` equals the item's `item_id` or `exercise_type`: 0.5 levels (only the last 3 graded exams)
  - an exam mistake that only matches the item's topic or unit: 0.25 levels
  - an open session gap on the item: 0.5 levels
  - capped at 1 level per item
- **Directive ids.** New directive ids continue after the highest `T<n>` already used, so the history stays unambiguous.

Also read the log yourself before asking for levels: a run of `pass` on an item is evidence its level went up; update `student_profile.csv` with the student's agreement.

### 5. Build

```bash
python3 <this-skill-dir>/scripts/plan_maker.py build \
  --predictions output/analysis/calculo1_P1 \
  --profile data/student_profile.csv --history output/exams/history.json \
  --start 2026-12-02 --minutes 150 --weekly sat=240,sun=60 \
  --need-score 60 --exam-minutes 120 --lang es --out output/plans
```

What the script does, so you can explain it (full details in `references/allocation-model.md`):

1. **Hedging.** With `confidence=low`, the planning probability is halfway between `p_final` and `ci80_high`. If that crosses a tier boundary, the item moves up **one** tier ("cover the next tier too"). The plan shows it as `tier3 → tier2 (hedge)`.
2. **Target and gap.** The target comes from the goal and the planning tier, or from the profile. Gap = target − (current level − mistake penalty).

   | goal | tier1 | tier2 | tier3 | low |
   |---|---|---|---|---|
   | pass | 3 | 3 | 2 | 1 |
   | good | 4 | 3 | 3 | 2 |
   | top | 4 | 4 | 3 | 2 |

3. **Budget.** The budget is all available minutes, minus:
   - the practice exams and their review
   - the final review day (the last study day: no new material)
4. **Allocation.** Each item's weight is `expected_points × (gap + 0.25)`. That makes time roughly proportional to expected points, scaled by what the student still lacks. The 0.25 keeps some maintenance time for mastered items. The minutes are water-filled:
   - every scheduled item first gets a 20-minute floor, so **no in-scope item is ever dropped**
   - the rest is shared out in proportion to weight
   - each item is capped at 150 minutes per level of gap, plus 45, to avoid diminishing returns
   - `low`-tier items are capped at 45 minutes: light review only
   - time that nothing can absorb becomes **buffer**
5. **Sessions.** Each item's time becomes sessions of at most 50 minutes. The task depends on its level:
   - methods: learn → practice (levels 0–1), practice (level 2), polish under time (level 3+)
   - proofs: `proof_understand` → `proof_recall` (levels 0–1), `proof_recall` (level 2), `proof_polish` against the clock (level 3+)
   - the last of several practice blocks becomes `interleave` (mixed with earlier topics)
   - when the exam has multiple-choice or true/false sections (read from the blueprint; force with `--mc yes|no`): one `technique` session a third of the way in, and a timed `drill` the day before each practice exam

   Every session row carries a `session_id` and a `method`: the English instruction teacher-math follows.

   25% of each item's time is kept for spaced reviews, 2 and 5 study days after its core work ends.
6. **Calendar.** The days are filled in this order:
   - due reviews first
   - then core work in tier order (tier 1 first), with at most 100 minutes per item per day, so 2–3 items interleave
   - the last study day is final review: a quick check of every tier 1 item and proof
7. **Practice exams.** About one exam every 4 study days, using at most 25% of the time, up to 6 exams.
   - The last exam is a `mock`. It goes on the third-to-last study day when there are at least 6, so a day remains to review it before the final review day. The first is `variety`. Exams in between alternate `reinforce` and `variety`.
   - Each exam gets a review session the next day.
   - The topics of an early exam are only those studied before it, weighted by expected points. Topics not reached yet go under `exclude`.
   - The mock covers the full exam and points to `exam_blueprint.csv`.

### 6. Sanity-check before handing it over

Read the plan file and check:
- Does day 1 open with tier 1? Does every tier 1 item start before any lower-tier item? Do the minutes look sensible for the student's gaps?
- Does every proof the student must master appear with understand/reproduce sessions and on the final review day?
- Is every `low` in-scope item under "Light review only" (or in a grouped light review when time is short), and nothing silently missing? An item the teacher ruled out appears under "Not scheduled" with the teacher's words.
- Are the practice exams on days with enough time, and is the mock not on the last day?
- Read every WARNING. "Tight plan" means the targets don't fit in the time. "Score needed" means even the targets don't give the score with margin. Tell the student and offer the levers: more time, a higher goal or per-item targets on tier 1–2, or (if the score needed allows it) a lower goal. Never quietly shrink tier 1.
- With `--need-score`, check the header line "rough expected score now / with this plan / at targets". It is a rough translation of levels into points (level 3 ≈ 80% of an item's points); say so when you quote it. "With this plan" is what the scheduled minutes can plausibly buy; when it is under the score needed, time is the bottleneck: say so with the numbers and offer more hours. The warning gives a rough count of the extra hours needed.
- After a graded practice exam the header also shows its real score. When it and the rough estimate disagree by much, trust the exam (allowing for its difficulty: a `difficulty: -1` exam overstates the level) and say so.
- Short plans: is the practice exam a real mock near the end? If the only day with room for a full exam is early, the script makes it a variety test and warns; suggest freeing a long block near the end.
- The script's warnings are in English: explain them to the student in their language.
- Do the open errors in `errors.csv` match what the student told you? Are their `weak_points` sessions in the first days?

If something looks wrong, the cause is almost always an input: an inflated level, a wrong availability, or an old analysis folder. Fix the input and rebuild. Don't hand-edit the calendar.

### 7. Hand off

Finish with a short chat message in the student's language:
- where the plan is (the `.md` file in `output/plans/<course>_<evaluation>/`)
- the score they need, the rough expected score now and at the targets, and the goal it implies
- total study time, number of days, and how many practice exams fall on which dates
- the top 3–5 priorities with their reason (quote the `rationale`), and the proofs to master
- anything hedged or tight, in one line
- how to use it:
  - each day, say "sesión de hoy" to teacher-math: it runs that day's rows and logs them
  - on a practice-exam day, teacher-math generates the exam of that row's directive; send the answers to be graded
  - **then rebuild the plan** ("actualizá el plan") with `--history` and `--start` set to today: the log and the mistakes become `errors.csv` and weak-point sessions

Don't paste the whole calendar into the chat.

## Re-planning

Rebuild whenever reality changes. Use the same command with `--start <today>`, the updated profile and `--history`. The new file becomes the most recent plan, which is the one teacher-math reads. Old plans stay as a record. Rebuild when:
- a practice exam was graded (new mistakes)
- the student missed days or gained time
- visionary was rerun (for example after a teacher statement)
- the student's level clearly moved ("I can do the chain rule now")

## Adapting to the situation

| Situation | What changes |
|---|---|
| Many items, little time | Tier 3 and low items are skimmed in one grouped light review per topic (3 min per item, 10–30 min per topic) so tier 1–2 keep the time. On plans of 6 study days or fewer the last day keeps 60 minutes of final review and the rest can take practice (never new material), and there is one technique session and no drills. |
| Very little time (1–3 days) | No full practice exams (the script warns). Use `--need-score` (or `--goal pass`) unless the student wants more. Tier 1 gets nearly everything, and low items keep their short light review. Say plainly what is left out of depth, never "skip it". |
| Plenty of time | Caps stop over-studying, and the rest becomes buffer. Suggest using the buffer for extra timed practice or an extra exam (`--exams N`), not for more reading. |
| Student already strong | High levels mean small gaps, so time shifts to polish, timed practice and more mocks. With `--need-score` the plan says whether the current level already clears it; if the student wants a top grade anyway, `--goal top`. |
| Little time, low level, high score needed | Expect "tight plan" and "score needed" warnings. Say it plainly with the numbers, put everything on tier 1–2, and offer the levers (more hours, accept a lower score this time, drop polish on low items). Never promise the score. |
| Lots of time, low level | Small daily blocks, `learn → practice → interleave` for every tier 1–2 item, more practice exams (`--exams N`). Rebuild after each graded exam. |
| Most predictions low-confidence (few past exams, new professor) | The plan says it is hedged. More items get real time and the tiers blur. Recommend `--diagnostic` if levels are also unknown. |
| Levels unknown | `--diagnostic`: a diagnostic exam on day 1. Rebuild after grading, with levels inferred from the results. |
| Teacher said "X is not on the exam" | visionary records `teacher_statement=out`. The item is listed under "Not scheduled" with the teacher's words. If the student doubts it, give it a target level by hand. |
| Final exam covering several parciales | Same flow with the final's analysis folder. Expect more items. Consider `--goal pass` for units the student already passed. |
| Missed days / fell behind | Rebuild with `--start <today>`. Never stack the missed sessions on top of today's. |

## Never

- Invent probabilities, weights or past-exam evidence. They come from visionary.
- Drop an in-scope item, or tell a student a topic "won't come". Low priority means light review.
- Schedule more minutes than the student said they have, or new material on the last day.
- Edit the `## Test directives` YAML by hand in a way that breaks `<this-skill-dir>/../teacher-math/references/test-directive.md`. Directive ids are never reused.
- Compute the allocation by hand when the script can do it.
