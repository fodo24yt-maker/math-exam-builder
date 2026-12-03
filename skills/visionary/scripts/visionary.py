#!/usr/bin/env python3
"""Visionary: probability model for "what will appear on the next exam".

Standard library only. Three subcommands:

  validate  - check exam_bank.csv / course_signals.csv / syllabus_scope.csv
  backtest  - walk-forward test on the latest past sittings, tunes gamma / markov weight
  predict   - probabilities for the upcoming exam + blueprint + topic weights

Model (see references/statistical-model.md for the maths and the reasons):
  1. Discounted Beta-Binomial per item (recency decay gamma, source and professor weights).
  2. Empirical-Bayes prior: leave-one-out rate of the item's topic (-> unit -> global),
     prior strength k from the method of moments, clamped to [K_MIN, K_MAX].
  3. Per-item first-order Markov transition (rotation / alternation), shrunk to p_base
     and blended with weight lambda_markov.
  4. Course signals for the current term (theory, practice sheets, expected level).
  5. Exam-size constraint: one logit shift so sum(p) ~ expected number of items.
  6. Teacher statements override everything ("out" -> 0.02, "in" -> >= 0.85).
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import random
import statistics
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date as _date

SCHEMA_VERSION = "1.0"

# ----------------------------------------------------------------------------- defaults
DEFAULTS = {
    "gamma": 0.8,             # recency decay per sitting
    "lambda_markov": 0.5,     # weight of the rotation (Markov) estimate
    "markov_c": 2.0,          # pseudo-count shrinking transitions toward p_base
    "k_min": 1.0,
    "k_max": 3.0,
    "prof_change_weight": 0.5,
    "partial_weight": 0.5,
    "constraint": True,
    "max_shift": 1.5,         # |delta| cap for the exam-size constraint (logit units)
}
SOURCE_WEIGHTS = {
    "same_course": 1.0,
    "official": 1.0,
    "same_institution": 0.6,
    "other_institution": 0.3,
}
# Course-signal effects, in logit units (bounded, each one reported in the rationale)
THEORY_BONUS = 0.4
PRACTICE_BONUS_PER = 0.15
PRACTICE_CAP = 4
LEVEL_SHIFT = {"core": 0.3, "expected": 0.0, "possible": -0.4, "out_of_level": -2.0}
OUT_OF_LEVEL_CAP = 0.10
EMPHASIS_BONUS = 0.7
TEACHER_OUT_P = 0.02
TEACHER_IN_FLOOR = 0.85
P_MAX = 0.95             # never claim certainty from history alone ("will definitely come")
UNKNOWN_ITEM_P = 0.05     # backtest: probability given to an item nobody could foresee
P_CLIP = (0.01, 0.99)
GAMMA_GRID = [0.6, 0.7, 0.8, 0.9, 1.0]
LAMBDA_GRID = [0.0, 0.5, 1.0]
TIERS = [(0.60, "tier1"), (0.35, "tier2"), (0.15, "tier3"), (0.0, "low")]

PRIMARY_SOURCES = {"same_course", "official"}

BANK_REQUIRED = ["sitting_id", "date", "evaluation", "item_id", "unit", "topic",
                 "exercise_type", "points"]


# ----------------------------------------------------------------------------- helpers
def logit(p: float) -> float:
    p = min(max(p, 1e-6), 1 - 1e-6)
    return math.log(p / (1 - p))


def sigmoid(x: float) -> float:
    if x >= 0:
        return 1 / (1 + math.exp(-x))
    e = math.exp(x)
    return e / (1 + e)


def truthy(v) -> bool:
    return str(v).strip().lower() in {"1", "true", "yes", "y", "si", "sí", "x"}


def fnum(v, default=0.0) -> float:
    try:
        s = str(v).strip().replace(",", ".")
        return float(s) if s else default
    except ValueError:
        return default


BRIER_MARGIN = 0.002   # a Brier gain smaller than this is a tie
BSS_MARGIN = 0.01      # skill vs the base rate below this is a tie: no real edge


def read_csv(path):
    if not path or not os.path.exists(path):
        return []
    rows = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            if None in row:   # more fields than the header: an unquoted comma
                sys.exit(f"{os.path.basename(path)} line {len(rows) + 2}: more fields than the "
                         "header. Wrap fields that contain commas in double quotes "
                         "(\"a, b\"), or use ';' inside them.")
            rows.append({(k or "").strip(): (v or "").strip() for k, v in row.items()})
    return rows


def write_csv(path, rows, columns):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


def r3(x):
    return None if x is None else round(x, 3)


# ----------------------------------------------------------------------------- data model
@dataclass
class Sitting:
    sid: str
    date: str
    evaluation: str
    setter: str = ""
    source_type: str = "same_course"
    partial: bool = False
    items: dict = field(default_factory=dict)      # item_id -> points
    q_of: dict = field(default_factory=dict)       # item_id -> q_no
    text_of: dict = field(default_factory=dict)    # item_id -> text
    section_of: dict = field(default_factory=dict)
    slots: list = field(default_factory=list)      # [(q_no, section, points)]
    total_points: float = 0.0
    repeats: int = 0
    rows: int = 0
    units: set = field(default_factory=set)


@dataclass
class Item:
    item_id: str
    unit: str = ""
    topic: str = ""
    exercise_type: str = ""
    is_proof: bool = False
    proof_statement: str = ""


@dataclass
class Signal:
    in_theory: bool = False
    practice_count: int = 0
    teacher_statement: str = "none"   # none | in | out | emphasized
    expected_level: str = "expected"  # core | expected | possible | out_of_level
    level_reason: str = ""


class Data:
    def __init__(self, bank_rows, signal_rows, scope_rows, evaluations):
        self.warnings: list[str] = []
        self.errors: list[str] = []
        self.items: dict[str, Item] = {}
        self.sittings: dict[str, Sitting] = {}
        self.eval_weight = evaluations   # {"P1": 1.0, "R1": 0.7}; first key = main evaluation
        self.main_eval = next(iter(evaluations))
        self._load_bank(bank_rows)
        self.signals: dict[str, Signal] = {}
        self._load_signals(signal_rows)
        self.scope = {}
        self._load_scope(scope_rows)

    # -- loading
    def _item(self, row):
        iid = row["item_id"]
        it = self.items.get(iid)
        if it is None:
            it = Item(iid, row.get("unit", ""), row.get("topic", ""),
                      row.get("exercise_type", ""), truthy(row.get("is_proof", "")),
                      row.get("proof_statement", ""))
            self.items[iid] = it
        else:
            for attr in ("unit", "topic"):
                if row.get(attr) and getattr(it, attr) and row[attr] != getattr(it, attr):
                    self.warnings.append(
                        f"item {iid}: {attr} '{row[attr]}' differs from '{getattr(it, attr)}' "
                        f"(an item must keep one {attr}; rename one of them)")
            if not it.proof_statement and row.get("proof_statement"):
                it.proof_statement = row["proof_statement"]
            it.is_proof = it.is_proof or truthy(row.get("is_proof", ""))
        return it

    def _load_bank(self, rows):
        if rows:
            missing = [c for c in BANK_REQUIRED if c not in rows[0]]
            if missing:
                self.errors.append(f"exam_bank.csv is missing columns: {missing}")
                return
        for n, row in enumerate(rows, start=2):
            if not row.get("item_id") or not row.get("sitting_id"):
                self.errors.append(f"exam_bank.csv line {n}: empty sitting_id or item_id")
                continue
            if not row.get("date"):
                self.errors.append(f"exam_bank.csv line {n}: empty date (use YYYY-MM or YYYY-MM-DD)")
                continue
            it = self._item(row)
            sid = row["sitting_id"]
            s = self.sittings.get(sid)
            if s is None:
                s = Sitting(sid, row["date"], row["evaluation"], row.get("setter", ""),
                            row.get("source_type", "") or "same_course",
                            truthy(row.get("partial", "")))
                self.sittings[sid] = s
            else:
                if row["date"] != s.date or row["evaluation"] != s.evaluation:
                    self.warnings.append(f"sitting {sid}: inconsistent date/evaluation at line {n}")
            if s.source_type not in SOURCE_WEIGHTS:
                self.warnings.append(f"sitting {sid}: unknown source_type '{s.source_type}', "
                                     f"treated as other_institution")
            pts = fnum(row.get("points"), 0.0)
            s.units.add(it.unit)
            s.items[it.item_id] = s.items.get(it.item_id, 0.0) + pts
            q = row.get("q_no", "")
            s.q_of.setdefault(it.item_id, q)
            s.section_of.setdefault(it.item_id, row.get("section", ""))
            if row.get("text"):
                s.text_of.setdefault(it.item_id, row["text"])
            s.slots.append((q, row.get("section", ""), pts))
            s.total_points += pts
            s.rows += 1
            if row.get("repeat_of"):
                s.repeats += 1

    def _load_signals(self, rows):
        for row in rows:
            iid = row.get("item_id")
            if not iid:
                continue
            self._item({**row, "item_id": iid})
            lvl = (row.get("expected_level") or "expected").strip().lower()
            if lvl not in LEVEL_SHIFT:
                self.warnings.append(f"course_signals: item {iid} has unknown expected_level '{lvl}'")
                lvl = "expected"
            ts = (row.get("teacher_statement") or "none").strip().lower()
            if ts not in {"none", "in", "out", "emphasized"}:
                self.warnings.append(f"course_signals: item {iid} has unknown teacher_statement '{ts}'")
                ts = "none"
            self.signals[iid] = Signal(truthy(row.get("in_theory", "")),
                                       int(fnum(row.get("practice_count"), 0)), ts, lvl,
                                       row.get("level_reason", ""))

    def _load_scope(self, rows):
        for row in rows:
            t = row.get("topic")
            if not t:
                continue
            self.scope[t] = {
                "in_scope": truthy(row.get("in_scope_upcoming", "yes") or "yes"),
                "added_in": row.get("added_in", ""),
                "removed_in": row.get("removed_in", ""),
            }
        if self.scope:
            unknown = sorted({it.topic for it in self.items.values()} - set(self.scope))
            if unknown:
                self.warnings.append("topics missing from syllabus_scope.csv (assumed always in "
                                     "scope): " + ", ".join(unknown))

    # -- queries
    def eligible(self, topic, date_str):
        sc = self.scope.get(topic)
        if not sc:
            return True
        if sc["added_in"] and date_str < sc["added_in"]:
            return False
        if sc["removed_in"] and date_str >= sc["removed_in"]:
            return False
        return True

    def in_scope_upcoming(self, topic):
        sc = self.scope.get(topic)
        return True if not sc else sc["in_scope"]

    def ordered_sittings(self):
        """Sittings of the target evaluation(s), oldest first (primary and secondary)."""
        out = [s for s in self.sittings.values() if s.evaluation in self.eval_weight]
        return sorted(out, key=lambda s: (s.date, s.sid))

    def is_primary(self, s):
        """Primary = the evaluation being predicted, written by this course.

        Secondary sittings (recuperatorios via --also, other catedras, other institutions) are
        evidence too, but they are shorter or differently scoped: they never define the exam's
        size or slots, never enter the rotation chain, and an absence in them only counts when
        the sitting covered the item's unit.
        """
        return s.evaluation == self.main_eval and s.source_type in PRIMARY_SOURCES

    def primary_sittings(self):
        return [s for s in self.ordered_sittings() if self.is_primary(s)]


# ----------------------------------------------------------------------------- the model
def sitting_weight(s: Sitting, age: int, params, eval_weight, current_setter):
    w = params["gamma"] ** age
    w *= SOURCE_WEIGHTS.get(s.source_type, SOURCE_WEIGHTS["other_institution"])
    w *= eval_weight.get(s.evaluation, 1.0)
    if current_setter and s.setter and s.setter != current_setter:
        w *= params["prof_change_weight"]
    if s.partial:
        w *= params["partial_weight"]
    return w


def sitting_ages(data, train):
    """Age of each sitting = number of PRIMARY sittings after it (0 = latest primary)."""
    keys = sorted((s.date, s.sid) for s in train if data.is_primary(s))
    return {s.sid: sum(1 for k in keys if k > (s.date, s.sid)) for s in train}


def item_history(data, item, train, params, current_setter, ages=None):
    """Eligible history of one item: list of (sitting, x, weight, is_primary), oldest first."""
    ages = ages or sitting_ages(data, train)
    seq = []
    for s in train:
        if not data.eligible(item.topic, s.date):
            continue
        x = 1 if item.item_id in s.items else 0
        primary = data.is_primary(s)
        if not primary and not x and item.unit not in s.units:
            continue    # a secondary sitting that did not cover this unit says nothing
        w = sitting_weight(s, ages[s.sid], params, data.eval_weight, current_setter)
        seq.append((s, x, w, primary))
    return seq


def fit_prior_strength(stats, params):
    """Method of moments for Beta strength k, net of binomial noise, clamped."""
    # Only items with real history: an item seen in 1 weighted sitting is almost pure noise and
    # would make the between-item spread look like sampling error (k -> k_max).
    use = [st for st in stats.values() if st["n"] >= 2]
    if len(use) < 3:
        return params["k_max"]
    wts = [st["n"] for st in use]
    tot = sum(wts)
    rates = [st["s"] / st["n"] for st in use]
    mu = sum(w * r for w, r in zip(wts, rates)) / tot
    var = sum(w * (r - mu) ** 2 for w, r in zip(wts, rates)) / tot
    # expected binomial noise under n-weighting: sum(n * mu(1-mu)/n) / sum(n)
    noise = mu * (1 - mu) * len(use) / tot
    true_var = var - noise
    if true_var <= 1e-9 or mu <= 0 or mu >= 1:
        return params["k_max"]
    k = mu * (1 - mu) / true_var - 1
    return min(max(k, params["k_min"]), params["k_max"])


def loo_rate(group_s, group_n, s, n):
    rest_n = group_n - n
    if rest_n < 1:
        return None
    return (group_s - s) / rest_n


def predict_items(data, train, universe, params, signals=None, current_setter="",
                  target_items=None):
    """Return {item_id: result dict} for every item in `universe`.

    signals: dict item_id -> Signal, or None (backtest: history only).
    target_items: expected number of distinct items in the exam (for the constraint);
                  computed from `train` when None.
    """
    stats = {}
    ages = sitting_ages(data, train)
    for iid in universe:
        it = data.items[iid]
        full = item_history(data, it, train, params, current_setter, ages)
        s = sum(w * x for _, x, w, _ in full)
        n = sum(w for _, _, w, _ in full)
        stats[iid] = {"seq": [(a, x, w) for a, x, w, p in full if p],
                      "seq_all": [(a, x, w) for a, x, w, _ in full], "s": s, "n": n}

    # empirical-Bayes prior means (leave-one-out topic -> unit -> global)
    by_topic, by_unit = defaultdict(lambda: [0.0, 0.0]), defaultdict(lambda: [0.0, 0.0])
    g = [0.0, 0.0]
    for iid, st in stats.items():
        it = data.items[iid]
        for acc in (by_topic[it.topic], by_unit[it.unit], g):
            acc[0] += st["s"]
            acc[1] += st["n"]
    k = fit_prior_strength(stats, params)

    results = {}
    for iid, st in stats.items():
        it = data.items[iid]
        # Items inside a topic compete for the same slot (if one is fixed its siblings are rare),
        # so for an item WITH history the topic rate is a biased prior: use the global rate.
        # For an item WITHOUT history (new topic, never-examined theorem) the topic/unit rate
        # is the best available signal of how much that part of the course gets examined.
        m = None
        if st["n"] < 1:
            m, prior_from = loo_rate(*by_topic[it.topic], st["s"], st["n"]), "topic"
            if m is None:
                m, prior_from = loo_rate(*by_unit[it.unit], st["s"], st["n"]), "unit"
        if m is None:
            m, prior_from = loo_rate(*g, st["s"], st["n"]), "global"
        if m is None:
            m, prior_from = 0.25, "default"
        m = min(max(m, 0.02), 0.9)
        alpha = st["s"] + k * m
        beta = st["n"] - st["s"] + k * (1 - m)
        p_base = alpha / (alpha + beta)

        # rotation: per-item first-order Markov chain on PRIMARY sittings, shrunk toward p_base
        seq = st["seq"]
        trans = {0: [0.0, 0.0], 1: [0.0, 0.0]}
        for j in range(1, len(seq)):
            prev, cur, w = seq[j - 1][1], seq[j][1], seq[j][2]
            trans[prev][0] += w * cur
            trans[prev][1] += w
        if seq:
            state = seq[-1][1]
            c = params["markov_c"]
            p_markov = (trans[state][0] + c * p_base) / (trans[state][1] + c)
        else:
            state, p_markov = None, p_base
        lam = params["lambda_markov"]
        p_dyn = (1 - lam) * p_base + lam * p_markov

        x = logit(p_dyn)
        course_parts = []
        sig = signals.get(iid) if signals else None
        if sig:
            if sig.in_theory:
                x += THEORY_BONUS
                course_parts.append(("theory", THEORY_BONUS))
            if sig.practice_count > 0:
                b = PRACTICE_BONUS_PER * min(sig.practice_count, PRACTICE_CAP)
                x += b
                course_parts.append(("practice", b))
            lv = LEVEL_SHIFT.get(sig.expected_level, 0.0)
            if lv:
                x += lv
                course_parts.append(("level", lv))
            if sig.teacher_statement == "emphasized":
                x += EMPHASIS_BONUS
                course_parts.append(("emphasized", EMPHASIS_BONUS))
        results[iid] = {
            "item": it, "seq": seq, "seq_all": st["seq_all"], "s": st["s"], "n": st["n"], "alpha": alpha, "beta": beta,
            "prior_mean": m, "prior_from": prior_from, "k": k, "p_base": p_base,
            "p_markov": p_markov, "state": state, "p_dyn": p_dyn, "x": x,
            "course_parts": course_parts, "signal": sig,
        }

    # exam-size constraint
    if target_items is None:
        target_items = expected_item_count(data, train, params, current_setter)
    delta = 0.0
    free = [r for r in results.values()
            if not (r["signal"] and r["signal"].teacher_statement in {"in", "out"})]
    fixed_sum = sum(TEACHER_IN_FLOOR for r in results.values()
                    if r["signal"] and r["signal"].teacher_statement == "in")
    if params["constraint"] and free and target_items:
        goal = max(target_items - fixed_sum, 0.5)
        lo, hi = -params["max_shift"], params["max_shift"]
        f = lambda d: sum(sigmoid(r["x"] + d) for r in free) - goal
        if f(lo) > 0:
            delta = lo
        elif f(hi) < 0:
            delta = hi
        else:
            for _ in range(60):
                mid = (lo + hi) / 2
                if f(mid) > 0:
                    hi = mid
                else:
                    lo = mid
            delta = (lo + hi) / 2

    for r in results.values():
        p = min(sigmoid(r["x"] + delta), P_MAX)
        sig = r["signal"]
        override = ""
        if sig and sig.expected_level == "out_of_level" and p > OUT_OF_LEVEL_CAP:
            p = OUT_OF_LEVEL_CAP
            override = "out_of_level_cap"
        if sig and sig.teacher_statement == "out":
            p, override = TEACHER_OUT_P, "teacher_out"
        elif sig and sig.teacher_statement == "in":
            p, override = max(p, TEACHER_IN_FLOOR), "teacher_in"
        r["delta"] = delta
        r["p_final"] = p
        r["override"] = override
    return results, {"k": k, "delta": delta, "target_items": target_items}


def expected_item_count(data, train, params, current_setter):
    prim = [s for s in train if data.is_primary(s)]
    if not prim:
        return None
    num = den = 0.0
    n = len(prim)
    for idx, s in enumerate(prim):
        w = sitting_weight(s, n - 1 - idx, params, data.eval_weight, current_setter)
        num += w * len(s.items)
        den += w
    return num / den if den else None


def beta_interval(alpha, beta, seed, item_id, draws=4000, q=(0.10, 0.90)):
    rng = random.Random(f"{seed}-{item_id}")
    xs = sorted(rng.betavariate(max(alpha, 1e-3), max(beta, 1e-3)) for _ in range(draws))
    return xs[int(q[0] * (draws - 1))], xs[int(q[1] * (draws - 1))]


# ----------------------------------------------------------------------------- labels
def pattern_signal(seq, topic_new):
    xs = [x for _, x, _ in seq]
    n = len(xs)
    if n < 3:
        return "new_in_syllabus" if topic_new or n == 0 else "few_data"
    a = sum(xs)
    if a == 0:
        return "never_asked"
    freq = a / n
    last3 = xs[-3:]
    switches = sum(1 for i in range(1, n) if xs[i] != xs[i - 1])
    if freq >= 0.7:
        return "fixed"
    if sum(last3) == 0:
        return "fading"
    if a >= 2 and 0.3 <= freq <= 0.7 and switches >= 0.7 * (n - 1):
        return "rotating"
    if sum(last3) / 3 >= freq + 0.3 and sum(last3) >= 2:
        return "rising"
    return "occasional"


def trend_of(seq):
    xs = [x for _, x, _ in seq]
    if len(xs) < 4:
        return "n/a"
    recent, old = xs[-3:], xs[:-3]
    d = sum(recent) / len(recent) - sum(old) / len(old)
    return "up" if d >= 0.25 else "down" if d <= -0.25 else "stable"


def confidence_of(n_eligible, width, has_backtest, beats_base=True):
    """has_backtest: a backtest ran. beats_base: its honest (blind / walk-forward) Brier skill
    against the base rate is positive. A model that doesn't beat "always predict the item's
    historical rate" has not earned `high` confidence, however narrow its intervals."""
    if not has_backtest or n_eligible < 4 or width > 0.5:
        return "low"
    if n_eligible >= 6 and width <= 0.35 and beats_base:
        return "high"
    return "medium"


