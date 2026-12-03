# Output contract (schema_version 1.0)

These are the files visionary writes and plan-maker / teacher-math read. Treat this document as an interface: if a column changes, bump `schema_version` in `scripts/visionary.py` and update the consumers.

Location: `output/analysis/<course>_<evaluation>/`, for example `output/analysis/calculo1_P1/`. All files are UTF-8. CSVs have a header row and use `,` as the separator. Lists inside a cell are separated by `;`.

## Inputs (written by you, read by the script)

### `exam_bank.csv`: one row per past exercise or sub-item

| Column | Required | Values |
|---|---|---|
| `sitting_id` | yes | unique per sitting, e.g. `2023-P1`, `2023-P1-R` (recuperatorio) |
| `date` | yes | `YYYY-MM` or `YYYY-MM-DD`. Sorting by this string must give chronological order. |
| `evaluation` | yes | short code shared by comparable sittings: `P1`, `P2`, `FINAL`, `R1`… |
| `setter` | no | professor or cátedra that wrote it |
| `source_type` | no | `same_course` (default), `official`, `same_institution`, `other_institution` |
| `source_url` | no | where the paper came from (or `uploaded:<filename>`) |
| `section`, `q_no` | no | as printed |
| `points` | yes | points of this row (0 if unknown) |
| `unit`, `topic` | yes | see `taxonomy.md`. `topic` must match `syllabus_scope.csv`. |
| `item_id`, `exercise_type` | yes | see `taxonomy.md`. One item_id per skill, stable across years. |
| `is_proof` | no | `yes` / `no` |
| `proof_statement` | no | exact statement for proof items |
| `difficulty` | no | 1 (routine), 2 (standard), 3 (hard) |
| `repeat_of` | no | `sitting_id:q_no` of a near-verbatim earlier exercise |
| `partial` | no | `yes` if this sitting is only partly readable |
| `text` | no | the statement (or a faithful summary) |

### `course_signals.csv`: one row per item with current-term evidence (items never asked are allowed)

| Column | Values |
|---|---|
| `item_id`, `unit`, `topic`, `exercise_type`, `is_proof`, `proof_statement` | as above |
| `in_theory` | `yes`/`no`: worked or proved in this term's teórico |
| `practice_count` | integer: exercises in this term's prácticos |
| `teacher_statement` | `none` / `in` / `out` / `emphasized` (only what the teacher actually said) |
| `expected_level` | `core` / `expected` / `possible` / `out_of_level` |
| `level_reason` | short evidence phrase, shown to the student |

### `syllabus_scope.csv`: one row per topic

| Column | Values |
|---|---|
| `topic`, `unit` | as in the bank |
| `in_scope_upcoming` | `yes`/`no`: inside the unit range of the evaluation being predicted |
| `added_in`, `removed_in` | dates of syllabus changes (blank = always) |

## Outputs

### `predictions.csv`: the main hand-off to plan-maker

Sorted by `p_final` descending. One row per candidate item in scope.

| Column | Type | Meaning |
|---|---|---|
| `rank` | int | 1 = most likely |
| `item_id`, `unit`, `topic`, `exercise_type` | str | identity |
| `is_proof` | yes/no | proof item |
| `proof_statement` | str | statement to master (proof items) |
| `appearances` | int | primary sittings where it appeared (among eligible ones) |
| `eligible_sittings` | int | primary sittings whose syllabus included the topic |
| `years_appeared` | str | `;`-separated primary sitting_ids |
| `last_seen` | str | primary sitting_id, blank if never |
| `other_sources_seen` | str | secondary sittings where it appeared (recuperatorios, other cátedras or institutions) |
| `usual_q` | str | most common exercise number |
| `avg_points` | float/blank | mean points when it appears |
| `weight_pct` | float | mean share of the exam's points over eligible sittings |
| `p_base` | float | Beta-Binomial posterior mean (history only) |
| `p_final` | float 0–1 | **probability of appearing on the upcoming exam** |
| `ci80_low`, `ci80_high` | float | 80% interval |
| `signal` | enum | `fixed`, `rotating`, `rising`, `fading`, `occasional`, `never_asked`, `new_in_syllabus`, `few_data` |
| `trend` | enum | `up`, `down`, `stable`, `n/a` |
| `expected_level` | enum/blank | from course_signals |
| `course_signal` | str | e.g. `theory;practice:3` |
| `teacher_statement` | enum | `none`, `in`, `out`, `emphasized` |
| `confidence` | enum | `high`, `medium`, `low` |
| `tier` | enum | `tier1` (≥0.60), `tier2` (≥0.35), `tier3` (≥0.15), `low` |
| `expected_points` | float | p_final × typical points: use it to weigh study time |
| `example_past_question` | str | `sitting Qn: text`, real evidence |
| `rationale` | str | the "why" message, in the student's language |

