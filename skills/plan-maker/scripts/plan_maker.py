#!/usr/bin/env python3
"""plan-maker: turn visionary's predictions into a day-by-day study plan.

Standard library only. Two subcommands:

  profile-template  write student_profile.csv: one row per predicted item, levels blank
  build             allocate the study time and write the plan (.md + .json + .csv)

Model (see references/allocation-model.md for the reasons behind each step):
  1. Planning probability: p_final, hedged toward ci80_high when confidence is low.
     A hedged item may move up one tier ("cover the next tier too").
  2. Weight per item = expected_points (hedged) x (mastery gap + maintenance).
  3. Budget = available minutes - practice exams - their review - the final review day.
  4. Water-filling with floors (every in-scope item gets light review, none is dropped)
     and caps (diminishing returns per level; low-tier items capped at light review).
  5. Sessions: tier order, interleaved (per-item daily cap), spaced reviews,
     practice exams written as `## Test directives` for exam-generator.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import sys
from collections import defaultdict
from datetime import date as _date, timedelta

SCHEMA_MAJOR = "1"           # visionary output contract this script reads

# ----------------------------------------------------------------------------- defaults
LEVEL_MIN, LEVEL_MAX = 0, 4
DEFAULT_LEVEL = 1            # assumed when the student gave no level ("seen in class")
TIER_ORDER = ["tier1", "tier2", "tier3", "low"]
TIER_CUTS = [(0.60, "tier1"), (0.35, "tier2"), (0.15, "tier3"), (0.0, "low")]
GOAL_TARGETS = {
    "pass": {"tier1": 3, "tier2": 3, "tier3": 2, "low": 1},
    "good": {"tier1": 4, "tier2": 3, "tier3": 3, "low": 2},
    "top":  {"tier1": 4, "tier2": 4, "tier3": 3, "low": 2},
}
MAINTENANCE = 0.25           # weight added to the gap so mastered items keep some time
LIGHT_MIN = 20               # floor: every scheduled item gets at least this much
LIGHT_CAP = 45               # cap for items whose planning tier is "low"
MIN_PER_LEVEL = 150          # cap: useful minutes per level of gap (diminishing returns)
MAINT_CAP = 45               # extra cap on top of the gap (maintenance)
NEED_PER_LEVEL = 90          # rough minutes per level, only used to warn about shortage
REVIEW_SHARE = 0.25          # share of an item's time kept for spaced review
REVIEW_OFFSETS = (2, 5)      # study-day offsets of the spaced reviews after the core ends
SESSION_MAX = 50             # longest single session
ITEM_DAY_MAX = 100           # max core minutes per item per day (forces interleaving)
SLOT = 5                     # minutes are multiples of this
MIN_SPLIT = 10               # don't split a session into a piece shorter than this
MISTAKE_PENALTY = 0.5        # levels removed per matching mistake in recent graded exams
MISTAKE_PENALTY_MAX = 1.0
HISTORY_WINDOW = 3           # graded practice exams that count for mistakes
DAYS_PER_EXAM = 4            # at most one practice exam per this many study days
EXAM_SHARE_MAX = 0.25        # practice exams + their review use at most this share of time
MAX_EXAMS = 6
MIN_TOPIC_WEIGHT = 5         # topics under this % are left out of a directive's topic list
FINAL_ITEM_MIN, FINAL_ITEM_MAX = 10, 30

WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]

PRED_REQUIRED = ["item_id", "topic", "exercise_type", "is_proof", "p_final", "tier",
                 "confidence", "expected_points"]


class PlanError(Exception):
    pass


# ----------------------------------------------------------------------------- helpers
def truthy(v) -> bool:
    return str(v).strip().lower() in {"1", "true", "yes", "y", "si", "sí", "x"}


def fnum(v, default=0.0) -> float:
    try:
        s = str(v).strip().replace(",", ".")
        return float(s) if s else default
    except ValueError:
        return default


def read_csv(path):
    if not path or not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8-sig") as f:
        return [{(k or "").strip(): (v or "").strip() for k, v in row.items()}
                for row in csv.DictReader(f)]


def write_csv(path, rows, columns):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


def down5(x) -> int:
    return int(math.floor(x / SLOT + 1e-9)) * SLOT


def near5(x) -> int:
    return int(round(x / SLOT)) * SLOT


def rel(path):
    """Relative path for display; absolute when on another drive (Windows)."""
    try:
        return os.path.relpath(os.path.abspath(path))
    except ValueError:
        return os.path.abspath(path)


def parse_date(s, what="date"):
    try:
        return _date.fromisoformat(str(s).strip())
    except ValueError:
        raise PlanError(f"{what}: expected YYYY-MM-DD, got {s!r}")


def tier_of(p):
    for cut, name in TIER_CUTS:
        if p >= cut:
            return name
    return "low"


def tier_idx(t):
    return TIER_ORDER.index(t) if t in TIER_ORDER else len(TIER_ORDER) - 1


def priority_key(it):
    """Scheduling order: planning tier, then weight (points x what is missing), then points."""
    return (tier_idx(it["plan_tier"]), -it["weight"], -it["ep_plan"], it["rank"])


def hm(minutes) -> str:
    h, m = divmod(int(minutes), 60)
    if not h:
        return f"{m} min"
    return f"{h} h" if not m else f"{h} h {m:02d} min"


def largest_remainder(weights, total=100):
    """Integer shares of `total` proportional to weights (dict), summing exactly to total."""
    s = sum(weights.values())
    if s <= 0:
        return {k: 0 for k in weights}
    raw = {k: total * v / s for k, v in weights.items()}
    out = {k: int(math.floor(v)) for k, v in raw.items()}
    rest = total - sum(out.values())
    for k in sorted(raw, key=lambda k: (-(raw[k] - out[k]), k))[:rest]:
        out[k] += 1
    return out


# ----------------------------------------------------------------------------- inputs
def load_predictions(path):
    """Read visionary output. `path` is the analysis folder, predictions.csv or predictions.json.

    Returns (items, meta, blueprint, analysis_dir)."""
    if os.path.isdir(path):
        d = path
        j = os.path.join(d, "predictions.json")
        path = j if os.path.exists(j) else os.path.join(d, "predictions.csv")
    d = os.path.dirname(os.path.abspath(path))
    if not os.path.exists(path):
        raise PlanError(f"predictions not found: {path}")
    meta, blueprint = {}, []
    if path.endswith(".json"):
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
        rows = [{k: ("" if v is None else str(v)) for k, v in r.items()}
                for r in doc.get("items", [])]
        meta = doc.get("meta", {}) or {}
        blueprint = doc.get("blueprint", []) or []
    else:
        rows = read_csv(path)
        j = os.path.join(d, "predictions.json")
        if os.path.exists(j):
            with open(j, encoding="utf-8") as f:
                doc = json.load(f)
            meta = doc.get("meta", {}) or {}
            blueprint = doc.get("blueprint", []) or []
    if not blueprint:
        blueprint = read_csv(os.path.join(d, "exam_blueprint.csv"))
    sv = str(meta.get("schema_version", SCHEMA_MAJOR + ".0"))
    if sv.split(".")[0] != SCHEMA_MAJOR:
        raise PlanError(f"predictions schema_version {sv} is not supported "
                        f"(plan-maker reads {SCHEMA_MAJOR}.x)")
    if not rows:
        raise PlanError(f"no items in {path}")
    missing = [c for c in PRED_REQUIRED if c not in rows[0]]
    if missing:
        raise PlanError(f"{os.path.basename(path)} lacks columns: {', '.join(missing)}")
    pts = [fnum(r.get("avg_points")) for r in rows if fnum(r.get("avg_points")) > 0]
    typical = sorted(pts)[len(pts) // 2] if pts else 10.0
    items, seen = [], set()
    for r in rows:
        iid = r["item_id"]
        if not iid or iid in seen:
            raise PlanError(f"empty or duplicated item_id in predictions: {iid!r}")
        seen.add(iid)
        p = min(max(fnum(r["p_final"]), 0.0), 1.0)
        ep = fnum(r["expected_points"])
        if ep <= 0:
            ep = p * (fnum(r.get("avg_points")) or typical)
        tier = r["tier"] if r["tier"] in TIER_ORDER else tier_of(p)
        items.append({
            "item_id": iid, "rank": int(fnum(r.get("rank"), len(items) + 1)),
            "unit": r.get("unit", ""), "topic": r["topic"],
            "exercise_type": r["exercise_type"] or iid,
            "is_proof": truthy(r["is_proof"]), "proof_statement": r.get("proof_statement", ""),
            "p_final": p,
            "ci_low": fnum(r.get("ci80_low"), p), "ci_high": fnum(r.get("ci80_high"), p),
            "tier": tier, "confidence": (r["confidence"] or "low").lower(),
            "expected_points": ep, "avg_points": fnum(r.get("avg_points")),
            "teacher_statement": (r.get("teacher_statement") or "none").lower(),
            "rationale": r.get("rationale", ""),
        })
    return items, meta, blueprint, d


def load_profile(path, items):
    """student_profile.csv -> {item_id: (current, target_or_None, source)}; warnings."""
    rows = read_csv(path)
    if path and not os.path.exists(path):
        raise PlanError(f"profile not found: {path}")
    by_item, by_topic, warnings = {}, {}, []
    known = {it["item_id"] for it in items}
    topics = {it["topic"].lower() for it in items}

    def level(v, what, line):
        if v == "":
            return None
        x = fnum(v, -1)
        if not (LEVEL_MIN <= x <= LEVEL_MAX) or x != int(x):
            raise PlanError(f"profile line {line}: {what} must be an integer "
                            f"{LEVEL_MIN}-{LEVEL_MAX}, got {v!r}")
        return int(x)

    for n, r in enumerate(rows, 2):
        cur = level(r.get("current_level", ""), "current_level", n)
        tgt = level(r.get("target_level", ""), "target_level", n)
        iid, topic = r.get("item_id", ""), r.get("topic", "").lower()
        if iid:
            if iid not in known:
                warnings.append(f"profile: item {iid} is not in the predictions; ignored")
                continue
            by_item[iid] = (cur, tgt)
        elif topic:
            if topic not in topics:
                warnings.append(f"profile: topic {topic!r} is not in the predictions; ignored")
                continue
            by_topic[topic] = (cur, tgt)
    out = {}
    for it in items:
        cur, tgt = by_item.get(it["item_id"], (None, None))
        tcur, ttgt = by_topic.get(it["topic"].lower(), (None, None))
        src = "item" if cur is not None else "topic" if tcur is not None else "assumed"
        cur = cur if cur is not None else tcur
        tgt = tgt if tgt is not None else ttgt
        out[it["item_id"]] = (cur if cur is not None else DEFAULT_LEVEL, tgt, src)
    return out, warnings


def load_history(path):
    """exam-generator's history.json -> (graded exams, latest first; next directive number)."""
    if not path or not os.path.exists(path):
        return [], 1
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    exams = doc.get("exams", []) if isinstance(doc, dict) else []
    nums = [int(m.group(1)) for e in exams
            for m in [re.fullmatch(r"T(\d+)", str(e.get("directive") or ""))] if m]
    graded = [e for e in exams if e.get("status") == "graded"]
    graded.sort(key=lambda e: str(e.get("created", "")), reverse=True)
    return graded, (max(nums) + 1 if nums else 1)


