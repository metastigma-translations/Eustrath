# Reconstruction roadmap

> **Cross-chat rule:** Read [`docs/PROJECT_STATUS.md`](PROJECT_STATUS.md) and [`docs/SOURCE_MATERIALS.md`](SOURCE_MATERIALS.md) before resuming work. Never ask the user to re-upload the original `Eustrath HD.7z` archive or `Eustrath HD` Mach-O executable; retrieve the already supplied copies from the Library and verify their recorded SHA-256 hashes. Every new/resumed session must report the overall port-completion percentage, the weighted stage breakdown, the current blockers, and the current PR/branch/CI state. Update the status snapshot after meaningful implementation milestones. The overall percentage must not be calculated from checkbox counts alone.

The project-wide progress calculation and persistent handoff instructions live in [`docs/PROJECT_STATUS.md`](PROJECT_STATUS.md). The checklist below tracks individual reconstruction tasks; it is not itself the overall port-completion percentage.

## Stage 0 — preserve and characterize the evidence

- [x] Inventory the supplied archive.
- [x] Identify the original executable architecture and linked Apple frameworks.
- [x] Reproduce `.isn` decryption from the original executable's key and block behavior.
- [x] Verify all 57 scenario files decode to UTF-8 and match the original recovery results byte-for-byte.
- [x] Validate the field-map shape and tile alphabet across 55 maps.
- [x] Inventory the 42 NIB files and their external asset references.
- [ ] Record hashes and provenance for every investigated input file.

**Exit condition:** a clean checkout can inspect original map inputs and independently decode every original scenario file.

## Stage 1 — formalize the data formats

- [x] Document the observed `.isn` section structure, directive spellings, and reference forms.
- [x] Build a parser that reports source locations and preserves unknown directives and text lines.
- [x] Register observed command handlers, common argument shapes, and event collector selectors.
- [x] Add a platform-neutral `GameStage` / `Unit` / `Pilot` / `Battle` state schema from Objective-C metadata.
- [x] Add dialogue-free structural and semantic inventories.
- [x] Recover the basic `#if` grammar: `$unit` / `$pilot` / `$flag` presence checks, comma/colon boolean operators, postfix `not`, and short-circuit behavior.
- [ ] Formalize wildcard noun matching and remaining command-specific value types/dialogue metadata.
- [ ] Build an asset-reference index from NIBs and scenario metadata.

**Exit condition:** command-specific parsers are deterministic, tested, and do not require the original iOS frameworks. The structural and semantic first pass is complete; runtime evaluation remains ongoing.

## Stage 2 — reconstruct the headless game core

