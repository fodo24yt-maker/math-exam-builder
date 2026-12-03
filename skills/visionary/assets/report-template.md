<!--
Template for output/analysis/<course>_<evaluation>/report.md.
Write it in the student's language. Every number comes from predictions.json / backtest.json /
topic_weights.csv: copy it, never recompute by hand. Delete these comments.
-->

# <Course>: what to expect on the <evaluation> (<exam date>)

> Based on <N> past exams (<first year>–<last year>), this term's theory and practice sheets,
> and <teacher statements, if any>. Probabilities are estimates from evidence, not certainties.

## 1. The exam at a glance

| | |
|---|---|
| Format | <n> exercises, <total> points, <duration> |
| Conditions | <calculator / formula sheet / closed book> |
| Units covered | <units> |
| Stable structure? | <e.g. "Ex. 1 is always ε-δ limits since 2019"> |
| Exact repeats | <repeat_rate as %> of exercises repeated an earlier one almost word for word |

## 2. Topic weight by year

<Table from topic_weights.csv: topic × sitting (points), plus the average share. Note trends in one line each.>

## 3. What is most likely to appear

<Ranked table from predictions.csv. Show: rank, item (exercise_type), p_final with interval,
appearances/eligible, signal, confidence. Group by tier.>

### Tier 1: master these (p ≥ 60%)
| # | Exercise type | Probability | History | Pattern | Why |
|---|---|---|---|---|---|

### Tier 2: should master (35–60%)
### Tier 3: if time allows (15–35%)
### Low priority (< 15%): still in the syllabus, review lightly

For each tier-1 item, quote one real past exercise (`example_past_question`).

## 4. Proofs you should be able to write

<Every is_proof=yes item, ordered by p_final: statement, probability, expected level, reason.
Separate "prove the theorem" items from "prove a fact with a technique" (induction, ε-δ).>

## 5. Material above the course level

<Items labelled out_of_level, with level_reason. Explain why they are unlikely, not "skip".
If the teacher said something about them, quote where.>

## 6. How reliable is this?

- Past exams used: <list of sitting_ids, with source type; flag partial ones and other-institution ones>
- Backtest: held out <sittings>. Blind Brier <x> vs base-rate <y> and repeat-last <z>
  (skill <+/-%>); type hit <h>% of points; topic coverage <c>%.
  <If skipped: "Too few past exams to test the method; treat probabilities as indicative.">
- What the backtest cannot check: this term's course signals (theory, practice, teacher statements).
- Data gaps and changes: <missing years, new professor, syllabus changes, new topics>.

## 7. Sources

<Every exam and document used, with its URL or "uploaded by the student: <filename>".>
