# ScriptInterpreter semantics — evidence-backed first pass

This document records command behavior that can be supported by both the decoded scenario files and retained Objective-C runtime metadata in the supplied ARMv7 executable. It is intentionally not a complete interpreter specification. The new semantic layer creates typed command records and validates observed argument shapes; it does not execute game rules.

## Evidence base

The first-pass scan uses all 57 decoded scenario files. The structural parser found 516 sections and 5,821 active directives. The semantic pass resolves all known command shapes without diagnostics. Full scenario text is kept outside Git.

The executable retains a `ScriptInterpreter` class with dedicated methods such as `setCommand`, `mountCommand`, `boardCommand`, `moveCommand`, `attackCommand`, `whenStatement`, and `ifStatement`. `GameStage`, `Unit`, and `Pilot` retain the runtime methods and fields summarized below. The class and method names are direct metadata; interpretation of individual arguments is separately qualified where needed.

## Command operations

| Script directive | ScriptInterpreter handler | Observed payload shape | Runtime method evidence |
|---|---|---|---|
| `#set` | `setCommand` | `$unit(...)` or `$pilot(...)`, followed by optional `$pos(...)`, `$attr(...)`, `$item(...)`, or other references | `Unit.setAttribute:value:withInterpreter:`; Unit also exposes `setEquippedItem:` and `setCellPosition:` |
| `#appear` | `appearCommand` | one `$unit(...)` or `$pilot(...)` | `GameStage.unitAppear` |
| `#disappear` | `disappearCommand` | one `$unit(...)` | `GameStage.unitDisappear` |
| `#mount` | `mountCommand` | `$unit(...) $pilot(...)` | `GameStage.mountPilot:onUnit:` |
| `#board` | `boardCommand` | `$unit(...) $pilot(...)` | `GameStage.boardPassenger:onUnit:` |
| `#dismount` | `dismountCommand` | one `$pilot(...)` | `GameStage.dismountPilot` |
| `#join` | `joinCommand` | one `$pilot(...)` | `GameStage.pilotJoin` |
| `#depart` | `departCommand` | one `$pilot(...)` | `GameStage.pilotDepart` |
| `#move` | `moveCommand` | `$unit(...) $pos(x y)` or `$unit(...) $unit(...)` | `GameStage.unit:moveToCell:`, `GameStage.unit:moveToUnit:` |
| `#attack` | `attackCommand` | `$unit(...) $unit(...) $weapon(n) $hit(n)` | `GameStage.unitAttack:opponent:weapon:damage:` |
| `#place` | `placeCommand` | two `$unit(...)` references | `GameStage.unit:placeNearUnit:` |
| `#save` | `saveFlagCommand` | one `$flag(...)` | `GameStage.addFlag:` |
| `#delete` | `deleteFlagCommand` | one `$flag(...)` | `GameStage.removeFlag:` |
| `#earn` | `earnCommand` | one or more `$item(...)` references | `GameStage.addItem:`, `GameStage.addItems:` |
| `#resurrect` | `resurrectCommand` | one `$unit(...)` | `GameStage.resurrectUnit:` |
| `#when` | `whenStatement` | event expression followed by `, go N` | `GameStage` event-collection methods |
| `#if` | `ifStatement` | reference-based predicate expression, optional `$attr(name=value)` qualifier | `GameStage.unitIsLive:`, `GameStage.pilotIsAlly:`, `GameStage.hasFlag:`, and verified Unit/Pilot attribute predicates |

The argument order in the scenario payload is preserved exactly. The Objective-C selectors are recorded as runtime evidence, not used to silently reorder arguments in the parser.

The native command body is now confirmed. `ScriptInterpreter.attackCommand` (`0x4c58`) calls `getNormalUnit` for the attacker, `getNoun` for the opponent, then reads the remaining noun references: noun type 9 is stored as the weapon object and noun type 10 as the damage object. It passes their values, in order, to `GameStage.unitAttack:opponent:weapon:damage:`. Thus the script spelling `$hit(n)` is passed to the selector's `damage:` parameter; it is not a Boolean hit flag. The 57 original encrypted `.isn` files were decrypted and scanned: 10 `#attack` directives were found, all with `$unit $unit $weapon $hit`; observed `$hit` values are `-1`, `0`, `1`, `10`, `3800`, and `7500`.


