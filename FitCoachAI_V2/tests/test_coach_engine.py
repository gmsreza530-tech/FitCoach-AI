import unittest

from fitcoach.coach_engine import analyze_training_safety, classify_rir, progression_guidance


class CoachEngineTests(unittest.TestCase):
    def test_shoulder_pain_blocks_loaded_upper_body_patterns(self):
        result = analyze_training_safety(
            limitations="خیر",
            training_history="زیر سینه دمبل | یادداشت: سرشونم درد میومد",
            current_pain_status="current",
            current_pain_details="درد فعلی شانه",
        )
        self.assertEqual(result["region"], "shoulder")
        self.assertTrue({"horizontal_push", "vertical_push", "horizontal_pull", "vertical_pull"}.issubset(set(result["blocked_patterns"])))
        self.assertFalse(result["needs_clarification"])

    def test_unspecified_pain_requires_clarification(self):
        result = analyze_training_safety(training_history="یادداشت: موقع تمرین درد داشتم")
        self.assertTrue(result["needs_clarification"])

    def test_no_pain_does_not_trigger_safety_hold(self):
        result = analyze_training_safety(training_history="یادداشت: بدون درد")
        self.assertFalse(result["pain_signal"])

    def test_rir_outside_standard_range_is_not_usable(self):
        result = classify_rir(10)
        self.assertFalse(result["usable"])
        self.assertIn("۰ تا ۵", result["reason"])

    def test_invalid_rir_is_flagged_in_real_history(self):
        result = analyze_training_safety(
            training_history="تمرین ثبت‌شده: پرس | RIR: 10.0 | یادداشت: بدون درد"
        )
        self.assertTrue(any("خارج از بازه معتبر" in item for item in result["data_quality_warnings"]))

    def test_real_workout_line_produces_hold_decision_for_invalid_rir(self):
        result = analyze_training_safety(
            training_history="- 2026-11-22T17:37:10+00:00: زیر سینه دمبل | ست: 4 | تکرار: 12.12.10.10 | وزنه: 20.0 کیلوگرم | RIR: 10.0 | یادداشت: سرشونم درد میومد"
        )
        self.assertTrue(result["progression_decisions"])
        self.assertEqual(result["progression_decisions"][0]["decision"], "stop_and_review")
        self.assertIsNone(result["region"])
        self.assertTrue(result["needs_clarification"])



    def test_valid_rir_does_not_auto_increase_load(self):
        result = progression_guidance("پرس سینه", 20, "۱۲،۱۲،۱۰", 2)
        self.assertEqual(result["decision"], "observe")

    def test_pain_prevents_progression(self):
        result = progression_guidance("پرس", 20, "۱۰", 2, "سرشانه درد داشت")
        self.assertEqual(result["decision"], "stop_and_review")


    def test_double_progression_requires_two_successful_comparable_sessions(self):
        from fitcoach.coach_engine import evaluate_double_progression
        prescription = {"sets": 2, "reps": "۸ تا ۱۲"}
        sessions = [
            {"sets": [{"reps": 12, "weight": 40, "rir": 2}, {"reps": 12, "weight": 40, "rir": 2}], "notes": ""},
            {"sets": [{"reps": 12, "weight": 40, "rir": 3}, {"reps": 12, "weight": 40, "rir": 2}], "notes": ""},
        ]
        result = evaluate_double_progression("پرس سینه", prescription, sessions)
        self.assertEqual(result["decision"], "eligible_for_coach_review")
        self.assertEqual(result["current_load"], 40)
        self.assertIn("خودکار تغییر نمی‌کند", result["rationale"])

    def test_double_progression_rejects_single_session_or_low_reps(self):
        from fitcoach.coach_engine import evaluate_double_progression
        prescription = {"sets": 2, "reps": "۸ تا ۱۲"}
        one = [{"sets": [{"reps": 12, "weight": 40, "rir": 2}] * 2}]
        self.assertEqual(evaluate_double_progression("پرس", prescription, one)["decision"], "observe")
        two = one * 2
        two[0] = {"sets": [{"reps": 11, "weight": 40, "rir": 2}] * 2}
        self.assertEqual(evaluate_double_progression("پرس", prescription, two)["decision"], "observe")

    def test_double_progression_holds_when_rir_missing_or_loads_differ(self):
        from fitcoach.coach_engine import evaluate_double_progression
        prescription = {"sets": 2, "reps": "۸ تا ۱۲"}
        good = {"sets": [{"reps": 12, "weight": 40, "rir": 2}] * 2}
        missing = {"sets": [{"reps": 12, "weight": 40, "rir": None}] * 2}
        self.assertEqual(evaluate_double_progression("پرس", prescription, [good, missing])["decision"], "hold")
        mixed = {"sets": [{"reps": 12, "weight": 40, "rir": 2}, {"reps": 12, "weight": 42, "rir": 2}]}
        self.assertEqual(evaluate_double_progression("پرس", prescription, [good, mixed])["decision"], "hold")

    def test_double_progression_stops_on_pain_and_rejects_amrap(self):
        from fitcoach.coach_engine import evaluate_double_progression
        good = {"sets": [{"reps": 12, "weight": 40, "rir": 2}] * 2}
        pain = {"sets": [{"reps": 12, "weight": 40, "rir": 2}] * 2, "notes": "شانه درد داشت"}
        self.assertEqual(evaluate_double_progression("پرس", {"sets": 2, "reps": "۸ تا ۱۲"}, [good, pain])["decision"], "stop_and_review")
        self.assertEqual(evaluate_double_progression("پرس", {"sets": 2, "reps": "AMRAP"}, [good, good])["decision"], "hold")


    def test_double_progression_rejects_mismatched_prescription_snapshots(self):
        from fitcoach.coach_engine import evaluate_double_progression
        prescription = {"sets": 2, "reps": "۸ تا ۱۲"}
        good = {
            "prescription": {"sets": 2, "reps": "۸ تا ۱۲"},
            "sets": [{"reps": 12, "weight": 40, "rir": 2}] * 2,
        }
        changed = {
            "prescription": {"sets": 3, "reps": "۸ تا ۱۲"},
            "sets": [{"reps": 12, "weight": 40, "rir": 2}] * 2,
        }
        self.assertEqual(
            evaluate_double_progression("پرس", prescription, [good, changed])["decision"],
            "hold",
        )



    def test_progression_feedback_never_promises_automatic_load_increase(self):
        from fitcoach.coach_engine import format_progression_feedback
        result = format_progression_feedback({
            "decision": "eligible_for_coach_review",
            "rationale": "دو جلسه موفق ثبت شده است.",
        })
        self.assertIn("مجوز افزایش خودکار وزنه نیست", result)

    def test_progression_feedback_distinguishes_pain_review(self):
        from fitcoach.coach_engine import format_progression_feedback
        result = format_progression_feedback({
            "decision": "stop_and_review",
            "rationale": "گزارش درد ثبت شده است.",
        })
        self.assertIn("توقف پیشرفت", result)
        self.assertIn("درد", result)



if __name__ == "__main__":
    unittest.main()
