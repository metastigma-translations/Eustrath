# OpenMap UI — reverse-engineering analysis

## Scope and evidence

This note records the non-focused `OpenMapUiController` input path from the retained original iOS executable. It is an analysis handoff only: no OpenMap gameplay adapter or state-transition implementation is added here.

- Original executable: `Eustrath HD`, 32-bit little-endian ARMv7 Mach-O.
- SHA-256: `495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148`.
- Addresses below are Thumb IMP / instruction addresses. Even addresses are used for disassembly; Objective-C metadata IMPs may show the corresponding odd Thumb pointer.

## Runtime entry into the FieldMapScreen

The allocation path is also reachable from the original stage-phase dispatcher; it is not merely an isolated constructor found in the class metadata.

`GameStage.enterPhase:` (Thumb `0x1865c`) stores the requested phase and dispatches on the phase value. Its phase-2 branch is:

1. Load the direct `FieldMapScreen` class reference (class `0x782e8`, classref slot `0x7b2e4`).
2. Send the class selector `screen`.
3. Send `setFieldScreen:` to the current `GameStage` with that screen object.
4. Store the screen as the current screen and send `setGameStage:` back to it.
5. Send `presentAsMainScreen` to present the screen.

The neighbouring cases dispatch to other screen classes: phase 1 and phase 3 use `WorldMapScreen`; phase 4 uses `IntermissionScreen`; phase 5 uses `EndingScreen`. This documents the switch's observed numeric mapping; it does not infer a friendlier phase enum name.

The inherited `ScreenViewController.screen` class method (Thumb `0x31cc4`) calls `newScreen` and autoreleases the result. `newScreen` (Thumb `0x31ce4`) obtains `nibName`, allocates `self`, then calls `initWithNibName:bundle:` with a nil bundle. This is the route into `FieldMapScreen.initWithNibName:bundle:` described above. The original archive contains `FieldMapScreen.nib`, whose class/outlet strings identify the view and panel collaborators but do not name either map-UI controller; the controller object is made by the Objective-C initializer.

## NIB cross-check for the Focused controller

The retained original archive was inspected for every `.nib` member (including `FieldMapScreen.nib`). An ASCII/class-name scan found neither `FocusedMapUiController` nor `OpenMapUiController` in the archived NIB payloads. `FieldMapScreen.nib` instead names its view outlets and collaborators (`MapTouchView`, `MapEffectView`, `UnitInfoPanel`, `ActiveUnitList`, `AbilityPanel`, `UnitStatusPanel`, `PilotStatusPanel`, and others).

Combined with the Mach-O class-reference scan:

- `OpenMapUiController` has the explicit classref used by `FieldMapScreen.initWithNibName:bundle:`.
- `FocusedMapUiController` has a registered class object and a substantial method list, but no direct classref in `__DATA,__objc_classrefs`.
- The archived NIBs do not name the Focused controller, and the inspected executable selectors do not reveal a class-name lookup call that would account for it.

The strongest supported conclusion is therefore that `FocusedMapUiController` is **not the controller used by the normal FieldMapScreen construction path**. It may be a leftover/legacy implementation or have an as-yet-unidentified indirect owner; the current evidence does not justify choosing between those explanations. No gameplay integration should be based on that controller until a concrete construction or call site is found.

## Controller construction and initial state

The original `FieldMapScreen.initWithNibName:bundle:` (Thumb IMP `0x302b8`, Objective-C IMP pointer `0x302b9`) settles the controller choice directly in its constructor:

1. After the superclass initializer returns a non-nil screen, it loads the direct Objective-C class reference for `OpenMapUiController` (class `0x78e50`, classref slot `0x7b3b4`).
2. It sends `alloc`, then `initWithMapScreen:` with the newly initialized `FieldMapScreen` as the argument.
3. It stores the returned controller at the `FieldMapScreen.uiController` ivar, offset **+212** (`0x848a0`).

There is no branch in this constructor between `OpenMapUiController` and `FocusedMapUiController`. The same initializer creates the matching `OpenBattleSetupController` (class `0x79058`), sends `init` and `setFieldScreen:`, and stores it in the `battleSetup` ivar at **+200**. This pairs the OpenMap controller with the OpenBattleSetup UI for this FieldMapScreen instance.

Other adjacent controller allocations in the same constructor are `UnitInfoPanel` (stored at +192), `ActiveUnitList` (+188) and `AbilityPanel` (+196). They are separate FieldMapScreen collaborators, not alternative map controllers.

### OpenMap initial state lifecycle

- `OpenMapUiController.initWithMapScreen:` (Thumb `0x48b8c`) calls its superclass initializer, clears the `unitMenu` ivar, asks the `OpenMapUiState` class for `stateNoControl`, then passes that state to `changeToUiState:`.
- `FieldMapScreen.viewDidLoad` (Thumb `0x30c00`) later sends `mapScreenDidLoad` to the stored `uiController`.
- `OpenMapUiController.mapScreenDidLoad` (Thumb `0x48984`) first calls the base `MapUiController.mapScreenDidLoad`, then creates/adds the OpenMap UnitMenu and configures the Cancel and Tactics buttons and their `commandCancel` / `commandTactics` actions. It does not choose the initial default interaction state in this method.
- `OpenMapUiController.beginUserTurn` (Thumb `0x48710`) obtains `[OpenMapUiState stateDefault]` and sends it through `changeToUiState:`. Thus the normal player-turn entry is what moves this controller from `NoControl` into `Default`.

### What the Focused controller evidence does — and does not — establish

`FocusedMapUiController` is a real registered Objective-C class (class `0x78e28`) whose superclass is `MapUiController`; it has its own method implementations, including a separate `mapScreenDidLoad` (Thumb `0x46b68`). Its classes and methods are present in the Mach-O.

However, no direct `FocusedMapUiController` class pointer appears in the executable's `__DATA,__objc_classrefs` table, and the `FieldMapScreen.initWithNibName:bundle:` constructor explicitly allocates `OpenMapUiController`. This is not sufficient to declare the Focused class dead: an indirect class-name/NIB path or another owner may still instantiate it. **Its construction site has not yet been identified.** The current evidence only rules out treating it as the controller selected by this FieldMapScreen constructor.

## Input is interpreted by the active UI state

`OpenMapUiController.tappedCell:` forwards the tapped point to its current `uiState` using `tappedCell:withController:`. It does not own one universal tap action. The active state decides what the same cell tap means.

| State | Tap handler | Verified action |
|---|---:|---|
| Default | `0x495bc` | Calls the controller's base tap/focus handling, resolves `selectedUnit`, then chooses UnitMenu when that Unit is `activeUnit`; otherwise chooses UnitInfo. The active-unit path plays sound `0x21`. |
| UnitMenu | `0x49390` | Delegates to `tryActionOnCell:`. |
| UnitMoved | `0x4932c` | Delegates only to `tryAttackOrRepairOnCell:`. It does not call `cancelMove` on tap. |
| UnitInfo | `0x4941c` | Cancels the current UnitInfo state, then forwards the new point to the controller's base tap handler. |
| AttackSetup | `0x492c4` | Delegates to `tryChangeAttackTargetCell:`; it changes the opponent while remaining in target-selection mode. |
| MassAttackAim | `0x4954c` | Performs base tap/focus handling, then refreshes the MassAttack area/menu. |
| ArchThunderAim | `0x49584` | Performs base tap/focus handling, then refreshes the Arch Thunder aim/menu. |

The Default state's `beginWithController:` (`0x4949c`) hides UnitMenu and the action area, then shows the Tactics button. UnitMenu's `beginWithController:` (`0x493cc`) selects the active Unit, shows its action area, and builds the basic UnitMenu. UnitInfo's `beginWithController:` (`0x4945c`) shows the action area for the selected Unit.

## UnitMenu action priority

`OpenMapUiController.tryActionOnCell:` (Thumb `0x4815c`) short-circuits in this exact order:

1. `tryMoveToCell:` (`0x48360`)
2. `tryAttackOnCell:` (`0x482b4`)
3. `tryRepairOnCell:` (`0x481a4`)

A successful earlier action prevents later checks. This is not an attack-first or repair-first selector.

### Move branch

`tryMoveToCell:` first calls `canMoveToCell:`. On success, the method disables interaction, sends `Map.moveUnit:toCell:` for `GameStage.activeUnit` and the selected point, sets `GameStage.didMove = YES`, re-enables interaction, and changes to `OpenMapUiStateUnitMoved`. It does not itself call `signalTurnFinished`.

### Attack branch

`tryAttackOnCell:` requires `canAttackCell:`. On success it focuses the active Unit, obtains the Unit at the tapped cell, sets `GameStage.opponentUnit`, and changes to `OpenMapUiStateAttackSetup`. This opens the target/weapon setup boundary; it is not the attack-confirmation callback and does not itself create or resolve a Battle.

### Repair branch

`tryRepairOnCell:` requires `canRepairCell:`. On success its order is:

1. Focus the active Unit.
2. `GameStage.endUserTurn`.
3. Resolve the Unit at the tapped cell through `Map.unitAtCell:`.
4. `GameStage.repairUnit:` for that Unit.
5. `GameStage.signalTurnFinished`.

This is a real repair action, not merely a panel-opening request.

## Cancel and Tactics command callbacks

The two toolbar callbacks are not the same kind of action:

- `OpenMapUiController.commandTactics` (Thumb `0x47a78`) calls `SoundManager.soundManager`, plays sound **0x1a**, then sends `openSystemPanel` to the controller's `mapScreen`. It does not send an action to `uiState` or change the Unit/turn state directly. The effect belongs to the FieldMapScreen system-panel path.
- `OpenMapUiController.commandCancel` (Thumb `0x47abc`) plays sound **0x1b**, then sends `cancelActionWithController:self` to the current `uiState`.
- `OpenMapUiController.cancelAttack` (Thumb `0x48598`) sends the same `cancelActionWithController:self` message to the current `uiState`, but does not play a sound itself.

The current state therefore owns the meaning of Cancel. It is not a single hard-coded "go to Default" callback.

### State-specific Cancel dispatch

| Current state | `cancelActionWithController:` IMP | Result |
|---|---:|---|
| NoControl | `0x49030` | Empty / no-op |
| Default | `0x49034` | Empty / no-op |
| UnitMenu | inherits `OpenMapUiState` `0x49040` | Hide action area, switch to Default |
| UnitInfo | inherits `OpenMapUiState` `0x49040` | Hide action area, switch to Default |
| UnitMoved | `0x49318` | Call controller `cancelMove` |
| AttackSetup | `0x492b0` | Call controller `cancelAttackSetupMode` |
| MassAttackAim | `0x491a0` | Call controller `cancelMassAttackAimMode` |
| ArchThunderAim | `0x491f4` | Call controller `cancelArchThunderAimMode` |
| SelectHealTarget | `0x49248` | Call controller `cancelHealTargetMode` |

The base `OpenMapUiState.cancelActionWithController:` body (Thumb `0x49040`) sends `hideActionArea` to `controller.mapScreen`, obtains `[OpenMapUiState stateDefault]`, then sends `changeToUiState:` to the controller. UnitMenu and UnitInfo use this inherited behavior because they do not override the selector.

The Default and NoControl states deliberately override Cancel with an empty `bx lr` body. Those states do not fall through to the base "hide action area / return to Default" behavior.

### Actual move cancellation

`OpenMapUiController.cancelMove` (Thumb `0x47ffc`) is a real rollback sequence, not merely a state change:

1. `mapScreen.disableUserInteraction`.
2. Resolve `mapScreen.map` and `gameStage.activeUnit`.
3. Send `Map.moveUnitBackToStartPosition:` with the active Unit.
4. Send `GameStage.setDidMove:NO`.
5. `mapScreen.enableUserInteraction`.
6. Obtain `[OpenMapUiState stateUnitMenu]` and call `changeToUiState:`.

No `signalTurnFinished`, weapon resource use, or attack is issued by this cancellation method. It explicitly reverses the movement action and clears the moved flag before restoring UnitMenu.

### AttackSetup cancellation and `lastState`

`OpenMapUiStateAttackSetup.cancelActionWithController:` (Thumb `0x492b0`) delegates to `OpenMapUiController.cancelAttackSetupMode`. That method (Thumb `0x47fa4`) reads the controller's `lastState` ivar at **+32** and calls `changeToUiState:` with that state. It does not itself issue `signalTurnFinished`, create a Battle, or set attack results.

**The writer of `lastState` is `OpenMapUiController.tryAttackOnCell:` (Thumb `0x482b4`).** After `canAttackCell:` succeeds, it focuses the active Unit, resolves the tapped cell through `Map.unitAtCell:`, and stores the selected Unit into `GameStage.opponentUnit`. Immediately before entering AttackSetup, it loads the current `uiState` from ivar **+28** and stores that object into `lastState` at **+32** (instruction at Thumb **`0x4831a`**). It then obtains `[OpenMapUiState stateAttackSetup]` and calls `changeToUiState:`. The snapshot therefore captures the state from which the attack was requested; cancellation restores that exact state (for example UnitMenu vs UnitMoved), rather than always returning to Default.

`OpenMapUiController.changeToUiState:` (Thumb `0x48670`) only writes the supplied state into current `uiState` ivar at **+28**, then calls `beginWithController:self` on the new state. It does not overwrite `lastState`; the snapshot belongs to the attack-selection entry path.

`OpenMapUiController.setAttackSetupMode` (Thumb `0x47fc0`) hides the Tactics button and UnitMenu, then asks `FieldMapScreen.showAttackPanel:NO` to begin the attack setup UI. That call is a panel/setup request, not the actual battle-confirmation action.

## UnitMenu composition and area-weapon button gating

The controller builds the standard UnitMenu and post-move UnitMenu with different action-button policies. These are native presentation flags, not inferred action enablement.

### Before movement: `showBasicUnitMenu`

`OpenMapUiController.showBasicUnitMenu` (Thumb `0x48441`, body `0x48440`) performs the following configuration:

- `setWaitButtonHidden:NO` — Wait is shown.
- `setDoneButtonHidden:YES` — Done is hidden.
- `setUseAbilityButtonHidden:NO` — Use Ability is shown.
- It computes `activeUnit.hasAreaWeapon` and passes the inverse as `setAreaAttackButtonHidden:`: the Area Attack button is hidden when no area weapon slot exists and shown when one exists.
- It calls `activeUnit.isAreaWeaponAvailable` and passes that result to `setAreaAttackButtonEnabled:`.
- It resets `setAreaAttackButtonSelected:NO`, then calls `showUnitMenu` and `showTacticsButton`.

The two Unit predicates are separate native gates:

- `Unit.hasAreaWeapon` (Thumb `0xeb4c`) calls `areaWeaponIndex`, inverts the signed result and returns true exactly when the index is nonnegative. It answers whether the Unit has an area-weapon slot.
- `Unit.isAreaWeaponAvailable` (Thumb `0xeb18`) calls `areaWeaponIndex`. A negative index returns NO. Otherwise it calls `isWeaponAvailable:distance:moved:isCounter:` with the selected area slot, distance **0**, moved **NO**, counter **NO**, and returns that result. The latter is the current ammo / EN / Will / native availability gate.

Thus an area weapon may exist but its button can still be disabled because its current resources or availability conditions fail. Visibility and enabled state must not be collapsed into one boolean.

### After movement: `showAfterMoveUnitMenu`

`OpenMapUiController.showAfterMoveUnitMenu` (Thumb `0x480e9`, body `0x480e8`) applies a restricted set:

- Hide Tactics.
- `setWaitButtonHidden:YES` — Wait hidden.
- `setDoneButtonHidden:NO` — Done shown.
- `setUseAbilityButtonHidden:YES` — Use Ability hidden.
- `setAreaAttackButtonHidden:YES` — Area Attack hidden regardless of the weapon slot.
- `setAreaAttackButtonSelected:NO`.
- Show UnitMenu.

This is why the post-move controller state does not expose a second move, Area Attack, or PP panel through the standard menu. The separate post-move cell-tap path remains Attack → Repair.

## Cell eligibility is represented by MapEffectView.cellState bits

`MapUiController` composes high-level map ownership checks with per-cell flags:

| Controller gate | First predicate | Second predicate |
|---|---|---|
| `canMoveToCell:` (`0x4513c`) | — | `MapEffectView.canMoveToCell:` |
| `canAttackCell:` (`0x450cc`) | `Map.isEnemyCell:` | `MapEffectView.canAttackCell:` |
| `canRepairCell:` (`0x4505c`) | `Map.isAllyCell:` | `MapEffectView.canRepairCell:` |

The per-cell `cellState` byte uses at least these independently tested bits:

- Bit 0 (`0x01`): movement permission. `MapEffectView.canMoveToCell:` reads `cellState[y * width + x] & 1`.
- Bit 2 (`0x04`): repair permission. `MapEffectView.canRepairCell:` reads `(cellState[y * width + x] >> 2) & 1`.

`MapEffectView.setMovableArea:` sets/clears bit 0 from the supplied movable-area data. `setRepairArea:` sets/clears bit 2. `clearRepairArea` clears only bit 2, preserving other flags.

Repair-highlight generation is more specific than merely being adjacent to an ally:

- `setRepairAreaAroundCell:` (Thumb `0x12990`) checks the four orthogonal neighbours of the supplied point (left/right/up/down), respecting map bounds.
- Each neighbour is passed to `maybeSetRepairCell:` (Thumb `0x12198`).
- `maybeSetRepairCell:` resolves the occupant with `Map.unitAtCell:`, requires `Unit.isAllyUnit == YES`, and requires `Unit.isMaxHP == NO` before setting bit 2.

Thus empty cells, enemy Units, and full-HP allies do not receive the repair flag from this helper.

Attack eligibility uses a different representation. `MapEffectView.canAttackCell:` (Thumb `0x11bb4`) chooses its normal `attackArea` when present, otherwise `massAttackArea`, then calls that area's `canAttackCell:`. Combined with `Map.isEnemyCell:`, an attack tap must target an enemy cell covered by the current attack-area object.

## The post-move state is a restricted action state

`OpenMapUiStateUnitMoved.beginWithController:` (Thumb `0x49340`) runs two distinct controller methods:

1. `showActionAreaAfterMove` (Thumb `0x48eb4`).
2. `showAfterMoveUnitMenu` (Thumb `0x480e8`).

`showActionAreaAfterMove` recomputes the normal attack overlay using the controller's current focus point and the active Unit's `attackRangeAfterMove:` result; it clears old repair flags and, when `canRepair` passes, marks the active Unit's repair neighbours. It then enables display option 3 and disables display option 2 (numeric option IDs; their enum names are not asserted here).

`showAfterMoveUnitMenu` hides the Tactics button, hides Wait, shows Done, hides Use Ability and Area Attack, clears Area Attack selection, and shows UnitMenu. The UnitMoved tap handler itself only tries attack and then repair; another move is not attempted from that state. Its separate `cancelActionWithController:` handler calls `cancelMove`.

The exact post-move input policy is therefore distinct from the ordinary UnitMenu policy:

- Before moving: Move → Attack → Repair.
- After moving: Attack → Repair.

## AttackSetup target changes recalculate setup, not combat

`tryChangeAttackTargetCell:` (Thumb `0x48250`) first applies `canAttackCell:`. If the cell is eligible, it resolves the Unit with `Map.unitAtCell:` and calls `FieldMapScreen.changeOpponentUnit:`.

The verified screen-level sequence in `FieldMapScreen.changeOpponentUnit:` (Thumb `0x308e0`) is:

1. Set `GameStage.opponentUnit` to the new target.
2. Resolve `GameStage.activeUnit.cellPosition` and `GameStage.opponentUnit.cellPosition`.
3. Send `MapEffectView.showAimingFromCell:toCell:` to refresh the target line.
4. Send `changeOpponentUnit:` to the BattleSetup controller.

`BattleSetupController.changeOpponentUnit:` (Thumb `0x512fc`) stores the new enemy Unit and calls `selectWeapons`. The latter clears the per-weapon usability bytes, re-evaluates the active Unit's weapon against the new opponent and the opponent's counter weapon against the active Unit, updates the selected weapon indices, and refreshes the status presentation. No damage calculation, resource consumption, Battle creation, or turn-finished signal occurs in this target-change callback.

The OpenMap attack-setup state is cancelled separately through `cancelAttackSetupMode`, which changes UI state. Entering AttackSetup uses `setAttackSetupMode`: hide Tactics, hide UnitMenu, then request `FieldMapScreen.showAttackPanel:NO`.

## SystemPanel open / close lifecycle and tabs

The Tactics callback described above opens a real modal system panel. The complete caller / base-class / subclass chain is:

### Opening

1. `OpenMapUiController.commandTactics` (Thumb `0x47a78`) plays SoundManager sound **0x1a** and calls `FieldMapScreen.openSystemPanel`.
2. `FieldMapScreen.openSystemPanel` (Thumb `0x2f4e0`) calls `pauseUserInteraction` on the FieldMapScreen first, then sends `openPanel` to its `systemPanel` ivar (+**0xb8**).
3. `PanelController.openPanel` (Thumb `0x3342c`, inherited by SystemPanel) sends `panelWillOpen:YES`, calls the class method `[ScreenViewController addModalView:self.view]`, then calls `beginOpeningAnimation`.
4. `SystemPanel.panelWillOpen:` (Thumb `0x2b62c`) resets its `shouldQuitGame` byte to **NO**. If the panel view exists, it clears selection on the four tab buttons (`mapTab`, `missionTab`, `fellowsTab`, `enemiesTab`) and calls `setMapPane`. When the incoming `animated` argument is YES, it also calls `prepareOpeningFromTap`.
5. `SystemPanel.beginOpeningAnimation` (Thumb `0x2b618`) calls `beginZoomingForOpen`; this overrides the base PanelController opening-animation implementation.

The `ScreenViewController` class receiver in step 3 is not a window guess: `PanelController.openPanel` loads the direct `_OBJC_CLASS_$_ScreenViewController` reference and sends its class method `addModalView:` (meta-class IMP `0x31c0d`). That class owns modal-view presentation. The SystemPanel object itself is then animated through its subclass override.

### Closing

1. `SystemPanel.closeSystemPanel` (Thumb `0x2b488`) plays SoundManager sound **0x1b**, then sends `closePanel` to itself.
2. `PanelController.closePanel` (Thumb `0x33350`) sends `panelWillClose:YES`, then calls `beginClosingAnimation`.
3. `SystemPanel.beginClosingAnimation` (Thumb `0x2b604`) calls `beginZoomingForClose`.
4. `SystemPanel.panelDidClose:` (Thumb `0x2b5b8`) clears the FieldMapScreen selected-troop selection by sending `setSelectedTroops:nil`, then calls `resumeUserInteraction` on the FieldMapScreen. After that, if the SystemPanel `shouldQuitGame` byte is true, it calls `quitGame`; otherwise it returns to the map.

SystemPanel's verified ivars are:

| Ivar | Offset | Meaning / use |
|---|---:|---|
| `mapTab` | +120 / `0x78` | Map tab button |
| `missionTab` | +124 / `0x7c` | Mission tab button |
| `fellowsTab` | +128 / `0x80` | Fellows tab button |
| `enemiesTab` | +132 / `0x84` | Enemies tab button |
| `unitList` | +136 / `0x88` | Unit-list content controller |
| `missionPane` | +140 / `0x8c` | Mission information content controller |
| `selectedTab` | +144 / `0x90` | Current tab button |
| `contentView` | +148 / `0x94` | Current content view |
| `fieldScreen` | +152 / `0x98` | Owning FieldMapScreen |
| `shouldQuitGame` | +156 / `0x9c` | Close-completion quit flag |

The two subclass animation overrides and the stateful close-completion behavior are important: the system panel is a modal overlay with its own zoom animation, and the map's interaction lock is released in `panelDidClose:`, not immediately when `closeSystemPanel` is tapped.

## SystemPanel tabs and their data sources

The four tab actions do different work; they are not merely four aliases for `setTab:`.

| Action | Thumb IMP | Verified behavior |
|---|---:|---|
| `showMap` | `0x2b2a8` | Play sound **0x16**, then call `setMapPane`. This restores the map-pane content. |
| `showMission` | `0x2b2e0` | Play sound **0x16**; obtain the owning FieldMapScreen's GameStage; pass it to `missionPane.setStage:`; set `contentView` to `missionPane.view`; call `missionPane.viewDidAppear:NO`; then set the selected tab to `missionTab`. |
| `showEnemies` | `0x2b398` | Play sound **0x16**; obtain `GameStage.liveEnemyUnits`; pass that ordered array to `showUnitListWithUnits:`; select `enemiesTab`. |
| `showFellows` | `0x2b410` | Play sound **0x16**; obtain `GameStage.liveAllyUnits`; pass that ordered array to `showUnitListWithUnits:`; select `fellowsTab`. |

For both UnitList tabs, the source is the corresponding live collection on the current GameStage, not the general Map unit list and not a reconstructed faction guess. This preserves the distinction between currently live enemies/allies and Units that may still remain in other map/stage collections.

`SystemPanel.panelDidOpen:` (Thumb `0x2b6bc`) calls the superclass completion callback, then obtains `[DarkTouch tutorialPanel]` and sends `maybeShowTutorial:` with the native zero argument. The tutorial is therefore checked after the panel's opening completion callback, not as part of the Tactics button handler.

These findings are based on the retained Mach-O's Objective-C method/ivar metadata and ARMv7 Thumb instruction bodies. They document the original UI callback lifecycle; they do not add a native-client SystemPanel implementation.

## SystemPanel content replacement vs tab selection

The panel deliberately separates the selected-tab button from the displayed content view. The two setters have independent state and side effects:

### `setContentView:` — replace the actual view

`SystemPanel.setContentView:` (Thumb `0x2b52c`) performs this sequence:

1. Read the current `contentView` ivar (+**0x94**).
2. If the current view pointer equals the incoming view pointer, return without work.
3. Otherwise send `removeFromSuperview` to the old content view.
4. Store the incoming view in `contentView`.
5. If the new view is non-nil, obtain `self.view` and send `addSubview:` with the new view.

Thus it removes only the old panel-content child, keeps the SystemPanel root view, and adds the replacement under that root.

### `setTab:` — update only button selection

`SystemPanel.setTab:` (Thumb `0x2b574`) reads `selectedTab` (+**0x90**). If the new button is the same object, it returns. Otherwise it sends `setSelected:NO` to the previous button, stores the new button in `selectedTab`, and sends `setSelected:YES` to the new button. It does not instantiate a pane, replace `contentView`, or dispatch a tab action by itself.

The tab action methods therefore perform the content operation first and use `setTab:` only to synchronize the selected-button state.

### Map pane construction

`SystemPanel.setMapPane` (Thumb `0x2b070`) is not just a tab-color switch. It:

1. Allocates a new `MiniMapView`.
2. Calls `initWithFrame:` with the native constant frame.
3. Resolves `SystemPanel.fieldScreen.map` and passes that Map to `MiniMapView.setMap:`.
4. Calls `SystemPanel.setContentView:` with the newly initialized MiniMapView.
5. Sends `autorelease` to the new view.
6. Calls `setTab:` with `mapTab`.

This explains why `showMap` only has to play sound 0x16 and call `setMapPane`: the latter creates the miniature map from the current screen's Map, replaces the pane content, and selects the Map button.

## OpenMap Area Attack, ability panel, and Heal-target commands

These methods are the OpenMap controller's own actions. Their flow is distinct from the similarly named `FocusedMapUiController` callbacks.

### `commandAreaAttack:` — aim mode and confirmation

`OpenMapUiController.commandAreaAttack:` (Thumb IMP `0x47b01`, body starts `0x47b00`) first plays SoundManager sound **0x16**, then reads the sender UIButton's `isSelected`.

When the button is **not selected**, it reads `mapScreen.activeUnit.areaWeaponId` and changes the current OpenMap state:

- ID **0** → `[OpenMapUiState stateArchThunderAim]`.
- Nonzero ID → `[OpenMapUiState stateMassAttackAim]`.

When the button **is selected**, the same callback confirms the attack. It reads `activeUnit.areaWeaponId` again and branches:

- ID **0**: the zero value is passed as the object argument to `GameStage.setAttackArea:` (effectively `nil`). It does **not** read the view-owned MassAttackArea.
- Nonzero ID (the generic shape path): obtains `mapScreen.effectView.massAttackArea.attackArea` and passes that object to `GameStage.setAttackArea:`.

Both confirmation branches then call `FieldMapScreen.endUserTurn` followed by `GameStage.areaAttack`. The ID0 nil-attack-area call is directly visible in the branch at Thumb `0x47b46–0x47b74`; the generic AttackArea getter chain is at `0x47b4a–0x47b62`. The state selection is at `0x47b9a–0x47bd6`.

This is a material difference worth preserving: OpenMap does not send an Arch Thunder view-area object. It sets GameStage.attackArea to nil, and the separate native Arch Thunder producer obtains the screen-owned focus point.

### OpenMap area-aim cancel and button presentation

The mode-specific cancellation callbacks also differ:

- `cancelMassAttackAimMode` (Thumb `0x47d01`): obtain `mapScreen.effectView`, call `clearMassAttackArea`, hide UnitMenu, then change to `[OpenMapUiState stateUnitMenu]`.
- `cancelArchThunderAimMode` (Thumb `0x47d61`): obtain `mapScreen.effectView`, call `clearMassAttackArea` **and** `clearAttackArea`, hide UnitMenu, then change to UnitMenu.

Thus Arch Thunder cancellation clears an additional AttackArea object; it is not just an alias of MassAttack cancellation.

`showAreaAttackMenu` (Thumb `0x47dd1`) configures the UnitMenu buttons by setting **Use Ability hidden**, **Wait hidden**, **Done hidden**, and **Area Attack selected**. It does not itself run either area-attack producer.

### `commandUseAbility` — only opens the panel

`OpenMapUiController.commandUseAbility` (Thumb IMP `0x47c25`, body starts `0x47c24`) sends sound **0x1a**, hides the Tactics button, disables FieldMapScreen user interaction, obtains `GameStage.activePilot`, and calls `FieldMapScreen.showAbilityPanel:` with that Pilot.

The callback stops at panel presentation. There is no `Pilot.activatePP:`, Will charge, PP-flag write, or turn-finished signal in this method. The selected ability's actual application is a later panel callback and must not be attributed to `commandUseAbility`. The OpenMap panel callback has a special PP11 dispatch, documented below: it enters Heal-target mode instead of sending index 11 through the generic immediate-activation path.

### Selected-ability callback: PP11 is a separate target-selection branch

The panel's selected-index callback is `OpenMapUiController.useAbility:` (Thumb IMP `0x485b9`, body `0x485b8`). It compares the selected integer argument against decimal **11** at Thumb `0x485be`.

- If the index is **not 11**, it constructs the Objective-C superclass call and invokes `MapUiController.useAbility:` with the original selected index. The base implementation (Thumb `0x453c0`) makes the active Unit visible, gets `GameStage.activePilot`, calls `Pilot.activatePP:` with that index, updates the active Unit status, issues `_DLWaitTime(0x33333333)`, then resumes user interaction.
- If the index **is 11**, OpenMap does not call the base method. It obtains `[OpenMapUiState stateSelectHealTarget]` and dispatches `changeToUiState:` on its controller (Thumb `0x485c4–0x485ea`). There is no immediate `Pilot.activatePP:11` call in this override.

The target-selection state is a cached singleton. `+[OpenMapUiStateSelectHealTarget state]` (Thumb `0x49285`) allocates and initializes the state on first use, stores it in the static state slot, then returns that object. Its instance callbacks are:

- `beginWithController:` (Thumb `0x49271`) → `OpenMapUiController.setHealTargetMode`.
- `tappedCell:withController:` (Thumb `0x4925d`) → `OpenMapUiController.tryHealCell:`.
- `cancelActionWithController:` (Thumb `0x49249`) → `OpenMapUiController.cancelHealTargetMode`.

This completes the OpenMap PP11 UI chain: `commandUseAbility` opens AbilityPanel for the active Pilot → user chooses PP11 → `OpenMapUiController.useAbility:11` switches to Heal-target state → a valid allied damaged Unit cell invokes `GameStage.healUnit:` → the controller updates target status, restores input and returns to UnitMenu. Other PP indices are delegated to the generic `MapUiController.useAbility:` activation method.

The OpenMap-specific PP11 branch is confirmed from the override and state IMPs, not borrowed from FocusedMap. The actual PP11 HP/Will calculation belongs to `GameStage.healUnit:` and its Unit/Pilot callees; those effects are not re-derived in this UI callback note.

### `tryHealCell:` and Heal-target mode

`OpenMapUiController.tryHealCell:` (Thumb IMP `0x47e19`, body starts `0x47e18`) receives a CGPoint cell and checks the Unit at that map cell:

1. `Map.unitAtCell:` resolves the occupant.
2. `Unit.isAllyUnit` must be true.
3. `Unit.isMaxHP` must be false.

An empty cell, a non-ally, or an ally already at max HP returns without invoking the heal operation. For an eligible target, the callback disables user interaction, sends `GameStage.healUnit:` with the Unit, calls `FieldMapScreen.unitStatusChanged:` for that same Unit, re-enables interaction, then invokes `cancelHealTargetMode`. It does not call `GameStage.repairUnit:` and does not directly set `turnFinishedCondition` in this handler.

`setHealTargetMode` (Thumb `0x47f1d`) prepares the target-selection presentation in order:

1. Hide Tactics.
2. Hide UnitMenu.
3. Hide the normal action area.
4. Hide the current focus marker.
5. Obtain `FieldMapScreen.activeUnit` and call `FieldMapScreen.highlightHealTargetsOfUnit:`.
6. Show the Cancel button.

`cancelHealTargetMode` (Thumb `0x47eb9`) clears the repair-area overlay through `FieldMapScreen.hideRepairArea`, hides Cancel, moves focus back to the active Unit, then returns to `[OpenMapUiState stateUnitMenu]`.

These callbacks establish that OpenMap's Heal target selection ends at `GameStage.healUnit:`; the detailed HP / PP11 semantics are documented separately for the Focused controller and GameStage. No automatic equivalence between the two controller families is assumed here.

### PP11 Heal target mask is global; ordinary Repair highlighting is adjacent

The OpenMap Heal-target highlight is not built by the normal four-neighbour Repair helper.

`FieldMapScreen.highlightHealTargetsOfUnit:` (Thumb `0x2efe1`) obtains the screen's `Map`, calls `Map.healAreaOfUnit:` with the active Unit, passes the returned mask to `MapEffectView.setRepairArea:`, then enables display option **3**. This callback is the source of the Heal-target overlay.

`Map.healAreaOfUnit:` (Thumb `0xaac0`) first zeroes the Map-owned `cellReachable` byte grid for `width × height` cells. The `Map` ivar table confirms `unitList` at +28 and `cellReachable` at +44. It then enumerates `unitList` with Objective-C fast enumeration and evaluates each listed Unit against the supplied active Unit:

1. Call `isAllyUnit:` using the active Unit relationship.
2. Reject the candidate when that check returns NO.
3. Call `isMaxHP` on the candidate and reject it when YES.
4. Obtain the candidate's `cellPosition` and set the corresponding map-mask byte to 1.

There is no Manhattan-distance, adjacent-cell, range-circle, or four-neighbour test in this method. Each passing Unit's cell is converted to the row-major byte index `y * width + x`, and that byte in `Map.cellReachable` is set to 1. The method returns the raw `cellReachable` pointer (its Objective-C type encoding is `r*`); `FieldMapScreen.highlightHealTargetsOfUnit:` passes that pointer directly to `MapEffectView.setRepairArea:`. Its displayed Heal targets are all entries in `Map.unitList` that pass the native ally and not-max-HP checks. It iterates `Map.unitList`, not `GameStage.liveAllyUnits`; do not silently substitute one collection for the other.

