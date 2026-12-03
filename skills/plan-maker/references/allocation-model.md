# Allocation model and file formats (plan schema 1.0)

This file explains how `scripts/plan_maker.py` turns visionary's predictions into a calendar, and what every input and output file contains. The constants live at the top of the script. If you change one, update the table in §7.

## Contents
1. Inputs
2. Planning probability and hedging
3. Target, gap and weight
4. Budget and allocation
5. Sessions and calendar
6. Practice exams and Test directives
7. Constants
8. Outputs

## 1. Inputs

### visionary output (read-only)

`--predictions` takes an analysis folder, `predictions.csv` or `predictions.json`, as defined in `<this-skill-dir>/../visionary/references/output-contract.md` (schema_version 1.x; another major version is an error).

- **Item columns.** The script needs these columns: `item_id, topic, exercise_type, is_proof, p_final, tier, confidence, expected_points`. It also uses `rank, unit, proof_statement, ci80_low, ci80_high, avg_points, teacher_statement, rationale` when they are present.
- **Metadata.** `exam_date`, `course`, `evaluation` and `warnings` come from `predictions.json → meta`. When you pass the CSV, the script also reads the `predictions.json` next to it.
- **Blueprint.** The blueprint comes from `predictions.json → blueprint`, or from `exam_blueprint.csv` in the same folder.
- **Fallback for `expected_points`.** A blank or zero value is rebuilt as `p_final × avg_points`. When `avg_points` is blank too, it uses the median `avg_points` of the other items.

### `student_profile.csv`

| Column | Values |
|---|---|
| `item_id` | an item from the predictions. Leave blank for a topic row |
| `topic` | for topic rows: applies to every item of that topic without its own row |
| `current_level` | integer 0–4 (scale in SKILL.md §3). Blank = not rated |
| `target_level` | optional integer 0–4. Overrides the goal for that item |
| `unit`, `exercise_type`, `is_proof`, `tier`, `notes` | written by `profile-template` and ignored on read. They are there for the student |

When an item has its own row, its row wins over the topic row, one field at a time. Unrated items get `current_level = 1` and show as "assumed" in the plan. Unknown items or topics produce a warning and are ignored. A level outside 0–4 is an error.

### Availability

These options set how many minutes each day has:

- `--minutes`: the default minutes per day
- `--weekly`: overrides per weekday, e.g. `mon=90,sat=240,sun=0`
- `--availability`: a CSV `date,minutes` that overrides single dates

When more than one applies, the most specific wins: the date, then the weekday, then the default. Minutes are rounded down to multiples of 5. The calendar runs from `--start` to the day before the exam. A day with 0 minutes is a rest day.

### `history.json` (teacher-math)

See `<this-skill-dir>/../teacher-math/references/history-schema.md`. The script reads two things from it:

- The `mistakes` of the last `HISTORY_WINDOW` exams with `status: graded`, newest first by `created` (§3).
- The highest `T<n>` among the `directive` values. New directive ids start after it.
- The latest exam with a directive: if `session_log.csv` has no `exam_review` row dated on or after its `created` date, it was taken under an earlier plan and not reviewed yet. The new plan books its `exam_review` (with the old directive id) on the first non-final day with room, before anything else (§6).
- The latest graded `score`, shown in the header as "last graded practice exam" next to the rough estimates.

## 2. Planning probability and hedging

For an item with `confidence = low`:

```
p_plan = (p_final + max(p_final, ci80_high)) / 2
plan_tier = tier one step above visionary's tier  if tier_of(p_plan) is higher, else unchanged
```

`tier_of` uses visionary's cut-offs: tier1 ≥ 0.60, tier2 ≥ 0.35, tier3 ≥ 0.15, otherwise low. An item never moves more than one tier, whatever the interval. For `medium` and `high` confidence, `p_plan = p_final`. The planning weight scales with the hedge:

```
ep_plan = expected_points × p_plan / p_final
```

The reason: visionary's contract says that low confidence means "hedge, and cover the next tier too". The upper end of an 80% interval is a plausible reality. Planning halfway toward it gives uncertain items real time without letting one wide interval take over the plan.

If more than half the items have low confidence, the plan opens with a note saying that it is hedged.

## 3. Target, gap and weight

```
target       = target_level from the profile, else GOAL_TARGETS[goal][plan_tier]
penalty      = min(1.0, 0.5 × mistakes + 0.5 × open_gaps)
current_eff  = max(0, current_level − penalty)
gap          = max(0, target − current_eff)
weight       = ep_plan × (gap + MAINTENANCE)
```

`mistakes` counts the matching **open** mistakes (see `errors.csv` in `session-contract.md`) in the last 3 graded practice exams; `open_gaps` counts the open session gaps logged by teacher-math on the item. A mistake whose `topic` or `subskill` equals the item's `item_id` or `exercise_type` counts 1. One that only matches the item's `topic` or `unit` counts 0.5, because it is spread over the topic. Directives use visionary's topic names, so teacher-math's mistakes usually match at topic level. Precise subskills sharpen the match to item level.

