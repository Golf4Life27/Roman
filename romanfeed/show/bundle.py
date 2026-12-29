"""Sealed episode files.

This repository is public and an unaired episode must not be, so an episode
(film, cover, words) is one zip encrypted to a key only this repository's
Actions can compute. X25519 key pair: the private half is derived from the
YouTube OAuth client secret (the YOUTUBE_TOKEN_JSON secret), so there is no new
secret to paste; the public half is printed by the job's `key` mode and lets
anyone seal, never open.

File layout: magic, 32-byte ephemeral public key, 12-byte nonce, AES-256-GCM.
"""
from __future__ import annotations

import hashlib
import hmac
import io
import json
import os
import zipfile
from pathlib import Path

MAGIC = b"RFSHOW1\n"
FILES = ("film.mp4", "cover.jpg", "episode.json")


def _private(client_secret: str, slug: str):
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey

    seed = hmac.new(client_secret.encode(), f"romanfeed-show-episodes:{slug}".encode(), hashlib.sha256).digest()
    return X25519PrivateKey.from_private_bytes(seed)


def _raw(public) -> bytes:
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    return public.public_bytes(Encoding.Raw, PublicFormat.Raw)


def public_key(client_secret: str, slug: str) -> str:
    return _raw(_private(client_secret, slug).public_key()).hex()


def _aes(shared: bytes, eph: bytes, slug: str):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.hashes import SHA256
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF

    return AESGCM(HKDF(algorithm=SHA256(), length=32, salt=eph, info=f"episode:{slug}".encode()).derive(shared))


def seal(folder: Path, public_hex: str, slug: str) -> bytes:
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey

    meta = json.loads((folder / "episode.json").read_text())
    check_words(meta)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        for name in FILES:
            z.write(folder / name, name)
    eph = X25519PrivateKey.generate()
    pub = _raw(eph.public_key())
    nonce = os.urandom(12)
    aes = _aes(eph.exchange(X25519PublicKey.from_public_bytes(bytes.fromhex(public_hex))), pub, slug)
    return MAGIC + pub + nonce + aes.encrypt(nonce, buf.getvalue(), slug.encode())


def open_sealed(blob: bytes, client_secret: str, slug: str, out: Path) -> dict:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PublicKey

    if not blob.startswith(MAGIC):
        raise SystemExit("not a sealed episode file")
    body = blob[len(MAGIC):]
    eph, nonce, ct = body[:32], body[32:44], body[44:]
    aes = _aes(_private(client_secret, slug).exchange(X25519PublicKey.from_public_bytes(eph)), eph, slug)
    try:
        plain = aes.decrypt(nonce, ct, slug.encode())
    except InvalidTag:
        raise SystemExit("the episode file does not open with this repository's key; seal it again") from None
    out.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(plain)) as z:
        if sorted(z.namelist()) != sorted(FILES):
            raise SystemExit("the episode file holds unexpected files")
        for name in FILES:
            (out / name).write_bytes(z.read(name))
    meta = json.loads((out / "episode.json").read_text())
    check_words(meta)
    return meta


def check_words(meta: dict) -> None:
    """YouTube's own limits, checked before anything is sent."""
    title, desc, tags = meta.get("title", ""), meta.get("description", ""), meta.get("tags", [])
    if not title or len(title) > 100 or set("<>") & set(title + desc):
        raise SystemExit("episode title or description breaks YouTube's limits")
    if len(desc.encode()) > 5000 or sum(len(t) + (2 if " " in t else 0) + 1 for t in tags) > 500:
        raise SystemExit("episode description or tags are too long for YouTube")
