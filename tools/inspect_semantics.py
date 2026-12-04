#!/usr/bin/env python3
"""Dialogue-free semantic inventory for decoded Eustrath scenario files."""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

try:
    from tools.scenario_semantics import build_plan_from_file
except ModuleNotFoundError:  # pragma: no cover
    from scenario_semantics import build_plan_from_file


def collect_inputs(paths: list[Path]) -> list[Path]:
    result = set()
    for path in paths:
        if path.is_dir():
            result.update(p for p in path.rglob("*.txt") if p.is_file())
        elif path.is_file() and path.suffix.lower() == ".txt":
            result.add(path)
        else:
            raise FileNotFoundError(f"not a decoded .txt file or directory: {path}")
    return sorted(result)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--strict", action="store_true", help="fail if command shape / structure diagnostics exist")
    args = parser.parse_args(argv)
    try:
        files = collect_inputs(args.paths)
        if not files:
            raise ValueError("no decoded .txt files found")
        plans = [build_plan_from_file(path) for path in files]
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    commands = Counter()
    families = Counter()
    handlers = Counter()
    triggers = Counter()
    trigger_handlers = Counter()
    targets = Counter()
    metadata = Counter()
    diagnostics = []
    unresolved = {}
    for plan in plans:
        for command in plan.commands:
            commands[command.name] += 1
            families[command.family] += 1
            handlers[command.handler or "unmapped"] += 1
            if command.event_trigger:
                trigger = command.event_trigger
                triggers[trigger.predicate or "unclassified"] += 1
                trigger_handlers[trigger.runtime_handler or "unmapped"] += 1
                if trigger.target_section:
                    targets[trigger.target_section] += 1
        for field_name in plan.summary()["metadata_fields_present"]:
            metadata[field_name] += 1
        diagnostics.extend(plan.diagnostics)
        if plan.unresolved_event_targets:
            unresolved[Path(plan.source).name] = plan.unresolved_event_targets

    report = {
        "scenario_count": len(plans),
        "section_count": sum(len(plan.sections) for plan in plans),
        "command_count": sum(len(plan.commands) for plan in plans),
        "command_counts": dict(sorted(commands.items())),
        "family_counts": dict(sorted(families.items())),
        "handler_counts": dict(sorted(handlers.items())),
        "metadata_field_presence": dict(sorted(metadata.items())),
        "when_predicate_counts": dict(sorted(triggers.items())),
        "when_runtime_handler_counts": dict(sorted(trigger_handlers.items())),
        "when_target_counts": dict(sorted(targets.items())),
        "diagnostic_count": len(diagnostics),
        "diagnostics": diagnostics,
        "unresolved_event_targets_by_file": unresolved,
        "files": [plan.summary() for plan in plans],
    }
    json.dump(report, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\\n")
    return 1 if args.strict and diagnostics else 0


if __name__ == "__main__":
    raise SystemExit(main())
