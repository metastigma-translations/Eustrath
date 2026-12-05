# The War of Eustrath — portable runtime reconstruction

This repository is for reconstructing a portable runtime for **The War of Eustrath HD (iOS, v1.2)**. The first targets are Windows and Linux; Android follows once the shared game core is stable.

This is not a source-level recompilation. The supplied archive contains a 32-bit ARMv7 Mach-O iOS executable and structured game data, but no original Objective-C source tree or Xcode project. The work therefore combines binary analysis, reproducible data tools, and a new platform-neutral runtime.

**Cross-chat handoff:** before continuing work in a new chat, read [the current project status](docs/PROJECT_STATUS.md) and [the reconstruction roadmap](docs/ROADMAP.md). Every resumed session must report the overall port-completion percentage and the per-stage breakdown using the fixed weighting and criteria recorded there. Do not equate the number of completed checklist items with the percentage of the whole port.

## Verified source material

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

The headless runner handles the verified opening setup subset (`#join`, `#mount`, `#set`, `#appear`, `#disappear`, `#ignite` requests), conditional branch selection, event registration, flag changes, and scenario `#move` commands to `$pos(...)` or `$unit(...)` destinations. Script movement reads the stage's original `.fd` field map (supplied with `--maps`), applies the native `Map.unitList` gate and nearest-empty-cell search, then uses the recovered mobility map and back-pointer route to update logical Unit positions; animation and sound remain omitted. The observed `#place` command is a separate direct-position operation: it finds an empty neighbor of a target Unit using the actor's Map and `Map.unitList`, without route search or move callbacks. Native unit/pilot commands also cover `#board`, `#dismount`, `#depart`, `#resurrect`, `#outburst`, and `#retreat`: passenger/main-pilot reciprocal links, ally-roster propagation from an allied host, Pilot/Unit departed-roster transitions with equipment removal but no dismount/map removal, destroyed-to-off-stage collection movement followed by explicit `#appear`, effect-20 / Pilot.outburst state, and enemy-only live-to-off-stage retreat with map removal are modeled without rendering UI effects. World-map `#bluewing` and `#movebluewing` commands also validate and record their native WorldMapScreen position/show/move requests; they do not mutate Unit coordinates or render the aircraft animation. It resolves the embedded 43-entry UnitInfo table (including names such as `Scout-1` via the native model-name prefix rule), the 34-entry PilotInfo table, and the complete PP progression thresholds. The supported `#if` subset is `$unit(...)`, `$pilot(...)`, and `$flag(...)` presence checks with native comma/colon short-circuit behavior, plus verified Unit HP/level/side and Pilot `side=ally` roster predicates; other qualifiers remain fail-closed. For `#when`, paired predicates can be matched through explicit callbacks, while `isdestroyed`, `moved`, and `timeelapsed` have separate collectors. Native `go N` / `save $flag(...)` event actions, `#save` / `#delete`, event queue flushing, and `sys_preserveevent` retention are implemented for the verified subset. The original `processKillWithSubject:object:` order is connected through `process_kill_with_subject_object(...)`: `killing` is dispatched before the confirmed destroyed/live collection transition, and `killed` / `isdestroyed` are queued after it. Resolved movement paths can also be applied through `apply_resolved_movement_path(...)` or decoded from native predecessor grids through `apply_backpointer_movement_path(...)`; the decoder mirrors the original byte directions (`2=x-1`, `3=y-1`, `4=x+1`, `5=y+1`) and reverse traversal. `tools/field_info.py` contains all 37 extracted native terrain records and maps the original two-character field codes to fieldType IDs; the first three costs map to Walk, Hover, and Fly. `parse_field_type_grid()` in `tools/validate_maps.py` resolves an entire `.fd` map into row-major native fieldType IDs, ready for `build_mobility_map()`. `tools/mobility_map.py` uses the recovered table by default and reproduces native four-neighbour mobility propagation, remaining-mobility scores, occupied-cell penalty, and PointQueue ordering. `GameStageState.map_units` separately tracks `Map.unitList`; appearance inserts into it, disappearance removes from it, and movement checks this native map-membership list rather than `liveUnits`. `calculate_unit_mobility_map()` rebuilds the `unitPlaced` byte grid from current Map.unitList positions and now derives omitted mobility/movementType values from 43 extracted UnitInfo records, UnitUpgrade, the 29 named item increments plus special item 29, pilot active PP, and boss delegation. `#set` applies the verified native Unit attribute setters (HP/EN and upgrades, pilot will/level, attack preferences/types, side/control, movement patterns, and bossUnit) while retaining unsupported attributes raw. New Pilot records start with the native zeroed 15-byte PP arrays; `#appear` mirrors `Pilot.allPPUsed` by clearing `ppLevel[0]` and `ppFlag[1..14]`. `apply_mobility_map_path()` validates reachability before applying a selected route. `collect_moved_events_for_active_unit()` queues the moved trigger against the active Unit's final cell at the finish-turn edge. Route search now has its actual terrain costs. The active-Unit tail of GameStage.finishTurn is exposed through `tools/turn_progression.py`: it queues the final-cell moved callback, calls native `Pilot.movePPUsed` (clear PP flag 10 only), applies the exact action-gauge branches (8000 after move-only, 10000 when attack/repair occurs, 6000 when idle), and applies idle Will trigger 10 before the decrement. `Pilot.activePPLevel:13` suppresses only the gauge decrement. A standalone `tools/combat_resources.py` helper now mirrors native `Unit.usedWeapon:` ammo, EN, PP14-discount, and pending Pilot will-change accounting for the extracted Tianerx Optimus weapon table; it is not yet connected to `#attack`. A standalone helper, `tools/attack_result.py`, now includes the positive-damage result-record adjustment, `Unit.adjustedHP:` minHP/maxHP clamping, and the critical-ratio / zero-based die-roll path for Tianerx Optimus. These helpers remain disconnected from `#attack`. A separate `tools/combat_calculation.py` helper mirrors the native `Unit.elementalAdjust:ofWeapon:` five-slot WeaponInfo lookup for the extracted Optimus table; it is another isolated leaf, not the initial damage calculation. The same module now mirrors `Pilot.effectivePP:againstPilot:` including the opposing-PP4 penalty direction. It also mirrors the ordinary five-entry Tianerx Optimus `Unit.weaponInfo:againstUnit:` copy adjustments; Arch Thunder's distance-dependent branch is still unsupported. `calculate_attack_with_weapon(...)` reconstructs the ordinary five-weapon attack calculation (normal/critical damage, hit chance, terrain, armor/barrier, and native `counterWeapon` -2/-3 modifiers) as an immutable result; it is not connected to scenario `#attack` and does not apply HP or perform the hit roll. `attack_result_against_unit(...)` then reproduces the separate normal/critical selection and `adjustedHP:` result record for a deterministic critical die; it does not roll hit chance or mutate live HP. `attack_result_with_weapon(...)` now composes the ordinary Optimus calculation, zero-based hit gate, critical-result consumer, native target EXP award and projected Pilot level. A separate `apply_attack_result(...)` helper mirrors `Battle.applyAttackResult:by:target:`: it commits target HP, PP6-adjusted Pilot EXP, actual level/PP progression, conditional full HP/EN refill, and the attacker Pilot's kill count for a destroyed target. These helpers are not yet wired into the native `Battle.finishBattle` event/counter/area sequence or scenario `#attack`; `Unit.usedWeapon:` resource changes remain separately modeled. `apply_battle_scene_results(...)` mirrors the result-consumer order in `Battle.battleSceneFinished`: apply the primary result first, then apply the reverse-direction counter result when the native signed `counterResult.damage` word is nonnegative. `apply_attack_result(...)` separately commits target HP, PP6-adjusted Pilot EXP, actual level/PP progression, conditional full HP/EN refill, and kill count.