- [x] Define initial portable records for units, pilots, battle, and stage state from runtime metadata.
- [x] Implement the verified pilot join and unit/pilot mount relationships.
- [x] Implement position and stored-item handling plus the 20 verified `Unit.setAttribute:value:withInterpreter:` attribute setters; preserve unsupported attributes raw.
- [x] Implement `#appear` collection/PP transitions and native `Map.unitList` insertion without rendering.
- [x] Implement `#disappear` live/off-stage and Map.unitList removal transitions without rendering.
- [x] Record `#ignite` effect requests without simulating the native effect gate, rendering, or timing.
- [x] Reconstruct the native `#outburst` Map.unitList gate, Unit visibility, effect-20 request, and mounted Pilot outburst state; omit visual wait/rendering.
- [x] Reconstruct `#board` passenger Pilot boarding, replacement/detachment, and ally-roster propagation from an allied host.
- [x] Reconstruct `#dismount` reciprocal Pilot/Unit links for primary pilots and passengers.
- [x] Reconstruct `#resurrect` destroyedUnits → offStageUnits transition; require a separate `#appear` to return to live/map state.
- [x] Reconstruct `#retreat` enemy filtering via `Unit.isEnemyUnit`, liveUnits → offStageUnits transfer, and Map disappearance.
- [x] Reconstruct `#depart` Pilot/Unit departed-roster transfers and native `Unit.equipItem:nil` cleanup without dismounting or removing the Unit from `Map.unitList`.
- [x] Reconstruct `#bluewing` / `#movebluewing` WorldMapScreen selector chains as headless UI requests; preserve `$pos` coordinates without applying them to Units or pretending to render animation.
- [x] Register `#when` event descriptors in the stage event set without evaluating or flushing them.
- [ ] Audit remaining `#set` attributes against the executable, including the scenario-only `equipable` assignment which has no native setter selector/string, and any additional setter forms found in scenario assets.
- [x] Implement the verified `#if` / `#elseif` / `#else` / `#endif` presence-condition subset and nested branch selection.
- [x] Implement the verified attribute-qualified Unit conditions `hpisbelow` and `levelisabove` using native HP/maxHP and mounted-pilot getters.
- [x] Implement the verified Unit `side` conditional using mounted `Pilot.faction` and the native comparison values; preserve its distinct mapping from the `#set side` setter.
- [x] Implement the observed `$pilot(...) is $attr(side=ally)` conditional path through native `GameStage.pilotIsAlly:` roster membership.
- [x] Verify `#if` Unit references use exact `GameStage.unitIsLive:` membership only; wildcard-looking values remain false and do not use the `#when` `Noun.matchesUnit:` path.
- [x] Implement the verified paired-event, destruction, moved-event, and timeelapsed registration collectors with queue de-duplication.
- [x] Reconstruct `sceneEvents` flush ordering, `go N` / `save $flag(...)` actions, and `sys_preserveevent` retention.
- [x] Connect the verified `processKillWithSubject:object:` / `killedUnit:` callback order to pair and destruction event collection.
- [x] Decode the native movement predecessor grid into forward waypoints and apply resolved steps to `Unit.cellPosition`; connect the finish-turn active-unit moved collector.
- [x] Execute scenario `#move` to `$pos(...)` and `$unit(...)` destinations using the original `.fd` map, native `Map.unitList` gate, nearest-empty-cell scan, mobility map, and logical waypoint updates; omit animation/sound.
- [x] Execute the observed Stage57 `#place $unit(actor) $unit(target)` command: use the actor's Map reference and target cell, resolve occupancy with native `Map.emptyCellNearCell:`, and update the actor's cell directly without the `#move` membership gate or route/event simulation.
- [ ] Integrate a deterministic time source and model the remaining finish-turn branches.
- [x] Reconstruct the active-Unit accounting branch of `GameStage.finishTurn`: final-cell moved callback through `Pilot.movePPUsed` (exact PP flag 10), native action-gauge branches (8000 move-only; 10000 when attack/repair occurs; 6000 when idle), idle `triggerWillPowerChange:10`, and the PP-index-13 decrement exception. Battle/area resolution and turn-result/user-touch/UI/event-flush orchestration remain separate.
- [x] Model the native GameStage item bag and #earn collection rules, including stackable consumables and unique equipment IDs 15–29.
- [x] Reconstruct Item.isConsumable / isEquipment, Unit.equipItem: consumable and equipment branches, restoreItem:, GameStage.consumeItem:, and the six-field equipment status preview.
- [ ] Model map cells, remaining loadout/use actions, teams, and verified initial stage state.
- [x] Reconstruct native cardinal-neighbour mobility propagation, remaining-mobility scores, predecessor codes, occupied-cell penalty, and PointQueue priority order.
- [x] Rebuild the native `unitPlaced` grid from Map.unitList positions and gate movement on `Map.includesUnit:` rather than `liveUnits`.
- [x] Extract 43 native UnitInfo records and 29 named item ability increments; derive all six Unit combat stats and movement getters using native UnitUpgrade, pilot level/PP, equipment ability increments, mechanical-unit rules, and boss delegation.
- [x] Reconstruct verified #upgrade / #enhance UnitInfo-adjacent-record transitions while preserving scenario instance names.
- [x] Reconstruct #optimus as its separate Tianerx Optimus UnitInfo pointer and six-WeaponInfo transition, including powerUp=3 and the native ammo-prefix copy.
- [x] Extract all 43 native Unit.upgradeLimit rows and the separate powerUp=3 Optimus limit; reproduce Unit.upgradeStatusWithConsumable: as a non-mutating six-field preview capped by the native limits.
- [x] Extract 34 native PilotInfo records, all nine PilotAbility values, and the complete 34 × 15 × 5 PP threshold table; initialize known scenario pilots and recalculate PP values on `ablevel`.
- [x] Extract the 37 native `DLFieldInfoTable` terrain records, map their two-character short codes to fieldType IDs, and wire the Walk/Hover/Fly cost columns into the mobility-map builder.
- [ ] Reconstruct remaining map collision/terrain constraints and integrate the complete route builder with gameplay.
- [x] Reconstruct `Unit.initWeaponInfo:` for all 43 native UnitInfo.unitId tables (151 WeaponInfo records), initialize numWeapons/ammo, and implement `Unit.usedWeapon:` ammo/EN/pending-Will accounting against the selected native table; keep event-area caller integration separate until its remaining branches are recovered.
- [x] Reconstruct the positive-damage AttackResult override in `Unit(Battle).adjustAttackResult:againstUnit:toDamage:` as a standalone result-record adjustment; preserve its raw +0x28 input and do not connect it to `#attack` yet.
- [x] Reconstruct `Unit.adjustedHP:` minHP/maxHP clamping and the standalone Tianerx Optimus critical-ratio / zero-based critical-roll methods; keep them disconnected from the full attack pipeline.
- [x] Reconstruct the native `Unit.elementalAdjust:ofWeapon:` lookup at `0xdf64` from WeaponInfo `+0x28 + elementalType*4` for the extracted Tianerx Optimus table; keep it separate from initial-damage integration.
- [x] Reconstruct native `Pilot.effectivePP:againstPilot:` at `0xcc04`, including the opposing-minus-own PP4 penalty and the PP index + PP5 terms.
- [x] Reconstruct the ordinary-weapon copy path of `Unit.weaponInfo:againstUnit:` at `0x10ee4` for Tianerx Optimus: attack-power, PP9 range word, PP12 flag, PP14 EN cost, and current ammo; leave Arch Thunder's target-dependent branch separate.
- [x] Recover Arch Thunder area-attack calculation leaves from ARMv7: `archThunderAttackRange = trunc((willPower + 10) / 40)`, `archThunderAimRange = trunc(willPower / 20)`, Manhattan live-target selection around the stored aim point, and signed integer distance attenuation. Reconstruct the target-dependent `weaponInfo:againstUnit:` copy branch and extend the shared AttackCalculation / AttackResult path to Optimus weapon index 5.
- [x] Reconstruct and compose the `GameStage.archThunderAttack` producer for Tianerx Optimus Arch Thunder: set the class-global aim point from `focusCell`, select live targets in native order, calculate target-specific AttackResults using injected deterministic rolls, and queue immutable 0x30-byte snapshots. Its native outer caller is composed in the `GameStage.areaAttack` task below; scenario `#attack` remains a separate command-dispatch blocker.
- [x] Reconstruct the ordinary Tianerx Optimus path of `Unit(Battle).calculationWithWeapon:againstUnit:counterWeapon:` at `0x28cf8`: normal/critical damage, hit chance, field modifiers, armor/effectiveBarrier, and the -2/-3 counterWeapon calculation modifiers; keep the result disconnected from `#attack`.
- [x] Reconstruct `Unit(Battle).attackResultAgainstUnit:withWeapon:calculation:` at `0x2791c`: copy all seven calculation words into AttackResult, choose normal/critical damage, project HP through `adjustedHP:`, and set hit/critical/destroyed flags; keep live HP mutation, resource use, and event integration separate.
- [x] Reconstruct the ordinary Tianerx Optimus path of `Unit(Battle).attackResultWithWeapon:againstUnit:counterWeapon:` at `0x29244`: zero-based hit gate, miss result, critical consumer, target-dependent EXP award, and projected Pilot level; keep live HP/resource mutation and event/counter orchestration separate.
- [x] Reconstruct `Battle.applyAttackResult:by:target:` at `0x27d90`: commit target HP through `Unit.adjustHP:`, apply PP6-scaled Pilot experience and the 1000-EXP level transition with PP recalculation / conditional full HP-EN refill, write back result EXP/level, and increment the attacker Pilot kill count for destroyed targets. Keep the helper separate from `Battle.finishBattle` event/counter orchestration and scenario `#attack`.
- [x] Reconstruct the result-application order in `Battle.battleSceneFinished` at `0x27ccc`: apply the primary `attackResult` from attackUnit to opponentUnit, then test `opponentCountered` from the sign of `counterResult.damage` and apply the counter result in reverse order when nonnegative. Preserve the negative no-counter sentinel; a zero-damage result still takes the native counter branch. Keep `Battle.finishBattle`'s earlier event/experience/resource bookkeeping and later GameStage turn signals separate.
- [x] Reconstruct the event-outcome branch in `Battle.finishBattle` at `0x279e4`: primary destroyed result calls `processKillWithSubject:object:` attacker→opponent; otherwise check the native `opponentCountered` sign gate and process a destroyed counter in reverse; when no destruction occurs collect primary and counter `attacked` / `missed` callbacks in native order; always collect `foughtwith` last. Reuse the verified kill-event flush/state transition. Keep EXP/temp-item/will work, PP tail sequencing, later GameStage signal and scenario `#attack` integration separate.
- [x] Reconstruct `Pilot.battlePPUsed` at `0xbc7c`: mirror `clearPPFlags:count:` with the native nine-slot vector `[0, 1, 2, 3, 4, 6, 9, 12, 14]`; clear only those PP flag bytes and preserve all `ppLevel` bytes. Keep this exact leaf separate from the not-yet-reconstructed full `Battle.finishBattle` sequence.
- [x] Reconstruct the PP cleanup tail called by `Battle.finishBattle` (`0x27c24..0x27c70`): call `battlePPUsed` for attackUnit.pilot then opponentUnit.pilot, followed by `consumeTempActPPsCost` for those Pilots in the same order. Extract `+[Pilot abilityCost:]` values for all 15 PP slots; consume flagged slots only when `ppLevel[index] == 0`, subtract the cost from pending will change, and clear the flag. Keep earlier finishBattle event/EXP/item/will branches and later GameStage signaling separate.
- [x] Reconstruct `+[Pilot willDeltaForTrigger:]` (`0xbaf4`) and `GameStage.adjustWillAfterAttackBy:target:result:` (`0x1b324`): extract the native 34×11 signed Will-delta table; implement destroyed (triggers 7/8), nonzero normal/critical (1/5 or 2/6), and zero-damage hit/miss (0/4 or 0/3) paths. Compare ally status by mounted Pilot faction, apply main then reverse-counter deltas to `willPowerChange`, and leave current Will untouched.
- [x] Compose the state-changing `Battle.finishBattle` sequence through `HeadlessScenarioRuntime.finish_battle(document)`: event/kill callbacks; player-controlled attacker EXP/level selection from counter result and `-1` display suppression on counter-kill; return the killed Unit's stored Item and add it to the native counted temporary-item bag (consumables stack, equipment IDs 15–29 are unique); apply main/reverse-counter Will changes; finish with the four native PP cleanup calls. Keep the later `Battle.battleSceneFinished` HP/actual-XP result consumer, GameStage turn-finished signal, `Unit.usedWeapon:` costs and scenario `#attack` integration separate.
- [x] Reconstruct the tail of `Battle.battleSceneFinished` at `0x27ccc`: after applying primary/optional reverse-counter results, read `Battle.isEvent` (`+0x74`); set `GameStage.didAttack = YES` only when false; always call `signalTurnFinished`, which sets `turnFinishedCondition`'s BooleanCondition predicate and signals the wait. Model `prepareWaitingTurnFinished` as the native predicate reset. Keep the later GameStage wait/next-turn selection loop separate.
- [x] Compose the ordinary Tianerx Optimus `Battle.showBattleScene` resource caller sequence and the `GameStage.finishTurn` normal/area branch: calculate/store primary `AttackResult` before attacker `Unit.usedWeapon:`; when the primary result survives and `opponentWeapon >= 0`, build the reverse counter result (`counterWeapon = -1`) and call defender `Unit.usedWeapon:`; skip counter with the native negative sentinel after a kill/no selected weapon; after `battleSceneFinished` signals, choose `finishBattle` for ordinary weapons or classify area weapons through `Unit.isAreaWeapon:`. Headless `resolve_primary_battle_attack(...)` and `resolve_counter_battle_attack(...)` cover extracted ordinary weapons 0..4 and enforce one-shot resource use. The separate `GameStage.areaAttack` / Arch Thunder caller is tracked in the following area-attack tasks.
- [x] Reconstruct the Arch Thunder result-consumer half: preserve the native per-target `NSData` snapshot of exactly `0x30` bytes; process hit/miss/kill, HP, stored-item reward, paired events and per-target Will; aggregate returned EXP with signed-32-bit wrap; perform active-Pilot Will reset, `addExperience:`, `battlePPUsed` and queue cleanup; dispatch `finishAreaAttack` from post-signal `finish_turn_combat_branch(...)` after the native `GameStage.areaAttack` caller has consumed `Unit.usedWeapon:` and signaled `turnFinishedCondition`; use the native pre-kill `checkGameOver` result to stop the target loop. The producer/consumer/finalizer methods are composed for Tianerx Optimus Arch Thunder; scenario `#attack` integration remains outstanding.
- [x] Reconstruct and compose native `-[GameStage areaAttack]` (`0x17a80`) for active-turn area weapons: resolve the final WeaponInfo slot / areaWeaponId, set `GameStage.activeWeapon`, record non-player Pilot-save and area-screen requests, use the dedicated `archThunderAttack` producer for ID0 or the nil-target AI aim / generic per-target `attackWithAreaWeaponBy:opponent:` queue for IDs1–6, then call `Unit.usedWeapon:` once after the target fan-out before setting `didAttack`, clearing `attackArea`, and signaling `turnFinishedCondition`. Store the resource handoff on `GameStageState` and dispatch shared post-signal `finishAreaAttack` without requiring `BattleState`. ID7 remains unsupported because its native shape factory returns nil; full `runNonPlayerTurn` / player-AI callback integration remains outstanding.
- [x] Reconstruct `GameStage.checkGameOver` (`0x1b8e4`) and its native flush boundary: scan `liveUnits` in order, test mounted Pilot `isAlly` (`faction == 0`) before `isLuke` (`pilotId == 1`), set `isGameOver = YES` monotonically, and invoke from `collectDestroyed` during `flushSceneEvents` before `crashUnit:` / `killedUnit:` / `collectKilled`. Keep broader mission victory/defeat conditions separate.
- [x] Reconstruct the deterministic scheduler leaf in `GameStage.findNextActiveUnit` (`0x1b544`): detect absence of a player-controlled live Pilot and set `gameOver`; gate on `isStageOver`; sort `liveUnits` by native `remainingTurn` and Unit-name tie-break; resolve boss-Pilot agility and PP8; set `activeUnit`, `timeTick`, and `stageTime`; advance every live Unit through `Unit.timeElapsed:` (actionGauge rises by `timeTick × agility`, positive stayUntilTime counts down, expired movePattern 5 becomes 1). The blocking wait and `playATurn` callbacks remain separate.
- [x] Reconstruct the state-changing start prefix of `GameStage.playATurn` (`0x17dec`): call `Unit.becameActive` (ceil `maxEnergy / 16` recovery, clamped to max), call `Pilot.turnPPUsed` only when `isResuming` is false (clear PP flags 5, 8, 13), reset `didMove/didAttack/didRepair`, prepare `turnFinishedCondition`, and select the `startPlayerTurn` vs `runNonPlayerTurn` dispatch using `playerControlled` and `DarkTouch.autoPlayMode`. The headless runtime records the callback selector request but does not execute player scripting, AI, UI or the blocking condition wait.
- [x] Reconstruct the state-changing Will and presentation tail of `GameStage.finishTurn`: `Unit.flushAndShowWillPowerChange` commits each live Pilot's pending Will through native `adjustWillPower:` bounds (20..180 normal, 150..300 Outburst; Doom Pilot / Mad Elemental unchanged), clears the pending delta and reports the actual clamped difference for display; prepare/signal/wait the `userTouchCondition`; then request result hiding, clear the screen battle reference, stop battle music and flush `sceneEvents`. Headless mode models the user-touch wait as nonblocking and records UI/audio requests rather than rendering or blocking.

