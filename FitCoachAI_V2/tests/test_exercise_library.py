import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fitcoach import db as database
from fitcoach.exercise_seed import seed_exercise_catalog
from fitcoach.exercise_library import select_approved_exercises


class ApprovedExerciseLibraryTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "exercise-library.db"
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

    def _approve(self, slug):
        with database.db() as connection:
            connection.execute("UPDATE exercises SET status=? WHERE slug=?", ("approved", slug))

    def test_draft_catalog_is_never_exposed_as_candidates(self):
        candidates = select_approved_exercises({
            "equipment": "full gym", "experience": "beginner",
        })
        self.assertEqual(candidates, [])

    def test_only_approved_and_equipped_beginner_movements_are_returned(self):
        self._approve("dumbbell-flat-bench-press")
        self._approve("barbell-incline-bench-press")
        candidates = select_approved_exercises({
            "equipment": "دمبل", "experience": "beginner",
        })
        self.assertEqual([item["slug"] for item in candidates], ["dumbbell-flat-bench-press"])
        self.assertEqual(candidates[0]["movement_pattern"], "horizontal_push")
        self.assertEqual(candidates[0]["primary_muscle"], "chest")
        self.assertIn("chest", candidates[0]["muscle_groups"])

    def test_blocked_patterns_are_excluded_before_model_selection(self):
        self._approve("dumbbell-flat-bench-press")
        self._approve("dumbbell-incline-press")
        candidates = select_approved_exercises({
            "equipment": "dumbbell", "experience": "beginner",
            "safety_context": {"blocked_patterns": ["horizontal_push"]},
        })
        self.assertEqual(candidates, [])

    def test_advanced_movements_are_not_offered_to_beginner(self):
        self._approve("weighted-push-up")
        self._approve("push-up")
        candidates = select_approved_exercises({
            "equipment": "bodyweight", "experience": "beginner",
        })
        self.assertEqual([item["slug"] for item in candidates], ["push-up"])

    def test_unspecified_or_unrecognized_equipment_fails_closed(self):
        self._approve("push-up")
        self.assertEqual(select_approved_exercises({"experience": "beginner"}), [])
        self.assertEqual(select_approved_exercises({
            "equipment": "some unknown setup", "experience": "beginner",
        }), [])


if __name__ == "__main__":
    unittest.main()