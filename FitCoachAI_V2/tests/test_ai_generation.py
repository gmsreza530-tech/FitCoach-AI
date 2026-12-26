"""Regression tests for structured workout JSON generation."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fitcoach import ai


class WorkoutJsonGenerationTests(unittest.TestCase):
    @patch("fitcoach.ai.search_knowledge", return_value=[])
    @patch("fitcoach.ai.Groq")
    def test_truncated_json_is_not_continued_or_concatenated(self, groq_mock, _knowledge):
        groq_mock.return_value.chat.completions.create.return_value = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content='{"title":"incomplete"'),
                    finish_reason="length",
                )
            ]
        )

        with patch.object(ai, "GROQ_API_KEY", "test-key"):
            with self.assertRaisesRegex(ai.WorkoutOutputTruncatedError, "به سقف توکن رسید"):
                ai.ask({}, "برنامه تمرینی بساز", 123, output_format="workout_json")

        # A truncated JSON document must be rejected, never returned to the caller
        # and never followed by a second completion that could corrupt the payload.
        self.assertEqual(groq_mock.return_value.chat.completions.create.call_count, 1)
        kwargs = groq_mock.return_value.chat.completions.create.call_args.kwargs
        self.assertNotIn("response_format", kwargs)

    @patch("fitcoach.ai.search_knowledge", return_value=[])
    @patch("fitcoach.ai.Groq")
    def test_complete_json_is_returned_without_extra_completion(self, groq_mock, _knowledge):
        expected = '{"title":"complete"}'
        groq_mock.return_value.chat.completions.create.return_value = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content=expected),
                    finish_reason="stop",
                )
            ]
        )

        with patch.object(ai, "GROQ_API_KEY", "test-key"):
            result = ai.ask({}, "برنامه تمرینی بساز", 123, output_format="workout_json")

        self.assertEqual(result, expected)
        self.assertEqual(groq_mock.return_value.chat.completions.create.call_count, 1)


    @patch("fitcoach.ai.search_knowledge", return_value=[])
    @patch("fitcoach.ai.Groq")
    def test_workout_prompt_contains_full_profile_and_exact_session_count(self, groq_mock, _knowledge):
        groq_mock.return_value.chat.completions.create.return_value = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content='{"title":"ok"}'),
                    finish_reason="stop",
                )
            ]
        )
        profile = {
            "name": "Athlete", "age": 25, "sex": "male", "height": 180,
            "weight": 80, "goal": "muscle gain", "experience": "beginner",
            "equipment": "full gym", "days": 4, "recovery": "7 hours sleep",
            "limitations": "no known limitations", "medication": "no",
            "notes": "avoid painful movements",
        }
        with patch.object(ai, "GROQ_API_KEY", "test-key"):
            ai.ask(profile, "برنامه تمرینی بساز", 123, output_format="workout_json")

        messages = groq_mock.return_value.chat.completions.create.call_args.kwargs["messages"]
        system_text = "\n".join(m["content"] for m in messages if m["role"] == "system")
        for value in ("Athlete", "25", "180", "80", "muscle gain", "beginner",
                      "full gym", "7 hours sleep", "avoid painful movements"):
            self.assertIn(value, system_text)
        self.assertIn("دقیقاً 4 جلسه تمرین", system_text)
        self.assertIn("weekly_schedule باید دقیقاً 4 عضو", system_text)
        self.assertIn("روزهای استراحت را اصلاً داخل weekly_schedule قرار نده", system_text)

    @patch("fitcoach.ai.search_knowledge", return_value=[])
    @patch("fitcoach.ai.Groq")
    def test_generation_contract_is_sent_before_model_creates_workout(self, groq_mock, _knowledge):
        groq_mock.return_value.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content='{"title":"ok"}'), finish_reason="stop")]
        )
        profile = {
            "goal": "افزایش حجم", "experience": "beginner", "days": 4,
            "training_weekdays": ["saturday", "monday", "wednesday", "friday"],
            "safety_context": {"blocked_patterns": ["squat"], "requires_coach_review": True},
        }
        with patch.object(ai, "GROQ_API_KEY", "test-key"):
            ai.ask(profile, "برنامه بساز", 123, output_format="workout_json")
        system_text = "\n".join(
            message["content"] for message in groq_mock.return_value.chat.completions.create.call_args.kwargs["messages"]
            if message["role"] == "system"
        )
        for required in (
            "قرارداد اعتبارسنجی پیش از تولید",
            "sets عدد صحیح ۱ تا ۶",
            "rest عدد صحیح ثانیه ۳۰ تا ۶۰۰",
            "rir عدد صحیح ۰ تا ۵",
            "primary_muscle باید دقیقاً یک مقدار معتبر",
            "برای همه بخش‌های پشت فقط back بنویس",
            "الگوهای حرکتی ممنوع این ورزشکار: squat",
            "weekly_schedule باید دقیقاً 4 جلسه",
            "روزهای تقویمی مجاز دقیقاً این‌ها هستند",
        ):
            self.assertIn(required, system_text)

    @patch("fitcoach.ai.search_knowledge", return_value=[])
    @patch("fitcoach.ai.Groq")
    def test_rate_limit_preserves_retry_after_hint(self, groq_mock, _knowledge):
        provider_error = RuntimeError("rate limited")
        provider_error.status_code = 429
        provider_error.body = {"error": {"code": "rate_limit_exceeded"}}
        provider_error.response = SimpleNamespace(headers={"retry-after": "5.64"})
        groq_mock.return_value.chat.completions.create.side_effect = provider_error

        with patch.object(ai, "GROQ_API_KEY", "test-key"):
            with self.assertRaises(ai.AIRateLimitError) as caught:
                ai.ask({}, "برنامه تمرینی بساز", 123, output_format="workout_json")

        self.assertAlmostEqual(caught.exception.retry_after, 5.64)
        self.assertEqual(groq_mock.return_value.chat.completions.create.call_count, 1)

    @patch("fitcoach.ai.search_knowledge", return_value=[])
    @patch("fitcoach.ai.Groq", side_effect=RuntimeError("provider unavailable"))
    def test_provider_failure_raises_typed_error_instead_of_bad_json(self, _groq, _knowledge):
        with patch.object(ai, "GROQ_API_KEY", "test-key"):
            with self.assertRaises(ai.AIServiceError):
                ai.ask({}, "برنامه تمرینی بساز", 123, output_format="workout_json")

    def test_missing_api_key_fails_before_workout_generation(self):
        with patch.object(ai, "GROQ_API_KEY", ""):
            with self.assertRaises(ai.AIServiceError):
                ai.ask({}, "برنامه تمرینی بساز", 123, output_format="workout_json")

    @patch("fitcoach.ai.search_knowledge", return_value=[])
    @patch("fitcoach.ai.Groq")
    def test_workout_uses_single_json_object_request(self, groq_mock, _knowledge):
        expected = '{"title":"complete"}'
        groq_mock.return_value.chat.completions.create.return_value = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content=expected),
                    finish_reason="stop",
                )
            ]
        )

        with patch.object(ai, "GROQ_API_KEY", "test-key"):
            result = ai.ask({}, "برنامه تمرینی بساز", 123, output_format="workout_json")

        self.assertEqual(result, expected)
        self.assertEqual(groq_mock.return_value.chat.completions.create.call_count, 1)
        kwargs = groq_mock.return_value.chat.completions.create.call_args.kwargs
        self.assertNotIn("response_format", kwargs)
        self.assertEqual(kwargs["extra_body"]["max_completion_tokens"], 8192)
        self.assertEqual(kwargs["extra_body"]["reasoning_effort"], "low")
        self.assertNotIn("max_completion_tokens", kwargs)
        self.assertNotIn("reasoning_effort", kwargs)
        self.assertNotIn("max_tokens", kwargs)
        self.assertNotIn("response_format", kwargs)

    @patch("fitcoach.ai.search_knowledge", return_value=[])
    @patch("fitcoach.ai.Groq")
    def test_workout_output_budget_can_be_increased_for_compact_retry(self, groq_mock, _knowledge):
        groq_mock.return_value.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content='{"title":"complete"}'), finish_reason="stop")]
        )
        with patch.object(ai, "GROQ_API_KEY", "test-key"):
            ai.ask({}, "برنامه تمرینی بساز", 123, output_format="workout_json", workout_output_tokens=12288)
        kwargs = groq_mock.return_value.chat.completions.create.call_args.kwargs
        self.assertEqual(kwargs["extra_body"]["max_completion_tokens"], 12288)
        self.assertEqual(kwargs["extra_body"]["reasoning_effort"], "low")

    @patch("fitcoach.ai.search_knowledge", return_value=[])
    @patch("fitcoach.ai.Groq")
    def test_workout_provider_rejection_does_not_trigger_second_request(self, groq_mock, _knowledge):
        groq_mock.return_value.chat.completions.create.side_effect = RuntimeError(
            "provider rejected request with status 400"
        )

        with patch.object(ai, "GROQ_API_KEY", "test-key"):
            with self.assertRaises(ai.AIServiceError):
                ai.ask({}, "برنامه تمرینی بساز", 123, output_format="workout_json")

        self.assertEqual(groq_mock.return_value.chat.completions.create.call_count, 1)


if __name__ == "__main__":
    unittest.main()
