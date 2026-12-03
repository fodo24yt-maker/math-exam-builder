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
     practice exams written as `## Test directives` for teacher-math.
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
FLOOR_SHARE = 0.35           # floors take at most this share of the budget (short plans)
SKIM_MIN = 10                # grouped light review per topic for skimmed items: at least
SKIM_PER_ITEM = 3            # this many minutes per item in the group, up to
SKIM_MAX = 30                # this cap per topic
MOCK_EARLIEST = 0.6          # the mock must fall after this share of the study days
SHORT_PLAN_DAYS = 6          # plans with this many study days or fewer are "short"
FINAL_SHORT = 60             # final review minutes on the last day of a short plan
MISTAKE_PENALTY = 0.5        # levels removed per matching mistake in recent graded exams
MISTAKE_PENALTY_MAX = 1.0
HISTORY_WINDOW = 3           # graded practice exams that count for mistakes
DAYS_PER_EXAM = 4            # at most one practice exam per this many study days
EXAM_SHARE_MAX = 0.25        # practice exams + their review use at most this share of time
MAX_EXAMS = 6
MIN_TOPIC_WEIGHT = 5         # topics under this % are left out of a directive's topic list
FINAL_ITEM_MIN, FINAL_ITEM_MAX = 10, 30
GAP_PENALTY = 0.5            # levels removed per open session gap (teacher-math) on the item
WEAK_MIN = 30                # minutes of one weak_points session (one open error)
MAX_WEAK = 6                 # open errors scheduled as weak_points sessions per plan
WEAK_DAYS = 3                # weak_points sessions go in the first study days
TECHNIQUE_MIN, DRILL_MIN = 30, 30   # MC/TF technique and drill sessions (exam has MC/TF)
# Rough share of an item's points a student earns at each level. Only used to translate
# levels into an expected score for --need-score; documented in allocation-model.md §3.
MASTERY = {0: 0.0, 1: 0.2, 2: 0.5, 3: 0.8, 4: 0.95}
NEED_MARGIN = 10             # percentage points of safety above the score the student needs
CAUSES = ("concept", "method", "execution", "recall", "time")
REMEDY = {
    "concept": "re-teach the idea behind it (as in `why`), then two guided exercises",
    "method": "a mixed set where the method is not named; the student justifies each choice",
    "execution": "an accuracy drill of short exercises checked line by line, with a checking "
                 "habit for this slip",
    "recall": "retrieval practice: state the definition/theorem/formula from memory, then use "
              "it in one exercise; flashcards for the rest",
    "time": "timed short exercises of this type, then one at exam length against the clock",
    "": "redo the failed exercise type cold, then two fresh ones; find the cause and fix it",
}
MC_SECTION = re.compile(r"m[uú]ltiple|multiple|choice|\bmo\b|verdadero|true|false|v\s*/\s*f|"
                        r"opci[oó]n", re.I)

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
    """teacher-math's history.json -> (graded exams, latest first; next directive number)."""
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


# ----------------------------------------------------------------------------- errors.csv
ERROR_COLUMNS = ["error_id", "source", "source_ref", "date", "item_id", "topic", "subskill",
                 "error_type", "cause", "status", "closed_on", "evidence"]


def match_item(items, keys):
    """-> (item_id, strength): 1.0 for an item-level match, 0.5 for topic/unit, else ("", 0)."""
    keys = {str(k).strip().lower() for k in keys} - {""}
    for it in items:
        if keys & {it["item_id"].lower(), it["exercise_type"].lower()}:
            return it["item_id"], 1.0
    for it in items:
        if keys & ({it["topic"].lower(), it["unit"].lower()} - {""}):
            return "", 0.5
    return "", 0.0


def pending_review(path, log_rows):
    """The latest practice exam (with a directive) whose exam_review is not in the session log.

    Returns (directive, exam_id) or None. An exam counts as reviewed when the log has an
    `exam_review` row dated on or after the day the exam was created."""
    if not path or not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    exams = [e for e in (doc.get("exams", []) if isinstance(doc, dict) else [])
             if re.fullmatch(r"T\d+", str(e.get("directive") or ""))]
    if not exams:
        return None
    last = max(exams, key=lambda e: str(e.get("created", "")))
    made = str(last.get("created", ""))
    if any(r.get("kind") == "exam_review" and r.get("date", "") >= made for r in log_rows):
        return None
    return str(last["directive"]), str(last.get("id", ""))


def hours_to_score(items, goal_score):
    """Rough study hours to lift the expected score to goal_score, spending each step where it
    buys the most points (from each item's reachable level up to its target). None if the
    targets don't reach it."""
    lv = {it["item_id"]: it["reach"] for it in items if it["scheduled"]}
    cap = {it["item_id"]: it["target_eff"] for it in items if it["scheduled"]}
    ep = {it["item_id"]: it["expected_points"] for it in items if it["scheduled"]}
    tot = sum(ep.values()) or 1.0
    score = 100.0 * sum(ep[i] * mastery(lv[i]) for i in lv) / tot
    minutes, step = 0.0, 0.25
    while score < goal_score:
        best, gain = None, 0.0
        for i in lv:
            if lv[i] + 1e-9 < cap[i]:
                nl = min(cap[i], lv[i] + step)
                g = ep[i] * (mastery(nl) - mastery(lv[i]))
                if g > gain:
                    best, gain = i, g
        if best is None:
            return None
        nl = min(cap[best], lv[best] + step)
        minutes += (nl - lv[best]) * NEED_PER_LEVEL
        lv[best] = nl
        score += 100.0 * gain / tot
    return minutes / 60


def load_session_log(path):
    rows = read_csv(path)
    for r in rows:
        r["_date"] = r.get("date", "")
    return rows


