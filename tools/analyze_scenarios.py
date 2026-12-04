#!/usr/bin/env python3
"""Summarize decoded Eustrath scenario text without emitting story content.

This is a lexical inventory tool, not a parser or executor. It accepts UTF-8
decoded scenario text and never prints dialogue or command payloads.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

DIRECTIVE_RE = re.compile(r"^\s*#([A-Za-z][A-Za-z0-9_-]*)(?=\s|:|$)")
ATTRIBUTE_RE = re.compile(r"\$attr\(\s*([^=,)]+?)\s*(?:=|[,)]|$)", re.IGNORECASE)
REFERENCE_RE = re.compile(r"\$(pilot|unit|item|pos|attr|region|time|weapon|flag|side|hit)\s*\(", re.I)
HEADER_RE = re.compile(r"^\s*#([A-Za-z][A-Za-z0-9_-]*)\s*:", re.M)


def collect_inputs(paths: list[Path]) -> list[Path]:
    found: set[Path] = set()
    for path in paths:
        if path.is_dir():
            found.update(item for item in path.rglob("*.txt") if item.is_file())
        elif path.is_file() and path.suffix.lower() == ".txt":
            found.add(path)
        else:
            raise FileNotFoundError(f"not a decoded .txt file or directory: {path}")
    return sorted(found)


def analyze_text(text: str) -> dict[str, object]:
    directives: Counter[str] = Counter()
    attributes: Counter[str] = Counter()
    references: Counter[str] = Counter()
    headers: Counter[str] = Counter()

    for line in text.splitlines():
        match = DIRECTIVE_RE.match(line)
        if match:
            directives[match.group(1).lower()] += 1

    attributes.update(match.group(1).strip().lower() for match in ATTRIBUTE_RE.finditer(text))
    references.update(match.group(1).lower() for match in REFERENCE_RE.finditer(text))
    headers.update(match.group(1).lower() for match in HEADER_RE.finditer(text))

    return {
        "bytes": len(text.encode("utf-8")),
        "directive_counts": dict(sorted(directives.items())),
        "attribute_counts": dict(sorted(attributes.items())),
        "reference_counts": dict(sorted(references.items())),
        "header_counts": dict(sorted(headers.items())),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path, help="decoded .txt files or directories")
    args = parser.parse_args(argv)
    try:
        files = collect_inputs(args.paths)
        if not files:
            raise ValueError("no decoded .txt files found")
        aggregate_directives: Counter[str] = Counter()
        aggregate_attributes: Counter[str] = Counter()
        aggregate_references: Counter[str] = Counter()
        aggregate_headers: Counter[str] = Counter()
        file_summaries: list[dict[str, object]] = []
        total_bytes = 0

        for path in files:
            summary = analyze_text(path.read_text(encoding="utf-8"))
            total_bytes += int(summary["bytes"])
            aggregate_directives.update(summary["directive_counts"])
            aggregate_attributes.update(summary["attribute_counts"])
            aggregate_references.update(summary["reference_counts"])
            aggregate_headers.update(summary["header_counts"])
            file_summaries.append({"path": str(path), **summary})
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    output = {
        "scenario_count": len(file_summaries),
        "total_utf8_bytes": total_bytes,
        "directive_counts": dict(sorted(aggregate_directives.items())),
        "attribute_counts": dict(sorted(aggregate_attributes.items())),
        "reference_counts": dict(sorted(aggregate_references.items())),
        "header_counts": dict(sorted(aggregate_headers.items())),
        "files": file_summaries,
    }
    json.dump(output, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