def tier_of(p):
    for cut, name in TIERS:
        if p >= cut:
            return name
    return "low"


# ----------------------------------------------------------------------------- rationale
TXT = {
    "en": {
        "seen": "Appeared in {a} of {n} eligible sittings ({years})",
        "never": "Never asked in {n} eligible sittings",
        "nohist": "No past sittings cover this topic (new or never examined)",
        "usual": "usually Q{q}, ~{pts:g} pts",
        "last": "last seen {last}",
        "pattern": {"fixed": "fixed: almost every sitting", "rotating": "rotates: alternates with absences",
                    "rising": "rising in recent sittings", "fading": "fading: absent from the last 3",
                    "never_asked": "never asked", "new_in_syllabus": "new in the syllabus",
                    "few_data": "too few sittings to see a pattern", "occasional": "occasional"},
        "others": "also seen in secondary sources: {src}",
        "markov_back": "absent last time, and after an absence it tends to come back",
        "markov_stays_out": "absent last time, and after an absence it usually stays out",
        "markov_repeats": "appeared last time, and it usually repeats the next sitting",
        "markov_no_repeat": "appeared last time, and it rarely repeats back-to-back",
        "theory": "worked/proved in this term's theory",
        "practice": "{c} exercise(s) in this term's practice sheets",
        "level": {"core": "core skill for this course", "expected": "expected at this level",
                  "possible": "possible but less typical for this level",
                  "out_of_level": "above the course level"},
        "emphasized": "the teacher emphasized it",
        "teacher_in": "the teacher said it will be on the exam",
        "teacher_out": "the teacher said it will NOT be on the exam",
        "cap": "capped because it is above the course level",
        "result": "-> p={p:.2f} [{lo:.2f}-{hi:.2f}], confidence {conf}",
    },
    "es": {
        "seen": "Apareció en {a} de {n} parciales elegibles ({years})",
        "never": "Nunca se tomó en {n} parciales elegibles",
        "nohist": "Ningún parcial anterior cubre este tema (nuevo o nunca evaluado)",
        "usual": "suele ser el Ej. {q}, ~{pts:g} pts",
        "last": "última vez {last}",
        "pattern": {"fixed": "fijo: sale casi siempre", "rotating": "rota: alterna con ausencias",
                    "rising": "en aumento en los últimos parciales", "fading": "en baja: no salió en los últimos 3",
                    "never_asked": "nunca se tomó", "new_in_syllabus": "nuevo en el programa",
                    "few_data": "pocos parciales para ver un patrón", "occasional": "ocasional"},
        "others": "también aparece en fuentes secundarias: {src}",
        "markov_back": "no salió la última vez, y después de una ausencia suele volver",
        "markov_stays_out": "no salió la última vez, y después de una ausencia suele seguir sin salir",
        "markov_repeats": "salió la última vez, y suele repetirse en el siguiente",
        "markov_no_repeat": "salió la última vez, y rara vez se repite seguido",
        "theory": "se vio/demostró en el teórico de este año",
        "practice": "{c} ejercicio(s) en los prácticos de este año",
        "level": {"core": "habilidad central del curso", "expected": "esperable para este nivel",
                  "possible": "posible pero poco típico para este nivel",
                  "out_of_level": "por encima del nivel del curso"},
        "emphasized": "el docente lo remarcó",
        "teacher_in": "el docente dijo que entra",
        "teacher_out": "el docente dijo que NO entra",
        "cap": "limitado por estar por encima del nivel del curso",
        "result": "-> p={p:.2f} [{lo:.2f}-{hi:.2f}], confianza {conf}",
    },
}