This differs from the ordinary repair highlight path, which uses `MapEffectView.setRepairAreaAroundCell:` and checks only the four orthogonal neighbours of the active Unit, then requires an ally that is not at max HP.

The tap consumer is independently implemented. `OpenMapUiController.tryHealCell:` (Thumb `0x47e18`) resolves the tapped cell with `Map.unitAtCell:`, checks `Unit.isAllyUnit` and `Unit.isMaxHP`, then calls `GameStage.healUnit:`. It does **not** call `MapEffectView.canRepairCell:`, inspect the repair-area bit, or recalculate adjacency. The visible Heal mask and the tap callback are therefore separate pieces: the mask is generated from every listed eligible ally; the handler rechecks the occupant's ally/HP predicates but does not read the overlay flag.

This is a concrete functional distinction between **Repair** (adjacent ally, `repairUnit:`, ends the turn) and **PP11 Heal** (map-wide eligible ally mask, `healUnit:`, dedicated PP11 target-selection state). The note records the selection path only; it does not implement either UI path in the native client.

## SystemPanel Quit / Quick Load / Quick Save / Settings command callbacks

The `SystemPanel` actions use the native `ActionPanel` modal delegate, rather than a generic confirmation popup. The exact callback path explains the `shouldQuitGame` flag that is checked later in `SystemPanel.panelDidClose:`.

### The ActionPanel selection contract

`ActionPanel` is a subclass of `AlertPanel`. Its native metadata exposes:

- Class method `+[ActionPanel runModalWithTitle:delegate:buttonTitles:]` (Thumb `0x4ed90`).
- Instance method `runModalWithTitle:buttonTitles:` (Thumb `0x4efc8`).
- `setSelection:` (Thumb `0x4ed38`).
- `panelDidClose:` (Thumb `0x4ecf8`).
- `delegate` ivar at **+152** and integer `selection` ivar at **+156**.

The class method allocates an ActionPanel, initializes it with nil NIB name/bundle, autoreleases it, assigns the requested delegate and invokes the instance modal setup with the title/button array.

When a button is pressed, `setSelection:` plays sound **0x16**, reads the button's `tag`, subtracts **1000**, stores the resulting zero-based integer in `selection`, then calls `closePanel`. After the closing callback, `ActionPanel.panelDidClose:` sends `actionPanel:selectedButtonAtIndex:` to its delegate with the ActionPanel object and that stored index; it then clears the delegate and autoreleases itself. Therefore button-array position 0 is callback index 0, position 1 is index 1, etc. The SystemPanel branches below are based on that stored native selection index.

### Quit Game confirmation

`SystemPanel.quitGame` (Thumb `0x2b118`) plays sound **0x16**, constructs the button array:

1. `Quit Game And Return To Title`
2. `Cancel`

and calls `[ActionPanel runModalWithTitle:delegate:buttonTitles:]` with title `Quit Game` and `self` as delegate.

`SystemPanel.actionPanel:selectedButtonAtIndex:` (Thumb `0x2afd4`) first reads `actionPanel.panelTitle`:

- When title is `Quit Game` and selected index is **0**, it stores byte **YES** into `SystemPanel.shouldQuitGame` (ivar +156 / +0x9c).
- When title is `Quit Game` and index is **1** (`Cancel`), it does not set that flag.
- In either case it then calls `SystemPanel.closePanel`.

The flag writer is thus the delegate callback, not the modal creation method. The existing `panelWillOpen:` resets it to NO every time SystemPanel opens. Once the SystemPanel closing animation completes, `panelDidClose:` clears selected troops, resumes map input and tests that flag. Only the confirmed index-0 branch calls `FieldMapScreen.quitGame`; Cancel returns to the map.

### Quick Load selection

`SystemPanel.quickLoad` (Thumb `0x2b1e4`) plays sound **0x16**, opens an ActionPanel titled `Quick Load` with these buttons in order:

1. `Load Saved Game`
2. `Continue Current Game`

and uses SystemPanel as delegate.

In `actionPanel:selectedButtonAtIndex:`, title `Quick Load` plus index **0** obtains the owning `FieldMapScreen` and schedules its `quickLoad` selector through `performSelectorOnMainThread:withObject:waitUntilDone:`, passing nil and `NO`. Index **1** is the continue-current-game option and does not send the quickLoad selector. The delegate callback then closes SystemPanel in either case.

`FieldMapScreen.quickLoad` (Thumb `0x2f810`) calls `endUserTurn`, then sends `stopBattleField:2` to its owning GameStage. By contrast, the confirmed quit path is `FieldMapScreen.quitGame` (Thumb `0x2f50c`): it calls `endUserTurn`, then schedules `GameStage.quitGame` with `performSelector:withObject:nil afterDelay:0`. `GameStage.quitGame` (Thumb `0x188ac`) calls `stopBattleField:1`.

`GameStage.stopBattleField:` (Thumb `0x188c0`) only applies while `GameStage.phase == 2` (the current phase ivar is +40). It stores the supplied value in `stopCommand` (+56), then signals `userTouchCondition` and `turnFinishedCondition`. Thus the original caller distinguishes the two requests: **1 = quit/return-to-title route**, **2 = load-screen route**. The downstream stage runner consumes the command; this UI callback does not synchronously instantiate a save slot or replace the active scenario.

### Quick Save action and failure alert

`SystemPanel.quickSave` (Thumb `0x2b258`) plays sound **0x16**, calls `quickSave` directly on its owning FieldMapScreen, then closes SystemPanel. It does not show the Quick Load / Quit Game ActionPanel and does not ask for a separate confirmation.

`FieldMapScreen.quickSave` (Thumb `0x2f840`) asks `[DarkTouch darkTouch]` to perform `quickSave`. When that call reports failure (NO), FieldMapScreen allocates a UIKit `UIAlertView`, initializes it with:

- Title: `Quick Save`
- Message: `Failed saving game data.`
- Delegate: nil
- Cancel button: `Close`
- Other buttons: nil

then calls `show` and releases it. On success, the failure alert is skipped. The DarkTouch implementation delegates to its own `saveToFile:` path; the SystemPanel action itself does not directly write scenario/map state.

### Settings screen

`SystemPanel.changeSettings` (Thumb `0x2b18c`) plays sound **0x1a**, calls `closePanel`, obtains `[PreferencePanel screen]`, then sends `presentAsModalScreen` to that screen. The settings route is a separate modal screen transition, not a SystemPanel tab and not an in-place toggle of the map.

## PreferencePanel — controls, callbacks, phase gating, and persistence

`SystemPanel.changeSettings` closes the SystemPanel and presents `[PreferencePanel screen]` modally. The PreferencePanel's NIB is `PreferencePanel` (class method `nibName`, Thumb `0x2df4c`). Its 11 instance ivars are:

| Ivar | Offset | UIKit type |
|---|---:|---|
| `musicVolume` | +128 | UISlider |
| `soundVolume` | +132 | UISlider |
| `gameLanguage` | +136 | UISegmentedControl |
| `mapControlScheme` | +140 | UISegmentedControl |
| `mapControlLabel` | +144 | UILabel |
| `showBattle` | +148 | UISwitch |
| `showBattleLabel` | +152 | UILabel |
| `resetTutorialButton` | +156 | UIButton |
| `noChangeLabel` | +160 | UILabel |
| `autoPlayMode` | +164 | UISegmentedControl |
| `defaultTintColor` | +168 | UIColor |

### View creation and value initialization

`PreferencePanel.viewDidLoad` (Thumb `0x2e67c`) calls its superclass, then invokes `setupSlider:` for both volume sliders. It configures the Reset Tutorial button's background images for its control states and captures the language control's initial tint color in `defaultTintColor`.

`PreferencePanel.viewDidAppear:` (Thumb `0x2e38c`) calls the superclass, resolves `DarkTouch.gameStage`, and branches on whether a GameStage exists and whether `GameStage.phase == 4`. The two branches configure the language / map-control part of the panel differently. Both paths converge on `setValues` before returning, so the controls are synchronized from DarkTouch values after every presentation. The precise visibility/color effects are represented by the native branch and control ivars in this method; do not infer a different GameStage phase name from the numeric constant alone.

`PreferencePanel.setValues` (Thumb `0x2dfcc`) reads the singleton `DarkTouch` and populates the controls:

- `musicVolume` / `soundVolume`: call `setValue:animated:` on the two sliders with animated = NO.
- `gameLanguage` / `mapControlScheme`: call `setSelectedSegmentIndex:` with the corresponding DarkTouch getters.
- `showBattle`: call `setOn:animated:` with animated = NO.
- `autoPlayMode`: call `setSelectedSegmentIndex:` with `DarkTouch.autoPlayMode`.

### Change callbacks and immediate effects

| Callback | Thumb IMP | Native action |
|---|---:|---|
| `musicVolumeChanged:` | `0x2e254` | Read sender `value`; call `DarkTouch.setMusicVolume:`. |
| `soundVolumeChanged:` | `0x2e214` | Read sender `value`; call `DarkTouch.setSoundVolume:`. |
| `gameLanguageChanged:` | `0x2e1ac` | Read `selectedSegmentIndex`; call `DarkTouch.setGameLanguage:`. |
| `mapControlSchemeChanged:` | `0x2e16c` | Read `selectedSegmentIndex`; call `DarkTouch.setMapControlScheme:`. |
| `changeShowBattleState:` | `0x2e12c` | Read sender `isOn`; call `DarkTouch.setShowBattle:`. |
| `autoPlayModeChanged:` | `0x2e0ec` | Read `selectedSegmentIndex`; call `DarkTouch.setAutoPlayMode:`. |
| `clearTutorialHistory` | `0x2e1ec` | Resolve `DarkTouch.tutorialPanel`; call `TutorialPanel.clearHistory`. |

The preference setters have different native side effects:

- `DarkTouch.setMusicVolume:` stores the float in the DarkTouch ivar at +36 and forwards the new value to `SoundManager.setMusicVolume:`. This is an immediate runtime audio-volume update.
- `DarkTouch.setSoundVolume:` stores the float in the DarkTouch ivar at +40. It does not send a corresponding SoundManager setter from this method.
- `DarkTouch.setGameLanguage:` and `setMapControlScheme:` store their integer values in their respective DarkTouch ivars (+44 and +48).
- `DarkTouch.setShowBattle:` stores its BOOL in the DarkTouch ivar at +52.
- `DarkTouch.setAutoPlayMode:` stores its unsigned integer in the DarkTouch ivar at +56, then calls `UIApplication.setIdleTimerDisabled:` with **NO when the selected value is zero and YES when it is nonzero**. This callback changes the OS idle-timer policy immediately.

There is an unusual, directly verified asymmetry for Auto Play: `DarkTouch.autoPlayMode` (Thumb `0x2a60`) returns the constant integer **0**, rather than reading the ivar written by `setAutoPlayMode:`. Since `PreferencePanel.setValues` reads that getter, it always sets the Auto Play segmented control to index 0 on panel presentation. The save-preferences dictionary described below does not include the Auto Play ivar either. Do not treat this selector as a reliable persistent getter for the previously selected value.

### Reset Tutorial and close/save behavior

`clearTutorialHistory` is separate from changing the Game Language or volume controls. It delegates to `TutorialPanel.clearHistory` through the DarkTouch singleton.

`PreferencePanel.closePanel` (Thumb `0x2e294`) performs:
1. SoundManager sound **0x1b**.
2. `ScreenViewController.dismissModalScreen`.
3. `DarkTouch.savePreferences`.

Thus settings are applied through their callbacks while the panel is open; closing the panel then serializes the preference values. The modal is dismissed before the explicit savePreferences call in the native instruction order.

### Preference file format and asymmetric load/save set

`DarkTouch.application:didFinishLaunchingWithOptions:` calls `loadPreferences` (Thumb `0x3350`) after preparing the save directory. The loader (Thumb `0x3588`) obtains `_DLPreferenceFilePath`, asks `NSFileManager.defaultManager` for `contentsAtPath:`, parses the bytes through `NSPropertyListSerialization.propertyListFromData:mutabilityOption:format:errorDescription:`, and reads only two keys from the resulting dictionary:

- `musicVolume` → `floatValue` → `DarkTouch.setMusicVolume:`.
- `soundVolume` → `floatValue` → `DarkTouch.setSoundVolume:`.

`DarkTouch.savePreferences` (Thumb `0x368c`) builds a mutable dictionary and serializes five values as a property list using `NSPropertyListSerialization.dataFromPropertyList:format:errorDescription:` (native format argument **100**), then writes the data to `_DLPreferenceFilePath` with `writeToFile:atomically:` and atomic flag **YES**. The five stored keys and source fields are:

| Property-list key | DarkTouch field / encoding |
|---|---|
| `musicVolume` | +36, NSNumber `numberWithFloat:` |
| `soundVolume` | +40, NSNumber `numberWithFloat:` |
| `gameLanguage` | +44, NSNumber `numberWithInt:` |
| `mapControlScheme` | +48, NSNumber `numberWithInt:` |
| `showBattle` | +52, NSNumber `numberWithBool:` |

This establishes an implementation asymmetry: the save method writes five keys, while the only `loadPreferences` method reads just the two volume keys. The saved language, map-control and show-battle entries are not read by this loader. Auto Play (+56) and testMode (+53) are not among the five serialized fields. This is a fact about the observed loader/saver pair; it does not prove that no other external mechanism can ever set those fields.

### Phase-aware restrictions

The `viewDidAppear:` branch uses `DarkTouch.gameStage` and its numeric `phase` to configure the Language and Map Control settings differently during a running stage than when there is no GameStage or the phase equals **4**. The original code restores the normal tint using the captured `defaultTintColor` in the alternate branch and uses the brown tint in the running-stage branch. Keep the condition as `gameStage == nil || phase == 4` versus `gameStage != nil && phase != 4`; do not rename phase 4 without separate evidence.

## Runtime consumers of saved settings — verified call sites

The PreferencePanel's controls have materially different runtime effects. This section follows their selectors / ivar reads into the original ARMv7 callers and distinguishes real consumers from values that are only displayed or serialized.

### Startup defaults in `DarkTouch.init`

`DarkTouch.init` (Thumb `0x3198`) initializes several fields before the application later invokes `loadPreferences`:

| Setting | DarkTouch ivar | Default written in init |
|---|---:|---:|
| `gameLanguage` | +44 | 0 |
| `mapControlScheme` | +48 | 0 |
| `showBattle` | +52 | YES |
| `testMode` | +53 | NO |
| `autoPlayMode` | +56 | 0 |

The previously documented `loadPreferences` method reads only the two volume keys. Therefore the language, map-control scheme, show-battle and auto-play defaults above remain the values on a fresh process start; their saved values are not restored by that loader.

### `gameLanguage` — localized resource filename prefix

`DarkTouch.localizedFilename:` (Thumb `0x3650`) reads the DarkTouch `gameLanguage` ivar directly. Values above **2** produce the log message `Game language is set to unsupported value. Language = %d` and are normalized to 0 before lookup.

The three-entry constant table at VA `0x6d2a0` contains CFStrings:

| Index | Prefix |
|---:|---|
| 0 | empty string |
| 1 | `jp` |
| 2 | `kr` |

The method sends `stringByAppendingString:` to the selected prefix with the supplied filename, so the returned localized filename is `prefix + filename` (for example, index 1 prepends `jp`; it does not append a suffix).

Two direct call sites were found:

- `ScenarioInterpreter.loadScenario` (Thumb `0x7e51`) calls `DarkTouch.localizedFilename:` before `NSBundle.mainBundle pathForResource:ofType:` and reading the scenario data.
- The About-panel loading path (caller at Thumb `0x4e29a`) passes its About resource name through the same helper before asking the main bundle for the localized file.

The game-language setting therefore has a concrete consumer: it selects the filename prefix for scenario resources and the About content. It is not, however, restored by `loadPreferences`; the initialized default index 0 is used again after relaunch unless some other startup code changes it.

### `mapControlScheme` — stored but no gameplay/input consumer found

The only external selector call to `DarkTouch.mapControlScheme` is from `PreferencePanel.setValues`, where the value is copied into the segmented control's selected index. The setter only writes the integer to DarkTouch ivar +48; `savePreferences` serializes it under `mapControlScheme`.

A complete scan of the Mach-O text for the `mapControlScheme` getter selector and the corresponding ivar-offset global found no call site in map touch handling, movement, controller input, or other gameplay methods. Outside the synthesized getter/setter, initializer default write and preference serialization, the field has no consumer in this executable. This is stronger than merely not finding a named configuration method: no runtime read of the setting was found in the ARMv7 code. It appears to be a UI/persistence field that is not wired into the shipped input path.

### `showBattle` — full battle-screen presentation toggle

`Battle.showBattleAnimation` (Thumb `0x27f09`) reads `DarkTouch.showBattle`:

- When **YES**, it resolves `DarkTouch.currentGameStage.fieldScreen` and calls `FieldMapScreen.showBattleScreenForBattle:` with the current Battle.
- When **NO**, it skips that full FieldMapScreen battle-screen callback and continues through its direct per-Unit `showEffectWithAttackResult:` path. The alternate path is not a no-op: it still processes the attacker and, where the native result/counter conditions permit, the defender's individual attack-result effects.

The initialized default is YES. Although `savePreferences` writes `showBattle`, `loadPreferences` does not read that key, so a user change is not restored by the observed startup loader and the initializer's YES default is used again on a fresh launch.

### `autoPlayMode` — setter works, getter is a constant zero

`DarkTouch.setAutoPlayMode:` stores the selected unsigned integer in ivar +56 and sets `UIApplication.setIdleTimerDisabled:` to YES for a nonzero selection and NO for zero. But `DarkTouch.autoPlayMode` (Thumb `0x2a60`) consists only of `movs r0,#0; bx lr`: it returns **zero unconditionally** and never reads the ivar.

The getter is consumed by all of the following original methods:

| Consumer | Thumb IMP | Nonzero Auto Play branch |
|---|---:|---|
| `GameStage.pause` | `0x16b8c` | Skips `prepareWaitingUserTouch`, the script's `maybeWaitForTap` execution, and `waitForUserTouch`. |
| `GameStage.playATurn` | `0x17ded` | For a player-controlled active Unit, dispatches `nonPlayerTurn` instead of `playerTurn`. |
| `ChatPanel.talkByCharacter:face:position:side:content:onScreen:` | `0x210e0` | Schedules `continueScenario` after 0.1 seconds. |
| `SelectPanel.runModalWithName:answers:` | `0x2c230` | Waits 1 second, closes the selection panel, then supplies `autoPlayMode - 1` to `setPromptSelection:` (selecting a numbered answer). |
| `FieldMapScreen.showTurnResult` | `0x2f694` | When GameStage.showResult is true, schedules `signalUserTouch` after the native delay instead of waiting for a tap. |
| `TutorialPanel.maybeShowTutorial:` | `0x4fe90` | Returns before the tutorial display path. |
| `BattleSetupController.beginWithStage:attacker:` | `0x513cc` | Schedules `commandEngage` after 0.5 seconds instead of waiting for manual engagement. |

Because every one of these callers uses the getter that unconditionally returns zero, none of those nonzero Auto Play branches can be reached through the original getter in this binary. The panel's `setAutoPlayMode:` still changes the UIApplication idle-timer policy, but it does not make the game-side getter return the selected value. `PreferencePanel.setValues` also reads this getter, so the segmented control is reset to index 0 whenever the panel is populated. Auto Play is not one of the serialized preference keys either.

This is a binary-level implementation defect/asymmetry, not evidence that the option was intentionally designed to be permanently off: the setter, UI control, and multiple nonzero consumer branches all exist, while the getter masks the stored value.

## MapTouchView — native touch routing and tap-vs-drag lifecycle

The NIB-owned `MapTouchView` is the input front end for the FieldMapScreen. The Objective-C metadata records these methods and IMPs:

| Method | Thumb IMP | Role |
|---|---:|---|
| `touchesBegan:withEvent:` | `0x15e1c` | Store active touch count and start single-touch tracking. |
| `touchesMoved:withEvent:` | `0x16044` | Update single-touch drag state and dispatch drag deltas. |
| `touchesEnded:withEvent:` | `0x15f38` | Complete drag, or convert an undragged touch into a cell tap. |
| `touchesCancelled:withEvent:` | `0x15dc8` | Send a terminal drag callback only when a single-touch drag was active. |
| `startTrackingSingleTouch:` | `0x161f8` | Capture the initial point and initialize drag tracking. |
| `resetTracking` | `0x15d70` | Clear the in-drag and touch-count state. |
| `setUiController:` | `0x15e6c` | Store the controller and snapshot its relative-drag policy. |

The MapTouchView instance fields are `mapScreen` at +36, `uiController` at +40, `touchOrigin` at +44, `inDrag` at +52, `numTouches` at +56, `relativeDrag` at +60, and `lastPosition` at +64.

### Controller policy is captured when MapTouchView is wired

`setUiController:` stores the supplied `MapUiController` pointer and immediately asks it for `wantsRelativeDrag`; the returned BOOL is stored in the MapTouchView `relativeDrag` byte. This policy is cached at attachment time rather than re-queried on every move.

The controller's policy therefore changes the interpretation of drag deltas, while the MapTouchView remains responsible for recognizing and dispatching the physical gesture.

### Touch begin and single-touch tracking

`touchesBegan:withEvent:` sends `count` to the supplied touches set and stores the result in `numTouches`. Only when the count is exactly **1** does it send `anyObject` to the set and call `startTrackingSingleTouch:` with that UITouch.

`startTrackingSingleTouch:` calls `locationInView:self`, copies the returned CGPoint into both `touchOrigin` (+44) and `lastPosition` (+64), and writes **NO** to `inDrag` (+52). It does not notify the controller of a tap at touch-begin time.

This gives the tap/drag recognizer a stable origin and last-delivered position. Multi-touch begins do not establish this single-touch baseline.

### Touch end: drag callback vs cell tap

`touchesEnded:withEvent:` obtains an arbitrary UITouch from the ended-touch set using `anyObject`, then calls `locationInView:self`.

It then branches on the stored state:

- If `inDrag` is YES, it computes the final delta against `lastPosition`, calls `uiController.dragBy:` with that CGPoint, and calls `uiController.dragEnded`. It does not send `tappedCell:`.
- If `inDrag` is NO, it continues only when the stored `numTouches` equals **1**. It converts the screen point with `FieldMapScreen.cellOfScreenPosition:`, checks the resulting cell through `FieldMapScreen.isValidCell:`, and only on YES sends `uiController.tappedCell:` with that CGPoint.
- If the cell is outside the valid map, or the gesture began with more than one touch, no tap callback is sent.

After either path, the method calls `resetTracking`. The conversion/validation/tap order is visible at Thumb `0x15fba–0x15ffc`; the terminal tracking reset is at `0x16000`.

This proves the earlier state-handler tap analysis is downstream of a concrete screen-coordinate → map-cell conversion and map-bounds gate; a raw screen touch is never passed directly to `OpenMapUiController.tappedCell:`.

### Touch cancellation

`touchesCancelled:withEvent:` checks both `inDrag == YES` and `numTouches == 1`. Only that case sends `uiController.dragBy:` with the native zero CGPoint and then `uiController.dragEnded`. A cancelled non-drag tap, or a multi-touch gesture, does not get converted into a tap and does not issue this drag completion callback.

Unlike `touchesEnded:`, the cancel method does not call `resetTracking` in its body. A subsequent `touchesBegan:` overwrites the touch-count field, but `startTrackingSingleTouch:` (and therefore the `inDrag = NO` reset) runs only when that callback's touches set contains exactly one touch. A callback with a count other than one leaves the prior `inDrag` byte untouched; the consequences across multi-touch callback sequences are recorded separately below.

## Drag threshold, coordinate scaling, and controller-specific panning

The MapTouchView drag recognizer and both concrete controller implementations show that OpenMap panning and FocusedMap focus movement are intentionally different operations.

### Exact drag threshold

In `MapTouchView.touchesMoved:withEvent:` (Thumb `0x16044`), when no drag is active and exactly one touch is being tracked, the method computes the squared Euclidean distance between the current touch point and `touchOrigin`:

`distanceSquared = dx * dx + dy * dy`

It compares that value with the float constant **144.0** at VA `0x161c8` (`0x43100000`). Values below the threshold return without starting a drag; a value equal to or above it sets `inDrag` and sends the first `dragBy:` callback with the complete displacement from `touchOrigin`.

Therefore the drag threshold is a radius of **12 screen points** (`sqrt(144)`), not a 144-point movement and not a per-axis threshold.

After a drag is active, each move still requires exactly one tracked touch. It sends the delta from `lastPosition`; whether that baseline advances depends on the cached `relativeDrag` flag:

- When `relativeDrag == YES`, the current point is written back to `lastPosition` after each callback. Subsequent callbacks carry incremental movement since the preceding event.
- When `relativeDrag == NO`, `lastPosition` remains the original tracking point. Each callback carries the total displacement from the start of the drag.

The first callback that crosses the threshold is always based on the original touch origin. This means the initial motion is not discarded when the threshold is crossed.

### Map coordinate conversion uses 48-point cells

`FieldMapScreen.cellOfScreenPosition:` (Thumb `0x306a4`) first converts the supplied point from the touch view's coordinate system into the `fieldView` coordinate system using `convertPoint:fromView:`. The controller then delegates to `+[FieldMapScreen cellOfMapPosition:]` (Thumb `0x31abc`).

The class method truncates each float coordinate to a signed integer, then performs signed integer division by **48**. Its literal multiplier is `0x2aaaaaab` at VA `0x31b04`, followed by arithmetic shift / sign correction; this is the compiler's constant-division sequence for truncating division by 48. The result is returned as a CGPoint-shaped integer cell coordinate through `_DLPointMake`.

For a touch-generated cell tap, the full path remains:

`touchView point → fieldView.convertPoint:fromView: → cellOfMapPosition: (signed truncation / 48) → isValidCell: → MapUiController.tappedCell:`

The tap path therefore applies coordinate-space conversion, tile conversion, and map bounds validation in that order.

### OpenMap: relative drag pans the field view in points

`OpenMapUiController.wantsRelativeDrag` (Thumb `0x47a50`) returns **YES**. Since MapTouchView caches this value, OpenMap receives incremental CGPoint deltas after every move.

`OpenMapUiController.dragBy:` (Thumb `0x48550`) forwards the delta to `FieldMapScreen.moveViewBy:`. That method (Thumb `0x30808`) reads `fieldView.center`, adds the incoming x/y point deltas to the current center, then calls `setFieldCenter:`. OpenMap therefore moves the map view in screen points; it does not convert the drag to a selected-cell displacement.

On drag completion, `OpenMapUiController.dragEnded` (Thumb `0x48518`) calls:

1. `FieldMapScreen.normalizeViewWithMargin:` with the native CGSize constant **(144, 144)** at VA `0x6c800`.
2. `FieldMapScreen.snapToGrid`.

The `snapToGrid` method (Thumb `0x3114c`) uses `fmodf` with **24.0** for its x/y alignment calculation, then writes the adjusted field center through `setFieldCenter:`. Since the cell conversion divisor is 48, this snap interval is half a map cell. This normalization / snap sequence occurs after the drag, not on every move event.

### FocusedMap: absolute drag is converted to cell displacement

`FocusedMapUiController.wantsRelativeDrag` (Thumb `0x45b50`) returns **NO**. Its `dragBy:` implementation (Thumb `0x47878`) therefore receives total displacement from the original touch point. It divides both components by **48.0** (float constant at VA `0x478dc`), rounds each quotient with `lroundf`, builds an integer CGSize through `_DLSizeMake`, and sends `dragByCell:`.

`FocusedMapUiController.dragByCell:` (Thumb `0x477b4`) reads the current controller `focusCell` and `mapScreen.map.size`, subtracts the x/y cell deltas from the current focus coordinate, and clamps each coordinate to the valid inclusive range:

`x = min(max(focusX - deltaX, 0), mapWidth - 1)`
`y = min(max(focusY - deltaY, 0), mapHeight - 1)`

It then calls `FieldMapScreen.centralizeCell:` and sends the same resulting point to `MapEffectView.setFocusCell:`. Thus this controller uses drag to move the selected map focus cell and centralize the view around it, rather than continuously panning the view by pixel deltas.

On completion, `FocusedMapUiController.dragEnded` (Thumb `0x473cc`) converts the fixed screen-center point **(512, 384)** (constant at VA `0x6c7e0`) through `FieldMapScreen.cellOfScreenPosition:`, then calls `moveFocusToCell:` with that cell. This final center re-evaluation is separate from the per-move `dragByCell:` callback.

### Controller-family boundary

The base `MapUiController` returns NO from `wantsRelativeDrag` and has empty `dragBy:` / `dragEnded` implementations. OpenMap overrides relative drag to YES and implements view panning. FocusedMap overrides relative drag to NO and implements cell-focus movement. These are concrete class-specific behaviors; they do not prove that FocusedMap is instantiated by the normal FieldMapScreen construction path, which remains unresolved as recorded above.

## OpenMap pan normalization and shared field-center propagation

The drag-end calls above resolve to a shared view-center adjustment pipeline. The individual methods have separate responsibilities:

### `moveViewBy:` computes a new field center

`FieldMapScreen.moveViewBy:` (Thumb `0x30808`) reads `fieldView.center`, adds the incoming CGPoint delta component-wise, and passes the resulting point to `FieldMapScreen.setFieldCenter:`. OpenMap's per-move callback therefore computes a translated center; it does not write a center only to the FieldView object itself.

### `setFieldCenter:` propagates the center to all touch-view subviews

`FieldMapScreen.setFieldCenter:` (Thumb `0x31094`) obtains `touchView.subviews` and walks that collection with Objective-C fast enumeration (`countByEnumeratingWithState:objects:count:`). For every subview in the snapshot/current enumeration, it sends `setCenter:` with the supplied CGPoint. The collection is the subview list of the FieldMapScreen `touchView` ivar (+152 / `0x84888`); the `fieldView` reference is the separate ivar at +156 / `0x84884`.

This keeps the map-view layers that are children of the touch view synchronized at one shared center. The center read by `moveViewBy:` is the FieldView's center; the setter then propagates the new point across the touch-view's subviews.

### `normalizeViewWithMargin:` computes a boundary correction

`FieldMapScreen.normalizeViewWithMargin:` (Thumb `0x31478`) uses both view geometries:

- Reads `touchView.bounds` (touchView ivar +152).
- Reads `fieldView.frame` (fieldView ivar +156).
- Calls `CGRectInset` on the field-view frame with the **negative** of the supplied x/y margins, expanding that frame by the requested amount on all four sides.
- Compares the expanded field frame against the touch-view bounds, independently on horizontal and vertical axes, and calculates any necessary corrective x/y shift.
- When the resulting correction is nonzero, calls `moveViewBy:` with that correction; a zero correction returns without an additional move.

It is a clamp/normalization pass at drag completion. It does not update the focus cell and does not replace the per-frame panning path.

### `snapToGrid` is a separate final alignment pass

`FieldMapScreen.snapToGrid` (Thumb `0x3114c`) is called only after `normalizeViewWithMargin:` in OpenMap's `dragEnded`. It reads the field-view geometry, uses `fmodf` with the native **24.0-point** interval for the x/y alignment calculation, and then passes its adjusted center through `setFieldCenter:`. Since map cell conversion uses 48 points per cell, the snap interval is half a cell.

The verified OpenMap drag-end order is therefore:

`touch delta → moveViewBy: → fieldView.center + delta → setFieldCenter: (all touchView subviews) → normalizeViewWithMargin:(144,144) → optional corrective moveViewBy: → snapToGrid (24-point alignment)`

The normalization and snap are two distinct calls. The former keeps the visible touch-view viewport within the expanded map-frame margin; the latter aligns the final field center to the half-cell grid.

## Full 48-point map-cell geometry — origin, center, rectangle, inverse

The static FieldMapScreen geometry helpers confirm all four sides of the coordinate transform. The nominal map tile is exactly **48 × 48 screen/map points**.

| Helper | Thumb / VA | Result |
|---|---:|---|
| `+[FieldMapScreen mapOriginOfCell:]` | `0x2ee20` | `(x × 48, y × 48)` — top-left origin of the cell. |
| `_mapPosOfCell` | `0x2edbc` | `(x × 48 + 24, y × 48 + 24)` — center of the cell. |
| `_mapRectOfCell` | `0x2edec` | CGRect at `(x × 48, y × 48)`, width 48, height 48. |
| `+[FieldMapScreen mapPositionOfCell:]` | `0x2ee54` | Calls `_mapPosOfCell` and returns the cell center. |
| `+[FieldMapScreen mapRectOfCell:]` | `0x2ee70` | Calls `_mapRectOfCell` and returns the full tile rectangle. |
| `+[FieldMapScreen cellOfMapPosition:]` | `0x31abc` | Float → signed integer truncation → signed division by 48. |

The multiplication by 48 in the forward transforms is implemented with `(x << 6) - (x << 4)`; the cell center adds **24** to each coordinate. `_mapRectOfCell` writes the 48-point width/height into both CGSize fields, so it returns the entire tile and not an inset hit target.

The inverse transform does not use a floating-point divide. It first converts each input float to signed int with `vcvt.s32.f32` (truncate toward zero), then uses multiplier `0x2aaaaaab`, the high word of signed multiplication, arithmetic shift by three and sign correction to implement integer division by 48 with truncation toward zero. Negative coordinates therefore follow C/ARM signed integer division semantics; this is not mathematical floor division for negative values.

This completes the geometric relation between touch and drag paths:

- A touch's screen point is converted into fieldView coordinates first.
- Each field coordinate maps to a cell by signed truncation / 48.
- The cell's logical origin is 48 × its integer coordinate.
- Its center is 24 points inside both axes.
- The FocusedMapUiController drag path separately divides the full point delta by 48 and rounds with `lroundf` to obtain cell-step movement.

No assumption about sprite extents or hitbox padding is made here; this is the exact base-grid geometry in the original executable.

## Cell viewport visibility: visible vs well-visible

The original FieldMapScreen implements two separate predicates for whether a cell is comfortably inside the currently visible map viewport. They are distinct from `isValidCell:`, which only asks whether the coordinate is inside the logical map.

### Shared viewport transform

Both `FieldMapScreen.isVisibleCell:` (Thumb `0x311f0`) and `FieldMapScreen.isWellVisibleCell:` (Thumb `0x317b4`) use the same coordinate setup:

1. Obtain `touchView.bounds` from the FieldMapScreen `touchView` ivar at +152.
2. Obtain the `MapEffectView` object from the `effectView` ivar at +160.
3. Send `convertRect:fromView:` to the effect view, converting the touch-view bounds into the map-effect coordinate system.
4. Build the target cell's exact 48×48 tile rectangle through `_mapRectOfCell`.
5. Use `CGRectContainsRect` to determine whether the converted viewport rectangle contains the required target rectangle.

These methods are about the rendered viewport, not logical map bounds or the cell's scenario terrain.

### `isVisibleCell:` — whole tile inside viewport

The ordinary predicate calls `CGRectContainsRect(viewportRect, cellRect)` with the original 48×48 tile rectangle. It returns YES only when the entire cell tile lies inside the visible touch-view rectangle after coordinate conversion. A partially clipped cell is not considered visible.

### `isWellVisibleCell:` — one-cell margin around target

The well-visible predicate uses the same viewport transform and target tile, but first calls `CGRectInset(cellRect, -48, -48)`. The negative inset expands the tile by 48 points on each edge, producing a **144×144** rectangle around the target cell. It then asks whether the viewport contains that expanded rectangle.

Therefore:

