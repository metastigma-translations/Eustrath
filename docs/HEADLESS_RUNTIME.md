# Headless runtime — opening setup pass

This milestone adds a conservative executor for the verified opening setup and event-registration commands. It is not a playable game loop, renderer, or combat simulator. The runner operates on a platform-neutral state model and stops at the first command whose semantics are not implemented.

## Native behavior confirmed in the ARMv7 executable

### `#join $pilot(name)`

`ScriptInterpreter.joinCommand` resolves a normal pilot and calls `GameStage.pilotJoin:`. method:

1. sets `Pilot.faction` to `0`;
2. sets `Pilot.playerControlled` to `YES`;
3. adds the pilot to `GameStage.allyPilots`;
4. removes it from `GameStage.departedPilots`;
5. when the pilot already has a unit, adds that unit to `allyUnits` and removes it from `departedUnits`.

The headless implementation mirrors those state/collection changes.

### `#mount $unit(name) $pilot(name)`

`ScriptInterpreter.mountCommand` resolves both references and dispatches to `GameStage.mountPilot:onUnit:`. The stage method calls `Pilot.mountOnUnit:`, `Unit.reset`, `Unit.fillHP`, and `Unit.fillEnergy`. If the pilot is already in `allyPilots`, the unit is added to `allyUnits` and removed from `departedUnits`.

`Pilot.mountOnUnit:` maintains reciprocal `Pilot.unit` / `Unit.pilot` links and detaches the pilot from any prior unit. `GameStage.createOffStageUnit:` creates a unit by name, sets its map, and adds it to `offStageUnits`. `GameStage.createPilot:` allocates a Pilot with `initWithName:`. The executable contains embedded `UnitInfo` and Pilot tables, now extracted into `tools/unit_info.py` and `tools/pilot_info.py`. On first materialization, the headless runtime mirrors `Unit.initWithName:`: it checks an exact model name first, then a `modelName + "-"` prefix (for example, `Scout-2` resolves to `Scout`), while preserving the complete scenario instance name as the Unit key. It immediately attaches the static record and base stats rather than waiting for a later mount or stat getter. The native `Unit.initWithIndex:` zeroes all six integers in `UnitUpgrade`; the resolver now initializes all six upgrade slots to zero while preserving any explicitly recovered value. Exact pilot names resolve to PilotInfo records. Unknown model/pilot names still become explicitly marked placeholders when permitted. Repeated template-style pilot mounts receive distinct internal records; the original visible/template name is retained separately.

The native `Unit.reset` method has additional effects that are not fully reconstructed, but its `fillHP` and `fillEnergy` calls now use the recovered native getters. HP and energy are filled from UnitInfo, all six UnitUpgrade fields, the mounted pilot's level, and the equipped item's corresponding ability increment. If required model or equipment data is unknown, the headless runtime leaves the refill unresolved rather than substituting a guessed base-only value.

### `#set $unit(name) ...`

The native `ScriptInterpreter.setCommand` routes position, attribute and item references to `Unit.setCellPositionValue:`, `Unit.setAttribute:value:withInterpreter:`, and `Unit.storeItem:`. The headless runner applies positions and stores item references separately from equipment. Known scenario item names are resolved through `tools/item_info.py` to their native ItemInfo IDs (for example, `Fire Jewel` → item ID 2), retained as `stored_item_id`, and left distinct from `equipped_item`; a stored reference is not silently treated as an equipped item or granted equipment bonuses. `tools/unit_attributes.py` implements the verified setter paths for `maxhp`, `hp`, `maxen`, `mobility`, `armor`, `barrier`, `power`, `wpower`, `actcount`, `will`, `abwill`, `ablevel`, `attackpreference`, `attacktype`, `side`, `control`, `movepattern`, `bossunit`, `minhp`, and `repairmodule`. Native `maxhp` changes `UnitUpgrade.maxHP` and refills through the derived `Unit.maxHP` getter; it does not rewrite `UnitInfo.maxHP`. Native `hp` assigns the supplied current-HP value directly rather than applying a delta or clamping inside `Unit.adjustHP:`. Every assignment is also retained verbatim in `script_attributes`; unsupported attributes remain raw and cause the corresponding `#set` record to be reported as partial. A complete scan of all 57 decoded scenario files found 21 unique #set attribute names (1,461 assignments): 20 have verified setter handling in tools/unit_attributes.py; the only remaining name is scenario-only equipable=false, used exactly twice in Stage38 for Zeeyown and Wiveather. The original executable string table contains showEquipablePane on ItemListViewController, Item.isEquipment, and Unit.equipItem:, but no equipable Unit setter/attribute string. It is therefore retained verbatim in script_attributes, reported in unsupported_attributes, and leaves the #set command partial; it is not modeled as a Unit field. test_stage38_equipable_is_kept_raw_without_inventing_a_unit_setter protects that fail-closed behavior. The native `side` setter sends `Pilot.setFaction:` to the mounted `Unit.pilot` (`ally` → 0, `enemy` → 1); a missing pilot is a nil-message no-op, and the headless model updates `PilotState.faction`, not a separate Unit faction.

### Consumable upgrade limits

`Unit.upgradeLimit` is a six-integer table indexed by the resolved `UnitInfo.unitId`. All 43 rows are extracted into `tools/unit_upgrade_limits.py` in native `UnitUpgrade` field order: maxHP, maxEnergy, armor, barrier, power, mobility. When `powerUp == 3`, the getter uses a separate fixed Optimus limit vector `(3000, 100, 100, 300, 30, 5)`.

`Unit.upgradeStatusWithConsumable:` returns a preview structure. For each field it computes `min(current UnitUpgrade + Item.incrementForAbility:, Unit.upgradeLimit)`; ability IDs are applied in this order: maxHP 5, maxEnergy 6, armor 0, barrier 1, power 2, mobility 3. The headless helper `upgrade_status_with_consumable(...)` reproduces this calculation but deliberately does not consume an item or commit the returned values to UnitUpgrade; the game action/call site that commits the preview has not yet been reconstructed.

## Native Unit stats and story transformations

The six UnitUpgrade integers are ordered maxHP, maxEnergy, armor, barrier, power, and mobility. Unit.initWithIndex: zeroes the full 0x18-byte structure and initializes powerUp to 0. The adjustMaxHP:, adjustMaxEnergy:, adjustArmor:, adjustBarrier:, adjustPower:, and adjustMobility: methods add to the corresponding upgrade slot and clamp that slot at zero.

The ARMv7 getters now resolve all six displayed combat stats:

- maxHP = UnitInfo.maxHP + UnitUpgrade.maxHP + pilot.level * (isMechanicalUnit ? 30 : 10) + equippedItem.incrementForAbility:5
- maxEnergy = UnitInfo.maxEnergy + UnitUpgrade.maxEnergy + pilot.level + equippedItem.incrementForAbility:6
- armor = UnitInfo.armor + UnitUpgrade.armor + equippedItem.incrementForAbility:0 + (isMechanicalUnit ? pilot.level * 10 : 0)
- barrier = UnitInfo.barrier + UnitUpgrade.barrier + equippedItem.incrementForAbility:1 + (isMechanicalUnit ? 0 : pilot.level * 5)
- power = UnitInfo.power + UnitUpgrade.power + equippedItem.incrementForAbility:2 + (isMechanicalUnit ? 0 : ceil(pilot.level / 4))
- mobility = UnitInfo.mobility + UnitUpgrade.mobility + equippedItem.incrementForAbility:3 + pilot.activePPLevel:10, unless bossUnit delegates mobility to its boss.

Unit.isMechanicalUnit is the exact UnitInfo predicate unitId == 15 || unitId > 28. A missing pilot contributes level 0 through Objective-C nil messaging. Equipment bonuses come only from equippedItem; #set $item(...) stores a distinct storedItem reference and does not equip it.

The #upgrade and #enhance commands reproduce the verified adjacent-record transformation. Native upgrade type 2 is accepted only for UnitInfo IDs 0, 2, and 12; enhancement type 1 is accepted only for ID 0. The operation advances the UnitInfo pointer by one 0x30-byte record, refreshes model-derived base stats and movement type, and sets powerUp to 2 or 1. Enhancement also decrements numWeapons when that count is known. Scenario instance names and all six UnitUpgrade values are preserved.

The #optimus command is reconstructed from its separate ARMv7 path and static data. It accepts a UnitInfo unitId of 0 or 1, switches UnitInfo to a separate static Tianerx Optimus record (7,000 HP, 300 energy, 150 armor, 700 barrier, 40 power, 9 mobility, Fly), sets powerUp=3 and numWeapons=6, assigns the native six-entry WeaponInfo table, and copies each WeaponInfo +0x24 value into the active ammo prefix. This is separate from the sequential #upgrade/#enhance table. Sprite/weapon presentation and battle behavior remain outside headless scope, so the state mutation is marked partial.

### `#depart $pilot(name)`

`ScriptInterpreter.departCommand` resolves a normal Pilot and calls `GameStage.pilotDepart:`. The stage method acts only when the Pilot is in `allyPilots`: it removes that Pilot from `allyPilots` and adds it to `departedPilots`. If `Pilot.unit` is non-nil, it calls `Unit.equipItem:nil` (which clears the equipped-item link and refills current HP/EN from the getters), adds the Unit to `departedUnits`, and removes it from `allyUnits`, `liveUnits`, `destroyedUnits`, and `offStageUnits`. The native method does not call `Pilot.dismount` or `Map.removeUnit:`; the reciprocal `Pilot.unit` / `Unit.pilot` links and `Map.unitList` membership therefore remain unchanged. The headless implementation preserves these collection and equipment effects. It does not model the Item object's reciprocal `unit` pointer separately.

### `#board $unit(host) $pilot(passenger)`

The script handler resolves a host Unit and passenger Pilot, then dispatches to `GameStage.boardPassenger:onUnit:`. The native stage method invokes `Pilot.board:` with the passenger Pilot and host Unit. `Pilot.board:` detaches the Pilot from any previous Unit, dismounts an existing passenger from the new host, stores reciprocal `Unit.passenger` / `Pilot.unit` links, and adds the passenger to `allyPilots` only when the host Unit's primary Pilot is already in that ally roster. The headless implementation mirrors those relationship and roster changes without simulating boarding UI or animation.

### `#dismount $pilot(name)`

`ScriptInterpreter.dismountCommand` resolves a normal Pilot and calls `GameStage.dismountPilot:`, which calls `Pilot.dismount`. The native Pilot method clears the reciprocal `Unit.pilot` link when the Unit's primary pilot is the caller; otherwise it clears `Unit.passenger` when that is the caller. It then clears `Pilot.unit`. The headless operation preserves this exact primary-pilot/passenger distinction and does not change ally/departed rosters.

### `#resurrect $unit(name)`

`ScriptInterpreter.resurrectCommand` resolves a normal Unit and calls `GameStage.resurrectUnit:`. The stage method acts only when the Unit is in `destroyedUnits`; it then adds the Unit to `offStageUnits` and removes it from `destroyedUnits`. It does not add the Unit to `liveUnits` or `Map.unitList`. A subsequent `#appear` performs the separate off-stage → live transition and calls `Map.appearUnit:`. Unknown Unit references or Units not in the destroyed collection are no-ops.

### `#retreat`

`ScriptInterpreter.retreatCommand` takes no references and calls `GameStage.retreatAllEnemies`. The native method snapshots `liveUnits`, filters the snapshot through `Unit.isEnemyUnit`, removes the resulting enemy array from `liveUnits`, unions it into `offStageUnits`, then asks the map to run `disappearUnit:` for each selected Unit on the main thread. `Unit.isEnemyUnit` classifies an unpiloted Unit as enemy; a piloted Unit delegates to `Pilot.isEnemy` (`faction != 0`). The headless operation preserves the snapshot/filter-before-mutation order, removes selected Units from `Map.unitList`, and records the disappearance requests without rendering animation. Unknown/missing pilot faction data fails closed before any collection is mutated.

### `#outburst $unit(name)`

`ScriptInterpreter.outburstCommand` resolves a normal Unit and calls `GameStage.unitOutburst:`. The stage method checks the Unit against its map's `unitList`; only a Unit already attached to the map receives `Unit.doOutburst`. That method makes the Unit visible, requests effect ID 20, waits for the effect, and sends `setOutburst:YES` to the mounted Pilot. The headless implementation mirrors the visibility and Pilot outburst state and records the effect request. It does not render the effect or perform the native wait. An unpiloted Unit still becomes visible and requests the effect; the Objective-C nil-message to Pilot is a no-op.

### `#appear $unit(name)`

`GameStage.unitAppear:` checks `liveUnits`, adds the unit to `liveUnits`, removes it from `offStageUnits`, calls `Pilot.allPPUsed` when a pilot is mounted, and requests `Map.appearUnit:`. The native `Map.appearUnit:` calls `Map.addUnit:`, which adds the Unit to the Map's `unitList` and sets `Unit.map`. The headless runner therefore tracks `GameStage.liveUnits` and `Map.unitList` separately; appearance adds to both. The map animation itself is not rendered.

### `#disappear $unit(name)`

`GameStage.unitDisappear:` acts only for a Unit in `liveUnits`. It calls `Map.disappearUnit:`, removes the Unit from `liveUnits`, and adds it to `offStageUnits`. `Map.disappearUnit:` calls `Unit.disappear` and `Map.removeUnit:`; the latter clears `Unit.map` when it points to this Map and removes the Unit from `unitList`. The headless runner mirrors these collection changes and records, but does not render, the disappearance animation.

### \`#place $unit(actor) $unit(target)\`

The only observed \`#place\` command is in Stage57 and uses two normal Unit references. \`ScriptInterpreter.placeCommand\` dispatches to \`GameStage.unit:placeNearUnit:\`. The ARMv7 method reads the actor's \`Unit.map\`, obtains the target's \`cellPosition\`, calls that Map's \`emptyCellNearCell:\`, and sends the returned point directly to the actor through \`Unit.setCellPosition:\`.

The headless implementation therefore requires a loaded actor with a resolved Map reference and a target with a resolved cell position. It builds occupancy from the native \`Map.unitList\`, then uses the existing exact radius-1..99 Manhattan-ring search (top, right, bottom, left edge order) and directly updates the actor's logical position. Unlike \`#move\`, this method has no \`Map.includesUnit:\` actor-membership gate, does not calculate a mobility route, and does not create \`didMove\` or \`moved\` event callbacks. Rendering remains outside headless scope.

### `#bluewing $pos(x y)` / `#movebluewing $pos(x y)`

Both ScriptInterpreter handlers require one `$pos(x y)` reference. `#bluewing` calls `GameStage.showBlueWingAt:`, which converts the DLPoint to CGPoint and sends `setBlueWingPosition:` followed by `showBlueWing` to `WorldMapScreen`. `#movebluewing` calls `GameStage.moveBlueWingTo:`, which sends `moveBlueWingTo:` and then `showBlueWing`; the screen's `moveBlueWingTo:` method performs the animation and calls the native `_DLWaitTime` helper. These are world-map presentation operations, not Unit movement. The headless runner validates and records the requested coordinates and selector sequence; it does not change Unit positions, render the Blue Wing, animate it, or wait. Both commands are marked partial.

### `#ignite $unit(name)` / `#ignite $pilot(name)`

`ScriptInterpreter.igniteCommand` resolves a unit and calls `GameStage.unitIgnite:`. The stage method asks its internal effect executor whether the operation can proceed before calling `Unit.doIgnite`. The native `Unit.doIgnite` method calls `makeVisible`, sets effect `19` with `setEffect:`, and invokes the game's wait-time helper.

The headless runner records a request for effect `19`, but does not simulate the internal execution gate, change visual state, render the effect, or wait for its animation. A mounted-pilot reference is resolved to the linked unit. The operation is therefore marked partial.

### Conditional blocks: `#if`, `#elseif`, `#else`, `#endif`

The ARMv7 `ScriptInterpreter.ifStatement` body dispatches the basic noun checks through these `GameStage` methods:

- `$unit(name)` → `GameStage.unitIsLive:` (membership in `liveUnits`);
- `$pilot(name)` → `GameStage.pilotIsAlly:` (membership in `allyPilots`);
- `$flag(name)` → `GameStage.hasFlag:` (membership in the stage flag collection).

The native expression scanner uses comma as AND and colon as OR. It folds the expression as it scans and short-circuits a false AND or true OR, so later terms are not evaluated after the result is determined. A postfix `not` negates its immediately preceding condition. The headless runtime implements those checks and executes nested conditional branches, including `#elseif` selection.

The verified Unit predicates `hpisbelow`, `levelisabove`, and `side` are evaluated using native-derived state. `hpisbelow=N` compares `currentHP * 100 < maxHP * N` (strictly below, so equality is false); maxHP uses the full Unit getter including UnitInfo, UnitUpgrade, pilot level, and equipped-item bonuses. `levelisabove=N` compares the mounted Pilot's level strictly greater than N; a nil pilot contributes level 0. `side` reads the mounted `Pilot.faction`: the native conditional maps `ally` to 0 and `enemy` to -1 (other values map to 1). This is distinct from the `#set side` setter's `enemy` value of 1, and the asymmetry is preserved rather than normalized. The observed `$pilot(name) is $attr(side=ally)` form is dispatched through `GameStage.pilotIsAlly:` and therefore checks ally-roster membership; it does not read or infer `Pilot.faction`. Other Pilot qualifiers (including `side=enemy`), unknown qualifiers such as the scenario typo `hpinsbelow`, and attribute qualifiers on flags remain unsupported. Wildcard-looking `$unit(...)` values in `#if` use exact `GameStage.unitIsLive:` membership and therefore evaluate false unless a Unit literally has that name; the native `ifStatement` path does not call `Noun.matchesUnit:`. The latter wildcard matcher belongs to `#when` event collection. An unsupported active condition stops the section; short-circuited or inactive-branch expressions are not evaluated.

### `#when ... , go N`

The native `ScriptInterpreter.whenStatement` constructs an event object and sets its subject, condition, object, action, and argument. It then calls `GameStage.addEvent:`; that method adds the event to the stage's `eventSet`.

The headless runner retains the parsed subject, predicate, optional object, target section, numeric condition ID (when known), and observed runtime collector method in `GameStageState.event_set`.

The native binary assigns paired predicates `provokedwith=1`, `foughtwith=2`, `missed=3`, `attacked=4`, `killing=5`, and `killed=6`. Their collectors filter `eventSet` by condition ID and test the registered nouns with `Noun.matchesUnit:` before adding matching event objects to the `sceneEvents` queue. The native helper's argument order is non-intuitive: `GameEvent.subject` is tested against the callback's `object` Unit, and `GameEvent.object` against the callback's `subject` Unit. The headless `collect_pair_event(...)` API reproduces this matching and queue insertion for these paired predicates.

The Noun matcher reproduces exact named units, pilot-on-unit references, `any-enemy` / `any-ally`, and `any-<model>` when the needed facts are available. The original `Unit.isEnemyUnit` treats an unpiloted unit as enemy and otherwise asks the mounted Pilot; `Pilot.isEnemy` returns `faction != 0`. Therefore a missing pilot faction causes a fail-closed error rather than an invented classification. `any-<model>` requires an explicit `UnitState.model_name`; the native `Unit.isSameModel:` comparison is case-sensitive. Ambiguous template-pilot references also fail closed. `all-enemy(s)` and `all-ally(ies)` return false in `Noun.matchesUnit:` and are handled by the separate destruction collector.

The separate native collectors use condition IDs `moved=0`, `isdestroyed=7`, and `timeelapsed=8`. `collect_destroyed_events()` mirrors `GameStage.collectDestroyed`: exact and `any-*` unit nouns are checked against the caller-maintained `destroyed_units` collection, while `all-enemies` / `all-allies` are checked against the post-destruction `live_units` collection. The caller must update those collections first; the collector does not simulate damage, death, or unit removal. Missing unit records or unknown factions fail closed.

`GameStage.unit:moveToCell:` first calls `Map.includesUnit:`, which checks membership in `Map.unitList`; it does not use `GameStage.liveUnits` as its movement gate. If present, `GameStage.moveUnit:toCell:` invokes `Map.getShortestPathFromUnit:` to build the movement reachability map. The map method later reconstructs a selected route with `constructBackPath:toCell:` and calls `FieldMapScreen.animateUnit:toCell:duration:` for its resolved steps. At the start of each screen animation call, the binary invokes `Unit.setCellPosition:` for that step; the visual animation is configured afterward. The headless runner models `Map.unitList` separately in `GameStageState.map_units`; `#appear` adds to it, and `#disappear` removes from it. Both `apply_resolved_movement_path(...)` and `apply_backpointer_movement_path(...)` gate on that list.

`Unit.mobility` is reconstructed from its ARMv7 getter. If `bossUnit` is non-null, it delegates to that Unit's `mobility`. Otherwise it adds `UnitInfo.mobility`, `UnitUpgrade.mobility`, `equippedItem.incrementForAbility:3`, and `pilot.activePPLevel:10`. `Pilot.activePPLevel:` returns the signed `ppLevel[index]` byte multiplied by the unsigned `ppFlag[index]` byte. The two 15-byte arrays are embedded in Pilot and begin zeroed for a newly allocated object. `Pilot.allPPUsed` sets `ppLevel[0]` to zero and clears `ppFlag[1..14]`; the headless `#appear` path mirrors those exact mutations. `Unit.movementType` first honors `movementTypeAsBoss` when it is not `-1`; otherwise `movementTypeWithEquipment:` reads `equippedItem.incrementForAbility:4` and uses that value only when it is greater than the UnitInfo base movement type. The movement-type getter does not use pilot PP index 4.

`tools/unit_info.py` contains all 43 static UnitInfo records (0x30-byte stride): `modelName` NSString, unique elemental-type NSString, numeric `elementalType`, six base stat integers, `movementType`, one uninterpreted auxiliary integer, and `unitId`. The native getters confirm `modelName` at record offset `+0`, `uniqueElementalTypeString` at `+4`, `elementalType` at `+8`, `movementType` at `+0x24`, and `unitId` at `+0x2c`. `find_unit_info_for_instance_name()` mirrors `Unit.initWithName:`: exact modelName first, then a prefix match requiring `modelName + '-'` (e.g. `Scout-1` resolves to model `Scout`). The full scenario instance name is preserved on Unit while `model_name` and base stats are resolved from the matched record.

`tools/item_info.py` contains the 29 named item records and their ability ID / increment pairs, plus the separate 32-value ability vector for special item ID 29. Ability IDs 3 and 4 are the mobility and movement-type inputs used by the Unit getters. The recovered names include Celerity Drive (+1 mobility), Lightning Drive (+2), Celestial Feather (Hover), and Celestial Wing (Fly). Unknown equipped item names fail closed unless a verified numeric item ID or explicit mobility increment is supplied.

`tools/pilot_info.py` contains the 34 native Pilot name/common-name entries, all nine signed-short `PilotAbility` values, and the complete 34 × 15 × 5 PP unlock-threshold table. `resolve_pilot_info()` mirrors `Pilot.initWithName:` / `initializeWithPilotId:` for known names: assigns the native ID and ability record, initial will power, zero experience, and PP levels calculated from the native threshold table. `set_pilot_level()` caps the level at 99 and recalculates those PP levels. Doom Pilot (ID 9) and Mad Elemental (ID 33) flags are derived from the native IDs.

`calculate_unit_mobility_map(...)` mirrors the data inputs to `Map.getShortestPathFromUnit:`. It rebuilds the `unitPlaced` byte grid from every `Map.unitList` member's `cellPosition`, requires all those positions to be known, and passes the grid to the native mobility-map propagation. When `mobility` or `movement_type` is omitted, the runtime now derives the missing value using the recovered UnitInfo, equipment, upgrade, pilot PP, and boss rules; callers may still pass explicit values for partial fixtures. `apply_mobility_map_path(...)` applies a selected path only when the destination has positive remaining mobility. These operations update logical positions but do not render animations or simulate sound.

`GameStage.finishTurn` has the native `collectMovedWithUnit:toCell:` call site. It supplies the active Unit and that Unit's current `cellPosition`, so the moved collector evaluates the final position, not every intermediate route cell. `collect_moved_events_for_active_unit()` reads `GameStageState.active_unit` and the Unit's current position, then queues the matches. The caller must invoke this helper only when the corresponding native finish-turn branch is reached; it does not reproduce the remaining turn logic or its branch gates. The native method subsequently calls `flushSceneEvents`; the headless caller must invoke `flush_scene_events(document)` separately after any other modeled turn work. Registered unit/pilot nouns are matched against that Unit, and `$region(x y width height)` or `$pos(x y)` targets are checked against the final cell. The native rectangle check includes its origin and excludes its maximum x/y edges; point targets require exact coordinate equality. The separate native `all-*` movement branch remains unsupported and raises rather than guessing.

### Scenario `#move` execution

The native `ScriptInterpreter.moveCommand` accepts `$unit(actor) $pos(x y)` and `$unit(actor) $unit(target)`. It resolves the actor and destination noun, then calls `GameStage.unit:moveToCell:` or `GameStage.unit:moveToUnit:`. Both GameStage methods check `Map.includesUnit:`, which tests the actor against `Map.unitList`; a live unit that is not attached to the map is not moved. The unit-target form reads the target Unit's current `cellPosition` and forwards that point to the map movement path.

`Map.moveUnit:toEmptyCellNearCell:` leaves an already-empty requested cell unchanged. For an occupied cell, `Map.emptyCellNearCell:` scans Manhattan-diamond rings from radius 1 through 99, testing each ring in the native top/right/bottom/left edge order and choosing the first in-bounds empty cell. The headless `empty_cell_near_cell(...)` helper reproduces this order using a placement grid rebuilt from `Map.unitList`. It then invokes the recovered mobility-map builder and back-pointer decoder; only logical waypoint positions are applied. Animation and move sound are not simulated.

Pass the directory containing the original `.fd` files to `HeadlessScenarioRuntime(map_directory=...)`, or use the CLI option `--maps path/to/maps`. The stage's `#mapfield` header value selects the map file. A missing map file, missing Unit position, or malformed map stops the command rather than teleporting the Unit or guessing a route.


