import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fitcoach import db as database
from fitcoach.exercise_seed import EXERCISES, seed_exercise_catalog
from fitcoach.exercise_review import (
    pending_exercises, exercise_review_detail, review_exercise,
)
from fitcoach.exercise_library import select_approved_exercises


class ExerciseReviewWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "exercise-review.db"
        self.url_patch = patch.object(database, "DATABASE_URL", "")
        self.path_patch = patch.object(database, "DATABASE_PATH", self.db_path)
        self.url_patch.start()
        self.path_patch.start()
        database.init()
        seed_exercise_catalog()

    def tearDown(self):
        self.path_patch.stop()
        self.url_patch.stop()
        self.temp_dir.cleanup()

    def test_seed_command_service_is_idempotent_and_never_approves(self):
        first_count = len(EXERCISES)
        self.assertEqual(seed_exercise_catalog(), first_count)
        self.assertEqual(seed_exercise_catalog(), first_count)
        items, total = pending_exercises(page=0, page_size=1)
        self.assertEqual(total, first_count)
        with database.db() as connection:
            approved = connection.execute(
                "SELECT COUNT(*) AS total FROM exercises WHERE status='approved'"
            ).fetchone()["total"]
        self.assertEqual(approved, 0)

    def test_queue_is_paginated_and_only_contains_drafts(self):
        items, total = pending_exercises(page=0, page_size=3)
        self.assertEqual(len(items), 3)
        self.assertEqual(total, len(EXERCISES))
        self.assertTrue(all(x["id"] for x in items))

    def test_detail_contains_review_material(self):
        items, _ = pending_exercises()
        detail = exercise_review_detail(items[0]["id"])
        self.assertTrue(detail["muscles"])
        self.assertTrue(detail["equipment"])
        self.assertTrue(detail["instructions_fa"])

    def test_explicit_approval_is_audited_and_only_happens_once(self):
        items, _ = pending_exercises()
        exercise_id = items[0]["id"]
        self.assertTrue(review_exercise(exercise_id, "approved", 12345, "reviewed"))
        self.assertFalse(review_exercise(exercise_id, "approved", 12345))
        with database.db() as connection:
            exercise = connection.execute(
                "SELECT status FROM exercises WHERE id=?", (exercise_id,)
            ).fetchone()
            events = connection.execute(
                "SELECT reviewer_id, decision, note FROM exercise_review_events WHERE exercise_id=?",
                (exercise_id,),
            ).fetchall()
        self.assertEqual(exercise["status"], "approved")
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["reviewer_id"], 12345)
        self.assertEqual(events[0]["note"], "reviewed")

    def test_archived_exercise_never_enters_approved_selector(self):
        items, _ = pending_exercises()
        exercise_id = items[0]["id"]
        self.assertTrue(review_exercise(exercise_id, "archived", 12345))
        self.assertFalse(review_exercise(exercise_id, "approved", 12345))
        candidates = select_approved_exercises({
            "equipment": "full gym", "experience": "beginner",
        })
        self.assertEqual(candidates, [])

    def test_invalid_decision_is_rejected(self):
        items, _ = pending_exercises()
        with self.assertRaises(ValueError):
            review_exercise(items[0]["id"], "draft", 12345)


if __name__ == "__main__":
    unittest.main()
