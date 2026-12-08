"""Isolated customer journey simulator for FitCoach AI.

Run from FitCoachAI_V2:
    python tests/customer_simulator.py

This script creates a temporary SQLite database before importing the application
database module. It never reads or writes the production DATABASE_URL/database.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path
from types import SimpleNamespace

# Force a disposable local database before importing fitcoach.config/db.
os.environ.pop("DATABASE_URL", None)
os.environ["FREE_MODE"] = "true"
os.environ["DATABASE_PATH"] = str(
    Path(tempfile.mkdtemp(prefix="fitcoach-test-lab-")) / "simulator.sqlite3"
)

from fitcoach.db import (  # noqa: E402
    init,
    register_account,
    save_profile,
    profile,
    add_workout,
    add_nutrition,
    add_measurement,
    add_checkin,
    recent_rows,
    build_athlete_training_context,
    start_conversation,
    end_conversation,
    is_conversation_active,
    add_conversation_message,
    get_conversation_history,
    add_knowledge,
    search_knowledge,
    assign_athlete,
    athlete_coach,
    list_coach_athletes,
    create_program,
    get_program,
    pending,
    review,
    delete_athlete_data,
)

ATHLETE_A = 910000001
ATHLETE_B = 910000002
COACH_ID = 920000001


def check(condition: bool, label: str) -> None:
    if not condition:
        raise AssertionError(f"FAIL: {label}")
    print(f"PASS: {label}")


def fake_user(uid: int, username: str, first_name: str):
    return SimpleNamespace(
        id=uid, username=username, first_name=first_name, last_name="Test"
    )


def main() -> None:
    init()

    # Two synthetic customers and one synthetic coach.
    register_account(fake_user(ATHLETE_A, "athlete_a_test", "Athlete A"), "athlete")
    register_account(fake_user(ATHLETE_B, "athlete_b_test", "Athlete B"), "athlete")
    register_account(fake_user(COACH_ID, "coach_test", "Coach"), "coach")

    profile_a = {
        "name": "Synthetic Athlete A",
        "age": 25,
        "sex": "unspecified",
        "height": 178,
        "weight": 72,
        "goal": "افزایش حجم",
        "experience": "مبتدی",
        "equipment": "باشگاه کامل",
        "days": 4,
        "recovery": "خواب ۸ ساعت",
        "limitations": "خیر",
        "medication": "خیر",
        "notes": "داده ساختگی برای تست",
    }
    profile_b = {**profile_a, "name": "Synthetic Athlete B", "weight": 65}
    save_profile(ATHLETE_A, profile_a)
    save_profile(ATHLETE_B, profile_b)
    check(profile(ATHLETE_A)["name"] == "Synthetic Athlete A", "profile create/read")
    check(profile(ATHLETE_B)["weight"] == 65, "second synthetic customer profile")
    check(profile(ATHLETE_A)["name"] != profile(ATHLETE_B)["name"], "customer profile separation")

    # Simulate a normal training week and progress inputs.
    add_workout(ATHLETE_A, "Goblet squat", 3, "12,12,10", 20, 2, "بدون درد")
    add_nutrition(ATHLETE_A, "Lunch", 650, 35, 70, 20, "synthetic meal")
    add_measurement(ATHLETE_A, 72, waist=82, chest=98, arm=32, thigh=54)
    add_checkin(ATHLETE_A, 8, 4, 2, 5, "ریکاوری مناسب")
    check(len(recent_rows("workout_logs", ATHLETE_A)) == 1, "workout logging")
    check(len(recent_rows("nutrition_logs", ATHLETE_A)) == 1, "nutrition logging")
    check(len(recent_rows("body_measurements", ATHLETE_A)) == 1, "body measurement logging")
    check(len(recent_rows("daily_checkins", ATHLETE_A)) == 1, "daily check-in logging")
    context = build_athlete_training_context(ATHLETE_A)
    check("Goblet squat" in context and "82" in context, "training context includes real logged inputs")
    check(recent_rows("workout_logs", ATHLETE_B) == [], "customer data isolation for workout logs")

    # Persistent multi-turn coach conversation.
    start_conversation(ATHLETE_A)
    add_conversation_message(ATHLETE_A, "user", "برای افزایش حجم چه کنم؟")
    add_conversation_message(ATHLETE_A, "assistant", "بر اساس سوابق ثبت‌شده، ابتدا استمرار را بررسی می‌کنیم.")
    add_conversation_message(ATHLETE_A, "user", "وزنه اسکوات را چطور افزایش بدهم؟")
    history = get_conversation_history(ATHLETE_A, limit=10)
    check(len(history) == 3 and history[-1]["role"] == "user", "multi-turn coach chat history")
    check(is_conversation_active(ATHLETE_A), "coach chat active state")
    end_conversation(ATHLETE_A)
    check(not is_conversation_active(ATHLETE_A), "manual coach chat close")

    # Coach knowledge retrieval and athlete ownership.
    add_knowledge(COACH_ID, "synthetic.xlsx", "Rules", 2, "training_rule",
                  "برای افزایش حجم از اضافه‌بار تدریجی و فرم صحیح استفاده کن.", "hypertrophy")
    check(bool(search_knowledge(COACH_ID, "افزایش حجم", 5)), "coach knowledge retrieval")
    assign_athlete(ATHLETE_A, COACH_ID)
    check(athlete_coach(ATHLETE_A) == COACH_ID, "coach-athlete assignment")
    check(len(list_coach_athletes(COACH_ID)) == 1, "coach athlete list")

    # Program lifecycle: pending -> approved.
    program_id = create_program(
        ATHLETE_A, COACH_ID, "workout", "synthetic workout request",
        "Synthetic plan: 3 sessions, moderate volume.", "pending"
    )
    check(get_program(program_id)["status"] == "pending", "program creation")
    check(len(pending(COACH_ID)) == 1, "coach pending review queue")
    check(review(program_id, "approved", "Synthetic approval", coach_id=COACH_ID),
          "coach approval transition")
    check(get_program(program_id)["status"] == "approved", "approved program persisted")
    check(not review(program_id, "rejected", "duplicate review", coach_id=COACH_ID),
          "duplicate review rejected")

    # Verify delete flow is scoped to the selected synthetic athlete.
    delete_athlete_data(ATHLETE_A)
    check(profile(ATHLETE_A) is None, "athlete data deletion")
    check(profile(ATHLETE_B) is not None, "deleting one athlete preserves another athlete")
    print("\nCUSTOMER SIMULATOR: ALL CHECKS PASSED")
    print("Database: disposable temporary SQLite file (not production).")


if __name__ == "__main__":
    main()