`Map.preparePathFindingForUnit:` calls `clearUnitPlacement`, then `placeAllUnits`, before clearing the 32-bit `cellMobility` and byte `scratchPad` grids. `placeAllUnits` enumerates `Map.unitList`, reads every Unit's `cellPosition`, and marks its byte in `unitPlaced`. `Map.getShortestPathFromUnit:` obtains the Unit's current position, `mobility`, and `movementType`, then seeds the search with `mobility + 1`. The origin receives that score and back-pointer marker `1`.

`Map.buildMobilityMap:mobility:movement:` propagates through the four cardinal neighbours. For a candidate cell, `Map.visitCell:direction:mobility:movementType:` subtracts the cell's cost from the current cell's remaining mobility and updates the destination only when the new remaining value is strictly greater than its previous value. The terrain cost is indexed by `fieldType * 16 + movementType` in `DLFieldInfoTable`; the matrix entries are signed 16-bit values. If the `unitPlaced` byte for a cell is nonzero, the native method substitutes the fixed cost `0x24` (36) instead of reading the normal field type. Accepted cells store their remaining score in `cellMobility`, their predecessor direction in `scratchPad`, and are added to the native `PointQueue`. The PointQueue inserts in ascending priority order, with newer equal-priority entries placed before older ones; the search drains the queue and expands each popped cell using its current `cellMobility` value.

`tools/field_info.py` contains the recovered native `DLFieldInfoTable`: 37 terrain records, in native fieldType order, with their two-character field codes, resource/display names, and ten signed-short record values. `FieldInfoController.shortNames` builds an array in this same 37-record order, and `cellTypeOfShortName:` resolves scenario map codes to the native fieldType index. `parse_field_type_grid()` in `tools/validate_maps.py` performs that mapping for a complete `.fd` file and returns a row-major `FieldTypeGrid` whose `field_types` can be passed directly to `build_mobility_map()`. The first three signed-short values in each record are the path costs selected by `Unit.movementType`. `ImageManager.movementTypeIcon:` indexes the three movement icons in order: `0=Walk`, `1=Hover`, `2=Fly`. The remaining record values are field properties, not additional path-cost modes.

`tools/mobility_map.py` now uses these extracted costs by default; callers can still inject a replacement three-value row per fieldType for focused tests. The native table stride is 16 signed shorts per field type, but only the first three slots are valid movement modes. The module validates movement type values 0..2, models occupied cells with native cost `36`, and returns both the remaining-mobility grid and native back-pointer bytes. `build_unit_placement_grid(...)` mirrors `clearUnitPlacement` / `placeAllUnits`: it creates a fresh byte array and marks every provided Map.unitList position, rejecting unknown or off-map cells.

`Map.constructBackPath:toCell:` decoder reads one byte per cell from its predecessor grid. Marker `1` is the origin; values `2`, `3`, `4`, and `5` step to predecessor cells at `(x-1,y)`, `(x,y-1)`, `(x+1,y)`, and `(x,y+1)`, respectively. It writes these direction bytes while walking backward from the destination. `Map.moveUnit:toCell:` then consumes the bytes in reverse order to step forward from the unit's origin. `reconstruct_backpointer_path(...)` reproduces that decoding and returns forward waypoints, excluding the origin and including the destination. `apply_backpointer_movement_path(...)` feeds those waypoints into the same logical position updates. It validates bounds, the origin marker, malformed codes, incomplete chains, and cycles rather than following an invalid grid indefinitely. This only decodes a predecessor grid that another layer has already built.

`collect_timeelapsed_events(time_tick)` mirrors the native `GameStage.timeElapsed` countdown step. The ARMv7 code reads `GameStage.timeTick`, subtracts that delta from the remaining numeric value stored in the `$time(N)` subject noun, writes the result back through `Noun.setValue:`, and adds the event to `sceneEvents` when the remaining value is zero or below. The caller supplies the measured delta; this API does not create a clock or assume wall-clock units. The separate `Unit.timeElapsed:` method updates unit action timing and is not part of this event collector. The runtime scheduler now supplies that delta automatically and flushes due events at the native call site rather than requiring callers to invoke the collector manually.

The battle callback `processKillWithSubject:object:` has a separately reconstructed sequence. The ARMv7 body calls `collectKillingWithSubject:object:`, then `flushSceneEvents`, then `crashUnit:` for the callback's second argument, and finally `collectKilledWithSubject:object:`. `crashUnit:` delegates the visual crash callback and then invokes `killedUnit:`. The latter adds the Unit to `destroyedUnits`, issues the `unitGotDestroyed:` effect request, and removes the Unit from `liveUnits`.

`process_kill_with_subject_object(document, subject_unit_name, object_unit_name)` connects that verified order to the existing pair matcher and flush dispatcher. It does not calculate hit chance or damage, and it records rather than renders the crash / destroyed effects. The post-crash `killed` registration is queued after the first flush, so it is dispatched on the next flush; that later flush also runs `collectDestroyed` against the now-updated destroyed/live collections.
`flush_scene_events(document)` mirrors the native event-dispatch loop. It first calls the destruction collector, then iterates a snapshot of `eventSet` and acts only on registrations also present in `sceneEvents`. Action `0` runs the target section named by the event argument; action `1` adds the argument to `GameStage.flagSet`. Before each action, the dispatcher removes `sys_preserveevent`; after the action, if the target section has re-added that flag, the event registration is retained. The flag remains set until the next event dispatch clears it. Otherwise the event is removed from `eventSet`. The loop repeats while queued scene events remain.

The native `eventSet` and `sceneEvents` are `NSMutableSet` collections with unspecified enumeration order. The headless implementation uses a source-ordered snapshot for deterministic tests and adds a bounded dispatch-cycle guard. Unit base stats, known pilot abilities/PP progression, scenario-set movement attributes, terrain costs, and occupancy are reconstructed for the embedded definition tables; unknown definitions/items/attributes remain fail-closed or raw. Map animation is not simulated. Timer deltas are caller-supplied; this code does not yet create a real clock or simulate combat or full turn progression. Unknown predicate spellings such as `foughtwithdb` and the misspelled `isdestoryed` remain stored without reinterpretation.

### `#earn $item(name) ...`

`ScriptInterpreter.earnCommand` repeatedly calls `getItem` to collect the consecutive item references and, when at least one resolves, passes the temporary array to `GameStage.addItems:`. The latter reaches `GameStage.addItem:`. That method calls `Item.isEquipment`: equipment IDs 15–29 are added only when the bag does not already contain that item; non-equipment items are appended without this deduplication. Consequently consumables (IDs 0–14) can stack, while duplicate equipment including Divine Blessing (ID 29) is ignored.

The regular item names resolve through `tools/item_info.py` (IDs 0–28). `Divine Blessing` is the separately encoded special item ID 29 and uses the extracted 32-entry ability vector; it is not incorrectly forced into the ordinary 16-byte `ItemInfo` table. The supplied scenario string `Repair Unit` has no matching embedded Item name, so the headless interpreter mirrors the native `getItem` loop termination at that reference rather than inventing a bag entry; later item references on that same directive are not read. The JSON state summary now exposes the ordered `GameStage.itemBag` contents. The native acquired-item popup (`showItemMessage:` and touch wait) is not rendered, so `#earn` records are marked partial even though the logical inventory update is modeled.

### Adjusted HP and critical-roll calculation

Two more native attack-result leaves are recovered from the ARMv7 executable:

- `Unit.adjustedHP:` at `0x10650` reads `minHP` and `currentHP`, adds the signed delta, clamps upward to `minHP`, and clamps downward to the derived `maxHP`. This is a getter and does not change `currentHP`.
- `Unit(Battle).criticalRatioWithWeapon:againstUnit:` at `0x28c38` obtains both Units' mounted Pilots, reads their `effectiveWavePower`, adds the quartered difference to the weapon record's raw signed field at `+0x14`, then clamps with the attacker's `Pilot.minCritical` as the lower bound and 25 as the upper bound. `Pilot.effectiveWavePower` is the native `PilotInfo.wavePower + Pilot.willPower` getter. ARM performs the two successive signed divisions by two toward zero.
- `Unit(Battle).rollCriticalWithWeapon:againstUnit:` at `0x290e0` calls `DLRollDice(100)`; the native helper is `arc4random() % 100`, so the value is 0..99. Critical succeeds strictly when `criticalRatio > dieRoll`.

`tools/attack_result.py` now exposes `adjusted_hp(...)`, `critical_ratio_with_weapon(...)`, and deterministic `roll_critical_with_weapon(..., die_roll)`. All three are standalone, and the critical methods support only the extracted Tianerx Optimus weapon table; unknown weapon sets and incomplete pilot data fail closed. Tests cover both HP clamps, signed arithmetic, weapon modifier and Pilot minimum/25 maximum, nil-Pilot Objective-C behavior, and the zero-based strict critical roll.

**Boundary:** this does not yet reconstruct the full `calculationWithWeapon:againstUnit:counterWeapon:` damage formula, critical-damage multiplier application, counterattacks, elemental modifiers, or the `#attack` call path.

### Dynamic WeaponInfo copy: `Unit.weaponInfo:againstUnit:`

The native method begins at ARMv7 `0x10ee4` and returns a modified copy of a 0x40-byte WeaponInfo record. The static records for all 43 UnitInfo IDs are now extracted, and `weapon_info_against_unit(...)` applies the dynamic copy rules against the attacker's actual native table:

- `+0x04` / `values[0]`: base weapon power + Unit.attackAdjust + a mounted-Pilot level contribution. Non-mechanical Units add `10 * Pilot.level`; `Unit.isMechanicalUnit` is true exactly for UnitInfo ID 15 and IDs greater than 28, and those Units add `10 * floor(Pilot.level / 2)`.
- For ordinary records (nonzero signed `+0x08` marker): `+0x0c` / `values[2]` adds `activePPLevel:9` only when the original word is greater than 1; byte `+0x3d` / `flags[1]` becomes 1 when `activePPLevel:12` is nonzero; `+0x1c` / `values[6]` becomes zero when `activePPLevel:14` is nonzero; and `+0x24` / `values[8]` is replaced by the current ammo slot.
- Area records bypass those ordinary PP/ammo substitutions. Their ID is the signed `+0x0c` word. ID 0 uses the Arch Thunder class-global aim point and `archThunderAttackRange`; IDs 4, 5 and 7 use the byte lookup table at VA `0x6b8c0` and scale power by Manhattan distance from the attacker's cellPosition to the target cellPosition; IDs 1–3 and 6 keep the dynamically adjusted base power. The native shape factory still returns nil for ID 7.

All other words and byte flags are copied unchanged. This is a getter and does not mutate the static WeaponInfo table or Unit state. `tools/weapon_info.py` embeds all 151 records and the 43 native ID slices; `tools/combat_calculation.py` consumes those slices for dynamic copies and elemental adjustment.

### Native ordinary attack calculation

The ordinary path of `Unit(Battle).calculationWithWeapon:againstUnit:counterWeapon:` begins at ARMv7 `0x28cf8`. It fills a 0x1c-byte, seven-field `AttackCalculation` record. The current headless helper supports Tianerx Optimus WeaponInfo entries 0–5. Arch Thunder entry 5 uses its separate target-position / aim-point branch in `weaponInfo:againstUnit:`; callers pass the class-global aim point as `aim_point` or leave the default state value.

The method obtains the attacker's and defender's cell terrain through the attacker's Map. The attacker/defender field records contribute:
- signed short `FieldInfo +0x16` (`raw_values[9]`) to the damage and hit base;
- elemental terrain values at `FieldInfo +0x0a + elementalType*2`, represented as `raw_values[1 + UnitInfo.elementalType]`.

The native damage channels are reconstructed in this order:

1. Build the signed damage term from attacker Pilot `offensePower` + attacker `effectiveWillPower` - defender field `raw_values[9]` + attacker `effectiveWavePower` + 10 × `Unit.elementalAdjust:ofWeapon:` - defender Pilot `defensePower` - defender `effectiveWillPower`.
2. Multiply by adjusted WeaponInfo attack power and divide by 100 using signed ARM truncation toward zero.
3. Apply the PP multiplier: `normalPre = trunc(baseDamage * (100 + 20 * (attackerPP2 - defenderPP3)) / 100)`. `criticalPre` is signed `trunc(normalPre * 5 / 4)`.
4. Subtract defender `Unit.armor` only when WeaponInfo byte `+0x3c` is zero. Then subtract `Unit.effectiveBarrier` from both channels.
5. Apply the terrain difference separately to normal and critical damage: `channel += trunc(channel * (attackerField[1 + attackerElement] - defenderField[1 + defenderElement]) / 5)`. Both final channels are clamped to zero or above.

`Unit.effectiveBarrier` at `0xf260` returns the ordinary Unit.barrier when no Pilot is mounted; otherwise it returns signed `trunc(Unit.barrier * Pilot.effectiveWavePower / 100)`. Here `effectiveWavePower` is PilotInfo wave power + current Pilot will power, not pending will-power change.

The native hit chance starts with WeaponInfo `values[3] + 75 - defenderField.raw_values[9] + attackerPilot.accuracy - defenderPilot.dexterity`. It adds the difference between attacker and defender stat terms, where each term is `trunc((trunc(Unit.power * Pilot.effectiveWavePower / 100) + Pilot.effectiveWillPower) / 3)`. It then adds `20 * (attackerPP0 - attackerPP1) + 10 * attackerPP2`, and clamps the final chance to 5..95.

The `counterWeapon` argument has two exact modifier branches:
- `-3`: double hit chance and divide both nonnegative damage channels by two.
- `-2`: divide hit chance by two using signed truncation, and scale both nonnegative damage channels by ceil(5/4).

The returned native fields are preserved:
| Offset | Meaning |
|---|---|
| `+0x00` | Normal damage after armor/barrier/terrain/counter adjustment |
| `+0x04` | Critical damage after the same adjustments |
| `+0x08` | Hit chance |
| `+0x0c` | Pre-mitigation normal damage |
| `+0x10` | Pre-mitigation critical damage |
| `+0x14` | Defender effectiveBarrier |
| `+0x18` | WeaponInfo byte flag `+0x3c` |

`tools/combat_calculation.py` exposes `calculate_attack_with_weapon(...)` against the attacker's resolved native WeaponInfo table (all 43 UnitInfo IDs). `attack_result_with_weapon(...)` composes the hit roll, critical result, projected HP and EXP record for those tables; it remains a pure result builder and does not mutate live HP, resources, Pilot EXP or event queues. The ordinary scripted event-movement/Battle route is still limited to Tianerx Optimus weapons 0..4. Generic event-area commands use this shared AttackResult builder and their separate direct HP/kill consumer, not `Battle.applyAttackResult:`.

### Native per-weapon attack expectation: `attackExpectationWithWeapon:againstUnit:isCounter:`

The native method begins at ARMv7 IMP `0x28885`. It calls the existing `calculationWithWeapon:againstUnit:` path (ordinary calculation sentinel `counterWeapon=-1`) and derives a binary64 expectation value from the normal-damage and hit-chance words.

The three accuracy getters use the same four-row signed-int table at VA `0x6b908`, indexed by the attacking Unit's `attackType`. Each row is `(excellentAccuracy, goodAccuracy, poorAccuracy)`:
- attackType 0: (95, 90, 50)
- attackType 1: (90, 80, 40)
- attackType 2: (85, 70, 30)
- attackType 3: (70, 50, 15)

The native score formula is:
1. Start with `normalDamage` and the calculated hit chance.
2. If `defender.hp <= normalDamage`, classify the attack as lethal: add the attacker's `maxHP` to normal damage; multiply that combined value by 10 when `isCounter == NO`, otherwise leave it at ×1; and double the hit chance.
3. Choose an accuracy weight from the attacker's attackType profile: 1.5 when hit chance is at least excellentAccuracy, 1.2 when at least goodAccuracy, 1.0 when at least poorAccuracy, otherwise 0.5.
4. Calculate `(weightedHitChance × accuracyWeight) × damageValue` in binary64, preserving the native floating-point operation order.

`tools/combat_calculation.py` now exposes `unit_attack_accuracy_thresholds(...)`, `unit_attack_accuracy_expectation_multiplier(...)`, and `attack_expectation_with_weapon(...)`. The helper is a pure per-weapon scorer: it reuses `calculate_attack_with_weapon(..., counter_weapon=-1)`, includes the lethal-hit reward and the counter/non-counter distinction, and does not change HP, ammo, EN, Will or stage state. Five tests cover all four accuracy profiles, the four multiplier bands, nonlethal score, the tenfold non-counter lethal reward, the counter lethal reward and invalid inputs.

Historical note from the per-weapon scorer checkpoint. The later sections now document both `Map.battleExpectationOfUnit:atPosition:moved:` and the outer `Map.battleExpectation:` sweep. The PP9/PP10/PP12 helper still accepts an evaluator callback; callers can now supply `evaluate_native_map_battle_expectation(...)`, but `runNonPlayerTurn` has not yet been wired to call it automatically.