**How plan-maker should use it.**
- Allocate study time roughly in proportion to `expected_points`, adjusted for the student's current mastery.
- Schedule all `tier1` items first. Never drop a `low` item that is in scope: give it light review.
- Treat `is_proof=yes` items as "understand and reproduce the argument" tasks.
- Show the `rationale` when explaining priorities.
- Low `confidence` means: hedge, and cover the next tier too.
- `confidence` measures the width of the 80% interval and the amount of history (low: no backtest, fewer than 4 eligible sittings or width > 0.5; high: 6+ sittings and width ≤ 0.35). Because a Beta interval is widest around p = 0.5, a frequently-but-not-always asked item is often *less* confident than a rarely asked one. That is intended: the uncertain middle is what plan-maker hedges.

### `predictions.json`

```json
{
  "meta": {
    "schema_version": "1.0",
    "course": "...", "institution": "...", "evaluation": "P1", "also_used": {"R1": 0.7},
    "exam_date": "YYYY-MM-DD", "generated_on": "YYYY-MM-DD", "current_setter": "...",
    "sittings_used": [{"sitting_id": "...", "date": "...", "setter": "...", "source_type": "...", "partial": false, "primary": true}],
    "params": {"gamma": 0.8, "lambda_markov": 0.5, "markov_c": 2.0, "constraint": true},
    "prior_strength_k": 2.1,
    "exam_size_constraint": {"expected_items": 4.4, "sum_p_final": 4.4, "logit_shift": -0.3},
    "repeat_rate": 0.05,
    "backtest": {"blind_default": {}, "walk_forward": {}, "tuned_in_sample": {}},
    "excluded_out_of_scope": ["ITEM_ID", "..."],
    "warnings": ["..."]
  },
  "items": [ /* same objects as predictions.csv rows */ ],
  "blueprint": [ /* same objects as exam_blueprint.csv rows */ ]
}
```

`backtest` is `null` when no backtest could be run.

### `exam_blueprint.csv`: hand-off to teacher-math

The slots of one real exam (the most recent, or the one passed with `--blueprint-sitting`), filled with the most likely items. The items are chosen first: the top items by p_final, one for each slot, and when the model exam had proof slots, that many proofs (the most probable ones). Then each goes to the slot where it usually sits: same section first (multiple choice vs development), then same number. So a tier 1 item is never left out for a less likely one that "usually goes there".

| Column | Meaning |
|---|---|
| `q_no`, `section`, `points` | slot as in the latest real exam |
| `item_id`, `topic`, `exercise_type`, `is_proof`, `p_final` | chosen item |
| `alternatives` | next 2 candidates, `ITEM(p)` separated by `;` |

**How teacher-math should use it.**
- Exam 1 = the blueprint.
- Later exams swap in the `alternatives` and lower-ranked tier1/tier2 items.
- Keep the real exam's points and structure.

### `topic_weights.csv`

The columns are `unit, topic, avg_share_pct, sittings_with_topic`, then one column per sitting with that topic's points. A blank cell means the topic was not in the syllabus for that sitting.

### `backtest.json`, `backtest_log.md`

These hold the scores for each held-out sitting and the calibration tables (see `statistical-model.md` §9). In `backtest_log.md`, write one diagnosis line per miss.