def build_errors(items, exams_all, log_rows, old_rows):
    """Merge history.json mistakes and session-log gaps into errors.csv rows.

    Ids are stable: a mistake keeps the id it got in an earlier build (keyed by source_ref).
    An error is closed when a session's notes say "E00x closed", or when a later `pass`
    session on the same item lists no gap equal to the error's subskill. Closed stays closed."""
    old = {r["source_ref"]: r for r in old_rows if r.get("source_ref")}
    nums = [int(m.group(1)) for r in old_rows for m in [re.fullmatch(r"E(\d+)", r.get("error_id", ""))] if m]
    nxt = max(nums) + 1 if nums else 1
    by_id = {it["item_id"]: it for it in items}
    found = []
    for e in exams_all:
        if e.get("status") != "graded":
            continue
        for k, m in enumerate(e.get("mistakes", []) or [], 1):
            iid, _ = match_item(items, [m.get("subskill", ""), m.get("topic", "")])
            found.append({"source": "exam", "source_ref": f"{e.get('id', '?')}#m{k}",
                          "date": str(e.get("graded", "") or e.get("created", "")),
                          "item_id": iid, "topic": m.get("topic", ""),
                          "subskill": m.get("subskill", ""), "error_type": m.get("error_type", ""),
                          "cause": m.get("cause", "") if m.get("cause", "") in CAUSES else "",
                          "evidence": f"exam {e.get('id', '?')}, item {m.get('item', '?')}"})
    for r in log_rows:
        if r.get("outcome", "").lower() not in ("partial", "fail"):
            continue
        gaps = [g.strip() for g in r.get("gaps", "").split(";") if g.strip()]
        it = by_id.get(r.get("item_id", ""))
        for k, g in enumerate(gaps, 1):
            found.append({"source": "session", "source_ref": f"{r.get('session_id', '?')}@{r['_date']}#g{k}",
                          "date": r["_date"], "item_id": it["item_id"] if it else "",
                          "topic": it["topic"] if it else "", "subskill": g, "error_type": "",
                          "cause": "", "evidence": f"{r.get('kind', '')} {r.get('outcome', '')}: "
                                                   f"{r.get('notes', '')}"[:160]})
    rows, seen = [], set()
    for f in found:
        ref = f["source_ref"]
        if ref in seen:
            continue
        seen.add(ref)
        if ref in old:
            o = dict(old[ref])
            for k in ERROR_COLUMNS:
                o.setdefault(k, "")
            rows.append(o)
            continue
        f.update({"error_id": f"E{nxt:03d}", "status": "open", "closed_on": ""})
        nxt += 1
        rows.append(f)
    for o in old_rows:                       # keep rows whose source disappeared (never delete)
        if o.get("source_ref") not in seen:
            rows.append(o)
    # closing
    closed_ids = {}
    for r in log_rows:
        for m in re.finditer(r"\b(E\d{3,})\s+(closed|cerrad[oa])\b", r.get("notes", ""), re.I):
            closed_ids[m.group(1).upper()] = r["_date"]
    for e in rows:
        if e.get("status") == "closed":
            continue
        if e["error_id"] in closed_ids:
            e["status"], e["closed_on"] = "closed", closed_ids[e["error_id"]]
            continue
        if not e.get("item_id"):
            continue
        for r in log_rows:
            if (r.get("item_id") == e["item_id"] and r.get("outcome", "").lower() == "pass"
                    and r.get("kind", "") not in ("light", "buffer") and r["_date"] > e.get("date", "")
                    and e["subskill"].lower() not in r.get("gaps", "").lower()):
                e["status"], e["closed_on"] = "closed", r["_date"]
                break
    rows.sort(key=lambda r: int(re.sub(r"\D", "", r["error_id"]) or 0))
    return rows


def error_penalties(items, errors, graded_recent_ids):
    """Open errors -> mistake count per item (exam mistakes only from the last
    HISTORY_WINDOW graded exams, as before) and session-gap count per item."""
    exam_counts, gap_counts = defaultdict(float), defaultdict(float)
    for e in errors:
        if e.get("status") == "closed":
            continue
        if e["source"] == "exam":
            if e["source_ref"].split("#")[0] not in graded_recent_ids:
                continue
            keys = {e.get("topic", "").lower(), e.get("subskill", "").lower()} - {""}
            for it in items:
                if keys & {it["item_id"].lower(), it["exercise_type"].lower()} or \
                        e.get("item_id") == it["item_id"]:
                    exam_counts[it["item_id"]] += 1.0
                elif keys & ({it["topic"].lower(), it["unit"].lower()} - {""}):
                    exam_counts[it["item_id"]] += 0.5
        elif e.get("item_id"):
            gap_counts[e["item_id"]] += 1.0
    return exam_counts, gap_counts


# ----------------------------------------------------------------------------- expected score
def mastery(level):
    """MASTERY interpolated for fractional levels."""
    x = max(0.0, min(4.0, float(level)))
    lo = int(math.floor(x))
    hi = min(4, lo + 1)
    return MASTERY[lo] + (MASTERY[hi] - MASTERY[lo]) * (x - lo)


def expected_score(items, level_key):
    """Share of the exam's expected points earned at the given levels (0-100)."""
    tot = sum(it["expected_points"] for it in items if it["scheduled"])
    if tot <= 0:
        return 0.0
    got = sum(it["expected_points"] * mastery(it[level_key]) for it in items if it["scheduled"])
    return 100.0 * got / tot


