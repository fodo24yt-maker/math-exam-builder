# math-exam-builder

A Claude plugin that prepares you for math exams. You give it your material (syllabus, notes, past exams) and it builds a realistic study path: what to study, in what order, and how to practice it with exams that look like the real one.

> **Status:** `visionary`, `plan-maker` and `teacher-math` are implemented. Usage guides: [teacher-math](docs/teacher-math.md), [plan-maker example](docs/examples/plan-maker/README.md). All three were tested end to end on a real course: see [simulations](docs/examples/simulations.md).

## The idea

Studying for a math exam usually fails in one of three ways: you don't know what matters most, you don't know how to spread your time, or you never practice under exam-like conditions. This plugin tackles each of them with one skill.

## The three skills

### 1. `visionary` (exam analyst)

*What is most likely to appear on the exam?*

Finds patterns in your material: which topics come up most often, how they are weighted, what types of problems the professor likes, and how difficulty is distributed.

- **Input:** past exams, notes, syllabus, other course material.
- **Output:** topic priority ranking and an estimate of what the exam will look like.

**How it estimates.** Past exams are extracted year by year, one row per exercise, and every exercise type and proof becomes an *item*. `skills/visionary/scripts/visionary.py` uses only the Python standard library and estimates each item's probability of appearing:
- a recency-discounted Beta-Binomial with empirical-Bayes shrinkage
- a per-item Markov chain for rotations
- this term's theory, practice sheets and teacher statements
- an expected-level judgement that keeps above-level proofs from looking likely
- a constraint that keeps the probabilities consistent with the exam's size

A walk-forward backtest on the latest past exams reports honest accuracy (Brier score against naive baselines). Details: [statistical-model.md](skills/visionary/references/statistical-model.md).

**Files** (in `output/analysis/<course>_<evaluation>/`; schema in [output-contract.md](skills/visionary/references/output-contract.md)):
- `predictions.csv` / `predictions.json`: the ranked table for `plan-maker`. Per item: appearances per year, probability with an 80% interval, confidence, tier, expected points, and a rationale.
- `exam_blueprint.csv`: the most probable exam, slot by slot, for `teacher-math`.
- `report.md`: the analysis for the student, including the proofs to master and the material above the course level.

### 2. `plan-maker` (study planner)

*What do I study each day, given my time and level?*

Concentrates effort on the most important topics and schedules practical exercises, including practice exams from `teacher-math`, so you apply what you learn instead of only reading it.

- **Input:** your current level, target level, exam date, daily availability, `visionary` output.
- **Output:** a day-by-day plan.

### 3. `teacher-math` (teacher and practice exams)

*Who teaches me each day, and how do I practice with something that feels like the real exam?*

The teacher you work with while you study. Say "today's session" and it runs the sessions the plan scheduled for today: worked examples, explaining why a method works, faded practice, proof skeletons, writing proofs from memory, flashcards, multiple-choice and true/false technique, timed drills and remedies for open errors. It always makes you recall or attempt first, then gives feedback. It never changes the plan; you update the plan with `plan-maker`.

It also generates practice exams whose questions follow the style, difficulty and topic weighting expected on the real exam, focused on the part of the syllabus you are working on in the plan.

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

`visionary` also feeds `teacher-math` directly (`exam_blueprint.csv`) so the generated exams mirror the probable real exam.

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
- [x] `visionary` skill
- [x] `plan-maker` skill
- [x] `teacher-math` skill
- [x] Plugin manifest (`.claude-plugin/plugin.json`)
- [x] Usage guide and examples in `docs/` (`teacher-math`, `plan-maker`, [simulations](docs/examples/simulations.md))
- [x] End-to-end simulations on a real course (more or less material, student situations, exam answers checked)

## License

See [LICENSE](LICENSE).
