# Test directives: the contract between the study plan and teacher-math

The study plan (written by `plan-maker`, or by hand) decides **what each practice exam is for**. It records that decision in a section of the plan file called `## Test directives`. `teacher-math` (in Generate mode) reads that section and carries out the first pending directive, or the one named in the `directive` column of the `exam` row being run from the schedule.

This file is the single source of truth for that format. `plan-maker` must write directives that follow it.

## Location and shape

The section goes inside the live plan file, `output/plans/<course>_<evaluation>/plan_<start>.md` (the one with the latest start date is the live plan; older plans are ignored). It is a YAML list inside a fenced code block, so it is easy for humans to read and for tools to parse:

````markdown
## Test directives

```yaml
- id: T01
  suggested_date: 2026-12-03
  status: pending
  mode: mock
  format: as_exam
  scope: multi_topic
  topics:
    - {topic: "Limits", weight: 30}
    - {topic: "Continuity", weight: 20}
    - {topic: "Derivatives: chain rule", weight: 50}
  exclude: ["Series", "Taylor polynomials"]
  difficulty: as_exam
  notes: "Baseline mock: same structure as the reference exam."

- id: T02
  suggested_date: 2026-12-05
  status: pending
  mode: reinforce
  format: written_only
  scope: single_topic
  topics:
    - {topic: "Derivatives: chain rule"}
  difficulty: as_exam
  priority_source: "data/notes/problem-set-4.pdf"
  notes: "Only open-ended items, to practise full justification of the chain rule."
```
````

## Fields

| Field | Required | Values | Meaning |
|---|---|---|---|
| `id` | yes | `T01`, `T02`, … | Unique within the plan. Used in the history. |
| `suggested_date` | no | `YYYY-MM-DD` | When the plan expects the student to take the exam. Informational only. |
| `status` | yes | `pending` \| `used` | teacher-math takes the first `pending` one and sets it to `used`. |
| `exam_id` | written by teacher-math | folder name | Added when the directive is used. Points to `output/exams/<exam_id>/`. |
| `mode` | no | `variety` \| `reinforce` \| `mock` | Purpose of the exam. See below. |
| `format` | no | `as_exam` \| `written_only` \| `mc_only` \| `mixed` | Item types. `as_exam` copies the real exam's mix. |
| `scope` | no | `single_topic` \| `multi_topic` | One topic in depth, or a spread. |
| `topics` | no | list of `{topic, weight?}` | Topics to cover. `weight` is the share of the points in percent. Weights should add up to 100. If they don't, teacher-math rescales them. |
| `exclude` | no | list of topics | Topics that must not appear, not even as a sub-step. |
| `difficulty` | no | `-1` \| `as_exam` \| `+1` | Relative to the real exam's level. |
| `num_items` | no | integer | Overrides the real exam's item count. |
| `duration_min` | no | integer | Overrides the real exam's duration. |
| `priority_source` | no | path | Material the items must be based on (problem types, notation, level). |
| `notes` | no | free text | Anything else the plan wants. teacher-math follows it as long as it doesn't contradict a hard rule. |

### Modes

- **`variety`**: broaden exposure. Every item is a setup not seen before in the history.
- **`reinforce`**: fix weaknesses. Most of the points go to the topics and subskills under `mistakes` in the history. Exercise types may repeat, but statements may not.
- **`mock`**: dress rehearsal. Copy the real exam's structure, weighting, difficulty and time as faithfully as possible.

### Formats

- **`as_exam`**: same item types and proportions as the reference exam.
- **`written_only`**: open-ended items only, with full working required.
- **`mc_only`**: multiple-choice items only.
- **`mixed`**: both kinds. Use the reference exam's proportion if it has one; otherwise split the points about half and half.

## Defaults when a field is missing

| Missing field | Default |
|---|---|
| `mode` | `mock` if this is the last directive before the exam date, otherwise `variety` |
| `format` | `as_exam` |
| `scope` | `multi_topic` |
| `topics` | The topics of the plan's current stage, weighted as in the `visionary` analysis if there is one, otherwise equally |
| `exclude` | Topics the plan marks as out of the exam or not yet reached |
| `difficulty` | `as_exam` |
| `num_items`, `duration_min` | Taken from the reference exam, then from the past exams |

## No directive at all

If the plan has no `## Test directives` section, or every directive is `used`, teacher-math treats the request as a directive with every field missing and fills it with the defaults above. It never creates directives in the plan. Scheduling exams is `plan-maker`'s job.

## Feedback loop

After grading, teacher-math writes `mistakes` (each with an optional `cause`) into `output/exams/history.json` (see `history-schema.md`) and tells the student to update the plan with `plan-maker`. `plan-maker` turns them into its `errors.csv` and reads them, together with the study sessions' `session_log.csv`, when it writes later directives. Typically that means a `reinforce` directive on the weakest subskills, followed later by a `variety` or `mock` directive to check that the weakness is gone.
