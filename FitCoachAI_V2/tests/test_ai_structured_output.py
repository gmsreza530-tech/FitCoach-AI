"""Tests for provider-independent workout JSON parsing mode."""
import unittest

from fitcoach.ai import _workout_response_format


class WorkoutStructuredOutputTests(unittest.TestCase):
    def test_workout_generation_does_not_force_provider_json_mode(self):
        for model in ("openai/gpt-oss-120b", "openai/gpt-oss-20b", "some/other-model"):
            self.assertIsNone(_workout_response_format(model))


if __name__ == "__main__":
    unittest.main()
