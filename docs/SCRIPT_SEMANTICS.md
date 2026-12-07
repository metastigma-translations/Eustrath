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
| `#if` | `ifStatement` | reference-based predicate expression | `Unit.isAttribute:value:withInterpreter:` is present; full truth semantics remain open |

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

The `#set` parser splits `$attr(name=value)` into an attribute name and raw value, but deliberately does not convert values into integers, enums, booleans, or movement-pattern structs. For example, `movepattern=specificregion 6 25 2 2` is preserved as one raw value. This matters because the same attribute mechanism accepts scalar and compound values.

### Observed `#set` attribute vocabulary

The inventory below is derived from all 57 decoded files. Counts are occurrences, not proof of the engine's full accepted value domain. Unknown values must remain legal in the parser until the original setter's implementation is understood.

| Attribute | Occurrences | Values / observed form |
|---|---:|---|
| `ablevel` | 887 | integer-like values, 1–95 in the observed files |
| `movepattern` | 462 | `nomovement`, `nearenemy`, `mincostenemy`, `stayuntil N`, `specificunit NAME`, `specificregion x y w h` |
| `maxhp` | 189 | integer-like; includes negative values |
| `wpower` | 110 | integer-like |
| `armor` | 70 | integer-like |
| `will` | 65 | integer-like; includes negative values |
| `barrier` | 49 | integer-like |
| `power` | 49 | integer-like |
| `side` | 42 | `ally` or `enemy` |
| `attacktype` | 31 | `fearless`, `meek`, `reasonable` |
| `bossunit` | 29 | another unit's identifier |
| `hpisbelow` | 18 | integer-like threshold used in predicates |
| `minhp` | 17 | integer-like |
| `attackpreference` | 13 | `passive`, `allout`, `restricted` |
| `control` | 11 | `ai` or `user` |
| `mobility` | 6 | integer-like |
| `abwill` | 4 | integer-like |
| `equipable` | 2 | `false` |
| `maxen` | 1 | integer-like |
| `actcount` | 1 | integer-like |
| `hp` | 1 | integer-like |
| `repairmodule` | 1 | integer-like |

The `movepattern` field is not a single scalar: its payload contains a mode name and, depending on the mode, one or more additional values. The parser therefore stores every assignment as `(name, raw_value)` and does not coerce it. Likewise, `ablevel` values in the scripts range across many integers; the name alone does not establish whether the setter expects a level, a percentage, or a derived combat statistic.

Values such as `side=ally`, `attacktype=fearless`, and `control=ai` demonstrate that not every attribute is numeric. These literal domains are recorded as observed values, not yet as closed enums.

### Complete native Unit attribute audit — 2026-12-07

A fresh programmatic pass over all 57 decoded scenario files found 1,461 active #set directives containing 21 unique attribute names. The verified native setter implementation in tools/unit_attributes.py covers 20 of those 21 names. The only remaining name is equipable, occurring exactly twice, both as equipable=false in Stage38 (for Zeeyown or Wiveather, depending on the sys_Stage34 branch).

The retained original ARMv7 executable string table contains showEquipablePane, -[ItemListViewController showEquipablePane], -[Item isEquipment], and -[Unit equipItem:]; it contains no equipable Unit setter or matching attribute string. No extra Unit field or setter semantics are inferred. The headless interpreter preserves these two values as raw script_attributes, reports equipable as unsupported, and marks the corresponding #set record partial. Regression test_stage38_equipable_is_kept_raw_without_inventing_a_unit_setter verifies the original command shape and fail-closed behavior.

This closes the inventory/audit task, not the unknown semantics: the Stage38 UI may still use equipability metadata through a path not yet recovered from the original executable.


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

The same native method also calls `Unit.isAttribute:value:withInterpreter:` for `$attr(...)` qualifiers. The data model does not yet reconstruct the effective values needed by `hpisbelow` (`hp` and computed `maxHP`), `side` (faction resolution), or `levelisabove` (native object relationship and level getter), so these attribute-qualified conditions remain unsupported and fail closed. Wildcard matching for `#when` is implemented separately by the native `Noun.matchesUnit:` path described above.

## Runtime state schema recovered from metadata

The new `tools/runtime_state.py` defines optional platform-neutral data records for the fields visible in the Objective-C metadata. Optional properties remain `None` until initialized by a verified game rule.

### Unit

The original Unit class retains fields/properties for name, base unit information, upgrades, current HP/energy, minimum HP, repair module, pilot, passenger, weapon count/data/ammo, attack adjustment, map, sprite, cell position, stay-until time, equipped/stored items, action gauge, attack type/preference, move pattern, target (unit/position/region), animation state, boss movement type, boss unit, and relative position to boss. It also exposes methods for combat stats, movement, appearance, destruction, upgrade, and item handling.

### Pilot

The original Pilot class retains pilot ID, ability data, level, experience, will power, faction, player-control state, linked unit, will-power change, PP-related arrays, outburst state, and kill count.

### GameStage

The original GameStage class retains scenario name, stage title, map-image/map-data filenames, BGM name, win/lose condition strings, phase, next scenario name, ending name, game-over/resume/final-stage flags, stop-command state, live units, item bag, active/opponent units and weapons, attack area, moved/attacked/repaired flags, map, battle, and screen state. It also exposes the flag, inventory, pilot/unit lifecycle, movement, combat, and event-collection methods referenced above.

The Python records model these fields only. They are not yet a simulation and do not invent initial HP, movement, attack, AI, or event-timing rules.

## Remaining unknowns before a real interpreter

1. Formal grammar and types for each `$attr` value, including enum and compound movement-pattern forms.
2. Attribute-qualified `#if` values (the `hpisbelow`, `side`, and `levelisabove` forms); `#when` wildcard Unit noun matching is implemented.
3. Event registration timing, event queue ordering, and edge cases for missing targets.
4. Exact effects and preconditions for each `#set` modifier and each unit/pilot lifecycle command.
5. Whether the original interpreter accepts duplicate/reordered weapon and damage nouns; all ten decoded `#attack` instances use one `$weapon` followed by one `$hit`.
6. Whether the Stage09 `foughtwithdb` and Stage61 `isdestoryed` misspellings were intended as unreachable legacy lines or parser errors; neither has a matching native token or collector.

The next implementation milestone is scenario `#attack` execution through the recovered native event route, followed by actual player/AI callback dispatch. The event-area generic weapon path remains distinct from the already implemented active-turn Arch Thunder caller.

## Additional native command-body evidence

### `#ignite`

A scan of the 57 decoded scenarios found 43 `#ignite` directives: 42 use a `$unit(...)` reference and one uses a `$pilot(...)` reference. The retained method body confirms that `ScriptInterpreter.igniteCommand` dispatches through `GameStage.unitIgnite:`. The stage method checks an internal `execute:` gate before invoking `Unit.doIgnite`. The `Unit.doIgnite` body calls `makeVisible`, `setEffect:` with effect ID `19`, and the engine wait-time helper. The gate's runtime decision and the visual/timing effects are not reproduced by the headless runtime; it records an effect request only.

### `#when` registration

The `ScriptInterpreter.whenStatement` body constructs an event object and assigns its `subject`, `condition`, `object`, `action`, and `argument` fields, then sends it to `GameStage.addEvent:`. The `GameStage.addEvent:` body inserts the object into the stage's `eventSet`. This confirms that event declarations are registered as stage-owned event objects; it does not, by itself, establish condition-matching or event-flush order. The headless runtime stores a dialogue-free descriptor in its `event_set` and does not evaluate or dispatch it.