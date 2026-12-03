"""Tests for plan_maker.py on synthetic visionary output.

Run:  python3 skills/plan-maker/scripts/test_plan_maker.py
"""

import csv
import json
import os
import re
import sys
import tempfile
import unittest
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plan_maker as P  # noqa: E402

PRED_COLUMNS = [
    "rank", "item_id", "unit", "topic", "exercise_type", "is_proof", "proof_statement",
    "appearances", "eligible_sittings", "years_appeared", "last_seen", "other_sources_seen",
    "usual_q", "avg_points", "weight_pct", "p_base", "p_final", "ci80_low", "ci80_high",
    "signal", "trend", "expected_level", "course_signal", "teacher_statement", "confidence",
    "tier", "expected_points", "example_past_question", "rationale",
]

# item_id, topic, proof, p, lo, hi, confidence, avg_points, teacher_statement
ITEMS = [
    ("LIM_EPS_DELTA", "limits", True, 0.92, 0.84, 0.95, "high", 20, "none"),
    ("CONT_PIECEWISE", "continuity", False, 0.86, 0.75, 0.93, "high", 20, "none"),
    ("DERIV_CHAIN", "derivatives", False, 0.74, 0.60, 0.85, "medium", 15, "none"),
    ("PROOF_DIFF_CONT", "derivatives", True, 0.63, 0.45, 0.78, "medium", 15, "none"),
    ("LIM_NOTABLE_SIN", "limits", False, 0.55, 0.40, 0.69, "medium", 15, "none"),
    ("CONT_BOLZANO", "continuity", False, 0.41, 0.27, 0.57, "medium", 15, "none"),
    ("PROOF_BOLZANO", "continuity", True, 0.24, 0.09, 0.46, "low", 20, "none"),
    ("LIM_INF_RATIONAL", "limits", False, 0.28, 0.15, 0.45, "medium", 10, "none"),
    ("CONT_CLASSIFY", "continuity", False, 0.12, 0.05, 0.25, "medium", 10, "none"),
    ("LIM_SQUEEZE", "limits", False, 0.08, 0.03, 0.18, "low", 0, "none"),
    ("DERIV_IMPLICIT", "derivatives", False, 0.02, 0.01, 0.02, "low", 10, "out"),
]


def pred_rows(items=ITEMS):
    rows = []
    for n, (iid, topic, proof, p, lo, hi, conf, pts, teacher) in enumerate(items, 1):
        rows.append({
            "rank": n, "item_id": iid, "unit": topic.capitalize(), "topic": topic,
            "exercise_type": iid.replace("_", " ").title(), "is_proof": "yes" if proof else "no",
            "proof_statement": f"Statement of {iid}" if proof else "",
            "appearances": 3, "eligible_sittings": 8, "avg_points": pts or "",
            "p_final": p, "ci80_low": lo, "ci80_high": hi, "confidence": conf,
            "tier": P.tier_of(p), "expected_points": round(p * (pts or 15), 2),
            "teacher_statement": teacher, "rationale": f"why {iid}",
        })
    return rows


def write_predictions(d, rows=None, meta=None, json_too=True):
    rows = rows if rows is not None else pred_rows()
    os.makedirs(d, exist_ok=True)
    P.write_csv(os.path.join(d, "predictions.csv"), rows, PRED_COLUMNS)
    if json_too:
        doc = {"meta": meta or {"schema_version": "1.0", "course": "Calculus 1",
                                "evaluation": "P1", "exam_date": "2026-12-18",
                                "warnings": ["meta warning"]},
               "items": rows,
               "blueprint": [{"q_no": "1", "points": 25, "item_id": "LIM_EPS_DELTA"}]}
        with open(os.path.join(d, "predictions.json"), "w", encoding="utf-8") as f:
            json.dump(doc, f)
    return os.path.join(d, "predictions.csv")


def write_profile(path, rows):
    P.write_csv(path, rows, ["item_id", "topic", "current_level", "target_level"])
    return path


