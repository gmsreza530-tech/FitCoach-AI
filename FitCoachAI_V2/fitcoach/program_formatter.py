"""Structured workout validation and deterministic Persian Telegram rendering."""
from __future__ import annotations

import json
import logging
import re
import unicodedata
from typing import Any, Dict, List
from fitcoach.training_schedule import audit_calendar_recovery, canonical_weekday, validate_session_weekdays, WEEKDAY_FA

logger = logging.getLogger(__name__)

MOVEMENT_PATTERNS = {
    "horizontal_push", "vertical_push", "horizontal_pull", "vertical_pull",
    "squat", "hinge", "lunge", "isolation", "core", "carry", "power",
}
MUSCLE_GROUPS = {
    "chest", "back", "shoulders", "triceps", "biceps", "quadriceps",
    "hamstrings", "glutes", "calves", "core",
}
# Common model-generated anatomical labels mapped to canonical training categories.
# Unknown labels remain hard validation failures.
MUSCLE_GROUP_ALIASES = {
    "lower back": "back", "upper back": "back", "lats": "back",
    "latissimus dorsi": "back", "erector spinae": "back",
    "pecs": "chest", "pectorals": "chest",
    "delts": "shoulders", "deltoids": "shoulders",
    "quads": "quadriceps",
    "abs": "core", "abdominal": "core", "abdominals": "core", "obliques": "core",
    "glute": "glutes", "gluteus maximus": "glutes",
}


def _canonical_muscle_group(value: Any) -> str:
    muscle = str(value or "").strip().casefold()
    return MUSCLE_GROUP_ALIASES.get(muscle, muscle)
PUSH_PATTERNS = {"horizontal_push", "vertical_push"}
PULL_PATTERNS = {"horizontal_pull", "vertical_pull"}
MULTI_JOINT_PATTERNS = {
    "horizontal_push", "vertical_push", "horizontal_pull", "vertical_pull",
    "squat", "hinge", "lunge", "carry", "power",
}
EXERCISE_NAME_FIXES = {
    "پرس دمبل زیر سینه": "پرس زیرسینه دمبل",
    "پرس پا (Leg Extension)": "جلوپا دستگاه (Leg Extension)",
    "بارفیکس دمبل": "زیربغل دمبل تک‌دست",
    "بارفیکس دمبل خم": "زیربغل دمبل خم",
    "کابل ردیف نشسته": "قایقی سیم‌کش نشسته",
    "خم شدن پا با دستگاه": "پشت پا دستگاه",
    "کال‌ف ایستاده": "ساق پا ایستاده",
    "ددلیفت رومانی": "ددلیفت رومانیایی",
}


def _canonical_exercise_name(value: Any) -> str:
    name = str(value or "").strip()
    return EXERCISE_NAME_FIXES.get(name, name)


ADVANCED_BEGINNER_BLOCKLIST = (
    "weighted pull", "بارفیکس با وزنه", "muscle-up", "ماسل‌آپ",
    "snatch", "اسنچ", "clean and jerk", "کلین اند جرک",
)


class WorkoutFormatError(ValueError):
    """Raised when an AI workout payload is incomplete or fails a hard quality rule."""


def _clean(value: Any, field: str, *, required: bool = True, max_length: int = 500) -> str:
    if value is None:
        value = ""
    text = str(value).strip()
    if required and not text:
        raise WorkoutFormatError(f"فیلد «{field}» خالی است.")
    if len(text) > max_length:
        text = text[:max_length].rstrip()
    return text


def _digits(value: Any) -> str:
    text = str(value)
    return text.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))


def _number(value: Any, field: str, low: int, high: int) -> int:
    """Parse one integer only; reject ranges or extra numbers in scalar fields."""
    normalized = _digits(value).strip()
    match = re.fullmatch(r"(\d+)(?:\s*(?:ثانیه|second|seconds|sec))?", normalized, re.IGNORECASE)
    if not match:
        raise WorkoutFormatError(f"مقدار «{field}» باید یک عدد صحیح باشد؛ بازه یا متن اضافی پذیرفته نیست.")
    number = int(match.group(1))
    if not low <= number <= high:
        raise WorkoutFormatError(f"مقدار «{field}» باید بین {low} و {high} باشد.")
    return number


