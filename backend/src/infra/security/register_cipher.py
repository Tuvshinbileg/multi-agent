import hashlib
import hmac

from cryptography.fernet import Fernet, InvalidToken

from src.domain.shared.register import IRegisterCipher, RegisterNo


class FernetRegisterCipher(IRegisterCipher):
    """Fernet (AES-128-CBC + HMAC) for storage, HMAC-SHA256 for exact-match lookup."""

    def __init__(self, enc_key: str, hash_key: str):
        self._fernet = Fernet(enc_key.encode())
        self._hash_key = hash_key.encode()

    def encrypt(self, register: RegisterNo) -> str:
        return self._fernet.encrypt(register.value.encode()).decode()

    def decrypt(self, token: str) -> RegisterNo:
        try:
            return RegisterNo(self._fernet.decrypt(token.encode()).decode())
        except InvalidToken as e:  # wrong key or tampered row; never echo the token
            raise ValueError("register token could not be decrypted") from e

    def lookup_hash(self, register: RegisterNo) -> str:
        return hmac.new(self._hash_key, register.value.encode(), hashlib.sha256).hexdigest()