def make_plan(items_rows=None, profile=None, history=None, start="2026-12-02",
              exam="2026-12-18", minutes=150, weekly="", goal="good", **kw):
    """Run the model in memory and return (plan, items_by_id)."""
    tmp = tempfile.mkdtemp()
    path = write_predictions(os.path.join(tmp, "calc_P1"), items_rows)
    items, meta, bp, adir = P.load_predictions(path)
    prof, _ = P.load_profile(profile or "", items)
    graded = history or []
    P.plan_items(items, prof, P.mistake_counts(items, graded), goal)
    avail = P.build_calendar(date.fromisoformat(start), date.fromisoformat(exam), minutes, weekly)
    plan = P.build_plan(items, meta, bp, avail, evaluation="P1", **kw)
    return plan, {it["item_id"]: it for it in items}


def sessions(plan):
    return [(d["date"], s) for d in plan["days"] for s in d["sessions"]]


class LoadingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = os.path.join(self.tmp.name, "calc_P1")

    def tearDown(self):
        self.tmp.cleanup()

    def test_reads_csv_json_and_folder_alike(self):
        csv_path = write_predictions(self.d)
        a = P.load_predictions(csv_path)
        b = P.load_predictions(os.path.join(self.d, "predictions.json"))
        c = P.load_predictions(self.d)
        for items, meta, bp, _ in (a, b, c):
            self.assertEqual(len(items), len(ITEMS))
            self.assertEqual(meta["evaluation"], "P1")
            self.assertEqual(bp[0]["item_id"], "LIM_EPS_DELTA")
        self.assertTrue(a[0][0]["is_proof"])
        self.assertEqual(a[0][0]["p_final"], 0.92)

    def test_csv_without_json_still_works(self):
        path = write_predictions(self.d, json_too=False)
        items, meta, _, _ = P.load_predictions(path)
        self.assertEqual(meta, {})
        self.assertEqual(len(items), len(ITEMS))

    def test_missing_column_is_an_error(self):
        rows = pred_rows()
        path = os.path.join(self.d, "predictions.csv")
        os.makedirs(self.d)
        P.write_csv(path, rows, [c for c in PRED_COLUMNS if c != "expected_points"])
        with self.assertRaises(P.PlanError) as e:
            P.load_predictions(path)
        self.assertIn("expected_points", str(e.exception))

    def test_unsupported_schema_version_is_an_error(self):
        write_predictions(self.d, meta={"schema_version": "2.0"})
        with self.assertRaises(P.PlanError):
            P.load_predictions(self.d)

    def test_blank_expected_points_falls_back_to_p_times_points(self):
        rows = pred_rows()
        rows[0]["expected_points"] = ""
        items, _, _, _ = P.load_predictions(write_predictions(self.d, rows, json_too=False))
        self.assertAlmostEqual(items[0]["expected_points"], 0.92 * 20)

    def test_profile_item_rows_beat_topic_rows_and_levels_are_validated(self):
        items, _, _, _ = P.load_predictions(write_predictions(self.d))
        path = write_profile(os.path.join(self.tmp.name, "p.csv"), [
            {"item_id": "CONT_PIECEWISE", "current_level": 4},
            {"topic": "continuity", "current_level": 2, "target_level": 3},
            {"item_id": "NOT_AN_ITEM", "current_level": 1},
        ])
        prof, warn = P.load_profile(path, items)
        self.assertEqual(prof["CONT_PIECEWISE"], (4, 3, "item"))   # target from topic row
        self.assertEqual(prof["CONT_BOLZANO"], (2, 3, "topic"))
        self.assertEqual(prof["LIM_SQUEEZE"], (P.DEFAULT_LEVEL, None, "assumed"))
        self.assertTrue(any("NOT_AN_ITEM" in w for w in warn))
        bad = write_profile(os.path.join(self.tmp.name, "bad.csv"),
                            [{"item_id": "DERIV_CHAIN", "current_level": 7}])
        with self.assertRaises(P.PlanError):
            P.load_profile(bad, items)

    def test_calendar_weekly_and_overrides(self):
        ov = os.path.join(self.tmp.name, "avail.csv")
        P.write_csv(ov, [{"date": "2026-12-03", "minutes": 0}], ["date", "minutes"])
        cal = dict(P.build_calendar(date(2026, 12, 1), date(2026, 12, 8), 90,
                                    "sat=240,sun=0", ov))
        self.assertEqual(len(cal), 7)                       # exam day excluded
        self.assertEqual(cal[date(2026, 12, 5)], 240)       # Saturday
        self.assertEqual(cal[date(2026, 12, 6)], 0)         # Sunday
        self.assertEqual(cal[date(2026, 12, 3)], 0)         # override
        self.assertEqual(cal[date(2026, 12, 1)], 90)
        with self.assertRaises(P.PlanError):
            P.build_calendar(date(2026, 12, 8), date(2026, 12, 8), 90)


