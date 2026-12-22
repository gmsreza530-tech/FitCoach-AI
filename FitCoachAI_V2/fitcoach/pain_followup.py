"""Pure helpers for resilient athlete pain-confirmation input handling."""
import re


def normalize_pain_choice(value):
    """Return 'yes' or 'no' only for an unambiguous Persian/English answer."""
    text = str(value or "").strip().casefold()
    text = text.replace("ي", "ی").replace("ك", "ک")
    text = re.sub(r"[\s.!؟?،؛,:]+", "", text)
    if text in {"خیر", "نه", "نخیر", "no", "دردندارم", "بدوندرد"}:
        return "no"
    if text in {"بله", "آره", "اره", "yes", "درددارم", "هنوزدرددارم"}:
        return "yes"
    return None


def parse_pain_callback_data(value):
    """Parse a restart-safe callback payload: pain:<yes|no>:<program_id>."""
    parts = str(value or "").split(":")
    if len(parts) != 3 or parts[0] != "pain" or parts[1] not in {"yes", "no"}:
        return None
    try:
        program_id = int(parts[2])
    except (TypeError, ValueError):
        return None
    if program_id <= 0:
        return None
    return parts[1], program_id