- `isVisibleCell:` requires the 48×48 tile itself to fit.
- `isWellVisibleCell:` requires the tile plus one full 48-point margin on every side to fit.

A target can be logically valid and partially on-screen while still failing `isVisibleCell:`; it can pass `isVisibleCell:` while failing the stricter `isWellVisibleCell:`. Neither result should be substituted for `FieldMapScreen.isValidCell:`.

## Automatic scrolling to a cell: makeCellVisible vs makeCellWellVisible

The original binary contains two active scrolling commands that both construct a CGRect and pass it to `FieldMapScreen.makeRectVisible:` (Thumb `0x31274`). They are not the same as the viewport predicates `isVisibleCell:` / `isWellVisibleCell:` above. In particular, the similar "well visible" names have different margins.

### makeCellVisible:

`FieldMapScreen.makeCellVisible:` (Thumb `0x31760`) performs:

1. Build the cell's 48×48 map rectangle using `_mapRectOfCell`.
2. Call `CGRectInset(cellRect, -240, -240)`.
3. Pass the resulting CGRect to `makeRectVisible:`.

A negative inset expands the rectangle by 240 points on every edge. For a 48×48 cell, the target rectangle passed to `makeRectVisible:` is therefore **528×528**: x/y origin shifted 240 points toward the upper-left, width/height increased by 480.

### makeCellWellVisible:

`FieldMapScreen.makeCellWellVisible:` (Thumb `0x316f8`) starts with the same 48×48 `_mapRectOfCell` and the same `CGRectInset(cellRect, -240, -240)`. Before calling `makeRectVisible:`, however, it adds another **48 points to the expanded CGRect height** (the stored height field at stack offset +40). It leaves the expanded x/y origin and width unchanged.

The actual rectangle passed onward is therefore **528×576**, rather than 528×528. The extra 48 points are on the rectangle's height; the disassembly does not justify reinterpreting this as an additional horizontal margin or a symmetric one-cell border.

This is an observed implementation difference, not a guessed semantic explanation. Keep the two helper names and their exact generated rectangles separate.

### makeRectVisible: — minimal viewport correction and animation policy

`FieldMapScreen.makeRectVisible:` (Thumb `0x31274`) first builds the current visible viewport by converting the `touchView.bounds` rectangle into `MapEffectView` coordinates through `convertRect:fromView:`. It compares that viewport against the supplied target rectangle with `CGRectContainsRect`. If the complete target rectangle is already contained, it returns without moving the view.

When the target is not fully contained, the method checks its min/max X and Y edges against the viewport edges and derives the required correction on each axis. It reads the current `fieldView.center` and adds the correction to obtain the new center. This is a minimal edge correction for the supplied target rectangle; it does not change the active focus cell or call `setFocusOnCell:`.

The final application path depends on the FieldMapScreen `inAnimation` integer ivar (+216):

- If `inAnimation != 0`, it sends `setFieldCenter:` directly with the corrected center.
- If `inAnimation == 0`, it uses the UIView animation class methods `beginAnimations:context:`, `setAnimationDuration:` with **0.1 seconds**, calls `setFieldCenter:` with the corrected center, then `commitAnimations`. It follows this with `_DLWaitTime` for **0.105 seconds**.

The screen's `setFieldCenter:` remains the shared layer-position propagation method documented above. This path uses it directly; it does not route through the relative-drag `moveViewBy:` method.

### Do not conflate visibility tests with automatic scrolling

There are now four distinct, evidence-backed methods:

| Method | Question / action | Rectangle rule |
|---|---|---|
| `isVisibleCell:` | Is the complete cell currently on-screen? | 48×48 cell rectangle must fit in viewport. |
| `isWellVisibleCell:` | Is there one full cell of visible margin? | `CGRectInset(cellRect,-48,-48)` → 144×144 must fit. |
| `makeCellVisible:` | Scroll if necessary to reveal this cell. | Passes 528×528 expanded target rect to `makeRectVisible:`. |
| `makeCellWellVisible:` | Scroll if necessary using the stricter target rectangle. | Passes 528×576 target rect to `makeRectVisible:`. |

The predicates report visibility; the `make*` methods may move the FieldMapScreen. Their similarly named pairs do not use the same inset dimensions.

## Automatic scrolling for one Unit vs a group of Units

The two higher-level visibility helpers use different lower-level paths and different margins.

### `makeUnitVisible:` — one Unit delegates to `makeCellVisible:`

`FieldMapScreen.makeUnitVisible:` (Thumb `0x3058c`) sends `cellPosition` to the supplied Unit, then forwards the returned CGPoint to `FieldMapScreen.makeCellVisible:`. It does not construct its own rectangle, does not call `makeCellWellVisible:`, and does not union any other Unit positions.

The effective path is:

`Unit.cellPosition → makeCellVisible: → _mapRectOfCell → CGRectInset(-240,-240) → makeRectVisible:`

Thus one Unit uses the 528×528 target rectangle established in the previous section.

### `makeUnitsVisible:` — union every Unit cell, then one scroll request

`FieldMapScreen.makeUnitsVisible:` (Thumb `0x31850`) accepts an NSArray-like collection:

1. If the collection argument is nil, return without work.
2. Send `count`; if the count is zero, return without work.
3. Read the Unit at index 0, send `cellPosition`, and convert that cell to a 48×48 CGRect with `_mapRectOfCell`. This is the initial accumulated rectangle.
4. Iterate indices **1 through count−1** using `objectAtIndex:`. For each Unit, obtain `cellPosition`, convert it to a cell CGRect, and combine it with the accumulated rectangle using `CGRectUnion`.
5. Expand the final union with `CGRectInset(unionRect, -96, -96)`.
6. Send `makeRectVisible:` once with that expanded group rectangle.

The `-96` values are the same float literal **−96.0** (`0xc2c00000`) written to both inset arguments. The helper does not call `makeUnitVisible:` or `makeCellVisible:` once per Unit; it computes one bounding rectangle and issues one shared scroll request.

For a one-Unit array, the nominal rectangle passed onward is 48×48 expanded by 96 on every edge, i.e. **240×240**. For multiple Units, the starting rectangle is the minimal axis-aligned union of all their 48×48 cells, then expanded outward by 96 points on every edge. The final rectangle can include empty cells between separated Units because it is a bounding union, not a per-cell target list.

### Compared with the single-cell helpers

| API | Input | Rectangle passed to `makeRectVisible:` |
|---|---|---|
| `makeUnitVisible:` | one Unit | 48×48 cell expanded by 240 → 528×528. |
| `makeUnitsVisible:` | Unit collection | Union of all 48×48 cell rects, expanded by 96 on every edge. |
| `makeCellVisible:` | one cell coordinate | 48×48 cell expanded by 240 → 528×528. |
| `makeCellWellVisible:` | one cell coordinate | 48×48 cell expanded by 240, then height +48 → 528×576. |

These helpers all end at `makeRectVisible:`, but they do not share one universal inset or one iteration strategy.

## FocusedMap centralization: fixed map-center formula and UIKit animation

`FieldMapScreen.centralizeCell:` (Thumb `0x305c0`) is a separate positioning primitive from `makeRectVisible:`. It does not test whether a target rect is already visible, does not compute min/max edge overflow, and does not delegate to `makeCellVisible:`.

### Exact center calculation

The method reads the current `Map` through the FieldMapScreen map getter and obtains `Map.size` (the signed integer width/height pair). For the supplied integer cell `(x,y)`, it converts cell dimensions and cell coordinates to 48-point map units and computes the two center components:

`newCenterX = x × 48 − mapWidth × 24 − 488`

`newCenterY = y × 48 − mapHeight × 24 − 360`

The fixed constants **488.0** and **360.0** are loaded as float literals at the centralizeCell body (Thumb `0x305f0` and `0x30632`). The cell-origin multiplications use the same shift/subtract form as the other map helpers (`(n << 6) − (n << 4)`). There is no explicit +24 cell-center addition inside this method; record the formula as emitted rather than replacing it with `mapPositionOfCell:`.

### Animation wrapper and final write

After calculating both float coordinates, the method performs this Objective-C sequence:

1. Resolve the UIKit `UIView` class reference (classref slot **0x7b27c**, bound to `_OBJC_CLASS_$_UIView`).
2. Call `+[UIView beginAnimations:context:]` with the CFString animation identifier **`Map scroll`** (CFString at VA `0x75ec4`) and nil context.
3. Call `FieldMapScreen.setFieldCenter:` with the computed CGPoint.
4. Call `+[UIView commitAnimations]`.

The method body does not call `setAnimationDuration:`, `_DLWaitTime`, `moveViewBy:`, `normalizeViewWithMargin:`, `snapToGrid`, or `makeRectVisible:`. Do not assign a custom animation duration or append the OpenMap drag-end normalization steps to this route.

`setFieldCenter:` remains the shared method that sets the center of each `touchView.subviews` child, as recorded above. The concrete FocusedMap call chain already decoded is `FocusedMapUiController.dragByCell:` → `FieldMapScreen.centralizeCell:` → `FieldMapScreen.setFieldCenter:`, followed by the controller's separate `MapEffectView.setFocusCell:` request.

### Difference from makeRectVisible:

| Operation | Behavior |
|---|---|
| `centralizeCell:` | Recomputes a new center directly from map size + target cell, then runs the `Map scroll` UIView animation. |
| `makeRectVisible:` | Keeps current center when target already fits; otherwise computes only the correction needed to bring the supplied rectangle inside the converted viewport. It uses immediate `setFieldCenter:` when `inAnimation != 0`, otherwise its own 0.1s UIView animation / 0.105s wait path. |

This confirms FocusedMap drag-to-cell behavior is a direct recenter operation, while automatic make-visible helpers are containment-driven scrolling requests. The two paths share `setFieldCenter:` but have different input geometry and animation control flow.

## Screen-point conversion and the integer visible-cell rectangle

The two screen/map conversion methods and the `visibleCells` method complete the viewport-coordinate contract.

### `cellOfScreenPosition:` — touch-view point to logical cell

`FieldMapScreen.cellOfScreenPosition:` (Thumb `0x306a4`) performs:

1. Ask `fieldView` to `convertPoint:fromView:` using the supplied point and `touchView` as the source view.
2. Pass the converted point to the static `+[FieldMapScreen cellOfMapPosition:]` helper.

The receiver of the conversion message is the `fieldView` ivar (+156), and the source view is `touchView` (+152). The subsequent class helper performs the already documented float-to-signed-int truncation and signed division by 48.

### `screenPositionOfCell:` — logical cell to touch-view point

`FieldMapScreen.screenPositionOfCell:` (Thumb `0x30708`) performs the inverse view conversion:

1. Build the **cell center**, not its top-left, through `_mapPosOfCell` (cell origin +24 on each axis).
2. Ask `touchView` to `convertPoint:fromView:` with `fieldView` as the source view.
3. Return the resulting CGPoint in touchView coordinates.

Thus the pair is not simply an integer multiply/divide pair: it includes the UIView coordinate transform in each direction. The cell-to-screen path returns the cell center; the screen-to-cell path first converts into fieldView coordinates and then applies integer grid conversion.

### `visibleCells` — viewport rectangle in cell units

`FieldMapScreen.visibleCells` (Thumb `0x30758`) returns the project’s integer rectangle structure `{origin:{x,y}, size:{width,height}}`, not an NSArray of Unit/cell objects.

Its sequence is:

1. Obtain `touchView.bounds`.
2. Convert that CGRect through `MapEffectView.convertRect:fromView:`, with `touchView` as the source view and the screen's `effectView` as receiver.
3. Divide each of the four float fields independently by the native **48.0** cell-size constant.
4. Convert each quotient to signed integer with `vcvt.s32.f32` (truncate toward zero) and store them as integer x, y, width, height fields in the returned rect structure.

The four divided components are viewport origin x/y and viewport width/height. The method does not compute max-edge cell indices using ceil, does not call `CGRectIntegral`, and does not intersect/clamp the result against `Map.size` in its body. In particular, its width/height fields are the independently truncated viewport dimensions in cell units; do not silently reinterpret them as inclusive max-cell coordinates or as an enumerated list.

### Unified coordinate path

- **Touch → cell:** `MapTouchView` local point → `fieldView.convertPoint:fromView:touchView` → `cellOfMapPosition:` → signed truncation / 48.
- **Cell → touch point:** cell coordinate → `_mapPosOfCell` (origin +24) → `touchView.convertPoint:fromView:fieldView`.
- **Visible viewport → cell rectangle:** `touchView.bounds` → `effectView.convertRect:fromView:touchView` → independently divide origin and size components by 48 and truncate to signed integers.

This closes the original implementation's coordinate conversions across the touch view, field view and effect overlay without conflating the logical map-bound check with what is currently visible.

## Caller audit — which original paths actually use the visibility and centering helpers

The preceding methods are not isolated geometry utilities. A selector-reference scan of the original ARMv7 text found direct callsites in map movement, battle presentation, dialogue, SystemPanel, minimap drawing and both map-controller families. This section records the concrete callers and keeps their context separate.

### Map-level forwarding and movement callers

| Caller | Thumb callsite | Helper called | Context |
|---|---:|---|---|
| `Map.setFocusOnCell:` | `0x8434–0x8464` | `FieldMapScreen.setFocusOnCell:`, then `makeCellVisible:` | Writes the screen-owned focus point and then ensures the corresponding cell is in the viewport. |
| `Map.makeCellVisible:` | `0x847c–0x848a` | `FieldMapScreen.makeCellVisible:` | Thin forwarding wrapper through Map's FieldMapScreen reference. |
| `Map.centralizeCell:` | `0x8498–0x84a6` | `FieldMapScreen.centralizeCell:` | Thin forwarding wrapper for direct recentering. |
| `Map.moveUnit:toCell:` | `0x91ac–0x91f4` | `FieldMapScreen.makeUnitVisible:` | Makes the moving Unit visible through its current cell before the movement-route processing continues. |
| `Map.moveUnitBackToStartPosition:` | `0x92c8–0x931a` | `FieldMapScreen.makeUnitVisible:` | The rollback path also makes the Unit visible before reversing the movement route. |

The two Map wrappers preserve a useful distinction: callers can ask Map to make a cell visible or centralize it without directly holding the FieldMapScreen reference. The Map-level `setFocusOnCell:` additionally combines the logical focus write with a make-visible request.

### Battle and Unit presentation

- `GameStage.showAttackPanelForAIAttack` (Thumb method body `0x177d8`) builds an NSArray from the GameStage `activeUnit` ivar (+0x70) and `opponentUnit` ivar (+0x78), then sends it to `FieldMapScreen.makeUnitsVisible:` at callsite **0x1781e**. It follows that with the AI attack-panel / psychic setup calls. This is the direct group-visibility use: both battle participants are brought into one shared viewport request before the attack panel path proceeds.
- `FieldMapScreen.showUnit:animated:` (Thumb body `0x2f338`) conditionally calls `makeUnitVisible:` at **0x2f348** when its signed animated argument is nonzero. It then sends `showUnit:animated:` to the effect-view collaborator. The make-visible call is conditional; the effect-view show request is separate.
- `FieldMapScreen.animateUnit:toCell:duration:` (Thumb method containing callsite **0x30f1e**) calls `makeCellVisible:` for the supplied destination cell before the later animation steps. This makes the destination cell's viewport availability part of the movement animation path.
- `MapUiController.useAbility:` (Thumb body `0x453c0`) calls `FieldMapScreen.makeUnitVisible:` at **0x453ec** for the active Unit before the subsequent status / PP activation calls. This is the shared base callback used by non-PP11 ability-panel selection; OpenMap's special PP11 interception remains separate as documented above.
- `FieldMapScreen.showFieldExplosion:` (Thumb body `0x2ef80`) calls `centralizeCell:` at **0x2ef8e** for the supplied cell before dispatching the associated effect-view action. The effect sequence is distinct from the ordinary make-visible scroll path.
- `FieldMapScreen.centralizeFocusCell` (Thumb body `0x2f38c`) reads the stored focus-cell CGPoint and forwards it to `centralizeCell:` at **0x2f39c**.

### SystemPanel focus selection

`SystemPanel.setFocusOnUnit:` (Thumb body `0x2b838`) gets the selected Unit's `cellPosition`, plays sound **0x22**, closes the SystemPanel, then sends the same cell point to the owning FieldMapScreen in this order:

1. `makeCellVisible:` at **0x2b886**.
2. `setFocusOnCell:` at **0x2b898**.

This is the SystemPanel Unit-list jump-to-map path. It first scrolls the cell into the viewport, then updates the map focus/overlay. It does not call `centralizeCell:`.

### Dialogue anchoring: well-visible, focus, then screen position

`ChatPanel.talkByCharacter:face:position:side:content:onScreen:` (Thumb body `0x210e0`) uses the supplied character position as a map cell when the on-screen branch has a live FieldMapScreen:

1. Calls `FieldMapScreen.makeCellWellVisible:` at **0x2168e**.
2. Calls `FieldMapScreen.setFocusOnCell:` at **0x216a0**.
3. Issues the native `_DLWaitTime` delay.
4. Calls `FieldMapScreen.screenPositionOfCell:` at **0x216ce** to obtain a touch-view screen coordinate for the dialogue layout.

This is the direct caller for the more generous `makeCellWellVisible:` target rectangle. The callsite confirms why its separate 528×576 target geometry exists in the dialogue path; it is not the standard UnitMenu scroll path and it does not use `isWellVisibleCell:` as a predicate.

### Minimap rendering: visibleCells is a viewport input

`MiniMapView.drawRect:` (Thumb body `0x2dadc`) calls `FieldMapScreen.visibleCells` at **0x2dcf0** while preparing its draw geometry. The returned integer viewport rectangle is consumed by the minimap drawing calculations; it is not a request to scroll the main FieldMapScreen and not a logical Map unit list. This is the concrete rendering consumer of the earlier `visibleCells` conversion.

### Controller-specific focus behavior

The two controller implementations apply different viewport policies after changing focus:

- `FocusedMapUiController.setFocusOnCell:` (Thumb body `0x46360`) first calls the superclass implementation, then checks `inUserTurn` at **0x46386**. If YES, it calls `FieldMapScreen.centralizeCell:` at **0x463ac**; if NO, it calls `FieldMapScreen.makeCellVisible:` at the same join point. Thus the user-turn branch directly recenters the selected cell, while the other branch only requests enough scrolling to reveal it.
- `FocusedMapUiController.dragByCell:` calls `centralizeCell:` at **0x47830**, then updates `MapEffectView.setFocusCell:` with the clamped focus coordinate. Its drag-end centering path is separately documented above.
- `OpenMapUiController.setFocusOnCell:` (Thumb body `0x48624`) first invokes the superclass setter, then unconditionally calls `FieldMapScreen.makeCellVisible:` at **0x48654**. It does not use the FocusedMap inUserTurn / centralize branch.

The FocusedMap method callsites are confirmed in the original executable, but this does not establish that the normal FieldMapScreen constructor instantiates FocusedMapUiController. Its construction/ownership path remains unresolved, as recorded in the controller-construction section above.

### Practical callsite map

| Helper | Direct callers identified in this audit |
|---|---|
| `visibleCells` | MiniMapView.drawRect: |
| `makeUnitsVisible:` | GameStage.showAttackPanelForAIAttack |
| `makeUnitVisible:` | Map.moveUnit:toCell:, Map.moveUnitBackToStartPosition:, FieldMapScreen.showUnit:animated:, MapUiController.useAbility: |
| `makeCellWellVisible:` | ChatPanel.talkByCharacter:face:position:side:content:onScreen: |
| `makeCellVisible:` | Map.setFocusOnCell:, Map wrapper, movement animation, SystemPanel.setFocusOnUnit:, OpenMapUiController.setFocusOnCell:, FocusedMapUiController non-user-turn focus branch |
| `centralizeCell:` | Map wrapper, FieldMapScreen.showFieldExplosion:, FieldMapScreen.centralizeFocusCell, FocusedMapUiController user-turn focus branch and dragByCell: |
| `screenPositionOfCell:` | ChatPanel.talkByCharacter:face:position:side:content:onScreen: |
| `cellOfScreenPosition:` | MapTouchView.touchesEnded:withEvent: (tap path), FocusedMapUiController.dragEnded (center-cell re-evaluation) |

The listed direct callsites are established from the original ARMv7 instruction bodies and selector references. They are evidence of concrete native callers, not a claim that the table exhausts every indirect Objective-C dispatch that could occur at runtime.

## Mach-O section boundary and Objective-C class metadata cross-check — 2026-12-08

The original executable was rematerialized from the retained Library item and re-verified before reading metadata:

- File: `Eustrath HD`, 1,152,992 bytes.
- SHA-256: `495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148`.
- Mach-O header: 32-bit little-endian ARMv7, `MH_EXECUTE`; 21 load commands and 2,712 bytes of load-command data.

### Exact section/file mapping

The containing `__DATA` segment has VM address `0x6d000` and file offset `0x6c000`. Therefore the inspected addresses in this segment map to file offsets by subtracting `0x1000`.

| Section | VM address | Size | File offset | End (exclusive) |
|---|---:|---:|---:|---:|
| `__objc_classrefs` | `0x7b244` | `0x228` | `0x7a244` | `0x7b46c` |
| `__objc_const` | `0x7b650` | `0x1200c` | `0x7a650` | `0x8d65c` |
| `__objc_classlist` | `0x8d65c` | `0x22c` | `0x8c65c` | `0x8d888` |

The `__objc_const` end address is exactly the `__objc_classlist` start address: the two sections are adjacent, with no gap or overlap. The class list contains 139 32-bit class pointers. The class-reference table contains 138 pointer slots, of which 89 are nonzero in the on-disk image.

### Class data pointers and the low-bit mask

For these 32-bit class objects, decode the `class_t.data` pointer with `data & ~3` before reading the class read-only metadata. Do not use `data & ~7`.

This matters for `FocusedMapUiController`: its class object at `0x78e28` contains data pointer `0x8abf4`. Clearing two low bits preserves the actual `class_ro` address `0x8abf4`; clearing three would incorrectly move the read to `0x8abf0`, four bytes before the structure, and misalign every following field. The pointer is 4-byte aligned, not 8-byte aligned.

### Cross-check of the five map-related classes

All five class objects occur as distinct entries in `__objc_classlist`; the class-ro objects, method lists and ivar lists are inside `__objc_const`.

| Class | `class_t` | Superclass | `class_ro` | Method list / count | Ivar list / count |
|---|---:|---:|---:|---:|---:|
| `MapTouchView` | `0x77f28` | nil | `0x7f6ac` | `0x7f5d0` / 13 | `0x7f53c` / 7 |
| `FieldMapScreen` | `0x782e8` | `0x78158` | `0x8483c` | `0x84180` / 129 | `0x83f7c` / 22 |
| `MapUiController` | `0x78c98` | nil | `0x8a0e0` | `0x89f20` / 30 | `0x89edc` / 3 |
| `FocusedMapUiController` | `0x78e28` | `0x78c98` | `0x8abf4` | `0x8a7b4` / 80 | `0x8a6e4` / 10 |
| `OpenMapUiController` | `0x78e50` | `0x78c98` | `0x8aff4` | `0x8acb0` / 63 | `0x8ac44` / 5 |

The corresponding class-list pointer slots are `0x8d69c` (MapTouchView), `0x8d6fc` (FieldMapScreen), `0x8d7f4` (MapUiController), `0x8d81c` (FocusedMapUiController), and `0x8d820` (OpenMapUiController). The class-list scan decoded valid names for all 139 entries.

### Direct class-reference check

Two direct map-related entries are present in `__objc_classrefs`:

- Slot `0x7b2e4` points to `FieldMapScreen` class `0x782e8`.
- Slot `0x7b3b4` points to `OpenMapUiController` class `0x78e50`.

There is no direct classref slot pointing to `FocusedMapUiController` (`0x78e28`) or `MapTouchView` (`0x77f28`). This is consistent with the previously recovered direct allocation of OpenMapUiController by FieldMapScreen, and with MapTouchView being NIB-owned. It does **not** prove that FocusedMapUiController is dead or impossible to instantiate: the class is registered in the class list and has 80 methods / 10 ivars, while a dynamic lookup or indirect owner would not require a direct classref. Its runtime construction site remains unresolved.

This is a metadata/section-layout audit only. It corrects the class-data pointer decoding rule and independently confirms the class-list/classref distinction; it adds no gameplay implementation and does not change weighted project progress.


## dyld bind audit of external Objective-C class references — 2026-12-08

The raw `__objc_classrefs` words must be interpreted together with the Mach-O dyld bind stream. A zero word in this section is not necessarily a missing class pointer: external Objective-C classes are resolved by dyld when the image is loaded.

### Complete accounting of the class-reference section

- `__objc_classrefs`: VA `0x7b244`, size `0x228`, i.e. **138 32-bit slots**.
- In the on-disk executable, **89 slots contain nonzero in-image pointers**.
- The other **49 slots contain zero** and are each covered by a regular bind action from `LC_DYLD_INFO_ONLY`.
- The regular bind stream begins at file offset `0x91000` and has size `0xb84`.
- The cross-check accounts for all 138 slots: 89 local pointer values + 49 dyld-bound external symbols. There are **no unexplained zero slots** in this section.

The bind opcode stream's segment index 2 is the `__DATA` segment. Its VM address is `0x6d000`; therefore the bind offsets resolve to the class-reference VAs by adding that segment base. This also keeps runtime VAs distinct from file offsets: for example, VA `0x7b27c` corresponds to file offset `0x7a27c` because `__DATA` has a 0x1000 VM/file displacement.

### UIView is a UIKit bind, not an unresolved null

The exact class-reference slot `0x7b27c` has a zero 32-bit word in the file. The dyld regular bind stream contains an action at that same VA for symbol:

`_OBJC_CLASS_$_UIView`

Its library ordinal is **2**. The second `LC_LOAD_DYLIB` command is `/System/Library/Frameworks/UIKit.framework/UIKit`, so the dependency is UIKit. The dynamic loader supplies the external class address when the image is loaded.

The same class-reference bind table also resolves the UIKit classes `UIApplication`, `UIButton`, `UIColor`, `UIFont`, `UIImage`, `UILabel`, `UIImageView`, `UIViewController`, `UIAlertView`, and `UIScreen`; Core Animation classes bind through QuartzCore, and Foundation / CoreFoundation classes bind through their respective dylib ordinals. These are external framework references, distinct from the executable's own Objective-C class objects.

### Local class references remain directly readable

The in-image class references previously used to identify the controller construction path are present as ordinary nonzero words:

- Slot `0x7b2e4` contains class pointer `0x782e8` (`FieldMapScreen`).
- Slot `0x7b3b4` contains class pointer `0x78e50` (`OpenMapUiController`).

No local class pointer or external bind in this complete section resolves to `FocusedMapUiController` (`0x78e28`). This reinforces the earlier finding that the FieldMapScreen constructor has a direct OpenMap class reference while the FocusedMap construction path remains unknown. It still does not establish that FocusedMap is dead: it is registered in `__objc_classlist` and retains its full Objective-C method/ivar metadata; runtime lookup or an indirect owner remains possible.

This closes the raw `UIView` classref question and removes the ambiguity between a pre-bind zero slot and an absent reference. It is a static loader/metadata audit only; no gameplay code or weighted progress has changed.


## NIB outlet → FieldMapScreen controller → MapTouchView setter: complete binding chain — 2026-12-08

The original `FieldMapScreen.nib` was decoded as a NIBArchive using the same record model as the bundled `nibarchive 0.1.0` decoder (50-byte header, varint object/key/value/class records). The archive is 2,675 bytes and decodes to 69 objects, 45 keys, 215 values and 12 class names; all four block boundaries match the header offsets and parsing ends exactly at EOF.

### The NIB wires the screen, not the controller

The relevant object graph is:

- Object #56 is the `IBFilesOwner` proxy.
- Object #65 is the custom `MapTouchView` (`UIClassSwapper`, original class `UIView`).
- Object #7 is the root `UIView`; its `UISubviews` array (object #45) contains #65 and the `stageTimeLabel` UILabel (#54).
- Object #65's own `UISubviews` array (object #13) contains the field image view (#3) and `MapEffectView` (#14).

The NIB runtime connections explicitly include:

| Connection | Source → destination | Result |
|---|---|---|
| #60 | File's Owner → object #65, outlet `touchView` | `FieldMapScreen.touchView = MapTouchView` |
| #53 | object #65 → File's Owner, outlet `mapScreen` | `MapTouchView.mapScreen = FieldMapScreen` |
| #25 | File's Owner → object #3, outlet `fieldView` | `FieldMapScreen.fieldView = UIImageView` |
| #30 | File's Owner → object #14, outlet `effectView` | `FieldMapScreen.effectView = MapEffectView` |
| #17 | File's Owner → object #7, outlet `view` | `FieldMapScreen.view = root UIView` |