- [x] Reconstruct the separate native `Unit.attackRangeAfterMove:` range-union leaf at ARMv7 `0x1112c`: scan every weapon slot using caller-supplied `isWeaponAvailable:moved:` results, convert nonzero `WeaponInfo +0x08..+0x0c` bounds to inclusive NSRanges, skip the zero-minimum area-weapon sentinel, and preserve the enclosing `NSUnionRange` result. This selector is not called by `Map.moveUnitForEventAttackBy:opponent:weapon:`.
- [x] Reconstruct and compose the event-attack movement pre-step for native `Map.moveUnitForEventAttackBy:opponent:weapon:` (`0xa768`) on the extracted Tianerx Optimus table: read the selected `Unit.weaponInfo:` bounds, return early when already in range, prepare occupancy from `Map.unitList`, build mobility 10000 with the attacker's `movementType`, scan Manhattan rings in native diagonal-edge order, choose the greatest positive `cellMobility` with strict-greater tie behavior, and apply the backpointer route via `Map.moveUnit:toCell:`. This pre-step is now consumed by the ordinary scripted `#attack` event-Battle path for Optimus weapons 0–4.
- [x] Connect the ordinary scripted `#attack` route for Tianerx Optimus weapons 0–4: validate the native `$unit/$unit/$weapon/$hit` shape and liveUnits gate; call the composed event-attack movement; build AttackResult with injected deterministic hit/critical rolls; apply the positive/zero/`-1` `$hit` semantics; consume `Unit.usedWeapon:` resources; create an `isEvent` Battle with `counterWeapon=-1`; expose the event user-touch signal and route it to `finishEventAttack`. Keep Arch Thunder / generic event-area attacks and other weapon tables separate and unsupported.
- [x] Implement the isolated native area class mapping and cell predicates for areaWeaponId 0–6 in `tools/attack_area_geometry.py`: Circle, Linear, BlazeSpout and BigBang. The generic scenario path rejects ID0 and ID7 maps to nil.
- [x] Reconstruct `GameStage.gainOfAreaAttack:` and the nil-target AI aim-point search as native tested leaves: in-shape non-ally minus ally scoring, enemy-count threshold, Circle/BigBang direct scoring, and the Linear/BlazeSpout ±10-cell map-clamped perimeter scan in native order with strict-greater tie behavior.
- [x] Compose active-turn non-event generic areaWeaponId1–6 through `GameStage.areaAttack`: run native nil-target AI aim scoring/search; enumerate selected shape targets in `liveUnits` order; build and queue one 0x30-byte AttackResult per target; call `Unit.usedWeapon:` once after the fan-out; and reuse `finishAreaAttack` after the turn-finished signal. Keep Arch Thunder ID0 and scripted non-nil-target event `#attack` separate. The actual `runNonPlayerTurn` callback and its higher-level AI weapon/action policy remain unexecuted.
- [x] Implement read-only scripted event-area target selection: require more than three `liveUnits`, use the non-nil opponent as aim point, skip attacker, preserve `liveUnits` order, and do not faction-filter.
- [x] Compose generic scripted event-area `#attack` IDs1–6 through `execute_section`: select native shape targets in `liveUnits` order for the non-nil opponent path; build/adjust one AttackResult per target from the native 43-table WeaponInfo data; apply direct hit/evade/HP/crash; consume `Unit.usedWeapon:` once after the loop; and expose the event user-touch handoff without creating Battle. Keep this separate from Arch Thunder areaWeaponId0.
- [ ] Reconstruct combat resolution, turn order, and battle state transitions.
- [ ] Add deterministic replay logs and regression tests for known scenario slices.

