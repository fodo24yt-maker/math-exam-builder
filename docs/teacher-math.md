# Using the exam generator

The `exam-generator` skill writes math practice exams as PDFs that follow your study plan, look like your real exam, and don't repeat what you have already practised. When you send your answers, it grades them and records your mistakes so later exams and plans can target them.

## 1. Put your material in place

| Folder | What goes there |
|---|---|
| `data/reference/` | **The reference exam**: the exam whose *structure* the real one will follow, such as last year's midterm or a model exam from the professor. Its number of items, item types, points, duration and instructions are copied by default. |
| `data/past-exams/` | Other real exams from earlier years. They set the style, level and wording. |
| `data/syllabus/` | The official topic list. |
| `data/notes/` | Class notes, problem sets and book chapters. They set the level and the notation. |
| `output/plans/` | Your study plan, written by `plan-maker` or by hand. |

You can also attach material directly in the chat.

## 2. Ask for an exam

Some examples:

- *"Make me a test."* Uses the next pending directive in your study plan.
- *"Make me the test for directive T04."*
- *"Give me a multiple-choice test only on eigenvalues."* Overrides the plan for this one exam.
- *"I want a full mock exam, same as the real one."*

The skill tells you the blueprint in a line (topics, points, format, mode), then writes:

```
output/exams/2026-12-01_limits-chain-rule/
  exam.pdf     ← the exam, no solutions
  exam.html
  meta.json    ← solutions and rubric (don't peek!)
```

## 3. Get it graded

Solve the exam, then send your answers as text, photos or a PDF: *"Grade my exam."* You get:

- `solution.pdf`: full worked solutions, your score per item, and a comment on each answer;
- an updated `output/exams/history.json` with your score and your mistakes by topic.

## 4. How the plan controls the exams

The study plan decides what each practice exam is for. It does that with a `## Test directives` section:

```yaml
- id: T04
  status: pending
  mode: reinforce          # variety | reinforce | mock
  format: written_only     # as_exam | written_only | mc_only | mixed
  scope: multi_topic       # single_topic | multi_topic
  topics:
    - {topic: "Integration by parts", weight: 60}
    - {topic: "Substitution", weight: 40}
  exclude: ["Improper integrals"]
  difficulty: as_exam      # -1 | as_exam | +1
  notes: "Only open-ended items; full justification."
```

- **variety**: new setups you haven't seen, compared against the history.
- **reinforce**: focus on the mistakes recorded in the history.
- **mock**: a faithful copy of the real exam's structure and timing.

The full specification is in [`skills/exam-generator/references/test-directive.md`](../skills/exam-generator/references/test-directive.md).

When sources disagree, the priority is: your request in chat → the test directive → the study plan → the reference and past exams → your notes → the history.

## 5. PDF rendering

Exams are HTML with KaTeX formulas, printed to PDF by headless Microsoft Edge or Google Chrome:

```
node skills/exam-generator/scripts/render_pdf.mjs <exam.html> <exam.pdf>
```

- It needs Node.js and Edge or Chrome. If the browser isn't found, set `BROWSER_PATH`.
- KaTeX loads from a CDN, so rendering needs an internet connection. Without one, formulas appear as raw `$...$`.
- On WSL, run the script with Windows Node, or install Chromium inside WSL.
