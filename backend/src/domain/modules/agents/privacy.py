"""What specialist agents may send to (and accept from) the model.

- Payloads are stripped before sending by `sanitize()` (src/infra/services/advice_service.py); these checks are
  the domain side: a register number or a protected attribute (age / Нас, gender / Хүйс, birth date) may not
  appear in model output.
- Every number in model output must come from the facts the code computed (the model explains, never computes).
"""

import re
from typing import Final

from src.domain.shared.register import mask_register

# Same shape as REGISTER_RE (src/domain/shared/register.py), unanchored and case-insensitive.
REGISTER_IN_TEXT: Final = re.compile(r"(?<![А-ЯЁӨҮа-яёөү])[А-ЯЁӨҮа-яёөү]{2}\d{8}(?!\d)")

# A protected attribute mentioned in free text (model output).
_PROTECTED_MENTION: Final = re.compile(
    r"(?<!\w)(нас(ны|тай|аар|аа)?|хүйс\w*|төрсөн\s*(огноо|он|өдөр)\w*|эрэгтэй|эмэгтэй|"
    r"age|gender|sex|birth\s*date|date\s*of\s*birth)(?!\w)",
    re.IGNORECASE,
)

# 3,280,000 · 13.3 · 2026 (dates split into parts, which is fine: they appear in the facts the same way).
_NUMBER: Final = re.compile(r"\d+(?:[,\u00a0\u202f]\d{3})*(?:\.\d+)?")

# Counts like "2 зээл", "3 асуулт" need no source.
SMALL_NUMBER_MAX: Final = 10


def scrub_text(text: str) -> str:
    """Masks every register-shaped token (УБ12345678 → УБ****78)."""
    return REGISTER_IN_TEXT.sub(lambda m: mask_register(m.group(0).upper()), text)


def has_register(text: str) -> bool:
    return bool(REGISTER_IN_TEXT.search(text))


def protected_mentions(text: str) -> list[str]:
    return [m.group(0) for m in _PROTECTED_MENTION.finditer(text)]


def numbers_in(text: str) -> set[float]:
    out: set[float] = set()
    for token in _NUMBER.findall(text):
        clean = re.sub(r"[,\u00a0\u202f]", "", token)
        out.add(float(clean))
    return out


def unsupported_numbers(text: str, allowed: set[float]) -> list[float]:
    """Numbers in `text` that are neither in the facts nor a small count."""
    return sorted(n for n in numbers_in(text) if n not in allowed and not (n.is_integer() and n <= SMALL_NUMBER_MAX))


def text_problems(field: str, text: str, allowed: set[float]) -> list[str]:
    """Why a piece of model output may not be shown; empty when it is fine.

    Messages are fed back to the model on the retry, so they never quote the offending words.
    """
    problems: list[str] = []
    if has_register(text):
        problems.append(f"{field}: регистрийн дугаар бичсэн байна — бүү бич.")
    if protected_mentions(text):
        problems.append(f"{field}: нас, хүйс, төрсөн огноо зэрэг хамгаалагдсан шинж дурдсан байна — бүү дурд.")
    bad = unsupported_numbers(text, allowed)
    if bad:
        shown = ", ".join(f"{n:g}" for n in bad)
        problems.append(f"{field}: өгөгдөлд байхгүй тоо ({shown}) — тоог зөвхөн өгөгдлөөс яг хуулж бич.")
    return problems
