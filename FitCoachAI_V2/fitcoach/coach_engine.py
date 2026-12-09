"""Deterministic safety and progression helpers for FitCoach AI.

This module is a conservative decision-support layer, not a medical diagnostic tool.
"""
from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional

PUSH_PULL_PATTERNS = {
    "horizontal_push", "vertical_push", "horizontal_pull", "vertical_pull"
}
NO_PAIN = ("بدون درد", "درد ندارم", "بدون درد و ناراحتی", "no pain", "pain-free")
PAIN_WORDS = ("درد", "دردناک", "ناراحتی", "آسیب", "pain", "injury", "hurt")
SHOULDER_WORDS = ("شانه", "سرشانه", "شون", "کتف", "shoulder", "rotator cuff")
KNEE_WORDS = ("زانو", "knee")
BACK_WORDS = ("کمر", "ستون فقرات", "lower back", "spine")
ELBOW_WORDS = ("آرنج", "elbow")
WRIST_WORDS = ("مچ", "wrist")
HIP_WORDS = ("لگن", "hip")
ANKLE_FOOT_WORDS = ("مچ پا", "قوزک", "ankle", "foot")
NECK_WORDS = ("گردن", "neck")


def _text(value: Any) -> str:
    return str(value or "").strip().lower()


def _contains_any(text: str, words: Iterable[str]) -> bool:
    return any(word in text for word in words)


def analyze_training_safety(
    limitations: Any = "",
    medication: Any = "",
    training_history: Any = "",
) -> Dict[str, Any]:
    """Extract conservative exercise constraints from declared limits and recent logs."""
    source = "\n".join((_text(limitations), _text(training_history)))
    for phrase in NO_PAIN:
        source = source.replace(phrase, "")
    pain_context = "\n".join(line for line in source.splitlines() if _contains_any(line, PAIN_WORDS))
    has_pain_signal = bool(pain_context)

    region = None
    blocked_patterns: List[str] = []
    reason = ""
    needs_clarification = False

    if has_pain_signal:
        # Detect every declared region, not only the first one. A multi-region
        # report must combine restrictions rather than silently dropping areas.
        detected: List[tuple[str, set[str], str]] = []
        if _contains_any(pain_context, SHOULDER_WORDS):
            detected.append(("shoulder", PUSH_PULL_PATTERNS, "شانه/سرشانه"))
        if _contains_any(pain_context, KNEE_WORDS):
            detected.append(("knee", {"squat", "lunge", "power"}, "زانو"))
        if _contains_any(pain_context, BACK_WORDS):
            detected.append(("back", {"hinge", "squat", "carry", "power"}, "کمر/پشت"))
        if _contains_any(pain_context, ELBOW_WORDS):
            detected.append(("elbow", PUSH_PULL_PATTERNS, "آرنج"))
        if _contains_any(pain_context, ANKLE_FOOT_WORDS):
            detected.append(("ankle_foot", {"squat", "lunge", "power", "carry"}, "مچ پا/پا"))
        wrist_context = pain_context.replace("مچ پا", "")
        if _contains_any(wrist_context, WRIST_WORDS):
            detected.append(("wrist", PUSH_PULL_PATTERNS, "مچ دست"))
        if _contains_any(pain_context, HIP_WORDS):
            detected.append(("hip", {"squat", "hinge", "lunge", "power"}, "لگن"))
        if _contains_any(pain_context, NECK_WORDS):
            detected.append(("neck", PUSH_PULL_PATTERNS | {"carry", "power"}, "گردن"))

        if detected:
            region = detected[0][0] if len(detected) == 1 else [item[0] for item in detected]
            combined = set()
            for _, patterns, _ in detected:
                combined.update(patterns)
            blocked_patterns = sorted(combined)
            labels = "، ".join(item[2] for item in detected)
            reason = f"درد یا ناراحتی در ناحیه {labels} گزارش شده است؛ محدودیت‌ها به‌صورت محافظه‌کارانه ترکیب شدند."
        else:
            needs_clarification = True
            reason = "درد یا ناراحتی ثبت شده اما محل آن مشخص نیست؛ پیش از طراحی برنامه باید محل و وضعیت آن روشن شود."

    data_quality_warnings = []
    progression_decisions = []
    # Validate every RIR mention, including compact summaries that do not use
    # the full workout-log line format.
    for match in re.finditer(r"RIR\s*[:=]\s*([0-9]+(?:\.[0-9]+)?)", str(training_history or ""), re.IGNORECASE):
        rir_check = classify_rir(match.group(1))
        if not rir_check["usable"]:
            data_quality_warnings.append(rir_check["reason"])
    for line in str(training_history or "").splitlines():
        if not line.lstrip().startswith("- ") or "| ست:" not in line:
            continue
        exercise_match = re.search(r":\s*([^|]+)\s*\|\s*ست:", line)
        fields = re.search(
            r"\|\s*ست:\s*([^|]+)\|\s*تکرار:\s*([^|]+)\|\s*وزنه:\s*([^ ]+)\s*کیلوگرم\s*\|\s*RIR:\s*([^|]+)\|\s*یادداشت:\s*(.*)",
            line,
        )
        if not exercise_match or not fields:
            continue
        exercise = exercise_match.group(1).strip()
        sets, reps, weight, rir, notes = (
            fields.group(1).strip(), fields.group(2).strip(),
            fields.group(3).strip(), fields.group(4).strip(),
            fields.group(5).strip(),
        )
        decision = progression_guidance(
            exercise, weight, reps, None if rir == "نامشخص" else rir, notes
        )
        progression_decisions.append(decision)
        if not decision["rir"]["usable"] and rir != "نامشخص":
            data_quality_warnings.append(decision["rir"]["reason"])
        if len(progression_decisions) >= 8:
            break
    med = _text(medication)
    medication_flag = med not in ("", "خیر", "ندارد", "no", "none", "مصرف نمی‌کنم")
    return {
        "pain_signal": bool(has_pain_signal),
        "region": region,
        "blocked_patterns": blocked_patterns,
        "reason": reason,
        "needs_clarification": needs_clarification,
        "requires_coach_review": bool(has_pain_signal or medication_flag or _text(limitations) not in ("", "خیر", "ندارد", "no", "none")),
        "medication_declared": medication_flag,
        "data_quality_warnings": list(dict.fromkeys(data_quality_warnings)),
        "progression_decisions": progression_decisions,
    }


