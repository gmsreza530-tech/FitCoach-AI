"""Calendar-aware workout scheduling and conservative recovery-overlap checks."""
from __future__ import annotations

import json
import re
import unicodedata
from typing import Any

WEEKDAYS = (
    "saturday", "sunday", "monday", "tuesday",
    "wednesday", "thursday", "friday",
)
WEEKDAY_FA = {
    "saturday": "شنبه", "sunday": "یکشنبه", "monday": "دوشنبه",
    "tuesday": "سه‌شنبه", "wednesday": "چهارشنبه",
    "thursday": "پنجشنبه", "friday": "جمعه",
}
_ALIASES = {
    "شنبه": "saturday", "sat": "saturday", "saturday": "saturday",
    "یکشنبه": "sunday", "يکشنبه": "sunday", "یک شنبه": "sunday",
    "sun": "sunday", "sunday": "sunday",
    "دوشنبه": "monday", "mon": "monday", "monday": "monday",
    "سهشنبه": "tuesday", "سه شنبه": "tuesday", "سه‌شنبه": "tuesday",
    "tue": "tuesday", "tuesday": "tuesday",
    "چهارشنبه": "wednesday", "چهار شنبه": "wednesday",
    "wed": "wednesday", "wednesday": "wednesday",
    "پنجشنبه": "thursday", "پنج شنبه": "thursday",
    "پنج‌شنبه": "thursday", "thu": "thursday", "thursday": "thursday",
    "جمعه": "friday", "fri": "friday", "friday": "friday",
}
_UNKNOWN = {"", "نامشخص", "فرقی ندارد", "بعداً", "unknown", "none", "null", "ندارم"}


def _normalize_label(value: Any) -> str:
    text = unicodedata.normalize("NFKC", str(value or "")).strip().lower()
    return re.sub(r"\s+", " ", text.replace("\u200c", " "))


def parse_training_weekdays(value: Any, expected_sessions: int | None = None) -> list[str] | None:
    """Parse Persian/English weekdays; return canonical Iranian week order."""
    if value in (None, ""):
        return None
    if isinstance(value, str):
        raw = value.strip()
        if _normalize_label(raw) in _UNKNOWN:
            return None
        try:
            decoded = json.loads(raw)
            if isinstance(decoded, list):
                value = decoded
            else:
                value = re.split(r"[,،;؛\n]+", raw)
        except (TypeError, ValueError):
            value = re.split(r"[,،;؛\n]+", raw)
    if not isinstance(value, (list, tuple, set)):
        raise ValueError("روزهای تمرین باید به‌صورت فهرست روزهای هفته ثبت شوند.")
    selected = []
    for item in value:
        label = _normalize_label(item)
        canonical = _ALIASES.get(label) or _ALIASES.get(label.replace(" ", ""))
        if canonical is None:
            raise ValueError(f"نام روز تمرین معتبر نیست: {item}")
        if canonical in selected:
            raise ValueError(f"روز تمرین تکراری است: {WEEKDAY_FA[canonical]}")
        selected.append(canonical)
    if not 1 <= len(selected) <= 7:
        raise ValueError("تعداد روزهای تمرین باید بین ۱ تا ۷ باشد.")
    if expected_sessions is not None:
        normalized_count = str(expected_sessions).translate(
            str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
        )
        try:
            expected_count = int(normalized_count)
        except (TypeError, ValueError) as exc:
            raise ValueError("تعداد جلسات پروفایل معتبر نیست.") from exc
        if len(selected) != expected_count:
            raise ValueError(
                f"باید دقیقاً {expected_count} روز انتخاب کنی؛ {len(selected)} روز وارد شده است."
            )
    return [day for day in WEEKDAYS if day in selected]


def canonical_weekday(value: Any) -> str | None:
    label = _normalize_label(value)
    return _ALIASES.get(label) or _ALIASES.get(label.replace(" ", ""))


