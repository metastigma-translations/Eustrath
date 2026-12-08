# Asset-reference index

## Result

The original NIB archives contain **240 explicit image placeholders with 173 distinct resource filenames**. Every one of those 173 names is present in the recovered executable resource-name inventory. The complete object-level mapping is committed as [NIB_RESOURCE_INDEX.csv](NIB_RESOURCE_INDEX.csv): each record gives the exact NIB, placeholder object index, and referenced filename. The aggregated unique-name-to-NIB mapping is also committed as [ASSET_REFERENCE_INDEX.csv](ASSET_REFERENCE_INDEX.csv).

The index is derived from the compiled NIB object graph:
`UIImageNibPlaceholder.UIResourceName` → `NSString.NS.bytes`, plus the incoming OBJECT_REF consumers. Across the 240 placeholders there are **361 consumer-property edges** in 39 NIB files. The consuming properties are `UIImageView.UIImage`, `UIButtonContent.UIImage`, and `UIButtonContent.UIBackgroundImage`. See [NIB_ARCHIVE_FORMAT.md](NIB_ARCHIVE_FORMAT.md) for the binary encoding and validation procedure.

## Key results

| Scope | Count |
|---|---:|
| Original NIB archives parsed | 42 |
| NIBs with direct image placeholders | 39 |
| NIB image placeholders | 240 |
| Distinct NIB image filenames | 173 |
| Consumer object/property edges | 361 |
| Names in the recovered executable/resource inventory | 260 |
| Names in the inventory not directly referenced by a NIB placeholder | 87 |

All direct NIB references resolve to the separate name inventory. The 87 additional names are not missing NIB edges; they are names found in the broader executable/resource inventory and are consistent with assets used through runtime code or constructed naming patterns. Examples of the latter include `%02d.png`, `Face_%@.png`, `Area_%@.png`, `FieldIcon_%@.png`, `Ground_%@_%@.png`, `ElementalArrow_%@%c.png`, and the shared suffix names `_Head.png`, `_Profile.png`, and `_idle.png`. A template string is not itself a concrete asset filename.

The NIBs with no direct `UIResourceName` placeholder are `BattleTestScreen.nib`, `FieldMapScreen.nib`, and `OpeningScreen.nib`. Dynamically loaded images may still be used by those screens.

## Name-only resources not directly referenced by NIB placeholders

The following 87 names are present in the recovered name inventory but are not one of the 173 NIB `UIResourceName` targets:

~~~text
%02d.png
ActiveUnit_Arrow_Enemy.png
ActiveUnit_Queue.png
ArrowUp_Green.png
ArrowUp_Orange.png
Arrow_WillDown.png
AttackArea_Active.png
BattleResult_NewSkill.png
BattleWill.png
BattleWillOverdrive.png
ChatWindow_L.png
Clear1.png
Elemental_Earth.png
Elemental_Square_Air.png
Elemental_Square_Earth.png
Elemental_Square_Neutral.png
Elemental_Square_Water.png
Elemental_Water.png
Filler_Armor.png
Filler_Barrier.png
Filler_Energy.png
Filler_Exp.png
Filler_HP.png
Filler_HP_Base.png
FocusPointer_Attack.png
GearShadow.png
Header_Gears.png
Item_AdamantineArmor.png
Item_Air_Ingot.png
Item_Air_Jewel.png
Item_Air_Ore.png
Item_CelestialFeather.png
Item_CelestialWing.png
Item_DivineBarrier.png
Item_DivineBlessing.png
Item_Earth_Ingot.png
Item_Earth_Jewel.png
Item_Earth_Ore.png
Item_ElementalBarrier.png
Item_Fire_Ingot.png
Item_Fire_Jewel.png
Item_Fire_Ore.png
Item_GoldenAmulet.png
Item_GoldenEmblem.png
Item_KnightRing.png
Item_LightningDrive.png
Item_LordRing.png
Item_Neutral_Ingot.png
Item_Neutral_Jewel.png
Item_Neutral_Ore.png
Item_SilvernAmulet.png
Item_SilvernEmblem.png
Item_SolidArmor.png
Item_Water_Ingot.png
Item_Water_Jewel.png
Item_Water_Ore.png
MiniMapMark_Ally.png
MiniMapMark_Enemy.png
MoveArea.png
Movement_Icon_Hover.png
RepairArea_Active.png
SelectButton_Highlighted.png
Select_Button_Normal.png
SelectedCell.png
Slider_Thumb_Highlighted.png
Slider_Thumb_Normal.png
Slider_Track_Left.png
Slider_Track_Right.png
UseMark_Energy.png
UseMark_Mo.png
WeaponListBG_Highlighted.png
WeaponListBG_Normal.png
WeaponListBG_Selected.png
WeaponListTopbar.png
WeaponType_AttackAfterMove.png
WeaponType_Both.png
WeaponType_Elemental.png
WeaponType_MassAttack.png
_01.png
_02.png
_Disabled.png
_Head.png
_Highlighted.png
_Normal.png
_Profile.png
_Selected.png
_idle.png
~~~

`WorldMap.jpg` is the one JPEG name in the inventory; it is referenced by `WorldMapScreen.nib`. The remaining inventory names are PNGs.

## Start-screen asset names

The nine PNG names referenced by `TitleScreen.nib` are already captured in the index:

- `Title_Background.png`
- `Title_Start_Normal.png` and `Title_Start_Highlighted.png`
- `Title_Continue_Normal.png` and `Title_Continue_Highlighted.png`
- `Title_Option_Normal.png` and `Title_Option_Highlighted.png`
- `Title_About_Normal.png` and `Title_About_Highlighted.png`

`MainWindow.nib` separately references `iqubi.png`. The “Test Battle” control is text in the NIB; no `Title_Test_*.png` reference was found there.

## Audio boundary

Scenario metadata contains seven BGM identifiers (`02`, `05`, `06`, `07`, `08`, `09`, `10`). The original SoundManager resolves these as `Music_<id>.m4a`; its named sound-data loader resolves the six distinct `#playsound` names (`Tianerx_Init`, `Tianerx_Appear`, `Tianerx_Bump`, `Scream`, `Explode`, and `Shoot`) as `<name>.wav`. Both extensions and their call chains are confirmed from the original Mach-O, not inferred from the resource prefix. The archive and recovered 260-name resource inventory still contain no audio payload bytes, so internal codecs and audio properties remain unknown. See [MEDIA_RESOURCE_FORMAT.md](MEDIA_RESOURCE_FORMAT.md) for the exact method/CFString evidence.

## Reproducibility

With the original extracted NIBs and the recovered name inventory available locally:

~~~bash
python tools/index_nib_resources.py path/to/nibs path/to/NIB_RESOURCE_INDEX.csv --resource-inventory path/to/resource_name_inventory.txt
~~~

The tool validates the header offsets, object/key/value/class tables, and end-of-file boundary for each NIB before writing the index. It does not bundle proprietary source assets or extract placeholder payloads.