def build_rationale(r, row, lang):
    t = TXT.get(lang, TXT["en"])
    parts = []
    n = row["eligible_sittings"]
    if n == 0:
        parts.append(t["nohist"])
    elif row["appearances"] == 0:
        parts.append(t["never"].format(n=n))
    else:
        s = t["seen"].format(a=row["appearances"], n=n, years=row["years_appeared"].replace(";", ", "))
        extra = []
        if row["usual_q"]:
            extra.append(t["usual"].format(q=row["usual_q"], pts=row["avg_points"] or 0))
        extra.append(t["last"].format(last=row["last_seen"]))
        parts.append(s + "; " + ", ".join(extra))
    if row["other_sources_seen"]:
        parts.append(t["others"].format(src=row["other_sources_seen"].replace(";", ", ")))
    if row["signal"] in t["pattern"] and row["signal"] not in {"never_asked"}:
        parts.append(t["pattern"][row["signal"]])
    # A rotation claim needs a history to rotate: never-asked items or 2-3 sittings would
    # turn one absent->absent step into "it usually stays out".
    # p_dyn is p_markov mixed in with weight lambda: with lambda = 0 there is no rotation claim
    if (r["state"] is not None and abs(r["p_dyn"] - r["p_base"]) >= 0.06
            and row["appearances"] > 0 and n >= 4):
        up = r["p_markov"] > r["p_base"]
        key = {(0, True): "markov_back", (0, False): "markov_stays_out",
               (1, True): "markov_repeats", (1, False): "markov_no_repeat"}[(r["state"], up)]
        parts.append(t[key])
    sig = r["signal"]
    if sig:
        if sig.in_theory:
            parts.append(t["theory"])
        if sig.practice_count:
            parts.append(t["practice"].format(c=sig.practice_count))
        lvl = t["level"].get(sig.expected_level, "")
        if sig.expected_level != "expected" or sig.level_reason:
            parts.append(lvl + (f" ({sig.level_reason})" if sig.level_reason else ""))
        if sig.teacher_statement == "emphasized":
            parts.append(t["emphasized"])
    if r["override"] == "teacher_in":
        parts.append(t["teacher_in"])
    elif r["override"] == "teacher_out":
        parts.append(t["teacher_out"])
    elif r["override"] == "out_of_level_cap":
        parts.append(t["cap"])
    text = "; ".join(parts) + " " + t["result"].format(
        p=row["p_final"], lo=row["ci80_low"], hi=row["ci80_high"], conf=row["confidence"])
    return text


