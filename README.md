# The War of Eustrath — portable runtime reconstruction

This repository is for reconstructing a portable runtime for **The War of Eustrath HD (iOS, v1.2)**. The first targets are Windows and Linux; Android follows once the shared game core is stable.

This is not a source-level recompilation. The supplied archive contains a 32-bit ARMv7 Mach-O iOS executable and structured game data, but no original Objective-C source tree or Xcode project. The work therefore combines binary analysis, reproducible data tools, and a new platform-neutral runtime.

**Cross-chat handoff:** before continuing work in a new chat, read [the current project status](docs/PROJECT_STATUS.md) and [the reconstruction roadmap](docs/ROADMAP.md). Every resumed session must report the overall port-completion percentage and the per-stage breakdown using the fixed weighting and criteria recorded there. Do not equate the number of completed checklist items with the percentage of the whole port.

## Verified source material

- Persistent inventory of the original user-supplied files is maintained in [docs/SOURCE_MATERIALS.md](docs/SOURCE_MATERIALS.md). **Do not ask the user to upload the Eustrath HD archive or Mach-O executable again.** Retrieve the existing Library copy by its exact name and verify its recorded SHA-256 before binary analysis.

- 57 encrypted `.isn` scenarios; all 57 are reproducibly decoded by the repository toolchain.
- 55 `.fd` field maps: 58,850 cells and 33 distinct two-character tile codes.
- 42 `.nib` UIKit / Interface Builder archives exposing view structure, outlets, and references to external art assets.
- Retained Objective-C runtime metadata for systems including `ScriptInterpreter`, `GameStage`, `Map`, `Unit`, `Pilot`, `Battle`, `ImageManager`, and `SoundManager`.
- No original `.m`, `.h`, or `.xcodeproj` files in the supplied archive. The PNG and audio payloads referenced by the app are not present in this archive.

The original executable is used as a behavioral reference. It is not itself portable to Windows, Linux, or Android.

## Current implementation

### Data tools

- `tools/eustrath_des.py` and `tools/decrypt_scenarios.py` — dependency-free DES decryption matching the original `.isn` loader, including the unchanged partial-block tail.
- `tools/validate_maps.py` — validates and summarizes `.fd` map grids.
- `tools/analyze_scenarios.py` — lexical command/reference inventory without printing dialogue.
- `tools/scenario_parser.py` and `tools/parse_scenarios.py` — source-positioned structural parser and dialogue-free structural report.
- `tools/scenario_semantics.py` and `tools/inspect_semantics.py` — evidence-backed command shapes, event predicates, and metadata extraction.

### Headless runtime foundation

- `tools/runtime_state.py` — platform-neutral `GameStage`, `Unit`, `Pilot`, and `Battle` records. Unknown values remain `None`.
- `tools/headless_runtime.py`, `tools/if_conditions.py`, and `tools/run_headless.py` — conservative executor for verified opening setup operations and a limited native `#if` condition subset.
- `docs/HEADLESS_RUNTIME.md` — native evidence, supported behavior, and current limitations.

The headless runner handles the verified setup and scenario subset: Unit/Pilot creation and configuration, conditional branches, event registration/dispatch, native movement and placement, visibility/boarding/retreat operations, inventory changes, and recorded world-map presentation requests. Movement reads the original `.fd` field map, uses `Map.unitList`, the recovered mobility map and the native back-pointer route; presentation animations and audio are not rendered. The opening Stage01 setup pass processes all 37 commands and builds the expected eight live/map Units and six event descriptors.

Combat reconstruction is now composed through the native callers for the extracted Tianerx Optimus table. Ordinary weapons 0..4 build the primary AttackResult before `Unit.usedWeapon:`, optionally build and charge the reverse counter, apply the results through `Battle.battleSceneFinished`, and run the verified `Battle.finishBattle` / finish-turn state transitions. Arch Thunder (weapon index 5) uses the separate native `GameStage.areaAttack` path: it queues target-specific 0x30-byte results in `liveUnits` order, consumes resources through a `GameStageState` handoff, sets `didAttack`, clears `attackArea`, and signals `turnFinishedCondition`; the post-signal `finishAreaAttack` applies per-target effects, aggregate EXP and Pilot cleanup. The native `checkGameOver` predicate runs at the recovered pre-kill event-flush boundary.

