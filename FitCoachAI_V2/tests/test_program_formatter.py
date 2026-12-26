"""Unit tests for the deterministic workout formatter."""
import unittest

from fitcoach.program_formatter import format_workout_plan, WorkoutFormatError


VALID = {
    "title": "برنامه افزایش قدرت",
    "goal": "قدرت",
    "warmup": "۵ تا ۱۰ دقیقه فعالیت سبک",
    "weekly_schedule": [
        {
            "day": "روز اول",
            "focus": "پایین تنه",
            "exercises": [
                {
                    "name": "اسکوات",
                    "movement_pattern": "squat",
                    "muscle_groups": ["quadriceps", "glutes"],
                    "primary_muscle": "quadriceps",
                    "skill_level": "beginner",
                    "sets": "۳",
                    "reps": "۸ تا ۱۰",
                    "rest": "۱۲۰ ثانیه",
                    "rir": "۲",
                    "note": "دامنه کنترل‌شده",
                },
                {
                    "name": "پرس پا دستگاه",
                    "movement_pattern": "squat",
                    "muscle_groups": ["quadriceps", "glutes"],
                    "primary_muscle": "quadriceps",
                    "skill_level": "beginner",
                    "sets": "۲",
                    "reps": "۱۰ تا ۱۲",
                    "rest": "۹۰ ثانیه",
                    "rir": "۲",
                    "note": "کنترل دامنه",
                },
                {
                    "name": "پشت پا دستگاه",
                    "movement_pattern": "isolation",
                    "muscle_groups": ["hamstrings"],
                    "primary_muscle": "hamstrings",
                    "skill_level": "beginner",
                    "sets": "۲",
                    "reps": "۱۰ تا ۱۵",
                    "rest": "۶۰ ثانیه",
                    "rir": "۲",
                    "note": "حرکت آرام",
                },
            ],
        }
    ],
    "cooldown": "راه رفتن آرام",
    "general_notes": ["افزایش وزنه تدریجی باشد"],
    "adaptation_notes": ["در داده‌های آزمایشی سابقه قابل مقایسه‌ای ثبت نشده است؛ شدت شروع محافظه‌کارانه انتخاب شود."],
    "medical_cautions": [],
}


