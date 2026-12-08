# The War of Eustrath — portable runtime reconstruction

This repository is for reconstructing a portable runtime for **The War of Eustrath HD (iOS, v1.2)**. The first targets are Windows and Linux; Android follows once the shared game core is stable.

This is not a source-level recompilation. The supplied archive contains a 32-bit ARMv7 Mach-O iOS executable and structured game data, but no original Objective-C source tree or Xcode project. The work therefore combines binary analysis, reproducible data tools, and a new platform-neutral runtime.

**Cross-chat handoff:** before continuing work in a new chat, read [the current project status](docs/PROJECT_STATUS.md) and [the reconstruction roadmap](docs/ROADMAP.md). Every resumed session must report both the overall port-completion percentage and the separate documentation-coverage percentage, with their per-stage breakdowns and fixed weighting recorded there. Do not equate the number of completed checklist items with the percentage of the whole port.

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
- `tools/validate_maps.py` and `tools/field_info.py` — validate `.fd` grids and resolve the native 37-entry `fieldType` table with Walk/Hover/Fly costs.
- `tools/analyze_scenarios.py` — lexical command/reference inventory without printing dialogue.
- `tools/scenario_parser.py` and `tools/parse_scenarios.py` — source-positioned structural parser and dialogue-free structural report.
- `tools/dialogue_format.py` — lossless extraction of observed speaker/anchor prefixes and choice-option identifiers.
- `tools/reference_values.py` — typed, loss-preserving decoding of coordinate, region and integer references plus raw attribute assignments.
- `tools/scenario_semantics.py` and `tools/inspect_semantics.py` — evidence-backed command shapes, typed `#set` values, event predicates, and metadata extraction.
- `tools/index_nib_resources.py` — reproducible NIBArchive validation and explicit image-placeholder/consumer index.

### Headless runtime foundation

- `tools/runtime_state.py` — platform-neutral `GameStage`, `Unit`, `Pilot`, and `Battle` records. Unknown values remain `None`.
- `tools/headless_runtime.py`, `tools/if_conditions.py`, and `tools/run_headless.py` — conservative executor for verified scenario setup, event, movement, and combat operations.
- `tools/player_turn_handoff.py` — evidence-backed `startPlayerTurn` selector trace through the `MapUiController.tappedCell:` input request.
- `tools/focused_map_ui_state.py` — explicit `FocusedMapUiController` / `FocusedMapUiStateDefault` tap callback trace, including native `Map.unitAtCell:` selection and UnitMenu / UnitInfo state setup.
- `docs/HEADLESS_RUNTIME.md`, `docs/PLAYER_TURN_HANDOFF.md`, and `docs/FOCUSED_MAP_UI_STATE.md` — native evidence, supported behavior, handoff order, and current limitations.

The headless runner handles the verified setup and scenario subset: Unit/Pilot creation and configuration, conditional branches, event registration/dispatch, native movement and placement, visibility/boarding/retreat operations, inventory changes, and recorded world-map presentation requests. Movement reads the original `.fd` field map, uses `Map.unitList`, the recovered mobility map and the native back-pointer route; presentation animations and audio are not rendered. The opening Stage01 setup pass processes all 37 commands and builds the expected eight live/map Units and six event descriptors.

Combat reconstruction is now composed through the native callers for the extracted Tianerx Optimus table. Ordinary weapons 0..4 build the primary AttackResult before `Unit.usedWeapon:`, optionally build and charge the reverse counter, apply the results through `Battle.battleSceneFinished`, and run the verified `Battle.finishBattle` / finish-turn state transitions. Arch Thunder (weapon index 5) uses the separate native `GameStage.areaAttack` path: it queues target-specific 0x30-byte results in `liveUnits` order, consumes resources through a `GameStageState` handoff, sets `didAttack`, clears `attackArea`, and signals `turnFinishedCondition`; the post-signal `finishAreaAttack` applies per-target effects, aggregate EXP and Pilot cleanup. The native `checkGameOver` predicate runs at the recovered pre-kill event-flush boundary.

