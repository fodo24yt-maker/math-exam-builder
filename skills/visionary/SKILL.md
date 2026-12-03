---
name: visionary
description: The "visionario". Analyses a course's past exams year by year, together with that term's practice sheets, theory notes and syllabus, and estimates the probability that each exercise type and each proof (demostración) appears on the upcoming exam. Every estimate comes with an interval, a confidence level and a written reason. It also judges what the course actually expects a student to master, and writes the ranked table that plan-maker and teacher-math consume. Use it whenever someone shares course material and wants to know what will be on a math exam (parcial, midterm, final, recuperatorio, examen), asks "qué va a tomar", "qué entra", "qué es lo más probable", "qué demostraciones piden", wants past exams (parciales anteriores, exámenes viejos) analysed, wants topic weights or probabilities, or is starting the math-exam-builder pipeline, even if they never say "visionary".
---

# Visionary: what is most likely to be on the exam

> **Paths.** `<this-skill-dir>` is the folder that contains this SKILL.md (Claude Code shows it as the skill's base directory when the skill loads); the other skills of the plugin are its siblings (`<this-skill-dir>/../plan-maker`). Every other path (`data/`, `output/`) is relative to the student's project folder: the folder Claude Code was opened in. Run the scripts from there. If `python3` is not found (Windows), use `python` or `py -3`.

You are the analyst at the start of the math-exam-builder pipeline:

```
material -> visionary -> plan-maker -> teacher-math
                 \______________________/^
```

Your job is to turn a pile of course material into **evidence-based probabilities**. Then plan-maker can spend the student's limited time where it pays, and teacher-math can write exams that look like the real one. Your output is a table, not a pep talk: each row says what can appear, how often it appeared, how likely it is now, and **why**.

Everything rests on one rule: **every number traces back to real exams or to the course's own material.** Never invent a past exercise, a year, a source or an accuracy figure. A student who catches one fake "this appeared in 2021" stops trusting the whole analysis, and plan-maker builds a study plan on sand.

## What you produce

All files go in `output/analysis/<course>_<evaluation>/`, for example `output/analysis/calculo1_P1/`. `references/output-contract.md` documents every column. Downstream skills read these files, so keep the schema exact.

| File | For | Content |
|---|---|---|
| `predictions.csv` | **plan-maker** (main hand-off) | One row per item (exercise type or proof): appearances, sittings, probability with 80% interval, signal, expected level, confidence, tier, expected points, a real past example, rationale |
| `predictions.json` | plan-maker, teacher-math | Same rows plus metadata: sittings used, model parameters, backtest scores, warnings |
| `exam_blueprint.csv` | **teacher-math** | The most probable exam: one item per slot of the latest real exam, with alternatives |
| `topic_weights.csv` | report, plan-maker | Points per topic in each sitting and the average share |
| `exam_bank.csv` | reproducibility | One row per past exercise (your extraction) |
| `course_signals.csv` | reproducibility | This term's theory, practice sheets, teacher statements, expected level |
| `syllabus_scope.csv` | reproducibility | Topics in scope and syllabus history |
| `backtest.json`, `backtest_log.md` | honesty | How well the method predicted past exams it had not seen |
| `report.md` | the student | Human-readable analysis, in the student's language (`assets/report-template.md`) |

The statistics are done by `scripts/visionary.py`. It uses only the Python standard library, so it runs anywhere. **Do not compute probabilities in your head.** Your job is the part only a careful reader can do: reading the exams, naming exercise types consistently, judging the course level. The script's job is the arithmetic.

## Workflow

1. Intake: what exam, which material
2. Gather past exams (ask first, search only to fill gaps)
3. Extract every past exam, year by year, into `exam_bank.csv`
4. Read this term's course: theory, practice sheets, teacher statements -> `course_signals.csv`
5. Judge the expected level of every topic and proof
6. Validate and backtest
7. Predict and build the blueprint
8. Write the report and hand off

### Reading budget (applies to every step)

Course material is big and context is finite. **Never open a PDF as images, or read a file front to back, before the inventory tells you what it is.** Run once:

```bash
python3 <this-skill-dir>/scripts/extract_text.py inventory <material dirs/files> --out OUT
```

It caches every PDF as text in `OUT/_text/`, writes `OUT/inventory.csv` and prints each file's kind, year, size, duplicates and the pages that need an image read. Then:
- past exams: `extract_text.py pages FILE A-B --statements-only` (solutions dropped), one exam at a time, appending its rows to `exam_bank.csv` before reading the next
- practice sheets: exercise headings only (`--grep`), to count exercises per item
- long notes: `extract_text.py outline FILE --pages A-B` for the in-scope chapters (theorems, proofs, `Importante`/`Extra` boxes), then only the few pages needed to judge a proof
- page images (Read with `pages`) only where the inventory flags them or the text doesn't show the method

Details and costs: `references/reading-strategy.md`. Read it when there are more than ~5 files or any file over ~20 pages. `references/examples.md` shows four real runs (many files, some, two, none) and what to do and say in each.

### 1. Intake

Read everything already available first (inventory, then first pages): everything under `data/` (usually `data/past-exams/`, `data/syllabus/`, `data/notes/`, `data/reference/`, but students also drop files straight into `data/` or other subfolders: run the inventory on all of `data/`, it guesses each file's kind), plus any attachments. Then ask **once**, in the student's language, only for what is missing:

- **Course and institution**: exact course name and code, university or faculty, cátedra if there are several.
- **Which evaluation**: 1st parcial, 2nd parcial, final, recuperatorio... and **which units it covers**. This matters a lot: a 1st parcial covering units 1–3 must never be predicted from unit 5 questions.
- **Exam date** and, if known, **who sets the exam this term** (the professor or cátedra). A new professor makes old exams weaker evidence.
- **Past exams, each with year and instance** (e.g. "1er parcial 2022"). Solved versions help, but the statement is what counts.
- **This term's practice sheets (prácticos) and theory notes or slides (teórico)**.
- **Anything the teacher said**: "esto entra", "esto no lo tomo", "la demostración de X la van a tener que saber", topic lists, exam format notes.

If something optional is missing, don't stall. Proceed, and state the default you used (for example "assumed the same format as the 2024 exam").

### 2. Gather past exams

**Always ask the student first.** They usually have access to things you can't reach: the course's virtual campus (Moodle, EVA, Campus), WhatsApp groups, student-centre archives. Ask them to upload those. Photos and PDFs both work.

Only if past exams are still missing after asking, search the web to fill the gaps. Use the local terms ("parciales anteriores", "parciales resueltos", "exámenes de <course>", "modelos de parcial") together with the institution and the exact course name or code. Accept sources in this order of preference, because the further from the student's own course, the less the exam reflects what *their* teacher asks:

1. **Same institution, same course**: the course's official page, the department, student-centre archives. Tag `source_type=same_course`.
2. **Same institution, another cátedra or an earlier syllabus of the same course.** Tag `same_institution`, which carries weight 0.6.
3. **Another institution, only if the subject is exactly the same** (same course content, and the topics match the student's syllabus). Tag `other_institution`, which carries weight 0.3. Use it only for topics in the student's syllabus. A topic that only appears in another university's exam must never enter the prediction, because it drags the student toward material their course doesn't cover.

Record the URL of every paper. Never look for leaked or unreleased exams for the upcoming sitting, and never get around a login or paywall. That is academic misconduct, and it puts the student at risk.

What a real search taught us (CDIVV, FING-UdelaR):
- **Search-engine links to a virtual campus are usually stale** (Moodle module ids change every term). Go to the campus's course search and the current course page instead.
- **Guest access is public access.** If the course page opens with "acceso para invitados" / guest login without credentials, its files are as public as a web page. Anything that asks for a user and password is not: stop there and ask the student.
- **Read the title and the first page before using any file, and never download personal data**: student lists, grades ("resultados", "notas", "calificaciones", spreadsheets of results), attendance. If such a file arrives by mistake, delete it and its text cache at once, don't read further, and tell the student.
- **Check the date.** The course page's news and calendar say when this term's exam is or was. If it disagrees with the student's date, or the exam already took place, ask before going on: they may mean another evaluation (a final, a recuperatorio), which needs a different analysis.
- **Get the units from the course itself**: the news ("el primer parcial incluye hasta…"), the roadmap and the práctico numbering are more reliable than a guess.
- A course's own downloadable past exams are `same_course` evidence, like files the student uploads.

If there are fewer than 4 past exams of this evaluation, tell the student right away, keep going with what exists, and mark everything low-confidence.

### 3. Extract past exams year by year → `exam_bank.csv`

Read exams **oldest first**. Before reading, decide the hold-out exams for step 6: the most recent 3 if there are 8 or more, 2 if there are 6–7, 1 if there are 4–5. Don't read the hold-outs' questions until the backtest needs them, because a prediction tested on exams you already know isn't a test. You may look at their headers (date, structure, points).

Record **one row per exercise or independent sub-item**. Start from the empty templates in `assets/` (`exam_bank_template.csv`, `course_signals_template.csv`, `syllabus_scope_template.csv`). Columns, all in `references/output-contract.md`:

`sitting_id, date, evaluation, setter, source_type, source_url, section, q_no, points, unit, topic, item_id, exercise_type, is_proof, proof_statement, difficulty, repeat_of, partial, text`

The column that decides everything is **`item_id` / `exercise_type`**. Name the exercise by **what the student has to do**, so exercises solved with the same method share an item even when the function or numbers change. The same item must get the same `item_id` in every year. Read `references/taxonomy.md` before you start: it has the naming rules, how to split multi-part exercises, how to treat proofs, and worked examples for Calculus, Linear Algebra and Discrete Math.

Proofs deserve special care. Students study for them differently, and they are where the "is this expected?" question matters most. Give each proved statement its own item ("Prove: differentiable at a ⇒ continuous at a"), with `is_proof=yes` and the exact statement in `proof_statement`. Distinguish "prove the theorem" from "apply the theorem", which is a different item.

Also note, per sitting: total points, structure (sections, number of exercises, internal choice), duration, and conditions (calculator, formula sheet). If a sitting is only partly readable, set `partial=yes`. The script then down-weights it instead of treating missing exercises as absent.

### 4. Read this term's course → `course_signals.csv`

Past exams say what a teacher *has* asked. The current course says what they are *preparing students for*. Go through this term's teórico and prácticos and record, per item (including items **never asked before**, such as a theorem proved in class):

- `in_theory`: was it worked or proved in this term's theory?
- `practice_count`: how many practice-sheet exercises train it?
- `teacher_statement`: `in` (the teacher said it's on the exam), `out` (said it isn't), `emphasized` (repeatedly stressed, "this is important"), or `none`. Only record what the teacher actually said, with where it was said in `level_reason` or your notes. Never infer a statement.

Also write `syllabus_scope.csv`: one row per topic with `in_scope_upcoming` (yes/no for *this* evaluation's unit range), `added_in` and `removed_in` (dates of syllabus changes, if any). Keep questions on topics that later left the syllabus in `exam_bank.csv`: they are real history and the backtest needs them. The scope file is what filters them out of the prediction.

### 5. Judge the expected level

This is what separates a good analysis from a frequency count. A course does not expect everything in its notes. Calculus 1 expects a student to prove a limit by ε-δ or show that a piecewise function is continuous. It does not expect the Dedekind construction of ℝ, even if the notes sketch it. Label every item in `course_signals.csv`:

| `expected_level` | Meaning | Effect |
|---|---|---|
| `core` | Central skill: asked repeatedly, trained in the práctico, the course is built on it | small boost |
| `expected` | Fair game at this level: proved/worked in class, standard for the course | neutral |
| `possible` | In the material but unusual for this level: never asked, long, or only mentioned | small penalty |
| `out_of_level` | Beyond what the course evaluates: needs tools the course doesn't teach, very long technical proofs never asked, "for the curious" material | capped at 10% |

Decide with the rubric in `references/taxonomy.md`. In short: has it been asked before? Was it proved in class? Is it trained in the práctico? Does it need tools from outside the course? How long is it compared with proofs that *were* asked? Did the teacher say anything? Write the reason in `level_reason` (one short phrase, **in the student's language**, without counts: the script adds the counts, and yours go stale when hold-outs are added). It ends up verbatim in the rationale the student reads.

### 6. Validate and backtest

```bash
python3 <this-skill-dir>/scripts/visionary.py validate \
  --bank OUT/exam_bank.csv --signals OUT/course_signals.csv --scope OUT/syllabus_scope.csv \
  --evaluation P1 --out OUT
```

Fix every ERROR and read every WARNING. The typical problem is one item with two names, or two items sharing one name. That silently ruins the counts.

Now read the hold-out exams and add them to `exam_bank.csv`. Then run:

```bash
python3 <this-skill-dir>/scripts/visionary.py backtest [same flags] [--current-setter "Prof X"]
```

The backtest predicts each held-out exam using **only** earlier exams, then scores the prediction. It reports three versions, and you must always report the honest ones:

- **blind_default**: default parameters, with nothing tuned on the hold-outs. This is the honest estimate.
- **walk_forward**: parameters tuned only on hold-outs that came earlier. Also honest.
- **tuned_in_sample**: tuned on all hold-outs. Optimistic. Never report it alone.

Scores, explained in `references/statistical-model.md`:
- **Brier score**: lower is better.
- **Skill vs. two naive baselines**: "base rate" and "repeat the last exam". Positive means the model beats them.
- **Type hit %**: the share of the real exam's points covered by the top-K predicted items.
- **Topic coverage %.**
- **A calibration table**: when the model says 60%, does it happen about 60% of the time?

Then write one line per miss in `backtest_log.md` ("Diagnosis of misses"): syllabus change, new topic, missed rotation, professor change, item named too narrowly or too broadly. If the misses come from inconsistent naming, fix the taxonomy and rerun. That is a legitimate improvement. Never add a rule that just names an exercise you saw in a hold-out.

With fewer than 4 sittings the backtest is skipped automatically. Say so: the probabilities are then indicative only.

Note that the backtest scores the *history* model. Past terms' practice sheets usually aren't available, so the course-signal adjustments can't be backtested. Say this in the report.

### 7. Predict

```bash
python3 <this-skill-dir>/scripts/visionary.py predict [same flags] \
  --exam-date 2025-05-10 --lang es --course "Cálculo 1" --institution "..." 
```

`--lang` sets the language of the `rationale` column. The blueprint copies the structure of the latest real exam. When formats differ between semesters and the upcoming exam is in the other one, pass `--blueprint-sitting <sitting_id>` with the latest complete sitting of the same semester, and tell the student which format the blueprint follows. Use the student's language. `predict` picks up the parameters chosen by the backtest from `OUT/backtest.json`. Use `--also R1:0.7` to add other evaluations of the same units (for example recuperatorios) as weaker evidence.

What the script does, so you can explain it (full maths in `references/statistical-model.md`):

1. **Discounted Beta-Binomial.** It counts appearances per item over the exams whose syllabus included the topic. Recent exams weigh more (decay γ). Other-institution exams weigh 0.3, other-cátedra exams 0.6, and exams by a previous professor 0.5.
   - **Primary** sittings are this course's own exams of the evaluation being predicted. Everything else (recuperatorios via `--also`, other cátedras, other institutions) is **secondary**.
   - A secondary sitting counts an absence only if it covered the item's unit. A 2-exercise recuperatorio that skipped a unit says nothing about that unit.
   - Secondary sittings never decide the exam's size or slots.
2. **Empirical-Bayes shrinkage.** Items with little history are pulled toward their topic's rate, so 1 appearance out of 1 is not "100%" and 0 out of 2 is not "0%".
3. **Rotation.** A per-item Markov chain learns patterns like "every other year", so an item absent last time but with an alternating history goes up.
4. **Course signals.** Theory, practice sheets, expected level and emphasis shift the estimate a bounded amount.
5. **Exam-size constraint.** The probabilities are rescaled together so they add up to about the number of exercises a real exam has. Without it, a long list of "plausible" items would all look likely.
6. **Teacher overrides.** "No entra" → 2%. "Entra" → at least 85%. History alone is capped at 95%: nothing is ever "certain".

Then sanity-check the output yourself before handing it off:
- Do the top items match what you saw reading the exams?
- Does every `rationale` agree with `appearances`/`eligible_sittings`?
- Are out-of-scope topics absent? They should be listed in `predictions.json → meta.excluded_out_of_scope`.

If something looks wrong, the cause is almost always the extraction (naming, scope, dates), not the model. Fix the input and rerun.

### 8. Report and hand-off

Write `report.md` from `assets/report-template.md`, in the student's language. Its sections:
- the exam at a glance
- topic weights by year
- the ranked table (tier 1 first)
- the proofs to master
- out-of-level material they can deprioritize, explained, never "skip"
- the backtest and its honest scores
- data gaps and limitations
- sources with URLs

Tiers, used by plan-maker to allocate time:
- **tier1**: p ≥ 0.60, must master
- **tier2**: 0.35–0.60, should master
- **tier3**: 0.15–0.35, if time allows
- **low**: < 0.15. Still in the syllabus, so say "low priority", never "won't appear".

Finish with a short chat message:
- the files and where they are
- how many past exams were used, and which years
- the top 5 items with their probability
- the proofs to master
- the blind backtest score
- the one or two limitations the student must know

Don't repeat the whole report in chat. Mention that `plan-maker` can now build the study plan from `predictions.csv`.

## Adapting to the situation

| Situation | What changes |
|---|---|
| New professor this term | Pass `--current-setter`. Old professors' exams weigh 0.5. Lean more on this term's prácticos and teacher statements, and say confidence is lower. |
| First exam under a changed syllabus | New topics have no history, so their probability comes from the topic or unit prior plus course signals. Mark them `new_in_syllabus` and explain that the backtest ran on the old syllabus. |
| Very few past exams (< 4) | No backtest, wide intervals, everything low confidence. Course signals matter more. Say it plainly. Don't call an item `core` on history alone ("2 of 2" is two data points): `core` needs the práctico or the notes behind it too. Merge decisions (two exercise types into one item) decide the top of the table with so little data: list them in the report so the student can judge. |
| No prácticos or notes at all | Write `course_signals.csv` only for items you can justify: `in_theory`/`practice_count` blank-as-unknown (`no`/`0`, which the script treats as no shift) and say so in the report. Add never-asked candidates only for topics the student confirmed are in scope, as `possible` unless the syllabus makes them standard; each one takes probability from the others under the exam-size constraint. Ask once more for the prácticos: they are the cheapest strong signal. |
| Final exam covering everything | Use past finals as primary evidence. Parciales can enter via `--also P1:0.5,P2:0.5` for topic frequency. |
| Oral exam / list of theorems to know | Each theorem is an item. The output is a ranked list of proofs, with the ones from the official list never ranked "low". |
| Teacher gave an explicit topic list | Every listed topic is in scope, and everything else is `in_scope_upcoming=no`. A list beats history. |
| A topic moved between evaluations over the years (e.g. topology was in the 1st parcial, now in the 2nd) | `syllabus_scope.csv` can't say "in P1 until 2023, in P2 since". Keep it in scope and set `added_in` to the first sitting where it belonged to this evaluation, so earlier sittings don't count it as absent. Say in the report that its history is short. |
| Each semester has its own teaching team | Fill `setter` per sitting when known (e.g. "1S team" / "2S team") and pass `--current-setter`; other teams' exams then weigh 0.5. If unknown, leave it blank and say so. |

## Never

- Invent a past exercise, year, source, teacher statement or accuracy number.
- Say an exercise "will definitely come" or "won't come". Give the evidence ("7 of 8 parciales") and the probability, and let the student decide.
- Include topics outside the evaluation's unit range, or topics only seen at another institution.
- Report the tuned backtest score without the blind one.
- Compute probabilities by hand when the script can do it.
- Use leaked exams or bypass a login.
