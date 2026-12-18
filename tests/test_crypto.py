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


def test_encryption_authenticates_password_key_file_and_ciphertext():
    payload = bytes(range(256)) * 10
    password = "пароль"
    key_file = b"\x00key\xff"
    encrypted = encrypt(payload, password, key_file)
    assert encrypt(payload, password, key_file) != encrypted
    assert decrypt(encrypted, password, key_file) == payload
    for supplied_password, supplied_key_file in [("wrong", key_file), (password, None)]:
        with pytest.raises(AuthenticationError):
            decrypt(encrypted, supplied_password, supplied_key_file)
    with pytest.raises(AuthenticationError):
        decrypt(encrypted[:-1] + bytes([encrypted[-1] ^ 1]), password, key_file)
    with pytest.raises(ContainerError):
        decrypt(encrypted[:10], password, key_file)


def test_hamming_corrects_every_single_bit_position():
    payload = bytes(range(256))
    encoded = hamming_encode(payload)
    assert hamming_decode(encoded) == payload
    for bit in range(7):
        assert hamming_decode(bytes(value ^ (1 << bit) for value in encoded)) == payload
    with pytest.raises(ContainerError):
        hamming_decode(encoded[:-1])


def test_volume_validation():
    limit = volume_extra_size + 8
    first, second = split_volumes(b"example payload", limit)
    assert len(first) == limit
    assert join_volumes([second, first]) == b"example payload"
    assert join_volumes(split_volumes(b"", limit)) == b""
    with pytest.raises(ContainerError):
        join_volumes([first])
    with pytest.raises(ContainerError):
        join_volumes([first, first])
    with pytest.raises(ContainerError):
        join_volumes([first, split_volumes(b"another payload", limit)[1]])
    with pytest.raises(IntegrityError):
        join_volumes([first[:-1] + bytes([first[-1] ^ 1]), second])
    with pytest.raises(ValueError):
        split_volumes(b"data", volume_extra_size)


def test_complete_pipeline_with_damaged_and_reordered_volumes():
    payload = bytes(range(256))
    encrypted = encrypt(payload, "password")
    volumes = split_volumes(encrypted, volume_extra_size + 35)
    assert len(volumes) > 1
    encoded = [hamming_encode(volume) for volume in volumes]
    damaged = [bytes([volume[0] ^ 4]) + volume[1:] for volume in encoded]
    restored = join_volumes(hamming_decode(volume) for volume in reversed(damaged))
    assert decrypt(restored, "password") == payload

    damaged[0] = bytes([encoded[0][0] ^ 3]) + encoded[0][1:]
    with pytest.raises(IntegrityError):
        join_volumes(hamming_decode(volume) for volume in damaged)
