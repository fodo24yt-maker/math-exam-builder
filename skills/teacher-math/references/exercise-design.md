# Writing good exam items

## Match the course, not a textbook

- Use the course's notation. Look at the notes and past exams before you write. Common splits are $\ln x$ vs $\log x$, $f'(x)$ vs $\frac{dy}{dx}$, $\vec v$ vs $\mathbf v$, $\mathbb R^n$ vectors as rows vs columns, and $\arctan$ vs $\tan^{-1}$.
- Use the course's kind of objects. If the past exams only use polynomials, exponentials and trig functions, do not bring in hyperbolic functions. If they use 3×3 matrices, do not jump to 4×4.
- Use the course's wording. If the real exam says "Justify your answer" or "Determine, if it exists", say the same.

## Open-ended (written) items

- **One clear task per sub-part.** "a) Find the critical points of $f$. b) Classify them. c) Find the absolute extrema on $[0,3]$." is better than one sentence that asks for all three.
- **Chain sub-parts carefully.** If b) depends on a), a student who gets a) wrong loses b) too. That is fine when the real exam does it. Otherwise, give the intermediate result: "b) Knowing that the critical points are $x=1$ and $x=3$, classify them."
- **Say which method is required** when the course demands it: "using the definition of the derivative", "without L'Hôpital's rule", "by Gaussian elimination".
- **Make the answer checkable.** Ask for an exact value, a classified set, a matrix, or a proof of a precise statement.
- **Clean numbers** when the course expects hand computation: integer or simple-fraction roots, perfect squares under roots and integrals that close in elementary functions. Build items backwards from the answer you want. For example, choose the roots, expand the polynomial, then ask for the roots.
- **Rubric.** Split the points into steps that a grader can see on paper, as in `history-schema.md`: setting up, the key technique, algebra, the final answer and its interpretation.

## Multiple-choice (mc) items

- **Exactly one correct option.** Check every option, not only the one you meant to be right.
- **Each distractor comes from one specific mistake.** Record the mistake in `distractor_rationale`. Good sources:
  - a missing factor (dropping the inner derivative, forgetting the $\frac{1}{2}$ from a substitution);
  - a sign error (when distributing a minus, or with $\frac{d}{dx}\cos x$);
  - a wrong rule ($(fg)' = f'g'$, $\int \frac{1}{x^2}dx = \ln x^2$);
  - a wrong order ($AB$ vs $BA$, the bounds of a definite integral swapped);
  - a domain or edge case ignored (a removable discontinuity read as a value, a missed absolute value in $\int \frac{1}{x}dx$).
- **Same form for every option.** All options are simplified the same way and have about the same length, so that form gives nothing away.
- **No "all of the above" or "none of the above"** unless the real exam uses them.
- **Vary the position of the correct option** across the exam.
- Use **conceptual MC items** where the course tests concepts. For example: "Which of the following functions is continuous at 0 but not differentiable there?"

## Weights and length

- Give points in proportion to the work an item takes, using the real exam's point scale (for example 100 points or 10 points).
- Calibrate the length against the duration. Estimate how many minutes a well-prepared student needs for each item. The total should be about 80–90% of the duration, because the real exam is timed.

## Variety without drifting

To make a new item for the same subskill, change the **setup**, not just the numbers:
- **Limits, 0/0 form:** factorable rational → conjugate with a root → trig limit with $\frac{\sin x}{x}$ → limit that needs a change of variable.
- **Integration by parts:** polynomial·exponential → polynomial·trig → log·polynomial → a cyclic integral like $e^x\sin x$.
- **Linear systems:** unique solution → infinitely many solutions with one parameter → a system whose consistency depends on a parameter $k$.

Stay inside what the course covers. Variety means a different angle on the same syllabus, not new topics.

## Final self-check for each item

1. Did I solve it fully, and does the answer match `meta.json`?
2. Is it at the course's level: the same tools and about the same number of steps as the past exams?
3. Is the statement complete and unambiguous?
4. Does it avoid excluded topics, even as a sub-step?
5. In `variety` mode, is its fingerprint new?