**Current checkpoint:** Stage01 setup processes all 37 opening commands, resolves 8 Units/Pilots and registers 6 event descriptors. Ordinary Tianerx Optimus primary/counter combat is composed. Arch Thunder's active-turn route is composed through the native `GameStage.areaAttack` caller, stage-level resource handoff, 0x30-byte results and post-signal `finishAreaAttack` consumer. Native scripted `#attack` parsing, `$hit` semantics, event-attack movement, and the ordinary event-Battle route are now composed for Tianerx Optimus weapons 0–4: deterministic rolls produce AttackResult, the script damage argument is applied, `Unit.usedWeapon:` resources are consumed, an `isEvent` Battle is created with `counterWeapon=-1`, and the separately signaled `finishEventAttack` tail runs kill/event processing, game-over check and Battle cleanup. This still does not execute real UI/animation or blocking waits. All 43 static WeaponInfo tables, ammo initialization, area-weapon getters, dynamic calculations and resource accounting are implemented/tested. Generic scripted event-area `#attack` IDs1–6 are now composed through `execute_section` for the native non-nil-opponent path: ordered shape targeting, per-target AttackResult / `$hit`, direct HP/crash, one post-loop resource step and user-touch handoff without Battle. Arch Thunder ID0 remains separate, and Hecatomb ID7 maps to nil. AI nil-target gain scoring / aim-point search and the active-turn non-event generic area path are now composed: per-target 0x30-byte result queue, one post-loop `Unit.usedWeapon:`, `didAttack` / turn-finished signaling and shared `finishAreaAttack` consumption are tested for three BigBang targets. The actual `runNonPlayerTurn` callback and higher-level AI weapon/action selection policy remain unexecuted. Player/AI callbacks, real UI/animation/audio and blocking waits remain unimplemented. Broader victory/defeat rules and a complete mission remain outstanding.

