#!/usr/bin/env python3
"""Run the verified setup-command subset from a decoded scenario section."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    from tools.headless_runtime import HeadlessScenarioRuntime
    from tools.scenario_parser import parse_file
except ModuleNotFoundError:  # pragma: no cover - direct script execution
    from headless_runtime import HeadlessScenarioRuntime
    from scenario_parser import parse_file


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", type=Path, help="decoded UTF-8 scenario text file")
    parser.add_argument("--section", default="1", help="section label to execute (default: 1)")
    parser.add_argument(
        "--maps", type=Path,
        help="directory containing the original .fd maps required by #move commands",
    )
    parser.add_argument(
        "--require-definitions", action="store_true",
        help="refuse to create placeholder Unit/Pilot records when no definition is loaded",
    )
    args = parser.parse_args(argv)
    try:
        document = parse_file(args.scenario)
        runtime = HeadlessScenarioRuntime(
            allow_placeholders=not args.require_definitions,
            map_directory=args.maps,
        )
        report = runtime.execute_section(document, args.section)
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    json.dump(report.summary(runtime.state), sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0 if report.stopped_at is None and not report.diagnostics else 1


if __name__ == "__main__":
    raise SystemExit(main())