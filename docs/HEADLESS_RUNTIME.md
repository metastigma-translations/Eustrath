# Headless runtime — opening setup pass

This milestone adds a conservative executor for the verified opening setup and event-registration commands. It is not a playable game loop, renderer, or combat simulator. The runner operates on a platform-neutral state model and stops at the first command whose semantics are not implemented.

## Native behavior confirmed in the ARMv7 executable

### `#join $pilot(name)`

`ScriptInterpreter.joinCommand` resolves a normal pilot and calls `GameStage.pilotJoin:`. The native method:

1. sets `Pilot.faction` to `0`;
2. sets `Pilot.playerControlled` to `YES`;
3. adds the pilot to `GameStage.allyPilots`;
4. removes it from `GameStage.departedPilots`;
5. when the pilot already has a unit, adds that unit to `allyUnits` and removes it from `departedUnits`.

The headless implementation mirrors those state/collection changes.

### `#mount $unit(name) $pilot(name)`

`ScriptInterpreter.mountCommand` resolves both references and dispatches to `GameStage.mountPilot:onUnit:`. The stage method calls `Pilot.mountOnUnit:`, `Unit.reset`, `Unit.fillHP`, and `Unit.fillEnergy`. If the pilot is already in `allyPilots`, the unit is added to `allyUnits` and removed from `departedUnits`.

`Pilot.mountOnUnit:` maintains reciprocal `Pilot.unit` / `Unit.pilot` links and detaches the pilot from any prior unit. `GameStage.createOffStageUnit:` creates a unit by name, sets its map, and adds it to `offStageUnits`. `GameStage.createPilot:` allocates a Pilot with `initWithName:`. Since this archive contains no standalone unit/pilot data tables, the headless runner creates explicitly marked placeholder records when permitted. Repeated template-style pilot mounts receive distinct internal records; the original visible/template name is retained separately.

The native `Unit.reset` method has additional internal effects that are not fully reconstructed. The runtime records that it was invoked and only fills current HP/energy if corresponding max stats are already known. It does not invent missing unit stats.

### `#set $unit(name) ...`

The native `ScriptInterpreter.setCommand` routes position, attribute and item references to `Unit.setCellPositionValue:`, `Unit.setAttribute:value:withInterpreter:`, and `Unit.storeItem:`. The headless runner applies parsed positions and stored-item references. Attribute assignments are retained verbatim in `script_attributes`; their setter-specific side effects are not guessed, so those `#set` records are reported as partial.

### `#appear $unit(name)`

`GameStage.unitAppear:` checks `liveUnits`, adds the unit to `liveUnits`, removes it from `offStageUnits`, calls `Pilot.allPPUsed` when a pilot is mounted, and requests `Map.appearUnit:`. The headless runner mirrors the collection and PP-state transitions and records the map-appearance request. It does not render the unit.

### `#ignite $unit(name)` / `#ignite $pilot(name)`

`ScriptInterpreter.igniteCommand` resolves a unit and calls `GameStage.unitIgnite:`. The stage method asks its internal effect executor whether the operation can proceed before calling `Unit.doIgnite`. The native `Unit.doIgnite` method calls `makeVisible`, sets effect `19` with `setEffect:`, and invokes the game's wait-time helper.

The headless runner records a request for effect `19`, but does not simulate the internal execution gate, change visual state, render the effect, or wait for its animation. A mounted-pilot reference is resolved to the linked unit. The operation is therefore marked partial.

### Conditional blocks: `#if`, `#elseif`, `#else`, `#endif`

The ARMv7 `ScriptInterpreter.ifStatement` body dispatches the basic noun checks through these `GameStage` methods:

- `$unit(name)` → `GameStage.unitIsLive:` (membership in `liveUnits`);
- `$pilot(name)` → `GameStage.pilotIsAlly:` (membership in `allyPilots`);
- `$flag(name)` → `GameStage.hasFlag:` (membership in the stage flag collection).

The native expression scanner uses comma as AND and colon as OR. It folds the expression as it scans and short-circuits a false AND or true OR, so later terms are not evaluated after the result is determined. A postfix `not` negates its immediately preceding condition. The headless runtime implements those checks and executes nested conditional branches, including `#elseif` selection.

Conditions qualified by `$attr(...)` are intentionally rejected while their native runtime-derived inputs are incomplete. This includes `hpisbelow` (which uses `hp` and the computed `maxHP` getter), `side` (which depends on faction resolution), and `levelisabove` (which reads a runtime level through the native object graph). Wildcard unit nouns such as `any-enemy` are also refused until `Noun.matchesUnit:` is reproduced. An unsupported active condition stops the section; an expression in an inactive parent branch is not evaluated.

### `#when ... , go N`

The native `ScriptInterpreter.whenStatement` constructs an event object and sets its subject, condition, object, action, and argument. It then calls `GameStage.addEvent:`; that method adds the event to the stage's `eventSet`.

The headless runner retains the parsed subject, predicate, optional object, target section, and observed runtime collector method in `GameStageState.event_set`. It does **not** evaluate the condition, fire the event, flush the event set, or transition to the target section. Unknown predicate spellings such as `foughtwithdb` remain stored without being reinterpreted.

### `#endchat`

Consumed as a UI control marker. No dialogue text is printed or placed in the JSON report.

## Run the headless setup pass

First decrypt the scenario (or use an already decoded UTF-8 text file):

~~~bash
python tools/decrypt_scenarios.py path/to/original/isn/files -o path/to/decoded
python tools/run_headless.py path/to/decoded/Stage01.txt --section 1
~~~

Use `--require-definitions` to refuse placeholder unit/pilot records. The JSON report lists only state and command summaries; it does not print dialogue or command payloads.

## Current tested Stage01 result

Against the supplied Stage01 source, section `1` processes 37 commands:

- 2 `#join` commands;
- 8 `#mount` commands;
- 10 `#set` commands;
- 8 `#appear` commands;
- 1 `#ignite` effect request;
- 6 `#when` event registrations;
- 2 `#endchat` markers.

The section completes without structural/runtime diagnostics. It leaves 8 unit records in `GameStage.liveUnits`, has no units left in `offStageUnits`, and retains 6 event descriptors in `eventSet`. Unit/pilot combat stats remain unknown placeholders. This is a deterministic setup and trigger-registration pass, not a claim that the mission can be played.

## Deliberately not executed yet

- attribute-qualified and wildcard `#if` conditions;
- event condition matching, dispatch, flushing, and `go N` target execution;
- `#move`, `#attack`, `#board`, `#dismount`, `#win`, and `#lose` gameplay effects;
- attribute setter side effects (raw values are retained but not interpreted);
- dialogue layout, image/audio playback, map collision, pathfinding, AI, damage, turn progression, and victory/defeat evaluation.

Event dispatch requires additional disassembly. Attribute predicates require the exact runtime-derived values and links; unit/pilot definitions remain absent from the archive. Unsupported active commands and conditions stop execution so later state cannot be mistaken for a faithful simulation.