def goal_for_need(items, profile, need):
    """Lowest goal whose targets reach need + margin; 'top' if none does."""
    for goal in ("pass", "good", "top"):
        tg = GOAL_TARGETS[goal]
        tot = sum(it["expected_points"] for it in items if it["teacher_statement"] != "out")
        got = 0.0
        for it in items:
            if it["teacher_statement"] == "out":
                continue
            cur, tgt, _ = profile[it["item_id"]]
            lvl = tgt if tgt is not None else max(cur, tg[it["tier"]])
            got += it["expected_points"] * MASTERY[lvl]
        if tot and 100.0 * got / tot >= need + NEED_MARGIN:
            return goal
    return "top"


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
def plan_items(items, profile, mistakes, goal, gaps=None):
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
            # Hedging means "cover the next tier too", not "must master": an item only
            # becomes tier 1 on its own evidence (p_final >= 0.60), never by hedging.
            if tier_idx(up) < tier_idx(it["tier"]) and it["tier"] != "tier2":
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
        it["open_gaps"] = (gaps or {}).get(it["item_id"], 0)
        pen = min(MISTAKE_PENALTY_MAX, MISTAKE_PENALTY * it["mistakes"]
                  + GAP_PENALTY * it["open_gaps"])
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
    # With little time, 20 minutes for every item would eat the budget and leave tier 1 with
    # light review only: shrink the floors so they take at most FLOOR_SHARE of it.
    fl = min(LIGHT_MIN, max(2 * SLOT, down5(FLOOR_SHARE * budget / len(sched))))
    for it in sched:
        it["floor"] = min(it["floor"], fl)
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
    if it["plan_tier"] == "low" or (minutes <= 30 and it["plan_tier"] == "tier3"):
        return [("light", minutes)], []
    if minutes <= 30:
        # tier 1-2 item with little time (short plan): one session of the work its level
        # needs, no separate review (the final day brings it back)
        lvl = int(it["current_eff"])
        if it["is_proof"]:
            k = "proof_understand" if lvl <= 0 else "proof_recall" if lvl <= 2 else "proof_polish"
        else:
            k = "learn" if lvl <= 0 else "practice" if lvl <= 2 else "polish"
        return [(k, minutes)], []
    review = max(2 * SLOT, near5(minutes * REVIEW_SHARE))
    core = minutes - review
    lvl = int(it["current_eff"])
    if it["is_proof"]:
        phases = ([("proof_understand", .5), ("proof_recall", .5)] if lvl <= 1 else
                  [("proof_recall", 1.0)] if lvl == 2 else [("proof_polish", 1.0)])
    else:
        phases = ([("learn", .4), ("practice", .6)] if lvl <= 1 else
                  [("practice", 1.0)] if lvl == 2 else [("polish", 1.0)])
    core_s = [(k, c) for k, m in split_phases(core, phases) for c in chunk(m)]
    # The last of several practice blocks mixes the item with earlier topics, so the student
    # learns to recognise the method, not only to run it (interleaving).
    prac = [j for j, (k, _) in enumerate(core_s) if k == "practice"]
    if len(prac) >= 2 and lvl >= 1:
        core_s[prac[-1]] = ("interleave", core_s[prac[-1]][1])
    rkind = "proof_review" if it["is_proof"] else "review"
    if review >= 30:
        a = near5(review / 2)
        reviews = [(rkind, a, REVIEW_OFFSETS[0]), (rkind, review - a, REVIEW_OFFSETS[1])]
    else:
        reviews = [(rkind, review, REVIEW_OFFSETS[0])]
    return core_s, reviews


def skim_minutes(n_items):
    return min(SKIM_MAX, max(SKIM_MIN, int(math.ceil(n_items * SKIM_PER_ITEM / SLOT)) * SLOT))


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

    def add(self, i, minutes, kind, item=None, directive=None, topic="", errors=None):
        """Book `minutes` on day i. Back-to-back blocks of the same task merge into one
        entry; `blocks` keeps each block's length (take a break between them)."""
        d = self.days[i]
        self.free[d] -= minutes
        iid = item["item_id"] if item else ""
        last = self.sessions[d][-1] if self.sessions[d] else None
        if last and iid and last["item_id"] == iid and last["kind"] == kind and not errors:
            last["minutes"] += minutes
            last["blocks"].append(minutes)
            return
        self.sessions[d].append({"minutes": minutes, "kind": kind, "item_id": iid,
                                 "directive": directive or "", "blocks": [minutes],
                                 "topic": topic or (item["topic"] if item else ""),
                                 "errors": list(errors or [])})