# ----------------------------------------------------------------------------- table rows
PRED_COLUMNS = [
    "rank", "item_id", "unit", "topic", "exercise_type", "is_proof", "proof_statement",
    "appearances", "eligible_sittings", "years_appeared", "last_seen", "other_sources_seen",
    "usual_q", "avg_points",
    "weight_pct", "p_base", "p_final", "ci80_low", "ci80_high", "signal", "trend",
    "expected_level", "course_signal", "teacher_statement", "confidence", "tier",
    "expected_points", "example_past_question", "rationale",
]


def build_rows(data, results, train, seed, has_backtest, lang, beats_base=True):
    rows = []
    all_points = [p for s in train for p in s.items.values()]
    median_pts = statistics.median(all_points) if all_points else 0.0
    for iid, r in results.items():
        it = r["item"]
        seq = r["seq"]
        appeared = [s for s, x, _ in seq if x]
        others = [s for s, x, _ in r["seq_all"] if x and not data.is_primary(s)]
        pts = [s.items[iid] for s in appeared] or [s.items[iid] for s in others]
        avg_pts = statistics.fmean(pts) if pts else None
        shares = [(s.items.get(iid, 0.0) / s.total_points) if s.total_points else 0.0
                  for s, _, _ in seq]
        qs = Counter(s.q_of.get(iid, "") for s in appeared if s.q_of.get(iid, ""))
        lo, hi = beta_interval(r["alpha"], r["beta"], seed, iid)
        # same total logit shift as the point estimate (Markov blend + course + constraint)
        shift = r["x"] + r["delta"] - logit(r["p_base"])
        lo_f, hi_f = (min(sigmoid(logit(lo) + shift), P_MAX),
                      min(sigmoid(logit(hi) + shift), P_MAX))
        if r["override"]:
            lo_f, hi_f = min(lo_f, r["p_final"]), max(hi_f, r["p_final"])
            if r["override"] in {"teacher_out", "out_of_level_cap"}:
                lo_f, hi_f = min(lo_f, r["p_final"]), r["p_final"]
        topic_new = bool(data.scope.get(it.topic, {}).get("added_in"))
        signal = pattern_signal(seq, topic_new)
        conf = confidence_of(len(seq), hi - lo, has_backtest, beats_base)
        sig = r["signal"]
        course = []
        if sig:
            if sig.in_theory:
                course.append("theory")
            if sig.practice_count:
                course.append(f"practice:{sig.practice_count}")
        ex = ""
        if appeared or others:
            last = (appeared or others)[-1]
            txt = last.text_of.get(iid, "")
            ex = f"{last.sid} Q{last.q_of.get(iid, '?')}" + (f": {txt[:160]}" if txt else "")
        p = r["p_final"]
        row = {
            "item_id": iid, "unit": it.unit, "topic": it.topic,
            "exercise_type": it.exercise_type, "is_proof": "yes" if it.is_proof else "no",
            "proof_statement": it.proof_statement,
            "appearances": len(appeared), "eligible_sittings": len(seq),
            "years_appeared": ";".join(s.sid for s in appeared),
            "last_seen": appeared[-1].sid if appeared else "",
            "other_sources_seen": ";".join(s.sid for s in others),
            "usual_q": qs.most_common(1)[0][0] if qs else "",
            "avg_points": round(avg_pts, 2) if avg_pts is not None else "",
            "weight_pct": round(100 * statistics.fmean(shares), 1) if shares else 0.0,
            "p_base": r3(r["p_base"]), "p_final": r3(p),
            "ci80_low": r3(lo_f), "ci80_high": r3(hi_f),
            "signal": signal, "trend": trend_of(seq),
            "expected_level": sig.expected_level if sig else "",
            "course_signal": ";".join(course),
            "teacher_statement": sig.teacher_statement if sig else "none",
            "confidence": conf, "tier": tier_of(p),
            "expected_points": round(p * (avg_pts if avg_pts is not None else median_pts), 2),
            "example_past_question": ex,
        }
        row["rationale"] = build_rationale(r, row, lang)
        rows.append(row)
    rows.sort(key=lambda x: (-x["p_final"], -float(x["expected_points"] or 0), x["item_id"]))
    for i, row in enumerate(rows, 1):
        row["rank"] = i
    return rows


