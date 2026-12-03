# Worked examples: how visionary behaves with more or less material

Four real runs on the same course (Cálculo Diferencial e Integral en Varias Variables, FING-UdelaR, 2nd parcial), each by a fresh agent that only had this skill. They show what good behaviour looks like in each situation and what to say to the student. Numbers are from those runs; item names are the agents' own.

## 1. A pile of files (10 past exams, 4 prácticos, 175-page notes)

**Do**
1. `extract_text.py inventory` on the folder. It shows ~198k tokens of text: far too much to read. Decide from the inventory: 10 primary sittings (2019–2025, both semesters), hold-outs = the latest 3, the notes are long, one exam has solutions.
2. Exams one at a time with `pages … --statements-only`, oldest first, rows appended after each. The hold-outs only after `validate`.
3. Prácticos: `--grep` on exercise headings, plus `--grep '\((primer|segundo) parcial|\(examen' --context 3` to find past-exam exercises quoted inside them.
4. Notes: `outline` (TOC only), then `outline --pages 91-175` for the chapters of the evaluation: statements, which have a proof, and the proofs' lengths. Read 1–3 pages to calibrate what a "short proof" is.
5. Ask **once** for what's missing: which units exactly (extrema? topology?), the exam date, teacher statements, the missing sittings (2024).

**Result**: about 20k tokens of material read, no page as an image. Blind backtest Brier 0.225 vs 0.220 for the base rate: the model does *not* beat "each item's historical frequency". The script then caps confidence at medium and warns; say it plainly: "the ranking reflects what has been asked most; it isn't a sharper forecast than that".

**Top of the table** (stable across all four runs): chain rule with composed functions; differentiability of a piecewise function at the origin; limit / continuity at a point; Taylor polynomial; double/triple integrals with polar coordinates or a change of the order of integration. Proofs individually low (≤ 0.21), but some proof is asked in most sittings: say so (taxonomy §4, rotating proof slot).

## 2. Some files (5 past exams + prácticos, no notes)

**Do**: same reading routine. Fewer than 6 sittings → one hold-out. Tell the student the backtest rests on a single exam. The script keeps the default parameters (tuning on one exam would swing the table). Ask once for the missing exams (2020, 2024) and the teórico; with the student's permission, search the course's public pages for them.

**Result**: about 14k tokens. Same core items as with full material; tier boundaries move (8 tier-1 items instead of 5) because the evidence is thinner. Confidence medium at best.

## 3. Almost nothing (2 past exams)

**Do**: say at once that 2 exams are fewer than 4: no backtest, every probability is low confidence and indicative. Ask once for more exams and the prácticos (the cheapest strong signal). If the student declines, proceed, and:
- don't call an item `core` from "2 of 2"
- list the merge decisions (which exercises you treated as the same item), because with n=2 they decide the top of the table
- add never-asked items only for topics the student confirmed are in scope, as `possible`

**Result**: about 4k tokens. The core items are still found, but noise appears in tier 1–2 (topology, level curves), and items like Taylor fall to tier 3 because neither exam asked them. plan-maker hedges for it.

## 4. Nothing: "it's CDIVV at FING, look it up"

**Do**
1. Ask once for files (virtual campus, groups, student centre). Only if the student can't, search.
2. Search-engine links to EVA (Moodle) were all stale. The course page itself opened with **guest access**, no credentials: that is public, and its past exams, prácticos and program could be downloaded. Anything asking for a password: stop and ask the student.
3. Read titles and first pages before using any file. One file named like a theory book was a **student list with names and ID numbers**: delete such a file and its text cache immediately, don't use it, and tell the student. Never download grade or results files.
4. Get the units from the course itself (a news post said what the 1st parcial covered).
5. **Check the date**: the course page showed this term's 2nd parcial had already taken place, contradicting the student's date. Ask before continuing: they may mean the final exam, which needs a different analysis.

**Result**: about 45k tokens (the web pages cost more than the exams). 12 sittings found, 3 hold-outs; same core items as run 1. Every source URL recorded, `source_type=same_course`.
