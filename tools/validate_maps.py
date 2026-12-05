#!/usr/bin/env python3
"""Validate .fd grids and resolve native fieldType identifiers.

The JSON inventory keeps original short codes intact. parse_field_type_grid()
is the explicit bridge from those two-character codes to the native map
fieldType numbers used by movement-cost lookup.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

try:
    from tools.field_info import FIELD_TYPE_BY_SHORT_NAME
except ModuleNotFoundError:  # pragma: no cover - direct script execution
    from field_info import FIELD_TYPE_BY_SHORT_NAME

TOKEN_RE = re.compile(r"^[A-Za-z0-9]{2}$")


@dataclass(frozen=True)
class MapSummary:
    path: str
    width: int
    height: int
    cells: int
    tile_counts: dict[str, int]


@dataclass(frozen=True)
class FieldTypeGrid:
    path: str
    width: int
    height: int
    field_types: tuple[int, ...]


def parse_map_text(text: str, source: str = "<memory>") -> MapSummary:
    rows: list[list[str]] = []
    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped:
            continue
        tokens = stripped.split()
        bad = [token for token in tokens if TOKEN_RE.fullmatch(token) is None]
        if bad:
            raise ValueError(
                f"{source}:{line_number}: invalid tile token(s): {', '.join(bad)}"
            )
        rows.append(tokens)

    if not rows:
        raise ValueError(f"{source}: map contains no rows")

    expected_width = len(rows[0])
    for row_index, row in enumerate(rows, start=1):
        if len(row) != expected_width:
            raise ValueError(
                f"{source}:{row_index}: expected {expected_width} cells, got {len(row)}"
            )

    counts = Counter(token for row in rows for token in row)
    return MapSummary(
        path=source,
        width=expected_width,
        height=len(rows),
        cells=expected_width * len(rows),
        tile_counts=dict(sorted(counts.items())),
    )


def parse_field_type_grid(text: str, source: str = "<memory>") -> FieldTypeGrid:
    """Parse a .fd map and resolve each short code to the native fieldType ID.

    The returned field_types tuple is row-major and can be passed directly to
    tools.mobility_map.build_mobility_map(...).
    """
    summary = parse_map_text(text, source)
    rows = [
        line.strip().split()
        for line in text.splitlines()
        if line.strip()
    ]
    field_ids: list[int] = []
    for row_index, row in enumerate(rows, start=1):
        for column_index, short_name in enumerate(row, start=1):
            field_type = FIELD_TYPE_BY_SHORT_NAME.get(short_name)
            if field_type is None:
                raise ValueError(
                    f"{source}:{row_index}:{column_index}: unknown native field code {short_name!r}"
                )
            field_ids.append(field_type)
    return FieldTypeGrid(summary.path, summary.width, summary.height, tuple(field_ids))


def collect_maps(paths: list[Path]) -> list[Path]:
    found: set[Path] = set()
    for path in paths:
        if path.is_dir():
            found.update(item for item in path.rglob("*.fd") if item.is_file())
        elif path.is_file() and path.suffix.lower() == ".fd":
            found.add(path)
        else:
            raise FileNotFoundError(f"not a .fd file or directory: {path}")
    return sorted(found)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path, help=".fd files or directories")
    args = parser.parse_args(argv)
    try:
        files = collect_maps(args.paths)
        if not files:
            raise ValueError("no .fd files found")
        summaries = [
            parse_map_text(path.read_text(encoding="utf-8"), str(path))
            for path in files
        ]
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    tile_totals: Counter[str] = Counter()
    dimensions: Counter[str] = Counter()
    for summary in summaries:
        tile_totals.update(summary.tile_counts)
        dimensions[f"{summary.width}x{summary.height}"] += 1

    output = {
        "map_count": len(summaries),
        "total_cells": sum(item.cells for item in summaries),
        "distinct_tile_codes": len(tile_totals),
        "dimensions": dict(sorted(dimensions.items())),
        "tile_counts": dict(sorted(tile_totals.items())),
        "maps": [asdict(item) for item in summaries],
    }
    json.dump(output, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
