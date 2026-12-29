import unittest

from fitcoach.program_formatter import WorkoutFormatError, format_workout_plan, parse_workout_plan, validate_workout_plan


def make_plan(push_pattern="horizontal_push", push_focus="Push"):
    return {
        "title": "برنامه آزمایشی",
        "goal": "افزایش قدرت",
        "adaptation_notes": ["برای این تست سابقه تمرینی قابل مقایسه‌ای ارائه نشده است؛ بار تمرین حدس زده نمی‌شود."],
        "weekly_schedule": [
            {
                "day": "روز اول",
                "focus": push_focus,
                "exercises": [
                    {
                        "name": "پرس سینه",
                        "movement_pattern": push_pattern,
                        "muscle_groups": ["chest", "triceps"],
                        "primary_muscle": "chest",
                        "skill_level": "beginner",
                        "sets": 3,
                        "reps": "۸ تا ۱۲",
                        "rest": "۹۰ ثانیه",
                        "rir": 2,
                        "note": "کنترل حرکت",
                    },
                    {
                        "name": "پرس سرشانه دمبل",
                        "movement_pattern": "vertical_push",
                        "muscle_groups": ["shoulders", "triceps"],
                        "primary_muscle": "shoulders",
                        "skill_level": "beginner",
                        "sets": 2,
                        "reps": "۸ تا ۱۲",
                        "rest": "۹۰ ثانیه",
                        "rir": 2,
                        "note": "دامنه کنترل‌شده",
                    },
                    {
                        "name": "فلای سینه دستگاه",
                        "movement_pattern": "isolation",
                        "muscle_groups": ["chest"],
                        "primary_muscle": "chest",
                        "skill_level": "beginner",
                        "sets": 2,
                        "reps": "۱۰ تا ۱۵",
                        "rest": "۶۰ ثانیه",
                        "rir": 2,
                        "note": "بدون تاب‌دادن",
                    },
                    {
                        "name": "پشت بازو سیم‌کش",
                        "movement_pattern": "isolation",
                        "muscle_groups": ["triceps"],
                        "primary_muscle": "triceps",
                        "skill_level": "beginner",
                        "sets": 2,
                        "reps": "۱۰ تا ۱۵",
                        "rest": "۶۰ ثانیه",
                        "rir": 2,
                        "note": "آرنج ثابت",
                    },
                ],
            }
        ],
    }


