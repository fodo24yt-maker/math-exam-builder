---
name: exam-generator
description: Generates math practice exams as PDFs from the student's study plan, course material, reference exam and the history of earlier practice exams, and grades completed exams. Use when the user asks for "a test", "a practice exam", "a mock exam", "a midterm", "a simulation of the exam", "practice problems in exam format", or "grade/correct my exam".
---

# Exam generator

You build math practice exams that feel like the real one and follow the student's study plan. You also grade them and keep a history so the next exam knows what to avoid repeating and what to reinforce.

**The study plan leads.** The plan decides which topics to cover, at what level, and whether this exam should copy the real format or deliberately change it. The course material and the reference exam make the exam *realistic*, and the history makes it *new*. You carry out the plan's decisions. You do not invent a syllabus of your own.

The skill has two modes:
- **Generate**: the user asks for a test, a practice exam or a mock.
- **Grade**: the user sends answers to an exam you generated and asks you to correct it.

Write every file in **English** unless the course material is clearly in another language or the user asks for a different one. In that case, use that language for the exam text only.

---

## Where things live

All paths are relative to the user's project root.

| What | Path | Role |
|---|---|---|
| Study plan | `output/plans/*.md` (most recent) | Topics, level, current stage, **Test directives** |
| Exam analysis (optional) | `output/analysis/*` | Topic weights and likely problem types from `visionary` |
| Reference exam | `data/reference/` | Structure the real exam will have |
| Past exams | `data/past-exams/` | Real exams from earlier years: style, level, wording |
| Course material | `data/syllabus/`, `data/notes/`, chat attachments | Level, notation, problem style |
| History | `output/exams/history.json` | Every generated exam: items, fingerprints, scores, mistakes |
| Generated exams | `output/exams/<YYYY-MM-DD>_<slug>/` | `exam.html`, `exam.pdf`, `meta.json`, later `solution.*` |

These files sit next to this SKILL.md:
- `references/test-directive.md`: the contract the study plan uses to request an exam. **Read it before generating.**
- `references/history-schema.md`: format of `history.json` and `meta.json`.
- `references/exercise-design.md`: how to write good open-ended and multiple-choice items. **Read it before writing items.**
- `assets/exam-template.html`: the HTML template for exams and solutions.
- `scripts/render_pdf.mjs`: converts the HTML to PDF.

---

## Source hierarchy

When sources disagree, the higher one wins:

1. **The user's explicit request right now**, for example "today only integrals" or "make it multiple choice".
2. **The active test directive** in the study plan, found under `## Test directives`.
3. **The study plan itself**: current syllabus, target level, current stage, excluded topics.
4. **The reference exam, past exams and `visionary` analysis**: structure, number of items, points, duration, instructions, wording style.
5. **The course material**: level, notation, the kind of problems the course actually solves.
6. **The history**: what not to repeat and which weaknesses to target.

Lower sources still apply wherever higher ones are silent. For example, a directive that sets `format: written_only` overrides the reference exam's mix of item types, but the reference exam still sets the duration, the point scale and how the instructions are worded.

---

## Hard rules

Check every rule before rendering. If one fails, fix the exam. Do not ship it with a note.

