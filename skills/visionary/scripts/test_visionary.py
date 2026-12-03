"""Tests for visionary.py on synthetic exams with planted patterns.

Run:  python3 skills/visionary/scripts/test_visionary.py
"""

import csv
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import visionary as V  # noqa: E402

YEARS = list(range(2017, 2025))   # 8 first-midterm sittings


def plan_for(year):
    """Which items appear in the P1 of `year` (planted patterns)."""
    items = [("LIM_EPS", "limits", "Limits", "Prove a limit with epsilon-delta", 1, 25),
             ("CONT_PIECE", "continuity", "Continuity", "Continuity of a piecewise function", 0, 20)]
    if year == 2019:
        items = items[:1]
    if year % 2 == 1:
        items.append(("ROT_A", "limits", "Limits", "L'Hopital indeterminate form", 0, 20))
    else:
        items.append(("ROT_B", "limits", "Limits", "Notable limits sin x / x", 0, 20))
    if year <= 2020:
        items.append(("FADING", "continuity", "Continuity", "Bolzano: existence of a root", 0, 15))
    if year == 2018:
        items.append(("RARE", "continuity", "Continuity", "Uniform continuity on an interval", 0, 15))
    if year in (2017, 2019, 2021, 2022, 2024):
        items.append(("SERIES", "series", "Series", "Convergence test for a series", 0, 20))
    if year >= 2023:
        items.append(("NEWTOPIC", "derivatives", "Derivatives", "Derivative by definition", 0, 20))
    return items


def write_fixture(d):
    bank = os.path.join(d, "exam_bank.csv")
    with open(bank, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["sitting_id", "date", "evaluation", "setter", "source_type", "source_url",
                    "section", "q_no", "points", "unit", "topic", "item_id", "exercise_type",
                    "is_proof", "proof_statement", "difficulty", "repeat_of", "partial", "text"])
        for y in YEARS:
            for q, (iid, topic, unit, etype, proof, pts) in enumerate(plan_for(y), 1):
                w.writerow([f"{y}-P1", f"{y}-05", "P1", "Prof X", "same_course", "", "", q, pts,
                            unit, topic, iid, etype, proof,
                            "lim (2x+1) = 3 as x->1" if proof else "", 2, "", "",
                            f"{etype} ({y})"])
    signals = os.path.join(d, "course_signals.csv")
    with open(signals, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["item_id", "unit", "topic", "exercise_type", "is_proof", "proof_statement",
                    "in_theory", "practice_count", "teacher_statement", "expected_level",
                    "level_reason"])
        w.writerow(["LIM_EPS", "Limits", "limits", "Prove a limit with epsilon-delta", 1, "", 1, 3,
                    "none", "core", "asked every year, practice sheet 2"])
        w.writerow(["DEDEKIND", "Real numbers", "reals", "Construct R with Dedekind cuts", 1,
                    "R is complete", 1, 0, "none", "out_of_level", "only sketched in notes"])
        w.writerow(["DIFF_CONT", "Derivatives", "derivatives", "Prove differentiable implies continuous",
                    1, "f differentiable at a => continuous at a", 1, 1, "none", "expected", ""])
        w.writerow(["CUT", "Continuity", "continuity", "Discontinuity classification", 0, "", 0, 2,
                    "out", "expected", ""])
    scope = os.path.join(d, "syllabus_scope.csv")
    with open(scope, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["topic", "unit", "in_scope_upcoming", "added_in", "removed_in"])
        w.writerow(["limits", "Limits", "yes", "", ""])
        w.writerow(["continuity", "Continuity", "yes", "", ""])
        w.writerow(["derivatives", "Derivatives", "yes", "2023-01", ""])
        w.writerow(["series", "Series", "no", "", ""])
        w.writerow(["reals", "Real numbers", "yes", "", ""])
    return bank, signals, scope


def read_rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return {r["item_id"]: r for r in csv.DictReader(f)}


class VisionaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = cls.tmp.name
        cls.bank, cls.signals, cls.scope = write_fixture(cls.dir)
        cls.out = os.path.join(cls.dir, "out")
        common = ["--bank", cls.bank, "--signals", cls.signals, "--scope", cls.scope,
                  "--evaluation", "P1", "--out", cls.out, "--exam-date", "2025-05-10"]
        assert V.main(["validate"] + common) == 0
        assert V.main(["backtest"] + common) == 0
        assert V.main(["predict"] + common + ["--lang", "en"]) == 0
        cls.rows = read_rows(os.path.join(cls.out, "predictions.csv"))
        with open(os.path.join(cls.out, "predictions.json"), encoding="utf-8") as f:
            cls.meta = json.load(f)["meta"]
        with open(os.path.join(cls.out, "backtest.json"), encoding="utf-8") as f:
            cls.bt = json.load(f)
        cls.data = V.Data(V.read_csv(cls.bank), V.read_csv(cls.signals), V.read_csv(cls.scope),
                          {"P1": 1.0})

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def p(self, iid):
        return float(self.rows[iid]["p_final"])

    def test_fixed_item_is_high_and_ranked_first(self):
        self.assertGreater(self.p("LIM_EPS"), 0.75)
        self.assertEqual(self.rows["LIM_EPS"]["signal"], "fixed")
        self.assertEqual(self.rows["LIM_EPS"]["tier"], "tier1")
        self.assertIn(self.rows["LIM_EPS"]["rank"], {"1", "2"})

    def test_rotation_predicts_the_absent_member(self):
        # 2024 had ROT_B, so 2025 should favour ROT_A
        self.assertGreater(self.p("ROT_A"), self.p("ROT_B"))
        self.assertEqual(self.rows["ROT_A"]["signal"], "rotating")

    def test_rotation_without_markov_is_symmetric_ish(self):
        train = self.data.ordered_sittings()
        params = dict(V.DEFAULTS, lambda_markov=0.0, constraint=False, gamma=1.0)
        res, _ = V.predict_items(self.data, train, ["ROT_A", "ROT_B"], params)
        self.assertAlmostEqual(res["ROT_A"]["p_final"], res["ROT_B"]["p_final"], delta=0.02)

    def test_fading_and_rare_are_low_but_not_zero(self):
        for iid in ("FADING", "RARE"):
            self.assertGreater(self.p(iid), 0.0)
            self.assertLess(self.p(iid), 0.35)
        self.assertEqual(self.rows["FADING"]["signal"], "fading")

    def test_out_of_scope_topic_is_excluded(self):
        self.assertNotIn("SERIES", self.rows)
        self.assertIn("SERIES", self.meta["excluded_out_of_scope"])

    def test_out_of_level_proof_is_capped(self):
        self.assertLessEqual(self.p("DEDEKIND"), V.OUT_OF_LEVEL_CAP + 1e-9)
        self.assertIn("above the course level", self.rows["DEDEKIND"]["rationale"])

    def test_teacher_out_overrides(self):
        self.assertAlmostEqual(self.p("CUT"), V.TEACHER_OUT_P)

    def test_never_asked_expected_proof_gets_course_boost(self):
        p_diff = self.p("DIFF_CONT")
        self.assertGreater(p_diff, 0.05)
        self.assertGreater(p_diff, self.p("DEDEKIND"))

    def test_new_topic_has_wider_interval_than_fixed_item(self):
        def width(iid):
            return float(self.rows[iid]["ci80_high"]) - float(self.rows[iid]["ci80_low"])
        self.assertEqual(int(self.rows["NEWTOPIC"]["eligible_sittings"]), 2)
        self.assertGreater(width("NEWTOPIC"), width("LIM_EPS"))
        for r in self.rows.values():
            self.assertLessEqual(float(r["ci80_low"]), float(r["p_final"]) + 1e-9)
            self.assertGreaterEqual(float(r["ci80_high"]), float(r["p_final"]) - 1e-9)

    def test_exam_size_constraint(self):
        c = self.meta["exam_size_constraint"]
        if abs(c["logit_shift"]) < V.DEFAULTS["max_shift"] - 1e-6:
            free_sum = sum(float(r["p_final"]) for r in self.rows.values()
                           if r["teacher_statement"] not in ("in", "out")
                           and r["expected_level"] != "out_of_level")
            capped = sum(float(r["p_final"]) for r in self.rows.values()
                         if r["expected_level"] == "out_of_level")
            # out_of_level items are capped after the shift, so allow that slack
            self.assertAlmostEqual(free_sum + capped, c["expected_items"], delta=0.3)

    def test_rationale_matches_counts(self):
        r = self.rows["CONT_PIECE"]
        self.assertEqual(r["appearances"], "7")
        self.assertEqual(r["eligible_sittings"], "8")
        self.assertIn("7 of 8", r["rationale"])
        self.assertIn("2024-P1", r["last_seen"])

    def test_backtest_beats_naive_baselines(self):
        self.assertEqual(self.bt["status"], "done")
        self.assertEqual(len(self.bt["holdouts"]), 3)
        s = self.bt["summary"]["blind_default"]
        self.assertLess(s["brier"], s["brier_repeat_last"])
        self.assertLess(s["brier"], s["brier_base_rate"])

    def test_backtest_never_reads_the_future(self):
        sittings = self.data.ordered_sittings()
        test = sittings[-1]
        train = sittings[:-1]
        sc = V.score_holdout(self.data, train, test, dict(V.DEFAULTS))
        self.assertEqual(sc["train_sittings"], 7)

    def test_blueprint_has_one_item_per_slot_and_no_excluded(self):
        with open(os.path.join(self.out, "exam_blueprint.csv"), newline="", encoding="utf-8") as f:
            bp = list(csv.DictReader(f))
        ids = [r["item_id"] for r in bp if r["item_id"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertNotIn("CUT", ids)
        self.assertNotIn("SERIES", ids)
        self.assertIn("LIM_EPS", ids)

    def test_blueprint_keeps_the_most_probable_items(self):
        with open(os.path.join(self.out, "exam_blueprint.csv"), newline="", encoding="utf-8") as f:
            bp = list(csv.DictReader(f))
        ids = {r["item_id"] for r in bp if r["item_id"]}
        ranked = sorted((r for r in self.rows.values()
                         if r["teacher_statement"] != "out" and r["is_proof"] != "yes"),
                        key=lambda r: -float(r["p_final"]))
        n_open = sum(1 for r in bp if r["is_proof"] != "yes")
        top = {r["item_id"] for r in ranked[:n_open]}
        self.assertEqual(top - ids, set())     # no likely item left out for a less likely one

    def test_csv_with_unquoted_comma_gives_a_clear_error(self):
        bad = os.path.join(self.dir, "bad.csv")
        with open(bad, "w", encoding="utf-8") as f:
            f.write("a,b\n1,2,3\n")
        with self.assertRaises(SystemExit) as cm:
            V.read_csv(bad)
        self.assertIn("double quotes", str(cm.exception))

    def test_few_sittings_skips_backtest(self):
        d = V.Data(V.read_csv(self.bank), [], [], {"P1": 1.0})
        for sid in list(d.sittings)[:-3]:
            del d.sittings[sid]
        bt = V.run_backtest(d, dict(V.DEFAULTS))
        self.assertEqual(bt["status"], "skipped")

    def test_secondary_sittings(self):
        """A short recuperatorio / other-institution exam must not count absences of units it
        did not cover, must not define the exam size, and must never be a backtest hold-out."""
        rows = V.read_csv(self.bank)
        extra = [
            {**rows[0], "sitting_id": "2024-R1", "date": "2024-07", "evaluation": "R1",
             "item_id": "LIM_EPS", "topic": "limits", "unit": "Limits", "q_no": "1", "points": "50"},
            {**rows[0], "sitting_id": "2024-OTHER", "date": "2024-06", "evaluation": "P1",
             "source_type": "other_institution", "item_id": "LIM_EPS", "topic": "limits",
             "unit": "Limits", "q_no": "1", "points": "100"},
        ]
        d = V.Data(rows + extra, [], V.read_csv(self.scope), {"P1": 1.0, "R1": 0.7})
        train = d.ordered_sittings()
        self.assertEqual(len(train), 10)
        self.assertEqual(len(d.primary_sittings()), 8)
        params = dict(V.DEFAULTS, constraint=False)
        base, _ = V.predict_items(V.Data(rows, [], V.read_csv(self.scope), {"P1": 1.0}),
                                  self.data.ordered_sittings(), ["CONT_PIECE"], params)
        res, info = V.predict_items(d, train, ["CONT_PIECE", "LIM_EPS"], params)
        # CONT_PIECE's unit (Continuity) was not covered by the two secondary sittings
        self.assertAlmostEqual(res["CONT_PIECE"]["n"], base["CONT_PIECE"]["n"], places=6)
        self.assertEqual(len(res["CONT_PIECE"]["seq"]), 8)
        # exam size comes from primary sittings only (4-5 items, not pulled down by 1-item exams)
        self.assertGreater(V.expected_item_count(d, train, params, ""), 4.0)
        bt = V.run_backtest(d, dict(V.DEFAULTS))
        for h in bt["holdouts"]:
            self.assertTrue(h.endswith("-P1"), h)

    def test_spanish_rationale(self):
        out = os.path.join(self.dir, "out_es")
        V.main(["predict", "--bank", self.bank, "--signals", self.signals, "--scope", self.scope,
                "--evaluation", "P1", "--out", out, "--lang", "es", "--exam-date", "2025-05-10"])
        rows = read_rows(os.path.join(out, "predictions.csv"))
        self.assertIn("Apareció en 7 de 8", rows["CONT_PIECE"]["rationale"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
