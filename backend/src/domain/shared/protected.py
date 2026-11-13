"""Protected attributes and full registers never reach a model (backend-plan §3, principle 6).

`sanitize` strips age / birth date / gender (Mongolian and English keys, {label, value} items, table columns)
from any JSON-like value and masks full register numbers in strings. Used on every payload sent to an LLM.
"""

import re
from typing import Any

from src.domain.shared.register import REGISTER_RE, mask_register

_PROTECTED = {
    "нас",
    "age",
    "төрсөнон",
    "төрсөногноо",
    "төрсөнөдөр",
    "birthdate",
    "dateofbirth",
    "dob",
    "birthday",
    "хүйс",
    "gender",
    "sex",
}
_REGISTER_ANYWHERE = re.compile(REGISTER_RE.pattern.removeprefix("^").removesuffix("$"), re.IGNORECASE)


def _norm(key: str) -> str:
    return re.sub(r"[\s_\-.]+", "", key).casefold()


def is_protected(key: object) -> bool:
    return isinstance(key, str) and _norm(key) in _PROTECTED


def mask_text(text: str) -> str:
    return _REGISTER_ANYWHERE.sub(lambda m: mask_register(m.group(0).upper()), text)


def sanitize(value: Any) -> Any:
    """Copy of `value` without protected attributes and with every full register masked."""
    if isinstance(value, str):
        return mask_text(value)
    if isinstance(value, list):
        return [sanitize(v) for v in value if not (isinstance(v, dict) and is_protected(v.get("label")))]
    if isinstance(value, dict):
        columns = value.get("columns")
        if isinstance(columns, list) and isinstance(value.get("rows"), list):
            keep = [not is_protected(c) for c in columns]
            if not all(keep):
                value = {
                    **value,
                    "columns": [c for c, k in zip(columns, keep, strict=False) if k],
                    "rows": [
                        [c for c, k in zip(row, keep, strict=False) if k] if isinstance(row, list) else row
                        for row in value["rows"]
                    ],
                }
        return {k: sanitize(v) for k, v in value.items() if not is_protected(k)}
    return value


# ---------------------------------------------------------------- prompt