def build_blueprint(rows, data, train, template=""):
    """Most probable exam: the structure of one sitting (the latest primary one, or `template`),
    filled with the most probable items. The items are chosen first (top p_final, with one proof
    per proof slot of the template), then placed where they usually go (section, then q_no)."""
    prim = [s for s in train if data.is_primary(s)]
    if not prim:
        return [], ""
    base = next((s for s in prim if s.sid == template), None) if template else None
    if template and base is None:
        data.warnings.append(f"--blueprint-sitting {template} is not a primary sitting; "
                             "using the latest one")
    base = base or prim[-1]
    item_at = defaultdict(list)
    for iid in base.items:
        item_at[(base.q_of.get(iid, ""), base.section_of.get(iid, ""))].append(iid)
    slots, seen = [], set()
    for q, sec, pts in base.slots:
        key = (q, sec)
        if key in seen:
            continue
        seen.add(key)
        slots.append({"q_no": q, "section": sec,
                      "points": sum(p for qq, ss, p in base.slots if (qq, ss) == key),
                      "proof": any(data.items[i].is_proof for i in item_at[key])})
    h_sec, h_q = defaultdict(Counter), defaultdict(Counter)
    for s in prim:
        for iid in s.items:
            sec = s.section_of.get(iid, "")
            h_sec[iid][sec] += 1
            h_q[iid][(sec, s.q_of.get(iid, ""))] += 1
    n_sec = Counter(sl["section"] for sl in slots)

    def aff(r, sl):
        tot = sum(h_sec[r["item_id"]].values())
        if not tot:
            return 1.0 / len(slots)
        a_sec = (h_sec[r["item_id"]][sl["section"]] + 0.5) / (tot + 0.5 * len(n_sec))
        a_q = (h_q[r["item_id"]][(sl["section"], sl["q_no"])] + 0.5) / (tot + 0.5 * len(slots))
        return 0.7 * a_sec + 0.3 * a_q

    cand = sorted((r for r in rows if r["teacher_statement"] != "out" and r["p_final"] >= 0.05),
                  key=lambda r: -r["p_final"])
    is_proof = lambda r: r["is_proof"] in ("yes", True)
    n_proof = sum(1 for sl in slots if sl["proof"])
    picked = [r for r in cand if is_proof(r)][:n_proof]
    picked += [r for r in cand if not is_proof(r)][:len(slots) - len(picked)]
    pairs = sorted(((aff(r, sl), r["p_final"], si, r) for si, sl in enumerate(slots)
                    for r in picked if is_proof(r) == sl["proof"] or not n_proof),
                   key=lambda t: (-t[0], -t[1]))
    used_s, used_i, chosen = set(), set(), {}
    for _, _, si, r in pairs:
        if si in used_s or r["item_id"] in used_i:
            continue
        chosen[si] = r
        used_s.add(si)
        used_i.add(r["item_id"])
    left = [r for r in picked if r["item_id"] not in used_i]     # no slot of their kind left
    for si in range(len(slots)):
        if si not in chosen and left:
            chosen[si] = left.pop(0)
            used_i.add(chosen[si]["item_id"])
    out = []
    for si, sl in enumerate(slots):
        r = chosen.get(si)
        alts = sorted((x for x in cand if x["item_id"] not in used_i),
                      key=lambda x: -x["p_final"] * aff(x, sl))[:2]
        out.append({
            "q_no": sl["q_no"], "section": sl["section"], "points": sl["points"],
            "item_id": r["item_id"] if r else "", "topic": r["topic"] if r else "",
            "exercise_type": r["exercise_type"] if r else "",
            "is_proof": r["is_proof"] if r else "", "p_final": r["p_final"] if r else "",
            "alternatives": ";".join(f"{x['item_id']}({x['p_final']})" for x in alts),
        })
    return out, base.sid


