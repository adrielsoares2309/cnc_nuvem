import pytest

from app.core.security import create_access_token, decode_access_token, hash_password, verify_password
from app.schemas.common import normalize_uid_rfid


def test_normalize_uid_preserves_leading_zeros_and_strips_separators():
    assert normalize_uid_rfid("00 04 a1 b2") == "0004A1B2"
    assert normalize_uid_rfid("04:a1:b2:c3:d4") == "04A1B2C3D4"
    assert normalize_uid_rfid("00-0f-10-ff") == "000F10FF"
    assert normalize_uid_rfid("   04A1B2C3   ") == "04A1B2C3"
    assert normalize_uid_rfid(None) is None
    assert normalize_uid_rfid("   ") is None


@pytest.mark.parametrize(
    "bad_uid",
    [
        "04G1B2C3",
        "123",
        "04A1B",
        "01",
        "0" * 34,
        "ZZ YY",
    ],
)
def test_normalize_uid_rejects_invalid_hex(bad_uid: str):
    with pytest.raises(ValueError):
        normalize_uid_rfid(bad_uid)


def test_password_hash_uses_argon2_and_verifies():
    hashed = hash_password("SenhaForte#2026")
    assert hashed.startswith("$argon2")
    assert "SenhaForte#2026" not in hashed
    assert verify_password("SenhaForte#2026", hashed) is True
    assert verify_password("senha-errada", hashed) is False


def test_jwt_roundtrip():
    token, expires_at = create_access_token(
        subject="operador.teste",
        user_id=42,
        perfil="OPERADOR",
        nome="Operador Teste",
        expires_minutes=15,
    )
    decoded = decode_access_token(token)
    assert decoded["sub"] == "operador.teste"
    assert decoded["uid"] == 42
    assert decoded["role"] == "OPERADOR"
    assert expires_at is not None