def _validate_reps(value: Any, exercise_name: str) -> str:
    """Accept a numeric rep target/range or an explicit AMRAP prescription."""
    reps = _clean(value, "تکرار", max_length=40)
    normalized = _digits(reps).lower().replace("–", "-").replace("—", "-")
    # Accept only an explicit numeric target/range or a standalone AMRAP term.
    # Substring matching previously let malformed prescriptions pass.
    if normalized in {"amrap", "تا ناتوانی", "حداکثر تکرار"}:
        return reps
    match = re.fullmatch(
        r"\s*(\d{1,3})(?:\s*(?:-|تا)\s*(\d{1,3}))?\s*(?:تکرار|reps?)?\s*",
        normalized,
        flags=re.IGNORECASE,
    )
    if not match:
        raise WorkoutFormatError(
            f"تجویز تکرار برای حرکت «{exercise_name}» باید یک عدد، بازه مشخص یا AMRAP مستقل باشد."
        )
    low = int(match.group(1))
    high = int(match.group(2)) if match.group(2) else low
    if not 1 <= low <= 100 or not 1 <= high <= 100:
        raise WorkoutFormatError(f"تکرار حرکت «{exercise_name}» باید بین ۱ تا ۱۰۰ باشد.")
    if low > high:
        raise WorkoutFormatError(f"بازه تکرار حرکت «{exercise_name}» معکوس است.")
    return reps

