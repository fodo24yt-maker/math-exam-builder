# Taxonomy: naming items and judging the expected level

Read this before extracting the first exam. Item naming decides whether the counts mean anything: the same skill must get the same `item_id` every year, and different skills must not share one.

## Contents
1. Unit → topic → item
2. Naming an item (`exercise_type`, `item_id`)
3. Splitting multi-part exercises
4. Proofs
5. Granularity check
6. Expected-level rubric
7. Worked examples by subject

## 1. Hierarchy

- **unit**: as the syllabus names it ("Unit 2: Limits and continuity"). Use the syllabus you are predicting for. If a topic moved between units, record it under its new unit in every year.
- **topic**: a syllabus topic ("limits", "continuity", "eigenvalues"). Use one spelling across all years. A renamed topic keeps a single name. The topic must match `syllabus_scope.csv`.
- **item**: what is counted. It is one *method* within a topic, or one *proof*.

## 2. Naming an item

Name an item by **what the student must do**, phrased as "<method> — <object>", so exercises solved the same way share it even when the numbers, the function or the wording change.

| Real exercise | `exercise_type` | `item_id` |
|---|---|---|
| Compute lim x→0 (sin 3x)/(5x) | Notable limits: sin u / u | `LIM_NOTABLE_SIN` |
| Compute lim x→∞ (1 + 2/x)^x | Notable limits: (1+1/u)^u → e | `LIM_NOTABLE_E` |
| Prove by definition that lim x→2 (3x−1) = 5 | Prove a limit by ε-δ definition | `LIM_EPS_DELTA` |
| Find a, b so that f (piecewise) is continuous at 1 | Continuity of piecewise function: find parameters | `CONT_PIECEWISE_PARAMS` |
| Show that x⁵ + x − 1 has a root in (0,1) | Bolzano: existence of a root | `CONT_BOLZANO_ROOT` |
| Classify the discontinuities of f | Classify discontinuities | `CONT_CLASSIFY_DISC` |

Rules:
- `item_id` is UPPER_SNAKE: topic prefix + method. Keep a running list while you extract, and reuse ids. Never mint a near-duplicate.
- Two exercises share an item if one solved example would teach both. If they need different key ideas (sin u/u vs. (1+1/u)^u), they are different items.
- Don't encode numbers, functions or years in the id.
- The `text` column keeps the real statement (or a faithful summary for long ones). The report quotes it as evidence.

## 3. Splitting multi-part exercises

- Split into separate rows when sub-parts test **different items** ("a) compute the limit, b) study continuity, c) prove Bolzano applies"). Give each its own points. If the exam only gives the total, split it evenly and note that.
- Keep one row when sub-parts are steps of the same method ("a) find the domain, b) the asymptotes, c) sketch": that is one item, "full function study").
- Internal choice ("do 2 of 3"): record every printed option. They are all real evidence of what the teacher asks.
- Same item twice in one exam: two rows with the same `item_id`. The script sums the points and counts the item once for that sitting.

## 4. Proofs (demostraciones)

Proofs are first-class items because students prepare them differently (by memorising and understanding a specific argument).

- One item per **statement**: `PROOF_DIFF_IMPLIES_CONT` with `proof_statement` = "If f is differentiable at a, then f is continuous at a". Set `is_proof=yes`.
- Distinguish:
  - **Prove the theorem** ("Demostrar el teorema de Rolle"): a proof item, `PROOF_ROLLE`.
  - **State the theorem** ("Enunciar Rolle"): a separate, lighter item, `STATE_ROLLE`. Use `is_proof=no`.
  - **Apply the theorem** ("Verify Rolle for f on [0,2]"): a method item, `DERIV_ROLLE_APPLY`.
  - **Prove a specific fact with a standard technique** ("prove by induction that Σ… = …", "prove with ε-δ that lim … = …"): a method item with `is_proof=yes`, named by technique, `IND_SUM_FORMULA` or `LIM_EPS_DELTA`. The statement changes every year but the skill doesn't.
