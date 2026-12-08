# Reconstruction roadmap

> **Cross-chat rule:** Read [`docs/PROJECT_STATUS.md`](PROJECT_STATUS.md) and [`docs/SOURCE_MATERIALS.md`](SOURCE_MATERIALS.md) before resuming work. Never ask the user to re-upload the original `Eustrath HD.7z` archive or `Eustrath HD` Mach-O executable; retrieve the already supplied copies from the Library and verify their recorded SHA-256 hashes. Every new/resumed session must report both the overall port-completion percentage and the separate documentation-coverage percentage, their weighted stage breakdowns, the current blockers, and the current PR/branch/CI state. Update the status snapshot after meaningful implementation milestones. The overall percentage must not be calculated from checkbox counts alone.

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
- [x] Formalize native `#when` wildcard Unit noun matching: exact `any-enemy` / `any-ally` faction predicates (including plural `any-allies`), case-sensitive `any-<model>`, and special `all-enemies` / `all-allies` destroyed-collection checks. Add the missing `missed` / `killed` metadata links from the native collectors; preserve the two Stage09/Stage61 predicate misspellings without aliasing them.
- [x] Document the observed command-specific argument formats: integer/coordinate/region/time references, `#attack` damage argument, header/BGM symbols, and raw versus typed `#set` values. Keep unverified values lossless rather than coercing them.
- [x] Add and validate a typed reference-value decoder: `$pos`, `$region`, `$time`, `$weapon`, `$hit`, `$attr`, and opaque named/unknown references; all 1,666 observed coordinate/region/time/weapon/damage values pass their exact arity/type checks.
- [x] Inventory all 53 directive spellings and 5,821 active command lines across the 57 source scenarios, including per-command reference signatures and non-reference payload families; retain one-off spellings without normalization.
- [x] Recover and document all 20 native `#set` attribute branches, movement-pattern compound forms, and the supported Unit/Pilot attribute-qualified `#if` predicates; preserve the unknown `hpinsbelow` spelling without aliasing it.
- [x] Add a lossless parser and tests for speaker/dialogue prefixes and opaque choice-option IDs; retain the full original `TextLine` raw line and leave speaker identity, portrait lookup, anchor resolution and body interpolation as separate runtime questions.
- [x] Characterize Stage38 `equipable=false` as a two-occurrence raw UI-facing marker with no verified Unit setter; do not invent its consumer or effect.
- [x] Trace the similarly named `ItemListViewController.showEquipablePane` callback to its `UpgradePanel.selectEquipmentsTab` target and prove it is only a tab switch, not a Unit/ScriptInterpreter attribute consumer.
- [ ] Identify the exact native consumer and visible effect, if any, of the Stage38 `equipable=false` marker.
- [x] Build a byte-level NIBArchive specification and object-level image-reference index: 42 parsed NIBs, 240 placeholders, 173 filenames and 361 consumer edges; cross-reference the 260-name resource inventory and preserve the 87 runtime/name-only entries separately.
- [x] Document the `.fd` text-grid format, all 37 native `fieldType` records, the 33 codes used by the 55 original maps, and their Walk/Hover/Fly movement-cost columns.
- [x] Recover exact original bundle media lookup names from Mach-O: scenario BGM IDs use `Music_<id>.m4a`; named `#playsound` resources use `<name>.wav`. Preserve the still-unknown inner codecs/audio properties because the payload files are absent.

**Exit condition:** the observed `.isn`, `.fd`, and NIB byte/data formats have deterministic parsers or reproducible indexers with corpus-level validation. Unknown command/UI/media semantics remain explicitly open and are not filled with guesses.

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
- [x] Audit all #set attributes across the 57 decoded scenario files against the original executable: 1,461 assignments, 21 unique names; 20 have verified native setter handling. The sole exception is equipable=false, used twice in Stage38; no native Unit setter/attribute string exists, so it remains raw and the command is reported partial. This closes the audit only; the UI-side equipability behavior remains unresolved.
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
- [x] Reconstruct `GameStage.checkGameOver` (`0x1b8e4`) and its native flush boundary: scan `destroyedUnits` in order (GameStage ivar `+0x48`; `liveUnits` is `+0x44`), test mounted Pilot `isAlly` (`faction == 0`) before `isLuke` (`pilotId == 1`), set `isGameOver = YES` monotonically, and invoke from `collectDestroyed` during `flushSceneEvents` before the current `crashUnit:` / `killedUnit:` / `collectKilled` sequence. A victim killed by the current callback is inserted into `destroyedUnits` only after that pre-kill check and is therefore seen by a subsequent collector pass. Keep broader mission victory/defeat conditions separate.
- [x] Reconstruct the deterministic scheduler leaf in `GameStage.findNextActiveUnit` (`0x1b544`): detect absence of a player-controlled live Pilot and set `gameOver`; gate on `isStageOver`; sort `liveUnits` by native `remainingTurn` and Unit-name tie-break; resolve boss-Pilot agility and PP8; set `activeUnit`, `timeTick`, and `stageTime`; advance every live Unit through `Unit.timeElapsed:` (actionGauge rises by `timeTick × agility`, positive stayUntilTime counts down, expired movePattern 5 becomes 1). The blocking wait and `playATurn` callbacks remain separate.
- [x] Reconstruct the state-changing start prefix of `GameStage.playATurn` (`0x17dec`): call `Unit.becameActive` (ceil `maxEnergy / 16` recovery, clamped to max), call `Pilot.turnPPUsed` only when `isResuming` is false (clear PP flags 5, 8, 13), reset `didMove/didAttack/didRepair`, prepare `turnFinishedCondition`, and select the `startPlayerTurn` vs `runNonPlayerTurn` dispatch using `playerControlled` and `DarkTouch.autoPlayMode`. The headless runtime records the callback selector request. `tools/player_turn_handoff.py` now traces the player `startPlayerTurn` branch through the initial `MapUiController.tappedCell:` request, including the native snapshot, FieldMapScreen initialization, two focus passes, and live-unit list refresh. The explicitly resolved `FocusedMapUiController` / `FocusedMapUiStateDefault` tap branch is now traced through `showDefaultMenu` and `updateBasicInfoPanels` requests; the separate OpenMap state family, player command execution and real UI/blocking waits remain outside the runtime. Native Focused handlers are reverse-engineered and documented in `PLAYER_ACTION_COMMANDS.md`. Player move, attack, repair, PP activation, PP11 Heal, finish-turn, generic MassAttack IDs1–6 and Arch Thunder ID0 now have headless callback composition; ordinary attack and both player area-weapon branches have integrated tests. `commandAttack` itself remains the panel-opening boundary before BattleSetup. Arch Thunder reads the screen-owned `fieldScreen.focusCell`; there is no separate `GameStage.focusCell` handoff.
- [x] Reconstruct and expose the verified Pilot PP activation prelude of `GameStage.runNonPlayerTurn`: PP7 heal loop while Will >110 and HP < ceil(maxHP/2); then, for `attackType > 1 && movePattern != 5`, PP13 with 1/16 low-nibble chance above Will 130 and PP8 with low-nibble `< ppLevel[8]` chance above Will 120. Reconstruct `Pilot.canUsePP:`, `ppDisabled:`, and `activatePP:` including PP7 restore, PP11 no-effect special case, direct ability-cost Will payment and ordinary PP effect/flag writes. Replay uses explicitly injected low-nibble values. The one-call headless composer now connects the PP prefix to the repair/area/Map-expectation/PP9-10-12/post-PP/MovePattern/psychic/maybeDoBattle sequence when its original field-grid and deterministic inputs are supplied. The actual Objective-C callback/thread/UI execution remains external.
- [x] Reconstruct and compose the full isolated Map.repairByAI: operation (IMP 0xa24d): native aiMobility handling, Pilot-backed Unit.isAllyUnit: comparison, binary32 Unit.health threshold below 0.5, Map.unitList-order target ranking, and left/right/up/down adjacent free-cell selection by greatest cellMobility with first-on-tie behavior. Execute Map.moveUnit:toCell: via the native backpointer route only when the chosen destination differs from the actor's current cell, then execute GameStage.repairUnit: / Unit.repair: with HP clamp, ordinary half vs UnitInfo unitId 2 full repair amount, ally-only target-level-adjusted EXP, Evelin-only +2 pending Will, repairPPUsed PP flag index 6 cleanup, and unitStatusChanged. Expose the composed operation through HeadlessScenarioRuntime.execute_map_repair_by_ai(...); the `Unit.canRepair` gate, `Map.repairByAI:` invocation and `signalTurnFinished` early return are connected by `execute_non_player_turn_repair_branch(...)` and are part of the one-call composer.
- [x] Reconstruct the state-changing Will and presentation tail of `GameStage.finishTurn`: `Unit.flushAndShowWillPowerChange` commits each live Pilot's pending Will through native `adjustWillPower:` bounds (20..180 normal, 150..300 Outburst; Doom Pilot / Mad Elemental unchanged), clears the pending delta and reports the actual clamped difference for display; prepare/signal/wait the `userTouchCondition`; then request result hiding, clear the screen battle reference, stop battle music and flush `sceneEvents`. Headless mode models the user-touch wait as nonblocking and records UI/audio requests rather than rendering or blocking.