def classify_rir(value: Any) -> Dict[str, Any]:
    """Only standard RIR values 0..5 are usable for progression decisions."""
    if value in (None, ""):
        return {"usable": False, "value": None, "reason": "RIR ثبت نشده است."}
    try:
        numeric = float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return {"usable": False, "value": None, "reason": "RIR عددی معتبر نیست."}
    if not 0 <= numeric <= 5:
        return {
            "usable": False,
            "value": numeric,
            "reason": f"RIR ثبت‌شده {numeric:g} خارج از بازه معتبر ۰ تا ۵ است؛ برای تصمیم افزایش وزنه استفاده نشد.",
        }
    return {"usable": True, "value": numeric, "reason": "RIR در بازه قابل استفاده ثبت شده است."}


def progression_guidance(
    exercise: Any, weight: Any, reps: Any, rir: Any, notes: Any = ""
) -> Dict[str, Any]:
    """Return cautious, auditable guidance; never infer a load increase from one set."""
    rir_result = classify_rir(rir)
    pain = _contains_any(_text(notes), PAIN_WORDS) and not _contains_any(_text(notes), NO_PAIN)
    if pain:
        decision = "stop_and_review"
        rationale = "یادداشت درد/ناراحتی وجود دارد؛ افزایش وزنه یا توصیه ادامه حرکت صادر نمی‌شود."
    elif not rir_result["usable"]:
        decision = "hold"
        rationale = rir_result["reason"] + " بار تمرین حفظ شود و پیشرفت فقط پس از ثبت معتبر چند جلسه بررسی شود."
    else:
        decision = "observe"
        rationale = "RIR معتبر است، اما یک رکورد به‌تنهایی برای افزایش وزنه کافی نیست؛ روند چند جلسه و کیفیت اجرا بررسی شود."
    return {
        "exercise": str(exercise or "حرکت نامشخص"),
        "weight": weight,
        "reps": reps,
        "rir": rir_result,
        "decision": decision,
        "rationale": rationale,
    }