class WorkoutFormatterTests(unittest.TestCase):
    def test_renders_stable_persian_sections(self):
        result = format_workout_plan(VALID, {"name": "آزمون", "goal": "قدرت"})
        self.assertIn("🏋️‍♂️ برنامه تمرینی FitCoach AI", result)
        self.assertIn("📅 روز اول | پایین تنه", result)
        self.assertIn("ست: ۳  |  تکرار: ۸ تا ۱۰", result)
        self.assertIn("استراحت: ۱۲۰ ثانیه  |  RIR: ۲", result)
        self.assertIn("آزمون", result)

    def test_renders_declared_calendar_weekday(self):
        from copy import deepcopy
        payload = deepcopy(VALID)
        payload["weekly_schedule"][0]["weekday"] = "شنبه"
        result = format_workout_plan(
            payload,
            {"name": "آزمون", "goal": "قدرت", "days": 1, "training_weekdays": ["saturday"]},
        )
        self.assertIn("📅 روز اول | پایین تنه | شنبه", result)

    def test_reps_parser_rejects_malformed_text_and_accepts_explicit_forms(self):
        from copy import deepcopy
        from fitcoach.program_formatter import validate_workout_plan
        for invalid in ("AMRAP بعد از ۱۲ تکرار", "۸foo۱۲", "۸/۱۲", "۱۲ تا ۸"):
            with self.subTest(reps=invalid):
                payload = deepcopy(VALID)
                payload["weekly_schedule"][0]["exercises"][0]["reps"] = invalid
                with self.assertRaises(WorkoutFormatError):
                    validate_workout_plan(payload)
        for valid in ("۸", "۸ تا ۱۲", "8-12 reps", "AMRAP", "تا ناتوانی"):
            with self.subTest(reps=valid):
                payload = deepcopy(VALID)
                payload["weekly_schedule"][0]["exercises"][0]["reps"] = valid
                self.assertIsInstance(validate_workout_plan(payload), list)

    def test_requires_primary_muscle_for_direct_volume_accounting(self):
        from copy import deepcopy
        from fitcoach.program_formatter import validate_workout_plan
        payload = deepcopy(VALID)
        payload["weekly_schedule"][0]["exercises"][0].pop("primary_muscle", None)
        with self.assertRaisesRegex(WorkoutFormatError, "عضله اصلی"):
            validate_workout_plan(payload)

    def test_normalizes_common_anatomical_muscle_aliases(self):
        from copy import deepcopy
        from fitcoach.program_formatter import validate_workout_plan
        payload = deepcopy(VALID)
        exercise = payload["weekly_schedule"][0]["exercises"][0]
        exercise["name"] = "هایپر‌اکستنشِن (Hyperextensions)"
        exercise["movement_pattern"] = "hinge"
        exercise["muscle_groups"] = ["lower back"]
        exercise["primary_muscle"] = "lower back"
        validate_workout_plan(payload)
        self.assertEqual(exercise["muscle_groups"], ["back"])
        self.assertEqual(exercise["primary_muscle"], "back")

    def test_rejects_primary_muscle_outside_exercise_muscles(self):
        from copy import deepcopy
        from fitcoach.program_formatter import validate_workout_plan
        payload = deepcopy(VALID)
        payload["weekly_schedule"][0]["exercises"][0]["primary_muscle"] = "back"
        with self.assertRaisesRegex(WorkoutFormatError, "عضله اصلی"):
            validate_workout_plan(payload)

    def test_rejects_duplicate_day_names(self):
        from copy import deepcopy
        from fitcoach.program_formatter import validate_workout_plan
        payload = deepcopy(VALID)
        payload["weekly_schedule"] = [deepcopy(VALID["weekly_schedule"][0]), deepcopy(VALID["weekly_schedule"][0])]
        with self.assertRaisesRegex(WorkoutFormatError, "تکراری"):
            validate_workout_plan(payload, {"days": 2})

    def test_rejects_missing_exercise_fields(self):
        broken = dict(VALID)
        broken["weekly_schedule"] = [{
            "day": "روز اول",
            "exercises": [{"name": "اسکوات", "sets": "۳", "reps": "۱۰"}],
        }]
        with self.assertRaises(WorkoutFormatError):
            format_workout_plan(broken)

    def test_rejects_invalid_day_count(self):
        with self.assertRaises(WorkoutFormatError):
            format_workout_plan({"weekly_schedule": []})

    def test_accepts_json_fenced_response(self):
        import json
        result = format_workout_plan("```json\\n" + json.dumps(VALID, ensure_ascii=False) + "\\n```")
        self.assertIn("برنامه تمرینی FitCoach AI", result)

    def test_json_parse_failure_logs_safe_diagnostics_without_payload(self):
        import logging
        from fitcoach.program_formatter import _extract_json
        private_marker = "PRIVATE_ATHLETE_NOTE_123"
        with self.assertLogs("fitcoach.program_formatter", level="WARNING") as captured:
            with self.assertRaisesRegex(WorkoutFormatError, "قابل خواندن نیست"):
                _extract_json('{"title": "' + private_marker + '",}')
        joined = "\\n".join(captured.output)
        self.assertIn("json_decode_error", joined)
        self.assertIn("line=", joined)
        self.assertNotIn(private_marker, joined)

    def test_json_parse_failure_without_object_is_classified(self):
        from fitcoach.program_formatter import _extract_json
        with self.assertLogs("fitcoach.program_formatter", level="WARNING") as captured:
            with self.assertRaisesRegex(WorkoutFormatError, "پیدا نشد"):
                _extract_json("مدل به جای JSON متن معمولی برگرداند")
        self.assertIn("object_not_found", "\\n".join(captured.output))


    def test_rejects_session_count_mismatch_with_profile(self):
        two_sessions = dict(VALID)
        two_sessions["weekly_schedule"] = [VALID["weekly_schedule"][0], VALID["weekly_schedule"][0]]
        with self.assertRaisesRegex(WorkoutFormatError, "با پروفایل ورزشکار"):
            format_workout_plan(two_sessions, {"days": 4})


    def test_blocks_plan_when_pain_region_is_unknown(self):
        from fitcoach.program_formatter import validate_workout_plan
        profile = {
            "days": 1,
            "safety_context": {
                "pain_signal": True,
                "needs_clarification": True,
                "requires_coach_review": True,
            },
        }
        with self.assertRaisesRegex(WorkoutFormatError, "محل درد"):
            validate_workout_plan(VALID, profile)

    def test_rejects_blocked_movement_pattern(self):
        from fitcoach.program_formatter import validate_workout_plan
        profile = {
            "days": 1,
            "safety_context": {"blocked_patterns": ["squat"]},
        }
        with self.assertRaisesRegex(WorkoutFormatError, "ممنوع"):
            validate_workout_plan(VALID, profile)


    def test_rejects_multiple_blocked_patterns(self):
        from fitcoach.program_formatter import validate_workout_plan
        profile = {
            "days": 1,
            "safety_context": {"blocked_patterns": ["squat", "hinge"]},
        }
        with self.assertRaisesRegex(WorkoutFormatError, "ممنوع"):
            validate_workout_plan(VALID, profile)


    def test_rejects_non_scalar_sets_rest_and_rir(self):
        from copy import deepcopy
        from fitcoach.program_formatter import validate_workout_plan
        for field, value in (("sets", "3-4"), ("rest", "90-120"), ("rir", "1-2")):
            with self.subTest(field=field):
                payload = deepcopy(VALID)
                payload["weekly_schedule"][0]["exercises"][0][field] = value
                with self.assertRaises(WorkoutFormatError):
                    validate_workout_plan(payload)

    def test_rejects_missing_rir(self):
        from copy import deepcopy
        from fitcoach.program_formatter import validate_workout_plan
        payload = deepcopy(VALID)
        payload["weekly_schedule"][0]["exercises"][0].pop("rir")
        with self.assertRaisesRegex(WorkoutFormatError, "RIR"):
            validate_workout_plan(payload)

    def test_rejects_invalid_rep_range(self):
        from copy import deepcopy
        from fitcoach.program_formatter import validate_workout_plan
        payload = deepcopy(VALID)
        payload["weekly_schedule"][0]["exercises"][0]["reps"] = "۱۲ تا ۸"
        with self.assertRaisesRegex(WorkoutFormatError, "معکوس"):
            validate_workout_plan(payload)

    def test_accepts_timed_or_amrap_rep_prescriptions(self):
        from copy import deepcopy
        from fitcoach.program_formatter import validate_workout_plan
        payload = deepcopy(VALID)
        payload["weekly_schedule"][0]["exercises"][0]["reps"] = "AMRAP"
        self.assertIsInstance(validate_workout_plan(payload), list)

    def test_medical_review_can_use_reduced_session_without_filler(self):
        from copy import deepcopy
        from fitcoach.program_formatter import validate_workout_plan
        payload = deepcopy(VALID)
        payload["weekly_schedule"][0]["exercises"] = payload["weekly_schedule"][0]["exercises"][:1]
        profile = {"days": 1, "safety_context": {"requires_coach_review": True}}
        warnings = validate_workout_plan(payload, profile)
        self.assertTrue(any("بازبینی" in warning for warning in warnings))

    def test_rejects_excessive_daily_working_sets(self):
        from copy import deepcopy
        from fitcoach.program_formatter import validate_workout_plan
        payload = deepcopy(VALID)
        payload["weekly_schedule"][0]["exercises"] = []
        for index in range(7):
            payload["weekly_schedule"][0]["exercises"].append({
                "name": f"حرکت {index + 1}", "movement_pattern": "isolation",
                "muscle_groups": ["calves"], "primary_muscle": "calves", "skill_level": "beginner",
                "sets": 6, "reps": "10", "rest": 60, "rir": 2, "note": ""
            })
        with self.assertRaisesRegex(WorkoutFormatError, "بیش‌ازحد بالاست"):
            validate_workout_plan(payload, {"days": 1, "safety_context": {"requires_coach_review": True}})

if __name__ == "__main__":
    unittest.main()