- [x] Reconstruct the separate native `Unit.attackRangeAfterMove:` range-union leaf at ARMv7 `0x1112c`: scan every weapon slot using caller-supplied `isWeaponAvailable:moved:` results, convert nonzero `WeaponInfo +0x08..+0x0c` bounds to inclusive NSRanges, skip the zero-minimum area-weapon sentinel, and preserve the enclosing `NSUnionRange` result. This selector is not called by `Map.moveUnitForEventAttackBy:opponent:weapon:`.
- [x] Reconstruct and compose the event-attack movement pre-step for native `Map.moveUnitForEventAttackBy:opponent:weapon:` (`0xa768`) on the extracted Tianerx Optimus table: read the selected `Unit.weaponInfo:` bounds, return early when already in range, prepare occupancy from `Map.unitList`, build mobility 10000 with the attacker's `movementType`, scan Manhattan rings in native diagonal-edge order, choose the greatest positive `cellMobility` with strict-greater tie behavior, and apply the backpointer route via `Map.moveUnit:toCell:`. This pre-step is now consumed by the ordinary scripted `#attack` event-Battle path for Optimus weapons 0–4.
- [x] Connect the ordinary scripted `#attack` route for Tianerx Optimus weapons 0–4: validate the native `$unit/$unit/$weapon/$hit` shape and liveUnits gate; call the composed event-attack movement; build AttackResult with injected deterministic hit/critical rolls; apply the positive/zero/`-1` `$hit` semantics; consume `Unit.usedWeapon:` resources; create an `isEvent` Battle with `counterWeapon=-1`; expose the event user-touch signal and route it to `finishEventAttack`. Keep Arch Thunder / generic event-area attacks and other weapon tables separate and unsupported.
- [x] Implement the isolated native area class mapping and cell predicates for areaWeaponId 0–6 in `tools/attack_area_geometry.py`: Circle, Linear, BlazeSpout and BigBang. The generic scenario path rejects ID0 and ID7 maps to nil.
- [x] Reconstruct `GameStage.gainOfAreaAttack:` and the nil-target AI aim-point search as native tested leaves: in-shape non-ally minus ally scoring, enemy-count threshold, Circle/BigBang direct scoring, and the Linear/BlazeSpout ±10-cell map-clamped perimeter scan in native order with strict-greater tie behavior.
- [x] Compose active-turn non-event generic areaWeaponId1–6 through `GameStage.areaAttack`: run native nil-target AI aim scoring/search; enumerate selected shape targets in `liveUnits` order; build and queue one 0x30-byte AttackResult per target; call `Unit.usedWeapon:` once after the fan-out; and reuse `finishAreaAttack` after the turn-finished signal. Keep Arch Thunder ID0 and scripted non-nil-target event `#attack` separate. The recovered non-player decision path is now covered by a callable headless composer through the immediate `maybeDoBattle` transition; the original Objective-C callback, asynchronous worker/main-thread scheduling, field UI/animation/audio and blocking waits are not executed.
- [x] Implement read-only scripted event-area target selection: require more than three `liveUnits`, use the non-nil opponent as aim point, skip attacker, preserve `liveUnits` order, and do not faction-filter.
- [x] Compose generic scripted event-area `#attack` IDs1–6 through `execute_section`: select native shape targets in `liveUnits` order for the non-nil opponent path; build/adjust one AttackResult per target from the native 43-table WeaponInfo data; apply direct hit/evade/HP/crash; consume `Unit.usedWeapon:` once after the loop; and expose the event user-touch handoff without creating Battle. Keep this separate from Arch Thunder areaWeaponId0.
- [x] Connect the verified first `runNonPlayerTurn` repair branch after the PP activation prefix: evaluate the native `Unit.canRepair` repair-module gate, call `Map.repairByAI:` only when enabled, and signal `turnFinishedCondition` / take the native early return only when repair succeeds. The callable one-call composer respects this early return and skips all later Map/PP/movement/battle branches when repair succeeds.
- [x] Connect the first `runNonPlayerTurn` generic area-weapon branch after repair fallback: shortest-path request; `movePattern != 0`; `attackPreference == 2`; final `areaWeaponIndex`; `isWeaponAvailable:distance:moved:isCounter:` at distance 0 / not moved / not counter; native nil-target area aim; then `GameStage.activeWeapon`, separate `GameStage.areaAttackByAI:isEvent:damage:` scene/target/resource wrapper, and the outer `didAttack` / `signalTurnFinished` early return. Keep the manual `GameStage.areaAttack` caller distinct. `Map.getShortestPathFromUnit:` is a void preparation method; the native mobility-map/PointQueue route, selected-target movement and `Map.moveAsMovePattern:` fallback are now reconstructed and are connected to the post-PP composer. The later defend/ordinary attack policy beyond the recovered selected-target/targetless branches remains open.
- [x] Reconstruct the native per-target `Unit.attackExpectationWithWeapon:againstUnit:isCounter:` score at IMP `0x28885`: call the ordinary seven-field AttackCalculation getter; read defender HP and attacker maxHP; apply the lethal-hit reward (attacker maxHP addition, ×10 for non-counter and ×1 for counter, doubled hit chance); apply the attackType-indexed excellent/good/poor accuracy profile and 1.5/1.2/1.0/0.5 multiplier; preserve native binary64 score order. The four accuracy profiles are extracted from VA `0x6b908`. This is the inner target score only; `Map.battleExpectationOfUnit:` target sweep and weapon selection remain open.
- [x] Reconstruct `Map.battleExpectation:` (ARMv7 IMP 0x9939): Map.unitList occupancy, native FIFO PointQueue traversal over reachable cells, occupied-cell skipping, moved-position flag, per-unit scorer handoff, first-valid-opponent selection and strict-greater best-position reduction. Keep `Map.unitList` distinct from `GameStage.liveUnits`.
- [x] Reconstruct the temporary defensive-PP decision leaf and connect it to the callable `runNonPlayerTurn` headless composer: add the separate `Pilot.tempPPFlag` array; implement `tempActPP:` / `cancelTempActPP:` with paired flag set/clear; implement `GameStage.unit:mayUsePP:minWill:expectation:` as temporary activation → candidate expectation → cancellation → strict-greater score comparison → permanent `activatePP:` only on improvement; compose PP9 / PP10 / PP12 in native order using the latest accepted Map expectation. `Map.battleExpectation:` and `Map.battleExpectationOfUnit:atPosition:moved:` are reconstructed; the one-call composer now hands their selected position/opponent/weapon report to the post-PP continuation. The original Objective-C callback is still not invoked in-process; its worker/main-thread and UI/wait boundaries remain separate.
- [ ] Reconstruct combat resolution, turn order, and battle state transitions.
- [x] Connect the ordinary focused player attack from `showAttackPanel:0` through `BattleSetupController.beginWithStage:attacker:`, native default weapon/counter selection, `selectWeapon:`, the `commandEngage` / `updateAiPsychic` temporary-PP chain, delayed `engageBattle`, `maybeDoBattle`, and the `processProvoking` / `finishedProvoking` / `enterBattle` handoff into `Battle.showBattleScene`. The deterministic integration test explicitly pumps worker/main-thread callbacks and reaches `finish_battle_scene`; UI, OS threads, animation and blocking waits remain outside the headless runtime.
- [x] Connect the player's generic MassAttack IDs 1–6 from aim setup/focus updates through selected confirmation, selected AttackArea target enumeration, one-shot resource use, finishAreaAttack, turn accounting, turn-results display, user-touch signal, final hide and scene-event flush.
- [x] Connect the player Arch Thunder ID0 selected `commandAreaAttack:` path using the native screen-owned focus: `GameStage` retains `fieldScreen` at ivar `+0xa8`, and `GameStage.archThunderAttack` reads `fieldScreen.focusCell` directly before copying it to the class-global `Unit.archThunderAimPoint`. Model ArchThunderAim overlay setup/focus movement, validate focus through `MapEffectView.canAimCell:` → `Map.isValidCell:` (map bounds, independent of the visual aim-range ring), then send nil to `GameStage.setAttackArea:`, invoke `endUserTurn` / `areaAttack`, produce ordered 0x30-byte results, consume resources once, signal and finishAreaAttack, then complete turn-results/user-touch/final presentation.
- [x] Add a versioned JSONL deterministic replay recorder with canonical RuntimeState SHA-256 snapshots, explicit callback input/result records, per-step scene-event deltas and fail-closed error records. Add a byte-identical Stage01-shaped destroyed-enemy / timer-event fixture regression and verify identical final state hashes (the fixture does not load the original encrypted `.isn`).
- [x] Expand deterministic replay baselines to player ordinary combat, player selected MassAttack, NPC turn branches, the original-data first player turn, and the first ordinary Battle on original Stage01. The opt-in original combat path decrypts Stage01.isn, parses Stage01.fd, runs original scheduler/NPC cycles between two explicit Huben movement inputs, and then resolves the first Battle against Swordsman through native weapon selection, HP application, weapon resources, kill collection, Section 2 dispatch and finish-turn presentation. Its player destinations and attack target are explicit inputs; this is one original-data combat pass, not a complete mission or a claimed byte-identical rerun.
- [ ] Record and execute a complete original-data early mission from original Stage01 startup through a verified win or loss, using authentic Stage01 script/map data, real player commands, NPC turns, combat/damage/event processing and a final outcome. The current Section100 integration starts from injected post-kill state and does not satisfy this mission exit condition.