The ordinary scripted `#attack` command is connected through `execute_section()` for Tianerx Optimus weapons 0..4, including movement, deterministic AttackResult / `$hit`, one resource step, event-Battle handoff and the separate `finishEventAttack` tail. Generic scripted event-area attacks (IDs1..6) are separately connected through `execute_section()` for non-nil opponents: ordered shape targeting, per-target AttackResult / `$hit`, direct hit/evade/HP/crash, one post-loop resource call and nonblocking user-touch handoff without Battle. The active-turn `GameStage.areaAttack` caller is now composed for both Arch Thunder ID0 and generic non-event area IDs1..6: it runs the native AI nil-target aim search, queues per-target 0x30-byte results in `liveUnits` order, consumes `Unit.usedWeapon:` once after the fan-out and dispatches the shared `finishAreaAttack` consumer after `turnFinishedCondition`. All 151 static WeaponInfo records across 43 native UnitInfo IDs feed the dynamic calculation/result/resource helpers. Hecatomb ID7 still returns nil from the native shape factory. The `runNonPlayerTurn` path is reconstructed through the repair/area/expectation/PP/movement/psychic decisions and immediate `maybeDoBattle` handoff, with later AI weapon/defend policy still open. The `startPlayerTurn` UI entry is traced through `MapUiController.tappedCell:`; the explicit focused/default state branch resolves the first Unit at the focus cell in native Map.unitList order and traces UnitMenu or UnitInfo state setup requests. Menu/button internals, the separate OpenMap state branch, and player movement/attack/ability policies are not yet executed. Rendered UI/animation/audio, blocking waits, broader victory/defeat rules and a complete early mission also remain open. Ordinary event-Battle movement remains Tianerx Optimus-only.

`GameStage.findNextActiveUnit` scheduling, active-Unit finish-turn accounting, pending Will presentation state and the final event flush are reconstructed as headless state transitions. Real `NSCondition` waits, a real time source, player/AI callbacks, rendered UI/audio, and visual effects are not simulated. The project is not yet a playable mission.
Against the supplied Stage01 opening section, the setup pass processes all 37 commands: 2 joins, 8 mounts, 10 sets, 8 appearances, 1 ignition request, 6 event registrations, and 2 chat markers. All 8 units resolve to native UnitInfo records, including the four Scout instances, and all mounted pilots resolve to PilotInfo records with base abilities and PP progression. It leaves 8 live/map units, no off-stage units, and 6 event descriptors. This is a deterministic setup-state pass, not a playable mission.

### Native desktop executable

The production desktop client is a native **C++17 + SDL3** application. The loader decrypts the original `.isn`, parses the matching `.fd` map, and executes the verified Stage01 section-1 startup subset: `#join`, `#mount`, `#set`, `#appear`, `#ignite` (request), `#when`, and `#endchat`. It creates the actual 8 Unit instances and 9 Pilot instances, including separate records for the four Scout mounts, and applies the recovered positions, factions, level-derived HP/EN, Will, action gauge, AI attributes, and stored Fire Jewel.

The native client now opens a title menu, offers New Game → Stage01 selection, displays the Russian opening story over three pages, and then enters the existing SDL field-map view. It finds Stage01.isn / Stage01.fd beside the executable or in common GameData, Data, scenarios and maps folders. Continue and Test Battle remain disabled until those systems exist. The supplied archive contains the original UIKit NIB layout metadata and opening text, but not the referenced PNG art; the current SDL title/menu is an explicitly provisional native reconstruction, not original artwork. The field-map layer resolves all 37 terrain types and Walk/Hover/Fly costs, builds the recovered reachability/backpointer map, highlights Huben Draknir's reachable empty cells and commits one logical left-click move. The native turn scheduler is still not implemented.

