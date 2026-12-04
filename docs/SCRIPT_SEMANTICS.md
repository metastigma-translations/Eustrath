# ScriptInterpreter semantics — evidence-backed first pass

This is an evidence-backed command registry and data schema, not a completed game interpreter. It combines syntax found in all 57 decoded scenario files with retained Objective-C runtime metadata from the supplied ARMv7 executable. Dialogue and complete scenario files are not included in Git.

## Coverage

- 57 decoded scenarios
- 516 matched sections
- 5,821 active directives
- 53 observed directive spellings
- zero structural or argument-shape diagnostics in the current strict pass
- 258 #if and 258 #endif directives; 30 #elseif and 68 #else branches

The only deliberately unresolved directive spelling is #endchaat (one occurrence). It is preserved as an unresolved token rather than silently rewritten to #endchat. The 356 records reported without a dedicated handler are the #else, #elseif, and #endif structural markers.

## Command signatures confirmed by scenario data and runtime metadata

| Directive | ScriptInterpreter handler | Observed shape | Runtime evidence |
|---|---|---|---|
| #set | setCommand | $unit(...) or $pilot(...), then optional position/attribute/item refs | Unit.setAttribute:value:withInterpreter:; Unit also exposes position/item setters |
| #appear | appearCommand | one unit or pilot ref | GameStage.unitAppear |
| #disappear | disappearCommand | one unit ref | GameStage.unitDisappear |
| #mount | mountCommand | unit + pilot | GameStage.mountPilot:onUnit: |
| #board | boardCommand | unit + pilot | GameStage.boardPassenger:onUnit: |
| #dismount | dismountCommand | pilot | GameStage.dismountPilot |
| #join / #depart | joinCommand / departCommand | pilot | GameStage.pilotJoin / pilotDepart |
| #move | moveCommand | unit + position, or unit + unit | GameStage.unit:moveToCell: / unit:moveToUnit: |
| #attack | attackCommand | unit + unit + weapon + hit | GameStage.unitAttack:opponent:weapon:damage: |
| #place | placeCommand | unit + unit | GameStage.unit:placeNearUnit: |
| #save / #delete | saveFlagCommand / deleteFlagCommand | flag | GameStage.addFlag: / removeFlag: |
| #earn | earnCommand | one or more item refs | GameStage.addItem: / addItems: |
| #resurrect | resurrectCommand | unit | GameStage.resurrectUnit: |
| #when | whenStatement | predicate expression plus , go N | GameStage event collector methods |
| #if | ifStatement | nested reference/predicate expression | Unit.isAttribute:value:withInterpreter: exists; truth semantics not yet established |

Other observed directives are registered by their original ScriptInterpreter handler names and command families in tools/scenario_semantics.py. The command payload remains preserved as source text.

## #set attribute vocabulary observed in the 57 files

Counts are uses, not declarations of the complete accepted domain.

| Attribute | Uses | Observed values / form |
|---|---:|---|
| ablevel | 887 | integer-like values, observed range 1–95 |
| movepattern | 462 | nomovement; nearenemy; mincostenemy; stayuntil N; specificunit NAME; specificregion x y w h |
| maxhp | 189 | integer-like; includes negative values |
| wpower | 110 | integer-like |
| armor | 70 | integer-like |
| will | 65 | integer-like; includes negative values |
| barrier | 49 | integer-like |
| power | 49 | integer-like |
| side | 42 | ally / enemy |
| attacktype | 31 | fearless / meek / reasonable |
| bossunit | 29 | another unit identifier |
| hpisbelow | 18 | integer-like threshold also used in conditions |
| minhp | 17 | integer-like |
| attackpreference | 13 | passive / allout / restricted |
| control | 11 | ai / user |
| mobility | 6 | integer-like |
| abwill | 4 | integer-like |
| equipable | 2 | false |
| maxen, actcount, hp, repairmodule | 4 combined | integer-like |

The parser stores each attribute as name plus raw value. In particular, movepattern is a compound value and is not converted into a guessed enum/struct. The observed enum-like strings are not treated as closed enums until setter behavior is confirmed.

## Event triggers

There are 317 active #when directives:

| Predicate spelling | Uses | Runtime metadata method |
|---|---:|---|
| provokedwith | 132 | GameStage.collectProvokedWithSubject:object: |
| isdestroyed | 68 | GameStage.collectDestroyed |
| killing | 47 | GameStage.collectKillingWithSubject:object: |
| timeelapsed | 29 | GameStage.timeElapsed |
| foughtwith | 26 | GameStage.collectFoughtWithSubject:object: |
| attacked | 11 | GameStage.collectAttackedWithSubject:object: |
| moved | 2 | GameStage.collectMovedWithUnit:toCell: |
| foughtwithdb | 1 | unresolved spelling |
| isdestoryed | 1 | unresolved spelling |

The semantic layer extracts subject, predicate, optional object, and the go N target. It does not decide event flushing order or whether the two misspellings are accepted by the original runtime.

Stage43 and Stage46 each contain an active go 2 target without an active section 2. They remain reported observations, not strict parser failures, and are not rewritten.

## Runtime state schema

tools/runtime_state.py contains platform-neutral records for fields visible in Objective-C metadata:

- Unit: name, upgrade/stat fields, HP/energy, minimum HP, repair module, pilot/passenger, weapon count/ammo, attack adjustment, map/position, timing, equipped/stored items, action gauge, attack type/preference, movement pattern, target (unit/position/region), animation, boss relationship and relative position.
- Pilot: ID, ability tuple, level, experience, will power, faction, player-control state, linked unit, outburst state and kill count.
- GameStage: scenario/title, map filenames, BGM, win/lose conditions, phase, next stage/ending, game/resume/final flags, command stop state, live units, item bag, active/opponent units and weapons, attack area, moved/attacked/repaired flags, battle.
- Battle: attacker/opponent and weapons, attack/counter result records.

Unknown initial values remain None. This schema does not invent initial HP, movement, damage, AI, or event timing.

## Important unresolved semantics

1. Full #if precedence and the meaning of comma, colon, is, and not.
2. Runtime types and side effects of every #set attribute.
3. Event queue/flush ordering and missing-section behavior.
4. The meaning of #hit values. Scenario examples include -1, 0, 1, 10, 3800, and 7500; the selector parameter is named damage:, but sentinel behavior is not established.
5. The special runtime behavior of #endchaat, #foughtwithdb, and #isdestoryed.
6. Command preconditions and side effects beyond the observed call signatures.

No gameplay command is executed by these tools. This is a safe foundation for implementing a deterministic headless state machine only after the remaining rules are verified against the executable.
