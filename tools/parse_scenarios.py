#!/usr/bin/env python3
"""Parse decoded Eustrath scenarios and emit a dialogue-free structural report."""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

try:
    from tools.scenario_parser import CommentLine, Directive, TextLine, parse_file
except ModuleNotFoundError:  # pragma: no cover - direct script execution path
    from scenario_parser import CommentLine, Directive, TextLine, parse_file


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


def summarize(path: Path) -> dict[str, object]:
    document = parse_file(path)
    directives = Counter()
    references = Counter()
    sections = Counter()
    text_line_count = 0
    comment_line_count = 0
    conditional_count = 0
    colon_forms = Counter()
    event_targets = Counter()

    for section in document.sections:
        sections[section.label] += 1
        for node in section.nodes:
            if isinstance(node, Directive):
                directives[node.name] += 1
                if node.colon_form:
                    colon_forms[node.name] += 1
                if node.name == "if":
                    conditional_count += 1
                for token in node.tokens:
                    if token.kind == "REFERENCE" and token.name:
                        references[token.name] += 1
                if node.name == "when":
                    values = [token.value for token in node.tokens]
                    for index, value in enumerate(values[:-1]):
                        if value.lower() == "go":
                            event_targets[values[index + 1]] += 1
            elif isinstance(node, TextLine):
                text_line_count += 1
            elif isinstance(node, CommentLine):
                comment_line_count += 1

    event_sections = Counter(label for label in sections if label.isdigit())
    missing_targets = sorted(target for target in event_targets if target not in event_sections)
    return {
        "source": path.name,
        "section_count": len(document.sections),
        "section_labels": dict(sorted(sections.items())),
        "directive_counts": dict(sorted(directives.items())),
        "colon_header_counts": dict(sorted(colon_forms.items())),
        "reference_counts": dict(sorted(references.items())),
        "conditional_count": conditional_count,
        "event_target_counts": dict(sorted(event_targets.items())),
        "unresolved_event_targets": missing_targets,
        "active_text_line_count": text_line_count,
        "comment_line_count": comment_line_count,
        "diagnostics": document.diagnostics,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path, help="decoded .txt files or directories")
    parser.add_argument("--strict", action="store_true", help="return failure if structural diagnostics exist")
    args = parser.parse_args(argv)
    try:
        files = collect_inputs(args.paths)
        if not files:
            raise ValueError("no decoded .txt files found")
        results = [summarize(path) for path in files]
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    directives: Counter[str] = Counter()
    references: Counter[str] = Counter()
    sections: Counter[str] = Counter()
    all_diagnostics = []
    for result in results:
        directives.update(result["directive_counts"])
        references.update(result["reference_counts"])
        sections.update(result["section_labels"])
        all_diagnostics.extend(result["diagnostics"])
    report = {
        "scenario_count": len(results),
        "total_sections": sum(result["section_count"] for result in results),
        "directive_counts": dict(sorted(directives.items())),
        "reference_counts": dict(sorted(references.items())),
        "section_label_counts": dict(sorted(sections.items())),
        "diagnostic_count": len(all_diagnostics),
        "diagnostics": all_diagnostics,
        "files": results,
    }
    json.dump(report, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    return 1 if args.strict and all_diagnostics else 0


if __name__ == "__main__":
    raise SystemExit(main())
