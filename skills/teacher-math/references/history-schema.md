# History and exam metadata

There are two files:

- `output/exams/history.json` holds one compact entry per generated exam. It is read before every new exam, to avoid repeats and to target weaknesses, and by `plan-maker`.
- `output/exams/<exam_id>/meta.json` holds the full record of one exam, including the solutions. It is read in grade mode.

## `history.json`

```json
{
  "exams": [
    {
      "id": "2026-12-01_limits-chain-rule",
      "created": "2026-12-01",
      "directive": "T03",
      "override": null,
      "mode": "variety",
      "format": "mixed",
      "difficulty": "as_exam",
      "topics": ["Limits", "Derivatives: chain rule"],
      "total_points": 100,
      "duration_min": 120,
      "items": [
        {
          "n": 1,
          "topic": "Limits",
          "subskill": "0/0 indeterminate form",
          "type": "written",
          "points": 20,
          "fingerprint": "limit of rational function, factor and cancel, finite point"
        },
        {
          "n": 2,
          "topic": "Derivatives: chain rule",
          "subskill": "nested chain rule",
          "type": "mc",
          "points": 10,
          "fingerprint": "derivative of trig of polynomial inside a power"
        }
      ],
      "status": "graded",
      "score": 72,
      "item_results": [
        {"n": 1, "earned": 15, "max": 20},
        {"n": 2, "earned": 0, "max": 10}
      ],
      "mistakes": [
        {
          "topic": "Derivatives: chain rule",
          "subskill": "nested chain rule",
          "error_type": "drops the inner derivative",
          "item": 2
        }
      ]
    }
  ]
}
```

### Field notes

- `id` is the exam folder name, `YYYY-MM-DD_<slug>`.
- `directive` is the directive `id` from the plan. It is `null` when the user asked for something outside the plan, and then `override` describes the request.
- `status` is `ungraded` or `graded`. `score`, `item_results` and `mistakes` are filled only when the exam is graded.
- `score` is a percentage from 0 to 100.
- `fingerprint` is a short, normalized description of the item's **setup** without its specific numbers. Two items with the same fingerprint count as the same exercise in `variety` mode. Some good fingerprints:
  - `"limit at infinity, rational function, equal degrees"`
  - `"definite integral by substitution, exponential inner function"`
  - `"eigenvalues of 2x2 matrix with repeated eigenvalue"`
  - `"related rates, expanding circle area"`
- `subskill` must be specific enough to target in reinforcement. `"integration"` is too broad; `"integration by parts, choosing u for log·polynomial"` is useful.
- `error_type` describes the student's mistake in a reusable way: `"sign error when distributing the minus"`, `"forgets the constant of integration"`, `"wrong order in matrix product"`.

## `meta.json`

```json
{
  "id": "2026-12-01_limits-chain-rule",
  "directive": { "id": "T03", "mode": "variety", "format": "mixed", "topics": [ ... ] },
  "structure_profile": {
    "source": "data/reference/midterm-2025.pdf",
    "item_types": "4 written + 6 mc",
    "total_points": 100,
    "duration_min": 120,
    "instructions": "Justify every step. Calculators are not allowed."
  },
  "items": [
    {
      "n": 1,
      "topic": "Limits",
      "subskill": "0/0 indeterminate form",
      "type": "written",
      "points": 20,
      "fingerprint": "limit of rational function, factor and cancel, finite point",
      "statement": "Compute $\\lim_{x\\to 2} \\dfrac{x^2-4}{x^2-x-2}$.",
      "solution": "Factor: $\\frac{(x-2)(x+2)}{(x-2)(x+1)} = \\frac{x+2}{x+1}$ for $x\\neq 2$, so the limit is $\\frac{4}{3}$.",
      "answer": "4/3",
      "rubric": [
        {"step": "Detects 0/0 form", "points": 4},
        {"step": "Factors numerator and denominator correctly", "points": 10},
        {"step": "Cancels and evaluates to 4/3", "points": 6}
      ]
    },
    {
      "n": 2,
      "topic": "Derivatives: chain rule",
      "subskill": "nested chain rule",
      "type": "mc",
      "points": 10,
      "fingerprint": "derivative of trig of polynomial inside a power",
      "statement": "If $f(x) = \\sin^3(x^2+1)$, then $f'(x) =$",
      "options": {
        "a": "$3\\sin^2(x^2+1)\\cos(x^2+1)\\cdot 2x$",
        "b": "$3\\sin^2(x^2+1)\\cos(x^2+1)$",
        "c": "$3\\cos^2(x^2+1)\\cdot 2x$",
        "d": "$\\cos^3(x^2+1)\\cdot 2x$"
      },
      "correct": "a",
      "distractor_rationale": {
        "b": "drops the innermost derivative 2x",
        "c": "differentiates the power and the sine in one step",
        "d": "differentiates sin^3 as cos^3"
      },
      "solution": "Outer power, then sine, then the polynomial: $3\\sin^2(x^2+1)\\cdot\\cos(x^2+1)\\cdot 2x$."
    }
  ]
}
```

In grade mode, `item_results` and `mistakes` go into `history.json`, not into `meta.json`. The per-item comments go into `solution.html`.
