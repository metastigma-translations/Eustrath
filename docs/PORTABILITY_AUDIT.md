# Portability audit — supplied Eustrath HD archive

## Executive assessment

**The project is worth pursuing as a runtime reconstruction.** The supplied material contains structured gameplay data and a reference executable, but it does not contain the original application source code. This is not a direct recompile or a simple API substitution exercise.

## Archive inventory verified during the first pass

| Item | Finding |
|---|---|
| Game identity | *The War of Eustrath*, version 1.2; developer credit in `About.html` is iQubi Inc. |
| Executable | 32-bit ARMv7 Mach-O iOS executable, approximately 1.15 MB |
| Scenario data | 57 encrypted `.isn` files; all 57 decode successfully with the repository tool |
| Field maps | 55 `.fd` files, 58,850 cells total, 33 distinct two-character tile codes |
| Interface resources | 42 `.nib` archives |
| Original source | No `.m`, `.h`, or `.xcodeproj` files in the supplied archive |
| Media | NIBs and the executable refer to image/audio resources, but the corresponding PNG/audio payloads are not present in this archive |

The decoded scenario files are kept outside this repository. The archive's decoded dialogue and event text is not needed to build the inspection tools and is deliberately not copied into Git.

## What the files tell us

### `.fd` field maps

The inspected `.fd` files are whitespace-separated grids of two-character tile identifiers. They can be validated without access to the artwork. All 55 inspected maps were rectangular; the dimensions vary by map. The validator in `tools/validate_maps.py` checks rectangularity and token shape but does not assign visual or gameplay meaning to tile identifiers.

### `.isn` scenario scripts

The encrypted `.isn` files contain readable scenario source after applying the game's decryption routine. The scripts use headers and a command-oriented language with references such as `$unit(...)`, `$pilot(...)`, `$pos(...)`, `$region(...)`, `$time(...)`, and `$attr(...)`.

The initial scan found 53 distinct directive names in the decoded scenario set. Examples include `set`, `appear`, `mount`, `when`, `if`, `endif`, `join`, `ignite`, `move`, `attack`, `transition`, `win`, and `lose`. This is a lexical inventory, not yet a formal grammar: command arity, argument types, event timing, and edge cases remain to be documented.

#### Reproducible decryption

The executable's `Scenario.loadScenario:` path calls `_DesReadBlock`, which uses the DES block routine initialized from the `_kEncryptKey` data symbol. The 8-byte key stored there is:

```text
09 8b 55 f4 83 c2 10 89
```

The loader processes complete 8-byte blocks as DES-ECB and leaves a final partial block (1–7 bytes) unchanged. There is no block padding to remove. The implementation is in `tools/eustrath_des.py`; the command-line wrapper is `tools/decrypt_scenarios.py`.

Validation performed against the supplied archive:

- All 57 `.isn` files decode as UTF-8.
- All 57 outputs match the previously recovered investigation copies byte-for-byte.
- A standard DES known-answer test passes in both encryption and decryption directions.
- A synthetic Eustrath-key test verifies the game-specific partial-block behavior.
- The full repository test suite contains 12 tests and passes locally.

The decryption utility does not emit scenario text to stdout. The decoded story files are not included in this repository.

### `.nib` interface archives

The 42 NIB files expose archived UIKit objects, labels, image views, buttons, view controllers, and outlet names. They also reference external art assets. This can guide screen reconstruction, but does not replace the missing image files or the Objective-C controller implementations.

### Original executable

The Mach-O binary is a useful behavioral reference. Its retained runtime metadata and strings include names associated with systems such as:

- `ScriptInterpreter`
- `GameStage`
- `Map`
- `Unit`
- `Battle`
- `ImageManager`
- `SoundManager`

It also contains references to Apple frameworks, including UIKit, CoreGraphics, QuartzCore/CoreAnimation, Foundation, and AVFoundation. Those dependencies prevent treating the binary itself as a portable executable.

## Feasibility and risks

| Area | Assessment | Main remaining work |
|---|---|---|
| Scenario data | Promising | Specify the command grammar and execution semantics |
| Field maps | Promising | Determine tile meaning, terrain effects, collision/movement rules, and rendering mapping |
| UI layout | Partial | Rebuild screens from NIB structure; obtain or recreate art |
| Battle and unit rules | Unknown-to-partial | Recover state transitions, formulas, AI behavior, and event ordering from binary behavior |
| Graphics | Blocked for visual fidelity | Obtain the missing image payloads or recreate licensed/authorized replacements |
| Audio | Blocked for audio fidelity | Obtain the missing audio payloads and understand sound/music timing |
| Platform support | Feasible after core exists | Implement portable rendering/input/audio/platform adapters |

## Recommended technical direction

Build a platform-neutral game core and keep OS integration outside it. Windows and Linux should be the first playable targets because they allow rapid iteration on the reconstructed game loop. Android should consume the same core through a thin platform layer after the core APIs stabilize.

Do not select a rendering or audio backend until the data model and required rendering features are better understood. The immediate work should be a deterministic parser and headless simulation, not an empty graphical shell.
