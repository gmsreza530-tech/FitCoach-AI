"""Tests for Groq workout structured-output schema selection."""
import unittest

from fitcoach.ai import _workout_response_format


class WorkoutStructuredOutputTests(unittest.TestCase):
    def test_gpt_oss_120b_uses_strict_schema(self):
        response_format = _workout_response_format("openai/gpt-oss-120b")
        self.assertEqual(response_format["type"], "json_schema")
        spec = response_format["json_schema"]
        self.assertTrue(spec["strict"])
        schema = spec["schema"]
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(set(schema["properties"]), set(schema["required"]))

    def test_gpt_oss_20b_uses_strict_schema(self):
        response_format = _workout_response_format("openai/gpt-oss-20b")
        self.assertEqual(response_format["type"], "json_schema")
        self.assertTrue(response_format["json_schema"]["strict"])

    def test_other_models_keep_json_object_fallback(self):
        self.assertEqual(
            _workout_response_format("some/other-model"),
            {"type": "json_object"},
        )

    def test_nested_objects_are_closed_and_required(self):
        schema = _workout_response_format("openai/gpt-oss-120b")["json_schema"]["schema"]
        session = schema["properties"]["weekly_schedule"]["items"]
        exercise = session["properties"]["exercises"]["items"]
        for obj in (session, exercise):
            self.assertFalse(obj["additionalProperties"])
            self.assertEqual(set(obj["properties"]), set(obj["required"]))
        self.assertEqual(exercise["properties"]["rest"]["type"], "integer")
        self.assertEqual(exercise["properties"]["rir"]["type"], "integer")


if __name__ == "__main__":
    unittest.main()
