import unittest

from fitcoach.program_formatter import WorkoutFormatError, format_workout_plan, validate_workout_plan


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
        ex.update({"name": "بارفیکس با وزنه", "movement_pattern": "vertical_pull", "muscle_groups": ["back"], "skill_level": "advanced"})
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

    def test_shoulder_pain_rejects_isolation_exercise_for_upper_body(self):
        plan = make_plan(push_pattern="isolation", push_focus="بازو")
        ex = plan["weekly_schedule"][0]["exercises"][0]
        ex.update({"name": "جلو بازو دمبل", "muscle_groups": ["biceps"], "skill_level": "beginner"})
        profile = {"safety_context": {
            "pain_signal": True, "region": "shoulder",
            "blocked_patterns": ["horizontal_push", "vertical_push", "horizontal_pull", "vertical_pull"],
            "requires_coach_review": True,
        }}
        with self.assertRaisesRegex(WorkoutFormatError, "حتی با برچسب ایزوله"):
            validate_workout_plan(plan, profile)

    def test_knee_pain_rejects_leg_isolation_even_if_pattern_isolation(self):
        plan = make_plan(push_pattern="isolation", push_focus="پا")
        ex = plan["weekly_schedule"][0]["exercises"][0]
        ex.update({"name": "جلو پا دستگاه", "muscle_groups": ["quadriceps"], "skill_level": "beginner"})
        profile = {"safety_context": {"pain_signal": True, "region": "knee"}}
        with self.assertRaisesRegex(WorkoutFormatError, "حتی با برچسب ایزوله"):
            validate_workout_plan(plan, profile)

    def test_unknown_pain_region_fails_closed(self):
        plan = make_plan(push_pattern="isolation", push_focus="عمومی")
        profile = {"safety_context": {"pain_signal": True, "region": None}}
        with self.assertRaisesRegex(WorkoutFormatError, "تولید برنامه تا روشن‌شدن وضعیت متوقف شد"):
            validate_workout_plan(plan, profile)

    def test_exercise_name_is_standardized(self):
        plan = make_plan()
        plan["weekly_schedule"][0]["exercises"][0]["name"] = "پرس دمبل زیر سینه"
        result = format_workout_plan(plan)
        self.assertIn("پرس بالا سینه دمبل", result)



if __name__ == "__main__":
    unittest.main()
