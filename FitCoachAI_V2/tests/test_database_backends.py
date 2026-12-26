import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fitcoach import db as database
from fitcoach.exercise_seed import EXERCISES, seed_exercise_catalog
from fitcoach.program_formatter import MOVEMENT_PATTERNS


class DatabaseBackendTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "fitcoach-test.db"
        self.url_patch = patch.object(database, "DATABASE_URL", "")
        self.path_patch = patch.object(database, "DATABASE_PATH", self.db_path)
        self.url_patch.start()
        self.path_patch.start()
        database.init()

    def tearDown(self):
        self.path_patch.stop()
        self.url_patch.stop()
        self.temp_dir.cleanup()

    def test_account_wallet_and_idempotent_reference(self):
        user = SimpleNamespace(
            id=9876543210, username="athlete", first_name="Test", last_name="User"
        )
        account = database.register_account(user)
        self.assertEqual(account["telegram_id"], user.id)
        self.assertEqual(database.wallet_balance(user.id), 0)

        first_id = database.add_wallet_transaction(
            user.id, 25000, "topup", "test top-up", reference="test-ref-1"
        )
        retry_id = database.add_wallet_transaction(
            user.id, 25000, "topup", "retry", reference="test-ref-1"
        )
        self.assertEqual(first_id, retry_id)
        self.assertEqual(database.wallet_balance(user.id), 25000)
        self.assertEqual(len(database.wallet_history(user.id)), 1)

    def test_profile_chat_and_program_round_trip(self):
        uid = 9876543210
        database.save_profile(uid, {
            "name": "Test", "age": 25, "sex": "—", "height": 180,
            "weight": 80, "goal": "strength", "experience": "beginner",
            "equipment": "gym", "days": 3,
            "training_weekdays": ["saturday", "monday", "wednesday"],
            "recovery": "good", "limitations": "none", "medication": "none", "notes": "",
        })
        self.assertEqual(database.profile(uid)["weight"], 80)
        self.assertEqual(
            database.profile(uid)["training_weekdays"],
            ["saturday", "monday", "wednesday"],
        )

        database.start_conversation(uid)
        self.assertTrue(database.is_conversation_active(uid))
        database.add_conversation_message(uid, "user", "Hello")
        database.add_conversation_message(uid, "assistant", "Hi")
        self.assertEqual(
            [item["role"] for item in database.get_conversation_history(uid)],
            ["user", "assistant"],
        )
        database.end_conversation(uid)
        self.assertFalse(database.is_conversation_active(uid))

        program_id = database.create_program(
            uid, 0, "workout", "build strength", "plan text", "approved"
        )
        self.assertEqual(database.get_program(program_id)["content"], "plan text")
        self.assertEqual(database.stats()[0], 1)

    def test_staff_personal_program_does_not_require_subscription(self):
        uid = 9876543211
        database.save_profile(uid, {
            "name": "Coach", "age": 30, "sex": "—", "height": 180,
            "weight": 80, "goal": "strength", "experience": "advanced",
            "equipment": "gym", "days": 4, "recovery": "good",
            "limitations": "none", "medication": "none", "notes": "",
        })
        with patch.object(database, "FREE_MODE", False), patch.object(
            database, "ADMIN_IDS", {uid}
        ):
            program_id, ok, message = database.create_program_with_quota(
                uid, uid, "workout", "personal plan", "complete plan", "approved"
            )
        self.assertTrue(ok, message)
        self.assertIsNotNone(program_id)
        self.assertEqual(database.get_program(program_id)["coach_id"], uid)

    def test_structured_workout_prescription_round_trip_and_revision(self):
        uid = 9876543213
        structure = {
            "title": "برنامه آزمایشی",
            "weekly_schedule": [{
                "day": "روز اول",
                "exercises": [{
                    "name": "اسکوات",
                    "sets": 3,
                    "reps": "۸ تا ۱۲",
                    "rest": 120,
                    "rir": 2,
                    "primary_muscle": "quadriceps",
                }],
            }],
        }
        program_id, ok, message = database.create_program_with_quota(
            uid, 0, "workout", "test request", "display text", "approved",
            structured_content=structure,
        )
        self.assertTrue(ok, message)
        self.assertEqual(database.get_program_structure(program_id), structure)

        revised = {
            "title": "برنامه اصلاح‌شده",
            "weekly_schedule": [{
                "day": "روز اول",
                "exercises": [{
                    "name": "جلوپا دستگاه",
                    "sets": 2,
                    "reps": "۱۰ تا ۱۵",
                    "rest": 90,
                    "rir": 3,
                    "primary_muscle": "quadriceps",
                }],
            }],
        }
        self.assertTrue(database.update_program_content(
            program_id, uid, "revised display text", "گزارش تست",
            structured_content=revised,
        ))
        self.assertEqual(database.get_program_structure(program_id), revised)
        self.assertEqual(database.get_program(program_id)["content"], "revised display text")

    def test_legacy_program_update_invalidates_missing_structure(self):
        uid = 9876543214
        program_id = database.create_program(
            uid, 0, "workout", "legacy", "legacy text", "approved"
        )
        self.assertIsNone(database.get_program_structure(program_id))
        self.assertTrue(database.update_program_content(
            program_id, uid, "revised legacy text", "pain report"
        ))
        self.assertIsNone(database.get_program_structure(program_id))

    def test_structured_set_logs_are_linked_to_exact_approved_prescription(self):
        uid = 9876543291
        other_uid = 9876543292
        structure = {
            "title": "برنامه ثبت ست",
            "weekly_schedule": [{
                "day": "روز اول",
                "exercises": [
                    {"name": "اسکوات", "sets": 3, "reps": "۸ تا ۱۲", "rir": 2},
                    {"name": "پرس سینه", "sets": 3, "reps": "۸ تا ۱۰", "rir": 2},
                ],
            }],
        }
        program_id, ok, message = database.create_program_with_quota(
            uid, 0, "workout", "test", "display", "approved",
            structured_content=structure,
        )
        self.assertTrue(ok, message)
        programs = database.list_approved_workout_programs(uid)
        self.assertEqual(programs[0]["id"], program_id)
        exercises = database.get_workout_program_exercises(uid, program_id)
        self.assertEqual(exercises["exercises"][1]["exercise"]["name"], "پرس سینه")

        with self.assertRaises(ValueError):
            database.add_structured_workout_log(
                other_uid, program_id, 0, [{"reps": 10, "weight": 40, "rir": 2}]
            )
        with self.assertRaises(ValueError):
            database.add_structured_workout_log(
                uid, program_id, 9, [{"reps": 10, "weight": 40, "rir": 2}]
            )

        log_id = database.add_structured_workout_log(
            uid, program_id, 0,
            [
                {"reps": 12, "weight": 40, "rir": 2},
                {"reps": 10, "weight": 40, "rir": 2},
                {"reps": 9, "weight": 42.5, "rir": None, "pain_report": ""},
            ],
            notes="اجرای کنترل‌شده",
        )
        details = database.get_workout_log_details(log_id, athlete_id=uid)
        self.assertEqual(details["program_id"], program_id)
        self.assertEqual(details["exercise_index"], 0)
        self.assertEqual(details["prescription"]["reps"], "۸ تا ۱۲")
        self.assertEqual(
            [(item["set_number"], item["reps"], item["weight"], item["rir"])
             for item in details["sets"]],
            [(1, 12, 40.0, 2.0), (2, 10, 40.0, 2.0), (3, 9, 42.5, None)],
        )
        self.assertIsNone(database.get_workout_log_details(log_id, athlete_id=other_uid))
        database.add_workout(uid, "حرکت آزاد", 2, "۱۰،۸", 20, 2, "")
        legacy_id = database.recent_rows("workout_logs", uid, 1)[0]["id"]
        self.assertIsNone(database.get_workout_log_details(legacy_id, athlete_id=uid))
        context = database.build_athlete_training_context(uid)
        self.assertIn(f"برنامه #{program_id}", context)
        self.assertIn("ست 1: 12 تکرار، 40.0 کیلوگرم، RIR 2.0", context)
        self.assertIn("تجویز: 3 ست × ۸ تا ۱۲ تکرار", context)


    def test_progression_history_returns_only_exact_approved_exercise_sessions(self):
        uid = 9876543295
        structure = {
            "title": "برنامه پیشرفت",
            "weekly_schedule": [{
                "day": "روز اول",
                "exercises": [{"name": "پرس سینه", "sets": 2, "reps": "۸ تا ۱۲", "rir": 2}],
            }],
        }
        program_id, ok, message = database.create_program_with_quota(
            uid, 0, "workout", "test", "display", "approved",
            structured_content=structure,
        )
        self.assertTrue(ok, message)
        for reps in (12, 12):
            database.add_structured_workout_log(
                uid, program_id, 0,
                [{"reps": reps, "weight": 40, "rir": 2},
                 {"reps": reps, "weight": 40, "rir": 2}],
            )
        history = database.get_exercise_progression_history(uid, program_id, 0)
        self.assertEqual(len(history), 2)
        self.assertEqual(len(history[0]["sets"]), 2)
        self.assertEqual(history[0]["prescription"]["reps"], "۸ تا ۱۲")
        self.assertEqual(history[0]["sets"][0]["weight"], 40.0)
        self.assertEqual(database.get_exercise_progression_history(uid + 1, program_id, 0), [])

    def test_exercise_library_schema_and_relations(self):
        timestamp = database.now()
        with database.db() as connection:
            exercise_id = connection.execute(
                """
                INSERT INTO exercises
                  (slug, name_fa, name_en, movement_pattern, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?) RETURNING id
                """,
                ("barbell-squat", "اسکوات هالتر", "Barbell Squat", "squat",
                 "approved", timestamp, timestamp),
            ).fetchone()["id"]
            muscle_id = connection.execute(
                "INSERT INTO muscles(slug, name_fa, name_en, muscle_group) "
                "VALUES(?,?,?,?) RETURNING id",
                ("quadriceps", "چهارسر ران", "Quadriceps", "legs"),
            ).fetchone()["id"]
            equipment_id = connection.execute(
                "INSERT INTO equipment(slug, name_fa, name_en) VALUES(?,?,?) RETURNING id",
                ("barbell", "هالتر", "Barbell"),
            ).fetchone()["id"]
            connection.execute(
                "INSERT INTO exercise_muscles(exercise_id,muscle_id,role) VALUES(?,?,?)",
                (exercise_id, muscle_id, "primary"),
            )
            connection.execute(
                "INSERT INTO exercise_equipment(exercise_id,equipment_id) VALUES(?,?)",
                (exercise_id, equipment_id),
            )
            connection.execute(
                """
                INSERT INTO exercise_media
                  (exercise_id,media_type,url,review_status,created_at)
                VALUES(?,?,?,?,?)
                """,
                (exercise_id, "video", "https://example.test/squat.mp4",
                 "approved", timestamp),
            )
            connection.execute(
                "INSERT INTO exercise_instructions"
                "(exercise_id,language,step_number,instruction) VALUES(?,?,?,?)",
                (exercise_id, "fa", 1, "میله را روی بخش بالایی پشت قرار بده."),
            )

        with database.db() as connection:
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) AS total FROM exercise_muscles WHERE exercise_id=?",
                    (exercise_id,),
                ).fetchone()["total"],
                1,
            )
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) AS total FROM exercise_media "
                    "WHERE exercise_id=? AND review_status='approved'",
                    (exercise_id,),
                ).fetchone()["total"],
                1,
            )

    def test_exercise_library_init_preserves_existing_data(self):
        uid = 9876543222
        database.save_profile(uid, {
            "name": "Existing Athlete", "age": 25, "sex": "—", "height": 180,
            "weight": 80, "goal": "strength", "experience": "beginner",
            "equipment": "gym", "days": 3, "recovery": "good",
            "limitations": "none", "medication": "none", "notes": "",
        })
        database.init()
        self.assertEqual(database.profile(uid)["name"], "Existing Athlete")

    def test_exercise_library_rejects_invalid_relations(self):
        with self.assertRaises(Exception):
            with database.db() as connection:
                connection.execute(
                    "INSERT INTO exercise_muscles(exercise_id,muscle_id,role) "
                    "VALUES(999999,999999,'primary')"
                )

    def test_seed_catalog_is_bilingual_curated_and_idempotent(self):
        self.assertGreaterEqual(len(EXERCISES), 100)
        self.assertLessEqual(len(EXERCISES), 150)
        self.assertEqual(seed_exercise_catalog(), len(EXERCISES))
        self.assertEqual(seed_exercise_catalog(), len(EXERCISES))

        with database.db() as connection:
            exercise_count = connection.execute(
                "SELECT COUNT(*) AS total FROM exercises"
            ).fetchone()["total"]
            draft_count = connection.execute(
                "SELECT COUNT(*) AS total FROM exercises WHERE status='draft'"
            ).fetchone()["total"]
            relation_count = connection.execute(
                "SELECT COUNT(*) AS total FROM exercise_muscles"
            ).fetchone()["total"]
            instruction_count = connection.execute(
                "SELECT COUNT(*) AS total FROM exercise_instructions"
            ).fetchone()["total"]
            bad_patterns = connection.execute(
                "SELECT COUNT(*) AS total FROM exercises WHERE movement_pattern NOT IN "
                "('horizontal_push','vertical_push','horizontal_pull','vertical_pull',"
                "'squat','hinge','lunge','isolation','core','carry','power')"
            ).fetchone()["total"]

        self.assertEqual(exercise_count, len(EXERCISES))
        self.assertEqual(draft_count, len(EXERCISES))
        self.assertGreaterEqual(relation_count, len(EXERCISES))
        self.assertEqual(instruction_count, len(EXERCISES) * 2)
        self.assertEqual(bad_patterns, 0)
        self.assertTrue(set(MOVEMENT_PATTERNS).issuperset(
            {row[3] for row in EXERCISES}
        ))

    def test_init_is_idempotent(self):
        database.init()
        database.init()
        self.assertEqual(database.stats(), (0, 0, 0))


if __name__ == "__main__":
    unittest.main()