`HeadlessScenarioRuntime.prepare_active_unit_turn()` models the state-changing start of `GameStage.playATurn`: `Unit.becameActive` restores ceil(maxEnergy/16), `Pilot.turnPPUsed` clears flags 5/8/13 only when not resuming, the three action flags are reset, the condition predicate is prepared, and the player/AI callback selector is returned as a headless dispatch request. Player scripting, AI and the blocking condition wait are not executed.

`HeadlessScenarioRuntime.show_turn_results()` mirrors the state-changing Will part of `GameStage.showTurnResults`: it applies each live Pilot's pending `willPowerChange` via native `adjustWillPower:` bounds (20..180 normal, 150..300 Outburst; Doom Pilot and Mad Elemental unchanged), clears the pending delta, and records a sprite display request only for a nonzero applied change. `prepare_waiting_user_touch()`, `signal_user_touch()`, and `wait_for_user_touch()` model the `userTouchCondition` readiness handoff without blocking. After the signal, `finish_turn_presentation(document)` records hide-result / hide-Will / clear-battle-screen / stop-music requests and then runs the existing `flush_scene_events(document)` dispatcher. No UI, audio or thread-blocking is simulated.

`HeadlessScenarioRuntime.finish_battle(document)` composes the state-changing portion of `Battle.finishBattle`: event/kill callbacks; player-controlled XP/level selection and display suppression; the killed Unit's returned `storedItem` added to `GameStage.tempItemBag` (consumables stack, equipment rewards are unique); primary/reverse-counter Will triggers from the extracted 34×11 `Pilot.willDeltaForTrigger:` table; and the four-call PP cleanup tail. Will changes accumulate in pending `Pilot.willPowerChange`, not current Will.

