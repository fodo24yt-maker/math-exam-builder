# Using teacher-math

The `teacher-math` skill is the teacher you work with while you study. It does three things:

- **Study sessions.** It runs the sessions your study plan scheduled for today: explains topics and proofs, asks you to recall definitions and proofs from memory, gives you problems and feedback, and logs how each session went.
- **Practice exams.** It writes math practice exams as PDFs that follow your study plan, look like your real exam, and don't repeat what you have already practised.
- **Grading.** When you send your answers, it grades them and records your mistakes so the plan can target them.

`plan-maker` decides *what* you study each day. `teacher-math` carries it out with you and reports back. It never changes the plan: when things change, you update the plan with `plan-maker`.

## 1. Put your material in place

| Folder | What goes there |
|---|---|
| `data/reference/` | **The reference exam**: the exam whose *structure* the real one will follow, such as last year's midterm or a model exam from the professor. Its number of items, item types, points, duration and instructions are copied by default. |
| `data/past-exams/` | Other real exams from earlier years. They set the style, level and wording. |
| `data/syllabus/` | The official topic list. |
| `data/notes/` | Class notes, problem sets and book chapters. They set the level, the notation and the version of each proof you are expected to know. |
| `output/plans/<course>_<evaluation>/` | Your study plan, written by `plan-maker`. |

You can also attach material directly in the chat.

The plan folder looks like this:

```
output/plans/calculus1_midterm/
  plan_2026-11-25.md             ← older plan, kept as a record
  plan_2026-12-01.md             ← live plan (most recent date)
  plan_2026-12-01_schedule.csv   ← its sessions, one row each (read-only)
  session_log.csv                ← written by teacher-math after each session
  errors.csv                     ← written by plan-maker from your mistakes
```

## 2. Study with it

Say *"today's session"* / *"sesión de hoy"*. teacher-math opens the live plan, takes today's rows from the schedule and shows you the agenda, for example:

```
45 min  proof_recall  Differentiable ⇒ continuous   write the proof from memory
30 min  practice      Integration by parts           faded examples → 3 alone
15 min  recall        Limits: definitions            ε-δ, one-sided limits
```

Then it runs each session according to its `kind`:

| Kind | What happens |
|---|---|
| `learn` | A worked example with the reason for each step, then you solve one alone. |
| `why` | You explain why a method you apply mechanically works and when it fails (e.g. why L'Hôpital needs $0/0$). |
| `practice` | Faded examples, then independent problems, each checked. |
| `interleave` | Mixed problems; you name the method before solving. |
| `polish` | Timed, exam-level problems graded with a rubric. |
| `technique` | Multiple-choice and true/false strategies: elimination, plugging values, counterexamples, back-solving. |
| `drill` | A timed MC/TF set under exam conditions. |
| `proof_understand` | The idea and skeleton of a proof, and what each hypothesis is for. |
| `proof_recall` | You write the proof from memory; it grades key steps, hypotheses and logical gaps. |
| `recall` | Flashcards of definitions and statements. |
| `review`, `proof_review` | Spaced review by active recall, never rereading. |
| `final`, `final_proof` | Last check before the exam. |
| `weak_points` | Remedy for the errors the plan lists as still open. |
| `light` | A short maintenance session. |

It always asks before it tells: you try, recall or write first, and it gives hints one step at a time. Each session ends with a one-line outcome (`pass`, `partial` or `fail`), the gaps it found and one thing to remember next time. It appends a row to `session_log.csv`:

```
session_id,date,item_id,kind,outcome,gaps,notes
S014,2026-12-01,P03,proof_recall,partial,uses continuity of f instead of the limit of the difference quotient,"skeleton right, step 3 circular"
```

You can also ask outside the schedule: *"explain integration by parts"*, *"why does the chain rule multiply by g'(x)?"*, *"explain the proof of the Mean Value Theorem"*. These are logged as `adhoc`.

If you missed days, want to move sessions, or a session went badly, say *"actualizá el plan"* to `plan-maker`: it reads `session_log.csv` and `history.json` and replans.

The full teaching protocol is in [`skills/teacher-math/references/teaching.md`](../skills/teacher-math/references/teaching.md).

## 3. Ask for an exam

Some examples:

- *"Make me a test."* Uses the next pending directive in your study plan, or the one scheduled for today.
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

## 4. Get it graded

Solve the exam, then send your answers as text, photos or a PDF: *"Grade my exam."* You get:

- `solution.pdf`: full worked solutions, your score per item, and a comment on each answer;
- an updated `output/exams/history.json` with your score and your mistakes by topic, each with its likely cause (`concept`, `method`, `execution`, `recall` or `time`) when it can tell;
- a row in `session_log.csv` if the exam was a scheduled session.

Then update the plan with `plan-maker` (*"actualizá el plan"*): it turns the mistakes into `errors.csv` and schedules the next days around them.

## 5. How the plan controls the exams

The study plan decides what each practice exam is for. It does that with a `## Test directives` section in the live plan:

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

The full specification is in [`skills/teacher-math/references/test-directive.md`](../skills/teacher-math/references/test-directive.md).

When sources disagree, the priority is: your request in chat → the test directive → the study plan → the reference and past exams → your notes → the history.

## 6. PDF rendering

Exams are HTML with KaTeX formulas, printed to PDF by headless Microsoft Edge or Google Chrome:

```
node skills/teacher-math/scripts/render_pdf.mjs <exam.html> <exam.pdf>
```

- It needs Node.js and Edge or Chrome. If the browser isn't found, set `BROWSER_PATH`.
- KaTeX loads from a CDN, so rendering needs an internet connection. Without one, formulas appear as raw `$...$`.
- On WSL, run the script with Windows Node, or install Chromium inside WSL.