**Current checkpoint:** Stage01 setup processes all 37 opening commands, resolves 8 Units/Pilots and registers 6 event descriptors. Ordinary Tianerx Optimus primary/counter combat is composed. Arch Thunder's active-turn route is composed through the native `GameStage.areaAttack` caller, stage-level resource handoff, 0x30-byte results and post-signal `finishAreaAttack` consumer. Native scripted `#attack` parsing, `$hit` semantics, event-attack movement, and the ordinary event-Battle route are now composed for Tianerx Optimus weapons 0–4: deterministic rolls produce AttackResult, the script damage argument is applied, `Unit.usedWeapon:` resources are consumed, an `isEvent` Battle is created with `counterWeapon=-1`, and the separately signaled `finishEventAttack` tail runs kill/event processing, game-over check and Battle cleanup. This still does not execute real UI/animation or blocking waits. All 43 static WeaponInfo tables, ammo initialization, area-weapon getters, dynamic calculations and resource accounting are implemented/tested. Generic scripted event-area `#attack` IDs1–6 are now composed through `execute_section` for the native non-nil-opponent path: ordered shape targeting, per-target AttackResult / `$hit`, direct HP/crash, one post-loop resource step and user-touch handoff without Battle. Arch Thunder ID0 remains separate, and Hecatomb ID7 maps to nil. AI nil-target gain scoring / aim-point search and the active-turn non-event generic area path are now composed: per-target 0x30-byte result queue, one post-loop `Unit.usedWeapon:`, `didAttack` / turn-finished signaling and shared `finishAreaAttack` consumption are tested for three BigBang targets using a non-player Pilot fixture; the test asserts `savePlayerPilot:` precedes the area-screen request and exercises shared post-signal completion. This verifies the NPC `GameStage.areaAttack` caller branch. Beyond that caller, the headless `runNonPlayerTurn` composer now connects the PP activation prelude, repair and generic area branches, native Map expectation with PP9/10/12, selected-position movement / `Map.moveAsMovePattern:` fallback, PP5 and all four psychic PP decisions through the immediate `maybeDoBattle` state transition. The integrated NPC lifecycle test starts at the `playATurn` prefix and runs the AI composer through `maybeDoBattle`, the explicitly stepped provoking callbacks, ordinary Battle, `battleSceneFinished`, `finishTurn`, user-touch signaling and final presentation. The player-side ordinary attack path is now also composed from focused command selection through BattleSetup, native weapon/counter selection, counter-psychic temporary PP decisions, delayed `engageBattle` / `maybeDoBattle`, manually stepped `processProvoking` / `finishedProvoking`, `enterBattle` / `Battle.showBattleScene`, and `battleSceneFinished` signaling; a dedicated end-to-end regression covers the path. Player move, repair and selected-PP callbacks are connected as well. This is deterministic headless callback composition, not execution inside the original Objective-C app process: real worker/main-thread scheduling, UI/animation/audio and blocking waits remain external. Player generic MassAttack IDs1–6 and Arch Thunder ID0 are now connected through selected confirmation, their distinct target producers, `finishAreaAttack` and final turn presentation. OpenMap/menu internals, later NPC defend/ordinary-attack policy, real UI/thread scheduling, broader victory/defeat rules and a complete early mission remain outstanding.

**Exit condition:** at least one complete early mission runs headlessly with deterministic state transitions and regression coverage.

## Stage 3 — desktop prototype

- [x] Add the first Tk desktop vertical slice: load original Stage01 inputs, render the terrain/Unit map, select the active player Unit, preview native mobility, issue one native movement, and finish that player's turn.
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


## 2026-12-07 progress — native Map per-unit battle expectation

Added the per-target scan in tools/ai_expectation.py from ARMv7 IMP Map.battleExpectationOfUnit:atPosition:moved: (0x9cfd). native_unit_is_enemy mirrors Unit.isEnemyUnit: / Pilot.isEnemy: using Pilot faction comparison, including the native nil-Pilot cases; Unit.faction and playerControlled are not substitutes. native_weapon_for_attack mirrors Unit.weaponForAttackAgainst:hasMoved:isCounter: (0x29469): ascending weapon scan, availability gate, area-weapon exclusion, native low-hit, lethal, and nonlethal good/excellent-accuracy decision tree, damage and energy preference. The counter weapon is selected with hasMoved=NO and isCounter=YES; the active weapon uses the method's moved argument and isCounter=NO.

The per-unit evaluator temporarily sets the active Unit's candidate position, walks GameStage.liveUnits in order, chooses and scores each enemy counter before the active Unit's own weapon, applies the attackType combination (own; own/3-counter; own-counter/2; own-counter/10), keeps the first equal-scoring target and restores the original position in finally. Nine new tests cover faction semantics, area exclusion, good/excellent accuracy ranking, lethal/energy preference, attack/counter scoring, stable ties, no-target defaults and exception cleanup.

Historical boundary at the per-unit scorer checkpoint; superseded by the following outer Map.battleExpectation: implementation. The returned numeric score is reconstructed; the remaining opaque 20-byte payload is not fabricated because it includes process-local native identity. The defensive PP9/PP10/PP12 helper still requires the outer Map expectation callback; the live runNonPlayerTurn defensive fallback is not yet end-to-end connected. Weighted project progress remains 36.3%.


Weapon selection and availability both now use native Unit.energyConsumption: semantics: active PP14 removes EN cost for ordinary (non-area) weapons, but not area weapons. An additional availability test covers the PP14 discount at zero current EN. Missing weapon indexes remain `-1`; the per-unit scorer rejects an enemy candidate when the active Unit's own weapon selector is negative, even if the enemy has a counter weapon. The outer Map scorer keeps the first eligible per-Unit result, not simply the first enemy.

## 2026-12-07 progress — outer Map.battleExpectation: scorer

Implemented the outer Map.battleExpectation: layer from ARMv7 IMP 0x9939. Initial draft, superseded by the ARMv7 recheck below: the outer method does not reuse the sorted mobility-builder queue. It resets PointQueue, seeds the origin, then runs its own FIFO addPoint: traversal.

The two occupancy/enemy sources remain distinct: Map.unitList builds mobility/candidate occupancy, while GameStage.liveUnits is enumerated by the inner per-unit scorer. The outer FIFO traversal is implemented independently of the sorted mobility-map pass; it clears a cellMobility word when enqueuing a neighbour and preserves the native un-cleared seed behaviour.

Four tests cover native queue tie order, Map.unitList versus liveUnits occupancy, first-negative/strict-greater selection, zero-struct no-op result, and missing map-unit failure. The 28-byte return's opaque identity payload is deliberately not synthesized; the selected opponent is exposed as its stable host-side name.


## 2026-12-07 progress — outer Map.battleExpectation: scorer

Implemented the outer Map.battleExpectation: layer from ARMv7 IMP 0x9939. The method first obtains the active Unit's origin, mobility and movement type through the native shortest-path/mobility path. It then builds the occupied bitmap from Map.unitList (RuntimeState.stage.map_units), resets PointQueue and drains the native FIFO candidate sweep, and calls the existing battleExpectationOfUnit:atPosition:moved: scorer only for reachable, unoccupied cells. The moved flag is the native CGPoint inequality against the original Unit.cellPosition.

MobilityMap now retains PointQueue pop order, including repeated pops caused by a cell receiving a better remaining-mobility value while older queue entries remain pending. The outer reduction accepts the first result with a non-nil opponent even when its score is negative; subsequent results replace it only when their double score is strictly greater. If no candidate has an opponent, the native result stays the zero-initialized 28-byte record. Objective-C pointer payload bytes are not fabricated; the selected opponent remains available by stable unit name in the headless report.

The two occupancy/enemy sources remain distinct: Map.unitList populates unitPlaced in the outer scorer, while GameStage.liveUnits is enumerated by the inner scorer for enemy selection. Four new tests cover PointQueue-order consumption, the Map.unitList versus liveUnits distinction, negative-score/strict-greater reduction, no-opponent zero result, and unresolved Map.unitList references. The defensive PP sequence can now be supplied with the outer scorer, but the live runNonPlayerTurn callback still needs its terrain-grid/evaluator handoff.


## 2026-12-07 disassembly correction — two distinct PointQueue passes

The ARMv7 listing distinguishes two queues in this calculation. Map.getShortestPathFromUnit: calls buildMobilityMap:mobility:movement:; that method uses PointQueue.addPoint:priority: and sorted-priority insertion. After that preparation, Map.battleExpectation: clears the same queue, adds the original cell through PointQueue.addPoint: (the no-priority overload, which inserts at the tail), and performs a separate FIFO traversal. The outer traversal expands fixed right, down, left, up neighbours; it admits only positive cellMobility entries whose unitPlaced byte is zero, and clears each cellMobility word when the point is enqueued.

The outer unitPlaced rebuild explicitly skips the active Unit by pointer identity (Map.unitList item == argument Unit), so the origin itself is scored first with moved=NO. This is separate from the occupancy input used by the earlier buildMobilityMap pass, which sees the map's pre-existing unit-placement state and applies the fixed 0x24 cost to occupied terrain entries. Tests and docs now model these two phases independently.

The seed point is appended without clearing its own cellMobility value. Once the first adjacent point is removed, that point can enqueue the origin one more time; the neighbour is then marked zero, preventing later duplicates. The scorer therefore preserves this native duplicate rather than imposing a visited-set deduplication.

