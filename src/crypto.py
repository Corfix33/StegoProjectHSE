"""Шифрует содержимое файла, разбивает результат на тома и кодирует
каждый том кодом Хэмминга.

При извлечении операции выполняются в обратном порядке. Функции
работают с байтами, а вызывающий код решает, как их сохранить или
встроить в изображение. У каждого формата есть номер версии.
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

file_mark = b"SV1E"
file_header = struct.Struct(">4s16s12s")
tag_size = 16
iterations = 600_000

volume_mark = b"SV1V"
# Метка формата, SHA-256 всех данных, номер тома с нуля и число томов.
volume_header = struct.Struct(">4s32sII")
hash_size = hashlib.sha256().digest_size
volume_extra_size = volume_header.size + hash_size


def derive_key(password: str, salt: bytes, key_file: bytes | None = None) -> bytes:
    """Получает 32-байтовый ключ из пароля и, если указан, ключевого файла."""
    if len(salt) != 16:
        raise ValueError("salt must contain exactly 16 bytes")
    password_bytes = password.encode("utf-8")
    # Префикс позволяет отличить отсутствие ключевого файла от пустого файла.
    prefix = b"\x00"
    if key_file is not None:
        prefix = b"\x01" + hashlib.sha256(key_file).digest()
    return hashlib.pbkdf2_hmac(
        "sha256", prefix + password_bytes, salt, iterations, dklen=32
    )


def encrypt(data: bytes, password: str, key_file: bytes | None = None) -> bytes:
    """Сжимает и шифрует данные с помощью AES-256-GCM с новой солью и новым nonce."""
    salt = os.urandom(16)
    nonce = os.urandom(12)
    header = file_header.pack(file_mark, salt, nonce)
    cipher = AESGCM(derive_key(password, salt, key_file))
    return header + cipher.encrypt(nonce, zlib.compress(data), header)


def decrypt(container: bytes, password: str, key_file: bytes | None = None) -> bytes:
    """Проверяет подлинность контейнера, расшифровывает и распаковывает данные."""
    if len(container) < file_header.size + tag_size:
        raise ContainerError("truncated encrypted container")
    header = container[:file_header.size]
    magic, salt, nonce = file_header.unpack(header)
    if magic != file_mark:
        raise ContainerError("unknown encrypted container format")
    cipher = AESGCM(derive_key(password, salt, key_file))
    try:
        compressed = cipher.decrypt(nonce, container[file_header.size:], header)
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
    """Кодирует каждый байт двумя словами Хэмминга (7,4), начиная со старших четырёх битов.

    Каждое кодовое слово занимает младшие семь битов выходного байта.
    """
    encoded = bytearray()
    for value in data:
        encoded.extend((_ENCODE_NIBBLE[value >> 4], _ENCODE_NIBBLE[value & 0x0F]))
    return bytes(encoded)


def hamming_decode(encoded: bytes) -> bytes:
    """Исправляет один изменившийся бит в каждом кодовом слове. Целостность проверяется при сборке томов."""
    if len(encoded) % 2:
        raise ContainerError("truncated Hamming codeword pair")
    decoded = bytearray()
    for index in range(0, len(encoded), 2):
        high = _DECODE_CODEWORD[encoded[index] & 0x7F]
        low = _DECODE_CODEWORD[encoded[index + 1] & 0x7F]
        decoded.append((high << 4) | low)
    return bytes(decoded)


def split_volumes(data: bytes, max_volume_size: int) -> list[bytes]:
    """Делит данные на тома размером до max_volume_size байт до кодирования Хэммингом."""
    capacity = max_volume_size - volume_extra_size
    if capacity <= 0:
        raise ValueError(f"max_volume_size must exceed {volume_extra_size} bytes")
    count = max(1, (len(data) + capacity - 1) // capacity)
    if count > 0xFFFFFFFF:
        raise ValueError("too many volumes")
    payload_digest = hashlib.sha256(data).digest()
    volumes = []
    for index in range(count):
        start = index * capacity
        header = volume_header.pack(volume_mark, payload_digest, index, count)
        body = header + data[start:start + capacity]
        volumes.append(body + hashlib.sha256(body).digest())
    return volumes


def join_volumes(volumes: Iterable[bytes]) -> bytes:
    """Проверяет все тома и собирает данные в порядке их номеров."""
    chunks = {}
    manifest = None
    for volume in volumes:
        if len(volume) < volume_extra_size:
            raise ContainerError("truncated volume")
        body, digest = volume[:-hash_size], volume[-hash_size:]
        if not hmac.compare_digest(hashlib.sha256(body).digest(), digest):
            raise IntegrityError("volume SHA-256 mismatch")
        magic, payload_digest, index, count = volume_header.unpack_from(body)
        if magic != volume_mark or index >= count:
            raise ContainerError("invalid volume header")
        volume_manifest = payload_digest, count
        if manifest is None:
            manifest = volume_manifest
        elif manifest != volume_manifest:
            raise ContainerError("volumes belong to different sets")
        if index in chunks:
            raise ContainerError(f"duplicate volume index: {index}")
        chunks[index] = body[volume_header.size:]

    if manifest is None:
        raise ContainerError("incomplete volume set")
    expected_digest, expected_count = manifest
    if len(chunks) != expected_count:
        raise ContainerError("incomplete volume set")

    data = b"".join(chunks[index] for index in range(expected_count))
    if not hmac.compare_digest(hashlib.sha256(data).digest(), expected_digest):
        raise IntegrityError("reassembled payload SHA-256 mismatch")
    return data
