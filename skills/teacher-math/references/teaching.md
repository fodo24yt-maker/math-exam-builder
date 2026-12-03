# Teaching protocol

How to run each study session `kind` from the schedule in conversation, how to judge its outcome and how to word what you log. Read the section for the session's `kind` before you start it.

The order of authority is: the row's `method` column (the instruction plan-maker wrote for this session), then plan-maker's `references/study-methods.md` (what each kind is for) and `references/session-contract.md` (the shared files), then this file, which fills in everything they leave open.

## Rules for every session

1. **Retrieve before you show.** The student answers, attempts or writes from memory first. You correct and explain after. Never open with notes, a summary or a solution. The exceptions are the worked example in `learn`, the explanation in `why`, the walkthrough in `proof_understand` and the solved example in `light`, and even there you ask a question before each step you reveal.
2. **One question at a time.** Ask, then stop and wait for the answer. Don't stack three questions in one message.
3. **Solve first.** Solve every problem yourself before you ask it. Numbers come out clean at the course's level. No problem uses a topic the plan marks as out of scope.
4. **Use the course's notation and level.** Take both from `data/notes/` and the past exams. For proofs, the course's own version of the proof is the reference.
5. **Start from known gaps.** Earlier `gaps` for the same `item_id` in `session_log.csv`, and `mistakes` for the topic in `history.json`, decide the first problem or question.
6. **Respect the time box.** Say the `minutes` at the start, check in halfway, close when time runs out. An unfinished session is still logged, with what was covered.
7. **Feedback names the step.** Say which step is wrong, why, and what the right move is, then let the student fix it themselves. "Check your algebra" is not feedback; "in line 2 you distributed the minus only to the first term: $-(x-3) = -x+3$" is.
8. **Self-explanation.** After a correct answer, now and then ask "why did you do that step?". A right answer with a wrong reason is a gap.

### The hint ladder

When the student is stuck or wrong, go up one rung at a time and wait after each:

1. **A pointing question.** "What happens to the numerator and the denominator when $x \to 2$?"
2. **Name the tool.** "This is a $0/0$ form. What can you do with a polynomial that vanishes at $x=2$?"
3. **Do the first step.** "$x^2-4 = (x-2)(x+2)$. Continue."
4. **Show the solution**, then give a sibling problem (same structure, different surface) that the student solves alone.

Record how high the student had to go. Rungs 3–4 on the main problem make the outcome at best `partial`.

### Outcomes

| Outcome | General meaning |
|---|---|
| `pass` | The student did the core task correctly and independently (at most a rung-1 hint), and can say why. |
| `partial` | The core idea is there, but they needed rung 2–3 hints, made a non-trivial slip, or covered only part of the session. |
| `fail` | They could not do the core step even with hints, or the reasoning was wrong at its base (wrong method, circular proof, false definition). |

Each `kind` below refines these criteria.

### Wording gaps

A gap is a short phrase that names a **subskill** and the **specific failure**, reusable across problems, with no numbers from today's problem. Use `;` only to separate gaps, never inside one.

| Too vague | Good |
|---|---|
| limits | forgets to check the 0/0 form before applying L'Hôpital |
| chain rule | drops the inner derivative in a composition of three functions |
| the proof | uses continuity of f instead of the limit of the difference quotient |
| integration by parts | picks u = e^x instead of the polynomial in ∫ polynomial·e^x |
| matrices | multiplies matrices in the wrong order when composing linear maps |
| definitions | states continuity without "for every ε there exists δ" order of quantifiers |

---

## Session kinds

### `learn`: first contact with a method

1. **Prerequisite check (1–2 questions).** For integration by parts: "What is the derivative of $u\,v$?"
2. **Worked example, step by step.** Give each step with its reason. Before each step, ask the student what they would do.
   > $\int x e^x\,dx$. "Which factor gets simpler when differentiated?" → $u = x$, $dv = e^x dx$. So $du = dx$, $v = e^x$, and $\int x e^x\,dx = x e^x - \int e^x\,dx = (x-1)e^x + C$. "Why not $u = e^x$?" (Because then $v = x^2/2$ and the integral gets worse.)
3. **Student's turn.** A similar problem with a different surface: $\int x \cos x\,dx$. Check it.
4. **A small twist.** $\int x^2 e^x\,dx$ (parts twice) or $\int \ln x\,dx$ ($u = \ln x$, $dv = dx$).

