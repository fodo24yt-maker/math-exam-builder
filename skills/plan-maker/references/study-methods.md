# Study methods: what each session `kind` is for

plan-maker chooses the kind; teacher-math runs it (`<this-skill-dir>/../teacher-math/references/teaching.md`). Every kind is built on retrieval: the student attempts, recalls or writes before seeing anything.

## How plan-maker picks the kind

| Item | Level 0–1 | Level 2 | Level 3–4 |
|---|---|---|---|
| method | `learn` 40% → `practice` 60% | `practice` | `polish` |
| proof | `proof_understand` 50% → `proof_recall` 50% | `proof_recall` | `proof_polish` |

The level is the *effective* level: the student's level minus the penalty for open errors. When an item has two or more `practice` blocks and the effective level is at least 1, the last one becomes `interleave`. 25% of each item's time is kept for `review` / `proof_review` 2 and 5 study days after its core work ends. Items in the `low` planning tier get one `light` session; tier 1–2 items with 30 minutes or less keep one core session (`practice` or `polish`) instead. When time is short, `low` and tier 3 items share one grouped `light` session per topic (see allocation-model.md, "Grouped light review").

## Kinds

| `kind` | Purpose | Scheduled by plan-maker when |
|---|---|---|
| `learn` | First contact: worked example (asking before each step), then a similar exercise alone | level 0–1 method items |
| `why` | Understand why a method works when the student applies it mechanically | not scheduled directly; teacher-math runs it ad hoc, and it is the remedy for `concept` errors |
| `practice` | Faded practice: problems with hints, then independent ones | level 0–2 method items |
| `interleave` | The item mixed with earlier topics, method not named: learn to choose the method | last practice block of an item with several |
| `polish` | Timed exam-level exercises, graded with exam criteria | level 3–4 method items |
| `technique` | Multiple-choice / true-false strategy: elimination, testing values, counterexamples | once, about a third into the plan and always before the first practice exam, when the real exam has MC/TF sections (`--mc auto` reads the blueprint) |
| `drill` | Timed MC/TF set at exam pace, then every wrong option reviewed | the day before each practice exam after the technique session, same condition; not in plans of 6 study days or fewer |
| `proof_understand` | Statement, hypotheses, key idea, 3–6 step skeleton | level 0–1 proofs |
| `proof_recall` | Write the proof from memory on a blank page; graded on steps and hypotheses | level 0–2 proofs |
| `proof_polish` | `proof_recall` against the clock with full rigor | level 3–4 proofs |
| `review` / `proof_review` | Spaced retrieval: one exercise / the proof from memory, never rereading | 2 and 5 study days after the core work |
| `light` | One solved example, then one exercise: recognise it on the exam | `low` tier items, very short allocations |
| `weak_points` | Remedy for one open error `E<nnn>` (see below) | open errors, first study days |
| `final`, `final_proof` | Last study day: one quick exercise per tier 1 item, one recall per key proof | the last study day |
| `exam` | Practice exam from directive `T<nn>` (teacher-math Generate mode) | about every 4 study days |
| `exam_review` | Grade `T<nn>` if needed, go over every mistake | the day after each exam |
| `buffer` | Unallocated time: a missed session, or timed tier 1 practice | leftover minutes |

## Remedy by cause (`weak_points`)

The cause comes from the graded exam's mistake (`history.json`). Session gaps have no cause until teacher-math finds one.

| `cause` | Remedy written in `method` |
|---|---|
| `concept` | Re-teach the idea behind it (as in `why`), then two guided exercises |
| `method` | A mixed set where the method is not named; the student justifies each choice |
| `execution` | An accuracy drill of short exercises checked line by line, with a checking habit for this slip |
| `recall` | Retrieval: state the definition/theorem/formula from memory, use it in one exercise; flashcards for the rest |
| `time` | Timed short exercises of this type, then one at exam length against the clock |
| unknown | Redo the failed exercise type cold, then two fresh ones; find the cause and fix it |
