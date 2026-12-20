from app.core.security import (
    create_access_token,
    decode_token,
    decrypt_credential,
    encrypt_credential,
    hash_password,
    verify_password,
)


def test_password_hash_and_verify():
    h = hash_password("SecurePass123!")
    assert h != "SecurePass123!"
    assert verify_password("SecurePass123!", h)
    assert not verify_password("wrong", h)


def test_jwt_roundtrip():
    token = create_access_token("user123")
    payload = decode_token(token)
    assert payload is not None
    assert payload["sub"] == "user123"
    assert payload["type"] == "access"


def test_credential_encryption():
    cipher = encrypt_credential("employer-api-key-xyz")
    assert cipher != "employer-api-key-xyz"
    assert decrypt_credential(cipher) == "employer-api-key-xyz"