### Native `#attack` dispatch and damage argument

The ARMv7 call chain is now recovered:

1. `ScriptInterpreter.attackCommand` reads attacker, opponent, optional weapon and optional damage nouns as described above.
2. `GameStage.unitAttack:opponent:weapon:damage:` (`0x16cfc`) prepares the user-touch condition, checks that both Units are still members of `liveUnits`, dispatches `eventAttackBy:opponent:weapon:damage:` only when both are live, waits for user touch, then executes `finishEventAttack`.
3. `GameStage.eventAttackBy:opponent:weapon:damage:` (`0x1d554`) asks the attacker whether the selected weapon is an area weapon. For an ordinary weapon it calls `Map.moveUnitForEventAttackBy:opponent:weapon:`, builds the result with `Unit.attackResultWithWeapon:againstUnit:damage:`, consumes the weapon through `Unit.usedWeapon:`, creates an event Battle with `counterWeapon = -1`, and calls `Battle.showEventBattleSceneWithResult:`. For an area weapon it instead aims at the event target and calls `areaAttackByAI:isEvent:damage:` with `isEvent = YES`; that method enters `genericAreaAttackByUnit:weapon:isEvent:damage:`. This event-area route is distinct from the already reconstructed active-turn `GameStage.areaAttack` caller.
4. `Battle.showEventBattleSceneWithResult:` (`0x27de4`) marks the Battle as an event, stores the 0x30-byte AttackResult, saves player status and requests the battle animation. After the wait, `GameStage.finishEventAttack` (`0x1d4f0`) calls `crashUnit:` when the Battle result's destroyed byte is set, always checks `checkGameOver`, and clears the Battle.

The `damage:` object is handled by `Unit.attackResultWithWeapon:againstUnit:damage:` (`0x29104`):

- `nil` uses the ordinary calculated AttackResult path with `counterWeapon = -1`.
- A positive value calls the existing `adjustAttackResult:againstUnit:toDamage:` helper and replaces the result damage.
- `0` leaves the calculated result unchanged.
- `-1` is a native special case: when the calculated result is not already marked destroyed, the method computes a forced-damage value from `result.damage + result.hp + 200 + DLRollDice(100)` and passes it through the same positive-damage adjuster. This matches the comments in the original scripts describing `-1` as a destroy directive.
- Other negative values do not enter either adjustment branch in the recovered method; they retain the calculated result.

The positive-damage adjuster and the `damage:` argument branch table are now executable and tested in `tools/attack_result.py` as `apply_event_attack_damage_argument(...)`. Its six focused tests cover nil, zero, positive replacement, `-1` force-destroy, already-destroyed, and invalid/missing die-roll cases. The `-1` DLRollDice(100) value is injected for deterministic replay. The full command is still not executed by `execute_section()`. The remaining implementation must preserve the separate ordinary event-Battle and generic event-area paths, including the user-touch / `finishEventAttack` tail; wiring it directly to the ordinary non-event Battle path or to the active-turn `areaAttack` caller would be incorrect.

## Observed command frequencies and variants

| Directive | Count | Observed reference signature / notes |
|---|---:|---|
| `set` | 1,461 | 1,445 unit targets and 16 pilot targets; position/attribute/item modifiers vary |
| `appear` | 1,308 | 1,293 unit refs; 15 pilot refs |
| `mount` | 882 | unit + pilot |
| `board` | 2 | unit + pilot |
| `join` | 21 | pilot |
| `depart` | 4 | pilot |
| `dismount` | 4 | pilot |
| `disappear` | 48 | unit |
| `move` | 9 | 5 unit + position; 4 unit + unit |
| `attack` | 10 | unit + unit + weapon + hit |
| `earn` | 45 | one or more item refs; includes names with apostrophes |
| `save` / `delete` | 71 / 12 | flag |
| `wait` | 13 | time |
| `messagebox` | 33 | region |
| `fieldexplode` | 1 | position |

