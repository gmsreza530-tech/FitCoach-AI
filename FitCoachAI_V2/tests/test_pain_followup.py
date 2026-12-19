"""Regression tests for pain-confirmation input and callback recovery."""
import unittest

from fitcoach.pain_followup import normalize_pain_choice, parse_pain_callback_data


class PainFollowupTests(unittest.TestCase):
    def test_normalizes_unambiguous_persian_and_english_answers(self):
        for value in ("خیر", "نه", "نخیر", " NO ", "خیر."):
            with self.subTest(value=value):
                self.assertEqual(normalize_pain_choice(value), "no")
        for value in ("بله", "آره", "اره", " YES ", "بله!"):
            with self.subTest(value=value):
                self.assertEqual(normalize_pain_choice(value), "yes")

    def test_does_not_guess_ambiguous_answers(self):
        for value in (None, "", "شاید", "کمی درد دارم", "ندارم و گاهی دارم"):
            with self.subTest(value=value):
                self.assertIsNone(normalize_pain_choice(value))

    def test_parses_restart_safe_callback_payload(self):
        self.assertEqual(parse_pain_callback_data("pain:no:123"), ("no", 123))
        self.assertEqual(parse_pain_callback_data("pain:yes:456"), ("yes", 456))

    def test_rejects_malformed_callback_payload(self):
        for value in ("pain:no", "pain:maybe:123", "pain:yes:0", "pain:no:abc", "other:no:1"):
            with self.subTest(value=value):
                self.assertIsNone(parse_pain_callback_data(value))


if __name__ == "__main__":
    unittest.main()
