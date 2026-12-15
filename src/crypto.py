"""Encrypt file bytes, split the result into volumes, then Hamming-encode each volume.

Extraction reverses that order. All operations take and return bytes so the
caller can choose how to store or embed them. The formats are versioned.
"""

import hashlib
import hmac
import os
import struct
import zlib
from collections.abc import Iterable

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .exceptions import AuthenticationError, ContainerError, IntegrityError

_ENCRYPTION_MAGIC = b"SV1E"
_ENCRYPTION_HEADER = struct.Struct(">4s16s12s")
_TAG_SIZE = 16
_PBKDF2_ITERATIONS = 600_000

_VOLUME_MAGIC = b"SV1V"
# Magic, whole payload SHA-256, zero-based index and volume count.
_VOLUME_HEADER = struct.Struct(">4s32sII")
_DIGEST_SIZE = hashlib.sha256().digest_size
VOLUME_OVERHEAD = _VOLUME_HEADER.size + _DIGEST_SIZE


def derive_key(password: str, salt: bytes, key_file: bytes | None = None) -> bytes:
    """Derive a 32-byte key from a password and optional key-file contents."""
    if len(salt) != 16:
        raise ValueError("salt must contain exactly 16 bytes")
    password_bytes = password.encode("utf-8")
    # The marker distinguishes an absent key file from a supplied empty file.
    prefix = b"\x00"
    if key_file is not None:
        prefix = b"\x01" + hashlib.sha256(key_file).digest()
    return hashlib.pbkdf2_hmac(
        "sha256", prefix + password_bytes, salt, _PBKDF2_ITERATIONS, dklen=32
    )


def encrypt(data: bytes, password: str, key_file: bytes | None = None) -> bytes:
    """Compress and encrypt bytes with AES-256-GCM using a fresh salt and nonce."""
    salt = os.urandom(16)
    nonce = os.urandom(12)
    header = _ENCRYPTION_HEADER.pack(_ENCRYPTION_MAGIC, salt, nonce)
    cipher = AESGCM(derive_key(password, salt, key_file))
    return header + cipher.encrypt(nonce, zlib.compress(data), header)


def decrypt(container: bytes, password: str, key_file: bytes | None = None) -> bytes:
    """Authenticate and decrypt a container, then return the decompressed bytes."""
    if len(container) < _ENCRYPTION_HEADER.size + _TAG_SIZE:
        raise ContainerError("truncated encrypted container")
    header = container[:_ENCRYPTION_HEADER.size]
    magic, salt, nonce = _ENCRYPTION_HEADER.unpack(header)
    if magic != _ENCRYPTION_MAGIC:
        raise ContainerError("unknown encrypted container format")
    cipher = AESGCM(derive_key(password, salt, key_file))
    try:
        compressed = cipher.decrypt(nonce, container[_ENCRYPTION_HEADER.size:], header)
    except InvalidTag as exc:
        raise AuthenticationError("wrong credentials or damaged encrypted data") from exc
    try:
        return zlib.decompress(compressed)
    except zlib.error as exc:
        raise ContainerError("invalid compressed payload") from exc


def _encode_nibble(nibble: int) -> int:
    d1, d2, d3, d4 = ((nibble >> shift) & 1 for shift in range(4))
    bits = (d1 ^ d2 ^ d4, d1 ^ d3 ^ d4, d1, d2 ^ d3 ^ d4, d2, d3, d4)
    return sum(bit << shift for shift, bit in enumerate(bits))


def _decode_codeword(codeword: int) -> int:
    syndrome = 0
    for position in range(1, 8):
        if codeword & (1 << (position - 1)):
            syndrome ^= position
    if syndrome:
        codeword ^= 1 << (syndrome - 1)
    return sum(
        ((codeword >> position) & 1) << shift
        for shift, position in enumerate((2, 4, 5, 6))
    )


_ENCODE_NIBBLE = tuple(map(_encode_nibble, range(16)))
_DECODE_CODEWORD = tuple(map(_decode_codeword, range(128)))


def hamming_encode(data: bytes) -> bytes:
    """Encode each byte as two Hamming (7,4) codewords, high nibble first.

    Each codeword occupies the low seven bits of an output byte.
    """
    encoded = bytearray()
    for value in data:
        encoded.extend((_ENCODE_NIBBLE[value >> 4], _ENCODE_NIBBLE[value & 0x0F]))
    return bytes(encoded)


def hamming_decode(encoded: bytes) -> bytes:
    """Correct one flipped bit per codeword. Use container checks for integrity."""
    if len(encoded) % 2:
        raise ContainerError("truncated Hamming codeword pair")
    decoded = bytearray()
    for index in range(0, len(encoded), 2):
        high = _DECODE_CODEWORD[encoded[index] & 0x7F]
        low = _DECODE_CODEWORD[encoded[index + 1] & 0x7F]
        decoded.append((high << 4) | low)
    return bytes(decoded)


def split_volumes(data: bytes, max_volume_size: int) -> list[bytes]:
    """Split data into volumes capped at max_volume_size before Hamming encoding."""
    capacity = max_volume_size - VOLUME_OVERHEAD
    if capacity <= 0:
        raise ValueError(f"max_volume_size must exceed {VOLUME_OVERHEAD} bytes")
    count = max(1, (len(data) + capacity - 1) // capacity)
    if count > 0xFFFFFFFF:
        raise ValueError("too many volumes")
    payload_digest = hashlib.sha256(data).digest()
    volumes = []
    for index in range(count):
        start = index * capacity
        header = _VOLUME_HEADER.pack(_VOLUME_MAGIC, payload_digest, index, count)
        body = header + data[start:start + capacity]
        volumes.append(body + hashlib.sha256(body).digest())
    return volumes


def join_volumes(volumes: Iterable[bytes]) -> bytes:
    """Validate all volumes and reconstruct their payload in index order."""
    chunks = {}
    manifest = None
    for volume in volumes:
        if len(volume) < VOLUME_OVERHEAD:
            raise ContainerError("truncated volume")
        body, digest = volume[:-_DIGEST_SIZE], volume[-_DIGEST_SIZE:]
        if not hmac.compare_digest(hashlib.sha256(body).digest(), digest):
            raise IntegrityError("volume SHA-256 mismatch")
        magic, payload_digest, index, count = _VOLUME_HEADER.unpack_from(body)
        if magic != _VOLUME_MAGIC or index >= count:
            raise ContainerError("invalid volume header")
        volume_manifest = payload_digest, count
        if manifest is None:
            manifest = volume_manifest
        elif manifest != volume_manifest:
            raise ContainerError("volumes belong to different sets")
        if index in chunks:
            raise ContainerError(f"duplicate volume index: {index}")
        chunks[index] = body[_VOLUME_HEADER.size:]

    if manifest is None:
        raise ContainerError("incomplete volume set")
    expected_digest, expected_count = manifest
    if len(chunks) != expected_count:
        raise ContainerError("incomplete volume set")

    data = b"".join(chunks[index] for index in range(expected_count))
    if not hmac.compare_digest(hashlib.sha256(data).digest(), expected_digest):
        raise IntegrityError("reassembled payload SHA-256 mismatch")
    return data