def mistake_counts(items, graded):
    """Mistakes in the last HISTORY_WINDOW graded exams, per item.

    A mistake whose `topic` or `subskill` equals the item's item_id or exercise_type counts 1.
    One that only matches the item's topic or unit counts 0.5 (it is spread over the topic)."""
    counts = defaultdict(float)
    for e in graded[:HISTORY_WINDOW]:
        for m in e.get("mistakes", []) or []:
            keys = {str(m.get(k, "")).strip().lower() for k in ("topic", "subskill")} - {""}
            for it in items:
                if keys & {it["item_id"].lower(), it["exercise_type"].lower()}:
                    counts[it["item_id"]] += 1.0
                elif keys & {it["topic"].lower(), it["unit"].lower()} - {""}:
                    counts[it["item_id"]] += 0.5
    return counts


def build_calendar(start, exam_date, minutes, weekly="", overrides_path=""):
    """[(date, capacity)] for every day from start to the day before the exam."""
    if start >= exam_date:
        raise PlanError(f"start {start} is not before the exam date {exam_date}")
    week = {}
    for part in [p for p in weekly.split(",") if p.strip()]:
        k, _, v = part.partition("=")
        k = k.strip().lower()[:3]
        if k not in WEEKDAYS:
            raise PlanError(f"--weekly: unknown weekday {k!r} (use mon..sun)")
        week[WEEKDAYS.index(k)] = int(fnum(v))
    over = {}
    for r in read_csv(overrides_path):
        over[parse_date(r.get("date", ""), "availability.csv date")] = int(fnum(r.get("minutes")))
    days, d = [], start
    while d < exam_date:
        cap = over.get(d, week.get(d.weekday(), minutes))
        days.append((d, max(0, down5(cap))))
        d += timedelta(days=1)
    return days


# ----------------------------------------------------------------------------- planning model
def plan_items(items, profile, mistakes, goal):
    """Add planning fields: p_plan, plan_tier, hedged, ep_plan, current, target, gap, weight."""
    targets = GOAL_TARGETS[goal]
    for it in items:
        p, hi = it["p_final"], max(it["ci_high"], it["p_final"])
        hedged = False
        p_plan = p
        plan_tier = it["tier"]
        if it["confidence"] == "low":
            p_plan = (p + hi) / 2
            up = tier_of(p_plan)
            if tier_idx(up) < tier_idx(it["tier"]):
                plan_tier = TIER_ORDER[tier_idx(it["tier"]) - 1]   # at most one tier up
                hedged = True
        it["p_plan"] = p_plan
        it["plan_tier"] = plan_tier
        it["hedged"] = hedged
        it["ep_plan"] = it["expected_points"] * (p_plan / p) if p > 0 else it["expected_points"]
        cur, tgt, src = profile[it["item_id"]]
        it["current"] = cur
        it["level_source"] = src
        it["mistakes"] = mistakes.get(it["item_id"], 0)
        pen = min(MISTAKE_PENALTY_MAX, MISTAKE_PENALTY * it["mistakes"])
        it["current_eff"] = max(0.0, cur - pen)
        it["target"] = tgt if tgt is not None else targets[plan_tier]
        it["gap"] = max(0.0, it["target"] - it["current_eff"])
        it["weight"] = it["ep_plan"] * (it["gap"] + MAINTENANCE)
        it["scheduled"] = it["teacher_statement"] != "out"
        it["floor"] = LIGHT_MIN
        cap = it["gap"] * MIN_PER_LEVEL + MAINT_CAP
        if plan_tier == "low":
            cap = min(cap, LIGHT_CAP)
        it["cap"] = max(LIGHT_MIN, cap)
    return items


