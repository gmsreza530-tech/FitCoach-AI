"""Deterministic access to the reviewed exercise catalog.

Only approved exercises are eligible. This module is deliberately read-only:
seeding and review/promotion remain separate administrative operations.
"""
from __future__ import annotations

from typing import Any

from fitcoach.db import db

_MUSCLE_GROUPS = {
    "chest": "chest", "lats": "back", "upper_back": "back",
    "rear_delts": "shoulders", "front_delts": "shoulders",
    "side_delts": "shoulders", "triceps": "triceps",
    "biceps": "biceps", "forearms": "biceps", "quadriceps": "quadriceps",
    "hamstrings": "hamstrings", "glutes": "glutes", "calves": "calves",
    "erectors": "back", "abs": "core", "obliques": "core",
    "adductors": "quadriceps", "abductors": "glutes", "traps": "back",
    "full_body": "core",
}

_EQUIPMENT_TERMS = {
    "barbell": ("barbell", "هالتر"),
    "dumbbell": ("dumbbell", "دمبل"),
    "machine": ("machine", "دستگاه"),
    "cable": ("cable", "سیمکش", "سیم‌کش", "کابل"),
    "bodyweight": ("bodyweight", "وزن بدن", "بدون وسیله"),
    "medicine_ball": ("medicine ball", "توپ پزشکی"),
    "bench": ("bench", "نیمکت"),
    "pullup_bar": ("pull-up bar", "pullup bar", "بارفیکس"),
    "smith_machine": ("smith", "اسمیت"),
    "kettlebell": ("kettlebell", "کتلبل", "کتل‌بل"),
    "resistance_band": ("resistance band", "کش مقاومتی", "کش"),
    "box": ("plyometric box", "باکس"),
    "ez_bar": ("ez bar", "هالتر ez", "میله ez"),
    "trap_bar": ("trap bar", "ترپبار", "ترپ‌بار"),
    "dip_bars": ("dip bars", "پارالل"),
}

def _equipment_slugs(value: Any) -> set[str]:
    """Translate explicit profile equipment into a conservative allow-list."""
    text = str(value or "").casefold()
    if not text.strip():
        return set()
    if any(term in text for term in ("full gym", "gym", "باشگاه کامل", "باشگاه")):
        return set(_EQUIPMENT_TERMS)
    return {slug for slug, terms in _EQUIPMENT_TERMS.items()
            if any(term in text for term in terms)}


def _experience_level(value: Any) -> str:
    text = str(value or "").casefold()
    if "advanced" in text or "پیشرفته" in text:
        return "advanced"
    if "intermediate" in text or "متوسط" in text:
        return "intermediate"
    return "beginner"


def select_approved_exercises(profile: dict[str, Any], limit: int = 80) -> list[dict[str, Any]]:
    """Return approved, equipment-compatible, level-compatible, safe-pattern candidates.

    Unknown/unspecified equipment yields no candidates rather than assuming access.
    blocked_patterns is produced by the deterministic safety engine, not the LLM.
    """
    profile = profile or {}
    allowed_equipment = _equipment_slugs(profile.get("equipment"))
    if not allowed_equipment:
        return []
    level = _experience_level(profile.get("experience"))
    level_rank = {"beginner": 0, "intermediate": 1, "advanced": 2}
    blocked = set((profile.get("safety_context") or {}).get("blocked_patterns") or [])
    limit = max(1, min(int(limit), 200))
    with db() as connection:
        rows = connection.execute("""
            SELECT e.id, e.slug, e.name_fa, e.name_en, e.description_fa,
                   e.description_en, e.difficulty, e.exercise_type, e.movement_pattern,
                   eq.slug AS equipment_slug, em.role AS muscle_role, m.slug AS muscle_slug,
                   ei.instruction AS instruction_fa
            FROM exercises e
            JOIN exercise_equipment ee ON ee.exercise_id=e.id
            JOIN equipment eq ON eq.id=ee.equipment_id
            LEFT JOIN exercise_muscles em ON em.exercise_id=e.id
            LEFT JOIN muscles m ON m.id=em.muscle_id
            LEFT JOIN exercise_instructions ei
              ON ei.exercise_id=e.id AND ei.language='fa' AND ei.step_number=1
            WHERE e.status='approved' AND ee.requirement='required'
            ORDER BY e.id, eq.slug, em.role, m.slug
        """).fetchall()
    grouped: dict[int, dict[str, Any]] = {}
    for row in rows:
        item = grouped.setdefault(int(row["id"]), {
            "id": int(row["id"]), "slug": row["slug"],
            "name_fa": row["name_fa"], "name_en": row["name_en"],
            "description_fa": row["description_fa"], "description_en": row["description_en"],
            "difficulty": row["difficulty"], "exercise_type": row["exercise_type"],
            "movement_pattern": row["movement_pattern"], "equipment": set(),
            "muscles": [], "instructions_fa": row["instruction_fa"] or "",
        })
        item["equipment"].add(row["equipment_slug"])
        if row["muscle_slug"]:
            item["muscles"].append({
                "slug": row["muscle_slug"],
                "group": _MUSCLE_GROUPS.get(row["muscle_slug"], "core"),
                "role": row["muscle_role"] or "secondary",
            })
    selected = []
    for item in grouped.values():
        if item["movement_pattern"] in blocked:
            continue
        if not item["equipment"].issubset(allowed_equipment):
            continue
        difficulty = item["difficulty"]
        if difficulty != "all" and difficulty not in level_rank:
            continue
        if difficulty != "all" and level_rank[difficulty] > level_rank[level]:
            continue
        primary = next((m for m in item["muscles"] if m["role"] == "primary"), None)
        if not primary:
            continue
        item["primary_muscle"] = primary["group"]
        item["muscle_groups"] = list(dict.fromkeys(m["group"] for m in item["muscles"]))
        item["equipment"] = sorted(item["equipment"])
        selected.append(item)
        if len(selected) >= limit:
            break
    return selected