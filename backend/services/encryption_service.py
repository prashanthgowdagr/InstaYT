"""AES-256-GCM encryption service.

Derives a deterministic machine-specific key from the host MAC address
combined with the ``ENCRYPTION_KEY_SALT`` environment variable.

Used by:
  - MOD-004: OAuth refresh token (stored as encrypted file)
  - MOD-006: Gemini API key (stored in app_settings table)

See architecture-overview.md §5 Cross-Cutting Concerns (Encryption row).
"""

from __future__ import annotations

import base64
import hashlib
import os
import uuid

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_NONCE_BYTES = 12  # 96-bit nonce for AES-GCM (NIST recommended)


def _derive_key() -> bytes:
    """Derive a 256-bit AES key from hardware ID + ENCRYPTION_KEY_SALT.

    The key is deterministic for a given (machine, salt) pair — the same
    plaintext encrypted on the same machine always produces a different
    ciphertext because a fresh random nonce is prepended, but decryption
    always succeeds on that machine.

    The salt MUST be set in the environment before calling this function.
    """
    salt = os.environ["ENCRYPTION_KEY_SALT"].encode("utf-8")
    hw_id = str(uuid.getnode()).encode("utf-8")  # MAC address as integer string
    key_material = hw_id + b":" + salt
    return hashlib.sha256(key_material).digest()  # 32 bytes → AES-256


def encrypt(plaintext: str) -> str:
    """Encrypt *plaintext* and return a URL-safe base64-encoded ciphertext.

    The returned string contains the random 12-byte nonce prepended to the
    AES-GCM ciphertext (which itself includes the 16-byte auth tag).
    """
    key = _derive_key()
    aesgcm = AESGCM(key)
    nonce = os.urandom(_NONCE_BYTES)
    ciphertext_bytes = aesgcm.encrypt(nonce, plaintext.encode("utf-8"), None)
    combined = nonce + ciphertext_bytes
    return base64.urlsafe_b64encode(combined).decode("ascii")


def decrypt(ciphertext: str) -> str:
    """Decrypt a ciphertext produced by :func:`encrypt`.

    Raises ``cryptography.exceptions.InvalidTag`` if the ciphertext has been
    tampered with or the key does not match (wrong machine / wrong salt).
    """
    key = _derive_key()
    aesgcm = AESGCM(key)
    combined = base64.urlsafe_b64decode(ciphertext.encode("ascii"))
    nonce = combined[:_NONCE_BYTES]
    ct_bytes = combined[_NONCE_BYTES:]
    plaintext_bytes = aesgcm.decrypt(nonce, ct_bytes, None)
    return plaintext_bytes.decode("utf-8")
