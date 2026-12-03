# Reading strategy: get the evidence without eating the context

A student often drops 10–20 PDFs at once: past exams (some solved), this term's practice sheets and a 150-page set of notes. Read all of it as page images and the context is gone before the analysis starts, and later steps (backtest, report) run with a truncated memory of the early exams. The fix is to read **text, once, selectively**, and to write what you learn to files as you go.

Rough costs, from a real course (CDIVV, FING-UdelaR: 10 past exams, 4 practice sheets, 175 pages of notes):

| Material | Full text | What you actually need |
|---|---|---|
| 10 past exams (statements + some solutions) | ~25k tokens | ~12k: statements only, one version per sitting |
| 4 practice sheets | ~20k tokens | ~2k: exercise headings and counts by type |
| 175-page notes | ~150k tokens | ~1–4k: outline of the in-scope chapters + a few pages to judge a proof's length |
| Same material as page images | several times more | — |

## Step 0: inventory before reading

```bash
python3 skills/visionary/scripts/extract_text.py inventory <material dirs or files> --out OUT
```

It writes `OUT/_text/<file>.txt` (normalized text, pages separated by form feeds) and `OUT/inventory.csv`, and prints one line per file: guessed kind (`past_exam`, `practice`, `notes`, `syllabus`, `image`, `unknown`), pages, approximate tokens, year, term, evaluation, whether it contains solutions, duplicates, and pages that need to be looked at as images. It skips `*:Zone.Identifier` files (Windows/WSL download metadata) and hidden files.

The guesses come from the first page and the file name. Confirm them while reading; a wrong year silently breaks the recency weights. Fix them in your own notes, not in the inventory.

From the inventory, decide in one pass:
- which files are past exams of **this** evaluation (primary), which are other evaluations (secondary, `--also`), which are out of scope
- the sitting order (oldest first) and the hold-outs (see SKILL.md step 3)
- which files are duplicates or versions of the same sitting (read one)
- which notes chapters cover the evaluation's units (from the outline, below)

Without `pdftotext` the script stops and says how to install poppler-utils. If it can't be installed, fall back to the Read tool with `pages` ranges, following the same order and the same "read only what you need" rules.

## Past exams

```bash
python3 skills/visionary/scripts/extract_text.py pages OUT/_text/<exam>.txt 1-N --statements-only
```

- Read **statements**. `--statements-only` drops `Solución:` blocks and `Respuesta:` lines from solved exams. Open the solution only when the statement alone doesn't tell you which method the item needs (for example a multiple-choice item whose options hide the technique), and then only that item: `pages ... A-A --grep 'Ejercicio 3'` or the page alone.
- **Versions of the same sitting** (versión 1/2, tema A/B, V1/V2/V3 of the same true/false item) are one sitting. Extract one version; the others are the same items with other numbers.
- **One exam at a time**: read it, append its rows to `exam_bank.csv`, then move on. Don't hold several exams in your head before writing. The file is your memory.
- Formulas come out garbled in text (fractions split over lines, integral signs lost). That rarely matters for naming the exercise type. Look at a page as an image (Read tool, `pages`) only when the inventory flags it (`image pages`) or the type is genuinely unclear from the text.
- Points and structure are usually on the first page: read it fully. When an exam prints section totals but not the points of each part, split each section's total evenly over its parts. When an exam prints **no points**, don't leave 0 (a 0-point sitting scores 0% type hit in the backtest): use the course's usual total for that evaluation (from other sittings) split evenly over its exercises, and say "points assumed" in `text`.
- **Solved exams**: `--statements-only` is a heuristic. Count the exercises in its output against the exam's header (answer grid, "Ejercicio 1…5") and reread a page in full when they differ: a "Demostrar que…" line inside a solution block can be dropped.

## Practice sheets (prácticos) of this term

You need counts, not solutions. For each sheet, list the exercises and map each to an `item_id`: `practice_count` is how many exercises train the item. Exercise headings and first lines are enough:

```bash
python3 skills/visionary/scripts/extract_text.py pages OUT/_text/P7.txt 1-5 --grep '^\s*[0-9]+\.|Ejercicio'
```

**Proof exercises.** Exams often take a short proof from the práctico ("Probar que si lím f = 0 y g es acotada, entonces lím fg = 0"), not only from the theorems of the notes. Find them with `--grep '(Probar|Demostrar|Mostrar) que' --context 2`. Each one that is a general statement (not "probar que esta función es continua") becomes a proof item in `course_signals.csv` with `practice_count`, `expected_level: possible` and the statement in `proof_statement`, so it gets a small but real probability.

Read a full exercise only when its first line doesn't reveal the method (`--grep PATTERN --context 3` shows the lines after each match).

**Past-exam exercises quoted in the prácticos** ("(Segundo parcial primer semestre 2022)", "(Examen diciembre 2022)") are real exam exercises, often from sittings the student doesn't have:
- Find them all at once: `pages P7.txt 1-5 --grep '\((primer|segundo) parcial|\(examen|\(parcial' --context 3`.
- An exercise from a sitting of **this evaluation** (e.g. a 2nd parcial) goes into `exam_bank.csv` as a row of that sitting with `partial=yes` and `source_url` = the práctico. The script down-weights partial sittings and doesn't count their missing exercises as absences. Don't create the sitting's points total from it.
- An exercise from a final or another evaluation counts only as `practice_count` for its item (and as evidence of style). Use `--also` only for full sittings.
- **Hold-out leakage.** The prácticos often quote the most recent exams, which are your hold-outs. Read the práctico headings for counts, but don't use what you saw there to rename or create items before the backtest. If you must add an item after seeing a hold-out, say so in `backtest_log.md`.

## Courses given every semester

Many courses run twice a year (1st and 2nd semester), with exams of the same evaluation each time. Treat both semesters' exams of the evaluation as primary sittings in date order, but check whether the **format** differs (for example 40 points multiple choice in one semester and 25 in the other). If it does, say so in the report; the blueprint copies the latest sitting's structure, so tell the student which format the blueprint follows and whether the upcoming sitting is in the same semester.

## Long notes, books, slides

Never read them front to back. Outline first:

```bash
python3 skills/visionary/scripts/extract_text.py outline OUT/_text/notas.txt            # table of contents only, if long
python3 skills/visionary/scripts/extract_text.py outline OUT/_text/notas.txt --pages 91-175   # in-scope chapters
```

The outline lists the table of contents (with PDF page numbers), every numbered `Teorema / Definición / Proposición / Lema / Corolario`, whether a proof follows (`[proof]`), and the `Importante` / `Extra` boxes some notes use. That is most of what `course_signals.csv` needs:
- `in_theory=yes` for every theorem or method in the in-scope chapters
- proof items for theorems with `[proof]`
- `Importante` boxes are teacher emphasis written in the notes (record as evidence in `level_reason`, not as `teacher_statement`, which is only for things the teacher *said* about the exam)
- `Extra` / "para curiosos" boxes point to `possible` or `out_of_level`

Then read only the pages you need to judge a proof's length or the tools it uses (`pages notas.txt 120-121`). Two or three proofs are usually enough to calibrate; the rest follow by comparison.

## Many files, little relevance

- Files of other evaluations or other courses: confirm from the first page and skip.
- Old syllabi: only to fill `syllabus_scope.csv` (`added_in`, `removed_in`).
- Images and scans: read them, they're often the only copy; but one at a time and write the rows right away.

## No files at all

Follow SKILL.md step 2: ask the student first (virtual campus, WhatsApp groups, student centre). Search the web only for publicly reachable pages. A course's Moodle/EVA files behind a login are **not** reachable: say where they probably are and ask the student to download and share them. Never guess what a past exam contained.
