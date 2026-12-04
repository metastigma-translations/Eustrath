"""Dependency-free DES block primitive and Eustrath .isn decryption.

The original ARMv7 executable calls _DesReadBlock() from Scenario.loadScenario:
whole 8-byte blocks are DES-ECB decrypted; a final 1..7-byte remainder is
left untouched. _kEncryptKey is the 8-byte value below.
"""
from __future__ import annotations

BLOCK_SIZE = 8
EUSTRATH_KEY = bytes.fromhex("098b55f483c21089")


def _t(value: str) -> tuple[int, ...]:
    return tuple(map(int, value.split()))


_IP = _t("58 50 42 34 26 18 10 2 60 52 44 36 28 20 12 4 62 54 46 38 30 22 14 6 64 56 48 40 32 24 16 8 57 49 41 33 25 17 9 1 59 51 43 35 27 19 11 3 61 53 45 37 29 21 13 5 63 55 47 39 31 23 15 7")
_FP = _t("40 8 48 16 56 24 64 32 39 7 47 15 55 23 63 31 38 6 46 14 54 22 62 30 37 5 45 13 53 21 61 29 36 4 44 12 52 20 60 28 35 3 43 11 51 19 59 27 34 2 42 10 50 18 58 26 33 1 41 9 49 17 57 25")
_E = _t("32 1 2 3 4 5 4 5 6 7 8 9 8 9 10 11 12 13 12 13 14 15 16 17 16 17 18 19 20 21 20 21 22 23 24 25 24 25 26 27 28 29 28 29 30 31 32 1")
_P = _t("16 7 20 21 29 12 28 17 1 15 23 26 5 18 31 10 2 8 24 14 32 27 3 9 19 13 30 6 22 11 4 25")
_PC1 = _t("57 49 41 33 25 17 9 1 58 50 42 34 26 18 10 2 59 51 43 35 27 19 11 3 60 52 44 36 63 55 47 39 31 23 15 7 62 54 46 38 30 22 14 6 61 53 45 37 29 21 13 5 28 20 12 4")
_PC2 = _t("14 17 11 24 1 5 3 28 15 6 21 10 23 19 12 4 26 8 16 7 27 20 13 2 41 52 31 37 47 55 30 40 51 45 33 48 44 49 39 56 34 53 46 42 50 36 29 32")
_SHIFTS = _t("1 1 2 2 2 2 2 2 1 2 2 2 2 2 2 1")
_SBOX_HEX = (
    "e4d12fb83a6c59070f74e2d1a6cb953841e8d62bfc973a50fc8249175b3ea06d",
    "f18e6b34972dc05a3d47f28ec01a69b50e7ba4d158c6932fd8a13f42b67c05e9",
    "a09e63f51dc7b428d709346a285ecbf1d6498f30b12c5ae71ad069874fe3b52c",
    "7de3069a1285bc4fd8b56f03472c1ae9a690cb7df13e52843f06a1d8945bc72e",
    "2c417ab6853fd0e9eb2c47d150fa3986421bad78f9c5630eb8c71e2d6f09a453",
    "c1af92680d34e75baf427c9561de0b389ef528c3704a1db6432c95fabe17608d",
    "4b2ef08d3c975a61d0b7491ae35c2f8614bdc37eaf6805926bd814a7950fe23c",
    "d2846fb1a93e50c71fd8a374c56b0e927b419ce206adf35821e74a8dfc90356b",
)
_SBOX = tuple(tuple(int(n, 16) for n in box) for box in _SBOX_HEX)


def _permute(value: int, table: tuple[int, ...], width: int) -> int:
    out = 0
    for bit in table:
        out = (out << 1) | ((value >> (width - bit)) & 1)
    return out


def _keys(key: bytes) -> tuple[int, ...]:
    if len(key) != BLOCK_SIZE:
        raise ValueError("DES key must be exactly 8 bytes")
    state = _permute(int.from_bytes(key, "big"), _PC1, 64)
    c, d = state >> 28, state & 0x0FFFFFFF
    result = []
    for shift in _SHIFTS:
        c = ((c << shift) | (c >> (28 - shift))) & 0x0FFFFFFF
        d = ((d << shift) | (d >> (28 - shift))) & 0x0FFFFFFF
        result.append(_permute((c << 28) | d, _PC2, 56))
    return tuple(result)


def _f(right: int, key: int) -> int:
    expanded = _permute(right, _E, 32) ^ key
    substituted = 0
    for index, box in enumerate(_SBOX):
        chunk = (expanded >> (42 - index * 6)) & 0x3F
        row = ((chunk & 0x20) >> 4) | (chunk & 1)
        column = (chunk >> 1) & 0x0F
        substituted = (substituted << 4) | box[row * 16 + column]
    return _permute(substituted, _P, 32)


def des_block(block: bytes, key: bytes, *, decrypt: bool = True) -> bytes:
    """Apply DES to exactly one 8-byte block."""
    if len(block) != BLOCK_SIZE:
        raise ValueError("DES block must be exactly 8 bytes")
    round_keys = _keys(key)
    if decrypt:
        round_keys = tuple(reversed(round_keys))
    state = _permute(int.from_bytes(block, "big"), _IP, 64)
    left, right = state >> 32, state & 0xFFFFFFFF
    for subkey in round_keys:
        left, right = right, left ^ _f(right, subkey)
    final = _permute((right << 32) | left, _FP, 64)
    return final.to_bytes(BLOCK_SIZE, "big")


def decrypt_scenario_bytes(data: bytes, key: bytes = EUSTRATH_KEY) -> bytes:
    """Mirror _DesReadBlock: decrypt full blocks and preserve the short tail."""
    if len(key) != BLOCK_SIZE:
        raise ValueError("Eustrath DES key must be exactly 8 bytes")
    full_length = len(data) - len(data) % BLOCK_SIZE
    output = bytearray(full_length)
    for offset in range(0, full_length, BLOCK_SIZE):
        output[offset:offset + BLOCK_SIZE] = des_block(data[offset:offset + BLOCK_SIZE], key)
    return bytes(output) + data[full_length:]