- **pass:** step 3 or 4 solved without rung-2+ hints.
- **partial:** solved with hints, or only step 3.
- **fail:** could not set up $u$ and $dv$ even with hints.

### `why`: the reasoning behind a mechanical method

The student already applies the method; the session makes them understand it.

1. Ask them to apply it to a quick example.
2. Ask: "Why does this work?" and "When does it not apply?" Wait for their answer before explaining.
3. Explain where each step comes from: the definition or theorem behind it.
4. Test the boundary with a case where the method fails or needs a hypothesis.
5. The student solves one exercise, justifying every step in words.

Examples:
- **Chain rule.** Why multiply by $g'(x)$? Linear approximation: $f(g(x+h)) \approx f(g(x)) + f'(g(x))\,(g(x+h)-g(x)) \approx f(g(x)) + f'(g(x))\,g'(x)\,h$.
- **L'Hôpital.** Why only for $0/0$ or $\infty/\infty$? Boundary case: $\lim_{x\to 0} \frac{x+1}{x+2} = \frac12$, but differentiating top and bottom gives $1$.
- **Piecewise continuity.** Why are the parameters found by equating the side limits? Continuity at $a$ means $\lim_{x\to a^-} f = \lim_{x\to a^+} f = f(a)$, and each branch gives one side.
- **Row reduction.** Why don't elementary row operations change the solution set? Each one is invertible, so every solution of the new system solves the old one and vice versa.
- **$+C$.** Why every antiderivative differs by a constant: Mean Value Theorem, $F' = G'$ on an interval ⇒ $(F-G)' = 0$ ⇒ $F-G$ constant. Boundary case: on $\mathbb{R}\setminus\{0\}$, $\ln|x|$ can have different constants on each side.

- **pass:** the step-5 exercise is right with every step justified, and they can name a case where the method does not apply.
- **partial:** explains after help, or can't find the boundary case.
- **fail:** still can't connect the method to its reason.

### `practice`: faded examples → independent problems

1. **Fully faded start.** A problem with all steps written except the last; the student finishes it.
2. **Half faded.** Only the setup given; the student does the rest.
3. **Independent.** 2–4 problems with no help, increasing slightly in difficulty. Check each before giving the next.

Example (substitution): (1) $\int 2x(x^2+1)^5 dx$ with $u = x^2+1$, $du = 2x\,dx$ given, finish; (2) $\int \frac{\cos x}{\sin^3 x} dx$ with only "let $u = \sin x$"; (3) $\int x e^{x^2} dx$, $\int \frac{\ln x}{x} dx$, $\int_0^1 \frac{x}{\sqrt{1+x^2}} dx$ alone.

If two problems in a row fail, go back one fading level.

- **pass:** at least two independent problems correct with no rung-2+ hints.
- **partial:** one independent correct, or several correct with hints.
- **fail:** no independent problem correct.

### `interleave`: choosing the method

Give 4–6 problems from the topics studied so far, shuffled, **without saying which method applies**. Before solving each one, the student names the method and the reason in one line. Only then do they solve it.