class WorkoutQualityTests(unittest.TestCase):
    def test_parse_workout_plan_extracts_json_from_fenced_provider_output(self):
        payload = chr(96) * 3 + 'json\n{"title":"Test","weekly_schedule":[]}\n' + chr(96) * 3
        self.assertEqual(parse_workout_plan(payload)["title"], "Test")

    def test_valid_plan_formats(self):
        profile = {"name": "آزمایش", "experience": "مبتدی", "days": "۱", "limitations": "خیر", "medication": "خیر"}
        text = format_workout_plan(make_plan(), profile)
        self.assertIn("برنامه تمرینی FitCoach AI", text)

    def test_push_day_rejects_pull_pattern(self):
        with self.assertRaises(WorkoutFormatError):
            validate_workout_plan(make_plan(push_pattern="vertical_pull"))

    def test_profile_day_count_must_match(self):
        with self.assertRaises(WorkoutFormatError):
            validate_workout_plan(make_plan(), {"days": "۴"})

    def test_beginner_rejects_weighted_pullup(self):
        plan = make_plan()
        ex = plan["weekly_schedule"][0]["exercises"][0]
        ex.update({"name": "بارفیکس با وزنه", "movement_pattern": "vertical_pull", "muscle_groups": ["back"], "primary_muscle": "back", "skill_level": "advanced"})
        with self.assertRaises(WorkoutFormatError):
            validate_workout_plan(plan, {"experience": "مبتدی"})

    def test_regular_four_day_session_rejects_one_exercise(self):
        plan = make_plan()
        profile = {"days": "۴", "experience": "متوسط"}
        plan["weekly_schedule"] = [dict(plan["weekly_schedule"][0]) for _ in range(4)]
        plan["weekly_schedule"][0]["exercises"] = plan["weekly_schedule"][0]["exercises"][:1]
        with self.assertRaisesRegex(WorkoutFormatError, "بین 4 تا ۱۰ حرکت"):
            validate_workout_plan(plan, profile)

    def test_regular_four_day_plan_requires_major_muscle_coverage(self):
        plan = make_plan()
        profile = {"days": "۴", "experience": "متوسط"}
        plan["weekly_schedule"] = [dict(plan["weekly_schedule"][0]) for _ in range(4)]
        for index, day in enumerate(plan["weekly_schedule"], start=1):
            day["day"] = f"روز {index}"
        with self.assertRaisesRegex(WorkoutFormatError, "پوشش هفتگی عضلات اصلی ناقص"):
            validate_workout_plan(plan, profile)

    def test_health_flags_require_review(self):
        warnings = validate_workout_plan(make_plan(), {"limitations": "آسیب زانو"})
        self.assertTrue(any("محدودیت پزشکی" in item for item in warnings))

    def test_limitation_alone_does_not_bypass_session_quality_gate(self):
        plan = make_plan()
        plan["weekly_schedule"][0]["exercises"] = plan["weekly_schedule"][0]["exercises"][:1]
        with self.assertRaisesRegex(WorkoutFormatError, "بین 3 تا ۱۰ حرکت"):
            validate_workout_plan(plan, {"limitations": "زانو درد"})

    def test_blocked_pattern_is_hard_rejected(self):
        profile = {"safety_context": {"blocked_patterns": ["horizontal_push"]}}
        with self.assertRaisesRegex(WorkoutFormatError, "الگوی حرکتی ممنوع"):
            validate_workout_plan(make_plan(), profile)

    def test_safety_flag_requires_coach_review(self):
        profile = {"safety_context": {"requires_coach_review": True}}
        warnings = validate_workout_plan(make_plan(), profile)
        self.assertTrue(any("بازبینی مربی" in item for item in warnings))

    def test_exercise_name_is_standardized(self):
        plan = make_plan()
        plan["weekly_schedule"][0]["exercises"][0]["name"] = "پرس دمبل زیر سینه"
        result = format_workout_plan(plan)
        self.assertIn("پرس زیرسینه دمبل", result)


    def test_weekly_volume_counts_primary_muscle_only(self):
        plan = make_plan()
        exercises = plan["weekly_schedule"][0]["exercises"]
        for exercise in exercises:
            exercise["sets"] = 5
            exercise["primary_muscle"] = "chest"
            if "chest" not in exercise["muscle_groups"]:
                exercise["muscle_groups"].append("chest")
        exercises.append({
            "name": "پرس سینه دستگاه",
            "movement_pattern": "horizontal_push",
            "muscle_groups": ["chest", "triceps"],
            "primary_muscle": "chest",
            "skill_level": "beginner",
            "sets": 5,
            "reps": "۸ تا ۱۲",
            "rest": 90,
            "rir": 2,
            "note": "کنترل حرکت",
        })

        warnings = validate_workout_plan(plan)
        volume_warnings = [item for item in warnings if "حجم هفتگی مستقیم" in item]
        self.assertTrue(volume_warnings)
        self.assertIn("chest: 25 ست مستقیم", volume_warnings[0])
        self.assertNotIn("triceps: 25", volume_warnings[0])

    def test_primary_muscle_must_belong_to_exercise_muscles(self):
        plan = make_plan()
        plan["weekly_schedule"][0]["exercises"][0]["primary_muscle"] = "back"
        with self.assertRaisesRegex(WorkoutFormatError, "عضله اصلی"):
            validate_workout_plan(plan)


    def test_hypertrophy_goal_reports_low_fractional_weekly_volume(self):
        plan = make_plan()
        plan["goal"] = "افزایش حجم"
        warnings = validate_workout_plan(plan, {"goal": "افزایش حجم"})
        volume_warnings = [item for item in warnings if "مرجع عمومی حدود ۱۰ ست" in item]
        self.assertTrue(volume_warnings)
        # Chest: 3 direct press sets + 2 direct fly sets = 5 fractional sets.
        self.assertIn("chest: 5 ست کسری", volume_warnings[0])
        # Triceps receive 0.5 credit for secondary involvement plus direct sets.
        self.assertIn("triceps: 4.5 ست کسری", volume_warnings[0])

    def test_strength_goal_does_not_apply_hypertrophy_volume_reference(self):
        warnings = validate_workout_plan(make_plan(), {"goal": "افزایش قدرت"})
        self.assertFalse(any("مرجع عمومی حدود ۱۰ ست" in item for item in warnings))

    def test_high_per_session_fractional_volume_is_a_warning_not_a_hard_failure(self):
        plan = make_plan()
        plan["goal"] = "افزایش حجم"
        exercises = plan["weekly_schedule"][0]["exercises"]
        exercises[0]["sets"] = 6
        exercises[2]["sets"] = 6
        exercises.append({
            "name": "پرس سینه دستگاه دست جمع",
            "movement_pattern": "horizontal_push",
            "muscle_groups": ["chest", "triceps"],
            "primary_muscle": "chest",
            "skill_level": "beginner",
            "sets": 6,
            "reps": "۸ تا ۱۲",
            "rest": 120,
            "rir": 2,
            "note": "کنترل حرکت",
        })
        warnings = validate_workout_plan(plan, {"goal": "افزایش حجم"})
        session_warnings = [item for item in warnings if "حجم یک‌جلسه‌ای" in item]
        self.assertTrue(session_warnings)
        self.assertIn("chest: 18 ست کسری", session_warnings[0])


    def test_short_rest_on_multi_joint_exercises_requires_review(self):
        plan = make_plan()
        exercises = plan["weekly_schedule"][0]["exercises"]
        exercises[0]["rest"] = 60
        exercises[1]["rest"] = 75
        # Shorter rests on isolation exercises are not caught by this rule.
        exercises[2]["rest"] = 60
        warnings = validate_workout_plan(plan)
        rest_warnings = [item for item in warnings if "استراحت کمتر از ۹۰ ثانیه" in item]
        self.assertEqual(len(rest_warnings), 1)
        self.assertIn("پرس سینه (60 ثانیه)", rest_warnings[0])
        self.assertIn("پرس سرشانه دمبل (75 ثانیه)", rest_warnings[0])
        self.assertNotIn("فلای سینه دستگاه", rest_warnings[0])

    def test_ninety_second_multi_joint_rest_does_not_trigger_short_rest_warning(self):
        warnings = validate_workout_plan(make_plan())
        self.assertFalse(any("استراحت کمتر از ۹۰ ثانیه" in item for item in warnings))

    def test_calendar_weekdays_must_match_athlete_profile(self):
        plan = make_plan()
        plan["weekly_schedule"][0]["weekday"] = "شنبه"
        profile = {"days": 1, "training_weekdays": ["saturday"]}
        self.assertIsInstance(validate_workout_plan(plan, profile), list)
        with self.assertRaisesRegex(WorkoutFormatError, "مطابقت ندارند"):
            validate_workout_plan(plan, {"days": 1, "training_weekdays": ["monday"]})

    def test_adjacent_calendar_sessions_with_muscle_overlap_warn_coach(self):
        from copy import deepcopy
        plan = make_plan()
        first = plan["weekly_schedule"][0]
        first["weekday"] = "شنبه"
        second = deepcopy(first)
        second["day"] = "روز دوم"
        second["weekday"] = "یکشنبه"
        plan["weekly_schedule"] = [first, second]
        warnings = validate_workout_plan(
            plan, {"days": 2, "training_weekdays": ["saturday", "sunday"]}
        )
        recovery_warnings = [item for item in warnings if "دو روز تقویمی متوالی" in item]
        self.assertTrue(recovery_warnings)
        self.assertTrue(any("chest" in item for item in recovery_warnings))

    def test_legacy_profile_does_not_infer_calendar_recovery(self):
        warnings = validate_workout_plan(make_plan(), {"days": 1})
        self.assertFalse(any("تقویمی" in item for item in warnings))



    def test_repairs_common_missing_comma_in_model_json(self):
        from fitcoach.program_formatter import _extract_json
        malformed = '{"title":"Plan" "goal":"Hypertrophy","weekly_schedule":[]}'
        repaired = _extract_json(malformed)
        self.assertEqual(repaired["title"], "Plan")
        self.assertEqual(repaired["goal"], "Hypertrophy")

    def test_repaired_json_still_passes_strict_workout_validation(self):
        malformed = (
            '{"title":"Plan" "goal":"Hypertrophy",'
            '"adaptation_notes":["No usable history"],"weekly_schedule":[]}'
        )
        with self.assertRaisesRegex(WorkoutFormatError, "تعداد روزهای برنامه"):
            validate_workout_plan(malformed)



if __name__ == "__main__":
    unittest.main()