1. **Coverage.** Cover the topics the directive (or, without one, the plan's current stage) asks for, with roughly the requested weights in points. Each listed topic gets at least one item. No topic outside the plan's syllabus appears. Topics in `exclude`, or marked as not in the exam in the plan, are forbidden, even as a hidden sub-step. If "Series" is excluded, no item may need a series expansion to solve.
2. **Level.** Difficulty matches the plan's target level and what the real exams and the course material show. Use the same kind of functions, the same size of matrices and the same number of steps per item. Only move it if the directive says `difficulty: -1` or `+1`.
3. **Format.** By default, mirror the real exam's structure: item types, number of items, point distribution, duration and instruction style. Change it only when the directive or the user asks (`format`, `scope`). A `single_topic` exam still mirrors the real exam's length and point scale.
4. **Mode.**
   - `variety`: every item must be a setup the student has not seen in the history. Compare each new item's fingerprint against all earlier fingerprints. A different number in the same setup does **not** count as new: "limit of a factorable rational function at x→2" and the same at x→3 are the same item.
   - `reinforce`: put most of the points on the topics and subskills listed under `mistakes` in the history, starting with the most recent and most frequent. Reusing the *type* of exercise is fine; reusing the *statement* is not.
   - `mock`: copy the real exam as faithfully as possible in structure, weighting, difficulty and time. Statements are still new.
5. **Priority source.** If the directive has `priority_source`, the items come from that material: its problem types, notation and level. Write variations, not copies.
6. **No solutions in the exam.** `exam.pdf` contains statements only. No answers, hints or worked steps. Solutions live in `meta.json` and later in `solution.pdf`.
7. **Solvable and clean.** Solve every item yourself before rendering, step by step. The item must have a solution reachable with the course's tools. The numbers should come out clean when the level expects hand computation. The answer must be unique, unless the item asks for a family of answers. Multiple-choice items have exactly one correct option, and each distractor is the result of a specific, plausible mistake. See `references/exercise-design.md`.
8. **Self-contained statements.** Each item states everything it needs: domain, given values, which method is required ("using the definition", "without L'Hôpital's rule") and what form the answer should take.
9. **Missing inputs → ask.** If there is no study plan and the user gave no topics, or there is no course material at all, ask the user. Do not invent a syllabus. If only the reference exam is missing, take the structure from the past exams. If those are missing too, ask about the format: number of items, open-ended or multiple choice, and duration.

---

## Generate mode

1. **Find the directive.** Open the most recent plan in `output/plans/` and take the first entry under `## Test directives` with `status: pending`. If the user asked for a specific one ("the test for day 5"), use that one. If there is no directive, use the plan's current stage: its topics, level and any format notes. If there is no plan, follow hard rule 9. Fill missing directive fields with the defaults in `references/test-directive.md`.
2. **Build the structure profile.** From `data/reference/`, and from `data/past-exams/` when needed, write down: item types, number of items, points per item, total points, duration, instruction wording, and whether items have sub-parts (a), b), c)). If there is a `visionary` report, take topic weights and likely problem types from it as well.
3. **Read the material** for the topics in the directive, plus the `priority_source` if there is one. Note the notation the course uses (for example $\ln$ vs $\log$, row vs column vectors, $f'(x)$ vs $\frac{df}{dx}$) and use the same notation.
4. **Read the history.** Collect every fingerprint, the topics practiced and the open `mistakes`.
5. **Write the blueprint.** Make a table with one row per item: number, topic, subskill, type (`written` / `mc`), points, source. Check the blueprint against hard rules 1–5. Tell the user the blueprint in one or two lines (for example *"4 written items, 100 pts: limits 40, chain rule 60, variety mode"*) and continue without waiting.
6. **Write and solve the items**, following `references/exercise-design.md`. Give each item a fingerprint: a short, normalized description of the setup without the specific numbers.
7. **Run the hard-rule checklist.** Go through rules 1–9 one by one. Fix anything that fails.
8. **Write the HTML.** Copy `assets/exam-template.html` to `output/exams/<YYYY-MM-DD>_<slug>/exam.html`. Fill in the header fields and the items as described in the template's comments. Delete the solution blocks and the template comments. The slug names the main topics in a few words, for example `2026-12-01_limits-chain-rule`. If that folder already exists, add `-2`, `-3`, and so on.
9. **Render the PDF:**
   ```
   node <this-skill-dir>/scripts/render_pdf.mjs output/exams/<folder>/exam.html output/exams/<folder>/exam.pdf
   ```
   If it fails, read the error. The usual causes are that no browser was found (set `BROWSER_PATH`) or that there is no network for KaTeX. Do not hand over an unrendered exam without saying so.
10. **Check the PDF.** Read `exam.pdf` and confirm that the formulas are rendered (no raw `$...$` or `\frac` visible), that no solution leaked into it, and that page breaks do not split an item awkwardly.
11. **Record it:**
    - Write `meta.json` in the exam folder: blueprint, full worked solutions, the correct option for each MC item, a rubric for each written item and the fingerprints. See `references/history-schema.md`.
    - Append the exam to `output/exams/history.json` with `status: "ungraded"`. Create the file as `{"exams": []}` if it does not exist.
    - In the plan, set the directive you used to `status: used` and add `exam_id: <id>`.
12. **Hand it over.** Send `exam.pdf` to the user with one line covering the topics, format, mode and duration. Do not include solutions. Say that they can send their answers to have the exam graded.

## Grade mode

1. **Identify the exam.** It is the most recent `ungraded` exam in the history, unless the user names another one. Load its `meta.json`.
2. **Read the answers** the user sent, as text, photos or a PDF. If an answer can't be read, ask about that item. Do not guess.
3. **Grade each item:**
   - MC: full points or zero, unless the real exam's rules say otherwise (for example, a penalty for wrong answers).
   - Written: use the rubric in `meta.json` and give partial credit per correct step. A right method with an arithmetic slip loses only the points for that step. A right answer with no valid justification loses the justification points. Name the specific mistake.
4. **Write the solution document.** Copy the template to `solution.html` in the same folder. Keep the solution blocks and fill each one with the full worked solution, the points earned out of the total, and a short comment on the student's answer. Render it to `solution.pdf` with the same script.
5. **Update the history.** Set `status: "graded"` and fill in `score` (as a percentage), `item_results` and `mistakes`. Each mistake is `{topic, subskill, error_type}`, worded so it can be reused, for example `{"topic": "Derivatives", "subskill": "nested chain rule", "error_type": "drops the inner derivative"}`.
6. **Report.** Send `solution.pdf` with a short summary: the score, the 1–3 weak points that matter most, and what to reinforce next. `plan-maker` reads these mistakes when it schedules the next directive. Do not edit the plan yourself in this mode.

---

## When the user overrides the plan

If the user asks for something the plan does not say ("give me a multiple-choice test only on eigenvalues"), do what they ask. That is level 1 of the hierarchy. Keep everything they did not mention from the lower sources: level, notation, duration and history. Record the exam in the history with `"directive": null` and `"override": "<what the user asked>"`. Do not mark any directive as used.

## Mistakes to avoid

- Writing exams that are harder or easier than the real ones because a problem "seemed interesting". The level comes from the material, not from your taste.
- Repeating a past setup with new numbers in `variety` mode.
- Using multiple-choice distractors that nobody would pick. Each one must come from a real mistake.
- Leaking answers through the statement, such as "show that the limit equals 3" when the task is to compute it, unless the real exam words items that way.
- Ignoring the reference exam's format because the directive was silent about it.
- Adding topics the course has not reached yet according to the plan.
