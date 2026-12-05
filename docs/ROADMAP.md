# Reconstruction roadmap

> **Cross-chat rule:** Read [`docs/PROJECT_STATUS.md`](PROJECT_STATUS.md) before resuming work. Every new/resumed session must report the overall port-completion percentage, the weighted stage breakdown, the current blockers, and the current PR/branch/CI state. Update the status snapshot after meaningful implementation milestones. The overall percentage must not be calculated from checkbox counts alone.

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
- [x] Reconstruct the verified `Unit.usedWeapon:` ammo/EN/pending-will accounting for the extracted Tianerx Optimus WeaponInfo table; keep the scenario attack pipeline disconnected until its remaining branches are recovered.
- [x] Reconstruct the positive-damage AttackResult override in `Unit(Battle).adjustAttackResult:againstUnit:toDamage:` as a standalone result-record adjustment; preserve its raw +0x28 input and do not connect it to `#attack` yet.
- [x] Reconstruct `Unit.adjustedHP:` minHP/maxHP clamping and the standalone Tianerx Optimus critical-ratio / zero-based critical-roll methods; keep them disconnected from the full attack pipeline.
- [x] Reconstruct the native `Unit.elementalAdjust:ofWeapon:` lookup at `0xdf64` from WeaponInfo `+0x28 + elementalType*4` for the extracted Tianerx Optimus table; keep it separate from initial-damage integration.
- [x] Reconstruct native `Pilot.effectivePP:againstPilot:` at `0xcc04`, including the opposing-minus-own PP4 penalty and the PP index + PP5 terms.
- [x] Reconstruct the ordinary-weapon copy path of `Unit.weaponInfo:againstUnit:` at `0x10ee4` for Tianerx Optimus: attack-power, PP9 range word, PP12 flag, PP14 EN cost, and current ammo; leave Arch Thunder's target-dependent branch separate.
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
- [x] Reconstruct the deterministic scheduler leaf in `GameStage.findNextActiveUnit` (`0x1b544`): detect absence of a player-controlled live Pilot and set `gameOver`; gate on `isStageOver`; sort `liveUnits` by native `remainingTurn` and Unit-name tie-break; resolve boss-Pilot agility and PP8; set `activeUnit`, `timeTick`, and `stageTime`; advance every live Unit through `Unit.timeElapsed:` (actionGauge rises by `timeTick × agility`, positive stayUntilTime counts down, expired movePattern 5 becomes 1). The blocking wait and `playATurn` callbacks remain separate.
- [x] Reconstruct the state-changing start prefix of `GameStage.playATurn` (`0x17dec`): call `Unit.becameActive` (ceil `maxEnergy / 16` recovery, clamped to max), call `Pilot.turnPPUsed` only when `isResuming` is false (clear PP flags 5, 8, 13), reset `didMove/didAttack/didRepair`, prepare `turnFinishedCondition`, and select the `startPlayerTurn` vs `runNonPlayerTurn` dispatch using `playerControlled` and `DarkTouch.autoPlayMode`. The headless runtime records the callback selector request but does not execute player scripting, AI, UI or the blocking condition wait.
- [x] Reconstruct the state-changing Will and presentation tail of `GameStage.finishTurn`: `Unit.flushAndShowWillPowerChange` commits each live Pilot's pending Will through native `adjustWillPower:` bounds (20..180 normal, 150..300 Outburst; Doom Pilot / Mad Elemental unchanged), clears the pending delta and reports the actual clamped difference for display; prepare/signal/wait the `userTouchCondition`; then request result hiding, clear the screen battle reference, stop battle music and flush `sceneEvents`. Headless mode models the user-touch wait as nonblocking and records UI/audio requests rather than rendering or blocking.

- [ ] Reconstruct combat resolution, turn order, and battle state transitions.
- [ ] Add deterministic replay logs and regression tests for known scenario slices.