**Score needed (`--need-score`).** Levels are translated into a rough share of an item's points: `MASTERY = {0: 0, 1: 0.2, 2: 0.5, 3: 0.8, 4: 0.95}`. The expected score is `Σ expected_points × MASTERY[level] / Σ expected_points` over scheduled items. The script picks the lowest goal (`pass`, `good`, `top`) whose targets reach `need + NEED_MARGIN` (10 points) and warns when even `top` doesn't, or when the current levels already clear it. The plan header shows the score needed and the expected score now, with this plan (the level the allocated minutes can buy, capped at the target; fractional levels interpolate `MASTERY`) and at the targets. These are rough: they assume the exam looks like the prediction and that a level means the same on every item. `--goal` given explicitly wins.

When the plan cannot buy the score needed, the warning estimates the extra hours: levels are raised a quarter at a time, always on the item where it buys the most expected points, from the level this plan reaches up to the targets, until the expected score reaches `need + NEED_MARGIN`; each quarter level costs `NEED_PER_LEVEL / 4` minutes.

Items with `teacher_statement = out` are not scheduled. The plan lists them under "Not scheduled" with visionary's rationale.

## 4. Budget and allocation

**Budget.** Start from the available minutes and take out, in this order:

1. The practice exams (`--exam-minutes` each) and their reviews (`--review-minutes` each), as fixed bookings.
2. The final review day: the last study day, when there are at least 4 study days.

3. `weak_points` sessions for open errors (`WEAK_MIN` each, at most `MAX_WEAK`, in the first `WEAK_DAYS`+1 study days).
4. When the exam has MC/TF sections (`--mc auto`: a blueprint `section` matching "múltiple / multiple choice / verdadero / true-false / opción"): one `technique` session about a third of the way in, and a `drill` the day before each practice exam.

What is left is the allocation budget `B`.

**Water-filling.**

1. Every scheduled item gets `floor = LIGHT_MIN`.
2. The remaining `B − Σ floor` is shared in proportion to `weight`.
3. An item that would pass its cap gets exactly its cap. It leaves the pool, and the rest is shared again among the others.
4. The caps are `cap = gap × MIN_PER_LEVEL + MAINT_CAP`, or `min(that, LIGHT_CAP)` for items whose planning tier is `low`.
5. Results are rounded down to multiples of 5.
6. Minutes nobody can absorb, because every item is at its cap, are **slack**. They show up as Buffer sessions.

**Grouped light review (skim).** If `N × LIGHT_MIN > FLOOR_SHARE × B` (20 minutes for each of N items would take more than 35% of the budget), first the `low` items and then, if still needed, the `tier3` items leave the allocation. Each topic's skimmed items share one `light` session of `clamp(3 × items, 10, 30)` minutes, booked before the core work on the latest non-final days. They are listed as "grouped light review"; none is dropped. The remaining floors shrink to `min(20, max(10, 0.35 × B / N))`.

**Short plans (≤ 6 study days).** The final day keeps `FINAL_SHORT` = 60 minutes for final review; the rest of it joins the budget and can take practice, polish, recall and reviews, never `learn` or `proof_understand`. No drills (one technique session only). A single practice exam that only fits before 60% of the plan is a `variety` test, not a mock, with a warning.

**Shortage.** If `Σ floor > B`, every floor is scaled down, with a minimum of 10 minutes each, and the plan warns. No item is dropped.

**Tight plan.** The plan also warns when tier 1 items get less than 80% of a rough need of `gap × NEED_PER_LEVEL` minutes.

## 5. Sessions and calendar

**Item sessions.**
- An item with at most 30 minutes, or with planning tier `low`, gets a single `light` session.
- Otherwise, 25% of its minutes (at least 10) are kept for spaced review. The rest is core work, split into phases by the item's effective level:

| | level 0–1 | level 2 | level 3–4 |
|---|---|---|---|
| method | `learn` 40% → `practice` 60% | `practice` | `polish` (timed, exam level) |
| proof (`is_proof=yes`) | `proof_understand` 50% → `proof_recall` 50% | `proof_recall` | `proof_polish` (from memory, timed) |

- When the core has two or more `practice` sessions, the last becomes `interleave`.

- A phase shorter than 10 minutes is merged into the first phase.
- Each phase is cut into balanced sessions of at most `SESSION_MAX` minutes.
- Review time of 30 minutes or more becomes two reviews: offsets 2 and 5 study days after the core work ends. Less than 30 becomes one review at offset 2.
- The review kind is `review`, or `proof_review` for proofs.

**Filling each day**, in order:

1. Reviews that are due.
2. Core sessions, in priority order:
   - The priority order is planning tier (tier1 first), then `weight` descending (so the item with the most points still missing starts first), then `ep_plan`, then visionary's rank.
   - Strict pass: an item takes at most `ITEM_DAY_MAX` core minutes a day, so 2–3 items interleave and tier 1 always goes first.
   - Relaxed pass: if time is still left, the cap is lifted.
   - A session that doesn't fit may be split. Neither the piece placed nor the part left may be shorter than 10 minutes.
3. Once all core work is placed: reviews that are not due yet are pulled earlier, but never onto the day the item's core work ended.
4. A last pass puts any core minutes that fragmentation left over into the first day, from the item's first day on, that has room. Whatever is still free becomes a `buffer` session.

The final review day gets `final` (or `final_proof`) checks:
- the items are tier 1 items, plus proofs in tier 1–2, sorted by `ep_plan` (or the top 3 items if there is no tier 1)
- the time is split in proportion to `ep_plan`, with 10–30 minutes each
- there is no new material on that day

Reviews that never found a free slot are dropped, with a warning.

Back-to-back blocks of the same item and task are merged into one line, shown as "(40 + 40 min)". The student takes a break between the blocks.

## 6. Practice exams and Test directives

**Pending review.** A practice exam from an earlier plan that has not been reviewed (§1) gets an `exam_review` session of `review_minutes` on the first non-final day with room.

**How many exams.**

```
k = 0                                         if study days < 3 or total < 3 × (exam + review)
k = min(max(1, days // 4),
        max(1, floor(0.25 × total / (exam + review))),
        6)                                    otherwise
```

`--exams N` forces `N`. `--diagnostic` adds a diagnostic exam on the first day (or within the first 3 days) that has room.

**Where they go.**
- The mock goes on available-day index `n−3` when there are at least 6 study days, else on `n−2`. It never goes on the final review day.
- The others go at evenly spaced indices before it.
- If a chosen day lacks `--exam-minutes`, the nearest earlier day with room is used, then the nearest later one.
- Each exam's review goes on the next study day, or on the same day if there is no room.

**Modes.** The last regular exam is `mock`. The first is `variety`. Those in between alternate `reinforce` and `variety`. The diagnostic exam is `variety`.

**Directive fields.** Each directive follows `<this-skill-dir>/../teacher-math/references/test-directive.md`:

| Field | Value |
|---|---|
| `id` | `T<nn>`, continuing after the history |
| `suggested_date` | the exam's day |
| `status` | `pending` |
| `mode` | as above |
| `format` | `as_exam` |
| `scope` | `single_topic` when there is one topic, else `multi_topic` |
| `topics` | see below |
| `exclude` | in-scope topics with no item studied yet or already solid. Empty for the mock |
| `difficulty` | `-1` for the first regular non-mock exam when the studied items average below level 2, otherwise `as_exam` |
| `duration_min` | `--exam-minutes` |
| `notes` | English, for teacher-math: what was studied, the weakest items for `reinforce`, the blueprint path for `mock`, and the statements of the non-low proofs to include |

**Topics per directive.**
- **Early exams:** visionary topics of the items with any session before the exam day, plus items the student already masters (effective level 3 or more), weighted by `ep_plan`.
- **The mock:** every scheduled item, weighted by unhedged `expected_points`.
- **The diagnostic:** tier 1–2 items.

Weights are integers summing to 100 (largest remainder). Topics under 5% are left out and the rest are renormalized. A topic left out like that is not excluded: the generator can still use it.

**Stages.** The plan's "Stages" section splits the calendar at each regular exam: stage *j* runs from the day after exam *j−1* to exam *j*. A last stage runs to the final day. Each stage lists the topics with sessions in it. When a directive is missing a field, teacher-math falls back on "the topics of the plan's current stage".

## 7. Constants

