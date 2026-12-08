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

The 55 original `.fd` files are whitespace-separated rectangular grids of two-character ASCII alphanumeric field codes: 58,850 cells and 33 distinct codes. `tools/validate_maps.py` validates shape/token constraints, and `tools/field_info.py` maps those codes to the native 37-entry `fieldType` table with distinct Walk/Hover/Fly movement-cost columns. The exact dimensions and complete mapping are specified in [FIELD_MAP_FORMAT.md](FIELD_MAP_FORMAT.md). Visual tile artwork and any remaining collision/rendering semantics are separate from this data format.

### `.isn` scenario scripts

The encrypted `.isn` files contain readable scenario source after applying the game's decryption routine. The scripts use headers and a command-oriented language with references such as `$unit(...)`, `$pilot(...)`, `$pos(...)`, `$region(...)`, `$time(...)`, and `$attr(...)`.

The scan found 53 distinct directive spellings in the decoded scenario set. Command arities, observed value forms, typed references, the supported `#set` attribute domain, and implemented `#if` qualifiers are now documented in [SCENARIO_FORMAT.md](SCENARIO_FORMAT.md) and [SCRIPT_SEMANTICS.md](SCRIPT_SEMANTICS.md). These specifications are corpus- and evidence-bounded: unresolved runtime timing, the Stage38 `equipable=false` consumer, unknown directives and unsupported values remain explicit rather than being inferred from names.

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

The 42 NIB files expose archived UIKit objects, labels, image views, buttons, view controllers, outlet names, and external image placeholders. All 42 archives were parsed using the version-1.9 NIBArchive binary layout; the object-level resource graph contains 240 image placeholders, 173 distinct filenames and 361 consumer edges. See [NIB_ARCHIVE_FORMAT.md](NIB_ARCHIVE_FORMAT.md), [ASSET_REFERENCE_INDEX.md](ASSET_REFERENCE_INDEX.md), and [NIB_RESOURCE_INDEX.csv](NIB_RESOURCE_INDEX.csv). This guides screen reconstruction but does not replace the missing image payloads or Objective-C controller implementations.

### Music and named sound resources

Although the supplied archive has no music or sound payload bytes, the original Mach-O does establish the bundle lookup formats. Scenario BGM names are loaded as `Music_<id>.m4a` through `NSBundle.mainBundle pathForResource:ofType:`; named `#playsound` events load `<name>.wav` through the corresponding `SoundManager.soundDataNamed:` path. The current scenario corpus has seven BGM identifiers and six named SFX resources. The internal M4A codec and WAV sample encoding remain unknown without the payloads. The exact call chains and Objective-C string constants are documented in [MEDIA_RESOURCE_FORMAT.md](MEDIA_RESOURCE_FORMAT.md).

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
| Audio | Lookup formats verified; media fidelity still blocked | Obtain original audio payloads, verify internal codecs/sample properties, and reproduce timing/loop behavior; exact `.m4a` BGM and `.wav` named-SFX lookup is documented |
| Platform support | Feasible after core exists | Implement portable rendering/input/audio/platform adapters |

## Recommended technical direction

Build a platform-neutral game core and keep OS integration outside it. Windows and Linux should be the first playable targets because they allow rapid iteration on the reconstructed game loop. Android should consume the same core through a thin platform layer after the core APIs stabilize.

Do not select a rendering or audio backend until the data model and required rendering features are better understood. The immediate work should be a deterministic parser and headless simulation, not an empty graphical shell.
