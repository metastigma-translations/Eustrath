#!/usr/bin/env python3
"""Decrypt Eustrath HD .isn scenario files to UTF-8 text without printing it."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:  # Support both `python tools/decrypt_scenarios.py` and module imports.
    from tools.eustrath_des import EUSTRATH_KEY, decrypt_scenario_bytes
except ModuleNotFoundError:  # pragma: no cover - direct script execution path
    from eustrath_des import EUSTRATH_KEY, decrypt_scenario_bytes


def collect_inputs(paths: list[Path]) -> list[Path]:
    found: set[Path] = set()
    for path in paths:
        if path.is_dir():
            found.update(item for item in path.rglob("*.isn") if item.is_file())
        elif path.is_file() and path.suffix.lower() == ".isn":
            found.add(path)
        else:
            raise FileNotFoundError(f"not a .isn file or directory: {path}")
    return sorted(found)


def decrypt_file(source: Path, destination: Path, key: bytes = EUSTRATH_KEY) -> int:
    encrypted = source.read_bytes()
    plaintext = decrypt_scenario_bytes(encrypted, key)
    # All inspected scenario files are UTF-8 text. Fail closed on a wrong key
    # or corrupt input rather than writing a binary-looking output as .txt.
    plaintext.decode("utf-8", errors="strict")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".tmp")
    try:
        temporary.write_bytes(plaintext)
        temporary.replace(destination)
    finally:
        if temporary.exists():
            temporary.unlink()
    return len(plaintext)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path, help=".isn files or directories")
    parser.add_argument(
        "-o", "--output-dir", type=Path,
        help="output directory (default: decoded next to the first input)",
    )
    parser.add_argument(
        "--key-hex", default=EUSTRATH_KEY.hex(),
        help="8-byte DES key in hex (default: built-in Eustrath HD key)",
    )
    args = parser.parse_args(argv)

    try:
        key = bytes.fromhex(args.key_hex)
        if len(key) != 8:
            raise ValueError("--key-hex must contain exactly 16 hexadecimal characters")
        inputs = collect_inputs(args.paths)
        if not inputs:
            raise ValueError("no .isn files found")
        output_dir = args.output_dir or (
            args.paths[0] / "decoded" if args.paths[0].is_dir()
            else args.paths[0].parent / "decoded"
        )
        for source in inputs:
            destination = output_dir / (source.stem + ".txt")
            size = decrypt_file(source, destination, key)
            print(f"decoded {source.name} -> {destination} ({size} bytes)")
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
