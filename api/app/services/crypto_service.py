"""Cryptographic helper service powering AWS KMS, Secrets Manager, and SSM SecureString."""

import base64
import hashlib
import os

from cryptography.fernet import Fernet, InvalidToken

from app.config import get_settings


def _root_fernet() -> Fernet:
    """Derive deterministic 32-byte Fernet master envelope key from platform secret."""
    secret = get_settings().jwt_secret_key.encode("utf-8")
    digest = hashlib.sha256(secret + b"|minicloud-kms-root").digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def generate_kms_key_material_encrypted() -> str:
    """Generate a random 32-byte KMS data key wrapped with the root envelope key."""
    raw_key = Fernet.generate_key()
    return _root_fernet().encrypt(raw_key).decode("ascii")


def _fernet_for_kms(key_material_enc: str | None) -> Fernet:
    if not key_material_enc:
        return _root_fernet()
    raw_key = _root_fernet().decrypt(key_material_enc.encode("ascii"))
    return Fernet(raw_key)


def kms_encrypt(plaintext: str, key_material_enc: str | None = None) -> str:
    """Encrypt plaintext string into URL-safe base64 ciphertext."""
    f = _fernet_for_kms(key_material_enc)
    return f.encrypt(plaintext.encode("utf-8")).decode("ascii")


def kms_decrypt(ciphertext: str, key_material_enc: str | None = None) -> str:
    """Decrypt ciphertext back into plaintext string."""
    f = _fernet_for_kms(key_material_enc)
    try:
        return f.decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("KMS decryption failed: invalid ciphertext or wrong key") from exc


def generate_data_key(key_material_enc: str) -> tuple[str, str]:
    """Return `(plaintext_b64, ciphertext_b64)` 256-bit data encryption key."""
    dek = os.urandom(32)
    dek_b64 = base64.b64encode(dek).decode("ascii")
    cipher_b64 = kms_encrypt(dek_b64, key_material_enc)
    return dek_b64, cipher_b64