def topic_weights(data, train):
    train = [s for s in train if data.is_primary(s)]
    rows = []
    known = {iid for s in train for iid in s.items} | set(data.signals)
    topics = sorted({(data.items[i].unit, data.items[i].topic) for i in known})
    for unit, topic in topics:
        row = {"unit": unit, "topic": topic}
        shares = []
        for s in train:
            if not data.eligible(topic, s.date):
                row[s.sid] = ""
                continue
            pts = sum(p for iid, p in s.items.items() if data.items[iid].topic == topic)
            row[s.sid] = round(pts, 2)
            shares.append(pts / s.total_points if s.total_points else 0.0)
        row["avg_share_pct"] = round(100 * statistics.fmean(shares), 1) if shares else ""
        row["sittings_with_topic"] = sum(1 for s in train if row.get(s.sid) not in ("", 0, 0.0))
        rows.append(row)
    rows.sort(key=lambda r: -(r["avg_share_pct"] or 0))
    return rows, ["unit", "topic", "avg_share_pct", "sittings_with_topic"] + [s.sid for s in train]


# ----------------------------------------------------------------------------- backtest
def holdout_count(n):
    if n >= 8:
        return 3
    if n >= 6:
        return 2
    if n >= 4:
        return 1
    return 0


def score_holdout(data, train, test, params, signals=None, current_setter=""):
    universe = {iid for s in train for iid in s.items}
    if signals:
        universe |= set(signals)
    universe = {iid for iid in universe if data.eligible(data.items[iid].topic, test.date)}
    res, _ = predict_items(data, train, sorted(universe), params, signals, current_setter)
    actual = set(test.items)
    unforeseen = sorted(actual - universe)
    probs, outcomes = [], []
    for iid, r in res.items():
        probs.append(r["p_final"])
        outcomes.append(1 if iid in actual else 0)
    for _ in unforeseen:
        probs.append(UNKNOWN_ITEM_P)
        outcomes.append(1)
    # baselines
    base_rate, repeat_last = [], []
    prim = [s for s in train if data.is_primary(s)]
    last = prim[-1] if prim else None
    for iid in res:
        seq = [x for s in prim if data.eligible(data.items[iid].topic, s.date)
               for x in [1 if iid in s.items else 0]]
        base_rate.append((sum(seq) + 1) / (len(seq) + 2))
        repeat_last.append(0.8 if last and iid in last.items else 0.1)
    base_rate += [UNKNOWN_ITEM_P] * len(unforeseen)
    repeat_last += [UNKNOWN_ITEM_P] * len(unforeseen)

    def brier(ps):
        return statistics.fmean((p - o) ** 2 for p, o in zip(ps, outcomes)) if ps else None

    def logloss(ps):
        out = []
        for p, o in zip(ps, outcomes):
            p = min(max(p, P_CLIP[0]), P_CLIP[1])
            out.append(-math.log(p if o else 1 - p))
        return statistics.fmean(out) if out else None

    # recall@K by points: top-K predicted items vs the real exam
    K = len(actual)
    ranked = sorted(res.items(), key=lambda kv: -kv[1]["p_final"])
    top = {iid for iid, _ in ranked[:K]}
    top_topics = {data.items[iid].topic for iid in top}
    tot = test.total_points or 1.0
    hit_pts = sum(p for iid, p in test.items.items() if iid in top)
    topic_pts = sum(p for iid, p in test.items.items() if data.items[iid].topic in top_topics)
    b = brier(probs)
    return {
        "holdout": test.sid, "train_sittings": len(train), "items_scored": len(probs),
        "actual_items": K, "unforeseen_items": unforeseen,
        "brier": b, "logloss": logloss(probs),
        "brier_base_rate": brier(base_rate), "brier_repeat_last": brier(repeat_last),
        "bss_vs_base_rate": (1 - b / brier(base_rate)) if brier(base_rate) else None,
        "bss_vs_repeat_last": (1 - b / brier(repeat_last)) if brier(repeat_last) else None,
        "type_hit_pct_points": 100 * hit_pts / tot,
        "topic_coverage_pct_points": 100 * topic_pts / tot,
        "pairs": list(zip(probs, outcomes)),
    }


def calibration(pairs):
    bins = [(0.0, 0.3), (0.3, 0.6), (0.6, 1.01)]
    out = []
    for lo, hi in bins:
        sel = [(p, o) for p, o in pairs if lo <= p < hi]
        out.append({"bin": f"{int(lo*100)}-{min(int(hi*100),100)}%", "count": len(sel),
                    "mean_predicted": r3(statistics.fmean(p for p, _ in sel)) if sel else None,
                    "observed_rate": r3(statistics.fmean(o for _, o in sel)) if sel else None})
    return out