def allocate(items, budget):
    """Water-filling: floors first, then the rest in proportion to weight, up to each cap.

    Returns ({item_id: minutes (multiple of 5)}, slack_minutes, shortage: bool)."""
    sched = [it for it in items if it["scheduled"]]
    if not sched:
        return {}, budget, False
    floors = {it["item_id"]: it["floor"] for it in sched}
    if sum(floors.values()) > budget:
        scale = budget / sum(floors.values())
        alloc = {k: max(SLOT * 2, down5(v * scale)) for k, v in floors.items()}
        return alloc, 0, True
    alloc = dict(floors)
    remaining = budget - sum(floors.values())
    active = {it["item_id"]: it for it in sched if it["cap"] > it["floor"]}
    while remaining > 1e-6 and active:
        W = sum(it["weight"] for it in active.values())
        if W <= 0:
            break
        capped = [k for k, it in active.items()
                  if alloc[k] + remaining * it["weight"] / W >= it["cap"]]
        if not capped:
            for k, it in active.items():
                alloc[k] += remaining * it["weight"] / W
            remaining = 0
            break
        for k in capped:
            remaining -= active[k]["cap"] - alloc[k]
            alloc[k] = active[k]["cap"]
            del active[k]
    alloc = {k: down5(v) for k, v in alloc.items()}
    slack = budget - sum(alloc.values())
    return alloc, slack, False


def split_phases(total, phases):
    """[(kind, fraction)] -> [(kind, minutes)], multiples of 5. If a phase would get under
    10 minutes, the whole time goes to the first phase (too short to split)."""
    parts = [near5(total * f) for _, f in phases]
    parts[-1] = total - sum(parts[:-1])
    if len(phases) > 1 and min(parts) < 2 * SLOT:
        return [(phases[0][0], total)]
    return [(k, m) for (k, _), m in zip(phases, parts)]


def chunk(minutes, size=SESSION_MAX):
    """Balanced sessions of at most `size` minutes, multiples of 5."""
    n = max(1, math.ceil(minutes / size))
    base = down5(minutes / n)
    pieces = [base] * n
    rest = minutes - base * n
    i = 0
    while rest >= SLOT:                 # spread the remainder 5 minutes at a time
        pieces[i % n] += SLOT
        rest -= SLOT
        i += 1
    pieces[-1] += rest                  # only if minutes was not a multiple of 5
    return [p for p in pieces if p > 0]


def item_sessions(it, minutes):
    """-> (core [(kind, minutes)], reviews [(kind, minutes, offset)])."""
    if minutes <= 0:
        return [], []
    if it["plan_tier"] == "low" or minutes <= 30:
        return [("light", minutes)], []
    review = max(2 * SLOT, near5(minutes * REVIEW_SHARE))
    core = minutes - review
    lvl = int(it["current_eff"])
    if it["is_proof"]:
        phases = ([("proof_understand", .5), ("proof_reproduce", .5)] if lvl <= 1 else
                  [("proof_reproduce", 1.0)] if lvl == 2 else [("proof_polish", 1.0)])
    else:
        phases = ([("learn", .4), ("practice", .6)] if lvl <= 1 else
                  [("practice", 1.0)] if lvl == 2 else [("polish", 1.0)])
    core_s = [(k, c) for k, m in split_phases(core, phases) for c in chunk(m)]
    rkind = "proof_review" if it["is_proof"] else "review"
    if review >= 30:
        a = near5(review / 2)
        reviews = [(rkind, a, REVIEW_OFFSETS[0]), (rkind, review - a, REVIEW_OFFSETS[1])]
    else:
        reviews = [(rkind, review, REVIEW_OFFSETS[0])]
    return core_s, reviews


