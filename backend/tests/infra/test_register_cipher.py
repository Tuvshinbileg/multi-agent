from cryptography.fernet import Fernet

from src.domain.shared.register import RegisterNo
from src.infra.security.register_cipher import FernetRegisterCipher


def test_roundtrip_and_stable_hash() -> None:
    c = FernetRegisterCipher(Fernet.generate_key().decode(), "k")
    r = RegisterNo("УБ95031412")
    token = c.encrypt(r)
    assert "95031412" not in token
    assert c.decrypt(token) == r
    assert c.lookup_hash(r) == c.lookup_hash(RegisterNo("УБ95031412"))
    assert c.lookup_hash(r) != FernetRegisterCipher(Fernet.generate_key().decode(), "other").lookup_hash(r)
