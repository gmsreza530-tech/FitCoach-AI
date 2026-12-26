import unittest

from fitcoach.training_schedule import (
    audit_calendar_recovery,
    parse_training_weekdays,
    validate_session_weekdays,
)


def session(weekday, *muscles):
    return {
        "weekday": weekday,
        "exercises": [
            {"muscle_groups": [muscle], "primary_muscle": muscle}
            for muscle in muscles
        ],
    }


class TrainingScheduleTests(unittest.TestCase):
    def test_parses_persian_weekdays_in_iranian_calendar_order(self):
        self.assertEqual(
            parse_training_weekdays("چهارشنبه، شنبه، دوشنبه", 3),
            ["saturday", "monday", "wednesday"],
        )

    def test_parses_english_aliases(self):
        self.assertEqual(
            parse_training_weekdays(["Mon", "Wed", "Fri"], 3),
            ["monday", "wednesday", "friday"],
        )

    def test_unknown_schedule_remains_optional(self):
        self.assertIsNone(parse_training_weekdays("نامشخص", 4))

    def test_rejects_duplicate_or_wrong_number_of_days(self):
        with self.assertRaisesRegex(ValueError, "تکراری"):
            parse_training_weekdays("شنبه، شنبه", 2)
        with self.assertRaisesRegex(ValueError, "دقیقاً ۳ روز"):
            parse_training_weekdays("شنبه، دوشنبه", 3)

    def test_requires_exact_one_to_one_mapping_to_profile_days(self):
        profile = {"days": 2, "training_weekdays": ["saturday", "tuesday"]}
        sessions = [session("شنبه", "chest"), session("چهارشنبه", "back")]
        with self.assertRaisesRegex(ValueError, "مطابقت ندارند"):
            validate_session_weekdays(profile, sessions)

    def test_warns_when_same_muscle_is_trained_on_adjacent_days(self):
        profile = {"days": 2, "training_weekdays": ["saturday", "sunday"]}
        warnings = audit_calendar_recovery(
            profile,
            [session("شنبه", "chest"), session("یکشنبه", "chest")],
        )
        self.assertTrue(any("دو روز تقویمی متوالی" in item for item in warnings))
        self.assertTrue(any("شنبه و یکشنبه" in item for item in warnings))

    def test_does_not_warn_for_two_calendar_days_apart(self):
        profile = {"days": 2, "training_weekdays": ["saturday", "monday"]}
        warnings = audit_calendar_recovery(
            profile,
            [session("شنبه", "chest"), session("دوشنبه", "chest")],
        )
        self.assertEqual(warnings, [])

    def test_checks_week_boundary_friday_to_saturday(self):
        profile = {"days": 2, "training_weekdays": ["friday", "saturday"]}
        warnings = audit_calendar_recovery(
            profile,
            [session("جمعه", "back"), session("شنبه", "back")],
        )
        self.assertTrue(any("جمعه و شنبه" in item for item in warnings))

    def test_does_not_infer_weekdays_for_legacy_profiles(self):
        self.assertEqual(
            audit_calendar_recovery({"days": 3}, [session("روز اول", "chest")]),
            [],
        )


if __name__ == "__main__":
    unittest.main()