def exam_count(n_days, total, per_exam, forced=None):
    if forced is not None:
        return max(0, forced)
    if n_days < 3 or total < 3 * per_exam:
        return 0
    k_days = max(1, n_days // DAYS_PER_EXAM)
    k_time = max(1, int(EXAM_SHARE_MAX * total // per_exam))
    return min(k_days, k_time, MAX_EXAMS)


def exam_positions(n, k, final_idx):
    """Indices (into the list of available days) for k practice exams; the last is the mock."""
    if k <= 0 or n < 2:
        return []
    mock = n - 3 if n >= 6 else n - 2
    mock = max(mock, 0)
    pos = [max(1, round(mock * (j + 1) / k)) for j in range(k - 1)] + [mock]
    out = []
    for p in pos:
        if p not in out and p != final_idx:
            out.append(p)
    return sorted(out)


# ----------------------------------------------------------------------------- scheduling
class Schedule:
    def __init__(self, avail):
        self.days = [d for d, _ in avail]                 # available (cap > 0) days, in order
        self.free = {d: c for d, c in avail}
        self.sessions = defaultdict(list)

    def add(self, i, minutes, kind, item=None, directive=None):
        """Book `minutes` on day i. Back-to-back blocks of the same task merge into one
        entry; `blocks` keeps each block's length (take a break between them)."""
        d = self.days[i]
        self.free[d] -= minutes
        iid = item["item_id"] if item else ""
        last = self.sessions[d][-1] if self.sessions[d] else None
        if last and iid and last["item_id"] == iid and last["kind"] == kind:
            last["minutes"] += minutes
            last["blocks"].append(minutes)
            return
        self.sessions[d].append({"minutes": minutes, "kind": kind, "item_id": iid,
                                 "directive": directive or "", "blocks": [minutes]})


def build_plan(items, meta, blueprint, avail_all, *, exam_minutes=120, review_minutes=45,
               n_exams=None, diagnostic=False, next_directive=1, analysis_dir="",
               evaluation=""):
    """Core of `build`: returns a plan dict (no I/O)."""
    warnings = []
    avail = [(d, c) for d, c in avail_all if c > 0]
    n = len(avail)
    if n == 0:
        raise PlanError("no study time: every day before the exam has 0 minutes")
    total = sum(c for _, c in avail)
    S = Schedule(avail)
    final_idx = n - 1 if n >= 4 else None

    # ---- practice exams (fixed reservations)
    per = exam_minutes + review_minutes
    k = exam_count(n, total, per, n_exams)
    positions = exam_positions(n, k, final_idx)
    exams = []
    taken = set()
    if diagnostic:
        di = next((i for i in range(min(3, n)) if S.free[S.days[i]] >= exam_minutes), None)
        if di is None:
            warnings.append("diagnostic exam skipped: no day in the first three has "
                            f"{exam_minutes} free minutes")
        else:
            exams.append({"idx": di, "diagnostic": True})
            taken.add(di)
    for p in positions:
        cands = [p] + [i for i in range(p - 1, 0, -1)] + [i for i in range(p + 1, n)]
        cands = [i for i in cands if i not in taken and i != final_idx
                 and S.free[S.days[i]] >= exam_minutes]
        if not cands:
            warnings.append(f"a practice exam was dropped: no free day with {exam_minutes} min")
            continue
        exams.append({"idx": cands[0], "diagnostic": False})
        taken.add(cands[0])
    exams.sort(key=lambda e: e["idx"])
    regular = [e for e in exams if not e["diagnostic"]]
    for j, e in enumerate(regular):
        if j == len(regular) - 1:
            e["mode"] = "mock"
        elif j == 0:
            e["mode"] = "variety"
        else:
            e["mode"] = "reinforce" if j % 2 == 1 else "variety"
    for e in exams:
        if e["diagnostic"]:
            e["mode"] = "variety"
    for num, e in enumerate(exams, next_directive):
        e["id"] = f"T{num:02d}"
        S.add(e["idx"], exam_minutes, "exam", directive=e["id"])
    for e in exams:
        ri = e["idx"] + 1 if e["idx"] + 1 < n else e["idx"]
        if S.free[S.days[ri]] < review_minutes:
            ri = e["idx"]
        if S.free[S.days[ri]] >= review_minutes:
            S.add(ri, review_minutes, "exam_review", directive=e["id"])
        else:
            warnings.append(f"no room to review {e['id']} the day after; review it when graded")
    if k == 0 and n_exams is None:
        warnings.append("too little time for a full practice exam: practise timed exercises "
                        "instead, or ask exam-generator for a short test")

    # ---- budget and allocation
    final_cap = S.free[S.days[final_idx]] if final_idx is not None else 0
    budget = sum(S.free[d] for i, d in enumerate(S.days) if i != final_idx)
    alloc, slack, shortage = allocate(items, budget)
    for it in items:
        it["minutes"] = alloc.get(it["item_id"], 0)
    if shortage:
        warnings.append("not enough time even for a light review of every item: minutes were "
                        "scaled down; consider adding study time")
    t1 = [it for it in items if it["scheduled"] and it["plan_tier"] == "tier1"]
    need = sum(it["gap"] * NEED_PER_LEVEL for it in t1)
    got = sum(it["minutes"] for it in t1)
    if need and got < 0.8 * need:
        warnings.append(f"tight plan: tier 1 items get {hm(got)} against a rough need of "
                        f"{hm(need)} to reach the targets; consider a lower goal or more time")

    # ---- sessions
    order = sorted([it for it in items if it["scheduled"] and it["minutes"] > 0],
                   key=priority_key)
    queue = []
    for it in order:
        core, reviews = item_sessions(it, it["minutes"])
        queue.append({"item": it, "core": list(core), "reviews": reviews, "done": None,
                      "first": None})
    pending = []        # [due_idx, done_idx, item, kind, minutes]
    for i, d in enumerate(S.days):
        if i == final_idx:
            continue
        # 1. spaced reviews that are due
        for r in sorted([r for r in pending if r[0] <= i], key=lambda r: r[0]):
            if S.free[d] >= r[4]:
                S.add(i, r[4], r[3], r[2])
                pending.remove(r)
        # 2. core sessions, tier order, at most ITEM_DAY_MAX per item per day
        used = defaultdict(int)
        for strict in (True, False):
            progress = True
            while progress and S.free[d] >= SLOT:
                progress = False
                for q in queue:
                    if not q["core"]:
                        continue
                    kind, m = q["core"][0]
                    iid = q["item"]["item_id"]
                    if strict and used[iid] and used[iid] + m > ITEM_DAY_MAX:
                        continue
                    if m > S.free[d]:
                        put = min(S.free[d], m - MIN_SPLIT)   # leave a usable remainder
                        if put < MIN_SPLIT:
                            continue
                        q["core"][0] = (kind, m - put)
                    else:
                        put = m
                        q["core"].pop(0)
                    S.add(i, put, kind, q["item"])
                    used[iid] += put
                    if q["first"] is None:
                        q["first"] = i
                    if not q["core"]:
                        q["done"] = i
                        for rk, rm, off in q["reviews"]:
                            pending.append([i + off, i, q["item"], rk, rm])
                    progress = True
                    break
        # 3. nothing left to learn: pull later reviews forward
        if not any(q["core"] for q in queue):
            for r in sorted([r for r in pending if r[1] < i], key=lambda r: r[0]):
                if S.free[d] >= r[4]:
                    S.add(i, r[4], r[3], r[2])
                    pending.remove(r)
    # 4. leftovers from fragmentation: first day with room, from the item's first day on
    for q in queue:
        while q["core"]:
            kind, m = q["core"][0]
            lo = q["first"] if q["first"] is not None else 0
            i = next((j for j in range(lo, len(S.days)) if j != final_idx
                      and S.free[S.days[j]] >= min(m, MIN_SPLIT)), None)
            if i is None:
                break
            put = min(m, S.free[S.days[i]])
            S.add(i, put, kind, q["item"])
            q["core"][0] = (kind, m - put)
            if m - put <= 0:
                q["core"].pop(0)
            q["first"] = i if q["first"] is None else q["first"]
            q["done"] = i if q["done"] is None else max(q["done"], i)
    unplaced_core = sum(m for q in queue for _, m in q["core"])
    if unplaced_core:
        warnings.append(f"{hm(unplaced_core)} of study did not fit in the calendar")
    folded = sum(r[4] for r in pending)
    if folded:
        warnings.append(f"{hm(folded)} of spaced review found no free later slot and was "
                        "dropped (tier 1 items and proofs come back on the final review day)")
    for q in queue:
        q["item"]["first_day"] = S.days[q["first"]].isoformat() if q["first"] is not None else ""
        q["item"]["core_done_day"] = S.days[q["done"]].isoformat() if q["done"] is not None else ""

    # ---- final review day: tier 1 items and proofs, no new material
    if final_idx is not None and S.free[S.days[final_idx]] >= FINAL_ITEM_MIN:
        cap = S.free[S.days[final_idx]]
        cands = [it for it in order if it["plan_tier"] == "tier1"
                 or (it["is_proof"] and it["plan_tier"] in ("tier1", "tier2"))]
        if not cands:
            cands = sorted(order, key=lambda it: -it["ep_plan"])[:3]
        cands = sorted(cands, key=lambda it: -it["ep_plan"])[:max(1, cap // FINAL_ITEM_MIN)]
        shares = largest_remainder({it["item_id"]: it["ep_plan"] or 1 for it in cands},
                                   cap // SLOT)
        for it in cands:
            m = min(FINAL_ITEM_MAX, max(FINAL_ITEM_MIN, shares[it["item_id"]] * SLOT))
            if S.free[S.days[final_idx]] >= m:
                S.add(final_idx, m, "final_proof" if it["is_proof"] else "final", it)

    # ---- buffer: whatever is left
    for d in S.days:
        if S.free[d] >= SLOT:
            S.sessions[d].append({"minutes": S.free[d], "kind": "buffer", "item_id": "",
                                  "directive": "", "blocks": [S.free[d]]})
            S.free[d] = 0

    # ---- test directives (after scheduling: topics = what has been studied by then)
    by_id = {it["item_id"]: it for it in items}
    directives = []
    sched_topics = sorted({it["topic"] for it in order})
    for e in exams:
        day = S.days[e["idx"]]
        if e["mode"] == "mock" and not e["diagnostic"]:
            pool = order
            w = defaultdict(float)
            for it in pool:
                w[it["topic"]] += it["expected_points"]
        else:
            if e["diagnostic"]:
                pool = [it for it in order if it["plan_tier"] in ("tier1", "tier2")] or order
            else:
                studied = {s["item_id"] for dd in S.days if dd < day
                           for s in S.sessions[dd] if s["item_id"]}
                # studied before the exam, or already solid (level 3+ despite mistakes)
                pool = [it for it in order if it["item_id"] in studied
                        or it["current_eff"] >= 3] or order[:3]
            w = defaultdict(float)
            for it in pool:
                w[it["topic"]] += it["ep_plan"]
        shares = largest_remainder(dict(w))
        keep = {t: v for t, v in shares.items() if v >= MIN_TOPIC_WEIGHT} or shares
        shares = largest_remainder(keep)
        topics = [{"topic": t, "weight": shares[t]}
                  for t in sorted(shares, key=lambda t: (-shares[t], t))]
        exclude = [] if e["mode"] == "mock" and not e["diagnostic"] else \
            [t for t in sched_topics if t not in {it["topic"] for it in pool}]
        low_level = sum(it["current"] for it in pool) / len(pool) < 2 if pool else False
        first_regular = not e["diagnostic"] and e is next(x for x in exams if not x["diagnostic"])
        difficulty = "-1" if (first_regular and low_level and e["mode"] != "mock") else "as_exam"
        proofs = sorted([it for it in pool if it["is_proof"] and it["plan_tier"] != "low"],
                        key=lambda it: -it["ep_plan"])
        if e["diagnostic"]:
            notes = ("Diagnostic: measure the starting level on the most likely items before "
                     "studying. Use it to set current levels in student_profile.csv.")
        elif e["mode"] == "mock":
            bp = (f" Follow exam_blueprint.csv in {analysis_dir} slot by slot "
                  "(alternatives if the blueprint was already used)." if blueprint else "")
            notes = (f"Dress rehearsal of {evaluation or 'the exam'}: real structure, points, "
                     f"difficulty and time.{bp}")
        elif e["mode"] == "reinforce":
            weakest = sorted(pool, key=lambda it: (it["current_eff"] - it["target"],
                                                   -it["ep_plan"]))[:3]
            notes = ("Most points on the open mistakes in output/exams/history.json; if there "
                     "are none yet, on the weakest items: "
                     + "; ".join(it["exercise_type"] for it in weakest) + ".")
        else:
            notes = ("Studied so far or already solid: " + "; ".join(it["exercise_type"] for it in pool[:8])
                     + ("…" if len(pool) > 8 else "") + ".")
        if proofs and not e["diagnostic"]:
            notes += " Include proofs from: " + "; ".join(
                (it["proof_statement"] or it["exercise_type"]) for it in proofs[:3]) + "."
        directives.append({
            "id": e["id"], "suggested_date": day.isoformat(), "status": "pending",
            "mode": e["mode"], "format": "as_exam",
            "scope": "single_topic" if len(topics) == 1 else "multi_topic",
            "topics": topics, "exclude": exclude, "difficulty": difficulty, "notes": notes,
            "duration_min": exam_minutes, "diagnostic": e["diagnostic"],
        })

    # ---- stages: the stretch of days that ends with each practice exam (and the rest)
    stages, start_i = [], 0
    marks = [e["idx"] for e in exams if not e["diagnostic"]] + [n - 1]
    for j, end in enumerate(sorted(set(marks))):
        rng = [S.days[i] for i in range(start_i, end + 1)]
        if not rng:
            continue
        ids = []
        for dd in rng:
            for s in S.sessions[dd]:
                if s["item_id"] and s["item_id"] not in ids:
                    ids.append(s["item_id"])
        ends = next((x["id"] for x in exams if x["idx"] == end and not x["diagnostic"]), "")
        stages.append({"n": len(stages) + 1, "from": rng[0].isoformat(),
                       "to": rng[-1].isoformat(), "ends_with": ends,
                       "topics": sorted({by_id[i]["topic"] for i in ids}),
                       "items": ids})
        start_i = end + 1

    days_out = []
    for d, cap in avail_all:
        days_out.append({"date": d.isoformat(), "capacity": cap,
                         "sessions": S.sessions.get(d, [])})
    return {"items": items, "days": days_out, "directives": directives, "stages": stages,
            "warnings": warnings, "slack": slack, "budget": budget, "total": total,
            "final_day": S.days[final_idx].isoformat() if final_idx is not None else "",
            "final_cap": final_cap}


# ----------------------------------------------------------------------------- rendering
TEXT = {
    "en": {
        "title": "Study plan", "exam": "Exam", "start": "Plan starts", "days": "Study days",
        "time": "Available time", "goal": "Goal", "hedged_plan":
            "Many predictions have low confidence, so this plan is hedged: items that could "
            "plausibly be on the exam get more time than their point estimate alone would give.",
        "priorities": "Priorities", "why": "Why these priorities",
        "cols": ["#", "Item", "Tier", "p (80% range)", "Confidence", "Exp. points",
                 "Level now → target", "Time"],
        "proofs": "Proofs to master",
        "proofs_intro": "Proofs are \"understand and reproduce\" tasks: first understand the "
                        "argument, then write it from memory until it comes out complete.",
        "stages": "Stages", "stage": "Stage", "ends": "ends with practice exam",
        "daybyday": "Day by day", "rest": "Rest day (no time available).",
        "light": "Light review only", "light_intro":
            "Less likely, but still in the syllabus: a light review, never skipped.",
        "notsched": "Not scheduled", "notsched_intro":
            "The teacher said these are not on the exam:",
        "warnings": "Warnings", "use": "How to use this plan",
        "use_lines": [
            "Do the sessions in order; if you miss a day, use the next Buffer slot to catch up.",
            "For each practice exam, ask exam-generator for it on its day (it reads the Test "
            "directives below), take it timed, then send your answers to be graded.",
            "After each graded exam, rebuild this plan so the next days target your mistakes.",
        ],
        "hedge": "hedge", "assumed": "assumed", "mistakes": "mistakes",
        "levels": "Levels: 0 never seen · 1 seen in class · 2 with notes · 3 alone, slowly "
                  "· 4 exam-ready",
        "buffer_total": "Buffer (unallocated)",
        "wd": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
        "day": "Day",
        "final_day": "Final review: no new material today. Sleep well.",
        "kinds": {
            "learn": "Learn: study the method from your notes and 2–3 worked examples, then "
                     "try one exercise on your own.",
            "practice": "Practice: solve problem-sheet exercises without looking at the "
                        "solutions, and check each one.",
            "polish": "Polish: timed exercises at exam level, with every step justified as "
                      "on the exam.",
            "proof_understand": "Understand the proof: find the hypotheses, the key idea and "
                                "each step; write its skeleton in your own words.",
            "proof_reproduce": "Reproduce the proof from memory on a blank page, compare it "
                               "with the source and fix the gaps; repeat.",
            "proof_polish": "Write the proof from memory against the clock, every step "
                            "justified.",
            "review": "Spaced review: one exercise from memory, no notes.",
            "proof_review": "Spaced review: write the proof from memory, then check it.",
            "light": "Light review: reread one solved example and solve one exercise.",
            "final": "Final check: one quick exercise and a reread of your method notes.",
            "final_proof": "Final check: write the proof once from memory and compare.",
            "exam": "Practice exam {id} ({mode}): ask exam-generator for it and take it "
                    "timed, without notes.",
            "exam_review": "Grade practice exam {id} with exam-generator and go over every "
                           "mistake.",
            "buffer": "Buffer: catch up on anything you missed, or extra timed practice on "
                      "tier 1.",
        },
        "modes": {"variety": "variety", "reinforce": "reinforce", "mock": "mock exam"},
        "diagnostic": "diagnostic",
    },
    "es": {
        "title": "Plan de estudio", "exam": "Examen", "start": "Inicio del plan",
        "days": "Días de estudio", "time": "Tiempo disponible", "goal": "Objetivo",
        "hedged_plan":
            "Muchas predicciones tienen confianza baja, así que el plan se cubre: los ítems "
            "que plausiblemente podrían salir reciben más tiempo del que daría solo la "
            "estimación puntual.",
        "priorities": "Prioridades", "why": "Por qué estas prioridades",
        "cols": ["#", "Ítem", "Nivel", "p (rango 80%)", "Confianza", "Puntos esp.",
                 "Nivel actual → meta", "Tiempo"],
        "proofs": "Demostraciones a dominar",
        "proofs_intro": "Las demostraciones son tareas de \"entender y reproducir\": primero "
                        "entender el argumento, después escribirlo de memoria hasta que salga "
                        "completo.",
        "stages": "Etapas", "stage": "Etapa", "ends": "termina con el examen de práctica",
        "daybyday": "Día por día", "rest": "Día libre (sin tiempo disponible).",
        "light": "Solo repaso liviano", "light_intro":
            "Menos probables, pero siguen en el programa: repaso liviano, nunca se saltean.",
        "notsched": "No programado", "notsched_intro":
            "El docente dijo que esto no entra en el examen:",
        "warnings": "Advertencias", "use": "Cómo usar este plan",
        "use_lines": [
            "Hacé las sesiones en orden; si perdés un día, usá el próximo espacio de margen "
            "para recuperar.",
            "Para cada examen de práctica, pedíselo a exam-generator ese día (lee las Test "
            "directives de abajo), hacelo con tiempo y mandá tus respuestas para corregir.",
            "Después de cada examen corregido, rehacé este plan para que los próximos días "
            "apunten a tus errores.",
        ],
        "hedge": "cobertura", "assumed": "supuesto", "mistakes": "errores",
        "levels": "Niveles: 0 nunca visto · 1 visto en clase · 2 con apuntes · 3 solo, "
                  "lento · 4 listo para el examen",
        "buffer_total": "Margen (sin asignar)",
        "wd": ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"],
        "day": "Día",
        "final_day": "Repaso final: nada nuevo hoy. Dormí bien.",
        "kinds": {
            "learn": "Aprender: estudiá el método con tus apuntes y 2–3 ejemplos resueltos, "
                     "después probá un ejercicio solo.",
            "practice": "Practicar: resolvé ejercicios de la práctica sin mirar las "
                        "soluciones y verificá cada uno.",
            "polish": "Pulir: ejercicios con tiempo, a nivel de examen, justificando cada "
                      "paso como en el examen.",
            "proof_understand": "Entender la demostración: identificá las hipótesis, la idea "
                                "clave y cada paso; escribí el esqueleto con tus palabras.",
            "proof_reproduce": "Reproducir la demostración de memoria en una hoja en blanco, "
                               "compararla con la fuente y corregir los huecos; repetir.",
            "proof_polish": "Escribir la demostración de memoria contra reloj, con cada paso "
                            "justificado.",
            "review": "Repaso espaciado: un ejercicio de memoria, sin apuntes.",
            "proof_review": "Repaso espaciado: escribí la demostración de memoria y "
                            "controlala.",
            "light": "Repaso liviano: releé un ejemplo resuelto y resolvé un ejercicio.",
            "final": "Control final: un ejercicio rápido y releer tus notas del método.",
            "final_proof": "Control final: escribí la demostración una vez de memoria y "
                           "compará.",
            "exam": "Examen de práctica {id} ({mode}): pedíselo a exam-generator y hacelo "
                    "con tiempo, sin apuntes.",
            "exam_review": "Corregí el examen de práctica {id} con exam-generator y repasá "
                           "cada error.",
            "buffer": "Margen: recuperá lo que te haya quedado pendiente, o práctica extra "
                      "con tiempo de nivel 1.",
        },
        "modes": {"variety": "variedad", "reinforce": "refuerzo", "mock": "simulacro"},
        "diagnostic": "diagnóstico",
    },
}


def item_label(it):
    return it["exercise_type"]


def yaml_directives(directives):
    q = lambda s: json.dumps(s, ensure_ascii=False)  # noqa: E731  (JSON strings are YAML)
    out = []
    for d in directives:
        out.append(f"- id: {d['id']}")
        out.append(f"  suggested_date: {d['suggested_date']}")
        out.append(f"  status: {d['status']}")
        out.append(f"  mode: {d['mode']}")
        out.append(f"  format: {d['format']}")
        out.append(f"  scope: {d['scope']}")
        out.append("  topics:")
        for t in d["topics"]:
            out.append(f"    - {{topic: {q(t['topic'])}, weight: {t['weight']}}}")
        out.append("  exclude: [" + ", ".join(q(t) for t in d["exclude"]) + "]")
        out.append(f"  difficulty: {d['difficulty']}")
        out.append(f"  duration_min: {d['duration_min']}")
        out.append(f"  notes: {q(d['notes'])}")
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def render_markdown(plan, ctx, lang):
    T = TEXT[lang]
    items = plan["items"]
    by_id = {it["item_id"]: it for it in items}
    dirs = {d["id"]: d for d in plan["directives"]}
    L = []
    title = " · ".join(x for x in [ctx["course"], ctx["evaluation"]] if x)
    L.append(f"# {T['title']}: {title}" if title else f"# {T['title']}")
    L.append("")
    L.append(f"- **{T['exam']}:** {ctx['exam_date']}")
    L.append(f"- **{T['start']}:** {ctx['start']}")
    n_study = sum(1 for d in plan["days"] if d["capacity"] > 0)
    L.append(f"- **{T['days']}:** {n_study} / {len(plan['days'])}")
    L.append(f"- **{T['time']}:** {hm(plan['total'])}")
    L.append(f"- **{T['goal']}:** {ctx['goal']}")
    L.append(f"- predictions: `{ctx['predictions']}`")
    L.append("")
    if ctx["hedged_plan"]:
        L.append(f"> {T['hedged_plan']}")
        L.append("")

    sched = sorted([it for it in items if it["scheduled"]],
                   key=priority_key)
    main = [it for it in sched if it["plan_tier"] != "low"]
    light = [it for it in sched if it["plan_tier"] == "low"]
    L.append(f"## {T['priorities']}")
    L.append("")
    L.append(T["levels"])
    L.append("")
    L.append("| " + " | ".join(T["cols"]) + " |")
    L.append("|" + "---|" * len(T["cols"]))
    for n, it in enumerate(main, 1):
        tier = it["tier"] if it["plan_tier"] == it["tier"] else \
            f"{it['tier']} → {it['plan_tier']} ({T['hedge']})"
        lvl = f"{it['current']} → {it['target']}"
        if it["level_source"] == "assumed":
            lvl += f" ({T['assumed']})"
        if it["mistakes"]:
            lvl += f", {T['mistakes']}: {it['mistakes']:g}"
        proof = " ✎" if it["is_proof"] else ""
        L.append(f"| {n} | {item_label(it)}{proof} (`{it['item_id']}`) | {tier} | "
                 f"{it['p_final']:.2f} ({it['ci_low']:.2f}–{it['ci_high']:.2f}) | "
                 f"{it['confidence']} | {it['expected_points']:.1f} | {lvl} | "
                 f"{hm(it['minutes'])} |")
    L.append("")
    L.append(f"### {T['why']}")
    L.append("")
    for it in main:
        if it["rationale"]:
            L.append(f"- **{item_label(it)}**: {it['rationale']}")
    L.append("")

    proofs = [it for it in sched if it["is_proof"] and it["plan_tier"] != "low"]
    if proofs:
        L.append(f"## {T['proofs']}")
        L.append("")
        L.append(T["proofs_intro"])
        L.append("")
        for it in proofs:
            stmt = it["proof_statement"] or it["exercise_type"]
            L.append(f"- **{stmt}** (`{it['item_id']}`, {it['plan_tier']}, "
                     f"p={it['p_final']:.2f}, {hm(it['minutes'])})")
        L.append("")

    if light:
        L.append(f"## {T['light']}")
        L.append("")
        L.append(T["light_intro"])
        L.append("")
        for it in light:
            L.append(f"- {item_label(it)} (`{it['item_id']}`, p={it['p_final']:.2f}, "
                     f"{hm(it['minutes'])})" + (f": {it['rationale']}" if it["rationale"] else ""))
        L.append("")
    out = [it for it in items if not it["scheduled"]]
    if out:
        L.append(f"## {T['notsched']}")
        L.append("")
        L.append(T["notsched_intro"])
        L.append("")
        for it in out:
            L.append(f"- {item_label(it)} (`{it['item_id']}`)"
                     + (f": {it['rationale']}" if it["rationale"] else ""))
        L.append("")

    if plan["stages"]:
        L.append(f"## {T['stages']}")
        L.append("")
        for s in plan["stages"]:
            end = f" · {T['ends']} {s['ends_with']}" if s["ends_with"] else ""
            L.append(f"- **{T['stage']} {s['n']}** ({s['from']} → {s['to']}){end}: "
                     + (", ".join(s["topics"]) or "—"))
        L.append("")

    L.append(f"## {T['daybyday']}")
    L.append("")
    for n, day in enumerate(plan["days"], 1):
        d = _date.fromisoformat(day["date"])
        L.append(f"### {T['day']} {n} · {T['wd'][d.weekday()]} {day['date']} "
                 f"({hm(day['capacity'])})")
        L.append("")
        if not day["capacity"]:
            L.append(T["rest"])
            L.append("")
            continue
        if day["date"] == plan["final_day"]:
            L.append(f"*{T['final_day']}*")
            L.append("")
        for s in day["sessions"]:
            kind = s["kind"]
            text = T["kinds"][kind]
            if kind in ("exam", "exam_review"):
                dd = dirs.get(s["directive"], {})
                mode = T["diagnostic"] if dd.get("diagnostic") else \
                    T["modes"].get(dd.get("mode", ""), dd.get("mode", ""))
                text = text.format(id=s["directive"], mode=mode)
                L.append(f"- **{hm(s['minutes'])}** · {text}")
            elif s["item_id"]:
                it = by_id[s["item_id"]]
                parts = s.get("blocks", [])
                blocks = f" ({' + '.join(str(b) for b in parts)} min)" if len(parts) > 1 else ""
                L.append(f"- **{hm(s['minutes'])}**{blocks} · {item_label(it)} "
                         f"(`{it['item_id']}`, {it['plan_tier']}) — {text}")
            else:
                L.append(f"- **{hm(s['minutes'])}** · {text}")
        L.append("")

    warnings = plan["warnings"] + ctx["meta_warnings"]
    if warnings:
        L.append(f"## {T['warnings']}")
        L.append("")
        for w in warnings:
            L.append(f"- {w}")
        L.append("")
    L.append(f"## {T['use']}")
    L.append("")
    for line in T["use_lines"]:
        L.append(f"- {line}")
    L.append("")
    # The heading and the YAML keys are a contract with exam-generator: always English.
    L.append("## Test directives")
    L.append("")
    if plan["directives"]:
        L.append("```yaml")
        L.append(yaml_directives(plan["directives"]).rstrip())
        L.append("```")
    else:
        L.append("No practice exams scheduled.")
    L.append("")
    return "\n".join(L)


SCHEDULE_COLUMNS = ["date", "day_no", "minutes", "kind", "item_id", "topic", "tier",
                    "directive", "task"]


def schedule_rows(plan, lang):
    T = TEXT[lang]
    by_id = {it["item_id"]: it for it in plan["items"]}
    dirs = {d["id"]: d for d in plan["directives"]}
    rows = []
    for n, day in enumerate(plan["days"], 1):
        for s in day["sessions"]:
            it = by_id.get(s["item_id"])
            text = T["kinds"][s["kind"]]
            if s["directive"]:
                text = text.format(id=s["directive"],
                                   mode=T["modes"].get(dirs[s["directive"]]["mode"], ""))
            rows.append({"date": day["date"], "day_no": n, "minutes": s["minutes"],
                         "kind": s["kind"], "item_id": s["item_id"],
                         "topic": it["topic"] if it else "",
                         "tier": it["plan_tier"] if it else "",
                         "directive": s["directive"], "task": text})
    return rows


# ----------------------------------------------------------------------------- commands
def cmd_profile_template(args):
    items, meta, _, _ = load_predictions(args.predictions)
    path = args.out
    if os.path.exists(path) and not args.force:
        raise PlanError(f"{path} exists; pass --force to overwrite")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    rows = [{"item_id": it["item_id"], "unit": it["unit"], "topic": it["topic"],
             "exercise_type": it["exercise_type"], "is_proof": "yes" if it["is_proof"] else "no",
             "tier": it["tier"], "current_level": "", "target_level": "", "notes": ""}
            for it in items]
    write_csv(path, rows, ["item_id", "unit", "topic", "exercise_type", "is_proof", "tier",
                           "current_level", "target_level", "notes"])
    print(f"wrote {path} ({len(rows)} items). Fill current_level (0-4); target_level is "
          "optional.")
    return 0


def slug_of(meta, analysis_dir):
    base = os.path.basename(os.path.normpath(analysis_dir)) if analysis_dir else ""
    if base and base not in ("analysis", "."):
        return re.sub(r"[^A-Za-z0-9_.-]+", "-", base)
    s = "_".join(x for x in [meta.get("course", ""), meta.get("evaluation", "")] if x)
    return re.sub(r"[^A-Za-z0-9_.-]+", "-", s).strip("-") or "plan"


def cmd_build(args):
    items, meta, blueprint, adir = load_predictions(args.predictions)
    if args.goal not in GOAL_TARGETS:
        raise PlanError(f"--goal must be one of {', '.join(GOAL_TARGETS)}")
    if args.lang not in TEXT:
        raise PlanError(f"--lang must be one of {', '.join(TEXT)}")
    exam_s = args.exam_date or meta.get("exam_date", "")
    if not exam_s:
        raise PlanError("no exam date: pass --exam-date (predictions.json has none)")
    exam_date = parse_date(exam_s, "exam date")
    start = parse_date(args.start, "--start") if args.start else _date.today()
    avail = build_calendar(start, exam_date, args.minutes, args.weekly, args.availability)
    profile, pwarn = load_profile(args.profile, items)
    graded, next_n = load_history(args.history)
    counts = mistake_counts(items, graded)
    plan_items(items, profile, counts, args.goal)
    plan = build_plan(items, meta, blueprint, avail, exam_minutes=args.exam_minutes,
                      review_minutes=args.review_minutes, n_exams=args.exams,
                      diagnostic=args.diagnostic, next_directive=next_n,
                      analysis_dir=rel(adir).replace(os.sep, "/") if adir else "",
                      evaluation=meta.get("evaluation", ""))
    plan["warnings"] = pwarn + plan["warnings"]
    assumed = sum(1 for it in items if it["level_source"] == "assumed")
    if assumed > len(items) / 2:
        hint = ("Set them from the diagnostic exam's results and rebuild." if args.diagnostic
                else "Fill student_profile.csv or rebuild with --diagnostic.")
        plan["warnings"].append(
            f"no level given for {assumed} of {len(items)} items: assumed level {DEFAULT_LEVEL}. "
            + hint)
    low_conf = sum(1 for it in items if it["confidence"] == "low")
    hedged_plan = low_conf > len(items) / 2
    ctx = {"course": meta.get("course", ""), "evaluation": meta.get("evaluation", ""),
           "exam_date": exam_date.isoformat(), "start": start.isoformat(), "goal": args.goal,
           "predictions": rel(args.predictions).replace(os.sep, "/"),
           "hedged_plan": hedged_plan, "meta_warnings": list(meta.get("warnings", []) or [])}
    os.makedirs(args.out, exist_ok=True)
    stem = os.path.join(args.out, f"{slug_of(meta, adir)}_plan_{start.isoformat()}")
    with open(stem + ".md", "w", encoding="utf-8") as f:
        f.write(render_markdown(plan, ctx, args.lang))
    write_csv(stem + "_schedule.csv", schedule_rows(plan, args.lang), SCHEDULE_COLUMNS)
    item_keys = ["rank", "item_id", "unit", "topic", "exercise_type", "is_proof", "tier",
                 "plan_tier", "hedged", "confidence", "p_final", "p_plan", "expected_points",
                 "ep_plan", "current", "current_eff", "level_source", "mistakes", "target",
                 "gap", "weight", "scheduled", "minutes", "first_day", "core_done_day"]
    doc = {
        "meta": {"plan_schema_version": "1.0", "predictions_schema_version":
                 meta.get("schema_version", ""), "course": ctx["course"],
                 "evaluation": ctx["evaluation"], "exam_date": ctx["exam_date"],
                 "start": ctx["start"], "goal": args.goal, "lang": args.lang,
                 "generated_on": _date.today().isoformat(), "predictions": ctx["predictions"],
                 "profile": args.profile, "history": args.history,
                 "total_minutes": plan["total"], "budget_minutes": plan["budget"],
                 "slack_minutes": plan["slack"], "hedged_plan": hedged_plan,
                 "params": {"exam_minutes": args.exam_minutes,
                            "review_minutes": args.review_minutes},
                 "warnings": plan["warnings"]},
        "items": [{k: (round(it[k], 3) if isinstance(it.get(k), float) else it.get(k))
                   for k in item_keys} for it in items],
        "stages": plan["stages"], "directives": plan["directives"], "days": plan["days"],
    }
    with open(stem + ".json", "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)
    print(f"wrote {stem}.md, {os.path.basename(stem)}_schedule.csv, "
          f"{os.path.basename(stem)}.json")
    print(f"  {len(plan['days'])} days, {hm(plan['total'])} available, "
          f"{len(plan['directives'])} practice exams, slack {hm(plan['slack'])}")
    for it in sorted([i for i in items if i["scheduled"]],
                     key=lambda i: -i["minutes"])[:8]:
        print(f"  {hm(it['minutes']):>12}  {it['plan_tier']:<5} {it['item_id']}")
    for w in plan["warnings"]:
        print("WARNING:", w)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("profile-template", help="write a blank student_profile.csv")
    t.add_argument("--predictions", required=True,
                   help="analysis folder, predictions.csv or predictions.json")
    t.add_argument("--out", required=True, help="path of the student_profile.csv to write")
    t.add_argument("--force", action="store_true")
    b = sub.add_parser("build", help="build the day-by-day plan")
    b.add_argument("--predictions", required=True,
                   help="analysis folder, predictions.csv or predictions.json")
    b.add_argument("--profile", default="", help="student_profile.csv (levels 0-4)")
    b.add_argument("--history", default="", help="output/exams/history.json")
    b.add_argument("--exam-date", default="", help="YYYY-MM-DD (default: from predictions.json)")
    b.add_argument("--start", default="", help="first study day, YYYY-MM-DD (default: today)")
    b.add_argument("--minutes", type=int, default=120, help="default study minutes per day")
    b.add_argument("--weekly", default="", help="per weekday minutes, e.g. sat=240,sun=0")
    b.add_argument("--availability", default="", help="CSV date,minutes overriding single days")
    b.add_argument("--goal", default="good", help="pass | good | top (default targets)")
    b.add_argument("--exam-minutes", type=int, default=120, help="practice exam duration")
    b.add_argument("--review-minutes", type=int, default=45,
                   help="time to go over a graded practice exam")
    b.add_argument("--exams", type=int, default=None, help="force the number of practice exams")
    b.add_argument("--diagnostic", action="store_true",
                   help="start with a diagnostic exam (levels unknown)")
    b.add_argument("--lang", default="en", help="language of the plan text: en | es")
    b.add_argument("--out", default="output/plans", help="output folder")
    args = ap.parse_args(argv)
    try:
        return {"profile-template": cmd_profile_template, "build": cmd_build}[args.cmd](args)
    except PlanError as e:
        print("ERROR:", e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
