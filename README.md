# The War of Eustrath — portable runtime research

This repository is for reconstructing a portable runtime for **The War of Eustrath HD (iOS, v1.2)**. Windows and Linux are the first desktop targets; Android follows after the shared core stabilizes.

This is not a source-level recompilation. The supplied archive contains a 32-bit ARMv7 Mach-O iOS executable and game data, but no original Objective-C source tree or Xcode project. The work therefore focuses on understanding the original data and behavior, then implementing a new platform-neutral runtime.

## Verified starting point

- 57 scenario files from the supplied archive were decoded in the investigation workspace. Their full story text is intentionally not committed here.
- 55 field maps are readable as rectangular grids: 58,850 cells and 33 distinct two-character tile codes.
- 42 NIB files expose archived UIKit interface structure, outlets, and references to external image assets.
- The executable retains Objective-C metadata and references to systems including ScriptInterpreter, GameStage, Map, Unit, Battle, ImageManager, and SoundManager.
- The archive has no .m/.h source files or .xcodeproj project. Referenced PNG and audio payloads are also absent.

See docs/PORTABILITY_AUDIT.md and docs/ROADMAP.md.

## Repository tools

- tools/validate_maps.py validates and summarizes extracted .fd map grids.
- tools/analyze_scenarios.py summarizes directive, attribute, reference, and header usage in decoded scenario text without printing dialogue.
- tests/ contains unit tests for the inspection tools.
- .github/workflows/validate.yml runs the checks on pushes and pull requests.

The scenario analyzer accepts decoded text files. It does not yet decrypt original encrypted .isn files. That step must be made reproducible and independently tested before it becomes part of the repository toolchain.

## Run locally

Python 3.10+ is required; no third-party packages are needed.

    python -m unittest discover -s tests -v
    python tools/validate_maps.py path/to/extracted/maps
    python tools/analyze_scenarios.py path/to/decoded/scenarios

Both tools emit JSON and do not modify their inputs.

## Development principles

1. Preserve observed behavior and original data; do not silently normalize unknown commands or tile codes.
2. Keep gameplay and scenario interpretation separate from rendering, audio, input, and platform lifecycle.
3. Put platform-specific code behind narrow interfaces.
4. Add parser tests or recorded behavioral observations before implementing newly understood format features.
5. Do not commit the original executable, extracted media, or full copyrighted dialogue/script text.

## Initial milestone order

1. Research tools and format documentation.
2. Scenario-language parser and explicit game-state model.
3. Deterministic headless simulation of a small scenario slice.
4. Desktop renderer and input layer for Windows/Linux.
5. Android platform layer after the core stabilizes.