## 2026-12-07 progress — defensive PP fallback now uses the native Map scorer

Connected the reconstructed outer Map.battleExpectation: evaluator to the continuation reached after the repair and generic area-weapon branches decline. HeadlessScenarioRuntime.execute_non_player_turn_defensive_pp_fallback(...) accepts the preceding area-branch report, rejects early-return cases, computes the initial Map expectation, and supplies the same native scorer for PP9/PP10/PP12 temporary candidates. The original .fd field grid is loaded via the runtime's existing map_directory when not passed explicitly. PP9 improvement still short-circuits PP10/PP12; if PP10 improves, the PP12 evaluator observes PP10 permanently active plus the temporary PP12 flag.

This is a headless continuation API, not a claim that the remaining native movement / ordinary weapon / battle-start tail is complete. The selected opponent remains represented by a stable host-side name and the 28-byte native struct's process-local identity word is not fabricated. Three integration tests cover initial/candidate scorer invocation, PP10→PP12 chaining, refusal after an early return, and loading the .fd map from map_directory.


The repair + area + defensive-PP boundary is now available as one explicit headless composer: execute_non_player_turn_area_then_defensive_pp_fallback(...). It always runs the verified repair and area branches first, runs the native initial/candidate Map scorer plus PP9/10/12 only when those branches report that the callback continues, and skips PP evaluation after a repair/area early return. The composer still stops at the post-PP movement / ordinary-attack decision boundary.


## 2026-12-07 progress — post-PP AI action selection

The native Map report is now retained in NativeDefensivePPActionsReport when the native scorer is used. It tracks the baseline result and only advances the retained result when a temporary PP strictly improves the score; therefore the selected target/cell/weapon payload corresponds to the PP state left active after the PP9/10/12 sequence, not merely the last attempted probe.

Added execute_non_player_turn_post_pp_action(...) for the next runNonPlayerTurn block. When the Map report contains an opponent it requests Unit.aiUseFullForce, records the raw _DLWaitTime argument 0x33333333 when the selected CGPoint differs, applies the already reconstructed Map mobility backpointer path through logical setCellPosition updates, requests GameStage.focusActiveUnit, records the exact ABI argument values passed to Unit.aiUsePsychicsAgainst:opponentWeapon:withWeapon:, requests GameStage.showAttackPanelForAIAttack, stores GameStage.opponentUnit and opponentWeapon=-1, then records GameStage.maybeDoBattle. If no opponent is selected, it executes the reconstructed Map.moveAsMovePattern: target-selection and approach-routing phases before maybeDoBattle; the nil-opponent arm synchronously signals turnFinishedCondition.

The method now models the selected-opponent aiUseFullForce / PP5 decision and the Veto/Aim/Strengthen/Elude-Fortify psychic PP leaves when their required inputs are available. Attack-panel rendering and maybeDoBattle's downstream battle/UI wait remain external requests. It does not signal turnFinishedCondition. Three tests cover selected-target movement/argument order, the no-opponent move-pattern fallback, and the same-cell no-wait branch.


## 2026-12-07 progress — complete the selected-target / targetless branch after PP

The accepted NativeMapBattleExpectationReport is now attached to NativeDefensivePPActionsReport. It is the report whose score actually survives the PP comparison: baseline initially, then only a candidate whose score strictly improves the accepted expectation. This preserves the position, opponent and weapon indexes needed by the next runNonPlayerTurn block.

Added execute_non_player_turn_post_pp_action(...) and connected it to the one-call composer whenever the native Map report is available. The selected-opponent branch follows the recovered order: Unit.aiUseFullForce request; GameStage.activeWeapon = report +8; when CGPoint differs, set didMove, request _DLWaitTime with raw argument 0x33333333, invoke Map.moveUnit:toCell: using the existing mobility backpointers for logical Unit position updates, then request focusActiveUnit; invoke Unit.aiUsePsychicsAgainst:opponentWeapon:withWeapon: with the corrected native ABI arguments (report +0x18 in r3 as opponentWeapon; report +0x08 on the stack as withWeapon); load but do not message showAttackPanelForAIAttack; store opponentUnit and opponentWeapon=-1; finally request maybeDoBattle.

If there is no selected opponent, the branch executes the reconstructed Map.moveAsMovePattern: selector/router then maybeDoBattle; its nil-opponent arm synchronously signals turnFinishedCondition. Real rendering, animation/audio and blocking waits remain external. The new targetless deterministic replay covers the no-opponent path and complete finishTurn presentation.


## 2026-12-07 progress — Unit.aiUseFullForce / PP5 probability

Added tools/ai_full_force.py from ARMv7 IMP Unit.aiUseFullForce (0x293c1 / Thumb 0x293c0) and Pilot.willPowerLevel (0xb535 / Thumb 0xb534). The method first requires Pilot.canUsePP:5, then reads ppLevel:5, willPowerLevel and Unit.attackType. The exact probability gate is arc4random() % 10 < ppLevel[5] * willPowerLevel * attackType + 1; success calls the existing activate_pilot_pp(..., 5) implementation. The willPowerLevel getter returns 2 above 119 Will, 1 above 89 Will, and otherwise returns 0/1 according to whether current Will is at or below baseWillPower - 10 (baseWillPower is PilotInfo.initialWillPower).

HeadlessScenarioRuntime.execute_non_player_turn_post_pp_action(...) now runs this PP5 decision when the selected-opponent branch reaches aiUseFullForce. The random word from native arc4random is an explicit optional input; when absent the headless report records eligibility and threshold but does not invent a roll or activate PP. Six tests cover native Will thresholds, modulo-10 arithmetic and strict comparison, PP5 activation, canUsePP rejection, missing random injection and the post-PP runtime handoff.


## 2026-12-07 ARMv7 recheck — correct post-PP caller effects

Historical note superseded by the ARMv7 reread below: the `runNonPlayerTurn` call site at Thumb `0x1df34` passes expectation `+0x18` (opponent counter weapon) in `r3` as `opponentWeapon`, and expectation `+0x08` (active Unit weapon) on the stack as `withWeapon`. The selected active weapon is used by Aim/Strengthen and the opponent weapon by Elude/Fortify.

Corrected the post-PP handoff elsewhere: Map.hideFocus is requested before Map.moveUnit:toCell:; showAttackPanelForAIAttack is only loaded as a selector in runNonPlayerTurn and is not messaged there, so the false direct panel event is removed. maybeDoBattle's immediate effects are now represented: endUserTurn first; with an opponent, didAttack=NO, removeFlag:@"sys_battledisagreed", then performSelectorInBackground:withObject:processProvoking; with no opponent, signalTurnFinished synchronously. The background provoking / main-thread finishedProvoking / eventual enterBattle or signalTurnFinished path remains asynchronous and is not simulated.


## 2026-12-07 progress — native Map.moveAsMovePattern: target selection

Added the first half of Map.moveAsMovePattern: (ARMv7 IMP 0xabed). The headless helper mirrors preparePathFindingForUnit: buffer reset, Unit.aiMobility (zero for pattern 5, otherwise Unit.mobility), the +0x2710 movement budget, and Unit.movementType. This first map is built without occupancy penalty; Map.placeAllUnits is a later routing phase.

The MovePattern switch now has a pure target-selection leaf for patterns 0–4: pattern 0 scans Map.unitList enemies and retains the first nearest Manhattan target; pattern 1 chooses the enemy cell with greatest remaining cellMobility; pattern 2 uses targetUnit.cellPosition; pattern 3 uses targetPos; pattern 4 scans targetRegion in X-major/Y-minor order for the highest remaining cellMobility. Strict comparisons preserve native first-tie behavior. Pattern 5 selects no target. The post-PP report can include this target selection when its original .fd field grid is supplied or can be loaded from map_directory.

Historical first-phase checkpoint; superseded by the completed second-phase implementation recorded below. The active runtime now performs occupancy placement, FIFO approach selection, landing-cell resolution and logical movement-path application.


## 2026-12-07 completion — native psychic PP decision chain

The native runNonPlayerTurn call site at Thumb 0x1df34 passes expectation +0x18 (opponent counter-weapon slot) in r3 as opponentWeapon, and expectation +0x08 (active Unit weapon slot) on the stack as withWeapon. This supersedes the earlier reversed argument mapping in the first post-PP checkpoint above. The runtime now runs Veto PP4 → Aim PP0 (isFirst=YES) → Strengthen PP2 → conditional Elude/Fortify PP1/PP3 in selector order.

The Elude/Fortify leaf (Unit.aiUseEludeAndFortifyAgainstUnit:opponentWeapon:, IMP 0x280e5 / Thumb 0x280e4) calculates the incoming attack using the opponent weapon slot, probes and cancels PP1 and PP3, then applies the native Doom / lethal / nonlethal attackType rules. Focused tests cover Doom's dual activation, no-learned-PP early return, strict type-3 currentHP boundary, type-2 PP1/PP3 learned-level tiebreak and type-1 maxHP/currentHP thresholds.