The command lexer preserves the original `$attr(name=value)` token and its raw value. The semantic layer splits the name from the raw value, then applies only attributes whose native setter branch is verified. Full-corpus inventory: **1,461 `#set` directives** (1,445 target `$unit`, 16 target `$pilot`), containing 21 distinct attribute names. The native Unit setter path and `tools/unit_attributes.py` implement 20; `equipable` remains an opaque unsupported marker.

### Verified native Unit attribute value types

| Attribute(s) | Corpus occurrences | Value type / accepted form | Recovered effect |
|---|---:|---|---|
| `ablevel` | 887 | Integer | Set mounted Pilot level and clear its current experience. |
| `movepattern` | 462 | Compound mode string; see below | Select AI movement mode and optional target/time data. |
| `maxhp` | 189 | Integer delta | Add to the Unit HP upgrade field (clamped nonnegative) and recalculate current max-derived HP. |
| `wpower` | 110 | Integer delta | Add to the Unit attack-power adjustment (clamped nonnegative). |
| `armor` | 70 | Integer delta | Add to armor upgrade (clamped nonnegative). |
| `will` | 65 | Integer delta | Adjust mounted Pilot Will using native bounds and special-Pilot exceptions. |
| `barrier` | 49 | Integer delta | Add to barrier upgrade (clamped nonnegative). |
| `power` | 49 | Integer delta | Add to power upgrade (clamped nonnegative). |
| `side` | 42 | Enum: `ally`, `enemy` | Set mounted Pilot faction; setter maps ally to 0 and enemy to 1. |
| `attacktype` | 31 | Enum: `meek`, `coward`, `reasonable`, `fearless` | Map to native attack-type values 0–3. The corpus uses meek, reasonable and fearless; coward is accepted by the setter but not observed in these 57 files. |
| `bossunit` | 29 | Unit identifier | Set boss Unit relationship and derive the inherited boss movement type. |
| `minhp` | 17 | Integer | Set the Unit's minimum-HP field. |
| `attackpreference` | 13 | Enum: `passive`, `restricted`, `allout` | Map to native values 0, 1, 2. |
| `control` | 11 | Enum: `ai`, `user` | Set mounted Pilot player-control state (AI=false, user=true). |
| `mobility` | 6 | Integer delta | Add to mobility upgrade (clamped nonnegative). |
| `abwill` | 4 | Integer | Directly set mounted Pilot Will; unlike `will`, this is not a delta operation. |
| `maxen` | 1 | Integer delta | Add to EN upgrade (clamped nonnegative) and recalculate current maximum-derived EN. |
| `actcount` | 1 | Integer | Directly set the Unit's action gauge. |
| `hp` | 1 | Integer | Directly assign current HP; this setter does not clamp the supplied value. |
| `repairmodule` | 1 | Integer | Directly set the repair-module field. |
| `equipable` | 2 | Only `false` observed | No verified native Unit attribute branch; retained raw and reported unsupported. |

The five simple movement-pattern modes and their raw compound forms are:

| Mode name | Native mode value | Form |
|---|---:|---|
| `nearenemy` | 0 | No extra arguments |
| `mincostenemy` | 1 | No extra arguments |
| `specificunit` | 2 | One Unit identifier |
| `specificpos` | 3 | Two integer coordinates `x y` |
| `specificregion` | 4 | Four integers `x y width height` |
| `nomovement` | 5 | No extra arguments |
| `stayuntil N` | 5 | One integer time threshold stored separately from target mode |

Across the 462 assignments, observed modes are: `stayuntil` 348, `nomovement` 85, `nearenemy` 12, `mincostenemy` 8, `specificunit` 7, and `specificregion` 2. No `specificpos` assignment occurs in this scenario corpus, although the native setter's mode branch is represented in the implementation. A single raw `Specificunit GeoKnight` capitalization variant is preserved by the parser and normalized only for semantic dispatch.

The numeric values above are input types and observed counts, not a closed range constraint. In particular, negative values occur for some integer attributes. The parser must preserve the raw value even when the headless runtime has no verified branch.

### Stage38 equipability marker — unresolved semantics, bounded format