def build_plan(items, meta, blueprint, avail_all, *, exam_minutes=120, review_minutes=None,
               n_exams=None, diagnostic=False, next_directive=1, analysis_dir="",
               evaluation="", errors=None, mc_exam=None, review_pending=None):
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
    if review_minutes is None:          # going over a 3-hour exam takes longer than a 1-hour one
        review_minutes = max(45, near5(exam_minutes * 0.4))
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
        if j == len(regular) - 1 and e["idx"] >= MOCK_EARLIEST * (n - 1):
            e["mode"] = "mock"
        elif j == len(regular) - 1:
            # the only day with room for a full exam is early: a dress rehearsal before most
            # topics are studied is a diagnostic, not a mock
            e["mode"] = "variety"
            warnings.append(f"no day in the last part of the plan has {exam_minutes} free minutes, "
                            "so there is no mock exam: the practice exam falls early and is a "
                            "variety/diagnostic test. Free a long block near the end (availability."
                            "csv) or rebuild with a shorter --exam-minutes for the mock")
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
        # the day after if it has room, else the next day that does (not the final day),
        # else the exam day itself
        later = [i for i in range(e["idx"] + 1, n) if i != final_idx]
        ri = next((i for i in later if S.free[S.days[i]] >= review_minutes), e["idx"])
        if S.free[S.days[ri]] >= review_minutes:
            S.add(ri, review_minutes, "exam_review", directive=e["id"])
        else:
            warnings.append(f"no room to review {e['id']} the day after; review it when graded")
    if review_pending:
        # a practice exam taken under the previous plan and not reviewed yet: review it first
        rid, rex = review_pending
        ri = next((i for i in range(n) if i != final_idx and S.free[S.days[i]] >= review_minutes),
                  None)
        if ri is None:
            warnings.append(f"no room to review practice exam {rid} ({rex}); review it first")
        else:
            S.add(ri, review_minutes, "exam_review", directive=rid)
    if k == 0 and n_exams is None:
        warnings.append("too little time for a full practice exam: practise timed exercises "
                        "instead, or ask teacher-math for a short test")

    # ---- open errors from teacher-math (graded exams, session gaps): weak_points first
    by_iid = {it["item_id"]: it for it in items}
    open_errs = [e for e in (errors or []) if e.get("status") != "closed"
                 and by_iid.get(e.get("item_id"), {}).get("scheduled", True)]
    open_errs.sort(key=lambda e: (e.get("date", ""), e["error_id"]), reverse=True)
    early = [i for i in range(min(WEAK_DAYS + 1, n)) if i != final_idx] or [0]
    placed = 0
    for j, e in enumerate(open_errs[:MAX_WEAK]):
        for i in early[j % len(early):] + early[:j % len(early)]:
            if S.free[S.days[i]] >= WEAK_MIN:
                S.add(i, WEAK_MIN, "weak_points", by_iid.get(e.get("item_id")),
                      topic=e.get("topic", ""), errors=[e["error_id"]])
                placed += 1
                break
    if len(open_errs) > placed:
        warnings.append(f"{len(open_errs) - placed} open error(s) got no weak_points session "
                        "(their items still get extra time through the level penalty)")

    # ---- multiple-choice / true-false technique and drills, when the real exam has them
    if mc_exam is None:
        mc_exam = any(MC_SECTION.search(str(b.get("section", ""))) for b in blueprint)
    if mc_exam and n >= 4:
        # technique first (a third of the way in, but before the first practice exam when
        # possible), then a drill the day before each later exam
        first_exam = min((e["idx"] for e in exams), default=n)
        start_t = max(1, min(n // 3, first_exam - 1))
        ti = next((i for i in list(range(start_t, n)) + list(range(1, start_t)) if i != final_idx
                   and S.free[S.days[i]] >= TECHNIQUE_MIN), None)
        if ti is not None:
            S.add(ti, TECHNIQUE_MIN, "technique")
        for e in exams if n > SHORT_PLAN_DAYS else []:   # short plans: technique only
            di = e["idx"] - 1
            if ti is not None and di > ti and di != final_idx and S.free[S.days[di]] >= DRILL_MIN:
                S.add(di, DRILL_MIN, "drill", directive="")

    # ---- budget and allocation
    final_cap = S.free[S.days[final_idx]] if final_idx is not None else 0
    short = n <= SHORT_PLAN_DAYS
    # Short plan: the last day keeps FINAL_SHORT minutes of final review; the rest of it can
    # take practice (never new material), so a 4-day plan doesn't lose a quarter of its time.
    final_keep = min(final_cap, FINAL_SHORT) if short and final_idx is not None else final_cap
    if final_idx is not None:
        S.free[S.days[final_idx]] -= final_keep
    budget = sum(S.free[d] for i, d in enumerate(S.days) if i != final_idx or short)
    # Many items, little time: tier 3 and low items are skimmed in one grouped light review
    # per topic instead of 20 minutes each, so tier 1-2 keep the time (none is dropped).
    sched_items = [it for it in items if it["scheduled"]]
    skim_topics = {}
    def skim_cost(groups):
        return sum(skim_minutes(len(g)) for g in groups.values())
    for tiers in (("low",), ("low", "tier3")):
        left = [it for it in sched_items if not it.get("skim")]
        if len(left) * LIGHT_MIN <= FLOOR_SHARE * (budget - skim_cost(skim_topics)):
            break
        for it in left:
            if it["plan_tier"] in tiers:
                it["skim"] = True
                it["scheduled_core"] = it["scheduled"]
                it["scheduled"] = False
                skim_topics.setdefault(it["topic"], []).append(it)
    budget -= skim_cost(skim_topics)
    if skim_topics:
        tiers_skimmed = sorted({it["plan_tier"] for g in skim_topics.values() for it in g})
        warnings.append(f"little time for {len(sched_items)} items: the "
                        f"{sum(map(len, skim_topics.values()))} {'/'.join(tiers_skimmed)} items get a "
                        f"grouped light review per topic ({hm(skim_cost(skim_topics))} in "
                        f"{len(skim_topics)} topic sessions) instead of their own sessions")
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

    # ---- grouped light review of skimmed items, one per topic: booked before the core work
    # so fragmentation can't squeeze them out; latest non-final days first
    for topic, its in sorted(skim_topics.items()):
        sm = skim_minutes(len(its))
        for i in sorted(range(len(S.days)), key=lambda j: (j == final_idx, -j)):
            if S.free[S.days[i]] >= sm:
                S.add(i, sm, "light", topic=topic, errors=None)
                S.sessions[S.days[i]][-1]["skim"] = [x["item_id"] for x in its]
                break
    for its in skim_topics.values():
        for it in its:
            it["scheduled"] = it.pop("scheduled_core")
            it["minutes"] = 0

    # ---- sessions
    order = sorted([it for it in items if it["scheduled"] and it["minutes"] > 0],
                   key=priority_key)
    queue = []
    for it in order:
        core, reviews = item_sessions(it, it["minutes"])
        queue.append({"item": it, "core": list(core), "reviews": reviews, "done": None,
                      "first": None})
    pending = []        # [due_idx, done_idx, item, kind, minutes]
    NEW_KINDS = ("learn", "proof_understand")
    for i, d in enumerate(S.days):
        if i == final_idx and not short:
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
                    if i == final_idx and kind in NEW_KINDS:
                        continue                      # no new material on the last day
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
    if final_idx is not None:
        S.free[S.days[final_idx]] += final_keep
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
                                  "directive": "", "blocks": [S.free[d]], "topic": "",
                                  "errors": []})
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

    sid = 0
    for d in S.days:
        for s in S.sessions[d]:
            sid += 1
            s["session_id"] = f"S{sid:03d}"
    days_out = []
    for d, cap in avail_all:
        days_out.append({"date": d.isoformat(), "capacity": cap,
                         "sessions": S.sessions.get(d, [])})
    return {"items": items, "days": days_out, "directives": directives, "stages": stages,
            "warnings": warnings, "slack": slack, "budget": budget, "total": total,
            "final_day": S.days[final_idx].isoformat() if final_idx is not None else "",
            "final_cap": final_cap, "errors": list(errors or []), "mc_exam": bool(mc_exam)}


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
            "For each practice exam, ask teacher-math for it on its day (it reads the Test "
            "directives below), take it timed, then send your answers to be graded.",
            "After each graded exam, rebuild this plan so the next days target your mistakes.",
        ],
        "hedge": "hedge", "assumed": "assumed", "mistakes": "mistakes",
        "open_errors": "Open errors", "skim": "grouped light review",
        "need": "Score needed", "score_now": "rough expected score at your current levels",
        "score_target": "at the plan's targets", "score_plan": "with this plan's time",
        "last_exam": "Last graded practice exam",
        "rough": "rough estimates: level 3 ≈ 80% of an item's points",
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
            "proof_recall": "Write the proof from memory on a blank page, compare it with "
                            "the source and fix the gaps; repeat.",
            "interleave": "Mixed practice: this item's exercises shuffled with earlier topics; "
                          "name the method before solving each one.",
            "weak_points": "Fix an open error ({errors}) from your practice exams or sessions.",
            "technique": "Multiple-choice / true-false technique: elimination, testing values, "
                         "counterexamples, sanity checks.",
            "drill": "Timed multiple-choice / true-false set at exam pace, then review every "
                     "wrong option.",
            "proof_polish": "Write the proof from memory against the clock, every step "
                            "justified.",
            "review": "Spaced review: one exercise from memory, no notes.",
            "proof_review": "Spaced review: write the proof from memory, then check it.",
            "light": "Light review: reread one solved example and solve one exercise.",
            "final": "Final check: one quick exercise and a reread of your method notes.",
            "final_proof": "Final check: write the proof once from memory and compare.",
            "exam": "Practice exam {id} ({mode}): ask teacher-math for it and take it "
                    "timed, without notes.",
            "exam_review": "Grade practice exam {id} with teacher-math and go over every "
                           "mistake.",
            "buffer": "Buffer: catch up on anything you missed, or extra timed practice on "
                      "tier 1.",
        },
        "modes": {"variety": "variety", "reinforce": "reinforce", "mock": "mock exam"},
        "diagnostic": "diagnostic",
    },
    "es": {
        "goals": {"pass": "aprobar (pass)", "good": "buena nota (good)", "top": "la mejor nota (top)"},
        "open_errors": "Errores abiertos", "skim": "repaso liviano agrupado",
        "need": "Nota necesaria", "score_now": "nota esperada aproximada con tu nivel actual",
        "score_target": "con las metas del plan", "score_plan": "con el tiempo de este plan",
        "last_exam": "Último examen de práctica corregido",
        "rough": "estimaciones gruesas: nivel 3 ≈ 80% de los puntos de un ítem",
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
            "Para cada examen de práctica, pedíselo a teacher-math ese día (lee las Test "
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
            "proof_recall": "Escribir la demostración de memoria en una hoja en blanco, "
                               "compararla con la fuente y corregir los huecos; repetir.",
            "proof_polish": "Escribir la demostración de memoria contra reloj, con cada paso "
                            "justificado.",
            "review": "Repaso espaciado: un ejercicio de memoria, sin apuntes.",
            "proof_review": "Repaso espaciado: escribí la demostración de memoria y "
                            "controlala.",
            "interleave": "Práctica mezclada: ejercicios de este ítem mezclados con temas "
                          "anteriores; decí qué método usás antes de resolver cada uno.",
            "weak_points": "Corregir un error abierto ({errors}) de tus exámenes de práctica o "
                           "sesiones.",
            "technique": "Técnica de múltiple opción / verdadero-falso: descartar opciones, "
                         "probar valores, contraejemplos, chequeos de sentido.",
            "drill": "Tanda de múltiple opción / verdadero-falso con tiempo de examen; después "
                     "repasá cada opción incorrecta.",
            "light": "Repaso liviano: releé un ejemplo resuelto y resolvé un ejercicio.",
            "final": "Control final: un ejercicio rápido y releer tus notas del método.",
            "final_proof": "Control final: escribí la demostración una vez de memoria y "
                           "compará.",
            "exam": "Examen de práctica {id} ({mode}): pedíselo a teacher-math y hacelo "
                    "con tiempo, sin apuntes.",
            "exam_review": "Corregí el examen de práctica {id} con teacher-math y repasá "
                           "cada error.",
            "buffer": "Margen: recuperá lo que te haya quedado pendiente, o práctica extra "
                      "con tiempo de los temas de prioridad 1 (tier 1).",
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
    errs_by_id = {e["error_id"]: e for e in plan.get("errors", [])}
    L = []
    title = " · ".join(x for x in [ctx["course"], ctx["evaluation"]] if x)
    L.append(f"# {T['title']}: {title}" if title else f"# {T['title']}")
    L.append("")
    L.append(f"- **{T['exam']}:** {ctx['exam_date']}")
    L.append(f"- **{T['start']}:** {ctx['start']}")
    n_study = sum(1 for d in plan["days"] if d["capacity"] > 0)
    L.append(f"- **{T['days']}:** {n_study} / {len(plan['days'])}")
    L.append(f"- **{T['time']}:** {hm(plan['total'])}")
    L.append(f"- **{T['goal']}:** {T.get('goals', {}).get(ctx['goal'], ctx['goal'])}")
    if ctx.get("need") is not None:
        L.append(f"- **{T['need']}:** {ctx['need']:g}% · {T['score_now']}: ~{ctx['score_now']:.0f}% · "
                 f"{T['score_plan']}: ~{ctx['score_plan']:.0f}% · "
                 f"{T['score_target']}: ~{ctx['score_target']:.0f}% ({T['rough']})")
    if ctx.get("last_exam"):
        L.append(f"- **{T['last_exam']}:** {ctx['last_exam']['id']}, "
                 f"{float(ctx['last_exam']['score']):g}%")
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
                 f"{T['skim'] if it.get('skim') else hm(it['minutes'])} |")
    L.append("")
    L.append(f"### {T['why']}")
    L.append("")
    for it in main:
        if it["rationale"]:
            L.append(f"- **{item_label(it)}**: {it['rationale']}")
    L.append("")

    proofs = [it for it in sched if it["is_proof"] and it["plan_tier"] != "low"
              and not it.get("skim")]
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
                     f"{T['skim'] if it.get('skim') else hm(it['minutes'])})" + (f": {it['rationale']}" if it["rationale"] else ""))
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

    open_e = [e for e in plan.get("errors", []) if e.get("status") != "closed"]
    if open_e:
        L.append(f"## {T['open_errors']}")
        L.append("")
        for e in open_e:
            desc = " — ".join(x for x in [e.get("subskill", ""), e.get("error_type", "")] if x)
            L.append(f"- **{e['error_id']}** ({e.get('topic', '') or e.get('item_id', '')}"
                     + (f", {e['cause']}" if e.get("cause") else "") + f"): {desc} · {e.get('evidence', '')}")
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
            elif kind == "weak_points":
                text = text.format(errors=", ".join(s.get("errors", [])))
                errs = [errs_by_id[x] for x in s.get("errors", []) if x in errs_by_id]
                what = "; ".join(" — ".join(x for x in [e.get("subskill", ""), e.get("error_type", "")] if x)
                                 for e in errs)
                where = (f"{item_label(by_id[s['item_id']])} (`{s['item_id']}`)" if s["item_id"]
                         else s.get("topic", ""))
                L.append(f"- **{hm(s['minutes'])}** · {where} — {text}" + (f" *{what}*" if what else ""))
            elif s["item_id"]:
                it = by_id[s["item_id"]]
                parts = s.get("blocks", [])
                blocks = f" ({' + '.join(str(b) for b in parts)} min)" if len(parts) > 1 else ""
                L.append(f"- **{hm(s['minutes'])}**{blocks} · {item_label(it)} "
                         f"(`{it['item_id']}`, {it['plan_tier']}) — {text}")
            elif s.get("skim"):
                names = ", ".join(by_id[x]["exercise_type"] for x in s["skim"] if x in by_id)
                L.append(f"- **{hm(s['minutes'])}** · {s.get('topic', '')} — {text} ({names})")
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
    # The heading and the YAML keys are a contract with teacher-math: always English.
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


