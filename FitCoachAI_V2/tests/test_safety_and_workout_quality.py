"""Regression tests for pain-state separation and workout quality gates."""
import unittest

from fitcoach.coach_engine import analyze_training_safety
from fitcoach.pain_followup import normalize_pain_choice
from fitcoach.program_formatter import (
    WorkoutFormatError,
    _canonical_exercise_name,
    validate_workout_plan,
)


class PainChoiceTests(unittest.TestCase):
    def test_natural_persian_pain_answers_are_normalized(self):
        self.assertEqual(normalize_pain_choice("درد ندارم"), "no")
        self.assertEqual(normalize_pain_choice("هنوز درد دارم"), "yes")


class TrainingSafetyTests(unittest.TestCase):
    def test_historical_workout_pain_requires_current_status_clarification(self):
        safety = analyze_training_safety(
            limitations="خیر",
            medication="خیر",
            training_history="- 2026-11-22: زیر سینه دمبل | یادداشت: سرشونم درد میومد",
        )
        self.assertTrue(safety["historical_pain_signal"])
        self.assertTrue(safety["needs_clarification"])
        self.assertFalse(safety["active_pain"])
        self.assertEqual(safety["blocked_patterns"], [])

    def test_resolved_historical_pain_does_not_block_patterns_or_erase_history(self):
        safety = analyze_training_safety(
            limitations="خیر",
            medication="خیر",
            training_history="- 2026-11-22: پرس زیرسینه | یادداشت: درد شانه",
            current_pain_status="resolved",
        )
        self.assertTrue(safety["historical_pain_signal"])
        self.assertFalse(safety["pain_signal"])
        self.assertFalse(safety["needs_clarification"])
        self.assertEqual(safety["blocked_patterns"], [])

    def test_current_shoulder_pain_blocks_related_patterns(self):
        safety = analyze_training_safety(
            limitations="خیر",
            medication="خیر",
            training_history="",
            current_pain_status="current",
            current_pain_details="درد فعلی شانه راست هنگام پرس",
        )
        self.assertTrue(safety["active_pain"])
        self.assertFalse(safety["needs_clarification"])
        self.assertEqual(
            set(safety["blocked_patterns"]),
            {"horizontal_push", "vertical_push", "horizontal_pull", "vertical_pull"},
        )

    def test_profile_limitations_remain_active_after_no_current_pain_answer(self):
        safety = analyze_training_safety(
            limitations="محدودیت پزشکی: درد مزمن شانه و محدودیت دامنه حرکت",
            medication="خیر",
            training_history="",
            current_pain_status="resolved",
        )
        self.assertTrue(safety["active_pain"])
        self.assertIn("horizontal_push", safety["blocked_patterns"])


class WorkoutQualityTests(unittest.TestCase):
    def test_decline_dumbbell_press_is_not_renamed_as_incline_press(self):
        self.assertEqual(
            _canonical_exercise_name("پرس دمبل زیر سینه"),
            "پرس زیرسینه دمبل",
        )

    def test_leg_extension_is_not_mislabeled_as_leg_press(self):
        self.assertEqual(
            _canonical_exercise_name("پرس پا (Leg Extension)"),
            "جلوپا دستگاه (Leg Extension)",
        )

    def test_coach_review_allows_reduced_session_without_filler(self):
        payload = {
            "adaptation_notes": ["نیازمند بازبینی مربی"],
            "weekly_schedule": [{
                "day": "روز اول",
                "focus": "پایین تنه",
                "exercises": [{
                    "name": "اسکوات",
                    "movement_pattern": "squat",
                    "muscle_groups": ["quadriceps", "glutes"],
                    "primary_muscle": "quadriceps",
                    "skill_level": "beginner",
                    "sets": 2,
                    "reps": "۸ تا ۱۰",
                    "rest": 120,
                    "rir": 3,
                    "note": "دامنه کنترل‌شده",
                }],
            }],
        }
        profile = {
            "days": 1,
            "safety_context": {"requires_coach_review": True},
        }
        warnings = validate_workout_plan(payload, profile)
        self.assertTrue(any("بازبینی" in warning for warning in warnings))


if __name__ == "__main__":
    unittest.main()
