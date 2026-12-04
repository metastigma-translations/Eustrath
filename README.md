# The War of Eustrath — portable runtime research

This repository is for reconstructing a portable runtime for **The War of Eustrath HD (iOS, v1.2)**, with Windows and Linux as the first desktop targets and Android as a subsequent target.

This is not a source-level recompilation of the original iOS app. The supplied archive contains a 32-bit ARMv7 Mach-O executable and game data, but no original Objective-C source tree or Xcode project. The current work therefore focuses on documenting the original data formats and behavior, then implementing a new, platform-neutral runtime.

## Current verified starting point

- 57 encrypted `.isn` scenario files are now reproducibly decoded by the repository toolchain. Their full story text is intentionally not committed here.
- 55 `.fd` field maps are readable as regular rectangular grids. The inspected maps contain 58,850 cells and 33 distinct two-character tile codes.
- 42 `.nib` files are archived UIKit / Interface Builder interface resources. They expose view structure, outlet names, and references to external image files.
- The original executable retains Objective-C runtime metadata and references to the original game systems, including `ScriptInterpreter`, `GameStage`, `Map`, `Unit`, `Battle`, `ImageManager`, and `SoundManager`.
- The archive does not contain the original `.m` / `.h` source files or `.xcodeproj` project. Referenced PNG and audio payloads are also absent from this archive.

See [the portability audit](docs/PORTABILITY_AUDIT.md) and [the reconstruction roadmap](docs/ROADMAP.md).

## Repository contents

- `tools/eustrath_des.py` — dependency-free DES block implementation and the game-specific scenario decryption routine.
- `tools/decrypt_scenarios.py` — decode original `.isn` files to UTF-8 text.
- `tools/validate_maps.py` — validate and summarize extracted `.fd` map grids.
- `tools/analyze_scenarios.py` — summarize command and attribute usage in decoded scenario text without printing or storing dialogue.
- `tests/` — unit tests for the inspection and decryption tools.
- `.github/workflows/validate.yml` — runs the Python checks on pushes and pull requests.

## Run the tools

Python 3.10 or newer is required. No third-party Python packages are needed.

```bash
python -m unittest discover -s tests -v
python tools/decrypt_scenarios.py path/to/extracted/isn/files -o path/to/decoded
python tools/validate_maps.py path/to/extracted/maps
python tools/analyze_scenarios.py path/to/decoded
```

The decryptor uses the key recovered from the original executable by default. It decrypts complete 8-byte DES blocks and preserves any final 1–7 bytes exactly as the original loader does. It validates UTF-8 before writing output and does not print scenario contents. Use `--key-hex` only when testing another key.

## Development principles

1. Preserve original game data and observed behavior; do not silently normalize unknown commands or tile codes.
2. Separate game rules and scenario interpretation from rendering, audio, input, and platform lifecycle.
3. Keep the core portable. Platform-specific code belongs behind narrow interfaces.
4. Add a parser test or a recorded behavioral observation before implementing each newly understood format feature.
5. Do not commit the original executable, extracted media, or full copyrighted dialogue/script text.

## Planned targets

1. **Research tools and format documentation** (current stage).
2. Scenario language parser and explicit game-state model.
3. Deterministic headless simulation of a small scenario slice.
4. Desktop renderer and input layer for Windows/Linux.
5. Android platform layer after the core interfaces stabilize.