- "Prove one of these two theorems": record both rows.
- Theorems proved in class but never asked still go into `course_signals.csv` as items. They are candidates, and their expected level decides how seriously to take them.

## 5. Granularity check

After extracting everything, look at the item list:

- **Too narrow**: many items that appear exactly once and share a method. Merge them, or nothing will ever look recurrent.
- **Too broad**: an item that appears in every exam because it swallows several methods ("limits"). Split it, or it will look certain and tell the student nothing.

A healthy list for a 5-exercise midterm with 8 years of history usually has 15–40 items, a handful of them fixed.

For large multiple-choice exams (30+ questions), use concept-level items ("chain rule — compute derivative") and don't record every question's text.

## 6. Expected-level rubric

The question is: *would this course's teacher reasonably expect a student at this level to produce this on the exam?* Answer it from evidence, in this order of strength:

1. **Teacher statement** ("esto entra", "no lo tomo", "esta demostración la tienen que saber"). Strongest. Record it in `teacher_statement`. The level follows from it.
2. **Asked before** in this course's exams. If it was asked, it is at least `expected`. If it was asked in most sittings, it is `core`.
3. **This term's teórico**: proved or worked in class in full → at least `expected`. Only mentioned, or "for the curious" → `possible` or `out_of_level`.
4. **This term's práctico**: trained with several exercises → `expected` or `core`.
5. **Tools and length**:
   - Needs results the course hasn't covered (measure theory in Calc 1, compactness arguments before the course reaches them) → `out_of_level`.
   - Much longer than any proof ever asked (several pages, many lemmas), never asked, not in the práctico → `out_of_level`.
6. **Course level and type**: what a course of this kind and year typically evaluates. Use it only to break ties, never to override evidence from 1–4.

| Level | Typical evidence |
|---|---|
| `core` | asked in most sittings, trained in the práctico, central to the unit |
| `expected` | proved or worked in class, standard for the course, asked at least occasionally or clearly trained |
| `possible` | in the material, but never asked and lightly treated; or long and rarely asked |
| `out_of_level` | beyond the course's tools or depth, never asked, only sketched or optional |

Write the deciding evidence in `level_reason`, in a few words: "proved in class + práctico 3", "never asked, 3-page proof, uses Heine-Borel".

## 7. Worked examples

**Calculus 1** (midterm on limits, continuity, derivatives)
- `core`: ε-δ proof of a specific limit; notable limits; continuity of a piecewise function; derivative by definition; chain rule computations; full function study.
- `expected`: proof that differentiable ⇒ continuous; proof of Rolle; Bolzano and intermediate value applications; the sandwich theorem used in a limit.
- `possible`: proof of the mean value theorem in full, if only stated in class; uniform continuity.
- `out_of_level`: construction of ℝ (Dedekind or Cauchy); proof of the completeness axiom's consequences from scratch; Heine-Borel; anything from real analysis courses.

**Calculus 2** (integrals, series, several variables)
- `core`: integration by parts or substitution; improper integral convergence; series convergence tests; partial derivatives and the chain rule.
- `expected`: proof of the fundamental theorem of calculus (if proved in class); comparison test proof sketch.
- `out_of_level`: Riemann-Lebesgue, uniform convergence theory (unless the course covers it).

**Linear Algebra**
- `core`: solve or discuss a system with a parameter; check subspace / basis / dimension; matrix of a linear map in given bases; eigenvalues and diagonalisation.
- `expected`: proof that eigenvectors of distinct eigenvalues are linearly independent; rank-nullity, proof or application.
- `out_of_level`: Jordan form proofs in a first course; abstract dual-space theory, if not taught.

**Discrete Math / Algebra**
- `core`: proof by induction; counting with combinations; solving congruences; gcd / Bézout with the Euclidean algorithm.
- `expected`: proof that √2 is irrational; proof of the infinitude of primes; properties of equivalence relations.
- `out_of_level`: proofs needing group theory not yet covered.

These are typical. The course's own evidence always wins over this list.