Exactly two `equipable=false` assignments occur in Stage38 section 1: line 44 after mounting Zeeyown, or line 47 after mounting Wiveather, according to the `sys_Stage34` branch. The string `equipable` is absent from the recovered native Unit attribute names and the selector body has no matching verified attribute path. The binary separately contains `ItemListViewController.showEquipablePane` (Thumb body `0x326cc`) and NIB resource names such as `EquipableItems_Pane.png`; that proves an equipable-items UI pane exists, but does **not** prove that these two script assignments control it. Therefore `equipable=false` remains a losslessly preserved unknown/UI-facing annotation. The exact consumer and visible effect remain open; the value is not converted into a fabricated Unit property.

### Stage38 equipability marker — UI selector xref checked

The two similarly named concepts must be kept separate. The original Mach-O confirms that `ItemListViewController.showEquipablePane` exists, but its actual Thumb body is a tab-selection callback, not a Unit attribute consumer:

- `ItemListViewController.showEquipablePane`: IMP `0x326cd`, body `0x326cc–0x3270a`. It obtains `SoundManager.soundManager`, plays sound `0x16`, reads its `panel` ivar, and schedules `selectEquipmentsTab` on that panel using `performSelector:withObject:afterDelay:` with nil object and zero delay.
- Objective-C class metadata identifies `ItemListViewController.panel` as type `UpgradePanel`, stored at instance offset **+132**. The associated class exposes `showEnhancingPane` (body `0x32674`), which similarly schedules `selectExpendablesTab`.
- `UpgradePanel` independently implements `selectEquipmentsTab` at body `0x2c684` and `selectExpendablesTab` at body `0x2c640`; its ivars include separate `equipmentList`, `expendableList`, and `currentList` ItemListViewControllers.

This establishes that `showEquipablePane` is the equipment-tab action in the intermission/upgrade item-list UI. It takes no Unit argument, does not inspect a Unit property, and does not receive a ScriptInterpreter or `$attr` value. The parallel `showEnhancingPane` → `selectExpendablesTab` path confirms the paired tab-switch role. The similarly named `EquipableItems_Pane.png` is an NIB resource, not evidence that the scenario attribute controls this tab.

A second cross-check is negative but bounded: the original `Unit(ScriptInterpreting).setAttribute:value:withInterpreter:` implementation (Thumb body `0x7694–0x7cda`) contains the recovered native attribute-dispatch chain; neither the executable string inventory nor the recovered setter branches contain an `equipable` attribute key. The only relevant name match is the unrelated UI selector `showEquipablePane`. No direct caller/data edge from either Stage38 `equipable=false` assignment to this tab callback was found.

**Conclusion:** the UI tab selector is explained, but it is **not** the missing Stage38 script consumer on current evidence. Keep both Stage38 assignments lossless and unresolved; do not model them as a Unit flag or as a request to hide/show the equipment tab. A different consumer or an original-script no-op remains possible, and neither has been proven.

## Event triggers

There are 317 active `#when` directives across the 57 scenarios:

| Predicate spelling | Count | Runtime metadata corroboration |
|---|---:|---|
| `provokedwith` | 132 | `collectProvokedWithSubject:object:` |
| `isdestroyed` | 68 | `collectDestroyed` |
| `killing` | 47 | `collectKillingWithSubject:object:` |
| `timeelapsed` | 29 | `timeElapsed` |
| `foughtwith` | 26 | `collectFoughtWithSubject:object:` |
| `attacked` | 11 | `collectAttackedWithSubject:object:` |
| `moved` | 2 | `collectMovedWithUnit:toCell:` |
| `foughtwithdb` | 1 | unresolved spelling |
| `isdestoryed` | 1 | unresolved spelling |

The semantic parser extracts subject, predicate, optional object, and the `go N` target. The original executable's condition vocabulary contains nine exact spellings: `moved`, `provokedwith`, `foughtwith`, `missed`, `attacked`, `killing`, `killed`, `isdestroyed`, and `timeelapsed`. The headless metadata now maps all nine to their named native `GameStage` collectors (pair collectors for `missed` and `killed` use the already reconstructed generic pair matcher). `missed` and `killed` are present in the executable and condition-ID table, although neither occurs in the 57 decoded scenario files.

Two scenario-level cross-reference observations remain unresolved: `Stage43` and `Stage46` contain an active `go 2` target without an active numeric section `2`. These are reported as data observations, not strict parser errors, and are not rewritten.

### Wildcard Unit nouns