The other FieldMapScreen outlets connect its UnitStatusPanel (#66), PilotStatusPanel (#9), StageTitlePanel (#43), FieldInfoController (#36), SystemPanel (#47) and stage-time label (#54). In total the NIB has 14 `UIRuntimeOutletConnection` objects.

Crucially, **there is no NIB connection for `MapTouchView.uiController`**. The archive connects `MapTouchView.mapScreen`, which is the indirection used by the runtime code below.

### Complete outlet-connection inventory for FieldMapScreen.nib

The NIB contains exactly 14 `UIRuntimeOutletConnection` objects. Each record below is resolved through its actual source/destination object references and its `UILabel` NSString value (not inferred from the outlet names):

| Connection object | Source object | Outlet | Destination object |
|---:|---|---|---|
| #4 | `SystemPanel` (#47) | `fieldScreen` | File's Owner (#56) |
| #15 | File's Owner (#56) | `unitStatusPanel` | `UnitStatusPanel` (#66) |
| #17 | File's Owner (#56) | `view` | root `UIView` (#7) |
| #25 | File's Owner (#56) | `fieldView` | `UIImageView` (#3) |
| #27 | `PilotStatusPanel` (#9) | `gameScreen` | File's Owner (#56) |
| #30 | File's Owner (#56) | `effectView` | `MapEffectView` (#14) |
| #40 | File's Owner (#56) | `pilotStatusPanel` | `PilotStatusPanel` (#9) |
| #49 | File's Owner (#56) | `titlePanel` | `StageTitlePanel` (#43) |
| #50 | File's Owner (#56) | `fieldInfoController` | `FieldInfoController` (#36) |
| #53 | `MapTouchView` (#65) | `mapScreen` | File's Owner (#56) |
| #55 | File's Owner (#56) | `stageTimeLabel` | `UILabel` (#54) |
| #57 | `UnitStatusPanel` (#66) | `gameScreen` | File's Owner (#56) |
| #60 | File's Owner (#56) | `touchView` | `MapTouchView` (#65) |
| #64 | File's Owner (#56) | `systemPanel` | `SystemPanel` (#47) |

This resolves both directions of the touch-view connection: File's Owner receives `touchView` (#60), while MapTouchView receives `mapScreen` (#53). The three nested panel/controller back-references are also explicit: SystemPanel.fieldScreen, PilotStatusPanel.gameScreen and UnitStatusPanel.gameScreen all point back to File's Owner.

### `MapTouchView.awakeFromNib` obtains and installs the controller

The original ARMv7 method `MapTouchView.awakeFromNib` starts at Thumb `0x15e98`. After its superclass `awakeFromNib` call, the method executes this sequence:

1. Calls `[self resetTracking]` (selector reference `0x79d5c`).
2. Loads the `MapTouchView.mapScreen` ivar at offset **+36** (the literal at `0x15ef0` resolves to the ivar-offset slot `0x7f6d4`, whose value is `0x24`).
3. Sends `uiController` (selector reference `0x79d54`) to that FieldMapScreen object.
4. Sends `setUiController:` (selector reference `0x79d58`) to the MapTouchView itself, passing the returned controller.

The relevant instructions are `0x15eb2–0x15ed4`: `ldr r0,[r4,r3]` reads the mapScreen ivar; `objc_msgSend` with `uiController` retrieves the controller; the result is then moved to argument register r2 and passed to `[self setUiController:]`.

This is the missing binding step: the NIB establishes the owner reference, and `awakeFromNib` follows that reference to retrieve the already-created controller. There is no need for a `uiController` NIB outlet or a later `FieldMapScreen.viewDidLoad` assignment.

### The getter returns the same controller allocated by FieldMapScreen's initializer

The `FieldMapScreen.uiController` getter is present in the class method list (method-list entry at VA `0x8426c`); its IMP is `0x2eec9`, Thumb body `0x2eec8`. The two-instruction getter loads the ivar-offset pointer from literal VA `0x2eed0`, obtains offset **0xd4 (212)**, and returns `self + 212`.

The previously decoded `FieldMapScreen.initWithNibName:bundle:` (Thumb `0x302b8`) allocates `OpenMapUiController`, calls `initWithMapScreen:`, and stores the result into that exact `FieldMapScreen.uiController` ivar at **+212**. Therefore the values line up end-to-end:

`FieldMapScreen.initWithNibName:` → allocate/store OpenMapUiController at FieldMapScreen +212 → NIB connects MapTouchView.mapScreen to File's Owner → MapTouchView.awakeFromNib sends `uiController` → MapTouchView.setUiController:.

### The setter completes the drag-policy setup

`MapTouchView.setUiController:` (Thumb `0x15e6c`) stores the supplied controller in its own `uiController` ivar at **+40**, sends `wantsRelativeDrag` to it (selector reference `0x79d50`), then stores the returned BOOL in `relativeDrag` at **+60**. This confirms why OpenMap's relative-drag policy is cached before the first touch-move event.

**Conclusion:** the controller binding is now fully explained by an actual serialized NIB outlet plus the original `awakeFromNib` message sequence and the FieldMapScreen getter/ivar writer. This closes the previously open MapTouchView → MapUiController wiring question; it is not an inferred UIKit convention or a guess from class names.


## Touch callback cardinality and cancellation-state facts — 2026-12-08

This checkpoint records the callback-state facts established so far. It distinguishes the count of objects in a UIKit callback's `touches` set from a continuously queried count of all contacts currently down. The current disassembly observations concern the callback parameter's `count`; no use of `UIEvent.allTouches` has been established.

| Callback / branch | Confirmed operation | State effect |
|---|---|---|
| `touchesBegan:withEvent:` (Thumb `0x15e1c`) | Sends `count` to the supplied touches set and stores the result in ivar `numTouches` (+56). | Replaces the saved count with this callback set's count. |
| `touchesBegan:`, count exactly 1 | Sends `anyObject` to the set and calls `startTrackingSingleTouch:`. | Captures the initial point into `touchOrigin` (+44) and `lastPosition` (+64), and sets `inDrag` (+52) to NO. |
| `touchesBegan:`, count other than 1 | Branches around `startTrackingSingleTouch:`. | Does not establish a new single-touch origin and does not execute that method's `inDrag = NO` store. |
| `touchesCancelled:withEvent:` (Thumb `0x15dc8`) | Checks `inDrag == YES` and `numTouches == 1`; only that branch sends zero `dragBy:` followed by `dragEnded`. | Does not itself call `resetTracking` and does not clear `inDrag` or `numTouches`. |
| `touchesEnded:withEvent:` (Thumb `0x15f38`) | Handles active drag completion or an undragged one-touch tap, then calls `resetTracking`. | This is the established terminal path that clears the saved drag/touch tracking state. |

**Correction to the earlier note:** saying that every subsequent `touchesBegan:` resets `inDrag` was too broad. It overwrites `numTouches`, but only a callback with exactly one touch reaches `startTrackingSingleTouch:` and clears `inDrag`. A callback with a different set count does not take that reset path.

### Exact `touchesMoved:` state machine (Thumb `0x16044`)

The disassembly gives two separate paths, selected first by the current `inDrag` byte:

1. **Before drag (`inDrag == NO`, entry `0x1605e–0x16138`):**
   - Calls `[touches count]` and keeps that callback-set cardinality in r6 (`0x16064–0x1607c`).
   - Reads the saved `numTouches` at +56.
   - If the saved value is zero and the current set count is exactly one, it calls `anyObject` and `startTrackingSingleTouch:`, then writes the count into `numTouches` (`0x1607e–0x160a0`).
   - Otherwise it compares the new callback-set count with the saved value and stores it only when the new value is greater (`0x160a2–0x160a8`). Thus this path raises the saved count monotonically; it never lowers it.
   - It then proceeds only if the saved value is exactly one (`0x160aa–0x160ac`). It gets `anyObject`, converts its location, measures displacement from `touchOrigin`, and compares squared distance with the 144.0 threshold. On crossing, it stores the callback count into `inDrag` (which is one on this branch), then sends the initial full displacement through `dragBy:` (`0x16106–0x16126`).

2. **During drag (`inDrag != NO`, entry `0x1613a–0x161a6`):**
   - Does **not** call `[touches count]` and does not update `numTouches`.
   - Reads the previously saved `numTouches` and proceeds only when it is exactly one (`0x1613a–0x16142`).
   - Uses `anyObject`, obtains `locationInView:`, computes the delta from `lastPosition`, and dispatches `dragBy:`.
   - It then checks the cached `relativeDrag` byte; only when that byte is true does it replace `lastPosition` with the current point (`0x161a0–0x161b2`). This confirms the setter-cached relative-drag policy controls the baseline update.

### Important UIKit semantic correction: this is callback-set cardinality, not an all-fingers count

The native method sends `count` to the `touches` argument. UIKit documents that this argument is the set of touches in the relevant phase (began/moved/ended), while `UIEvent.allTouches` is a separate API for all touches associated with the event. Therefore `numTouches` is derived from the current callback's phase-specific set; this code does not establish that it equals the number of fingers currently down.

Consequences that are directly supported by the code:

- During the non-drag path, the stored value is only raised when a callback set has a larger count; a smaller callback set cannot reduce it.
- During an already active drag, the current `touchesMoved:` set cardinality is not consulted at all. The handler gates on the previously saved value.
- `touchesEnded:` and `touchesCancelled:` likewise use the saved value and do not call `count` on their callback set.

The FieldMapScreen NIB confirms that `MapTouchView` is configured to receive multiple touches: object #65 is `UIClassSwapper` with `UIClassName = MapTouchView`, `UIOriginalClassName = UIView`, and the archived `UIMultipleTouchEnabled = true` flag. Therefore the multi-touch callbacks are enabled for this view. A separately delivered one-touch began callback (for example, a second finger beginning after the first) takes the exactly-one path in `touchesBegan:` and calls `startTrackingSingleTouch:`; that overwrites both touch position baselines and clears `inDrag`, even though another touch may still be down. If multiple touches begin in the same callback set, its count is greater than one, so `startTrackingSingleTouch:` is skipped and `inDrag` is not cleared by that path.

Apple UIKit reference: [UIResponder.touchesBegan:withEvent:](https://developer.apple.com/documentation/uikit/uiresponder/touchesbegan:withEvent:) and the related `touchesMoved:withEvent:` callback describe phase-specific touch sets; [UIEvent.allTouches](https://developer.apple.com/documentation/uikit/uievent/alltouches) is a separate way to access all touches associated with an event.




## NIB confirms multi-touch is enabled on MapTouchView — 2026-12-08

The original `FieldMapScreen.nib` contains an explicit property on the `MapTouchView` object:

- NIB object **#65**: `UIClassSwapper`
- `UIClassName` → object #46, NSString `MapTouchView`
- `UIOriginalClassName` → object #42, NSString `UIView`
- `UIMultipleTouchEnabled = true`
- `UIClipsToBounds = true`
- `UIAutoresizeSubviews = true`

The root `UIView` object #7 also has `UIMultipleTouchEnabled = true`, but the decisive flag for this input front-end is on object #65 itself. This is serialized NIB data, not an inference from UIKit defaults.

Combining this setting with the already-decoded callback state machine gives the following concrete behavior:

- When one finger begins, the callback set count is one; `touchesBegan:` calls `startTrackingSingleTouch:` and initializes the gesture.
- When a second finger begins in a separate callback, UIKit supplies that newly-began touch in the phase-specific `touches` set. Its count can again be one; the original method therefore calls `startTrackingSingleTouch:` again, replacing the origin/last-position baseline and clearing `inDrag`. It does not consult `UIEvent.allTouches` to discover that the first finger is still down.
- If multiple fingers begin in one callback set, the count is greater than one; the method stores that cardinality but skips `startTrackingSingleTouch:`, so it does not clear a pre-existing `inDrag` value in this branch.
- During movement, the saved count only rises in the non-drag path; it is not the current active-finger count. Once a drag is active, movement handling does not even call `count`.

This explains why the source must be described as a callback-set-count state machine, not a robust all-active-touches recognizer. The exact interaction visible to the user still depends on UIKit's event grouping and the movement phases delivered after each finger change; no simulator/device trace is claimed here.


## Multi-touch transition matrix and drag interruption consequences — 2026-12-08

With the NIB's `UIMultipleTouchEnabled = true` now confirmed on object #65, the two distinct callback delivery patterns can be followed through the original methods.

### A. Two fingers begin in separate UIKit callbacks

UIKit's `touchesBegan:withEvent:` parameter contains the touches in the began phase for that callback. If the second finger begins later, its callback set can contain just that newly-began touch (count 1), even while the first finger is still down.

The original code then does this:

1. First finger: `touchesBegan` stores 1 and calls `startTrackingSingleTouch:`; initial origin/lastPosition are captured, `inDrag` becomes NO.
2. Second finger: another `touchesBegan` stores 1 again and calls `startTrackingSingleTouch:` again. It overwrites the origin/lastPosition with the second finger's location and writes `inDrag = NO`.
3. If the first finger was already dragging, this second call clears the drag flag without sending `dragEnded` and without calling the controller's terminal drag path.
4. Subsequent one-touch move callbacks still see saved `numTouches == 1`. The handler may start a fresh drag from the most recently stored touch origin; because it uses `anyObject` from the current moved set, the touch whose movement is processed need not be the same touch that established the new origin.

The reset at step 2 is unconditional for a one-touch began callback; there is no guard for an already active drag and no cleanup callback before clearing it.

### B. Two fingers begin in one callback set

If both fingers enter in the same began-phase callback set, its count is 2:

1. `touchesBegan:` stores `numTouches = 2`.
2. It skips `startTrackingSingleTouch:`; no fresh origin is captured and that branch does not clear a pre-existing `inDrag` byte.
3. Before drag has started, `touchesMoved:` raises but never lowers the saved count. Its single-touch processing gate requires saved count == 1, so it remains blocked while the value is 2.
4. `touchesEnded:` does not inspect its own set count; if no drag is active, it still requires saved `numTouches == 1` before dispatching a tap. With the saved value 2 it sends no tap, then calls `resetTracking`.

### C. Multi-touch arrives after a drag has begun

The result depends on the began-callback grouping:

- **Separate one-touch began callback:** follows A. `startTrackingSingleTouch:` clears `inDrag` directly. No `dragBy:`/zero-delta or `dragEnded` is sent for the interrupted drag. On a later one-touch ended callback, the now-false `inDrag` plus saved count 1 takes the tap path, so the released touch may be treated as a cell tap rather than a drag completion.
- **A began callback containing two touches:** stores 2 but leaves `inDrag` unchanged. The active-drag branch of `touchesMoved:` checks saved count and returns when it is not one; it does not call `count` or update the saved value. When `touchesEnded:` arrives while `inDrag` remains true, it uses `anyObject` from the ended set for the final delta and sends `dragEnded`, then resets tracking.

### D. What the code does not do

No method in this touch path asks `UIEvent.allTouches` for the full current touch set, tracks individual `UITouch` identities, or maintains a stable set of active fingers. `numTouches` is overwritten from began-set cardinality and may be raised from moved-set cardinality only before drag starts; it is not decremented on end/cancel. `touchesEnded:` performs the eventual reset, while `touchesCancelled:` does not.

These are static conclusions from the NIB flag, Apple's phase-specific touch callback contract, and the original Thumb branches. They explain the native control flow but are not a claim that every OS/device will coalesce touch events in one particular way; no physical-device trace has been run.


## FieldMapScreen NIB hit-test surface and non-interactive render children — 2026-12-08

The decoded geometry and interaction flags identify the view that owns the map-area touch surface:

| NIB object | Class | Bounds | Center | Touch-related serialized properties |
|---:|---|---|---|---|
| #7 | root `UIView` | 1024 × 768 | (512, 384) | `UIMultipleTouchEnabled = true` |
| #65 | `MapTouchView` (`UIClassSwapper`, original `UIView`) | 1024 × 768 | (512, 384) | `UIMultipleTouchEnabled = true`, `UIClipsToBounds = true`; no serialized `UIUserInteractionDisabled = true` |
| #3 | `UIImageView` field image | 1024 × 768 | (512, 384) | `UIUserInteractionDisabled = true` |
| #14 | `MapEffectView` | 1024 × 768 | (512, 384) | `UIUserInteractionDisabled = true` |
| #54 | `UILabel` stage-time label | 50 × 18 | (386, 9) | `UIUserInteractionDisabled = true` |

The root view and MapTouchView therefore share the full 1024 × 768 map viewport. The map image and effect overlay are full-size children of MapTouchView but are explicitly non-interactive; the stage-time label is also explicitly non-interactive. This separates drawing from input: the display layers do not take touch handling away from the MapTouchView. Both the root and MapTouchView have multi-touch enabled in the archived NIB, with the explicit MapTouchView setting being the important one for its overridden touch methods.

This is direct NIB property/geometry evidence; it does not rely on an assumed view hierarchy or on runtime screenshots.


## Touch responder forwarding boundary — the four overrides handle events without calling UIView super — 2026-12-08

The four `MapTouchView` touch-phase overrides were checked directly in the Thumb disassembly:

| Override | Thumb body | Relevant calls | `objc_msgSendSuper2` in body? |
|---|---:|---|---|
| `touchesCancelled:withEvent:` | `0x15dc8–0x15e00` | Optional `dragBy:`, then `dragEnded` | No |
| `touchesBegan:withEvent:` | `0x15e1c–0x15e5a` | `count`, optional `anyObject`, `startTrackingSingleTouch:` | No |
| `touchesEnded:withEvent:` | `0x15f38–0x16010` | `anyObject`, `locationInView:`, optional cell conversion/validity/tap, `resetTracking` | No |
| `touchesMoved:withEvent:` | `0x16044–0x161c6` | `count` on pre-drag path, position conversion, `dragBy:` | No |

By contrast, `MapTouchView.awakeFromNib` at Thumb `0x15e98` explicitly calls `objc_msgSendSuper2` at `0x15eae` before it resets and wires the controller. The absence of that super-dispatch in the four touch-phase override bodies is directly visible in their complete instruction ranges.

Therefore the native view does not call the UIView implementation to forward these touch-phase callbacks up the responder chain. It handles the phases itself and communicates with the game through its explicitly stored `MapUiController` callbacks. This matches the NIB hit-test layout: MapTouchView is the full-screen touch view, while the field UIImageView, effect view and time label are archived as user-interaction-disabled.

Apple's UIKit reference notes that the default `UIResponder` touch implementations forward unhandled events up the responder chain and recommends calling `super` when an override intends to forward events it does not handle: [UIResponder.touchesBegan:withEvent:](https://developer.apple.com/documentation/uikit/uiresponder/touchesbegan:withEvent:). The original MapTouchView overrides do not make that call.


## Important boundaries / still not claimed

- This analysis reconstructs tap routing, eligibility gates, and target-selection transitions from the original ARMv7 code.
- It does not claim that every OpenMap menu button is implemented in the native desktop client.
- It does not connect OpenMap to the current headless FocusedMap adapters; the two controller families must remain separate until their selectors and state ownership are independently mapped.
- The next useful binary-analysis targets are the remaining OpenMap cancel/tactics/ability callbacks and the exact caller that constructs/selects OpenMap versus FocusedMap controllers. No behavior should be borrowed from FocusedMap solely because selector names match.


## Consequence of a separate second-finger begin during an active OpenMap pan — 2026-12-08

The previous multi-touch matrix identifies the state reset; following its callbacks through the concrete OpenMap controller methods shows two additional consequences. This is a conditional path for a second finger whose `touchesBegan:` arrives as a separate one-touch callback, not a claim about every UIKit event grouping.

1. Before interruption, the active drag has already sent one or more `MapTouchView` `dragBy:` callbacks. The wired controller is `OpenMapUiController`; its `dragBy:` (Thumb `0x48550`) forwards each delta to `FieldMapScreen.moveViewBy:` (Thumb `0x30808`). That method changes `fieldView.center` through `setFieldCenter:`, which propagates the center to the touch view's subviews. The pan therefore takes effect continuously, before drag completion.
2. The second finger's separate began-phase set has count 1. `touchesBegan:` stores 1 and calls `startTrackingSingleTouch:` (Thumb `0x161f8`). That method overwrites `touchOrigin` and `lastPosition`, and unconditionally clears `inDrag`; it does not call the controller.
3. No `OpenMapUiController.dragEnded` callback is issued by that reset. The OpenMap terminal callback (Thumb `0x48518`) is the method that calls `FieldMapScreen.normalizeViewWithMargin:(144,144)` and then `snapToGrid` (Thumb `0x3114c`, 24-point alignment). Because it is skipped, the offsets already applied by `moveViewBy:` remain visible without this drag's boundary correction and 24-point snap. The code does not roll back the partial pan.
4. If the separately-began second finger then ends in its own one-touch ended callback before another drag crosses the threshold, `touchesEnded:` (Thumb `0x15f38`) obtains that ended set's `anyObject`. It sees the now-false `inDrag` and the saved `numTouches == 1`, so it takes the tap branch: convert the release point with `cellOfScreenPosition:`, check `isValidCell:`, then call `uiController.tappedCell:` for a valid map cell. This is a possible unintended cell tap caused by the interrupted drag sequence.
5. The tap is not guaranteed to open a particular panel. `OpenMapUiController.tappedCell:` forwards to the current UI state; in Default, the verified handler resolves the selected Unit and chooses UnitMenu for the active Unit or UnitInfo otherwise. Other states retain their own tap semantics. The exact action therefore depends on the state and the second finger's release cell.

The trigger and outcome are tied to the callback ordering: a one-touch second-finger began callback clears the active drag; a later one-touch ended callback can then enter the non-drag tap path. If multiple fingers are delivered together in the began callback, the stored count is 2 and this particular false-tap path is not established by the same branch. No UITouch identity is tracked to associate the ended object with the original drag finger.

Evidence points: `MapTouchView.touchesBegan:` `0x15e1c–0x15e5a`; `startTrackingSingleTouch:` `0x161f8–0x1623a`; `touchesEnded:` `0x15f38–0x16010`; `OpenMapUiController.dragBy:` `0x48550–0x48564`; `OpenMapUiController.dragEnded` `0x48518–0x4853e`; `FieldMapScreen.moveViewBy:` `0x30808`; `FieldMapScreen.normalizeViewWithMargin:` `0x31478`; `FieldMapScreen.snapToGrid` `0x3114c`.


## Cancellation leaves a stale drag flag that can leak into a later multi-touch sequence — 2026-12-08

The `touchesCancelled:withEvent:` implementation (Thumb `0x15dc8–0x15e00`) reads only the stored `inDrag` and `numTouches` fields. It does not inspect the callback's touches set or event. Its complete active-drag branch is conditional on `inDrag == YES` and `numTouches == 1`; that branch sends `dragBy:` with the zero CGPoint and then `dragEnded`. The method returns without calling `resetTracking`.

The omitted reset matters because `resetTracking` (Thumb `0x15d70–0x15d7e`) is the only method in this path that clears both `inDrag` and `numTouches`. After a single-touch drag is cancelled, the state therefore remains `inDrag = YES, numTouches = 1` even though the controller has already received its terminal callback.

A following one-touch began callback normally repairs this stale state: it overwrites `numTouches = 1` and calls `startTrackingSingleTouch:`, which captures a new origin/lastPosition and clears `inDrag`. A following multi-touch began callback behaves differently:

1. It stores the began-set count (for example 2) in `numTouches`.
2. Because the count is not exactly one, it skips `startTrackingSingleTouch:`; the stale `inDrag = YES` and old `lastPosition` survive.
3. `touchesMoved:` enters its active-drag branch but returns at the saved-count check because `numTouches != 1`; it does not refresh `lastPosition`.
4. `touchesEnded:` chooses its drag branch solely from `inDrag`; that branch does not require `numTouches == 1`. It takes an arbitrary object from the new ended set, compares its location with the previous gesture's `lastPosition`, sends that delta to `dragBy:`, sends `dragEnded` again, and only then calls `resetTracking`.

For the normal OpenMap controller, the final callback sequence means the new multi-touch interaction can be interpreted as a continuation of the cancelled old pan: an unintended delta may be applied using coordinates from two different gesture sequences, followed by another boundary normalization and grid snap. This is a static control-flow consequence, not a claim that UIKit will deliver this exact sequence on every device.

There is a related branch: if cancellation occurs while the saved count is already 2, `touchesCancelled:` does not issue either controller callback and still does not reset state. A subsequent one-touch began callback reinitializes tracking; a multi-touch began callback leaves any previously true `inDrag` untouched. In contrast, a normal ended callback always reaches `resetTracking` at Thumb `0x16000`.

Evidence: `touchesCancelled:` `0x15dc8–0x15e00`; `resetTracking` `0x15d70–0x15d7e`; `startTrackingSingleTouch:` `0x161f8–0x1623a`; active-drag gate and delta path in `touchesMoved:` `0x1613a–0x161b6`; drag-first branch and reset in `touchesEnded:` `0x15f38–0x16010`.


## Exact edge-selection math for normalizeViewWithMargin: and snapToGrid — 2026-12-08

The complete Thumb bodies at `0x31478–0x316dc` and `0x3114c–0x311de` were re-read with the literal pools and Objective-C selector references resolved. This section records the actual rectangle and delta operations, not a generic interpretation of the method names.

### `normalizeViewWithMargin:(mx,my)`: expanded field frame versus touch viewport

The two rectangles are:

- `F = fieldView.frame`, read from the FieldMapScreen `fieldView` ivar (+156) using selector `frame`.
- `T = touchView.bounds`, read from the `touchView` ivar (+152) using selector `bounds`.
- `E = CGRectInset(F, -mx, -my)`. The negative inset expands the **field frame**, not the touch bounds:
  - `E.minX = F.minX - mx`
  - `E.maxX = F.maxX + mx`
  - `E.minY = F.minY - my`
  - `E.maxY = F.maxY + my`
  - `E.width = F.width + 2*mx`, `E.height = F.height + 2*my`.

This resolves the CGRectInset source/target explicitly: the input pointer in `r6` is the `fieldView.frame` result at stack offset `sp+0x0c`; the touch bounds are retained separately at `sp+0x2c`. The output rectangle at `sp+0x1c` is the expanded field frame E.

For each axis independently, the code compares E's min/max edges with T's min/max edges. It does **not** clamp the map center to a fixed numeric interval. It selects a translation by comparing the two intervals and, for partially overlapping / offset intervals, comparing their extents.

Horizontal branch result (the same decision tree is applied vertically using y edges and heights):

| Relative interval position | Extent test | `dx` sent to `moveViewBy:` |
|---|---|---|
| `E.maxX < T.maxX` and `E.minX >= T.minX` (E is inside T) | — | 0 |
| `E.maxX >= T.maxX` and `E.minX <= T.minX` (E covers T) | — | 0 |
| E lies to the left: `E.minX < T.minX` and `E.maxX < T.maxX` | `E.width < T.width` | `T.minX - E.minX` |
| E lies to the left | `E.width >= T.width` | `T.maxX - E.maxX` |
| E lies to the right: `E.minX > T.minX` and `E.maxX > T.maxX` | `E.width < T.width` | `T.maxX - E.maxX` |
| E lies to the right | `E.width >= T.width` | `T.minX - E.minX` |

The edge differences above come from two separate instruction paths:
- `0x3152c–0x31548` loads T.maxX and E.maxX and forms `T.maxX - E.maxX`.
- `0x315a0–0x315b4` loads T.minX and E.minX; the branch rejoins at `0x31540`, where the retained values form `T.minX - E.minX`.

The y-axis repeats the same selection using `E.minY/maxY`, `T.minY/maxY` and `E.height/T.height`:
- `0x31610–0x3162c` forms `T.maxY - E.maxY`.
- `0x31684–0x3169e` forms `T.minY - E.minY`.

When E already contains T or E is already contained by T, that axis receives zero correction. The width/height comparison is only used in the two offset/one-sided cases to choose which pair of edges to align. Once both axis results are ready, the method checks whether either delta is nonzero; only then does it send one `moveViewBy:` call with the CGPoint `(dx,dy)` (Thumb `0x3169a–0x316c8`). Thus a correction on one axis does not force a correction on the other.

For the OpenMap call site, the supplied margin is `(144,144)`. Consequently the rectangle used for the comparisons is the field-view frame expanded by 144 points on each side, while the comparison viewport remains `touchView.bounds`. This is the exact role of the margin; it is not an inset of the viewport.

### `snapToGrid`: actual modulo vector, including its axis asymmetry

`snapToGrid` reads `fieldView.frame` (ivar +156, selector `frame`) and calls `fmodf` twice with the exact floating-point interval **24.0** (literal `0x42400000`). The values are based on the frame's maximum edges, not its center and not the current touch point:

```text
rx = fmodf(frame.maxX + 24.0, 24.0)
ry = fmodf(frame.maxY + 24.0, 24.0)

dx = rx
dy = 24.0 - ry
```

The method then sends `moveViewBy:(dx,dy)` directly (selector reference for `moveViewBy:` at `0x7a850`, call at Thumb `0x311ca`). `moveViewBy:` adds that CGPoint to the current `fieldView.center` and routes the resulting center through `setFieldCenter:`; snapToGrid does not directly assign a new center or call `setFieldCenter:` itself.

This is not a conventional nearest-grid rounding formula. The horizontal component is the signed `fmodf` remainder; the vertical component is its 24-point complement. In particular:
- for `frame.maxX = 100`, `dx = fmodf(124,24) = 4`;
- for `frame.maxY = 100`, `dy = 24 - fmodf(124,24) = 20`;
- when `frame.maxY + 24` is an exact multiple of 24, `dy` is **24**, not zero;
- because this is C `fmodf`, negative dividends retain a negative remainder; the code does not convert it to a nonnegative mathematical modulo.

The asymmetry is present in the actual register flow: the first remainder is saved to a core register and passed as CGPoint.x; the second remainder is subtracted from the 24.0 lane and that result is passed as CGPoint.y. No rounding-to-nearest instruction or symmetric x/y remainder normalization appears in this method. The method name alone should therefore not be used to replace these formulas with a more conventional snap implementation.

### Exact OpenMap drag-end sequence

The original controller order remains:

`OpenMapUiController.dragEnded` → `normalizeViewWithMargin:(144,144)` → conditional `moveViewBy:(dx,dy)` from the rectangle-edge branch → `snapToGrid` → `moveViewBy:(rx,24-ry)` → `fieldView.center + delta` → `setFieldCenter:` propagation to touchView subviews.

The normalization vector and snap vector are independent sequential translations. The second uses the field frame after any normalization correction; it is not calculated from the original pre-normalized frame. No physical-device trace is claimed.


## Wait and Done are two PopUpMenu entries mapped to the same turn-finish callback — 2026-12-08

The original `OpenMapUiController.mapScreenDidLoad` (Thumb body `0x48984`) constructs the UnitMenu as a `PopUpMenu`, using `initWithItems:count:itemSize:direction:target:`. The call supplies **5** items, a **78 × 78** item size (the two float words at VA `0x6c7e8`), direction value **1**, and the OpenMap controller itself as the target. The returned menu is stored in the `unitMenu` ivar (offset +16).

The five static menu-item descriptor pairs are at VA `0x714fc`. Each pair is a constant-string label followed by a constant-string selector name; this is also confirmed by `PopUpMenu.setItems:count:target:` (Thumb body `0x4a4b0`), which iterates the pair array in 8-byte steps, passes the first object through its display/localization path, converts the second string with `NSSelectorFromString`, and installs it as the button target action for control event `0x40`.

| PopUpMenu index | Display key | Action selector |
|---:|---|---|
| 0 | `Command_MassAttack` | `commandAreaAttack:` |
| 1 | `Command_Ability` | `commandUseAbility` |
| 2 | `Command_Wait` | `commandFinishTurn` |
| 3 | `Command_Done` | `commandFinishTurn` |
| 4 | `Command_Cancel` | `commandCancel` |

This establishes that Wait and Done are distinct menu entries/display keys, but they do not have different controller actions: both resolve to exactly the same `commandFinishTurn` selector.

The visibility methods address those same fixed indices:
- `setUseAbilityButtonHidden:` calls `PopUpMenu.setItemAtIndex:hidden:` for index **1**.
- `setWaitButtonHidden:` uses index **2**.
- `setDoneButtonHidden:` uses index **3**.
- `setAreaAttackButtonHidden:` uses index **0**.

The ordinary pre-movement menu shows Wait, hides Done, and shows Use Ability. The post-move menu hides Wait and Use Ability, shows Done, and hides Area Attack. Thus the label switches from Wait to Done after movement, while both buttons still end the user turn through the same callback. The Cancel entry is index 4 in this five-item PopUpMenu descriptor array.

### Exact turn-finish callback chain

`OpenMapUiController.commandFinishTurn` (Thumb body `0x47ca4`) performs the following sequence:

1. Obtain `SoundManager.soundManager` and play sound **0x16**.
2. Send `endUserTurn` to the controller's `mapScreen` ivar.
3. Send `signalTurnFinished` to the controller's `gameStage` ivar.

The screen-side `FieldMapScreen.endUserTurn` (Thumb body `0x2f108`) pauses user interaction, hides FieldInfo, hides UnitInfo, then sends `endUserTurn` to its `uiController`. The OpenMap override `OpenMapUiController.endUserTurn` (Thumb body `0x486e0`) obtains `[OpenMapUiState stateNoControl]` and changes the controller into that state. It does not itself call `GameStage.endUserTurn`.

The separate `GameStage.signalTurnFinished` (Thumb body `0x1ccbc`) waits **0.1 seconds** through `_DLWaitTime`, then sends `signal` to its `turnFinishedCondition` ivar (GameStage ivar offset **152**, symbol `_OBJC_IVAR_$_GameStage.turnFinishedCondition`). This is the scheduler-facing finish signal issued by the same Wait/Done button callback.

Therefore the original Wait and Done actions are identical in sound, UI teardown/state transition and GameStage completion signal. The distinction is menu presentation: Wait is exposed before movement; Done replaces it after movement. This conclusion comes from the static descriptor pair table and the original Thumb call paths; no live iOS button trace is claimed.


## The standalone Cancel control is the Heal-target replacement for Tactics — 2026-12-08

The original `OpenMapUiController.mapScreenDidLoad` (Thumb `0x48984–0x48ac6`) creates **two separate UIButton instances in code** after creating the five-entry UnitMenu. Neither button is a `FieldMapScreen.nib` outlet, and neither is one of the five PopUpMenu item views.

### Construction and placement

The method obtains `[mapScreen view]` and retains it as the parent view for the new controls. It then:

1. Calls `+[UIButton(Darkland) buttonWithImageNamed:]` for the Cancel control, stores it with `setCancelButton:`, and calls `addTarget:action:forControlEvents:` with the OpenMap controller as target, selector `commandCancel`, and event mask **0x40**.
2. Sends `setHidden:YES` to that button.
3. Sends `setCenter:` using the CGPoint constant at VA `0x6c7f0`: **(42.0, 726.0)**.
4. Adds the Cancel UIButton as a subview of `mapScreen.view`.
5. Repeats the construction for the Tactics UIButton, stores it with `setTacticsButton:`, assigns target/action `self / commandTactics` with the same event mask **0x40**, hides it initially, sets the **same center (42.0, 726.0)**, and adds it to the same parent view.

The two standalone controls therefore occupy the same screen position and are intended as alternate controls, not simultaneous toolbar buttons. Their creation and initial-hidden state are explicit in the method body; the shared point is loaded once into registers and reused for the second button.

The helpers are direct visibility wrappers:
- `hideTacticsButton` (Thumb `0x48740`) → `tacticsButton.setHidden:YES`.
- `showTacticsButton` (Thumb `0x48760`) → `tacticsButton.setHidden:NO`.
- `hideCancelButton` (Thumb `0x48780`) → `cancelButton.setHidden:YES`.
- `showCancelButton` (Thumb `0x487a0`) → `cancelButton.setHidden:NO`.

The button actions share the already documented Cancel dispatcher: both the standalone UIButton and PopUpMenu item 4 target `commandCancel`. That callback plays sound **0x1b** and forwards `cancelActionWithController:self` to the current OpenMap state. Thus two different visual controls converge on the same state-dependent cancellation method.

### Which mode uses which Cancel control

The original OpenMap controller has exactly one direct call site for `showCancelButton`: `setHealTargetMode` at Thumb `0x47f1c`, call at `0x47f72`. The call-site scan also finds separate references in FocusedMapUiController, but no other OpenMap method shows this standalone control.

`setHealTargetMode` performs this sequence:
1. Hide Tactics.
2. Hide UnitMenu.
3. Hide the normal action area.
4. Hide the current focus marker.
5. Highlight the active Unit's Heal targets.
6. Show the standalone Cancel UIButton.

This is the PP11 / SelectHealTarget mode. Its state-specific Cancel callback reaches `cancelHealTargetMode` (Thumb `0x47eb8`), which clears the repair-area overlay, hides the standalone Cancel button, restores focus to the active Unit and changes to UnitMenu. UnitMenu's `beginWithController:` then restores the selected Unit action area and calls `showBasicUnitMenu`; that basic menu shows Tactics again. The same-position Tactics/Cancel controls therefore switch roles during entry to and exit from Heal-target selection.

MassAttack and ArchThunder use a different presentation:
- Their state entry calls `setMassAttackAimMode` or `setArchThunderAimMode`.
- Both methods hide Tactics and call `showAreaAttackMenu`; neither calls `showCancelButton`.
- They do not hide UnitMenu. `showAreaAttackMenu` hides the Ability, Wait and Done entries, selects the Area Attack entry, and leaves PopUpMenu index **4** (Cancel) untouched.
- Their Cancel route is therefore the **PopUpMenu Cancel item**, not the standalone screen UIButton. `cancelMassAttackAimMode` clears the MassAttack area; `cancelArchThunderAimMode` clears both MassAttack and normal Attack areas. Each hides UnitMenu and changes back to UnitMenu state.

The contrast is explicit in the original code: Heal-target entry hides UnitMenu and shows the separate Cancel UIButton; MassAttack/ArchThunder keep the UnitMenu available and rely on its fifth Cancel entry. The shared action selector does not imply the same visual control or the same mode teardown.

### Relevant Thumb evidence

- `mapScreenDidLoad`: `0x48984–0x48ac6` (button allocation, setters, targets, initial hidden flags, shared center and parent view).
- Visibility wrappers: `hideTacticsButton` `0x48740`; `showTacticsButton` `0x48760`; `hideCancelButton` `0x48780`; `showCancelButton` `0x487a0`.
- Heal mode: `setHealTargetMode` `0x47f1c–0x47f78`; `cancelHealTargetMode` `0x47eb8–0x47efc`.
- Area modes: `setMassAttackAimMode` `0x48c3c–0x48cde`; `setArchThunderAimMode` `0x48d94–0x48e76`; `showAreaAttackMenu` `0x47dd0–0x47e04`.
- Area-mode cancellation: `cancelMassAttackAimMode` `0x47d00–0x47d42`; `cancelArchThunderAimMode` `0x47d60–0x47dae`.


## 2026-12-08 — AttackSetup Cancel traced through BattleSetupController

The ordinary attack setup uses the `OpenBattleSetupController` subclass of
`BattleSetupController`. The FieldMapScreen construction path retains this
controller in its `battleSetup` ivar; this is separate from the
`OpenMapUiController` Cancel controls described above.

### Programmatic Cancel-button wiring

`OpenBattleSetupController.prepareViews` (Thumb IMP `0x4b375`, body
`0x4b374`) creates the controller's Cancel UIButton programmatically.
The returned button is stored in the inherited
`BattleSetupController.cancelButton` ivar at offset **+8**. In the same
method, Thumb instructions `0x4b73c–0x4b744` send
`addTarget:action:forControlEvents:` to that button, with the controller as
target, selector `commandCancel`, and control-event mask **0x40**
(`UIControlEventTouchUpInside`). This is not a NIB action connection and it
is not the UnitMenu's fifth PopUpMenu item or the standalone OpenMap Cancel
UIButton.

### Cancel callback and teardown order

`BattleSetupController.commandCancel` (Thumb IMP `0x50fd1`, body
`0x50fd0–0x5103c`) performs the following native sequence:

1. Resolve `enemyUnit.pilot` and call `cancelTempActPPs`.
2. Resolve `allyUnit.pilot` and call `cancelTempActPPs`.
3. Play SoundManager sound **0x1b**.
4. Send `finishBattleSetup` to the current setup controller.
5. Schedule `FieldMapScreen.cancelAttack` with
   `performSelector:withObject:afterDelay:`, nil object and delay
   **0.2 seconds**.

`Pilot.cancelTempActPPs` (Thumb `0xbd95`, body `0xbd94–0xbdb8`) sends
`cancelTempActPP:` for indices **0 through 14**. The Cancel path therefore
clears the temporary battle-ability selections on both participants before
the panel is torn down; this is not the ordinary committed
`Pilot.activatePP:` path.

The active FieldMapScreen controller is `OpenBattleSetupController`, whose
override `finishBattleSetup` (Thumb `0x4a6ad`, body
`0x4a6ac–0x4a6c8`) calls `hideViews` and then
`fieldScreen.hideAiming`. This is the synchronous visual teardown; the
map-controller state rollback is deliberately deferred.

### Return to the previous OpenMap state

`FieldMapScreen.cancelAttack` (Thumb `0x2f5ed`, body
`0x2f5ec–0x2f5fa`) forwards to
`FieldMapScreen.uiController.cancelAttack`. The OpenMap implementation
(`0x48598`) sends `cancelActionWithController:` to its current
`uiState`. In `OpenMapUiStateAttackSetup`, that state callback calls
`OpenMapUiController.cancelAttackSetupMode` (Thumb `0x47fa5`, body
`0x47fa4–0x47fb6`), which restores the controller's saved `lastState`.

That saved state is written by `tryAttackOnCell:` immediately before the
controller enters `AttackSetup` (store at Thumb `0x4831a`). Consequently,
Cancel returns to the exact state from which attack setup was opened (for
example, UnitMenu or UnitMoved), rather than unconditionally returning to
Default.

### Boundary: Cancel is not attack confirmation

This callback chain does not create or resolve a Battle, consume the chosen
weapon, invoke `GameStage.maybeDoBattle`, or signal the turn-finished
condition. It rolls back the pending BattleSetup UI and temporary PP choices,
then returns to the previous map interaction state. The separate
`commandEngage` → `engageBattle` path remains the engagement/confirmation
route.

Evidence is from the retained original ARMv7 Mach-O
(SHA-256 `495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148`).
This is static binary analysis; no live UIKit interaction or new runtime
adapter is claimed.


## 2026-12-08 — AttackSetup re-entry rebuilds weapon selection

The FieldMapScreen.showAttackPanel: path calls beginWithStage:attacker: on the OpenBattleSetupController retained by the FieldMapScreen. The subclass implementation (Thumb 0x4a758–0x4a7b4) calls the superclass implementation first and then presentViews; tutorial presentation is a later conditional step.

### Base begin sequence

BattleSetupController.beginWithStage:attacker: (Thumb 0x513cc–0x51657) starts by replacing the controller's gameStage (+28) and attackerType (+32) inputs with the new arguments. It then hides the FieldMapScreen's active-Unit info, Unit info and Field info, calls prepareViews and selectWeapons, sets the Cancel and Evade buttons' selected state to NO, and calls showOtherButtons.

The method next reads the current GameStage active Unit and its isAllyUnit result, then refreshes the controller's ally/enemy Unit references, status panels, weapon-list contents and battle-status presentation from the current attack participants. It does not simply redisplay the previously populated panel.

### Weapon choice and availability are recomputed

BattleSetupController.selectWeapons (Thumb 0x51658–0x5186a) first zeroes all **seven** entries of the weaponUsable byte array. It then branches on attackerType. For ordinary player attack setup (attackerType == 0), it obtains the current GameStage.activeUnit and opponentUnit, reads the current didMove state, asks the attacking Unit for its default weaponForAttackAgainst:hasMoved:isCounter:usability: choice, and applies that through setActiveWeapon:. It separately asks the opponent Unit for its counter-weapon choice and applies it through setOpponentWeapon:. The remaining selector path regenerates the weapon-usability flags with getWeaponsUsable:forAttackAgainst:hasMoved:isCounter: and updates the panel's status.

The two weapon indices are controller ivars allyWeapon (+44) and enemyWeapon (+48); the seven-byte availability buffer is the weaponUsable pointer at +52. The previous indices are not the source of truth for the next panel opening: the new begin path re-resolves the participants and re-runs weapon selection and availability calculation.

### Consequence for Cancel → choose another target → AttackSetup

Cancel's delayed return to the saved OpenMap state does not itself need to zero the weapon list. Once the player selects an attack target again and the screen opens AttackSetup, the begin path reinitializes the participant/status presentation and recomputes both weapon choices and all seven usability entries from the new current state. Therefore the previous target's selected weapon/availability presentation is not carried forward as a trusted setup.

Evidence: retained ARMv7 Mach-O, SHA-256 495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148; class ivars and IMPs are cross-checked against the Objective-C metadata dump. This is static binary analysis, not a runtime UI test.


## 2026-12-08 — AttackSetup cancel timer precedes panel unload by 0.1 seconds

The Cancel path has two distinct asynchronous completion points. They are not a
single close operation:

1. BattleSetupController.commandCancel (Thumb 0x50fd0–0x51044) schedules
   FieldMapScreen.cancelAttack using performSelector:withObject:afterDelay:.
   Its 64-bit ARMv7 CGFloat argument is assembled from words 0x3fc99999 and
   0x9999999a, i.e. **0.2 seconds**.
2. OpenBattleSetupController.finishBattleSetup (Thumb 0x4a6ac–0x4a6ca) calls
   hideViews and FieldMapScreen.hideAiming. hideViews starts a UIKit animation
   and passes the 64-bit CGFloat 0x3fd3333333333333 to
   setAnimationDuration:, i.e. **0.3 seconds**. It registers
   hideAnimationDisStop:finished:context: as the animation completion
   selector and commits the animation.
3. At the 0.2-second callback, FieldMapScreen.cancelAttack forwards to
   OpenMapUiController.cancelAttack; the AttackSetup state restores its
   saved lastState.
4. At the hide-animation completion, OpenBattleSetupController.hideAnimationDisStop:finished:context:
   stops the two panel animations, sends viewDidDisappear: to the relevant
   panel views, then invokes [super finishBattleSetup].
5. BattleSetupController.finishBattleSetup calls unloadViews,
   FieldMapScreen.showActiveUnitInfo and FieldMapScreen.updateBasicInfoPanels.
   OpenBattleSetupController.unloadViews removes/releases the four button
   objects and detaches the panel views, clearing the associated retained
   references.

Therefore the state rollback callback is scheduled **0.1 seconds before**
the visual hide animation's completion/unload callback. The ordinary completed
cycle does clean up the old panel before a later fully completed panel setup:
beginWithStage:attacker: calls prepareViews, and the old Cancel teardown
eventually reaches unloadViews. The source establishes this ordering and
the two timer values; it does **not** by itself establish whether UIKit/map
input can be accepted during the final 0.1-second interval, nor whether a
rapid second target tap can race the old animation. No live-device interaction
test is claimed.

Evidence is from the retained ARMv7 Mach-O
(SHA-256 495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148).
Thumb ranges: commandCancel 0x50fd0–0x51044;
OpenBattleSetupController.finishBattleSetup 0x4a6ac–0x4a6ca;
hideViews 0x4ab1c–0x4aeb8 (duration / animation completion setup
0x4acf8–0x4ad30, commit 0x4aea4);
hideAnimationDisStop:finished:context: 0x4a6d8–0x4a724;
base finishBattleSetup 0x51294–0x512bc;
OpenBattleSetupController.unloadViews 0x4a7d8–0x4ab1c.


## 2026-12-08 — changing the AttackSetup target recomputes the player's selected weapon

The player can manually choose a weapon through BattleSetupController.selectWeapon:
(Thumb 0x50d10–0x50dc2). For attackerType **0**, once the sender maps to a
weapon slot and the corresponding weaponUsable byte is true, the callback
writes that slot to GameStage.activeWeapon through setActiveWeapon:. Other
attacker types use the GameStage.setOpponentWeapon: branch. An unusable slot
returns without changing the selection.

When the player taps another eligible enemy cell while still in AttackSetup,
the target path calls FieldMapScreen.changeOpponentUnit:, which stores the
new GameStage.opponentUnit and sends changeOpponentUnit: to BattleSetupController.
The controller method (Thumb 0x512fc–0x51398) calls selectWeapons immediately
after storing the new opponent.

For attackerType 0, selectWeapons (Thumb 0x51658–0x5186a) clears all seven
weaponUsable bytes, resolves the current active Unit and new opponent, reads
the current didMove flag, calls the Unit-level
weaponForAttackAgainst:hasMoved:isCounter:usability: selector and writes its
returned candidate back through GameStage.setActiveWeapon:. The selector
(Thumb 0x29468–0x295d0) starts with no candidate (-1), scans the Unit's
weapon entries and evaluates distance, isWeaponAvailable:distance:moved:isCounter:,
energy consumption and accuracy/range conditions while building the optional
usability output. It does not read GameStage.activeWeapon as the candidate
seed. A previous manual weapon choice is therefore not carried as an input
to the new-target selection calculation; the newly calculated choice can
coincidentally be the same slot.

The target-change method then independently recalculates the opponent's
counter-weapon choice against the active Unit, writes GameStage.opponentWeapon,
updates the Enemy status panel's Unit/weapon and calls updateBattleStatus.
Thus changing the target refreshes both sides' weapon setup; it is not merely
a label or aiming-line update.

This is static original-binary evidence, not a claim about a rendered tap test.
Thumb ranges: BattleSetupController.selectWeapon: 0x50d10–0x50dc2;
changeOpponentUnit: 0x512fc–0x51398; selectWeapons 0x51658–0x5186a;
Unit.weaponForAttackAgainst:hasMoved:isCounter:usability: 0x29468–0x295d0.


## 2026-12-08 — AttackSetup Cancel restores UI state but leaves GameStage attack fields intact

The cancellation chain does not clear the pending attack's GameStage fields.
The exact callbacks are:

- BattleSetupController.commandCancel clears temporary PP selections for
  both participant Pilots, plays sound 0x1b and starts the panel close.
- OpenMapUiStateAttackSetup.cancelActionWithController: forwards to
  OpenMapUiController.cancelAttackSetupMode.
- OpenMapUiController.cancelAttackSetupMode (Thumb 0x47fa4–0x47fb6) reads
  the saved lastState and calls changeToUiState:. Its body contains no
  GameStage lookup or setter.
- OpenMapUiController.cancelAttack (Thumb 0x48598–0x485ac) only forwards
  cancelActionWithController: to the current UI state.
- The panel-close completion reaches BattleSetupController.finishBattleSetup,
  which calls unloadViews, FieldMapScreen.showActiveUnitInfo and
  FieldMapScreen.updateBasicInfoPanels. OpenBattleSetupController.unloadViews
  removes/releases presentation objects; it does not clear GameStage combat
  fields.

Consequently, Cancel rolls back the temporary PP selections and restores the
saved OpenMap UI state, but it does not write nil/-1 into
GameStage.opponentUnit, GameStage.activeWeapon or GameStage.opponentWeapon.
Those values remain the last attack-setup values until another path overwrites
them. The next ordinary attack target tap does overwrite opponentUnit in
OpenMapUiController.tryAttackOnCell: immediately before entering AttackSetup;
the subsequent beginWithStage:attacker: / selectWeapons path then recomputes
both weapon indices.

This establishes retained field values, not a gameplay defect: whether a
non-attack action can observe or use the stale opponent/weapon values before
the next attack setup is a separate call-site audit and is not inferred here.

Thumb evidence: commandCancel 0x50fd0–0x51044; state Cancel
0x492b0–0x492be; cancelAttackSetupMode 0x47fa4–0x47fb6;
OpenMapUiController.cancelAttack 0x48598–0x485ac;
tryAttackOnCell 0x482b4–0x4832e (opponent write at 0x482fc);
base finishBattleSetup 0x51294–0x512bc.


## 2026-12-08 — audit of retained GameStage attack fields after AttackSetup Cancel

The earlier Cancel trace established that AttackSetup cancellation leaves the
last GameStage opponent/weapon values in memory. This section follows the
normal consumers to establish when those values are read and when a later
branch replaces them. The GameStage ivar offsets were cross-checked against
the Objective-C ivar metadata; the correct offsets are:

| GameStage ivar | Instance offset |
|---|---:|
| activeUnit | +112 |
| activeWeapon | +116 |
| opponentUnit | +120 |
| opponentWeapon | +124 |
| didAttack | +145 |

### Ordinary finish-turn path does not consume the stale activeWeapon

GameStage.finishTurn (Thumb 0x1da60–0x1dbb0) first checks didAttack at +145
(0x1da74). When the byte is zero, it branches directly to 0x1daae and skips
the code at 0x1da78–0x1daac that loads activeUnit / activeWeapon and asks
activeUnit isAreaWeapon:. AttackSetup Cancel does not set didAttack; neither
commandCancel nor cancelAttackSetupMode commits an attack. Therefore the
ordinary Cancel → return to UnitMenu/UnitMoved → Wait/Done route does not
consume the retained activeWeapon through the didAttack branch of finishTurn.

This conclusion concerns the ordinary player finish-turn route, not every
possible scripted/event action.

### AreaAttack writes its own activeWeapon before the weapon gate

GameStage.areaAttack (Thumb 0x17a80–0x17bae) resolves the current activeUnit
and calls areaWeaponIndex. It writes that return value to GameStage.activeWeapon
(+116) at 0x17ade before testing whether the index is negative and before
calling the area-attack producer. The stale ordinary-attack weapon index is
therefore not the value used by this area-attack entry path.

### The non-player scheduler initializes its own battle inputs

GameStage.runNonPlayerTurn (Thumb 0x1dc20–0x1df9e) begins by reading the
active Unit's Pilot / turn state and then explicitly stores nil into
GameStage.opponentUnit (+120) at 0x1dc46. It evaluates the AI action and
weapon/ability choices using current Unit data. In the attack branch it writes
the newly selected weapon to GameStage.activeWeapon (+116) at 0x1de20 or
0x1deca, depending on the selected sub-path; it later writes the selected
opponent Unit to opponentUnit (+120) at 0x1df50 and writes -1 to
opponentWeapon (+124) at 0x1df5a. The method then calls maybeDoBattle at
0x1df92. The method's selector sequence includes AI path/attack selection,
AI temporary PP handling, focus/movement setup and moveAsMovePattern: before
the maybeDoBattle handoff.

Thus the normal NPC scheduler does not use a retained player AttackSetup
opponent as its next target: it clears the old target at entry and produces
its own current action/target fields before the battle gate.

### maybeDoBattle and enterBattle are downstream consumers

GameStage.maybeDoBattle (Thumb 0x18190–0x181dc) calls FieldMapScreen.endUserTurn,
then tests opponentUnit (+120). If it is non-nil, it sets didAttack = NO,
removes sys_battledisagreed and dispatches processProvoking on a background
worker. If nil, it calls signalTurnFinished.

GameStage.processProvoking (Thumb 0x16728–0x1679c) reads activeUnit and
opponentUnit to collect the provoking event pair and flushes scene events
before its main-thread continuation. GameStage.enterBattle
(Thumb 0x18070–0x18148) then passes the current activeUnit (+112),
activeWeapon (+116), opponentUnit (+120) and opponentWeapon (+124) into
Battle.initWithUnit:weapon:againstUnit:counterWeapon: before showBattleScene.

The player Confirm/Engage route is the path that deliberately carries a
selected AttackSetup through maybeDoBattle and on to enterBattle. A normal
Cancel does not call commandEngage or maybeDoBattle; the next player target
selection overwrites opponentUnit and reruns selectWeapons. The ordinary
finish-turn route gates activeWeapon on didAttack, and the next NPC turn
initializes its own target/weapon fields.

### Scope and remaining limitation

The evidence supports a narrow conclusion: retained GameStage values after
Cancel are real, but the normal follow-up routes audited above either gate
their use on the committed didAttack flag or rewrite the relevant fields
before the next action. This does not prove that no script, event-attack or
unusual external callback can inspect those values; all possible game-script
consumers have not been exhaustively audited. This is static analysis of the
retained ARMv7 Mach-O, not a live-device test.

Thumb ranges: finishTurn 0x1da60–0x1dbb0; areaAttack
0x17a80–0x17bae; runNonPlayerTurn 0x1dc20–0x1df9e;
maybeDoBattle 0x18190–0x181dc; processProvoking
0x16728–0x1679c; enterBattle 0x18070–0x18148.


### Turn-entry reset confirms the didAttack gate for the ordinary Cancel path

The zero value used by the ordinary finishTurn branch is not merely an
assumption about initial allocation. GameStage.playATurn (Thumb
0x17dec–0x17ec0) explicitly stores zero into the three consecutive action
flags at the start of the player-turn setup:

- didMove (+144), store at 0x17e4e;
- didAttack (+145), store at 0x17e54;
- didRepair (+146), store at 0x17e5a.

The next normal action can set its respective flag, but the AttackSetup Cancel
callbacks contain no didAttack setter and do not call the attack-confirmation
path. Therefore, for a player turn that has entered through playATurn and
then cancels an unconfirmed AttackSetup, didAttack remains NO; the
finishTurn branch at 0x1da74 is consequently skipped as described above.

This closes the ordinary player-turn case with a directly observed turn-entry
reset, without broadening the result to unusual scripted/event callbacks.


## 2026-12-08 — BattleSetup Evade and Defend sentinel modes traced

The ordinary BattleSetup panel has separate Evade and Defend commands; they
are not aliases for Cancel or Engage.

- BattleSetupController.commandEvade (Thumb 0x50e04–0x50e84) plays sound
  0x16, clears the Defend button selection, selects Evade, writes **-2** to
  allyStatus.setWeapon: and enemyStatus.setOpponentWeapon:, calls
  allyStatus.cancelAllBattleAbilities, then calls updateBattleStatus.
- BattleSetupController.commandDefend (Thumb 0x50eb8–0x50f38) plays sound
  0x16, clears the Evade selection, selects Defend, writes **-3** to
  allyStatus.setWeapon: and enemyStatus.setOpponentWeapon:, calls
  allyStatus.cancelAllBattleAbilities, then calls updateBattleStatus.

The special values are recognized explicitly by BattleUnitStatusPanel.setWeapon:
(Thumb 0x4c2e4–0x4c498). Its early branches distinguish -2, -1 and -3 from
ordinary nonnegative weapon indices, selecting a special display label path;
the method then stores the supplied value in the panel's own weapon ivar.
These are panel sentinel values, not real weapon-list indices.

BattleUnitStatusPanel.cancelAllBattleAbilities (Thumb 0x4bba0–0x4bbda)
calls cancelBattleAbility: for indices 0, 1, 2, 3 and 4. Each
cancelBattleAbility: (Thumb 0x4bbe0–0x4bbfe) resolves the panel Unit's Pilot
and sends cancelTempActPP: for that index. Thus Evade/Defend clear the
five battle-ability selections shown by that panel; this is narrower than
Pilot.cancelTempActPPs, which the separate whole-panel Cancel callback uses
for all indices 0–14 on both combatants.

BattleSetupController.updateBattleStatus (Thumb 0x511b8–0x51264) reads
allyStatus.weapon and enemyStatus.weapon, stores those values in its own
allyWeapon (+44) and enemyWeapon (+48) ivars, refreshes both status displays,
and refreshes the weapon list. BattleSetupController.updateAiPsychic
(Thumb 0x510c8–0x51178) later passes those cached values into
Unit.aiUsePsychicsOnCounterAgainstUnit:opponentWeapon:withWeapon: for
the attackerType==0 path. That Unit method (Thumb 0x27864–0x278bc)
always evaluates Veto and Elude/Fortify; it only calls Aim and Strengthen
when the supplied withWeapon value is nonnegative. A -2/-3 sentinel therefore
takes the negative-weapon branch for the own-weapon-dependent Aim/Strengthen
step.

Important boundary: commandEvade and commandDefend do not themselves call
GameStage.setActiveWeapon: or GameStage.setOpponentWeapon:. The local
controller weapon caches are demonstrably updated from the two status panels,
but this trace has not yet established how (or whether) the -2/-3 mode values
are transferred into the GameStage fields consumed by Battle initialization.
Do not treat the panel sentinel values as proven Battle constructor arguments
until that handoff is found. The transfer/commit path remains open.

Evidence is from the retained ARMv7 Mach-O,
SHA-256 495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148.


## 2026-12-08 — Evade / Defend sentinels are not written to GameStage weapon fields

Completed a cross-reference audit from the BattleSetup panel callbacks to
the fields consumed by Battle construction.

The -2 / -3 sentinels set by commandEvade / commandDefend are stored in the
two BattleUnitStatusPanel objects. updateBattleStatus copies those panel
values into BattleSetupController.allyWeapon (+44) and .enemyWeapon (+48).
The only downstream use of these two controller caches found in the traced
ordinary player setup is updateAiPsychic, which passes them to
Unit.aiUsePsychicsOnCounterAgainstUnit:opponentWeapon:withWeapon:. In that
Unit method (Thumb 0x27864–0x278bc), Veto and Elude/Fortify are considered
before the sign check; Aim and Strengthen are called only when withWeapon
is nonnegative. Thus the panel sentinel values are definitely inputs to
pre-battle temporary-PP selection.

They are not copied into GameStage.activeWeapon (+116) or
GameStage.opponentWeapon (+124) by the Evade/Defend handlers. A binary-wide
Objective-C call-site scan found no setActiveWeapon: or setOpponentWeapon:
send from commandEvade, commandDefend, updateBattleStatus,
updateAiPsychic, commandEngage or engageBattle. The direct GameStage ivar
write scan found only these non-setter writers:
- GameStage.areaAttack writes a fresh activeUnit.areaWeaponIndex to
  activeWeapon.
- GameStage.runNonPlayerTurn writes its own newly selected activeWeapon and
  writes opponentWeapon = -1.
The synthesized GameStage setters are the other field writers. The
BattleSetupController normal weapon-selection path calls the setters
during selectWeapons / selectWeapon / changeOpponentUnit; the Evade and
Defend handlers do not.

The ordinary handoff is also explicit: commandEngage calls updateAiPsychic
and schedules engageBattle; engageBattle only calls finishBattleSetup and
schedules GameStage.maybeDoBattle. GameStage.enterBattle later constructs
Battle with the current GameStage activeUnit, activeWeapon, opponentUnit and
opponentWeapon. The two panel sentinel values are therefore **not proven
to be the weapon arguments passed to Battle.initWithUnit:weapon:againstUnit:counterWeapon:**.
In the audited ordinary route, the Battle constructor receives the current
GameStage weapon fields instead.

This does not by itself prove a defect: Evade/Defend may be intended to
affect the pre-battle psychic-ability selection while retaining the ordinary
weapon arguments, or another semantic effect may exist elsewhere. The exact
combat meaning of the two panel modes is still open; do not model them as
Battle weapon indices without further evidence.

Evidence: full Objective-C selector-call scan of the retained Mach-O;
direct GameStage activeWeapon/opponentWeapon ivar-write scan; method ranges
commandEvade 0x50e04–0x50e84, commandDefend 0x50eb8–0x50f38,
updateBattleStatus 0x511b8–0x51264, updateAiPsychic 0x510c8–0x51178,
commandEngage 0x50f6c–0x50fb4, engageBattle 0x5107c–0x510ac,
GameStage.enterBattle 0x18070–0x18148. Binary SHA-256:
495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148.


## 2026-12-08 — Evade / Defend sentinel presentation and forecast behavior

The panel sentinel values have a separate, directly visible effect on the
BattleUnitStatusPanel display.

BattleUnitStatusPanel.updateDisplayWithEnemyUnit:enemyWeapon: (Thumb
0x4b8dc–0x4b90c) calls updateWillCost, showExpecatationAgainst:weapon: and
updateBattleAbilityButtons, in that order. This happens for both the ally and
enemy status panels when BattleSetupController.updateBattleStatus refreshes
them.

showExpecatationAgainst:weapon: (Thumb 0x4c14c–0x4c290) reads the panel's own
weapon value. A nonnegative index follows the normal expectation path:
builds the attack forecast, obtains damageModificationAgainst:, applies the
target's elemental adjustment, updates accuracy/damage and shows the
expectation animation. A negative value branches directly to
updateAccuracy:damageAdjust: with accuracy **-1** and damage adjustment **0**,
then stops the expectation animation and hides it. Thus the -2 Evade / -3
Defend sentinels deliberately suppress the ordinary weapon hit/damage
forecast; they are not interpreted as weapon-table indexes.

damageModificationAgainst: (Thumb 0x4ba7c–0x4bace) is part of the positive
weapon forecast. It obtains both Pilots and compares effectivePP indices 2
and 3 from attacker and defender, returning the scaled adjustment used by
the forecast. This method is not the committed Battle damage producer.

updateBattleAbilityButtons (Thumb 0x4b920–0x4ba32) iterates the five
battle-ability buttons. It checks the owning Pilot's ppLevel, the panel
Unit's canUseComabatAbility: result and activePPLevel, then updates each
button's selected/enabled/image state; abilities with no learned PP level are
hidden. Since Evade/Defend first call cancelAllBattleAbilities (indices 0–4)
and then updateBattleStatus, the five buttons are redrawn from the cleared
temporary-PP state.

The status refresh therefore has three distinct effects: refresh Will cost,
remove the normal attack expectation/accuracy display for sentinel weapon
values, and redraw the five temporary battle-ability buttons. These remain
BattleSetup presentation effects and do not establish that -2/-3 become
Battle constructor weapon arguments.

Thumb ranges: updateDisplayWithEnemyUnit:enemyWeapon: 0x4b8dc–0x4b90c;
updateBattleAbilityButtons 0x4b920–0x4ba32;
damageModificationAgainst: 0x4ba7c–0x4bace;
showExpecatationAgainst:weapon: 0x4c14c–0x4c290.


## 2026-12-08 — negative BattleSetup sentinels take Unit.weaponInfo fallback path

A further link was confirmed in the pre-battle AI calculation. 
Unit.aiUseEludeAndFortifyAgainstUnit:opponentWeapon: receives the current
opponent weapon value (including the BattleSetup panel's -2 / -3 sentinels)
and calls calculationWithWeapon:againstUnit: on the opposing Unit while
evaluating the temporary Elude / Fortify choices.

Unit.calculationWithWeapon:againstUnit: delegates to
Unit.weaponInfo:againstUnit:. The latter method (Thumb
0x10ee4–0x110ea) checks the weapon index at 0x10eee. Any negative index
branches directly to 0x110ba before the positive-index bounds check or
weapon-table address calculation. The negative branch copies a fixed
fallback WeaponInfo structure into the result and returns. Thus -2 and -3
are not treated as ordinary weapon indices in this pre-battle calculation;
they enter the same fallback path as other negative values.

This confirms a real data-flow use for the Evade/Defend sentinels beyond
panel display: they are passed to the counter-psychic evaluator, and the
weapon-info lookup recognizes them as negative/no-table-index inputs. The
fallback structure's individual fields and the resulting exact
Elude/Fortify decision are not yet decoded; do not describe this as
zero expected damage or as a committed Battle effect until those fields
and downstream comparisons are fully traced.

Relevant calls: Unit.aiUseEludeAndFortifyAgainstUnit:opponentWeapon:
0x280e4–0x28440; Unit.calculationWithWeapon:againstUnit:
0x28960–0x28982; Unit.weaponInfo:againstUnit: 0x10ee4–0x110ea.
Original Mach-O SHA-256:
495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148.


## 2026-12-08 — exact Elude / Fortify comparison sequence with BattleSetup weapon values

The complete temporary-PP simulation order in
Unit.aiUseEludeAndFortifyAgainstUnit:opponentWeapon: (Thumb
0x280e4–0x28440) is now traced:

1. It checks the active Unit Pilot's learned PP levels for **1 (Elude)** and
   **3 (Fortify)**. If neither is learned, the method returns without
   simulation.
2. It asks the opponent Unit to calculate its incoming attack against the
   active Unit using the supplied opponentWeapon value:
   calculationWithWeapon:againstUnit:.
3. It temporarily enables the active Pilot's PP1 via tempActPP:1, calculates
   the same incoming attack again, then cancels that temporary flag using
   cancelTempActPP:1.
4. It temporarily enables PP3 via tempActPP:3, repeats the same calculation,
   then cancels that flag using cancelTempActPP:3.
5. It compares values from the three returned calculation records and applies
   additional Pilot/Unit conditions before leaving the chosen temporary
   battle-ability flag(s) active for the later battle-setup handoff.

Pilot.tempActPP: (Thumb 0xcd10–0xcd52) checks canUsePP: before setting the
temporary PP flag; it is not Pilot.activatePP: and does not immediately
commit the normal PP activation/Will-cost path. Pilot.cancelTempActPP:
clears that temporary flag. The subsequent
BattleSetupController.updateAiPsychic / BattleSetupController.commandEngage
sequence checks battlePPActive and then follows the delayed engage path.

The BattleSetup Evade/Defend sentinels therefore reach the *opponent attack
calculation* used to choose the active Unit's temporary Elude/Fortify
response. Unit.weaponInfo:againstUnit: detects their negative indices and
uses its fixed fallback WeaponInfo record rather than a normal weapon-table
entry. The three calculations still run through the same decision method;
the exact meaning of every fallback-record field and all final branch
outcomes are not decoded here. No claim is made that Evade/Defend are
themselves selected temporary PP indices or that they become Battle weapon
arguments.

Thumb call sequence inside aiUseEludeAndFortify:
- baseline calculation: 0x28124–0x28132;
- temporary Elude: 0x2813c–0x2816a;
- temporary Fortify: 0x28172–0x28198;
- final comparisons/selection: 0x2819c–0x28440.
Pilot.tempActPP: and cancelTempActPP: are confirmed at 0xcd10 and
0xb7c0 respectively.


## 2026-12-08 — negative BattleSetup mode splits the counter-psychic call chain

BattleSetupController.updateAiPsychic passes the cached status-panel values
to Unit.aiUsePsychicsOnCounterAgainstUnit:opponentWeapon:withWeapon: in this
order: enemyWeapon is the opponentWeapon argument; allyWeapon is withWeapon.
The two Evade/Defend panel modes set both panel values to the same negative
sentinel (-2 or -3), so both arguments are negative in this branch.

The Unit method's exact call order (Thumb 0x27864–0x278bc) is:

1. aiUseVetoAgainstUnit: with the opponent Unit only. Its signature has no
   weapon parameter; it cannot directly branch on the -2/-3 sentinel.
2. aiUseEludeAndFortifyAgainstUnit:opponentWeapon: with the opponent Unit
   and the negative enemyWeapon sentinel. This is the three-pass incoming
   attack comparison documented immediately above; its weaponInfo lookup
   enters the negative-index fallback record.
3. It tests withWeapon (the ally's selected weapon cache) at Thumb 0x2788e.
   If the value is negative, it returns here and does not call either
   aiUseAimAgainstUnit:withWeapon:isFirst: or
   aiUseStrengthenAgainstUnit:withWeapon:.

Therefore Evade/Defend have a precise pre-battle PP-selection consequence:
Veto remains eligible through its Unit-only path; Elude/Fortify remains
eligible but evaluates the incoming opponent attack through fallback
weapon info; Aim and Strengthen are skipped because the own-weapon sentinel
is negative. This is distinct from the separate status-panel forecast
suppression and does not turn the sentinels into Battle constructor weapon
arguments.

The method signatures and exact branch are directly visible in the original
ARMv7 code. Thumb ranges: BattleSetupController.updateAiPsychic
0x510c8–0x51178; Unit.aiUsePsychicsOnCounterAgainstUnit:opponentWeapon:withWeapon:
0x27864–0x278bc; Unit.aiUseVetoAgainstUnit: 0x28ad0–0x28c0c;
Unit.aiUseEludeAndFortifyAgainstUnit:opponentWeapon: 0x280e4–0x28440;
Unit.aiUseAimAgainstUnit:withWeapon:isFirst: 0x2864c–0x28824;
Unit.aiUseStrengthenAgainstUnit:withWeapon: 0x28478–0x28620.


## 2026-12-08 — Battle.finishBattle settles temporary PP use and Will cost

The selected temporary battle-ability path has a confirmed post-Battle
consumer. Battle.finishBattle (Thumb 0x279e4–0x27c7c) calls the following for
both the attack Unit's Pilot and the defender Unit's Pilot:

1. battlePPUsed (call sites 0x27c36 and 0x27c48);
2. consumeTempActPPsCost (call sites 0x27c5e and 0x27c70).

Pilot.battlePPUsed (Thumb 0xbc7c–0xbc8c) delegates to
clearPPFlags:count: with count **9**, clearing the separate used-PP flag
collection for the battle-completion handoff.

Pilot.consumeTempActPPsCost (Thumb 0xbd10–0xbd7e) iterates indices **0–14**.
For each index it checks the temporary-selection byte; if that byte is zero,
the slot is skipped. It then checks a second per-index flag; if that byte is
nonzero, the slot is skipped. Otherwise it obtains AbilityManager.abilityCost:
for that index and calls Pilot.accumulateWillPowerChange: with the negated
cost. The loop then continues to the next index. It does not call
Pilot.activatePP: and therefore is not the committed normal PP activation
callback.

This proves that temporary battle-ability selections can incur their PP
Will cost in the Battle.finishBattle cleanup path for both combatants. The
cost operation is separate from the pre-battle tempActPP: simulations:
those are used to choose the flags, while consumeTempActPPsCost is the
later Will-cost settlement. Whether a particular temporary flag is charged
depends on the two per-index byte tests described above.

Pilot.activateTempActPPs (Thumb 0xbdc0–0xbdf6) is a separate method that
iterates temporary slots 0–14 and sends setEffect: for each active slot.
A full executable-wide selector-call scan did not identify a direct static
call site for activateTempActPPs. It is therefore not attributed to
Battle.finishBattle or to Battle.showBattleScene in this note; its actual
invocation path, if any, remains unresolved. Do not equate this method with
the confirmed post-battle Will-cost path.

Evidence: Battle.finishBattle 0x279e4–0x27c7c; Pilot.battlePPUsed
0xbc7c–0xbc8c; Pilot.consumeTempActPPsCost 0xbd10–0xbd7e;
Pilot.activateTempActPPs 0xbdc0–0xbdf6. Original ARMv7 Mach-O SHA-256:
495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148.


## 2026-12-08 — temporary PP flags are read directly by battle calculations

The temporary PP selection is not merely a BattleSetup display marker. The
Pilot stores it in two per-index byte arrays, and the active-level getter
combines those flags with the learned PP level.

Pilot.tempActPP: (Thumb 0xcd10–0xcd52):
- rejects PP index **7** and **11** on this temporary path;
- calls canUsePP: for other indices and returns without setting flags if
  the Pilot cannot use that PP;
- when allowed, writes byte **1** to both per-index arrays.

Pilot.cancelTempActPP: (Thumb 0xb7c0–0xb7da) clears both bytes for that index.
Pilot.activePPLevel: (Thumb 0xb7a0–0xb7b4) loads the learned PP-level byte
and the temporary-active byte for the same index, multiplies them and
returns the product. A learned PP with no active temporary flag therefore
contributes zero through this getter; a learned PP with the temporary flag
set contributes its learned level.

This getter is consumed by actual Unit/Pilot calculations, not only by the
BattleSetup buttons:
- Unit.weaponInfo:againstUnit: calls activePPLevel: for its PP-dependent
  weapon modifiers (Thumb call sites 0x11064, 0x11076 and 0x1108e).
- Pilot.effectivePP:againstPilot: calls activePPLevel: for both Pilots'
  relevant PP levels (0xcc1a, 0xcc26, 0xcc3c and 0xcc48).
- Unit(Battle).calculationWithWeapon:againstUnit:counterWeapon: calls
  effectivePP:againstPilot: for PP indices **2** and **3** on the
  participant Pilots (0x28e8c, 0x28e9e, 0x28f72 and 0x28f82).

Consequently, a temporary PP left selected after the AI comparison or
manually selected in BattleSetup is visible to the native battle-stat and
weapon-calculation routines through activePPLevel. The separate
Pilot.activateTempActPPs method (which calls Unit.setEffect:) has no direct
static selector call site identified; this is not needed to explain the
calculation path above. Its additional invocation/rendering role remains
unresolved.

This closes the functional link between BattleSetup's temporary flags and
battle calculation: tempActPP: sets them, activePPLevel: exposes learned
level × active flag, the battle calculation consumes effectivePP, and
Battle.finishBattle later invokes consumeTempActPPsCost for both Pilots as
documented in the preceding section. PP7/PP11 exceptions in tempActPP:
also explain why those two PP indices use dedicated activation/target
callbacks rather than this generic temporary battle-ability path.

Evidence from the retained ARMv7 Mach-O (SHA-256
495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148).


## 2026-12-08 — correction: counter-psychic Unit and weapon argument direction

A register/ivar re-check corrects the argument ownership in the preceding
Evade/Defend note. BattleSetupController.updateAiPsychic (Thumb
0x510c8–0x51178) uses these verified inherited ivars:

- attackerType: +32; method returns 0.0 without doing the counter pass if it
  is not zero.
- allyUnit: +36.
- enemyUnit: +40.
- allyWeapon: +44.
- enemyWeapon: +48.

For attackerType 0 the exact call is:

enemyUnit.pilot.cancelTempActPPs;
enemyUnit.aiUsePsychicsOnCounterAgainstUnit(
    allyUnit, allyWeapon, enemyWeapon
);

The receiver is **enemyUnit**, argument 1 is **allyUnit**, argument 2
(opponentWeapon) is **allyWeapon**, and argument 3 (withWeapon) is
**enemyWeapon**. The Pilot whose temporary flags are cleared and then tested
with battlePPActive / notifyBattleAbilityUsed is the **enemyUnit Pilot**,
not the allyUnit Pilot. The method therefore clears stale enemy AI selections,
recalculates the enemy's counter abilities against the player's current
attack, then checks whether the enemy Pilot has a temporary ability active.
If so it refreshes the panel, notifies that enemy Pilot and returns a 1.0-second
delay for engageBattle; otherwise it returns zero delay.

This leaves manually selected temporary PP flags on the player-controlled
allyUnit Pilot intact. This is consistent with the panel's manual toggle path
below. The earlier paragraph that assigned enemyWeapon to the
opponentWeapon parameter and allyWeapon to withWeapon is superseded by this
correction.

## 2026-12-08 — manual BattleSetup combat-ability buttons traced

BattleUnitStatusPanel.setUnit: (Thumb 0x4c4f8–0x4c61c) stores the Unit in
the panel, obtains that Unit's Pilot and reads Pilot.isPlayerControlled.
That Boolean is stored in the panel's isPlayerControlled ivar (+184). The
five combat-ability buttons therefore accept manual input only when their
panel Unit belongs to a player-controlled Pilot; the enemy AI status panel
does not accept manual user toggles when its Pilot is not player-controlled.

Both BattleUnitStatusPanel.baButtonPressed: (Thumb 0x4bc0c–0x4bc9a) and
toggleCombatAbility: (Thumb 0x4badc–0x4bb6a) implement the same toggle path:

1. Return immediately when panel isPlayerControlled is false.
2. Resolve the incoming button in battleAbilityButtons with indexOfObject:.
   NSNotFound (-1) is rejected; the resulting array index is used as the PP
   index (0–4).
3. Resolve panel Unit.pilot and read activePPLevel: for that index.
4. If active, play sound **0x28** and call cancelTempActPP:.
5. If not active, play sound **0x27** and call tempActPP:.
6. Call setupController.updateBattleStatus to refresh both sides' displayed
   forecast and ability-button states.

The active state is thus a Pilot temporary PP flag, not a local UIButton-only
selection. The array index itself is the PP index passed into activePPLevel:,
cancelTempActPP: and tempActPP:.

### Availability gate vs actual temporary activation

BattleUnitStatusPanel.updateBattleAbilityButtons (Thumb
0x4b920–0x4ba32) enables each of the five buttons using
Pilot.canUseComabatAbility:. It separately sets the button selected state
from activePPLevel: and hides the button when the learned ppLevel is zero.

Pilot.canUseComabatAbility: (Thumb 0xbf88–0xbfb4) returns true only when
WillPower is **greater than 49** and the learned PP level is positive. It
does not call ppDisabled:.

The actual add operation is Pilot.tempActPP: (Thumb 0xcd10–0xcd52), which
calls Pilot.canUsePP:. That fuller gate (Thumb 0xbf00–0xbf3e) requires:
WillPower > 49, learned ppLevel > 0, and ppDisabled: == false. Therefore
the visual enabled gate and the mutation gate are not identical: a button
may pass canUseComabatAbility: but tempActPP: can still leave the flags
unchanged when canUsePP: rejects that PP. No claim is made that this
necessarily occurs for the five standard combat abilities in normal play;
the binary simply contains the extra disabled-state check on the mutation
path.

### Manual player PP and enemy AI PP remain separate

For the ordinary player attack setup (attackerType 0), updateAiPsychic clears
temporary PP selections on enemyUnit.pilot, then asks enemyUnit to choose
its counter-psychics against allyUnit. It does not clear the manually toggled
temporary PP flags on allyUnit.pilot. The manual player choices therefore
remain available to the forecast / battle calculations while the enemy AI
chooses its own response. The later Battle.finishBattle path separately
settles temporary PP use and Will cost for both Pilots (previous section).

The corrected argument direction also fixes the sentinel interpretation:
Evade / Defend set both local status-panel weapon caches negative. In the
counter pass, the enemy AI receives allyWeapon (-2/-3) as the incoming
opponentWeapon argument, so Elude/Fortify evaluates that negative fallback
record; it receives enemyWeapon (-2/-3) as withWeapon, so Aim/Strengthen are
skipped by the withWeapon < 0 gate. Veto remains its Unit-only branch.

Thumb ranges: BattleSetupController.updateAiPsychic 0x510c8–0x51178;
BattleUnitStatusPanel.setUnit: 0x4c4f8–0x4c61c;
toggleCombatAbility: 0x4badc–0x4bb6a; baButtonPressed:
0x4bc0c–0x4bc9a; updateBattleAbilityButtons 0x4b920–0x4ba32;
Pilot.canUseComabatAbility: 0xbf88–0xbfb4; Pilot.canUsePP:
0xbf00–0xbf3e; Pilot.tempActPP: 0xcd10–0xcd52.


## 2026-12-08 — five BattleUnitStatus buttons mapped to PP indices and NIB action

The original BattleUnitStatusL.nib and BattleUnitStatusR.nib both contain
the five ability-button outlets and the NIB event action
toggleCombatAbility:. The NIB action name is distinct from the separate
baButtonPressed: method present in the Mach-O; the latter has a duplicate
toggle implementation but is not the event action string in these two NIBs.

BattleUnitStatusPanel.viewDidLoad builds the battleAbilityButtons NSArray
with initWithObjects: in this exact order, reconstructed from the arguments
loaded from the five IBOutlet ivars:

| Array index / Pilot PP index | UIButton outlet | Ability |
|---:|---|---|
| 0 | baAimButton | Aim (PP0) |
| 1 | baEludeButton | Elude (PP1) |
| 2 | baStrengthenButton | Strengthen (PP2) |
| 3 | baFortifyButton | Fortify (PP3) |
| 4 | baCounterAbilityButton | Counter Ability / Veto (PP4) |

The order is not guessed from visual placement: viewDidLoad passes those five
outlet objects in that order to initWithObjects:, and toggleCombatAbility:
uses indexOfObject: on that exact array before sending the resulting index
to Pilot.activePPLevel:, cancelTempActPP: or tempActPP:.

The five buttons therefore map directly and consecutively to PP0–PP4.
PP7 and PP11 are not represented in this array and remain outside the
temporary battle-ability toggle path.

NIB cross-check: BattleUnitStatusL.nib and BattleUnitStatusR.nib both expose
baAimButton, baEludeButton, baStrengthenButton, baFortifyButton and
baCounterAbilityButton; both contain UIRuntimeEventConnection and the
toggleCombatAbility: action string. Thumb evidence for array creation:
viewDidLoad 0x4bf34–0x4c05c; NIB action string is present in both original
status-panel NIB archives.


## 2026-12-08 — manual attacker PP selections survive AttackSetup target changes

The target-change callback does not clear the player-controlled attacker's
temporary PP selections.

BattleSetupController.changeOpponentUnit: (Thumb 0x512fc–0x51398) performs
this sequence:

1. Store the new Unit in the controller's enemyUnit ivar (+40).
2. Call selectWeapons to clear/recompute weapon availability and the current
   selected weapon values against the new opponent.
3. Resolve the current GameStage.opponentUnit and recompute the new enemy's
   counter weapon against the GameStage.activeUnit.
4. Store the resulting enemyWeapon in the controller.
5. Call enemyStatus.setUnit: with the newly selected opponent.
6. Call enemyStatus.setWeapon: with the recalculated counter-weapon.
7. Call updateBattleStatus.

The method does not call cancelTempActPPs or cancelTempActPP: for
allyUnit.pilot. selectWeapons also contains no temporary-PP cancellation.
The allyStatus continues to refer to the attacking Unit/Pilot, and
updateBattleStatus refreshes the selected/enabled presentation from
activePPLevel: rather than clearing those flags.

Therefore a player manually selected PP0–PP4 on the attacker panel remains
selected when the target is changed while AttackSetup stays open. The
enemyStatus panel is rebound to the new target Pilot, with its own ability
buttons and status recalculated. This is separate from the next
commandEngage/updateAiPsychic call, which clears temporary AI selections on
the current enemy Pilot and runs a fresh counter-ability decision against
the then-current target/weapon data.

This is a static callback-path result, not a live interaction test.
Thumb ranges: changeOpponentUnit: 0x512fc–0x51398;
selectWeapons 0x51658–0x5186a; updateBattleStatus 0x511b8–0x51264.


## 2026-12-08 — Evade / Defend target-change path splits panel and GameStage weapon state

A target change after selecting Evade (-2) or Defend (-3) produces two
different weapon representations.

### Panel-side state

commandEvade / commandDefend write the sentinel to both status panels.
changeOpponentUnit: then:
1. Calls selectWeapons.
2. Recalculates and writes a real opponent counter-weapon to GameStage.
3. Rebinds only enemyStatus to the new enemy Unit.
4. Calls enemyStatus.setWeapon: with the new counter-weapon.
5. Calls updateBattleStatus.

It does **not** call allyStatus.setWeapon:, does not clear the Evade/Defend
button selections, and does not call cancelAllBattleAbilities on the ally
during this target-change callback. updateBattleStatus reads allyStatus.weapon
and enemyStatus.weapon back into the controller's local allyWeapon/enemyWeapon
caches. Therefore allyStatus retains -2/-3 and the controller's allyWeapon
cache remains that sentinel, while enemyStatus now contains the new target's
real counter-weapon and enemyWeapon is refreshed to that real value.

### GameStage / Battle-side state

The selectWeapons call at the start of changeOpponentUnit: recalculates both
ordinary weapon choices for the new target and sends setActiveWeapon: and
setOpponentWeapon: to the GameStage object. These are GameStage's synthesized
setters (Thumb 0x16440 and 0x16410), not BattleSetupController-local setters.
The subsequent changeOpponentUnit: code sends an additional setOpponentWeapon:
for the new target's counter weapon. It does not write -2/-3 into either
GameStage weapon field.

On the later Engage path, updateAiPsychic uses the controller's cached
allyWeapon/enemyWeapon values (read back from the status panels). But
GameStage.enterBattle passes the GameStage activeWeapon/opponentWeapon fields
to Battle.initWithUnit:weapon:againstUnit:counterWeapon:. finishBattleSetup,
engageBattle and maybeDoBattle contain no intervening write that transfers
the status-panel sentinel into GameStage.

Thus, when a target is changed while Evade/Defend remains selected:
- AI counter-psychic preparation sees the retained ally-side sentinel
  (-2/-3) as its incoming opponentWeapon value, and the newly recalculated
  real enemyWeapon as its own withWeapon value.
- The later Battle constructor receives the ordinary weapon indices held by
  GameStage, not the -2/-3 panel sentinels.
- The status-panel Evade/Defend visual selection is not explicitly cleared
  by changeOpponentUnit:.

This proves a split between the pre-battle AI/panel cache and the committed
Battle weapon arguments in this specific target-change path. It does not by
itself establish whether the game designers intended Evade/Defend to survive
a target change as a panel-only/AI-planning mode, or whether the split is a
gameplay inconsistency. No native implementation change is proposed.

Evidence: commandEvade 0x50e04–0x50e84; commandDefend
0x50eb8–0x50f38; selectWeapons 0x51658–0x5186a (GameStage
setActiveWeapon: at 0x516f8 and setOpponentWeapon: at 0x5177c/0x517c6);
changeOpponentUnit: 0x512fc–0x51398 (counter setter at 0x51354,
enemyStatus rebind at 0x5136e/0x51382); updateBattleStatus
0x511b8–0x51264; updateAiPsychic 0x510c8–0x51178;
GameStage setters setOpponentWeapon: 0x16410 and setActiveWeapon:
0x16440; GameStage.enterBattle 0x18070–0x18148.


## 2026-12-08 — direct Evade / Defend selection also leaves Battle weapon fields unchanged

The panel/GameStage split also exists when Evade or Defend is chosen and the
target is not subsequently changed; it is not caused by changeOpponentUnit:.

commandEvade and commandDefend send -2/-3 to
allyStatus.setWeapon: and enemyStatus.setOpponentWeapon: respectively.
BattleUnitStatusPanel.setWeapon: (Thumb 0x4c2e4–0x4c488) stores the
integer in the status panel's own weapon ivar and updates the weapon label /
layout. Its call sequence contains no GameStage setter or callback to the
setup controller.

updateBattleStatus then reads the two panel weapon getters into the
BattleSetupController-local allyWeapon/enemyWeapon caches. These are the
values used by updateAiPsychic and by the status-panel expectation display.
The Evade/Defend command handlers themselves contain no
GameStage.setActiveWeapon: or GameStage.setOpponentWeapon: calls.

The previously selected ordinary weapon indices remain in GameStage from
selectWeapons / selectWeapon. commandEngage only calls updateAiPsychic and
schedules engageBattle. engageBattle calls finishBattleSetup and schedules
GameStage.maybeDoBattle; the base finishBattleSetup only unloads views and
restores the FieldMap information panels. GameStage.enterBattle then passes
GameStage.activeWeapon and GameStage.opponentWeapon into
Battle.initWithUnit:weapon:againstUnit:counterWeapon:.

Therefore the verified Evade/Defend behavior at this point is:
- panel weapon values become -2/-3 and the ordinary expectation display is
  hidden;
- the status-panel values feed the controller-local AI counter-psychic
  decision (negative incoming / own weapon branches);
- the GameStage weapon fields retain the ordinary selected indices, and
  those ordinary indices are the values passed to Battle initialization;
- Evade/Defend do not directly replace the Battle constructor's weapon
  arguments in the traced command → engage → enterBattle route.

This is a stronger statement than the previous "not yet proven to be Battle
arguments" caveat: the direct handoff is now traced and shows ordinary
GameStage indices. It remains a description of original code, not a claim
that Evade/Defend are necessarily defective; their full intended tactical
semantics are still not established.

Thumb ranges: commandEvade 0x50e04–0x50e84; commandDefend
0x50eb8–0x50f38; BattleUnitStatusPanel.setWeapon: 0x4c2e4–0x4c488;
updateBattleStatus 0x511b8–0x51264; updateAiPsychic
0x510c8–0x51178; commandEngage 0x50f6c–0x50fb4; engageBattle
0x5107c–0x510ac; base finishBattleSetup 0x51294–0x512bc;
GameStage.enterBattle 0x18070–0x18148.


## 2026-12-08 — Evade / Defend sentinels enter the opposing panel's counterWeapon forecast

The two negative values have different meanings depending on which parameter
receives them. The player panel forecast and the AI temporary-PP heuristic
must not be conflated.

### Status-panel forecast: -2 / -3 are the counterWeapon argument

BattleUnitStatusPanel.showExpecatationAgainst:weapon: (Thumb
0x4c14c–0x4c290) first reads its own weaponIndex (+192). If that own weapon
index is negative, it calls updateAccuracy:damageAdjust: with accuracy -1 and
damage adjustment 0, stops the expectation animation and hides the forecast.

If its own weapon index is nonnegative, the method calls the Unit
calculationWithWeapon:againstUnit:counterWeapon: implementation. The call at
0x4c178 passes the panel Unit's own weaponIndex as the attack weapon, the
other Unit as target, and the method's supplied opposing-weapon argument as
counterWeapon. updateDisplayWithEnemyUnit:enemyWeapon: is the caller that
supplies that opposing-weapon argument. Thus, when an opposing status panel
supplies Evade (-2) or Defend (-3), the current panel's forecast receives
that exact sentinel as the calculation's counterWeapon parameter.

The calculation routine (Thumb 0x28cf8–0x29078) has separate branches:
- counterWeapon **-3**: double the calculated accuracy before final clamp;
  halve damage and criticalDamage (integer half).
- counterWeapon **-2**: halve calculated accuracy; scale damage and
  criticalDamage by 5/4, using the native integer rounding sequence
  (5 × value + 3) / 4 for nonnegative values.
- Both branches clamp final accuracy to **5–95**.

This confirms a real difference in the two opposing-panel forecast modes:
the negative counterWeapon values do not fall through as ordinary weapon
indices in the damage/accuracy forecast. The panel whose own weaponIndex is
negative separately suppresses its own ordinary attack forecast as described
in the prior sentinel-presentation section.

### AI counter-psychic heuristic: -2 / -3 arrive as a negative weapon index

For attackerType 0, BattleSetupController.updateAiPsychic first clears
temporary PP selections on the enemy Unit's Pilot and calls
aiUsePsychicsOnCounterAgainstUnit:opponentWeapon:withWeapon: on the enemy
Unit, targeting the ally Unit. The arguments are the allyStatus weapon cache
as opponentWeapon and the enemyStatus weapon cache as withWeapon.

That aggregate selector calls Veto, then Elude/Fortify with the supplied
opponentWeapon, and calls Aim/Strengthen only when withWeapon is
nonnegative. Consequently, with an Evade/Defend sentinel still present in
the local caches, the enemy AI receives the ally-side -2/-3 as its
opponentWeapon input and the enemy-side negative sentinel as withWeapon;
the negative withWeapon test skips Aim and Strengthen.

Elude/Fortify calls Unit.calculationWithWeapon:againstUnit: on the enemy Unit
using the opposing weapon index. That two-argument wrapper
(Thumb 0x28960–0x28982) explicitly supplies counterWeapon = -1 to the
three-argument calculation method. Unit.weaponInfo:againstUnit: branches
for any negative weapon index to one common fallback record (Thumb
0x10eee–0x110ea, negative branch at 0x10ef6 / fallback copy at
0x110ba–0x110e0). Therefore -2 and -3 are indistinguishable inside this
Elude/Fortify forecast: both become the same fallback weapon record, and
the calculator sees counterWeapon = -1 rather than either sentinel.

### Keep the three paths distinct

1. The opposing status panel forecast passes -2/-3 as counterWeapon and
   applies the distinct accuracy/damage modifiers.
2. The AI Elude/Fortify heuristic passes -2/-3 as the weapon index; the
   negative weaponInfo fallback treats them identically, and its wrapper
   supplies counterWeapon = -1.
3. The committed Battle constructor path continues to use GameStage weapon
   fields. The separate target-change audit documents that local panel
   sentinels can remain cached while selectWeapons rewrites ordinary indices
   into GameStage. No claim is made here that the forecast sentinel is
   committed as a Battle constructor weapon argument.

Evidence from the retained ARMv7 Mach-O (SHA-256
495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148).
Thumb ranges: BattleUnitStatusPanel.showExpecatationAgainst:weapon:
0x4c14c–0x4c290; updateDisplayWithEnemyUnit:enemyWeapon:
0x4b8dc–0x4b90c; Unit.weaponInfo:againstUnit: 0x10ee4–0x110ea;
Unit.calculationWithWeapon:againstUnit: 0x28960–0x28982;
Unit(Battle).calculationWithWeapon:againstUnit:counterWeapon:
0x28cf8–0x29078; aiUsePsychicsOnCounterAgainstUnit:opponentWeapon:withWeapon:
0x27864–0x278bc; aiUseEludeAndFortifyAgainstUnit:opponentWeapon:
0x280e4–0x28440.


## 2026-12-08 — Battle.showBattleScene consumes Battle.counterWeapon in the main attack calculation

The Battle object has its own stored combat inputs, separate from the
BattleSetupController's allyWeapon/enemyWeapon caches and separate from the
GameStage ivars:

| Battle ivar | Offset |
|---|---:|
| attackUnit | +4 |
| attackWeapon | +8 |
| opponentUnit | +12 |
| counterWeapon | +16 |
| attackResult | +20 |
| counterResult | +68 |
| isEvent | +116 |

Battle.initWithUnit:weapon:againstUnit:counterWeapon: (Thumb
0x277cc–0x27814) stores the four supplied combat inputs in those ivars.
The getter methods attackUnit, attackWeapon, opponentUnit and counterWeapon
read those same offsets; attackResult and counterResult return their
respective 48-byte result structures.

Battle.showBattleScene (Thumb 0x28988–0x28aa2) builds the primary attack
calculation from the Battle object's stored fields. The first calculation
uses attackUnit as receiver, attackWeapon as the weapon argument,
opponentUnit as target and Battle.counterWeapon as the counterWeapon
argument; its returned calculation struct is copied into Battle.attackResult.
This is the actual Battle path into
Unit(Battle).calculationWithWeapon:againstUnit:counterWeapon:, not merely
the status-panel forecast.

After producing the primary attack result, showBattleScene checks isEvent
and the stored counterWeapon. For the ordinary non-event path it only builds
the opponent's separate counterattack result when counterWeapon is
nonnegative. A negative value (-1, -2 or -3) does not enter that separate
counterattack branch. Thus, conditional on a -2/-3 value actually reaching
Battle.initWithUnit:weapon:againstUnit:counterWeapon:, the primary attack
calculation applies the distinct sentinel formula (-2: half accuracy and
5/4 damage/critical damage; -3: double accuracy and half damage/critical
damage), and the opponent counterattack is skipped.

This completes the consumer side of the mode semantics. It does not yet
prove that pressing the BattleSetup Evade/Defend buttons commits the local
sentinel to the Battle object's counterWeapon input. The already traced
command handlers update BattleSetup status-panel/controller state; the
GameStage.enterBattle handoff constructs Battle from the current GameStage
activeWeapon/opponentWeapon fields. The separate setter/direct-ivar audit
and target-change trace show that those GameStage fields can remain ordinary
weapon indices while the local panel cache retains -2/-3. Therefore keep
these statements distinct:
- the Battle calculation and animation path supports -2/-3 if they are
  passed into Battle.counterWeapon;
- the status forecast does pass the opposing panel sentinel to the same
  calculation parameter;
- the standard BattleSetup button-to-GameStage/Battle commit remains an
  unresolved edge, not a confirmed live combat effect.

Evidence: retained ARMv7 Mach-O SHA-256
495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148.
Thumb ranges: Battle.initWithUnit:weapon:againstUnit:counterWeapon:
0x277cc–0x27814; Battle.showBattleScene 0x28988–0x28aa2;
Unit(Battle).calculationWithWeapon:againstUnit:counterWeapon:
0x28cf8–0x29078; GameStage.enterBattle 0x18070–0x18148.


## 2026-12-08 — correction: Evade / Defend directly write GameStage.opponentWeapon

Correction to the earlier conclusion that the two button handlers only
update the status panels and controller-local caches. The original Thumb
bodies contain a direct GameStage setter call that was missed in the previous
cross-reference pass.

### Evade writes -2

BattleSetupController.commandEvade (Thumb 0x50e04–0x50e84) computes
r6 = mvn r6, #1, which is **-2**. After updating the Evade/Defend button
selection and the ally status panel / temporary ability state, instructions
0x50e5a–0x50e66 load the controller's GameStage receiver, load the
setOpponentWeapon: selector and send the -2 argument. The selector resolves
to GameStage.setOpponentWeapon: (IMP 0x16411).

### Defend writes -3

BattleSetupController.commandDefend (Thumb 0x50eb8–0x50f38) computes
r6 = mvn r6, #2, which is **-3**. Its mirrored setter call is at
0x50f0e–0x50f1a: the controller's GameStage receives setOpponentWeapon:
with -3.

GameStage.setOpponentWeapon: (Thumb 0x16410–0x16416) stores the argument
through the GameStage opponentWeapon ivar offset **+124**. Neither command
changes GameStage.activeWeapon; the sentinel is committed specifically as
the opponent/counter weapon.

### Consequence for the normal Battle handoff

The direct button-selection path therefore does commit the selected sentinel
into GameStage before commandEngage / engageBattle / maybeDoBattle.
GameStage.enterBattle passes that current opponentWeapon field to
Battle.initWithUnit:weapon:againstUnit:counterWeapon:. Battle.showBattleScene
then passes Battle.counterWeapon into the primary attack calculation. For
-2/-3 this activates the respective accuracy/damage branch, and because
counterWeapon is negative the separate opponent counterattack is skipped.
The status-panel forecast and the actual Battle calculation therefore use
the same sentinel for the direct Evade/Defend selection path.

### Target-change caveat remains valid

The separate target-change trace still matters. While AttackSetup remains
open, changeOpponentUnit: invokes selectWeapons, which recomputes and writes
the ordinary weapon indices to GameStage.activeWeapon/opponentWeapon. The
method rebinds/refreshes enemyStatus but does not replace the ally-side
Evade/Defend panel value. This can leave the local panel/controller cache
showing the sentinel while GameStage.opponentWeapon has been overwritten
with the newly selected target's ordinary counter weapon. That is a
target-change-specific split; it must not be generalized to the direct
button path before a target change.

This correction supersedes the earlier note titled
"Evade / Defend sentinels are not written to GameStage weapon fields" and
the status statement that direct button selection does not replace Battle
weapon arguments. Those earlier negative conclusions should not be used.

Evidence: commandEvade 0x50e04–0x50e84; commandDefend
0x50eb8–0x50f38; GameStage.setOpponentWeapon: 0x16410–0x16416;
GameStage.opponentWeapon ivar +124; GameStage.enterBattle
0x18070–0x18148; Battle.initWithUnit:weapon:againstUnit:counterWeapon:
0x277cc–0x27814; Battle.showBattleScene 0x28988–0x28aa2.
Original Mach-O SHA-256:
495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148.


## 2026-12-08 — correction: Evade / Defend set only the ally panel weapon; enemyWeapon stays ordinary

Correction to the earlier descriptions that said both status-panel weapon
values become negative and that the AI therefore skips Aim/Strengthen. The
instruction-by-instruction receiver trace shows a different state:

### Exact receiver and argument sequence

In BattleSetupController.commandEvade (Thumb 0x50e04–0x50e84):
- 0x50e44–0x50e4c sends the BattleSetupController allyStatus getter;
- 0x50e50–0x50e56 sends setWeapon: to the returned allyStatus panel with
  the value -2;
- 0x50e5a–0x50e66 sends GameStage.setOpponentWeapon: with -2;
- 0x50e6a–0x50e76 resolves allyStatus again and calls
  cancelAllBattleAbilities on that panel only;
- 0x50e7a–0x50e80 calls updateBattleStatus.

commandDefend mirrors the same receivers at 0x50ef8–0x50f00,
0x50f04–0x50f0a, 0x50f0e–0x50f1a and 0x50f1e–0x50f2a, with value -3.

There is no enemyStatus.setWeapon: call and no enemyStatus
cancelAllBattleAbilities call in either method. The ally-side player panel's
own weapon value becomes the sentinel; the enemy panel's own selected weapon
remains the real enemy counter-weapon candidate already chosen by
selectWeapons.

### updateBattleStatus reads both panels independently

BattleSetupController.updateBattleStatus (Thumb 0x511b8–0x51264) reads
allyStatus.weapon into the controller allyWeapon cache (+44) and
enemyStatus.weapon into enemyWeapon (+48). It then updates both panels'
forecasts, passing each panel the other participant and the opposing
weapon-index argument. Consequently:
- allyStatus.weapon / controller.allyWeapon = -2 or -3;
- enemyStatus.weapon / controller.enemyWeapon = the ordinary current enemy
  counter-weapon index, unless that weapon is independently unavailable
  (-1);
- GameStage.activeWeapon remains the ordinary selected player weapon;
- GameStage.opponentWeapon is the selected sentinel -2/-3 until a later
  target-change path overwrites it.

The enemy panel therefore calculates its forecast with its own real weapon
and the player's -2/-3 as counterWeapon, so the distinct Evade/Defend
forecast formula is displayed there. The ally panel has a negative own
weapon and hides its own ordinary attack forecast.

### Corrected AI temporary-PP argument direction

For attackerType 0, updateAiPsychic (Thumb 0x510c8–0x51178) clears
temporary PP selections on enemyUnit.pilot and calls
enemyUnit.aiUsePsychicsOnCounterAgainstUnit:opponentWeapon:withWeapon:
with:
- target Unit = allyUnit;
- opponentWeapon = controller.allyWeapon (-2 / -3);
- withWeapon = controller.enemyWeapon (the enemy's ordinary counter weapon).

Thus the withWeapon < 0 branch is **not** taken merely because Evade or
Defend was selected. If the enemy's counter weapon is available
(enemyWeapon >= 0), the method proceeds to its Aim and Strengthen decision
callbacks after Veto and Elude/Fortify. They remain subject to their own
learned-PP, Will, range and damage-gain gates; this does not assert that
either ability is necessarily selected. If the enemy has no usable counter
weapon and enemyWeapon is -1, the later Aim/Strengthen calls are skipped.

Elude/Fortify still receives the player's -2/-3 as a negative weapon index;
its two-argument wrapper supplies counterWeapon=-1 and weaponInfo uses the
same fallback for all negative indices. Veto remains its separate PP4
decision. The ally player's selected PP0–PP4 are cleared by the command's
allyStatus.cancelAllBattleAbilities call; enemy PP decisions are made
separately by updateAiPsychic after that enemy Pilot's temporary flags are
reset.

This correction supersedes the earlier notes claiming commandEvade /
commandDefend set the enemy panel's own weapon negative or that their
negative mode necessarily skips AI Aim/Strengthen. The direct GameStage
opponentWeapon sentinel write remains confirmed. The target-change caveat
also remains: selectWeapons can replace GameStage.opponentWeapon while the
ally panel's local sentinel persists.

Evidence: commandEvade 0x50e04–0x50e84; commandDefend
0x50eb8–0x50f38; updateBattleStatus 0x511b8–0x51264;
updateAiPsychic 0x510c8–0x51178; retained Mach-O SHA-256
495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148.


## 2026-12-08 — enemy Aim / Strengthen are candidate decisions, not unconditional activations

The corrected Evade/Defend argument flow means the aggregate AI selector
normally receives the enemy's own selected counter weapon as withWeapon:
when that value is nonnegative, the aggregate method reaches both
aiUseAimAgainstUnit:withWeapon:isFirst: and
aiUseStrengthenAgainstUnit:withWeapon:. Reaching these callbacks does not
mean either PP is automatically selected.

The original method bodies apply independent learned-level and tactical
gates:
- aiUseAimAgainstUnit:withWeapon:isFirst: begins with Pilot.ppLevel:0;
  a nonpositive learned level returns false before the weapon-improvement
  comparison. Its subsequent branches evaluate the current weapon/target
  accuracy and state before calling tempActPP:0.
- aiUseStrengthenAgainstUnit:withWeapon: begins with Pilot.ppLevel:2;
  a nonpositive learned level returns false. If activePPLevel:2 is already
  nonzero, it calls cancelTempActPP:2 and returns true (the AI toggles the
  temporary selection off). Otherwise it compares the predicted weapon
  result with the Strengthen-adjusted result and only calls tempActPP:2
  when the improvement test passes.
- Both successful additions go through Pilot.tempActPP:, which applies the
  shared Pilot.canUsePP: gate (WillPower > 49, learned PP level > 0 and
  ppDisabled == false) before setting the temporary flags. Therefore a
  positive tactical decision is still not enough if the mutation gate fails.

For the direct Evade/Defend selection path, the player's sentinel is the
negative opponentWeapon input to the enemy AI, while enemyWeapon remains its
own normal counter-weapon index. This allows Aim / Strengthen to be
considered when the counter weapon is nonnegative; Elude/Fortify separately
evaluates the negative incoming-weapon fallback. If the enemy has no usable
counter weapon (enemyWeapon < 0), the aggregate selector skips both Aim and
Strengthen before reaching these internal gates.

Evidence: Unit.aiUseAimAgainstUnit:withWeapon:isFirst: Thumb
0x28640–0x2882e; Unit.aiUseStrengthenAgainstUnit:withWeapon:
0x28478–0x28610; Pilot.canUsePP: 0xbf00–0xbf3e;
Pilot.tempActPP: 0xcd10–0xcd52; aggregate selector
0x27864–0x278bc. Original Mach-O SHA-256:
495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148.


## 2026-12-08 — selecting a normal player weapon after Evade / Defend leaves the GameStage counter sentinel stale

A second sentinel desynchronization exists without changing the target. It
happens when the player selects Evade/Defend and then chooses a normal weapon
from the weapon list before pressing Engage.

BattleSetupController.selectWeapon: (Thumb 0x50d10–0x50dc2) first rejects
attackerType == 2 and rejects an index whose weaponUsable byte is false. For
a valid slot it then:
1. Sends setSelected:NO to the Evade button (0x50d5e–0x50d6c).
2. Sends setSelected:NO to the Defend button (0x50d70–0x50d7a).
3. Branches on attackerType. For the ordinary player path attackerType == 0,
   it calls GameStage.setActiveWeapon: with the selected slot
   (0x50d86–0x50d8e). Only the nonzero attackerType branch calls
   GameStage.setOpponentWeapon: (0x50d90–0x50d98).
4. Calls allyStatus.setWeapon: with the selected ordinary slot
   (0x50da0–0x50daa).
5. Calls updateBattleStatus (0x50db4–0x50dba).

There is no GameStage.setOpponentWeapon: call in the attackerType == 0
branch. Therefore, after commandEvade/commandDefend has written -2/-3 into
GameStage.opponentWeapon, selecting a normal player weapon clears both mode
button highlights and replaces allyStatus.weapon / controller.allyWeapon,
but leaves GameStage.opponentWeapon at the previous sentinel. updateBattleStatus
then refreshes the panel caches from the now-normal allyStatus.weapon and
the enemyStatus.weapon. This means the UI/controller and AI pre-battle
counter-psychic inputs now reflect the ordinary weapon selection, while
GameStage.enterBattle still passes the stale -2/-3 into Battle.counterWeapon.

At Engage, updateAiPsychic reads the refreshed controller caches; the enemy
AI therefore evaluates against the newly selected normal ally weapon. The
subsequent GameStage.enterBattle path separately reads GameStage.opponentWeapon,
which remains negative. In Battle.showBattleScene the stale sentinel selects
the corresponding accuracy/damage branch and suppresses the separate enemy
counterattack, even though the Evade/Defend buttons have been deselected and
the status panel has returned to an ordinary weapon forecast.

This is a statically confirmed state mismatch, not a live-device reproduction.
It is stronger than the previously documented target-change case because
the player can create it solely through the in-panel Evade/Defend → ordinary
weapon selection sequence. It should be treated as a likely original UI/state
bug until an alternate callback or runtime guard is found. Re-selecting
Evade/Defend explicitly writes its sentinel again; the normal player
selectWeapon: branch does not restore the real GameStage.opponentWeapon.

Evidence: commandEvade 0x50e04–0x50e84; commandDefend
0x50eb8–0x50f38; BattleSetupController.selectWeapon:
0x50d10–0x50dc2; updateBattleStatus 0x511b8–0x51264;
BattleSetupController.updateAiPsychic 0x510c8–0x51178;
GameStage.enterBattle 0x18070–0x18148; Battle.showBattleScene
0x28988–0x28aa2. Original Mach-O SHA-256:
495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148.


## 2026-12-08 — target change keeps the selected Evade / Defend button while replacing the Battle sentinel

The target-change case has a visible button-state consequence in addition to
the already documented panel-cache / GameStage split.

BattleSetupController.changeOpponentUnit: (Thumb 0x512fc–0x51398)
stores the new enemy Unit and calls selectWeapons. It then refreshes the
enemy-side status panel for the newly selected opponent and calls
updateBattleStatus. Neither changeOpponentUnit: nor selectWeapons sends
setSelected: to the Evade or Defend UIButton.

A selector-reference scan of the complete selectWeapons body
(Thumb 0x51658–0x5186a) resolves these decision calls:
- weaponForAttackAgainst:hasMoved:isCounter:usability:;
- GameStage.setActiveWeapon:;
- GameStage.setOpponentWeapon:;
- isAllyUnit;
- getWeaponsUsable:forAttackAgainst:hasMoved:isCounter:.

There is no setSelected: selector reference in selectWeapons. The only
button deselection path in this interaction family is selectWeapon:
(0x50d5e–0x50d7a), which is not called by changeOpponentUnit:.

Therefore, after choosing Evade/Defend and then tapping a different target
while the panel remains open:
- the Evade/Defend button's selected visual state is retained;
- allyStatus.weapon and the controller allyWeapon cache retain -2/-3;
- selectWeapons recomputes and writes a normal GameStage.activeWeapon and
  GameStage.opponentWeapon for the new target;
- enemyStatus is rebound to the new target and its own weapon is updated;
- updateBattleStatus redraws the ally-side sentinel forecast and the
  enemy-side forecast against that sentinel, even though Battle construction
  now receives the ordinary GameStage counter-weapon.

This is the mirror image of selecting a normal weapon after Evade/Defend:
- normal weapon selection clears the mode button / ally panel sentinel but
  leaves GameStage.opponentWeapon at -2/-3;
- target change preserves the mode button / ally panel sentinel but
  replaces GameStage.opponentWeapon with an ordinary counter-weapon.

Both paths can make the displayed mode/forecast diverge from the
Battle.counterWeapon passed to the actual battle. This is a statically
confirmed state-consistency defect candidate in the original UI flow; no
device-level reproduction is claimed. Thumb ranges:
changeOpponentUnit: 0x512fc–0x51398; selectWeapons
0x51658–0x5186a; selectWeapon: 0x50d10–0x50dc2;
updateBattleStatus 0x511b8–0x51264.


## 2026-12-08 — Evade / Defend buttons are mutually exclusive latches, not toggles

The button-state writes in the two command handlers are unconditional.
commandEvade (Thumb 0x50e24–0x50e40) sends setSelected:NO to
defendButton (controller ivar +16), then setSelected:YES to evadeButton
(ivar +12). commandDefend sends the inverse pair: evadeButton NO, then
defendButton YES. Neither method reads isSelected before making these
writes. Pressing the already selected mode button therefore reapplies the
same mode; it does not toggle the mode off.

The other traced exit from the selected visual mode is the valid ordinary
player selectWeapon: callback, which sends setSelected:NO to both buttons
(Thumb 0x50d5e–0x50d7a). However, for attackerType == 0 that callback only
writes GameStage.activeWeapon and allyStatus.weapon; it does not restore
GameStage.opponentWeapon. The button-state reset is therefore not a complete
mode-state reset, producing the stale counter sentinel described in the
preceding section.

A target change is not an exit from the latch: changeOpponentUnit: /
selectWeapons contains no setSelected: call, so the chosen mode button stays
selected while the recomputed GameStage.opponentWeapon changes to the new
target's ordinary counter weapon.

This yields the verified transition rules:
- Evade → Defend: Defend selected, Evade cleared, sentinel becomes -3.
- Defend → Evade: Evade selected, Defend cleared, sentinel becomes -2.
- Same-mode press: same button remains selected; no toggle-off.
- Choose ordinary player weapon: both buttons visually clear and ally panel
  returns to ordinary weapon, but GameStage.opponentWeapon is not restored.
- Change target: selected mode button and ally panel sentinel remain, while
  selectWeapons replaces GameStage weapon fields with ordinary choices.

Evidence: commandEvade 0x50e04–0x50e84; commandDefend
0x50eb8–0x50f38; selectWeapon: 0x50d10–0x50dc2;
changeOpponentUnit: 0x512fc–0x51398; selectWeapons
0x51658–0x5186a; controller ivars evadeButton +12, defendButton +16.


## 2026-12-08 — correction: Evade / Defend visibility depends on attackerType

The prior sentinel transition notes must be scoped by the panel's
attackerType. BattleSetupController.showOtherButtons (Thumb
0x51994–0x51a32) reads the stored attackerType and applies three exact
presentation policies:

| attackerType | Evade button | Defend button | Cancel button |
|---:|---|---|---|
| 0 | hidden | hidden | shown |
| 1 | shown | shown | hidden |
| 2 | hidden | hidden | hidden |

The button ivars are evadeButton +12, defendButton +16 and cancelButton +8.
The selectors used are setHidden:; the values are written directly in each
branch. Thus the Evade/Defend UI is available only in the attackerType 1
BattleSetup presentation.

### Proven entry paths

FieldMapScreen.showAttackPanel: (Thumb 0x3099c–0x30a2a) forwards its
integer argument as the attacker parameter to
OpenBattleSetupController.beginWithStage:attacker:. The ordinary player
attack callbacks do not enable Evade/Defend:
- FocusedMapUiController.commandAttack calls showAttackPanel:NO;
- OpenMapUiController.setAttackSetupMode calls showAttackPanel:NO.
Both therefore enter attackerType 0, where Evade/Defend are hidden and
Cancel is shown.

The only traced caller that chooses type 1 or 2 is
GameStage.showAttackPanelForAIAttack (Thumb 0x177d8–0x1788a), called by
GameStage.runNonPlayerTurn (call site 0x1df86). It reads the active Unit's
Pilot.isPlayerControlled:
- YES → FieldMapScreen.showAttackPanel:1;
- NO → it first calls aiUsePsychicsAgainst:opponentWeapon:withWeapon: and
  then FieldMapScreen.showAttackPanel:2.
Thus the visible Evade/Defend buttons belong to the type-1 AI-attack
presentation, not the ordinary player-initiated type-0 attack panel.
Type 2 hides all three controls.

### Corrected scope of prior sentinel-state findings

The previous "normal player weapon selection clears Evade/Defend but leaves
GameStage.opponentWeapon stale" description concerns the attackerType 0
selectWeapon: branch. In type 0, the buttons are hidden; this is not a
normal user-accessible Evade/Defend → weapon-selection sequence and must not
be reported as an ordinary visible UI bug. It remains a theoretical
programmatic/hidden-action edge unless a separate type-0 invocation is found.

For type 1, selectWeapon: takes the nonzero attackerType branch and writes
the newly selected slot through GameStage.setOpponentWeapon:. Therefore a
visible Evade/Defend → normal weapon choice restores the GameStage counter
weapon as well as clearing the two button highlights; the stale-sentinel
sequence documented for type 0 does not apply to the normal type-1 UI path.

The target-change case remains relevant to the visible type-1 path:
changeOpponentUnit: invokes selectWeapons; the type-1 weapon-selection
branch recalculates/writes the GameStage opponent weapon, while the
selectWeapons / changeOpponentUnit: bodies do not call setSelected: on the
Evade/Defend buttons. The selected visual mode can therefore remain
highlighted while the GameStage counter-weapon field has been recomputed.
The local status-panel cache and unit-role mapping across this incoming
attack mode must be kept distinct; no broader claim is made here until the
type-1 panel binding / participant orientation is separately verified.

This correction supersedes any earlier blanket claim that Evade/Defend are
visible in ordinary type-0 OpenMap AttackSetup or that normal weapon choice
after selecting the mode is a confirmed visible type-0 bug.

Evidence: showOtherButtons 0x51994–0x51a32; FieldMapScreen.showAttackPanel:
0x3099c–0x30a2a; FocusedMapUiController.commandAttack 0x462e4; OpenMap
setAttackSetupMode 0x47fc0; GameStage.showAttackPanelForAIAttack
0x177d8–0x1788a; GameStage.runNonPlayerTurn call 0x1df86;
BattleSetupController.selectWeapon: 0x50d10–0x50dc2;
selectWeapons 0x51658–0x5186a.
Original ARMv7 Mach-O SHA-256:
495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148.


## 2026-12-08 — attackerType 1 participant orientation and counter-weapon ownership

The controller's ally/enemy panels are assigned from Unit faction, not
directly from attackerType. In BattleSetupController.beginWithStage:attacker:
(Thumb 0x513cc–0x515ce), after selectWeapons and showOtherButtons, the method
reads GameStage.activeUnit and calls Unit.isAllyUnit. If YES, activeUnit is
stored as allyUnit and opponentUnit as enemyUnit; if NO, the assignments are
reversed. The method then binds allyStatus to allyUnit and enemyStatus to
enemyUnit. It also initializes those panels from the current GameStage
activeWeapon / opponentWeapon values. Thus allyStatus always denotes the
faction-ally Unit, including the type-1 incoming-AI-attack presentation.

The type-1 branch of BattleSetupController.selectWeapons (Thumb
0x51732–0x51780) is specifically the opponent-unit weapon selection:
1. Read GameStage.opponentUnit.
2. Ask that Unit for weaponForAttackAgainst:hasMoved:isCounter:usability:
   against the current GameStage.activeUnit.
3. Store the returned candidate using GameStage.setOpponentWeapon:.

It does not replace GameStage.activeWeapon in that branch. For the
type-1 panel, the selected Evade/Defend sentinel is also committed to
GameStage.opponentWeapon by commandEvade/commandDefend. The ally-side
status panel is the faction-ally participant panel, and the enemy-side panel
is the faction-enemy participant panel; do not assume "ally" means attacker
or "enemy" means defender without checking the activeUnit faction for the
specific encounter.

The type-1 visible mode and the target-change issue can now be stated
precisely: changeOpponentUnit: invokes selectWeapons; the type-1 branch
recalculates the candidate for the new GameStage.opponentUnit and writes
the ordinary result into GameStage.opponentWeapon. It then rebinds the
enemyStatus panel to the new target and updates the panel state. There is
no setSelected: to clear the Evade/Defend buttons and no allyStatus.setWeapon:
to replace the sentinel in the existing ally panel. Accordingly, the
mode highlight / ally-side sentinel may remain visible while the
GameStage/Battle counterWeapon has been recomputed for the new opponent.
Whether that is intended to preserve the player's mode across target
changes or is a UI state bug requires a device interaction test; statically
the visual mode and committed counterWeapon diverge.

The direct "choose normal weapon after Evade/Defend" stale-write case is
different: it exists only in type 0's selectWeapon branch (which does not
write opponentWeapon), while type 0 hides Evade/Defend. Type 1's
selectWeapon branch is nonzero and does write GameStage.setOpponentWeapon:,
so selecting a normal weapon in the visible type-1 panel clears the
sentinel in GameStage as well as clearing the buttons.

Evidence: beginWithStage:attacker: 0x513cc–0x515ce;
selectWeapons type-1 branch 0x51732–0x51780;
changeOpponentUnit: 0x512fc–0x51398; showOtherButtons
0x51994–0x51a32; commandEvade 0x50e04–0x50e84;
commandDefend 0x50eb8–0x50f38.



## 2026-12-08 — commandEngage psychic preparation is exclusive to attackerType 0

BattleSetupController.commandEngage (Thumb 0x50f6c–0x50fb4) plays
sound 0x20, calls updateAiPsychic and uses the returned float as the delay
for scheduling engageBattle. The updateAiPsychic body begins by reading
attackerType and immediately returns 0.0 when the value is nonzero
(Thumb 0x510c8–0x51178, comparison at 0x510dc and early branch to
0x5116e). Therefore it only performs the counter-psychic selection when
attackerType == 0.

For type 0, updateAiPsychic clears temporary PP selections on enemyUnit's
Pilot, then considers Veto, Elude/Fortify and (when enemyWeapon >= 0)
Aim/Strengthen against the current ally Unit. It returns 1.0 seconds when
the enemy's temporary battle PP state is active, otherwise 0.0 seconds.

For attackerType 1 and 2, the method does not clear either Pilot's
temporary PP state, does not call the Unit counter-psychic selector and
returns 0.0 seconds. These modes do not get a second AI counter-PP
selection pass from commandEngage.

### Where type 1 / type 2 preparation occurs instead

GameStage.showAttackPanelForAIAttack (Thumb 0x177d8–0x1788a) is called
from GameStage.runNonPlayerTurn (call site 0x1df86). It reads the current
active Unit's Pilot and checks isPlayerControlled:
- YES: calls FieldMapScreen.showAttackPanel:1. This route does not call
  aiUsePsychicsAgainst:opponentWeapon:withWeapon: before opening the panel.
  The visible type-1 panel is the interactive selection path; temporary PP
  buttons / Evade / Defend are then presented through the status panels.
- NO: calls activeUnit.aiUsePsychicsAgainst:opponentWeapon:withWeapon:
  first, then calls FieldMapScreen.showAttackPanel:2. The AI temporary-PP
  choice is therefore prepared before entering the type-2 presentation.
  Type 2 hides Evade/Defend/Cancel controls.

The direct GameStage branch establishes that the AI PP selection call is
on the type-2 side, before the BattleSetup panel; it is not the work of
BattleSetupController.updateAiPsychic. maybeNotifyAbility is a separate
presentation/notification check: for type 1 it tests the relevant Pilot's
battlePPActive state; for type 2 it checks the participant paths and sends
disableUserInteraction / notifyBattleAbilityUsed (and the applicable
enableUserInteraction continuation). It does not replace the PP-selection
producer.

### Practical meaning

The previously documented updateAiPsychic explanation applies only to
attackerType 0. It must not be used to describe the AI preparation of
type 2, which is already performed by GameStage before the panel opens, or
type 1, which is the interactive mode where the user-facing response
controls are exposed. The shared commandEngage selector still schedules
the same engageBattle handoff; for nonzero types its psychic-preparation
delay is zero.

Thumb ranges: commandEngage 0x50f6c–0x50fb4; updateAiPsychic
0x510c8–0x51178; GameStage.showAttackPanelForAIAttack
0x177d8–0x1788a; GameStage.runNonPlayerTurn call 0x1df86;
maybeNotifyAbility 0x5189c–0x51972.



## 2026-12-08 — panelsDidAppear / maybeNotifyAbility is a post-animation PP notification gate

Both BattleSetup presentation families have a panelsDidAppear callback:
- OpenBattleSetupController.panelsDidAppear (Thumb 0x4a680–0x4a6a0);
- BattleSetupController.panelsDidAppear (Thumb 0x512d0–0x512f0).

Each sends maybeNotifyAbility to the setup controller. The OpenBattleSetup
callback is reached after its panel opening animation; the base callback is
also used after the base panel/target refresh path. This is a notification
and interaction gate, distinct from the PP-selection producer and distinct
from commandEngage.

BattleSetupController.maybeNotifyAbility (Thumb 0x5189c–0x51972) branches
by attackerType:

### Type 1
- Reads enemyUnit (+40), then enemyUnit.pilot, then pilot.battlePPActive.
- If false, returns without changing interaction.
- If true, calls disableUserInteraction, sends
  enemyUnit.pilot.notifyBattleAbilityUsed, then calls enableUserInteraction.

The type-1 branch therefore checks and animates/notifies the enemyUnit
Pilot only. It does not choose a new PP, change its temporary selection,
or schedule engageBattle.

### Type 2
- Checks allyUnit (+36).pilot.battlePPActive.
- If that is false, checks enemyUnit (+40).pilot.battlePPActive.
- If both are false, returns.
- If either is true, disables user interaction, calls
  notifyBattleAbilityUsed on allyUnit.pilot and enemyUnit.pilot, then
  re-enables user interaction.

It notifies both Pilots once either side has a currently active battle PP;
the check is a gate, not a second selection pass. Type 2's AI temporary PP
selection was already issued by GameStage.showAttackPanelForAIAttack before
the type-2 setup panel is opened.

### Type 0
The method has no type-0 branch and returns immediately. Ordinary player
AttackSetup does not use this animation-notification path.

### Trigger points and boundary

The two panelsDidAppear wrappers are the direct call sites for
maybeNotifyAbility found in the selector scan:
- OpenBattleSetupController.panelsDidAppear → maybeNotifyAbility;
- BattleSetupController.panelsDidAppear → maybeNotifyAbility.

The notification routine is therefore associated with panel appearance/
refresh completion (including the target-change refresh that reaches the
base panelsDidAppear callback), not the user's Engage action itself.
It does not set GameStage weapon fields, cancel temporary PP, calculate
Battle results or call maybeDoBattle.

Pilot.notifyBattleAbilityUsed (Thumb 0xcd64–0xcda2) scans its five standard
battle-ability indices 0–4 and, when an activePPLevel is found, plays the
battle-ability notification sound 0x27 and performs the native wait. The
five-button mapping to PP0–PP4 is documented above.

Evidence: maybeNotifyAbility 0x5189c–0x51972; OpenBattleSetupController
panelsDidAppear 0x4a680–0x4a6a0; BattleSetupController panelsDidAppear
0x512d0–0x512f0; Pilot.notifyBattleAbilityUsed 0xcd64–0xcda2.


## 2026-12-08 — type-1 panel target-change reachability is not established by the binary path

The previous type-1 sentinel target-change section documents a valid callback
sequence if BattleSetupController.changeOpponentUnit: is invoked. A separate
call-site audit is needed before treating that sequence as a normal user
interaction in the attackerType 1 AI-attack panel.

The AI-attack entry is:
GameStage.runNonPlayerTurn
→ GameStage.showAttackPanelForAIAttack
→ FieldMapScreen.showAttackPanel:1
→ OpenBattleSetupController.beginWithStage:attacker:.

The body of GameStage.showAttackPanelForAIAttack (Thumb
0x177d8–0x1788a) does not send changeToUiState: to the OpenMap controller.
FieldMapScreen.showAttackPanel: (Thumb 0x3099c–0x30a2a) updates the aiming
line and calls beginWithStage:attacker: on the BattleSetup controller; its
body contains no call to the map UI controller and no explicit OpenMap
AttackSetup-state transition.

The only traced caller of FieldMapScreen.changeOpponentUnit: is
OpenMapUiController.tryChangeAttackTargetCell: (call site around Thumb
0x4826e). That method is reached from
OpenMapUiStateAttackSetup.tappedCell:withController:. The normal entry into
that map state is OpenMapUiController.tryAttackOnCell:, which is the
ordinary player-selected type-0 attack setup route.

Accordingly:
- The type-1 changeOpponentUnit:/selectWeapons callback sequence is real and
  will replace GameStage.opponentWeapon without clearing the selected
  Evade/Defend button if it is invoked.
- The current binary call graph does not establish that the map-tap
  AttackSetup handler remains active/reachable during the type-1
  AI-attack panel.
- Do not report the type-1 target-change sentinel/UI mismatch as a confirmed
  player-reproducible bug until the map input state and touch routing during
  this panel are traced or runtime-tested.
- The type-0 "ordinary weapon selection leaves stale opponentWeapon" case
  remains a hidden-button/programmatic path, not a normal visible interaction.

This preserves the callback data-flow finding without assuming that two
separate panel-entry paths share the same OpenMap touch state.

Evidence: GameStage.showAttackPanelForAIAttack 0x177d8–0x1788a;
FieldMapScreen.showAttackPanel: 0x3099c–0x30a2a;
OpenMapUiController.tryChangeAttackTargetCell call site 0x4826e;
OpenMapUiStateAttackSetup.tappedCell:withController: 0x492c4;
OpenMapUiController.tryAttackOnCell: 0x482b4–0x4832e.


## 2026-12-08 — DarkTouch autoPlayMode getter is a constant-zero stub

The BattleSetup auto-engage check is present in the caller, but the
preference getter used by it is not implemented in the retained binary.

### Preference UI and setter

PreferencePanel.autoPlayModeChanged: (Thumb 0x2e0ec–0x2e118) resolves
DarkTouch.darkTouch, reads the sender's selectedSegmentIndex and sends
DarkTouch.setAutoPlayMode: with that value.

DarkTouch.setAutoPlayMode: (Thumb 0x2d3c–0x2d62) stores the incoming integer
in the DarkTouch ivar at offset **+56**. It then obtains
UIApplication.sharedApplication and sends setIdleTimerDisabled: with
(value != 0). Thus selecting a nonzero segment does mutate the singleton's
stored field and also disables the iOS idle timer.

### Getter does not read the stored field

DarkTouch.autoPlayMode (Thumb 0x2a60–0x2a62) is exactly:
- movs r0, #0
- bx lr

It does not load the +56 ivar or query preferences. The getter therefore
returns **0 unconditionally**, regardless of the value just stored by
setAutoPlayMode:.

### BattleSetup caller

BattleSetupController.beginWithStage:attacker: (Thumb
0x51598–0x515c6) resolves DarkTouch.darkTouch and sends autoPlayMode.
If the returned value is nonzero, it schedules commandEngage through
performSelector:withObject:afterDelay: with zero delay. Since the getter
always returns zero in this binary, the branch at 0x515ac is never taken;
the automatic commandEngage scheduling is unreachable through this
preference in the retained executable.

The same getter is also called by GameStage.playATurn (Thumb
0x17e8c–0x17eb4), so its constant-zero result also prevents that method
from selecting its nonzero autoPlayMode branch.

### Conclusion and scope

The settings panel can write a nonzero autoPlayMode ivar and change the
idle-timer setting, but the getter used by gameplay and BattleSetup ignores
that ivar. This is a confirmed incomplete/stubbed preference implementation
in the original binary, not a port regression. No attempt is made here to
infer the intended nonzero auto-play behavior beyond the guarded call sites.

Evidence: DarkTouch.autoPlayMode 0x2a60–0x2a62;
DarkTouch.setAutoPlayMode: 0x2d3c–0x2d62 (ivar +56 and
UIApplication.setIdleTimerDisabled:); PreferencePanel.autoPlayModeChanged:
0x2e0ec–0x2e118; BattleSetupController.beginWithStage:attacker:
0x51598–0x515c6; GameStage.playATurn call 0x17e8c–0x17eb4.
Original ARMv7 Mach-O SHA-256:
495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148.



## 2026-12-08 — type-2 AI psychic preparation order and Battle counter field

The type-2 preparation is performed by Unit.aiUsePsychicsAgainst:opponentWeapon:withWeapon: (Thumb 0x28024–0x280c4), called directly by the GameStage AI-turn path before the final Battle handoff. Its order differs from the type-0 counter routine:

1. aiUseVetoAgainstUnit: with the target Unit.
2. aiUseAimAgainstUnit:withWeapon:isFirst: with the target, the Unit's own selected weapon, and isFirst = YES.
3. aiUseStrengthenAgainstUnit:withWeapon: with the same target and own weapon.
4. If the incoming opponentWeapon argument is negative, return without evaluating Elude/Fortify.
5. If it is nonnegative, calculate the Unit's own weapon result against the target, compare the predicted damage against the target's HP and the native class-specific thresholds, and only then call aiUseEludeAndFortifyAgainstUnit:opponentWeapon:.

The method contains no bulk Pilot.cancelTempActPPs call. The PP routines make their own decisions through learned PP level, activePPLevel, tactical comparison and the Pilot.tempActPP / cancelTempActPP operations. Do not copy the type-0 updateAiPsychic sequence (Veto → Elude/Fortify → Aim/Strengthen) into type 2.

### runNonPlayerTurn handoff

The runNonPlayerTurn call site at Thumb 0x1df34 invokes the aggregate selector on the active Unit with:
- target Unit from the local selected opponent slot at stack +0x2c;
- incoming opponent weapon candidate from stack +0x30;
- own selected weapon from stack +0x20.

After this AI PP-selection call, the routine stores the selected target into GameStage.opponentUnit (+120) and stores **-1** into GameStage.opponentWeapon (+124) at Thumb 0x1df50–0x1df5a, before the later maybeDoBattle handoff at 0x1df92. The actual incoming weapon candidate is therefore an input to the AI's defensive PP decision, but it is not retained as Battle.counterWeapon on this type-2 runNonPlayerTurn path. A -1 Battle counter field means the ordinary Battle path does not generate a separate opponent counterattack.

This distinction is specific to the type-2 AI action route. It does not change the separate type-1 interactive Evade/Defend path where commandEvade/commandDefend explicitly write -2/-3 into GameStage.opponentWeapon.

Evidence: Unit.aiUsePsychicsAgainst:opponentWeapon:withWeapon: 0x28024–0x280c4; Unit.aiUseVetoAgainstUnit: 0x28ad0–0x28c0c; Unit.aiUseEludeAndFortifyAgainstUnit:opponentWeapon: 0x280e4–0x28440; Unit.aiUseAimAgainstUnit:withWeapon:isFirst: 0x2864c–0x28824; Unit.aiUseStrengthenAgainstUnit:withWeapon: 0x28478–0x28620; GameStage.runNonPlayerTurn call and field stores 0x1df34–0x1df5a; maybeDoBattle call 0x1df92. Original Mach-O SHA-256: 495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148.


## 2026-12-08 — type-1 BattleSetup weapon list selects the response weapon, not the primary attack weapon

The attackerType 1 selection branch is distinct from ordinary player
attackerType 0.

BattleSetupController.selectWeapons (Thumb 0x51658–0x5186a):
- type 0 derives the primary activeUnit weapon against opponentUnit and
  writes GameStage.activeWeapon; then selects the opponent's counter weapon;
- type 1 reads GameStage.opponentUnit and derives that Unit's weapon against
  the current GameStage.activeUnit, then writes GameStage.opponentWeapon;
  it does not write GameStage.activeWeapon in this branch;
- type 2 has its own separate automated setup branch.

BattleSetupController.selectWeapon: (Thumb 0x50d10–0x50dc2) follows the
same field ownership:
- attackerType 0 writes the selected slot through
  GameStage.setActiveWeapon:;
- any nonzero type other than 2 writes through GameStage.setOpponentWeapon:;
- in either branch it writes the selected slot to allyStatus.weapon and
  refreshes updateBattleStatus.
attackerType 2 returns before accepting a manual weapon-list selection.

Together with showOtherButtons (type 1 shows Evade/Defend and hides Cancel),
this establishes the type-1 UI's role: its normal weapon selection and its
Evade/Defend commands control the **opponent/counter-weapon field** used by
the Battle object, not the already selected primary activeWeapon. Evade
writes -2, Defend writes -3; a normal type-1 weapon choice writes the
selected nonnegative opponentWeapon. The selected attacker weapon is
outside this panel's manual selection callback and remains whatever was
prepared by the preceding GameStage action.

This explains why type-1's command buttons are meaningful as response
choices and why the same button/field analysis must not be copied from
type 0. No claim is made here about the exact player-control/faction role
for every encounter; allyStatus/enemyStatus continue to be bound from
Unit.isAllyUnit in beginWithStage:attacker:.

Evidence: selectWeapons 0x51658–0x5186a, with type-1 branch
0x51732–0x51780; selectWeapon: 0x50d10–0x50dc2; showOtherButtons
0x51994–0x51a32; commandEvade 0x50e04–0x50e84;
commandDefend 0x50eb8–0x50f38.


## 2026-12-08 — type-1 player-control gate and ally-panel binding use different Pilot properties

The type-1 selection condition and the status-panel faction mapping are
independent tests; they must not be conflated.

Pilot.isPlayerControlled (Thumb 0x0b87c–0x0b882) directly reads the
Pilot.playerControlled byte at ivar offset **+44**. It does not derive the
answer from the Pilot faction.

Pilot.faction (Thumb 0x0b8ac–0x0b8b2) reads the integer faction ivar at
offset **+40**.

Unit.isAllyUnit (Thumb 0x0e450–0x0e470) first resolves its Pilot; if the
Pilot is nil it returns false. Otherwise it reads Pilot.faction and passes
that faction value to its faction/ally predicate. It does not call
Pilot.isPlayerControlled. The beginWithStage:attacker: binding therefore
uses the Unit's faction classification, while showAttackPanelForAIAttack
chooses attackerType 1 vs 2 from the independent playerControlled byte of
GameStage.activeUnit.pilot.

Consequences for interpreting type 1:
- attackerType 1 establishes that activeUnit.pilot.playerControlled is true;
- it does **not** by itself establish that activeUnit.isAllyUnit is true;
- allyStatus is bound to the Unit classified as ally by the faction path,
  not unconditionally to GameStage.activeUnit;
- commandEvade/commandDefend write allyStatus.setWeapon: and
  GameStage.opponentWeapon, so the exact Pilot whose panel receives the
  button's local sentinel depends on the encounter's activeUnit/opponentUnit
  factions, not solely on attackerType.

No claim is made that the two flags commonly differ in supplied missions;
the native class paths simply do not make them equivalent. A Stage-specific
claim requires the corresponding scenario/runtime Unit and Pilot data.

Evidence: Pilot.isPlayerControlled 0x0b87c–0x0b882; Pilot.faction
0x0b8ac–0x0b8b2; Pilot ivars faction +40 and playerControlled +44;
Unit.isAllyUnit 0x0e450–0x0e470; OpenBattleSetupController /
BattleSetupController.beginWithStage:attacker: participant binding
0x513cc–0x515ce; GameStage.showAttackPanelForAIAttack
0x177d8–0x1788a.


## 2026-12-08 — temporary battle-PP carry-through differs by attackerType

This section consolidates the exact temporary-PP mutation/cleanup points
before commandEngage. It distinguishes PP selection, panel notification,
pre-battle AI selection and post-battle Will settlement.

| Path | PP changes before Engage | Bulk reset in commandEngage |
|---|---|---|
| attackerType 0 | Manual attacker-side panel flags can remain; updateAiPsychic clears the enemyUnit Pilot's temporary selections and makes a fresh counter-PP decision | Yes, enemyUnit Pilot indices 0–14 are cancelled before AI selection |
| attackerType 1 | Panel toggles directly mutate the Pilot attached to the tapped BattleUnitStatusPanel; Evade/Defend additionally cancel indices 0–4 on allyStatus only | No; updateAiPsychic returns 0 before any PP mutation |
| attackerType 2 | GameStage.runNonPlayerTurn calls Unit.aiUsePsychicsAgainst:opponentWeapon:withWeapon: before opening the panel; each ability routine individually adds/cancels its own temporary PP flag | No; updateAiPsychic returns 0 before any PP mutation |

### Panel toggle path

BattleUnitStatusPanel.toggleCombatAbility: (Thumb 0x4badc–0x4bb6a)
resolves the selected button's PP index from the five-button array. If the
Pilot.activePPLevel for that index is nonzero, it calls cancelTempActPP:;
otherwise it calls tempActPP:. The panel then calls
BattleSetupController.updateBattleStatus. This is a per-button toggle on the
Pilot owned by that particular status panel; it is not restricted to
attackerType 0.

The five buttons map to PP0 Aim, PP1 Elude, PP2 Strengthen, PP3 Fortify and
PP4 Counter Ability/Veto. Generic tempActPP: writes the temporary flags only
after canUsePP: passes its Will/learned-level/disabled-state checks.

### Type 1 carry-through

For attackerType 1, commandEngage still calls updateAiPsychic, but that
method reads attackerType and returns 0.0 immediately when it is nonzero
(Thumb 0x510dc–0x5116e). It does not call Pilot.cancelTempActPPs, does not
run the aggregate AI selector and does not clear either participant's
temporary PP state. Therefore any PP flags set through either status panel
remain as selected at Engage, except for explicit user action or the
Evade/Defend callback. Those two callbacks call
allyStatus.cancelAllBattleAbilities, which cancels only indices 0–4 for
the Unit/Pilot attached to allyStatus. They do not clear indices 5–14.

### Type 2 carry-through

For attackerType 2, the temporary AI selections are made before the panel
is opened by GameStage.runNonPlayerTurn via
Unit.aiUsePsychicsAgainst:opponentWeapon:withWeapon:. Its constituent PP
methods can add or cancel individual indices; the aggregate method does not
perform a blanket cancelTempActPPs loop. commandEngage's updateAiPsychic
returns immediately for this nonzero type, so the preselected flags are not
bulk-cleared or recalculated at Engage. maybeNotifyAbility is only a
post-appearance notification/interaction callback and does not alter the
flags.

### Post-Battle boundary

The chosen temporary flags are visible to weapon/battle calculations
through Pilot.activePPLevel and the effectivePP paths already documented.
Battle.finishBattle then invokes battlePPUsed and
consumeTempActPPsCost for both Pilots. That is the confirmed Will-cost
settlement point for selected temporary battle abilities; it is separate
from commandEngage and is not Pilot.activatePP:.

This yields the safe carry-through statement: only type 0 performs the
controller's bulk enemy-Pilot reset at Engage. Type 1 keeps the panel's
current selections, subject to manual toggles and the ally-panel
Evade/Defend clear; type 2 keeps the AI's pre-panel selections. Do not
generalize the type-0 reset to the nonzero attack modes.

Thumb evidence: toggleCombatAbility: 0x4badc–0x4bb6a;
cancelAllBattleAbilities 0x4bba0–0x4bbda; commandEngage
0x50f6c–0x50fb4; updateAiPsychic 0x510c8–0x51178;
runNonPlayerTurn type-2 AI call 0x1df34–0x1df44;
Battle.finishBattle 0x279e4–0x27c7c; Pilot.tempActPP:
0xcd10–0xcd52; Pilot.cancelTempActPPs 0xbd94–0xbdb8;
Pilot.consumeTempActPPsCost 0xbd10–0xbd7e.
Original ARMv7 Mach-O SHA-256:
495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148.


### Panel rebinding does not clear Pilot temporary PP state

The panel's participant-binding method was checked as an additional possible
reset point. BattleUnitStatusPanel.setUnit: (Thumb
0x4c4f8–0x4c622) stores the incoming Unit, refreshes the pilot/status/weapon
presentation and the battle-ability button state. Its selector call sequence
does not include cancelTempActPP:, cancelTempActPPs, tempActPP: or
cancelAllBattleAbilities.

Therefore binding a Pilot to a status panel at beginWithStage:attacker: or
re-binding the target panel during changeOpponentUnit: does not itself clear
that Pilot's temporary battle-PP flags. This closes the panel-entry reset
question for the traced setter: the flag changes are from explicit panel
toggle/ability decisions or the explicit Evade/Defend ally-panel clear, not
from setUnit:.
Thumb range: BattleUnitStatusPanel.setUnit: 0x4c4f8–0x4c622.


### notifyBattleAbilityUsed: notification only; no PP mutation

Pilot.notifyBattleAbilityUsed (Thumb 0xcd64–0xcda2) scans the five
temporary battle-ability indices 0–4 through activePPLevel:. For each
active ability it plays the notification sound **0x27** and performs the
native wait/notification presentation. Its body contains no calls to
tempActPP:, cancelTempActPP:, cancelTempActPPs, activatePP: or
consumeTempActPPsCost. It therefore does not select, clear, commit or charge
the temporary PP flags. The flag state observed by this method is the state
already prepared by the type-specific path and is preserved after the
notification callback.

This is why maybeNotifyAbility remains a post-appearance interaction/
notification gate: it disables input, invokes the Pilot notification,
then re-enables input. The PP selection producer remains the manual panel
toggle or the preceding type-2 AI decision; the Will-cost settlement remains
Battle.finishBattle → Pilot.consumeTempActPPsCost.

Thumb range: Pilot.notifyBattleAbilityUsed 0xcd64–0xcda2.


## 2026-12-08 — correction: Battle.finishBattle Will-cost method has no identified static caller

The Battle.finishBattle implementation is confirmed to settle temporary
PP flags and Will cost when it is invoked, but the original binary's
invocation path has not been established.

A cross-reference check of the retained Mach-O found:
- Battle.finishBattle is present as a method at Thumb 0x279e4–0x27c7c.
- Its selector string has one __objc_selrefs entry at VM address 0x79fd0.
- The corresponding pointer value occurs once in the executable file, in
  the literal/data area after GameStage.finishTurn. No Thumb PC-relative
  load was found that addresses that literal, and no direct BL/BLX target
  to the Battle.finishBattle IMP (0x279e5) was found in the __text dump.
- The previously traced Battle.showBattleScene body (0x28988–0x28aa2)
  does not send finishBattle or branch directly to its IMP.

Therefore the safe statement is conditional: **if Battle.finishBattle is
invoked**, it calls battlePPUsed and consumeTempActPPsCost for both
participants, and the latter method computes the Will-cost deductions from
the per-index temporary-selection and used flags. The current static trace
does not prove that this cleanup method runs automatically after every
Battle.showBattleScene or every ordinary battle result. Do not model its
Will-cost settlement as guaranteed end-of-battle behavior until the actual
caller / callback path is located.

This supersedes stronger wording in the earlier temporary-PP sections that
described Battle.finishBattle as an already established post-Battle
consumer. The method's internal behavior remains valid; only its invocation
status is downgraded to unresolved.

Evidence: Battle.finishBattle 0x279e4–0x27c7c; selector ref
0x79fd0; Battle.showBattleScene 0x28988–0x28aa2; original Mach-O
SHA-256 495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148.


## 2026-12-08 — ordinary Battle scene completes through battleSceneFinished, not finishBattle

The actual ordinary battle-scene completion path was traced through the
Battle and BattleScreen callers.

### Scene producer

Battle.showBattleAnimation (Thumb 0x27f08–0x27fee) checks
DarkTouch.showBattle. On the non-animation path it obtains the current
GameStage / FieldMapScreen and calls showBattleScreenForBattle:; the scene
path submits the attack result effects through showEffectWithAttackResult:.
At the end of the method it sends **Battle.battleSceneFinished** to itself
(selector reference at 0x7a2f8, call at 0x27fdc).

### Screen disappearance callback

BattleScreen.viewDidDisappear: (Thumb 0x227c4–0x22802) schedules
battleSceneFinished on its Battle object through
performSelector:withObject:afterDelay:. The delay is formed from the
animation-finished flag and the native timing constants (1.0 / 1.5 seconds).
This is a second callback path to battleSceneFinished, not to finishBattle.

### Actual battleSceneFinished sequence

Battle.battleSceneFinished (Thumb 0x27ccc–0x27d5c) has these relevant
selector calls:
1. applyAttackResult:by:target: for the stored result/participants;
2. inspect opponentCountered;
3. resolve currentGameStage;
4. signalUserTouch;
5. setDidAttack: (the completion reset);
6. signalTurnFinished.

The method does not send finishBattle, battlePPUsed or
consumeTempActPPsCost. Neither Battle.showBattleAnimation nor
BattleScreen.viewDidDisappear: sends finishBattle. A binary-wide direct
selector/IMP reference scan still found no static caller to
Battle.finishBattle (Thumb 0x279e4–0x27c7c).

### Consequence for temporary PP settlement

The implementation of Battle.finishBattle remains valid as an isolated
method: if invoked, it clears the battle-PP-used flags and calls
Pilot.consumeTempActPPsCost for both Pilots. However, the normal
showBattleAnimation / viewDidDisappear → battleSceneFinished completion
sequence does not call it. Thus the original binary's ordinary Battle
scene path has no currently identified automatic caller for the Will-cost
loop. It is not safe to claim that each ordinary battle charges temporary
PP Will costs through Battle.finishBattle. The intended caller or an
alternate cleanup route remains unresolved and should be searched before
implementing a guaranteed cost deduction in the port.

This section supersedes any earlier implication that Battle.finishBattle
is the proven normal Battle-screen completion callback. The actual
screen-completion callback is battleSceneFinished.

Evidence: Battle.showBattleAnimation 0x27f08–0x27fee;
BattleScreen.viewDidDisappear: 0x227c4–0x22802;
Battle.battleSceneFinished 0x27ccc–0x27d5c;
Battle.finishBattle 0x279e4–0x27c7c.
Mach-O SHA-256:
495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148.


### Additional static consumer: finishAreaAttack clears used-PP flags but does not charge temporary PP Will cost

A complete selector-reference scan found one other call to
Pilot.battlePPUsed: GameStage.finishAreaAttack (Thumb
0x1b1dc–0x1b2ec), call at 0x1b2cc. Its surrounding sequence processes the
AreaAttack results, checks isGameOver, clears the WillPowerChange accumulator,
updates the active Pilot's experience when eligible, calls battlePPUsed,
then clears the result collection. It does **not** call
Pilot.consumeTempActPPsCost.

The binary-wide selector scan now shows:
- battlePPUsed call sites: Battle.finishBattle at 0x27c36 and 0x27c48
  (attacker and defender Pilots); GameStage.finishAreaAttack at 0x1b2cc.
- consumeTempActPPsCost call sites: Battle.finishBattle at 0x27c5e and
  0x27c70 only.
- no call to consumeTempActPPsCost from Battle.battleSceneFinished,
  Battle.applyAttackResult:by:target:, Battle.showBattleAnimation or
  GameStage.finishAreaAttack.

Therefore the AreaAttack completion path is a further example where
battlePPUsed flag cleanup is not equivalent to charging the temporary
battle-ability Will cost. Keep the two selectors separate in the runtime
model. The normal Battle screen Will-cost caller remains unresolved as
documented above.

Evidence: GameStage.finishAreaAttack 0x1b1dc–0x1b2ec;
Battle.finishBattle 0x279e4–0x27c7c; selector-call reference scan of the
retained ARMv7 Mach-O (SHA-256
495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148).


### Actual turn continuation is separate from the unresolved temporary-PP cost callback

Battle.battleSceneFinished sends GameStage.signalTurnFinished after it
applies the attack result and signals user touch. The ordinary GameStage
finishTurn continuation (Thumb 0x1da60–0x1dbb0) performs the active Unit's
turn accounting: it checks didAttack before the activeWeapon-dependent
area-weapon branch, updates action gauge / move-PP bookkeeping, invokes
Pilot.triggerWillPowerChange: for the applicable ordinary action path,
prepares the user-touch wait, displays turn results, waits for input, hides
the result panel, stops battle music and flushes scene events.

This is a distinct Will mechanism from temporary battle-PP payment:
- triggerWillPowerChange: applies the accumulated action / attack Will
  change associated with the turn.
- consumeTempActPPsCost iterates temporary PP indices 0–14 and applies
  AbilityManager.abilityCost for selected/eligible slots.

A selector/call-site scan of GameStage.finishTurn found no
consumeTempActPPsCost or battlePPUsed call. Its triggerWillPowerChange:
call does not establish that the PP-specific AbilityManager costs were
paid. Thus the real ordinary completion chain
Battle.showBattleAnimation → Battle.battleSceneFinished →
GameStage.signalTurnFinished → GameStage.finishTurn does not, in its
identified methods, reach the only known consumeTempActPPsCost caller
(Battle.finishBattle). The caller/alternate path for that PP-specific
Will settlement remains unresolved.

Evidence: Battle.battleSceneFinished 0x27ccc–0x27d5c;
GameStage.finishTurn 0x1da60–0x1dbb0; Battle.finishBattle
0x279e4–0x27c7c; selector reference cross-check for
consumeTempActPPsCost.


### Correction: the two battleSceneFinished entry routes are mutually exclusive

The Battle.showBattleAnimation branch is selected by
DarkTouch.showBattle; it is not an unconditional direct callback plus an
additional screen callback.

- When showBattle is **true**, Battle.showBattleAnimation opens the
  BattleScreen through FieldMapScreen.showBattleScreenForBattle: and
  returns from its screen-opening branch. The BattleScreen lifecycle then
  reaches viewDidDisappear:, which schedules battleSceneFinished on the
  Battle object after the native delay.
- When showBattle is **false**, the method does not open the BattleScreen.
  It runs the non-screen result/effect path and calls
  Battle.battleSceneFinished directly before returning.

Thus the normal preference-controlled flow has one intended
battleSceneFinished entry path per branch: direct completion when the
battle screen is disabled, or the delayed disappearance callback when the
screen is enabled. Do not interpret the existence of both selector call
sites as proof that both fire for the same battle.

Thumb evidence: Battle.showBattleAnimation 0x27f08–0x27fee
(showBattle test and branch 0x27f2a–0x27f4c; direct completion
0x27fdc); BattleScreen.viewDidDisappear: 0x227c4–0x22802;
DarkTouch.showBattle selector reference at the showBattleAnimation
branch. 


## 2026-12-08 — correction: type-2 BattleSetup pre-panel PP selector is aiUsePsychicsOnCounter, not aiUsePsychicsAgainst

The earlier type-2 PP section attributed the pre-panel selection to
Unit.aiUsePsychicsAgainst:opponentWeapon:withWeapon:. That was a selector
misidentification and must not be used for the BattleSetup type-2 path.

The actual false/playerControlled branch in
GameStage.showAttackPanelForAIAttack (Thumb 0x177d8–0x1788a) does this:
1. Read the current activeUnit Pilot and call isPlayerControlled.
2. If true, call FieldMapScreen.showAttackPanel:1 directly.
3. If false, call **Unit.aiUsePsychicsOnCounterAgainstUnit:opponentWeapon:withWeapon:**
   (selector reference loaded at 0x17850) before calling
   FieldMapScreen.showAttackPanel:2 (call at 0x1787e).

Thus the type-2 BattleSetup panel receives the PP state produced by
aiUsePsychicsOnCounterAgainstUnit:, not the distinct
aiUsePsychicsAgainst: method.

The latter selector, Unit.aiUsePsychicsAgainst:opponentWeapon:withWeapon:,
has a separate call site in GameStage.runNonPlayerTurn (selector load at
0x1df34; send at 0x1df44) on a different branch that stores its target into
GameStage.opponentUnit and writes opponentWeapon = -1 before maybeDoBattle.
That branch does not flow through showAttackPanelForAIAttack or open a
BattleSetup type-2 panel. Its Veto → Aim → Strengthen → conditional
Elude/Fortify order and the -1 Battle counter field remain valid for that
separate automatic non-panel path only.

Consequently, the previous statement that type-2 BattleSetup uses the
aiUsePsychicsAgainst: ordering must be withdrawn. For the actual type-2
panel path, the called aggregate method is the same selector family as
the type-0 updateAiPsychic path; its internal order is Veto →
Elude/Fortify → conditional Aim/Strengthen. The caller-specific receiver /
target / weapon argument values for the type-2 branch still need to be
decoded before asserting which Pilot's temporary flags are changed.

Evidence: GameStage.showAttackPanelForAIAttack 0x177d8–0x1788a
(selector load 0x17850; showAttackPanel:2 at 0x1787e);
GameStage.runNonPlayerTurn selector load 0x1df34 / send 0x1df44;
Unit.aiUsePsychicsOnCounterAgainstUnit:opponentWeapon:withWeapon:
0x27864–0x278bc; Unit.aiUsePsychicsAgainst:opponentWeapon:withWeapon:
0x28024–0x280c4.


### Exact type-2 PP selector argument ownership resolved

The argument registers/stack slots for the false branch of
GameStage.showAttackPanelForAIAttack are now decoded:

- Receiver (r0): GameStage.opponentUnit (ivar +120).
- Selector: aiUsePsychicsOnCounterAgainstUnit:opponentWeapon:withWeapon:.
- Target Unit (r2): GameStage.activeUnit (ivar +112).
- withWeapon (r3): GameStage.activeWeapon (ivar +116).
- opponentWeapon (stack argument): GameStage.opponentWeapon (ivar +124).

The method then calls FieldMapScreen.showAttackPanel: with attackerType 2.
Therefore, before the type-2 panel opens, the original code runs the
counter-psychic choice on the opponent Unit's Pilot, evaluating that
opponent Unit's current weapon against the active Unit and using the
GameStage opponentWeapon field as the incoming counter-weapon candidate.
The PP flags changed by that routine belong to opponentUnit.pilot, not
activeUnit.pilot.

This also makes the earlier post-appearance type-2 notification easier to
interpret: maybeNotifyAbility checks allyUnit and enemyUnit Pilots and
notifies both if either has active battle PP; the actual pre-panel selector
mutates the Pilot attached to opponentUnit, whose faction-based panel
(allyStatus or enemyStatus) is determined later by beginWithStage:attacker:.

This is the actual type-2 BattleSetup path. The separate
GameStage.runNonPlayerTurn call to aiUsePsychicsAgainst:opponentWeapon:withWeapon:
at Thumb 0x1df44 remains a different branch and is not the type-2 setup
producer.

Evidence: GameStage.showAttackPanelForAIAttack 0x177d8–0x1788a;
activeUnit / opponentUnit ivar-offset loads and argument setup
0x1784a–0x1786e; showAttackPanel:2 call 0x1787e;
GameStage ivars activeUnit +112, activeWeapon +116, opponentUnit +120,
opponentWeapon +124.


## 2026-12-08 — correction: AI attack panel type is selected from opponentUnit.pilot, not activeUnit.pilot

The earlier attackerType description incorrectly attributed the
isPlayerControlled check to GameStage.activeUnit.pilot. The register trace
shows that the receiver is GameStage.opponentUnit.

In GameStage.showAttackPanelForAIAttack (Thumb 0x177d8–0x1788a):
- The method loads GameStage.opponentUnit from ivar +120.
- It sends pilot to that Unit.
- It sends Pilot.isPlayerControlled to the returned Pilot.
- YES calls FieldMapScreen.showAttackPanel:1.
- NO sends aiUsePsychicsOnCounterAgainstUnit:opponentWeapon:withWeapon:
  to GameStage.opponentUnit, targeting GameStage.activeUnit, then calls
  FieldMapScreen.showAttackPanel:2.

This changes the correct meaning of the two modes:
- Type 1 is the interactive response panel for an incoming AI attack whose
  target (opponentUnit) has a player-controlled Pilot. Evade / Defend and
  normal response-weapon selection are exposed to the player.
- Type 2 is the automatic response path when the target Unit's Pilot is
  not player-controlled. The counter-psychic AI decision is made on
  opponentUnit.pilot before the type-2 panel is shown; the three controls
  remain hidden.

The primary attacker is GameStage.activeUnit; the incoming target is
GameStage.opponentUnit. Type 1 does not mean that activeUnit is player-
controlled. This matches the type-1 selectWeapons branch: it selects the
opponentUnit's response weapon against activeUnit and writes
GameStage.opponentWeapon, while preserving the already selected primary
GameStage.activeWeapon.

The separate beginWithStage:attacker: binding still chooses allyStatus and
enemyStatus using Unit.isAllyUnit / Pilot.faction, not playerControlled.
For an ordinary enemy-versus-player encounter, the expected faction mapping
places the player-controlled opponentUnit in the ally panel and the AI
activeUnit in the enemy panel; a mission-specific faction check is still
needed before asserting that mapping universally.

This correction supersedes the earlier sentences stating that
showAttackPanelForAIAttack checks activeUnit.pilot.isPlayerControlled or
that type 1 is selected because the active Unit is player-controlled.

Evidence: GameStage.showAttackPanelForAIAttack Thumb 0x177d8–0x1788a;
opponentUnit ivar load +120 at 0x177f6 / 0x17822; pilot send at
0x1782a; isPlayerControlled send at 0x17832; type-1 showAttackPanel:
at 0x17848; type-2 aggregate selector send at 0x1786e and showAttackPanel:
at 0x1787e. GameStage.activeUnit +112, activeWeapon +116,
opponentUnit +120, opponentWeapon +124. Mach-O SHA-256:
495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148.


## 2026-12-08 — correction: no static caller found for showAttackPanelForAIAttack

The preceding type-1/type-2 notes correctly describe the implementation
inside GameStage.showAttackPanelForAIAttack, including its check of
opponentUnit.pilot.isPlayerControlled, but the stated caller from
GameStage.runNonPlayerTurn was a false positive.

A binary-wide selector-reference / instruction check found:
- The selector string showAttackPanelForAIAttack has one __objc_selrefs
  entry at 0x79f74.
- Its only PC-relative LDR reference is at Thumb 0x1df4a inside
  GameStage.runNonPlayerTurn.
- That load places the selector address in r1, but the following
  instructions at 0x1df4c–0x1df5a only write GameStage.opponentUnit and
  GameStage.opponentWeapon = -1. There is no objc_msgSend after the load;
  the register is not used as a message selector.
- The branch at Thumb 0x1df72–0x1df86 actually sends
  moveAsMovePattern: to the opponent Unit, with activeUnit as the
  argument, and then the method proceeds to maybeDoBattle.
- No direct BL/BLX to the method IMP at Thumb 0x177d9 was found.

Therefore the original binary contains a complete implementation of
showAttackPanelForAIAttack and its type-1/type-2 panel branches, but this
static audit has **not found a caller that invokes it**. In particular,
runNonPlayerTurn does not call it at the apparent 0x1df4a reference. Do
not claim that the ordinary NPC turn path opens a type-1 interactive
Evade/Defend panel or a type-2 AI setup panel on the basis of that method.

The reachable, directly verified player-initiated OpenMap attack path is
still type 0 through commandAttack / setAttackSetupMode and
FieldMapScreen.showAttackPanel:0. Type-1/type-2 behavior remains a
reverse-engineered dormant/externally-invoked path until an actual caller
or runtime invocation is established. The control-visibility table,
counter-weapon field behavior and method-internal argument mapping remain
valid as conditional behavior **if** those attackerType values are passed
to beginWithStage:attacker:.

This also downgrades the earlier statement that type 1 is a proven
interactive response to a normal incoming AI attack. The method would
select type 1 when called and opponentUnit.pilot.isPlayerControlled is
true; the call itself is not established by the current binary xrefs.

Evidence: selector ref 0x79f74; sole LDR at 0x1df4a; field stores
0x1df50 / 0x1df5a; moveAsMovePattern: send at 0x1df86;
maybeDoBattle send at 0x1df92; method body
GameStage.showAttackPanelForAIAttack 0x177d8–0x1788a.
Original ARMv7 Mach-O SHA-256:
495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148.


## 2026-12-08 — runNonPlayerTurn simulates high-index PP through forecast, then rolls flags back

The real GameStage.runNonPlayerTurn path (Thumb 0x1dc20–0x1df9e) has a
separate PP planning stage before its movement / final attack decision.
It calls GameStage.unit:mayUsePP:minWill:expectation: for the active Unit
and multiple high-index PP candidates. The method is a forecast simulation,
not an activation callback.

### Exact GameStage call sites

The current active Unit is passed as the Unit argument; the map's
battleExpectation: result is passed as the expectation buffer. The calls
are:

- PP **9**, minimum Will **110**: objc_msgSend at 0x1de72.
- PP **10**, minimum Will **110**: objc_msgSend at 0x1de92.
- PP **12**, minimum Will **125**: objc_msgSend at 0x1deaa.

The expectation is first created by Map.battleExpectation: at
0x1de58. The first call can update the expectation buffer; the later
candidate calls receive the current buffer, allowing the candidates to be
compared in sequence.

### Simulation inside unit:mayUsePP:minWill:expectation:

GameStage.unit:mayUsePP:minWill:expectation: (Thumb
0x1d980–0x1da3c) does this:

1. Resolve the supplied Unit's Pilot.
2. Ask Pilot.canUsePP: for the requested index.
3. Read Pilot.willPower and reject when it is not greater than the
   supplied minWill threshold.
4. Call Pilot.tempActPP: for the candidate index.
5. Recalculate Map.battleExpectation: for the same Unit with that
   temporary PP flag active.
6. Call Pilot.cancelTempActPP: for the same index regardless of whether
   the candidate forecast improved.
7. Compare the candidate expectation against the caller's current
   expectation. If improved, copy the candidate struct into the caller's
   expectation buffer and return YES; otherwise return NO.

The method does not call Pilot.activatePP:. Its temporary selection is
always cancelled before return. The YES result means the forecast was
improved and the output expectation was replaced; it does not mean the PP
remains active or that Will was charged.

### Keep this separate from the later battle-ability AI selector

This planning method is distinct from the later
Unit.aiUsePsychicsAgainst:opponentWeapon:withWeapon: call in
runNonPlayerTurn (Thumb 0x1df44). That later selector uses the generic
temporary PP0–PP4 battle-ability methods to prepare the actual participant
flags for battle calculations. Do not model PP9/10/12 candidates from
unit:mayUsePP:minWill:expectation: as persistent battle PP selections.

Evidence: runNonPlayerTurn 0x1dc20–0x1df9e; Map.battleExpectation:
0x9938 onward; GameStage.unit:mayUsePP:minWill:expectation:
0x1d980–0x1da3c; PP call sites 0x1de72 (9), 0x1de92 (10),
0x1deaa (12); Pilot.tempActPP: 0xcd10–0xcd52;
Pilot.cancelTempActPP: 0xb7c0–0xb7da.
Original Mach-O SHA-256:
495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148.


## 2026-12-08 — correction: mayUsePP cancels the forecast probe, then re-activates an accepted PP

Correction to the previous description of GameStage.unit:mayUsePP:minWill:expectation:.
The method does cancel the temporary candidate immediately after calculating
its trial expectation, but on a strict improvement it then calls
Pilot.tempActPP: a second time before copying the candidate expectation into
the caller's buffer and returning YES.

Exact order from Thumb 0x1d980–0x1da3c:
1. Check Pilot.canUsePP: for the candidate index.
2. Check willPower > minWill.
3. Call Pilot.tempActPP: to enable the candidate for the trial.
4. Calculate the candidate Map.battleExpectation:.
5. Call Pilot.cancelTempActPP: to remove the trial flag.
6. Compare the candidate score to the accepted expectation.
7. If candidate score is strictly greater, call Pilot.tempActPP: again,
   copy the candidate 28-byte result into the supplied expectation buffer
   and return YES.
8. Otherwise return NO with that candidate inactive.

Therefore this is a probe + conditional persistent-selection operation,
not an unconditional probe rollback. A rejected candidate is rolled back;
an accepted candidate remains selected in the Pilot's temporary PP flags.

The caller's short-circuit / chaining behavior is:
- PP9 is attempted first. If it returns YES, runNonPlayerTurn branches
  around the PP10 and PP12 calls; accepted PP9 stays active.
- If PP9 returns NO, PP10 is attempted.
- PP12 is then attempted against the current accepted expectation. If PP10
  returned YES, its PP flag remains active while PP12 is temporarily probed,
  so the PP12 Map expectation includes the accepted PP10 effect plus the
  trial PP12 effect. PP12 itself is likewise left active only if it strictly
  improves the expectation.
- If PP10 returns NO, PP12 tests against the previous accepted expectation
  with PP10 inactive.

This matches the recovered headless sequence: PP9 success short-circuits;
otherwise PP10 can persist into the PP12 evaluation; accepted PP12 can
remain active for the downstream AI decision/battle path. The earlier
statement that the helper always cancels the temporary selection before
return is superseded.

Evidence: mayUsePP body 0x1d980–0x1da3c; temporary-on call
0x1d9c8; trial expectation 0x1d9dc; temporary-off call 0x1d9ec;
accepted re-activation call 0x1da0c; return YES at 0x1da24;
runNonPlayerTurn PP9 branch 0x1de72–0x1de7e, PP10 call 0x1de92,
PP12 call 0x1deaa. Original Mach-O SHA-256:
495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148.


## 2026-12-08 — live runNonPlayerTurn psychic call receiver and argument ownership distinguished from dormant type-2 panel method

The actually executed call in GameStage.runNonPlayerTurn at Thumb
0x1df32–0x1df44 sends Unit.aiUsePsychicsAgainst:opponentWeapon:withWeapon:
to the **GameStage.activeUnit** receiver. Its explicit arguments are:

| ABI location | Native value |
|---|---|
| r2 / first explicit argument | selected target Unit (the Map.battleExpectation opponent) |
| r3 / second explicit argument | selected target's counter-weapon slot (expectation +0x18), named opponentWeapon |
| stack argument 0 / third explicit argument | activeUnit's selected weapon slot (expectation +0x08), named withWeapon |

The active Unit is therefore the psychic decision-maker; the selected
Map opponent is its target. The aggregate routine evaluates the active
Unit's Veto, Aim, Strengthen and conditional Elude/Fortify decisions with
the actual selected incoming and own weapon values.

Immediately after that call, runNonPlayerTurn stores the selected target
into GameStage.opponentUnit (+120), stores **-1** into
GameStage.opponentWeapon (+124), then proceeds to maybeDoBattle. The
opponent weapon candidate is therefore consumed by the AI defensive-PP
decision but is not retained as Battle.counterWeapon on this automatic
NPC attack path. The eventual Battle has the active Unit's selected
primary weapon and a no-counter sentinel.

This orientation is the reverse of the implementation inside
GameStage.showAttackPanelForAIAttack's false branch: if that method were
called, it would send aiUsePsychicsOnCounterAgainstUnit: to opponentUnit,
target activeUnit. But the method's selector is merely loaded at
0x1df4a in runNonPlayerTurn and never messaged; no caller was found. Do not
attribute the live runNonPlayerTurn call's receiver/arguments to the
dormant AI-attack-panel method.

The separate aiUsePsychicsAgainst: call at 0x1df44 is a genuine message
send; the apparent showAttackPanelForAIAttack reference at 0x1df4a is a
selector-address load followed by direct ivar stores, not an Objective-C
call.

Evidence: runNonPlayerTurn call frame 0x1df32–0x1df5a; Map report selected
weapon fields +0x08 / +0x18; activeUnit ivar +112, opponentUnit +120,
opponentWeapon +124; Unit.aiUsePsychicsAgainst:opponentWeapon:withWeapon:
0x28024–0x280c4; showAttackPanelForAIAttack 0x177d8–0x1788a.


## 2026-12-08 — live PP5 Full Force call site occurs only on the selected-opponent branch

The existing Unit(Battle).aiUseFullForce implementation at Thumb
0x293c0 is called by the live GameStage.runNonPlayerTurn method, not just
by a headless adapter.

At Thumb 0x1deae the method reads the selected-opponent slot retained from
the accepted Map.battleExpectation report and tests it for nil:
- If nil, it branches directly to the targetless Map.moveAsMovePattern:
  path at 0x1df5e / 0x1df72. The PP5 Full Force call is skipped.
- If non-nil, it loads the aiUseFullForce selector reference at the LDR
  instruction 0x1deb8, resolves GameStage.activeUnit as the receiver and
  sends objc_msgSend at **0x1debe**. The Unit method checks canUsePP:5,
  calculates the modulo-10 probability and calls Pilot.activatePP:5
  when accepted.
- Only after this call does runNonPlayerTurn write the accepted
  expectation's primary weapon index to GameStage.activeWeapon at
  **0x1deca**, then continue into optional movement / focus and the
  actual opponent-weapon psychic evaluation.

The PP5 decision is consequently conditional on a selected Battle opponent.
A targetless actor does not perform the Full Force roll before moving via
MovePattern. When PP5 succeeds, it is a committed Pilot.activatePP:5
operation, unlike PP9/PP10/PP12 which use the temporary probe / conditional
re-activation helper. It is an actual PP activation before the later
Veto/Aim/Strengthen/Elude-Fortify temporary selection sequence.

Evidence: GameStage.runNonPlayerTurn nil-opponent gate 0x1deae–0x1deb2;
selector LDR 0x1deb8 and objc_msgSend 0x1debe;
activeWeapon store 0x1deca; Unit(Battle).aiUseFullForce
0x293c0–0x2944a; Pilot.activatePP: selector ref 0x79fa4.


### PP5 Full Force committed activation uses the ordinary Will accumulator

Unit(Battle).aiUseFullForce only attempts the PP when Pilot.canUsePP:5
returns true. On a successful modulo-10 roll it calls Pilot.activatePP:5.
This is the committed activation path, not Pilot.tempActPP:.

Pilot.activatePP: (Thumb 0xbe04–0xbec0) routes ordinary PP indices through
its normal flag/cost branch. For PP5, the native sequence:
1. Calls the Pilot's PP eligibility/level path with index 5.
2. Sets the corresponding active-PP byte.
3. Calls AbilityManager.abilityCost: with index 5.
4. Negates the returned cost and sends it to
   Pilot.accumulateWillPowerChange:.

The accumulated normal PP5 cost therefore enters the same WillPowerChange
accumulator later handled by the ordinary turn Will flush. This differs
from PP9/PP10/PP12, whose accepted candidates remain temporary flags set by
tempActPP: and whose separate AbilityManager cost loop is
Pilot.consumeTempActPPsCost. The normal finishTurn route does call the
ordinary WillPowerChange flush; it does not thereby establish execution of
the separate temporary-PP cost loop.

For clarity, the NPC selected-opponent PP flow has two different kinds of
committed PP state:
- PP5 Full Force: ordinary activatePP: path and ordinary Will accumulator.
- Accepted PP9/PP10/PP12: temporary selection flags retained by the
  probe/strict-improvement helper; separate temporary-cost settlement
  caller remains unresolved after ordinary Battle completion.

Evidence: Unit(Battle).aiUseFullForce 0x293c0–0x2944a;
Pilot.activatePP: 0xbe04–0xbec0; AbilityManager.abilityCost:
selector reference 0x79??? (resolved in the method literal pool);
Pilot.accumulateWillPowerChange: call in activatePP: at 0xbeb4;
GameStage.finishTurn 0x1da60–0x1dbb0.


## 2026-12-08 — correction: Pilot.activatePP: charges PP5 through adjustWillPower:, not the WillPowerChange accumulator

Correction to the immediately preceding PP5 cost note. The ARMv7 body of
Pilot.activatePP: (Thumb 0xbe04–0xbec0) does **not** call
accumulateWillPowerChange:. Its ordinary PP branch loads the
adjustWillPower: selector and, after obtaining the ability cost, sends
Pilot.adjustWillPower: with the negated cost.

The exact sequence at the end of the ordinary PP branch is:
- 0xbe9a–0xbea8: obtain AbilityManager.abilityCost: for PP index 5;
- 0xbeac: restore the adjustWillPower: selector reference (selref
  0x79478);
- 0xbeae: negate the returned ability cost;
- 0xbeb2–0xbeb4: send adjustWillPower: to the Pilot.

Pilot.adjustWillPower: (Thumb 0xcca4–0xccfc) applies the signed delta
directly to the Pilot's WillPower ivar after its two eligibility guards,
then clamps the result according to the native upper/lower limits. This is
an immediate Will mutation, not a pending WillPowerChange accumulator entry.

Therefore PP5 Full Force, when accepted by Unit.aiUseFullForce, is charged
immediately by Pilot.activatePP:5 through adjustWillPower:. It does not
depend on the ordinary GameStage.finishTurn triggerWillPowerChange: flush.

This remains distinct from accepted PP9/PP10/PP12 candidates: those use
Pilot.tempActPP: and leave temporary selection flags active. Their separate
AbilityManager cost settlement is Pilot.consumeTempActPPsCost, whose
normal Battle-screen caller remains unresolved as recorded above.

This correction supersedes the prior statement that PP5's ordinary
activatePP: cost enters accumulateWillPowerChange:.

Evidence: Pilot.activatePP: 0xbe04–0xbec0; abilityCost: selref
0x7988c; adjustWillPower: selref 0x79478; Pilot.adjustWillPower:
0xcca4–0xccfc; Unit(Battle).aiUseFullForce 0x293c0–0x2944a.


## 2026-12-08 — live NPC PP order: accepted PP9/10/12 precede PP5; PP5 Will deduction precedes PP0–PP4 decisions

The instruction order in the real selected-opponent runNonPlayerTurn path
establishes a consequential interaction between the two PP groups:

1. The accepted Map expectation is used for PP9 / PP10 / PP12 probes at
   Thumb 0x1de72, 0x1de92 and 0x1deaa. An accepted candidate is reactivated
   by unit:mayUsePP:minWill:expectation: after its trial cancellation and
   remains set; PP9 success short-circuits the later PP10/PP12 calls, while
   PP10 success persists into the PP12 comparison.
2. If the Map expectation has an opponent, runNonPlayerTurn sends
   aiUseFullForce to activeUnit at 0x1debe. On a successful probability roll,
   Full Force calls Pilot.activatePP:5.
3. Pilot.activatePP:5 obtains AbilityManager.abilityCost: and sends the
   negative cost to Pilot.adjustWillPower: (Thumb 0xbe04–0xbec0, cost call
   0xbe9a–0xbeb4). adjustWillPower: mutates the Pilot's current Will
   immediately (Thumb 0xcca4–0xccfc); it is not merely an accumulator write.
4. Only later, after weapon write and the movement/focus branch, the live
   runNonPlayerTurn sends aiUsePsychicsAgainst:opponentWeapon:withWeapon:
   to the active Unit at 0x1df44. This aggregate makes the PP4 Veto, PP0
   Aim, PP2 Strengthen and conditional PP1/PP3 Elude/Fortify decisions.

The PP9/10/12 accepted temporary flags therefore exist before the PP5
activation. PP5's direct Will reduction occurs before the PP0–PP4 decision
helpers run. Those later helpers use current Pilot.canUsePP: (WillPower > 49,
learned PP level > 0, ppDisabled false) and additional Will / attackType
thresholds; their temporary additions can consequently be affected by
the reduced post-PP5 Will. This is a confirmed ordering dependency, not a
claim that PP5 always pushes Will below 50 or always prevents a later PP.
The exact consequence for a Pilot depends on its current Will and PP5's
AbilityManager cost.

This order also separates two kinds of PP state at the point of battle:
accepted PP9/10/12 are temporary flags left by the forecast-improvement
helper; successful PP5 is an ordinary activated PP whose cost has already
been applied; PP0–PP4 are selected afterward through the AI tactical
temporary-PP helpers. The unresolved caller for
Pilot.consumeTempActPPsCost remains a separate post-Battle issue.

Evidence: PP9/10/12 calls 0x1de72 / 0x1de92 / 0x1deaa;
PP5 selector send 0x1debe; activeWeapon store 0x1deca;
psychic selector send 0x1df44; mayUsePP helper
0x1d980–0x1da3c; Pilot.canUsePP: 0xbf00–0xbf3e;
Pilot.activatePP: 0xbe04–0xbec0; Pilot.adjustWillPower:
0xcca4–0xccfc; aiUsePsychicsAgainst:opponentWeapon:withWeapon:
0x28024–0x280c4.


## 2026-12-08 — resume checkpoint: conditional BattleSetup type-1 path vs live NPC PP route

### BattleSetup / type 1 boundary
The panel implementation is internally clear but its entry selector
GameStage.showAttackPanelForAIAttack has no proven static caller. The only
apparent selector reference in runNonPlayerTurn is an LDR whose value is
never sent; the actual message there is moveAsMovePattern:. If the panel is
invoked with attackerType 1, selectWeapons / selectWeapon operate on
GameStage.opponentWeapon (response/counter weapon) and leave the previously
selected GameStage.activeWeapon (primary attack) unchanged. The buttons
Evade/Defend commit -2/-3 to opponentWeapon; an ordinary type-1 weapon
selection writes the selected nonnegative counter slot. These are
conditional method semantics, not proof of a normal reachable UI path.

### Live runNonPlayerTurn selected-opponent path
The actual NPC route is separate: after accepted Map expectation and PP
9/10/12 candidates, it calls Unit.aiUseFullForce on GameStage.activeUnit
only when an opponent exists. A successful PP5 uses Pilot.activatePP:5,
which applies its cost immediately via Pilot.adjustWillPower:. Next, after
the movement/focus portion, it sends aiUsePsychicsAgainst:opponentWeapon:withWeapon:
to activeUnit with the selected opponent as target, the opponent's
counter-weapon candidate as opponentWeapon, and the active Unit's own
weapon as withWeapon. The selected opponent is then stored in
GameStage.opponentUnit and GameStage.opponentWeapon is explicitly set to
-1 before maybeDoBattle. The dormant showAttackPanelForAIAttack type-1
selector is not part of this live route.

### Temporary PP and remaining unknown
PP9/10/12 trial flags are cancelled after each forecast, then reactivated
only when the candidate strictly improves; PP9 success short-circuits
PP10/PP12, otherwise accepted PP10 remains active during PP12 evaluation.
Successful PP5 immediately reduces Will before the PP0–PP4 tactical
temporary-PP choices, so their later canUsePP / Will thresholds see the
post-PP5 current Will. Accepted temporary flags feed battle calculations.
The internal Battle.finishBattle method contains the separate
consumeTempActPPsCost loop, but normal showBattleAnimation →
battleSceneFinished → finishTurn has no identified caller for that method;
do not claim guaranteed temporary-PP Will settlement after every ordinary
battle.

This checkpoint consolidates and supersedes prior tentative type-1/type-2
reachability claims and the earlier PP5 accumulator description. Weighted
project progress is unchanged; this is static original ARMv7 research, not
a new runtime implementation. Binary SHA-256:
495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148.