**Current checkpoint:** the Stage01 opening setup section processes all 37 commands, resolves 8 unit instances through native UnitInfo and their mounted pilots through PilotInfo, constructs 8 live/map units, and registers 6 event descriptors. The headless interpreter evaluates verified unit/pilot/flag presence conditions plus the native Unit qualifiers `hpisbelow`, `levelisabove`, and `side`, and selects nested conditional branches with native short-circuit behavior. The `$pilot(...) is $attr(side=ally)` form uses native `GameStage.pilotIsAlly:` ally-roster membership; unverified Pilot qualifiers remain unsupported. Event registration collectors cover pair predicates, destruction, supported movement targets, and the time countdown step. The native flush/action/target-section path is reconstructed with sys_preserveevent handling. The kill callback updates stage collections and queues native killing / killed / isdestroyed events. Resolved movement waypoints and decoded native back-pointer routes now update Unit.cellPosition; scenario `#move` handles both point and Unit destinations, resolves occupied targets with the native nearest-empty-cell scan, and runs the recovered mobility/path builder using the stage's `.fd` map. The observed Stage57 `#place` command separately uses the actor's Map and target cell to select a native empty neighbor and directly update the actor position, without a movement route or callback. The finish-turn moved collector evaluates the active Unit's final position, and apply_finish_turn_unit_effects() now applies the verified movement PP consumption and action-gauge gate after battle resolution. A separate combat helper also mirrors the native five-slot WeaponInfo elemental-adjustment lookup for the extracted Tianerx Optimus table. A separate, not-yet-wired combat helper mirrors `Unit.usedWeapon:` resource costs for the extracted Tianerx Optimus weapon table, and `tools/attack_result.py` mirrors the positive-damage result override in `Unit(Battle).adjustAttackResult:againstUnit:toDamage:`. Neither helper is connected to `#attack`; initial damage, criticals, counters, HP application, and full turn integration remain outstanding. The native mobility-map propagation uses the extracted 37-record DLFieldInfoTable, with scenario short-code to fieldType mapping and the three Walk/Hover/Fly costs, the occupied-cell penalty, and PointQueue ordering. The unitPlaced grid is rebuilt from the distinct native Map.unitList, and movement gating uses Map.includesUnit:. All six Unit stat getters derive values from UnitInfo, UnitUpgrade, Pilot.level / activePPLevel, and equipped-item ability increments; isMechanicalUnit is the native UnitInfo ID predicate. #upgrade and #enhance reproduce the verified UnitInfo pointer transition. #optimus separately switches to the static Tianerx Optimus UnitInfo and six-entry WeaponInfo table and initializes the active ammo prefix from WeaponInfo +0x24. The verified Unit attribute setters and Pilot initialization/PP progression are connected to scenario #set, #join, and #mount. #earn now updates the ordered native item-bag model, stacks consumables, and de-duplicates equipment IDs 15–29 including Divine Blessing. `#resurrect` moves destroyed Units to `offStageUnits`; a later `#appear` is required to make them live and add them to `Map.unitList`. Native consumable/equipment application, equip-item restoration, and one-count inventory removal are exposed as explicit helpers; the acquired-item UI remains omitted. Unit instances resolve their native UnitInfo record at first creation, all six UnitUpgrade slots receive native zero defaults, and known stored-item references resolve to native item IDs without being conflated with equipped equipment. The ordinary Tianerx Optimus calculation and result builders now cover the damage/hit-chance calculation, strict zero-based hit/miss gate, miss result, critical selection, target-dependent EXP award, and projected Pilot level for the five ordinary weapons. `apply_attack_result(...)` separately mirrors `Battle.applyAttackResult:by:target:`: it mutates target currentHP, applies PP6-scaled Pilot EXP and actual level/PP progression, restores only previously-full attached Unit HP/EN, and increments Pilot kill count on destruction. `HeadlessScenarioRuntime.finish_battle(document)` composes the state-changing `Battle.finishBattle` branch: event/kill processing, player XP/level selection and display suppression, stored-item return/addition to the temporary counted bag, primary/reverse-counter Will triggers from the native table, and the exact four-call PP cleanup tail. `HeadlessScenarioRuntime.finish_battle_scene()` then composes `Battle.battleSceneFinished`: apply primary and counter results; set `didAttack` only when `Battle.isEvent` is false; always signal `turnFinishedCondition`. `prepare_waiting_turn_finished()` resets the native predicate before a new wait. The native GameStage active-unit scheduler and the state-changing prefix of `playATurn` are implemented and tested: Unit.becameActive EN recovery, conditional Pilot.turnPPUsed, action-flag reset, condition preparation, and player/AI dispatcher selection. The active-Unit finishTurn branch uses native movement PP10, 8000/10000/6000 gauge costs, idle Will trigger 10, and the PP13 exception. The Will-commit portion of showTurnResults and the userTouchCondition -> hideTurnResults -> stopBattleMusic -> flushSceneEvents state/request sequence are also modeled and tested. The actual blocking condition/user-touch waits, player scripting/AI execution, rendered UI/audio, complete area/counter decisions, Unit.usedWeapon: integration and scenario #attack remain outstanding. Arch Thunder's target-dependent branch and other weapon tables remain unsupported. Remaining map constraints, complete game-turn progression, wildcard unit-noun predicates, unrecognized attribute qualifiers, and a real clock remain outside the runtime. AI and visuals remain unimplemented; this is not yet a playable mission.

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