def run_backtest(data, base_params, current_setter="", holdouts=None):
    sittings = data.ordered_sittings()
    prim = data.primary_sittings()
    h = holdout_count(len(prim)) if holdouts is None else holdouts
    if h == 0:
        return {"status": "skipped",
                "reason": f"only {len(prim)} primary sittings of this evaluation (need >= 4)",
                "params": dict(base_params)}
    tests = prim[-h:]

    def before(t):
        return [s for s in sittings if (s.date, s.sid) < (t.date, t.sid)]
    grid = [dict(base_params, gamma=g, lambda_markov=l) for g in GAMMA_GRID for l in LAMBDA_GRID]

    def mean_brier(params, upto):
        sc = [score_holdout(data, before(t), t, params, None, current_setter)
              for t in tests[:upto]]
        return statistics.fmean(s["brier"] for s in sc)

    per_holdout = []
    all_pairs_blind, all_pairs_wf = [], []
    for j, t in enumerate(tests):
        train = before(t)
        blind = score_holdout(data, train, t, base_params, None, current_setter)
        if j == 0:
            wf_params = dict(base_params)
        else:   # walk-forward: tune only on holdouts that are already in the past
            wf_params = min(grid, key=lambda p: mean_brier(p, j))
        wf = score_holdout(data, train, t, wf_params, None, current_setter)
        all_pairs_blind += blind.pop("pairs")
        all_pairs_wf += wf.pop("pairs")
        per_holdout.append({"holdout": t.sid, "blind_default": blind, "walk_forward": wf,
                            "walk_forward_params": {"gamma": wf_params["gamma"],
                                                    "lambda_markov": wf_params["lambda_markov"]}})
    best = min(grid, key=lambda p: mean_brier(p, len(tests)))
    tuned = [score_holdout(data, before(t), t, best, None, current_setter)
             for t in tests]
    for x in tuned:
        x.pop("pairs")

    def avg(key, rows):
        vals = [r[key] for r in rows if r[key] is not None]
        return r3(statistics.fmean(vals)) if vals else None

    blind_rows = [p["blind_default"] for p in per_holdout]
    wf_rows = [p["walk_forward"] for p in per_holdout]
    # Tuned parameters only replace the defaults when there is more than one hold-out and
    # tuning helped out of sample (walk-forward no worse than blind). With one hold-out the
    # "best" parameters are fitted to a single exam and swing the whole table.
    b_blind = statistics.fmean(r["brier"] for r in blind_rows)
    b_wf = statistics.fmean(r["brier"] for r in wf_rows)
    if len(tests) < 2:
        chosen, reason = dict(base_params), "defaults: only one hold-out, tuning would fit a single exam"
    elif b_wf < b_blind - BRIER_MARGIN:
        chosen, reason = best, "tuned: walk-forward Brier better than blind"
    else:
        chosen, reason = dict(base_params), "defaults: tuning did not clearly help out of sample (walk-forward not better than blind)"
    keys = ["brier", "logloss", "brier_base_rate", "brier_repeat_last", "bss_vs_base_rate",
            "bss_vs_repeat_last", "type_hit_pct_points", "topic_coverage_pct_points"]
    return {
        "status": "done",
        "sittings_total": len(sittings),
        "primary_sittings": len(prim),
        "holdouts": [t.sid for t in tests],
        "summary": {
            "blind_default": {k: avg(k, blind_rows) for k in keys},
            "walk_forward": {k: avg(k, wf_rows) for k in keys},
            "tuned_in_sample": {k: avg(k, tuned) for k in keys},
        },
        "per_holdout": per_holdout,
        "calibration_blind": calibration(all_pairs_blind),
        "calibration_walk_forward": calibration(all_pairs_wf),
        "params": {**chosen},
        "params_reason": reason,
        "note": ("blind_default and walk_forward are honest estimates; tuned_in_sample chose "
                 "its parameters on the same holdouts and is optimistic. The backtest scores "
                 "the history model only: course signals of past terms are not available."),
    }


def backtest_markdown(bt):
    if bt["status"] != "done":
        return f"# Backtest\n\nSkipped: {bt['reason']}. All predictions are low confidence.\n"
    L = ["# Backtest log", "", f"Sittings: {bt['sittings_total']} "
         f"({bt.get('primary_sittings', bt['sittings_total'])} primary). "
         f"Held out (oldest first): {', '.join(bt['holdouts'])}.", "",
         "| Score | Blind (default params) | Walk-forward | Tuned in-sample (optimistic) |",
         "|---|---|---|---|"]
    names = {"brier": "Brier (lower is better)", "logloss": "Log loss",
             "brier_base_rate": "Brier, baseline: base rate",
             "brier_repeat_last": "Brier, baseline: repeat last exam",
             "bss_vs_base_rate": "Skill vs base rate (>0 beats it)",
             "bss_vs_repeat_last": "Skill vs repeat-last",
             "type_hit_pct_points": "Type hit % of points (top-K)",
             "topic_coverage_pct_points": "Topic coverage % of points"}
    S = bt["summary"]
    for k, label in names.items():
        L.append(f"| {label} | {S['blind_default'][k]} | {S['walk_forward'][k]} | "
                 f"{S['tuned_in_sample'][k]} |")
    L += ["", "## Per held-out sitting", ""]
    for p in bt["per_holdout"]:
        b, w = p["blind_default"], p["walk_forward"]
        L.append(f"- **{p['holdout']}** (trained on {b['train_sittings']}): blind Brier "
                 f"{r3(b['brier'])}, type hit {round(b['type_hit_pct_points'])}% | walk-forward "
                 f"Brier {r3(w['brier'])}, type hit {round(w['type_hit_pct_points'])}% "
                 f"(params {p['walk_forward_params']}). Unforeseen items: "
                 f"{', '.join(b['unforeseen_items']) or 'none'}")
    L += ["", "## Calibration (blind)", "", "| Bin | Count | Mean predicted | Observed |",
          "|---|---|---|---|"]
    for c in bt["calibration_blind"]:
        L.append(f"| {c['bin']} | {c['count']} | {c['mean_predicted']} | {c['observed_rate']} |")
    L += ["", f"Parameters chosen for the prediction: gamma={bt['params']['gamma']}, "
          f"lambda_markov={bt['params']['lambda_markov']} ({bt.get('params_reason', '')}).", "",
          bt["note"], "",
          "## Diagnosis of misses (fill in by hand)", "",
          "- <one line per miss: syllabus change / new topic / rotation / recency / "
          "pattern change / professor change / type too narrow or too broad>", ""]
    return "\n".join(L)


# ----------------------------------------------------------------------------- CLI
def parse_evaluations(main, also):
    ev = {main: 1.0}
    for part in (also or "").split(","):
        if part.strip():
            name, _, w = part.partition(":")
            ev[name.strip()] = fnum(w, 0.7) if w else 0.7
    return ev


def load(args):
    data = Data(read_csv(args.bank), read_csv(args.signals), read_csv(args.scope),
                parse_evaluations(args.evaluation, args.also))
    if not data.ordered_sittings() and not data.errors:
        data.errors.append(f"no sittings with evaluation '{args.evaluation}' in {args.bank}")
    return data


def cmd_validate(args):
    data = load(args)
    sittings = data.ordered_sittings()
    print(f"Sittings for {list(data.eval_weight)}: {len(sittings)}")
    for s in sittings:
        print(f"  {s.date}  {s.sid:<14} items={len(s.items):<3} points={s.total_points:g} "
              f"setter={s.setter or '?'} source={s.source_type}"
              f"{'' if data.is_primary(s) else ' [secondary]'}{' PARTIAL' if s.partial else ''}")
    totals = Counter(round(s.total_points, 2) for s in sittings if data.is_primary(s))
    if len(totals) > 1:
        print(f"Note: total points differ between sittings: {dict(totals)}")
    print(f"Items: {len(data.items)}  (with course signals: {len(data.signals)})")
    print(f"Holdouts the backtest will use: {holdout_count(len(data.primary_sittings()))} "
          f"(primary sittings: {len(data.primary_sittings())})")
    for w in data.warnings:
        print("WARNING:", w)
    for e in data.errors:
        print("ERROR:", e)
    return 1 if data.errors else 0