Paired CI on code/test head `fa8db4843552d32b5671ec0641b7011b2afcb3c2`: push [#1297](https://github.com/metastigma-translations/Eustrath/actions/runs/47671884858) and pull_request [#1298](https://github.com/metastigma-translations/Eustrath/actions/runs/47671890034) both passed **604 tests** and `python -m compileall -q tools tests`.

### Native AttackResult consumer: `attackResultAgainstUnit:withWeapon:calculation:`

The native method begins at ARMv7 `0x2791c`. It zero-initializes a 0x30-byte AttackResult, copies the seven words of the 0x1c-byte AttackCalculation into offsets `+0x14..+0x2c`, then calls `rollCriticalWithWeapon:againstUnit:`:
- when critical is false, `AttackResult.damage` is calculation `+0x00` and the selected raw damage word at AttackResult `+0x20` is calculation `+0x0c`;
- when critical is true, `AttackResult.damage` is calculation `+0x04` and AttackResult `+0x20` is calculation `+0x10`;
- the other copied tail values remain in place, including the hit-chance word at AttackResult `+0x1c`, defender `effectiveBarrier` at `+0x28`, and the weapon flag word at `+0x2c`.

It then calls defender `Unit.adjustedHP:` with the negative selected damage and stores the returned projected HP at `+0x04`. The method sets hit byte `+0x10` to true, critical byte `+0x11` to the critical-roll result, and destroyed byte `+0x12` when the returned HP is not positive. Experience and level remain zero at this point; later battle-result processing fills them.

`tools/attack_result.py` exposes this call as `attack_result_against_unit(..., die_roll)`. The critical die is injected for reproducible tests. The method is called only after the separate hit chance succeeds: it does not itself roll/check hit chance, perform the counterattack sequence, mutate the defender's live `current_hp`, or dispatch kill events. The returned `AttackResult` now preserves the copied words at `+0x14`, `+0x18`, `+0x1c`, `+0x20`, `+0x24`, `+0x28`, and `+0x2c`.

### Complete ordinary attack-result wrapper: `attackResultWithWeapon:againstUnit:counterWeapon:`

The native method begins at ARMv7 `0x29244`. It first builds the AttackCalculation at AttackResult offset `+0x14`, calls `DLRollDice(100)`, and compares the zero-based 0..99 result with the calculation hit chance at `+0x1c`. The branch at `0x292aa` is a miss when `dieRoll >= hitChance`; therefore a hit requires strict `dieRoll < hitChance`.

On a miss, the top-level AttackResult fields stay zero: damage, projected HP, experience, level, hit, critical, and destroyed. The seven calculation words remain in the nested calculation at `+0x14..+0x2c`. It does not call `attackResultAgainstUnit:withWeapon:calculation:`, and therefore does not roll critical.

On a hit, the method calls the previously reconstructed AttackResult consumer. It then calculates target-dependent experience and a projected attacker Pilot level:
- Read the defender Unit's `unitExp` getter. ARMv7 `Unit.unitExp` at `0xde68` reads UnitInfo record `+0x28` (the field previously retained as `auxiliary_0`).
- Read the defender Pilot's `pilotExp` getter. ARMv7 `Pilot.pilotExp` at `0xb600` reads the signed-short PilotAbility field at `+0x10`.
- Let `diff = defenderPilot.level - attackerPilot.level`. If `diff >= 0`, raw experience is `unitExp + trunc((diff + 2) * defenderPilot.pilotExp / 3)`. If `diff < 0`, raw experience is `trunc((unitExp + defenderPilot.pilotExp) / (1 - diff))`.
- If the AttackResult destroyed flag is false, divide the raw value by five using signed truncation toward zero. If destroyed is true, award the full raw value. In both cases the award is `max(10, value)`.
- ARMv7 `Pilot.levelAfterExperience:` at `0xc24c` returns `min(100, currentLevel + trunc((currentExperience + adjustedGain) / 1000))`, where `adjustedGain = awardedExperience + trunc(awardedExperience * activePPLevel:6 / 2)`. This is a projection getter; it does not mutate Pilot.level or Pilot.experience. The later `Pilot.addExperience:` path applies that PP6-adjusted gain to live Pilot experience, calls `setLevel:clearExp:NO` when the accumulated total reaches 1000, caps the stored level at 99, and retains the remainder as current experience.

`tools/attack_result.py` exposes the deterministic composition as `attack_result_with_weapon(..., hit_die_roll, critical_die_roll, counter_weapon)`. The hit die is required; the critical die is required only after a hit. It supports the five ordinary Tianerx Optimus weapons and the verified calculation values `counterWeapon=-1/-2/-3`. Both hit and critical outcomes are injectable so tests can reproduce the native branch boundaries exactly.

**Boundary:** `attack_result_with_weapon(...)` returns a native projected AttackResult; it does not itself mutate live Unit HP, consume resources, mutate actual Pilot EXP/level, or dispatch kill events. The ordinary event-Battle route consumes it through its separate Battle flow. Generic scripted event-area IDs1..6 consume it through `HeadlessScenarioRuntime.process_generic_event_area_target(...)` and the connected outer area-command loop; the Arch Thunder wrapper `area_attack_result_with_weapon(...)` remains the separate ID0 caller.

### Native Battle result application: `Battle.applyAttackResult:by:target:`

The native method starts at ARMv7 `0x27d90`. Its argument order supplies the AttackResult, attacking Unit, and target Unit. It performs these operations in sequence:

1. Send `adjustHP:` to the target with negative `AttackResult.damage`. `Unit.adjustHP:` updates live `currentHP` using the `adjustedHP:` bounds already reconstructed.
2. Read the attacking Unit's mounted Pilot and send `addExperience:` with the address of the AttackResult experience word. `Pilot.addExperience:` scales the award by PP6 (`gain + trunc(gain * activePPLevel:6 / 2)`), writes the adjusted award back into the AttackResult, adds it to Pilot experience, and calls `setLevel:clearExp:NO` whenever the total reaches 1000. The experience remainder is retained, and the returned level replaces AttackResult.level.
3. The level setter caps stored Pilot level at 99 and recalculates all 15 PP levels. It refills the mounted Unit's HP and EN only when each resource was full before the level transition; partially depleted values are preserved.
4. If the AttackResult destroyed byte is set, the method sends `incrementKillCount` to the attacking Pilot.

The headless `apply_attack_result(...)` helper commits those effects to RuntimeState. Its six focused tests cover target HP, PP6-adjusted gain, level transition and cap, PP recalculation, the conditional full-resource refill, kill-count increment, nil-Pilot behavior and fail-closed inputs.

**Boundary:** this is the result-consumer method only. It does not run `Battle.finishBattle`'s later event collection, destruction dispatch, complete counter/area orchestration or scenario `#attack` caller. `Unit.usedWeapon:` resource costs are also still a separate helper and are not sequenced into this operation.

### Native scene-finished result order: `Battle.battleSceneFinished`

The native method starts at ARMv7 `0x27ccc`. It performs two result-consumer calls in this order:

1. Always call `applyAttackResult:by:target:` with `Battle.attackResult`, `Battle.attackUnit`, and `Battle.opponentUnit`.
2. Read `Battle.opponentCountered`. Its getter at `0x27750` tests the sign bit of the first word in `Battle.counterResult` using `MVN` followed by logical shift-right 31; therefore it is true when `counterResult.damage >= 0`. If true, call `applyAttackResult:by:target:` again with `Battle.counterResult`, `Battle.opponentUnit`, and `Battle.attackUnit` (the reverse direction). A negative first word is the no-counter sentinel; zero is still a present counter-result branch.

`apply_battle_scene_results(...)` models the primary/counter result consumer and returns separate application records. Four tests cover the negative sentinel, the zero-damage counter branch, reverse attacker/target order, and an unknown counter-result word.

### Native Battle.battleSceneFinished GameStage tail

After the main and optional reverse-counter `applyAttackResult:by:target:` calls, the native method reads the signed byte `Battle.isEvent` at instance offset `+0x74`. If the byte is zero (ordinary battle), it calls `GameStage.setDidAttack:YES`; if nonzero (event battle), it skips that setter and leaves the existing `didAttack` value untouched. It then always calls `GameStage.signalTurnFinished`.

`GameStage.signalTurnFinished` calls `_DLWaitTime` for the battle-screen transition, then sends `signal` to `turnFinishedCondition`. `BooleanCondition.signal` locks its `NSCondition`, sets its predicate byte to `YES`, signals the condition, and unlocks. `GameStage.prepareWaitingTurnFinished` calls `BooleanCondition.prepareWaiting`, which resets the predicate to `NO` before the next wait.

`finish_battle_scene()` composes this tail with `apply_battle_scene_results(...)`: apply main and optional counter results, set `GameStageState.did_attack` only for non-event battles, then set `turn_finished_condition_signaled` and record the native signal request. `prepare_waiting_turn_finished()` models the predicate reset. Five regression tests cover ordinary/event behavior, didAttack preservation, unconditional signal, counter application before signaling, reset and fail-closed unknown event state. The headless runner records the signal and its predicate; it does not simulate `_DLWaitTime`, actual threads, or `NSCondition` blocking.

### Native Battle.finishBattle event outcome branch

`Battle.finishBattle` begins at ARMv7 `0x279e4`. Its first event-outcome branch reads the primary `AttackResult.destroyed` byte at `+0x12`:

1. If the primary result is destroyed, immediately call `GameStage.processKillWithSubject:object:` with attackUnit as subject and opponentUnit as object. This takes precedence over checking a counter result.
2. Otherwise evaluate `Battle.opponentCountered` from the signed first word of `counterResult` (`damage >= 0`). If no counter result exists (negative sentinel), continue with only the primary result. If a counter exists and its `destroyed` byte is true, call `processKillWithSubject:object:` in reverse order (opponentUnit → attackUnit).
3. If neither result is destroyed, call `collectAttackedWithSubject:object:` or `collectMissedWithSubject:object:` according to the primary result's `hit` byte. When countered, perform the same hit/miss selection for `counterResult` in reverse Unit order.
4. Always call `collectFoughtWithSubject:object:` with the original attackUnit → opponentUnit pair after the destruction / hit-miss branch.

`process_battle_finish_events(document)` reproduces this branch using the current event collectors. Destroyed branches reuse `process_kill_with_subject_object(...)`, which performs native `killing` collection, pre-kill scene-event flush, crash/killedUnit collection changes, and `killed` collection. The helper validates the fields needed by its selected branch before queuing callbacks. Seven regression tests cover primary hit/miss, counter hit/miss in reverse direction, primary-destruction priority, reverse counter destruction, unconditional `foughtwith` ordering, and fail-closed unknown result flags.

**Boundary:** this event helper is composed by `HeadlessScenarioRuntime.finish_battle(document)` below; on its own it only selects/queues event callbacks and does not apply target HP (that occurs in the later battle-scene result consumer).

### Native Pilot battle PP use: `Pilot.battlePPUsed`

The native method starts at ARMv7 `0xbc7c` and sends `clearPPFlags:count:` with the integer vector at data address `0x90584` and count `9`. The exact nine indices are `[0, 1, 2, 3, 4, 6, 9, 12, 14]`; they are not the continuous range `0..8`. `Pilot.clearPPFlags:count:` clears each corresponding byte in the 15-entry PP flag array and does not change `ppLevel`. All supplied indices are within the native 0..14 range.

`pilot_battle_pp_used(...)` mirrors this leaf using `PILOT_BATTLE_PP_USED_INDICES`; `clear_pilot_pp_flags(...)` validates the complete flag array and index vector before mutation. Three focused tests cover the exact slot vector, preservation of PP levels and untouched flags, and fail-closed malformed input. This method is now called by `apply_battle_pilot_pp_usage(...)` as part of the composed `finish_battle(document)` operation.

### Native Will adjustment: `GameStage.adjustWillAfterAttackBy:target:result:`

The native method starts at ARMv7 `0x1b324`. It changes only the mounted Pilots' pending `willPowerChange`, using `Pilot.willDeltaForTrigger:` at `0xbaf4`. That getter indexes a native 34-Pilot × 11-trigger signed-32-bit table at data VA `0x6ad40`; the full table is extracted in `tools/battle_finish.py`.

Trigger selection is exact:

- Destroyed result: trigger 7 for the attacking Unit's Pilot; then scan the current `GameStage.liveUnits`, excluding the attacker, and apply trigger 8 to every other Unit for which `Unit.isAllyUnit:` returns true. The native ally test compares the mounted Pilots' `faction` values directly; a missing Pilot on either Unit yields false.
- Nonzero damage: a noncritical result applies triggers 1 (attacker) and 5 (target); a critical result applies 2 and 6.
- Zero damage: apply trigger 0 to the attacker, then trigger 4 to the target on hit or trigger 3 on miss.

`apply_battle_finish_will_adjustments(...)` applies the primary result first, then applies the counter result in reverse Unit order when `opponentCountered` is true. It uses signed 32-bit wrap for the pending delta and does not change current Pilot Will. Eleven focused tests cover table extraction/lookups, all trigger branches, faction filtering, missing Pilots, fail-closed state, and 32-bit wrap.

### Native temporary battle item return

`GameStage.crashUnit:` reads and returns the destroyed object's `Unit.storedItem` before invoking `killedUnit:`; `processKillWithSubject:object:` returns that Item to its caller. The native `Battle.finishBattle` code passes the selected stored Item to `GameStage.addTempItem:`. `GameStage.tempItemBag` is an `NSCountedSet`: consumables (Item IDs 0–14) can occur multiple times, while equipment (IDs 15–29) is inserted only when absent. The headless state represents this counted collection as `GameStageState.temp_item_bag`, preserving duplicate consumables and the equipment uniqueness rule; the acquired-item popup is only recorded as a native UI request.

### Composed Battle.finishBattle state transition

`HeadlessScenarioRuntime.finish_battle(document)` composes the verified state-changing portion of ARMv7 `Battle.finishBattle` (`0x279e4..0x27c7c`) in native order:

1. Run the event-outcome branch: primary destruction first, otherwise reverse counter destruction or the correct main/counter `attacked` / `missed` callbacks, then unconditional `foughtwith`. A destruction path reuses `processKillWithSubject:object:` and captures its returned stored Item.
2. For a player-controlled attacking Pilot, copy counter-result EXP and level into the main AttackResult when a counter exists. When the counter result destroyed the attacking Unit, set the main result EXP word to `-1` to suppress the experience display. Otherwise request `FieldScreen.setExperience:` only for positive EXP. Actual Pilot experience is still committed later by `Battle.applyAttackResult:by:target:`.
3. Send the returned stored Item through `GameStage.addTempItem:` using the counted-bag rules above.
4. Apply Will triggers for the primary attack and, when present, for the reverse counter result.
5. Call `battlePPUsed` for attacker then opponent Pilot, followed by `consumeTempActPPsCost` for attacker then opponent Pilot.

The 346-test suite includes 11 Will-table/trigger tests, six temporary-item transfer/counting tests and five composed finishBattle tests, plus the previous event, attack-result, scene-result and PP regression suites.

**Boundary:** this composes the state changes in `Battle.finishBattle`, but does not itself execute the later `Battle.battleSceneFinished` result consumer (live target HP and actual Pilot EXP/level application), resource costs from `Unit.usedWeapon:`, later GameStage turn-finished signaling, or the full scenario `#attack` call path. Crash, acquired-item and experience UI/animations are recorded as requests, not rendered.

### Native temporary action PP cleanup: `Pilot.consumeTempActPPsCost`

The native loop starts at ARMv7 `0xbd10`. It visits all 15 indices in order. When `ppFlag[index]` is nonzero and the signed `ppLevel[index]` byte is zero, it obtains `+[Pilot abilityCost:](index)`, adds the negative cost to `Pilot.willPowerChange`, and writes the zero PP-level byte back into that PP flag. A nonzero PP level leaves the corresponding flag and pending will unchanged. The `+[Pilot abilityCost:]` implementation at `0xb730` indexes the 15-entry table at data address `0x8d9cc`, reading the 32-bit cost at record offset `+0x08`; extracted costs by index are `[1, 1, 2, 2, 2, 5, 3, 4, 3, 2, 2, 5, 4, 9, 5]`.

`pilot_consume_temp_act_pps_cost(...)` mirrors this behavior; `pilot_ability_cost(...)` exposes the validated table lookup. The composed `apply_battle_pilot_pp_usage(attacker_pilot, opponent_pilot)` reproduces the four calls at `0x27c24..0x27c70`: `battlePPUsed` on attacker then opponent, followed by `consumeTempActPPsCost` on attacker then opponent. Nil Pilot messages are no-ops, and both Pilot records are prevalidated before state mutation. Nine focused tests cover the ability-cost table, conditional slot consumption, preserved active PP, nil Pilot, shared-Pilot idempotence, call ordering and fail-closed input.

**Boundary:** this documents one leaf inside the composed `Battle.finishBattle` state transition. The experience/temp-item/Will branches are now integrated with this PP tail by `HeadlessScenarioRuntime.finish_battle(document)`; the later `GameStage` turn signaling remains separate.

**Boundary:** the scene-finished result consumer and its `didAttack` / turn-condition tail are now modeled. The subsequent GameStage `waitTillTurnFinished`, active-unit selection, and full turn loop remain outside this method; neither is scenario `#attack` integration.

### Native effective Pilot PP

The ARMv7 `Pilot.effectivePP:againstPilot:` method at `0xcc04` reads the opposing Pilot's `activePPLevel:4` and the receiver's `activePPLevel:4`, computes `max(0, opposingPP4 - ownPP4)`, then subtracts that penalty from the receiver's `activePPLevel:index + activePPLevel:5`. The final value is clamped at zero:

```text
max(0, ownPP[index] + ownPP[5] - max(0, opposingPP[4] - ownPP[4]))
```

This direction is significant: excess PP4 on the opposing Pilot lowers the receiver's effective PP; excess PP4 on the receiver does not create an additional bonus. Nil Objective-C receivers return zero, and a nil opposing Pilot contributes zero PP4.

`tools/combat_calculation.py` exposes the getter as `effective_pp_against_pilot(...)`, using the existing native `active_pp_level(...)` implementation for each PP lookup. Unknown named Pilots and malformed indices fail closed. Focused tests cover the subtraction direction, lower clamp, nil behavior, and unresolved state.

### Native elemental adjustment lookup

The ARMv7 `Unit.elementalAdjust:ofWeapon:` method begins at `0xdf64`. It reads the Unit's WeaponInfo pointer, advances by `weaponIndex * 0x40`, then indexes the five signed-int values beginning at record offset `+0x28` with `elementalType * 4`. The defender's `Unit.elementalType` getter reads the integer stored in its native UnitInfo record at offset `+0x08`; the valid native type range is 0..4.

`tools/combat_calculation.py` exposes this as `elemental_adjust_for_weapon(state, attacker, defender, weapon_index)`. The original static records for all 43 unit IDs are now decoded, but this dynamic lookup still intentionally accepts only the Optimus table until generalized combat-calculation tests are added. It resolves the defender's UnitInfo elemental type and reads the matching value from WeaponInfo `values[9..13]`. The return is an isolated lookup and does not mutate state or infer a damage formula.

**Boundary:** this identifies one exact input to `calculationWithWeapon:againstUnit:counterWeapon:` but does not calculate initial damage, hit chance, terrain/stat scaling, critical damage, or counterattacks.

### Positive-damage override: `Unit(Battle).adjustAttackResult:againstUnit:toDamage:`

The native method begins at ARMv7 address `0x278d0`. It receives an existing 0x30-byte AttackResult, the defending Unit, and a replacement damage integer. The caller at `Unit(Battle).attackResultWithWeapon:againstUnit:damage:` (`0x29104`) invokes this method only when the supplied damage object's `intValue` is greater than zero.

The method performs these confirmed mutations:

1. Compute `delta = replacementDamage - currentResult.damage`.
2. Replace `AttackResult.damage` at offset `+0x00`.
3. Write the raw word at `+0x20` as `replacementDamage + AttackResult[+0x28] + defender.armor`. The consumer path now establishes that `AttackResult[+0x28]` is the defender's `effectiveBarrier` copied from AttackCalculation; the helper still retains the native offset-based field name.
4. Subtract the same damage delta from the already-calculated result HP at `+0x04`.
5. If the adjusted HP is not positive, set the destroyed byte at `+0x12` and clamp result HP to zero; otherwise clear the destroyed byte.

This is an adjustment of the result record, not a second application of damage to the Unit's live `current_hp`. The current HP is applied by a later battle/result path. The armor term uses the same derived `Unit.armor` getter already reconstructed in `tools/unit_movement_stats.py`.

`tools/attack_result.py` exposes this exact positive-damage result adjustment as `adjust_attack_result_to_damage(...)`. It preserves signed 32-bit ARM arithmetic, requires the raw `+0x28` word rather than inventing a default, and commits only after every input is known. Tests cover damage increases/decreases, HP adjustment, destruction/clamping, unchanged hit/critical/experience fields, and fail-closed missing inputs.

**Boundary:** this does not calculate the initial damage, hit chance, critical chance, counterattack, elemental effect, area attack, or live Unit HP update. It is not connected to scenario `#attack` and does not make the combat subsystem complete.

### Native scripted attack: `#attack` and event battle routing

The original ARMv7 executable distinguishes a scripted attack from the active Unit's normal turn attack. The scenario directive is parsed by `ScriptInterpreter.attackCommand` at `0x4c58`; its fourth script reference `$hit(n)` is passed as the object argument named `damage:` in `GameStage.unitAttack:opponent:weapon:damage:` (`0x16cfc`). The 57 original encrypted scenario files were decrypted from the supplied archive; they contain 10 `#attack` directives, all using `$unit(attacker) $unit(target) $weapon(index) $hit(value)`.

Native order:

1. `unitAttack:opponent:weapon:damage:` calls `prepareWaitingUserTouch`.
2. It checks attacker and target against `liveUnits`. Only if both are still live does it dispatch `eventAttackBy:opponent:weapon:damage:` through the script execution mechanism. It then calls `waitForUserTouch` and executes `finishEventAttack`.
3. `eventAttackBy:opponent:weapon:damage:` distinguishes area weapons with `Unit.isAreaWeapon:`.
   - Ordinary weapon: `Map.moveUnitForEventAttackBy:opponent:weapon:` -> `Unit.attackResultWithWeapon:againstUnit:damage:` -> `Unit.usedWeapon:` -> create an event `Battle` with `counterWeapon = -1` -> `Battle.showEventBattleSceneWithResult:`.
   - Area weapon: `aimAreaAttackByAI:target:` -> `areaAttackByAI:isEvent:damage:` with `isEvent = YES` -> `genericAreaAttackByUnit:weapon:isEvent:damage:` -> user-touch signal. This is **not** the active-turn `GameStage.areaAttack` caller reconstructed for Arch Thunder; generic event area weapons remain a separate implementation task.
4. `showEventBattleSceneWithResult:` (`0x27de4`) sets `Battle.isEvent`, copies the AttackResult, saves player status and requests the battle animation. The later `finishEventAttack` (`0x1d4f0`) checks the stored destroyed byte, calls `GameStage.crashUnit:` if destroyed, always calls `checkGameOver`, then clears the Battle.

The fourth argument is an object consumed by `Unit.attackResultWithWeapon:againstUnit:damage:` (`0x29104`), not a hit Boolean. Its verified branches are:

- `nil`: use the normal calculated result with `counterWeapon = -1`.
- positive integer: apply the exact replacement damage using `adjust_attack_result_to_damage(...)`, already implemented in `tools/attack_result.py`.
- `0`: retain the calculated result unchanged.
- `-1`: if the calculated result is not already destroyed, compute `result.damage + result.hp + 200 + DLRollDice(100)` and pass that value through the positive-damage adjustment.
- other negative integers: neither adjustment branch is taken; the calculated result is retained.

The result-damage argument leaf is now implemented as `apply_event_attack_damage_argument(...)` in `tools/attack_result.py`. Six regression tests cover nil / zero / other-negative no-op behavior, positive replacement, the `-1` force-destroy formula with injected DLRollDice(100), an already-destroyed result that consumes no roll, and fail-closed unknown/out-of-range roll data. This does not yet execute `#attack`: `execute_section()` still lacks the command branch, the event Battle completion path must remain distinct from the regular turn Battle, and the event-area branch must be implemented through the generic area-weapon method. The native callback wait is represented as state/handoff work in headless mode, not a blocking UI wait.
 

### AI nil-target area scoring, aim-point search and active-turn generic caller

The ARMv7 code for `GameStage.aimAreaAttackByAI:target:` (IMP `0x1e17d`, Thumb `0x1e17c`) and `GameStage.gainOfAreaAttack:` (IMP `0x1d169`, Thumb `0x1d168`) has been reconstructed as standalone helpers in `tools/attack_area_geometry.py`:

- `native_area_attack_gain_score(...)` requires the scoring Unit to be `GameStage.activeUnit`, walks `liveUnits` in order, skips the active Unit, and counts each in-shape Unit through the native `Unit.isAllyUnit:` test. Missing Pilot on either side follows Objective-C nil-message behavior and classifies as not-ally. The native score is `enemy_count - ally_count` only when `enemy_count > 2`; otherwise it is zero.
- `select_ai_area_attack_aim_point(...)` applies the native `liveUnits.count > 3` guard before the generic ID0 rejection. Circle and BigBang score the initial shape centered on the attacker and do not scan directional points. Linear and BlazeSpout scan a map-clamped square extending ten cells around the attacker, but test only its perimeter.
- Perimeter scan order is exact: for each X from minX to maxX, test (X,minY) then (X,maxY); then for each Y from minY to maxY, test (minX,Y) then (maxX,Y). Corners are revisited by the native two-pass sequence. The best candidate updates only on a strictly greater score, preserving the first point on ties. The shape is selected only when best gain is greater than one.
- Five tests cover enemy-minus-ally scoring and the >2 enemy threshold, directional perimeter order / ties / candidate count, the Circle/BigBang direct path, the live-Unit and Arch Thunder guards, and unknown faction preconditions.

These helpers are now composed into the non-event active-turn generic path through `HeadlessScenarioRuntime.produce_generic_area_attack_results(...)` and `area_attack(...)`. The producer selects the nil-target AI aim, enumerates victims in native `liveUnits` order, builds one `area_attack_result_with_weapon(...)` result and 0x30-byte record per target, and queues the complete batch. The outer caller consumes `Unit.usedWeapon:` once after the target loop, sets `didAttack`, clears `attackArea`, and signals `turnFinishedCondition`; the existing `finish_turn_combat_branch(...)` then dispatches the same `finish_area_attack(...)` consumer used by the Arch Thunder result queue. A focused end-to-end test covers three selected BigBang targets and post-signal completion without BattleState. This still does not execute the real `runNonPlayerTurn` AI callback or the higher-level AI weapon/action decision loop.

### Native weapon-use resource accounting: `Unit.usedWeapon:`

The ARMv7 `Unit.usedWeapon:` method at `0xec50` validates the weapon index against `numWeapons`. If the selected ammo slot is positive, it decrements it by one; zero and negative values (including the extracted `-1` unlimited-ammo marker) are left unchanged. It then asks `Unit.energyConsumption:` for the weapon's EN cost and calls `Unit.adjustEnergy:` with the negative cost. The native adjustment clamps current EN to `0..maxEnergy`.

For every extracted UnitInfo.unitId table, `Unit.energyConsumption:` reads WeaponInfo `+0x1c` (`values[6]`). It checks the mounted Pilot's `activePPLevel:14`; when nonzero and WeaponInfo `+0x08` (`values[1]`) is nonzero, EN cost becomes zero. Otherwise the `+0x1c` value is used. After EN adjustment, `Unit.usedWeapon:` reads WeaponInfo `+0x20` (`values[7]`), negates it, and calls the mounted Pilot's `accumulateWillPowerChange:`. The Pilot method adds this delta to its pending accumulator; the completed attack/turn flow applies that accumulated change later.

`resolve_unit_info(...)` now mirrors `Unit.initWeaponInfo:` for all 43 native UnitInfo.unitId values: it sets `num_weapons` and initializes each ammo slot from that WeaponInfo record's `+0x24` capacity, preserving already-consumed ammo on repeat resolution. `tools/combat_resources.py` exposes `use_weapon_resources(state, unit_name, weapon_index)` for all 43 extracted tables, applying ammo, EN and pending Pilot Will changes from the selected record. Unknown/uninitialized tables, malformed state, and unresolved non-nil Pilots still fail closed. Focused tests cover Optimus compatibility, a non-Optimus finite-ammo weapon, generic area tail records, EN clamping and validation.

**Boundary:** this helper is not yet called by scenario `#attack`. It does not calculate hit chance, damage, criticals, counterattacks, HP loss, kill events, area attacks, or the battle/turn UI. It is one verified leaf of the combat pipeline, not an implemented combat system.

### `#endchat`

### Native Item application: `Unit.equipItem:`, `Unit.restoreItem:`, and `GameStage.consumeItem:`

The item predicates are exact ARMv7 ID ranges: `Item.isConsumable` is true for IDs 0–14, and `Item.isEquipment` is true for IDs 15–29 inclusive. The latter includes the special `Divine Blessing` ID 29. Although ID 29 uses its own 32-entry ability-increment vector rather than an ordinary 16-byte `ItemInfo` record, it still follows the equipment branch.

`Unit.equipItem:` has two distinct paths. For a consumable (ID 0–14), it obtains `upgradeStatusWithConsumable:`, commits the resulting six values to `UnitUpgrade`, and increments current HP/EN by the item's ability-5 / ability-6 values. It does not replace `equippedItem`. `GameStage.consumeItem:` is a separate call: for consumables it removes one matching count from the `NSCountedSet` item bag; for non-consumables it does nothing.

For equipment (ID 15–29), `Unit.equipItem:` clears the old item's Unit link, replaces `equippedItem`, attaches the new item's Unit link, and refills current HP and EN using the getters after the replacement. It does not rewrite the six UnitUpgrade fields or remove the item from the bag in this method. `Unit.restoreItem:` only restores the equipped-item link; it does not run the equip-time refill path.

`tools/unit_equipment.py` exposes these as explicit headless helpers: `equip_item(...)` mirrors the two native paths, `restore_equipped_item(...)` restores the pointer without refilling, `consume_item(...)` mirrors the separate GameStage bag removal, `unit_status_with_item(...)` previews the six upgrade fields, and `is_useful_item(...)` mirrors the native usefulness predicate (consumables are always useful; equipment is useful when at least one UnitUpgrade field increases). No `#equip` directive is invented: the source scripts do not contain one, and the original operation is a UI/call-site action rather than a scenario directive.

### `#endchat`

Consumed as a UI control marker. No dialogue text is printed or placed in the JSON report.

## Run the headless setup pass

First decrypt the scenario (or use an already decoded UTF-8 text file):

~~~bash
python tools/decrypt_scenarios.py path/to/original/isn/files -o path/to/decoded
python tools/run_headless.py path/to/decoded/Stage01.txt --section 1 --maps path/to/maps
~~~

Use `--require-definitions` to refuse placeholder unit/pilot records. The JSON report lists only state and command summaries; it does not print dialogue or command payloads.

### Event matcher coverage and limits

Focused tests cover script `#move` to position and Unit targets, `#place` direct placement near another Unit (including its distinct lack of a Map.unitList actor gate), native nearest-empty-cell search order, map-membership gating, the 43 UnitInfo records and suffix-based model resolution, 34 PilotInfo records and all PP thresholds, scenario Unit attribute setters, the Stage01 opening setup (37 commands, 8 fully resolved unit/pilot pairs, 6 event registrations), 29 named item increments plus special item 29, zero-initialized PP arrays and active-PP multiplication, `allPPUsed` array mutation, boss mobility delegation, Walk/Hover/Fly equipment selection, the recovered 37-type field table and terrain costs, native back-pointer decoding and all four direction codes, mobility propagation, native Map.unitList occupancy-grid rebuilding, occupied-cell penalty, appear/disappear membership changes, movement gating, resolved movement waypoint updates, final-position moved matching at finish-turn, exact/any/all destruction conditions, moved unit/pilot/model matching, region and point targets, time countdown and deadline behavior, native model case sensitivity, native #when action parsing, flag commands, go-section dispatch, preservation behavior, fail-closed unknown data, and queue de-duplication. The kill callback updates destroyed/live collections in native order and feeds `killing`, `killed`, and `isdestroyed` registrations into the queue. Script `#move` now uses the recovered `.fd` field grid and native mobility-map path; visual animation and sound are not rendered. More advanced map collision/terrain rules and complete turn integration remain outstanding. The timer collector consumes an externally measured `timeTick`; real clock production remains outside this stage.

## Current tested Stage01 result

Against the supplied Stage01 source, section `1` processes 37 commands:

- 2 `#join` commands;
- 8 `#mount` commands;
- 10 `#set` commands;
- 8 `#appear` commands;
- 1 `#ignite` effect request;
- 6 `#when` event registrations;
- 2 `#endchat` markers.

The section completes without structural/runtime diagnostics. It leaves 8 units in both `GameStage.liveUnits` and `Map.unitList`, has no units left in `offStageUnits`, and retains 6 event descriptors in `eventSet`. All 8 unit instances resolve through the 43-entry UnitInfo table (including `Scout-1` through `Scout-4`), and all mounted pilots resolve through the 34-entry PilotInfo table. Their base stats, pilot abilities, levels, initial will power, and PP progression are populated. This is a deterministic opening-state and trigger-registration pass, not a claim that the mission can be played.

## Deliberately not executed yet

- real clock production and native generation of combat/destruction/movement callbacks;
- `#attack`, `#win`, and `#lose` gameplay effects; `#bluewing` / `#movebluewing` requests are retained, but world-map UI and animation are not rendered;
- still-unsupported `#set` attributes and unrecognized `#if` qualifiers such as `hpinsbelow`;
- dialogue layout, image/audio playback, map collision, pathfinding, AI, damage, turn progression, and victory/defeat evaluation.

Paired, destruction, movement, and time collectors plus the verified `sceneEvents` flush, `go N` dispatch, `save $flag(...)`, and `sys_preserveevent` handling are implemented. Event-producing gameplay callbacks, real clock integration, combat, movement/pathfinding, and stage progression still require additional reconstruction. Unrecognized `#if` qualifiers such as `hpinsbelow`, unsupported `#when` noun matches, the remaining unsupported `#set` attributes, and other unverified commands remain fail-closed so later state cannot be mistaken for a faithful simulation.

## Active-unit finish-turn accounting

The ARMv7 GameStage.finishTurn tail first resolves the attack/area branch, then applies these active-Unit transitions. They are exposed through apply_finish_turn_unit_effects(state) in tools/turn_progression.py.

- With didMove, the runtime dispatches the moved collector using the active Unit's final cellPosition, then calls Pilot.movePPUsed. The native method at 0xbc44 passes the one-element vector (10,) to clearPPFlags:count:, preserving every ppLevel and every other PP flag.
- Action-gauge cost follows distinct native branches: 8000.0 after a move-only turn; 10000.0 when didAttack or didRepair is true (including a move combined with attack or repair); 6000.0 when no action flag is set.
- In the no-action branch, Unit.triggerWillPowerChange: is called with trigger index 10 before the gauge decrement. The Pilot.willDeltaForTrigger: value is accumulated into pending willPowerChange with native signed-32-bit wrap; current willPower is not changed here.
- Unit.decreaseActionGauge: checks Pilot.activePPLevel:13 first. A nonzero value suppresses only the gauge decrement; it does not suppress movement PP consumption or the idle Will trigger.

The helper preflights the active Unit, action flags, position, PP arrays, action gauge, and (for the idle branch) native Pilot ID / pending Will value before mutating state. It records the moved event and the native Will/gauge effects in FinishTurnUnitEffects.

This is only the active-Unit state-accounting part of GameStage.finishTurn. Callers must still resolve finishAreaAttack or finishBattle first.

## Native turn-result Will flush and user-touch tail

The original ARMv7 control path for GameStage.finishTurn continues after the active-Unit accounting:

1. prepareWaitingUserTouch resets the userTouchCondition predicate.
2. showTurnResults runs on the main thread. It calls makeObjectsPerformSelector:flushAndShowWillPowerChange on liveUnits, waits for the zero-duration main-thread synchronization point, then asks the field screen to show the turn-result panel.
3. waitForUserTouch blocks on the BooleanCondition predicate until signalUserTouch is received.
4. hideTurnResults hides the turn-result panel, calls hideWillPowerChange on liveUnits, and clears the battle reference held by the screen.
5. The SoundManager receives stopBattleMusic.
6. GameStage.flushSceneEvents dispatches the queued scenario events.

The state-changing Will portion is now reconstructed:

- Unit.flushAndShowWillPowerChange sends Pilot.flushWillPowerChange to its mounted Pilot, then passes the returned actual delta to UnitSprite.showWillPowerChange:.
- Pilot.flushWillPowerChange (0xba5c) reads the old willPower, applies pending willPowerChange through adjustWillPower:, clears the pending field, reads the new value and returns new-minus-old. The displayed change is therefore the actual applied difference after clamping, not the raw pending amount.
- Pilot.adjustWillPower: (0xcca4) ignores Doom Pilot and Mad Elemental. Normal Pilots clamp to 20..180; an Outburst Pilot clamps to 150..300. Addition follows the native signed-int operation.
- UnitSprite.showWillPowerChange: returns immediately for a zero delta. The headless core records a display request only when the clamped delta is nonzero.

The headless runtime exposes this through flush_live_unit_will_power_changes(...) and HeadlessScenarioRuntime.show_turn_results(). It applies Pilot Will state changes and records, but does not render, the corresponding sprite animation or turn-result panel.

The BooleanCondition handoff is represented by prepare_waiting_user_touch(), signal_user_touch(), and wait_for_user_touch(). The wait is nonblocking in headless mode; tests must explicitly provide the user-touch signal before the final presentation stage proceeds. HeadlessScenarioRuntime.finish_turn_presentation(document) then follows the native final order: hide result UI / Will indicators, clear the screen's battle reference, request stopBattleMusic, and invoke the existing deterministic flush_scene_events(document). UI, audio playback and the real blocking condition wait remain presentation requests rather than simulated framework behavior.



## Native GameStage playATurn start transitions

The original ARMv7 GameStage.playATurn method at 0x17dec establishes the start-of-turn order:

1. Request showStageTime on the main thread and wait for that presentation call to finish.
2. Call activeUnit.becameActive. Unit.becameActive at 0xe658 restores ceil(maxEnergy / 16) energy and clamps currentEnergy to maxEnergy.
3. Unless GameStage.isResuming is true, call the active Unit's Pilot.turnPPUsed. Pilot.turnPPUsed at 0xbc98 clears exactly PP flags (5, 8, 13); it does not change PP levels.
4. Reset didMove, didAttack, and didRepair, then call prepareWaitingTurnFinished.
5. For a player-controlled Pilot, read DarkTouch.autoPlayMode: false selects playerTurn -> startPlayerTurn, true selects nonPlayerTurn -> runNonPlayerTurn. A non-player-controlled or unpiloted Unit selects runNonPlayerTurn.
6. Call waitTillTurnFinished, then finishTurn.

The headless runtime models the state-changing `playATurn` prefix through `prepare_active_unit_turn(...)` and `HeadlessScenarioRuntime.prepare_active_unit_turn(...)`: EN recovery, conditional PP cleanup, action-flag reset, condition preparation, and the exact callback selector. It records `startPlayerTurn` / `runNonPlayerTurn` as a dispatch request only.

A separate, verified prefix of `GameStage.runNonPlayerTurn` is now callable through `HeadlessScenarioRuntime.prepare_non_player_turn_pp_activations(random_nibbles=...)`. Its recovered order is:

1. While `Pilot.canUsePP:7` is true, Will is greater than 110, and active Unit HP is below `ceil(maxHP / 2)`, call `Pilot.activatePP:7` repeatedly. PP7 restores `maxHP * (ppLevel[7] + 1) / 10` through `Unit.restoreByAbility:` / `Unit.repair:`, and charges the PP7 ability cost directly from current Will; the special PP7 branch does not set `ppFlag[7]`.
2. Continue into the offensive PP gate only when active Unit `attackType > 1` and `movePattern != 5`.
3. If Will is greater than 130 and `Pilot.canUsePP:13` succeeds, consume one native random low nibble; activate PP13 only when it is zero (1/16).
4. Then, if current Will is greater than 120 and `Pilot.canUsePP:8` succeeds, consume the next random low nibble; activate PP8 only when it is less than `ppLevel[8]`. Because PP13 is checked first, its Will cost affects the following PP8 gate.

The underlying Pilot helpers are reconstructed separately: `canUsePP:` checks Will >49, positive PP level, then `ppDisabled:`; `ppDisabled:` uses `Unit.isMaxHP` for PP7, always returns NO for PP11, and otherwise reads the slot's PP flag. `activatePP:` uses the special PP7 restore branch, skips the effect/flag branch for PP11, and for ordinary slots requests `Unit.setEffect:`, sets the selected PP flag and directly reduces/clamps current Will by `+[Pilot abilityCost:]`.

### Temporary Pilot PP and native defensive expectation probes

The original ARMv7 has a separate `Pilot.tempPPFlag` byte array; it is not the ordinary `ppFlag` array. The runtime now stores both independently in `PilotState.temp_pp_flags`.

- `Pilot.tempActPP:` (IMP `0xcd11` / Thumb `0xcd10`) rejects the special PP7 and PP11 slots. For other indices it calls `Pilot.canUsePP:` and, on success, sets both `ppFlag[index]` and `tempPPFlag[index]`. It does not pay Will, modify PP level, or request the normal activation effect.
- `Pilot.cancelTempActPP:` (IMP `0xb7c1` / Thumb `0xb7c0`) checks the temporary flag and, if set, clears both corresponding flags. It leaves Will and PP levels untouched.
- `GameStage.unit:mayUsePP:minWill:expectation:` (IMP `0x1d981` / Thumb `0x1d980`) reads the Unit's Pilot, checks `canUsePP:`, then requires current Will strictly greater than `minWill`. It enables temporary PP, evaluates the candidate `Map.battleExpectation:`, cancels the temporary state, and compares the returned binary64 score against the current expectation. Only a strictly greater score causes a permanent `Pilot.activatePP:` and replacement of the caller's full expectation struct.

The native expectation struct's Objective-C encoding is `{?=di{?=ii}@i}` (28 bytes): the runtime interprets the leading binary64 score and preserves the remaining 20 bytes as opaque payload. `NativeBattleExpectation.to_native_bytes()` / `from_native_bytes()` round-trip the entire structure without guessing meanings for its remaining fields. The inner per-target `Unit.attackExpectationWithWeapon:againstUnit:isCounter:` score is now reconstructed as a separate pure combat leaf; the enclosing Map live-unit scan, weapon-choice algorithm and position-candidate reduction are still not composed, so the complete Map expectation scorer remains injected.

`tools/ai_expectation.py` implements this exact PP-probe / cancel / strict-improvement / real-activation sequence through `try_activate_pp_for_better_expectation(...)`. The first defensive PP priority block in `GameStage.runNonPlayerTurn` is also represented in native order by `evaluate_native_defensive_pp_sequence(...)`:
1. PP9, minimum Will 110. If it improves the expectation, skip the next two probes.
2. Otherwise PP10, minimum Will 110.
3. Then PP12, minimum Will 125. Its candidate is compared with the expectation left by PP10, including a real PP10 activation if that improved the score.

`HeadlessScenarioRuntime.try_non_player_turn_pp_for_better_expectation(...)` and `try_non_player_turn_defensive_pp_sequence(...)` expose the PP leaves. The evaluator remains injectable for isolated tests; the recovered one-call composer supplies `evaluate_native_map_battle_expectation(...)` with its original `.fd` `FieldTypeGrid`, either passed to the composer or loaded through `map_directory`. This supersedes the earlier requirement for a separate evaluator handoff at the callback-composition boundary; the original app's actual Objective-C callback/thread dispatch remains outside the headless runtime.

Five tests in `tests/test_pilot_info.py` cover temporary PP flags and cancellation. Twelve tests in `tests/test_ai_expectation.py` cover the native 28-byte expectation record, the strict comparison, temporary-state cleanup including exception paths, real activation, and PP9/10/12 priority / score chaining. Paired CI on code/test head `ed01bf4564b6dd7e1378110cc91c59dfcc1be850`: push [#1281](https://github.com/metastigma-translations/Eustrath/actions/runs/47671041662) and pull_request [#1282](https://github.com/metastigma-translations/Eustrath/actions/runs/47671050037) both passed **599 tests** and `python -m compileall -q tools tests`.

The replay API accepts an exact tuple of low four-bit random values (`random_nibbles`), consumed only when the corresponding branch reaches its `arc4random() & 0x0f` call. Missing or unused values fail before any state is committed; the operation uses a shadow state and commits atomically. Visual effects are requests only.

Historical boundary at the first area-branch checkpoint, superseded by the 2026-12-07 one-call composer at the end of this file. At that earlier point only the repair and first generic area-weapon branches were composed; the later post-PP movement/MovePattern, Map expectation with PP9/10/12, PP5, psychic PP chain and `maybeDoBattle` branches are now connected by `execute_non_player_turn_area_then_defensive_pp_fallback(...)`. The real Objective-C callback, asynchronous worker/main-thread continuation, UI/animation/audio and blocking waits remain outside the headless runtime; `startPlayerTurn` / player scripting also remain unexecuted.

### Native runNonPlayerTurn generic area-attack branch

After the repair branch returns NO, ARMv7 `GameStage.runNonPlayerTurn` (IMP `0x1dc21` / Thumb `0x1dc20`) continues into the non-player action policy. The first generic area-weapon branch has now been reconstructed through the following gates:

1. Request `Map.getShortestPathFromUnit:` for the active Unit (selector reference `0x54784`). The headless branch records the request, but does not yet materialize the returned path or execute the later movement fallback.
2. Require `Unit.movePattern != 0`, then read `Unit.attackPreference` and continue to this area branch only for value `2`.
3. Read `Unit.areaWeaponIndex`; a negative index skips the area branch.
4. Call `Unit.isWeaponAvailable:distance:moved:isCounter:` (IMP `0x106f1`) with distance `0`, moved `NO`, and counter `NO`. Its helper `Unit.isWeaponAvailable:moved:` is IMP `0x10771`.
5. Call `GameStage.aimAreaAttackByAI:target:nil` (IMP `0x1e17d`). The native nil-target aim search is already implemented in `select_ai_area_attack_aim_point(...)`; a result is usable only when the score is greater than one. The native method rejects Arch Thunder ID0; Hecatomb ID7 has no shape and is rejected as well. If the aim is not selected, the callback continues.
6. On success, store the selected slot in `GameStage.activeWeapon`, then call `GameStage.areaAttackByAI:isEvent:damage:` (IMP `0x178bd`) with `isEvent=NO`, `damage=0`.

`Unit.isWeaponAvailable:distance:moved:isCounter:` resolves the selected native WeaponInfo record. A zero minimum-range field (`+0x08`, values[1]) identifies an area weapon: it is unavailable as a counter, and its maximum range comes from `Unit.areaWeaponRange`. The available helper checks the Unit's current ammo slot is nonzero, current energy covers WeaponInfo `+0x1c`, mounted Pilot current Will meets WeaponInfo `+0x18`, a moved attack is permitted by the record's signed byte flag at `+0x3d`, and the requested distance is within the inclusive minimum/maximum bounds. The check is read-only and does not consume resources.

The wrapper `HeadlessScenarioRuntime.execute_area_attack_by_ai(...)` is deliberately separate from the already reconstructed player/manual `GameStage.areaAttack` caller:

1. `GameStage.areaAttackByAI:isEvent:damage:` first requests `FieldMapScreen.showAreaAttackSceneByUnit:`.
2. It then re-reads `Unit.areaWeaponIndex` and invokes the shared `genericAreaAttackByUnit:weapon:isEvent:damage:` target producer with the aim selection already returned by `aimAreaAttackByAI:target:nil`.
3. The generic producer walks a `liveUnits` snapshot, skips the active Unit, preserves native order, applies the selected shape to each cell, builds one AttackResult per target, and queues a copied 0x30-byte result record.
4. After the complete target loop, the wrapper calls `Unit.usedWeapon:` once and records the stage-level resource handoff. It does **not** call `savePlayerPilot:`, set `didAttack`, clear `attackArea`, or signal `turnFinishedCondition`.
5. Back in `runNonPlayerTurn`, the caller sets `didAttack=YES`, signals `turnFinishedCondition`, and returns early.

The shared generic target producer accepts the caller's validated aim selection so the callback does not run the nil-target scan twice. The original `GameStage.areaAttack` manual/player route remains separate: it performs its own Pilot-save request, sets its weapon selection, and owns its own `didAttack` / `attackArea` / signal tail.

`tests/test_combat_resources.py` adds six availability tests. `tests/test_ai_turn_area_branch.py` covers the callback's successful BigBang attack, unavailable ammo, no aim with too few live Units, non-area attack preference, and zero movePattern. Paired CI on head `72e749668b3978218b291fc05cb6c69b47654a06`: push [#1253](https://github.com/metastigma-translations/Eustrath/actions/runs/47667989491) and pull_request [#1254](https://github.com/metastigma-translations/Eustrath/actions/runs/47667994915) both passed **582 tests** and `python -m compileall -q tools tests`.

Historical boundary at the repair/area-branch checkpoint; superseded by the later one-call composer. The native mobility/PointQueue map, selected-position route, `Map.moveAsMovePattern:` target/route phases, PP9/10/12 fallback, PP5 and psychic PP decisions have since been connected through `execute_non_player_turn_area_then_defensive_pp_fallback(...)`. The original `Map.getShortestPathFromUnit:` selector is a void preparation call; the headless Map scorer materializes its verified mobility state separately. The actual Objective-C method, worker/main-thread callbacks, visual UI, animation/audio and blocking waits remain unexecuted.

### Native Map.repairByAI: target selection, movement and repair execution

The first action-policy branch after the verified PP activation prelude in ARMv7 GameStage.runNonPlayerTurn (IMP 0x1dc21 / Thumb 0x1dc20) checks activeUnit.canRepair and calls Map.repairByAI: (IMP 0xa24d / Thumb 0xa24c). The operation's supporting getters are Unit.aiMobility (IMP 0xe5a9 / Thumb 0xe5a8), Unit.isAllyUnit: (IMP 0xe47d / Thumb 0xe47c), Pilot.isAlly: (IMP 0xc3dd / Thumb 0xc3dc), Unit.health (IMP 0xf5d9 / Thumb 0xf5d8), Unit.isAdvancedRepairUnit (IMP 0xe035 / Thumb 0xe034), and Unit.repair: (IMP 0xe871 / Thumb 0xe870). The action tail calls Map.moveUnit:toCell: (IMP 0x91ad) only when movement is needed, then GameStage.repairUnit: (IMP 0x1d7e1). Repair EXP uses Pilot.experience:adjustedForTarget: (IMP 0xcc65), Evelin's repair-Will hook is Pilot.triggerWillPowerChangeByRepair (IMP 0xbaa9), and repair PP cleanup is Pilot.repairPPUsed (IMP 0xbc61).

The recovered Map.repairByAI: decision order is:

1. Read the active Unit cellPosition, call preparePathFindingForUnit:, build the mobility map with activeUnit.aiMobility + 1 and activeUnit.movementType, then call placeAllUnits. Unit.aiMobility returns zero for movePattern == 5; otherwise it delegates to Unit.mobility.
2. Clear the active Unit's own unitPlaced byte, allowing its current cell to be considered as a repair approach position.
3. Enumerate Map.unitList in its native array order. Skip the active Unit and any candidate for which Unit.isAllyUnit: returns false. Unit.isAllyUnit: requires a Pilot on the candidate and calls Pilot.isAlly: with the active Unit's Pilot; Pilot.isAlly: returns false when that other Pilot is nil, otherwise it compares the two faction values.
4. Read Unit.health (binary32 currentHP / maxHP). The initial threshold is exactly 0.5; a candidate is considered only when its health is strictly lower than the current best. The candidate's own cellMobility is rejected only when negative (zero is not rejected by this particular test).
5. Examine adjacent approach cells in this exact order: left (x-1), right (x+1), up (y-1), down (y+1). A neighbour is eligible when its cellMobility is nonzero and its unitPlaced byte is zero. Choose the greatest mobility value, updating only on a strict increase; ties preserve the first cell in this direction order.
6. A candidate becomes the global best only if it has at least one eligible adjacent cell. Among those, the lowest health fraction wins; equal-health candidates retain the first Map.unitList entry.
7. If a candidate was found, call Map.moveUnit:toCell: only when the chosen destination differs from the active Unit's original cellPosition, then call GameStage.repairUnit: with the selected ally. Return YES. If none qualifies, return NO.

The full isolated Map operation is implemented in tools/ai_repair.py:
- prepare_ai_repair_map(...) builds the native mobility map and unitPlaced grid; select_ai_repair_action(...) preserves the native Map.unitList order, strict below-0.5 health threshold, Pilot ally check, cardinal neighbour order and strict-greater tie behavior.
- HeadlessScenarioRuntime.execute_map_repair_by_ai(...) composes the result. It decodes the native backpointer route and applies the logical Unit.setCellPosition: updates only when the selected destination differs from the original cell; visibility, movement sound, focus, and animation are recorded as requests and are not rendered or played.
- apply_game_stage_repair(...) models GameStage.repairUnit: / Unit.repair:. The base amount is active Pilot level × 40 + floor(target maxHP / 10); UnitInfo unitId 2 receives the full amount, and other repair models receive ceil(base / 2). HP is clamped through the existing adjusted_hp helper. GameStage.didRepair is set even if no HP is restored. A real repair to a faction-0 ally also runs the target-level-adjusted EXP calculation through the existing Pilot.addExperience: prepare/commit path, requests player-Pilot save / EXP presentation, applies Pilot.triggerWillPowerChangeByRepair only for Evelin (Pilot ID 11, +2 pending Will), and clears only PP flag index 6 through Pilot.repairPPUsed. Map effect #11 / HP animation requests are emitted only when the target is on Map.unitList and actually gains HP; GameStage.unitStatusChanged: is requested at the end.
- Twenty-one focused tests in `test_ai_repair.py` cover 12 selector cases, six isolated action-execution cases, and three `runNonPlayerTurn` repair-branch cases; one additional pilot-info test covers repair PP index 6. The complete suite passed **571 tests** in both push run [#1236](https://github.com/metastigma-translations/Eustrath/actions/runs/47665842203) and PR run [#1237](https://github.com/metastigma-translations/Eustrath/actions/runs/47665848765), including `python -m compileall -q tools tests`.

The live repair branch is now composed in `execute_non_player_turn_repair_branch(...)`: it first runs the verified PP activation prefix, reads the active Unit's `repair_module` through the native nonzero `Unit.canRepair` gate, and calls `execute_map_repair_by_ai(...)` only when repair is available. A successful `Map.repairByAI:` result sets the `turnFinishedCondition` predicate and records `signalTurnFinished`, matching the native early-return branch. A false gate or a no-target result leaves the condition unsignaled and explicitly reports that the callback continues.

Boundary: this connects only the first repair-capable action branch of `runNonPlayerTurn`, not the complete callback. Remaining movement/attack choice, AI weapon/target policy, defend fallback, battle orchestration, callback completion beyond the repair branch, `startPlayerTurn`/player scripting, real UI/audio and blocking waits, and a playable mission remain outstanding. Three new callback-branch tests cover successful early return, absent repair module, and no eligible ally.

## Native GameStage active-unit scheduler

The original ARMv7 code confirms the deterministic scheduling leaf in GameStage.findNextActiveUnit:

- Scan liveUnits and inspect each Unit's mounted Pilot. If no live Unit has a Pilot whose isPlayerControlled flag is true, set gameOver; then return without selecting an active Unit when isStageOver is true.
- isStageOver covers nextScenarioName, endingName, gameOver, and isGameStopped / stopCommand.
- Otherwise sort liveUnits in place with Unit.compareActionOrder:. Sort by ascending remainingTurn; equal or unordered float comparisons fall through to NSString.compare: on Unit names.
- Unit.remainingTurn is the native float32 expression (10000.0 - actionGauge) / agility.
- Unit.agility uses bossUnit.pilot when the Unit has a bossUnit, otherwise its own Pilot. Pilot.agility is the signed-short base agility plus truncation-toward-zero of baseAgility * activePPLevel(8) / 5.
- The first sorted Unit becomes activeUnit. Its remainingTurn is stored as GameStage.timeTick and added to GameStage.stageTime.
- The same time tick is passed to every live Unit through Unit.timeElapsed:. That method increases actionGauge by timeTick * Unit.agility. Separately, when stayUntilTime is positive, it subtracts timeTick; an expired value is clamped to zero, and movePattern == 5 becomes 1.

The headless runtime implements this leaf in `select_next_active_unit(...)` and exposes it through `HeadlessScenarioRuntime.find_next_active_unit()`. The update uses native binary32 rounding for the relevant float operations, applies the boss-Pilot and PP8 agility rules, updates the live-unit order, active Unit, timeTick, stageTime, action gauges, and stay timers. Units without a Pilot return native agility zero; malformed or unresolved scenario references fail closed.

After the Unit timing updates, the wrapper also executes the native tail of `GameStage.findNextActiveUnit`: `GameStage.timeElapsed` (ARMv7 IMP 0x19729). It decrements every registered `$time(N)` event by the newly calculated `timeTick`, queues those whose remaining value is zero or below, and immediately calls the active scenario's `flushSceneEvents` before returning the selected Unit. The active `ScenarioDocument` is retained from the last successful `execute_section`; if time processing queues a scene event without an active document, the wrapper fails closed rather than leaving the event silently undispatched.

`wait_for_turn_finished_signal(...)` / `wait_till_turn_finished()` expose the native `turnFinishedCondition` as a nonblocking readiness check. The verified `findNextActiveUnit` scheduler is implemented, including live player-Pilot detection, `isStageOver`, `remainingTurn` ordering, boss-Pilot / PP8 agility, `timeTick` / `stageTime`, action-gauge advancement and `stayUntilTime` countdown. The finish-turn active-Unit tail also models moved-event dispatch, movement PP10 cleanup, the 8000/10000/6000 gauge branches, idle Will trigger 10 and PP13 suppression.

The state-changing prefix of `GameStage.playATurn` is implemented: EN recovery, conditional PP flags 5/8/13 cleanup, action-flag reset, condition preparation, and the native player/AI selector choice. The method records `startPlayerTurn` or `runNonPlayerTurn` as a dispatch request only. It does not execute player scripting, AI, actual blocking waits or stage-time presentation. The Will/user-touch/result-hide/music/event-flush tail is modeled as state changes and requests; no UI or audio is rendered.

Scenario `#attack` is no longer an unconnected parser directive: the ordinary Tianerx Optimus weapons 0..4 route and generic event-area IDs1..6 non-nil-opponent route are composed through `execute_section()`. The active-turn `GameStage.areaAttack` caller is also composed for Arch Thunder ID0 and generic non-event area IDs1..6. The remaining callback boundary is `startPlayerTurn` / `runNonPlayerTurn`: those selectors are recorded requests and their actual player scripting / AI decision loop is not executed. A complete GameStage turn loop and playable mission are not yet available.

## Composed ordinary battle resource and finishTurn branch

The native caller sequence is now composed for the extracted ordinary Tianerx Optimus weapons:

1. Battle.showBattleScene builds the primary AttackResult with attackResultWithWeapon:againstUnit:counterWeapon:.
2. It immediately calls Unit.usedWeapon: on attackUnit. HeadlessScenarioRuntime.resolve_primary_battle_attack(...) now runs the ordinary result builder first, stores the result, then applies the extracted ammo / EN / pending-Will resource transition. The primary resource call is guarded against duplicate application.
3. When the primary result did not destroy the opponent and GameStage.opponentWeapon is nonnegative, the original caller builds the reverse counterResult with the defender as attacker and counterWeapon = -1, then calls Unit.usedWeapon: on that defender. HeadlessScenarioRuntime.resolve_counter_battle_attack(...) reproduces this order for ordinary Optimus weapons 0..4 and has its own one-shot resource guard.
4. If the primary result destroyed its target, or no opponent weapon was selected, the reverse branch is skipped and counterResult.damage receives the native negative no-counter sentinel. A zero-damage counter result remains a real counter because the caller tests the sign of the damage word.
5. Battle.battleSceneFinished applies primary and optional reverse results to live HP / Pilot state and signals turnFinishedCondition.
6. After that signal, GameStage.finishTurn checks didAttack. For an attack turn, it tests activeUnit.isAreaWeapon:activeWeapon: an ordinary weapon selects finishBattle; an area weapon selects finishAreaAttack. HeadlessScenarioRuntime.finish_turn_combat_branch(...) now executes the existing finish_battle(document) composition for a non-event ordinary attack after the primary resource step, and also requires reverse resource use when a counter result is present.

`Unit.isAreaWeapon:` reads the selected record's signed `+0x08` marker; `areaWeaponIndex` / `areaWeaponId` use the final WeaponInfo record. Both getters now resolve all 43 static native tables. The last-record mapping includes Optimus Arch Thunder (ID 0), Super Huben Draknir Breath of Fire (ID 1), Judgement (ID 2), The Last Judgement (ID 3), The Abyss (IDs 4 and 5), The Big Bang (ID 6), and Hecatomb (ID 7; its native shape factory returns nil). The shared headless active-turn `finishAreaAttack` producer/consumer is composed for Arch Thunder ID0 and generic IDs1–6. Generic ID7 is not a valid supported shape.

This composition is the active-turn, non-event `GameStage.areaAttack` route: Arch Thunder ID0 and generic IDs1–6 each produce native result records and share the post-signal `finishAreaAttack` consumer. The scripted scenario `#attack` generic ID1–6 path is composed separately through `execute_section` for a non-nil opponent and the direct event HP/kill handler. The recovered `runNonPlayerTurn` decision branches are composed, and player generic MassAttack IDs1–6 are connected through the selected UI-area path and final turn presentation in headless mode. Rendered UI / blocking waits, remaining NPC policies and the complete playable-mission loop remain open.



### Native GameStage.areaAttack caller and Arch Thunder turn handoff

The original ARMv7 binary confirms the caller at `-[GameStage areaAttack]` (`0x17a80`), which owns the full active-Unit area-weapon sequence. Its order is distinct from `Battle.showBattleScene`:

1. Read the active Unit's mounted Pilot `isPlayerControlled`. When false (including Objective-C nil-message behavior), request `FieldMapScreen.savePlayerPilot:`.
2. Read `Unit.areaWeaponIndex` and store the result in `GameStage.activeWeapon`.
   - `Unit.areaWeaponIndex` at `0xdfb0` inspects only the last WeaponInfo record. If its signed +0x08 word is nonzero it returns -1; otherwise it returns `numWeapons - 1`.
   - `Unit.areaWeaponId` at `0xdfd8` checks the same record; it returns -1 for a non-area weapon or the signed +0x0c word when the last record is an area weapon.
   - In the extracted Tianerx Optimus table, Arch Thunder is the sixth/final record (index 5), with marker +0x08 == 0 and areaWeaponId == 0.
3. Request `FieldMapScreen.showAreaAttackSceneByUnit:` for the active Unit. The headless implementation records this request only; it does not render the scene or simulate the original blocking/animation wait.
4. Branch on `areaWeaponId`. For ID0, call `GameStage.archThunderAttack`, which reads `GameStage.fieldScreen.focusCell`, copies that screen-owned point to the class-global `Unit.archThunderAimPoint`, selects live targets in native order, calls the per-target `attackWithAreaWeaponBy:opponent:` path, and queues each copied 0x30-byte AttackResult through `areaAttackResult:withUnit:`. This separate active-turn Arch Thunder path is composed for Tianerx Optimus.
5. The scripted non-nil-opponent route for generic IDs1..6 is composed separately through `execute_section(..., event_area_attack_rolls=..., event_area_attack_field_grids=...)`; see the next section.
6. After all Arch Thunder target records have been queued, call `activeUnit.usedWeapon:activeWeapon`. This is the ID0 EN / ammo / pending-Will resource step, after result production and before the following stage flags/signals.
7. Set `GameStage.didAttack = YES`, clear the target selection with `setAttackArea:nil`, then signal `turnFinishedCondition`.

The headless `HeadlessScenarioRuntime.area_attack(field_grid, rolls_by_target)` composes the active-turn producer by active-Pilot control mode:
- ID0 (Tianerx Optimus Arch Thunder) invokes `produce_arch_thunder_attack_results(...)`, using `RuntimeState.field_screen_focus_cell` (the value read natively as `GameStage.fieldScreen.focusCell`), the class-global aim point and native Arch Thunder target selection.
- For a player-controlled Pilot and generic IDs1..6, `GameStage.areaAttack` requires the selected `AttackAreaState` copied from `MapEffectView.massAttackArea.attackArea`; `produce_player_mass_attack_results(...)` calls `select_player_area_attack_targets(...)` using the already-authored origin, aim point, shape and reach. It preserves `liveUnits` order, excludes the attacker, does not faction-filter, and does not run the AI gain score, candidate perimeter search or AI-only >3-live-unit guard.
- For a non-player Pilot and generic IDs1..6, `produce_generic_area_attack_results(...)` retains the separate AI nil-target route: `select_ai_area_attack_aim_point(...)` performs the native gain/search (Circle/BigBang score the active-Unit-centered shape; Linear/BlazeSpout scan the ordered ±10 map perimeter), then `select_ai_area_attack_targets(...)` walks the `liveUnits` snapshot, excludes the attacker, tests shape membership and preserves order without a faction filter.
- Both generic producer branches build one `area_attack_result_with_weapon(...)` result and copied 0x30-byte queue record for each selected Unit. ID7 is rejected because its native shape factory returns nil.

The caller preflights resource inputs on a private state copy, commits `Unit.usedWeapon:` once after either producer, stores the stage-level handoff, sets `didAttack`, clears `attackArea`, and signals `turnFinishedCondition`. Deterministic target dice and the field grid are injected for headless replay; the game binary uses `DLRollDice(100)`.

The resource handoff lives on `GameStageState` (`area_attack_resources_consumed`, Unit and weapon index), not on `BattleState`: native `GameStage.areaAttack` does not require an ordinary Battle. After the signal, `finish_turn_combat_branch(...)` verifies the resource handoff, runs the shared `finish_area_attack(...)` consumer for either Arch Thunder or generic area result records, and clears the handoff. The integration test for generic ID4 BigBang verifies three selected targets in live order, result queueing, one post-loop resource call, didAttack / signal ordering, all three target applications and queue cleanup without BattleState.


### Player-selected generic MassAttack UI and full-turn integration — 2026-12-07

For generic areaWeaponId 1–6, the player UI path is now connected separately from AI aim selection:

1. `prepare_focused_mass_attack_aim_mode(...)` mirrors `setMassAttackAimMode`: it reads active Unit.cellPosition and the separate `MapUiController.focusCell`, builds the view-owned `AttackAreaState` via `massAttackAreaWithAimPoint:`, and records the `MapEffectView.setMassAttackFrom:attackArea:` / button-enable requests.
2. `update_focused_mass_attack_aim(...)` mirrors the MassAttackAim focus update and recomputes the selected area with the latest screen-owned map-controller focus. It updates the UI-owned AttackArea, not a GameStage focus property.
3. `execute_focused_command_area_attack(...)` mirrors the selected-button branch: reads `effectView.massAttackArea.attackArea`, sets `GameStage.attackArea`, then calls the headless `endUserTurn` / `areaAttack` sequence. The player producer consumes this selected area and does not call the AI nil-target scorer.
4. The player target loop preserves `liveUnits` order, excludes only the attacker, creates one native-format 0x30-byte result per target, and preflights all roll/resource inputs before committing. The caller consumes `Unit.usedWeapon:` once, sets `didAttack`, clears `attackArea`, and signals the turn.
5. The same integration regression then runs `finish_turn_before_user_touch`, `signal_user_touch`, and `finish_turn_presentation`: it verifies finishAreaAttack result application/queue cleanup, active-Unit turn accounting, result-screen preparation, the user-touch signal, final result hide and scene-event flush.

The tested fixture uses generic BigBang ID4 and three live targets. This is deterministic headless callback composition, not rendered UI, real blocking waits or execution inside the original Objective-C app process. The state commit preserves existing Unit/Pilot/GameStage/event-list object identity. The non-player generic area route continues using its tested AI nil-target selection. Arch Thunder ID0 is now also connected through the separate player UI branch, which reads the screen-owned `GameStage.fieldScreen.focusCell`; there is no `GameStage.focusCell` transfer. CI run [#47815645365](https://github.com/metastigma-translations/Eustrath/actions/runs/47815645365) passed 728 tests, one expected external-archive skip, and Python compileall.


### Player-selected Arch Thunder ID0 UI and full-turn integration — 2026-12-07

The player ID0 path is now connected separately from generic player MassAttack IDs1–6:

1. `GameStage` retains its `FieldMapScreen` at ivar `+0xa8`; it has no `focusCell` ivar or setter. `GameStage.archThunderAttack` (Thumb `0x1e03c`) reads `[fieldScreen focusCell]` directly and calls `+[Unit setArchThunderAimPoint:]` with that point.
2. `prepare_focused_arch_thunder_aim_mode(state, focus_cell, field_grid)` models `FocusedMapUiController.setArchThunderAimMode`: request the normal AimRange ring and separate Arch Thunder attack-range overlay, then move the overlay to the screen-owned focus.
3. `update_focused_arch_thunder_aim(state, focus_cell, field_grid)` models the ArchThunderAim focus-change path through `FocusedMapUiController.moveFocusToCell:`, `FieldMapScreen.setFocusOnCell:` and `MapEffectView.setFocusCell:`.
4. `MapEffectView.canAimCell:` delegates to `Map.isValidCell:`. The focus-validity predicate checks only map bounds (`0 <= x < width`, `0 <= y < height`). It is distinct from the drawn `archThunderAimRange` circle; a focus beyond that ring can remain a valid map cell.
5. The selected ID0 `commandAreaAttack:` path omits the generic `effectView.massAttackArea.attackArea` object and sends nil to `GameStage.setAttackArea:`. It then calls `endUserTurn` and `areaAttack`. The headless `execute_focused_command_area_attack(...)` preflights this on a copied runtime and commits only after the native result/resource sequence validates.
6. The active-turn `area_attack(...)` producer reads the current `RuntimeState.field_screen_focus_cell`, mirrors the `GameStage.fieldScreen.focusCell` read, calls the dedicated Arch Thunder producer, queues ordered 0x30-byte results, consumes `Unit.usedWeapon:` once, sets `didAttack`, clears `attackArea` and signals `turnFinishedCondition`.
7. The end-to-end ID0 test continues through `finishAreaAttack`, active-Unit finish-turn accounting, turn-results display/wait, explicit user-touch signal and final screen/event flush.

Regression coverage verifies focus preparation/movement, map-boundary validity versus the visual aim-range ring, ordered target selection, resource consumption and the complete post-signal presentation. GitHub Actions run [#47819644293](https://github.com/metastigma-translations/Eustrath/actions/runs/47819644293) passed **729 tests** with one expected external-archive skip and `python -m compileall -q tools tests`.

This remains deterministic headless composition. The overlay and focus-pointer requests are not rendered; actual Objective-C app execution, sound/animation playback, blocking waits and OS worker/main-thread scheduling remain external. A complete early-mission replay is still outstanding.

### Arch Thunder target producer, result consumer and finishAreaAttack

The original ARMv7 binary confirms these calculation, selection and game-over leaves:

- `Unit.archThunderAttackRange` IMP `0xea95` / Thumb `0xea94`: for areaWeaponId 0, return signed truncation toward zero of `(Pilot.willPower + 10) / 40`; otherwise return zero.
- `Unit.archThunderAimRange` IMP `0xead9` / Thumb `0xead8`: for areaWeaponId 0, return signed truncation toward zero of `Pilot.willPower / 20`; otherwise return zero. Both getters read current Pilot.willPower directly, not pending willPowerChange.
- `Unit.areaWeaponRange` IMP `0xe9c5` / Thumb `0xe9c4` is a separate switch on the final WeaponInfo area's ID: ID0 returns the sum of those two Arch Thunder getters; ID1 returns `trunc(willPower / 20)`; IDs2/3 return `trunc(willPower / 6)`; ID4 returns `trunc(willPower / 25)`; ID5 returns 256; ID6 returns `trunc(willPower / 10)`; ID7 returns constant 10. Nil Pilot messages supply zero Will.
- The eight-byte distance-scaling lookup at VA `0x6b8c0` is `01 00 00 00 01 01 00 01`, so IDs0,4,5,7 use target-distance attenuation. ID0 uses focusCell / the class-global aim point and Arch Thunder attack range; IDs4,5,7 use Manhattan distance from attacker.cellPosition to defender.cellPosition and the corresponding `areaWeaponRange`.
- _DLDistance at 0x34278 computes Manhattan distance, abs(dx) + abs(dy), not Euclidean distance.
- GameStage.archThunderAttack at 0x1e03c reads `GameStage.fieldScreen.focusCell`. `GameStage` retains the FieldMapScreen reference at ivar +0xa8; it has no focusCell ivar or setter. The method copies the screen-owned point through +[Unit setArchThunderAimPoint:], snapshots liveUnits and walks the snapshot in current order. It excludes the attacker and selects every remaining live Unit whose Manhattan distance from the stored aim point is less than or equal to archThunderAttackRange. The selector has no faction filter. The callable producer reads `RuntimeState.field_screen_focus_cell`, requires active_weapon == 5, and performs that same selection before building target records.
- The class-global +[Unit archThunderAimPoint] backing storage is in zero-initialized __bss at 0x91360, so a new runtime starts at CGPoint(0, 0). set_arch_thunder_aim_point(...) models the setter; RuntimeState.arch_thunder_aim_point holds the one global point for a headless runtime.
- The area-weapon branch of Unit.weaponInfo:againstUnit: at 0x10ee4 scales the dynamic attack-power word by (attackRange + 1 - distance) / (attackRange + 1), using signed 32-bit multiplication and signed integer division truncated toward zero. weapon_info_against_unit(..., weapon_index=5) models this copy using the target Unit's cell_position. Ordinary weapon entries retain their original PP9 / PP12 / PP14 / ammo adjustments.
- Unit(Battle).areaAttackResultWithWeapon:againstUnit: at 0x2885c is a thin wrapper over attackResultWithWeapon:againstUnit:counterWeapon: with counterWeapon = -1. area_attack_result_with_weapon(...) mirrors this wrapper; the shared calculate_attack_with_weapon(...) / attack_result_with_weapon(...) path now accepts Arch Thunder entry 5 and passes the aim point to the WeaponInfo branch.

The callable headless producer is HeadlessScenarioRuntime.produce_arch_thunder_attack_results(field_grid, rolls_by_target):

- It reads GameStage.activeUnit, `GameStage.fieldScreen.focusCell` and activeWeapon, copies the screen focus into the class-global aim point, then reads native attack range and liveUnits order; it selects every in-range Unit except the attacker, without a faction filter.
- For each selected target it calls area_attack_result_with_weapon(...), with deterministic hit_die_roll and critical_die_roll supplied by the test/runtime caller (native code obtains these through DLRollDice(100)). A critical roll is required only after a successful hit.
- It validates/builds the complete target batch before modifying GameStage.areaAttackResults, then stores each result as an immutable native-format 0x30-byte copy using areaAttackResult:withUnit:.
- The producer does not mutate target HP or spend attacker resources. The separate Unit.usedWeapon: operation consumes Arch Thunder's table-defined EN and pending Will; it must occur in the native caller order, not be silently folded into per-target calculation.

The result consumer and game-over check are also composed:

- tools/area_attack.py mirrors GameStage.areaAttackResult:withUnit: at 0x17c08: it stores the target Unit reference beside an immutable NSData snapshot of exactly 0x30 bytes, preserving four signed 32-bit header words, three byte flags, the padding byte, and seven signed 32-bit calculation words at offsets 0x14..0x2f.
- HeadlessScenarioRuntime.process_area_attack_result(...) mirrors one GameStage.processAreaAttackResult: call at 0x17928: apply target HP on hit; process the native kill/event/collection transition on destruction; update active Pilot kill count; conditionally grant the returned stored Item to a player Pilot when the target is enemy; dispatch nonlethal attacked / missed paired events; and apply one per-target Will adjustment after the kill transition.
- HeadlessScenarioRuntime.finish_area_attack(...) mirrors the native result loop and tail: signed-32-bit aggregate EXP, stop after the current entry when stage.is_game_over is true, clear only the active Pilot's pending Will delta, call the recovered PP6-scaled Pilot.addExperience: progression once, request the player EXP display, call Pilot.battlePPUsed, and remove all queued area result records.
- `HeadlessScenarioRuntime.check_game_over()` mirrors `GameStage.checkGameOver` at `0x1b8e4`. The native method enumerates `GameStage.destroyedUnits` (ivar `+0x48`), not `liveUnits` (separate ivar `+0x44`). For each destroyed Unit it asks the mounted Pilot `isAlly` first (`faction == 0`), and asks `isLuke` only for an ally (`pilotId == 1`). The first match sets `GameStage.isGameOver = YES`; the method never writes NO. A nil Pilot follows native nil-message behavior and cannot match.
- The native boundary is: `flushSceneEvents` (`0x1a0a0`) calls `collectDestroyed` (`0x19b30`) before dispatching queued events; `collectDestroyed` reaches `checkGameOver` on its normal completion path. `processKillWithSubject:object:` (`0x167d8`) therefore performs `collectKilling` → `flushSceneEvents` / `collectDestroyed` / `checkGameOver` → `crashUnit:` / `killedUnit:` → `collectKilled`. Importantly, the current victim is not added to `destroyedUnits` until `killedUnit:` runs after that pre-kill flush. A previously destroyed allied Luke can trigger GameOver during the pre-kill flush; a Luke killed by the current callback is visible to `checkGameOver` on the next `collectDestroyed` pass. The event-Battle `finishEventAttack` path has its own explicit `checkGameOver` call.
- finish_turn_combat_branch(...) dispatches this finalizer after turnFinishedCondition is signaled and verifies the stage-level Unit.usedWeapon: handoff captured by GameStage.areaAttack. The Arch Thunder area branch does not require BattleState; a missing or mismatched stage handoff is rejected. Unresolved required Unit/Pilot facts fail closed rather than inventing the check. The ordinary finishBattle branch remains BattleState-backed.

Focused coverage includes WeaponInfo target attenuation, zero-initialized aim point, focusCell / activeWeapon preconditions, producer target order / hit-miss records / batch preflight, the 48-byte data layout / snapshot, per-target hit/miss/kill/item/event/Will, aggregate EXP / PP6 / level-up, active-Pilot Will and PP cleanup, native ally-Luke game-over predicate / monotonic flag, pre-kill flush ordering, game-over early stop, and post-signal finishTurn dispatch. The latest paired CI for head 6fcc1168e669ed9aebf9fff47893aa892d1f0aa2 executes 454 tests successfully and passes python -m compileall -q tools tests.

This is a callable, headless reconstruction of the active-turn area producer/caller, shared resource handoff and finishAreaAttack consumer, not a fully playable scenario. Arch Thunder ID0 and generic non-event IDs1–6 are composed; the scripted generic event route is separately connected for non-nil opponent targets. The actual player/AI callback sequence, AI weapon/action decision policy, broader victory/defeat conditions, real blocking waits and rendered battle effects remain outside the headless runtime.


### Native scripted event-Battle completion: `GameStage.finishEventAttack`

`HeadlessScenarioRuntime.finish_event_attack(document)` now models the post-touch tail at ARMv7 `0x1d4f0` separately from `Battle.finishBattle`:

1. It is a nonblocking handoff: the method returns `None` until the event's `userTouchCondition` predicate is signaled.
2. It requires a live `BattleState` marked `is_event == True`, with known attacker, opponent and destroyed byte.
3. When the stored 0x30-byte AttackResult is destroyed, it invokes the already reconstructed `process_kill_with_subject_object(...)` path for the Battle opponent, corresponding to native `crashUnit:` / `processKillWithSubject:object:`.
4. It calls `check_game_over()` even when the target survived.
5. It clears `GameStage.battle`.

This method deliberately does **not** call `Battle.finishBattle`, apply the ordinary Battle result consumer/EXP/Will/reward logic, set `didAttack`, or use the active-turn Arch Thunder `GameStage.areaAttack` path. The event Battle's own UI callback supplies the touch-condition signal; it is not the ordinary `showTurnResults` -> `signalUserTouch` turn-presentation flow.

Four focused tests cover surviving and destroyed event results, pre-touch waiting, regular-Battle rejection and the post-kill clear order. The latest paired CI for source head `3ceee69699bd0b598880125db2f31fc3a59875e6` passes **467 tests** and `python -m compileall -q tools tests` in both push #903 and PR #904.

The ordinary scripted-event movement and Battle path remain composed for the extracted Tianerx Optimus WeaponInfo entries 0–4. `Map.moveUnitForEventAttackBy:opponent:weapon:` receives the selected weapon index, obtains `attacker weaponInfo:selectedIndex`, and checks Manhattan distance against that record's `+0x08` minimum and `+0x0c` maximum. When movement is required, it builds the native mobility map, scans unoccupied candidate cells around the opponent and applies the selected route. This method does not call `Unit.attackRangeAfterMove:`. Generic event-area combat and active-turn non-event area combat are composed separately for IDs1–6; ordinary event-Battle movement remains Optimus-only.


### Separate native Unit.attackRangeAfterMove range-union leaf

`tools.attack_range.attack_range_after_move(...)` reconstructs the isolated range-union leaf in `Unit.attackRangeAfterMove:` (ARMv7 `0x1112c`):

- The native method scans all weapon slots and calls `isWeaponAvailable:moved:` with the slot index and the caller's moved flag. The helper receives the resulting per-slot availability booleans rather than inventing the ammo / EN / PP eligibility checks.
- For each available slot it reads the WeaponInfo signed fields at `+0x08` and `+0x0c` as minimum and maximum ordinary attack distance. A nonzero minimum becomes `NSRange(location=min, length=max-min+1)`.
- A zero minimum is the native area-weapon sentinel and that slot is skipped by this ordinary attack-range union.
- The method folds nonempty ranges with Foundation `NSUnionRange`. Since an `NSRange` cannot represent disjoint intervals, the result is the enclosing interval from the smallest minimum through the largest maximum; distances in gaps are included by the native range check.
- No available ordinary weapon returns the initialized empty range `NSRange(0, 0)`.

Eight focused tests cover inclusive boundaries, multiple ranges, gap-enclosing union, unavailable slots, area-slot exclusion, empty result and malformed inputs. This helper does not yet reproduce `isWeaponAvailable:moved:` itself. It is an isolated reconstruction of the Unit selector and is not called by `Map.moveUnitForEventAttackBy:opponent:weapon:`; that event-movement method reads the selected weapon's own WeaponInfo minimum/maximum bounds directly.


### Native scripted event-attack candidate-cell selection leaf

`tools.event_attack_movement.select_event_attack_cell(...)` reproduces the destination scan in `Map.moveUnitForEventAttackBy:opponent:weapon:` (ARMv7 `0xa768`) independently of the scenario dispatcher:

- The range input is the selected weapon's own WeaponInfo `+0x08` minimum and `+0x0c` maximum, inclusive. The method does not call `Unit.attackRangeAfterMove:`.
- It compares current attacker-to-opponent Manhattan distance first. When already within the selected weapon's range, it returns the current cell without scanning.
- When repositioning is required, the native caller prepares the attacker's pathfinding state and builds its mobility map using mobility `10000` and the attacker's `movementType`.
- Candidate radii are scanned from `minRange` through `maxRange`, inclusive. Each Manhattan ring scans four diagonal edges in order: top (left-to-right), right (top-to-bottom), bottom (right-to-left), left (bottom-to-top). Every edge includes both endpoints, so corners are visited twice.
- A candidate must be inside Map bounds and have `unitPlaced[index] == 0`. Its score is `cellMobility[index]`; the best point changes only when that score is strictly greater than the current best. Therefore ties preserve the first candidate in native scan order.
- The output point initially equals the attacker's current cell. If no unoccupied in-bounds candidate has positive remaining mobility, the search reports failure and leaves that default point unchanged.

Eight focused selector tests cover already-in-range early return, radii/bounds, scan order and corner tie behavior, occupancy, unreachable candidates, and invalid input. The selector is composed by `HeadlessScenarioRuntime.move_unit_for_event_attack(...)`, which builds the 10000 mobility map and applies the route through the logical `Map.moveUnit:toCell:` path. `execute_section(..., event_attack_rolls=...)` now consumes that movement pre-step and composes the ordinary event-Battle route for Tianerx Optimus weapons 0–4. A single directive returns with a pending user-touch handoff; it does not render/block for UI or automatically continue a multi-attack section after the handoff. Generic event-area attacks and other weapon tables remain separate.


### Runtime composition of the native event-attack movement pre-step

`HeadlessScenarioRuntime.move_unit_for_event_attack(attacker, opponent, weapon_index)` now composes the recovered movement caller for the extracted Tianerx Optimus WeaponInfo table:

1. It reads the selected weapon's static `Unit.weaponInfo:` value record, using `+0x08` / `+0x0c` as inclusive min/max distance. It deliberately does not use `weaponInfo:againstUnit:` or the separate all-weapon `Unit.attackRangeAfterMove:` union.
2. It returns before loading map data when the current Manhattan distance is already within that selected weapon's range.
3. Otherwise it loads the original stage `.fd` grid, rebuilds `unitPlaced` from the native `Map.unitList`, derives the attacker's `Unit.movementType`, and calls the existing mobility builder with native mobility argument `10000`.
4. It passes the resulting `cellMobility` grid and occupancy bytes to `select_event_attack_cell(...)`. A selected point is routed through `reconstruct_backpointer_path` and applied as the logical `Map.moveUnit:toCell:` / `Unit.setCellPosition:` sequence. Visual animation and sound remain unrendered.
5. The direct Map method is not given the separate `GameStage.unit:moveToCell:` / `Map.includesUnit:` membership gate used by scenario `#move`. No `didMove` flag or `moved` event is fabricated for this internal event-Battle repositioning.
6. If no candidate has positive remaining mobility, the start point is preserved and a headless native-alert request is recorded. Area weapons fail closed into their separate generic event-area path.

Five runtime tests cover the chosen movement path and 10000 score origin, already-in-range early exit without map I/O, no-candidate failure, direct Map movement without the GameStage membership gate, and unsupported weapon tables / indices. The selector is now consumed by the ordinary scripted event-attack command path below; generic event-area and unextracted weapon-table branches remain separate.


### Ordinary scripted `#attack` command and event-Battle composition

`HeadlessScenarioRuntime.execute_section(..., event_attack_rolls=...)` now dispatches the parsed `#attack $unit(attacker) $unit(opponent) $weapon(index) $hit(value)` form for the extracted Tianerx Optimus ordinary weapon entries 0–4.

The composition mirrors the ordinary branch of the ARMv7 call sequence:

1. Validate the four reference kinds and resolve `$weapon` / `$hit` as signed decimal integers. Both attacker and opponent must be in `GameStage.liveUnits`, matching the native `GameStage.unitAttack:opponent:weapon:damage:` gate.
2. Run `move_unit_for_event_attack(...)`, which handles selected-weapon range, occupancy, mobility 10000, candidate scan and logical movement.
3. Build the pure result using `attack_result_with_weapon(..., counter_weapon=-1)`; apply `$hit` through `apply_event_attack_damage_argument(...)`. Positive values replace damage, zero/other negatives retain the calculated value, and `-1` uses an explicitly injected die roll to force destruction when the result did not already destroy the target.
4. Call `Unit.usedWeapon:` resource accounting only after the final result has been built and adjusted.
5. Create an event `BattleState` with `counter_weapon=-1`, `is_event=True`, copy the final AttackResult into it, and record the `showEventBattleSceneWithResult:` / player-status-save / animation requests. Rendering and blocking are not simulated.
6. Expose `signal_event_user_touch()` as the event-Battle UI callback handoff. Once signaled, the existing `finish_event_attack(document)` tail performs the destroy/kill-event path if needed, always checks game over, and clears the Battle.

Deterministic randomness is explicit: pass an `EventAttackRolls` value keyed by the original directive line to `execute_section`. It provides the hit roll, critical roll when a hit requires one, and the `DLRollDice(100)` force-destroy roll only when required. An absent roll set stops the directive before any mutation; the full route is preflighted on a cloned RuntimeState before committing logical movement, resource costs, Battle state and event records.

Five focused tests cover a surviving event Battle and its touch/finish tail, positive damage override, injected `$hit(-1)` destruction and kill processing, missing-roll atomic failure, and fail-closed area-weapon separation. The paired CI suite contains **493 tests** and passes `python -m compileall -q tools tests`.

Scope remains limited: all static WeaponInfo tables are extracted, but dynamic `weaponInfo:againstUnit:` / AttackResult formulas and ordinary event-attack movement/Battle integration remain implemented only for Tianerx Optimus; generic area IDs 1–6 are still a separate uncomposed event path. Player/AI turn callbacks, actual UI/animation/audio, blocking waits and a complete mission remain outstanding. Event Battle completion is not routed through ordinary `Battle.finishBattle` or the active-turn Arch Thunder `GameStage.areaAttack` path.


### Native scripted generic event-area route — IDs 1–6 connected through execute_section

The ARMv7 control flow for an area-weapon scenario `#attack` is distinct from both the ordinary event-Battle route and the active-turn Arch Thunder route:

1. `GameStage.eventAttackBy:opponent:weapon:damage:` (`0x1d555`) classifies the selected slot with `Unit.isAreaWeapon:`. For an area weapon it calls `aimAreaAttackBy:target:` (`0x1e17d`), then `areaAttackByAI:isEvent:damage:` (`0x178bd`) with `isEvent = YES`, sets `didAttack`, and signals the event user-touch condition. It does not create an ordinary event Battle.
2. `aimAreaAttackBy:target:` rejects areaWeaponId0; generic IDs1–6 map to Circle, BlazeSpout, Linear or BigBang shapes (ID7 returns nil). For the scripted non-nil target, Linear and BlazeSpout use the opponent's cellPosition as the direction aim point. The AI-only nil-target path searches candidate aim points using `gainOfAreaAttack:`; the native score and directional perimeter-search leaf are now implemented below, but the result is not yet connected to the active AI/non-event area caller.
3. `areaAttackByAI:isEvent:damage:` obtains `Unit.areaWeaponIndex`, requests the area-attack presentation, calls `genericAreaAttackByUnit:weapon:isEvent:damage:` (`0x1d27d`), then consumes `Unit.usedWeapon:` exactly once after the loop.
4. The generic enumerator snapshots `liveUnits`, skips the attacker, tests each remaining Unit's cellPosition against the current shape, and preserves live-unit order. With `isEvent = YES`, it dispatches each eligible target to `eventAttackBy:opponent:withAreaWeapon:damage:` (`0x1d40d`); the non-event path instead uses `attackWithAreaWeaponBy:opponent:`.
5. The per-target event method builds its own AttackResult using `attackResultWithWeapon:againstUnit:damage:`. Hit requests formation dismissal and the hit effect, applies negative damage via `adjustHP:`, and calls `crashUnit:` for destruction; a miss requests `showEvadeEffect`. This is direct per-target processing, not a Battle scene. The method itself does not collect separate `attacked` / `missed` pairs.

The scripted non-nil-target path is now composed in `HeadlessScenarioRuntime.execute_generic_event_area_attack_command(...)` and connected to `execute_section(...)` for areaWeaponId1–6. Supply deterministic dice with `event_area_attack_rolls={line: {target_name: EventAttackRolls(...), ...}}`; an optional `event_area_attack_field_grids={line: FieldTypeGrid(...)}` injects the map's resolved field data, otherwise the runtime loads the scenario's original `.fd` map. The target roll keys must exactly match the native shape selection, which requires more than three live Units, treats the specified opponent as a non-nil aim point, skips the attacker, preserves liveUnits order, and applies no faction filter.

For each selected target, the runtime builds a fresh AttackResult through the shared `attack_result_with_weapon(..., counter_weapon=-1)`, applies the script's `$hit` damage-object semantics, then invokes `process_generic_event_area_target(...)` for the direct hit/evade/HP/crash sequence. Destroyed targets reuse the existing `processKillWithSubject:object:` / pre-kill flush / `killedUnit:` transition. After all selected targets are processed, the attacker consumes `Unit.usedWeapon:` once (ammo / EN / pending Will), then the stage marks `didAttack` and exposes a nonblocking `userTouchCondition` handoff. No Battle is manufactured, and the active-turn Arch Thunder finalizer is not used. The runtime clones state for preflight and commits only after every target and resource step validates.

Shape/ID details: ID1 BlazeSpout, ID2 Linear, ID3 Circle, ID4 BigBang, IDs5/6 Circle; ID0 is the separate Arch Thunder route and ID7 (Hecatomb) maps to nil. Geometry lives in `tools/attack_area_geometry.py`; ordered selection uses `select_event_area_attack_targets(...)`; direct target HP handling lives in `tools/event_area_attack.py`. All 151 WeaponInfo records across 43 native UnitInfo IDs are now used for the dynamic WeaponInfo / AttackCalculation / AttackResult and resource paths.

The AI nil-target score and aim-point search are now implemented as standalone helpers: `native_area_attack_gain_score(...)` and `select_ai_area_attack_aim_point(...)`. The former counts in-area non-allies minus allies (score zero unless enemy count exceeds two); the latter handles Circle/BigBang directly and scans only the native ±10-cell map-clamped perimeter for Linear/BlazeSpout with liveUnits order, strict-greater tie handling and the native more-than-three-live-Units guard. This helper has not yet been connected to `aimAreaAttackByAI:target:nil` or `areaAttackByAI:isEvent:damage:`; the non-event generic area fan-out/resource/finalization route remains open. Actual rendering/animation/blocking waits, real player/AI callback execution, and integration into a complete playable mission also remain. Ordinary event movement/Battle sequencing remains Optimus-only. Hecatomb ID7 still produces nil shape; do not silently substitute another area class.


## 2026-12-07 progress — native Map per-unit battle expectation

Added the per-target scan in tools/ai_expectation.py from ARMv7 IMP Map.battleExpectationOfUnit:atPosition:moved: (0x9cfd). native_unit_is_enemy mirrors Unit.isEnemyUnit: / Pilot.isEnemy: using Pilot faction comparison, including the native nil-Pilot cases; Unit.faction and playerControlled are not substitutes. native_weapon_for_attack mirrors Unit.weaponForAttackAgainst:hasMoved:isCounter: (0x29469): ascending weapon scan, availability gate, area-weapon exclusion, native low-hit, lethal, and nonlethal good/excellent-accuracy decision tree, damage and energy preference. The counter weapon is selected with hasMoved=NO and isCounter=YES; the active weapon uses the method's moved argument and isCounter=NO.

The per-unit evaluator temporarily sets the active Unit's candidate position, walks GameStage.liveUnits in order, chooses each enemy's counter weapon before the active Unit's own weapon, and applies the attackType combination (own; own/3-counter; own-counter/2; own-counter/10) only when the active Unit's own selector returns a non-negative weapon index. The native branch at Thumb 0x9e28 -> 0x9e9e skips that enemy candidate when the active Unit has no weapon; an enemy counter weapon on its own is insufficient. The first equal-scoring eligible target is preserved and the original position is restored in finally. Tests cover faction semantics, area exclusion, weapon ranking, attack/counter scoring, counter-only rejection, stable ties, no-target defaults and exception cleanup.

Historical boundary at the per-unit scorer checkpoint; superseded by the following outer Map.battleExpectation: implementation. The returned numeric score is reconstructed; the remaining opaque 20-byte payload is not fabricated because it includes process-local native identity. The defensive PP9/PP10/PP12 helper still requires the outer Map expectation callback; the live runNonPlayerTurn defensive fallback is not yet end-to-end connected. Weighted project progress remains 36.3%.


Weapon selection and availability both now use native Unit.energyConsumption: semantics: active PP14 removes EN cost for ordinary (non-area) weapons, but not area weapons. An additional availability test covers the PP14 discount at zero current EN. Missing weapon indexes remain `-1`; the per-unit scorer now follows the native negative-own-weapon branch and drops that enemy candidate even when its counter weapon is available.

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

Added execute_non_player_turn_post_pp_action(...) for the next runNonPlayerTurn block. When the Map report contains an opponent it requests Unit.aiUseFullForce, records the raw _DLWaitTime argument 0x33333333 when the selected CGPoint differs, applies the already reconstructed Map mobility backpointer path through logical setCellPosition updates, requests GameStage.focusActiveUnit, records the exact ABI argument values passed to Unit.aiUsePsychicsAgainst:opponentWeapon:withWeapon:, loads but does not message showAttackPanelForAIAttack, stores GameStage.opponentUnit and opponentWeapon=-1, then records GameStage.maybeDoBattle. If no opponent is selected, the composer executes Map.moveAsMovePattern: target selection and approach routing before maybeDoBattle; the nil-opponent branch signals turnFinishedCondition synchronously.

The method now models the selected-opponent aiUseFullForce / PP5 decision and the Veto/Aim/Strengthen/Elude-Fortify psychic PP leaves when their required inputs are available. Attack-panel rendering, worker/main-thread scheduling, animation/audio and blocking waits remain external. With no attackable Battle opponent, maybeDoBattle takes the native nil-opponent arm and signals turnFinishedCondition. MovePattern still executes its own target selection and approach routing; the deterministic replay checks Map scoring -> MovePattern 4 / targetRegion -> approach route -> maybeDoBattle -> synchronous turn-finished signal -> finishTurn presentation.


## 2026-12-07 progress — complete the selected-target / targetless branch after PP

The accepted NativeMapBattleExpectationReport is now attached to NativeDefensivePPActionsReport. It is the report whose score actually survives the PP comparison: baseline initially, then only a candidate whose score strictly improves the accepted expectation. This preserves the position, opponent and weapon indexes needed by the next runNonPlayerTurn block.

Added execute_non_player_turn_post_pp_action(...) and connected it to the one-call composer whenever the native Map report is available. The selected-opponent branch follows the recovered order: Unit.aiUseFullForce request; GameStage.activeWeapon = report +8; when CGPoint differs, set didMove, request _DLWaitTime with raw argument 0x33333333, invoke Map.moveUnit:toCell: using the existing mobility backpointers for logical Unit position updates, then request focusActiveUnit; invoke Unit.aiUsePsychicsAgainst:opponentWeapon:withWeapon: with the corrected native ABI arguments (report +0x18 in `opponentWeapon` / r3, report +0x08 on the stack as `withWeapon`); the selector `showAttackPanelForAIAttack` is loaded but not messaged; store opponentUnit and opponentWeapon=-1; finally request maybeDoBattle.

If there is no selected opponent, the branch executes the reconstructed Map.moveAsMovePattern: target selection and two-phase approach routing, then calls maybeDoBattle. A selected approach equal to the actor's current cell does not call Map.moveUnit:toCell:; when no opponent exists, maybeDoBattle synchronously signals turnFinishedCondition. The deterministic targetless replay covers this transition and finishTurn presentation. Actual view rendering, the asynchronous processProvoking thread on the selected-opponent branch, battle animation/audio and blocking waits remain outside the headless runtime.


## 2026-12-07 progress — Unit.aiUseFullForce / PP5 probability

Added tools/ai_full_force.py from ARMv7 IMP Unit.aiUseFullForce (0x293c1 / Thumb 0x293c0) and Pilot.willPowerLevel (0xb535 / Thumb 0xb534). The method first requires Pilot.canUsePP:5, then reads ppLevel:5, willPowerLevel and Unit.attackType. The exact probability gate is arc4random() % 10 < ppLevel[5] * willPowerLevel * attackType + 1; success calls the existing activate_pilot_pp(..., 5) implementation. The willPowerLevel getter returns 2 above 119 Will, 1 above 89 Will, and otherwise returns 0/1 according to whether current Will is at or below baseWillPower - 10 (baseWillPower is PilotInfo.initialWillPower).

HeadlessScenarioRuntime.execute_non_player_turn_post_pp_action(...) now runs this PP5 decision when the selected-opponent branch reaches aiUseFullForce. The random word from native arc4random is an explicit optional input; when absent the headless report records eligibility and threshold but does not invent a roll or activate PP. Six tests cover native Will thresholds, modulo-10 arithmetic and strict comparison, PP5 activation, canUsePP rejection, missing random injection and the post-PP runtime handoff.


## 2026-12-07 ARMv7 recheck — correct post-PP caller effects

The caller register/stack setup at runNonPlayerTurn 0x1df34 was checked directly against the two weapon fields written by Map.battleExpectationOfUnit:. It passes the selected active-Unit weapon from expectation +0x08 in r3 (the selector's second explicit argument), and the opponent counter weapon from +0x18 as the third stack argument. The existing headless argument mapping is therefore retained; swapping these values based only on the selector labels would be incorrect.

Corrected the post-PP handoff elsewhere: Map.hideFocus is requested before Map.moveUnit:toCell:; showAttackPanelForAIAttack is only loaded as a selector in runNonPlayerTurn and is not messaged there, so the false direct panel event is removed. maybeDoBattle's immediate effects are now represented: endUserTurn first; with an opponent, didAttack=NO, removeFlag:@"sys_battledisagreed", then performSelectorInBackground:withObject:processProvoking; with no opponent, signalTurnFinished synchronously. The background provoking / main-thread finishedProvoking / eventual enterBattle or signalTurnFinished path remains asynchronous and is not simulated.


## 2026-12-07 progress — native Map.moveAsMovePattern: target selection

Added the first half of Map.moveAsMovePattern: (ARMv7 IMP 0xabed). The headless helper mirrors preparePathFindingForUnit: buffer reset, Unit.aiMobility (zero for pattern 5, otherwise Unit.mobility), the +0x2710 movement budget, and Unit.movementType. This first map is built without occupancy penalty; Map.placeAllUnits is a later routing phase.

The MovePattern switch now has a pure target-selection leaf for patterns 0–4: pattern 0 scans Map.unitList enemies and retains the first nearest Manhattan target; pattern 1 chooses the enemy cell with greatest remaining cellMobility; pattern 2 uses targetUnit.cellPosition; pattern 3 uses targetPos; pattern 4 scans targetRegion in X-major/Y-minor order for the highest remaining cellMobility. Strict comparisons preserve native first-tie behavior. Pattern 5 selects no target. The post-PP report can include this target selection when its original .fd field grid is supplied or can be loaded from map_directory.

Historical first-phase checkpoint; superseded by the completed second-phase implementation recorded below. The active runtime now performs occupancy placement, FIFO approach selection, landing-cell resolution and logical movement-path application.


## 2026-12-07 progress — native MovePattern approach routing

Completed the second phase of `Map.moveAsMovePattern:` (ARMv7 IMP `0xabed`) in `tools/ai_move_pattern.py` and connected it to `HeadlessScenarioRuntime.execute_non_player_turn_post_pp_action(...)`.

The native phases use two distinct mobility buffers and they must not be conflated:

1. The first map is rooted at the active Unit's original cell and uses `Unit.aiMobility + 0x2710`. It remains the actor-rooted reachability map.
2. After target selection, the method builds a second map rooted at the selected target with the fixed `0x26ac` mobility argument. Its `cellMobility` is retained temporarily for approach scoring and its `scratchPad` backpointers are retained for the later movement call. The original actor-rooted `cellMobility` buffer is restored on the Map.
3. `Map.placeAllUnits` marks every current `Map.unitList` position. The active Unit's original cell is cleared and passed to `PointQueue.addPoint:`.
4. The FIFO queue examines neighbours in right, down, left, up order. An occupied neighbour is enqueued only if its actor-rooted `cellMobility` is strictly greater than `0x2710`; its `unitPlaced` byte is cleared at enqueue time.
5. Every popped cell with a cleared placement byte competes by target-rooted `cellMobility`. Higher remaining mobility wins. Equal scores use the native `abs(abs(dx) - abs(dy))` tie metric relative to the original actor cell; strict comparisons preserve the first complete tie.
6. If the selected point equals the actor's original cell, the native method returns without waiting or invoking `Map.moveUnit:toCell:`. Otherwise it requests the native wait, hides the focus and calls `Map.moveUnit:toCell:`. The latter rebuilds enemy-only placement, resolves an empty cell with `emptyCellNearCell:`, and consumes the retained backpointer grid.

The headless route report exposes the queue order, selected approach point, requested cell, enemy-safe resolved destination and backpointer waypoints. The post-PP runtime now connects this report to `Map.moveUnit:toCell:`, records the wait/focus/movement requests and applies the resolved logical waypoints to `Unit.cellPosition`. Rendering and movement animation remain external requests; the headless runtime does not claim to render the game.

Regression coverage now includes an isolated target with no occupied route, an occupied ally/enemy chain, enemy-safe destination resolution, first-tie behaviour in target selection, the no-move-at-origin branch, and the post-PP runtime handoff. GitHub Actions push run [#1347](https://github.com/metastigma-translations/Eustrath/actions/runs/47755822103) passed **643 tests** and `python -m compileall -q tools tests`.


## 2026-12-07 ARMv7 recheck — MovePattern post-move UI selector

Verified the tail of `Map.moveAsMovePattern:` directly in the retained ARMv7 executable (`Map.moveAsMovePattern:` IMP `0xabed`, Thumb `0xabec`). When the selected approach point differs from the active Unit's saved original CGPoint, the native sequence is:

1. `_DLWaitTime(0x33333333)`;
2. obtain `Map.fieldScreen` and send `FieldMapScreen.hideFocus`;
3. call `Map.moveUnit:toCell:` with the active Unit and selected approach CGPoint;
4. obtain `Map.fieldScreen` again and send `FieldMapScreen.showAttackPanel:` with integer argument `2`.

The final message is **not** `showAttackPanelForAIAttack`, and it is not sent when the selected point equals the actor's current position. The post-PP integration now records the precise selector and argument as `field_map_attack_panel_requested` / `move_pattern_attack_panel_argument`; it does not claim that a panel was rendered. The focus-hide request is now correctly attributed to `FieldMapScreen.hideFocus`.

Regression coverage asserts the exact argument `2` and ordering after `Map.moveUnit:toCell:` but before `maybeDoBattle`. The no-move-at-origin route remains free of the wait, focus-hide, movement and attack-panel requests.


## 2026-12-07 progress — composed GameStage.finishTurn through user-touch handoff

Added `HeadlessScenarioRuntime.finish_turn_before_user_touch(document)` as the orchestration layer over the existing verified finishTurn leaves. The method is deliberately a connector, not a second implementation of combat or turn accounting.

The order was checked in ARMv7 `-[GameStage finishTurn]` (IMP `0x1da61`, Thumb `0x1da60`) and matches the current helpers:

1. Wait for the `turnFinishedCondition` predicate as a nonblocking gate.
2. Run `finish_turn_combat_branch(document)`: when `didAttack` is set, dispatch the correct `finishAreaAttack` or `finishBattle` branch and require its resource/result handoff to be complete.
3. Run `apply_signaled_finish_turn_accounting()`: final-cell `collectMovedWithUnit:toCell:`, `Pilot.movePPUsed` (PP flag 10), idle `triggerWillPowerChange:10` when appropriate, and the native action-gauge decrement / PP13 suppression.
4. Call `prepareWaitingUserTouch`, then `showTurnResults`, including the existing live-Unit Will flush.
5. Return at `waitForUserTouch` as a nonblocking handoff. The external UI callback calls `signal_user_touch()`; only then does the existing `finish_turn_presentation(document)` hide results, clear the screen's Battle reference, stop battle music and flush scene events.

If the combat branch returns an unsupported result, the pipeline stops before unit accounting or turn-result presentation and returns the reason. A missing `turnFinishedCondition` signal returns `None` with no state changes. Duplicate pre-touch execution is rejected. No blocking OS wait, user input, rendered panel, or animation is fabricated.

Three integration tests cover the full no-attack/move-only route through touch and presentation, the unsignaled-condition no-op, and duplicate-call rejection. GitHub Actions push run [#1361](https://github.com/metastigma-translations/Eustrath/actions/runs/47756925708) passed **646 tests** and `python -m compileall -q tools tests`.


## 2026-12-07 progress — processProvoking / finishedProvoking / enterBattle handoff

Reconstructed the worker-to-main-thread chain after `GameStage.maybeDoBattle`:

- `processProvoking` (ARMv7 IMP `0x16729`) calls `collectProvokedWithSubject:object:` (IMP `0x16905`, native condition ID 1 / `provokedwith`) using activeUnit and opponentUnit, then calls `flushSceneEvents` and schedules `finishedProvoking` through `performSelectorOnMainThread:withObject:waitUntilDone:` with nil / NO.
- `finishedProvoking` (IMP `0x18205`) checks `hasFlag:@"sys_battledisagreed"`. If the flag is present after the provoked event scripts run, it calls `signalTurnFinished`; if the flag is absent, it calls `enterBattle`.
- `enterBattle` (IMP `0x18071`) dismisses the active and opponent formations, creates `Battle` with `initWithUnit:weapon:againstUnit:counterWeapon:`, stores it on GameStage, then calls `Battle.showBattleScene`.

Added three headless leaves:
- `process_provoking(document)` queues the native `provokedwith` pair events, dispatches `flush_scene_events`, and returns an explicit main-thread callback request. It does not create an OS worker thread or autorelease pool.
- `finished_provoking(process_report)` accepts only a completed worker report and follows the exact flag branch.
- `enter_battle()` builds `BattleState` from the four native GameStage fields, records both formation dismissals, and requests `Battle.showBattleScene`. It does **not** invent attack dice, apply results, consume weapon resources, or render a battle; those remain explicit later battle-resolution steps.

Regression tests cover the reversed native pair-noun matching for `provokedwith`, a scenario event that restores `sys_battledisagreed` and therefore signals the turn without creating Battle, the absent-flag path that initializes Battle and requests its scene, and fail-closed behavior when event flushing cannot complete. GitHub Actions push run [#1371](https://github.com/metastigma-translations/Eustrath/actions/runs/47757493846) passed **649 tests** and `python -m compileall -q tools tests`.


## 2026-12-07 progress — Battle.showBattleScene primary / counter composition

Reconstructed the ordinary `Battle.showBattleScene` producer sequence from the retained ARMv7 binary:

- `Battle.showBattleScene`: IMP `0x28989`, Thumb `0x28988`.
- `Battle.savePlayerStatus`: IMP `0x27e75`, Thumb `0x27e74`. It reads the Battle attackUnit's mounted Pilot and calls `FieldScreen.savePlayerPilot:` only when `Pilot.isPlayerControlled` is true. The headless runtime records that persistence request without writing platform save data.
- The primary result is built by sending `attackResultWithWeapon:againstUnit:counterWeapon:` to Battle.attackUnit, using Battle.attackWeapon, Battle.opponentUnit and Battle.counterWeapon. The returned AttackResult is stored before `Unit.usedWeapon:` consumes the attacker's ammo / EN / pending Will.
- If the primary result is not destroyed and Battle.counterWeapon is nonnegative, the same method is sent to Battle.opponentUnit using Battle.counterWeapon as the defender's weapon slot, Battle.attackUnit as the target and `counterWeapon=-1`. The reverse result is stored before the defender's `Unit.usedWeapon:` call. If the primary result destroyed the target or Battle.counterWeapon is negative, the reverse result receives the native `damage=-1` no-counter sentinel.
- `Battle.showBattleAnimation` (IMP `0x27f09`, Thumb `0x27f08`) is called after result/resource construction. It branches on `DarkTouch.showBattle` to a battle-screen presentation or direct result effects, then reaches `battleSceneFinished` after the presentation. The headless runtime records the outer animation request; rendering and the final UI callback remain separate.

Important ABI correction: `Battle.counterWeapon` is copied from `GameStage.opponentWeapon`. It is **not** an alternate damage mode only. A nonnegative value is the selected defender WeaponInfo slot and also enables the reverse result. The ordinary calculation treats `-3` and `-2` as its two special hit/damage modifiers; `-1` and nonnegative slot values take the unmodified calculation branch. `attack_result_with_weapon(..., counter_weapon=...)` now accepts any signed 32-bit native value rather than incorrectly rejecting positive defender slots.

Added `HeadlessScenarioRuntime.execute_battle_show_battle_scene(...)`. It preflights both result calculations and both resource mutations on a detached state before committing anything, requires injected dice only for the branches that actually roll, then reuses the existing primary and counter result/resource helpers. It returns with an explicit `awaiting_battle_scene_finish` state; it does not apply HP/EXP yet. The already reconstructed `finish_battle_scene()` remains the separate callback that applies primary then counter results and signals `turnFinishedCondition`.

Regression coverage includes the no-counter branch and `savePlayerStatus` player/non-player behavior, the complete primary → resource → counter → resource → animation order, missing counter dice atomic rejection, and positive counter-slot parity with the unmodified primary calculation. GitHub Actions push run [#1385](https://github.com/metastigma-translations/Eustrath/actions/runs/47760635681) and pull_request run [#1384](https://github.com/metastigma-translations/Eustrath/actions/runs/47760632371) both passed **655 tests** and `python -m compileall -q tools tests`.


## 2026-12-07 progress — complete ordinary Battle → finishTurn → touch lifecycle

Extended the ordinary Tianerx Optimus battle composition test into a single cross-callback replay:

`enterBattle` → `execute_battle_show_battle_scene` → `finish_battle_scene` → `finish_turn_before_user_touch` → external `signal_user_touch` → `finish_turn_presentation`.

This exercises Battle construction, primary result/resource use, no-counter sentinel, battle-result HP application and turn-finished signaling, the ordinary `finishBattle` branch, active-Unit finish-turn gauge / PP accounting, Pilot Will display flush, the user-touch condition, then the hide / clear Battle reference / stop battle music / scene-event flush tail. The battle scene itself remains a UI request; dice are injected, not generated.

The integration also exposed and fixed a no-counter finalization assumption: when `counterResult.damage < 0`, native `opponentCountered` is false and the player-Pilot experience selector does not read `counterResult.destroyed`, `experience` or `level`. `prepare_battle_finish_experience` now reads reverse-result fields only when `damage >= 0`; the no-counter sentinel is sufficient to preserve the primary result's experience/level.

The test fixture explicitly initializes Tiana and Inishiard factions before the already reconstructed `collectDestroyed → checkGameOver` pass. A living ally Luke is not a GameOver trigger; only a destroyed ally Luke in `destroyedUnits` matches this predicate.

The complete lifecycle is covered in one test, while the component leaves retain their own focused tests. GitHub Actions push run [#1407](https://github.com/metastigma-translations/Eustrath/actions/runs/47761553986) and pull_request run [#1406](https://github.com/metastigma-translations/Eustrath/actions/runs/47761545661) both passed **656 tests** and `python -m compileall -q tools tests`.


## 2026-12-07 progress — composed finishedProvoking → Battle.showBattleScene handoff

Added `HeadlessScenarioRuntime.continue_after_finished_provoking(...)` to connect the main-thread callback branch to the ordinary battle producer:

- It requires the completed `ProcessProvokingReport` from the worker phase and calls the existing `finished_provoking(...)` leaf exactly once.
- When `sys_battledisagreed` has been re-added by provoked event scripts, the native path signals `turnFinishedCondition` and returns without requiring a field grid or random rolls. No Battle is allocated.
- Otherwise it requires an original `.fd` `FieldTypeGrid` and injected primary dice, then runs the existing `enter_battle()` and `execute_battle_show_battle_scene(...)` implementations. Primary and optional counter AttackResults/resources are composed before `Battle.showBattleAnimation` is requested.
- The report stops at `battleSceneFinished`. The real UI/animation completion callback is not fabricated; the caller subsequently invokes the existing `finish_battle_scene()`, followed by `finish_turn_before_user_touch()`.

Two new tests exercise both continuations: the no-battle disagreement signal with no random/map inputs, and the complete no-counter enterBattle → primary result/resource → animation request path. GitHub Actions push run [#1417](https://github.com/metastigma-translations/Eustrath/actions/runs/47761839297) and pull_request run [#1416](https://github.com/metastigma-translations/Eustrath/actions/runs/47761833487) both passed **658 tests** and `python -m compileall -q tools tests`.


## 2026-12-07 progress — native psychic PP chain (Veto → Aim → Strengthen → Elude/Fortify)

The selected-opponent branch of execute_non_player_turn_post_pp_action(...) now runs the recovered psychic PP leaves in selector order: Veto PP4, Aim PP0 with isFirst=YES, Strengthen PP2, then the conditional Elude/Fortify PP1/PP3 leaf. Reports are retained on the post-PP result and ordered scene-event records. Aim and Strengthen still require the original .fd FieldTypeGrid; when it is unavailable the runtime leaves those calculations unresolved rather than guessing terrain.

### Corrected native ABI at the runNonPlayerTurn call site

The ARMv7 instructions at Thumb 0x1df34 / 0x1df36 pass expectation +0x18 (the defender's selected counter-weapon slot) in r3 as the selector's opponentWeapon argument, and expectation +0x08 (the active Unit's selected weapon slot) on the stack as withWeapon. Aim and Strengthen consume the active Unit's +0x08 weapon; Elude/Fortify consumes the opponent's +0x18 counter weapon. The integration test checks both mappings and event order.

### Native decision leaves

- **Veto / PP4** — Unit.aiUseVetoAgainstUnit: (Thumb 0x28ad0). Requires base ppLevel[4] > 0; Doom Pilot takes the temporary PP4 branch. Ordinary pilots compare current Will against Unit.willReq = max(100, max WeaponInfo[i].wordAt(+0x18)), adjusted by overlap with the opponent's active PP0/1/2 levels. AttackType 1/2/3 use their strict Will-margin gates.
- **Aim / PP0** — Unit.aiUseAimAgainstUnit:withWeapon:isFirst: (Thumb 0x28640). Probes temporary PP0, calculates baseline/candidate attacks with the active Unit's withWeapon, cancels the probe before policy evaluation, and reactivates PP0 temporarily only when accepted. The policy includes Doom Pilot's strict hit-improvement check, attackType hit gates, lethal/nonlethal Will-delta scoring, first-use trigger-5 adjustment, damaged-target penalty and strict 20,000 score threshold.
- **Strengthen / PP2** — Unit.aiUseStrengthenAgainstUnit:withWeapon: (IMP 0x28479, Thumb 0x28478). Compares the baseline with a temporary PP2 candidate, cancels the probe, applies the native lethal/nonlethal attackType hit and Will thresholds, and leaves accepted PP2 temporary for the common cost path.
- **Elude/Fortify / PP1 + PP3** — Unit.aiUseEludeAndFortifyAgainstUnit:opponentWeapon: (IMP 0x280e5, Thumb 0x280e4). The helper calculates the incoming attack using the opponent's weapon slot, probes PP1 then PP3, cancels each temporary probe, and finally activates only the accepted PP flags. Doom Pilot may select PP1 and PP3 together when PP1 strictly lowers incoming hit chance and PP3 strictly lowers incoming damage. Ordinary pilots use separate lethal and nonlethal rules:
  - Lethal baseline: AttackType 3 selects PP3 only when baseline hit chance is above 40 and current HP exceeds the PP3 candidate damage; AttackType 2 requires hit chance above 30, then selects PP3 when it makes the attack nonlethal, otherwise PP1 when the PP1 hit improvement is above 17; AttackType 1 requires hit chance above 10 and a PP3 candidate that no longer kills.
  - Nonlethal baseline: AttackType 3 requires Will margin >9, baseline hit >59, residual current HP <30% maxHP and baseline damage >= floor(currentHP/2). AttackType 2 requires Will margin >4, hit >49, residual current HP <2/3 maxHP, baseline damage >=2/3 maxHP and >= floor(currentHP/3); PP1 becomes eligible when hit improvement >29 or baseline hit >89. AttackType 1 requires Will margin >0, hit >29, residual current HP <maxHP/2 and baseline damage >=floor(currentHP/3).
  - When the ordinary policy reaches the shared reduction, PP3 is eligible only for ppLevel[3] > 1 and 30 * ppLevel[3] > 2 * hitImprovement. If both PP1 and PP3 are eligible, the greater learned PP level wins; ties select PP1. All comparisons retain their strict native boundaries.

### Conditional caller boundary

The outer aiUsePsychicsAgainst:opponentWeapon:withWeapon: call now invokes the already reconstructed `attack_expectation_with_weapon(..., is_counter=False)` leaf for the active Unit's selected weapon whenever the opponent weapon slot is nonnegative. The `AttackExpectation` report retains the native binary64 score, lethal classification, accuracy multiplier and nested raw `AttackCalculation`. The caller's Elude/Fortify branch uses the native lethal classification and the original raw hit word for its attackType-specific low-hit gates (type 3 <=39, type 2 <=69, type 1 <=89); the doubled expectation hit value on lethal attacks is recorded for scoring but is not substituted into those raw-hit comparisons. The report is stored on `NonPlayerTurnPostPPActionReport` and emitted in the gate scene event. The scorer itself was previously implemented at IMP `0x28885`; this change connects it to the post-PP caller instead of calculating the same attack directly.

The actual attack-panel rendering, animation, audio and worker/main-thread scheduling remain requests, not rendered gameplay or real asynchronous threads. showAttackPanelForAIAttack is loaded in the native callback but is not messaged there.

GitHub Actions push run #47772100052 (https://github.com/metastigma-translations/Eustrath/actions/runs/47772100052) and pull_request check #47772105342 (https://github.com/metastigma-translations/Eustrath/actions/runs/47772105342/job/146470734502) both succeeded on commit eff29917f94a99d648064606d9173cd7c7de3d24; each ran 680 tests and python -m compileall -q tools tests.

## 2026-12-07 — one-call headless `runNonPlayerTurn` through `maybeDoBattle`

`HeadlessScenarioRuntime.execute_non_player_turn_area_then_defensive_pp_fallback(...)` is now covered as the single callable composer for the recovered non-player decision path. Its connected order is:

1. PP activation prefix (PP7 healing, gated PP13/PP8 random activations).
2. `Unit.canRepair` / `Map.repairByAI:`; a successful repair signals `turnFinishedCondition` and returns before later work.
3. `Map.getShortestPathFromUnit:` preparation and the first generic area-weapon policy branch. Successful AI area attack sets `didAttack` and signals the turn condition, returning early.
4. Native `Map.battleExpectation:` and defensive PP9/PP10/PP12 temporary probes / strict-improvement activation when repair and area branches decline.
5. If the Map report selects an opponent: PP5 `aiUseFullForce`, selected-cell movement when required, Veto PP4, Aim PP0, Strengthen PP2, the conditional Elude/Fortify PP1/PP3 gate and leaf, then `maybeDoBattle`.
6. If the Map report has no opponent: run the reconstructed `Map.moveAsMovePattern:` selection/route branch, then `maybeDoBattle`; its nil-opponent arm signals `turnFinishedCondition` synchronously.

The new `test_one_call_composes_run_non_player_turn_through_maybe_do_battle` supplies a deterministic Map expectation report for a selected opponent at the active Unit's current cell. It verifies all branch reports, state handoff, selected weapon/opponent slots, PP decision results, and scene-event order through `removeFlag:@"sys_battledisagreed"` and the `performSelectorInBackground:withObject:` request for `processProvoking`. Existing tests continue to exercise early repair/area returns and the no-opponent / MovePattern path.

### Remaining execution boundary

This is a headless composition of recovered state and decisions, not execution of the original Objective-C `runNonPlayerTurn` method in the game process. It does not create or run the real `processProvoking` worker thread, dispatch `finishedProvoking` on the main thread, render field/battle UI, play animation/audio, or block on native waits. Random values that would come from `arc4random()` remain deterministic injected inputs; the original `.fd` FieldTypeGrid is passed by the caller or resolved through `map_directory`. `startPlayerTurn` / player scripting and mission-level win/lose completion remain separate work.

GitHub Actions push run [#47773255042](https://github.com/metastigma-translations/Eustrath/actions/runs/47773255042) passed **681 tests** and `python -m compileall -q tools tests` on commit `51685db4c5642cf60f72cc98137cb106ff10a4b9`.

## 2026-12-07 — end-to-end NPC turn through Battle and finishTurn

Extended the one-call `runNonPlayerTurn` composer integration test past the `maybeDoBattle` boundary. The test now runs the following deterministic headless sequence:

1. `prepare_active_unit_turn(...)` — recovered `GameStage.playATurn` prefix, including active-Unit EN recovery, conditional PP cleanup, action-flag reset and turn-finished condition preparation.
2. `execute_non_player_turn_area_then_defensive_pp_fallback(...)` — repair / area / Map expectation / PP9-10-12 / movement / PP5 / psychic PP decision path through `maybeDoBattle`.
3. `process_provoking(document)` — collect `provokedwith`, flush scenario events and record the `finishedProvoking` main-thread selector request.
4. `continue_after_finished_provoking(...)` — explicitly step the main-thread callback. With no disagreement flag re-added, execute `enterBattle` and `Battle.showBattleScene`, including primary AttackResult creation, `Unit.usedWeapon:` resource consumption and the battle animation request.
5. `finish_battle_scene()` — apply the ordinary primary result and signal `turnFinishedCondition`.
6. `finish_turn_before_user_touch(document)` — run the ordinary `finishBattle` / active-Unit gauge accounting / turn-results presentation preparation.
7. External `signal_user_touch()` and `finish_turn_presentation(document)` — finish the hide-results, clear-Battle-screen, stop-music and scene-event-flush tail.

The test's Map-expectation report is injected to keep this integration fixture focused on state continuity; the native Map scorer and all AI decision leaves remain separately tested. The `processProvoking` and `finishedProvoking` methods are invoked explicitly and sequentially: the test does not create actual OS threads or claim real main-thread scheduling. The battle scene, field UI, animations, audio and blocking waits remain non-rendered requests.

This covers one ordinary NPC battle and the subsequent turn-finalization lifecycle, not a full early mission from opening through a win/lose result. `startPlayerTurn` / player scripting, later AI actions outside the recovered branch, full mission victory/defeat rules, and the desktop/Android presentation layer remain open.

GitHub Actions push run [#47777843891](https://github.com/metastigma-translations/Eustrath/actions/runs/47777843891) passed **681 tests** and `python -m compileall -q tools tests` on commit `92bd9e0d5a55ab5d74d419a5c4d656cdd114d618`.


## 2026-12-07 — original Stage01 map / mobility integration hook

The original user-supplied `Eustrath HD.7z` archive remains external to Git. When `EUSTRATH_ORIGINAL_ARCHIVE_ROOT` points to its extracted root, the opt-in regression `test_external_stage01_original_isn_and_map_drive_starting_unit_mobility` reads `Stage01.isn` and `Stage01.fd` directly from that root. It decrypts the original `.isn` at test runtime with the repository's `decrypt_scenario_bytes()` and parses the resulting UTF-8 text. It does not read the derived `.txt` from the recovery bundle.

The test executes the original section 1 through `HeadlessScenarioRuntime`, checks the 8 live/Map units, 9 resolved Pilots and 6 event registrations, validates the original 30×30 / 900-cell field grid, then calls `calculate_unit_mobility_map` for each of the eight starting units using the parsed original terrain IDs and the native Map.unitList occupancy state. It asserts every source position is on-map and every returned map is rooted at the corresponding initial cell.

Run it from the repository root after extracting the original `Eustrath HD.7z` archive. Set `EUSTRATH_ORIGINAL_ARCHIVE_ROOT` to the extracted archive root, where `Stage01.isn` and `Stage01.fd` are direct children:
```powershell
$env:EUSTRATH_ORIGINAL_ARCHIVE_ROOT = "C:\path\to\extracted\Eustrath HD"
python -m unittest tests.test_headless_runtime.HeadlessRuntimeTests.test_external_stage01_original_isn_and_map_drive_starting_unit_mobility -v
```

The original archive is private Library source material and is deliberately not copied into the repository. Public GitHub Actions skips this single external-data test because the runner cannot access the Library archive; a passing public CI result must not be described as having executed the source-data test. The regression covers Stage01 startup, all eight initial mobility maps, the destroyed-enemy event to section 2, and the 100-tick event to section 7. It is not a complete win/lose mission replay or a full native AI turn.


## 2026-12-07 ARMv7 correction — checkGameOver scans destroyedUnits

A fresh inspection of the retained original Mach-O (SHA-256 `495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148`) corrected an earlier collection mistake:

- `GameStage.checkGameOver` (`0x1b8e4`) enumerates `destroyedUnits` at GameStage ivar offset `+0x48`; `liveUnits` is the distinct ivar at `+0x44`.
- Its per-Unit predicate remains mounted Pilot `isAlly` (faction 0), then `isLuke` (pilotId 1), and its YES result is monotonic.
- `Pilot.initializeWithPilotId:` (`0xb3cc`) initializes a new Pilot with faction 1. `GameStage.pilotJoin:` later changes joined Pilots to faction 0. `resolve_pilot_info()` now preserves an explicit faction and supplies native faction 1 only when it is still unknown.
- The pre-kill `processKillWithSubject:object:` flush checks the existing destroyed collection before `killedUnit:` adds the current victim. Consequently, an already-destroyed allied Luke can trigger GameOver in that flush; an allied Luke killed by the current callback is picked up on a subsequent destroyed-collection pass. This timing is separately regression-tested.

The opt-in external Stage01 test now reads the encrypted original `Stage01.isn` and original `Stage01.fd` from the extracted archive root. It decrypts `.isn` with the repository helper before parsing, then validates the eight starting mobility maps and exercises the real startup event registrations: destroyed Scout-1 → `go 2` through the native conditional branch, and time delta 100 → `go 7`. The living allied Luke remains alive without ending the scenario. Both original files remain external Library inputs; public CI skips the source-data integration test because the runner cannot access the private archive. An always-on compact regression continues to exercise the collector/conditional/dispatch mechanics on public CI.

The native correction is in commit `914f4db80700b9acd2db5cdeaf5dad0fcf42fc64`; the always-on Stage01 event regression is in `ce0862e032647c7473543c3886f120e3301221d9`. Push run [#47784754460](https://github.com/metastigma-translations/Eustrath/actions/runs/47784754460) and pull_request run [#47784764576](https://github.com/metastigma-translations/Eustrath/actions/runs/47784764576) both pass **684 tests** (one opt-in source-data test skipped) and `python -m compileall -q tools tests`. The CI run proves the compact regression; it does not prove execution of the opt-in test against the private Stage01 bundle.

### 2026-12-07 — direct original Stage01 input correction

The opt-in test follows the game's original scenario-loading boundary: its input root is the extracted root of `Eustrath HD.7z`, containing `Stage01.isn` and `Stage01.fd`; it decrypts the original `.isn` at test runtime with `tools.eustrath_des.decrypt_scenario_bytes()` before parsing. The recovery bundle's `Stage01.txt` is a derived copy, not an original archive member.

Local source-data verification:
- Original `Stage01.isn`: 10,617 bytes; SHA-256 `df90a125f56fac07a5d4d028edd51895c0cf6649c3647356c5f56c641808c130`.
- Project DES output: byte-identical to the recovery bundle's derived `Stage01.txt` (10,617 bytes); SHA-256 `283cdac5d3ad42e625f3797b9e587eb0ee1d88244a123e174dd6cccce43ee4df`.
- Original `Stage01.fd`: 2,729 bytes; SHA-256 `42bbd0bfe17421c2fcd41da76e5adcf676b36a61db8aeb8fbe75753f91eaced4`; 30×30 = 900 cells and 10 terrain codes.

This confirms the original scenario identity, project-decoder output and map extraction. It is not reported as a completed local headless integration run. Public CI checks the updated test syntax and standard suite but skips the external-data test because the private archive is unavailable on the runner.


## 2026-12-07 — original Stage01 opt-in test executed locally

The exact PR source export used for this run carries archive commit marker `0536df1bd7829f2552f8909cc2522554c1f38a1f`, matching the tested PR head. The original archive remained in a temporary local workspace and was not copied into Git.

Executed with `EUSTRATH_ORIGINAL_ARCHIVE_ROOT` pointing to the extracted original archive root containing `Stage01.isn` and `Stage01.fd`:

```powershell
$env:EUSTRATH_ORIGINAL_ARCHIVE_ROOT = "C:\path\to\extracted\Eustrath HD"
python -m unittest tests.test_headless_runtime.HeadlessRuntimeTests.test_external_stage01_original_isn_and_map_drive_starting_unit_mobility -v
```

The targeted opt-in test passed. It decrypted the original 10,617-byte `Stage01.isn` at runtime, parsed its original section 1, loaded the original 2,729-byte `Stage01.fd`, verified the 30×30 terrain grid, all eight starting units, nine Pilots, six event registrations, starting positions and eight mobility maps, then exercised the original destroyed-enemy → section 2 and 100-tick → section 7 event paths.

The complete suite was then run with the same environment variable set: **684 tests passed, zero skipped** (`Ran 684 tests in 0.471s`). `python -m compileall -q tools tests` also passed. This is a local source-backed run; public GitHub Actions still cannot access the private original archive and therefore continues to skip this one opt-in test.

Original input SHA-256 values remain:
- `Stage01.isn`: `df90a125f56fac07a5d4d028edd51895c0cf6649c3647356c5f56c641808c130`.
- `Stage01.fd`: `42bbd0bfe17421c2fcd41da76e5adcf676b36a61db8aeb8fbe75753f91eaced4`.

This verifies Stage01 opening setup, initial terrain mobility and the two startup event paths. It is not a complete win/lose mission replay and does not change weighted project progress (36.3% overall / Stage 2 61.3%).


## 2026-12-07 — startPlayerTurn player-facing UI handoff

Added `tools/player_turn_handoff.py` as the first callable continuation after `prepare_active_unit_turn()` selects `startPlayerTurn`. The original ARMv7 `GameStage.startPlayerTurn` method (IMP `0x17f75` / Thumb `0x17f74`) sends the confirmed top-level sequence: `+[DarkTouch darkTouch]` → `-[DarkTouch takeSnapshot]` → `-[FieldMapScreen beginUserTurn]` → `-[FieldMapScreen turnStarted]` → `-[FieldMapScreen focusAndActivateActiveUnit]`.

`FieldMapScreen.beginUserTurn` expands into `MapUiController.beginUserTurn`, `showFieldInfo`, `showUnitInfo`, `resumeUserInteraction`, and the `DarkTouch.tutorialPanel` / `TutorialPanel.maybeShowTutorial:` request using `fieldTutorialName`. `turnStarted` resets `TurnResultPanel`, calls `focusActiveUnit`, then sends the ordered `GameStage.liveUnits` list to `ActiveUnitList.setActiveUnitList:`. Each `focusActiveUnit` call sends `setFocusPointerEffect:0`, checks `Unit.isAllyUnit` and selects focus-pointer style 1 for Pilot faction 0 or style 2 otherwise, then calls `MapUiController.setFocusOnActiveUnit`. The final `focusAndActivateActiveUnit` call focuses again and forwards `FieldMapScreen.focusCell` to `MapUiController.tappedCell:`.

Native method evidence: `FieldMapScreen.beginUserTurn` `0x2f151` / Thumb `0x2f150`; `turnStarted` `0x2f595` / `0x2f594`; `focusActiveUnit` `0x2f8c5` / `0x2f8c4`; `focusAndActivateActiveUnit` `0x30a4d` / `0x30a4c`; `Unit.isAllyUnit` `0xe451` / `0xe450`; `Pilot.isAlly` `0xb611` / `0xb610`; `MapUiController.setFocusOnActiveUnit` `0x45359` / `0x45358`.

The helper requires the matching player-controlled, non-autoplay `TurnStartReport`, the same active Unit/Pilot, a resolved cell position and faction, all live-unit objects loaded in native order, reset action flags and an unsignaled `turnFinishedCondition`. It consumes the latest matching `native_turn_dispatch_requested` record exactly once and appends the selector trace to `RuntimeState.scene_events`.

The handoff resolves `FieldMapScreen.focusCell` from the active Unit's `cellPosition`. The explicitly gated `FocusedMapUiController` / `FocusedMapUiStateDefault` continuation now follows `showDefaultMenu` through `Map.unitAtCell:` first-match selection and the UnitMenu or UnitInfo state setup requests. It does not render UI or execute movement/attack/ability actions, mutate gameplay action flags, or signal turn completion. The OpenMap controller branch, menu button internals and player command policy remain outstanding. This is a headless trace of a callback boundary, not execution of Objective-C in the original app process.

Validation on the supplied checkout with `EUSTRATH_ORIGINAL_ARCHIVE_ROOT` set to the extracted original archive: **692 tests passed, zero skipped**, including the original Stage01 `.isn` + `.fd` opt-in test; `python -m compileall -q tools tests` passed. Eight new focused tests cover selector order, both focus-pointer styles, invalid/stale dispatch rejection, duplicate prevention, unresolved state, and the non-fabrication of player actions.

## 2026-12-07 — focused default map-tap state callback

Added `tools/focused_map_ui_state.py` as a separate continuation after the `MapUiController.tappedCell:` request. The exact branch is accepted only when the caller provides the already-resolved `FocusedMapUiController` and `FocusedMapUiStateDefault` class names; the helper does not infer a focused controller from the generic UI handoff.

Original ARMv7 Thumb evidence:
- `FocusedMapUiController.beginUserTurn` `0x46508`: sends `showUnitMenu`, obtains `+[FocusedMapUiState stateDefault]`, and sets it through `changeToUiState:`.
- `FocusedMapUiController.tappedCell:` `0x45f4c`: loads the current `uiState` and forwards the tap plus controller to `tappedCell:withController:`.
- `FocusedMapUiStateDefault.tappedCell:withController:` `0x457a8`: sends `-[FocusedMapUiController showDefaultMenu]` and then `-[FocusedMapUiController updateBasicInfoPanels]` in that order.
- `FocusedMapUiController.showDefaultMenu` `0x46700`; internal menu logic remains a request-only boundary.
- `MapUiController.updateBasicInfoPanels` `0x451b8`.

The helper checks the exact controller/state arguments, latest input-handoff / dispatch identity, active Unit position and duplicate use. It scans the runtime `Map.unitList` (`GameStage.map_units`) in native order through `Map.unitAtCell:` and records the selected Unit and subsequent state setup. Active Unit selected: sound 0x21 and UnitMenu; different first occupant selected: UnitInfo without that sound. It does not execute menu internals or render the basic information panels. The `OpenMapUiController` / `OpenMapUiStateDefault` branch remains unimplemented.

Seven focused tests cover selector order, explicit class gating, dispatch reference validation, duplicate prevention, and the no-gameplay-mutation / no-fabricated-point boundary. The complete local suite with the original Stage01 archive root set passed **699 tests, zero skipped**; `python -m compileall -q tools tests` passed. The original game data remains external. Weighted project completion remains 36.3% overall / Stage 2 61.3%; the Combat/AI/full-turn estimate stays 27%.


## 2026-12-07 — focused default tap now resolves Unit selection and next state

The active cell passed by `startPlayerTurn` is resolved from the active Unit position: `focusAndActivateActiveUnit` repeats `focusActiveUnit`, `MapUiController.setFocusOnActiveUnit` reads `GameStage.activeUnit.cellPosition`, and the FieldMapScreen focus cell is then sent to `MapUiController.tappedCell:`.

`FocusedMapUiStateDefault.tappedCell:withController:` calls `showDefaultMenu` then `updateBasicInfoPanels`. The new `showDefaultMenu` trace now follows `MapUiController.selectFocusedUnit` → `focusedUnit` → `FieldMapScreen.focusedUnit` → `Map.unitAtCell:`. The native map lookup scans `Map.unitList` in existing order and returns the first matching cell. If that first Unit is the active Unit (or nil), native code plays sound `0x21`, sets `selectedUnit = activeUnit`, changes to `FocusedMapUiStateUnitMenu`, then requests `centralizeFocusCell`, `showActionAreaOfSelectedUnit`, `showBasicUnitMenu`, and `updateUnitMenu`. If a different Unit is first at the same cell, it changes to `FocusedMapUiStateUnitInfo` without the sound, then requests `centralizeFocusCell`, `showActionAreaOfSelectedUnit`, `disableFieldMenu`, and `showCancelButton`. Both branches end with `updateBasicInfoPanels`.

The `FocusedMapUiStateUnitMenu.tappedCell:withController:` method is empty at Thumb `0x45494`; map taps while that state is active do not move selection. Button callback logic is separate. All menu, action-area, cancel, and info-panel calls remain selector requests; view rendering/button enablement is not simulated. The OpenMap UI path, player command execution and full player-turn lifecycle remain outstanding.

Focused tests now cover 10 cases: default UnitMenu, co-located first Map-list occupant / UnitInfo, order preservation, class/state gating, missing and tampered handoff, duplicate callback, no gameplay mutation, and unresolved Map entries/positions. Full local suite against the supplied checkout with original Stage01 archive root set: **702 tests passed, zero skipped**; `python -m compileall -q tools tests` passed. The original Stage01 game files remain outside Git. No weighted progress change: 36.3% overall / Stage 2 61.3%; Combat/AI/full-turn remains 27%.


## Deterministic replay recording

The current recorder is documented in [DETERMINISTIC_REPLAY.md](DETERMINISTIC_REPLAY.md) and implemented in `tools/deterministic_replay.py`. It emits a versioned JSONL header plus one record per explicitly invoked callback. Each step stores caller-supplied inputs, full RuntimeState hashes before/after, the callback result, newly appended `scene_events`, and an exception record before rethrow. Canonical serialization preserves native list order, sorts mappings/sets, encodes floats exactly with `float.hex()`, and rejects unknown object types. A deterministic Stage01 event-slice regression verifies byte-identical logs and final-state hashes across two independent runs.

This records a replay for later inspection; it does not itself rerun or verify a replay against a previously committed golden file. The first fixture covers the Stage01 destroyed-enemy and fixed timer-event dispatch slice, not a full early mission. Combat/area/NPC replay baselines and a full original-data win/loss replay remain open.


## 2026-12-07 disassembly correction — per-Unit target eligibility

A further read of the original ARMv7 Thumb body for
`Map.battleExpectationOfUnit:atPosition:moved:` (IMP 0x9cfd) corrected the
candidate gate. The enemy's counter weapon is selected and its defensive-risk
score is calculated first. The active Unit's own ordinary weapon is then
selected using the supplied `moved` value and `isCounter=NO`. At Thumb
`0x9e28`, a negative own weapon index branches to `0x9e9e`, skipping the
enemy entirely. Therefore a counter weapon on the enemy does not make that
enemy an eligible target when the active Unit itself cannot attack it.

`evaluate_native_battle_expectation_of_unit()` now implements that gate:
negative own weapon -> continue to the next live Unit; only a non-negative
own index is scored and retained. The outer `Map.battleExpectation:` still
keeps the first *eligible* result, including a zero or negative score, and
replaces it only on a strict greater-than score. This is distinct from the
inner per-enemy eligibility condition.

Two regressions cover the no-weapons and counter-only cases. The native
targetless path then proceeds through the existing `Map.moveAsMovePattern:`
selector/router. A deterministic replay exercises that entire nil-opponent
path through `maybeDoBattle` and confirms its synchronous
`signalTurnFinished` behavior.

### Targetless Stage01 data check

A local supplemental check used the recovery bundle's decoded Stage01 script
and its original Stage01.fd map (30×30). With PyroKnight as the active NPC
and the native zero-initialized attackType/repair-module values, the native
Map scorer evaluated 80 candidate positions and retained no enemy. The
subsequent MovePattern 4 / targetRegion branch selected (7,25); approach
routing selected PyroKnight's existing cell (23,10), so native
`Map.moveUnit:toCell:` was not requested. The nil-opponent
`maybeDoBattle` branch signaled `turnFinishedCondition`. This was a
headless check against the decoded recovery-bundle script, not a direct read
of the encrypted `Stage01.isn` and not a complete mission replay.


## 2026-12-07 scheduler / timeelapsed integration

Recovered call order in the original ARMv7 methods:

- `GameStage.findNextActiveUnit` (IMP 0x1b545) selects the next Unit, stores its `remainingTurn` as `timeTick`, advances every live Unit through `Unit.timeElapsed:`, then calls `GameStage.timeElapsed` before returning.
- `GameStage.timeElapsed` (IMP 0x19729) scans `eventSet` for condition id 8 (`timeelapsed`), subtracts the current `timeTick` from each registered `$time(N)`, updates the Noun value, and collects matches at zero or below. Its tail flushes scene events synchronously.
- The headless `find_next_active_unit()` wrapper now calls the existing `collect_timeelapsed_events(report.time_tick)` after `select_next_active_unit`, then calls `flush_scene_events(active_document)` whenever the scene-event queue receives a time match. A match therefore executes its `go N` target before `find_next_active_unit()` returns, as in the native call path.

The new scheduler integration regression registers `#when $time(5) timeelapsed, go 2`,
computes a real Unit `timeTick` through the scheduler, and checks that section 2
is dispatched, the registration is removed, and the scene-event queue drains.
It does not inject a timer delta or call the collector / flush manually.

A local sequential 12-turn check used the recovery bundle's decoded Stage01
script plus the original Stage01.fd map. Seven starting NPCs each ran their
native headless non-player turn; their selected fallback was targetless
MovePattern and no movement was fabricated. On turn 8, with `stageTime`
109.8901 and `timeTick` 10.8802, Stage01's timer event (source line 93)
dispatched `go 7` once and its registration was removed. Section 7's three
dialogue lines remain UI content and were not rendered or spoken. The three
player turn completions were external finish-turn inputs; player commands,
combat, movement, win/loss and a complete mission were not exercised. This
used `Stage01.txt` from the recovery bundle, not a direct read of encrypted
`Stage01.isn`.


## 2026-12-07 recheck — why Stage01's starting NPCs do not move

This was checked against the retained ARMv7 executable and the decoded
recovery-bundle Stage01 script plus its original `Stage01.fd` map. It is a
routing/occupancy result, not a missing MovePattern implementation.

Native evidence:

- `Map.placeAllUnits` is IMP `0xa00d` (Thumb `0xa00c`). It enumerates
  `Map.unitList`, reads each Unit's `cellPosition`, and writes byte `1`
  into the map's `unitPlaced` grid for that cell.
- In `Map.moveAsMovePattern:` (IMP `0xabed`, Thumb `0xabec`), the actor's
  original cell is then cleared and seeded into the FIFO PointQueue.
- The queue examines neighbours in right, down, left, up order. A neighbour
  is enqueued only if its actor-rooted `cellMobility` is strictly greater
  than `0x2710` **and** its `unitPlaced` byte is still nonzero (occupied).
  Enqueueing clears that byte. The queue therefore explores connected
  occupied cells, not every empty cell around the actor.
- The target-rooted mobility map scores each popped free cell. If the chosen
  approach is the actor's origin, the method returns without
  `_DLWaitTime`, `FieldMapScreen.hideFocus`, or `Map.moveUnit:toCell:`.

The exact Stage01 initial positions are:
`PyroKnight (23,10)`, `Scout-1 (22,7)`, `Scout-2 (26,13)`,
`Scout-3 (20,7)`, `Scout-4 (26,11)`, `Defender (18,17)`,
`Swordsman (16,15)`, and `Huben Draknir (11,22)`.
None of the seven NPCs has another `Map.unitList` Unit in one of its four
cardinal neighbour cells.

The local decoded-Stage01 routing check produced:

- PyroKnight and Defender: MovePattern 4 selected targetRegion point (7,25).
- Scout-1..4 and Swordsman: MovePattern 0 selected the nearest enemy,
  Huben Draknir at (11,22).
- For all seven: `queue_positions == (origin,)`,
  `selected_approach_position == origin`, no `moveUnit:toCell:` request,
  no resolved destination and no waypoints.

Thus these NPCs **do select movement targets**; the initial open formation
contains no occupied neighbour chain for the native approach search to
traverse. Staying on the current cell is the expected native result. Do not
change the FIFO to flood-fill empty cells: that would alter the original
algorithm.

Added the same check to the opt-in original-archive test
`test_external_stage01_original_isn_and_map_drive_starting_unit_mobility`.
When `EUSTRATH_ORIGINAL_ARCHIVE_ROOT` is configured, it runs after directly
decrypting the original `Stage01.isn` and loading the original `Stage01.fd`.
This optional test is skipped on public CI when the archive is unavailable;
the local diagnostic above used the decoded recovery-bundle `Stage01.txt`,
not the encrypted `.isn`.


## Stage transition and scene-visual commands — 2026-12-07

### `#gostage NAME`

The original `ScriptInterpreter.goStageCommand` reads one stage-name token
and sends `GameStage.goStage:`. The ARMv7 method applies exact, case-sensitive
prefix checks in this order:

- `Ending...` stores the supplied value in `GameStage.endingName`.
- `end...` sets `GameStage.isFinalStage = YES` and does not set a next-stage
  name.
- Any other name stores it in `GameStage.nextScenarioName`.

The headless `_apply_go_stage()` mirrors those three state writes and records
a `stage_transition_requested` event. It deliberately does not load or parse
the next `.isn`, run its section 1, or infer any resource/save carry-over.
Scenario loading belongs to the outer stage runner. `isFinalStage` remains
separate from `isStageOver`; the latter checks `endingName`,
`nextScenarioName`, `isGameOver`, and `isGameStopped`.

### `#addvis NAME` / `#subvis`

The verified command handlers call `GameStage.addVisual:` and
`GameStage.removeVisual`. The headless runtime records ordered
`scene_visual_add_requested` / `scene_visual_remove_requested` entries.
The asset is not loaded, composited, or rendered; these commands remain
partial presentation operations.

### Stage01 Section 100 bridge

The original encrypted Stage01 scenario's section 1 registers
`#when $unit(all-enemies) isdestroyed, go 100`. The native destroyed-event
collector tests `all-enemies` against the post-destruction `liveUnits`
collection. After the last enemy leaves `liveUnits`, `flushSceneEvents`
dispatches section 100. Its non-`rhilt_destroyed` branch executes:

1. `#earn` the five Elemental Ingots;
2. `#board $unit(Huben Draknir) $pilot(Tiana)`;
3. request `Scene_Luke_Meet_Tia.png` through `#addvis`;
4. request visual removal through `#subvis`;
5. call `#gostage Stage02`.

The alternate `rhilt_destroyed` branch requests `Scene_Tia_Knocked_Out.png`
and `#gostage Stage03`. Both route outcomes now have command/state support,
but the visual/dialogue playback and actual next-stage loading remain outside
the headless runtime.

Coverage added:

- `StageTransitionCommandTests` checks the regular Stage02 name, the
  `Ending` prefix, the special `end` prefix, visual request ordering, and a
  synthetic `all-enemies` destruction -> section 100 -> Stage02 transition.
- The opt-in `test_external_stage01_original_isn_and_map_drive_starting_unit_mobility`
  now continues after its earlier startup/timer assertions. It first kills
  Scout-1 and exercises the real section-2 callback, then supplies only the
  native post-kill collection state for the remaining six NPCs (removing them
  from `liveUnits` and `Map.unitList`; it does not simulate their attacks or
  damage). The original encrypted Stage01 `.isn` is then used to dispatch
  section 100, including rewards, Tiana boarding, Luke's map move, visual
  requests and the Stage02 transition request.

That opt-in test requires `EUSTRATH_ORIGINAL_ARCHIVE_ROOT` to contain the
original `Stage01.isn` and `Stage01.fd`. A successful section-100 dispatch
would establish the post-kill scenario handoff only; it is not a full combat
or mission replay, and the next-stage file is not loaded.


## 2026-12-07 — native Unit.minHP initialization

Reconstructed the \`Unit.initWithIndex:\` initialization observed in the original
ARMv7 Mach-O (IMP \`0x1013d\`). The method explicitly stores zero into the
\`minHP\` ivar at offset \`0x30\`. \`resolve_unit_info()\` now initializes
\`UnitState.min_hp\` to zero when native Unit initialization is resolved, while
preserving a later scenario \`#attr minhp=...\` override. This matters because
\`Unit.adjustedHP:\` clamps damage against \`minHP\`; leaving it unresolved caused
the first original Stage01 player Battle to stop before applying damage.

Regression coverage verifies both the native zero default and preservation of
an explicit nonzero scenario override. The original Stage01 Swordsman battle
now resolves and applies a 3095-damage hit against 2100 HP, removes the
destroyed Unit from \`liveUnits\`, consumes the attacker's weapon resources and
completes the ordinary Battle / finishTurn / Section 2 event-dispatch path.


## 2026-12-07 ARMv7 correction — runNonPlayerTurn clears the previous opponent

A fresh disassembly of the retained original ARMv7 Mach-O corrected a stale-state bug in the one-call NPC composer.

At GameStage.runNonPlayerTurn (IMP 0x1dc21, disassembly starts 0x1dc20), the native method directly stores nil into the GameStage.opponentUnit ivar at offset 0x78 at instruction 0x1dc46. This occurs before the repair gate, shortest-path preparation, generic area branch, Map.battleExpectation:, PP probes, and the selected-target / targetless MovePattern split. It is an entry reset for every NPC turn, not something performed only when the targetless branch is selected.

HeadlessScenarioRuntime.execute_non_player_turn_area_then_defensive_pp_fallback(...) now performs that reset before invoking any branch and records a headless trace step named native_non_player_turn_opponent_cleared. The trace is replay instrumentation; the native operation itself is a direct ivar store, not a scenario event. The selected-target continuation then writes the newly selected opponent and sets opponentWeapon = -1 at its recovered later point. The targetless branch leaves opponentUnit nil, so maybeDoBattle signals turnFinishedCondition rather than reopening the previous opponent's Battle. This also covers repair and area-attack early returns because the reset precedes the whole decision chain.

The bug was observed against the original Stage01 sequence: after Huben Draknir destroyed Swordsman, later NPCs were reusing GameStage.opponentUnit = Swordsman left from the previous player Battle. The native entry reset was missing from the headless composer, so the first post-kill NPC response could incorrectly run processProvoking / enterBattle against a destroyed Unit. With the reset restored, the first scheduled post-kill NPC is Defender; its native Map scorer has no selected Battle opponent, it follows the targetless MovePattern branch, finishes its turn, and does not request processProvoking.

### GameStage.battle lifetime across turns

The same original-binary recheck confirms two separate facts:

- GameStage.processProvoking (IMP 0x16729) does not inspect or clear the GameStage.battle property. It collects the provokedwith pair and requests finishedProvoking.
- GameStage.enterBattle (IMP 0x18071, disassembly starts 0x18070) allocates a fresh Battle and unconditionally stores it through GameStage.setBattle:. A previous GameStage.battle reference may therefore remain after an ordinary finishTurn; it is replaced when a later enterBattle is actually reached.

Removed the incorrect headless guards that rejected processProvoking or enterBattle solely because GameStage.battle was non-nil. test_process_provoking_keeps_previous_battle_and_enter_battle_replaces_it verifies that the worker leaves the previous object intact and the next enter_battle() replaces it with a new Battle using current activeUnit, opponentUnit, activeWeapon, and opponentWeapon.

The opt-in original-data test tests/test_original_stage01_combat_replay.py now continues one NPC response after the real Huben-versus-Swordsman kill. It asserts the first post-kill NPC is Defender, the old Swordsman opponent is cleared, MovePattern takes the targetless branch, no new processProvoking request is emitted for that turn, and normal finish-turn presentation completes. This is still only one post-kill NPC response; it does not run the remaining Stage01 turns or complete the mission.

Focused local validation:
- python -m compileall -q tools tests: passed.
- python -m unittest tests.test_deterministic_replay tests.test_ai_turn_area_branch tests.test_headless_runtime -q: 167 tests passed, one expected external-archive skip.
- With EUSTRATH_ORIGINAL_ARCHIVE_ROOT set, the opt-in original Stage01 combat replay including the first post-kill Defender response passed against original Stage01.isn and Stage01.fd.

Public CI on code head 6ac2783350e0ddd5dbe867c191774e22feffae7f:
- Push #47878606882: 756 tests, three expected external-data skips, compileall passed.
- PR #47878621912: same result.

A full local unittest discover with the original archive configured was attempted but did not complete within the command limit; no full-local-suite pass is claimed. The focused original-data Stage01 combat replay and the focused 167-test local subset above passed separately.


## 2026-12-07 ARMv7 correction — player BattleSetup accepts the retained previous Battle

The same Battle lifetime issue applies to the next player-controlled turn. Freshly checked the relevant native methods in the retained ARMv7 executable:

- BattleSetupController.beginWithStage:attacker: (IMP 0x513cd, disassembly 0x513cc) stores its GameStage and attacker arguments, then builds the setup/weapon panels. The method does not read GameStage.battle or reject a non-nil previous Battle.
- BattleSetupController.commandEngage (IMP 0x50f6d, disassembly 0x50f6c) requests the battle sound, runs updateAiPsychic and schedules the delayed callback. It does not inspect GameStage.battle.
- BattleSetupController.engageBattle (IMP 0x5107d, disassembly 0x5107c) calls finishBattleSetup and schedules GameStage.maybeDoBattle after the transition delay. It does not inspect GameStage.battle.
- GameStage.maybeDoBattle (IMP 0x18191, disassembly 0x18190) branches on opponentUnit: nil signals turnFinishedCondition; non-nil clears didAttack, removes sys_battledisagreed and schedules processProvoking. It does not read the GameStage.battle ivar.

Removed the corresponding non-native guards from prepare_focused_player_battle_setup(...), execute_battle_setup_command_engage(...), execute_battle_setup_engage_battle(...), and execute_player_maybe_do_battle(...). They now preserve an earlier GameStage.battle reference until the native enterBattle path allocates a new Battle and stores it with setBattle:.

Added test_player_attack_callbacks_replace_previous_finished_battle in tests/test_player_action_callbacks.py. The test starts with a non-nil old BattleState, executes the player attack panel, BattleSetup, commandEngage, engageBattle, maybeDoBattle and processProvoking, and asserts the old object remains unchanged through those stages. The subsequent finishedProvoking / enterBattle continuation creates a different BattleState with the current attacker, opponent and weapon indexes, then battleSceneFinished completes normally.

Local player-action callback module: 24 tests passed. Public CI on code/test head bde3f461624764d2955176ea98522ea329162490:
- Push #47879649604: 757 tests, three expected external-data skips, compileall passed.
- PR #47879670161: same result.

This is a state-lifetime correction, not a new combat subsystem; it does not change weighted project progress. Real UI scheduling, rendering, sound playback and blocking waits remain outside the headless runtime.


## 2026-12-07 — multiword MovePattern specificunit and original Stage01 defeat callback

The original Stage01 Section 4 contains:

    #set $unit(Defender) $attr(attackpreference=allout) $attr(movepattern=specificunit Huben Draknir)

The Unit name is the entire remainder after the specificunit pattern token. The earlier headless parser split the value on all whitespace, incorrectly treating Huben and Draknir as two arguments. tools/unit_attributes.py::_apply_move_pattern now splits only once and preserves the remaining Unit name as one value. Unknown names still fail closed.

Regressions:
- test_move_patterns_encode_native_enum_and_targets now covers the direct multiword Unit target.
- test_set_movepattern_specificunit_accepts_multiword_original_unit_name executes the complete #set command with the original Stage01 spelling.
- Opt-in test_original_stage01_section4_accepts_multiword_specificunit_target decrypts the actual Stage01.isn, executes original Section 1 and then original Section 4, and verifies Defender's MovePattern=2 target is Huben Draknir.

The original defeat callback is also covered by opt-in
test_original_stage01_defeat_runs_section4_and_stops_scheduler. It loads
original Section 1 and Stage01.fd, seeds a selected PyroKnight-versus-Huben
Battle with Huben at 1065 HP, and lets the existing native-derived attack
result builder calculate the primary result with explicit hit/critical rolls.
The original weapon table produces a 1306-damage lethal hit. The ordinary
Battle.finishTurn event callback dispatches original Section 4, applies
specificunit Huben Draknir to Defender, completes the result/user-touch
presentation, then the final destroyed collection matches Luke (Pilot ID 1,
ally faction) and sets GameStage.isGameOver. The next
find_next_active_unit() returns activeUnit=nil, gameOver=true and
stageOver=true.

This is a seeded original-data defeat handoff test, not a continuous replay
of every preceding Stage01 player move / NPC cycle. It proves the actual
original Section 4 parser path, lethal ordinary Battle finish, loss predicate
and scheduler stop. It does not claim a complete mission replay from the
opening through all intervening turns.

Local verification with the original archive configured:
- tests/test_unit_attributes.py: 16 passed.
- tests/test_headless_runtime.py: 145 passed, one expected skip.
- tests/test_original_stage01_combat_replay.py: 3 passed (first
  player battle, original Section 4 multiword target, and seeded defeat).
- python -m compileall -q tools tests: passed.

Public CI on code/test HEAD
032975639087d6865f9fcb3a97a5c4b593a4bf05:
- Push #47885475322: 760 tests, five expected external-data skips, compileall passed.
- PR #47885492151: same result.


## 2026-12-07 — complete #when predicate and wildcard Unit-noun audit

Scanned every active #when directive in the 57 decoded scenario files:
**317 directives**, **37 distinct $unit(...) values**, and the following
predicate distribution:

| Predicate spelling | Count |
|---|---:|
| provokedwith | 132 |
| isdestroyed | 68 |
| killing | 47 |
| timeelapsed | 29 |
| foughtwith | 26 |
| attacked | 11 |
| moved | 2 |
| foughtwithdb | 1 |
| isdestoryed | 1 |

The original executable string table contains all nine native condition
spellings and these collector selectors:
collectMovedWithUnit:toCell:,
collectEventKilledWithSubject:object:,
collectKilledWithSubject:object:,
collectKillingWithSubject:object:,
collectAttackedWithSubject:object:,
collectMissedWithSubject:object:,
collectFoughtWithSubject:object:,
collectProvokedWithSubject:object:,
and collectDestroyed, plus timeElapsed. The EVENT_CONDITION_IDS table
already carried IDs for missed (3) and killed (6), and
collect_pair_events(...) already accepted both IDs; the semantic
EVENT_RUNTIME_HANDLERS table was the missing link. It now maps missed to
GameStage.collectMissedWithSubject:object: and killed to
GameStage.collectKilledWithSubject:object:. Neither predicate occurs in
the 57 scenario files, but both are native supported condition types.

Two one-off spellings in source data are not native aliases:
- Stage09 line 123: foughtwithdb; the executable contains foughtwith,
  but no foughtwithdb token or collector.
- Stage61 line 176: isdestoryed; the executable contains isdestroyed,
  but no isdestoryed token or collector.

They are retained literally with condition_id=None and
runtime_handler=None; no normalization or automatic correction occurs.
The event descriptor remains partial/inert in headless mode. The Stage61
line 622 occurrence is only a semicolon comment on a section opener and is
not an active directive.

The six wildcard Unit values actually used in the active scenarios are:
any-enemy (51), any-ally (94), any-allies (1), any-Sniper (2),
all-enemies (44), and all-allies (5). They are all handled by the
existing native-derived matching paths:
- any-enemy / any-ally (and plural aliases) use mounted-Pilot faction
  comparisons through Unit.isEnemyUnit:; an unpiloted Unit follows native
  nil-Pilot enemy behavior.
- any-<model> uses case-sensitive Unit.isSameModel: matching.
- all-enemies / all-allies do not match one Unit in Noun.matchesUnit:;
  the all-destroyed collector evaluates the remaining live faction as a
  separate group condition.
- No active scenario uses an all-* moved subject.

Added regressions for missed / killed semantic handler mapping, their
generic pair collectors, the plural any-allies alias, and preservation of
the Stage09 / Stage61 unsupported spellings without native IDs or handlers.

Focused local validation:
- python -m unittest tests.test_scenario_semantics tests.test_event_dispatch tests.test_headless_runtime -q:
  **176 tests passed, one expected external-archive skip**.
- python -m compileall -q tools tests: passed.

Public CI on code/test HEAD 7fc5550bcf6a9df8d5ab42ddb7e6852bc4b0ce46:
- Push #47888955372: **765 tests**, five expected external-data skips, compileall passed.
- PR #47888966977: same result.

Wildcard #when matching and event-predicate metadata are now audited and
covered. Attribute-qualified #if predicates and the two source-data
misspellings remain separate unresolved boundaries. Weighted progress remains
**37.2% overall / Stage 2 63.60%**.
