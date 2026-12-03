# Session contract: plan-maker ⇄ teacher-math

plan-maker plans, teacher-math teaches. They talk only through files in one plan folder. This document is the source of truth for those files; `<this-skill-dir>/../teacher-math/SKILL.md` and `references/teaching.md` defer to it.

```
output/plans/<course>_<evaluation>/          e.g. output/plans/cdivv_P2/
  plan_<start>.md                plan-maker   the live plan = the one with the latest <start>
  plan_<start>_schedule.csv      plan-maker   one row per session (read-only for teacher-math)
  plan_<start>.json              plan-maker   model snapshot
  errors.csv                     plan-maker   open and closed errors, rebuilt on every build
  session_log.csv                teacher-math one row per session actually run (append-only)
output/exams/history.json        teacher-math practice exams, scores and mistakes
```

`<course>_<evaluation>` is the name of visionary's analysis folder (`output/analysis/cdivv_P2/` → `output/plans/cdivv_P2/`). A rebuild writes new `plan_<start>.*` files and never edits old ones; older plans are a record.

## `plan_<start>_schedule.csv`

```
session_id,date,day_no,minutes,kind,item_id,topic,tier,directive,task,method
```

| Column | Meaning |
|---|---|
| `session_id` | `S001`, `S002`… in calendar order, unique within this plan. A rebuild numbers again from `S001`, so a session is identified by its id **and** the plan's start date. |
| `date`, `day_no` | when it is scheduled (`day_no` counts calendar days from the plan start, rest days included) |
| `minutes` | its time box. A merged block of the same task is one row |
| `kind` | one of the kinds in `study-methods.md` |
| `item_id`, `topic`, `tier` | what is studied (visionary's ids) and its planning tier. `item_id` is blank for `exam`, `exam_review`, `technique`, `drill`, `buffer`, and for a `weak_points` row whose error has no item (then `topic` is the error's topic) |
| `directive` | `T<nn>` on `exam` and `exam_review` rows |
| `task` | the instruction for the student, in the plan's language |
| `method` | the instruction for teacher-math, always English: what to do in this session. On `weak_points` rows it names the error(s) `E<nnn>`, the cause and the remedy |

teacher-math never edits, reorders or adds rows.

## `session_log.csv` (teacher-math writes, plan-maker reads)

```
session_id,date,item_id,kind,outcome,gaps,notes
```

| Column | Meaning |
|---|---|
| `session_id` | from the schedule, or `adhoc_<YYYY-MM-DD>_<n>` for sessions outside it |
| `date` | when it actually happened |
| `item_id`, `kind` | from the schedule row (ad hoc: the kind that was run) |
| `outcome` | `pass` \| `partial` \| `fail` |
| `gaps` | `;`-separated reusable subskill phrases; empty on a clean pass. Each gap of a `partial`/`fail` row becomes an error |
| `notes` | short evidence. `E003 closed` (or `E003 cerrado`) closes that error explicitly |

Append-only. A session counts as done in the live plan when the log has its `session_id` with a `date` on or after the plan's start date.

## `errors.csv` (plan-maker writes on every build)

```
error_id,source,source_ref,date,item_id,topic,subskill,error_type,cause,status,closed_on,evidence
```

Built from two sources:

| `source` | From | `source_ref` (stable key) | `subskill` / `error_type` / `cause` |
|---|---|---|---|
| `exam` | each entry of `mistakes` of every graded exam in `history.json` | `<exam_id>#m<k>` (k-th mistake, 1-based) | copied from the mistake |
| `session` | each gap of a `partial`/`fail` row of `session_log.csv` | `<session_id>@<date>#g<k>` | `subskill` = the gap; no type or cause |

- **Ids are stable.** An error keeps its `E<nnn>` across rebuilds (matched by `source_ref`); new errors get the next number. Rows are never deleted or renumbered.
- **`item_id`**: the visionary item the error belongs to (exact match of `subskill`/`topic` with an item's `item_id` or `exercise_type`, or the log row's item). Blank when it only matches a topic.
- **Closing.** `status` becomes `closed` (with `closed_on`) when a session's `notes` say `E<nnn> closed`, or when a later `pass` row on the same item (not `light`/`buffer`) does not list the error's subskill among its gaps. Closed stays closed. A new mistake on the same skill is a new error.

## What plan-maker does with them

- **Weak points first.** Up to 6 open errors, most recent first, each get a 30-minute `weak_points` session in the first study days. `method` carries the remedy for the error's cause (table in `study-methods.md`).
- **Level penalty.** Each open exam mistake from the last 3 graded exams costs its item 0.5 levels (0.25 if it only matches the topic); each open session gap 0.5 levels; at most 1 level per item. The item then gets more time.
- **Directives.** `reinforce` directives point teacher-math to the open mistakes.
- **Unreviewed exam.** If the latest practice exam has no `exam_review` row dated on or after the exam, the rebuilt plan schedules its review first, keeping its directive id. Log the review when it happens, even if the student did it alone (`notes: "self-review"`), or the next rebuild schedules it again.
- The plan lists the open errors under "Open errors" with their evidence.

## Who does what

| Situation | teacher-math | plan-maker |
|---|---|---|
| A session went badly | logs `fail`/`partial` with precise gaps; tells the student "actualizá el plan" | turns the gaps into errors, schedules `weak_points` |
| A practice exam was graded | appends `mistakes` to `history.json`; logs the `exam` row without gaps | turns the mistakes into errors |
| The student missed days | runs today's rows only; says "actualizá el plan" | rebuild with `--start <today>`; never stacks missed sessions |
| An error is fixed | writes `E00x closed` in `notes` | marks it closed on the next build |