SCHEDULE_COLUMNS = ["session_id", "date", "day_no", "minutes", "kind", "item_id", "topic",
                    "tier", "directive", "task", "method"]


def method_text(s, it, plan):
    """The instruction for teacher-math (always English): what to do in this session."""
    kind = s["kind"]
    if it:
        what = it["exercise_type"]
        stmt = it["proof_statement"] or it["exercise_type"]
        lvl = f"level {it['current']}" + (f" (effective {it['current_eff']:g})"
                                          if it["current_eff"] != it["current"] else "")
    else:
        what = stmt = s.get("topic", "") or "the studied topics"
        lvl = ""
    studied = sorted({x["topic"] for x in plan["items"] if x.get("first_day")
                      and x["first_day"] <= s.get("_date", "9999")} - ({it["topic"]} if it else set()))
    others = ", ".join(studied[:4]) or "earlier topics"
    errs = {e["error_id"]: e for e in plan.get("errors", [])}
    by_id = {x["item_id"]: x for x in plan["items"]}
    m = {
        "learn": f"First contact with: {what} ({lvl}). Worked example asking before each step, "
                 "then the student solves a similar one alone.",
        "practice": f"Faded practice on: {what} ({lvl}). One or two problems with hints, then "
                    "independent ones at exam level; name each exact mistake.",
        "interleave": f"Interleave: {what} mixed with {others}; do not say which method applies; "
                      "the student names the method and the reason before solving.",
        "polish": f"Polish: timed exam-level exercises on {what}, written and justified as on "
                  "the exam, graded with the exam's criteria.",
        "proof_understand": f"Proof to understand: {stmt}. Statement and hypotheses, key idea, "
                            "3-6 step skeleton; the student restates the skeleton without notes.",
        "proof_recall": f"Proof from memory: {stmt}. Blank page; grade key steps, hypotheses used "
                        "and logical gaps.",
        "proof_polish": f"Proof against the clock: {stmt}, full rigor, graded as on the exam.",
        "review": f"Spaced review of {what}: one exercise from memory, no notes, then check it.",
        "proof_review": f"Spaced review of the proof: {stmt}. State it with hypotheses, then write "
                        "it from memory.",
        "light": f"Light: one solved example of {what}, then one exercise (recognise it on the exam).",
        "final": f"Final check on {what}: one quick exercise. No new material.",
        "final_proof": f"Final recall of the proof: {stmt}. Statement, then proof or skeleton.",
        "exam": f"Generate mode with directive {s['directive']}; the student takes it timed and "
                "without notes.",
        "exam_review": f"Grade mode for {s['directive']} if it is not graded yet, then go over every "
                       "mistake with the student.",
        "technique": f"MC/TF technique on {others}: elimination, plugging values, counterexamples "
                     "(e.g. partial derivatives exist but not differentiable), sanity checks.",
        "drill": f"Timed MC/TF set on {others} at exam pace; then review every wrong option: why "
                 "it tempts and which mistake it comes from.",
        "buffer": "Buffer: run a missed session the student picks, otherwise timed extra practice "
                  "on tier 1 items (as polish).",
    }
    if s.get("skim"):
        names = [by_id[x]["exercise_type"] for x in s["skim"] if x in by_id]
        return (f"Grouped light review of {s.get('topic', '')} (little time, lower-probability "
                f"items): for each of {'; '.join(names)}: show one solved example in two minutes "
                "and have the student name the method and its first step. No practice set.")
    if kind == "weak_points":
        parts = []
        for eid in s.get("errors", []):
            e = errs.get(eid, {})
            desc = " — ".join(x for x in [e.get("subskill", ""), e.get("error_type", "")] if x)
            cause = e.get("cause", "")
            parts.append(f"Open error {eid} ({'cause: ' + cause if cause else 'cause unknown'}) "
                         f"on {e.get('topic', '') or what}: {desc}. Remedy: {REMEDY.get(cause, REMEDY[''])}.")
        return " ".join(parts) or f"Redo recently failed exercises on {what}."
    return m.get(kind, f"Run as the closest kind to {kind}.")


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
                                   mode=T["modes"].get(dirs.get(s["directive"], {}).get("mode", ""), ""))
            if s["kind"] == "weak_points":
                text = text.format(errors=", ".join(s.get("errors", [])))
            s["_date"] = day["date"]
            rows.append({"session_id": s.get("session_id", ""), "date": day["date"], "day_no": n,
                         "minutes": s["minutes"], "kind": s["kind"], "item_id": s["item_id"],
                         "topic": it["topic"] if it else s.get("topic", ""),
                         "tier": it["plan_tier"] if it else "",
                         "directive": s["directive"], "task": text,
                         "method": method_text(s, it, plan)})
            s.pop("_date", None)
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
    if args.goal and args.goal not in GOAL_TARGETS:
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
    plan_dir = os.path.join(args.out, slug_of(meta, adir))
    log_path = args.session_log or os.path.join(plan_dir, "session_log.csv")
    log_rows = load_session_log(log_path)
    errors = build_errors(items, graded, log_rows, read_csv(os.path.join(plan_dir, "errors.csv")))
    recent = {str(e.get("id", "?")) for e in graded[:HISTORY_WINDOW]}
    counts, gaps = error_penalties(items, errors, recent)
    need = args.need_score
    if need is not None and not (0 <= need <= 100):
        raise PlanError("--need-score is a percentage of the exam's points, 0-100")
    goal = args.goal or (goal_for_need(items, profile, need) if need is not None else "good")
    if goal not in GOAL_TARGETS:
        raise PlanError(f"--goal must be one of {', '.join(GOAL_TARGETS)}")
    plan_items(items, profile, counts, goal, gaps)
    mc = {"auto": None, "yes": True, "no": False}[args.mc]
    review_pending = pending_review(args.history, log_rows)
    plan = build_plan(items, meta, blueprint, avail, exam_minutes=args.exam_minutes,
                      review_minutes=args.review_minutes, n_exams=args.exams,
                      diagnostic=args.diagnostic, next_directive=next_n,
                      analysis_dir=rel(adir).replace(os.sep, "/") if adir else "",
                      evaluation=meta.get("evaluation", ""), errors=errors, mc_exam=mc,
                      review_pending=review_pending)
    plan["warnings"] = pwarn + plan["warnings"]
    for it in items:   # the level the allocated minutes can plausibly buy (rough)
        it["reach"] = min(max(it["target"], it["current_eff"]),
                          it["current_eff"] + it.get("minutes", 0) / NEED_PER_LEVEL)
    score_now = expected_score(items, "current_eff")
    for it in items:   # a target below the current level doesn't unlearn anything
        it["target_eff"] = max(it["target"], it["current_eff"])
    score_target = expected_score(items, "target_eff")
    score_plan = expected_score(items, "reach")
    if need is not None:
        if score_target < need + NEED_MARGIN:
            plan["warnings"].append(
                f"score needed {need:g}%: even reaching every target gives a rough expected "
                f"{score_target:.0f}%, too close to (or under) what you need; raise the goal "
                "(--goal top), raise targets of tier 1-2 items, or add study time")
        elif score_plan >= need + NEED_MARGIN:
            # the targets are a ceiling, not the requirement: drop the tier 1 "tight" alarm
            tight = [w for w in plan["warnings"] if w.startswith("tight plan")]
            if tight:
                plan["warnings"] = [w for w in plan["warnings"] if not w.startswith("tight plan")]
                plan["warnings"].append(
                    f"not every target will be reached in this time, but the plan reaches a "
                    f"rough {score_plan:.0f}%, enough for the {need:g}% you need")
        if score_target >= need + NEED_MARGIN and score_plan < need + NEED_MARGIN \
                and score_now < need + NEED_MARGIN:
            missing = hours_to_score(items, min(100.0, need + NEED_MARGIN)) or 0.0
            plan["warnings"].append(
                f"score needed {need:g}%: with the time available the plan reaches a rough "
                f"{score_plan:.0f}% (targets would give {score_target:.0f}%); the time is the "
                f"bottleneck: reaching {min(100.0, need + NEED_MARGIN):g}% needs roughly "
                f"{missing:.0f} more hours of study; add study hours, or focus on tier 1 and "
                "accept the risk")
        if score_now >= need + NEED_MARGIN:
            plan["warnings"].append(
                f"at your current levels the rough expected score (~{score_now:.0f}%) already "
                f"clears the {need:g}% you need: the plan keeps maintenance and timed practice")
    if log_rows:
        done = {r.get("session_id") for r in log_rows}
        plan["log_summary"] = {"rows": len(log_rows),
                               "fail": sum(r.get("outcome") == "fail" for r in log_rows),
                               "partial": sum(r.get("outcome") == "partial" for r in log_rows)}
        del done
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
           "exam_date": exam_date.isoformat(), "start": start.isoformat(), "goal": goal,
           "need": need, "score_now": score_now, "score_target": score_target,
           "score_plan": score_plan,
           "last_exam": ({"id": graded[0].get("directive") or graded[0].get("id"),
                          "score": graded[0].get("score")}
                         if graded and graded[0].get("score") is not None else None),
           "predictions": rel(args.predictions).replace(os.sep, "/"),
           "hedged_plan": hedged_plan, "meta_warnings": list(meta.get("warnings", []) or [])}
    os.makedirs(plan_dir, exist_ok=True)
    stem = os.path.join(plan_dir, f"plan_{start.isoformat()}")
    rows = schedule_rows(plan, args.lang)
    with open(stem + ".md", "w", encoding="utf-8") as f:
        f.write(render_markdown(plan, ctx, args.lang))
    write_csv(stem + "_schedule.csv", rows, SCHEDULE_COLUMNS)
    write_csv(os.path.join(plan_dir, "errors.csv"), errors, ERROR_COLUMNS)
    item_keys = ["rank", "item_id", "unit", "topic", "exercise_type", "is_proof", "tier",
                 "plan_tier", "hedged", "confidence", "p_final", "p_plan", "expected_points",
                 "ep_plan", "current", "current_eff", "level_source", "mistakes", "target",
                 "gap", "weight", "scheduled", "minutes", "skim", "first_day", "core_done_day"]
    doc = {
        "meta": {"plan_schema_version": "1.0", "predictions_schema_version":
                 meta.get("schema_version", ""), "course": ctx["course"],
                 "evaluation": ctx["evaluation"], "exam_date": ctx["exam_date"],
                 "start": ctx["start"], "goal": goal, "need_score": need,
                 "expected_score_now": round(score_now, 1),
                 "expected_score_target": round(score_target, 1),
                 "expected_score_plan": round(score_plan, 1),
                 "last_exam": ctx["last_exam"], "review_pending": review_pending and
                 {"directive": review_pending[0], "exam_id": review_pending[1]},
                 "lang": args.lang,
                 "generated_on": _date.today().isoformat(), "predictions": ctx["predictions"],
                 "profile": args.profile, "history": args.history,
                 "session_log": log_path if log_rows else "",
                 "open_errors": sum(e.get("status") != "closed" for e in errors),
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
          f"{os.path.basename(stem)}.json, errors.csv")
    print(f"  goal {goal}" + (f" (from --need-score {need:g}%)" if need is not None and not args.goal else "")
          + f"; rough expected score now ~{score_now:.0f}%, with this plan ~{score_plan:.0f}%, "
          f"at targets ~{score_target:.0f}%; "
          f"open errors: {sum(e.get('status') != 'closed' for e in errors)}")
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
    b.add_argument("--goal", default="", help="pass | good | top (default: good, or derived "
                   "from --need-score)")
    b.add_argument("--need-score", type=float, default=None,
                   help="percentage of this exam's points the student needs (0-100); picks the "
                        "lowest goal that clears it with a margin, and warns if it doesn't fit")
    b.add_argument("--session-log", default="",
                   help="teacher-math's session_log.csv (default: <out>/<course_eval>/session_log.csv)")
    b.add_argument("--mc", default="auto", choices=["auto", "yes", "no"],
                   help="schedule MC/TF technique and drills (auto: if the blueprint has MC/TF sections)")
    b.add_argument("--exam-minutes", type=int, default=120, help="practice exam duration")
    b.add_argument("--review-minutes", type=int, default=None,
                   help="time to go over a graded practice exam (default: 40%% of --exam-minutes, "
                        "at least 45)")
    b.add_argument("--exams", type=int, default=None, help="force the number of practice exams")
    b.add_argument("--diagnostic", action="store_true",
                   help="start with a diagnostic exam (levels unknown)")
    b.add_argument("--lang", default="en", help="language of the plan text: en | es")
    b.add_argument("--out", default="output/plans",
                   help="plans folder; files go to <out>/<course_eval>/plan_<start>.*")
    args = ap.parse_args(argv)
    try:
        return {"profile-template": cmd_profile_template, "build": cmd_build}[args.cmd](args)
    except PlanError as e:
        print("ERROR:", e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