**Exit condition:** at least one complete early mission runs headlessly with deterministic state transitions and regression coverage.

## Stage 3 — desktop prototype

- [ ] Choose rendering and audio backends based on recovered requirements.
- [ ] Add keyboard, mouse, and controller input.
- [ ] Render maps, units, menus, dialogue, and battle effects.
- [ ] Add save/load with a versioned portable save format.
- [ ] Build and test on Windows and Linux.

**Exit condition:** a playable desktop prototype runs a complete early mission, with missing original art/audio clearly marked.

## Stage 4 — Android

- [ ] Add Android lifecycle, filesystem, audio, and input adapters.
- [ ] Add touch controls and scalable UI layout.
- [ ] Reuse the same game core and content pipeline.
- [ ] Validate suspend/resume, save integrity, and device performance.

**Exit condition:** the desktop-tested mission runs on Android without a separate gameplay implementation.


**2026-12-06 event-attack movement runtime checkpoint:** added and tested `HeadlessScenarioRuntime.move_unit_for_event_attack(...)`, composing selected-weapon range, Map.unitList occupancy, mobility 10000, native movement type, candidate selection, and logical `Map.moveUnit:toCell:` path application. The Stage 2 score remains 61.3% because the scenario `#attack` command and ordinary event-Battle dispatcher are not connected end-to-end.


**2026-12-06 ordinary scripted event-attack checkpoint:** the scenario `#attack` command now dispatches the ordinary event-Battle sequence for Tianerx Optimus weapon entries 0–4 when deterministic roll inputs are supplied by directive line. Five integration tests cover the composed command / result / damage override / resource / Battle / touch / finish path. The weighted Stage 2 estimate remains 61.3% because other weapon tables, generic event-area attacks, player/AI callbacks, original UI waits, and the complete mission exit condition are still missing.


- [x] Extract the complete static WeaponInfo dataset from ARMv7: Unit.initWeaponInfo: reads a 44-entry offset vector at VA 0x6b344 and 151 records of 0x40 bytes at VA 0x6d7a0, sliced by UnitInfo.unitId 0..42.
- [x] Initialize Unit.numWeapons and Unit.ammo from those per-unit records, preserving current ammo across repeated UnitInfo resolution unless the native unitId changes.
- [x] Generalize Unit.areaWeaponIndex / areaWeaponId / isAreaWeapon getters and Unit.usedWeapon: resource accounting to every extracted native table; keep generic event-area target generation / dispatcher integration open.
