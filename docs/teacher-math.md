# Using teacher-math

The `teacher-math` skill is the teacher you work with while you study. It does three things:

- **Study sessions.** It runs the sessions your study plan scheduled for today: explains topics and proofs, asks you to write proofs and recall definitions from memory, gives you problems and feedback, and logs how each session went.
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
  plan_2026-12-01.md             ← live plan (latest start date)
  plan_2026-12-01_schedule.csv   ← its sessions, one row each (read-only)
  plan_2026-12-01.json           ← plan-maker's data
  student_profile.csv            ← plan-maker
  prerequisites.csv              ← plan-maker
  errors.csv                     ← plan-maker, from your mistakes and session gaps
  session_log.csv                ← written by teacher-math after each session
```

## 2. Study with it

Say *"today's session"* / *"sesión de hoy"*. teacher-math opens the live plan, takes today's rows from the schedule and shows you the agenda, for example:

```
45 min  proof_recall  Differentiable ⇒ continuous   write the proof from memory
30 min  practice      Integration by parts           faded examples → 3 alone
15 min  proof_review  Limits: ε-δ definition         state it, then prove a limit
```

Then it runs each session according to its `kind` and the instruction plan-maker wrote for it in the `method` column (the kinds are explained in [`skills/plan-maker/references/study-methods.md`](../skills/plan-maker/references/study-methods.md)):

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
| `proof_polish` | The same against the clock, graded as on the exam. |
| `review` | One exercise from memory, no notes, then check it. Never rereading. |
| `proof_review` | State the theorem with its hypotheses, then write the proof from memory. |
| `light` | One solved example and one exercise, for low-probability items. |
| `weak_points` | Remedy for one of your open errors (`E00x` in `errors.csv`), chosen by its cause. |
| `final`, `final_proof` | Last study day: one exercise per tier 1 item, one recall of each key proof. |
| `exam` | A practice exam from the plan's test directives. |
| `exam_review` | Grading (if not done yet) and going over every mistake. |
| `buffer` | Catch-up time for a missed session, or extra timed practice. |

It always asks before it tells: you try, recall or write first, and it gives hints one step at a time. Each session ends with a one-line outcome (`pass`, `partial` or `fail`), the gaps it found and one thing to remember next time. It appends a row to `session_log.csv`:

```
session_id,date,item_id,kind,outcome,gaps,notes
S014,2026-12-01,PROOF_DIFF_IMPLIES_CONT,proof_recall,partial,uses continuity of f instead of the limit of the difference quotient,"skeleton right, step 3 circular"
```

You can also ask outside the schedule: *"explain integration by parts"*, *"why does the chain rule multiply by g'(x)?"*, *"explain the proof of the Mean Value Theorem"*. These are logged with an id like `adhoc_2026-12-01_1`. *"Tomame definiciones"* runs a flashcard review.

If you fall behind, it offers today's sessions first and does not pile up the missed ones: say *"actualizá el plan"* to `plan-maker`, which reads `session_log.csv` and `history.json` and replans. Do the same if you want to move sessions or a session went badly.

The contract between the two skills is [`skills/plan-maker/references/session-contract.md`](../skills/plan-maker/references/session-contract.md). The full teaching protocol is in [`skills/teacher-math/references/teaching.md`](../skills/teacher-math/references/teaching.md).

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
- rows in `session_log.csv` for the scheduled `exam` and `exam_review` sessions.

Grading is final: mistakes are only ever added to the history, never rewritten, because plan-maker tracks each one by its position.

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