CMake builds `Eustrath` with SDL3_image for PNGs and an AAC-in-M4A decoder path (Media Foundation on Windows, FFmpeg on Linux); the original executable confirms the `.m4a` extension, but its missing soundtrack payloads leave the original M4A codec unverified. Vulkan is the default renderer, with OpenGL and Windows Direct3D selectable through `--renderer`. BGM names come from each scenario's `#bgm` header and resolve to the original `Music_<id>.m4a` convention. [The native workflow](.github/workflows/build-native.yml) produces Windows x64 and Linux x64 artifacts. See [docs/NATIVE_CLIENT.md](docs/NATIVE_CLIENT.md) for exact resource names, run commands, validation and limits.

This is a real native executable with Stage01 startup and one logical player move, but not yet a playable mission. The remaining work includes native turn scheduling, end-turn/NPC phase, subsequent scenario sections, combat, dialogue, original art/audio, save/load, Android and complete mission integration.

The old `tools/desktop_prototype.py` Tkinter app is retained as a research/debugging adapter only. It is not the shipping client; see [docs/DESKTOP_PROTOTYPE.md](docs/DESKTOP_PROTOTYPE.md).

## Build the native desktop client

CMake 3.21+ and a C++17 compiler are required. When no compatible packages are installed, CMake fetches SDL3 3.4.0 and SDL3_image 3.2.4. Linux additionally requires FFmpeg development packages; Windows uses Media Foundation.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
```

Run on Windows:

```powershell
Eustrath.exe --renderer vulkan --scenario C:\\GameData\\Stage01.isn --map C:\\GameData\\Stage01.fd
```

Run on Linux:

```sh
./Eustrath --renderer vulkan --scenario /path/to/Stage01.isn --map /path/to/Stage01.fd
```

The first native client is not yet a complete playable mission. The GitHub Actions build for commit `b1c8daa9f2803267a2a1f577d0ef7c6cd0fd8fcf` completed successfully on both Windows x64 and Linux x64, including CMake build, CTest, install and artifact upload. The generated packages are linked from the current PR's Actions artifacts.

## Run analysis tools

Python 3.10+ is required. No third-party Python packages are needed.

```bash
python -m unittest discover -s tests -v
python tools/decrypt_scenarios.py path/to/extracted/isn/files -o path/to/decoded
python tools/validate_maps.py path/to/extracted/maps
python tools/analyze_scenarios.py path/to/decoded
python tools/parse_scenarios.py path/to/decoded --strict
python tools/inspect_semantics.py path/to/decoded --strict
python tools/run_headless.py path/to/decoded/Stage01.txt --section 1 --maps path/to/maps
python -m tools.desktop_prototype --scenario path/to/Stage01.isn --map path/to/Stage01.fd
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
5. Windows/Linux native client — C++17/SDL3 Stage01 loader, 37 terrain types, native mobility/reachability, first logical Huben move, CMake and CI artifacts are present; native turn scheduler, remaining gameplay, original assets, audio and save/load remain.
6. Android platform adapter reusing the same core.

See `docs/NATIVE_CLIENT.md`, `docs/DESKTOP_PROTOTYPE.md`, `docs/PROJECT_STATUS.md`, `docs/SOURCE_MATERIALS.md`, `docs/PORTABILITY_AUDIT.md`, `docs/SCENARIO_FORMAT.md`, `docs/DIRECTIVE_REFERENCE_CENSUS.md`, `docs/SCRIPT_SEMANTICS.md`, `docs/FIELD_MAP_FORMAT.md`, `docs/NIB_ARCHIVE_FORMAT.md`, `docs/ASSET_REFERENCE_INDEX.md`, `docs/MEDIA_RESOURCE_FORMAT.md`, `docs/ASSET_REFERENCE_INDEX.csv`, `docs/NIB_RESOURCE_INDEX.csv`, `docs/HEADLESS_RUNTIME.md`, `docs/OPEN_MAP_UI_ANALYSIS.md`, and `docs/ROADMAP.md`.