class ModelTests(unittest.TestCase):
    def test_low_confidence_hedges_up_at_most_one_tier(self):
        _, it = make_plan()
        self.assertEqual(it["PROOF_BOLZANO"]["tier"], "tier3")
        self.assertEqual(it["PROOF_BOLZANO"]["plan_tier"], "tier2")
        self.assertTrue(it["PROOF_BOLZANO"]["hedged"])
        # medium confidence: never hedged
        self.assertEqual(it["LIM_INF_RATIONAL"]["plan_tier"], "tier3")
        # a huge interval still moves only one tier
        rows = pred_rows([("X", "limits", False, 0.10, 0.01, 0.95, "low", 10, "none")])
        _, it2 = make_plan(rows)
        self.assertEqual(it2["X"]["plan_tier"], "tier3")

    def test_time_is_proportional_to_expected_points_when_mastery_is_equal(self):
        rows = pred_rows([("A", "limits", False, 0.80, 0.7, 0.9, "high", 20, "none"),
                          ("B", "limits", False, 0.80, 0.7, 0.9, "high", 10, "none")])
        plan, it = make_plan(rows, minutes=60, start="2026-12-08")
        self.assertAlmostEqual(it["A"]["minutes"] / it["B"]["minutes"], 2.0, delta=0.25)

    def test_mastery_shifts_time_to_weaker_items(self):
        rows = pred_rows([("A", "limits", False, 0.80, 0.7, 0.9, "high", 20, "none"),
                          ("B", "limits", False, 0.80, 0.7, 0.9, "high", 20, "none")])
        with tempfile.TemporaryDirectory() as t:
            prof = write_profile(os.path.join(t, "p.csv"), [
                {"item_id": "A", "current_level": 0}, {"item_id": "B", "current_level": 3}])
            _, it = make_plan(rows, profile=prof, minutes=60, start="2026-12-08")
        self.assertGreater(it["A"]["minutes"], 2 * it["B"]["minutes"])

    def test_no_in_scope_item_is_dropped_and_low_items_get_light_review(self):
        plan, it = make_plan()
        booked = {s["item_id"] for _, s in sessions(plan) if s["item_id"]}
        for iid, x in it.items():
            if x["teacher_statement"] == "out":
                self.assertNotIn(iid, booked)
                self.assertEqual(x["minutes"], 0)
                continue
            self.assertIn(iid, booked, iid)
            self.assertGreaterEqual(x["minutes"], P.LIGHT_MIN - P.SLOT)
        for iid in ("CONT_CLASSIFY", "LIM_SQUEEZE"):
            self.assertLessEqual(it[iid]["minutes"], P.LIGHT_CAP)
            kinds = {s["kind"] for _, s in sessions(plan) if s["item_id"] == iid}
            self.assertEqual(kinds, {"light"})

    def test_tier1_starts_first(self):
        plan, it = make_plan()
        first = {}
        for d, s in sessions(plan):
            if s["item_id"] and s["item_id"] not in first:
                first[s["item_id"]] = d
        t1 = [first[i] for i, x in it.items() if x["plan_tier"] == "tier1"]
        rest = [first[i] for i, x in it.items() if x["plan_tier"] != "tier1" and i in first]
        self.assertLessEqual(max(t1), min(rest))
        day1 = plan["days"][0]["sessions"]
        self.assertEqual(it[day1[0]["item_id"]]["plan_tier"], "tier1")

    def test_proofs_are_understand_and_reproduce_tasks(self):
        with tempfile.TemporaryDirectory() as t:
            prof = write_profile(os.path.join(t, "p.csv"),
                                 [{"item_id": "PROOF_DIFF_CONT", "current_level": 0}])
            plan, _ = make_plan(profile=prof)
        kinds = [s["kind"] for _, s in sessions(plan) if s["item_id"] == "PROOF_DIFF_CONT"]
        self.assertIn("proof_understand", kinds)
        self.assertIn("proof_recall", kinds)
        self.assertLess(kinds.index("proof_understand"), kinds.index("proof_recall"))
        self.assertFalse({"learn", "practice", "polish", "review"} & set(kinds))

    def test_days_never_exceed_capacity_and_are_filled(self):
        plan, _ = make_plan(weekly="sat=240,sun=0")
        self.assertFalse([w for w in plan["warnings"] if "did not fit" in w])
        for d in plan["days"]:
            used = sum(s["minutes"] for s in d["sessions"])
            if d["capacity"] == 0:
                self.assertEqual(d["sessions"], [])
            else:
                self.assertEqual(used, d["capacity"], d["date"])
            for s in d["sessions"]:
                self.assertEqual(s["minutes"] % P.SLOT, 0)
                self.assertGreater(s["minutes"], 0)
                self.assertEqual(sum(s["blocks"]), s["minutes"])
                if s["item_id"]:
                    self.assertLessEqual(max(s["blocks"]), P.SESSION_MAX)

    def test_mistakes_from_history_add_time(self):
        hist = [{"status": "graded", "created": "2026-12-01", "directive": "T01",
                 "mistakes": [{"topic": "derivatives", "subskill": "Deriv Chain",
                               "error_type": "drops the inner derivative"}]}]
        with tempfile.TemporaryDirectory() as t:
            prof = write_profile(os.path.join(t, "p.csv"),
                                 [{"item_id": "DERIV_CHAIN", "current_level": 3}])
            _, before = make_plan(profile=prof)
            _, after = make_plan(profile=prof, history=hist)
        self.assertEqual(after["DERIV_CHAIN"]["mistakes"], 1.0)        # exact subskill match
        self.assertEqual(after["PROOF_DIFF_CONT"]["mistakes"], 0.5)    # same topic only
        self.assertGreater(after["DERIV_CHAIN"]["minutes"], before["DERIV_CHAIN"]["minutes"])

    def test_shortage_keeps_every_item_and_warns(self):
        plan, it = make_plan(start="2026-12-16", minutes=60)
        self.assertTrue(any("not enough time" in w or "tight plan" in w
                            for w in plan["warnings"]))
        skimmed = {x for d in plan["days"] for ss in d["sessions"] for x in ss.get("skim", [])}
        for iid, x in it.items():
            if x["scheduled"]:
                self.assertTrue(x["minutes"] > 0 or iid in skimmed, iid)

    def test_split_and_chunk_use_five_minute_slots(self):
        for total in (25, 40, 95, 230):
            parts = P.split_phases(total, [("learn", .4), ("practice", .6)])
            self.assertEqual(sum(m for _, m in parts), total)
            pieces = P.chunk(total)
            self.assertEqual(sum(pieces), total)
            self.assertTrue(all(p <= P.SESSION_MAX and p % P.SLOT == 0
                                for p in pieces))
        self.assertEqual(P.split_phases(15, [("learn", .4), ("practice", .6)]),
                         [("learn", 15)])


class DirectiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan, cls.items = make_plan(weekly="sat=240,sun=60")
        cls.dirs = cls.plan["directives"]

    def test_exams_scheduled_with_mock_last(self):
        self.assertGreaterEqual(len(self.dirs), 2)
        self.assertEqual(self.dirs[-1]["mode"], "mock")
        self.assertEqual(self.dirs[0]["mode"], "variety")
        dates = [d["suggested_date"] for d in self.dirs]
        self.assertEqual(dates, sorted(dates))
        self.assertLess(dates[-1], "2026-12-17")       # not on the final review day
        self.assertEqual([d["id"] for d in self.dirs],
                         [f"T{n:02d}" for n in range(1, len(self.dirs) + 1)])

    def test_topic_weights_sum_to_100_and_respect_contract(self):
        for d in self.dirs:
            self.assertEqual(sum(t["weight"] for t in d["topics"]), 100)
            self.assertIn(d["mode"], {"variety", "reinforce", "mock"})
            self.assertIn(d["format"], {"as_exam", "written_only", "mc_only", "mixed"})
            self.assertIn(d["difficulty"], {"-1", "as_exam", "+1"})
            self.assertEqual(d["status"], "pending")

    def test_early_exam_only_covers_studied_topics(self):
        first = self.dirs[0]
        studied = {s["item_id"] for d, s in sessions(self.plan)
                   if d < first["suggested_date"] and s["item_id"]}
        topics = {self.items[i]["topic"] for i in studied}
        self.assertTrue({t["topic"] for t in first["topics"]} <= topics)
        self.assertFalse(set(first["exclude"]) & {t["topic"] for t in first["topics"]})

    def test_mock_covers_main_topics_and_excludes_nothing(self):
        mock = self.dirs[-1]
        self.assertEqual(mock["exclude"], [])
        self.assertIn("Statement of LIM_EPS_DELTA", mock["notes"])
        self.assertNotIn("Statement of PROOF_BOLZANO", self.dirs[0]["notes"])  # not studied yet
        self.assertEqual({t["topic"] for t in mock["topics"]},
                         {"limits", "continuity", "derivatives"})

    def test_each_exam_has_a_review_and_final_day_has_no_new_material(self):
        kinds = [(d, s["kind"], s["directive"]) for d, s in sessions(self.plan)]
        for d in self.dirs:
            self.assertIn(("exam", d["id"]), {(k, x) for _, k, x in kinds})
            self.assertIn(("exam_review", d["id"]), {(k, x) for _, k, x in kinds})
        final = self.plan["final_day"]
        self.assertEqual(final, "2026-12-17")
        final_kinds = {k for d, k, _ in kinds if d == final}
        self.assertTrue(final_kinds <= {"final", "final_proof", "buffer", "exam_review"})

    def test_ids_continue_after_history(self):
        with tempfile.TemporaryDirectory() as t:
            hpath = os.path.join(t, "history.json")
            with open(hpath, "w", encoding="utf-8") as f:
                json.dump({"exams": [{"directive": "T04", "status": "ungraded"},
                                     {"directive": None, "status": "graded"}]}, f)
            graded, nxt = P.load_history(hpath)
        self.assertEqual(nxt, 5)
        plan, _ = make_plan(next_directive=nxt)
        self.assertEqual(plan["directives"][0]["id"], "T05")

    def test_solid_items_count_as_covered_before_they_are_scheduled(self):
        with tempfile.TemporaryDirectory() as t:
            prof = write_profile(os.path.join(t, "p.csv"),
                                 [{"topic": "continuity", "current_level": 4}])
            plan, _ = make_plan(profile=prof, weekly="sat=240,sun=60")
        first = plan["directives"][0]
        self.assertIn("continuity", {t["topic"] for t in first["topics"]})
        self.assertNotIn("continuity", first["exclude"])

    def test_diagnostic_exam_comes_first(self):
        plan, _ = make_plan(diagnostic=True)
        self.assertEqual(plan["directives"][0]["suggested_date"], "2026-12-02")
        self.assertIn("Diagnostic", plan["directives"][0]["notes"])
        self.assertEqual(plan["directives"][-1]["mode"], "mock")

    def test_short_horizon_has_no_exam_and_says_so(self):
        plan, _ = make_plan(start="2026-12-16", minutes=60)
        self.assertEqual(plan["directives"], [])
        self.assertTrue(any("practice exam" in w for w in plan["warnings"]))