def base_params(args):
    p = dict(DEFAULTS)
    if getattr(args, "gamma", None) is not None:
        p["gamma"] = args.gamma
    if getattr(args, "lambda_markov", None) is not None:
        p["lambda_markov"] = args.lambda_markov
    if getattr(args, "no_constraint", False):
        p["constraint"] = False
    return p


def cmd_backtest(args):
    data = load(args)
    if data.errors:
        return cmd_validate(args)
    bt = run_backtest(data, base_params(args), args.current_setter)
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "backtest.json"), "w", encoding="utf-8") as f:
        json.dump(bt, f, indent=2, ensure_ascii=False)
    with open(os.path.join(args.out, "backtest_log.md"), "w", encoding="utf-8") as f:
        f.write(backtest_markdown(bt))
    if bt["status"] == "done":
        s = bt["summary"]
        print(json.dumps({k: s[k] for k in ("blind_default", "walk_forward")}, indent=2))
        print("chosen params:", {k: bt["params"][k] for k in ("gamma", "lambda_markov")})
    else:
        print("backtest skipped:", bt["reason"])
    for w in data.warnings:
        print("WARNING:", w)
    return 0


def cmd_predict(args):
    data = load(args)
    if data.errors:
        return cmd_validate(args)
    params = base_params(args)
    bt_path = os.path.join(args.out, "backtest.json")
    bt = None
    if os.path.exists(bt_path):
        with open(bt_path, encoding="utf-8") as f:
            bt = json.load(f)
        if args.gamma is None:
            params["gamma"] = bt["params"]["gamma"]
        if args.lambda_markov is None:
            params["lambda_markov"] = bt["params"]["lambda_markov"]
    has_bt = bool(bt and bt.get("status") == "done")
    beats_base = True
    if has_bt:
        summ = bt.get("summary", {})
        skills = [summ.get(k, {}).get("bss_vs_base_rate") for k in ("blind_default", "walk_forward")]
        beats_base = any(x is not None and x > BSS_MARGIN for x in skills)
    train = data.ordered_sittings()
    exam_date = args.exam_date or _date.today().isoformat()
    # candidates: items asked in this evaluation (or the --also ones) + items from course signals
    known = {iid for s in train for iid in s.items} | set(data.signals)
    universe = sorted(iid for iid in known
                      if data.in_scope_upcoming(data.items[iid].topic)
                      and data.eligible(data.items[iid].topic, exam_date))
    excluded = sorted(known - set(universe))
    res, info = predict_items(data, train, universe, params, data.signals, args.current_setter)
    rows = build_rows(data, res, train, args.seed, has_bt, args.lang, beats_base)
    blueprint, bp_from = build_blueprint(rows, data, train, args.blueprint_sitting)
    tw, tw_cols = topic_weights(data, train)
    os.makedirs(args.out, exist_ok=True)
    write_csv(os.path.join(args.out, "predictions.csv"), rows, PRED_COLUMNS)
    write_csv(os.path.join(args.out, "exam_blueprint.csv"), blueprint,
              ["q_no", "section", "points", "item_id", "topic", "exercise_type", "is_proof",
               "p_final", "alternatives"])
    write_csv(os.path.join(args.out, "topic_weights.csv"), tw, tw_cols)
    total_rows = sum(s.rows for s in train)
    warnings = list(data.warnings)
    if not has_bt:
        warnings.append("No backtest: predictions are low confidence.")
    elif not beats_base:
        warnings.append("The honest backtest does not beat the base-rate baseline (each item's "
                        "historical frequency): confidence is capped at medium. Present the "
                        "ranking as 'what has been asked most', not as a sharper forecast.")
    n_prim = len(data.primary_sittings())
    if n_prim < 5:
        warnings.append(f"Only {n_prim} primary past sittings: wide intervals, treat as indicative.")
    meta = {
        "schema_version": SCHEMA_VERSION,
        "course": args.course, "institution": args.institution,
        "evaluation": args.evaluation, "also_used": {k: v for k, v in data.eval_weight.items()
                                                     if k != args.evaluation},
        "exam_date": exam_date, "generated_on": _date.today().isoformat(),
        "current_setter": args.current_setter,
        "sittings_used": [{"sitting_id": s.sid, "date": s.date, "setter": s.setter,
                           "source_type": s.source_type, "partial": s.partial,
                           "primary": data.is_primary(s)} for s in train],
        "params": {k: params[k] for k in ("gamma", "lambda_markov", "markov_c", "constraint")},
        "prior_strength_k": r3(info["k"]),
        "exam_size_constraint": {"expected_items": r3(info["target_items"]),
                                 "sum_p_final": r3(sum(r["p_final"] for r in rows)),
                                 "logit_shift": r3(info["delta"])},
        "repeat_rate": r3(sum(s.repeats for s in train) / total_rows) if total_rows else None,
        "backtest": bt["summary"] if has_bt else None,
        "excluded_out_of_scope": excluded,
        "warnings": warnings,
    }
    with open(os.path.join(args.out, "predictions.json"), "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "items": rows, "blueprint": blueprint}, f, indent=2,
                  ensure_ascii=False)
    print(f"{len(rows)} items -> {args.out}/predictions.csv  (sum p = "
          f"{meta['exam_size_constraint']['sum_p_final']}, expected items "
          f"{meta['exam_size_constraint']['expected_items']})")
    for r in rows[:10]:
        print(f"  {r['rank']:>2}. {r['p_final']:.2f} [{r['ci80_low']:.2f}-{r['ci80_high']:.2f}] "
              f"{r['tier']:<5} {r['item_id']}")
    for w in warnings:
        print("WARNING:", w)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("validate", "backtest", "predict"):
        p = sub.add_parser(name)
        p.add_argument("--bank", required=True, help="exam_bank.csv")
        p.add_argument("--signals", default="", help="course_signals.csv")
        p.add_argument("--scope", default="", help="syllabus_scope.csv")
        p.add_argument("--evaluation", required=True, help="evaluation to predict, e.g. P1")
        p.add_argument("--also", default="", help="other evaluations as weak evidence, e.g. R1:0.7")
        p.add_argument("--current-setter", default="", help="professor setting the upcoming exam")
        p.add_argument("--out", default=".", help="output directory")
        p.add_argument("--gamma", type=float, default=None)
        p.add_argument("--lambda-markov", type=float, default=None)
        p.add_argument("--no-constraint", action="store_true")
        p.add_argument("--seed", type=int, default=7)
        p.add_argument("--lang", default="en", help="language of the rationale: en | es")
        p.add_argument("--course", default="")
        p.add_argument("--institution", default="")
        p.add_argument("--exam-date", default="", help="YYYY-MM-DD of the upcoming exam")
        p.add_argument("--blueprint-sitting", default="",
                       help="sitting whose structure the blueprint copies (default: the latest)")
    args = ap.parse_args(argv)
    return {"validate": cmd_validate, "backtest": cmd_backtest, "predict": cmd_predict}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
