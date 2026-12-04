# Portability audit — supplied Eustrath HD archive

## Executive assessment

**Worth pursuing as a runtime reconstruction.** The supplied material contains structured gameplay data and a reference executable, but not the original application source code. This is not a direct recompile or a simple API-substitution exercise.

## Archive inventory

| Item | Finding |
|---|---|
| Game identity | The War of Eustrath, version 1.2; About.html credits iQubi Inc. |
| Executable | 32-bit ARMv7 Mach-O iOS executable, approximately 1.15 MB |
| Scenario data | 57 .isn files decoded in the investigation workspace |
| Field maps | 55 .fd files; 58,850 cells; 33 distinct two-character tile codes |
| Interface resources | 42 .nib archives |
| Original source | No .m, .h, or .xcodeproj files in the supplied archive |
| Media | NIBs and the executable refer to image/audio resources, but the corresponding PNG/audio payloads are not in this archive |

Decoded scenario text is kept outside this repository. Full dialogue and event text are not needed to build the inspection tools and are deliberately not copied into Git.

## What the files tell us

### Field maps (.fd)

The inspected files are whitespace-separated grids of two-character tile identifiers. They can be validated without access to the artwork. All 55 inspected maps were rectangular; dimensions vary by map. The validator checks rectangularity and token shape but does not assign visual or gameplay meaning to tile identifiers.

### Scenario scripts (.isn)

The encrypted scenario files were decoded during the initial investigation. Their readable contents use headers and a command-oriented language with references such as $unit(...), $pilot(...), $pos(...), $region(...), $time(...), and $attr(...).

The lexical scan found 53 distinct directive names in the decoded scenario set. Examples include set, appear, mount, when, if, endif, join, ignite, move, attack, transition, win, and lose. This is not yet a formal grammar: command arity, argument types, event timing, and edge cases remain to be documented.

**Reproducibility gap:** the initial investigation identified the DES-based scenario-loading path and recovered decoded files, but a standalone decryptor has not yet been added here. Do not treat .isn decryption as a reproducible repository tool until the algorithm, key handling, padding, and test vectors have been documented and independently tested.

### Interface archives (.nib)

The 42 NIB files expose archived UIKit objects, labels, image views, buttons, view controllers, and outlet names. They also reference external art assets. This can guide screen reconstruction, but does not replace missing images or the Objective-C controller implementations.

### Original executable

The Mach-O binary is a behavioral reference. Its retained runtime metadata and strings include names associated with systems such as:

- ScriptInterpreter
- GameStage
- Map
- Unit
- Battle
- ImageManager
- SoundManager

The binary also refers to Apple frameworks including UIKit, CoreGraphics, QuartzCore/CoreAnimation, Foundation, and AVFoundation. Those dependencies prevent treating the binary itself as a portable executable.

## Feasibility and risks

| Area | Assessment | Remaining work |
|---|---|---|
| Scenario data | Promising | Make decryption reproducible; specify grammar and execution semantics |
| Field maps | Promising | Determine tile meaning, terrain effects, movement rules, and rendering mapping |
| UI layout | Partial | Rebuild screens from NIB structure; obtain or recreate art |
| Battle and unit rules | Partial/unknown | Recover state transitions, formulas, AI behavior, and event ordering |
| Graphics | Blocked for visual fidelity | Obtain missing image payloads or create authorized replacements |
| Audio | Blocked for audio fidelity | Obtain missing audio payloads and understand timing |
| Platform support | Feasible after core exists | Implement portable rendering/input/audio/platform adapters |

## Recommended direction

Build a platform-neutral game core and keep OS integration outside it. Windows and Linux are sensible first playable targets because they allow rapid iteration on the reconstructed game loop. Android should use the same core through a thin platform layer after the core APIs stabilize.

Do not choose a rendering or audio backend until the data model and required features are better understood. The immediate work should be a deterministic parser and headless simulation, not an empty graphical shell.
