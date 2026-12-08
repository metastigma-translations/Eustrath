# Eustrath — project status and cross-chat handoff

**Status snapshot:** 2026-12-08  
**Overall port completion:** **37.5% (weighted estimate; 38% rounded)**
**Documentation coverage:** **71.2% (weighted estimate; 71% rounded)** — tracked independently from port completion  
**Current development target:** native C++17/SDL3 Windows/Linux executable slice, alongside headless-core completion  
**Canonical roadmap:** [ROADMAP.md](ROADMAP.md)  
**Runtime evidence and limitations:** [HEADLESS_RUNTIME.md](HEADLESS_RUNTIME.md)  
**Player-turn UI and command callback evidence:** [PLAYER_TURN_HANDOFF.md](PLAYER_TURN_HANDOFF.md), [FOCUSED_MAP_UI_STATE.md](FOCUSED_MAP_UI_STATE.md), [PLAYER_ACTION_COMMANDS.md](PLAYER_ACTION_COMMANDS.md), [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md)
**Original source archives and executable:** [SOURCE_MATERIALS.md](SOURCE_MATERIALS.md) — files already supplied by the user; retrieve from the Library instead of requesting another upload.

## Persistent source-file handoff

The original `Eustrath HD.7z` archive and extracted `Eustrath HD` Mach-O executable have already been supplied and are retained in the user's Library. Their exact names, byte sizes, SHA-256 hashes, verified Mach-O architecture, and retrieval procedure are recorded in [SOURCE_MATERIALS.md](SOURCE_MATERIALS.md). Before any future request for source material, check that inventory and retrieve the existing Library item. **Do not ask the user to upload these files again.** Keep the proprietary executable/archive out of Git; commit only source provenance, hashes, disassembly findings, and reproducible analysis notes.

## Overall progress calculation

The overall percentage measures progress toward a portable, playable game on the planned targets (Windows/Linux first, Android afterward). It is not the percentage of source-analysis tasks or unit tests completed.

| Stage | Scope | Project weight | Stage completion | Weighted contribution |
|---|---|---:|---:|---:|
| 0 | Preserve and characterize original evidence | 5% | 86% | 4.3 points |
| 1 | Formalize data formats and portable schemas | 10% | 75% | 7.5 points |
| 2 | Reconstruct the headless game core | 40% | 63.60% | 25.44 points |
| 3 | Windows/Linux desktop prototype | 30% | 1% | 0.30 points |
| 4 | Android platform port | 15% | 0% | 0 points |
| **Total** | | **100%** | | **37.54 → 37.5 → 38%** |

Formula: sum(`stage weight × stage completion`). Round the final result to the nearest whole percentage point. Keep the stage weights fixed unless the project scope itself is deliberately revised; record any such change here and explain it.

## Documentation coverage — separate progress metric

**Current documentation coverage: 71.2% (71% rounded).** This is separate from the **37.5% port completion** above. In particular, Stage 3's **1%** is the implementation progress of the Windows/Linux desktop prototype, **not** the documentation percentage.

A project work area receives documentation credit only when its current state is recorded with the relevant source/evidence or derivation, the observed behavior or interface, and explicit limitations/open questions. A code change, test count, number of pages, file size, or an unsupported assumption does not earn credit by itself. The percentages below are engineering estimates of how much of each stage's required behavior and evidence is durably documented; they are not automatically copied from the implementation percentages.

For a comparable project-wide roll-up, documentation uses the same fixed stage weights as the port calculation above, but has its own independent completion values:

| Stage | Documentation scope | Project weight | Documentation coverage | Weighted contribution | Main remaining documentation gaps |
|---|---|---:|---:|---:|---|
| 0 | Original evidence, archive, executable and provenance | 5% | 95% | 4.75 points | Complete hash/provenance inventory for every investigated input |
| 1 | Scenario/map formats, parser, metadata and portable schemas | 10% | 95% | 9.50 points | Exact Stage38 equipability-marker consumer; unobserved value domains beyond the 57-file corpus; remaining raw-directive runtime semantics |
| 2 | Headless runtime, game rules, combat, AI, turns and map UI | 40% | 92% | 36.80 points | Remaining NPC weapon/defend policy, unresolved callback branches, broader mission outcomes and complete early-mission integration |
| 3 | Native Windows/Linux client, build, input, rendering and media | 30% | 67% | 20.10 points | Full gameplay loop, complete input/UI behavior, original art payloads, audio codec/sample characteristics and runtime playback verification, save/load and release/platform details |
| 4 | Android platform adapter and device integration | 15% | 0% | 0 points | Android-specific architecture, input/lifecycle/media integration and validation documentation not started |
| **Total** | | **100%** | | **71.15 → 71.2 → 71%** | |

Formula: sum(`stage weight × documentation coverage`). Keep these stage weights fixed. Re-score a stage only when a requirement is documented to the evidence standard above, or when newly discovered scope changes the denominator; explain any denominator change here. Explicitly recording an unresolved limitation counts as documentation of that limitation, but it does not count as completion of the underlying game feature.



### Why Stage 2 is 63.60%, not the raw checklist ratio

The roadmap currently has 80 of 87 Stage 2 checkboxes complete (about 92.0%). That is useful task tracking, but it overstates completion of the game core because checklist entries are not equal in size and do not prove that the systems work together as a playable mission.

The Stage 2 estimate uses these functional work areas:

| Headless-core work area | Stage 2 weight | Completion | Basis |
|---|---:|---:|---|
| Portable runtime state and native data tables | 10% | 100% | Core records and extracted UnitInfo, PilotInfo, item, upgrade-limit, weapon, and terrain data are present. |
| Scenario parsing, conditionals, event collection and dispatch | 15% | 90% | Verified grammar, predicates, collectors, queue, flush, and actions are implemented; some noun/predicate/value forms remain unsupported. |
| Unit, pilot, item, stat, and scenario state transitions | 20% | 96% | Existing Unit/Pilot transitions are now reached from player repair and selected-PP callbacks as well as AI helpers; remaining stage-specific transitions and broader scenario outcomes are incomplete. |
| Map, terrain, mobility, and logical movement | 15% | 81% | Native field costs, occupancy, queue order, path decoding, `#move`, and `#place` are modeled; focused player movement now reaches native mobility validation, backpointer route application, `didMove`, and the UnitMoved callback. Additional collision/terrain cases and mission-wide movement integration remain. |
| Combat, AI, real time, full turn loop, win/lose evaluation | 25% | 35% | Ordinary Tianerx Optimus primary/counter combat and event-Battle paths are composed, as are the NPC runNonPlayerTurn branches through maybeDoBattle and one integrated NPC finishTurn/result-presentation lifecycle. The player command path covers commandAttack → BattleSetup weapon/counter selection → counter-psychic temporary PP decisions → delayed engageBattle / maybeDoBattle → manually stepped processProvoking / finishedProvoking → enterBattle / Battle.showBattleScene → primary result/resource handling and battleSceneFinished signaling. commandFinishTurn is composed through GameStage.finishTurn accounting, turn-results display/wait, user-touch signal, result-panel hide and final scene-event flush. Both player area branches now run end-to-end: generic Mass Attack IDs1–6 use the selected view-owned AttackArea; Arch Thunder ID0 uses the FieldMapScreen-owned focusCell, MapEffectView aim overlay and dedicated native producer. Both queue ordered target results, consume weapon resources once, call finishAreaAttack, complete active-Unit turn accounting, wait for user touch and finish the result/event presentation. The non-player generic area branch retains the separate AI nil-target scorer. Player movement, ordinary repair, PP11 Heal and PP callbacks are connected. Remaining NPC defend/ordinary-attack policy, real worker/main-thread scheduling, rendered UI/audio and broader victory/defeat rules remain incomplete. The 35% estimate recognizes both player area-weapon UI/result paths through final presentation, but not a complete player mission. |
| Complete early-mission integration and deterministic replay | 15% | 0% | The Stage01 opening setup is verified, but a complete mission has not yet been executed headlessly from start to win/lose with deterministic regression coverage. |

These are explicit engineering estimates, not measured percentages emitted by the software. Raise them only when behavior is implemented and supported by original-binary evidence, focused tests, and integrated scenario validation. Do not count a parser or helper as a finished subsystem when its native caller, required branches, or end-to-end integration are still missing.

### Progress change record

- **2026-12-08 — Original audio resource formats recovered from Mach-O.** Traced `ScriptInterpreter.backgroundMusicCommand` → `GameStage.setBackgroundMusic:` / `GameStage.playMusic` → `SoundManager.playBgmNamed:` → `playMusicNamed:repeat:`. The method concatenates the literal `Music_` and supplies literal `m4a` to `NSBundle.mainBundle pathForResource:ofType:`, then initializes `AVAudioPlayer` from the returned file URL. The named SFX route `playSoundNamed:` → `cachedSoundDataNamed:` → `soundDataNamed:` supplies literal `wav` to the same bundle lookup and loads the file as `NSData`. This proves the exact requested names `Music_<BGM-id>.m4a` and `<SFX-name>.wav`, including the seven observed BGM symbols and six `#playsound` names. Internal codecs/sample properties remain unknown because media payload bytes are absent. Added `MEDIA_RESOURCE_FORMAT.md` and linked it from the asset/native-client docs. Stage 3 documentation coverage rises from 65% to 67%; overall documentation coverage rises from 70.6% to **71.2% (71% rounded)**. **Port completion remains 37.5%**; no runtime playback implementation change.


- **2026-12-08 — Stage38 `equipable=false` selector cross-check.** Disassembled `ItemListViewController.showEquipablePane` (Thumb body `0x326cc–0x3270a`) and confirmed it only plays sound `0x16` then schedules `UpgradePanel.selectEquipmentsTab` on its `panel` property (type `UpgradePanel`, offset +132). The paired `showEnhancingPane` schedules `selectExpendablesTab`; `UpgradePanel` exposes separate equipment/expendable list controllers. The UI selector has no Unit argument and does not read script attributes. The native `Unit.setAttribute:value:withInterpreter:` dispatch body (`0x7694–0x7cda`) contains no `equipable` branch/key. Thus this similarly named UI method is **not** evidence for the two Stage38 assignments; their exact consumer/visible effect remains unresolved. Findings recorded in `SCRIPT_SEMANTICS.md`. Analysis only; port remains **37.5%**, documentation coverage remains **70.6%**.


- **2026-12-08 — Stage 1 data-format documentation expanded.** Added the NIBArchive byte-level specification and reproducible 42-file image-resource index; the 240 object-level placeholders, 173 direct filenames and 361 consumer edges; the `.fd` grid specification and all 37 native fieldType rows; typed `.isn` reference/header forms; a lossless speaker/choice prefix parser; all 20 verified `#set` attribute branches and compound movepattern forms; and the implemented attribute-qualified `#if` semantics. Stage38 `equipable=false` remains explicitly bounded as an unresolved UI-facing marker. Stage 1 documentation coverage is revised from 90% to 95%; overall documentation coverage rises from 70.1% to **70.6% (71% rounded)**. **Port completion remains 37.5%**; this is documentation work, not new runtime implementation.


### Documentation baseline — separate metric established

- Established a separate documentation-coverage metric at **70.1% (70% rounded)**, independent of **37.5% port completion**.
- The 1% previously shown for Stage 3 is explicitly the native desktop implementation estimate, not documentation coverage.
- Fixed documentation stage scores: Stage 0 **95%**, Stage 1 **90%**, Stage 2 **92%**, Stage 3 **65%**, Stage 4 **0%**. The project stage weights remain **5/10/40/30/15**; weighted total is **70.05%**.
- The scoring rule requires durable evidence/derivation, observed behavior/interface and explicit limits. Page count, code existence and unsupported guesses do not count.
- Future updates must report both metrics and only change the documentation score when a stage's documented evidence coverage changes, or the documented project scope/denominator is explicitly revised.


- **2026-12-08 — Touch responder forwarding boundary closed.** Inspected complete Thumb bodies for all four MapTouchView touch-phase overrides: `touchesCancelled:` (0x15dc8–0x15e00), `touchesBegan:` (0x15e1c–0x15e5a), `touchesEnded:` (0x15f38–0x16010), and `touchesMoved:` (0x16044–0x161c6). None calls `objc_msgSendSuper2`; `awakeFromNib` (0x15e98) does call super at 0x15eae. The four input overrides therefore handle their callbacks locally and communicate through the explicit MapUiController callbacks rather than calling UIView's default responder-forwarding implementation. This agrees with the NIB's full-screen MapTouchView and non-interactive image/effect/label children. Full ranges and UIKit reference are recorded in [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). Analysis-only; weighted progress unchanged (**37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**).

- **2026-12-08 — Full-screen MapTouchView hit-test surface established from NIB geometry/flags.** FieldMapScreen.nib archives root UIView #7 and MapTouchView #65 with identical bounds **1024×768** and center **(512,384)**; MapTouchView also has `UIMultipleTouchEnabled = true` and `UIClipsToBounds = true`. Its full-size field UIImageView #3 and MapEffectView #14 both set `UIUserInteractionDisabled = true`; the stage-time UILabel #54 (50×18 at center (386,9)) is also non-interactive. This confirms that the image/effect layers are display children while MapTouchView is the full-screen touch front-end. Details saved in [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). Analysis-only; weighted progress unchanged (**37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**).

- **2026-12-08 — Complete 14-connection outlet inventory for FieldMapScreen.nib recorded.** Resolved all `UIRuntimeOutletConnection` objects against their NSString labels and source/destination object refs. The inventory includes File's Owner.view (#17), fieldView (#25), effectView (#30), titlePanel (#49), fieldInfoController (#50), stageTimeLabel (#55), touchView (#60), pilotStatusPanel (#40), unitStatusPanel (#15), systemPanel (#64), plus the reverse references SystemPanel.fieldScreen (#4), PilotStatusPanel.gameScreen (#27), UnitStatusPanel.gameScreen (#57), and MapTouchView.mapScreen (#53). This confirms the two-way touch-screen link and the panel back-references without relying on class-name guesses. Full object IDs are saved in [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). Analysis-only; weighted progress unchanged (**37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**).

- **2026-12-08 — Multi-touch callback transition matrix reconstructed from the NIB flag and native handlers.** Because FieldMapScreen.nib explicitly enables `UIMultipleTouchEnabled` on MapTouchView #65, both single-touch and multi-touch began callbacks are relevant. When two fingers begin in separate callbacks, each began-set can contain one changed touch: the second callback therefore re-runs `startTrackingSingleTouch:`, overwrites origin/lastPosition and clears `inDrag` without `dragEnded`. When two fingers begin in one callback set, count 2 is stored and tracking initialization is skipped; the pre-drag moved path cannot lower the saved count, and the no-drag ended path consequently suppresses tap. If a two-touch began callback occurs during an active drag, `inDrag` remains set but subsequent moved callbacks are gated by saved count 2; an ended callback with drag still active uses `anyObject` and sends the terminal drag callback. Separate-vs-coalesced behavior and absence of touch-identity/allTouches tracking are fully recorded in [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). This remains static reverse-engineering; no device trace or implementation change. Weighted progress unchanged (**37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**).

- **2026-12-08 — NIB property confirms MapTouchView multi-touch is enabled.** Parsed the actual `FieldMapScreen.nib` NIBArchive: object #65 is the `MapTouchView` UIClassSwapper (`UIOriginalClassName = UIView`) and has explicit `UIMultipleTouchEnabled = true` and `UIClipsToBounds = true`; root view #7 also sets multiple-touch true. This closes the remaining configuration question from the touch-callback checkpoint. Combined with `touchesBegan:` at Thumb `0x15e1c`, a separately delivered second-finger began callback can have a set count of one and therefore call `startTrackingSingleTouch:` again, replacing the baselines and clearing `inDrag` while the first touch may remain down. If multiple fingers begin in a single callback set, its count exceeds one and that initialization path is skipped. Full NIB object/property data and callback consequences are now in [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). Analysis-only; weighted progress unchanged (**37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**).

- **2026-12-08 — Exact `touchesMoved:` state machine and UIKit callback-set semantics documented.** In the non-drag path (Thumb `0x1605e–0x16138`), the method reads `[touches count]`; if saved `numTouches` is zero and the set count is one it initializes tracking, otherwise it raises the saved count only when the new callback set is larger. It never lowers that value in this path. It then proceeds only for saved count == 1, tests squared displacement against 144.0, sets `inDrag`, and sends the first full displacement. In the active-drag path (`0x1613a–0x161b2`), it does not call `count` at all; it gates on the saved count and advances `lastPosition` only when cached `relativeDrag` is true. Updated the interpretation: UIKit's `touches` parameter is a phase-specific callback set, not `UIEvent.allTouches`; therefore `numTouches` is not proven to be a count of all fingers currently down. Whether this view receives additional-finger callbacks remains open until its multiple-touch configuration is verified. Full instruction ranges and conditional consequences are recorded in [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). Analysis-only; weighted progress unchanged (**37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**).

- **2026-12-08 — Touch callback state checkpoint saved before continuing multi-touch analysis.** Corrected the earlier overbroad cancellation note: `touchesBegan:` always overwrites `numTouches` with the supplied touches-set count, but only the exactly-one branch calls `startTrackingSingleTouch:` and clears `inDrag`. The original `touchesCancelled:` path only emits zero `dragBy:` + `dragEnded` when `inDrag == YES && numTouches == 1`; it does not call `resetTracking` or clear either state field. By contrast, `touchesEnded:` reaches `resetTracking` after processing its terminal path. Confirmed facts are now written in [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md); detailed `touchesMoved:` count-update ordering and the multi-touch transition matrix remain explicitly open, not guessed. This is analysis-only; weighted progress unchanged (**37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**).

