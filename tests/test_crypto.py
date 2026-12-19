import pytest

from src.crypto import (
    decrypt,
    encrypt,
    hamming_decode,
    hamming_encode,
    join_volumes,
    split_volumes,
    volume_extra_size,
)
from src.exceptions import AuthenticationError, ContainerError, IntegrityError


def test_encryption():
    data = b"hello"
    password = "password"
    key_file = b"key"
    encrypted = encrypt(data, password, key_file)

    assert decrypt(encrypted, password, key_file) == data
    assert encrypt(data, password, key_file) != encrypted

    with pytest.raises(AuthenticationError):
        decrypt(encrypted, "wrong", key_file)
    with pytest.raises(AuthenticationError):
        decrypt(encrypted, password)
    with pytest.raises(AuthenticationError):
        decrypt(encrypted[:-1], password, key_file)
    with pytest.raises(ContainerError):
        decrypt(b"short", password, key_file)


def test_hamming():
    data = bytes(range(256))
    encoded = hamming_encode(data)
    assert hamming_decode(encoded) == data

    for bit in range(7):
        damaged = bytes(value ^ (1 << bit) for value in encoded)
        assert hamming_decode(damaged) == data

    with pytest.raises(ContainerError):
        hamming_decode(b"\x00")


def test_volumes():
    limit = volume_extra_size + 2
    first, second = split_volumes(b"abc", limit)
    _, other = split_volumes(b"xyz", limit)

    assert len(first) == limit
    assert join_volumes([second, first]) == b"abc"
    assert join_volumes(split_volumes(b"", limit)) == b""

    with pytest.raises(ContainerError):
        join_volumes([first])
    with pytest.raises(ContainerError):
        join_volumes([first, first])
    with pytest.raises(ContainerError):
        join_volumes([first, other])
    with pytest.raises(IntegrityError):
        join_volumes([first[:-1], second])
    with pytest.raises(ValueError):
        split_volumes(b"abc", volume_extra_size)


def test_full_cycle():
    data = b"hello"
    password = "password"
    encrypted = encrypt(data, password)
    volumes = split_volumes(encrypted, volume_extra_size + 20)
    assert len(volumes) > 1

    encoded = hamming_encode(volumes[0])
    damaged = bytes([encoded[0] ^ 1]) + encoded[1:]
    volumes[0] = hamming_decode(damaged)
    restored = join_volumes(reversed(volumes))

    assert decrypt(restored, password) == data

    damaged = bytes([encoded[0] ^ 3]) + encoded[1:]
    volumes[0] = hamming_decode(damaged)
    with pytest.raises(IntegrityError):
        join_volumes(volumes)
