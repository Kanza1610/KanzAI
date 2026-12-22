"""
Lapisan keamanan ringan untuk deploy publik KanzAI:
1. Enkripsi Fernet (AES-128-CBC + HMAC) untuk API key yang tersimpan di SQLite
2. Proteksi Admin PIN opsional untuk menu Provider API (aktif otomatis bila ADMIN_PIN diisi di env)
3. Sliding-window rate limiter per-IP untuk melindungi kuota API publik
"""
import base64
import hashlib
import hmac
import os
import time
from collections import defaultdict, deque

from cryptography.fernet import Fernet, InvalidToken

import config

_ENC_PREFIX = "enc:"
_FERNET: Fernet | None = None
_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)


def _get_fernet() -> Fernet:
    global _FERNET
    if _FERNET is not None:
        return _FERNET

    raw_secret = config.SECRET_KEY
    if not raw_secret:
        key_file = config.DATA_DIR / ".secret.key"
        if key_file.exists():
            raw_secret = key_file.read_text(encoding="utf-8").strip()
        else:
            raw_secret = Fernet.generate_key().decode("ascii")
            try:
                key_file.write_text(raw_secret, encoding="utf-8")
                os.chmod(key_file, 0o600)
            except OSError:
                pass

    # Derive valid 32-byte urlsafe base64 key from arbitrary user secret
    digest = hashlib.sha256(raw_secret.encode("utf-8")).digest()
    fernet_key = base64.urlsafe_b64encode(digest)
    _FERNET = Fernet(fernet_key)
    return _FERNET


def encrypt_secret(plain: str) -> str:
    val = (plain or "").strip()
    if not val:
        return ""
    if val.startswith(_ENC_PREFIX):
        return val
    token = _get_fernet().encrypt(val.encode("utf-8")).decode("ascii")
    return f"{_ENC_PREFIX}{token}"


def decrypt_secret(stored: str) -> str:
    val = (stored or "").strip()
    if not val:
        return ""
    if not val.startswith(_ENC_PREFIX):
        # Kompatibel mundur untuk key yang tersimpan sebelum enkripsi diaktifkan
        return val
    try:
        return _get_fernet().decrypt(val[len(_ENC_PREFIX):].encode("ascii")).decode("utf-8")
    except InvalidToken:
        return ""


def is_admin_pin_enabled() -> bool:
    return bool(config.ADMIN_PIN)


def verify_admin_pin(provided: str | None) -> bool:
    if not config.ADMIN_PIN:
        return True
    if not provided:
        return False
    return hmac.compare_digest(provided.strip(), config.ADMIN_PIN)


def check_rate_limit(client_ip: str) -> tuple[bool, int]:
    """Kembalikan (allowed, retry_after_seconds)."""
    limit = config.RATE_LIMIT_PER_MIN
    if limit <= 0:
        return True, 0

    now = time.time()
    window = 60.0
    bucket = _RATE_BUCKETS[client_ip]
    while bucket and (now - bucket[0]) > window:
        bucket.popleft()

    if len(bucket) >= limit:
        retry_after = max(1, int(window - (now - bucket[0])))
        return False, retry_after

    bucket.append(now)
    return True, 0
