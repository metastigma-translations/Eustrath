"""Platform-neutral state schema recovered from Objective-C runtime metadata.

This is a data model, not a simulator. Optional values are intentionally None
until a scenario command or recovered game rule provides them; no assumed
initial gameplay values are invented here.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal


@dataclass(frozen=True)
class Position:
    x: int
    y: int


@dataclass(frozen=True)
class Region:
    x: int
    y: int
    width: int
    height: int


@dataclass(frozen=True)
class AttackAreaState:
    """Headless value-object copied from the selected MapEffectView AttackArea."""

    attacker_unit_name: str
    weapon_index: int
    area_weapon_id: int
    area_class_name: str
    attack_position: Position
    aim_point: Position
    reach: int


@dataclass
class PilotAbility:
    offense_power: int | None = None
    defense_power: int | None = None
    accuracy: int | None = None
    dexterity: int | None = None
    agility: int | None = None
    wave_power: int | None = None
    initial_will_power: int | None = None
    min_critical: int | None = None
    pilot_exp: int | None = None


@dataclass
class PilotState:
    name: str
    template_name: str | None = None
    pilot_id: int | None = None
    ability: PilotAbility = field(default_factory=PilotAbility)
    # Native activePPLevel:index = signed ppLevel[index] * ppFlag[index].
    pp_levels: tuple[int, ...] | None = field(default_factory=lambda: (0,) * 15)
    pp_flags: tuple[int, ...] | None = field(default_factory=lambda: (0,) * 15)
    # Native Pilot.tempPPFlag is a separate 15-byte array. Temporary AI
    # expectation checks set both this byte and ppFlag, then cancel them.
    temp_pp_flags: tuple[int, ...] | None = field(default_factory=lambda: (0,) * 15)
    level: int | None = None
    experience: int | None = None
    will_power: int | None = None
    # Pending delta accumulated by native Unit.usedWeapon:.
    will_power_change: int = 0
    faction: int | None = None
    player_controlled: bool | None = None
    unit_name: str | None = None
    script_attributes: dict[str, str] = field(default_factory=dict)
    outburst: bool | None = None
    is_doom_pilot: bool | None = None
    is_mad_elemental: bool | None = None
    kill_count: int | None = None
    all_pp_used: bool | None = None
    is_placeholder: bool = False


@dataclass
class UnitStats:
    max_hp: int | None = None
    max_energy: int | None = None
    armor: int | None = None
    barrier: int | None = None
    power: int | None = None
    mobility: int | None = None


@dataclass
class UnitTarget:
    kind: Literal["unit", "position", "region"] | None = None
    unit_name: str | None = None
    position: Position | None = None
    region: Region | None = None


@dataclass
class UnitState:
    name: str
    base_stats: UnitStats = field(default_factory=UnitStats)
    upgrades: UnitStats = field(default_factory=UnitStats)
    power_up: int | None = 0
    current_hp: int | None = None
    current_energy: int | None = None
    min_hp: int | None = None
    repair_module: int | None = None
    pilot_name: str | None = None
    # Exact UnitInfo definition used by this instance; aliased scenario names
    # may set unit_info_name explicitly when the link is known.
    unit_info_name: str | None = None
    unit_info_index: int | None = None
    base_movement_type: int | None = None
    equipped_item_mobility_increment: int | None = None
    # Derived from the original UnitInfo through Unit.isSameModel:; unknown
    # until a unit definition/data source supplies it.
    model_name: str | None = None
    passenger_name: str | None = None
    num_weapons: int | None = None
    ammo: tuple[int, ...] | None = None
    weapon_info_set: str | None = None
    attack_adjust: int | None = None
    map_name: str | None = None
    cell_position: Position | None = None
    # Zero-initialized by native Unit allocation until changed.
    stay_until_time: float | None = 0.0
    equipped_item: str | None = None
    equipped_item_id: int | None = None
    stored_item: str | None = None
    stored_item_id: int | None = None
    # Zero-initialized by native Unit allocation until changed.
    action_gauge: float | None = 0.0
    attack_type: int | None = None
    attack_preference: int | None = None
    faction: int | None = None
    player_controlled: bool | None = None
    move_pattern: int | None = None
    target: UnitTarget = field(default_factory=UnitTarget)
    animating: bool | None = None
    movement_type_as_boss: int | None = None
    boss_unit_name: str | None = None
    relative_position_to_boss: Position | None = None
    visible: bool | None = None
    # Raw scenario assignments are retained until each attribute's runtime
    # type and side effects have been verified against the original.
    script_attributes: dict[str, str] = field(default_factory=dict)
    script_item_refs: list[str] = field(default_factory=list)
    is_placeholder: bool = False
    reset_invocations: int = 0
    appear_invocations: int = 0


@dataclass
class AttackResult:
    damage: int | None = None
    hp: int | None = None
    experience: int | None = None
    level: int | None = None
    hit: bool | None = None
    critical: bool | None = None
    destroyed: bool | None = None
    # Tail words copied from the native 0x30-byte AttackResult record.
    # attackResultAgainstUnit:withWeapon:calculation: copies the seven
    # AttackCalculation words into +0x14..+0x2c, then selects +0x20.
    native_word_0x14: int | None = None
    native_word_0x18: int | None = None
    native_word_0x1c: int | None = None
    native_word_0x20: int | None = None
    native_word_0x24: int | None = None
    native_word_0x28: int | None = None
    native_word_0x2c: int | None = None


@dataclass(frozen=True)
class AreaAttackResultRecord:
    """Copied native GameStage areaAttackResults dictionary payload.

    areaAttackResult:withUnit: stores a Unit reference plus an NSData copy
    containing exactly 0x30 bytes of AttackResult state.
    """
    unit_name: str
    attack_result_data: bytes


@dataclass
class BattleState:
    attack_unit: str | None = None
    attack_weapon: int | None = None
    opponent_unit: str | None = None
    counter_weapon: int | None = None
    attack_result: AttackResult = field(default_factory=AttackResult)
    counter_result: AttackResult = field(default_factory=AttackResult)
    # Headless one-shot guard for Battle.showBattleScene -> Unit.usedWeapon:.
    primary_weapon_resources_consumed: bool = False
    # Headless one-shot guard for the reverse Unit.usedWeapon: in Battle.showBattleScene.
    counter_weapon_resources_consumed: bool = False
    # Native Battle.isEvent byte at instance offset +0x74.
    is_event: bool = False


@dataclass
class GameStageState:
    scenario_name: str | None = None
    stage_title: str | None = None
    map_image_filename: str | None = None
    map_data_filename: str | None = None
    bgm_name: str | None = None
    win_condition: str | None = None
    lose_condition: str | None = None
    phase: int | None = None
    next_scenario_name: str | None = None
    ending_name: str | None = None
    # Native GameStage BOOL ivar is zero-initialized until checkGameOver sets YES.
    is_game_over: bool | None = False
    is_resuming: bool | None = None
    is_final_stage: bool | None = None
    stop_command: int | None = None
    off_stage_units: list[str] = field(default_factory=list)
    live_units: list[str] = field(default_factory=list)
    # Native Map.unitList is distinct from GameStage.liveUnits. Movement
    # requests are accepted only for units currently attached to the Map.
    map_units: list[str] = field(default_factory=list)
    destroyed_units: list[str] = field(default_factory=list)
    ally_units: list[str] = field(default_factory=list)
    ally_pilots: list[str] = field(default_factory=list)
    departed_units: list[str] = field(default_factory=list)
    departed_pilots: list[str] = field(default_factory=list)
    # Event descriptors added by the scenario interpreter. The headless core
    # stores these records but does not evaluate/flush them yet.
    event_set: list[dict[str, object]] = field(default_factory=list)
    # Native sceneEvents is a set-like queue; keep event registrations separate
    # from pending matches so a queued event can be flushed later.
    scene_event_queue: list[dict[str, object]] = field(default_factory=list)
    item_bag: list[str] = field(default_factory=list)
    # Native GameStage.tempItemBag is a separate NSCountedSet; keep duplicates
    # for consumables while preserving equipment uniqueness in the runtime helper.
    temp_item_bag: list[str] = field(default_factory=list)
    active_unit: str | None = None
    # Native GameStage float ivars; updated by findNextActiveUnit.
    time_tick: float | None = 0.0
    stage_time: float | None = 0.0
    active_weapon: int | None = None
    opponent_unit: str | None = None
    opponent_weapon: int | None = None
    attack_area: AttackAreaState | Region | None = None
    # Native GameStage.areaAttackResults: Unit + copied 0x30-byte AttackResult.
    area_attack_results: list[AreaAttackResultRecord] = field(default_factory=list)
    # One-shot evidence for GameStage.areaAttack -> Unit.usedWeapon:.
    # This is stage-level state, not Battle.showBattleScene's resource guard.
    area_attack_resources_consumed: bool = False
    area_attack_resource_unit: str | None = None
    area_attack_resource_weapon: int | None = None
    did_move: bool | None = None
    did_attack: bool | None = None
    did_repair: bool | None = None
    # BooleanCondition predicate behind GameStage.turnFinishedCondition.
    turn_finished_condition_signaled: bool = False
    # BooleanCondition predicate behind GameStage.userTouchCondition.
    user_touch_condition_signaled: bool = False
    user_touch_wait_prepared: bool = False
    # True while an event-area #attack is waiting on the shared userTouchCondition.
    event_area_user_touch_pending: bool = False
    turn_results_shown: bool = False
    turn_presentation_completed: bool = False
    battle: BattleState | None = None


@dataclass(frozen=True)
class ArchThunderAimState:
    """UI-owned Arch Thunder overlay state backed by MapEffectView layers."""

    attacker_unit_name: str
    weapon_index: int
    attack_position: Position
    focus_cell: Position
    aim_range: int
    attack_range: int
    aim_cell_valid: bool


@dataclass
class RuntimeState:
    # Native +[Unit archThunderAimPoint] class-global CGPoint at 0x91360.
    # The backing __bss global is zero-initialized by the Mach-O loader.
    arch_thunder_aim_point: Position | None = Position(0, 0)
    stage: GameStageState = field(default_factory=GameStageState)
    units: dict[str, UnitState] = field(default_factory=dict)
    pilots: dict[str, PilotState] = field(default_factory=dict)
    flags: set[str] = field(default_factory=set)
    scene_events: list[dict[str, object]] = field(default_factory=list)
    # FieldMapScreen.focusCell is the UI-owned CGPoint read by
    # GameStage.fieldScreen.focusCell when archThunderAttack begins.
    field_screen_focus_cell: Position | None = None
    # Computed MapUiController.focusCell view of FieldMapScreen.focusCell.
    map_controller_focus_cell: Position | None = None
    # UI-owned Arch Thunder attack overlay; distinct from MassAttackArea.
    map_effect_arch_thunder_aim: ArchThunderAimState | None = None
    # MapEffectView.massAttackArea is UI-owned and distinct from GameStage.attackArea.
    map_effect_mass_attack_area: AttackAreaState | None = None

    def unit(self, name: str) -> UnitState:
        """Return/create a named unit record without imposing game defaults."""
        if name not in self.units:
            self.units[name] = UnitState(name=name)
        return self.units[name]

    def pilot(self, name: str) -> PilotState:
        """Return/create a named pilot record without imposing game defaults."""
        if name not in self.pilots:
            self.pilots[name] = PilotState(name=name)
        return self.pilots[name]