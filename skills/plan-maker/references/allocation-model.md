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

`--predictions` takes an analysis folder, `predictions.csv` or `predictions.json`, as defined in `skills/visionary/references/output-contract.md` (schema_version 1.x; another major version is an error).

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

### `history.json` (exam-generator)

See `skills/exam-generator/references/history-schema.md`. The script reads two things from it:

- The `mistakes` of the last `HISTORY_WINDOW` exams with `status: graded`, newest first by `created` (§3).
- The highest `T<n>` among the `directive` values. New directive ids start after it.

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
penalty      = min(1.0, 0.5 × mistakes)
current_eff  = max(0, current_level − penalty)
gap          = max(0, target − current_eff)
weight       = ep_plan × (gap + MAINTENANCE)
```

`mistakes` counts the matching mistakes in the last 3 graded practice exams. A mistake whose `topic` or `subskill` equals the item's `item_id` or `exercise_type` counts 1. One that only matches the item's `topic` or `unit` counts 0.5, because it is spread over the topic. Directives use visionary's topic names, so exam-generator's mistakes usually match at topic level. Precise subskills sharpen the match to item level.

Items with `teacher_statement = out` are not scheduled. The plan lists them under "Not scheduled" with visionary's rationale.

## 4. Budget and allocation

**Budget.** Start from the available minutes and take out, in this order:

1. The practice exams (`--exam-minutes` each) and their reviews (`--review-minutes` each), as fixed bookings.
2. The final review day: the last study day, when there are at least 4 study days.

What is left is the allocation budget `B`.

**Water-filling.**

1. Every scheduled item gets `floor = LIGHT_MIN`.
2. The remaining `B − Σ floor` is shared in proportion to `weight`.
3. An item that would pass its cap gets exactly its cap. It leaves the pool, and the rest is shared again among the others.
4. The caps are `cap = gap × MIN_PER_LEVEL + MAINT_CAP`, or `min(that, LIGHT_CAP)` for items whose planning tier is `low`.
5. Results are rounded down to multiples of 5.
6. Minutes nobody can absorb, because every item is at its cap, are **slack**. They show up as Buffer sessions.

**Shortage.** If `Σ floor > B`, every floor is scaled down, with a minimum of 10 minutes each, and the plan warns. No item is dropped.

**Tight plan.** The plan also warns when tier 1 items get less than 80% of a rough need of `gap × NEED_PER_LEVEL` minutes.

## 5. Sessions and calendar

**Item sessions.**
- An item with at most 30 minutes, or with planning tier `low`, gets a single `light` session.
- Otherwise, 25% of its minutes (at least 10) are kept for spaced review. The rest is core work, split into phases by the item's effective level:

| | level 0–1 | level 2 | level 3–4 |
|---|---|---|---|
| method | `learn` 40% → `practice` 60% | `practice` | `polish` (timed, exam level) |
| proof (`is_proof=yes`) | `proof_understand` 50% → `proof_reproduce` 50% | `proof_reproduce` | `proof_polish` (from memory, timed) |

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

**Directive fields.** Each directive follows `skills/exam-generator/references/test-directive.md`:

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
| `notes` | English, for exam-generator: what was studied, the weakest items for `reinforce`, the blueprint path for `mock`, and the statements of the non-low proofs to include |

**Topics per directive.**
- **Early exams:** visionary topics of the items with any session before the exam day, plus items the student already masters (effective level 3 or more), weighted by `ep_plan`.
- **The mock:** every scheduled item, weighted by unhedged `expected_points`.
- **The diagnostic:** tier 1–2 items.

Weights are integers summing to 100 (largest remainder). Topics under 5% are left out and the rest are renormalized. A topic left out like that is not excluded: the generator can still use it.

**Stages.** The plan's "Stages" section splits the calendar at each regular exam: stage *j* runs from the day after exam *j−1* to exam *j*. A last stage runs to the final day. Each stage lists the topics with sessions in it. When a directive is missing a field, exam-generator falls back on "the topics of the plan's current stage".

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

## 8. Outputs

Files are written to `--out` (default `output/plans/`) with the stem `<analysis-folder-name>_plan_<start>`.

**`.md`**: the student's plan, in `--lang`. Sections:
- header
- priorities table and "why" (visionary's rationales)
- proofs to master
- light review only
- not scheduled
- stages
- day by day
- warnings, including visionary's own
- how to use the plan
- `## Test directives`: English heading, a YAML block

**`_schedule.csv`**: one row per session.

| Column | Meaning |
|---|---|
| `date`, `day_no` | the day |
| `minutes` | session length |
| `kind` | `learn`, `practice`, `polish`, `proof_understand`, `proof_reproduce`, `proof_polish`, `review`, `proof_review`, `light`, `final`, `final_proof`, `exam`, `exam_review`, `buffer` |
| `item_id`, `topic`, `tier` | `tier` is the planning tier. All three are blank for exams and buffer |
| `directive` | the `T<nn>` id, for exams and their reviews |
| `task` | the instruction, in `--lang` |

**`.json`**:

```json
{
  "meta": {"plan_schema_version": "1.0", "predictions_schema_version": "1.0",
           "course": "...", "evaluation": "P1", "exam_date": "YYYY-MM-DD", "start": "YYYY-MM-DD",
           "goal": "good", "lang": "en", "generated_on": "YYYY-MM-DD",
           "predictions": "...", "profile": "...", "history": "...",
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
            "sessions": [{"minutes": 40, "kind": "learn", "item_id": "...", "directive": "",
                          "blocks": [40]}]}]
}
```

The `.md` is the source of truth for exam-generator. It updates each directive's `status` to `used` there. The `.json` is a snapshot of the model at build time.