A corpus scan of all 317 active `#when` expressions found six wildcard Unit spellings:

| Wildcard | Occurrences | Native matching path |
|---|---:|---|
| `any-enemy` | 51 | `Unit.isEnemyUnit:` via mounted Pilot faction; an unpiloted Unit follows native nil-Pilot enemy behavior |
| `any-ally` | 94 | `Unit.isEnemyUnit:` / inverse ally classification |
| `any-allies` | 1 | Same ally classification as singular `any-ally` |
| `any-Sniper` | 2 | `Unit.isSameModel:` with case-sensitive model-name comparison |
| `all-enemies` | 44 | Special all-destroyed collector checks remaining live enemy Units; never a per-Unit match |
| `all-allies` | 5 | Special all-destroyed collector checks remaining live ally Units; never a per-Unit match |

All six forms are implemented in `tools/event_dispatch.py`. `Noun.matchesUnit:` handles the `any-*` forms; `all-*` deliberately returns false for an individual Unit and is evaluated only by the all-destroyed collection path. The original scenario corpus contains no `all-*` moved subjects. Direct regressions cover the plural `any-allies` form, model matching, and the special all-destroyed branches.

The other 31 distinct `$unit(...)` values in the corpus are exact Unit names, including multiword names; they are not wildcard expressions.

Two active scenario lines do not match the executable vocabulary:
- Stage09 line 123 uses `foughtwithdb`; the executable contains `foughtwith` and `collectFoughtWithSubject:object:`, but no `foughtwithdb` token or collector.
- Stage61 line 176 uses the transposed spelling `isdestoryed`; the executable contains `isdestroyed` / `collectDestroyed`, but no `isdestoryed` token.

Neither spelling is aliased to a supported predicate. The semantic descriptor is retained with no runtime handler or native condition ID, so it remains inert/unsupported in the headless runtime rather than being silently rewritten. The scenario source files are not modified.

## Conditional expressions

The parser verifies nested `#if` / `#elseif` / `#else` / `#endif` structure. The 57 files contain 258 `#if`, 30 `#elseif`, 68 `#else`, and 258 `#endif` directives.

The ARMv7 `ScriptInterpreter.ifStatement` body confirms these basic checks:

- `$unit(name)` calls `GameStage.unitIsLive:`;
- `$pilot(name)` calls `GameStage.pilotIsAlly:`;
- `$flag(name)` calls `GameStage.hasFlag:`.

Comma is AND and colon is OR. The native interpreter short-circuits false AND and true OR, and a postfix `not` negates the preceding condition. These basic checks and nested branch selection are implemented in `tools/if_conditions.py` and `tools/headless_runtime.py`.

The native `Unit.isAttribute:value:withInterpreter:` paths for the three observed attribute names are reconstructed in `tools/if_conditions.py` and are evaluated only after the referenced Unit has passed the native live-Unit predicate. The 57-file corpus has four `side=ally` qualifiers, 18 `hpisbelow` qualifiers, and two `levelisabove` qualifiers:

- Unit `hpisbelow=N`: strict percentage comparison `currentHP * 100 < N * maxHP`; equality is false. The 18 thresholds are 50 (12), 90 (2), 45 (2), and 60 (2).
- Unit `levelisabove=N`: strict mounted-Pilot level comparison `Pilot.level > N`; the two observed thresholds are 60.
- Unit `side=ally`: compare the Pilot faction using the predicate's native mapping. The predicate branch maps ally to 0, enemy to -1, and other values to 1; this differs from the `#set side` setter's enemy value of 1. The corpus uses only `side=ally`.
- Pilot `side=ally` uses the separate `GameStage.pilotIsAlly:` roster-membership path; it is not substituted with a general faction read.

A single `hpinsbelow=90` typo occurs in the corpus. No matching native predicate token/branch was identified, so it remains unsupported and is not aliased to `hpisbelow`. Unsupported attribute names fail closed. Wildcard matching for `#when` remains a separate native `Noun.matchesUnit:` path and is not reused by ordinary `#if $unit(...)` presence checks.

## Runtime state schema recovered from metadata

The new `tools/runtime_state.py` defines optional platform-neutral data records for the fields visible in the Objective-C metadata. Optional properties remain `None` until initialized by a verified game rule.