def validate_session_weekdays(profile: dict, sessions: list[dict]) -> list[str] | None:
    """Require each generated session to map one-to-one to the athlete's declared days."""
    raw_weekdays = profile.get("training_weekdays")
    if raw_weekdays in (None, "", []):
        return None
    expected_sessions = profile.get("days")
    expected = parse_training_weekdays(raw_weekdays, expected_sessions)
    if not expected:
        return None
    if len(sessions) != len(expected):
        raise ValueError("تعداد جلسات برنامه با روزهای تمرین ثبت‌شده در پروفایل یکسان نیست.")
    actual = []
    for session in sessions:
        if not isinstance(session, dict):
            raise ValueError("ساختار یکی از جلسات برنامه معتبر نیست.")
        weekday = canonical_weekday(session.get("weekday"))
        if weekday is None:
            raise ValueError("برای هر جلسه باید weekday معتبر و مطابق برنامه هفتگی ثبت شود.")
        if weekday in actual:
            raise ValueError(f"روز تقویمی {WEEKDAY_FA[weekday]} در برنامه تکراری است.")
        actual.append(weekday)
    if set(actual) != set(expected):
        raise ValueError("روزهای تقویمی برنامه با روزهای تمرین ثبت‌شده در پروفایل مطابقت ندارند.")
    return actual


def audit_calendar_recovery(profile: dict, sessions: list[dict]) -> list[str]:
    """Warn when the same muscle is programmed on adjacent calendar days.

    This is a conservative screening signal, not a physiological recovery verdict:
    session time, effort, exercise dose and individual recovery are not known here.
    """
    raw_weekdays = profile.get("training_weekdays")
    if raw_weekdays in (None, "", []):
        return []
    try:
        weekdays = validate_session_weekdays(profile, sessions)
    except (TypeError, ValueError):
        return ["روزهای تقویمی برنامه با پروفایل معتبر نیست؛ فاصله ریکاوری تقویمی قابل ارزیابی نیست."]
    if not weekdays:
        return []
    if len(sessions) != len(weekdays):
        return ["تعداد جلسات برنامه با روزهای تمرین ثبت‌شده در پروفایل یکسان نیست؛ تطبیق تقویمی انجام نشد."]
    mapped: dict[str, set[str]] = {}
    seen = set()
    for session in sessions:
        weekday = session.get("weekday")
        canonical = canonical_weekday(weekday)
        if canonical is None or canonical in seen:
            return ["روز تقویمی هر جلسه مشخص یا یکتا نیست؛ فاصله ریکاوری تقویمی قابل ارزیابی نیست."]
        seen.add(canonical)
        muscles = set()
        for exercise in session.get("exercises", []):
            if isinstance(exercise, dict):
                muscles.update(str(m).strip().lower() for m in exercise.get("muscle_groups", []) if str(m).strip())
        mapped[canonical] = muscles
    if seen != set(weekdays):
        return ["روزهای تقویمی برنامه با روزهای تمرین ثبت‌شده در پروفایل مطابقت ندارند."]
    ordered_sessions = sorted(mapped, key=WEEKDAYS.index)
    warnings = []
    all_muscles = set().union(*(mapped[d] for d in ordered_sessions))
    for muscle in sorted(all_muscles):
        active_days = [day for day in ordered_sessions if muscle in mapped[day]]
        if len(active_days) < 2:
            continue
        for index, first in enumerate(active_days):
            second = active_days[(index + 1) % len(active_days)]
            gap = (WEEKDAYS.index(second) - WEEKDAYS.index(first)) % 7
            if gap == 1:
                warnings.append(
                    f"عضله «{muscle}» در دو روز تقویمی متوالی ({WEEKDAY_FA[first]} و "
                    f"{WEEKDAY_FA[second]}) درگیر شده است. این هم‌پوشانی ممکن است فرصت ریکاوری را "
                    "محدود کند؛ حجم مستقیم/غیرمستقیم، شدت، RIR و وضعیت ورزشکار را مربی بررسی کند."
                )
    return warnings