def _extract_json(payload: Any) -> Dict[str, Any]:
    """Extract one JSON object and log safe parser diagnostics, never raw content."""
    if isinstance(payload, dict):
        return payload
    if not isinstance(payload, str):
        logger.warning(
            "Workout JSON parse failed: reason=non_string_payload payload_type=%s",
            type(payload).__name__,
        )
        raise WorkoutFormatError("خروجی برنامه ساختار معتبری ندارد.")

    text = payload.strip()
    had_fence = bool(re.match(r"^\s*\x60\x60\x60(?:json)?\s*", text, flags=re.IGNORECASE))
    text = re.sub(r"^\s*\x60\x60\x60(?:json)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*\x60\x60\x60\s*$", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        logger.warning(
            "Workout JSON parse failed: reason=object_not_found payload_chars=%d had_markdown_fence=%s starts_with_object=%s",
            len(payload), had_fence, text.startswith("{"),
        )
        raise WorkoutFormatError("ساختار JSON برنامه پیدا نشد.")
    candidate = text[start:end + 1]
    try:
        data = json.loads(candidate)
    except json.JSONDecodeError as exc:
        # Repair syntax only. Repaired data still goes through the same strict
        # workout validation and approved-catalog binding as normal model output.
        try:
            from json_repair import repair_json
            repaired = repair_json(candidate, return_objects=True)
        except Exception as repair_error:
            logger.warning(
                "Workout JSON repair failed: repair_error_type=%s",
                type(repair_error).__name__,
            )
            repaired = None

        if isinstance(repaired, dict) and repaired:
            logger.warning(
                "Workout JSON syntax repaired: payload_chars=%d candidate_chars=%d original_line=%d original_column=%d",
                len(payload), len(candidate), exc.lineno, exc.colno,
            )
            return repaired

        # Never log model output: it may contain private athlete information.
        logger.warning(
            "Workout JSON parse failed: reason=json_decode_error payload_chars=%d candidate_chars=%d line=%d column=%d position=%d decoder_message=%s had_prefix=%s had_suffix=%s",
            len(payload), len(candidate), exc.lineno, exc.colno, exc.pos,
            exc.msg[:120], bool(text[:start].strip()), bool(text[end + 1:].strip()),
        )
        raise WorkoutFormatError(
            f"ساختار برنامه قابل خواندن نیست (خطای نحوی JSON در خط {exc.lineno}، ستون {exc.colno}: {exc.msg})."
        ) from exc
    if not isinstance(data, dict):
        logger.warning(
            "Workout JSON parse failed: reason=root_not_object payload_chars=%d",
            len(payload),
        )
        raise WorkoutFormatError("ریشه برنامه باید یک شیء JSON باشد.")
    return data


def _profile_days(profile: Dict[str, Any]) -> int | None:
    value = profile.get("days")
    if value in (None, ""):
        return None
    match = re.search(r"\d+", _digits(value))
    if not match:
        return None
    days = int(match.group())
    return days if 1 <= days <= 7 else None


def _is_beginner(profile: Dict[str, Any]) -> bool:
    level = _digits(profile.get("experience", "")).lower()
    return "beginner" in level or "مبتدی" in level or "تازه‌کار" in level


def build_workout_generation_contract(profile: Dict[str, Any] | None = None) -> str:
    """Build the model's pre-generation contract from the same rules used by validation."""
    profile = profile or {}
    safety = profile.get("safety_context") or {}
    expected_days = _profile_days(profile)
    review_required = bool(safety.get("requires_coach_review"))
    minimum_exercises = 1 if review_required else (4 if expected_days is not None and expected_days >= 3 else 3)
    blocked = sorted(set(safety.get("blocked_patterns") or []))
    patterns = ", ".join(sorted(MOVEMENT_PATTERNS))
    muscles = ", ".join(sorted(MUSCLE_GROUPS))
    lines = [
        "قرارداد قطعی پیش از تولید؛ این قواعد از همان اعتبارسنج نهایی برنامه استخراج شده‌اند و باید قبل از نوشتن JSON رعایت شوند.",
        "خروجی باید دقیقاً یک شیء JSON باشد؛ هیچ متن یا Markdown بیرون JSON ننویس.",
        "ریشه JSON باید کلیدهای title, goal, warmup, weekly_schedule, cooldown, general_notes, medical_cautions, adaptation_notes را داشته باشد.",
        "هر جلسه باید day, focus, exercises داشته باشد؛ dayها یکتا باشند.",
        f"هر جلسه باید بین {minimum_exercises} تا ۱۰ حرکت داشته باشد؛ حرکت تکراری در یک جلسه ممنوع است.",
        "هر حرکت باید name, movement_pattern, muscle_groups, primary_muscle, skill_level, sets, reps, rest, rir, note داشته باشد.",
        f"movement_pattern فقط یکی از این مقادیر است: {patterns}.",
        f"muscle_groups فقط از این مقادیر انتخاب شود: {muscles} و باید آرایه غیرخالی باشد.",
        "از نام‌های ناحیه‌ای مثل lower back یا upper back استفاده نکن؛ برای همه بخش‌های پشت فقط back بنویس. abs و obliques برابر core هستند؛ quads برابر quadriceps و delts برابر shoulders است.",
        "primary_muscle باید دقیقاً یک مقدار معتبر و عضو همان muscle_groups باشد.",
        "skill_level فقط beginner یا intermediate یا advanced باشد.",
        "sets عدد صحیح ۱ تا ۶؛ rest عدد صحیح ثانیه ۳۰ تا ۶۰۰؛ rir عدد صحیح ۰ تا ۵ باشد.",
        "reps فقط یک عدد یا بازه صعودی ۱ تا ۱۰۰ یا AMRAP مستقل یا «تا ناتوانی» یا «حداکثر تکرار» باشد؛ عدد یا متن اضافه ممنوع است.",
        "مجموع ست‌های کاری هر جلسه نباید از ۴۰ بیشتر شود.",
        "adaptation_notes باید آرایه‌ای شامل ۱ تا ۵ رشته غیرخالی باشد؛ فقط داده‌های واقعی پروفایل و سوابق را ذکر کن و در نبود داده صریحاً اعلام کن.",
        f"الگوهای حرکتی ممنوع این ورزشکار: {', '.join(blocked) if blocked else 'هیچ الگوی ممنوعی در safety_context ثبت نشده است'}. هیچ‌کدام را استفاده نکن.",
        "اگر focus شامل Push است، الگوی کششی در همان جلسه نگذار؛ اگر focus شامل Pull است، الگوی فشاری در همان جلسه نگذار.",
        "برای ورزشکار مبتدی حرکت پیشرفته یا حرکات weighted pull-up، muscle-up، snatch و clean and jerk انتخاب نکن.",
        "در پروفایل‌های ۳ جلسه یا بیشتر، پوشش هفتگی chest, back, shoulders, quadriceps, hamstrings, glutes, core الزامی است؛ مگر اینکه تمام الگوهای فشار و کشش بالاتنه مسدود باشند که در آن صورت هشدار بازبینی تخصصی را در medical_cautions ثبت کن.",
        "برای درد فعال یا محدودیت، ایمنی بر تعداد حرکت و حجم اولویت دارد؛ هیچ حرکت یا توصیه‌ای برای تمرین با درد پیشنهاد نده.",
        "هشدارهای حجم یا استراحت کوتاه را به‌عنوان هشدار بازبینی در نظر بگیر، نه مجوز عبور از محدودیت‌های سخت بالا.",
    ]
    if expected_days is not None:
        lines.append(f"weekly_schedule باید دقیقاً {expected_days} جلسه داشته باشد؛ روز استراحت را به‌عنوان جلسه درج نکن.")
    else:
        lines.append("تعداد جلسات هفتگی معتبر نیست؛ تعداد را حدس نزن و به‌جای ساخت برنامه سؤال روشن‌کننده بپرس.")
    try:
        from fitcoach.training_schedule import parse_training_weekdays, WEEKDAY_FA
        weekdays = parse_training_weekdays(profile.get("training_weekdays"), expected_days)
    except (TypeError, ValueError):
        weekdays = None
    if weekdays:
        lines.append(
            "روزهای تقویمی مجاز دقیقاً این‌ها هستند: "
            + "، ".join(WEEKDAY_FA[day] for day in weekdays)
            + "؛ فیلد weekday هر جلسه باید یکی از این روزها باشد و هر روز دقیقاً یک بار بیاید."
        )
    else:
        lines.append("روز تقویمی ثبت نشده؛ weekday نساز و فاصله ریکاوری تقویمی را حدس نزن.")
    if safety.get("pain_signal") and safety.get("needs_clarification"):
        lines.append("توقف ایمنی: محل یا وضعیت درد روشن نیست؛ برنامه تمرینی تولید نکن و فقط سؤال روشن‌کننده درباره محل و وضعیت فعلی درد بپرس.")
    return "\n".join(f"- {line}" for line in lines)


def parse_workout_plan(payload: Any) -> Dict[str, Any]:
    """Return the JSON object using the same tolerant extraction as validation."""
    return _extract_json(payload)


def validate_workout_plan(payload: Any, profile: Dict[str, Any] | None = None) -> List[str]:
    """Apply deterministic structural and basic programming checks.

    Hard failures prevent the plan from being delivered. Warnings require coach review.
    This is a rule-based quality gate, not a clinical or evidence-grading system.
    """
    data = _extract_json(payload)
    profile = profile or {}
    safety_context = profile.get("safety_context") or {}
    if safety_context.get("pain_signal") and safety_context.get("needs_clarification"):
        raise WorkoutFormatError(
            "محل درد یا وضعیت آن مشخص نیست؛ برای جلوگیری از پیشنهاد حرکت نامناسب، "
            "برنامه خودکار ساخته نشد. محل دقیق درد و وضعیت فعلی آن باید روشن شود."
        )
    adaptation_notes = data.get("adaptation_notes")
    if not isinstance(adaptation_notes, list) or not 1 <= len(adaptation_notes) <= 5:
        raise WorkoutFormatError(
            "بخش توضیح تطبیق با سوابق (۱ تا ۵ نکته) وجود ندارد یا معتبر نیست."
        )
    if any(not isinstance(note, str) or not note.strip() for note in adaptation_notes):
        raise WorkoutFormatError("توضیح تطبیق با سوابق نباید خالی باشد.")
    days = data.get("weekly_schedule")
    if not isinstance(days, list) or not 1 <= len(days) <= 7:
        raise WorkoutFormatError("تعداد روزهای برنامه باید بین ۱ تا ۷ باشد.")

    expected_days = _profile_days(profile)
    if expected_days is not None and len(days) != expected_days:
        raise WorkoutFormatError(
            f"تعداد جلسات برنامه ({len(days)}) با پروفایل ورزشکار ({expected_days}) یکسان نیست."
        )

    try:
        validate_session_weekdays(profile, days)
    except (TypeError, ValueError) as exc:
        raise WorkoutFormatError(str(exc)) from exc

    beginner = _is_beginner(profile)
    warnings: List[str] = []
    weekly_sets: Dict[str, int] = {}
    weekly_primary_sets: Dict[str, int] = {}
    # Fractional set estimates count a primary muscle as 1.0 and each
    # declared secondary muscle as 0.5. This is an estimate, not a hard
    # physiological truth; it is used only for cautious review warnings.
    weekly_fractional_sets: Dict[str, float] = {}

    seen_days = set()
    for day_index, day in enumerate(days, start=1):
        if not isinstance(day, dict):
            raise WorkoutFormatError(f"اطلاعات روز {day_index} معتبر نیست.")
        day_name = _clean(day.get("day") or f"روز {day_index}", "نام روز", max_length=80)
        normalized_day_name = re.sub(r"\s+", " ", _digits(day_name).casefold()).strip()
        if normalized_day_name in seen_days:
            raise WorkoutFormatError(f"نام روز «{day_name}» در برنامه تکراری است؛ هر جلسه باید شناسه روز متمایز داشته باشد.")
        seen_days.add(normalized_day_name)
        focus = _clean(day.get("focus"), "تمرکز روز", required=False, max_length=140).lower()
        exercises = day.get("exercises")
        safety_context = profile.get("safety_context") or {}
        # A constrained plan may deliberately use fewer movements; do not force filler.
        review_required = bool(safety_context.get("requires_coach_review"))
        minimum_exercises = 1 if review_required else (4 if expected_days is not None and expected_days >= 3 else 3)
        if not isinstance(exercises, list) or not minimum_exercises <= len(exercises) <= 10:
            raise WorkoutFormatError(
                f"روز «{day_name}» برای این پروفایل باید بین {minimum_exercises} تا ۱۰ حرکت داشته باشد؛ "
                "برنامه تک‌حرکتی یا بیش‌ازحد شلوغ قابل ارسال نیست."
            )

        seen_names = set()
        day_patterns: List[str] = []
        daily_working_sets = 0
        session_fractional_sets: Dict[str, float] = {}
        short_rest_multi_joint: List[str] = []
        for ex_index, exercise in enumerate(exercises, start=1):
            if not isinstance(exercise, dict):
                raise WorkoutFormatError(f"حرکت {ex_index} در {day_name} معتبر نیست.")
            name = _canonical_exercise_name(_clean(exercise.get("name"), "نام حرکت", max_length=120))
            exercise["name"] = name
            normalized_name = re.sub(r"[^a-z0-9آ-ی]", "", unicodedata.normalize("NFKC", name).lower())
            if normalized_name in seen_names:
                raise WorkoutFormatError(f"حرکت «{name}» در روز «{day_name}» تکراری است.")
            seen_names.add(normalized_name)

            pattern = _clean(exercise.get("movement_pattern"), "الگوی حرکتی", max_length=40).lower()
            if pattern not in MOVEMENT_PATTERNS:
                raise WorkoutFormatError(f"الگوی حرکتی «{pattern}» برای حرکت «{name}» معتبر نیست.")
            day_patterns.append(pattern)

            muscles = exercise.get("muscle_groups")
            if not isinstance(muscles, list) or not muscles:
                raise WorkoutFormatError(f"عضلات هدف حرکت «{name}» مشخص نشده‌اند.")
            canonical_muscles = [_canonical_muscle_group(muscle) for muscle in muscles]
            invalid_muscles = [
                original for original, canonical in zip(muscles, canonical_muscles)
                if canonical not in MUSCLE_GROUPS
            ]
            if invalid_muscles:
                raise WorkoutFormatError(
                    f"گروه عضلانی نامعتبر در حرکت «{name}»: {invalid_muscles[0]}"
                )
            # Normalize known synonyms once so volume and coverage use canonical groups.
            muscles = list(dict.fromkeys(canonical_muscles))
            exercise["muscle_groups"] = muscles
            sets = _number(exercise.get("sets"), "ست", 1, 6)
            exercise["sets"] = sets
            exercise["reps"] = _validate_reps(exercise.get("reps"), name)
            rest = _number(exercise.get("rest"), "استراحت (ثانیه)", 30, 600)
            exercise["rest"] = rest
            if pattern in MULTI_JOINT_PATTERNS and rest < 90:
                short_rest_multi_joint.append(f"{name} ({rest} ثانیه)")
            if exercise.get("rir") in (None, ""):
                raise WorkoutFormatError(f"RIR حرکت «{name}» مشخص نشده است؛ برای کنترل شدت باید مقدار ۰ تا ۵ ثبت شود.")
            exercise["rir"] = _number(exercise.get("rir"), "RIR", 0, 5)

            skill = _clean(exercise.get("skill_level"), "سطح مهارت حرکت", max_length=20).lower()
            if skill not in {"beginner", "intermediate", "advanced"}:
                raise WorkoutFormatError(f"سطح مهارت حرکت «{name}» معتبر نیست.")
            if beginner and (skill == "advanced" or any(token in name.lower() for token in ADVANCED_BEGINNER_BLOCKLIST)):
                raise WorkoutFormatError(
                    f"حرکت «{name}» برای پروفایل مبتدی به‌عنوان حرکت پیشرفته علامت‌گذاری شده است."
                )

            daily_working_sets += sets
            normalized_muscles = set(muscles)
            for muscle in normalized_muscles:
                weekly_sets[muscle] = weekly_sets.get(muscle, 0) + sets

            # Secondary muscles contribute to coverage, but their full set count
            # must not be treated as direct volume. Count only explicit primary roles.
            primary_muscle = exercise.get("primary_muscle")
            if primary_muscle in (None, ""):
                raise WorkoutFormatError(
                    f"عضله اصلی حرکت «{name}» مشخص نشده است؛ برای محاسبه حجم مستقیم باید دقیقاً یک primary_muscle ثبت شود."
                )
            primary_key = _canonical_muscle_group(primary_muscle)
            exercise["primary_muscle"] = primary_key
            if primary_key not in MUSCLE_GROUPS or primary_key not in normalized_muscles:
                raise WorkoutFormatError(
                    f"عضله اصلی حرکت «{name}» باید یکی از عضلات معتبر همان حرکت باشد."
                )
            weekly_primary_sets[primary_key] = weekly_primary_sets.get(primary_key, 0) + sets
            for muscle in normalized_muscles:
                contribution = float(sets) if muscle == primary_key else sets * 0.5
                weekly_fractional_sets[muscle] = weekly_fractional_sets.get(muscle, 0.0) + contribution
                session_fractional_sets[muscle] = session_fractional_sets.get(muscle, 0.0) + contribution

        if short_rest_multi_joint:
            warnings.append(
                f"استراحت کمتر از ۹۰ ثانیه برای حرکت‌های چندمفصلی «{day_name}» ثبت شده است ("
                + "، ".join(short_rest_multi_joint)
                + "). این بازه ممکن است حفظ تکرار و حجم مؤثر ست‌های بعدی را دشوار کند؛ "
                "به‌ویژه در ست‌های نزدیک ناتوانی، استراحت را با هدف، عملکرد و توان ریکاوری ورزشکار بازبینی کن."
            )

        if daily_working_sets > 40:
            raise WorkoutFormatError(
                f"حجم روز «{day_name}» شامل {daily_working_sets} ست کاری است؛ "
                "این حجم برای خروجی خودکار بیش‌ازحد بالاست و باید بازطراحی شود."
            )
        if daily_working_sets > 30:
            warnings.append(
                f"حجم روز «{day_name}» برابر {daily_working_sets} ست کاری است؛ "
                "مدت جلسه، کیفیت ست‌ها و ظرفیت ریکاوری باید توسط مربی بررسی شود."
            )
        concentrated_muscles = [
            f"{muscle}: {volume:g} ست کسری"
            for muscle, volume in session_fractional_sets.items()
            if volume > 11
        ]
        if concentrated_muscles:
            warnings.append(
                f"در جلسه «{day_name}» حجم یک‌جلسه‌ای بعضی عضلات از حدود ۱۱ ست کسری بیشتر است ("
                + "، ".join(concentrated_muscles)
                + "). این عدد سقف قطعی نیست؛ بازده افزایشی ممکن است کاهش یابد و توزیع حجم در هفته باید بررسی شود."
            )

        focus_is_push = "push" in focus or "فشار" in focus
        focus_is_pull = "pull" in focus or "کشش" in focus
        safety = profile.get("safety_context") or {}
        blocked_patterns = set(safety.get("blocked_patterns") or [])
        prohibited = blocked_patterns.intersection(day_patterns)
        if prohibited:
            raise WorkoutFormatError(
                f"روز «{day_name}» شامل الگوی حرکتی ممنوع به‌دلیل محدودیت ثبت‌شده است: {', '.join(sorted(prohibited))}."
            )

        if focus_is_push and any(pattern in PULL_PATTERNS for pattern in day_patterns):
            raise WorkoutFormatError(f"روز «{day_name}» با تمرکز Push شامل حرکت کششی است.")
        if focus_is_pull and any(pattern in PUSH_PATTERNS for pattern in day_patterns):
            raise WorkoutFormatError(f"روز «{day_name}» با تمرکز Pull شامل حرکت فشاری است.")
        if focus_is_pull and day_patterns.count("vertical_pull") > 1:
            warnings.append(f"در «{day_name}» بیش از یک حرکت کشش عمودی وجود دارد؛ تنوع و هم‌پوشانی بررسی شود.")

    safety_context = profile.get("safety_context") or {}
    if expected_days is not None and expected_days >= 3:
        required_muscles = {"chest", "back", "shoulders", "quadriceps", "hamstrings", "glutes", "core"}
        blocked = set(safety_context.get("blocked_patterns") or [])
        # If every upper-body push/pull pattern is medically restricted, do not
        # demand contraindicated muscle coverage; the remaining plan must still
        # cover the major lower-body and core groups and pass per-day checks.
        if PUSH_PATTERNS.union(PULL_PATTERNS).issubset(blocked):
            required_muscles.difference_update({"chest", "back", "shoulders"})
            warnings.append(
                "به‌دلیل محدودیت فعال الگوهای بالاتنه، پوشش کامل بالاتنه ممکن نیست؛ "
                "پیش از اجرای برنامه، مربی/متخصص باید جایگزین ایمن را بررسی کند."
            )
        missing_muscles = sorted(required_muscles - set(weekly_sets))
        if missing_muscles:
            raise WorkoutFormatError(
                "پوشش هفتگی عضلات اصلی ناقص است؛ این گروه‌ها در برنامه دیده نمی‌شوند: "
                + ", ".join(missing_muscles)
            )

    goal_text = str(profile.get("goal") or data.get("goal") or "").casefold()
    hypertrophy_goal = any(token in goal_text for token in (
        "حجم", "عضله سازی", "عضله‌سازی", "افزایش عضله", "hypertrophy", "muscle gain"
    ))
    if hypertrophy_goal and not safety_context.get("requires_coach_review"):
        below_reference = [
            f"{muscle}: {volume:g} ست کسری"
            for muscle, volume in weekly_fractional_sets.items()
            if 0 < volume < 10
        ]
        if below_reference:
            warnings.append(
                "حجم هفتگی تخمینی بعضی عضلات هدف کمتر از مرجع عمومی حدود ۱۰ ست است ("
                + "، ".join(below_reference)
                + "). این مرجع نسخه ثابت برای همه نیست؛ سطح، پاسخ فردی، سابقه تمرین و ریکاوری باید لحاظ شود."
            )

    high_volume = [
        f"{muscle}: {sets} ست مستقیم"
        for muscle, sets in weekly_primary_sets.items()
        if sets > 20
    ]
    if high_volume:
        warnings.append(
            "حجم هفتگی مستقیمِ ثبت‌شده برای بعضی عضلات از ۲۰ ست بیشتر است ("
            + "، ".join(high_volume)
            + "). ست‌های عضلات کمکی در این محاسبه دوباره‌شماری نشده‌اند؛ بازبینی مربی لازم است."
        )

    limitations = _clean(profile.get("limitations"), "محدودیت‌ها", required=False, max_length=350).lower()
    medication = _clean(profile.get("medication"), "دارو", required=False, max_length=200).lower()
    no_flags = {"", "خیر", "ندارد", "none", "no"}
    if limitations not in no_flags or medication not in no_flags:
        warnings.append("پروفایل شامل محدودیت پزشکی یا دارو است؛ برنامه باید پیش از اجرا توسط متخصص مربوطه بررسی شود.")
    safety = profile.get("safety_context") or {}
    if safety.get("requires_coach_review"):
        warnings.append("به‌دلیل درد، محدودیت یا داروی ثبت‌شده، بازبینی مربی/متخصص پیش از اجرا لازم است.")
    for item in safety.get("data_quality_warnings") or []:
        warnings.append("کیفیت داده: " + str(item)[:220])

    warnings.extend(audit_calendar_recovery(profile, days))
    return list(dict.fromkeys(warnings))


def format_workout_plan(payload: Any, profile: Dict[str, Any] | None = None) -> str:
    """Validate and render a stable, readable Persian workout plan."""
    data = _extract_json(payload)
    profile = profile or {}
    warnings = validate_workout_plan(data, profile)

    title = _clean(data.get("title") or "برنامه تمرینی هفتگی", "عنوان", max_length=100)
    goal = _clean(data.get("goal") or profile.get("goal") or "طبق پروفایل ثبت‌شده", "هدف", max_length=160)
    days = data["weekly_schedule"]
    lines: List[str] = [
        "🏋️‍♂️ برنامه تمرینی FitCoach AI",
        f"📌 {title}",
        f"🎯 هدف: {goal}",
    ]
    name = _clean(profile.get("name"), "نام ورزشکار", required=False, max_length=80)
    level = _clean(profile.get("experience"), "سطح", required=False, max_length=100)
    equipment = _clean(profile.get("equipment"), "تجهیزات", required=False, max_length=100)
    meta = [item for item in (f"👤 {name}" if name else "", f"📊 سطح: {level}" if level else "", f"🏟 تجهیزات: {equipment}" if equipment else "") if item]
    if meta:
        lines.extend(meta)

    # Show the exact athlete records supplied to the model so the athlete and
    # coach can verify the evidence used for personalization.
    training_history = str(profile.get("training_history") or "").strip()
    if training_history:
        evidence_lines = []
        capture = False
        for raw_line in training_history.splitlines():
            line = raw_line.strip()
            if not line:
                if capture:
                    break
                continue
            if line.startswith("تمرین‌های ثبت‌شده اخیر"):
                capture = True
                evidence_lines.append(line)
                continue
            if capture:
                if line.startswith(("تغذیه:", "اندازه‌گیری‌های اخیر", "چک‌این‌های اخیر", "یادداشت‌های ثبت پیشرفت", "آخرین برنامه")):
                    break
                if line.startswith("-"):
                    evidence_lines.append(line)
                    if len(evidence_lines) >= 7:
                        break
        for section in ("چک‌این‌های اخیر", "اندازه‌گیری‌های اخیر بدن"):
            for raw_line in training_history.splitlines():
                if raw_line.strip().startswith(section):
                    evidence_lines.append(raw_line.strip())
                    break
        if evidence_lines:
            lines.extend(["", "📊 داده‌های واقعی ثبت‌شده برای شخصی‌سازی"])
            lines.extend("• " + item[:260] for item in evidence_lines[:9])

    adaptation_notes = data.get("adaptation_notes") or []
    if isinstance(adaptation_notes, str):
        adaptation_notes = [adaptation_notes]
    if isinstance(adaptation_notes, list) and adaptation_notes:
        lines.extend(["", "🧠 منطق تطبیق برنامه با سوابق"])
        for item in adaptation_notes[:5]:
            note = _clean(item, "توضیح تطبیق", required=False, max_length=300)
            if note:
                lines.append("• " + note)

    warmup = _clean(data.get("warmup"), "گرم‌کردن", required=False, max_length=500)
    if warmup:
        lines.extend(["", "🔥 گرم‌کردن", warmup])

    for index, day in enumerate(days, start=1):
        day_name = _clean(day.get("day") or f"روز {index}", "نام روز", max_length=80)
        focus = _clean(day.get("focus"), "تمرکز روز", required=False, max_length=140)
        weekday = canonical_weekday(day.get("weekday"))
        calendar_label = f" | {WEEKDAY_FA[weekday]}" if weekday else ""
        exercises = day["exercises"]
        lines.extend(["", "━━━━━━━━━━━━", f"📅 {day_name}" + (f" | {focus}" if focus else "") + calendar_label])
        for ex_index, exercise in enumerate(exercises, start=1):
            ex_name = _clean(exercise.get("name"), "نام حرکت", max_length=120)
            sets = _clean(exercise.get("sets"), "ست", max_length=30).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))
            reps = _clean(exercise.get("reps"), "تکرار", max_length=40)
            rest_seconds = _number(exercise.get("rest"), "استراحت (ثانیه)", 30, 600)
            rest = f"{str(rest_seconds).translate(str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹'))} ثانیه"
            rir = _clean(exercise.get("rir"), "RIR", required=False, max_length=30).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))
            note = _clean(exercise.get("note"), "نکته اجرا", required=False, max_length=220)
            lines.append(f"{ex_index}. {ex_name}")
            lines.append(f"   • ست: {sets}  |  تکرار: {reps}")
            lines.append(f"   • استراحت: {rest}" + (f"  |  RIR: {rir}" if rir else ""))
            if note:
                note = note.replace("هشتن از زانوها", "زانوها در راستای پنجه پا حرکت کنند؛ دامنه بدون درد و کنترل‌شده باشد")
                lines.append(f"   • نکته اجرا: {note}")
        day_note = _clean(day.get("note"), "نکته روز", required=False, max_length=250)
        if day_note:
            lines.append(f"📝 نکته روز: {day_note}")

    cooldown = _clean(data.get("cooldown"), "سردکردن", required=False, max_length=400)
    general_notes = data.get("general_notes") or []
    cautions = data.get("medical_cautions") or []
    if isinstance(general_notes, str):
        general_notes = [general_notes]
    if isinstance(cautions, str):
        cautions = [cautions]
    if not isinstance(general_notes, list) or not isinstance(cautions, list):
        raise WorkoutFormatError("بخش نکات برنامه ساختار معتبری ندارد.")

    lines.extend(["", "━━━━━━━━━━━━", "📌 نکات مهم برنامه"])
    if cooldown:
        lines.append(f"🧘 سردکردن: {cooldown}")
    for note in general_notes[:8]:
        clean_note = _clean(note, "نکته", required=False, max_length=250)
        if clean_note:
            lines.append(f"• {clean_note}")
    for caution in cautions[:5]:
        clean_caution = _clean(caution, "هشدار", required=False, max_length=250)
        if clean_caution:
            lines.append(f"⚠️ {clean_caution}")
    if warnings:
        lines.extend(["", "⚠️ موارد نیازمند بازبینی مربی:"])
        lines.extend(f"• {warning}" for warning in warnings)
    lines.append("⛔ در صورت درد تیز، سرگیجه، درد قفسه سینه یا تنگی نفس، تمرین را متوقف کن و ارزیابی پزشکی بگیر.")
    lines.append("— FitCoach AI")
    return "\n".join(lines)
