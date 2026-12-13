"""Tests for Groq workout JSON-object mode selection."""
import unittest

from fitcoach.ai import _workout_response_format


class WorkoutStructuredOutputTests(unittest.TestCase):
    def test_gpt_oss_models_use_json_object_mode(self):
        for model in ("openai/gpt-oss-120b", "openai/gpt-oss-20b"):
            self.assertEqual(_workout_response_format(model), {"type": "json_object"})

    def test_other_models_use_json_object_mode(self):
        self.assertEqual(
            _workout_response_format("some/other-model"),
            {"type": "json_object"},
        )

if __name__ == "__main__":
    unittest.main()
