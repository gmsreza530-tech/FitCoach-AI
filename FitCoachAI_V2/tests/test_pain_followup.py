"""Regression tests for pain-confirmation input and callback recovery."""
import asyncio
import unittest
from types import SimpleNamespace

from fitcoach.bot import pain_confirm_kb, send_pain_confirmation
from fitcoach.pain_followup import normalize_pain_choice, parse_pain_callback_data


class PainFollowupTests(unittest.TestCase):
    def test_inline_keyboard_contains_program_scoped_callbacks(self):
        keyboard = pain_confirm_kb(321)
        self.assertEqual(
            [[button.callback_data for button in row] for row in keyboard.inline_keyboard],
            [["pain:no:321", "pain:yes:321"]],
        )

    def test_delivery_helper_retries_when_telegram_response_has_no_keyboard(self):
        class FakeBot:
            def __init__(self):
                self.edit_called = False

            async def send_message(self, chat_id, text, reply_markup):
                self.sent_text = text
                return SimpleNamespace(message_id=77, reply_markup=None)

            async def edit_message_reply_markup(self, chat_id, message_id, reply_markup):
                self.edit_called = True
                self.edited_chat_id = chat_id
                self.edited_message_id = message_id
                return SimpleNamespace(message_id=message_id, reply_markup=reply_markup)

        fake_bot = FakeBot()
        sent = asyncio.run(send_pain_confirmation(fake_bot, 9001, 321))
        self.assertTrue(fake_bot.edit_called)
        self.assertEqual(fake_bot.edited_chat_id, 9001)
        self.assertEqual(fake_bot.edited_message_id, 77)
        self.assertEqual(sent.reply_markup.inline_keyboard[0][0].callback_data, "pain:no:321")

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