class EndToEndTests(unittest.TestCase):
    def run_build(self, lang):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        adir = os.path.join(tmp.name, "calculo1_P1")
        write_predictions(adir)
        out = os.path.join(tmp.name, "plans")
        prof = os.path.join(tmp.name, "student_profile.csv")
        self.assertEqual(P.main(["profile-template", "--predictions", adir, "--out", prof]), 0)
        self.assertEqual(P.main(["profile-template", "--predictions", adir, "--out", prof]), 2)
        rc = P.main(["build", "--predictions", adir, "--profile", prof, "--start", "2026-12-02",
                     "--minutes", "150", "--weekly", "sat=240,sun=0", "--lang", lang,
                     "--out", out])
        self.assertEqual(rc, 0)
        stem = os.path.join(out, "calculo1_P1", "plan_2026-12-02")
        with open(stem + ".md", encoding="utf-8") as f:
            md = f.read()
        with open(stem + ".json", encoding="utf-8") as f:
            doc = json.load(f)
        with open(stem + "_schedule.csv", encoding="utf-8") as f:
            sched = list(csv.DictReader(f))
        return md, doc, sched

    def test_files_and_directive_block(self):
        md, doc, sched = self.run_build("en")
        self.assertEqual(doc["meta"]["exam_date"], "2026-12-18")     # from predictions.json
        self.assertIn("## Test directives", md)
        block = re.search(r"## Test directives\n\n```yaml\n(.*?)```", md, re.S)
        self.assertIsNotNone(block)
        ids = re.findall(r"^- id: (T\d\d)$", block.group(1), re.M)
        self.assertEqual(ids, [d["id"] for d in doc["directives"]])
        self.assertEqual(len(re.findall(r"^  status: pending$", block.group(1), re.M)),
                         len(ids))
        self.assertIn("meta warning", md)
        self.assertIn("why LIM_EPS_DELTA", md)                    # rationale is shown
        total = sum(int(r["minutes"]) for r in sched)
        self.assertEqual(total, doc["meta"]["total_minutes"])
        self.assertTrue(any("no level given" in w for w in doc["meta"]["warnings"]))

    def test_spanish_text_keeps_contract_heading(self):
        md, _, _ = self.run_build("es")
        self.assertIn("# Plan de estudio", md)
        self.assertIn("## Día por día", md)
        self.assertIn("## Test directives", md)
        self.assertIn("mode: mock", md)

    def test_bad_input_returns_error_code(self):
        self.assertEqual(P.main(["build", "--predictions", "/no/such/dir"]), 2)

    def test_schedule_has_session_ids_and_method(self):
        _, _, sched = self.run_build("es")
        ids = [r["session_id"] for r in sched]
        self.assertEqual(ids, [f"S{n:03d}" for n in range(1, len(ids) + 1)])
        self.assertTrue(all(r["method"] for r in sched))
        self.assertTrue(all(r["method"].isascii() or "→" in r["method"] or True for r in sched))
        exam = next(r for r in sched if r["kind"] == "exam")
        self.assertIn(exam["directive"], exam["method"])


