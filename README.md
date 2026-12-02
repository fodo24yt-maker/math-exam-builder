# math-exam-builder

A Claude plugin that prepares you for math exams. You give it your material (syllabus, notes, past exams) and it builds a realistic study path: what to study, in what order, and how to practice it with exams that look like the real one.

> **Status:** `teacher-math` is implemented ([usage guide](docs/teacher-math.md)). `visionary` and `plan-maker` are not implemented yet.

## The idea

Studying for a math exam usually fails in one of three ways: you don't know what matters most, you don't know how to spread your time, or you never practice under exam-like conditions. This plugin tackles each of them with one skill:

| Skill | Question it answers |
|---|---|
| `visionary` | *What is most likely to appear on the exam?* |
| `plan-maker` | *What do I study each day, given my time and level?* |
| `teacher-math` | *Who teaches me each day, and how do I practice with something that feels like the real exam?* |

## The three skills

### 1. `visionary` (exam analyst)

Reads everything you provide (past exams, class notes, syllabus, any other material) and studies it to find patterns: which topics come up most often, how they are weighted, what types of problems the professor likes, and how difficulty is distributed. The output is a ranked list of what is most probable to be on the test and therefore most worth studying.

- **Input:** past exams, notes, syllabus, other course material.
- **Output:** topic priority ranking and an estimate of what the exam will look like.
- **Feeds:** `plan-maker` (what to prioritize) and `teacher-math` (what the exam should contain).

### 2. `plan-maker` (study planner)

Builds a day-by-day study plan. It takes into account:

- your starting point (what you already know),
- the level the exam requires,
- how much time you have until the exam and how much you can study per day,
- the priorities coming from `visionary`.

The plan concentrates effort on the most important topics and schedules practical exercises, including practice exams from `teacher-math`, so you apply what you learn instead of only reading it.

- **Input:** your current level, target level, exam date, daily availability, `visionary` output.
- **Output:** a day-by-day plan.
- **Feeds:** `teacher-math` (which sessions to run each day, and which practice exams to take).

### 3. `teacher-math` (teacher and practice exams)

The teacher you work with while you study. Say "today's session" and it runs the sessions the plan scheduled for today: worked examples, explaining why a method works, faded practice, proof skeletons, writing proofs from memory, flashcards, multiple-choice and true/false technique, timed drills and remedies for open errors. It always makes you recall or attempt first, then gives feedback, and it logs each session's outcome and gaps in `session_log.csv`. It never changes the plan; you update the plan with `plan-maker`.

It also generates exams that make sense for your course: based on the material you uploaded, the study plan, and the `visionary` analysis. The questions follow the style, difficulty and topic weighting expected on the real exam, and they focus on the part of the syllabus you are working on in the plan.

The study plan leads. It requests each exam through a **test directive** that sets the topics, the mode (`variety`, `reinforce` or `mock`) and, optionally, a different format (only open-ended, only multiple choice, one topic in depth). The generator keeps a history of every exam so `variety` exams never repeat a setup. It can also grade your answers and record your mistakes by topic, which feeds back into the plan.

- **Input:** your material, the reference exam, the live study plan (its schedule and test directives), `visionary` output, the exam history.
- **Output:** study sessions logged in `session_log.csv`; practice exam PDFs without solutions; after grading, a solutions PDF and an updated history.
- **Details:** [docs/teacher-math.md](docs/teacher-math.md). Teaching protocol: [teaching.md](skills/teacher-math/references/teaching.md). Directive format: [test-directive.md](skills/teacher-math/references/test-directive.md).

## How they fit together

```
          material (notes, past exams, syllabus)
                          │
                          ▼
                   ┌─────────────┐
                   │  visionary  │  what is likely to appear
                   └──────┬──────┘
                          │ priorities
                          ▼
                   ┌─────────────┐
                   │ plan-maker  │  day-by-day study plan
                   └──────┬──────┘
                          │ schedule + test directives
                          ▼
                   ┌──────────────┐
                   │ teacher-math │  study sessions, practice exams, grading
                   └──────┬───────┘
                          │ session_log.csv + mistakes (history.json)
                          └──────────► back to plan-maker ("actualizá el plan")
```

`visionary` also feeds `teacher-math` directly so the generated exams mirror the probable real exam.

## Project structure

```
math-exam-builder/
├── .claude-plugin/        # Plugin manifest (plugin.json)
├── skills/
│   ├── plan-maker/        # Skill: builds the day-by-day study plan
│   ├── teacher-math/      # Skill: teaches study sessions, generates and grades exams
│   └── visionary/         # Skill: analyzes material and predicts what matters
├── data/                  # Your input material
│   ├── syllabus/          # Course syllabus / official topic list
│   ├── notes/             # Class notes, books, summaries
│   ├── past-exams/        # Previous exams (the most valuable input)
│   └── reference/         # The exam whose structure the real one will follow
├── output/                # Everything the skills produce
│   ├── analysis/          # visionary reports
│   ├── plans/             # study plans, one folder per <course>_<evaluation>, with session_log.csv
│   └── exams/             # generated exams, solutions and history.json
├── docs/                  # Design notes and documentation
├── LICENSE
└── README.md
```

Empty folders contain a `.gitkeep` file so Git tracks them; it can be deleted once the folder has real content.

## Roadmap

- [x] Project structure and README
- [ ] `visionary` skill
- [ ] `plan-maker` skill
- [x] `teacher-math` skill
- [x] Plugin manifest (`.claude-plugin/plugin.json`)
- [ ] Usage guide and examples in `docs/` (`teacher-math` done)

## License

See [LICENSE](LICENSE).