- **2026-12-08 — MapTouchView controller binding traced from NIB outlet through awakeFromNib; input wiring closed.** Decoded `FieldMapScreen.nib` (69 objects, 45 keys, 215 values, 12 classes; 14 outlet connections). The NIB connects File's Owner.touchView to MapTouchView object #65 and MapTouchView.mapScreen back to the File's Owner (#56); it has no `uiController` outlet. Original `MapTouchView.awakeFromNib` at Thumb `0x15e98` calls `resetTracking`, reads its mapScreen ivar (+36), sends `uiController` (selref `0x79d54`) to the FieldMapScreen, then passes that object to `setUiController:` (selref `0x79d58`). The `FieldMapScreen.uiController` getter (IMP `0x2eec9`, body `0x2eec8`) reads ivar +212; `FieldMapScreen.initWithNibName:bundle:` has already stored the newly allocated `OpenMapUiController` in that exact ivar. The MapTouchView setter then stores the controller at +40 and caches its `wantsRelativeDrag` result at +60. This resolves the actual NIB → controller → touch-view setup rather than attributing it to a nonexistent NIB outlet or viewDidLoad assignment. Full object IDs, connection records, selector references and instruction sequence: [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). Analysis-only; weighted progress remains **37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**.

- **2026-12-08 — dyld bind stream fully accounts for external Objective-C classrefs, including UIView; no weighted progress re-score.** Reparsed the original ARMv7 Mach-O regular bind stream (`LC_DYLD_INFO_ONLY`, file offset `0x91000`, size `0xb84`) against all 138 slots in `__DATA,__objc_classrefs` (VA `0x7b244`, size `0x228`). The on-disk section has 89 nonzero local pointers and 49 zero words, with all 49 zero slots accounted for by regular dyld bind actions; no unexplained zero remains. In particular slot `0x7b27c` is zero in the file but dyld binds it to `_OBJC_CLASS_$_UIView`, library ordinal 2, which resolves to UIKit by the `LC_LOAD_DYLIB` order. The direct in-image refs to FieldMapScreen (`0x7b2e4` → `0x782e8`) and OpenMapUiController (`0x7b3b4` → `0x78e50`) remain separately verifiable; no local classref or external bind identifies FocusedMapUiController, whose indirect construction remains unresolved rather than disproven. The full accounting, file-vs-VM address distinction and representative framework bindings are recorded in [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). Analysis-only; weighted score unchanged: **37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**.

- **2026-12-08 — ARMv7 Mach-O Objective-C section boundaries and class metadata rechecked; no weighted progress re-score.** Re-materialized the retained `Eustrath HD` executable and verified its SHA-256 (`495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148`). Parsed the actual load commands: `__objc_const` is VA `0x7b650`, size `0x1200c`, file offset `0x7a650`, and ends exactly at `__objc_classlist` VA `0x8d65c`; the latter contains 139 class pointers. Corrected the 32-bit `class_t.data` decoding to `data & ~3`: `FocusedMapUiController` has data/`class_ro` `0x8abf4`, so clearing three bits would shift the parse four bytes backwards. Independently decoded MapTouchView (13 methods / 7 ivars), FieldMapScreen (129 / 22), MapUiController (30 / 3), FocusedMapUiController (80 / 10), and OpenMapUiController (63 / 5). Direct `__objc_classrefs` entries point to FieldMapScreen at slot `0x7b2e4` and OpenMapUiController at `0x7b3b4`; no direct classref points to FocusedMapUiController, which remains a registered class and cannot be called dead on that evidence alone. Full section ranges, pointer slots and class-ro/method/ivar addresses are recorded in [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). Analysis-only; weighted score unchanged: **37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**.

- **2026-12-08 — Native callers for map visibility/centering APIs audited; no weighted progress re-score.** Traced original selector callsites into their parent methods. `Map.setFocusOnCell:` calls FieldMapScreen.setFocusOnCell then makeCellVisible; Map-level makeCellVisible/centralizeCell are forwarding wrappers. `Map.moveUnit:toCell:` and `moveUnitBackToStartPosition:` both request makeUnitVisible before movement/rollback. `GameStage.showAttackPanelForAIAttack` builds an NSArray from activeUnit (+0x70) and opponentUnit (+0x78) and sends it to makeUnitsVisible before the AI battle panel flow. `ChatPanel.talkByCharacter:...` uses makeCellWellVisible → setFocusOnCell → wait → screenPositionOfCell for the dialogue anchor. `MiniMapView.drawRect:` consumes visibleCells for viewport drawing. SystemPanel.setFocusOnUnit closes the panel, then makeCellVisible and setFocusOnCell for the selected Unit. Additional callers: FieldMapScreen.showUnit:animated: (conditional makeUnitVisible), animateUnit:toCell:duration: (destination makeCellVisible), showFieldExplosion: / centralizeFocusCell (centralizeCell), MapUiController.useAbility: (makeUnitVisible for active Unit), OpenMapUiController.setFocusOnCell: (super then makeCellVisible), and FocusedMapUiController.setFocusOnCell: (inUserTurn YES → centralizeCell, NO → makeCellVisible). Focused dragByCell: also centralizes the clamped focus cell. This directly validates the distinct API roles and records the remaining caveat that FocusedMap's construction site is unknown. Callsite addresses and parent methods: [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). Analysis-only; weighted score unchanged: **37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**.


- **2026-12-08 — Screen↔cell conversion and visibleCells rectangle decoded; no weighted progress re-score.** Disassembled `cellOfScreenPosition:` (Thumb `0x306a4`): converts a touchView point into fieldView coordinates using `fieldView.convertPoint:fromView:touchView`, then calls `+[FieldMapScreen cellOfMapPosition:]` for signed truncation/division by 48. The inverse `screenPositionOfCell:` (Thumb `0x30708`) obtains the cell center via `_mapPosOfCell` (origin +24), then converts from fieldView to touchView coordinates. `visibleCells` (Thumb `0x30758`) obtains touchView.bounds, converts the CGRect through `effectView.convertRect:fromView:touchView`, divides its x/y/width/height float components independently by 48.0 and truncates each to signed integers. Its result is an integer viewport rectangle, not an array; the body does not ceil max edges or clamp/intersect against Map.size. This completes the screen-point / tile / viewport transform contract and explicitly distinguishes viewport geometry from logical map bounds. Full selector, IMP and ABI details: [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). Analysis-only; weighted score unchanged: **37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**.


- **2026-12-08 — FocusedMap centralizeCell formula and animation path decoded; no weighted progress re-score.** Disassembled `FieldMapScreen.centralizeCell:` (Thumb `0x305c0`). It reads `Map.size` and calculates `newCenterX = x*48 - mapWidth*24 - 488`, `newCenterY = y*48 - mapHeight*24 - 360` using the map cell's integer origin; there is no explicit +24 term inside this method. It then invokes `UIView.beginAnimations:context:` with the CFString `Map scroll` (VA `0x75ec4`) and nil context, calls `setFieldCenter:` with the calculated point, then `UIView.commitAnimations`. The body does not call `setAnimationDuration:`, `_DLWaitTime`, `moveViewBy:`, normalization, grid snap, or `makeRectVisible:`. This is the concrete endpoint of the FocusedMap drag-to-cell route (`dragByCell:` → `centralizeCell:` → shared subview-center setter), followed by the controller's separate focus-overlay update. Distinguished direct recentering from the containment-correction logic of `makeRectVisible:`. Evidence/formula/IMP: [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). Analysis-only; weighted score unchanged: **37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**.


- **2026-12-08 — Single-Unit and group-Unit scrolling paths distinguished; no weighted progress re-score.** Disassembled `FieldMapScreen.makeUnitVisible:` (Thumb `0x3058c`): reads the Unit's `cellPosition` and delegates directly to `makeCellVisible:` (therefore one cell rect expanded by 240 points per edge → 528×528). `makeUnitsVisible:` (Thumb `0x31850`) treats nil / empty NSArray as a no-op; otherwise obtains each Unit's `cellPosition`, maps it to a 48×48 CGRect, combines the rectangles with `CGRectUnion`, expands the final union with `CGRectInset(-96,-96)`, and calls `makeRectVisible:` once. It does not scroll each Unit separately. One Unit in the array produces a 240×240 target; separated Units get one bounding rectangle, including empty cells between them, plus 96-point margins. This is distinct from single-unit 528×528 and `makeCellWellVisible:` 528×576. Full IMPs, selectors and formulas are in [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). Analysis-only; weighted score unchanged: **37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**.


- **2026-12-08 — Automatic map-cell scrolling helpers disassembled; visibility predicates separated from scroll commands.** `FieldMapScreen.makeCellVisible:` (Thumb `0x31760`) constructs the 48×48 cell rect, expands it using `CGRectInset(-240,-240)`, and passes a 528×528 rect to `makeRectVisible:`. `makeCellWellVisible:` (Thumb `0x316f8`) uses the same inset, then adds a further 48 points to the CGRect height only, passing 528×576; this asymmetry is recorded as observed rather than given an invented rationale. `makeRectVisible:` (Thumb `0x31274`) converts `touchView.bounds` into MapEffectView coordinates, returns if `CGRectContainsRect` already succeeds, otherwise calculates edge corrections against the target rect and applies the corrected fieldView center. If FieldMapScreen `inAnimation` (+216) is nonzero it sets the center immediately; otherwise it runs a UIView animation of 0.1s, commits and waits 0.105s. This path uses `setFieldCenter:`, not drag's `moveViewBy:`. Explicitly distinguished these scroll helpers from the predicates `isVisibleCell:` (48×48) and `isWellVisibleCell:` (144×144 expanded by -48). Full dimensions, IMPs and sequence: [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). Analysis-only; weighted score unchanged: **37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**.


- **2026-12-08 — FieldMapScreen cell visibility predicates recovered; no weighted progress re-score.** Disassembled `isVisibleCell:` (Thumb `0x311f0`) and `isWellVisibleCell:` (`0x317b4`). Both obtain `touchView.bounds`, convert that CGRect through `MapEffectView.convertRect:fromView:` into effect-view coordinates, build the target tile using `_mapRectOfCell`, and call `CGRectContainsRect`. Ordinary visibility requires the entire 48×48 cell rect to be contained; well-visibility expands the cell with `CGRectInset(cellRect,-48,-48)` to 144×144, requiring one full-cell margin on each side. These rendered-viewport predicates are separate from logical `isValidCell:` bounds checking. Exact selectors, ivar offsets and addresses are in [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). Analysis-only; weighted score unchanged: **37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**.


- **2026-12-08 — Full native map-cell geometry confirmed; no weighted progress re-score.** Disassembled the original static helpers: `mapOriginOfCell:` (Thumb `0x2ee20`) is `(x*48,y*48)`; `_mapPosOfCell` (`0x2edbc`) adds 24 to both axes and returns cell center; `_mapRectOfCell` (`0x2edec`) returns the tile CGRect at that origin with 48×48 size. The Objective-C wrappers `mapPositionOfCell:` (`0x2ee54`) and `mapRectOfCell:` (`0x2ee70`) delegate to those helpers. Inverse `cellOfMapPosition:` (Thumb `0x31abc`) truncates each float toward zero, then performs exact signed integer division by 48 via magic multiplier `0x2aaaaaab` / arithmetic shift / sign correction. This completes the exact screen-touch → field-coordinate → grid-cell mapping and validates 48-point tile size; no sprite hitbox assumptions added. Evidence and formulas: [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). Analysis-only; weighted score unchanged: **37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**.


- **2026-12-08 — OpenMap pan normalization and shared center propagation traced; no weighted progress re-score.** Disassembled `FieldMapScreen.moveViewBy:` (Thumb `0x30808`): read `fieldView.center`, add point delta, pass to `setFieldCenter:`. The latter (Thumb `0x31094`) enumerates `touchView.subviews` and sends `setCenter:` to every subview, propagating the common point across map layers. `normalizeViewWithMargin:` (Thumb `0x31478`) reads `touchView.bounds` and `fieldView.frame`, expands the field frame with `CGRectInset(frame,-marginX,-marginY)`, calculates x/y correction against viewport bounds, and calls `moveViewBy:` only when correction is nonzero. `snapToGrid` (Thumb `0x3114c`) is a separate later pass using `fmodf` at 24 points (half of the 48-point tile conversion interval) before calling `setFieldCenter:`. Thus OpenMap drag completion is panning → margin normalization → half-cell alignment, with the normalization correction applied through the same shared-center path. Exact selectors, ivar offsets and call order: [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). Analysis-only; weighted score unchanged: **37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**.


- **2026-12-08 — MapTouchView drag threshold and OpenMap/FocusedMap movement semantics decoded; no weighted progress re-score.** Confirmed the single-touch drag gate uses squared Euclidean displacement against **144.0** (VA `0x161c8`), i.e. a 12-point radius; the first callback includes full movement from touch origin. `relativeDrag=YES` advances the delta baseline after every move; NO preserves the original origin. `FieldMapScreen.cellOfScreenPosition:` converts touchView → fieldView then `cellOfMapPosition:`, whose ARMv7 constant-divider sequence divides signed-truncated coordinates by **48**. OpenMap returns YES from `wantsRelativeDrag`, forwards incremental point deltas to `FieldMapScreen.moveViewBy:` (fieldView.center + delta → setFieldCenter:), then on end normalizes with CGSize(144,144) and snaps using 24-point fmodf alignment. FocusedMap returns NO, converts the total drag delta to 48-point cell steps using lroundf, clamps the focus coordinate to map bounds, calls `centralizeCell:` / `MapEffectView.setFocusCell:`, then re-evaluates the focus cell under screen center (512,384) at drag end. The base MapUiController does not implement drag. This confirms OpenMap pixel panning vs FocusedMap cell-focus movement; Focused's actual construction site remains unproven. Full evidence/Thumb addresses: [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). Analysis-only; weighted score unchanged: **37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**.


- **2026-12-08 — MapTouchView touch lifecycle and tap/drag routing recovered; no weighted progress re-score.** Disassembled original `MapTouchView` IMPs: begin `0x15e1c`, end `0x15f38`, move `0x16044`, cancel `0x15dc8`, single-touch baseline `0x161f8`, reset `0x15d70`, controller setter `0x15e6c`. Captured all seven ivar offsets. Touch begin stores `[touches count]` and only tracks when exactly one touch; it snapshots the initial CGPoint into `touchOrigin` / `lastPosition`. On end, an active drag sends `dragBy:` + `dragEnded`; otherwise a single-touch gesture converts screen point via `FieldMapScreen.cellOfScreenPosition:`, checks `isValidCell:`, and only then dispatches `MapUiController.tappedCell:`. Cancel sends zero-delta `dragBy:` + `dragEnded` only for an active single-touch drag; it does not call `resetTracking` in its body. `setUiController:` snapshots `wantsRelativeDrag` into the `relativeDrag` byte. Full IMP / ivar details: [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). Analysis-only; no runtime connection or weighted re-score: **37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**.


- **2026-12-08 — Preference runtime consumers traced; Auto Play getter defect and unused Map Control setting identified; no weighted progress re-score.** Disassembled `DarkTouch.init` (Thumb `0x3198`): defaults are `gameLanguage=0`, `mapControlScheme=0`, `showBattle=YES`, `testMode=NO`, `autoPlayMode=0`. `DarkTouch.localizedFilename:` (Thumb `0x3650`) normalizes out-of-range values to 0 and prepends a three-entry prefix: index0 empty, index1 `jp`, index2 `kr`; direct callers are `ScenarioInterpreter.loadScenario` and the About-panel resource loader. The full code/ivar reference scan found no gameplay/input consumer for `mapControlScheme` beyond PreferencePanel display plus save/getter/setter; it appears unwired in this binary. `Battle.showBattleAnimation` (Thumb `0x27f09`) uses `showBattle`: YES opens FieldMapScreen's battle screen, NO bypasses that full-screen callback but retains per-Unit result effects. The main finding is Auto Play: setter stores +56 and updates UIApplication idle-timer policy, but getter Thumb `0x2a60` is literally `movs r0,#0; bx lr`. Seven call sites have nonzero branches (pause skips waits; player-controlled turns dispatch AI; chat auto-continues; SelectPanel auto-selects answer after 1s; turn-result wait auto-signals; tutorials skip; BattleSetup auto-engages after 0.5s), but all are unreachable through that getter. PreferencePanel also always reads index0. This defect and each caller are recorded in [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). Analysis-only; weighted score unchanged: **37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**.


- **2026-12-08 — PreferencePanel callbacks and preference-file load/save asymmetry disassembled; no weighted progress re-score.** Traced `PreferencePanel.viewDidLoad`, `viewDidAppear:`, `setValues`, slider / segmented-control / UISwitch callbacks, Clear Tutorial and `closePanel`. Recovered the 11 UI ivars and offsets, the phase-aware settings presentation branch, immediate Music volume propagation, and the Auto Play callback's OS idle-timer side effect. A noteworthy native quirk: `DarkTouch.autoPlayMode` getter at Thumb `0x2a60` returns constant 0; its setter stores the selected index and sets `UIApplication.setIdleTimerDisabled:`, while the panel reloads the segmented control through that constant getter. Traced startup `application:didFinishLaunchingWithOptions:` → `loadPreferences`: read from `_DLPreferenceFilePath`, parse property-list data, then restore only `musicVolume` and `soundVolume`. `savePreferences` serializes five keys — `musicVolume`, `soundVolume`, `gameLanguage`, `mapControlScheme`, `showBattle` — as property-list data and writes atomically to the same path; the saved non-volume keys are not read by this loader, and Auto Play is not serialized. Full selector/IMP and ivar details are in [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). This is binary analysis only, not a settings implementation; weighted project score unchanged at **37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**.


- **2026-12-08 — SystemPanel confirmation dialogs, quit flag writer, load/save and settings handoffs recovered; no weighted progress re-score.** Disassembled `ActionPanel` modal/delegate contract: button callback stores `button.tag - 1000` as its zero-based selection; `panelDidClose:` reports that index to the delegate. `SystemPanel.quitGame` constructs title `Quit Game` with buttons `Quit Game And Return To Title` / `Cancel`; only index 0 writes `shouldQuitGame=YES`, after which the SystemPanel close completion calls FieldMapScreen.quitGame. `SystemPanel.quickLoad` constructs title `Quick Load` with `Load Saved Game` / `Continue Current Game`; index 0 schedules FieldMapScreen.quickLoad on the main thread, index 1 is a no-op, then SystemPanel closes. FieldMapScreen.quitGame schedules GameStage.quitGame, which invokes `stopBattleField:1`; FieldMapScreen.quickLoad invokes `stopBattleField:2`. Native `stopBattleField:` only writes `stopCommand` when `phase==2`, then signals user-touch and turn-finished conditions. `SystemPanel.quickSave` directly calls FieldMapScreen.quickSave; on a failed DarkTouch save the screen shows UIAlertView `Quick Save` / `Failed saving game data.` / `Close`. `changeSettings` closes SystemPanel then presents `PreferencePanel.screen` modally. Full selectors, button strings and IMPs are recorded in [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). Analysis-only; no runtime connection or weighted re-score: **37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**.


- **2026-12-08 — PP11 Heal target mask storage resolved to Map.cellReachable; no weighted progress re-score.** Refined the `Map.healAreaOfUnit:` finding using the original `Map` ivar metadata: `unitList` is at +28, `cellReachable` at +44. The method clears the Map-owned `cellReachable` grid for width×height, then writes 1 at each eligible Unit's row-major `y*width+x` byte and returns the raw pointer (method type encoding `r*`). `FieldMapScreen.highlightHealTargetsOfUnit:` passes that pointer straight to `MapEffectView.setRepairArea:`. This establishes the concrete storage backing the map-wide PP11 Heal overlay, separate from ordinary adjacent Repair highlighting. Evidence is in [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). Analysis-only; no runtime connection or weighted re-score: **37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**.


- **2026-12-08 — OpenMap PP11 Heal highlight range distinguished from ordinary Repair; no weighted progress re-score.** Disassembled `FieldMapScreen.highlightHealTargetsOfUnit:` (Thumb `0x2efe0`) and `Map.healAreaOfUnit:` (Thumb `0xaac0`). Heal highlight enumerates `Map.unitList`, keeps Units that pass `isAllyUnit:` against the supplied active Unit and `isMaxHP == NO`, and marks each Unit's cell in the returned mask; no adjacency or Manhattan-range check occurs. The ordinary `setRepairAreaAroundCell:` helper remains a distinct four-orthogonal-neighbour path. The OpenMap `tryHealCell:` consumer independently checks only the tapped occupant's ally and max-HP predicates and does not query `MapEffectView.canRepairCell:` / the repair mask bit before calling `GameStage.healUnit:`. This establishes map-wide PP11 Heal target selection versus adjacent regular Repair, without conflating the two. Exact caller/callee addresses and sequence are in [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). Analysis-only; no runtime connection or weighted re-score: **37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**.


- **2026-12-08 — OpenMap UnitMenu command flags and area-weapon availability gate recovered; no weighted progress re-score.** Disassembled `showBasicUnitMenu` (Thumb `0x48440`) and `showAfterMoveUnitMenu` (`0x480e8`). Before moving: Wait / Use Ability are shown, Done is hidden, Area Attack visibility follows `Unit.hasAreaWeapon`, enabled state follows `Unit.isAreaWeaponAvailable`, selection is reset, UnitMenu and Tactics are shown. After moving: Wait / Use Ability / Area Attack / Tactics are hidden, Done shown, selection cleared, UnitMenu remains. Confirmed `Unit.hasAreaWeapon` is only an `areaWeaponIndex >= 0` slot test, whereas `Unit.isAreaWeaponAvailable` calls the native weapon-availability gate with distance 0, moved NO, counter NO; this separates slot existence from current usability. Details and IMP addresses are in [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). Analysis-only; no runtime connection or weighted re-score: **37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**.


- **2026-12-08 — OpenMap PP11 ability dispatch traced end-to-end to Heal-target state; no weighted progress re-score.** Disassembled `OpenMapUiController.useAbility:` (Thumb `0x485b8`): selected PP index 11 is intercepted and switches to cached `OpenMapUiStateSelectHealTarget`; every other index delegates to `MapUiController.useAbility:` (Thumb `0x453c0`) for `Pilot.activatePP:`, status refresh, native wait and interaction resume. The SelectHealTarget state binds `beginWithController:` → `setHealTargetMode`, tap → `tryHealCell:`, Cancel → `cancelHealTargetMode`. Combined with the preceding target gate/handler evidence, this proves PP11 is a two-stage choose-target flow in OpenMap, not an immediate activation from the panel. Details and IMP addresses are in [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). Analysis-only; no runtime connection or weighted re-score: **37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**.


- **2026-12-08 — OpenMap area-attack, Use Ability, and Heal-target handlers disassembled; no weighted progress re-score.** Decoded `OpenMapUiController.commandAreaAttack:` (Thumb `0x47b00`): unselected button routes ID0 to ArchThunderAim and nonzero IDs to MassAttackAim; selected ID0 passes nil to `GameStage.setAttackArea:`, whereas generic IDs obtain `effectView.massAttackArea.attackArea`; both then call `FieldMapScreen.endUserTurn` and `GameStage.areaAttack`. Confirmed distinct cancellation cleanup: MassAttack clears only `massAttackArea`, Arch Thunder clears both `massAttackArea` and `attackArea`. `commandUseAbility` (Thumb `0x47c24`) plays 0x1a, hides Tactics, disables map input and opens AbilityPanel for `GameStage.activePilot`; no PP activation occurs there. `tryHealCell:` (Thumb `0x47e18`) requires an occupied allied non-max-HP cell, then disables input, calls `GameStage.healUnit:`, updates target status, enables input and cancels Heal mode. `setHealTargetMode` / `cancelHealTargetMode` and their overlay/focus/button order are documented in [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). Analysis-only; no runtime connection or weighted re-score: **37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**.


- **2026-12-08 — OpenMap AttackSetup `lastState` writer resolved; no weighted progress re-score.** Revisited the retained Mach-O at `OpenMapUiController.tryAttackOnCell:` (Thumb `0x482b4`). Once `canAttackCell:` succeeds, it resolves the tapped Unit and updates `GameStage.opponentUnit`; at instruction `0x4831a`, it copies the current `uiState` pointer from controller ivar +28 into `lastState` +32, then obtains `[OpenMapUiState stateAttackSetup]` and dispatches `changeToUiState:`. Consequently AttackSetup Cancel restores the exact state it came from (UnitMenu or UnitMoved), not a hard-coded Default. Corrected the earlier handoff note that had marked this writer unresolved. Evidence is now in [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). Analysis-only; no weighted progress change: **37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**.


- **2026-12-08 — SystemPanel content-view and selected-tab internals recovered; no weighted progress re-score.** Disassembled `SystemPanel.setContentView:` and `setTab:`: replacing content removes the old view from its superview, stores the new `contentView` and attaches it to `SystemPanel.view`; selecting a tab only toggles the old/new UIButton `selected` state and writes the `selectedTab` ivar. `setMapPane` allocates `MiniMapView`, initializes its frame, binds the owning `FieldMapScreen.map`, installs it as content, autoreleases it and highlights `mapTab`. This confirms that content replacement and tab-button selection are separate operations. Exact Thumb addresses and ivar offsets are in [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). Analysis-only; no runtime connection and no weighted score change: **37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**.


- **2026-12-08 — SystemPanel modal lifecycle and tab data sources disassembled; no weighted progress re-score.** Verified the original chain `commandTactics` → `FieldMapScreen.openSystemPanel` (pause map input) → inherited `PanelController.openPanel` (`panelWillOpen:YES`, `[ScreenViewController addModalView:self.view]`, opening animation) → `SystemPanel.beginOpeningAnimation` / zoom. The close path is `closeSystemPanel` (sound 0x1b) → `PanelController.closePanel` → zoom-close; `panelDidClose:` clears selected troops, resumes FieldMapScreen input and conditionally calls `quitGame` when `shouldQuitGame` is set. Recovered all ten SystemPanel ivar offsets and the four tab actions: Map resets to map pane; Mission supplies the active GameStage to MissionPane; Enemies and Fellows consume `GameStage.liveEnemyUnits` / `liveAllyUnits` respectively. The tutorial check runs after `panelDidOpen:`. Evidence and IMP/ivar addresses are in [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). Analysis-only; no runtime connection and no weighted score change: **37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**.


- **2026-12-08 — OpenMap Cancel/Tactics callbacks disassembled; no weighted progress re-score.** Decoded `commandTactics` (sound 0x1a → `mapScreen.openSystemPanel`) and `commandCancel` (sound 0x1b → current state's `cancelActionWithController:`). The state handlers are not uniform: UnitMoved performs a real map-position rollback and clears `GameStage.didMove`; AttackSetup restores the saved `lastState`; MassAttack / ArchThunder / Heal modes route through their specific cancel methods; UnitMenu and UnitInfo use the base hide-action-area / Default transition; Default and NoControl are no-ops. `changeToUiState:` writes current `uiState` and calls the new state's begin hook; `tryAttackOnCell:` snapshots that current state into `lastState` before entering AttackSetup, so cancel returns to the true origin state. Exact addresses and call order are in [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). Analysis only, no runtime integration or weighted score change: **37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**.


- **2026-12-08 — FieldMapScreen runtime entry traced from GameStage; no weighted progress re-score.** Continued the original ARMv7 control-flow analysis through `GameStage.enterPhase:` (Thumb `0x1865c`). The phase-2 branch obtains `[FieldMapScreen screen]`, stores it through `setFieldScreen:`, associates the GameStage, and presents it. `ScreenViewController.screen` → `newScreen` → `initWithNibName:bundle:` reaches the constructor that explicitly allocates `OpenMapUiController` and `OpenBattleSetupController`. NIB scanning found neither map-UI controller by name, supporting the code-created object path. The separate `FocusedMapUiController` remains registered in Mach-O but has no direct classref or NIB construction reference; no construction site has been identified, so its status as legacy vs indirectly owned remains unresolved. Full path and addresses: [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). No runtime integration or weighted score change: **37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**.


- **2026-12-08 — FieldMapScreen controller construction path traced; no weighted progress re-score.** Disassembled `FieldMapScreen.initWithNibName:bundle:` and confirmed its direct class reference / allocation of `OpenMapUiController`, `initWithMapScreen:self`, and storage in `FieldMapScreen.uiController` (+212). The same constructor creates and attaches `OpenBattleSetupController` (+200). `OpenMapUiController` starts in `OpenMapUiState.stateNoControl`; `mapScreenDidLoad` configures the menu/buttons; its `beginUserTurn` selects `stateDefault`. The separate `FocusedMapUiController` class is present in Mach-O metadata and has implementations, but no direct classref or construction site has been found yet; its actual owner/instantiation remains open. Details and instruction addresses are in [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md). This remains binary-analysis work only; Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**, **37.5% overall** remain unchanged.


- **2026-12-08 — OpenMap UI controller reverse-engineering checkpoint; no weighted progress re-score.** Analyzed the original ARMv7 `OpenMapUiController` and state handlers using the retained Mach-O (SHA-256 `495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148`). Recorded Default / UnitMenu / UnitMoved / UnitInfo / AttackSetup tap routing, the exact Move → Attack → Repair UnitMenu priority, the post-move Attack → Repair-only policy, MapEffectView cellState movement/repair bit masks, repair-area cardinal-neighbour eligibility, attack-area coverage checks, and the FieldMapScreen → BattleSetupController opponent-change / weapon-reselection chain. Findings are in [OPEN_MAP_UI_ANALYSIS.md](OPEN_MAP_UI_ANALYSIS.md); they remain a binary-analysis note, not a gameplay integration. No weighted progress change: **37.5% overall**, Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**.


- **2026-12-08 — native renderer selection and proprietary-asset-free packaging; no weighted progress re-score.** The desktop executable now defaults explicitly to SDL Vulkan and accepts an explicit `--renderer opengl` or `--renderer direct3d` selection; Direct3D tries 12, 11, then 9. SDL's fetched build enables Vulkan/OpenGL on Linux and Windows, and Direct3D 9/11/12 on Windows. The application does not silently swap renderer APIs when the selected backend fails. CMake install now ships only the executable and never copies proprietary game media. The Vulkan startup smoke test stops after creating the hidden SDL window and renderer, before asset loading. CI has been extended to smoke-test OpenGL on Linux and Direct3D on Windows, in addition to the existing Vulkan test on Linux; the new expanded CI run is pending at this snapshot. Project remains **37.5% weighted (38% rounded)**: Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **1%**, Stage 4 **0%**. The renderer and packaging improvements do not by themselves make another playable mission or finish the native desktop gameplay slice, so the conservative Stage 3 score remains unchanged.


- **2026-12-07 — initial Windows/Linux desktop map-and-movement slice added.** Added `tools/desktop_prototype.py` and `docs/DESKTOP_PROTOTYPE.md`. The app takes the original encrypted Stage01 scenario and original `.fd` map as external inputs, executes the opening section, selects the first player-controlled Unit through the runtime scheduler, renders the 30×30 terrain grid and Unit markers, displays Unit/Pilot/HP/EN state, highlights the existing mobility map, and calls the existing player `commandMove` and move-only finish-turn/presentation callbacks. Terrain uses a temporary readable palette because the supplied data archive lacks the referenced art payloads. Added parser/palette tests and an opt-in original-archive integration test that checks Huben's first native move to (11,16). GitHub Actions push run [#47893964469](https://github.com/metastigma-translations/Eustrath/actions/runs/47893964469) on the current desktop code HEAD passed **769 tests**, six expected external-archive skips, and `python -m compileall -q tools tests`. The opt-in original-archive integration test was skipped in CI because commercial game data is not committed; an actual Windows/Linux GUI smoke test remains pending. Stage 3 is conservatively scored at **1%** for the initial desktop shell only; AI phase, battle UI, dialogue/menus, art/audio, save/load, packaging, and actual Windows/Linux GUI validation remain open. The complete Stage01 mission integration area remains 0%. Weighted project estimate: **37.54% → 37.5%**.

- **2026-12-07 — deterministic replay infrastructure added; no weighted score change.** Added `tools/deterministic_replay.py` with versioned JSONL records, canonical full-state SHA-256 snapshots, explicit callback inputs/results, per-step `scene_events` deltas and fail-closed exception records. Added `tests/test_deterministic_replay.py`, which runs a compact Stage01-shaped destroyed-enemy / timer-event fixture twice and requires byte-identical logs and identical final state hashes. The fixture is synthetic; it does not load the original encrypted `Stage01.isn`. The recorder does not synthesize RNG, schedule threads, render UI or claim full mission replay; the early-mission integration work area remains 0%. CI on code/test HEAD [#47823888473](https://github.com/metastigma-translations/Eustrath/actions/runs/47823888473) passed **733 tests** with one expected external-archive skip and `python -m compileall -q tools tests`. Project progress remains **37.2% overall / Stage 2 63.60%**.

- **2026-12-07 — functional re-score after player Arch Thunder ID0 integration: 37.2% overall (37% rounded), Stage 2: 63.60%.** Combat/AI/full-turn rises 34% → 35% because the special Arch Thunder path is now composed from the focused aim UI through final turn presentation, separately from generic MassAttack IDs1–6. The native control flow is distinct: `GameStage` owns a `FieldMapScreen` reference at ivar `+0xa8`; `GameStage.archThunderAttack` reads `fieldScreen.focusCell` directly and copies it to the class-global `Unit.archThunderAimPoint`. There is no `GameStage.focusCell` ivar or setter. Focus movement updates `FieldMapScreen.focusCell` through `setFocusOnCell:`; `MapEffectView.canAimCell:` delegates to `Map.isValidCell:`, while the AimRange overlay is drawn separately. The selected ID0 button passes nil to `GameStage.setAttackArea:`, then calls `endUserTurn` and `areaAttack`. A deterministic end-to-end regression verifies focus preparation/update, target order, 0x30-byte results, the one-shot EN/ammo/Will resource step, `didAttack` / turn-finished signaling, `finishAreaAttack`, active-Unit finish-turn accounting, turn-results display/wait, explicit user-touch signal and final presentation/event flush. Stage 2 math: 10 + 13.5 + 19.2 + 12.15 + 8.75 + 0 = **63.60%**. Project math: 4.30 + 7.50 + 25.44 = **37.24%**, reported as **37.2%** and **37%** rounded. The complete early-mission integration area remains 0%; remaining NPC policies, real UI/thread scheduling and broad win/lose rules remain open. Latest CI on HEAD [#47819644293](https://github.com/metastigma-translations/Eustrath/actions/runs/47819644293) passed **729 tests** with one expected external-archive skip and `python -m compileall -q tools tests`.

- **2026-12-07 — functional re-score after full player MassAttack turn-presentation integration: 37.1% overall (37% rounded), Stage 2: 63.35%.** Combat/AI/full-turn rises 33% → 34% because the selected generic player MassAttack path is now covered end-to-end beyond result production: after the three-target BigBang attack, the same test runs the complete GameStage.finishTurn continuation, applies finishAreaAttack, completes active-Unit turn accounting, prepares the turn-results screen and userTouchCondition, injects the user-touch signal, hides the result panel, stops battle music and flushes scene events. Stage 2 math: 10 + 13.5 + 19.2 + 12.15 + 8.50 + 0 = **63.35%**. Project math: 4.30 + 7.50 + 25.34 = **37.14%**, reported as **37.1%** and **37%** rounded. The Stage 2 task checklist is now **80/86 (93.0%)**; this raw ratio is not used as the weighted project score. The complete early-mission integration area remains 0%; Arch Thunder ID0 UI focus transfer, remaining NPC policies, real UI/thread scheduling and broad win/lose rules remain open. Latest CI on HEAD [#47815645365](https://github.com/metastigma-translations/Eustrath/actions/runs/47815645365) passed **728 tests** with one expected external-archive skip and Python compileall.

- **2026-12-07 — functional re-score after selected player Mass Attack integration: 37.0% overall (37% rounded), Stage 2: 63.10%.** Combat/AI/full-turn rises 32% → 33% after connecting the player-selected generic area path for IDs 1–6: MassAttackAim setup and focus updates build the view-owned MassAttackArea; selected commandAreaAttack copies that object to GameStage.attackArea and invokes endUserTurn / areaAttack; the player producer walks liveUnits in order without AI's >3-unit gate or gain scoring; it queues each 0x30-byte result, consumes the weapon once and signals the turn; the existing finishAreaAttack continuation consumes the queued results. An end-to-end test covers three selected BigBang targets and final result consumption. The non-player areaAttack branch remains on its previously tested AI nil-target aim search; Arch Thunder ID0 is explicitly excluded from the new UI adapter pending proof of MapUiController.focusCell → GameStage.focusCell transfer. Stage 2 math: 10 + 13.5 + 19.2 + 12.15 + 8.25 + 0 = **63.10%**. Project math: 4.30 + 7.50 + 25.24 = **37.04%**, reported as **37.0%** and **37%** rounded. The complete early-mission integration area remains 0%; Arch Thunder UI focus transfer, remaining NPC policies, real UI/thread scheduling and broad win/lose rules remain open. Latest CI on HEAD [#47814824917](https://github.com/metastigma-translations/Eustrath/actions/runs/47814824917) passed **728 tests** with one expected external-archive skip and Python compileall.

- **2026-12-07 — functional re-score after direct player finish-turn composition: 36.9% overall (37% rounded), Stage 2: 62.85% (62.9% rounded).** Combat/AI/full-turn rises 31% → 32% because the direct UnitMenu `commandFinishTurn` callback is now integrated with the previously reconstructed `GameStage.finishTurn` continuation: combat-branch selection, active-Unit end-turn accounting, `userTouchCondition` preparation, turn-result display/wait, external touch signal, result-panel hide, battle-music stop request and final scene-event flush. A new end-to-end regression starts at the player finish-turn button and verifies the whole non-combat (move-only) presentation handoff. This does not claim that every attack/area branch or mission is complete. Stage 2 math: 10 + 13.5 + 19.2 + 12.15 + 8.00 + 0 = **62.85%**. Project math: 4.30 + 7.50 + 25.14 = **36.94%**, reported as **36.9%** and **37%** rounded. The complete early-mission integration area remains 0%; selected area confirmation, Arch Thunder focus transfer, remaining NPC policies, real thread/UI scheduling and broad win/lose rules remain open. Latest CI on HEAD [#47810904489](https://github.com/metastigma-translations/Eustrath/actions/runs/47810904489) passed **720 tests** with one expected external-archive skip and `python -m compileall -q tools tests`.

- **2026-12-07 — functional re-score after ordinary player attack integration: 36.8% overall (37% rounded), Stage 2: 62.6%.** Re-scored the existing fixed Stage 2 work areas rather than awarding points for the 715-test count or checklist ratio. Unit/Pilot/scenario transitions rise 95% → 96% because player repair and selected-PP callbacks now execute their verified state transitions; map/mobility rises 80% → 81% because focused player movement now performs native reachability, backpointer route application, `didMove`, and UnitMoved handoff; Combat/AI/full-turn rises 27% → 31% because an ordinary player attack now composes from `commandAttack` through BattleSetup weapon/counter selection, native counter-psychic temporary PP choices, delayed `engageBattle` / `maybeDoBattle`, the `processProvoking` / `finishedProvoking` / `enterBattle` handoff, Battle result/resource construction and `battleSceneFinished` signaling, with a dedicated end-to-end regression. Other Stage 2 work areas stay at 100%, 90%, and 0% respectively. Stage 2 math: 10 + 13.5 + 19.2 + 12.15 + 7.75 + 0 = **62.60%**. Project math: 4.30 + 7.50 + 25.04 = **36.84%**, reported as **36.8%** and **37%** rounded. The complete early-mission integration area remains 0%; selected mass-attack / Arch Thunder confirmation, the player's later finishTurn/result presentation, OpenMap/menu behavior, real asynchronous callbacks and broader victory/defeat rules remain outstanding. Latest CI on HEAD [#47804988712](https://github.com/metastigma-translations/Eustrath/actions/runs/47804988712) passed **715 tests** with one expected external-archive skip and `python -m compileall -q tools tests`.

- **2026-12-06 — no weighted progress change (36.3% overall, Stage 2: 61.3%).** Recovered and composed the actual ARMv7 `-[GameStage areaAttack]` caller (`0x17a80`) for Tianerx Optimus Arch Thunder. Added `Unit.areaWeaponIndex` / `areaWeaponId` tail-record getters (`0xdfb0` / `0xdfd8`): inspect the last WeaponInfo +0x08 marker; Arch Thunder index 5 returns `areaWeaponId == 0`. The headless caller now requests non-player Pilot save / area-screen presentation, sets `activeWeapon`, queues all `archThunderAttack` target records, then calls `Unit.usedWeapon:` (ammo / 150 EN / pending Will), sets `didAttack`, clears `attackArea`, and signals `turnFinishedCondition` in native order. Area resource evidence lives on `GameStageState`, not `BattleState`; post-signal `finishAreaAttack` now dispatches from that handoff without manufacturing a Battle object. Four new tests cover last-record area getters and full producer -> resource -> didAttack -> signal -> finishAreaAttack order. Paired CI [#47612349405](https://github.com/metastigma-translations/Eustrath/actions/runs/47612349405) (**#859**) and [#47612350615](https://github.com/metastigma-translations/Eustrath/actions/runs/47612350615) (**#860**) pass with **457 tests** and `python -m compileall -q tools tests`. No weighted progress change: the native area caller is composed for Arch Thunder, but scenario `#attack`, actual player/AI callbacks, generic areaWeaponId branches and complete mission integration remain outstanding. The Stage 2 checklist moves from 61/67 to 62/68.

- **2026-12-06 — no weighted progress change (36.3% overall, Stage 2: 61.3%).** Reconstructed `GameStage.checkGameOver` (`0x1b8e4`) and connected it at the original flush boundary. The method enumerates `destroyedUnits` in order (ivar `+0x48`; `liveUnits` is the distinct ivar `+0x44`), sends `Pilot.isAlly` first (`faction == 0`), sends `Pilot.isLuke` only to an ally (`pilotId == 1`), and sets `GameStage.isGameOver = YES` on the first match; it never resets the flag. The native boundary is `flushSceneEvents` (`0x1a0a0`) -> `collectDestroyed` (`0x19b30`) -> `checkGameOver`, which happens during `processKillWithSubject:object:` before `crashUnit:` / `killedUnit:` remove the destroyed Unit. `finishAreaAttack` therefore observes the flag after the current target's `processAreaAttackResult:` and stops before the next queued target. `GameStageState.is_game_over` now starts as native NO; nil-Pilot messages match neither predicate and unknown nonnil Pilot state fails closed. Four regression tests cover ally/non-ally/non-Luke/nil cases, monotonic YES, invocation without destroyed-event matches, pre-kill ordering, and area-loop stop. Paired CI [#47610918013](https://github.com/metastigma-translations/Eustrath/actions/runs/47610918013) (**#820**) and [#47610922527](https://github.com/metastigma-translations/Eustrath/actions/runs/47610922527) (**#821**) pass with **454 tests** and `python -m compileall -q tools tests`. No weighted progress change: the specific GameStage predicate is reconstructed, but the original call site invoking `GameStage.archThunderAttack`, scenario `#attack`, player/AI callback sequencing and broader mission victory/defeat conditions are not integrated. The Stage 2 checklist moves from 60/66 to 61/67.

- 2026-12-06 — no weighted progress change (36.3% overall, Stage 2: 61.3%). Reconstructed the Arch Thunder target-specific producer half. RuntimeState.arch_thunder_aim_point models the class-global +[Unit archThunderAimPoint] in zero-initialized __bss (CGPoint(0,0)); set_arch_thunder_aim_point(...) models the setter. weapon_info_against_unit(...) now supports WeaponInfo entry 5's target-dependent branch: current Pilot level / Unit attackAdjust, native attack-range lookup, Manhattan distance to target cellPosition, and signed integer scaling (attackRange + 1 - distance) / (attackRange + 1). calculate_attack_with_weapon(...) and attack_result_with_weapon(...) now accept that area branch; area_attack_result_with_weapon(...) reproduces the thin native wrapper with counterWeapon = -1. produce_arch_thunder_attack_results(...) walks the selected liveUnits targets in order, builds each native AttackResult using injected deterministic hit/critical rolls, validates the full batch before queue mutation, and appends the 0x30-byte copies. Paired CI #47607122559 (#797) and #47607127139 (#798) pass with 448 tests and python -m compileall -q tools tests. No weighted progress change: the method exists as a callable headless producer, but its exact native caller / scenario #attack integration and GameStage.isGameOver evaluation are not yet reconstructed. The Stage 2 task checklist moves from 59/65 to 60/66.

- **2026-12-06 — no weighted progress change (36.3% overall, Stage 2: 61.3%).** Composed the Arch Thunder result-consumer / finalizer half into the post-signal `GameStage.finishTurn` route. `area_attack.py` snapshots exactly `0x30` bytes (`NSData` equivalent) with the native header flags and seven trailing calculation words. `process_area_attack_result(...)` now applies hit HP, kill/live-unit/event ordering, active Pilot kill count, conditional stored-item reward, and one per-target Will adjustment. `finish_area_attack(...)` walks queued results in order, sums returned EXP with signed-32-bit wrap, observes a supplied `isGameOver` value after each result, clears only pending active-Pilot Will, applies the aggregate once through `Pilot.addExperience:` (PP6 scaling / level-up / conditional full HP-EN refill), requests the player EXP display, calls `battlePPUsed`, and clears the result queue. `finish_turn_combat_branch(...)` dispatches this path only after the turn-finished signal and verified primary `Unit.usedWeapon:` resource step; unknown `isGameOver`, missing Battle/resource state, or absent inputs remain fail-closed. Added per-target and post-signal integration coverage. Paired CI runs [#47605851252](https://github.com/metastigma-translations/Eustrath/actions/runs/47605851252) (**#774**) and [#47605856893](https://github.com/metastigma-translations/Eustrath/actions/runs/47605856893) (**#775**) pass with **443 tests** and `python -m compileall -q tools tests`. No weighted progress change: the code consumes supplied native-format results but does not yet produce target-specific Arch Thunder `AttackResult` records, compute `GameStage.isGameOver`, or connect scenario `#attack`; the mission remains unplayable. The Stage 2 task checklist moves from 58/64 to 59/65.

- **2026-12-06 — no weighted progress change (36.3% overall, Stage 2: 61.3%).** Recovered the isolated Arch Thunder area-attack leaves from the original ARMv7 binary: `archThunderAttackRange = trunc((willPower + 10) / 40)`, `archThunderAimRange = trunc(willPower / 20)`, and `areaWeaponRange` as their sum for `areaWeaponId == 0` (the initial divisor extraction was later corrected by a full ARMv7 TBB/literal-pool recheck on 2026-12-06). The range getters read current Pilot Will directly, not pending `willPowerChange`. Recovered `_DLDistance` as Manhattan distance and `GameStage.archThunderAttack` live-target selection: preserve `liveUnits` order, exclude the attacker, include any faction when distance from the stored aim point is within `archThunderAttackRange`. The Arch Thunder branch in `Unit.weaponInfo:againstUnit:` scales dynamic power by `(attackRange + 1 - distance) / (attackRange + 1)` with signed 32-bit multiplication and truncation-toward-zero division. Added four isolated helpers and nine regression tests. No weighted progress change: the native per-target 0x30-byte result record, `processAreaAttackResult:` / `finishAreaAttack` aggregation, HP/resource/event application, and scenario `#attack` integration remain incomplete. The Stage 2 task checklist moves from 57/63 to 58/64; the 36.3% overall / 61.3% Stage 2 functional estimate remains unchanged because these are tested leaves, not an integrated area-attack subsystem.

- **2026-12-05 — no weighted progress change (36.3% overall, Stage 2: 61.3%).** Composed the ordinary Tianerx Optimus primary/counter caller sequence from Battle.showBattleScene through GameStage.finishTurn. The primary AttackResult is built/stored before attacker Unit.usedWeapon:. When the primary result does not destroy its target and opponentWeapon is selected, the reverse counter result is built with defender-as-attacker and counterWeapon=-1 before defender Unit.usedWeapon:. Destroyed primary / absent opponent weapon use the native negative no-counter sentinel. Added native Unit.isAreaWeapon: classification from WeaponInfo +0x08; only Arch Thunder is area in the extracted six-weapon table. The post-signal finishTurn wrapper routes normal weapons into the existing finish_battle(document) composition; the Arch Thunder finishAreaAttack branch is explicitly fail-closed pending per-target 0x30-byte result decoding and aggregate application. Added focused tests for marker classification, normal/area dispatch, primary resource ordering, counter skip/selection, reverse result/resource order, and normal finishBattle composition. The Stage 2 checklist moves from 56/62 to 57/63. The weighted score remains unchanged because scenario #attack, the complete area path, AI/player callback execution and an end-to-end mission remain incomplete.
- **2026-12-05 — no weighted progress change (36.3% overall, Stage 2: 61.3%).** Reconstructed `Pilot.flushWillPowerChange` / `Pilot.adjustWillPower:` and the Will application portion of `GameStage.showTurnResults`: pending Will is committed once, clamped to 20..180 normal or 150..300 Outburst, ignored for Doom Pilot / Mad Elemental, cleared, and translated to the actual clamped difference shown by the UnitSprite. Added the `userTouchCondition` reset/signal/readiness handoff and the final hide-results → hide-Will indicators → clear screen battle reference → stopBattleMusic → flushSceneEvents sequence. UI, audio and blocking wait remain non-rendered/nonblocking, but the existing scene-event dispatcher is now called at the native end-of-turn point. Six new runtime tests plus six Pilot Will tests cover clamping, special pilots, show/hide order, wait gating, signal requirements, and actual event flush. The Stage 2 checklist moves from 55/61 to 56/62; the functional and weighted score remains unchanged because the attack/area branches and callbacks are not yet integrated into a scenario-level playable mission.
- **2026-12-05 — 36.3% overall (36% rounded), Stage 2: 61.3%.** `Battle.battleSceneFinished` is now covered through its tail as well as result application. After the primary and optional reverse-counter `applyAttackResult:` calls, it reads `Battle.isEvent` at `+0x74`: normal battles send `GameStage.setDidAttack:YES`, event battles skip that setter, and both branches call `GameStage.signalTurnFinished`. The signal sets `turnFinishedCondition`'s BooleanCondition predicate and wakes the waiting condition; `prepareWaitingTurnFinished` resets that predicate before the next wait. `finish_battle_scene()` models this order and records the signal without UI delay or actual thread blocking. Five focused tests cover normal/event branching, primary/counter HP application, unconditional signaling, reset, and fail-closed event state. Combat work-area score rises from 26% to 27%. Weighted score: 4.3 + 7.5 + 24.5 = 36.3%; the GameStage next-turn wait/selection loop and scenario `#attack` integration still remain.
- **2026-12-05 — 35.9% overall (36% rounded), Stage 2: 60.3%.** `Battle.battleSceneFinished` at `0x27ccc` now has a tested headless composition, `apply_battle_scene_results(...)`: apply the primary `attackResult` from attackUnit to opponentUnit, then evaluate the native `opponentCountered` sign test and, when true, apply `counterResult` from opponentUnit back to attackUnit. Four tests cover the negative no-counter sentinel, zero-damage counter branch, reverse argument order and fail-closed missing result word. This composes the separately reconstructed `Battle.applyAttackResult:by:target:` consumer without claiming the earlier `Battle.finishBattle` event/experience/resource sequence or the later GameStage turn signals. The combat work-area estimate rises from 22% to 23%. Weighted score: 4.3 + 7.5 + 24.1 = 35.9%.
- **2026-12-05 — no weighted progress change (35.9% overall, Stage 2: 60.3%).** Added the exact PP cleanup tail called by `Battle.finishBattle`: `Pilot.battlePPUsed` clears nine native flag slots, then `Pilot.consumeTempActPPsCost` consumes remaining temporary flags with zero active PP level using the extracted 15-entry `abilityCost` table. `apply_battle_pilot_pp_usage(...)` reproduces the attacker-then-opponent call order and preserves nil-message behavior. This is still only the PP tail; the earlier event / EXP / temp-item / will branches and later GameStage signals remain missing, so the weighted stage estimate is intentionally unchanged.
- **2026-12-05 — 35.4% overall (35% rounded), Stage 2: 59%.** The `attackResultAgainstUnit:withWeapon:calculation:` consumer at `0x2791c` now copies the calculation tail into AttackResult, makes the normal/critical choice, projects HP through `adjustedHP:`, and sets hit/critical/destroyed flags. This raised the combat work-area score from 16% to 18%. It did not yet roll/check hit chance, mutate live HP, calculate battle EXP, perform the full counterattack, dispatch kill events, or implement scenario `#attack`. The weighted score is 4.3 + 7.5 + 23.6 = 35.4%.
- **2026-12-05 — 35.2% overall (35% rounded), Stage 2: 58.5%.** The ordinary Optimus `calculationWithWeapon:againstUnit:counterWeapon:` routine at `0x28cf8` is now reconstructed as an immutable seven-field result for weapon entries 0–4. It includes damage and critical channels, armor/effectiveBarrier/terrain mitigation, hit chance, and the native -2/-3 calculation modifiers. The combat work-area score rises from 12% to 16%; hit rolling, AttackResult application, HP mutation, kill-event handling, Arch Thunder, other tables, full counter/area attacks, AI, and the turn loop remain missing. The weighted score is 4.3 + 7.5 + 23.4 = 35.2%.
- **2026-12-05 — 34.8% overall (35% rounded), Stage 2: 57.5%.** The first partial re-score recognized six separately verified native combat leaves (34.6% overall; Stage 2 57%). This update raises the combat work-area score from 10% to 12% because the ordinary five-entry Tianerx Optimus `Unit.weaponInfo:againstUnit:` path is now reconstructed and tested, including current Pilot/PP/ammo-dependent changes in the copied record. Arch Thunder's target-dependent path and the full attack pipeline remain unimplemented. The weighted project score is 4.3 + 7.5 + 23.0 = 34.8%.
- Future updates must report both the exact weighted score (one decimal place) and the rounded whole percentage. Re-score relevant work areas when verified behavior changes, even when the rounded whole percentage does not move. Do not increase progress merely because a commit, test, or checklist item was added.


## Current verified snapshot

**Last checked:** 2026-12-07

- Repository: [metastigma-translations/Eustrath](https://github.com/metastigma-translations/Eustrath)
- PR #2 — [Reconstruct native events, movement, and headless game mechanics](https://github.com/metastigma-translations/Eustrath/pull/2) — **merged 2026-12-06**. The regular merge commit is [`71f88522c933823052cc94fd0fd74de824149120`](https://github.com/metastigma-translations/Eustrath/commit/71f88522c933823052cc94fd0fd74de824149120); PR #1 was already merged. At the baseline main snapshot there was no active integration PR; the next isolated AI-repair selection change is now tracked in [PR #3](https://github.com/metastigma-translations/Eustrath/pull/3), branch `research/ai-repair-selection`, based on `949dc4d`.
- Merged branch: `research/special-event-collectors`; tested branch head before merge: `ee4edddbced0270a1cd2e1646bbd71bb4fd044a3`. That head is included in `main` by the merge commit.
- Final pre-merge paired CI: push [#1182](https://github.com/metastigma-translations/Eustrath/actions/runs/47659242637) and pull_request [#1183](https://github.com/metastigma-translations/Eustrath/actions/runs/47659247626), both successful with **549 tests** and `python -m compileall -q tools tests`.
- Post-merge CI on `main`: push [#1184](https://github.com/metastigma-translations/Eustrath/actions/runs/47659397053) successful with **549 tests** and `python -m compileall -q tools tests`.
- Latest added regression: a non-player Pilot fixture now exercises the non-event generic active-turn area caller, confirms `savePlayerPilot:` precedes the area-screen request, and runs target fan-out through the shared post-signal `finishAreaAttack` consumer. Its code commit is `3455c698ec16fc2e8b40dd3b57fe11e0dd986fc3`.
- Implemented headless scope includes native event collection/dispatch, movement/pathfinding, Unit/Pilot transitions, ordinary Optimus scripted `#attack` weapons 0–4, generic scripted event-area `#attack` IDs 1–6, active-turn area attack IDs 0–6, common area-result finalization, turn scheduler/start/finish prefixes, the initial non-player PP activation prefix, and the full isolated `Map.repairByAI:` operation (target selection, conditional backpointer movement and `GameStage.repairUnit:` effects). Exact evidence and boundaries are in [HEADLESS_RUNTIME.md](HEADLESS_RUNTIME.md).
- **`runNonPlayerTurn` + battle/turn lifecycle:** `HeadlessScenarioRuntime.execute_non_player_turn_area_then_defensive_pp_fallback(...)` composes the recovered AI decisions through `maybeDoBattle`. The single-target deterministic replay calls the native `evaluate_native_map_battle_expectation(...)` scorer rather than injecting a selected-target report. The per-Unit scorer now rejects an enemy when the active Unit's own weapon selector returns a negative index (Thumb 0x9e28 -> 0x9e9e); an enemy counter weapon alone is not sufficient. A targetless NPC then executes the existing `Map.moveAsMovePattern:` selector/router and reaches the nil-opponent `maybeDoBattle` arm, which synchronously signals `turnFinishedCondition`. A new five-step deterministic replay covers that fallback through finishTurn presentation. The selected-target replay continues through `process_provoking`, `continue_after_finished_provoking`, the real primary Battle/result/resource leaves, `finish_battle_scene`, `finish_turn_before_user_touch`, user-touch signaling and `finish_turn_presentation`. The NPC caller still deliberately sets `GameStage.opponentWeapon=-1` after defensive-risk scoring; the incoming weapon estimate is not a Battle counter slot. `processProvoking` and `finishedProvoking` are stepped explicitly in headless mode, not scheduled on real worker/main threads. The player ordinary-attack callback chain and player BattleSetup counter selector also run headlessly through Battle-scene completion by explicitly stepping callback handoffs. The scheduler now connects `findNextActiveUnit` -> Unit timing -> `GameStage.timeElapsed` -> synchronous timer-event flush; `#when $time(N) timeelapsed` targets are dispatched before the next active Unit is returned. A local 12-cycle Stage01 check against the recovery-bundle decoded script / original field map dispatched source-line-93 `go 7` at stageTime 109.8901 on cycle 8. This was not an encrypted `.isn` run: three player turns were externally finished. All seven NPCs had no attackable Battle target and entered their configured MovePattern target-selection / approach-routing paths. Those policies still selected movement targets (nearest enemy or targetRegion, depending on each Unit); the approach router chose each actor's current cell, so no movement was requested. The dialogue/UI content of section 7 was not rendered. Actual app-process Objective-C execution, real worker/main-thread scheduling, rendered UI/animation/audio and blocking waits remain unimplemented. Player generic MassAttack IDs1–6 and Arch Thunder ID0 now both run through final result presentation in deterministic headless mode. The ID0 path reads `GameStage.fieldScreen.focusCell`; `GameStage` has no separate `focusCell` ivar. A complete early-mission win/lose replay is still unimplemented.
- **Stage01 ending handoff:** `all-enemies isdestroyed -> go 100` now has a synthetic integration test through rewards, Tiana boarding, visual request/removal and `GameStage.goStage:Stage02`. The opt-in encrypted-original Stage01 test also supplies the native post-kill collection state for the remaining NPCs and executes the original section 100 (including Luke's map move) against the original map. This does not simulate the battles that caused those kills, play dialogue/art, or load Stage02. `#gostage` mirrors the native `Ending` / `end` / ordinary-name state writes, but actual stage loading remains external.
- Other explicit limitations: Hecatomb area ID7 has no native shape; UI/animation/audio and blocking waits are not executed; broader victory/defeat rules and a complete playable mission remain outstanding.

**Weighted project progress:** **37.2% overall (37% rounded)** — Stage 0 **86%**, Stage 1 **75%**, Stage 2 **63.60%**, Stage 3 **0%**, Stage 4 **0%**. Stage weights and calculation remain in the table above. This percentage is not the Stage 2 checklist ratio.

At the start of every resumed session, read this file, `docs/ROADMAP.md`, and the relevant sections of `docs/HEADLESS_RUNTIME.md`; then check the live `main` head and CI before changing code. PR #2 is already merged: continue on the existing `main` base and open a new PR only for a new coherent work chunk; do not recreate or duplicate PR #2.

## Largest remaining blockers

1. **Complete callback execution and remaining AI policy.** The recovered `runNonPlayerTurn` decision path is now composed in headless mode through the immediate `maybeDoBattle` branch, and one selected-opponent test continues through `processProvoking`, ordinary Battle resolution and finishTurn presentation. Remaining work is the actual app-process Objective-C callback integration, real worker/main-thread scheduling, the selected player mass-attack / Arch Thunder confirmation path, the player's later finishTurn/result-presentation continuation, later NPC defend/ordinary-attack policy not reached by the recovered branches, and the remaining OpenMap/menu/input behavior around `startPlayerTurn`.
2. **Finish combat and scenario integration.** Extend the ordinary scripted `#attack` event-Battle route beyond Tianerx Optimus weapon entries 0–4 and validate further real scenario slices. Generic scripted event-area IDs1–6 and active-turn generic area IDs1–6 are separate composed routes; Arch Thunder ID0 is its dedicated active-turn path; Hecatomb ID7 is unsupported because the native factory returns nil.
3. **Complete mission-level rules.** Resolve remaining stage-specific actions, collision/terrain edge cases and broader victory/defeat conditions; add deterministic replay coverage and run at least one early mission from start to win/lose headlessly.
4. **Build the desktop port.** Add renderer, input/audio adapters, menus and save/load, then build/test a playable mission on Windows and Linux.
5. **Add Android.** Reuse the portable core with Android lifecycle, filesystem, touch/UI, audio and device validation.

These are functional blockers, not a checklist ranking. Require native evidence, focused regression tests and integrated scenario validation before marking a subsystem complete.

## Permanent rule for every new or resumed chat

This section is intentionally written as a durable handoff instruction for future ChatGPT sessions and contributors.

1. **Read this file first**, then `docs/ROADMAP.md` and the relevant sections of `docs/HEADLESS_RUNTIME.md`. Inspect the current GitHub branch, PR, latest commit, and CI before changing code.
2. **Always report overall port completion at the start of the work update.** Include the date, one overall percentage, the five stage percentages, the active PR/branch state, and the biggest remaining blocker. Keep the report concise, but do not omit the breakdown.
3. **Use the fixed weights above.** Calculate the overall score from stage completion, not the number of checkboxes, commits, files, tests, or PRs. Keep checklist completion as a separate metric.
4. **Score functional completion, not code volume.** A subsystem is not complete merely because a parser/helper exists. Require verified behavior, focused tests, and scenario-level integration. Major missing functionality must keep the relevant stage estimate down.
5. **Respect stage exit conditions.** Stage 2 is not complete until at least one complete early mission runs headlessly with deterministic state transitions and regression coverage. Stage 3 is not complete until a playable desktop mission runs on Windows and Linux. Stage 4 is not complete until the desktop-tested mission runs on Android with lifecycle, storage, input, and performance validation.
6. **Update this file and the roadmap after meaningful progress.** Recalculate all stage scores when a meaningful milestone closes or a newly discovered gap changes scope. Record what changed and why any percentage moved; do not silently inflate or reset the baseline.
7. **Preserve continuity.** Continue the existing PR/branch unless explicitly told otherwise; do not create duplicate PRs, do not merge without explicit instruction, and keep the PR description and project documentation aligned with the actual branch head and tests.
8. **Be precise about limitations.** Separate binary-confirmed behavior, implemented behavior, test coverage, and unimplemented behavior. Never describe the game as playable until the applicable exit condition is actually met.

**Next session opening line should contain:** `Overall port: 37.2% ≈ 37% — Stage 0: 86%, Stage 1: 75%, Stage 2: 63.60%, Stage 3: 0%, Stage 4: 0% (weighted; 2026-12-07).`


## 2026-12-06 progress — native attack-range union

Added `tools/attack_range.py` and eight tests for the range aggregation performed by `Unit.attackRangeAfterMove:` at ARMv7 `0x1112c`. The implementation preserves native NSRange semantics, including the enclosing interval produced by `NSUnionRange` when individual weapon intervals have gaps. It excludes the zero-minimum area-weapon entry and takes each weapon's moved-availability result as an explicit input.

This is an isolated binary-confirmed leaf only. Dynamic weapon availability, the caller's complete event-attack candidate scan, reachable-cell scoring, and `Map.moveUnit:toCell:` execution are still not composed. The scripted `#attack` end-to-end blocker therefore remains open and the weighted project estimate stays **36.3%** (Stage 0 86%, Stage 1 75%, Stage 2 61.3%, Stage 3 0%, Stage 4 0%). PR #2 remains open Draft on `research/special-event-collectors`; no merge was performed.


**Correction to the event-movement evidence:** the newly added `Unit.attackRangeAfterMove:` helper is a separate selector leaf, not an input to `Map.moveUnitForEventAttackBy:opponent:weapon:`. The latter reads the selected weapon's WeaponInfo minimum/maximum range directly. The movement-method disassembly shows pathfinding prepared for the attacker, a mobility-map build with mobility 10000 and the attacker's movement type, followed by candidate-cell scanning and a final `moveUnit:toCell:` call. The candidate ranking details are being reconstructed separately.


## 2026-12-06 progress — event-attack candidate scan

Added `tools/event_attack_movement.py` and eight regression tests for the candidate-cell scan in ARMv7 `Map.moveUnitForEventAttackBy:opponent:weapon:` (`0xa768`). The selector uses the selected WeaponInfo's own inclusive min/max range (not the separate `Unit.attackRangeAfterMove:` union), returns early when the attacker is already in range, and otherwise scans Manhattan rings in the recovered four-edge diagonal order. It excludes out-of-bounds and occupied cells, chooses the largest positive remaining `cellMobility`, and preserves the first candidate on ties by using the native strict-greater comparison. When none qualifies, it preserves the attacker's starting point and reports no selection.

Paired CI on code head `671857b1220b03a895621d8cf66d98f185a2e1d6`: push run [#47629101761](https://github.com/metastigma-translations/Eustrath/actions/runs/47629101761) (**#924**) and pull_request run [#47629103429](https://github.com/metastigma-translations/Eustrath/actions/runs/47629103429) (**#925**) both succeeded with **483 tests** and `python -m compileall -q tools tests`.

No weighted progress change: the new selector is not yet composed with the runtime's pathfinding setup, destination movement, event Battle creation, or scenario `#attack` dispatcher. Overall remains **36.3%** (Stage 0 86%, Stage 1 75%, Stage 2 61.3%, Stage 3 0%, Stage 4 0%). PR #2 remains open Draft and unmerged.


## 2026-12-06 progress — event-attack movement runtime composition

Composed the standalone candidate selector into `HeadlessScenarioRuntime.move_unit_for_event_attack(...)`. The method now reads the selected Tianerx Optimus `Unit.weaponInfo:` record's own minimum/maximum range (not the other all-weapon union helper), returns immediately when already in range, parses the active `.fd` field map, rebuilds occupancy from `Map.unitList`, uses the attacker's derived movement type and native mobility argument **10000**, then chooses the best available target-centred cell and applies its recovered backpointer route through the direct Map movement path.

The direct Map movement route deliberately does not inherit the `GameStage.unit:moveToCell:` Map-membership gate used by scenario `#move`; it also does not set `didMove`, dispatch moved events, spend attack resources, or render animation/sound. A missing candidate preserves the original position and records the native alert request. Area-weapon event handling and non-Optimus WeaponInfo tables remain separate / unsupported.

Paired CI for head `54d4a8600f4e443fe354b6230ca9fba33d3022f7`: push run [#47631243625](https://github.com/metastigma-translations/Eustrath/actions/runs/47631243625) (**#936**) and pull_request run [#47631247479](https://github.com/metastigma-translations/Eustrath/actions/runs/47631247479) (**#937**) both succeeded. Each job ran **488 tests** and passed `python -m compileall -q tools tests`.

No weighted progress change: movement is now callable end-to-end as a pre-step, but `ScriptInterpreter.attackCommand` still does not invoke `GameStage.unitAttack` / ordinary event Battle. Overall remains **36.3%** (Stage 0 86%, Stage 1 75%, Stage 2 61.3%, Stage 3 0%, Stage 4 0%). PR #2 remains open Draft and unmerged.


## 2026-12-06 progress — ordinary scripted event `#attack` route

Connected the parsed `#attack` directive through the ordinary event-Battle route for Tianerx Optimus WeaponInfo entries 0–4. The runtime validates liveUnits and argument shape, applies selected-weapon movement, builds AttackResult using the deterministic injected hit/critical rolls, applies the script's `$hit` damage override, commits `Unit.usedWeapon:` resources, creates the event Battle with `counterWeapon=-1`, and records the event battle-scene request. The event UI callback is represented by `signal_event_user_touch()`; after that, the existing `finish_event_attack(document)` tail applies destroyed-target kill/event processing, checks game over and clears the Battle.

Five integration tests cover the surviving event-Battle handoff, positive damage override, injected `$hit(-1)` forced destruction, missing-roll atomic failure and area-weapon rejection. The complete CI suite passes **493 tests** on head `f0e92dde15898b5957486c66dc03efacf38b69dd`: push run [#47632249326](https://github.com/metastigma-translations/Eustrath/actions/runs/47632249326) (**#953**) and pull_request run [#47632255845](https://github.com/metastigma-translations/Eustrath/actions/runs/47632255845) (**#954**); both pass `python -m compileall -q tools tests`.

No weighted progress change: the composition is restricted to Tianerx Optimus ordinary weapons 0–4, uses explicit deterministic replay rolls, and does not render/block for the original UI. Arch Thunder / generic event-area scripted attacks, other WeaponInfo tables, player/AI callbacks and a complete early mission remain outstanding. Overall stays **36.3%** (Stage 0 86%, Stage 1 75%, Stage 2 61.3%, Stage 3 0%, Stage 4 0%). PR #2 remains Open Draft and unmerged.


## 2026-12-06 progress — native generic event-area call graph

Recovered the area-weapon branch of GameStage.eventAttackBy:opponent:weapon:damage: (0x1d555) and distinguished it from ordinary event Battle and active-turn Arch Thunder. Area events call aimAreaAttackBy:target: (0x1e17d), then areaAttackByAI:isEvent:damage: (0x178bd) with isEvent=YES. That calls genericAreaAttackByUnit:weapon:isEvent:damage: (0x1d27d), which snapshots liveUnits, skips the attacker, checks each target cell against attackArea, and dispatches eligible units through eventAttackBy:opponent:withAreaWeapon:damage: (0x1d40d). The per-target event path calculates AttackResult and applies HP/hit/evade/crash effects directly rather than creating a Battle. aimAreaAttackBy:target: rejects areaWeaponId == 0; generic IDs 1–6 map to Circular / BlazeSpout / Linear / BigBang shapes (ID 7 returns nil).

The disassembly call graph, four attack-area cell predicates, and read-only scenario target selection are implemented and tested; they are not yet called from execute_section. The generic AI-only nil-target aim-point optimization, per-target damage/HP/kill/event effects, resource step and additional Unit WeaponInfo tables still need implementation. Overall remains **36.3%** (Stage 0 86%, Stage 1 75%, Stage 2 61.3%, Stage 3 0%, Stage 4 0%). PR #2 remains Open Draft and unmerged.


## 2026-12-06 progress — event area shape geometry and target selection

Added tools/attack_area_geometry.py and tests/test_attack_area_geometry.py. The ARMv7 massAttackAreaWithAimPoint: switch maps IDs 0/3/5/6 to CircularAttackArea, 1 to BlazeSpoutAttackArea, 2 to LinearAttackArea and 4 to BigBangAttackArea; ID 7 returns nil. The generic scripted aiming method rejects ID 0, reserved for the dedicated Arch Thunder path. Implemented the four canAttackCell: predicates: inclusive Manhattan circle; BigBang three-cell-wide cardinal cross excluding its origin; Linear forward half-plane plus native half-cell rasterized line; BlazeSpout direction sector with Manhattan reach and orientation-dependent spread.

Also added select_event_area_attack_targets(...) as a pure, read-only helper for the scripted non-nil target path. It checks the native liveUnits.count > 3 guard, uses attacker's cellPosition as origin and opponent's cellPosition as the direction aim point, snapshots and walks liveUnits in order, skips the attacker and includes targets by shape membership without a faction filter. It fails closed for unresolved positions, missing live Units, Arch Thunder ID 0 and invalid shape IDs. This is not yet connected to execute_section or per-target result/HP/kill/resource state changes.

The first CI run reported two incorrect test expectations, not implementation failures: the BigBang fixture omitted a valid outer-arm cell and the BlazeSpout fixture included a cell outside its native angular spread. Both expected tuples were corrected against the decoded predicates. Updated final docs-only head validation: push run #984 passed 507 tests and compileall; paired code validation at the preceding code head is recorded below. Overall remains **36.3%** (Stage 0 86%, Stage 1 75%, Stage 2 61.3%, Stage 3 0%, Stage 4 0%); this isolated geometry/selection work does not close the event-area runtime or mission integration.


### Latest paired CI after geometry and selector work

Branch head `ea618cb275d2c0eebc07e92904fe8389a441ace5`: push run [#47637315090](https://github.com/metastigma-translations/Eustrath/actions/runs/47637315090) (**#976**) and pull_request run [#47637317608](https://github.com/metastigma-translations/Eustrath/actions/runs/47637317608) (**#977**) both succeeded. Each job ran **507 tests** and passed `python -m compileall -q tools tests`. The two intermediate CI failures on the preceding test-fixture commit were corrected: expected selections now match the inclusive BigBang cross and narrower BlazeSpout sector. Overall progress remains **36.3%** (Stage 0 86%, Stage 1 75%, Stage 2 61.3%, Stage 3 0%, Stage 4 0%).


### Final docs-sync head validation

The final docs-sync head is `8473a602b178a245ee6d6e8b6f61221622b55508`. Push run [#47637463457](https://github.com/metastigma-translations/Eustrath/actions/runs/47637463457) (**#984**) completed successfully with **507 tests** and `python -m compileall -q tools tests`. The same 507-test code head had already passed paired push/PR runs #976/#977 immediately before the documentation-only updates. No code behavior changed after those paired runs. The PR remains open Draft and unmerged; weighted progress remains 36.3%.


## 2026-12-06 progress — generic event-area per-target HP / crash consumer

Re-inspected the retained ARMv7 binary (SHA-256 `495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148`) and confirmed the per-target consumer at `GameStage.eventAttackBy:opponent:withAreaWeapon:damage:` (IMP `0x1d40d`, Thumb disassembly at `0x1d40c`). It calls the attacker's `attackResultWithWeapon:againstUnit:damage:` to build a target-specific AttackResult. On hit it calls `dismissFormationOfUnit:`, `showHitEffectWithDamage:isCritical:`, then target `adjustHP:` with negated result damage; when the result's destroyed flag is set it calls `crashUnit:`. On miss it calls `showEvadeEffect`. `Unit.adjustHP:` (IMP `0xf0c1`) calls `adjustedHP:` then stores the returned value as currentHP. This path is direct per-target state mutation, not a Battle scene.

Added `tools/event_area_attack.py` with a preflight/commit helper for the direct HP mutation and `HeadlessScenarioRuntime.process_generic_event_area_target(...)` for the event/effect sequence. Destroyed results reuse the existing `process_kill_with_subject_object(...)` implementation for killing collection, pre-kill flush, crash request, killedUnit collection changes and killed collection. Hit/evade visual requests are recorded without rendering or simulating native waits. The helper does not apply `Battle.applyAttackResult:`, EXP, kill-count, Battle-finish Will, attacked/missed event pairs, or weapon resources. Nine focused tests cover helper projection/commit, HP clamp, miss, stale preflight, unknown fields, hit-effect order, destroy/kill transitions and rejection of a non-live target.

**Boundary kept fail-closed:** all static WeaponInfo tables are now recovered, and the shared `Unit.usedWeapon:` helper supports all 43 native UnitInfo IDs. Generic per-target dynamic `weaponInfo:againstUnit:` / AttackResult calculation is still unimplemented; the outer `genericAreaAttackByUnit:weapon:isEvent:damage:` caller's single post-loop resource call and `execute_section` area-`#attack` integration remain open. No weighted progress change: **36.3% overall; Stage 0 86%, Stage 1 75%, Stage 2 61.3%, Stage 3 0%, Stage 4 0%**.


## 2026-12-06 progress — all static WeaponInfo tables and generic resource getters

Recovered `Unit.initWeaponInfo:` from ARMv7 IMP `0xdd05` / Thumb `0xdd04`. The loader reads UnitInfo.unitId at `+0x2c`, indexes a 44-entry cumulative offset vector at VA `0x6b344`, and slices the 151-record, 0x40-byte WeaponInfo array at VA `0x6d7a0`. The vector describes all 43 IDs (0..42); all fourteen signed words, both flag bytes and names were extracted. The per-Unit ammo array is initialized from each selected record's signed `+0x24` capacity. The existing Optimus symbol remains an alias of native UnitInfo ID 1, preserving the previous calculation path.

Updated `resolve_unit_info(...)` to initialize the native `weapon_info_set`, `num_weapons` and ammo state, preserving consumed ammo on repeat resolution and rebuilding only when the resolved native unitId changes. Generalized `unit_area_weapon_selection(...)`, `unit_is_area_weapon(...)` and `use_weapon_resources(...)` to all extracted native tables. The latter covers the outer generic event-area caller's one post-loop `Unit.usedWeapon:` operation once that caller is connected. Five new table-integrity tests and three non-Optimus resource/getter tests are included.

Confirmed generic area tail mapping in the static database: ID 1 Breath of Fire (UnitInfo ID 3), ID 2 Judgement (ID 6), ID 3 The Last Judgement (ID 7), ID 4 The Abyss (ID 12), ID 5 The Abyss (ID 13), ID 6 The Big Bang (ID 14), ID 7 Hecatomb (ID 15). ID 0 Arch Thunder remains the separate active-turn path; generic shape factory ID 7 returns nil. Static weapon data is now available; dynamic `weaponInfo:againstUnit:` / per-target AttackResult calculations and generic area command dispatch remain unimplemented.

Paired CI for code head `1c287e2f5c44696273b510fc99769ca374877fb4`: push run [#47643708346](https://github.com/metastigma-translations/Eustrath/actions/runs/47643708346) (**#1027**) and pull_request run [#47643712134](https://github.com/metastigma-translations/Eustrath/actions/runs/47643712134) (**#1028**) both succeeded. Each ran **524 tests** and passed `python -m compileall -q tools tests`. The intermediate failures on earlier commits were test expectation mismatches introduced by the newly initialized ammo state / the Hecatomb fixture; both are corrected on this passing head.

No weighted progress change: **36.3% overall; Stage 0 86%, Stage 1 75%, Stage 2 61.3%, Stage 3 0%, Stage 4 0%**. The static data and shared resource leaf reduce the blocker count but do not yet calculate generic per-target AttackResults or run generic scripted event-area attacks through the dispatcher.


## 2026-12-06 progress — generic scripted event-area #attack connected

Completed the native generic scripted event-area path for IDs1–6 on the existing PR #2 branch. The new `HeadlessScenarioRuntime.execute_generic_event_area_attack_command(...)` is atomically dispatched from `execute_section(...)` for the native non-nil-opponent case. Per-line deterministic dice are provided through `event_area_attack_rolls`; the original field grid can be passed via `event_area_attack_field_grids` or read from the scenario's `.fd` map.

The composed order is: validate live attacker/opponent; resolve the final native WeaponInfo area slot; reject Arch Thunder ID0 / nil shape ID7; create the shape; require more than three live Units; select every eligible target in the `liveUnits` snapshot order (attacker excluded, no faction filter); build one `attack_result_with_weapon(..., counter_weapon=-1)` per target; apply the script `$hit` damage-object branch to each result; run the already recovered direct hit/evade/HP/crash consumer; then call `Unit.usedWeapon:` once after the whole target loop. It creates no Battle, records `didAttack`, and exposes the event user-touch condition as a nonblocking handoff. The atomic clone prevents partial HP/resource/event mutation if any target roll or required state is missing.

The path uses all 43 native UnitInfo WeaponInfo tables and the corrected native area-range branch. Current areaWeaponRange switch: ID0 = Arch Thunder aim+attack range; ID1 = trunc(Will/20); IDs2/3 = trunc(Will/6); ID4 = trunc(Will/25); ID5 = 256; ID6 = trunc(Will/10); ID7 = constant 10. Arch Thunder getters are `trunc((Will+10)/40)` and `trunc(Will/20)`. Distance-scaling flags for IDs0..7 are `(1,0,0,0,1,1,0,1)`. The generic shape factory supports ID1 BlazeSpout, ID2 Linear, ID3 Circle, ID4 BigBang, IDs5/6 Circle; ID7 Hecatomb returns nil and is explicitly rejected.

Added three integration tests: complete multi-target hit loop and single resource use after last HP application; atomic rejection when target-roll keys do not match selection; and `execute_section` dispatch through the generic area input rather than ordinary event Battle. Paired GitHub CI on HEAD `60871470310467ca1475932739e4905f8cdc050e`: push run [#47652533377](https://github.com/metastigma-translations/Eustrath/actions/runs/47652533377) (**#1085**) and pull_request run [#47652538911](https://github.com/metastigma-translations/Eustrath/actions/runs/47652538911) (**#1086**) both succeeded with **533 tests** and `python -m compileall -q tools tests`.

Added standalone `native_area_attack_gain_score(...)` and `select_ai_area_attack_aim_point(...)` for the AI nil-target branch: native enemy-minus-ally score with the >2-enemy threshold; Circle/BigBang direct shape scoring; and Linear/BlazeSpout map-clamped ±10 perimeter scan in native X-edge then Y-edge order with strict-greater tie handling. Five regression tests cover score/faction rules, candidate order/count, direct shape cases and early guards. Paired CI on HEAD `f5f9d453ccd35e9d6774f49a3ed008683154efbf`: push #47653968218 (**#1100**) and pull_request #47653971724 (**#1101**) both succeeded with **538 tests** and `python -m compileall -q tools tests`. This is a leaf only: the AI nil-target result has not yet been wired into `aimAreaAttackByAI:target:nil` / `areaAttackByAI:isEvent:damage:`; non-event generic target fan-out, post-loop resource use and active-turn finalization remain open. Player/AI callbacks, real UI/animation/audio, blocking waits, broader victory/defeat and complete playable-mission integration also remain. No weighted re-score: overall 36.3%; Stage 0 86%, Stage 1 75%, Stage 2 61.3%, Stage 3 0%, Stage 4 0%; Combat/AI work-area estimate remains 27% conservatively. No weighted re-score was performed for this checkpoint; the project snapshot remains **36.3% overall** (Stage0 86%, Stage1 75%, Stage2 61.3%, Stage3 0%, Stage4 0%), and the Combat/AI work-area estimate remains 27% conservatively pending full functional review.


## 2026-12-06 progress — AI nil-target area scoring/search leaf

Verified the ARMv7 AI branch in `GameStage.aimAreaAttackByAI:target:nil` (IMP `0x1e17d` / Thumb `0x1e17c`) and `GameStage.gainOfAreaAttack:` (IMP `0x1d169` / Thumb `0x1d168`). Implemented `native_area_attack_gain_score(...)` and `select_ai_area_attack_aim_point(...)` in `tools/attack_area_geometry.py`. The scoring helper walks `liveUnits`, skips active Unit, uses `Unit.isAllyUnit:`, and returns enemy-minus-ally only when enemy count exceeds two. The aim helper performs the native >3 live-Units guard; Circle/BigBang score the origin area directly; Linear/BlazeSpout scan the map-clamped perimeter of the ±10 square in native X-edge then Y-edge order, with strict-greater tie handling.

Added five regression tests for score/faction semantics, more-than-two-enemy threshold, native perimeter count/order/tie, direct shape handling and input guards. Paired CI on `f5f9d453ccd35e9d6774f49a3ed008683154efbf`: push [#47653968218](https://github.com/metastigma-translations/Eustrath/actions/runs/47653968218) (**#1100**) and pull_request [#47653971724](https://github.com/metastigma-translations/Eustrath/actions/runs/47653971724) (**#1101**) both passed **538 tests** and `python -m compileall -q tools tests`.

This remains a tested leaf: the returned aim point is not yet connected to `aimAreaAttackByAI:target:nil` / `areaAttackByAI:isEvent:damage:`, and the non-event generic target fan-out, one post-loop resource step and active-turn completion for generic area IDs are not composed. No weighted re-score: **36.3% overall** (Stage0 86%, Stage1 75%, Stage2 61.3%, Stage3 0%, Stage4 0%); Combat/AI work-area estimate remains 27% conservatively.


## 2026-12-06 progress — active-turn non-event generic area path connected

Composed the remaining generic active-turn area caller for areaWeaponId1–6 on the existing PR #2 branch. `HeadlessScenarioRuntime.area_attack(field_grid, rolls_by_target)` now branches by the final native WeaponInfo area ID: Arch Thunder ID0 continues through its dedicated `produce_arch_thunder_attack_results(...)` producer, while IDs1–6 use `produce_generic_area_attack_results(...)`.

The generic producer runs the verified `select_ai_area_attack_aim_point(...)` nil-target search, then `select_ai_area_attack_targets(...)` over the `liveUnits` snapshot. It skips the active attacker, tests each remaining cell against the selected native shape, preserves live-unit order and does not faction-filter the victim list. It builds each target's AttackResult through the native area wrapper, validates the complete target-roll batch, and queues each copied 0x30-byte result. The enclosing `area_attack(...)` caller preflights resource inputs, invokes `Unit.usedWeapon:` exactly once after the full result loop, sets `didAttack`, clears `attackArea` and signals `turnFinishedCondition` in native order.

After that signal, the existing `finish_turn_combat_branch(...)` recognizes the stage-level resource handoff and dispatches the shared `finish_area_attack(...)` result consumer without creating a Battle. A new integration test uses BigBang ID4 to select three live targets, verifies their native order and queued result records, checks the single resource call and state/signal order, then runs finishAreaAttack and verifies all three target applications and result-queue cleanup.

Paired CI for HEAD `4877a1d8a90e3efac9548fd75511006fd1194020`: push run [#47655644722](https://github.com/metastigma-translations/Eustrath/actions/runs/47655644722) (**#1145**) and pull_request run [#47655650653](https://github.com/metastigma-translations/Eustrath/actions/runs/47655650653) (**#1146**) both succeeded with **542 tests** and `python -m compileall -q tools tests`. The current docs-only follow-up is validated on HEAD `ee9e8654aaf0f32e6c3eb3d4dde0a400d0818175` by push #1147 and pull_request #1148.

Boundary: this composes the active-turn area action once selected, but does not execute `runNonPlayerTurn` or the AI's higher-level weapon choice / action policy. Player scripting, actual UI/animation/audio, blocking waits, broad victory/defeat evaluation and a complete playable mission remain outstanding. No weighted re-score: **36.3% overall** (Stage0 86%, Stage1 75%, Stage2 61.3%, Stage3 0%, Stage4 0%); Combat/AI work-area estimate remains 27% conservatively.


## 2026-12-06 progress — verified runNonPlayerTurn PP activation prefix

Reconstructed the initial Pilot PP activation portion of ARMv7 `GameStage.runNonPlayerTurn` and added the portable leaf implementations in `tools/pilot_info.py` / `tools/ai_turn.py`, exposed as `HeadlessScenarioRuntime.prepare_non_player_turn_pp_activations(random_nibbles=...)`.

Verified native selectors and IMP / Thumb addresses:
- `GameStage.runNonPlayerTurn`: IMP `0x1dc21`, Thumb `0x1dc20`.
- `Pilot.activatePP:`: IMP `0xbe05`, Thumb `0xbe04`.
- `Pilot.canUsePP:`: IMP `0xbf01`, Thumb `0xbf00`.
- `Pilot.ppDisabled:`: IMP `0xbf4d`, Thumb `0xbf4c`.
- `Pilot.adjustWillPower:`: IMP `0xcca5`, Thumb `0xcca4`.
- `Unit.restoreByAbility:`: IMP `0xe82d`, Thumb `0xe82c`.
- `Unit.repair:`: IMP `0xe871`, Thumb `0xe870`.
- `Unit.isMaxHP`: IMP `0xf07d`, Thumb `0xf07c`.

Recovered branch order:
1. Repeated PP7 while `canUsePP:7`, Will >110 and current HP < ceil(maxHP/2). PP7 restores `maxHP * (ppLevel[7] + 1) / 10` through `restoreByAbility:` / `repair:`, then charges the PP7 ability cost directly from current Will without setting PP flag 7.
2. Enter the offensive PP gate only when active Unit `attackType > 1` and `movePattern != 5`.
3. PP13 requires Will >130 and `canUsePP:13`, then one random low nibble equal to 0.
4. PP8 requires Will >120 and `canUsePP:8`, then one random low nibble less than `ppLevel[8]`. PP13 is evaluated first and its Will deduction affects PP8 eligibility.

`Pilot.canUsePP:` checks current Will >49, positive PP level, then `ppDisabled:`. `ppDisabled:` special-cases PP7 as Unit.isMaxHP, PP11 as always enabled, and other PP slots by the current PP flag. `activatePP:` special-cases PP7 heal and PP11 no-effect, while ordinary PP slots request the Unit effect, set their PP flag and reduce/clamp current Will by `+[Pilot abilityCost:]`. No pending Will accumulator is used for this direct PP activation cost.

The replay accepts an exact tuple of 4-bit values via `random_nibbles`, consumes them only at the two native random-call sites and fails atomically on missing or unused inputs. `HeadlessScenarioRuntime.prepare_non_player_turn_pp_activations(...)` exposes this prefix and records the summary with `complete_ai_callback=False`.

Six native prelude tests plus the runtime wrapper test were added. Paired CI on HEAD `565085a1f58df4d4c956aa2aace6f3a23d48ccf0`: push [#47657237820](https://github.com/metastigma-translations/Eustrath/actions/runs/47657237820) (**#1170**) and pull_request [#47657242044](https://github.com/metastigma-translations/Eustrath/actions/runs/47657242044) (**#1171**) both passed **549 tests** and `python -m compileall -q tools tests`.

Historical boundary at the PP-prefix checkpoint, superseded by the 2026-12-07 one-call headless composer below: at that point repair candidate selection, AI action decisions and the callback dispatcher had not yet been connected. The later composer now runs the recovered non-player decision sequence through the immediate `maybeDoBattle` state changes; actual Objective-C method execution, worker/main-thread scheduling, UI/animation/audio and blocking waits remain outside the headless runtime. `startPlayerTurn` / player scripting and mission-level win/lose completion remain open. No weighted re-score: **36.3% overall** (Stage0 86%, Stage1 75%, Stage2 61.3%, Stage3 0%, Stage4 0%); Combat/AI estimate remains 27% conservatively.

## 2026-12-06 validation — non-player generic area-caller regression

The active-turn non-event generic area path is now covered with a non-player Pilot fixture, not only a player-controlled fixture. The integration test sets `Pilot.playerControlled = NO`, asserts the native `FieldMapScreen.savePlayerPilot:` request occurs before `showAreaAttackSceneByUnit:`, then verifies the existing nil-target aim search, ordered BigBang target fan-out, one post-loop `Unit.usedWeapon:`, `didAttack` / `turnFinishedCondition` handoff, and shared post-signal `finishAreaAttack` consumer. This tests the NPC branch of the `GameStage.areaAttack` caller; it does **not** connect or execute the higher-level `runNonPlayerTurn` callback or AI repair/movement/weapon/action policy.

Paired CI for test commit `3455c698ec16fc2e8b40dd3b57fe11e0dd986fc3`: push run [#47659131765](https://github.com/metastigma-translations/Eustrath/actions/runs/47659131765) (**#1179**) and pull_request run [#47659137368](https://github.com/metastigma-translations/Eustrath/actions/runs/47659137368) (**#1180**) both succeeded. Each job ran **549 tests** and passed `python -m compileall -q tools tests`.

No weighted re-score: **36.3% overall** (Stage 0 86%, Stage 1 75%, Stage 2 61.3%, Stage 3 0%, Stage 4 0%). PR #2 has since been merged as commit `71f88522c933823052cc94fd0fd74de824149120`; the latest post-merge `main` CI (#1184) passed 549 tests and compileall. The next major AI blocker is the unimplemented higher-level `runNonPlayerTurn` callback/policy, not the already-composed generic active-turn area caller.


## 2026-12-06 progress — composed native Map.repairByAI repair action

Recovered Map.repairByAI: (IMP 0xa24d / Thumb 0xa24c), the first repair-capable action branch after the `runNonPlayerTurn` PP activation prelude. The implementation now covers target selection, conditional movement, and the GameStage repair callback as one callable headless operation. `tools/ai_repair.py` exposes `prepare_ai_repair_map(...)`, `select_ai_repair_action(...)`, and `apply_game_stage_repair(...)`; `HeadlessScenarioRuntime.execute_map_repair_by_ai(...)` composes them and applies the native backpointer route only when the chosen approach cell differs from the active Unit's start.

The selector walks Map.unitList order, uses a strict health threshold below 0.5, chooses the most damaged eligible ally, tests adjacent cells left/right/up/down, and chooses the greatest nonzero reachable cellMobility with strict-greater tie retention. It clears the active Unit's own unitPlaced byte before approach-cell selection. Pilot-backed ally checks reproduce nil-Pilot behavior; Unit.health is binary32 currentHP / maxHP.

The repair amount is active Pilot level × 40 + floor(target maxHP / 10). UnitInfo unitId 2 receives the full amount; other repairers receive ceil(amount / 2). Unit.repair: clamps HP, records effect #11 / HP-animation requests on an actual map HP increase, and GameStage.didRepair is set even when no HP is restored. On an actual repair to a faction-0 ally, target-level-adjusted EXP uses Pilot.experience:adjustedForTarget: and the existing Pilot.addExperience: prepare/commit path; Player save / EXP presentation are recorded, Evelin (Pilot ID 11) gains +2 pending Will, and Pilot.repairPPUsed clears only PP flag index 6. GameStage.unitStatusChanged: is recorded at the end. UI, sound and animation are requests only, not rendered or played.

Eighteen focused tests in `test_ai_repair.py` cover 12 selection cases and six execution cases; one additional test in `test_pilot_info.py` verifies the native repair PP index-6 cleanup. The composed tests cover regular vs advanced repair amounts, ally vs non-ally side effects, full HP, conditional movement and the native effect ordering.

Boundary: the live `runNonPlayerTurn` callback still does not evaluate Unit.canRepair, call this operation, or take the early signalTurnFinished / return branch. Remaining target/weapon choice, attack/defend policy, callback dispatch and `startPlayerTurn` player scripting remain open. No weighted re-score: 36.3% overall (Stage 0 86%, Stage 1 75%, Stage 2 61.3%, Stage 3 0%, Stage 4 0%); Combat/AI estimate remains 27% conservatively.

## 2026-12-06 PR #3 — composed native AI repair action

Open PR: [#3 Reconstruct native AI repair selection](https://github.com/metastigma-translations/Eustrath/pull/3). Branch: `research/ai-repair-selection`; base: `949dc4d38861c839fb60aafbd00a58a6072fc2ad`.

Verified branch head immediately before this handoff refresh: `eba1e2acc8b68e976c4c91a65c5353d8cf41062d` (22 commits ahead / 0 behind `main`; eight changed files). The isolated `Map.repairByAI:` operation now includes target selection, conditional backpointer movement and `GameStage.repairUnit:` HP/EXP/Will/PP effects, composed through `HeadlessScenarioRuntime.execute_map_repair_by_ai(...)`.

Eighteen focused tests in `test_ai_repair.py` cover 12 selector cases and six execution cases; one extra `test_pilot_info.py` case verifies repair PP flag index 6. Push [#1222](https://github.com/metastigma-translations/Eustrath/actions/runs/47664903828) and pull_request [#1223](https://github.com/metastigma-translations/Eustrath/actions/runs/47664909922) on that code-and-docs head both passed **568 tests** and `python -m compileall -q tools tests`.

The live `runNonPlayerTurn` callback still does not evaluate `Unit.canRepair`, invoke the isolated repair operation, or take the early `signalTurnFinished` / return branch. Remaining AI target/weapon/attack/defend policy, callback dispatch, `startPlayerTurn` scripting and full mission integration remain outstanding. Weighted overall progress remains **36.3%** (Stage 0 86%, Stage 1 75%, Stage 2 61.3%, Stage 3 0%, Stage 4 0%).


## 2026-12-06 progress — connected the first runNonPlayerTurn repair branch

Revisited the original ARMv7 control flow at `GameStage.runNonPlayerTurn` (IMP `0x1dc21` / Thumb `0x1dc20`). After the already reconstructed PP activation prefix, the method calls activeUnit `Unit.canRepair` (IMP `0xe021` / Thumb `0xe020`), whose body returns whether the repair-module ivar is nonzero. Only on YES does it call `Map.repairByAI:` (IMP `0xa24d` / Thumb `0xa24c`). When that method returns YES, the branch jumps directly to `GameStage.signalTurnFinished` (selector reference at `0x7a0a4`) and returns; when the gate is false or Map returns NO, execution continues into the later AI action policy.

Added `HeadlessScenarioRuntime.execute_non_player_turn_repair_branch(...)`. It composes the injected-random PP prefix, validates the repair-module ivar, records the native `Unit.canRepair` gate, invokes the existing full repair action only when the gate is true, and sets/signals the turn-finished condition only after a successful repair. The report distinguishes successful early return from both fallback cases. It deliberately does not guess the unimplemented continuation into movement/attack/defend policy.

Added three regression tests for: successful repair followed by the early `signalTurnFinished` return; repair module absent (no Map call); and repair module present but no eligible ally (Map returns NO and the AI callback continues). The source/test changes and documentation are on the existing PR #3 branch; no new PR was created and no merge was performed. Push workflow [#1236](https://github.com/metastigma-translations/Eustrath/actions/runs/47665842203) and pull_request workflow [#1237](https://github.com/metastigma-translations/Eustrath/actions/runs/47665848765) both passed on code/test head `fd6fa832d7694682fb03eae700932462d1612015`: each ran **571 tests** and passed `python -m compileall -q tools tests`.

Weighted progress remains unchanged at **36.3% overall** (Stage 0 86%, Stage 1 75%, Stage 2 61.3%, Stage 3 0%, Stage 4 0%). This is one additional callback branch, not a complete AI turn: target/weapon choice, attack and defend policy, battle orchestration, callback completion beyond the repair path, `startPlayerTurn` / player scripting and playable-mission integration remain open.


## 2026-12-06 progress — connected the first generic AI area-attack branch

After the repair branch declines, the ARMv7 `GameStage.runNonPlayerTurn` path now composes its first generic area-weapon route. Verified order: request `Map.getShortestPathFromUnit:`; require `movePattern != 0`; read `attackPreference` and continue to this branch only for value 2; read `Unit.areaWeaponIndex`; check `Unit.isWeaponAvailable:distance:moved:isCounter:` at distance 0 / moved NO / isCounter NO; then call `aimAreaAttackByAI:target:nil`. A successful aim stores `GameStage.activeWeapon`, invokes `GameStage.areaAttackByAI:isEvent:damage:` with `isEvent=NO`, `damage=0`, sets `didAttack=YES`, signals `turnFinishedCondition` and returns early. A false gate or unselected aim remains an explicit continuation to the rest of the AI policy.

Reconstructed the weapon availability leaf in `tools/combat_resources.py`: a zero WeaponInfo minimum-range marker identifies area weapons, rejects counter use and sources the maximum range from `Unit.areaWeaponRange`; the read-only gate then checks the Unit's current ammo slot, current EN versus WeaponInfo EN cost, current Pilot Will versus WeaponInfo Will requirement, the moved-attack flag where applicable, and inclusive range bounds. Six focused tests cover area availability, counter rejection, ammo, EN, Will and maximum range.

Added the distinct headless `execute_area_attack_by_ai(...)` wrapper. Native order is `FieldMapScreen.showAreaAttackSceneByUnit:` -> re-read `Unit.areaWeaponIndex` -> `genericAreaAttackByUnit:weapon:isEvent:damage:` target/result loop using the caller's already-selected aim point -> one `Unit.usedWeapon:` resource step. The wrapper does **not** save the Player Pilot, set `didAttack`, clear `attackArea`, or signal the turn condition; those latter two action-completion writes happen in the outer `runNonPlayerTurn` caller after it returns. This is intentionally separate from the manual/player `GameStage.areaAttack` composition, which has a different save/cleanup/signal sequence.

Five new tests cover successful BigBang area execution and native ordering, unavailable ammo, no aim with too few live Units, non-area preference and zero movePattern. Paired CI on code/test head `72e749668b3978218b291fc05cb6c69b47654a06`: push [#1253](https://github.com/metastigma-translations/Eustrath/actions/runs/47667989491) and pull_request [#1254](https://github.com/metastigma-translations/Eustrath/actions/runs/47667994915) both passed **582 tests** and `python -m compileall -q tools tests`.

Boundary: only the first generic area-attack branch has joined the already-connected repair branch. `Map.getShortestPathFromUnit:` is recorded, but its result is not yet materialized. Ordinary single-target weapon/target choice, `attackRangeAfterMove` use in the AI path, normal attack calculation/action, movement selection, defend fallback, and the remaining AI callback are still open. No full AI turn or playable mission is claimed. Weighted progress remains **36.3% overall** (Stage 0 86%, Stage 1 75%, Stage 2 61.3%, Stage 3 0%, Stage 4 0%); Combat/AI estimate remains 27% conservatively.


## 2026-12-06 progress — native temporary defensive PP expectation semantics

Recovered `Pilot.tempActPP:` (IMP `0xcd11` / Thumb `0xcd10`), `Pilot.cancelTempActPP:` (IMP `0xb7c1` / Thumb `0xb7c0`), and `GameStage.unit:mayUsePP:minWill:expectation:` (IMP `0x1d981` / Thumb `0x1d980`). Added a separate 15-byte `PilotState.temp_pp_flags` array. The temporary activation rejects PP7 / PP11; for other PP indices it rechecks `canUsePP:` and sets both the ordinary and temporary flag bytes. Cancellation clears both only when the temporary flag is set; it does not change PP level or Will.

Implemented the `mayUsePP` leaf in `tools/ai_expectation.py`: require `canUsePP:`, then current Will strictly greater than the provided minimum; temporarily activate the PP; get a candidate expectation from the injected evaluator; always cancel the temporary flags before comparing; and permanently call `activatePP:` only when the candidate's binary64 score is strictly greater than the current score. The Objective-C expectation encoding is `{?=di{?=ii}@i}` (28 bytes); the leading double is compared and the remaining 20 bytes are preserved opaquely for full-struct copy semantics.

Also composed the defensive PP priority order seen in `runNonPlayerTurn`: PP9 at minimum Will 110; if PP9 improves the expectation, skip PP10 / PP12; otherwise try PP10 at 110 and then PP12 at 125, comparing each attempt against the most recent expectation. Headless APIs are `try_non_player_turn_pp_for_better_expectation(...)` and `try_non_player_turn_defensive_pp_sequence(...)`.

Historical boundary at the PP temporary-state checkpoint: at that point the Map expectation evaluator was unreconstructed. The 2026-12-07 implementation below now supplies the outer Map candidate-cell sweep and inner per-unit scorer as headless leaves. Automatic integration into the live `runNonPlayerTurn` defensive-PP callback remains outstanding.

Five tests in `tests/test_pilot_info.py` cover temporary PP flags and cancellation. Twelve tests in `tests/test_ai_expectation.py` cover the 28-byte expectation layout, strict comparison, cleanup on exceptions, real activation and PP9/10/12 score chaining. Paired CI on code/test head `ed01bf4564b6dd7e1378110cc91c59dfcc1be850`: push [#1281](https://github.com/metastigma-translations/Eustrath/actions/runs/47671041662) and pull_request [#1282](https://github.com/metastigma-translations/Eustrath/actions/runs/47671050037) both passed **599 tests** and `python -m compileall -q tools tests`.

Weighted project progress remains unchanged at **36.3% overall** (Stage 0 86%, Stage 1 75%, Stage 2 61.3%, Stage 3 0%, Stage 4 0%). Remaining callback blockers include the native Map expectation scorer, the materialized `Map.getShortestPathFromUnit:` path, ordinary single-target choice / attack, movement and defend fallback, and full turn / mission integration.


## 2026-12-06 progress — native per-target attack expectation score

Reconstructed `Unit.attackExpectationWithWeapon:againstUnit:isCounter:` (IMP `0x28885`) as a pure combat-calculation leaf in `tools/combat_calculation.py`. It reuses the already reconstructed `calculationWithWeapon:againstUnit:` result and calculates the native binary64 score: normal damage unless lethal; on lethal, add the attacker's `maxHP`, multiply the value by ten for a non-counter or one for a counter, and double hit chance; then apply the attacker's `excellentAccuracy` / `goodAccuracy` / `poorAccuracy` band multiplier (1.5 / 1.2 / 1.0 / 0.5).

The three accuracy getters are indexed by `Unit.attackType` into the native 4×3 signed-int table at VA `0x6b908`: attackType0=(95,90,50), 1=(90,80,40), 2=(85,70,30), 3=(70,50,15). New helpers expose those thresholds, select the exact multiplier, and calculate an `AttackExpectation` record without mutating HP, ammo, EN, Will or stage state.

Five new tests cover the four threshold profiles, all four multiplier bands, nonlethal score, the tenfold non-counter lethal reward and the counter lethal reward. Paired CI on code/test head `fa8db4843552d32b5671ec0641b7011b2afcb3c2`: push [#1297](https://github.com/metastigma-translations/Eustrath/actions/runs/47671884858) and pull_request [#1298](https://github.com/metastigma-translations/Eustrath/actions/runs/47671890034) both passed **604 tests** and `python -m compileall -q tools tests`.

Boundary: this is only the per-target score leaf called from `Map.battleExpectationOfUnit:atPosition:moved:`. The Map-level method still needs the `liveUnits` enemy scan, `Unit.weaponForAttackAgainst:hasMoved:isCounter:` selection for both sides, attackType-dependent attacker-vs-counter score combination, strict best-target update and position save/restore across candidate cells. Therefore the PP9/PP10/PP12 callback helper still consumes an injected Map-level expectation; the live defensive decision is not connected. Overall weighted project progress remains **36.3%** (Stage0 86%, Stage1 75%, Stage2 61.3%, Stage3 0%, Stage4 0%).


## 2026-12-07 progress — native Map per-unit battle expectation

Added the per-target scan in tools/ai_expectation.py from ARMv7 IMP Map.battleExpectationOfUnit:atPosition:moved: (0x9cfd). native_unit_is_enemy mirrors Unit.isEnemyUnit: / Pilot.isEnemy: using Pilot faction comparison, including the native nil-Pilot cases; Unit.faction and playerControlled are not substitutes. native_weapon_for_attack mirrors Unit.weaponForAttackAgainst:hasMoved:isCounter: (0x29469): ascending weapon scan, availability gate, area-weapon exclusion, native low-hit, lethal, and nonlethal good/excellent-accuracy decision tree, damage and energy preference. The counter weapon is selected with hasMoved=NO and isCounter=YES; the active weapon uses the method's moved argument and isCounter=NO.

The per-unit evaluator temporarily sets the active Unit's candidate position, walks GameStage.liveUnits in order, chooses and scores each enemy counter before the active Unit's own weapon, applies the attackType combination (own; own/3-counter; own-counter/2; own-counter/10), keeps the first equal-scoring target and restores the original position in finally. Nine new tests cover faction semantics, area exclusion, good/excellent accuracy ranking, lethal/energy preference, attack/counter scoring, stable ties, no-target defaults and exception cleanup.

Historical boundary at the per-unit scorer checkpoint; superseded by the later outer Map.battleExpectation: implementation. The returned numeric score is reconstructed; the remaining opaque 20-byte payload is not fabricated because it includes process-local native identity. The defensive PP9/PP10/PP12 helper still requires the outer Map expectation callback; the live runNonPlayerTurn defensive fallback is not yet end-to-end connected. Weighted project progress remains 36.3%.


Weapon selection and availability both now use native Unit.energyConsumption: semantics: active PP14 removes EN cost for ordinary (non-area) weapons, but not area weapons. An additional availability test covers the PP14 discount at zero current EN. Missing weapon indexes remain `-1`; the per-unit scorer follows the native negative-own-weapon branch and drops that enemy candidate even when its counter weapon is available.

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

Historical initial post-PP checkpoint (superseded by the completed route section below): the selected-opponent branch records the full-force, movement, psychic and maybeDoBattle requests. At that point the no-opponent branch only recorded a Map.moveAsMovePattern: request; the target-selection and approach-routing phases were connected in the later completion.

This was the initial post-PP checkpoint: the aiUseFullForce and psychic-PP leaves were still separate requests at that point. The later 2026-12-07 completion below supersedes that boundary and connects the selected-opponent PP decision leaves. Attack-panel rendering and maybeDoBattle's downstream battle/UI wait remain external; the method does not signal turnFinishedCondition. The original tests covered selected-target movement/argument order, the no-opponent move-pattern fallback, and the same-cell no-wait branch.


## 2026-12-07 progress — complete the selected-target / targetless branch after PP

The accepted NativeMapBattleExpectationReport is now attached to NativeDefensivePPActionsReport. It is the report whose score actually survives the PP comparison: baseline initially, then only a candidate whose score strictly improves the accepted expectation. This preserves the position, opponent and weapon indexes needed by the next runNonPlayerTurn block.

Added execute_non_player_turn_post_pp_action(...) and connected it to the one-call composer whenever the native Map report is available. The selected-opponent branch follows the recovered order: Unit.aiUseFullForce request; GameStage.activeWeapon = report +8; when CGPoint differs, set didMove, request _DLWaitTime with raw argument 0x33333333, invoke Map.moveUnit:toCell: using the existing mobility backpointers for logical Unit position updates, then request focusActiveUnit; invoke Unit.aiUsePsychicsAgainst:opponentWeapon:withWeapon: with the corrected native ABI arguments (report +0x18 in `opponentWeapon` / r3; report +0x08 on the stack as `withWeapon`); request showAttackPanelForAIAttack; store opponentUnit and opponentWeapon=-1; finally request maybeDoBattle.

Historical intermediate checkpoint, superseded by the completed MovePattern selector/router and nil-opponent `maybeDoBattle` integration documented below. The no-opponent branch now runs target selection and approach routing before `maybeDoBattle`; no movement wait is requested when the approach result is the actor's current cell.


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


- **2026-12-07 — no weighted progress change (36.3% overall, Stage 2: 61.3%).** Completed the second phase of native `Map.moveAsMovePattern:` (ARMv7 IMP `0xabed`): target-rooted backpointer-map preparation with fixed `0x26ac` mobility, preservation of the first actor-rooted reachability buffer, `Map.placeAllUnits`, the FIFO approach-cell search, the native right/down/left/up neighbour order, the `> 0x2710` actor-reachability gate, target-map mobility scoring, the `abs(abs(dx)-abs(dy))` tie metric, and the no-op when the chosen point equals the actor origin. The selected point is carried through the enemy-only `Map.moveUnit:toCell:` landing-cell resolution and backpointer path helper. The post-PP headless runtime now invokes the route phase, records wait/focus/movement requests, and applies the logical route waypoints to `Unit.cellPosition`; visual animation remains external. Focused tests cover an isolated target, an occupied chain, enemy-safe landing, and the post-PP runtime handoff. Weighted progress remains unchanged because the route is now one reconstructed AI leaf, not a complete native AI turn or playable mission.


- **2026-12-07 — no weighted progress change (36.3% overall, Stage 2: 61.3%).** Rechecked the final block of `Map.moveAsMovePattern:` against the retained ARMv7 binary. The non-origin branch does not stop at `Map.moveUnit:toCell:`: it waits with raw `0x33333333`, sends `FieldMapScreen.hideFocus`, performs the map movement, then sends `FieldMapScreen.showAttackPanel:` with argument `2`. The latter request is now recorded by the post-PP headless runtime as a distinct method/argument, and is omitted when the selected point equals the actor's current cell. Regression coverage verifies selector identity, argument value and call ordering before `maybeDoBattle`. Current native MovePattern movement remains headless logical-state simulation; its UI request is not presented as rendered output.


- **2026-12-07 — no weighted progress change (36.3% overall, Stage 2: 61.3%).** Added `HeadlessScenarioRuntime.finish_turn_before_user_touch(document)`, composing the verified native `GameStage.finishTurn` pieces in order: wait for `turnFinishedCondition`; resolve the active area/ordinary combat finalizer; apply final-cell moved events, PP10 cleanup, idle Will trigger and action-gauge effects; prepare `userTouchCondition`; flush/show turn results; stop at the nonblocking user-touch handoff. Unsupported combat results halt before accounting/presentation; an unsignaled turn returns without mutation. The existing `signal_user_touch()` and `finish_turn_presentation(document)` remain the external callback and post-touch hide/music/event-flush stages. Three tests cover the move-only full lifecycle, the unsignaled no-op and duplicate-call rejection. GitHub Actions push run [#1361](https://github.com/metastigma-translations/Eustrath/actions/runs/47756925708) passed **646 tests** and `python -m compileall -q tools tests`. No percentage increase: this composes existing finishTurn features rather than completing a playable mission.


- **2026-12-07 — no weighted progress change (36.3% overall, Stage 2: 61.3%).** Reconstructed the asynchronous handoff after `GameStage.maybeDoBattle`: `processProvoking` collects native `provokedwith` pair events, flushes scene events, and requests `finishedProvoking` on the main thread; `finishedProvoking` tests `sys_battledisagreed`, signaling turn completion when the flag has been re-added or entering battle when it is absent. `enterBattle` now creates `BattleState` with active/opponent units and weapon indexes, records both formation dismissals, and requests `Battle.showBattleScene`. Attack rolls/results, resource consumption and rendering remain separate, explicit steps. Three new tests cover both flag branches, pair-event matching, battle object initialization and fail-closed event flushing. GitHub Actions push run [#1371](https://github.com/metastigma-translations/Eustrath/actions/runs/47757493846) passed **649 tests** and `python -m compileall -q tools tests`.


- **2026-12-07 — no weighted progress change (36.3% overall, Stage 2: 61.3%).** Added `HeadlessScenarioRuntime.execute_battle_show_battle_scene(...)`, reconstructing the ordinary `Battle.showBattleScene` sequence: conditional `Battle.savePlayerStatus` / `FieldScreen.savePlayerPilot:`; primary `AttackResult` creation with the Battle's `counterWeapon` argument; attacker `Unit.usedWeapon:`; conditional reverse `AttackResult` using the positive defender weapon slot and `counterWeapon=-1`; defender `Unit.usedWeapon:`; then the `Battle.showBattleAnimation` request. Corrected `attack_result_with_weapon` to accept a nonnegative `counterWeapon` slot: it is neutral for primary calculation and controls whether the native Battle caller builds a reverse result, while only `-2/-3` apply the recovered special damage/hit modifiers. Result and both resource steps are preflighted on a detached state; counter dice are required only when the reverse branch is reached. The method intentionally stops before HP/EXP application; the existing `finish_battle_scene()` handles the later callback and `turnFinishedCondition` signal. Four focused tests were added. GitHub Actions push run [#1385](https://github.com/metastigma-translations/Eustrath/actions/runs/47760635681) and pull_request run [#1384](https://github.com/metastigma-translations/Eustrath/actions/runs/47760632371) both passed **655 tests** and `python -m compileall -q tools tests`.


- **2026-12-07 — no weighted progress change (36.3% overall, Stage 2: 61.3%).** Added one end-to-end ordinary Battle lifecycle replay spanning `enterBattle`, primary/no-counter `Battle.showBattleScene`, `Battle.battleSceneFinished`, ordinary `GameStage.finishTurn`, the external user-touch signal and the final hide/music/event-flush phase. This validates data/state handoff across the already reconstructed callbacks rather than testing only independent leaves. Fixed `prepare_battle_finish_experience` so a negative `counterResult.damage` sentinel means no reverse AttackResult exists: native code does not inspect the reverse `destroyed/experience/level` fields unless `opponentCountered` is true. The integration fixture initializes both factions explicitly; a living allied Luke is not a `checkGameOver` match because the native predicate scans `destroyedUnits`, not `liveUnits`. GitHub Actions push run [#1407](https://github.com/metastigma-translations/Eustrath/actions/runs/47761553986) and pull_request run [#1406](https://github.com/metastigma-translations/Eustrath/actions/runs/47761545661) both passed **656 tests** and `python -m compileall -q tools tests`.


- **2026-12-07 — no weighted progress change (36.3% overall, Stage 2: 61.3%).** Added `HeadlessScenarioRuntime.continue_after_finished_provoking(...)` to compose the main-thread `finishedProvoking` decision with the next native caller. Restored `sys_battledisagreed` → `signalTurnFinished` returns without map/dice inputs or Battle creation; absent flag → `enterBattle` and the complete ordinary primary/optional counter `Battle.showBattleScene` result/resource sequence up to the `battleSceneFinished` callback boundary. The UI/animation completion callback remains explicit and is not fabricated; existing `finish_battle_scene` and `finish_turn_before_user_touch` handle subsequent callbacks. Two new tests cover the cancel-battle signal and the no-counter battle-entry/scene path. GitHub Actions push run [#1417](https://github.com/metastigma-translations/Eustrath/actions/runs/47761839297) and pull_request run [#1416](https://github.com/metastigma-translations/Eustrath/actions/runs/47761833487) both passed **658 tests** and `python -m compileall -q tools tests`.


- **2026-12-07 — no weighted progress change (36.3% overall, Stage 2: 61.3%).** Extended the selected-opponent `runNonPlayerTurn` psychic continuation through Veto PP4 → Aim PP0 (`isFirst=YES`) → Strengthen PP2 → conditional Elude/Fortify PP1/PP3. The caller ABI is corrected: expectation `+0x18` is passed in `r3` as `opponentWeapon`; expectation `+0x08` is passed on the stack as `withWeapon`. Aim and Strengthen require the original field grid. Elude/Fortify calculates the incoming result with the opponent's weapon slot, probes PP1 and PP3 separately, cancels each probe, and applies the native Doom/lethal/nonlethal attackType selection rules. The outer caller gate now uses the existing `attack_expectation_with_weapon(..., is_counter=False)` leaf for the active weapon, records its native score/lethal/accuracy report, and then uses its nested raw hit/damage words for the recovered Elude/Fortify condition. The scorer was already implemented; this commit connects it to the live headless post-PP continuation. The post-PP integration asserts the exact scorer arguments and report handoff. Paired GitHub Actions push run [#47772100052](https://github.com/metastigma-translations/Eustrath/actions/runs/47772100052) and PR check [#47772105342](https://github.com/metastigma-translations/Eustrath/actions/runs/47772105342/job/146470734502) both succeeded with **680 tests** and `python -m compileall -q tools tests`. Weighted progress remains 36.3% overall / Stage 2 61.3%.


## 2026-12-07 completion — psychic PP decision chain

The selected-opponent post-PP path now runs all four recovered psychic leaves in native selector order: Veto PP4, Aim PP0 (isFirst=YES), Strengthen PP2, then conditional Elude/Fortify PP1/PP3. The call-site ABI at Thumb 0x1df34 is fixed and covered by tests: expectation +0x18 is opponentWeapon in r3; expectation +0x08 is withWeapon on the stack. Aim and Strengthen use the active Unit's selected weapon; Elude/Fortify uses the incoming opponent weapon.

The Elude/Fortify helper is implemented from IMP 0x280e5 / Thumb 0x280e4. It retains separate probe results for PP1 and PP3, cancels each temporary probe, then selects PP1/PP3 according to the native Doom Pilot, lethal and nonlethal attackType branches. Strict PP3 / PP1 selection thresholds and the type-specific maxHP/currentHP comparisons are covered by five new focused tests.

The outer aiUsePsychicsAgainst: call gate now invokes `attack_expectation_with_weapon(..., is_counter=False)` for the active selected weapon. The returned report preserves the native binary64 score, lethal flag, accuracy band, and nested raw AttackCalculation; the raw hit field is used for the caller's type-specific low-hit gate, while the expectation's doubled lethal hit is retained only in its score report. The integration stores the expectation on the post-PP action result and emits the native score details in the scene event. Rendering, animation, audio and real worker/main-thread scheduling remain external boundaries. The selector showAttackPanelForAIAttack is loaded by the native callback but not messaged there.

Paired CI on commit eff29917f94a99d648064606d9173cd7c7de3d24: push run #47772100052 (https://github.com/metastigma-translations/Eustrath/actions/runs/47772100052) and pull_request check #47772105342 (https://github.com/metastigma-translations/Eustrath/actions/runs/47772105342/job/146470734502) both passed 680 tests and python -m compileall -q tools tests. Weighted project progress remains 36.3% overall (Stage 0 86%, Stage 1 75%, Stage 2 61.3%, Stage 3 0%, Stage 4 0%); no project-wide weighted increase is claimed.

## 2026-12-07 — one-call headless runNonPlayerTurn through maybeDoBattle

`HeadlessScenarioRuntime.execute_non_player_turn_area_then_defensive_pp_fallback(...)` is now tested as the single entry point for the recovered non-player decision path. The selected-opponent integration runs, in order: PP activation prefix; `Unit.canRepair` gate and repair decline; `Map.getShortestPathFromUnit:` preparation; non-area attack-preference fallback; native `Map.battleExpectation:`; PP9/PP10/PP12 sequence; PP5 decision; `Veto PP4 → Aim PP0 → Strengthen PP2 → conditional Elude/Fortify PP1/PP3`; then `maybeDoBattle`.

The test supplies a controlled native Map-expectation report for a selected opponent at the active Unit's current position, allowing the entire composer to execute in one call without fabricating a movement wait. It asserts the Map scorer handoff, report propagation, state writes (`activeWeapon`, `opponentUnit`, `opponentWeapon=-1`, `didAttack=NO`), and native scene-event order through `removeFlag:@"sys_battledisagreed"` and the `performSelectorInBackground:withObject:` request for `processProvoking`. Existing tests still cover the targetless / no-opponent branch separately, where `Map.moveAsMovePattern:` leads to synchronous `signalTurnFinished`.

Boundary: this is a deterministic headless composition. The original Objective-C `runNonPlayerTurn` method is not invoked inside its app process. The background `processProvoking` worker, main-thread `finishedProvoking` callback, actual battle UI/animation/audio, and blocking waits remain separate callback/UI boundaries. Inputs that correspond to native randomness and the original `.fd` field grid remain explicit deterministic/runtime inputs.

GitHub Actions push run [#47773255042](https://github.com/metastigma-translations/Eustrath/actions/runs/47773255042) passed **681 tests** and `python -m compileall -q tools tests` on commit `51685db4c5642cf60f72cc98137cb106ff10a4b9`. Weighted progress remains **36.3% overall / Stage 2 61.3%**; no project-wide re-score is claimed from the composition test alone.

## 2026-12-07 — NPC AI → Battle → finishTurn integration

Extended the selected-opponent NPC integration from the `maybeDoBattle` scheduling boundary through the existing battle and turn-finalization callbacks. The test now begins with `HeadlessScenarioRuntime.prepare_active_unit_turn(...)`, validating the native `playATurn` prefix (active-Unit energy recovery, turn PP cleanup, action-flag reset and `turnFinishedCondition` preparation) before calling `execute_non_player_turn_area_then_defensive_pp_fallback(...)`.

After the AI composer removes `sys_battledisagreed` and requests `processProvoking`, the test explicitly calls `process_provoking(...)` and `continue_after_finished_provoking(...)`. With no provoked event re-adding the disagreement flag, the continuation creates the ordinary Battle and executes `Battle.showBattleScene`: primary AttackResult, `Unit.usedWeapon:` resource consumption and animation request. The test then calls `finish_battle_scene()`, `finish_turn_before_user_touch()`, the external `signal_user_touch()`, and `finish_turn_presentation()`, verifying the ordinary `finishBattle` branch, gauge accounting, results wait, screen cleanup, music stop and final event flush.

The Map report in this end-to-end fixture is controlled/injected so the test focuses on continuity across the AI / worker / main-thread / Battle / finishTurn handoffs. Native Map expectation calculation, per-leaf AI decisions, provoking event collection and each Battle/finishTurn component continue to have separate focused tests. The worker and main-thread callback entry points are called explicitly and sequentially in this deterministic headless test; no actual OS worker/main thread is created.

GitHub Actions push run [#47777843891](https://github.com/metastigma-translations/Eustrath/actions/runs/47777843891) passed **681 tests** and `python -m compileall -q tools tests` on code commit `92bd9e0d5a55ab5d74d419a5c4d656cdd114d618`. Weighted progress remains **36.3% overall / Stage 2 61.3%**; the battle lifecycle test is not a complete early-mission win/lose replay.


### 2026-12-07 — Stage01 original-map integration hook

The existing Stage01 opening fixture continues to verify native Unit/Pilot definition resolution. Added an opt-in external-data regression that, when `EUSTRATH_RECOVERY_BUNDLE` points to the extracted Library bundle, executes the actual `Stage01.txt` section 1 and builds movement maps for all eight starting units from the original 30×30 `Stage01.fd` grid. The original scenario/map payloads remain outside Git. Public CI skips the opt-in source-data check when the Library bundle is not present; its test result is reported separately from the standard CI suite.

This is a stage-start / terrain-mobility integration check, not a complete Stage01 mission replay and not a weighted-progress increase. Overall progress remains 36.3%; Stage 2 remains 61.3%.


- **2026-12-07 — no weighted progress change (36.3% overall, Stage 2: 61.3%).** Corrected the native `GameStage.checkGameOver` collection source: ARMv7 ivar metadata and the method body show it enumerates `destroyedUnits` (+0x48), not `liveUnits` (+0x44). The native `Pilot.initializeWithPilotId:` also sets new Pilots to faction 1; `pilotJoin:` promotes joined Pilots to faction 0. The runtime defaults and earlier regression assumptions are corrected. New tests distinguish a living Luke from a destroyed ally Luke and prove that the current kill target is only seen on the next destroyed-collection pass. The opt-in external Stage01 source-data regression now also exercises the original `any-enemy isdestroyed → section 2` and `timeelapsed → section 7` triggers using the real source script and original field grid. GitHub Actions push [#47784105171](https://github.com/metastigma-translations/Eustrath/actions/runs/47784105171) and pull_request [#47784113490](https://github.com/metastigma-translations/Eustrath/actions/runs/47784113490) both passed **683 tests** (one external-data test skipped because the Library bundle is not present on GitHub runners) and `python -m compileall -q tools tests`. The external-data test is not claimed as executed by CI. Overall progress remains 36.3%; Stage 2 remains 61.3%.


- **2026-12-07 — no weighted progress change (36.3% overall, Stage 2: 61.3%).** Added an always-on integration regression for the Stage01 event dispatch mechanics: a destroyed unpiloted enemy matches the native `any-enemy isdestroyed` registration and runs section 2's `if/elseif` branch; a supplied time delta of 100 then matches `timeelapsed` and runs section 7. A living ally Luke remains in `liveUnits` without satisfying `checkGameOver`, which is based on `destroyedUnits`. Paired GitHub Actions push [#47784754460](https://github.com/metastigma-translations/Eustrath/actions/runs/47784754460) and pull_request [#47784764576](https://github.com/metastigma-translations/Eustrath/actions/runs/47784764576) both passed **684 tests** (one external Stage01 source-data test skipped) and `python -m compileall -q tools tests`. The always-on fixture validates event mechanics; the opt-in original-archive test remains unexecuted by public CI. Weighted progress remains 36.3% overall / Stage 2 61.3%.

## 2026-12-07 — Stage01 test now consumes the original encrypted source

Corrected the opt-in Stage01 source-data regression so it no longer treats the recovery bundle's decoded `Stage01.txt` as an original game file. The test now requires `EUSTRATH_ORIGINAL_ARCHIVE_ROOT` to point to the extracted root of the user-supplied `Eustrath HD.7z`; it reads `Stage01.isn` and `Stage01.fd` directly from that root, decrypts `.isn` through `tools.eustrath_des.decrypt_scenario_bytes()`, then parses the decrypted UTF-8 scenario. It does not read the recovery bundle's `.txt` output.

Source-data verification against the retained archive:
- `Stage01.isn`: 10,617 bytes; SHA-256 `df90a125f56fac07a5d4d028edd51895c0cf6649c3647356c5f56c641808c130`.
- The project's DES decoder produces bytes identical to the recovery bundle's decoded `Stage01.txt`: 10,617 bytes; SHA-256 `283cdac5d3ad42e625f3797b9e587eb0ee1d88244a123e174dd6cccce43ee4df`.
- Original `Stage01.fd`: 2,729 bytes; SHA-256 `42bbd0bfe17421c2fcd41da76e5adcf676b36a61db8aeb8fbe75753f91eaced4`. Its bytes are identical to the recovery bundle's map; the grid is 30×30 (900 cells) with 10 terrain codes.

The original script and map are therefore byte-verified against the recovery copies. This source-identity check is not a claim that the full local HeadlessScenarioRuntime opt-in test has been executed in this session. The test/code change is commit `6d2778c099166cb2ff5da0995fcdca0668670501`; paired GitHub Actions push run [#47786745308](https://github.com/metastigma-translations/Eustrath/actions/runs/47786745308) and pull_request run [#47786752923](https://github.com/metastigma-translations/Eustrath/actions/runs/47786752923) both passed **684 tests** with one skipped opt-in source-data test, plus `python -m compileall -q tools tests`. The skip is expected: public CI cannot access the private Library archive. The updated test's invocation is documented in `docs/HEADLESS_RUNTIME.md`.

No weighted progress increase is claimed. Overall remains **36.3%**; Stage 2 remains **61.3%**. The test covers Stage01 startup, initial mobility maps, and opening events, not a complete win/lose mission replay.


## 2026-12-07 — local original-archive regression completed

The source ZIP supplied for this verification has embedded commit marker `0536df1bd7829f2552f8909cc2522554c1f38a1f`, exactly matching the PR #3 head tested. Extracted original game data stayed in a temporary local workspace and was not committed or uploaded to GitHub.

Set `EUSTRATH_ORIGINAL_ARCHIVE_ROOT` to the extracted original archive root. The specific opt-in regression `test_external_stage01_original_isn_and_map_drive_starting_unit_mobility` passed against the original `Stage01.isn` and `Stage01.fd`. The full suite also passed with that variable set: **684 tests, zero skipped** (`Ran 684 tests in 0.471s`); `python -m compileall -q tools tests` passed.

The run exercised runtime DES decryption of the 10,617-byte original `.isn`, parsing and execution of Stage01 section 1, resolution of 8 starting Units and 9 Pilots, registration of 6 events, parsing of the 30×30 original map and generation of all 8 starting-unit mobility maps. It then killed Scout-1 and verified the real section-2 conditional dispatch, followed by the 100-tick event dispatch to section 7.

Input identity:
- `Stage01.isn`: SHA-256 `df90a125f56fac07a5d4d028edd51895c0cf6649c3647356c5f56c641808c130`.
- `Stage01.fd`: SHA-256 `42bbd0bfe17421c2fcd41da76e5adcf676b36a61db8aeb8fbe75753f91eaced4`.

This supersedes the earlier note that the full local opt-in integration test had not yet been executed. Public CI still skips that source-backed test because the private archive is unavailable on its runner; the local run is the evidence for the original-data path. No weighted project-progress increase is claimed: 36.3% overall / Stage 2 61.3%. This is not a full Stage01 win/lose mission replay.


## 2026-12-07 — player-turn UI entry trace added

`tools/player_turn_handoff.py` now composes the verified `GameStage.startPlayerTurn` selector sequence after the existing `playATurn` prefix. It records DarkTouch snapshot, FieldMapScreen begin/turn-start/focus operations, tutorial and info-panel requests, native ally focus-pointer style, ordered ActiveUnitList refresh, and the final dynamic `MapUiController.tappedCell:` request. Eight focused tests cover the planner/trace boundaries and fail-closed preconditions.

The new helper is invoked after `runtime.prepare_active_unit_turn(auto_play_mode=False)` as `execute_start_player_turn_handoff(runtime.state, dispatch_report)`. It validates the latest dispatch and records requests only. It does not execute the Focused/Open UI-state handler, resolve the actual focusCell CGPoint, render the map, or simulate player move/attack/ability decisions. Those remain the player-side work still outstanding.

Local validation on the supplied checkout, with `EUSTRATH_ORIGINAL_ARCHIVE_ROOT` pointing to the extracted original archive: **692 tests passed, zero skipped**, including the original Stage01 `.isn` / `.fd` source-backed test; `python -m compileall -q tools tests` passed. The project completion estimate remains **36.3% overall** (Stage 0 86%, Stage 1 75%, Stage 2 61.3%, Stage 3 0%, Stage 4 0%). The Combat/AI/full-turn estimate remains 27%; no weighted increase is claimed for a UI handoff trace without player command execution or mission-level validation.

## 2026-12-07 — focused/default map tap state traced

Added `tools/focused_map_ui_state.py` and `tests/test_focused_map_ui_state.py`. On the explicitly resolved `FocusedMapUiController` / `FocusedMapUiStateDefault` branch, the helper follows the controller's current-state dispatch through the state method and records `showDefaultMenu` then `updateBasicInfoPanels` in native order. It does not infer a concrete controller from the generic tap request; the `OpenMapUiController` family is kept separate.

Native Thumb bodies: `FocusedMapUiController.beginUserTurn` `0x46508` selects `FocusedMapUiState.stateDefault`; `FocusedMapUiController.tappedCell:` `0x45f4c` forwards to current state's `tappedCell:withController:`; `FocusedMapUiStateDefault.tappedCell:withController:` `0x457a8` sends the two controller messages; `FocusedMapUiController.showDefaultMenu` is `0x46700`; `MapUiController.updateBasicInfoPanels` is `0x451b8`. The `showDefaultMenu` internals and rendered panel updates remain unexecuted requests, not claimed game-state transitions.

Seven new focused tests cover the ordered selector trace, strict controller/state gating, preceding-dispatch validation, duplicate callback rejection, and no fabricated focus point or gameplay action. Full local validation with `EUSTRATH_ORIGINAL_ARCHIVE_ROOT` set: **699 tests passed, zero skipped**, including the original Stage01 encrypted script/map opt-in test; `python -m compileall -q tools tests` passed. Public CI has no access to the private original archive and skips only that opt-in test. Weighted project progress remains **36.3% overall** / Stage 2 **61.3%**; the Combat/AI/full-turn sub-estimate remains **27%**. The default focused tap callback is a UI handoff leaf, not player command execution or a complete mission milestone.


## 2026-12-07 — focused startPlayerTurn tap selection resolved

Corrected the player-focus handoff so `FieldMapScreen.focusCell` is populated from `GameStage.activeUnit.cellPosition`, as shown by `focusAndActivateActiveUnit` → `focusActiveUnit` → `MapUiController.setFocusOnActiveUnit` → `setFocusOnCell:`. The focused/default map tap now resolves the first Unit at that position using native `Map.unitAtCell:` / `Map.unitList` order.

The default menu branch is composed through its next state setup: if the first Unit is the active Unit (or no Unit is found), request sound 0x21, set selectedUnit to activeUnit, enter `FocusedMapUiStateUnitMenu`, and request action-area/basic-menu/update calls. If a different Unit is first at that cell, enter `FocusedMapUiStateUnitInfo` without the sound and request action-area, field-menu disable and cancel-button setup. `FocusedMapUiStateUnitMenu.tappedCell:withController:` is an empty method; actual menu button callbacks are a separate step. All visual/menu calls remain recorded requests, not rendered UI or player commands.

Added the two Unit-selection/state branches and 10 focused regressions. Local full suite with `EUSTRATH_ORIGINAL_ARCHIVE_ROOT` set: **702 tests passed, zero skipped**, including the original Stage01 source-backed regression; `python -m compileall -q tools tests` passed. Public CI has no access to the private archive and is expected to skip that one opt-in test. Original `.isn` and `.fd` files remain outside Git.

Weighted project completion remains **36.3% overall (36% rounded)**: Stage 0 **86%**, Stage 1 **75%**, Stage 2 **61.3%**, Stage 3 **0%**, Stage 4 **0%**. Combat/AI/full-turn remains **27%**. This is a more complete UI-state trace, not player command execution or a mission milestone.


## 2026-12-07 — focused player button callbacks reverse-engineered

Recovered the native Thumb callback bodies in the supplied ARMv7 Mach-O for `FocusedMapUiController.commandMove` (`0x47410`), `commandAttack` (`0x462e4`), `commandRepair` (`0x46208`), `commandUseAbility` (`0x46274`), `commandAreaAttack:` (`0x460e4`), and `MapUiController.useAbility:` (`0x453c0`). The results are documented in [PLAYER_ACTION_COMMANDS.md](PLAYER_ACTION_COMMANDS.md) and linked from the roadmap.

The callback boundaries are materially different: move performs a native reachability check and calls logical map movement; attack assigns the focused opponent and opens the attack panel without constructing a Battle; repair ends user interaction, applies `GameStage.repairUnit:` and signals the turn; `commandUseAbility` only opens the active Pilot's panel, while `MapUiController.useAbility:` later calls `Pilot.activatePP:`; area attack has a two-stage button/aim/confirmation flow. The selected player area (`effectView.massAttackArea`) must not be replaced with the existing AI nil-target aim search, and the Arch Thunder focus-cell handoff still needs proof.

This is binary research and documentation, not implementation of the player button adapters. No new code tests were run or are claimed for this documentation-only checkpoint. Existing project progress remains **36.3% overall**, Stage 2 **61.3%**, with its existing Combat/AI/full-turn sub-estimate at **27%**. The original executable and game data remain outside Git.


## 2026-12-07 — first focused player-action adapters

Added `tools/player_action_callbacks.py` and six focused regressions in `tests/test_player_action_callbacks.py`:

- `commandMove`: native mobility-map reachability gate; reachable path updates logical Unit positions, sets `didMove`, and requests the UnitMoved state; unreachable cells do not move or set the flag.
- `commandRepair`: runs the existing native repair state transition between `endUserTurn` and `signalTurnFinished`.
- `commandAttack`: assigns `opponentUnit` and requests `showAttackPanel:0`; it intentionally does not create Battle or set `didAttack`.
- `commandUseAbility`: opens the active Pilot's panel only. The separate `MapUiController.useAbility:` adapter makes the active Unit visible through `FieldMapScreen.makeUnitVisible:`, activates the selected PP and records status/wait/resume requests.
- `commandAreaAttack:`: this initial checkpoint implemented only the unselected first press into Arch Thunder Aim or Mass Attack Aim. Later checkpoints below connect selected generic MassAttack and Arch Thunder ID0 confirmation through final turn presentation.

GitHub Actions run [#47801796923](https://github.com/metastigma-translations/Eustrath/actions/runs/47801796923) passed **708 tests** with **1 expected skip** (the optional original Stage01 archive test is unavailable on the public runner); Python compile passed. This CI result includes the six new tests. The original source executable and game data remain outside Git. No full local source-backed suite was rerun in this environment.

At this early checkpoint the player-action implementation was partial. The selected generic MassAttack and Arch Thunder ID0 paths and the finishTurn/result-presentation handoff were connected in later checkpoints below. The full early-mission replay remains open. The functional re-score below supersedes the earlier provisional 36.3% / Stage 2 61.3% estimate.


## 2026-12-07 — ordinary focused player attack reaches Battle scene

Extended `tools/player_action_callbacks.py` from the attack-panel open boundary through the native `BattleSetupController` and delayed GameStage continuation:

- `prepare_focused_player_battle_setup` reproduces attackerType 0 setup, the active weapon chooser with the current `didMove` argument, the opponent's counter chooser with moved=NO / counter=YES, native usability flags, and ally/enemy side assignment from mounted Pilot faction.
- `select_focused_battle_weapon` validates the selected ordinary weapon with the native availability and area-weapon predicates, updates `GameStage.activeWeapon`, and carries the selected index into the BattleSetup controller state.
- `execute_battle_setup_command_engage` mirrors sound 0x20 and `updateAiPsychic`: cancel temporary PP, evaluate Veto / Elude-Fortify / Aim / Strengthen in native order, test `battlePPActive` across PP 0..4, and schedule `engageBattle` after 0 or 1 second. It intentionally retains temporary PP state rather than treating it as permanent `activatePP:` use.
- `execute_battle_setup_engage_battle` closes the setup UI and schedules `maybeDoBattle` after 0.2 seconds. `execute_player_maybe_do_battle` calls the end-user-turn boundary, sets `didAttack = NO`, removes `sys_battledisagreed`, and records the background `processProvoking` request.
- Existing `HeadlessScenarioRuntime.process_provoking`, `finished_provoking`, `enter_battle` and `continue_after_finished_provoking` now have a new player-action integration regression that explicitly steps the async callback boundaries, builds the ordinary Battle result/resource handoff, then runs `finish_battle_scene` and verifies turn-finished signaling.

The native `Pilot.cancelTempActPPs` loop and battle psychic callback reuse the recovered PP helpers. The Elude/Fortify implementation was corrected to mirror its no-learned-PP early return before dereferencing a potentially absent counter weapon; when PP1 or PP3 is learned, an unresolved negative weapon slot still fails closed.

The integration fixture injects deterministic default-weapon chooser outcomes so the test focuses on the callback composition; the chooser and availability functions remain separately exercised. Headless execution still does not create actual OS worker/main threads, render BattleSetup/Battle UI, play sounds or simulate animation/blocking waits. At this earlier player-Battle checkpoint, the selected `massAttackArea` / Arch Thunder confirmation path and later full `finishTurn` / turn-result presentation had not yet been connected; later checkpoints below record those integrations.

At the time this checkpoint was first written, no increase had yet been calculated; the subsequent functional re-score on the same code head is recorded at the top of this file. Full early-mission replay remains outstanding.


## 2026-12-07 — direct UnitMenu finish-turn callback

Recovered and connected `FocusedMapUiController.commandFinishTurn` (Thumb `0x46088`) in `tools/player_action_callbacks.py`. The original sequence is SoundManager sound `0x16` → `FieldMapScreen.endUserTurn` → `GameStage.signalTurnFinished`. The new `execute_focused_command_finish_turn(...)` adapter records the exact order, signals the headless turn-finished predicate, and rejects duplicate signaling. Two focused regressions cover ordering and the duplicate guard.

This is the direct UnitMenu finish/wait command, not the later `GameStage.finishTurn` unit accounting, touch wait, or result-panel presentation. The weighted estimate remains **36.8% overall / Stage 2 62.6%**; the addition is recorded without inflating the functional score. GitHub Actions push run [#47808275586](https://github.com/metastigma-translations/Eustrath/actions/runs/47808275586) succeeded, including the unit-test and compile steps.


## 2026-12-07 — focused player PP11 Heal callback

Connected the native `FocusedMapUiController.commandHeal` / `GameStage.healUnit:` path in `tools/player_action_callbacks.py`. The adapter resolves the focused Unit, reads the active Pilot's PP11 level, computes the target's full native `Unit.maxHP` (including pilot-level and equipment contributions), applies the proportional restoration, then spends PP11 through the existing `activate_pilot_pp(..., 11)` helper. The PP11 branch pays Will cost and does not write a PP flag. The adapter records `Map.includesUnit:`, map effect `40`, HP animation, target status refresh and return to UnitMenu. It keeps visual aiming/effect presentation, real wait timing and actual UI input outside the headless core.

Before target HP is mutated, PP11 activation is validated against an isolated copy of the complete runtime state. A failed PP/Will preflight therefore leaves both target HP and the original scene-event stream unchanged. New tests cover the native computed-MaxHP restore / Will cost and this failed-preflight atomicity guarantee.

GitHub Actions push run [#47810228503](https://github.com/metastigma-translations/Eustrath/actions/runs/47810228503) passed **719 tests with one expected external-archive skip**, and the Python compile step passed. This callback is recorded as a historical functional checkpoint and did not by itself change the fixed-weight score at the time: **36.8% overall (37% rounded), Stage 2 62.6%**. Selected player area confirmation and later `finishTurn` accounting/result presentation were connected in later checkpoints; the full early-mission replay and real app/UI/thread integration remain open.

## 2026-12-07 — player Arch Thunder ID0 UI integration

Recovered the final player-facing area-attack branch from the original ARMv7 Mach-O. The important correction is ownership: `GameStage` keeps a `FieldMapScreen` reference at ivar `+0xa8`, and `GameStage.archThunderAttack` reads `fieldScreen.focusCell` directly. There is no `GameStage.focusCell` ivar or setter. The screen-owned coordinate is copied through `+[Unit setArchThunderAimPoint:]` to the class-global point used for Arch Thunder target selection.

Added `prepare_focused_arch_thunder_aim_mode(...)` and `update_focused_arch_thunder_aim(...)` for native ArchThunderAim overlay setup and focus movement. The two overlays remain separate: the visual AimRange ring and the Arch Thunder attack area. `MapEffectView.canAimCell:` delegates to `Map.isValidCell:`, so focus validity is the current map's bounds, not membership in the AimRange ring. The selected ID0 `commandAreaAttack:` path passes nil to `GameStage.setAttackArea:`, then calls `endUserTurn` and `areaAttack`.

The new end-to-end ID0 regression verifies focus updates, map-boundary checking, target order, native-format result snapshots, one-shot weapon resource use, turn signaling, `finishAreaAttack`, active-Unit finish-turn accounting, turn-results wait, explicit user-touch signal and final screen/event flush. The generic MassAttack IDs1–6 route remains separate and uses the selected view-owned `MassAttackArea` object.

CI on code HEAD [#47819644293](https://github.com/metastigma-translations/Eustrath/actions/runs/47819644293) passed **729 tests** with one expected external-archive skip and `python -m compileall -q tools tests`. The weighted functional estimate is **37.2% overall / Stage 2 63.60%** (Stage 0 86%, Stage 1 75%, Stage 3 0%, Stage 4 0%). Full early-mission integration remains 0%; real rendered UI, blocking waits, worker/main-thread scheduling, remaining NPC policy and broad win/lose rules remain incomplete.


## 2026-12-07 — deterministic NPC area-attack replay

Extended `tests/test_deterministic_replay.py` with
`run_npc_area_attack_replay()` and
`test_npc_area_attack_slice_replays_byte_identically`. The new regression
builds a fixed in-memory NPC combat state (Legnus / Tiana against Inishiard,
PyroKnight and HydroKnight), supplies explicit target roll pairs, and records
the existing `execute_non_player_turn_area_attack_branch` callback.

Two independently initialized runs must yield byte-identical JSONL and
identical final RuntimeState hashes. Assertions cover the native target order,
area-result snapshots, the one-shot weapon-resource consumption,
`did_attack`, the turn-finished signal, changed state hashes and emitted
scene events.

This increases deterministic replay coverage, not functional AI completion:
the fixture does not load original Stage01 data, execute the later NPC
action/defence policy, or prove a complete mission. The overall estimate
remains **37.2% / Stage 2 63.60%**; the early-mission integration work area
remains 0%.

GitHub Actions push run
[#47825327174](https://github.com/metastigma-translations/Eustrath/actions/runs/47825327174)
passed **734 tests** with one expected external-archive skip and
`python -m compileall -q tools tests`.


## 2026-12-07 — deterministic NPC single-target Battle lifecycle replay

Added `run_npc_single_target_battle_replay()` and
`test_npc_single_target_battle_lifecycle_replays_byte_identically` to
`tests/test_deterministic_replay.py`. The eight recorded steps cover active
NPC turn preparation; the existing non-player repair/area/defensive-PP
continuation to a selected ordinary-weapon target and `maybeDoBattle`;
`processProvoking`; `finishedProvoking` / `enterBattle`; Battle primary
result and resource handling; `finishTurn`; an explicit user-touch signal;
and final turn presentation.

The fixture uses Legnus / Tiana and Inishiard. It now executes the
real `evaluate_native_map_battle_expectation()` path: mobility-map setup,
candidate-cell traversal, native enemy scan, both ordinary weapon selectors,
attackType score combination and strict best-candidate retention. The replay
records the evaluated-cell count, selected cell, opponent, own weapon and
incoming defensive weapon index. It does not inject a Map report. The native
NPC caller still stores `GameStage.opponentWeapon=-1` before
`maybeDoBattle`; the incoming weapon used for defensive-risk scoring is not
a counter slot for the ensuing Battle. OS thread scheduling, rendered UI,
real blocking waits and physical user input remain explicit callback
handoffs.

Two independently constructed runs must produce byte-identical JSONL and
identical final RuntimeState hashes. The fixture remains synthetic and is not
an original encrypted `Stage01.isn` mission replay.

CI [#47826818310](https://github.com/metastigma-translations/Eustrath/actions/runs/47826818310)
passed **735 tests**, one expected external-archive skip, and
`python -m compileall -q tools tests`. Weighted progress remains
**37.2% overall / Stage 2 63.60%**; the complete early-mission integration
work area remains 0%.


## 2026-12-07 — NPC defensive PP and reverse Battle counter replay

Added two deterministic replay fixtures to `tests/test_deterministic_replay.py`.

- `run_npc_defensive_pp_replay()` executes the NPC selected-target continuation through the real Elude/Fortify selector. Explicit baseline / PP1 / PP3 calculation words drive the attackType 1 baseline-nonlethal branch; the selector chooses PP3 and records its temporary activation. The selected expectation's incoming weapon slot is 0, while native `runNonPlayerTurn` still stores `GameStage.opponentWeapon = -1` before `maybeDoBattle`. This is defensive PP evaluation, not an NPC-initiated counterattack or a recomputation of damage/map ranking.
- `run_npc_reverse_counter_replay()` exercises ordinary `Battle.showBattleScene` with NPC defender counter slot 0. It records primary then reverse AttackResult creation, both one-shot Unit.usedWeapon resource uses, and `battleSceneFinished` applying both result records. The deterministic counter result is a hit whose HP damage is zero; the test checks `opponentCountered` and counter-result application rather than requiring an HP decrease.

These cover distinct native paths: NPC defensive-PP decision and ordinary Battle reverse-counter resolution. Counter-slot selection itself remains an explicit Battle input in the latter fixture; no counter-selection algorithm is inferred. Neither fixture reads the original encrypted `Stage01.isn`, and neither closes complete early-mission execution.

CI [#47828315519](https://github.com/metastigma-translations/Eustrath/actions/runs/47828315519)
passed **737 tests**, one expected external-archive skip, and
`python -m compileall -q tools tests`. Weighted progress remains
**37.2% overall / Stage 2 63.60%**; the complete early-mission integration
work area remains 0%.


## 2026-12-07 — native BattleSetup counter selection covered by replay

Strengthened `run_npc_reverse_counter_replay()` so the Battle counter slot
is no longer injected. The replay now calls the existing
`prepare_focused_player_battle_setup()`, which executes the recovered native
weapon selector for both sides. The active Unit scan uses the actual
`didMove` flag / `isCounter=False`; the NPC defender scan uses
`moved=False` / `isCounter=True`. The selected counter index is captured,
passed through the real headless `enter_battle()` adapter, and checked against
`Battle.counterWeapon` before primary and reverse Battle results are built.

This closes replay coverage for the native counter weapon choice itself in
the player BattleSetup context. It does not add another selector: the
ascending-slot availability / non-area / damage-hit-energy / accuracy
selection is already implemented by `native_weapon_for_attack()` in
`tools/ai_expectation.py`. The separate NPC `runNonPlayerTurn` continuation
still sets `GameStage.opponentWeapon=-1` after selected-target defensive
evaluation; it must not be described as selecting a counter attack.

The full reverse-counter test now has three recorded steps:
native BattleSetup selection + `enterBattle`, primary/reverse result and
resource creation, then `battleSceneFinished` application. Two independent
runs must produce byte-identical JSONL and identical full RuntimeState hashes.

CI push [#47828974980](https://github.com/metastigma-translations/Eustrath/actions/runs/47828974980)
and PR validation [#47828984550](https://github.com/metastigma-translations/Eustrath/actions/runs/47828984550)
passed **737 tests**, one expected external-archive skip, and
`python -m compileall -q tools tests`. Weighted progress remains
**37.2% overall / Stage 2 63.60%**; replay coverage does not add functional
completion.


## 2026-12-07 — NPC single-target replay now runs native Map scoring

Removed the injected `NativeMapBattleExpectationReport` from
`run_npc_single_target_battle_replay()`. The integrated NPC turn now invokes
the real `evaluate_native_map_battle_expectation()` path through the default
headless runtime. It builds mobility and occupancy maps, traverses candidate
positions, evaluates the live enemy list, invokes native ordinary-weapon
selection for attacker and defender, calculates and combines attack/counter
expectations by attackType, and preserves the strict best cell/target result.

The replay asserts that candidate positions were evaluated, the selected
opponent is Inishiard, the own weapon is valid, the score is present in the
recorder's canonical `$float` format, and the selected position is a native
two-coordinate value. It then verifies the existing callback chain through
`maybeDoBattle`, provoking, Battle primary result, and turn presentation.
The NPC caller still sets `GameStage.opponentWeapon=-1`; its incoming
counter-weapon selection is used for defensive-risk scoring and is not
transferred to Battle as a reverse-fire slot.

This supersedes the earlier injected-report version of this regression.
The test still uses a synthetic in-memory map/Unit/Pilot fixture, not the
original encrypted `Stage01.isn`; full early-mission execution remains open.

CI [#47829631257](https://github.com/metastigma-translations/Eustrath/actions/runs/47829631257)
passed **737 tests**, one expected external-archive skip and
`python -m compileall -q tools tests`. Weighted progress remains
**37.2% overall / Stage 2 63.60%**; replay instrumentation does not add
functional completion.


## 2026-12-07 — native target eligibility and targetless NPC fallback

Rechecked the per-Unit native scorer in the supplied ARMv7 executable.
After the opposing Unit's counter slot is determined for defensive-risk
scoring, the active Unit's own weapon selector runs. At Thumb 0x9e28, a
negative own weapon index branches to 0x9e9e and skips that candidate. This
corrects the prior headless behavior that retained the first enemy when both
attack contributions were zero. The counter weapon alone does not qualify
an enemy as a target.

Updated `evaluate_native_battle_expectation_of_unit()` to skip candidates
with no active-Unit weapon; added regressions for no weapons and a
counter-only enemy. The outer Map scorer still selects the first valid
per-Unit result (even if its score is zero/negative) and then uses strict
greater-than to compare later cells.

Added `run_npc_targetless_move_pattern_replay()` and
`test_npc_targetless_move_pattern_replays_byte_identically()`. Across five
recorded callbacks, the actual native Map scorer returns no opponent, the
post-PP continuation executes MovePattern 4 / targetRegion selection and
approach routing, and the nil-opponent `maybeDoBattle` arm signals
`turnFinishedCondition`. The route fixture selects the active Unit's own
cell, so it correctly does not request `Map.moveUnit:toCell:`; turn finish,
user-touch signaling and final presentation still complete deterministically.
Independent runs must produce byte-identical JSONL and identical full
RuntimeState hashes.

A supplemental local check against the recovery bundle's decoded Stage01
scenario and the archive's original Stage01.fd found the same kind of
targetless case for PyroKnight: 80 candidate positions evaluated, no enemy
retained, MovePattern 4 selected its target region, and the existing cell
won approach routing so no movement was requested. This check used the
decoded recovery-bundle script rather than reading the encrypted Stage01.isn,
and is not a full mission replay.

CI push [#47833312781](https://github.com/metastigma-translations/Eustrath/actions/runs/47833312781)
and PR validation [#47833323918](https://github.com/metastigma-translations/Eustrath/actions/runs/47833323918)
passed **739 tests**, one expected external-archive skip and
`python -m compileall -q tools tests`. Weighted progress remains
**37.2% overall / Stage 2 63.60%**; replay coverage does not increase
functional completion.


## 2026-12-07 — scheduler-driven timeelapsed event dispatch

Connected the original `GameStage.findNextActiveUnit` tail through
`GameStage.timeElapsed` to the headless runtime. The scheduler now passes its
computed `timeTick` into the existing countdown collector after it has
advanced all live Units, then synchronously flushes any resulting `sceneEvents`
using the active scenario document. A timer `go N` callback therefore runs
at the native scheduler boundary before the selected Unit is returned; the
test no longer needs to manually call `collect_timeelapsed_events()` or
`flush_scene_events()`.

Added `test_find_next_active_unit_collects_and_flushes_native_timeelapsed_events`.
The test registers a `$time(5)` condition, gets a larger `timeTick` from a
resolved native Unit/Pilot pair, runs `find_next_active_unit()`, and verifies
the target section flag, one-shot event removal and drained queue. Duplicate
scheduler passes do not redispatch the same event.

A supplemental local sequential 12-cycle check used the recovery bundle's
decoded Stage01 script and original Stage01.fd map. All seven starting NPCs
received one non-player turn via the real Map scorer. None had an attackable
Battle target, so each entered its configured MovePattern target-selection /
approach-routing path. Movement targets were still selected (nearest enemy or
targetRegion as configured); the approach router chose each actor's current
cell, so no movement was requested. On cycle 8, at `stageTime=109.8901` with
`timeTick=10.8802`, the timer registration from Stage01 source line 93
dispatched `go 7` once and was removed. The other three player cycles used an
external finish-turn signal rather than executing player commands; no NPC
movement, combat, kills, or mission outcome occurred. Section 7's three dialogue lines remained UI content and
were not rendered. The scenario input was the decoded recovery-bundle
`Stage01.txt`, not a direct read of encrypted `Stage01.isn`.

CI code/test push [#47838813167](https://github.com/metastigma-translations/Eustrath/actions/runs/47838813167)
and PR validation [#47838830614](https://github.com/metastigma-translations/Eustrath/actions/runs/47838830614)
passed **746 tests**, one expected external-archive skip and
`python -m compileall -q tools tests`. Weighted progress remains
**37.2% overall / Stage 2 63.60%**; this closes a scheduler-event integration
leaf, not the Stage 2 full-early-mission exit condition.


## 2026-12-07 — Stage01 NPC approach routing is correctly stationary in the opening formation

Rechecked the original `Map.placeAllUnits` / `Map.moveAsMovePattern:`
instructions and the seven NPC routes against the recovery-bundle
Stage01 scenario plus original Stage01.fd map. `placeAllUnits` (IMP
0xa00d) marks every Map.unitList position as occupied. The move-pattern FIFO
then clears its actor origin and expands only through reachable orthogonal
neighbours whose placement byte remains occupied; it does not search open
neighbours as a general pathfinder.

At Stage01 start, the seven NPCs have no cardinally adjacent Map.unitList
member. Their MovePattern selectors still choose targets: PyroKnight and
Defender select targetRegion point (7,25); Scout-1..4 and Swordsman select
nearest enemy Huben Draknir (11,22). For each, the FIFO contains only its
origin, so the selected approach equals the current cell and native
`Map.moveUnit:toCell:` is not called. This is expected native behavior,
not a route bug.

Added these assertions to the opt-in original `Stage01.isn` / `Stage01.fd`
integration test. Public CI cannot execute this optional case without the
original archive, so it remains the existing expected external-archive skip.
The local diagnostic used the decoded recovery-bundle Stage01.txt plus the
original Stage01.fd and did not read encrypted Stage01.isn.

No functional progress percentage change: the routing leaf was already
implemented, and this result confirms the current no-move behavior is native.


## 2026-12-07 — Stage01 all-enemies / Section 100 handoff

Added `#gostage`, `#addvis`, and `#subvis` to the verified command
executor. `GameStage.goStage:` is mirrored as three distinct writes:
ordinary stage name -> `nextScenarioName`, `Ending...` -> `endingName`,
and `end...` -> `isFinalStage = YES`. The outer stage loader is not
simulated. Visual commands append requests and do not render.

Added regressions for all three `gostage` cases and the presentation requests,
plus a synthetic `all-enemies isdestroyed -> section 100 -> Stage02` test.
Extended the opt-in encrypted-original Stage01 test to dispatch the actual
section 100 after establishing the native post-kill collections for its
remaining starting enemies. The original Stage01 script then applies the
five ingot rewards, boards Tiana on Huben Draknir, requests the Luke/Tiana
visual, applies the native map move to (4,25), and stores
`nextScenarioName = Stage02`.

The final-section check does **not** simulate the attacks or damage that kill
the enemies; it supplies the post-kill `destroyedUnits` / `liveUnits` /
`Map.unitList` state. It is an opt-in original-data handoff check, not a full
mission replay. Dialogue and visual resources are not rendered, and Stage02
is not loaded.

Weighted progress remains **37.2% overall / Stage 2 63.60%**. This connects
the final Stage01 scenario handoff at the state/command level but does not
meet the complete early-mission win/lose exit condition.


## 2026-12-07 — deterministic player combat replay baselines

Added \`tests/test_player_deterministic_replay.py\` with two byte-identical
JSONL replay fixtures:

- The ordinary player Battle records the focused \`commandAttack\` panel handoff,
  BattleSetup and player psychic-PP path, delayed engage / maybeDoBattle,
  provoking worker/main-thread handoff, Battle creation and primary result,
  one-shot weapon-resource consumption, \`finishTurn\`, explicit user touch,
  and final presentation. BattleSetup weapon selection is fixed as an
  explicit deterministic fixture seam (Tianerx weapon slot 0, no defender
  counter); the later battle/result/resource/turn callbacks are the existing
  headless implementations.
- The player MassAttack replay creates a selected \`BigBangAttackArea\`,
  updates focus, resolves three ordered live targets, writes the native
  0x30-byte result snapshots, consumes weapon resources once, then runs the
  shared area-result and final-turn presentation path.

Each replay runs twice from independently initialized RuntimeState values
and requires byte-identical JSONL plus identical complete state hashes.
Fixed hit/critical rolls are explicit inputs; no RNG is generated. Rendering,
audio playback, worker/main-thread scheduling and blocking UI waits remain
external.

Current code/test HEAD:
\`990e31ccf65735f9ec9e89223758aa6c2448620e\`.

- Push CI [#47863655569](https://github.com/metastigma-translations/Eustrath/actions/runs/47863655569): passed **753 tests**, one expected external-archive skip, and \`python -m compileall -q tools tests\`.
- PR CI [#47863676666](https://github.com/metastigma-translations/Eustrath/actions/runs/47863676666): same result.

Weighted progress remains **37.2% overall / Stage 2 63.60%**. These replays extend deterministic regression coverage but do not claim a new functional subsystem or a completed Stage01 mission. Full original-data Stage01 execution from startup through a verified win or loss remains the Stage 2 exit condition.


## 2026-12-07 — original-data Stage01 first player turn

Added the opt-in deterministic replay
\`tests/test_original_stage01_player_replay.py\`. With
\`EUSTRATH_ORIGINAL_ARCHIVE_ROOT\` pointing to the original archive, the test
decrypts original \`Stage01.isn\`, executes opening section 1, loads original
\`Stage01.fd\`, and follows the real first scheduler decision to
Huben Draknir / Luke. It records \`playATurn\` → \`startPlayerTurn\` handoff,
then applies the explicit player input cell (11,16) through the computed
original-map mobility/backpointer route from (11,22). It then executes
\`commandFinishTurn\`, the shared \`finishTurn\` accounting, explicit
user-touch signal and final presentation. Two fresh runs must produce
byte-identical JSONL and identical full RuntimeState hashes.

Verified original input hashes:
- \`Stage01.isn\`: \`df90a125f56fac07a5d4d028edd51895c0cf6649c3647356c5f56c641808c130\`
- \`Stage01.fd\`: \`42bbd0bfe17421c2fcd41da76e5adcf676b36a61db8aeb8fbe75753f91eaced4\`

This proves one original-data player move and completed player turn. It does
not simulate combat, enemy damage/kills or the full mission. The player target
cell is a deterministic input, not a claimed AI/pathfinding choice.

Full local suite with the original archive configured: **754 tests passed,
zero skips**, and \`python -m compileall -q tools tests\` passed.

Public CI on code head
\`927941441627690ea358b3ac83447306ec964169\`:
- Push [#47865996246](https://github.com/metastigma-translations/Eustrath/actions/runs/47865996246): **754 tests**, two expected external-archive skips, compileall passed.
- PR [#47866014100](https://github.com/metastigma-translations/Eustrath/actions/runs/47866014100): same result.

Weighted progress remains **37.2% overall / Stage 2 63.60%**. The first
original-data player turn extends integration evidence but does not satisfy
the complete early-mission Stage 2 exit condition. Full original Stage01
combat and verified win/loss remain outstanding.


## 2026-12-07 — native minHP default and first original Stage01 Battle

Reconstructed the original ARMv7 \`Unit.initWithIndex:\` initialization:
IMP \`0x1013d\` explicitly writes zero to the \`minHP\` ivar at offset
\`0x30\`. Added that native default to \`resolve_unit_info()\`; explicit
scenario \`#attr minhp\` values remain authoritative. The regression covers
both default-zero behavior and preservation of a scripted override.

This closes the blocker found when the first ordinary Stage01 Battle attempted
to apply HP damage to Swordsman: the original scenario did not assign a
nonzero \`minhp\`, but native Unit initialization had already set it to zero.
With the fix, the original-data Huben Draknir vs Swordsman Battle completes:
weapon slot 0, no defender counter, 95% hit chance, 3095 damage against
2100 HP, weapon resource consumption, Swordsman removal, ordinary
\`finishTurn\` presentation and dispatch of original Section 2.

Added opt-in \`tests/test_original_stage01_combat_replay.py\`. It decrypts
original \`Stage01.isn\`, parses original \`Stage01.fd\`, executes the original
opening, follows the native scheduler / NPC response cycles between two
explicit Huben movement inputs, then runs the first real Battle and kill-event
dispatch. The explicit inputs are moves to (11,16) and (13,16), then attack
Swordsman; deterministic attack rolls are hit=0 / critical=99. This is a
single original-data pass, not a byte-identical repeated replay or a complete
Stage01 win/loss mission.

Original file hashes:
- \`Stage01.isn\`: \`df90a125f56fac07a5d4d028edd51895c0cf6649c3647356c5f56c641808c130\`
- \`Stage01.fd\`: \`42bbd0bfe17421c2fcd41da76e5adcf676b36a61db8aeb8fbe75753f91eaced4\`

Validation:
- Local complete suite with \`EUSTRATH_ORIGINAL_ARCHIVE_ROOT\` configured:
  **755 tests passed, zero skips**; compileall passed.
- Push CI [#47870903593](https://github.com/metastigma-translations/Eustrath/actions/runs/47870903593):
  **755 tests**, three expected external-archive skips; compileall passed.
- PR CI [#47870917294](https://github.com/metastigma-translations/Eustrath/actions/runs/47870917294):
  same result.

Functional weighted score remains **37.2% overall / Stage 2 63.60%**.
The first original-data player Battle advances the evidence for Stage01,
but full original-mission execution through a verified win or loss, remaining
NPC/player action coverage, and subsequent Stage01 sections remain
outstanding.

## 2026-12-07 — native NPC opponent reset and post-kill Stage01 response

Fresh ARMv7 disassembly of GameStage.runNonPlayerTurn (IMP 0x1dc21) showed a direct nil store to GameStage.opponentUnit at ivar offset 0x78, instruction 0x1dc46, before the repair/area/Map expectation decision chain. The one-call headless NPC composer now clears this stale field at entry, including when repair or generic area branches return early. A trace entry records the previous value for deterministic replay inspection.

This fixes an original Stage01 bug found after the first real player Battle: Huben Draknir destroys Swordsman and Section 2 dispatches, but the next NPC turn could reuse the previous opponentUnit = Swordsman and schedule another Battle against a Unit already removed from liveUnits. The native entry reset now leaves opponentUnit nil when the Map scorer finds no attackable target; maybeDoBattle then follows the targetless MovePattern path and signals turnFinishedCondition.

A second native boundary was corrected at the same time. processProvoking does not inspect or clear GameStage.battle, so the prior Battle object can remain stored through a later targetless turn. enterBattle allocates a fresh Battle and unconditionally replaces the old pointer through setBattle:. The incorrect adapter guards were removed, with a regression verifying the previous Battle remains during provoking and is replaced by the next enter callback.

The opt-in original-data Stage01 combat replay now goes one turn farther than the Swordsman kill: the scheduler selects Defender next, Defender's native post-PP path chooses targetless MovePattern, stale opponentUnit is cleared, no new processProvoking request occurs, and normal finish-turn presentation completes. This is still not a full mission or a repeated byte-identical original-data replay.

Original file hashes are unchanged:
- Stage01.isn: df90a125f56fac07a5d4d028edd51895c0cf6649c3647356c5f56c641808c130
- Stage01.fd: 42bbd0bfe17421c2fcd41da76e5adcf676b36a61db8aeb8fbe75753f91eaced4

Validation on code/test HEAD 6ac2783350e0ddd5dbe867c191774e22feffae7f:
- Focused local subset (test_deterministic_replay, test_ai_turn_area_branch, test_headless_runtime): 167 tests passed, one expected skip.
- Local compileall: passed.
- Opt-in original Stage01 combat replay, including the first post-kill Defender response: passed with the original archive configured.
- Public push CI #47878606882: 756 tests, three expected external-data skips, compileall passed.
- Public PR CI #47878621912: same result.

A full local unittest discover with the original archive configured was attempted but did not finish within the command limit; no full-local-suite pass is claimed. Weighted progress remains 37.2% overall / Stage 2 63.60%. The complete original-data Stage01 run from startup through a verified win or loss remains the Stage 2 exit condition.

## 2026-12-07 — player BattleSetup no longer rejects the retained previous Battle

Rechecked BattleSetupController.beginWithStage:attacker: (IMP 0x513cd),
commandEngage (IMP 0x50f6d), engageBattle (IMP 0x5107d) and
GameStage.maybeDoBattle (IMP 0x18191) in the original ARMv7 executable.
These methods do not inspect GameStage.battle. maybeDoBattle reads the current
opponentUnit and the sys_battledisagreed flag to decide between
processProvoking and signalTurnFinished; enterBattle is the native point that
allocates and stores a fresh Battle.

Removed four incorrect Python guards that rejected player BattleSetup /
engage / maybeDoBattle when an earlier BattleState remained in GameStage.
Added test_player_attack_callbacks_replace_previous_finished_battle: it
starts with a previous BattleState, keeps it through BattleSetup, commandEngage,
engageBattle, maybeDoBattle and processProvoking, then verifies that
enterBattle replaces it with a new Battle for the current player-selected
opponent and battleSceneFinished completes.

Local player-action callback module: **24 tests passed**.

Public CI on code/test HEAD
bde3f461624764d2955176ea98522ea329162490:
- Push [#47879649604](https://github.com/metastigma-translations/Eustrath/actions/runs/47879649604):
  **757 tests**, three expected external-data skips, compileall passed.
- PR [#47879670161](https://github.com/metastigma-translations/Eustrath/actions/runs/47879670161):
  same result.

Weighted progress remains **37.2% overall / Stage 2 63.60%**. This repairs
state continuity between consecutive player Battles but adds no new combat
subsystem and does not satisfy the full original Stage01 mission exit condition.

## 2026-12-07 — original Stage01 Section 4 and loss callback

The original script's Section 4 exposed a parser bug:
specificunit Huben Draknir is one Unit-name argument, not two whitespace
tokens. _apply_move_pattern now splits the raw attribute only once and
keeps the complete remainder as the target name. Unit-level and full
#set integration regressions cover the original spelling.

Added opt-in original-data tests:
- Run original Stage01 Section 1 then Section 4 and verify Defender receives
  MovePattern 2 targeting Huben Draknir.
- Seed the already-selected PyroKnight-versus-Huben Battle with Huben HP
  1065; the original tables calculate a 1306-damage lethal result from
  explicit rolls. The native-derived Battle finish callback dispatches
  original Section 4, completes finishTurn and user-touch presentation, and
  the final destroyed collection matches allied Luke / Pilot ID 1. The next
  scheduler pass returns activeUnit=None, isGameOver=True,
  isStageOver=True.

This confirms the original-data defeat callback, not a continuous replay of
every preceding Stage01 movement and NPC cycle. The test deliberately seeds
the selected Battle boundary. A complete uninterrupted original Stage01
mission replay remains outstanding.

Local with original archive configured:
- test_unit_attributes.py: 16 passed.
- test_headless_runtime.py: 145 passed, one expected skip.
- test_original_stage01_combat_replay.py: 3 passed.
- python -m compileall -q tools tests: passed.

Public push #47885475322 and PR #47885492151 on code head
032975639087d6865f9fcb3a97a5c4b593a4bf05 passed 760 tests with five expected
external-data skips and compileall.

Weighted progress remains 37.2% overall / Stage 2 63.60%. The complete
uninterrupted original-data mission exit condition remains open.

## 2026-12-07 — complete #set attribute audit across the recovery bundle

Scanned all 57 decoded scenario files in the supplied recovery bundle:
1,461 active #set directives, 21 unique Unit attribute names. Twenty
names have verified native handling in tools/unit_attributes.py. The only
unimplemented name is equipable, used exactly twice in Stage38 as
equipable=false for Zeeyown / Wiveather depending on the sys_Stage34 branch.

Rechecked the retained original ARMv7 executable string table. It contains
showEquipablePane / ItemListViewController.showEquipablePane, Item.isEquipment,
and Unit.equipItem:, but no matching Unit equipable setter or attribute
string. No Unit field or boolean semantics are invented. The runtime keeps
the raw value, records it in unsupported_attributes and marks #set partial.
Added test_stage38_equipable_is_kept_raw_without_inventing_a_unit_setter.

The ROADMAP #set audit item is now complete. This means the scan and
native-setter comparison are complete; it does not mean the Stage38
equipability/UI behavior has been reconstructed.

Validation on code/test HEAD 8d0a2fcb56afaa334323c9dfe2b1bcbfce859bcf:
- Focused execution of the Stage38 #set fixture: passed; Zeeyown keeps
  script_attributes["equipable"] == "false", the #set event reports it as
  unsupported, and no Unit.equipable field is created.
- Push CI [#47887060978](https://github.com/metastigma-translations/Eustrath/actions/runs/47887060978):
  761 tests, five expected external-data skips, compileall passed.
- PR CI [#47887074352](https://github.com/metastigma-translations/Eustrath/actions/runs/47887074352):
  same result.

Weighted progress remains 37.2% overall / Stage 2 63.60%.


## 2026-12-07 — complete #when predicate and wildcard Unit-noun audit

Scanned all 57 decoded scenario files: **317 active #when directives** and
**37 distinct $unit(...) values**. Seven native predicates appear in active
scenario lines (315 total); the other two one-off spellings are unsupported:
Stage09 line 123 uses foughtwithdb, and Stage61 line 176 uses isdestoryed.
The original binary contains foughtwith / isdestroyed and their native
collectors, but no matching token or collector for either misspelling.
Headless registration retains them verbatim with no condition ID or runtime
handler. Neither is silently aliased.

The original executable also exposes collectMissedWithSubject:object: and
collectKilledWithSubject:object:. Their native IDs (3 and 6) were already
present in EVENT_CONDITION_IDS and the generic pair collector already
handled them; EVENT_RUNTIME_HANDLERS was missing the semantic links. Added
those mappings.

All six wildcard Unit spellings actually present in the scenario corpus are
covered by the native-derived matcher: any-enemy (51), any-ally (94),
any-allies (1), any-Sniper (2), all-enemies (44), all-allies (5).
The plural any-allies alias now has a direct regression; any-model uses
case-sensitive model matching, and all-* are evaluated only by the special
all-destroyed collector rather than by individual Unit matching.

Validation on code/test HEAD 7fc5550bcf6a9df8d5ab42ddb7e6852bc4b0ce46:
- Focused local event / semantics / runtime set: **176 tests passed, one
  expected external-archive skip**.
- Local compileall passed.
- Push CI [#47888955372](https://github.com/metastigma-translations/Eustrath/actions/runs/47888955372):
  **765 tests**, five expected external-data skips, compileall passed.
- PR CI [#47888966977](https://github.com/metastigma-translations/Eustrath/actions/runs/47888966977):
  same result.

The Stage 1 wildcard noun audit is complete. Attribute-qualified #if
predicates (hpisbelow, side, levelisabove) and the two unresolved source
spellings remain open. No weighted progress increase is claimed;
overall remains **37.2% / Stage 2 63.60%**.


- **2026-12-07 — native C++17/SDL3 desktop foundation added to PR #3; CI/build verification pending.** Added a CMake `Eustrath` executable target, a platform-neutral C++ core for the recovered DES `.isn` decryption (including the unchanged short tail), scenario section-1 structural checks, and `.fd` grid parsing. The SDL3 window displays the supplied map as a neutral diagnostic grid with zoom/pan/cell inspection; it does not invent art, instantiate Units, or simulate gameplay. Added focused native core tests and a Windows x64/Linux x64 GitHub Actions build-and-artifact workflow. Python/Tkinter remains a research adapter, not the shipping client. **No stage percentage is increased until native CI is green and a packaged executable is verified.**


- **2026-12-07 — native core local verification update.** Recompiled the platform-neutral C++ core from the current branch sources with GCC 14.2.0 using `-std=c++17 -Wall -Wextra -Wpedantic -Werror`; `Eustrath native core tests passed`. These tests cover the published DES known-answer vector, preservation of the non-block-aligned `.isn` tail, rectangular `.fd` parsing/rejection, and section-1 parsing with a trailing semicolon annotation. The SDL3 window target and complete CMake dependency-fetch path have **not** been built in this environment, and GitHub Actions has not yet reported a run for the current native branch head. Keep Stage 3 at 1% pending a green Windows/Linux package build and real application smoke test.


- **2026-12-07 — actual original Stage01 startup exercised by native C++ code.** The new native `OpeningStage` loader is connected to the SDL client and consumes the original encrypted `Stage01.isn` plus `Stage01.fd`. Its executed subset is the exact 37 active startup commands: 2 joins, 8 mounts, 10 sets, 8 appears, one ignition request, six event registrations, and two chat markers. Assertions on original data verified 8 Unit instances / 8 live Units, 9 Pilot instances (the four Scout mounts create distinct Pilot objects), six event descriptors, 30×30 map, Huben at (11,22) with faction 0, current/max HP 2300/2380, current/max EN 140/148, Will 125 and action gauge 7000; PyroKnight at (23,10) with passive attack preference, MovePattern 4 and stored Fire Jewel ID 2; Scout mechanical HP 1400/1640. The native DES + field-map + startup loader smoke harness compiled under GCC 14.2.0 with `-std=c++17 -Wall -Wextra -Wpedantic -Werror` and passed on the original user-provided files. Its local scenario-validator was a small stub, so this does **not** substitute for the full repository CTest/CMake/SDL build. GitHub Actions attempts for the previous native head ended with `startup_failure` and no jobs; the current head has not yet returned a new workflow result. Windows/Linux executable packaging and GUI smoke tests remain unverified. Stage 3 stays at **1%** and the weighted project estimate remains **37.5%**.


- **2026-12-07 — native Stage01 mobility and first player move built for both desktop platforms.** Added the native field-code/movement-cost prefix for all 37 field types and the Walk/Hover/Fly reachability/backpointer path layer. The SDL client highlights reachable empty cells and accepts one logical left-click move for the first player-controlled Unit in Stage01 appearance order (Huben Draknir); this is explicitly not the full native turn scheduler. **CI verification on `b1c8daa9f2803267a2a1f577d0ef7c6cd0fd8fcf`:** Windows x64 and Linux x64 jobs both passed CMake Configure, Build, CTest, Install, Archive and Upload artifact. Generated artifacts: Windows `Eustrath-windows-x64` (SHA-256 `a0b134ce2f6496403029b88c92d667f27be386505b3a46b7c33fc635d56b4794`) and Linux `Eustrath-linux-x64` (SHA-256 `57e59dc24720a0edd4d67d07ed50ccbd6f6c67ef061845fd5c95aeb40a149718`). Windows binary inspection: PE32+ GUI x86-64, 2,518,016 bytes. Linux binary inspection: ELF PIE x86-64, 3,708,960 bytes; dynamic dependencies are standard C/C++ runtime only. The Linux client was launched with SDL dummy video/software renderer against the original Stage01 files; it reached the render loop and reported 8 Units, 9 Pilots, 6 events, map 30×30, Huben mobility 6, 62 reachable cells. No full interactive visual desktop test or Windows execution was performed. **Overall weighted progress remains 37.5%; Stage 3 stays at 1%** because end-turn/NPC/combat/complete-mission integration is still missing.

## 2026-12-07 — native title menu and Stage01 opening flow

The SDL3 desktop entry point now boots into a native title screen without requiring CLI arguments. The menu flow is Title → Stage Select → three-page Russian opening text → Stage01 field map. Menu controls are based on the original TitleScreen.nib labels/actions; the opening copy is sourced from the supplied Opening.txt. Continue and Test Battle are disabled because native save/load and the separate test-battle flow do not exist yet. Options currently toggle fullscreen; F11 is a global shortcut.

Automatic paired-file discovery looks beside the executable and current working directory, including GameData, Data, data, scenarios and maps. Explicit --scenario / --map arguments remain supported.

The archive inventory confirmed that the NIB files reference title background/button PNG resources, but no PNG or font files are present in the supplied archive. The current screen is therefore a native SDL layout with an embedded 5×7 bitmap glyph set (including Cyrillic), not an original-art extraction. No Stage 3 percentage increase is claimed. Full save/load, the original visual resources, complete title action handlers, scheduler, NPC phase, combat presentation, audio and mission progression remain open.


## 2026-12-08 — OpenMap multi-touch drag interruption traced through controller callbacks

Continued static analysis of the retained original ARMv7 executable. A separate one-touch `touchesBegan:` callback for a second finger calls `startTrackingSingleTouch:`, which resets `MapTouchView.inDrag` without notifying `OpenMapUiController`. Any pan deltas already sent to `FieldMapScreen.moveViewBy:` remain applied, but the normal `OpenMapUiController.dragEnded` path is skipped; therefore that interrupted gesture does not run the (144,144) boundary normalization or the 24-point `snapToGrid` step.

There is a second conditional consequence: if the second finger then ends in its own one-touch callback before a new drag is recognized, `touchesEnded:` sees `inDrag == NO` and stored `numTouches == 1`, converts that finger's release point to a map cell, validates it and can dispatch `tappedCell:`. The resulting action remains state- and cell-dependent; Default may open UnitMenu for the active Unit or UnitInfo for another selected Unit. This is a possible false tap, not a claim that every multi-touch grouping produces one.

Evidence is recorded in `docs/OPEN_MAP_UI_ANALYSIS.md`, including the exact Thumb ranges for the touch callbacks, OpenMap pan callbacks and FieldMapScreen normalization/snap methods. This is original-binary research only: no runtime device trace, input adapter change, test or gameplay implementation is claimed. No weighted project-progress increase is claimed.


## 2026-12-08 — cancellation callback can leave stale OpenMap drag state

The original `MapTouchView.touchesCancelled:withEvent:` sends a zero-delta `dragBy:` and `dragEnded` only when the stored state is a single-touch drag. It does **not** call `resetTracking`; the `inDrag` flag and saved touch count survive after the controller has received drag completion.

A later one-touch began callback clears this state through `startTrackingSingleTouch:`. A later multi-touch began callback (count greater than one) only overwrites `numTouches` and skips that initializer, leaving a previously true `inDrag` and old `lastPosition` intact. Moves are then blocked by the active-drag single-touch gate, but `touchesEnded:` still takes its drag branch based on `inDrag` alone, can compute a delta from the old gesture's last position to a new gesture's ended touch, and calls `dragEnded` a second time before resetting.

For OpenMap this can apply an unintended cross-gesture pan delta and another normalize/snap. The result is a statically derived conditional path, not a device-tested claim about UIKit callback delivery. Exact Thumb ranges and the state sequence are added to `docs/OPEN_MAP_UI_ANALYSIS.md`. This remains research only; no runtime behavior, implementation, or weighted progress change is claimed.


## 2026-12-08 — exact OpenMap boundary correction and 24-point snap equations

Resolved the complete Thumb data flow for `FieldMapScreen.normalizeViewWithMargin:` and `snapToGrid` in the original ARMv7 executable.

For normalization, the code computes `E = CGRectInset(fieldView.frame, -mx, -my)`, expanding the field-view frame by the supplied margins, then compares E against `touchView.bounds`. It chooses x and y translations independently. When E already contains the viewport, or is contained within it, that axis receives zero. For one-sided/offset intervals, the original branches compare widths/heights and align either the minimum-edge pair or maximum-edge pair. The resulting `(dx,dy)` is passed once to `moveViewBy:` only when at least one component is nonzero. The OpenMap caller supplies (144,144).

The exact horizontal edge-delta choices and symmetric y-axis paths, plus Thumb instruction ranges, are recorded in `docs/OPEN_MAP_UI_ANALYSIS.md`. This makes explicit that normalization is not a simple fixed-center clamp.

For the final snap pass, the original binary calculates:
`rx = fmodf(fieldView.frame.maxX + 24, 24)`
`ry = fmodf(fieldView.frame.maxY + 24, 24)`
then passes `(dx,dy) = (rx, 24 - ry)` to `moveViewBy:`. This is an asymmetric modulo-based translation, not conventional nearest-grid rounding. For example, a maximum edge of 100 produces x delta 4 and y delta 20; an exactly divisible y coordinate produces a 24-point delta, not zero. `moveViewBy:` adds the vector to the current center and propagates it via `setFieldCenter:`.

These are binary-derived equations and branch paths; no runtime/device test or input implementation change is claimed. Weighted project progress is unchanged.


## 2026-12-08 — original OpenMap Wait and Done callbacks fully mapped

Resolved the OpenMap's five-entry `PopUpMenu` table from the original ARMv7 binary. The static label/action pairs are: MassAttack → `commandAreaAttack:`; Ability → `commandUseAbility`; Wait → `commandFinishTurn`; Done → `commandFinishTurn`; Cancel → `commandCancel`. `PopUpMenu.setItems:count:target:` confirms that the second string is converted to a selector and installed as each button's action. The Wait and Done entries therefore use distinct display keys but the same actual controller callback.

The controller's visibility wrappers address fixed menu indices: Area Attack 0, Ability 1, Wait 2, Done 3. The pre-move menu shows Wait and hides Done; the post-move menu hides Wait and shows Done. There is no separate Wait-versus-Done engine action.

The shared `commandFinishTurn` callback plays sound 0x16, calls `FieldMapScreen.endUserTurn`, then `GameStage.signalTurnFinished`. The screen method pauses interaction, hides FieldInfo and UnitInfo, and forwards `endUserTurn` to its UI controller; the OpenMap override changes to `OpenMapUiStateNoControl`. GameStage's signal method waits 0.1 seconds and signals its `turnFinishedCondition` (ivar offset 152).

The exact menu descriptor table, PopUpMenu selector conversion and all Thumb method ranges are recorded in `docs/OPEN_MAP_UI_ANALYSIS.md`. This is original-binary research; no runtime/UI implementation or weighted progress change is claimed.


## 2026-12-08 — standalone OpenMap Cancel button distinguished from UnitMenu Cancel

Completed the original ARMv7 trace of the standalone Cancel control. `OpenMapUiController.mapScreenDidLoad` programmatically creates separate Cancel and Tactics UIButtons, assigns their actions, hides both initially, positions them at the same root-view center **(42,726)** and adds them as separate subviews of `mapScreen.view`. Neither is a FieldMapScreen NIB outlet or one of the five UnitMenu PopUpMenu entries.

Both Cancel presentations ultimately invoke the same `commandCancel` selector and therefore the current state's `cancelActionWithController:`; the UI route depends on the active state.

The standalone UIButton is shown by the OpenMap controller only in `setHealTargetMode` (PP11 / SelectHealTarget): Tactics and UnitMenu are hidden, Heal targets are highlighted, and the standalone Cancel control is shown. `cancelHealTargetMode` clears the Heal overlay, hides that button, restores focus and returns to UnitMenu, whose basic-menu setup shows Tactics again.

MassAttackAim and ArchThunderAim do **not** show the standalone Cancel button. Both keep UnitMenu, hide Tactics and call `showAreaAttackMenu`, which hides Ability/Wait/Done, selects Area Attack and leaves PopUpMenu index 4 (Cancel) available. Their separate cancel callbacks clear their respective effect overlays and return to UnitMenu; Arch Thunder also clears the normal Attack area.

Exact Thumb ranges, the shared position constant and the selector call-site comparison are recorded in `docs/OPEN_MAP_UI_ANALYSIS.md`. This is source-binary research only; no live UIKit trace, implementation change or weighted progress increase is claimed.


## 2026-12-08 — BattleSetup Cancel callback mapped

Completed the original ARMv7 trace of the ordinary attack-setup Cancel
button. `OpenBattleSetupController.prepareViews` creates the inherited
`cancelButton` programmatically and wires `UIControlEventTouchUpInside`
(`0x40`) to `BattleSetupController.commandCancel`. The callback clears
temporary ability flags for both combatants' Pilots (indices 0–14), plays
sound `0x1b`, calls the OpenBattleSetupController teardown
(`hideViews` and `FieldMapScreen.hideAiming`), then schedules
`FieldMapScreen.cancelAttack` after 0.2 seconds. That screen callback
forwards to the OpenMap UI controller; the AttackSetup state restores the
saved `lastState` (UnitMenu or UnitMoved, depending on the entry path).

This is a cancellation/rollback path, not attack confirmation: it does not
create a Battle, consume the selected weapon or signal the turn-finished
condition. Full Thumb ranges and selector/ivar evidence are recorded in
`docs/OPEN_MAP_UI_ANALYSIS.md`. This is static original-binary research;
no new runtime implementation or weighted-progress increase is claimed.


## 2026-12-08 — AttackSetup re-entry recomputes selected weapons

After Cancel returns to the saved OpenMap state, the next attack-panel opening does not trust the old weapon selection. BattleSetupController.beginWithStage:attacker: stores the current GameStage / attacker type, hides the FieldMap info panels, calls prepareViews and selectWeapons, resets Cancel/Evade selected state, then refreshes the current ally/enemy participant panels and weapon list. For ordinary player attack type 0, selectWeapons first clears all seven weaponUsable bytes, selects the attacking Unit's weapon using the current opponent and didMove, selects the opponent's counter weapon, regenerates weapon availability and updates the panel status. Full IMP ranges and ivar offsets are in docs/OPEN_MAP_UI_ANALYSIS.md. No runtime implementation or weighted-progress increase is claimed.


## 2026-12-08 — AttackSetup cancellation and visual teardown are offset

The Cancel action schedules the map-state rollback at **0.2 s**, while
OpenBattleSetupController.hideViews uses a **0.3 s** UIKit animation. The
state returns through FieldMapScreen.cancelAttack first; when the hide
animation completes, its delegate invokes the base finishBattleSetup, which
runs unloadViews and restores the FieldMap info panels. The two callbacks
are therefore offset by 0.1 s. The old panel's buttons and view references are
removed/released by unloadViews, so a completed close/reopen cycle rebuilds
the panel instead of accumulating old buttons. Whether map touches can race
during the final 0.1 s is not established by static code and has not been
runtime-tested. Exact timing words, IMP ranges and call sequence are in
docs/OPEN_MAP_UI_ANALYSIS.md. No runtime change or progress increase.


## 2026-12-08 — target change resets the manual AttackSetup weapon choice

The original target-change route does more than redraw the aim line. After
storing the new opponent, BattleSetupController.changeOpponentUnit: calls
selectWeapons. For player attackerType 0, that clears the seven weapon
availability bytes, reruns the Unit-level candidate selector against the new
opponent/current didMove state, then writes the selected result back to
GameStage.activeWeapon. This replaces the previous selection as an input to
the setup (the recomputed result may still be the same weapon). The counter
weapon is recalculated independently and GameStage.opponentWeapon plus the
Enemy status panel are refreshed. The player's manual selectWeapon: callback
uses GameStage.setActiveWeapon: when attackerType is 0 and the slot is usable.
Full original Thumb ranges and selection criteria are recorded in
docs/OPEN_MAP_UI_ANALYSIS.md. No runtime implementation or progress increase.


## 2026-12-08 — Cancel preserves GameStage opponent/weapon values

AttackSetup Cancel restores the saved OpenMap UI state but does not clear
GameStage.opponentUnit, GameStage.activeWeapon or GameStage.opponentWeapon.
The cancelAttackSetupMode callback only reads lastState and calls
changeToUiState:. The asynchronous panel completion unloads UI objects and
refreshes map info panels, but does not write nil/-1 to those GameStage fields.
Temporary PP selections for both Pilots are cleared separately by
commandCancel. On the next ordinary attack target tap, tryAttackOnCell writes
the new opponentUnit before the panel reopens; selectWeapons then recomputes
the weapon indices. This is a confirmed retained-state fact, not a claim that
other turn actions consume the stale fields; that cross-call-site audit remains
open. Exact Thumb evidence is in docs/OPEN_MAP_UI_ANALYSIS.md. No runtime or
weighted-progress change.


## 2026-12-08 — normal consumers of GameStage values retained by AttackSetup Cancel audited

The retained activeWeapon / opponentUnit values after Cancel are not
automatically a gameplay defect. The original follow-up paths were checked
against the correct GameStage ivar offsets (activeUnit +112, activeWeapon
+116, opponentUnit +120, opponentWeapon +124, didAttack +145).
GameStage.finishTurn reads activeWeapon only when didAttack is true;
AttackSetup Cancel does not set that flag, so the ordinary Wait/Done path
skips that weapon branch. GameStage.areaAttack obtains a fresh
activeUnit.areaWeaponIndex and writes activeWeapon before its weapon gate.
GameStage.runNonPlayerTurn clears opponentUnit at entry, recalculates its
own action/weapon, then writes a fresh opponent and opponentWeapon=-1 before
calling maybeDoBattle. maybeDoBattle checks opponentUnit and selects
processProvoking versus signalTurnFinished; enterBattle passes all four
current Unit/weapon fields to Battle initialization. A new player target tap
also writes opponentUnit and selectWeapons recomputes both weapon indices.

Conclusion is limited to these normal player/area/NPC handoff paths; every
possible script or event callback has not been exhaustively searched.
This remains static binary research, not a live-device test. No runtime
implementation or weighted progress increase is claimed. Detailed IMP
ranges and the corrected ivar-offset table are in
docs/OPEN_MAP_UI_ANALYSIS.md.


An additional direct check closes the normal player-turn flag assumption:
GameStage.playATurn zeroes didMove (+144), didAttack (+145) and didRepair
(+146) at Thumb 0x17e4e, 0x17e54 and 0x17e5a respectively. AttackSetup Cancel
does not write didAttack. Thus, for the ordinary player turn entered through
playATurn, an unconfirmed/cancelled attack leaves didAttack false, and
finishTurn skips its activeWeapon-dependent didAttack branch. This is now
explicitly supported by the turn-entry instructions, not just inferred from
the Cancel callback's lack of a setter. See docs/OPEN_MAP_UI_ANALYSIS.md.


## 2026-12-08 — BattleSetup Evade / Defend panel sentinels mapped

Evade and Defend are distinct mutually exclusive BattleSetup commands.
Evade selects its button and writes -2 to both status panels; Defend selects
its button and writes -3. Each clears the ally status panel's five temporary
battle-ability flags (PP indices 0–4) and refreshes the BattleSetup status.
updateBattleStatus copies the status-panel weapon values into the controller's
allyWeapon/enemyWeapon caches; updateAiPsychic passes those caches to the
counter-psychic selector. For a negative own-weapon sentinel, the native
Unit.aiUsePsychicsOnCounterAgainstUnit path skips Aim/Strengthen but still
runs the Veto and Elude/Fortify subroutines.

These are confirmed panel/controller and temporary-PP effects. The two
command handlers do not directly write GameStage.activeWeapon or
opponentWeapon. The separate transfer of -2/-3 into the GameStage/Battle
initialization path remains unresolved and is explicitly not claimed.
See docs/OPEN_MAP_UI_ANALYSIS.md for Thumb ranges and selector order.
No runtime implementation or weighted-progress increase.


## 2026-12-08 — Evade / Defend sentinel-to-Battle handoff audit

A binary-wide call-site and direct-ivar-write scan confirms that Evade (-2)
and Defend (-3) are not written to GameStage.activeWeapon/opponentWeapon by
their command handlers or by updateBattleStatus / updateAiPsychic /
commandEngage / engageBattle. They are stored in the BattleSetupController's
local allyWeapon/enemyWeapon caches and passed to the counter-psychic helper;
its negative own-weapon branch skips Aim/Strengthen while Veto and
Elude/Fortify remain earlier in the selector flow. GameStage.enterBattle
constructs Battle using the GameStage weapon fields, which are populated
through the ordinary selectWeapons / selectWeapon paths (with separate
areaAttack and NPC writers). Therefore -2/-3 are proven inputs to temporary
pre-battle PP selection, but are not proven Battle constructor weapon
arguments. Their broader tactical meaning remains open and no defect is
claimed. Full cross-reference evidence is in docs/OPEN_MAP_UI_ANALYSIS.md.
No runtime change or weighted-progress increase.


## 2026-12-08 — BattleSetup sentinel modes also suppress ordinary attack forecast

The two status panels refresh through updateDisplayWithEnemyUnit:enemyWeapon::
Will cost, attack expectation, then battle-ability buttons. With Evade (-2)
or Defend (-3), showExpecatationAgainst:weapon: takes its negative-weapon
branch, sends accuracy -1 / damage adjustment 0 to the display updater,
stops and hides the ordinary expectation animation. A normal nonnegative
weapon instead calculates the attack expectation, including the PP2/PP3
effective-ability damage modifier and target elemental adjustment. The
five battle-ability buttons are then refreshed from Pilot PP levels,
availability and active selections; since Evade/Defend first cancel indices
0–4, the selected temporary-PP state is cleared in their display. This is a
panel/forecast effect, not evidence that the sentinel is passed to the Battle
constructor. Full original Thumb ranges are in docs/OPEN_MAP_UI_ANALYSIS.md.
No runtime implementation or progress increase.


## 2026-12-08 — negative Evade/Defend weapon values enter the Unit fallback record

The pre-battle counter-psychic path passes BattleSetup's opponentWeapon
sentinel (-2 Evade / -3 Defend) into Unit.aiUseEludeAndFortifyAgainstUnit:,
which obtains an attack calculation through Unit.calculationWithWeapon:.
That calculation delegates weapon lookup to Unit.weaponInfo:againstUnit:.
The original method branches on weapon index < 0 before its ordinary
weapon-table bounds/indexing logic and copies a fixed fallback WeaponInfo
record. Therefore -2/-3 are recognized as negative/no-table-index values by
this AI calculation; they do not resolve to actual weapon-table entries.
The fallback structure fields and exact Elude/Fortify outcome are still
under investigation, so no zero-damage or committed Battle-result claim is
made. See docs/OPEN_MAP_UI_ANALYSIS.md for exact Thumb ranges. No runtime or
weighted-progress change.


## 2026-12-08 — Elude / Fortify are evaluated by three temporary calculations

The counter-psychic method now has an exact call sequence: it checks whether
the active Pilot learned PP1 Elude or PP3 Fortify; calculates the opponent's
incoming attack with the current opponentWeapon; temporarily enables PP1 and
recalculates, clears PP1; temporarily enables PP3 and recalculates, clears
PP3; then compares the three result records and evaluates the remaining
Pilot/Unit conditions before leaving the selected temporary battle-ability
flag(s) for the later BattleSetup handoff. tempActPP: checks canUsePP: and
sets a temporary flag; it is not a committed activatePP: call. Since -2/-3
are forwarded into these attack calculations, Unit.weaponInfo:againstUnit:
uses its negative-index fallback record in all three simulations. The field
meaning and final decision outcomes remain partially open. Exact Thumb
sequence is in docs/OPEN_MAP_UI_ANALYSIS.md. No runtime/progress change.


## 2026-12-08 — exact Evade/Defend counter-psychic branch behavior

updateAiPsychic passes BattleSetup's enemyWeapon as opponentWeapon and
allyWeapon as withWeapon into aiUsePsychicsOnCounterAgainstUnit:. With
Evade/Defend, both are negative. The method first calls Veto with only the
opponent Unit (no weapon parameter), then Elude/Fortify with the negative
opponentWeapon value (the negative-index WeaponInfo fallback), and checks
withWeapon. Since it is negative, the method returns without calling Aim or
Strengthen. This closes the precise PP-selection split: Veto and Elude/
Fortify remain eligible; Aim/Strengthen are skipped. It is still a
pre-battle temporary-PP path, not a GameStage/Battle constructor weapon
transfer. Full Thumb range evidence is in docs/OPEN_MAP_UI_ANALYSIS.md.
No runtime implementation or progress increase.


## 2026-12-08 — Battle completion consumes temporary battle-PP Will cost

Battle.finishBattle calls Pilot.battlePPUsed and then
Pilot.consumeTempActPPsCost for both the attacker's and defender's Pilots.
The cost method scans temporary PP slots 0–14; for each active temporary
selection whose second per-slot flag is zero, it obtains AbilityManager's
abilityCost and applies a negative Will change through
Pilot.accumulateWillPowerChange:. This is a separate post-Battle settlement,
not Pilot.activatePP:. The separate Pilot.activateTempActPPs method (which
sends setEffect: for active temporary slots) has no direct static selector
call site identified in the executable-wide scan, so its invocation and
relationship to the actual battle-effect path remain unresolved. Do not
conflate that method with the verified cost settlement. Thumb ranges and
the two Battle.finishBattle call pairs are documented in
docs/OPEN_MAP_UI_ANALYSIS.md. No runtime/progress change.


## 2026-12-08 — temporary BattleSetup PP flags feed actual combat calculations

Pilot.tempActPP: rejects PP7 and PP11, checks canUsePP: for other indices
and, when allowed, sets two per-index temporary flag bytes. The paired
Pilot.activePPLevel: getter multiplies the learned PP-level byte by the
temporary-active byte. Unit.weaponInfo:againstUnit: and
Pilot.effectivePP:againstPilot: read activePPLevel; the native
Unit(Battle).calculationWithWeapon:againstUnit:counterWeapon: calls
effectivePP for PP2/PP3 on both combat participants. Thus manually selected
BattleSetup PP flags and AI-selected temporary flags feed the actual
combat-stat/weapon calculations, not just button presentation. Battle
completion then separately settles their applicable Will cost through
consumeTempActPPsCost, recorded in the previous checkpoint. The separate
activateTempActPPs / Unit.setEffect route has no direct static selector
call site identified and is not needed to explain this calculation path.
PP7/PP11 are explicitly rejected by tempActPP: and remain dedicated
activation paths. Full IMP/call-site details are in
docs/OPEN_MAP_UI_ANALYSIS.md. No runtime/progress change.


## 2026-12-08 — manual combat-ability toggles and counter-PP ownership clarified

Correction to the previous Evade/Defend argument-direction note:
BattleSetupController.updateAiPsychic uses the actual inherited ivar offsets.
For attackerType 0 it clears enemyUnit.pilot temporary PP selections, then
calls enemyUnit.aiUsePsychicsOnCounterAgainstUnit(allyUnit, allyWeapon,
enemyWeapon). Thus enemyUnit is the AI receiver; allyWeapon is the incoming
opponentWeapon and enemyWeapon is its own withWeapon. The battlePPActive /
notifyBattleAbilityUsed check is on the enemy Pilot. It does not clear
manually selected allyUnit Pilot flags. The earlier reversed assignment of
enemyWeapon/allyWeapon as selector arguments is superseded.

Manual input is implemented by BattleUnitStatusPanel.baButtonPressed: and
toggleCombatAbility:. The panel only accepts it when its Unit's Pilot reports
isPlayerControlled. It maps the sender to an index in battleAbilityButtons
(used directly as PP index 0–4), then toggles the Pilot tempActPP flag:
active means sound 0x28 and cancelTempActPP:, inactive means sound 0x27 and
tempActPP:. It finishes with setupController.updateBattleStatus. The five
buttons' displayed enabled state uses canUseComabatAbility: (WillPower >49
and learned PP level >0), while actual tempActPP: also uses canUsePP:, which
adds a ppDisabled: rejection. Thus the panel gate and mutation gate are not
identical. Full Thumb ranges and the corrected counter-PP direction are in
docs/OPEN_MAP_UI_ANALYSIS.md. No runtime/progress change.


## 2026-12-08 — manual BattleSetup PP button order confirmed from NIB and Mach-O

The five combat ability buttons are ordered exactly as PP indices 0–4:
Aim, Elude, Strengthen, Fortify, Counter Ability/Veto. BattleUnitStatusPanel.viewDidLoad
constructs battleAbilityButtons with the five IBOutlet objects in that order,
and toggleCombatAbility: obtains the matching array index and passes it
directly to the Pilot temporary-PP methods. Both original BattleUnitStatusL
and BattleUnitStatusR NIBs contain the five matching outlets and wire the
toggleCombatAbility: event action. baButtonPressed: is a separate duplicate
handler, but is not the NIB action string in these two files. PP7/PP11 are
not part of this five-button group. See docs/OPEN_MAP_UI_ANALYSIS.md.
No runtime implementation or progress increase.


## 2026-12-08 — manual attacker PP choices persist when AttackSetup target changes

BattleSetupController.changeOpponentUnit: stores the new enemy Unit, reruns
selectWeapons and the counter-weapon selection, rebinds enemyStatus to the
new target and calls updateBattleStatus. Neither changeOpponentUnit: nor
selectWeapons clears allyUnit.pilot temporary PP flags. The attacker status
panel remains bound to the same Pilot and its selected state is redrawn from
activePPLevel:. Thus manually selected PP0–PP4 for the attacker survive a
target change; the enemy panel is refreshed against the new opponent. A later
commandEngage/updateAiPsychic recalculates the current enemy's counter PP from
scratch. Exact sequence and Thumb ranges are in docs/OPEN_MAP_UI_ANALYSIS.md.
No runtime implementation or progress increase.


## 2026-12-08 — Evade / Defend followed by target change splits panel cache from Battle fields

A further trace found a split after target change with Evade/Defend selected.
changeOpponentUnit: calls selectWeapons, which writes the recomputed ordinary
attacker and counter weapon indices into GameStage (setActiveWeapon: /
setOpponentWeapon:), and then explicitly rebinds / updates only enemyStatus.
It does not replace allyStatus.weapon or clear the selected Evade/Defend
button. updateBattleStatus therefore continues to cache the ally-side -2/-3
sentinel, while enemyWeapon is refreshed to the new target's actual counter
weapon. Later updateAiPsychic consumes those local panel caches; the
GameStage.enterBattle path separately passes the ordinary GameStage weapon
fields to Battle initialization. Thus a target change can leave AI
counter-psychic planning on the sentinel input while committed Battle setup
uses real weapon indices. This is a proven split in the original binary, not
yet classified as an intended tactical behavior or a gameplay defect. No
runtime fix or progress change is claimed. Exact call sites are in
docs/OPEN_MAP_UI_ANALYSIS.md.


## 2026-12-08 — direct Evade / Defend selection does not replace Battle weapon args

The panel/GameStage split is present even without a target change.
commandEvade / commandDefend set -2/-3 only in the two
BattleUnitStatusPanel weapon values; setWeapon: stores the value in the
panel and updates its display, without writing GameStage. updateBattleStatus
copies the panel values to controller-local allyWeapon/enemyWeapon caches,
which updateAiPsychic uses for counter-PP planning and the status panels use
for the forecast. The ordinary GameStage.activeWeapon/opponentWeapon values
remain the last selected weapon indices. commandEngage, engageBattle and
base finishBattleSetup do not transfer the sentinels. GameStage.enterBattle
passes the ordinary GameStage weapon fields to Battle initialization.
Thus the -2/-3 modes suppress the ordinary forecast and alter the
pre-battle AI counter-psychic inputs, but are not the Battle constructor's
weapon arguments in the traced ordinary route. Their complete intended
tactical semantics remain undetermined; this is not yet classified as a
defect. Detailed method ranges are in docs/OPEN_MAP_UI_ANALYSIS.md.
No runtime implementation or progress increase.


## 2026-12-08 — distinct Evade / Defend effects in panel forecast versus AI heuristic

The status-panel forecast now has a directly traced use of the -2/-3
sentinels as the actual counterWeapon argument. When the panel's own weapon
is nonnegative, showExpecatationAgainst:weapon: calls the three-argument
Unit calculation with its own weapon, the target Unit and the opposing
panel's weapon value as counterWeapon. A counterWeapon of -3 doubles forecast
accuracy and halves damage/critical damage; -2 halves accuracy and increases
damage/critical damage by 5/4 using the native integer rounding; final
accuracy is clamped to 5–95. A panel whose own weaponIndex is negative hides
its own ordinary forecast instead.

The AI heuristic is a different parameter path. updateAiPsychic invokes the
counter-psychic selector on enemyUnit with allyWeapon as opponentWeapon and
enemyWeapon as withWeapon. Veto and Elude/Fortify run before the withWeapon
sign test; negative withWeapon skips Aim/Strengthen. Elude/Fortify then calls
the two-argument calculationWithWeapon:againstUnit: wrapper, which always
supplies counterWeapon=-1. The incoming -2/-3 is therefore treated as a
negative weapon index by weaponInfo:, which uses one shared fallback record;
the two sentinels are identical in this AI heuristic.

Thus: the status forecast distinguishes -2 from -3; the AI Elude/Fortify
heuristic does not. This still does not prove that the local panel sentinels
are committed into GameStage fields for Battle construction; the separately
documented target-change split remains the current boundary. Exact Thumb
ranges and argument routing are in docs/OPEN_MAP_UI_ANALYSIS.md. No runtime
implementation or progress increase.


## 2026-12-08 — real Battle result path supports -2/-3 when stored as counterWeapon

Battle.initWithUnit:weapon:againstUnit:counterWeapon: stores attackUnit,
attackWeapon, opponentUnit and counterWeapon in the Battle object at offsets
+4, +8, +12 and +16. Battle.showBattleScene uses those stored values to call
the three-argument Unit calculation for the primary attack, passing the
Battle.counterWeapon field as the calculation's counterWeapon parameter.
Therefore -2/-3 do reach the separate native calculation branches if they
are actually committed into the Battle object: -2 halves accuracy and
increases damage/critical damage by 5/4; -3 doubles accuracy and halves
damage/critical damage. Accuracy is clamped to 5–95. The ordinary non-event
showBattleScene path builds the opponent's counterattack only when the
stored counterWeapon is nonnegative, so a negative sentinel skips that
separate response attack.

This verifies the Battle consumer, not the BattleSetup commit. The status
forecast already passes opposing-panel -2/-3 into the same calculation
parameter, but the traced GameStage.enterBattle constructor arguments come
from GameStage fields; the commandEvade/commandDefend local panel sentinels
have not yet been proven to be copied into those fields. This transfer
remains open and must not be reported as completed. Full offsets and Thumb
ranges are in docs/OPEN_MAP_UI_ANALYSIS.md. No runtime change or progress
increase.


## 2026-12-08 — correction: direct Evade / Defend buttons commit GameStage.opponentWeapon

Correction to the previous status note claiming that direct Evade/Defend
selection did not replace Battle weapon arguments. The command handlers do
write the sentinel to GameStage: commandEvade computes -2 and sends
GameStage.setOpponentWeapon: at Thumb 0x50e5a–0x50e66;
commandDefend computes -3 and sends the same setter at 0x50f0e–0x50f1a.
GameStage.setOpponentWeapon: (0x16410–0x16416) writes the GameStage
opponentWeapon ivar at +124. The direct selection path therefore commits
the selected sentinel before the normal GameStage.enterBattle /
Battle.initWithUnit:weapon:againstUnit:counterWeapon: route. Battle uses
that counterWeapon in the primary attack calculation; -2/-3 apply their
distinct forecast/result modifiers, and the negative counterWeapon prevents
the separate opponent counterattack.

The earlier target-change exception remains: changeOpponentUnit: calls
selectWeapons and can overwrite GameStage.opponentWeapon with the ordinary
counter weapon while the ally-side local panel cache continues to show
Evade/Defend. The prior broad statement about direct button selection was
incorrect; use this correction instead. Exact Thumb ranges and the
target-change caveat are in docs/OPEN_MAP_UI_ANALYSIS.md. No runtime change
or weighted-progress increase.


## 2026-12-08 — correction: Evade / Defend leave the enemy's own weapon ordinary

Correction to the earlier statement that both BattleSetup panel weapon
values become -2/-3 and consequently AI Aim/Strengthen are skipped.
commandEvade / commandDefend call allyStatus.setWeapon: with -2/-3 and
GameStage.setOpponentWeapon: with the same sentinel. They call
cancelAllBattleAbilities only on allyStatus. They do not call setWeapon:
or cancelAllBattleAbilities on enemyStatus.

updateBattleStatus independently reads allyStatus.weapon into allyWeapon
and enemyStatus.weapon into enemyWeapon. Therefore allyWeapon is -2/-3,
while enemyWeapon remains the current ordinary enemy counter-weapon index
(or -1 when no usable counter exists). The enemy status panel's forecast
uses its own real weapon with the player's sentinel as counterWeapon; the
ally panel hides its own forecast because its own weapon value is negative.

updateAiPsychic then invokes the counter-PP selector on enemyUnit with
opponentWeapon=allyWeapon (-2/-3) and withWeapon=enemyWeapon (ordinary
counter weapon). The negative withWeapon gate does NOT follow from Evade /
Defend alone. If enemyWeapon >= 0, Aim and Strengthen decision routines
are reached after Veto and Elude/Fortify, still subject to their own
availability and tactical conditions. They are skipped only if the enemy's
own counter weapon value is negative. The player's ally panel's five
temporary PP selections are cleared separately before this enemy AI
counter-PP calculation.

This supersedes prior status text claiming both panels were set negative
or Aim/Strengthen necessarily skipped. The direct GameStage.opponentWeapon
sentinel write and the target-change-specific panel/GameStage split remain
valid. Exact call receivers and Thumb ranges are in
docs/OPEN_MAP_UI_ANALYSIS.md. No runtime change or progress increase.


## 2026-12-08 — enemy Aim / Strengthen AI decision gates clarified

With the corrected Evade/Defend arguments, the enemy AI receives its own
ordinary counter weapon as withWeapon. If nonnegative, the aggregate
counter-psychic selector reaches Aim (PP0) and Strengthen (PP2), but neither
is unconditional. Aim requires learned PP0 and a positive tactical accuracy
comparison before tempActPP:0. Strengthen requires learned PP2, compares the
weapon result with the Strengthen-adjusted result and adds tempActPP:2 only
when the predicted improvement passes; if PP2 was already temporarily active,
the AI cancels that selection instead. Both additions then pass the shared
canUsePP gate: WillPower > 49, learned PP > 0 and ppDisabled == false.
When enemyWeapon is negative, the aggregate withWeapon gate skips Aim and
Strengthen entirely. Thus pressing Evade/Defend does not inherently disable
the enemy's own counter abilities; it supplies a negative incoming weapon
while preserving the independently selected enemy counter weapon. Exact
Thumb ranges and boundaries are in docs/OPEN_MAP_UI_ANALYSIS.md. No runtime
implementation or progress increase.


## 2026-12-08 — stale Evade / Defend counter sentinel after selecting a normal weapon

A new original-binary state mismatch is confirmed for the ordinary player
path. After Evade/Defend writes -2/-3 into GameStage.opponentWeapon,
BattleSetupController.selectWeapon: for attackerType 0 deselects both
Evade/Defend buttons, writes the newly selected slot to GameStage.activeWeapon,
sets allyStatus.weapon to that ordinary slot and refreshes updateBattleStatus.
It does **not** call GameStage.setOpponentWeapon: in this branch (the setter
exists only in the nonzero attackerType branch). Consequently the UI and
controller caches return to ordinary weapon values, while GameStage retains
the old -2/-3 counter sentinel. commandEngage's updateAiPsychic then plans
enemy temporary PP against the refreshed local normal weapon cache, but
GameStage.enterBattle later passes the stale negative counter value to Battle.
The real Battle therefore still applies the Evade/Defend accuracy/damage
formula and skips the separate opponent counterattack even though the mode
buttons are no longer selected and the panel shows a normal attack forecast.

This is static original-binary evidence, not a device-tested reproduction;
it is classified as a likely original UI/state bug pending an alternate
reset/guard audit. Thumb ranges and argument sequence are documented in
docs/OPEN_MAP_UI_ANALYSIS.md. No port change or weighted-progress increase.


## 2026-12-08 — Evade / Defend button selection survives target changes while Battle fields reset

The original selector/call-site audit confirms the target-change direction
of the sentinel split. changeOpponentUnit: calls selectWeapons, rebinds
enemyStatus and refreshes the status panels, but does not call setSelected:
on either Evade or Defend. The complete selectWeapons body contains no
setSelected: selector call; it recalculates and writes GameStage active and
opponent weapon indices, then refreshes usability. Therefore after selecting
Evade/Defend and changing target, the UI button remains selected and
allyStatus.weapon/controller.allyWeapon retain -2/-3, while
GameStage.opponentWeapon is overwritten with the new target's ordinary
counter weapon. The enemy status panel is rebound to the new target and
the forecast continues to display the sentinel mode even though the Battle
constructor receives the ordinary counter index.

This is the mirror image of selecting a normal player weapon after
Evade/Defend: selectWeapon: deselects both mode buttons and restores the
ally panel's ordinary weapon value but leaves GameStage.opponentWeapon
stale at -2/-3. Together these two transitions identify reciprocal
UI/GameStage desynchronization paths. Static binary result only; not a
device-tested reproduction. Detailed call-site evidence is in
docs/OPEN_MAP_UI_ANALYSIS.md. No runtime change or progress increase.


## 2026-12-08 — Evade / Defend button-state transition rules completed

The two mode commands are unconditional mutually exclusive button setters,
not toggles: Evade clears Defend then selects itself; Defend clears Evade
then selects itself. Repeating the same button press does not turn the mode
off. A normal valid player weapon selection clears both buttons, but its
attackerType == 0 branch only writes GameStage.activeWeapon and
allyStatus.weapon, leaving the old GameStage.opponentWeapon sentinel stale.
Changing target does not clear either button; selectWeapons replaces
GameStage weapon fields while the selected mode visual and ally panel
sentinel persist. These transition rules and exact controller ivar offsets
are recorded in docs/OPEN_MAP_UI_ANALYSIS.md. This remains static source
analysis, not a live-device test. No runtime change or progress increase.


## 2026-12-08 — correction: Evade / Defend controls are only visible for attackerType 1

BattleSetupController.showOtherButtons has three explicit policies:
attackerType 0 hides Evade/Defend and shows Cancel; attackerType 1 shows
Evade/Defend and hides Cancel; attackerType 2 hides all three. The ordinary
FocusedMap and OpenMap player commandAttack paths pass NO (attackerType 0),
so they do not expose the Evade/Defend buttons. The only traced type-1
entry is GameStage.showAttackPanelForAIAttack from runNonPlayerTurn when
the active Unit's Pilot.isPlayerControlled is true; the false branch runs
the AI counter-psychic callback and opens type 2.

This narrows earlier sentinel findings. The stale GameStage.opponentWeapon
after type-0 selectWeapon: follows a branch whose Evade/Defend controls are
hidden, so it is not a normal visible player sequence and must not be
described as a confirmed ordinary UI bug. In type 1, selecting a normal
weapon enters the nonzero selectWeapon: branch and writes
GameStage.setOpponentWeapon:, clearing the stale sentinel. The target-change
case is still potentially visible in type 1: selectWeapons recomputes and
writes GameStage weapon fields, but does not clear the selected Evade/Defend
button state. The exact participant/panel orientation for this incoming
attack path remains under audit. Detailed branches, entry methods and
Thumb ranges are in docs/OPEN_MAP_UI_ANALYSIS.md. No runtime change or
progress increase.


## 2026-12-08 — attackerType 1 participant orientation clarified

beginWithStage:attacker: binds allyStatus to the Unit for which
Unit.isAllyUnit is true and enemyStatus to the other Unit; this role mapping
is faction-based, not simply attackerType-based. For attackerType 1,
selectWeapons reads GameStage.opponentUnit, calls that Unit's
weaponForAttackAgainst:hasMoved:isCounter:usability: against the current
activeUnit, and writes the returned candidate through GameStage.setOpponentWeapon:.
This is the counter-weapon field affected by the visible Evade/Defend
commands.

On a type-1 target change, changeOpponentUnit: reruns selectWeapons and
writes the newly computed ordinary opponentWeapon, rebinds enemyStatus and
refreshes the panels; it does not clear the Evade/Defend button highlights
or overwrite the existing allyStatus sentinel. Thus the mode display can
remain selected while GameStage/Battle uses the new target's ordinary
counter-weapon. Whether this is intended mode persistence or a visual state
bug is not established by static code alone. In contrast, type-1
selectWeapon: for an ordinary slot does write GameStage.setOpponentWeapon:
and clears both mode button highlights. The stale-write case previously
described for type0 is not a visible Evade/Defend interaction because
type0 hides those buttons. Exact ranges are in docs/OPEN_MAP_UI_ANALYSIS.md.
No runtime implementation or progress increase.



## 2026-12-08 — counter-psychic preparation differs across attackerType modes

BattleSetupController.updateAiPsychic reads attackerType first and returns
0.0 immediately for any nonzero value. It only clears enemyUnit Pilot
temporary PP and runs the Veto / Elude-Fortify / Aim-Strengthen counter-PP
selection for attackerType 0. commandEngage uses the returned float as
the engageBattle delay; when type 1 or 2 is active, this preparation method
does no PP work and returns zero delay.

The other modes are prepared earlier by GameStage.showAttackPanelForAIAttack,
called during runNonPlayerTurn. It checks activeUnit.pilot.isPlayerControlled:
YES opens type 1 without the AI psychics selector; NO first calls
activeUnit.aiUsePsychicsAgainst:opponentWeapon:withWeapon: and then opens
type 2. Thus type-2 AI temporary PP is selected before its panel is shown,
while type 1 exposes the interactive response panel. maybeNotifyAbility is
a separate notification/interaction gate based on battlePPActive, not the
PP-selection producer. Full Thumb ranges are in docs/OPEN_MAP_UI_ANALYSIS.md.
No runtime implementation or progress increase.



## 2026-12-08 — post-animation PP notification gate mapped by attackerType

OpenBattleSetupController.panelsDidAppear and
BattleSetupController.panelsDidAppear call maybeNotifyAbility after the
panel's appearance/refresh completion. For attackerType 1, the callback
checks only enemyUnit.pilot.battlePPActive; when true it disables user
interaction, calls that Pilot's notifyBattleAbilityUsed and re-enables
interaction. For attackerType 2, it checks allyUnit and enemyUnit Pilots;
if either has active battle PP, it notifies both under an interaction lock.
Type 0 returns without this notification path. Pilot.notifyBattleAbilityUsed
scans PP indices 0–4 and plays sound 0x27 / native wait for active abilities.
This is a display/notification callback, not PP selection, weapon commit or
Battle execution. It does not run from commandEngage; the direct panel
appearance/refresh callbacks are its trigger. Exact Thumb ranges are in
docs/OPEN_MAP_UI_ANALYSIS.md. No runtime change or progress increase.


## 2026-12-08 — type-1 Evade / Defend target-change path reachability remains unproven

The type-1 AI-attack panel is entered through
runNonPlayerTurn → showAttackPanelForAIAttack → FieldMapScreen.showAttackPanel:1
→ BattleSetupController.beginWithStage:attacker:. Neither the AI-attack
entry method nor FieldMapScreen.showAttackPanel: makes an explicit
OpenMapUiController state transition. The only traced caller of
FieldMapScreen.changeOpponentUnit: is OpenMapUiController.tryChangeAttackTargetCell:
from OpenMapUiStateAttackSetup.tappedCell:withController:, whose ordinary
entry is the type-0 player attack target-selection path. Therefore the
type-1 target-change callback sequence and its sentinel/GameStage mismatch
are statically real if invoked, but the available call graph does not yet
prove that map taps can invoke it while the type-1 panel is open. Do not
classify it as a confirmed user-reproducible type-1 defect until that input
routing is traced or device-tested. See docs/OPEN_MAP_UI_ANALYSIS.md.
No runtime implementation or progress increase.


## 2026-12-08 — autoPlayMode setting is written but its gameplay getter returns zero

PreferencePanel.autoPlayModeChanged: reads the segmented control's
selectedSegmentIndex and sends it to DarkTouch.setAutoPlayMode:. The setter
stores the value in DarkTouch ivar +56 and toggles
UIApplication.setIdleTimerDisabled: according to whether the value is
nonzero. However, DarkTouch.autoPlayMode is a two-instruction stub
(movs r0,#0; bx lr) and always returns zero; it never reads the stored ivar.
BattleSetupController.beginWithStage:attacker: checks this getter before
scheduling commandEngage at zero delay, so that automatic engage branch is
unreachable in the retained binary. GameStage.playATurn also reads the same
getter and always sees zero. This is an incomplete original preference
implementation, not a port change; the intended nonzero auto-play behavior
is not inferred. Full Thumb ranges are in docs/OPEN_MAP_UI_ANALYSIS.md.
No weighted-progress increase.



## 2026-12-08 — type-2 AI PP selection order and incoming-weapon handoff clarified

The type-2 AI route uses Unit.aiUsePsychicsAgainst:opponentWeapon:withWeapon:,
not the type-0 BattleSetupController.updateAiPsychic routine. It evaluates
Veto first, then Aim with isFirst=YES, then Strengthen; if the incoming
opponentWeapon is negative it skips Elude/Fortify, otherwise it forecasts
its own weapon against the target and applies further HP / pilot-class
thresholds before asking Elude/Fortify. The method does not bulk-clear all
temporary PP selections; individual PP routines manage their own toggle,
level and tactical gates.

In GameStage.runNonPlayerTurn, the call at Thumb 0x1df34 passes the selected
target, its incoming weapon candidate and the AI Unit's own chosen weapon
to that selector. After the PP decision, the routine writes the selected
target to GameStage.opponentUnit (+120) and explicitly writes
GameStage.opponentWeapon = -1 at 0x1df50–0x1df5a before maybeDoBattle.
Thus the incoming weapon candidate affects AI defensive PP choice but is
not carried into the actual Battle counterWeapon on this type-2 route;
the separate counterattack is skipped. This is separate from type-1
interactive Evade/Defend, which directly commits -2/-3. Full Thumb ranges
and argument mapping are in docs/OPEN_MAP_UI_ANALYSIS.md. No runtime change
or weighted-progress increase.


## 2026-12-08 — type-1 BattleSetup selects the counter weapon

The attackerType 1 weapon-list path is a response selection, not the primary
attacker weapon selection. selectWeapons reads GameStage.opponentUnit,
calculates that Unit's weapon against GameStage.activeUnit and writes
GameStage.opponentWeapon; it does not overwrite GameStage.activeWeapon.
selectWeapon: mirrors that ownership: type 0 writes activeWeapon, while
type 1 (nonzero and not 2) writes opponentWeapon. Type 2 rejects manual
weapon selection. In the visible type-1 panel, Evade (-2), Defend (-3) and
ordinary weapon choice therefore all determine the Battle counterWeapon;
the primary attack weapon was prepared outside this panel's manual chooser.
Exact Thumb ranges are in docs/OPEN_MAP_UI_ANALYSIS.md. No runtime change
or weighted-progress increase.


## 2026-12-08 — player-controlled type-1 gate is independent from ally-panel faction binding

The type-1 branch checks the separate Pilot.playerControlled byte
(ivar +44) through Pilot.isPlayerControlled. The status panels, however,
are bound through Unit.isAllyUnit, which resolves Pilot.faction (ivar +40)
and applies the faction/ally predicate; it does not call
isPlayerControlled. Therefore attackerType 1 does not alone prove that
GameStage.activeUnit is the Unit shown by allyStatus. Since Evade/Defend
write allyStatus.weapon as well as GameStage.opponentWeapon, the exact
Pilot receiving the panel-local sentinel depends on the encounter's
Unit faction mapping. Do not equate player-controlled with ally faction
without Stage-specific data. Full IMP / ivar evidence is in
docs/OPEN_MAP_UI_ANALYSIS.md. No runtime change or progress increase.


## 2026-12-08 — temporary battle-PP carry-through at Engage mapped for types 0 / 1 / 2

The bulk temporary-PP reset at commandEngage is specific to attackerType 0.
That route calls updateAiPsychic, which cancels all temporary selections
(indices 0–14) on enemyUnit's Pilot and then makes a fresh AI counter-PP
decision; attacker-side manual choices are left alone. For attackerType 1
and 2, updateAiPsychic returns 0.0 before any PP mutation. Type 1 therefore
carries forward the current status-panel temporary selections; direct
panel toggles call tempActPP:/cancelTempActPP: for that panel's Pilot, while
Evade/Defend explicitly clear only PP0–PP4 on allyStatus. Type 2 carries
forward the AI selections made before panel entry by
GameStage.runNonPlayerTurn → Unit.aiUsePsychicsAgainst:opponentWeapon:withWeapon:;
that aggregate does individual PP decisions and no bulk reset. The
post-appearance maybeNotifyAbility callback only notifies active abilities,
it does not mutate them.

All active temporary PP flags feed battle calculations through
activePPLevel/effectivePP. Battle.finishBattle later invokes
battlePPUsed and consumeTempActPPsCost on both Pilots to settle Will costs.
The complete type-by-type sequence, including exact IMP ranges, is in
docs/OPEN_MAP_UI_ANALYSIS.md. No runtime implementation or progress increase.


An additional reset-point check confirms BattleUnitStatusPanel.setUnit:
only rebinds the Unit and refreshes the status / forecast / PP button display;
it has no cancelTempActPP:, cancelTempActPPs, tempActPP: or
cancelAllBattleAbilities call. Thus opening/rebinding the type-1 or type-2
status panel does not itself clear the relevant Pilot temporary PP flags.
Explicit toggles/AI selection and the Evade/Defend ally-panel clear remain
the traced mutation sources. See docs/OPEN_MAP_UI_ANALYSIS.md.


### 2026-12-08 — notifyBattleAbilityUsed does not mutate temporary PP

Pilot.notifyBattleAbilityUsed scans activePPLevel for PP indices 0–4,
plays notification sound 0x27 and runs the notification wait/presentation.
It does not call tempActPP:, cancelTempActPP:, cancelTempActPPs,
activatePP: or consumeTempActPPsCost. The type-1/type-2
maybeNotifyAbility callback therefore only locks interaction, displays the
active-ability notification and unlocks interaction; it preserves the
temporary PP state chosen by the panel toggle or earlier type-2 AI decision.
Actual temporary PP Will-cost settlement remains in Battle.finishBattle.
Exact Thumb range: 0xcd64–0xcda2; see docs/OPEN_MAP_UI_ANALYSIS.md.


## 2026-12-08 — qualification: Battle.finishBattle caller remains unresolved

Battle.finishBattle's body is confirmed to call battlePPUsed and
consumeTempActPPsCost for both combatants, but a cross-reference scan of
the original Mach-O did not identify a direct static selector caller or
branch to its IMP. Battle.showBattleScene also contains no direct
finishBattle call. Therefore the Will-cost settlement is conditional on
Battle.finishBattle being invoked; automatic execution after every battle
has not been proven. This supersedes any previous status wording that
treated this method as a confirmed end-of-battle callback. Its internal
loop semantics remain documented; caller/callback discovery is open.
Evidence and the selector-ref cross-check are in docs/OPEN_MAP_UI_ANALYSIS.md.
No runtime implementation or progress increase.


## 2026-12-08 — normal Battle completion uses battleSceneFinished; PP cost settlement caller unresolved

The real ordinary battle completion route was traced. Battle.showBattleAnimation
calls Battle.battleSceneFinished; BattleScreen.viewDidDisappear: can also
schedule battleSceneFinished through performSelector:withObject:afterDelay:.
battleSceneFinished applies the attack result, checks opponentCountered,
signals user touch, resets didAttack and signals turn-finished. It does not
call Battle.finishBattle, Pilot.battlePPUsed or
Pilot.consumeTempActPPsCost. Neither showBattleAnimation nor the screen
disappearance callback sends finishBattle, and a binary-wide static
selector/IMP scan did not find another direct caller. Therefore the
Battle.finishBattle method's Will-cost loop is confirmed internally, but
not confirmed as part of normal battle-screen completion. Do not model
temporary PP Will costs as automatically settled on every ordinary Battle
until the actual caller or alternate cost path is found. The actual
completion method is battleSceneFinished. Full call sequence and Thumb
ranges are in docs/OPEN_MAP_UI_ANALYSIS.md.
No runtime implementation or progress increase.


### 2026-12-08 — AreaAttack clears used-PP flags but does not call temporary PP Will-cost settlement

The second static call site for Pilot.battlePPUsed is
GameStage.finishAreaAttack (Thumb 0x1b1dc–0x1b2ec, call 0x1b2cc).
After processing AreaAttack results and clearing the WillPowerChange
accumulator, it calls battlePPUsed and clears the result collection. It does
not call consumeTempActPPsCost. A binary-wide call-site scan now finds
battlePPUsed only in Battle.finishBattle (once for each combatant Pilot)
and GameStage.finishAreaAttack (active Pilot); consumeTempActPPsCost is
called only twice inside Battle.finishBattle. Thus the used-PP flag clear
must remain distinct from temporary PP Will-cost payment, and AreaAttack
does not establish the latter. The normal Battle.finishBattle caller is
still unresolved. See docs/OPEN_MAP_UI_ANALYSIS.md.


### 2026-12-08 — ordinary finishTurn Will change is not temporary PP cost payment

After Battle.battleSceneFinished signals turn completion,
GameStage.finishTurn performs ordinary action accounting, Action Gauge /
move-PP handling, the applicable Pilot.triggerWillPowerChange: call,
the user-touch wait, result-panel presentation, battle-music stop and
scene-event flush. It does not call consumeTempActPPsCost or battlePPUsed.
This triggerWillPowerChange: path is distinct from the per-ability
AbilityManager.abilityCost deductions inside consumeTempActPPsCost. Thus
the actual normal battle completion chain still has no identified route to
the only known temporary-PP Will-cost consumer (Battle.finishBattle).
Do not conflate ordinary turn Will changes with temporary PP cost payment.
See docs/OPEN_MAP_UI_ANALYSIS.md for exact ranges and selector checks.


### 2026-12-08 — battleSceneFinished entry paths are showBattle-dependent, not duplicate

Battle.showBattleAnimation branches on DarkTouch.showBattle. When enabled,
it opens BattleScreen and returns; BattleScreen.viewDidDisappear:
subsequently schedules battleSceneFinished. When disabled, it skips the
screen and invokes battleSceneFinished directly. These are mutually
exclusive branches, not evidence that the callback fires twice for one
battle. See docs/OPEN_MAP_UI_ANALYSIS.md for exact Thumb branch points.


## 2026-12-08 — correction: type-2 BattleSetup preselects PP through aiUsePsychicsOnCounter

Correction to the previous status statement that type-2 BattleSetup uses
Unit.aiUsePsychicsAgainst:opponentWeapon:withWeapon:. The false branch of
GameStage.showAttackPanelForAIAttack calls
Unit.aiUsePsychicsOnCounterAgainstUnit:opponentWeapon:withWeapon: at
Thumb 0x17850, then opens FieldMapScreen.showAttackPanel:2 at 0x1787e.
Its internal order is Veto → Elude/Fortify → conditional Aim/Strengthen.
The separate aiUsePsychicsAgainst: method is called from a different
GameStage.runNonPlayerTurn branch at 0x1df44, which writes opponentWeapon=-1
and goes to maybeDoBattle without the BattleSetup panel; its
Veto → Aim → Strengthen → conditional Elude/Fortify sequence must not be
attributed to type 2. The exact type-2 caller argument ownership remains
under review. This correction supersedes the earlier type-2 method-order
description. See docs/OPEN_MAP_UI_ANALYSIS.md.


### 2026-12-08 — type-2 pre-panel PP selector arguments resolved

The false branch of GameStage.showAttackPanelForAIAttack invokes
aiUsePsychicsOnCounterAgainstUnit:opponentWeapon:withWeapon: with
receiver = GameStage.opponentUnit, target = GameStage.activeUnit,
opponentWeapon = GameStage.opponentWeapon (+124), and withWeapon =
GameStage.activeWeapon (+116). It then opens the BattleSetup panel with
attackerType 2. Thus the pre-panel temporary PP decision is made on
opponentUnit.pilot against activeUnit, using the current opponent-side
weapon fields; it does not mutate activeUnit.pilot. This is the exact
type-2 BattleSetup PP producer. The separate
runNonPlayerTurn → aiUsePsychicsAgainst: selector remains a different
automatic branch. Full register/stack evidence is in
docs/OPEN_MAP_UI_ANALYSIS.md.


## 2026-12-08 — correction: type-1/type-2 decision checks opponentUnit.pilot.isPlayerControlled

Correction to the previous status statements attributing the
isPlayerControlled check to activeUnit.pilot. The original
GameStage.showAttackPanelForAIAttack loads GameStage.opponentUnit (+120),
sends pilot, then checks that Pilot.isPlayerControlled. If YES, it opens
attackerType 1: the interactive Evade/Defend/response-weapon panel for an
incoming AI attack against a player-controlled target. If NO, it asks
opponentUnit to choose counter-psychics against activeUnit and opens
attackerType 2, whose controls are hidden. The primary attacking Unit is
activeUnit; opponentUnit is the incoming target.

This aligns type-1 weapon setup with the counter-weapon field:
selectWeapons type 1 chooses the opponentUnit weapon against activeUnit
and writes GameStage.opponentWeapon, while activeWeapon remains the
primary attacker weapon. The ally/enemy status-panel binding remains
faction-based through Unit.isAllyUnit/Pilot.faction, not the
playerControlled byte; the expected player-ally mapping is not claimed
universal without mission data. This correction supersedes earlier text
saying the type selector checks activeUnit.pilot. Exact Thumb/register
evidence is in docs/OPEN_MAP_UI_ANALYSIS.md.


## 2026-12-08 — correction: showAttackPanelForAIAttack has no proven static caller

The implementation of GameStage.showAttackPanelForAIAttack exists, and
its internal code checks opponentUnit.pilot.isPlayerControlled before
choosing type 1 or type 2. However, a binary-wide selector-reference and
instruction scan found no actual caller. Its only selector LDR is at
Thumb 0x1df4a inside runNonPlayerTurn; the following instructions only
store opponentUnit and opponentWeapon=-1. No objc_msgSend uses that loaded
selector. The actual call at 0x1df86 in that method is moveAsMovePattern:,
followed by maybeDoBattle at 0x1df92. No direct branch to the
showAttackPanelForAIAttack IMP was found.

Therefore the type-1/type-2 panel implementation and its previously
documented conditional behavior are real, but their normal NPC-turn
reachability is not established. Do not claim that runNonPlayerTurn
opens the Evade/Defend interactive panel; the one apparent selector
reference is not a call. The directly verified player OpenMap attack
route remains attackerType 0. Type-1/type-2 analysis is conditional on
an external/dynamic caller or runtime invocation that has not yet been
located. This supersedes prior status text treating type 1 as the proven
incoming-AI-attack UI. Full xref evidence is in
docs/OPEN_MAP_UI_ANALYSIS.md.


## 2026-12-08 — AI runNonPlayerTurn PP9 / PP10 / PP12 are forecast simulations

Before its final movement/attack handoff, the actual runNonPlayerTurn path
calls GameStage.unit:mayUsePP:minWill:expectation: for its active Unit:
PP9 with minWill 110 (0x1de72), PP10 with minWill 110 (0x1de92),
and PP12 with minWill 125 (0x1deaa). The current baseline comes from
Map.battleExpectation:. Inside the helper, the Pilot.canUsePP: and
Will-threshold gates are checked, Pilot.tempActPP: temporarily enables
the candidate, Map.battleExpectation: is recalculated, and
Pilot.cancelTempActPP: is called before the method returns. A better
forecast is copied to the output and the helper returns YES, but the
temporary flag is not left active, no Pilot.activatePP: is called and
this helper does not charge Will. These are tactical forecast simulations,
not persistent battle PP choices. They are separate from the later
aiUsePsychicsAgainst: PP0–PP4 selection in the same NPC-turn path.
Exact call order and ranges are in docs/OPEN_MAP_UI_ANALYSIS.md.


## 2026-12-08 — correction: accepted PP9 / PP10 / PP12 remain temporarily active

Correction to the previous status statement that
unit:mayUsePP:minWill:expectation: always cancels its temporary PP before
return. The method first activates a candidate for the trial, calculates a
new Map expectation, then cancels the trial PP. If and only if the new
score is strictly greater than the accepted score, it calls tempActPP:
again, copies the candidate expectation and returns YES. Rejected probes
remain inactive; accepted PP candidates remain selected.

The runNonPlayerTurn caller short-circuits PP10 and PP12 when PP9 improves.
If PP9 does not improve, it tries PP10 and then PP12. An accepted PP10
therefore remains active while PP12 is evaluated, so the PP12 candidate
forecast includes PP10 plus the temporary PP12 trial. An accepted PP12
also remains active into the following AI decision path. This is a
probe-then-conditional-commit operation, not a pure forecast simulation.
This correction supersedes the earlier "always cancelled before return"
wording. Exact instruction sequence is in docs/OPEN_MAP_UI_ANALYSIS.md.


## 2026-12-08 — live NPC psychic selector receiver differs from dormant AI panel branch

The actual runNonPlayerTurn message at Thumb 0x1df44 sends
Unit.aiUsePsychicsAgainst:opponentWeapon:withWeapon: to GameStage.activeUnit.
Its first argument is the selected Map opponent, r3/opponentWeapon is the
opponent's chosen counter-weapon slot from expectation +0x18, and stack
argument withWeapon is the active Unit's own selected weapon from
expectation +0x08. The active NPC is the psychic decision-maker against
the selected target. After the call, the routine stores that target to
GameStage.opponentUnit and writes opponentWeapon=-1 before maybeDoBattle,
so the AI decision uses the target counterweapon candidate but the actual
Battle is committed as no-counter.

This is the reverse receiver/target orientation from the internal
showAttackPanelForAIAttack false branch (opponentUnit acts against activeUnit).
That panel method's selector is loaded at 0x1df4a but not sent; its caller
remains unproven. Do not merge the live NPC psychic route with the dormant
type-2 panel implementation. Exact register/stack evidence is in
docs/OPEN_MAP_UI_ANALYSIS.md.


## 2026-12-08 — PP5 Full Force is called only when runNonPlayerTurn has a selected opponent

The live GameStage.runNonPlayerTurn code checks the accepted Map opponent
at Thumb 0x1deae. A nil opponent branches to the targetless
moveAsMovePattern: path and skips Full Force. A non-nil opponent causes
an actual objc_msgSend of Unit.aiUseFullForce to GameStage.activeUnit at
0x1debe; the selected primary weapon is written to GameStage.activeWeapon
afterwards at 0x1deca. The Unit method uses Pilot.canUsePP:5 and its
modulo-10 threshold, then commits success through Pilot.activatePP:5.
This PP5 action is therefore a normal activation on the selected-target
route, not a temporary probe like PP9/10/12. Full Thumb evidence and
branch ordering are in docs/OPEN_MAP_UI_ANALYSIS.md.


### 2026-12-08 — PP5 Full Force cost uses the normal Will accumulator

When Unit.aiUseFullForce passes its canUsePP:5 gate and modulo-10
probability check, success calls Pilot.activatePP:5. The ordinary
activatePP: branch sets the active PP byte, obtains AbilityManager.abilityCost:
for PP5, negates that cost and adds it to Pilot.accumulateWillPowerChange:.
That is the normal committed PP path, later flushed by ordinary
GameStage.finishTurn Will handling. It is separate from the PP9/10/12
probe helper, which leaves accepted temporary flags set and depends on
Pilot.consumeTempActPPsCost for its special cost loop. The ordinary
finishTurn Will flush is not evidence that the separate temporary-PP cost
consumer runs. This distinction and instruction ranges are in
docs/OPEN_MAP_UI_ANALYSIS.md.


## 2026-12-08 — correction: PP5 activatePP: subtracts Will immediately

Correction to the previous status statement that PP5 Full Force writes its
cost to accumulateWillPowerChange:. The native Pilot.activatePP: method
calls AbilityManager.abilityCost: and then directly sends
Pilot.adjustWillPower: with the negative cost (Thumb 0xbe9a–0xbeb4).
Pilot.adjustWillPower: (Thumb 0xcca4–0xccfc) applies/clamps the WillPower
field immediately. PP5 therefore charges Will at activation time and does
not rely on the later finishTurn Will accumulator flush. This is separate
from PP9/10/12 temporary flags and their unresolved
consumeTempActPPsCost caller. The earlier accumulator wording is withdrawn;
exact selector references and IMPs are recorded in
docs/OPEN_MAP_UI_ANALYSIS.md.


## 2026-12-08 — NPC PP decision order means Full Force cost precedes PP0–PP4 AI choices

The actual selected-opponent runNonPlayerTurn order is now connected across
the separate PP helpers: PP9 / PP10 / PP12 are evaluated first (accepted
candidates remain temporarily active); successful PP5 Full Force is then
activated through Pilot.activatePP: and immediately reduces current Will
via Pilot.adjustWillPower:; only after the movement/focus branch does the
active Unit run its PP0–PP4 Veto / Aim / Strengthen / Elude-Fortify
decision selector. Since the later temporary PP helpers use the current
Pilot.canUsePP: gate (Will >49, learned PP level >0, not disabled) and
additional Will thresholds, the PP5 cost can affect which later PP choices
are eligible. This is conditional on the actual Will and PP5 cost; no claim
is made that every PP5 activation blocks a later ability. Exact instruction
ordering and method ranges are in docs/OPEN_MAP_UI_ANALYSIS.md. No runtime
implementation or progress increase.


## 2026-12-08 — resume checkpoint: BattleSetup response panel and live NPC PP sequence

The type-1 BattleSetup implementation is conditional/dormant: if called,
its response weapon chooser and Evade/Defend commands write
GameStage.opponentWeapon (-2/-3 or a regular counter slot) while preserving
the already selected GameStage.activeWeapon primary attack. However,
GameStage.showAttackPanelForAIAttack has no proven static caller; its only
apparent reference in runNonPlayerTurn is a selector-address load with no
objc_msgSend. The actual live NPC method sends moveAsMovePattern: and
continues to maybeDoBattle. Do not describe the type-1 panel as the proven
normal incoming-AI-attack UI.

The real selected-opponent runNonPlayerTurn order is PP9/10/12
probe + strict-improvement reactivation (PP9 success short-circuits; accepted
PP10 can remain active during PP12), then PP5 Full Force on activeUnit.
Successful PP5 goes through Pilot.activatePP:5 and immediately changes Will
through Pilot.adjustWillPower:. After movement/focus, the active Unit runs
aiUsePsychicsAgainst:opponentWeapon:withWeapon: against the selected target;
then GameStage stores opponentUnit and opponentWeapon=-1 before maybeDoBattle.
The immediate PP5 Will cost therefore precedes PP0–PP4 eligibility and
tactical thresholds. Temporary PP flags feed battle calculations, but the
normal Battle completion route currently has no identified caller for
Battle.finishBattle / consumeTempActPPsCost; guaranteed temporary-PP Will
settlement is not claimed.

This is the current handoff checkpoint. Detailed instruction ranges,
method semantics and SHA-256 evidence are in docs/OPEN_MAP_UI_ANALYSIS.md.
No runtime change or weighted project progress increase.