The ordinary scripted `#attack` command is connected through `execute_section()` for Tianerx Optimus weapons 0..4: it performs the native live-Unit gate, selected-weapon movement, deterministic AttackResult construction, script `$hit` handling, one resource step, event-Battle handoff, and the separate user-touch / `finishEventAttack` tail. Arch Thunder's active-turn `areaWeaponId == 0` path is also composed separately. Generic scripted event-area attacks (IDs1..6) are now connected through `execute_section()` for the native non-nil-opponent path: ordered native shape selection, one AttackResult and `$hit` adjustment per target, direct hit/evade/HP/crash processing, and one `Unit.usedWeapon:` resource step after the target loop. No Battle is created; a nonblocking user-touch handoff is recorded. Deterministic target rolls use `event_area_attack_rolls`; field grids may be injected per directive or read from the original `.fd` map. All 151 static WeaponInfo records across 43 native UnitInfo IDs feed the dynamic calculation/result/resource helpers. Arch Thunder ID0 remains separate, and Hecatomb ID7 returns nil from the native shape factory. The AI nil-target `gainOfAreaAttack:` scoring and directional aim-point perimeter search are now reconstructed as tested helpers. Still open: wiring that helper into `aimAreaAttackByAI:target:nil` / the non-event generic area caller, player/AI callbacks, rendered UI/animation/audio, blocking waits, broader victory/defeat rules and a complete early mission. Ordinary event-attack movement/Battle sequencing remains Tianerx Optimus-only.

`GameStage.findNextActiveUnit` scheduling, active-Unit finish-turn accounting, pending Will presentation state and the final event flush are reconstructed as headless state transitions. Real `NSCondition` waits, a real time source, player/AI callbacks, rendered UI/audio, and visual effects are not simulated. The project is not yet a playable mission.
Against the supplied Stage01 opening section, the setup pass processes all 37 commands: 2 joins, 8 mounts, 10 sets, 8 appearances, 1 ignition request, 6 event registrations, and 2 chat markers. All 8 units resolve to native UnitInfo records, including the four Scout instances, and all mounted pilots resolve to PilotInfo records with base abilities and PP progression. It leaves 8 live/map units, no off-stage units, and 6 event descriptors. This is a deterministic setup-state pass, not a playable mission.

## Run locally

Python 3.10+ is required. No third-party Python packages are needed.

```bash
python -m unittest discover -s tests -v
python tools/decrypt_scenarios.py path/to/extracted/isn/files -o path/to/decoded
python tools/validate_maps.py path/to/extracted/maps
python tools/analyze_scenarios.py path/to/decoded
python tools/parse_scenarios.py path/to/decoded --strict
python tools/inspect_semantics.py path/to/decoded --strict
python tools/run_headless.py path/to/decoded/Stage01.txt --section 1 --maps path/to/maps
```

The headless CLI accepts decoded UTF-8 scenario text. Its JSON summary omits dialogue and command payloads.

## Development rules

1. Preserve original data and observed behavior; never normalize unknown directives or tile identifiers silently.
2. Separate game logic from rendering, audio, input, and platform lifecycle.
3. Keep the game core platform-neutral; put OS integration behind narrow adapters.
4. Add tests and record binary/runtime evidence before enabling a new state transition.
5. Do not commit the original executable, extracted media, or full scenario dialogue.
6. At the start of every new/resumed chat, read `docs/PROJECT_STATUS.md` and `docs/ROADMAP.md`; report the overall port percentage and the full stage breakdown before continuing implementation. Keep the status document current after meaningful milestones.

## Roadmap

1. Evidence inventory and reproducible format tools — in place.
2. Structural parser, command registry, and initial runtime data model — in place as a first pass.
3. Headless setup, verified conditionals, event collectors, native kill-event order, and the supported event flush/actions — implemented as a limited evidence-backed subset.
4. Deterministic simulation of one early mission — not yet achieved.
5. Windows/Linux renderer and input/audio adapters.
6. Android platform adapter reusing the same core.

See `docs/PROJECT_STATUS.md`, `docs/SOURCE_MATERIALS.md`, `docs/PORTABILITY_AUDIT.md`, `docs/SCENARIO_FORMAT.md`, `docs/SCRIPT_SEMANTICS.md`, `docs/HEADLESS_RUNTIME.md`, and `docs/ROADMAP.md`.