| Constant | Value | Meaning |
|---|---|---|
| `DEFAULT_LEVEL` | 1 | level assumed for unrated items |
| `GOAL_TARGETS` | see SKILL.md | target level per goal and tier |
| `MAINTENANCE` | 0.25 | weight added to the gap |
| `LIGHT_MIN` | 20 | floor per scheduled item (min) |
| `LIGHT_CAP` | 45 | cap for `low` planning tier (min) |
| `MIN_PER_LEVEL` | 150 | cap per level of gap (min) |
| `MAINT_CAP` | 45 | cap on top of the gap term (min) |
| `NEED_PER_LEVEL` | 90 | rough need per level, warning only (min) |
| `REVIEW_SHARE` | 0.25 | share kept for spaced review |
| `REVIEW_OFFSETS` | 2, 5 | study days after the core ends |
| `SESSION_MAX` | 50 | longest session (min) |
| `ITEM_DAY_MAX` | 100 | core minutes per item per day, strict pass |
| `MISTAKE_PENALTY` | 0.5 | levels per matching mistake (max 1.0) |
| `HISTORY_WINDOW` | 3 | graded exams that count |
| `DAYS_PER_EXAM` | 4 | study days per practice exam |
| `EXAM_SHARE_MAX` | 0.25 | max share of time for exams and their reviews |
| `MAX_EXAMS` | 6 | |
| `MIN_TOPIC_WEIGHT` | 5 | % under which a topic is left out of a directive |
| `GAP_PENALTY` | 0.5 | levels per open session gap on the item |
| `WEAK_MIN`, `MAX_WEAK`, `WEAK_DAYS` | 30, 6, 3 | weak_points session length, how many, how early |
| `TECHNIQUE_MIN`, `DRILL_MIN` | 30, 30 | MC/TF sessions (min) |
| `MASTERY` | 0, .2, .5, .8, .95 | share of an item's points per level (score estimate only) |
| `NEED_MARGIN` | 10 | safety margin over the score needed (percentage points) |
| `FLOOR_SHARE` | 0.35 | max share of the budget taken by floors before skimming |
| `SKIM_MIN`, `SKIM_PER_ITEM`, `SKIM_MAX` | 10, 3, 30 | grouped light review per topic (minutes) |
| `SHORT_PLAN_DAYS`, `FINAL_SHORT` | 6, 60 | short-plan threshold (study days); final review minutes on its last day |
| `MOCK_EARLIEST` | 0.6 | the mock falls after this share of the study days |
| review minutes | max(45, 40% of the exam) | default `--review-minutes` |

## 8. Outputs

Files are written to the plan folder `<--out>/<analysis-folder-name>/` (default `output/plans/<course>_<evaluation>/`) as `plan_<start>.md`, `plan_<start>_schedule.csv`, `plan_<start>.json`, plus `errors.csv`. The shared files are specified in `session-contract.md`.

**`.md`**: the student's plan, in `--lang`. Sections:
- header
- priorities table and "why" (visionary's rationales)
- proofs to master
- light review only
- not scheduled
- open errors
- stages
- day by day
- warnings, including visionary's own
- how to use the plan
- `## Test directives`: English heading, a YAML block

**`_schedule.csv`**: one row per session.

| Column | Meaning |
|---|---|
| `session_id` | `S001`… in calendar order |
| `date`, `day_no` | the day |
| `minutes` | session length |
| `kind` | see `study-methods.md` |
| `item_id`, `topic`, `tier` | `tier` is the planning tier. Blank for exams, technique, drill and buffer |
| `directive` | the `T<nn>` id, for exams and their reviews |
| `task` | the instruction for the student, in `--lang` |
| `method` | the instruction for teacher-math, English |

**`.json`**:

```json
{
  "meta": {"plan_schema_version": "1.0", "predictions_schema_version": "1.0",
           "course": "...", "evaluation": "P1", "exam_date": "YYYY-MM-DD", "start": "YYYY-MM-DD",
           "goal": "good", "need_score": null, "expected_score_now": 0.0,
           "expected_score_target": 0.0, "lang": "en", "generated_on": "YYYY-MM-DD",
           "predictions": "...", "profile": "...", "history": "...", "session_log": "...",
           "open_errors": 0,
           "total_minutes": 0, "budget_minutes": 0, "slack_minutes": 0, "hedged_plan": false,
           "params": {"exam_minutes": 120, "review_minutes": 45}, "warnings": []},
  "items": [{"rank": 1, "item_id": "...", "tier": "tier1", "plan_tier": "tier1", "hedged": false,
             "p_final": 0.92, "p_plan": 0.92, "expected_points": 18.4, "ep_plan": 18.4,
             "current": 2, "current_eff": 2.0, "level_source": "item|topic|assumed",
             "mistakes": 0, "target": 4, "gap": 2.0, "weight": 41.4, "scheduled": true,
             "minutes": 345, "first_day": "YYYY-MM-DD", "core_done_day": "YYYY-MM-DD"}],
  "stages": [{"n": 1, "from": "...", "to": "...", "ends_with": "T01", "topics": [], "items": []}],
  "directives": [{"id": "T01", "suggested_date": "...", "status": "pending", "mode": "variety",
                  "format": "as_exam", "scope": "multi_topic",
                  "topics": [{"topic": "limits", "weight": 60}], "exclude": [],
                  "difficulty": "as_exam", "duration_min": 120, "notes": "...",
                  "diagnostic": false}],
  "days": [{"date": "...", "capacity": 150,
            "sessions": [{"session_id": "S001", "minutes": 40, "kind": "learn", "item_id": "...",
                          "directive": "", "blocks": [40], "topic": "...", "errors": []}]}]
}
```

The `.md` is the source of truth for teacher-math. It updates each directive's `status` to `used` there. The `.json` is a snapshot of the model at build time.
