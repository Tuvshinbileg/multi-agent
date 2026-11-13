"""Mongolian civil register number (регистрийн дугаар).

The full number is personal data: it lives only encrypted in the database (IRegisterCipher) and is
never logged, returned by the API, put in a URL or sent to the LLM. Everything outside the
applicant record works with the masked form (УБ****12).
"""

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass

from src.domain.shared.exceptions import ValidationError

REGISTER_RE = re.compile(r"^[А-ЯЁӨҮ]{2}\d{8}$")
REGISTER_HINT = "Регистр 2 кирилл үсэг + 8 оронтой тоо байна (жишээ: УБ12345678)."


@dataclass(frozen=True, slots=True)
class RegisterNo:
    value: str

    def __post_init__(self) -> None:
        if not REGISTER_RE.match(self.value):
            raise ValidationError({"register_no": REGISTER_HINT})

    @classmethod
    def parse(cls, raw: str) -> "RegisterNo":
        return cls(raw.strip().upper())

    @property
    def masked(self) -> str:
        return mask_register(self.value)

    def __repr__(self) -> str:  # keeps the number out of logs and tracebacks
        return f"RegisterNo({self.masked})"

    __str__ = __repr__


def mask_register(value: str) -> str:
    """УБ12345678 → УБ****78."""
    return f"{value[:2]}****{value[-2:]}"


class IRegisterCipher(ABC):
    """Encrypts register numbers at rest and gives a keyed hash for exact-match lookup."""

    @abstractmethod
    def encrypt(self, register: RegisterNo) -> str: ...

    @abstractmethod
    def decrypt(self, token: str) -> RegisterNo: ...

    @abstractmethod
    def lookup_hash(self, register: RegisterNo) -> str:
        """Deterministic keyed hash (HMAC), so lookup by register needs no decryption."""