### Unit

The original Unit class retains fields/properties for name, base unit information, upgrades, current HP/energy, minimum HP, repair module, pilot, passenger, weapon count/data/ammo, attack adjustment, map, sprite, cell position, stay-until time, equipped/stored items, action gauge, attack type/preference, move pattern, target (unit/position/region), animation state, boss movement type, boss unit, and relative position to boss. It also exposes methods for combat stats, movement, appearance, destruction, upgrade, and item handling.

### Pilot

The original Pilot class retains pilot ID, ability data, level, experience, will power, faction, player-control state, linked unit, will-power change, PP-related arrays, outburst state, and kill count.

### GameStage

The original GameStage class retains scenario name, stage title, map-image/map-data filenames, BGM name, win/lose condition strings, phase, next scenario name, ending name, game-over/resume/final-stage flags, stop-command state, live units, item bag, active/opponent units and weapons, attack area, moved/attacked/repaired flags, map, battle, and screen state. It also exposes the flag, inventory, pilot/unit lifecycle, movement, combat, and event-collection methods referenced above.

The Python records model these fields only. They are not yet a simulation and do not invent initial HP, movement, attack, AI, or event-timing rules.

## Remaining format and interpreter questions

The broad data-format pass is now documented. The remaining items are specifically bounded questions; they should not be used to reopen already verified schemas:

1. **Stage38 UI marker:** the two `equipable=false` assignments are preserved and tested as an unknown annotation. The exact native consumer and whether they alter `ItemListViewController.showEquipablePane` remain unproven.
2. **Raw directive payloads:** the 57-file corpus now has a complete directive/reference census in [DIRECTIVE_REFERENCE_CENSUS.md](DIRECTIVE_REFERENCE_CENSUS.md). For commands such as `#win`, `#lose`, `#transition`, `#flash`, and `#retreat`, the observed payload forms are catalogued, but unobserved accepted variants and every native side effect are not claimed.
3. **Event continuation:** event registration objects and supported collectors are reconstructed, but edge cases around absent `go N` sections, duplicate targets, and all original event timing/queue interleavings are not fully established.
4. **Legacy spellings:** `#endchaat`, `foughtwithdb`, `isdestoryed`, and `hpinsbelow` remain preserved raw/unresolved. None is silently aliased to a similarly spelled supported token.
5. **Command reference variants:** all ten original `#attack` lines use one `$weapon` followed by one `$hit`; whether the original interpreter accepts duplicate or reordered references is unproven.
6. **Media payloads:** 260 resource names are indexed, including dynamic/runtime-only names, but the original image/audio bytes are absent. Audio file extensions, codecs, bundle paths and the exact mapping from BGM/sound symbols to payload files remain unknown.

The ordinary scripted `#attack`, generic event-area `#attack`, and active-turn area-weapon routes are implemented as separate callers. Remaining gameplay integration and rendering/audio behavior are tracked in [PROJECT_STATUS.md](PROJECT_STATUS.md) and [ROADMAP.md](ROADMAP.md); they are not missing parser tokenization or missing NIB/.fd format specifications.

## Additional native command-body evidence

### `#ignite`

A scan of the 57 decoded scenarios found 43 `#ignite` directives: 42 use a `$unit(...)` reference and one uses a `$pilot(...)` reference. The retained method body confirms that `ScriptInterpreter.igniteCommand` dispatches through `GameStage.unitIgnite:`. The stage method checks an internal `execute:` gate before invoking `Unit.doIgnite`. The `Unit.doIgnite` body calls `makeVisible`, `setEffect:` with effect ID `19`, and the engine wait-time helper. The gate's runtime decision and the visual/timing effects are not reproduced by the headless runtime; it records an effect request only.

### `#when` registration

The `ScriptInterpreter.whenStatement` body constructs an event object and assigns its `subject`, `condition`, `object`, `action`, and `argument` fields, then sends it to `GameStage.addEvent:`. The `GameStage.addEvent:` body inserts the object into the stage's `eventSet`. This confirms that event declarations are registered as stage-owned event objects; it does not, by itself, establish condition-matching or event-flush order. The headless runtime stores a dialogue-free descriptor in its `event_set` and does not evaluate or dispatch it.