The selected-opponent call gate now invokes the already reconstructed `attack_expectation_with_weapon(..., is_counter=False)` leaf with the active Unit's chosen weapon. Its report preserves the native binary64 score, lethal classification, accuracy multiplier and nested raw AttackCalculation; the caller uses the raw hit field for the attackType-specific low-hit thresholds (type 3 <=39, type 2 <=69, type 1 <=89), not the doubled lethal expectation hit value. The report is retained on the post-PP action result and included in the scene event. This connects the pre-existing IMP `0x28885` scorer to the caller; it does not claim that the full `runNonPlayerTurn` callback is complete. Original attack-panel rendering, animation/audio and worker/main-thread scheduling remain external; showAttackPanelForAIAttack is loaded but not messaged at this call site.

Validation on branch commit eff29917f94a99d648064606d9173cd7c7de3d24: push run #47772100052 (https://github.com/metastigma-translations/Eustrath/actions/runs/47772100052) and PR check #47772105342 (https://github.com/metastigma-translations/Eustrath/actions/runs/47772105342/job/146470734502) both succeeded with 680 tests and python -m compileall -q tools tests. Weighted project progress remains 36.3% overall / Stage 2 61.3%.

## 2026-12-07 — callable runNonPlayerTurn composer through maybeDoBattle

Completed the one-call headless composition of the recovered `GameStage.runNonPlayerTurn` decision path. `execute_non_player_turn_area_then_defensive_pp_fallback(...)` now carries a run from its verified PP activation prelude through the repair branch, generic area branch, native `Map.battleExpectation:` / PP9-10-12 fallback, selected-target movement or `Map.moveAsMovePattern:` route, PP5, Veto/Aim/Strengthen/Elude-Fortify, and the immediate `maybeDoBattle` branch.

An end-to-end regression test checks the selected-opponent/no-movement path, the native Map scorer handoff, PP report continuity, all psychic leaf invocations, state updates and ordered scene events through `removeFlag:@"sys_battledisagreed"` and the background-selector request for `processProvoking`. The existing targetless tests separately cover `Map.moveAsMovePattern:` and the nil-opponent synchronous `signalTurnFinished` path.

Boundary at this checkpoint: the composer itself is deterministic headless state/decision replay and does not invoke the original Objective-C callback in the app. A later integration test now explicitly steps the separate `processProvoking` / `finishedProvoking` entry points after `maybeDoBattle`, then executes the ordinary Battle and finishTurn callbacks through final user-touch presentation; those calls still do not create real worker/main threads, render battle/field UI, play animation/audio or block on native waits. Native random calls are supplied as deterministic inputs and the original `.fd` grid is passed or resolved from `map_directory`.