`HeadlessScenarioRuntime.finish_battle_scene()` composes the subsequent `Battle.battleSceneFinished` state tail: it applies primary and optional counter results, sets `GameStage.didAttack` only for non-event battles (`Battle.isEvent == false`), and always signals `turnFinishedCondition`. `prepare_waiting_turn_finished()` resets the predicate before the next wait. `HeadlessScenarioRuntime.find_next_active_unit()` now runs the verified native scheduler leaf: player-controlled live-Pilot detection, `gameOver` / `isStageOver`, `remainingTurn` ordering with Unit-name tie-break, boss-Pilot / PP8 agility, `timeTick` / `stageTime`, action-gauge advancement, and `stayUntilTime` countdown. The finish-turn Unit accounting tail can only run after the signal. The headless turn-finished and user-touch waits are nonblocking readiness checks, not real `NSCondition` waits; player / AI callbacks are recorded as dispatch requests, not executed. The final result presentation tail is state-modeled through pending Will commit and event flush, while actual UI and audio remain unrendered. `Unit.usedWeapon:` costs are still a separate helper and the scenario `#attack` call path is not connected.

`process_battle_finish_events(document)` provides the event branch used by `finish_battle(document)`: primary destruction takes precedence, a destroyed counter is processed in reverse direction, otherwise hit/miss callbacks are collected for both sides as applicable, and `foughtwith` is always collected last. The PP helpers `pilot_battle_pp_used(...)`, `pilot_consume_temp_act_pps_cost(...)`, and `apply_battle_pilot_pp_usage(...)` are incorporated into the composed finish operation. `Unit.usedWeapon:` resource costs remain separate and scenario `#attack` is not connected; the game is not yet a playable mission.

Remaining map constraints, complete counter/area resolution, turn-result/UI orchestration, real clock production, and visual animation are outstanding, and the game is not yet playable.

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

See `docs/PROJECT_STATUS.md`, `docs/PORTABILITY_AUDIT.md`, `docs/SCENARIO_FORMAT.md`, `docs/SCRIPT_SEMANTICS.md`, `docs/HEADLESS_RUNTIME.md`, and `docs/ROADMAP.md`.