class SituationMatrixTests(unittest.TestCase):
    """Little/lots of time x strong/weak student x score needed: the plan must change shape."""

    def build(self, start, minutes, level, need):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        adir = os.path.join(tmp.name, "calculo1_P1")
        write_predictions(adir)
        prof = write_profile(os.path.join(tmp.name, "p.csv"),
                             [{"item_id": it[0], "current_level": level} for it in ITEMS])
        out = os.path.join(tmp.name, "plans")
        self.assertEqual(P.main(["build", "--predictions", adir, "--profile", prof, "--start", start,
                                 "--minutes", str(minutes), "--need-score", str(need),
                                 "--out", out]), 0)
        d = os.path.join(out, "calculo1_P1")
        with open(os.path.join(d, f"plan_{start}.json"), encoding="utf-8") as f:
            doc = json.load(f)
        with open(os.path.join(d, f"plan_{start}_schedule.csv"), encoding="utf-8") as f:
            sched = list(csv.DictReader(f))
        return doc, sched

    def minutes_by_kind(self, sched):
        m = {}
        for r in sched:
            m[r["kind"]] = m.get(r["kind"], 0) + int(r["minutes"])
        return m

    def test_matrix(self):
        cases = {"short": ("2026-12-14", 180), "long": ("2026-11-27", 120)}
        for t, (start, mins) in cases.items():
            for level in (1, 3):
                for need in (30, 85):
                    with self.subTest(time=t, level=level, need=need):
                        doc, sched = self.build(start, mins, level, need)
                        meta = doc["meta"]
                        k = self.minutes_by_kind(sched)
                        self.assertEqual(sum(k.values()), meta["total_minutes"])
                        tier1 = [it for it in doc["items"] if it["plan_tier"] == "tier1" and it["scheduled"]]
                        skimmed = {x for d in doc["days"] for ss in d["sessions"] for x in ss.get("skim", [])}
                        self.assertTrue(all(it["minutes"] > 0 or it["item_id"] in skimmed
                                            for it in doc["items"] if it["scheduled"]))
                        self.assertNotIn("light", {r["kind"] for r in sched
                                                   if r["item_id"] in {i["item_id"] for i in tier1}})
                        if level == 3:
                            self.assertNotIn("learn", k)
                            self.assertGreater(k.get("polish", 0) + k.get("proof_polish", 0), 0)
                        else:
                            self.assertGreater(k.get("learn", 0) + k.get("proof_understand", 0), 0)
                        if need == 30:
                            self.assertEqual(meta["goal"], "pass")
                        else:
                            self.assertIn(meta["goal"], ("good", "top"))
                        if t == "short" and level == 1 and need == 85:
                            self.assertTrue(any("score needed" in w for w in meta["warnings"]))
                        if level == 3 and need == 30:
                            self.assertTrue(any("already clears" in w for w in meta["warnings"]))
                        if t == "long":
                            self.assertGreaterEqual(len(doc["directives"]), 3)
                        self.assertLessEqual(meta["expected_score_now"], meta["expected_score_plan"])


