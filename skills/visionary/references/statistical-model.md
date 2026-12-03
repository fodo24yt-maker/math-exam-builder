# The statistical model behind visionary

Read this when you need to explain a number to the student, or when you're deciding whether to override a default. The implementation is `scripts/visionary.py`. Constants named here are at the top of that file.

## Contents
1. The question being answered
2. Step 1: discounted counts
3. Step 2: Beta-Binomial with empirical-Bayes prior
4. Step 3: rotation (per-item Markov chain)
5. Step 4: course signals
6. Step 5: exam-size constraint
7. Step 6: overrides and caps
8. The 80% interval and confidence
9. Pattern labels
10. Backtest and scores
11. Worked example
12. Why these models (and sources)

## 1. The question

For each **item** *i* (an exercise type or a proof) and the upcoming sitting, estimate

> p_i = P(item *i* appears on the upcoming exam | past exams, this term's course)

Each item is a yes/no event per sitting. Exams are short (4–8 exercises) and the history is short (5–15 sittings), so the estimator must:
- not say 0% or 100% from a handful of observations
- favour recent exams without throwing old ones away
- notice alternation ("every other year")
- use what the course is teaching *this* term
- respect that an exam has only so many exercises

## 2. Discounted counts

Only sittings whose syllabus included the item's topic are **eligible** (`syllabus_scope.csv`: `added_in` ≤ date < `removed_in`). For eligible sitting *t* of age *a* (0 = most recent), the weight is

```
w_t = γ^a × source_weight × evaluation_weight × professor_weight × partial_weight
```

| Factor | Value |
|---|---|
| γ (recency decay) | default 0.8, chosen by backtest from {0.6, 0.7, 0.8, 0.9, 1.0} |
| source_weight | same_course 1.0, official 1.0, same_institution 0.6, other_institution 0.3 |
| evaluation_weight | 1.0 for the target evaluation; `--also R1:0.7` for others |
| professor_weight | 0.5 if `--current-setter` is given and the sitting's setter differs |
| partial_weight | 0.5 if the sitting is only partly readable |

Weighted successes s_i = Σ w_t·x_it and weighted trials n_i = Σ w_t, where x_it = 1 if the item appeared in sitting *t*.

**Primary vs. secondary sittings.**
- **Primary** = the evaluation being predicted, from this course (`source_type` same_course or official).
- **Secondary** = everything else: `--also` evaluations such as recuperatorios, other cátedras, other institutions. They are usually shorter or scoped differently. A 2-exercise recuperatorio that skipped continuity says nothing about continuity. So secondary sittings:
  - count an **absence** only if the sitting covered the item's **unit** (presences always count)
  - never enter the rotation chain (§4), the exam-size target (§6), the blueprint's slots or the topic-weights table
  - are never held out in the backtest; they can be training data for later hold-outs
- Age *a* counts primary sittings only, so a recuperatorio doesn't make older parciales "older".

The rationale lists secondary appearances separately ("also seen in secondary sources: 2023-R1"). The `appearances` / `eligible_sittings` columns count primary sittings only.

The decay is the same mechanism as discounted Thompson sampling (Raj & Kalyani, 2017): multiply old evidence by γ so the estimate follows a teacher whose habits drift.

## 3. Beta-Binomial with empirical-Bayes prior

Each item's appearance rate gets a Beta prior Beta(k·m, k·(1−m)):

- **Prior mean m** depends on whether the item has history:
  - **Item with history**: the leave-one-out appearance rate of *all other* items (global).
  - **Item with no history** (new topic, a theorem never examined): the leave-one-out rate of its **topic**, then its unit, then global. Here the topic rate is the best signal of how much that part of the course gets examined.
  - Leave-one-out keeps the item from being its own prior. The fallback is 0.25, and m is clamped to [0.02, 0.9].
  - The topic rate is not used for items with history because items inside a topic compete for the same slot. If "piecewise continuity" is asked every year, its siblings ("Bolzano", "classify discontinuities") are rare, and the topic rate would drag the fixed item down. The test fixture showed exactly that: a 5-of-6 item fell to 0.54.
- **Prior strength k** (pseudo-sittings): the method of moments over items with at least 2 weighted sittings, weighted by n. Take the n-weighted variance of the raw rates s/n, subtract the expected binomial noise m(1−m)·(#items)/Σn, and solve Var = m(1−m)/(k+1). Clamped to [1, 3]; Laplace's rule is k = 2. Items with almost no history are left out because their noise would make every difference between items look like chance, pushing k to its maximum.

The posterior is Beta(α, β) with α = s + k·m and β = n − s + k·(1−m), and

```
p_base = α / (α + β) = (s + k·m) / (n + k)
```

This is Laplace's rule of succession generalised: with m = 0.5 and k = 2 it is exactly (s+1)/(n+2). Its effect is **shrinkage**. An item seen 1 time in 1 sitting is pulled toward its topic's rate instead of reading 100%. An item never seen in 2 sittings keeps a small non-zero probability.

## 4. Rotation: a per-item Markov chain

Some teachers alternate: L'Hôpital one year, notable limits the next. Frequency alone sees both at about 50%. A first-order Markov chain on each item's own eligible history counts weighted transitions:

```
P(x_t = 1 | x_{t-1} = state) = (#(state→1) + c·p_base) / (#(state) + c),   c = 2
```

The chain uses the item's last state. The pseudo-count *c* shrinks the transition estimate toward p_base, so an item with 2 sittings of history barely moves. The two are blended:

```
p_dyn = (1 − λ)·p_base + λ·p_markov,   λ ∈ {0, 0.5, 1} chosen by backtest (default 0.5)
```

A per-item chain is used instead of a hazard model pooled over items. In a pooled model the "fixed" items, which appear every time, dominate the "appeared last time" events, so it would wrongly boost every item that appeared last time.

## 5. Course signals (current term only)

These are added on the logit scale. Each is bounded, and each is named in the rationale:

| Signal | Logit shift |
|---|---|
| `in_theory` (worked or proved in this term's teórico) | +0.4 |
| `practice_count` (exercises in this term's prácticos) | +0.15 each, up to 4 (+0.6) |
| `expected_level` core / expected / possible / out_of_level | +0.3 / 0 / −0.4 / −2.0 |
| `teacher_statement = emphasized` | +0.7 |

As a rough guide, +0.4 logit moves 50% → 60% and 20% → 27%. These signals nudge the estimate. They can't turn a never-asked item into a sure thing. Only an explicit teacher statement does that (step 6).

## 6. Exam-size constraint, overrides, caps

**Constraint.** Items compete for a few slots. The expected number of distinct items per exam, E, is the recency-weighted mean over the training sittings. One logit shift δ (found by bisection, |δ| ≤ 1.5) is added to every free item so that

```
Σ_i sigmoid(logit_i + δ) ≈ E − (number of teacher-confirmed items × 0.85)
```

This stops a long candidate list from looking uniformly likely. It also keeps the probabilities interpretable: their sum is the expected number of exercises.

**Overrides and caps**, applied after the shift:
- `out_of_level` → p ≤ 0.10
- teacher said "out" → p = 0.02
- teacher said "in" → p ≥ 0.85
- anything else → p ≤ 0.95, because history alone never justifies certainty

## 7. The 80% interval and confidence

The interval comes from the Beta(α, β) posterior: the 10% and 90% quantiles of 4000 seeded draws (`random.betavariate`). These are then moved by the same total logit shift as the point estimate (Markov blend + course + δ). It is an approximation. Its job is to show how much the history pins the item down: wide interval = little evidence.

Confidence:
- **high**: ≥ 6 eligible sittings, raw interval width ≤ 0.35, and a backtest was run
- **medium**: ≥ 4 eligible sittings and width ≤ 0.5
- **low**: everything else, and always when there is no backtest
- capped at **medium** when neither the blind nor the walk-forward backtest beats the base rate by a Brier skill of at least 0.01 (`BSS_MARGIN`): a tie with "each item's historical frequency" is no evidence that the model's extra parts help

## 8. Pattern labels (`signal` column)

These are computed from the unweighted eligible history:

| Label | Rule |
|---|---|
| `fixed` | appears in ≥ 70% of eligible sittings |
| `rotating` | ≥ 2 appearances, frequency between 30% and 70%, and it switches between present and absent in ≥ 70% of consecutive pairs |
| `rising` | rate in the last 3 sittings ≥ overall rate + 0.3, with ≥ 2 of the last 3 |
| `fading` | absent from the last 3 eligible sittings, present before |
| `never_asked` | ≥ 3 eligible sittings and never seen |
| `new_in_syllabus` | < 3 eligible sittings and the topic has an `added_in` date (or none at all) |
| `few_data` | < 3 eligible sittings, old topic |
| `occasional` | everything else |

`trend` compares the last 3 eligible sittings with the earlier ones: up / down / stable (±0.25), or n/a with fewer than 4 sittings.

## 9. Backtest and scores

**Rolling origin (walk-forward).** Sittings are sorted by date, and the most recent h are held out (h = 3 for ≥ 8 sittings, 2 for 6–7, 1 for 4–5, none below 4). Each hold-out is predicted from the sittings strictly before it, with the syllabus that applied on its date.

The candidates are the items seen in training. An item that first appears in the hold-out was unforeseeable. It is scored with p = 0.05 and listed as "unforeseen".

| Score | Meaning |
|---|---|
| Brier = mean (p − outcome)² | Proper scoring rule. 0 is perfect; always saying 50% scores 0.25. |
| Log loss | Proper scoring rule that punishes confident mistakes hard (p clipped to [0.01, 0.99]). |
| Baseline "base rate" | Laplace-smoothed frequency of each item, (x+1)/(n+2), with no recency, rotation or course |
| Baseline "repeat last" | 0.8 if the item was on the previous exam, else 0.1 |
| Brier Skill Score | 1 − Brier_model / Brier_baseline. Above 0 means the model beats that baseline. |
| Type hit % (points) | K = number of items on the real exam. Points of real exercises whose item was in the top-K predictions, ÷ total points. |
| Topic coverage % (points) | Same, matched by topic |
| Calibration | Hold-out predictions binned 0–30 / 30–60 / 60–100%, mean predicted vs. observed frequency |

Three versions are reported:
- **blind_default**: default parameters
- **walk_forward**: for hold-out j, the parameters that minimised Brier on hold-outs 1..j−1
- **tuned_in_sample**: the best grid point on all hold-outs. Optimistic, never reported alone. Its parameters are used for the final prediction only when there are at least 2 hold-outs and walk-forward scored better than blind by more than 0.002 Brier (`BRIER_MARGIN`; a smaller gap is a tie, and ties keep the defaults). Otherwise the prediction keeps the defaults: with one hold-out, the "best" parameters are fitted to a single exam and can move half the table across a tier boundary. `backtest.json → params_reason` says which case applied.

Proper scoring rules are used instead of "hit rate" alone because they reward *honest* probabilities. A model that says 95% for everything gets a great hit rate and a terrible Brier score.

**Limits to state in the report:**
- The backtest covers only the history model. Past terms' prácticos are usually missing, so course signals are untested.
- With 1–2 hold-outs, the scores are noisy.
- If the upcoming exam is the first under a new syllabus, the backtest overstates accuracy for the changed units.

## 10. Worked example

Item "Prove a limit with ε-δ". There are 8 eligible sittings, it appeared in all 8, and γ = 0.8:
- n = 1 + 0.8 + 0.64 + … + 0.8⁷ ≈ 4.16, and s = n.
- The other items appear about 55% of the time overall, so m = 0.55. Suppose k = 2.
- p_base = (4.16 + 1.1) / (4.16 + 2) ≈ 0.85.
- Markov: after "present" it was always present. The 7 transitions weigh 4.16 − 0.8⁷ ≈ 3.95, so p_markov ≈ (3.95 + 2·0.85)/(3.95 + 2) ≈ 0.95. With λ = 0.5, p_dyn ≈ 0.90.
- Course: proved in theory (+0.4), 3 práctico exercises (+0.45), core (+0.3), so the logit goes from 2.2 to 3.35.
- p ≈ 0.97, capped at **0.95**.

Rationale: "Appeared in 8 of 8 eligible sittings…; fixed: almost every sitting; worked/proved in this term's theory; 3 exercise(s) in this term's practice sheets; core skill… → p=0.95".

Item "Construct ℝ with Dedekind cuts". Never asked, sketched in the notes, labelled `out_of_level`:
- The prior is about 0.2. The −2.0 logit level shift and the +0.4 theory bonus bring it to about 0.05.
- It is capped at 0.10 anyway.
- The rationale says it is above the course level, and why.

## 11. Why these models (sources)

- **Beta-Binomial and the rule of succession**: a uniform Beta prior on a Bernoulli rate gives (s+1)/(n+2), and the prior parameters act as pseudo-counts. This is the standard small-sample remedy for 0% and 100% estimates.
- **Empirical-Bayes shrinkage**: fit the prior from the population of items (method of moments), then shrink each item toward it. This is the approach popularised for batting averages (D. Robinson, *Understanding empirical Bayes estimation using baseball statistics*), and it suits many items with few trials each.
- **Discounted Beta updating**: Raj & Kalyani (2017), *Taming non-stationary bandits: a Bayesian approach* (arXiv:1707.09727), multiply the Beta pseudo-counts by γ each round so old evidence fades.
- **Markov chains for sequences**: the first-order transition model captures "what comes after what". A semi-Markov or duration model would capture longer cycles, but the data here is too short to fit one reliably.
- **Brier score and log loss**: both are strictly proper scoring rules for binary forecasts. The Brier score decomposes into calibration and refinement, and log loss punishes overconfidence. Validate on data not used for fitting (scikit-learn calibration guide).
- **Ofqual, *Predicting predictability* (2020)**: a study of how predictable exam papers are from past papers. It is the reason the backtest is mandatory and blind scores are reported.
