"""Explicit, auditable review workflow for the exercise catalog.

Only configured administrators can invoke the bot handlers. The service layer
also requires a reviewer ID and only permits draft -> approved/archived once.
"""
from __future__ import annotations

from fitcoach.db import db, now


def pending_exercises(page: int = 0, page_size: int = 5):
    page = max(0, int(page))
    page_size = max(1, min(int(page_size), 20))
    with db() as connection:
        total_row = connection.execute(
            "SELECT COUNT(*) AS total FROM exercises WHERE status='draft'"
        ).fetchone()
        rows = connection.execute(
            """SELECT id, slug, name_fa, name_en, movement_pattern, difficulty
               FROM exercises WHERE status='draft'
               ORDER BY id LIMIT ? OFFSET ?""",
            (page_size, page * page_size),
        ).fetchall()
    return [dict(row) for row in rows], int(total_row["total"])


def exercise_review_detail(exercise_id: int):
    with db() as connection:
        row = connection.execute(
            """SELECT id, slug, name_fa, name_en, description_fa, description_en,
                      movement_pattern, difficulty, exercise_type, status
               FROM exercises WHERE id=?""",
            (int(exercise_id),),
        ).fetchone()
        if not row:
            return None
        result = dict(row)
        muscles = connection.execute(
            """SELECT m.slug, m.name_fa, m.name_en, em.role
               FROM exercise_muscles em JOIN muscles m ON m.id=em.muscle_id
               WHERE em.exercise_id=? ORDER BY CASE em.role
                 WHEN 'primary' THEN 0 WHEN 'secondary' THEN 1 ELSE 2 END, m.slug""",
            (int(exercise_id),),
        ).fetchall()
        equipment = connection.execute(
            """SELECT e.slug, e.name_fa, e.name_en, ee.requirement
               FROM exercise_equipment ee JOIN equipment e ON e.id=ee.equipment_id
               WHERE ee.exercise_id=? ORDER BY e.slug""",
            (int(exercise_id),),
        ).fetchall()
        instructions = connection.execute(
            """SELECT language, step_number, instruction FROM exercise_instructions
               WHERE exercise_id=? ORDER BY language, step_number""",
            (int(exercise_id),),
        ).fetchall()
        media = connection.execute(
            """SELECT media_type, source_name, source_url, license, attribution,
                      review_status FROM exercise_media
               WHERE exercise_id=? ORDER BY sort_order, id""",
            (int(exercise_id),),
        ).fetchall()
    result["muscles"] = [dict(x) for x in muscles]
    result["equipment"] = [dict(x) for x in equipment]
    result["instructions_fa"] = [dict(x) for x in instructions if x["language"] == "fa"]
    result["instructions_en"] = [dict(x) for x in instructions if x["language"] == "en"]
    result["media"] = [dict(x) for x in media]
    return result


def review_exercise(exercise_id: int, decision: str, reviewer_id: int, note: str = ""):
    """Apply one explicit decision to a draft and append its audit event.

    Returns False when the exercise is absent or no longer draft. There is no
    bulk action and no implicit promotion.
    """
    if decision not in {"approved", "archived"}:
        raise ValueError("decision must be approved or archived")
    if not int(reviewer_id):
        raise ValueError("reviewer_id is required")
    timestamp = now()
    with db() as connection:
        cursor = connection.execute(
            """UPDATE exercises SET status=?, updated_at=?
               WHERE id=? AND status='draft'""",
            (decision, timestamp, int(exercise_id)),
        )
        if cursor.rowcount != 1:
            return False
        connection.execute(
            """INSERT INTO exercise_review_events
               (exercise_id, reviewer_id, decision, note, created_at)
               VALUES(?,?,?,?,?)""",
            (int(exercise_id), int(reviewer_id), decision, str(note or "")[:1000], timestamp),
        )
    return True