Example set:
- $\int x \cos x\,dx$ (parts)
- $\int \frac{2x}{x^2+1} dx$ (substitution)
- $\int \frac{1}{x^2-1} dx$ (partial fractions)
- $\lim_{x\to 0} \frac{\sin 3x}{x}$ (known limit, no L'Hôpital needed)
- $\lim_{x\to\infty} \frac{3x^2+1}{5x^2-x}$ (divide by the highest power)
- Eigenvalues of $\begin{pmatrix} 2 & 1 \\ 0 & 3 \end{pmatrix}$ (triangular, read the diagonal)

Grade method choice and execution separately. Wrong choices are the main gaps: "confuses when to use substitution vs parts", "uses L'Hôpital where a known limit is enough".

- **pass:** at least 80 % of methods chosen correctly and most problems solved.
- **partial:** 50–79 % of choices right, or right choices with execution errors.
- **fail:** under 50 % of choices right.

### `polish`: exam level, timed

1. Pick 1–3 problems at the level of the real exam, using the structure profile (points, sub-parts, wording). Give a time per problem in proportion to its points on the real exam.
2. The student writes complete solutions as they would on the exam: justification, notation, final answer.
3. Grade with a rubric of steps, as in Grade mode. Comment on presentation too: missing justifications, unstated hypotheses ("by continuity" without saying where it was proven), answer not simplified.

Example: "Let $f(x) = x e^{-x}$. Find domain, intervals of monotonicity, extrema, concavity and asymptotes. Sketch the graph." 25 minutes.

- **pass:** at least 75 % of the rubric within time.
- **partial:** 50–74 %, or above 75 % but over time.
- **fail:** under 50 %.

### `technique`: multiple-choice and true/false strategy

Teach one or two strategies per session. For each: show it on one item (ask the student first), then they apply it to 2–3 new items.

- **Elimination by sanity checks.** Sign, behaviour at a point or at infinity, parity. *"$\int_0^1 e^{-x^2}dx =$ (a) $-0.75$ (b) $0.75$ (c) $1.5$ (d) $0$"*: the integrand is positive and below 1 on $[0,1]$, so only (b) is possible.
- **Plugging values.** Test the options at $x = 0$ or $x = 1$. *"If $f(x) = \frac{x}{x^2+1}$, then $f'(x) =$"*: $f'(0) = 1$, so any option that gives $0$ or $-1$ at $x=0$ is out.
- **Differentiate the options.** For an antiderivative question, differentiate each option instead of integrating.
- **Counterexamples for true/false.** A universal claim falls with one counterexample:
  - "If $f$ is continuous at $a$, then $f$ is differentiable at $a$." False: $f(x) = |x|$ at $a = 0$.
  - "If $f'(a) = 0$, then $f$ has an extremum at $a$." False: $f(x) = x^3$ at $0$.
  - "If $A^2 = 0$, then $A = 0$." False: $A = \begin{pmatrix} 0 & 1 \\ 0 & 0 \end{pmatrix}$.
  - "$\det(A+B) = \det A + \det B$." False: $A = B = I_2$ gives $4 \neq 2$.
  Keep a small stock of standard counterexamples per topic: $|x|$, $x^3$, $x\sin\frac1x$, $\frac{1}{x}$ on $(0,1)$, nilpotent and rotation matrices.
- **Back-solving.** Plug each option into the condition. *"For which $k$ does $\begin{cases} x + ky = 1 \\ 2x + 4y = 2\end{cases}$ have infinitely many solutions?"*: try each option; only $k = 2$ makes the second equation twice the first.
- **Special cases.** Test a general claim with $n = 1$, $I$, the zero matrix or a constant function before working the general case.

- **pass:** applies the strategy correctly to new items without being told which one to use.
- **partial:** applies it when told which one to use.
- **fail:** can't apply it even when told.

### `drill`: timed MC/TF set

1. Build a set of MC/TF items on the session's topics in the real exam's format. Size it from `minutes` and the real exam's time per item (default about 2 minutes per MC item and 1 per TF item).
2. Give all items at once with the time limit. **Don't correct along the way.**
3. At the end: score and time used. Then review **every** wrong option the student picked: why it tempts, which mistake it comes from, its cause (`concept`, `method`, `execution`, `recall`, `time`) and the right reasoning in two lines.

- **pass:** at least 80 % within time.
- **partial:** 50–79 %, or at least 80 % over time.
- **fail:** under 50 %.

### `proof_understand`: idea and skeleton of a proof

1. **Statement.** State the theorem precisely. Ask: "What is each hypothesis for?" and "What exactly do we have to show?"
2. **Idea in one sentence.**
3. **Skeleton.** 3–6 numbered key steps, each with the fact it uses. Before revealing each step, ask the student what should come next.
4. **Hypotheses.** For each hypothesis, where it is used and a counterexample when it is dropped.
5. **Immediate recall.** The student restates the skeleton without looking. Correct it.

Example: **if $f$ is differentiable at $a$, then $f$ is continuous at $a$.**
- Goal: $\lim_{x\to a} f(x) = f(a)$, that is, $\lim_{x\to a} \big(f(x) - f(a)\big) = 0$.
- Idea: write the difference as the difference quotient times $(x-a)$.
- Skeleton:
  1. For $x \neq a$: $f(x) - f(a) = \dfrac{f(x)-f(a)}{x-a}\,(x-a)$.
  2. $\lim_{x\to a} \dfrac{f(x)-f(a)}{x-a} = f'(a)$ exists (hypothesis), and $\lim_{x\to a} (x-a) = 0$.
  3. Both limits exist, so the limit of the product is the product of the limits: $f'(a)\cdot 0 = 0$.
  4. Hence $\lim_{x\to a} f(x) = f(a)$.
- Where the hypothesis is used: step 2, the limit of the quotient must exist and be finite. The converse is false: $|x|$ at $0$.

Other proofs that fit this kind: Rolle ⇒ Mean Value Theorem (auxiliary function $g(x) = f(x) - \frac{f(b)-f(a)}{b-a}(x-a)$); the Fundamental Theorem of Calculus part 1 (squeeze with the extreme values of $f$ on $[x, x+h]$); eigenvectors of distinct eigenvalues are linearly independent (induction, apply $A - \lambda_k I$).

- **pass:** restates the skeleton correctly in step 5, including where the hypothesis is used.
- **partial:** the skeleton has the idea but misses a step or the role of a hypothesis.
- **fail:** can't restate the idea.

### `proof_recall`: writing the proof from memory

The student writes the proof **without seeing it**: no notes, no skeleton, no hints before they finish.

1. Give only the theorem's name, or the statement if the course expects it given. If not given, the statement is part of what they recall.
2. The student writes the whole proof. Wait until they say they are done.
3. Grade against the course's version, under four headings:
   - **Statement:** hypotheses and conclusion complete and correct.
   - **Key steps:** each step of the skeleton present and justified.
   - **Hypotheses used:** each one used where it is needed, and nothing assumed that is not given.
   - **Logical gaps:** circular reasoning (using what is to be proved), assuming the converse, unjustified exchange of limits, "it's obvious" where the course requires an argument, a quantifier in the wrong order.
4. Feedback, in this order: what is right; the **first** gap, with the exact fix; a one-line memory cue for next time ("multiply and divide by $x-a$").
5. The student rewrites only the missing or wrong step (or the whole proof after a `fail`), still without looking.

Typical gap in the example above: the student writes "$f$ is continuous at $a$, so $\lim_{x\to a} f(x) = f(a)$". That uses the conclusion as a premise. Log it as `uses continuity of f instead of the limit of the difference quotient`.

- **pass:** statement right, every key step present and justified, no logical gaps.
- **partial:** skeleton right, but one step unjustified or a hypothesis misused.
- **fail:** missing the central idea, circular, or the statement is wrong.

### `proof_polish`: the proof under exam conditions

For proofs the student already writes from memory. Give the statement as the real exam would word it, and a time limit in proportion to the proof's points on the exam. The student writes it with full rigor. Grade it as in `proof_recall`, and also as the exam would: complete statement, every hypothesis invoked by name where it is used, no "clearly" in place of an argument, clean notation.

- **pass:** at least 75 % of the proof's rubric within time.
- **partial:** 50–74 %, or above 75 % but over time.
- **fail:** under 50 %.

### `review` and `proof_review`: spaced review by active recall

Never reread. Start cold, and start from the earlier `gaps` for this item.

- **`review`:** one exercise on the item from memory, no notes, then check it together. Example for integration by parts: $\int x^2 \ln x\,dx$ cold, then "why $u = \ln x$ here?". If time is left, a second exercise aimed at the last gap.
  - **Flashcard variant** (for definitions and statements, and for ad-hoc "quiz me"): one card at a time, for example "definition of $\lim_{x\to a} f(x) = L$", "statement of the Mean Value Theorem", "when is a set of vectors linearly independent?", "definition of eigenvalue". Grade exactly: all hypotheses, quantifiers in the right order, the right conclusion. "For every $\varepsilon > 0$ there exists $\delta > 0$ such that $0 < |x-a| < \delta \Rightarrow |f(x) - L| < \varepsilon$" is right; swapping the quantifiers or dropping $0 < |x-a|$ is wrong. Wrong cards come back at the end of the session.
- **`proof_review`:** first the student **states** the theorem with its hypotheses (most lost points come from wrong statements). Then they write the proof from memory, and you check it as in `proof_recall`, focusing on the step that failed last time.

- **pass:** right without help, and the earlier gap is gone.
- **partial:** the core is right but an earlier gap is still there, or it needed prompts.
- **fail:** can't recall the core, or the statement is wrong.

### `final` and `final_proof`: the last study day

No new material. Short and close to exam conditions.

- **`final`:** one quick exercise per tier 1 item in the session (or for the row's item), from memory.
- **`final_proof`:** a recall of each key proof: the statement with its hypotheses, then the proof (or its skeleton, if time is short), graded as in `proof_recall`.

End with one line on how ready the student is and the single thing to remember on exam day.

- **pass:** everything right alone. **partial:** most right, or right with prompts. **fail:** a tier 1 item or a key proof can't be done.

### `weak_points`: remedy for an open error

The `method` column names the open error (`E00x`, from plan-maker's `errors.csv`) and its remedy. Read that error's row in `errors.csv` for its `topic`, `subskill`, `error_type` and `cause`. `item_id` may be blank: then the error is on the topic in the row's `topic`. If `method` names several errors, work through them in the order given.

1. **Diagnose cold.** One short problem that triggers that error, without saying which error you are testing. Example for `drops the inner derivative`: $\frac{d}{dx}\sin^2(3x)$.
2. **Remedy by cause**, as `method` says (the table is in `study-methods.md`):
   - `concept`: re-teach the idea behind it (as in `why`), then two guided exercises.
   - `method`: a mixed set where the method is not given; the student justifies each choice. Example: $\int x e^{x^2} dx$, $\int x e^{x} dx$, $\int \frac{x}{x^2+1} dx$: substitution or parts?
   - `execution`: an accuracy drill of short exercises checked line by line, with a checking habit ("after differentiating, count the factors: one per layer").
   - `recall`: write it from memory, compare with the course's version, rewrite the missing steps, then write it once more.
   - `time`: a timed set at exam pace on the same step.
3. **Check.** Two more targeted problems with different surfaces, for example $\frac{d}{dx} e^{\cos(x^2)}$ and $\frac{d}{dx}\sqrt{1+\sin^2(2x)}$.
4. The error is **closed for today** if both check problems are right without help.

Without a named error, `method` says what to do instead (redo recently failed exercises, or a timed mixed set on tier 1). Run that as `practice` or `polish`.

Log in `gaps` the errors that are still open, worded as the error's `subskill`/`error_type` in `errors.csv`, so plan-maker can match them. Put the error ids and their state in `notes`, for example `E003 closed; E005 still open`.

- **pass:** every named error closed.
- **partial:** some closed, or closed only with help.
- **fail:** none closed.

### `light`: recognise the item

For low-probability items. One solved example (ask the student for the next step before you show it), then one exercise they do alone. Keep to the time box and don't add material.

- **pass:** the exercise right alone. **partial:** right with hints. **fail:** not done even with hints.

### `exam`: practice exam

Run Generate mode with the row's `directive`. Tell the student to take it timed and without notes, and to send their answers when done. Don't help during the exam. If they send the answers in the same conversation, grade them (Grade mode), which also logs this row. If they take it later, the row is logged when the exam is graded.

### `exam_review`: going over the exam

Usually the day after the exam.

1. If the exam of the row's `directive` is not graded yet, grade it first (Grade mode).
2. Go over **every** mistake, one at a time, by active recall: show the item and the student's answer, ask them to find what is wrong before you say it, then have them redo the item (or the failed step) alone.
3. For each `concept` or `method` mistake, give one fresh problem of the same type to confirm it is understood.
4. Close with the 1–3 things that matter most, and tell the student to update the plan with plan-maker ("actualizá el plan").

Log the row with `gaps` only for problems that are **not** already recorded as mistakes of that exam in `history.json`, because those are already in `errors.csv`.

- **pass:** fixes every mistake alone. **partial:** fixes most, or with hints. **fail:** can't fix most of them.

### `buffer`: catch-up time

Ask the student what to use it for. By default, run one missed session of this plan that they pick, with its own `kind` and `method`, and log it under **its** `session_id`. Otherwise, do timed extra practice on tier 1 items, run as `polish`. Log the `buffer` row itself with what was done in `notes`.

- **outcome:** that of the work done in it.

---

## Ending each session

Before logging, tell the student in two or three lines:
1. The outcome.
2. The gaps, in plain words.
3. One concrete thing to remember next time (a memory cue, a check habit, a decision rule).

Then append the row to `session_log.csv` as described in SKILL.md.