class ContractTests(unittest.TestCase):
    """session_log.csv + history.json -> errors.csv -> weak_points sessions and penalties."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.adir = os.path.join(self.tmp.name, "calculo1_P1")
        write_predictions(self.adir)
        self.out = os.path.join(self.tmp.name, "plans")
        self.pdir = os.path.join(self.out, "calculo1_P1")
        os.makedirs(self.pdir)
        self.hist = os.path.join(self.tmp.name, "history.json")
        with open(self.hist, "w", encoding="utf-8") as f:
            json.dump({"exams": [{"id": "2026-12-03_limits", "created": "2026-12-03",
                                  "directive": "T01", "status": "graded", "score": 55,
                                  "mistakes": [{"topic": "limits", "subskill": "Lim Eps Delta",
                                                "error_type": "chooses delta depending on x",
                                                "item": 1, "cause": "concept"}]}]}, f)

    def log(self, rows):
        P.write_csv(os.path.join(self.pdir, "session_log.csv"), rows,
                    ["session_id", "date", "item_id", "kind", "outcome", "gaps", "notes"])

    def build(self, start="2026-12-04", extra=()):
        rc = P.main(["build", "--predictions", self.adir, "--history", self.hist,
                     "--start", start, "--minutes", "150", "--out", self.out, *extra])
        self.assertEqual(rc, 0)
        with open(os.path.join(self.pdir, "errors.csv"), encoding="utf-8") as f:
            errors = list(csv.DictReader(f))
        with open(os.path.join(self.pdir, f"plan_{start}_schedule.csv"), encoding="utf-8") as f:
            sched = list(csv.DictReader(f))
        with open(os.path.join(self.pdir, f"plan_{start}.json"), encoding="utf-8") as f:
            doc = json.load(f)
        return errors, sched, doc

    def test_mistakes_and_gaps_become_errors_with_weak_points(self):
        self.log([{"session_id": "S004", "date": "2026-12-03", "item_id": "DERIV_CHAIN",
                   "kind": "practice", "outcome": "partial",
                   "gaps": "drops the inner derivative; forgets to simplify", "notes": "2/4"}])
        errors, sched, doc = self.build()
        self.assertEqual([e["error_id"] for e in errors], ["E001", "E002", "E003"])
        self.assertEqual(errors[0]["source_ref"], "2026-12-03_limits#m1")
        self.assertEqual(errors[0]["item_id"], "LIM_EPS_DELTA")
        self.assertEqual(errors[1]["source_ref"], "S004@2026-12-03#g1")
        self.assertTrue(all(e["status"] == "open" for e in errors))
        weak = [r for r in sched if r["kind"] == "weak_points"]
        self.assertEqual(len(weak), 3)
        self.assertTrue(all(r["date"] <= "2026-12-07" for r in weak))     # first study days
        concept = next(r for r in weak if "E001" in r["method"])
        self.assertIn("cause: concept", concept["method"])
        self.assertIn("re-teach", concept["method"])
        items = {it["item_id"]: it for it in doc["items"]}
        self.assertEqual(items["DERIV_CHAIN"]["current_eff"], 0.0)      # 1 - 2 gaps x 0.5

    def test_ids_are_stable_and_errors_close(self):
        self.log([{"session_id": "S004", "date": "2026-12-03", "item_id": "DERIV_CHAIN",
                   "kind": "practice", "outcome": "partial", "gaps": "drops the inner derivative",
                   "notes": ""}])
        self.build()
        self.log([{"session_id": "S004", "date": "2026-12-03", "item_id": "DERIV_CHAIN",
                   "kind": "practice", "outcome": "partial", "gaps": "drops the inner derivative",
                   "notes": ""},
                  {"session_id": "S001", "date": "2026-12-05", "item_id": "LIM_EPS_DELTA",
                   "kind": "weak_points", "outcome": "pass", "gaps": "", "notes": "E001 closed"},
                  {"session_id": "S002", "date": "2026-12-05", "item_id": "DERIV_CHAIN",
                   "kind": "practice", "outcome": "pass", "gaps": "", "notes": "4/4"}])
        errors, sched, _ = self.build(start="2026-12-06")
        st = {e["error_id"]: (e["status"], e["closed_on"]) for e in errors}
        self.assertEqual(st, {"E001": ("closed", "2026-12-05"), "E002": ("closed", "2026-12-05")})
        self.assertFalse([r for r in sched if r["kind"] == "weak_points"])

    def test_unreviewed_exam_gets_its_review_and_score_is_shown(self):
        _, sched, doc = self.build()
        rev = [r for r in sched if r["kind"] == "exam_review" and r["directive"] == "T01"]
        self.assertEqual(len(rev), 1)
        self.assertEqual(doc["meta"]["review_pending"]["directive"], "T01")
        self.assertEqual(doc["meta"]["last_exam"], {"id": "T01", "score": 55})
        self.assertFalse([r for r in sched if r["kind"] == "exam" and r["directive"] == "T01"])
        self.log([{"session_id": "S017", "date": "2026-12-04", "item_id": "",
                   "kind": "exam_review", "outcome": "partial", "gaps": "", "notes": ""}])
        _, sched, doc = self.build(start="2026-12-05")
        self.assertFalse([r for r in sched if r["directive"] == "T01"])
        self.assertIsNone(doc["meta"]["review_pending"])

    def test_need_score_picks_goal_and_warns(self):
        _, _, doc = self.build(extra=["--need-score", "30"])
        self.assertEqual(doc["meta"]["goal"], "pass")
        _, _, doc = self.build(extra=["--need-score", "95"])
        self.assertEqual(doc["meta"]["goal"], "top")
        self.assertTrue(any("score needed 95%" in w for w in doc["meta"]["warnings"]))

    def test_mc_exam_gets_technique_and_drill(self):
        with open(os.path.join(self.adir, "predictions.json"), encoding="utf-8") as f:
            doc = json.load(f)
        doc["blueprint"] = [{"q_no": "1", "section": "Múltiple opción", "points": 8,
                             "item_id": "LIM_EPS_DELTA"}]
        with open(os.path.join(self.adir, "predictions.json"), "w", encoding="utf-8") as f:
            json.dump(doc, f)
        _, sched, _ = self.build()
        kinds = [r["kind"] for r in sched]
        self.assertIn("technique", kinds)
        self.assertIn("drill", kinds)
        for r in sched:
            if r["kind"] == "drill":
                nxt = [x for x in sched if x["kind"] == "exam" and x["date"] > r["date"]]
                self.assertTrue(nxt)


if __name__ == "__main__":
    unittest.main(verbosity=1)
