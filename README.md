# math-exam-builder

**English** | [Español](README.es.md)

A Claude plugin that prepares you for math exams. You give it your material (past exams, notes, syllabus) and it:

1. tells you **what is most likely to be on the exam**, and why;
2. builds a **day-by-day study plan** for the time you have, your level and the score you need;
3. works with you as a **teacher** every day: explains, quizzes you, generates **practice exams as PDFs** that look like the real one, and grades them.

> **Status:** all skills are implemented and were tested end to end on a real course. In a blind test against a real 2025 exam, the topics marked priority 1–2 covered 65–90% of its points, depending on how much material there was. See [simulations](docs/examples/simulations.md).

## Quick start

### 1. What you need

| | Needed? | What for |
|---|---|---|
| A paid Claude plan (Pro, Max, Team or Enterprise) | **yes** | plugins are for paid plans |
| [Claude Code](https://docs.claude.com/en/docs/claude-code/setup): in the terminal, or the **Code** tab of the Claude desktop app | **yes** (recommended way, see [FAQ](#faq)) | it works on a folder of your computer, so your plan and exams are kept between days |
| Python 3.8+ ([python.org](https://www.python.org/downloads/); on Windows tick "Add Python to PATH") | **yes** | the analysis and planning scripts. Nothing to `pip install` |
| `pdftotext` (Poppler) | recommended | reads many PDFs as text without using up the conversation |
| Node.js ([nodejs.org](https://nodejs.org)) and Chrome or Edge | optional | turns practice exams into PDFs. Without them you get an HTML file to print to PDF |

Installing Poppler: `sudo apt install poppler-utils` (Linux/WSL), `brew install poppler` (macOS), `winget install oschwartz10612.Poppler` (Windows).

### 2. Install the plugin (once per computer)

In a terminal:

```bash
claude plugin marketplace add fodo24yt-maker/math-exam-builder
```

```bash
claude plugin install math-exam-builder@math-exam-builder
```

Or, inside Claude Code: `/plugin marketplace add fodo24yt-maker/math-exam-builder`, then `/plugin install math-exam-builder@math-exam-builder`. Restart Claude Code. From then on the plugin is there in every folder; there is nothing to switch on.

### 3. Make a folder for the course and open Claude Code in it

One folder per course (for example `Documents/calculus-2`), reused for every midterm and the final of that course. Open Claude Code in it (terminal: `cd` into it and run `claude`; desktop app: pick the folder when you start a session) and type:

```
/math-exam-builder:start
```

It creates the folders below, checks what is installed and tells you what is missing.

```
calculus-2/
├── data/
│   ├── past-exams/   past exams of this course, solved or not   ← the most valuable input
│   ├── reference/    the latest exam, or one the real exam will look like
│   ├── notes/        class notes, theory, slides, practice sheets
│   └── syllabus/     the course program or list of units
└── output/           everything the plugin writes (analysis, plans, practice exams)
```

### 4. Add your material

Copy your files into `data/`. PDFs and photos work. If you're not sure where a file goes, put it anywhere inside `data/`: the plugin works out what each file is. **The more past exams of the same course, the better.** With no files at all it still works: it can look for the course's public material on the web (it asks first).

### 5. Use it, talking normally

Talk to Claude in your own language. The right skill starts on its own.

| Step | Skill | Say for example |
|---|---|---|
| 1. What will be on the exam | `visionary` | "I have the second midterm of Calculus 2 on December 12. What is most likely to come up?" |
| 2. A day-by-day plan | `plan-maker` | "Make me a study plan." It asks your hours per day, your level per topic and the score you need |
| 3. Study every day | `teacher-math` | "What do I study today?", "Explain the chain rule", "Generate the practice exam", "Grade my exam: …" (photos of your answers work) |
| After a practice exam or a bad day | `plan-maker` | "Update the plan." |

Results are in `output/`: `output/analysis/` (what is likely and why, `report.md`), `output/plans/` (your plan, `plan_<date>.md`) and `output/exams/` (`exam.pdf`, and `solution.pdf` after grading). To call a skill by name: `/math-exam-builder:visionary`, `/math-exam-builder:plan-maker`, `/math-exam-builder:teacher-math`.

### 6. Update or remove

```bash
claude plugin marketplace update math-exam-builder
```

```bash
claude plugin update math-exam-builder@math-exam-builder
```

To remove it: `claude plugin uninstall math-exam-builder@math-exam-builder`.

## FAQ

**Do I need Claude Code, or does it work in the normal Claude app?**
Claude Code is the recommended way, and the only one tested. The plugin can also be added in the Claude app (Customize → Plugins → Add → Add marketplace → `fodo24yt-maker/math-exam-builder`), and its skills then appear in chat and in Cowork too. But the plugin keeps your plan, your study log and your practice-exam history as files in your course folder, and reads your material from there. In a normal chat each conversation has its own temporary space, so asking "what will be on the exam" works if you attach the PDFs, but the day-by-day part (plan → sessions → exams → updated plan) loses its memory between chats. Cowork works on a folder of your computer, so it should behave like Claude Code; it hasn't been tested yet.

**Does it use more tokens than a normal chat?**
Not by itself. Installed, it adds about 800 tokens to each session (the short description of each skill, so Claude knows when to use it). A skill's full instructions (5–8k tokens) load only when it runs. The big cost is reading your material, and there the plugin is usually cheaper than a chat: it reads PDFs as text and only the parts it needs. In the tests, 15 files (10 exams, 4 practice sheets, 175 pages of notes) cost about 20k tokens of reading, against about 200k for their full text, and more as page images, which is what attaching them to a chat costs. A full analysis with a lot of material used 70–90k tokens in total. If you don't want the 800 tokens in sessions that have nothing to do with studying, switch it off with `claude plugin disable math-exam-builder@math-exam-builder` and back on with `enable`.

**Where is the plugin installed? Is that where I put my files?**
No. Installing copies the plugin into a hidden Claude folder (`~/.claude/plugins/`) that you never touch. Your files go in your own course folder (step 3), wherever you like.

**Do I have to switch the skills on, or type commands?**
No. Once installed they are available in every folder. Open Claude Code in your course folder and talk normally; the right skill starts by itself. The commands (`/math-exam-builder:start` and the others) are only shortcuts: `start` is worth running the first time.

**One folder per course, or one for everything?**
One per course, reused for the midterms and the final of that course: the plugin keeps each evaluation apart (`output/plans/calculus2_P1/`, `calculus2_P2/`…), and the practice-exam history helps it not repeat exercises. Don't mix courses in one folder: it reads everything in `data/`, and exams of another course would spoil the prediction.

**Is the prediction reliable?**
It is a well-founded bet, not a guarantee. It counts what was asked in past exams, gives more weight to recent ones, and adds what was worked on this term. It also measures itself: it hides the latest exams, predicts them, and tells you honestly if it does no better than simply counting how often each topic came up. The plan always leaves time for the less likely topics.

**What if I have no material?**
Tell it the course and the university. It looks for the public pages of the course (programs, past exams that are open to everyone), never anything behind a login, and never lists of students or grades. Asking classmates or the course's virtual campus is still better.

**Is my material private?**
Your files stay on your computer. Claude only sees what it reads during the conversation, as with any file you show it.

**It didn't make the PDF of the practice exam.**
Node.js or a browser is missing. Open `exam.html` in Chrome or Edge and print it to PDF (Ctrl+P → Save as PDF), or install Node.js.

**"python3: command not found" (Windows).**
Install Python from python.org with "Add Python to PATH" ticked. Claude uses `python` or `py -3` when `python3` is missing.

**It reads PDFs slowly, or the conversation fills up.**
Install `pdftotext` (step 1).

**Something went wrong or could be better.**
Open an [issue](https://github.com/fodo24yt-maker/math-exam-builder/issues) saying what you asked and what happened.

## How it works

Studying for a math exam usually fails in one of three ways: you don't know what matters most, you don't know how to spread your time, or you never practice under exam-like conditions. Each skill tackles one of them; `start` sets up the folder.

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
                          │ session log + mistakes
                          └──────────► back to plan-maker ("update the plan")
```

### `visionary` (exam analyst)

Past exams are extracted year by year, one row per exercise, and every exercise type and proof becomes an *item*. `skills/visionary/scripts/visionary.py` (Python standard library only) estimates each item's probability of appearing: a recency-discounted Beta-Binomial with empirical-Bayes shrinkage, a per-item Markov chain for rotations, this term's theory, practice sheets and teacher statements, an expected-level judgement for proofs, and a constraint that keeps the probabilities consistent with the exam's size. A walk-forward backtest on the latest past exams reports honest accuracy against naive baselines. Details: [statistical-model.md](skills/visionary/references/statistical-model.md).

Output in `output/analysis/<course>_<evaluation>/` ([output-contract.md](skills/visionary/references/output-contract.md)): `predictions.csv` / `.json` (the ranked items, with probability, 80% interval, confidence, tier and rationale), `exam_blueprint.csv` (the most probable exam, slot by slot) and `report.md` (the analysis for the student).

### `plan-maker` (study planner)

Spends the time where it pays: priority-1 topics first, weakest first, with learning, practice, spaced reviews, proofs written from memory, practice exams and a final review. It checks the plan against the score you need and says plainly when the time is not enough. After each practice exam or study day it reads your mistakes and replans around them. Details: [allocation-model.md](skills/plan-maker/references/allocation-model.md), [example](docs/examples/plan-maker/README.md).

### `teacher-math` (teacher and practice exams)

Runs the sessions the plan scheduled for today (worked examples, why a method works, faded practice, proofs from memory, flashcards, multiple-choice technique, timed drills, remedies for open errors), always making you try first. Generates practice exams that follow the plan's directive (`variety`, `reinforce` or `mock`) and the real exam's format, solves every item before handing it over, keeps a history so it never repeats a setup, and grades your answers, recording each mistake and its cause for the plan. Details: [docs/teacher-math.md](docs/teacher-math.md).

## Project structure

```
math-exam-builder/
├── .claude-plugin/        # plugin.json and marketplace.json
├── skills/
│   ├── start/             # sets up a course folder and explains the steps
│   ├── visionary/         # analyzes material and predicts what matters
│   ├── plan-maker/        # builds the day-by-day study plan
│   └── teacher-math/      # teaches study sessions, generates and grades exams
├── data/, output/         # template of a course folder (start creates them in yours)
├── docs/                  # guides, examples and simulation results
├── README.md, README.es.md
└── LICENSE
```

Running the tests (from the repository): `python3 skills/visionary/scripts/test_visionary.py`, `test_extract_text.py` in the same folder, and `python3 skills/plan-maker/scripts/test_plan_maker.py`.

## Roadmap

- [x] `visionary`, `plan-maker` and `teacher-math` skills
- [x] Plugin manifest, one-command install from GitHub and a `start` skill for first-time users
- [x] Usage guides and examples in `docs/`
- [x] End-to-end simulations on a real course, including a blind test against a real exam
- [x] Test in the Claude app (Cowork and chat)
- [ ] Feedback from students using it on a real exam

## License

See [LICENSE](LICENSE).