GitHub Actions push run [#47773255042](https://github.com/metastigma-translations/Eustrath/actions/runs/47773255042) passed **681 tests** and `python -m compileall -q tools tests` on HEAD `51685db4c5642cf60f72cc98137cb106ff10a4b9`. Weighted project progress remains 36.3% overall / Stage 2 61.3%; the one-call composition test is not treated as mission-level completion.

## 2026-12-07 — NPC turn continues through Battle and finishTurn

Extended the integrated headless replay from the completed `runNonPlayerTurn` composer to the complete ordinary selected-opponent battle/turn-finalization sequence. The test calls the `playATurn` prefix, AI composer, `process_provoking`, `continue_after_finished_provoking`, primary `Battle.showBattleScene`, `finish_battle_scene`, `finish_turn_before_user_touch`, user-touch signal and `finish_turn_presentation`.

The fixture uses an injected native Map-expectation report to select its opponent, while the subsequent ordinary AttackResult, resource consumption, Battle callback, finishBattle experience/PP path, action-gauge accounting, result presentation and event flush run through the existing implementations. It verifies native ordering through the final music-stop/event-flush boundary.

This is a single deterministic battle lifecycle replay, not a complete early-mission replay and not real OS thread execution. `processProvoking` and `finishedProvoking` are explicit sequential callback steps in headless mode. The test does not render the battle scene or simulate visual timing/audio/blocking waits. The full mission-level exit condition remains open.

GitHub Actions push run [#47777843891](https://github.com/metastigma-translations/Eustrath/actions/runs/47777843891) passed **681 tests** and `python -m compileall -q tools tests` on commit `92bd9e0d5a55ab5d74d419a5c4d656cdd114d618`. Weighted progress remains 36.3% overall / Stage 2 61.3%.


### 2026-12-07 checkpoint — Stage01 source-data mobility check

- The opening setup remains covered by the existing Stage01 Unit/Pilot resolution test.
- Added an opt-in integration test driven by the external recovery bundle: execute the real Stage01 opening section, parse its original 30×30 field grid, and calculate native mobility maps for all eight starting Map.unitList entries.
- Source scripts and maps stay outside Git. Public CI skips the opt-in integration when `EUSTRATH_RECOVERY_BUNDLE` is not configured; do not treat that skip as a successful run against the original data.
- Scope remains limited to startup state and terrain mobility. Full Stage01 event progression, all AI turns, and win/lose completion remain outstanding. Weighted progress is unchanged.


### 2026-12-07 checkpoint — Stage01 event-trigger source integration

- Corrected `checkGameOver` to enumerate native `destroyedUnits` rather than `liveUnits`, with original ARMv7 offsets (+0x48 and +0x44 respectively). Corrected native Pilot startup faction to 1 until `#join` promotes the Pilot to faction 0.
- The opt-in original Stage01 integration now checks the first actual destroyed-enemy event dispatch to section 2 and the actual timeelapsed event dispatch to section 7 on the original script and field map.
- The full mission is still not replayed; victory/defeat, all event branches and full AI execution remain open. No weighted-progress change is claimed (36.3% overall / Stage 2 61.3%).


### 2026-12-07 checkpoint — always-on Stage01 event dispatch regression

- Added `test_stage01_destroyed_enemy_and_timer_events_dispatch_real_section_targets`: public CI now exercises the destroyed-enemy → section 2 `if/elseif` branch and timeelapsed → section 7 dispatch using a compact fixture.
- The separate opt-in test loads the real Stage01 script and `.fd` map and verifies the original start roster, native mobility maps, actual event registrations and both source event targets. It remains skipped by GitHub Actions without access to the private Library bundle.
- Paired CI [#47784754460](https://github.com/metastigma-translations/Eustrath/actions/runs/47784754460) / [#47784764576](https://github.com/metastigma-translations/Eustrath/actions/runs/47784764576) passed **684 tests** (one opt-in skip) and compileall. This does not constitute a complete early-mission replay or a weighted-progress increase.


### 2026-12-07 checkpoint — focused default tap state

- `FocusedMapUiController.beginUserTurn` selects `FocusedMapUiStateDefault` for a known focused controller. Its `tappedCell:` forwards to the current state; `FocusedMapUiStateDefault.tappedCell:withController:` sends `showDefaultMenu` then `updateBasicInfoPanels`.
- Added a separately gated headless trace requiring the concrete controller and current-state classes to be supplied. The OpenMap UI path is not inferred or run. The two UI methods remain requests; menu internals, input CGPoint resolution and player commands remain outstanding.
- Local full suite with original Stage01 source root: 699 tests passed, zero skipped; compileall passed. Weighted project completion remains 36.3% overall / Stage 2 61.3%; the 27% Combat/AI/full-turn sub-estimate is unchanged.


### 2026-12-07 checkpoint — Focused map tap Unit selection

- Resolved `FieldMapScreen.focusCell` from `GameStage.activeUnit.cellPosition` through the repeated native focus callback.
- Followed `FocusedMapUiStateDefault.tappedCell:withController:` into `showDefaultMenu`, `MapUiController.selectFocusedUnit`, `FieldMapScreen.focusedUnit` and `Map.unitAtCell:`. First matching Unit in `Map.unitList` order determines the branch.
- Active Unit (or nil) selects activeUnit, requests sound 0x21, and enters `FocusedMapUiStateUnitMenu`, whose begin callback requests action-area, basic Unit menu and menu update. A different first occupant enters `FocusedMapUiStateUnitInfo` and requests action-area, field-menu disable and cancel-button setup.
- The map tap handler for UnitMenu is empty; button callbacks and actual player actions remain separate. OpenMap path and menu rendering are not implemented.
- Local full suite with original Stage01 source root: 702 passed, zero skipped; compileall passed. Weighted progress remains 36.3% overall / Stage 2 61.3%; Combat/AI/full-turn remains 27%.


## 2026-12-07 checkpoint — native player button callbacks inspected

- Recovered Thumb bodies for `FocusedMapUiController.commandMove` (`0x47410`), `commandAttack` (`0x462e4`), `commandRepair` (`0x46208`), `commandUseAbility` (`0x46274`), `commandAreaAttack:` (`0x460e4`), and `MapUiController.useAbility:` (`0x453c0`).
- Confirmed the semantic split: move performs a reachability gate and logical map movement; attack selects `opponentUnit` and opens the attack panel but does not execute Battle; repair executes `repairUnit:` and signals the turn; opening the ability panel is distinct from the later `activatePP:` callback; area attack first enters an aim state and only the selected/confirmed branch calls `GameStage.areaAttack`.
- Both focused aim states have empty `tappedCell:withController:` methods. The generic AI nil-target area-aim routine is not evidence for the player's selected `effectView.massAttackArea` path.
- Evidence and the recommended adapter order are in [PLAYER_ACTION_COMMANDS.md](PLAYER_ACTION_COMMANDS.md). Added `tools/player_action_callbacks.py` for reachable/unreachable movement, repair plus turn-finished signaling, opponent selection/attack-panel request, separate ability-panel and selected-PP callbacks, and the first press into the two area-aim states. Six focused tests cover these boundaries; attack-panel confirmation and selected-area confirmation remain incomplete. The weighted progress estimate stays unchanged.


## 2026-12-07 checkpoint — ordinary focused player attack connected

- Recovered the manual `BattleSetupController` continuation: `beginWithStage:attacker:`, `selectWeapons`, `selectWeapon:`, `commandEngage`, `updateAiPsychic`, `engageBattle`, and `finishBattleSetup`. The default primary and counter weapon indexes use the existing native `native_weapon_for_attack` chooser and are stored back on GameStage.
- Connected the counter-psychic sequence in native order: cancel all temporary PP flags; Veto; Elude/Fortify against the opponent's selected counter weapon; then Aim/Strengthen with the selected ally weapon when it is nonnegative. `battlePPActive` checks indexes 0..4; active temporary PP causes the native sound/status/interaction requests and a one-second delay before `engageBattle`.
- Added separate delayed adapters for `engageBattle` (finish the battle-setup UI, schedule `maybeDoBattle` after 0.2s) and `maybeDoBattle` (end user turn; clear didAttack; remove `sys_battledisagreed`; request asynchronous `processProvoking`).
- A new end-to-end regression now starts with the focused `commandAttack` handoff and advances through the BattleSetup adapters, explicitly steps `process_provoking` / `finished_provoking`, builds the ordinary Battle scene result/resources, then runs `finish_battle_scene` and verifies the turn-finished signal. Weapon selection is deterministic/injected in this focused integration fixture; native chooser and availability leaves retain separate tests.
- The Elude/Fortify helper now respects the native early return before requiring a counter weapon when neither PP1 nor PP3 is learned. A negative counter weapon still fails closed when the selector has learned PP to evaluate.
- Selected area-attack confirmation, Arch Thunder focus transfer, the remaining NPC combat policies and mission replay remain outstanding. The weighted score was subsequently re-evaluated to **36.8% overall / Stage 2 62.6%** after the ordinary player attack path was integrated; see `docs/PROJECT_STATUS.md` for the fixed-weight arithmetic.

## 2026-12-07 — weighted progress re-scored after player attack integration

At the player-attack checkpoint, the Stage 2 functional work-area scores were **100%, 90%, 96%, 81%, 31%, 0%** with fixed weights **10%, 15%, 20%, 15%, 25%, 15%**. The resulting Stage 2 completion was **62.6%** and overall completion **36.84%**. The later 2026-12-07 direct player finish-turn checkpoint below supersedes that snapshot.

The increases are tied to integrated behavior, not test volume: Unit/Pilot transitions +1 point for player repair / selected PP execution; map/mobility +1 point for player move reachability and logical route application; Combat/AI/full-turn +4 points for the ordinary player attack from focused command through BattleSetup, psychic temporary PP, delayed GameStage handoffs, Battle result/resource handling and battle-scene finish signaling. The deterministic end-to-end regression reaches `finish_battle_scene`; at that checkpoint it did not yet include the separate direct UnitMenu finish-turn button handoff or a full mission. The complete early-mission integration work area remains 0%.

At this earlier player-attack checkpoint, the remaining blockers were selected `effectView.massAttackArea` confirmation, Arch Thunder player focus/confirmation and the later player result presentation. The selected generic MassAttack, player finishTurn and Arch Thunder ID0 paths were connected in the later checkpoints below; OpenMap/menu internals and actual app-process/thread/UI integration remain open. Latest CI at the time of this re-score: [#47804988712](https://github.com/metastigma-translations/Eustrath/actions/runs/47804988712), **715 tests passed, 1 expected external-archive skip**, plus Python compileall.


### 2026-12-07 checkpoint — direct UnitMenu finish-turn callback

- Verified `FocusedMapUiController.commandFinishTurn` at Thumb `0x46088`: play sound `0x16`, call `FieldMapScreen.endUserTurn`, then `GameStage.signalTurnFinished`.
- Added `execute_focused_command_finish_turn(...)` and two regressions for the native selector order and duplicate-signal rejection.
- At this checkpoint the direct callback was implemented as a signal-only adapter; its subsequent `GameStage.finishTurn` accounting/touch/result-presentation continuation was not yet composed. The later end-to-end checkpoint below closes that handoff for the move-only/no-combat branch. The historical score at this checkpoint remained 36.8% overall / Stage 2 62.6%.
- CI: push run [#47808275586](https://github.com/metastigma-translations/Eustrath/actions/runs/47808275586) succeeded.


### 2026-12-07 checkpoint — focused player PP11 Heal

- Recovered and connected `FocusedMapUiController.commandHeal` → `GameStage.healUnit:` as a separate player callback from ordinary `commandRepair`.
- The adapter reads the active Pilot's PP11 level and computes the proportional restore from the target's full native `Unit.maxHP`, including pilot-level and equipment bonuses. It spends PP11 using `Pilot.activatePP:11`, which charges the native Will cost but does not set a PP flag.
- PP/Will activation is preflighted against a copy of the runtime before changing target HP. A regression verifies failed Will validation leaves HP and scene events unchanged.
- On the map, the adapter records the native Map effect `40` and HP animation requests; it then refreshes target status and records the Heal-button/focus/interaction/UnitMenu return path. Real waits, animations and UI rendering remain unimplemented.
- CI push run [#47810228503](https://github.com/metastigma-translations/Eustrath/actions/runs/47810228503) passed 719 tests with one expected external-archive skip and Python compileall. No weighted-score increase is claimed (36.8% overall / Stage 2 62.6%).


### 2026-12-07 checkpoint — direct player finish-turn end-to-end composition

- Connected the `commandFinishTurn` direct UnitMenu callback to the already reconstructed `GameStage.finishTurn` continuation in one regression. The test begins with sound `0x16`, `endUserTurn` and `signalTurnFinished`; it then executes combat-branch selection, active-Unit action-gauge accounting, `userTouchCondition` preparation, turn-results display/wait, an explicit user-touch signal, result-panel hide, battle-music stop request and final scene-event flush.
- The end-to-end fixture covers a deterministic move-only/no-combat player handoff. It does not claim the selected area attack, Arch Thunder focus transfer, every attack branch, real UI/OS threads, or a full mission are complete.
- CI push run [#47810904489](https://github.com/metastigma-translations/Eustrath/actions/runs/47810904489) passed **720 tests** with one expected external-archive skip plus `python -m compileall -q tools tests`.
- This adds one point to the Combat/AI/full-turn functional area (31% → 32%). Stage 2 is now **62.85%** (rounded 62.9%); project progress is **36.94%** (reported 36.9%, 37% rounded). The complete early-mission integration work area remains 0%.


### 2026-12-07 checkpoint — selected player MassAttack IDs 1–6

- Added a view-owned AttackAreaState for MapEffectView.massAttackArea.attackArea, kept distinct from GameStage.attackArea and Arch Thunder's screen-owned `FieldMapScreen.focusCell`.
- prepare_focused_mass_attack_aim_mode(...) traces setMassAttackAimMode; update_focused_mass_attack_aim(...) traces the MassAttackAim focus-change/update callback and recreates the shape using current MapUiController.focusCell.
- execute_focused_command_area_attack(...) now connects the selected button to GameStage.setAttackArea: → endUserTurn → areaAttack. The player result producer consumes the selected AttackArea, scans liveUnits in order, excludes the attacker, has no AI candidate scan/gain calculation or AI-only >3-live-unit gate, queues the per-target 0x30-byte results, then the native caller consumes weapon resources once, sets didAttack, clears attackArea and signals turn finish.
- A dedicated end-to-end regression covers three BigBang targets and the post-signal finishAreaAttack result consumer. Commit preflights the detached state and copies the result back in place to preserve external Unit/Pilot/GameStage object identity.
- The established non-player generic area attack branch remains on the AI nil-target selection. This is deliberately separate from player-selected effectView.massAttackArea.
- Arch Thunder ID0 is now connected as a separate selected-button path: `GameStage.fieldScreen.focusCell` is read by `archThunderAttack`, with no invented `GameStage.focusCell` transfer. Hecatomb ID7 remains unsupported because the native area factory returns nil.
- CI [#47814824917](https://github.com/metastigma-translations/Eustrath/actions/runs/47814824917) passed **728 tests** with one expected external-archive skip and Python compileall. Combat/AI/full-turn rises 32% → 33%; Stage 2 is **63.10%**, overall **37.04% → 37.0%**. Complete early-mission integration remains 0%.


### 2026-12-07 checkpoint — full player MassAttack turn-presentation integration

- Extended the selected-player MassAttack regression beyond finishAreaAttack: the same runtime now continues through finish_turn_before_user_touch, verifies turn-results display and userTouchCondition preparation, explicitly signals the external user touch, then runs finish_turn_presentation through result-panel hide and final scene-event flush.
- The full fixture begins with active Unit movement/attack/repair flags explicitly known, uses the selected player BigBang ID4 AttackArea and three ordered targets, and verifies resource handoff, target result cleanup and final presentation state.
- CI [#47815645365](https://github.com/metastigma-translations/Eustrath/actions/runs/47815645365) passed **728 tests** with one expected external-archive skip and Python compileall.
- At this generic MassAttack checkpoint, the IDs1–6 turn-presentation branch was closed. Arch Thunder ID0 was connected in the subsequent checkpoint below; neither branch establishes a complete playable mission or real rendered UI/thread behavior.

### 2026-12-07 checkpoint — player Arch Thunder ID0 focus and confirmation

- Corrected the focus ownership model against the original ARMv7 Mach-O: `GameStage` retains its `FieldMapScreen` at ivar `+0xa8`; there is no `GameStage.focusCell` ivar/setter. `GameStage.archThunderAttack` reads `fieldScreen.focusCell` and copies it into the class-global `Unit.archThunderAimPoint`.
- Added ArchThunderAim mode preparation and focus-update adapters. The native overlay draws the normal `archThunderAimRange` ring and the separate `archThunderAttackRange` area. `MapEffectView.canAimCell:` delegates to `Map.isValidCell:` (map bounds); a focus outside the ring remains valid as long as it is inside the map.
- Connected selected `commandAreaAttack:` ID0 separately from MassAttack IDs1–6: omit the view-owned `MassAttackArea`, pass nil to `GameStage.setAttackArea:`, then `endUserTurn` / `areaAttack`. The producer reads the current screen-owned focus, queues the per-target 0x30-byte results, and the caller consumes `Unit.usedWeapon:` once before turn flags/signaling.
- Added an end-to-end ID0 regression through `finishAreaAttack`, active-Unit finish-turn accounting, turn-results wait, external user-touch signal and final screen/event flush. The test also distinguishes map-boundary validity from the visual AimRange ring.
- CI push run [#47819644293](https://github.com/metastigma-translations/Eustrath/actions/runs/47819644293) passed **729 tests** with one expected external-archive skip and `python -m compileall -q tools tests`.
- Combat/AI/full-turn rises 34% → 35%; Stage 2 is **63.60%**, project progress is **37.24%** (reported **37.2%**, **37%** rounded). The complete early-mission integration work area remains 0%; rendered UI, real worker/main-thread scheduling, remaining NPC policies and broad victory/defeat rules remain open.


### 2026-12-07 checkpoint — deterministic replay infrastructure and Stage01 event slice

- Added `tools/deterministic_replay.py` with schema `eustrath-headless-replay/v1`. Each JSONL log has a header with initial/final RuntimeState SHA-256 digests and callback-step records containing explicit inputs, pre/post state digests, callback result, new `scene_events` and any exception details.
- Canonicalization preserves native list/tuple order, sorts mappings and sets, uses `float.hex()` for exact stored floating-point values, and rejects unsupported objects instead of hashing unstable `repr()` output. The recorder does not own file I/O, RNG, OS threads, UI or blocking waits.
- Added `tests/test_deterministic_replay.py`: two independently constructed runs of a compact Stage01-shaped fixture (destroyed Scout-1 → section 2; fixed 100-tick timeelapsed → section 7) must produce byte-identical JSONL and identical final state hashes. This fixture is synthetic and separate from the opt-in original encrypted `.isn` source-data test. Tests also cover map/set key ordering, order-sensitive native lists and failure recording/rethrow.
- Added `docs/DETERMINISTIC_REPLAY.md` with the format, code usage and current boundaries.
- CI code/test run [#47823888473](https://github.com/metastigma-translations/Eustrath/actions/runs/47823888473) passed **733 tests**, one expected external-archive skip and Python compileall. Documentation changes are separate from that tested code/test commit.
- This closes the initial replay-framework task only. Replay baselines for combat/area/NPC slices and complete early-mission win/loss remain open. No weighted score change: **37.2% overall / Stage 2 63.60%**; early-mission integration remains 0%.


### 2026-12-07 checkpoint — NPC area-attack deterministic replay

- Extended `tests/test_deterministic_replay.py` with a fixed in-memory NPC combat fixture that runs the existing `execute_non_player_turn_area_attack_branch` callback: Legnus / Tiana attacks the ordered targets Inishiard, PyroKnight and HydroKnight.
- The recorder captures explicit live-unit order, field-grid dimensions/hash, terrain costs and per-target roll pairs. Two independently constructed runtimes must produce byte-identical JSONL and identical final RuntimeState hashes.
- Assertions verify the native target order, emitted attack results, one-time weapon resource consumption, `did_attack` and turn-finished signaling.
- This is a deterministic replay of one existing NPC combat branch, not the complete `runNonPlayerTurn` policy, original encrypted Stage01 execution or a full mission replay. Later NPC action/defence policy remains open.
- CI push run [#47825327174](https://github.com/metastigma-translations/Eustrath/actions/runs/47825327174) passed **734 tests**, one expected external-archive skip and `python -m compileall -q tools tests`.
- No weighted progress change: **37.2% overall / Stage 2 63.60%**; complete early-mission integration remains 0%.


### 2026-12-07 checkpoint — NPC single-target Battle lifecycle replay

- Added an eight-step deterministic replay for the existing selected-target NPC ordinary-weapon continuation: active-turn preparation → `runNonPlayerTurn` branches through `maybeDoBattle` → `processProvoking` → `finishedProvoking` / `enterBattle` → primary Battle result/resource handoff → `finishTurn` → explicit user-touch callback → final turn presentation.
- Fixture: Legnus / Tiana attacks Inishiard with ordinary weapon slot 0. A fixed `NativeMapBattleExpectationReport` is supplied as the selected target/weapon input, so this verifies downstream callback composition, not native candidate-map ranking. Counter-weapon and reverse-attack paths are not covered by this fixture.
- Two independently initialized runs must produce byte-identical JSONL and identical complete RuntimeState hashes. The final state is checked for applied target HP result, turn-finished signaling, turn-results state and completed presentation.
- The fixture uses synthetic in-memory state, not the original encrypted `Stage01.isn`. Real Objective-C thread scheduling, rendered UI, blocking waits and physical user input remain external callback boundaries.
- CI [#47826818310](https://github.com/metastigma-translations/Eustrath/actions/runs/47826818310) passed **735 tests**, one expected external-archive skip and `python -m compileall -q tools tests`.
- No weighted score change: **37.2% overall / Stage 2 63.60%**; full early-mission replay remains open.


### 2026-12-07 checkpoint — NPC defensive PP and reverse counter replay

- Added `run_npc_defensive_pp_replay()`: a fixed selected-target NPC case uses incoming weapon slot 0 to reach the real Elude/Fortify policy, follows the attackType 1 baseline-nonlethal gate, selects PP3 and records temporary PP activation. The calculation records and map expectation are injected inputs. The replay checks that `GameStage.opponentWeapon` remains `-1` in the NPC `runNonPlayerTurn` continuation, even though its selected expectation carries incoming weapon slot 0 for defensive evaluation.
- Added `run_npc_reverse_counter_replay()`: ordinary `Battle.showBattleScene` with an NPC defender and explicit counter slot 0; verifies primary then reverse result creation, primary and defender `Unit.usedWeapon:` resource consumption, the `opponentCountered` predicate and application of the reverse result at `battleSceneFinished`. The fixed counter hit deals zero HP damage, so the assertion is on the result/application path, not an invented HP reduction.
- These are separate mechanics: defensive PP in an NPC AI turn does not imply the NPC selected a counter weapon for `maybeDoBattle`. The reverse-counter fixture is ordinary Battle with a supplied counter slot; it does not implement native counter-slot selection policy.
- Both fixtures are synthetic and do not load original encrypted `Stage01.isn` or complete early-mission replay.
- CI [#47828315519](https://github.com/metastigma-translations/Eustrath/actions/runs/47828315519) passed **737 tests**, one expected external-archive skip and `python -m compileall -q tools tests`.
- No weighted score change: **37.2% overall / Stage 2 63.60%**; full early-mission integration remains 0%.


### 2026-12-07 checkpoint — native BattleSetup counter selection replay

- Strengthened `run_npc_reverse_counter_replay()` to execute `prepare_focused_player_battle_setup()` instead of assigning the counter slot manually. This invokes the existing `native_weapon_for_attack()` selector for both sides; the defender/NPC uses `moved=False, is_counter=True`.
- The selected index is recorded and carried through `enter_battle()` into `Battle.counterWeapon`; a regression assertion checks this handoff. The next steps create primary and reverse Battle results, consume both Units' weapon resources and apply the result pair at `battleSceneFinished`.
- The native selector implementation itself was already present: ascending weapon-slot scan, `isWeaponAvailable` gate, area-weapon exclusion, normal damage/hit/energy comparison and good/excellent accuracy tie-breaking. This update adds deterministic end-to-end replay coverage, not another selector implementation.
- Distinction retained: NPC `runNonPlayerTurn` still writes `GameStage.opponentWeapon=-1` after its own target/defensive-PP selection. The new selector replay is the player BattleSetup context against an NPC defender; it does not rewrite the NPC AI callback.
- CI push [#47828974980](https://github.com/metastigma-translations/Eustrath/actions/runs/47828974980) and PR validation [#47828984550](https://github.com/metastigma-translations/Eustrath/actions/runs/47828984550) passed **737 tests**, one expected external-archive skip and `python -m compileall -q tools tests`.
- No weighted score change: **37.2% overall / Stage 2 63.60%**; full early-mission replay remains open.


### 2026-12-07 checkpoint — native NPC Map expectation in full replay

- Replaced the fixed/injected `NativeMapBattleExpectationReport` in `run_npc_single_target_battle_replay()` with the actual `evaluate_native_map_battle_expectation()` scorer called by the default `runNonPlayerTurn` headless composition.
- The synthetic fixture now exercises mobility/occupancy map creation, reachable-cell traversal, live enemy ordering, ordinary weapon selection for both sides, attackType-dependent attacker/counter expectation combination and strict best-cell/target retention.
- Replay assertions cover a non-empty candidate sweep, selected Inishiard opponent, valid own weapon slot, canonical map-score float representation, selected cell structure and the final handoff into the ordinary Battle / finishTurn chain.
- Important distinction: the selected enemy's incoming counter weapon is used to score defensive risk. Native NPC `runNonPlayerTurn` still writes `GameStage.opponentWeapon=-1` before `maybeDoBattle`; it does not initiate a reverse attack from that estimate.
- This supersedes the previous injected-map-report version of the single-target replay. It remains a synthetic in-memory Stage01-shaped fixture and does not load the original encrypted `Stage01.isn` or complete a full mission.
- CI [#47829631257](https://github.com/metastigma-translations/Eustrath/actions/runs/47829631257) passed **737 tests**, one expected external-archive skip and `python -m compileall -q tools tests`.
- No weighted score change: **37.2% overall / Stage 2 63.60%**; full early-mission replay remains open.


### 2026-12-07 checkpoint — native target eligibility / no-Battle-target MovePattern fallback

- Corrected `Map.battleExpectationOfUnit:atPosition:moved:` candidate eligibility from ARMv7 Thumb 0x9e28 -> 0x9e9e: if the active Unit's own `weaponForAttackAgainst:hasMoved:isCounter:` returns a negative weapon index, skip the enemy candidate. An enemy counter weapon is calculated first for defensive-risk scoring but cannot make that candidate valid by itself.
- Added no-weapon and counter-only regressions to `tests/test_ai_expectation.py`; the previous assertion that retained an enemy with no own attack is removed.
- Added the deterministic five-step `run_npc_targetless_move_pattern_replay()`: native Map scoring returns no opponent; MovePattern 4 selects a target region and routes to the best approach cell; the nil-opponent `maybeDoBattle` arm signals `turnFinishedCondition`; turn accounting, explicit user-touch and final presentation complete.
- The synthetic route has no attackable Battle opponent; MovePattern 4 still selects its configured targetRegion and the approach router chooses the actor's existing cell, so no `Map.moveUnit:toCell:` call or movement is fabricated. A separate local check on the recovery-bundle decoded Stage01 script plus original Stage01.fd produced the same no-Battle-target branch for PyroKnight; it did not read encrypted Stage01.isn directly or complete the mission.
- CI push [#47833312781](https://github.com/metastigma-translations/Eustrath/actions/runs/47833312781) and PR validation [#47833323918](https://github.com/metastigma-translations/Eustrath/actions/runs/47833323918) passed **739 tests**, one expected external-archive skip, and `python -m compileall -q tools tests`.
- No weighted progress change: **37.2% overall / Stage 2 63.60%**; full early-mission win/lose replay remains a Stage 2 exit condition.


### 2026-12-07 checkpoint — scheduler-driven timer events

- Connected `HeadlessScenarioRuntime.find_next_active_unit()` to the native post-Unit-update `GameStage.timeElapsed` call: pass calculated `timeTick` into `collect_timeelapsed_events`, then synchronously call `flush_scene_events(active_document)` for a queued match.
- Added a focused regression proving the scheduler-computed delta triggers a registered `$time(5)` event, dispatches its `go 2` target before returning, removes the one-shot registration, and leaves no pending scene event.
- Supplemental local validation on the recovery bundle's decoded Stage01 / original Stage01.fd ran 12 sequential turn cycles; all seven NPCs entered their configured MovePattern target-selection and approach-routing path after the native Map scorer found no attackable Battle target; movement targets were still selected, but the approach router retained each current cell. The Stage01 source-line-93 `$time(100)` event dispatched `go 7` on cycle 8 at `stageTime=109.8901`. Player turn completion was an external signal, no NPC movement/attack or mission outcome occurred, section 7 dialogue was not rendered, and encrypted `Stage01.isn` was not read directly.
- CI push [#47838813167](https://github.com/metastigma-translations/Eustrath/actions/runs/47838813167) and PR validation [#47838830614](https://github.com/metastigma-translations/Eustrath/actions/runs/47838830614) passed **746 tests**, one expected external-archive skip and `python -m compileall -q tools tests`.
- No overall weighted score change: **37.2% / Stage 2 63.60%**; full early-mission completion remains the Stage 2 exit condition.


### 2026-12-07 checkpoint — Stage01 opening MovePattern occupancy

- Confirmed from ARMv7 `Map.placeAllUnits` IMP 0xa00d that every `Map.unitList` cell is marked occupied in `unitPlaced`. The `Map.moveAsMovePattern:` FIFO begins at the actor origin and only enqueues reachable cardinal neighbours that are occupied; order is right/down/left/up. Empty neighbours are not traversed.
- Checked all seven starting NPCs on the recovery-bundle decoded Stage01 script plus original Stage01.fd. None has an occupied cardinal neighbour. Their movement targets are still selected (PyroKnight/Defender targetRegion point (7,25); Scout-1..4 and Swordsman nearest-enemy Huben at (11,22)), but each FIFO contains only its origin and therefore no native movement is requested.
- Extended the opt-in original encrypted Stage01.isn / original Stage01.fd integration test to assert this route result when the original archive root is available. Public CI still skips that external-data test because the archive is not present on its runner.
- No code-path change and no weighted progress increase: the result confirms the reconstructed native route already behaves correctly for Stage01's open starting formation.


### 2026-12-07 checkpoint — Stage01 all-enemies / Section 100 handoff

- [x] Reconstruct the native `ScriptInterpreter.goStageCommand` ->
  `GameStage.goStage:` state writes: a normal stage name sets
  `nextScenarioName`, an `Ending` prefix sets `endingName`, and an
  `end` prefix sets `isFinalStage = YES`. The stage runner that loads the
  selected next scenario / ending remains external.
- [x] Record `GameStage.addVisual:` / `GameStage.removeVisual` from
  `#addvis` / `#subvis` as ordered external presentation requests. No image
  resource is decoded or rendered.
- [x] Add a synthetic integration regression for
  `all-enemies isdestroyed -> go 100`, executing Section 100's
  `#board`, visual requests and Stage02 transition request.
- [x] Extend the opt-in encrypted-original Stage01 / original Stage01.fd test
  to drive the real Section 100 after setting the native post-kill
  collections for the remaining six enemies. This checks the five ingot
  rewards, Tiana boarding, Luke's `#move` to (4,25), visual add/remove
  requests, and `nextScenarioName = Stage02`.
- Boundary: the opt-in final-section test does not simulate battle/damage or
  prove the kills themselves; it begins at the post-kill collection state.
  Dialogue/visual playback and Stage02 loading remain external. This is not a
  complete Stage01 mission replay and does not increase weighted progress.


### 2026-12-07 checkpoint — NPC opponentUnit reset and original post-kill response

- [x] Restore the native entry write in GameStage.runNonPlayerTurn: ARMv7 IMP 0x1dc21 directly stores nil to opponentUnit (GameStage ivar offset 0x78) at 0x1dc46 before all repair/area/Map/PP decisions. The one-call headless composer performs the same reset before any early return and records the write in its replay trace.
- [x] Remove stale-Battle rejection from the processProvoking and enterBattle adapters. Native processProvoking does not inspect/clear GameStage.battle; native enterBattle allocates a new Battle and overwrites that property. Add a regression for the old-object/new-object transition.
- [x] Extend the opt-in original Stage01 combat test through the first post-Swordsman-kill NPC response. Defender takes the targetless MovePattern path, has no opponent after the entry reset, emits no new provoking request, and finishes its turn.
- Boundary: this verifies one post-kill NPC response only. Remaining enemy turns, further player decisions/combat, later Stage01 sections, and a verified mission win/loss are still open. No weighted progress increase is claimed for this state-consistency fix.


### 2026-12-07 checkpoint — next player Battle may replace retained GameStage.battle

- [x] Verify BattleSetupController.beginWithStage:attacker:, commandEngage, engageBattle and GameStage.maybeDoBattle against ARMv7: none checks GameStage.battle. Remove the corresponding headless non-nil-Battle guards from the player setup / engage / maybeDoBattle callbacks.
- [x] Add a regression that begins player BattleSetup with a previous BattleState still stored, keeps that object through processProvoking, and proves enterBattle replaces it with a fresh Battle for the current selected opponent.
- Boundary: this fixes stale-Battle lifetime state only. It adds no new weapon selection, damage formula or mission outcome and does not increase weighted progress.


### 2026-12-07 checkpoint — original Stage01 Section 4 and defeat handoff

- [x] Parse the full remainder of movepattern=specificunit NAME as one Unit name so original multiword names such as Huben Draknir are retained.
- [x] Add an opt-in original-data Section 4 test and an original-data defeat Battle test. The seeded PyroKnight-versus-Huben lethal result dispatches Section 4, sets Defender's specificUnit target, completes Battle.finishTurn and presentation, matches allied Luke in checkGameOver, and stops the scheduler with activeUnit=nil.
- Boundary: the loss test seeds the already-selected Battle and does not replay every preceding Stage01 player/NPC turn in one continuous session. A complete uninterrupted original-data mission replay through win/loss with regression coverage remains open. Weighted progress is unchanged.
