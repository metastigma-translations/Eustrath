"""Conservative headless executor for the verified Eustrath setup commands.

This executes only operations whose structural shape and native side effects
have been confirmed from the original ARMv7 binary. Unknown attributes are
retained as raw script data; unsupported commands stop the section rather than
being silently ignored or guessed.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from copy import deepcopy
from pathlib import Path
from typing import Any, Mapping

try:
    from tools.ai_full_force import evaluate_native_ai_use_full_force, NativeAIFullForceReport
    from tools.ai_psychics import (
        NativeAIAimReport, NativeAIEludeFortifyReport, NativeAIStrengthenReport, NativeAIVetoReport,
        evaluate_native_ai_use_aim_against_unit,
        evaluate_native_ai_use_elude_and_fortify_against_unit,
        evaluate_native_ai_use_strengthen_against_unit,
        evaluate_native_ai_use_veto_against_unit,
    )
    from tools.ai_expectation import (
        NativeBattleExpectation, NativePPExpectationAttempt,
        NativeDefensivePPActionsReport, NativeMapBattleExpectationReport,
        try_activate_pp_for_better_expectation,
        evaluate_native_defensive_pp_sequence,
        evaluate_native_map_battle_expectation,
    )
    from tools.ai_move_pattern import (
        NativeAIMovePatternSelection, NativeAIMovePatternRoute,
        select_native_ai_move_pattern_target, route_native_ai_move_pattern,
    )
    from tools.ai_repair import (
        AIRepairExecution, AIRepairSelection, GameStageRepairApplication,
        prepare_ai_repair_map, select_ai_repair_action, apply_game_stage_repair,
    )
    from tools.ai_turn import NonPlayerTurnPPReport, prepare_non_player_turn_pp_activations as _prepare_non_player_turn_pp_activations
    from tools.runtime_state import RuntimeState, UnitState, PilotState, Position, Region, AttackAreaState, AttackResult, BattleState, AreaAttackResultRecord
    from tools.attack_result import (apply_battle_scene_results, BattleSceneResultsApplication, adjusted_hp, PilotExperienceApplication, prepare_pilot_experience_gain, commit_pilot_experience_gain)
    from tools.attack_result import attack_result_with_weapon, area_attack_result_with_weapon
    from tools.attack_result import EventAttackDamageReport, apply_event_attack_damage_argument
    from tools.event_area_attack import (
        EventAreaTargetHPApplication,
        prepare_event_area_target_hp_application,
        commit_event_area_target_hp_application,
    )
    from tools.combat_calculation import (
        ArchThunderTargetSelection, select_arch_thunder_targets, area_weapon_range,
        AttackExpectation, attack_expectation_with_weapon, calculate_attack_with_weapon,
    )
    from tools.attack_area_geometry import (
        EventAreaTargetSelection, NativeAIAreaAimSelection, NativePlayerAreaTargetSelection,
        resolve_mass_attack_area_shape, select_event_area_attack_targets,
        select_ai_area_attack_aim_point, select_ai_area_attack_targets, select_player_area_attack_targets,
    )
    from tools.event_attack_movement import EventAttackCellSelection, EventAttackMovementExecution, select_event_attack_cell
    from tools.scenario_parser import CommentLine, Directive, ScenarioDocument, TextLine, parse_file
    from tools.scenario_semantics import build_scenario_plan, semantic_command
    from tools.if_conditions import evaluate_condition
    from tools.movement_path import reconstruct_backpointer_path
    from tools.mobility_map import MobilityMap, build_mobility_map, build_unit_placement_grid, empty_cell_near_cell
    from tools.unit_info import UNIT_INFOS, OPTIMUS_UNIT_INFO, find_unit_info_for_instance_name
    from tools.item_info import find_item_id, is_equipment_item
    from tools.weapon_info import OPTIMUS_TIANERX_WEAPONS
    from tools.combat_resources import (
        NativeAreaWeaponSelection, WeaponResourceUse,
        unit_area_weapon_selection, unit_is_weapon_available, use_weapon_resources,
    )
    from tools.pilot_info import find_pilot_info, resolve_pilot_info, apply_battle_pilot_pp_usage, BattlePilotPPUsage, pilot_battle_pp_used
    from tools.battle_finish import (BattleFinishExperienceReport, BattleFinishWillReport, BattleWillSideAdjustment, apply_battle_finish_will_adjustments, prepare_battle_finish_experience, prepare_area_attack_will_adjustment, commit_area_attack_will_adjustment)
    from tools.unit_movement_stats import (
        calculate_max_energy, calculate_max_hp, calculate_unit_movement_stats,
        calculate_mobility, calculate_movement_type, resolve_unit_info,
    )
    from tools.unit_attributes import apply_unit_attribute
    from tools.unit_equipment import unequip_item
    from tools.validate_maps import FieldTypeGrid, parse_field_type_grid
    from tools.event_dispatch import EVENT_CONDITION_IDS, UnsupportedEventMatch, _unit_is_enemy, collect_pair_events, collect_destroyed_events, collect_moved_events, collect_timeelapsed_events
    from tools.area_attack import make_area_attack_result_record, decode_area_attack_result_record
    from tools.turn_progression import (ActiveUnitSelectionReport, FinishTurnUnitEffects, TurnStartReport, TurnResultsFlushReport, FinishTurnCombatBranchReport, prepare_active_unit_turn, select_next_active_unit, select_finish_turn_combat_branch, wait_for_turn_finished_signal, apply_signaled_finish_turn_effects, flush_live_unit_will_power_changes, prepare_waiting_user_touch, mark_turn_results_shown, signal_user_touch, wait_for_user_touch_signal)
except ModuleNotFoundError:  # pragma: no cover - direct script execution
    from ai_full_force import evaluate_native_ai_use_full_force, NativeAIFullForceReport
    from ai_psychics import (
        NativeAIAimReport, NativeAIEludeFortifyReport, NativeAIStrengthenReport, NativeAIVetoReport,
        evaluate_native_ai_use_aim_against_unit,
        evaluate_native_ai_use_elude_and_fortify_against_unit,
        evaluate_native_ai_use_strengthen_against_unit,
        evaluate_native_ai_use_veto_against_unit,
    )
    from ai_expectation import (
        NativeBattleExpectation, NativePPExpectationAttempt,
        NativeDefensivePPActionsReport, NativeMapBattleExpectationReport,
        try_activate_pp_for_better_expectation,
        evaluate_native_defensive_pp_sequence,
        evaluate_native_map_battle_expectation,
    )
    from ai_move_pattern import (
        NativeAIMovePatternSelection, NativeAIMovePatternRoute,
        select_native_ai_move_pattern_target, route_native_ai_move_pattern,
    )
    from ai_repair import (
        AIRepairExecution, AIRepairSelection, GameStageRepairApplication,
        prepare_ai_repair_map, select_ai_repair_action, apply_game_stage_repair,
    )
    from ai_turn import NonPlayerTurnPPReport, prepare_non_player_turn_pp_activations as _prepare_non_player_turn_pp_activations
    from runtime_state import RuntimeState, UnitState, PilotState, Position, Region, AttackAreaState, AttackResult, BattleState, AreaAttackResultRecord
    from attack_result import (apply_battle_scene_results, BattleSceneResultsApplication, adjusted_hp, PilotExperienceApplication, prepare_pilot_experience_gain, commit_pilot_experience_gain)
    from attack_result import attack_result_with_weapon, area_attack_result_with_weapon
    from attack_result import EventAttackDamageReport, apply_event_attack_damage_argument
    from event_area_attack import (
        EventAreaTargetHPApplication,
        prepare_event_area_target_hp_application,
        commit_event_area_target_hp_application,
    )
    from combat_calculation import (
        ArchThunderTargetSelection, select_arch_thunder_targets, area_weapon_range,
        AttackExpectation, attack_expectation_with_weapon, calculate_attack_with_weapon,
    )
    from attack_area_geometry import (
        EventAreaTargetSelection, NativeAIAreaAimSelection,
        resolve_mass_attack_area_shape, select_event_area_attack_targets,
        select_ai_area_attack_aim_point, select_ai_area_attack_targets,
    )
    from event_attack_movement import EventAttackCellSelection, EventAttackMovementExecution, select_event_attack_cell
    from scenario_parser import CommentLine, Directive, ScenarioDocument, TextLine, parse_file
    from scenario_semantics import build_scenario_plan, semantic_command
    from if_conditions import evaluate_condition
    from movement_path import reconstruct_backpointer_path
    from mobility_map import MobilityMap, build_mobility_map, build_unit_placement_grid, empty_cell_near_cell
    from unit_info import UNIT_INFOS, OPTIMUS_UNIT_INFO, find_unit_info_for_instance_name
    from item_info import find_item_id, is_equipment_item
    from weapon_info import OPTIMUS_TIANERX_WEAPONS
    from combat_resources import (
        NativeAreaWeaponSelection, WeaponResourceUse,
        unit_area_weapon_selection, unit_is_weapon_available, use_weapon_resources,
    )
    from pilot_info import find_pilot_info, resolve_pilot_info, apply_battle_pilot_pp_usage, BattlePilotPPUsage, pilot_battle_pp_used
    from battle_finish import (BattleFinishExperienceReport, BattleFinishWillReport, BattleWillSideAdjustment, apply_battle_finish_will_adjustments, prepare_battle_finish_experience, prepare_area_attack_will_adjustment, commit_area_attack_will_adjustment)
    from unit_movement_stats import (
        calculate_max_energy, calculate_max_hp, calculate_unit_movement_stats,
        calculate_mobility, calculate_movement_type, resolve_unit_info,
    )
    from unit_attributes import apply_unit_attribute
    from unit_equipment import unequip_item
    from validate_maps import FieldTypeGrid, parse_field_type_grid
    from event_dispatch import EVENT_CONDITION_IDS, UnsupportedEventMatch, _unit_is_enemy, collect_pair_events, collect_destroyed_events, collect_moved_events, collect_timeelapsed_events
    from area_attack import make_area_attack_result_record, decode_area_attack_result_record
    from turn_progression import (ActiveUnitSelectionReport, FinishTurnUnitEffects, TurnStartReport, TurnResultsFlushReport, FinishTurnCombatBranchReport, prepare_active_unit_turn, select_next_active_unit, select_finish_turn_combat_branch, wait_for_turn_finished_signal, apply_signaled_finish_turn_effects, flush_live_unit_will_power_changes, prepare_waiting_user_touch, mark_turn_results_shown, signal_user_touch, wait_for_user_touch_signal)


@dataclass
class _ConditionalFrame:
    parent_active: bool
    branch_taken: bool
    active: bool
    else_seen: bool = False


@dataclass(frozen=True)
class ExecutionRecord:
    section: str
    line: int
    command: str
    status: str
    detail: str = ""


@dataclass
class ExecutionReport:
    source: str
    section: str
    executed: list[ExecutionRecord] = field(default_factory=list)
    diagnostics: list[str] = field(default_factory=list)
    stopped_at: ExecutionRecord | None = None

    @property
    def completed(self) -> bool:
        return self.stopped_at is None and not self.diagnostics

    def summary(self, state: RuntimeState) -> dict[str, Any]:
        return {
            "source": self.source,
            "section": self.section,
            "processed_command_count": len(self.executed),
            "processed_by_command": _count_records(self.executed),
            "status_counts": _count_status(self.executed),
            "stopped_at": None if self.stopped_at is None else {
                "line": self.stopped_at.line,
                "command": self.stopped_at.command,
                "status": self.stopped_at.status,
                "detail": self.stopped_at.detail,
            },
            "diagnostics": self.diagnostics,
            "state": state_summary(state),
        }


@dataclass(frozen=True)
class FinishTurnPresentationReport:
    hidden_units: tuple[str, ...]
    battle_screen_cleared: bool
    battle_music_stop_requested: bool
    event_flush: EventFlushReport


@dataclass(frozen=True)
class FinishTurnBeforeUserTouchReport:
    """Composed finishTurn prefix through the external user-touch wait."""

    combat: FinishTurnCombatExecutionReport
    unit_effects: FinishTurnUnitEffects | None
    turn_results: TurnResultsFlushReport | None
    awaiting_user_touch: bool
    completed: bool
    unsupported_reason: str | None = None


@dataclass(frozen=True)
class ProcessProvokingReport:
    """Background processProvoking worker and its main-thread handoff."""

    active_unit_name: str
    opponent_unit_name: str
    matched_event_lines: tuple[int | None, ...]
    event_flush: EventFlushReport
    main_thread_callback_requested: bool
    completed: bool


@dataclass(frozen=True)
class EnterBattleReport:
    """Battle object creation and Battle.showBattleScene request from enterBattle."""

    active_unit_name: str
    opponent_unit_name: str
    active_weapon_index: int
    opponent_weapon_index: int
    battle_created: bool
    battle_scene_requested: bool


@dataclass(frozen=True)
class FinishedProvokingBattleHandoffReport:
    """One-call continuation from finishedProvoking into Battle.showBattleScene."""

    finished_provoking: FinishedProvokingReport
    battle_scene: BattleShowSceneReport | None
    awaiting_battle_scene_finish: bool
    turn_finished_condition_signaled: bool


@dataclass(frozen=True)
class FinishedProvokingReport:
    """Main-thread finishedProvoking branch after processProvoking has flushed."""

    active_unit_name: str
    opponent_unit_name: str
    disagreed_flag_present: bool
    dispatch_selector: str
    turn_finished_condition_signaled: bool
    battle_entry: EnterBattleReport | None




@dataclass
class EventFlushReport:
    dispatched_events: list[dict[str, object]] = field(default_factory=list)
    target_reports: list[ExecutionReport] = field(default_factory=list)
    diagnostics: list[str] = field(default_factory=list)
    stopped_reason: str | None = None

    @property
    def completed(self) -> bool:
        return self.stopped_reason is None and not self.diagnostics


@dataclass
class EventFlushReport:
    dispatched_events: list[dict[str, object]] = field(default_factory=list)
    target_reports: list[ExecutionReport] = field(default_factory=list)
    diagnostics: list[str] = field(default_factory=list)
    stopped_reason: str | None = None

    @property
    def completed(self) -> bool:
        return self.stopped_reason is None and not self.diagnostics


def _count_records(records: list[ExecutionRecord]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for record in records:
        counts[record.command] = counts.get(record.command, 0) + 1
    return dict(sorted(counts.items()))


def _count_status(records: list[ExecutionRecord]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for record in records:
        counts[record.status] = counts.get(record.status, 0) + 1
    return dict(sorted(counts.items()))


def _append_unique(values: list[str], value: str) -> None:
    if value not in values:
        values.append(value)


def _remove(values: list[str], value: str) -> None:
    while value in values:
        values.remove(value)


def state_summary(state: RuntimeState) -> dict[str, Any]:
    return {
        "stage_title": state.stage.stage_title,
        "flags": sorted(state.flags),
        "map_image": state.stage.map_image_filename,
        "map_data": state.stage.map_data_filename,
        "bgm": state.stage.bgm_name,
        "item_bag": list(state.stage.item_bag),
        "units": {
            name: {
                "placeholder": unit.is_placeholder,
                "pilot": unit.pilot_name,
                "position": None if unit.cell_position is None else {
                    "x": unit.cell_position.x, "y": unit.cell_position.y,
                },
                "raw_attributes": dict(sorted(unit.script_attributes.items())),
                "stored_item": unit.stored_item,
                "stored_item_id": unit.stored_item_id,
                "equipped_item": unit.equipped_item,
                "equipped_item_id": unit.equipped_item_id,
                "num_weapons": unit.num_weapons,
                "weapon_info_set": unit.weapon_info_set,
                "ammo": unit.ammo,
                "visible": unit.visible,
                "reset_calls": unit.reset_invocations,
            }
            for name, unit in sorted(state.units.items())
        },
        "pilots": {
            name: {
                "placeholder": pilot.is_placeholder,
                "template_name": pilot.template_name or pilot.name,
                "unit": pilot.unit_name,
                "faction": pilot.faction,
                "player_controlled": pilot.player_controlled,
                "all_pp_used": pilot.all_pp_used,
                "will_power_change": pilot.will_power_change,
            }
            for name, pilot in sorted(state.pilots.items())
        },
        "collections": {
            "off_stage_units": sorted(state.stage.off_stage_units),
            "temp_item_bag": list(state.stage.temp_item_bag),
            "did_attack": state.stage.did_attack,
            "turn_finished_condition_signaled": state.stage.turn_finished_condition_signaled,
            "live_units": sorted(state.stage.live_units),
            "map_units": sorted(state.stage.map_units),
            "ally_units": sorted(state.stage.ally_units),
            "ally_pilots": sorted(state.stage.ally_pilots),
            "departed_units": sorted(state.stage.departed_units),
            "departed_pilots": sorted(state.stage.departed_pilots),
            "registered_event_count": len(state.stage.event_set),
            "event_registrations": list(state.stage.event_set),
            "queued_scene_event_count": len(state.stage.scene_event_queue),
        },
        "scene_event_count": len(state.scene_events),
    }


@dataclass
class KillEventReport:
    subject_unit: str
    object_unit: str
    killing_matches: list[dict[str, object]] = field(default_factory=list)
    pre_kill_flush: EventFlushReport | None = None
    killed_matches: list[dict[str, object]] = field(default_factory=list)
    # GameStage.crashUnit: returns [objectUnit storedItem] to
    # processKillWithSubject:object:, and Battle.finishBattle later forwards it
    # to GameStage.addTempItem:.
    returned_item_name: str | None = None
    returned_item_id: int | None = None

    @property
    def completed(self) -> bool:
        return self.pre_kill_flush is None or self.pre_kill_flush.completed


@dataclass(frozen=True)
class GenericEventAreaTargetReport:
    """One direct eventAttackBy:opponent:withAreaWeapon:damage: target result."""

    attacker_unit_name: str
    target_unit_name: str
    hit: bool
    critical: bool | None
    destroyed: bool | None
    damage: int | None
    defender_hp_before: int | None
    defender_hp_after: int | None
    kill_event: KillEventReport | None


@dataclass
class BattleFinishEventReport:
    """The event-callback portion of native Battle.finishBattle."""

    attacker_unit_name: str
    opponent_unit_name: str
    primary_outcome: str
    countered: bool
    counter_outcome: str | None = None
    kill_event: KillEventReport | None = None
    primary_matches: list[dict[str, object]] = field(default_factory=list)
    counter_matches: list[dict[str, object]] = field(default_factory=list)
    fought_matches: list[dict[str, object]] = field(default_factory=list)

    @property
    def completed(self) -> bool:
        return self.kill_event is None or self.kill_event.completed


@dataclass
class BattleFinishReport:
    """Headless state-changing portion of Battle.finishBattle."""

    events: BattleFinishEventReport
    experience: BattleFinishExperienceReport
    temporary_item_name: str | None
    temporary_item_added: bool
    will_adjustment: BattleFinishWillReport
    pp_usage: BattlePilotPPUsage

    @property
    def completed(self) -> bool:
        return self.events.completed




@dataclass(frozen=True)
class ArchThunderProducedTarget:
    """One native areaAttackResultWithWeapon:againstUnit: result and queued copy."""

    unit_name: str
    distance: int
    result: AttackResult
    record: AreaAttackResultRecord


@dataclass(frozen=True)
class ArchThunderAttackProductionReport:
    """Headless output of GameStage.archThunderAttack's result-producing loop."""

    attacker_unit_name: str
    aim_point: Position
    attack_range: int
    targets: tuple[ArchThunderProducedTarget, ...]


@dataclass(frozen=True)
class GenericAreaAttackProductionReport:
    """Headless output of the non-event generic area target/result loop."""

    attacker_unit_name: str
    area_weapon_id: int
    area_class_name: str
    aim_point: Position
    area_reach: int
    gain: int | None
    candidate_points_tested: int
    targets: tuple[ArchThunderProducedTarget, ...]


@dataclass(frozen=True)
class NonPlayerAIAreaAttackExecutionReport:
    """Headless mirror of GameStage.areaAttackByAI:isEvent:damage:."""

    active_unit_name: str
    weapon_index: int
    area_weapon_id: int
    producer: GenericAreaAttackProductionReport
    resources: WeaponResourceUse
    presentation_requested: bool
    area_results_queued: int


@dataclass(frozen=True)
class AreaAttackTurnReport:
    """Headless composition of GameStage.areaAttack at ARMv7 0x17a80."""

    active_unit_name: str
    pilot_name: str | None
    player_controlled: bool
    weapon_index: int
    area_weapon_id: int
    producer: ArchThunderAttackProductionReport | GenericAreaAttackProductionReport
    resources: WeaponResourceUse
    did_attack_set: bool
    attack_area_cleared: bool
    turn_finished_condition_signaled: bool
    player_pilot_save_requested: bool


@dataclass
class AreaAttackTargetReport:
    """One processed dictionary entry from GameStage.areaAttackResults."""

    attacker_unit_name: str
    target_unit_name: str
    hit: bool
    destroyed: bool
    damage: int
    experience: int
    defender_hp_before: int | None
    defender_hp_after: int | None
    kill_event: KillEventReport | None
    event_matches: list[dict[str, object]]
    temporary_item_name: str | None
    temporary_item_added: bool
    will_adjustment: BattleWillSideAdjustment



@dataclass
class AreaAttackFinishReport:
    """Effects and stop point of GameStage.finishAreaAttack."""

    active_unit_name: str | None
    active_pilot_name: str | None
    processed_targets: list[AreaAttackTargetReport]
    total_experience_before_pilot: int
    experience_application: PilotExperienceApplication | None
    will_power_change_before_clear: int | None
    will_power_change_after_clear: int | None
    pp_used_indices: tuple[int, ...]
    stopped_for_game_over: bool
    queue_cleared: bool
    completed: bool
    unsupported_reason: str | None = None

    @property
    def experience_gain_after_pp6(self) -> int | None:
        if self.experience_application is None:
            return None
        return self.experience_application.gain_after_pp6

@dataclass(frozen=True)
class PrimaryBattleAttackReport:
    attacker_unit: str
    opponent_unit: str
    weapon_index: int
    hit_die_roll: int
    critical_die_roll: int | None
    result: AttackResult
    resources: WeaponResourceUse


@dataclass(frozen=True)
class CounterBattleAttackReport:
    attacker_unit: str
    opponent_unit: str
    weapon_index: int
    hit_die_roll: int
    critical_die_roll: int | None
    result: AttackResult
    resources: WeaponResourceUse

@dataclass(frozen=True)
class BattleShowSceneReport:
    """Headless Battle.showBattleScene producer and resource sequence."""

    attacker_unit: str
    opponent_unit: str
    player_pilot_save_requested: bool
    primary_attack: PrimaryBattleAttackReport
    counter_attack: CounterBattleAttackReport | None
    counter_skipped_reason: str | None
    animation_requested: bool
    awaiting_battle_scene_finish: bool



@dataclass(frozen=True)
class FinishTurnCombatExecutionReport:
    """Headless execution of GameStage.finishTurn's normal/area battle branch."""

    branch: FinishTurnCombatBranchReport
    battle_finish: BattleFinishReport | None = None
    area_attack_finish: AreaAttackFinishReport | None = None
    resource_costs_verified: bool = False
    unsupported_reason: str | None = None


@dataclass
class BattleSceneFinishReport:
    """Result application and GameStage signal from Battle.battleSceneFinished."""

    results: BattleSceneResultsApplication
    is_event_battle: bool
    did_attack_before: bool | None
    did_attack_after: bool | None
    turn_finished_condition_signaled: bool

@dataclass
class EventAttackFinishReport:
    """Headless completion of GameStage.finishEventAttack after user touch."""

    attacker_unit: str
    opponent_unit: str
    destroyed: bool
    kill_event: KillEventReport | None
    game_over_after: bool
    battle_cleared: bool
    completed: bool

@dataclass(frozen=True)
class EventAttackRolls:
    """Injected deterministic DLRollDice(100) values for one scripted #attack."""

    hit_die_roll: int
    critical_die_roll: int | None = None
    force_destroy_die_roll: int | None = None


@dataclass(frozen=True)
class EventAreaAttackTargetCommandReport:
    """One result/effect/HP application inside a scripted generic area attack."""

    target_unit_name: str
    attack_result: AttackResult
    damage_override: EventAttackDamageReport
    target_application: GenericEventAreaTargetReport


@dataclass(frozen=True)
class EventAreaAttackCommandReport:
    """Composed scripted generic event-area attack, without a Battle scene."""

    attacker_unit: str
    opponent_unit: str
    weapon_index: int
    area_weapon_id: int
    area_class_name: str
    area_reach: int
    target_selection: EventAreaTargetSelection
    target_reports: tuple[EventAreaAttackTargetCommandReport, ...]
    resources: WeaponResourceUse
    battle_created: bool
    waiting_for_user_touch: bool


@dataclass(frozen=True)
class NonPlayerTurnRepairBranchReport:
    """Verified early-repair branch reached from GameStage.runNonPlayerTurn."""

    pp_report: NonPlayerTurnPPReport
    active_unit_name: str
    can_repair: bool
    repair_execution: AIRepairExecution | None
    turn_finished_condition_signaled: bool
    callback_returned_early: bool
    ai_policy_continues: bool


@dataclass(frozen=True)
class NonPlayerTurnAreaAttackBranchReport:
    """Verified area-weapon branch reached after the first repair attempt."""

    repair_branch: NonPlayerTurnRepairBranchReport
    active_unit_name: str
    pathfinding_preparation_requested: bool
    move_pattern: int
    attack_preference: int | None
    area_weapon_index: int
    area_weapon_id: int
    weapon_available: bool
    aim_selection: NativeAIAreaAimSelection | None
    area_attack: NonPlayerAIAreaAttackExecutionReport | None
    callback_returned_early: bool
    ai_policy_continues: bool


@dataclass(frozen=True)
class NonPlayerTurnPostPPActionReport:
    """Headless representation of the branch immediately after defensive PP."""

    active_unit_name: str
    action: str
    opponent_unit_name: str | None
    selected_position: Position | None
    selected_own_weapon_index: int
    selected_opponent_weapon_index: int
    movement_waypoints: tuple[Position, ...]
    logical_movement_applied: bool
    ai_use_full_force_requested: bool
    ai_use_full_force_report: NativeAIFullForceReport | None
    ai_use_psychics_requested: bool
    ai_use_veto_report: NativeAIVetoReport | None
    attack_panel_requested: bool
    move_as_move_pattern_requested: bool
    movement_pattern_selection: NativeAIMovePatternSelection | None
    movement_pattern_route: NativeAIMovePatternRoute | None
    move_pattern_attack_panel_argument: int | None
    maybe_do_battle_requested: bool
    provoking_background_requested: bool
    wait_argument_u32: int | None
    turn_finished_condition_signaled: bool
    ai_use_aim_report: NativeAIAimReport | None = None
    ai_use_strengthen_report: NativeAIStrengthenReport | None = None
    ai_use_elude_fortify_report: NativeAIEludeFortifyReport | None = None
    ai_use_elude_fortify_expectation: AttackExpectation | None = None


@dataclass(frozen=True)
class NonPlayerTurnAreaAndDefensivePPReport:
    """Headless composition of the area branch, PP policy and post-PP action."""

    area_branch: NonPlayerTurnAreaAttackBranchReport
    defensive_pp: NativeDefensivePPActionsReport | None
    post_pp_action: NonPlayerTurnPostPPActionReport | None = None

    @property
    def callback_returned_early(self) -> bool:
        return self.area_branch.callback_returned_early

    @property
    def ai_policy_continues(self) -> bool:
        return (
            self.area_branch.ai_policy_continues
            and self.defensive_pp is not None
        )


@dataclass(frozen=True)
class EventAttackCommandReport:
    """Composed ordinary Tianerx Optimus scripted event-attack setup."""

    attacker_unit: str
    opponent_unit: str
    weapon_index: int
    damage_argument: int
    movement: EventAttackMovementExecution
    attack_result: AttackResult
    damage_override: EventAttackDamageReport
    resources: WeaponResourceUse
    battle_created: bool
    waiting_for_user_touch: bool


class HeadlessScenarioRuntime:
    """Executes the confirmed stage-setup subset without rendering/audio.

    Entity records created from names alone are explicitly marked as
    placeholders because the supplied archive has no separate unit/pilot data
    tables. This runner does not infer their combat stats or AI behavior.
    """

    SUPPORTED = {
        "join", "mount", "set", "earn", "upgrade", "enhance", "optimus", "appear", "ignite", "when", "save", "delete", "endchat", "attack",
        "if", "elseif", "else", "endif", "move", "place", "outburst", "dismount", "resurrect", "board", "retreat", "depart", "bluewing", "movebluewing",
    }

    def __init__(
        self,
        state: RuntimeState | None = None,
        *,
        allow_placeholders: bool = True,
        map_directory: Path | None = None,
    ):
        self.state = state or RuntimeState()
        self.allow_placeholders = allow_placeholders
        self.map_directory = Path(map_directory) if map_directory is not None else None
        self._active_scenario_document: ScenarioDocument | None = None

    def _unit(self, name: str, *, newly_created: list[bool] | None = None) -> UnitState:
        existed = name in self.state.units
        definition_name = (
            self.state.units[name].unit_info_name or name
            if existed else name
        )
        has_native_definition = (
            find_unit_info_for_instance_name(definition_name) is not None
        )
        if not existed and not self.allow_placeholders and not has_native_definition:
            raise ValueError(f"unit {name!r} has no loaded or native definition")
        unit = self.state.unit(name)
        if not existed:
            unit.is_placeholder = not has_native_definition
            _append_unique(self.state.stage.off_stage_units, name)
            if newly_created is not None:
                newly_created.append(True)
        elif newly_created is not None:
            newly_created.append(False)

        # Unit.initWithName: resolves exact modelName first, then the native
        # modelName + "-" instance prefix (e.g. Scout-1). Do this when the
        # instance is first materialized, not only later during mount/getters.
        definition_name = unit.unit_info_name or unit.name
        if has_native_definition:
            resolve_unit_info(unit)
        # GameStage.createOffStageUnit: assigns the current Map to each new
        # Unit before it enters offStageUnits. Keep that map reference separate
        # from Map.unitList membership, which is added later by #appear.
        if unit.map_name is None and self.state.stage.map_data_filename is not None:
            unit.map_name = self.state.stage.map_data_filename
        return unit

    def _pilot(self, name: str) -> PilotState:
        existed = name in self.state.pilots
        native_info = find_pilot_info(name)
        if not existed and not self.allow_placeholders and native_info is None:
            raise ValueError(f"pilot {name!r} has no loaded or native definition")
        pilot = self.state.pilot(name)
        if not existed:
            pilot.is_placeholder = native_info is None
        if pilot.template_name is None:
            pilot.template_name = name
        if pilot.pilot_id is None and find_pilot_info(pilot.template_name) is not None:
            resolve_pilot_info(pilot)
        return pilot

    def _apply_join(self, pilot_name: str) -> str:
        pilot = self._pilot(pilot_name)
        # GameStage.pilotJoin: sets faction=0 and playerControlled=YES.
        pilot.faction = 0
        pilot.player_controlled = True
        _append_unique(self.state.stage.ally_pilots, pilot_name)
        _remove(self.state.stage.departed_pilots, pilot_name)
        # The original method also moves an already-mounted unit into allyUnits.
        if pilot.unit_name:
            _append_unique(self.state.stage.ally_units, pilot.unit_name)
            _remove(self.state.stage.departed_units, pilot.unit_name)
        self.state.scene_events.append({"type": "pilot_join", "pilot": pilot_name})
        return "faction=0, playerControlled=true; ally/departed roster updated"

    def _pilot_for_mount(self, template_name: str) -> PilotState:
        # GameStage.createPilot: allocates and initWithName: when mountCommand
        # receives a template-style pilot noun. Preserve duplicate instances
        # when the same template is mounted on multiple units (e.g. Scout-1..4).
        # A pilot already joined as a normal named actor (Luke in Stage01) is
        # reused rather than cloned.
        if template_name in self.state.stage.ally_pilots and template_name in self.state.pilots:
            return self.state.pilots[template_name]
        existing = [
            pilot for pilot in self.state.pilots.values()
            if (pilot.template_name or pilot.name) == template_name
        ]
        if not existing:
            return self._pilot(template_name)
        suffix = 2
        key = f"{template_name}#{suffix}"
        while key in self.state.pilots:
            suffix += 1
            key = f"{template_name}#{suffix}"
        native_info = find_pilot_info(template_name)
        if not self.allow_placeholders and native_info is None:
            raise ValueError(f"pilot template {template_name!r} has no loaded or native definition")
        pilot = PilotState(
            name=key, template_name=template_name,
            is_placeholder=native_info is None,
        )
        self.state.pilots[key] = pilot
        if find_pilot_info(template_name) is not None:
            resolve_pilot_info(pilot)
        return pilot

    def _apply_mount(self, unit_name: str, pilot_name: str) -> str:
        unit = self._unit(unit_name)
        pilot = self._pilot_for_mount(pilot_name)

        # Pilot.mountOnUnit: detaches an existing pairing before assigning the
        # reciprocal Pilot.unit / Unit.pilot references.
        old_unit_name = pilot.unit_name
        if old_unit_name and old_unit_name != unit_name:
            old_unit = self.state.units.get(old_unit_name)
            if old_unit is not None and old_unit.pilot_name == pilot.name:
                old_unit.pilot_name = None
        old_pilot_name = unit.pilot_name
        if old_pilot_name and old_pilot_name != pilot.name:
            # Compare against the actual allocated Pilot instance key. The
            # scenario noun may be a repeated template name (e.g. "Scout"),
            # while _pilot_for_mount may have allocated "Scout#3".
            old_pilot = self.state.pilots.get(old_pilot_name)
            if old_pilot is not None and old_pilot.unit_name == unit_name:
                old_pilot.unit_name = None
        pilot.unit_name = unit_name
        unit.pilot_name = pilot.name

        # Exact native UnitInfo definitions are available for the original
        # model names. Custom scenario aliases remain explicit via unit_info_name.
        if find_unit_info_for_instance_name(unit.unit_info_name or unit.name) is not None:
            resolve_unit_info(unit)

        # GameStage.mountPilot:onUnit: calls Unit.reset, fillHP, fillEnergy.
        # The full reset internals are not reproduced here; its invocation is
        # recorded. HP/energy are filled only when source stats are available.
        unit.reset_invocations += 1
        hp_refilled = False
        energy_refilled = False
        try:
            unit.current_hp = calculate_max_hp(self.state, unit.name)
            hp_refilled = True
        except ValueError:
            pass
        try:
            unit.current_energy = calculate_max_energy(self.state, unit.name)
            energy_refilled = True
        except ValueError:
            pass

        # The native method updates these sets only for a pilot already in the
        # ally roster: add unit to allyUnits and remove it from departedUnits.
        if pilot_name in self.state.stage.ally_pilots:
            _append_unique(self.state.stage.ally_units, unit_name)
            _remove(self.state.stage.departed_units, unit_name)
        self.state.scene_events.append({
            "type": "mount", "unit": unit_name, "pilot": pilot.name,
            "pilot_template": pilot_name,
            "unit_reset_invoked": True,
            "hp_refilled": hp_refilled,
            "energy_refilled": energy_refilled,
        })
        return "reciprocal pilot/unit link set; Unit.reset/fillHP/fillEnergy invoked"

    def _apply_unit_optimus(self, unit_name: str) -> str:
        """Mirror Unit.optimusUnit using its separate native UnitInfo/weapon table."""
        unit = self._unit(unit_name)
        current_info = find_unit_info_for_instance_name(unit.unit_info_name or unit.name)
        if current_info is None:
            raise ValueError(f"#optimus requires a native UnitInfo model for {unit.name!r}")
        current_info = resolve_unit_info(unit)

        # The ARMv7 method checks Unit.unitInfo.unitId <= 1. This is separate
        # from powerUp: Tianerx may first have passed through #upgrade/#enhance.
        if current_info.unit_id > 1:
            return (
                f"native optimus declined: UnitInfo.unitId {current_info.unit_id} "
                "must be 0 or 1"
            )

        previous_model = current_info.model_name
        unit.unit_info_name = OPTIMUS_UNIT_INFO.model_name
        resolve_unit_info(unit, refresh_base_stats=True)
        unit.power_up = 3
        unit.weapon_info_set = "tianerx_optimus"
        unit.num_weapons = len(OPTIMUS_TIANERX_WEAPONS)
        # Native Unit.optimusUnit copies WeaponInfo +0x24 to ammo[i].
        # Preserve these as the active six-weapon prefix; the seventh inline
        # ammo slot is not touched by the native loop and is not guessed here.
        unit.ammo = tuple(weapon.ammo_capacity for weapon in OPTIMUS_TIANERX_WEAPONS)

        self.state.scene_events.append({
            "type": "unit_optimus_applied",
            "unit": unit.name,
            "from_model": previous_model,
            "to_model": OPTIMUS_UNIT_INFO.model_name,
            "from_unit_id": current_info.unit_id,
            "to_unit_id": OPTIMUS_UNIT_INFO.unit_id,
            "power_up": 3,
            "num_weapons": unit.num_weapons,
            "weapon_info_set": unit.weapon_info_set,
            "ammo": list(unit.ammo),
        })
        return (
            f"UnitInfo advanced to {OPTIMUS_UNIT_INFO.model_name!r}; "
            f"powerUp=3; native {unit.num_weapons}-weapon table assigned"
        )

    def _apply_unit_transformation(self, command: str, unit_name: str) -> str:
        """Mirror the verified Unit.upgradeUnit: path used by #upgrade/#enhance."""
        unit = self._unit(unit_name)
        current_info = find_unit_info_for_instance_name(unit.unit_info_name or unit.name)
        if current_info is None:
            raise ValueError(f"#{command} requires a native UnitInfo model for {unit.name!r}")
        current_info = resolve_unit_info(unit)
        upgrade_type = 1 if command == "enhance" else 2

        if unit.power_up != 0:
            return f"native {command} declined: powerUp must be 0 (got {unit.power_up})"
        if current_info.unit_id not in {0, 2, 12}:
            return f"native {command} declined: UnitInfo.unitId {current_info.unit_id} is not eligible"
        if upgrade_type == 1 and current_info.unit_id != 0:
            return f"native enhance declined: UnitInfo.unitId {current_info.unit_id} is not eligible"

        next_index = current_info.index + 1
        if next_index >= len(UNIT_INFOS):
            return "native transformation declined: next UnitInfo record is absent"
        next_info = UNIT_INFOS[next_index]
        if next_info.unit_id != current_info.unit_id + 1:
            raise ValueError(
                f"UnitInfo table transition {current_info.model_name!r} -> "
                f"{next_info.model_name!r} violates the native adjacent-record rule"
            )

        previous_model = current_info.model_name
        unit.unit_info_name = next_info.model_name
        resolve_unit_info(unit, refresh_base_stats=True)
        unit.power_up = upgrade_type
        weapon_count_known = unit.num_weapons is not None
        if upgrade_type == 1 and weapon_count_known:
            unit.num_weapons -= 1

        self.state.scene_events.append({
            "type": "unit_model_transformed",
            "command": command,
            "unit": unit.name,
            "from_model": previous_model,
            "to_model": next_info.model_name,
            "from_unit_id": current_info.unit_id,
            "to_unit_id": next_info.unit_id,
            "power_up": upgrade_type,
            "weapon_count_known": weapon_count_known,
        })
        detail = (
            f"UnitInfo advanced {previous_model!r} -> {next_info.model_name!r}; "
            f"powerUp={upgrade_type}"
        )
        if upgrade_type == 1:
            detail += (
                f"; numWeapons={unit.num_weapons}"
                if weapon_count_known
                else "; native numWeapons decrement retained as unknown"
            )
        return detail

    def _apply_go_stage(self, directive: Directive) -> str:
        """Mirror ScriptInterpreter.goStageCommand -> GameStage.goStage:.

        Native ARMv7 GameStage.goStage: tests the exact string prefixes
        "Ending" and "end" before choosing endingName, isFinalStage, or
        nextScenarioName. This is a state transition request only; loading the
        next scenario / ending is performed later by the stage runner.
        """
        values = [
            token.value[1:-1] if token.kind == "STRING" else token.value
            for token in directive.tokens
            if token.kind in {"ATOM", "STRING"}
        ]
        if len(values) != 1 or not values[0]:
            raise ValueError("#gostage requires exactly one non-empty stage name")
        stage_name = values[0]
        stage = self.state.stage

        if stage_name.startswith("Ending"):
            stage.ending_name = stage_name
            transition_kind = "ending"
            detail = f"GameStage.endingName set to {stage_name!r}"
        elif stage_name.startswith("end"):
            stage.is_final_stage = True
            transition_kind = "final_stage"
            detail = "GameStage.isFinalStage set to YES"
        else:
            stage.next_scenario_name = stage_name
            transition_kind = "next_scenario"
            detail = f"GameStage.nextScenarioName set to {stage_name!r}"

        self.state.scene_events.append({
            "type": "stage_transition_requested",
            "method": "GameStage.goStage:",
            "stage_name": stage_name,
            "transition_kind": transition_kind,
            "next_scenario_name": stage.next_scenario_name,
            "ending_name": stage.ending_name,
            "is_final_stage": stage.is_final_stage,
            "scenario_loaded": False,
        })
        return detail + "; scenario loading remains the stage-runner responsibility"

    def _apply_add_visual(self, directive: Directive) -> str:
        """Record GameStage.addVisual: as an external presentation request."""
        asset = directive.payload.strip()
        if not asset:
            raise ValueError("#addvis requires a visual asset name")
        if len(directive.tokens) != 1 or directive.tokens[0].kind not in {"ATOM", "STRING"}:
            raise ValueError("#addvis currently supports one plain visual asset name")
        if directive.tokens[0].kind == "STRING":
            asset = directive.tokens[0].value[1:-1]
        self.state.scene_events.append({
            "type": "scene_visual_add_requested",
            "method": "GameStage.addVisual:",
            "asset": asset,
            "rendered": False,
        })
        return f"GameStage.addVisual: requested for {asset!r}; visual rendering is external"

    def _apply_remove_visual(self, directive: Directive) -> str:
        """Record GameStage.removeVisual as an external presentation request."""
        if directive.payload.strip():
            raise ValueError("#subvis takes no arguments")
        self.state.scene_events.append({
            "type": "scene_visual_remove_requested",
            "method": "GameStage.removeVisual",
            "rendered": False,
        })
        return "GameStage.removeVisual requested; visual rendering is external"

    def _apply_earn(self, directive: Directive) -> str:
        """Mirror ScriptInterpreter.earnCommand and GameStage.addItems:/addItem:.

        getItem() reads a sequence of $item(...) references until it encounters
        a non-item or unresolved item. addItem: keeps equipment IDs 15..29
        unique, while consumable items may stack.
        """
        refs = [token for token in directive.tokens if token.kind == "REFERENCE"]
        earned: list[tuple[str, int]] = []
        unresolved_name: str | None = None

        for token in refs:
            if token.name != "item" or not token.argument:
                unresolved_name = token.argument or token.value
                break
            item_id = find_item_id(token.argument)
            if item_id is None:
                # The native getItem loop terminates when itemWithName: returns
                # nil. In the supplied scenarios "Repair Unit" has no matching
                # embedded Item name, so it does not become an invented item.
                unresolved_name = token.argument
                break
            earned.append((token.argument, item_id))

        added: list[str] = []
        added_item_ids: list[int] = []
        duplicate_equipment: list[str] = []
        for item_name, item_id in earned:
            is_equipment = is_equipment_item(item_id)
            if is_equipment and item_name in self.state.stage.item_bag:
                duplicate_equipment.append(item_name)
                continue
            self.state.stage.item_bag.append(item_name)
            added.append(item_name)
            added_item_ids.append(item_id)

        if earned:
            self.state.scene_events.append({
                "type": "items_earned",
                "items": list(added),
                "item_ids": list(added_item_ids),
                "duplicate_equipment_ignored": list(duplicate_equipment),
                "unresolved_terminator": unresolved_name,
            })

        detail = f"{len(added)} item(s) added to GameStage.itemBag"
        if duplicate_equipment:
            detail += f"; {len(duplicate_equipment)} duplicate equipment item(s) ignored"
        if unresolved_name is not None:
            detail += f"; native item lookup stopped at {unresolved_name!r}"
        detail += "; item-acquisition popup is not rendered"
        return detail

    def _apply_set(self, directive: Directive, section: str, source: str) -> str:
        semantic = semantic_command(source, section, directive)
        operation = semantic.set_operation
        if operation is None:
            raise ValueError("#set target is not a supported $unit(...) or mounted $pilot(...)")

        target = operation.target
        if target.kind == "unit":
            unit = self._unit(target.value)
        else:
            pilot = self._pilot(target.value)
            if not pilot.unit_name:
                raise ValueError(f"pilot {pilot.name!r} has no mounted unit for #set")
            unit = self._unit(pilot.unit_name)

        applied: list[str] = []
        applied_attributes: list[str] = []
        unsupported_attributes: list[str] = []
        if operation.position is not None:
            unit.cell_position = Position(operation.position.x, operation.position.y)
            applied.append("cellPosition")
        for attribute in operation.attributes:
            # Preserve the literal script assignment for diagnostics and
            # replays, while applying only attributes whose native behavior
            # has been recovered from Unit.setAttribute:value:withInterpreter:.
            unit.script_attributes[attribute.name] = attribute.raw_value
            if apply_unit_attribute(
                self.state, unit, attribute.name, attribute.raw_value
            ):
                applied_attributes.append(attribute.name)
            else:
                unsupported_attributes.append(attribute.name)
        if applied_attributes:
            applied.append(f"{len(applied_attributes)} native attribute(s) applied")
        if unsupported_attributes:
            applied.append(
                f"{len(unsupported_attributes)} unsupported attribute(s) retained raw"
            )
        for item_name in operation.items:
            # Unit.storeItem: retains the scenario's stored-item reference.
            # Resolve the native ItemInfo identity where the embedded table
            # contains this name, but do not conflate it with equippedItem.
            unit.stored_item = item_name
            unit.stored_item_id = find_item_id(item_name)
            unit.script_item_refs.append(item_name)
        if operation.items:
            applied.append(f"{len(operation.items)} item reference(s) stored")
        self.state.scene_events.append({
            "type": "set", "unit": unit.name,
            "position_applied": operation.position is not None,
            "raw_attributes": {a.name: a.raw_value for a in operation.attributes},
            "applied_attributes": applied_attributes,
            "unsupported_attributes": unsupported_attributes,
            "items_stored": list(operation.items),
        })
        return "; ".join(applied) if applied else "empty #set"

    def _apply_appear(self, unit_name: str) -> str:
        unit = self._unit(unit_name)
        if unit_name in self.state.stage.live_units:
            raise ValueError(f"unit {unit_name!r} is already in GameStage.liveUnits")
        _append_unique(self.state.stage.live_units, unit_name)
        _remove(self.state.stage.off_stage_units, unit_name)
        # Native Map.appearUnit: calls Map.addUnit:, which adds to Map.unitList
        # and sets Unit.map. Keep that collection distinct from liveUnits.
        _append_unique(self.state.stage.map_units, unit_name)
        unit.visible = True
        unit.appear_invocations += 1
        if unit.pilot_name:
            pilot = self.state.pilots.get(unit.pilot_name)
            if pilot is not None:
                # Pilot.allPPUsed clears ppLevel[0] and ppFlag[1..14].
                pilot.all_pp_used = True
                if pilot.pp_levels is not None:
                    levels = list(pilot.pp_levels)
                    if levels:
                        levels[0] = 0
                    pilot.pp_levels = tuple(levels)
                if pilot.pp_flags is not None:
                    flags = list(pilot.pp_flags)
                    for index in range(1, len(flags)):
                        flags[index] = 0
                    pilot.pp_flags = tuple(flags)
        self.state.scene_events.append({
            "type": "map_appear_requested", "unit": unit_name,
            "map_add_unit_called": True,
            "pilot_all_pp_used": bool(unit.pilot_name),
        })
        return "added to liveUnits and Map.unitList, removed from offStageUnits, Map.appearUnit requested"

    def _apply_disappear(self, unit_name: str) -> str:
        unit = self._unit(unit_name)
        if unit_name not in self.state.stage.live_units:
            self.state.scene_events.append({
                "type": "unit_disappear_ignored",
                "unit": unit_name,
                "reason": "not in GameStage.liveUnits",
            })
            return "unit is not live; native GameStage.unitDisappear: skips Map removal"
        # Map.disappearUnit: invokes Unit.disappear, then Map.removeUnit:;
        # GameStage.unitDisappear: removes the Unit from liveUnits and adds it
        # back to offStageUnits. Animation timing is not simulated.
        _remove(self.state.stage.map_units, unit_name)
        _remove(self.state.stage.live_units, unit_name)
        _append_unique(self.state.stage.off_stage_units, unit_name)
        unit.visible = False
        self.state.scene_events.append({
            "type": "map_disappear_requested",
            "unit": unit_name,
            "map_remove_unit_called": True,
            "visual_animation_simulated": False,
        })
        return "removed from Map.unitList and liveUnits, added to offStageUnits; Unit.disappear animation not rendered"


    def _load_current_map_grid(self):
        """Load the stage's original .fd field grid when map data is supplied."""
        map_name = self.state.stage.map_data_filename
        if not map_name:
            raise ValueError("#move requires a resolved #mapfield value in the scenario header")
        if self.map_directory is None:
            raise ValueError(
                f"#move requires the original .fd map for {map_name!r}; "
                "pass map_directory to HeadlessScenarioRuntime"
            )
        relative = Path(map_name)
        filename = relative if relative.suffix.lower() == ".fd" else relative.with_suffix(".fd")
        map_path = self.map_directory / filename
        if not map_path.is_file():
            raise FileNotFoundError(
                f"#move map file {map_path} for header mapfield {map_name!r} does not exist"
            )
        try:
            source = map_path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            raise ValueError(f"cannot read native map {map_path}: {exc}") from exc
        return parse_field_type_grid(source, str(map_path))

    def _apply_place(self, directive: Directive) -> str:
        """Mirror GameStage.unit:placeNearUnit: without invoking movement AI."""
        refs = [token for token in directive.tokens if token.kind == "REFERENCE"]
        if (
            len(refs) != 2
            or refs[0].name != "unit"
            or refs[1].name != "unit"
            or not refs[0].argument
            or not refs[1].argument
        ):
            raise ValueError("#place requires $unit(actor) followed by $unit(target)")

        actor_name = refs[0].argument
        target_name = refs[1].argument
        actor = self.state.units.get(actor_name)
        target = self.state.units.get(target_name)
        if actor is None:
            raise ValueError(f"#place actor Unit {actor_name!r} is not loaded")
        if target is None:
            raise ValueError(f"#place target Unit {target_name!r} is not loaded")
        if actor.map_name is None:
            raise ValueError(
                f"#place actor Unit {actor_name!r} has no resolved Map reference"
            )
        if actor.map_name != self.state.stage.map_data_filename:
            raise ValueError(
                f"#place actor Unit {actor_name!r} belongs to map {actor.map_name!r}, "
                f"not the active stage map {self.state.stage.map_data_filename!r}"
            )
        if target.cell_position is None:
            raise ValueError(
                f"#place target Unit {target_name!r} has no resolved cellPosition"
            )

        grid = self._load_current_map_grid()
        positions: list[Position] = []
        # Map.emptyCellNearCell: consults Map.unitList occupancy only. The actor
        # itself need not be present there: this method does not call
        # Map.includesUnit: or require the actor to be visible/live.
        for map_unit_name in self.state.stage.map_units:
            map_unit = self.state.units.get(map_unit_name)
            if map_unit is None:
                raise ValueError(f"Map.unitList entry {map_unit_name!r} has no UnitState")
            if map_unit.cell_position is None:
                raise ValueError(
                    f"Map.unitList unit {map_unit_name!r} has no cellPosition"
                )
            positions.append(map_unit.cell_position)

        unit_placed = build_unit_placement_grid(grid.width, grid.height, positions)
        destination = empty_cell_near_cell(
            unit_placed, grid.width, grid.height, target.cell_position
        )
        start = actor.cell_position
        # GameStage.unit:placeNearUnit: calls Unit.setCellPosition: directly.
        # This is not unit:moveToCell: / moveToUnit:, so there is no mobility
        # path, didMove flag, moved callback, animation, or move sound here.
        actor.cell_position = destination
        self.state.scene_events.append({
            "type": "unit_place_processed",
            "method": "GameStage.unit:placeNearUnit:",
            "unit": actor_name,
            "near_unit": target_name,
            "start": None if start is None else {"x": start.x, "y": start.y},
            "target_cell": {
                "x": target.cell_position.x,
                "y": target.cell_position.y,
            },
            "resolved_empty_cell": {"x": destination.x, "y": destination.y},
            "actor_in_map_unit_list": actor_name in self.state.stage.map_units,
            "movement_path_simulated": False,
        })
        return (
            f"native #place positioned {actor_name!r} at the first empty cell "
            f"({destination.x}, {destination.y}) near {target_name!r}; "
            "no movement path or animation is involved"
        )

    def _apply_move(self, directive: Directive) -> str:
        """Execute the verified logical portion of ScriptInterpreter.moveCommand."""
        refs = [token for token in directive.tokens if token.kind == "REFERENCE"]
        if (
            len(refs) != 2
            or refs[0].name != "unit"
            or refs[1].name not in {"pos", "unit"}
            or not refs[0].argument
            or not refs[1].argument
        ):
            raise ValueError("#move requires $unit(actor) followed by $pos(x y) or $unit(target)")

        actor_name = refs[0].argument
        actor = self.state.units.get(actor_name)
        if actor is None:
            raise ValueError(f"#move actor {actor_name!r} is not a loaded normal Unit")

        if refs[1].name == "pos":
            coordinates = refs[1].argument.split()
            if len(coordinates) != 2:
                raise ValueError(f"#move $pos(...) requires two integer coordinates, got {refs[1].argument!r}")
            try:
                requested_cell = Position(int(coordinates[0], 10), int(coordinates[1], 10))
            except ValueError as exc:
                raise ValueError(f"#move $pos(...) contains an invalid coordinate: {refs[1].argument!r}") from exc
            destination_kind = "position"
            destination_name = None
        else:
            destination_name = refs[1].argument
            target_unit = self.state.units.get(destination_name)
            if target_unit is None:
                raise ValueError(f"#move target Unit {destination_name!r} is not loaded")
            if target_unit.cell_position is None:
                raise ValueError(f"#move target Unit {destination_name!r} has no resolved cellPosition")
            requested_cell = target_unit.cell_position
            destination_kind = "unit"

        # GameStage.unit:moveToCell: / unit:moveToUnit: both gate on
        # Map.includesUnit:, which checks Map.unitList rather than liveUnits.
        if actor_name not in self.state.stage.map_units:
            self.state.scene_events.append({
                "type": "unit_move_ignored",
                "unit": actor_name,
                "destination_kind": destination_kind,
                "destination_unit": destination_name,
                "requested_cell": {"x": requested_cell.x, "y": requested_cell.y},
                "reason": "actor is not in native Map.unitList",
                "native_map_membership_gate": True,
            })
            return "native Map.includesUnit: gate declined movement; actor is not in Map.unitList"

        grid = self._load_current_map_grid()
        positions: list[Position] = []
        for map_unit_name in self.state.stage.map_units:
            map_unit = self.state.units.get(map_unit_name)
            if map_unit is None:
                raise ValueError(f"Map.unitList entry {map_unit_name!r} has no UnitState")
            if map_unit.cell_position is None:
                raise ValueError(f"Map.unitList unit {map_unit_name!r} has no cellPosition")
            positions.append(map_unit.cell_position)

        unit_placed = build_unit_placement_grid(grid.width, grid.height, positions)
        # Map.moveUnit:toEmptyCellNearCell: asks the map for the nearest empty
        # cell using the native radius-1..99 Manhattan-ring scan. In a unit
        # destination move, the target Unit's current position is the origin
        # of that same search.
        actual_destination = empty_cell_near_cell(
            unit_placed, grid.width, grid.height, requested_cell
        )
        mobility_map = self.calculate_unit_mobility_map(
            actor_name, grid.field_types, grid.width, grid.height
        )
        start_cell = actor.cell_position
        waypoints = self.apply_mobility_map_path(
            actor_name, mobility_map, actual_destination
        )
        completed = actor.cell_position == actual_destination
        self.state.scene_events.append({
            "type": "unit_move_processed",
            "method": "GameStage.unit:moveToCell:" if destination_kind == "position"
                     else "GameStage.unit:moveToUnit:",
            "unit": actor_name,
            "destination_kind": destination_kind,
            "destination_unit": destination_name,
            "start": None if start_cell is None else {"x": start_cell.x, "y": start_cell.y},
            "requested_cell": {"x": requested_cell.x, "y": requested_cell.y},
            "resolved_empty_cell": {"x": actual_destination.x, "y": actual_destination.y},
            "waypoints": [{"x": point.x, "y": point.y} for point in waypoints],
            "movement_applied": completed,
            "visual_animation_simulated": False,
            "move_sound_simulated": False,
        })
        if completed:
            return (
                f"native {destination_kind} movement resolved to empty cell "
                f"({actual_destination.x}, {actual_destination.y}) via {len(waypoints)} waypoint(s); "
                "logical Unit positions updated, animation/sound omitted"
            )
        return (
            f"native destination resolved to ({actual_destination.x}, {actual_destination.y}) "
            "but it is outside the Unit's reachable mobility map; no position change applied"
        )

    def _apply_board(self, unit_name: str, pilot_name: str) -> str:
        """Mirror ScriptInterpreter.boardCommand -> GameStage.boardPassenger:onUnit:."""
        unit = self.state.units.get(unit_name)
        if unit is None:
            raise ValueError(f"#board host Unit {unit_name!r} is not loaded")
        pilot = self._pilot(pilot_name)

        # GameStage.boardPassenger:onUnit: calls Pilot.board: with the Pilot
        # first and host Unit second. Pilot.board: detaches the passenger from
        # a previous Unit, ejects any existing passenger from this host, sets
        # Unit.passenger, and updates Pilot.unit.
        old_unit_name = pilot.unit_name
        if old_unit_name != unit_name:
            self._apply_dismount(pilot_name)

        previous_passenger = unit.passenger_name
        if previous_passenger and previous_passenger != pilot_name:
            self._apply_dismount(previous_passenger)

        unit.passenger_name = pilot_name
        pilot.unit_name = unit_name

        # The GameStage method adds the passenger to allyPilots only when the
        # host Unit's primary Pilot is already in that ally roster.
        host_pilot_name = unit.pilot_name
        host_pilot = self.state.pilots.get(host_pilot_name) if host_pilot_name else None
        joined_as_ally = bool(host_pilot_name and host_pilot_name in self.state.stage.ally_pilots)
        if joined_as_ally:
            _append_unique(self.state.stage.ally_pilots, pilot_name)

        self.state.scene_events.append({
            "type": "pilot_boarded",
            "pilot": pilot_name,
            "unit": unit_name,
            "previous_unit": old_unit_name,
            "replaced_passenger": previous_passenger,
            "host_pilot": host_pilot_name,
            "passenger_joined_ally_roster": joined_as_ally,
        })
        return (
            f"Pilot passenger link set on {unit_name!r}"
            + ("; passenger added to allyPilots because host pilot is an ally" if joined_as_ally else "")
        )

    def _apply_dismount(self, pilot_name: str) -> str:
        """Mirror GameStage.dismountPilot: -> Pilot.dismount reciprocal links."""
        pilot = self.state.pilots.get(pilot_name)
        if pilot is None:
            self.state.scene_events.append({
                "type": "pilot_dismount_ignored",
                "pilot": pilot_name,
                "reason": "normal Pilot reference did not resolve",
            })
            return "normal Pilot lookup returned nil; no state changed"

        unit_name = pilot.unit_name
        unit = self.state.units.get(unit_name) if unit_name else None
        detached_from = None
        if unit is not None:
            # Pilot.dismount first checks Unit.pilot == self; if that does not
            # match, it checks Unit.passenger == self. It then always clears
            # Pilot.unit, even if neither reciprocal Unit link matches.
            if unit.pilot_name == pilot_name:
                unit.pilot_name = None
                detached_from = "pilot"
            elif unit.passenger_name == pilot_name:
                unit.passenger_name = None
                detached_from = "passenger"
        pilot.unit_name = None
        self.state.scene_events.append({
            "type": "pilot_dismounted",
            "pilot": pilot_name,
            "unit": unit_name,
            "detached_from": detached_from,
            "native_dismount_called": unit is not None,
        })
        return (
            f"Pilot.unit cleared"
            + (f"; Unit.{detached_from} reciprocal link cleared" if detached_from else "")
        )

    def _apply_depart(self, pilot_name: str) -> str:
        """Mirror ScriptInterpreter.departCommand -> GameStage.pilotDepart:."""
        pilot = self.state.pilots.get(pilot_name)
        if pilot is None:
            self.state.scene_events.append({
                "type": "pilot_depart_ignored",
                "pilot": pilot_name,
                "reason": "normal Pilot reference did not resolve",
            })
            return "normal Pilot lookup returned nil; no state changed"

        if pilot_name not in self.state.stage.ally_pilots:
            self.state.scene_events.append({
                "type": "pilot_depart_ignored",
                "pilot": pilot_name,
                "reason": "pilot is not in allyPilots",
            })
            return "pilot is not in allyPilots; native GameStage.pilotDepart: skipped"

        unit_name = pilot.unit_name
        unit = self.state.units.get(unit_name) if unit_name else None
        if unit_name is not None and unit is None:
            raise ValueError(
                f"pilot {pilot_name!r} references unloaded Unit {unit_name!r}; "
                "cannot reproduce native Unit.equipItem:nil side effects"
            )

        # The native stage moves the Pilot between roster sets first. If it has
        # a Unit, it calls Unit.equipItem:nil, adds the Unit to departedUnits,
        # and removes it from ally/live/destroyed/off-stage collections.
        # It does NOT call Pilot.dismount or Map.removeUnit:.
        if unit is not None:
            unequip_item(self.state, unit.name)

        _remove(self.state.stage.ally_pilots, pilot_name)
        _append_unique(self.state.stage.departed_pilots, pilot_name)

        if unit is not None:
            _append_unique(self.state.stage.departed_units, unit.name)
            _remove(self.state.stage.ally_units, unit.name)
            _remove(self.state.stage.live_units, unit.name)
            _remove(self.state.stage.destroyed_units, unit.name)
            _remove(self.state.stage.off_stage_units, unit.name)

        self.state.scene_events.append({
            "type": "pilot_departed",
            "pilot": pilot_name,
            "unit": unit_name,
            "pilot_moved_to_departed_roster": True,
            "unit_moved_to_departed_roster": unit is not None,
            "equipment_cleared": unit is not None,
            "map_unit_list_changed": False,
            "pilot_unit_link_cleared": False,
        })
        return (
            f"Pilot moved from allyPilots to departedPilots"
            + (
                f"; Unit {unit.name!r} moved to departedUnits and unequipped"
                if unit is not None else "; Pilot has no mounted Unit"
            )
            + "; Map.unitList and reciprocal Pilot/Unit links preserved"
        )

    def _apply_retreat(self) -> str:
        """Mirror GameStage.retreatAllEnemies: at logical collection/map state."""
        live_snapshot = list(self.state.stage.live_units)
        enemies: list[UnitState] = []

        # Native code first builds a complete enemy array before mutating any
        # stage collections. Preserve that order and fail closed on unknown
        # Unit/Pilot faction data rather than partially retreating the roster.
        for unit_name in live_snapshot:
            unit = self.state.units.get(unit_name)
            if unit is None:
                raise ValueError(
                    f"#retreat liveUnits entry {unit_name!r} has no UnitState"
                )
            try:
                if _unit_is_enemy(self.state, unit):
                    enemies.append(unit)
            except UnsupportedEventMatch as exc:
                raise ValueError(f"#retreat cannot classify live Unit {unit_name!r}: {exc}") from exc

        enemy_names = [unit.name for unit in enemies]
        # GameStage removes the entire selected array from liveUnits, then
        # unions the same objects into offStageUnits before asking Map to
        # disappear each one on the main thread.
        for unit in enemies:
            _remove(self.state.stage.live_units, unit.name)
            _append_unique(self.state.stage.off_stage_units, unit.name)

        map_requests = 0
        for unit in enemies:
            was_on_map = unit.name in self.state.stage.map_units
            if was_on_map:
                _remove(self.state.stage.map_units, unit.name)
                unit.visible = False
                map_requests += 1
            self.state.scene_events.append({
                "type": "unit_retreat_disappear_requested",
                "unit": unit.name,
                "map_disappear_unit_called": True,
                "was_in_map_unit_list": was_on_map,
                "visual_animation_simulated": False,
            })

        self.state.scene_events.append({
            "type": "enemies_retreated",
            "units": enemy_names,
            "removed_from_live_units": list(enemy_names),
            "added_to_off_stage_units": list(enemy_names),
            "map_disappear_requests": len(enemies),
            "map_units_removed": map_requests,
        })
        return (
            f"{len(enemies)} enemy Unit(s) moved from liveUnits to offStageUnits; "
            f"{map_requests} Map.unitList entr(y/ies) removed; disappear animations omitted"
        )

    def _apply_resurrect(self, unit_name: str) -> str:
        """Mirror the native destroyedUnits -> offStageUnits collection transition."""
        unit = self.state.units.get(unit_name)
        if unit is None:
            self.state.scene_events.append({
                "type": "unit_resurrect_ignored",
                "unit": unit_name,
                "reason": "normal Unit reference did not resolve",
            })
            return "normal Unit lookup returned nil; no state changed"
        if unit_name not in self.state.stage.destroyed_units:
            self.state.scene_events.append({
                "type": "unit_resurrect_ignored",
                "unit": unit_name,
                "reason": "unit is not in destroyedUnits",
            })
            return "unit is not in destroyedUnits; native collection transition skipped"

        _remove(self.state.stage.destroyed_units, unit_name)
        _append_unique(self.state.stage.off_stage_units, unit_name)
        self.state.scene_events.append({
            "type": "unit_resurrected",
            "unit": unit_name,
            "removed_from_destroyed_units": True,
            "added_to_off_stage_units": True,
            "live_units_changed": False,
            "map_unit_list_changed": False,
        })
        return "removed from destroyedUnits and added to offStageUnits; #appear is still required"

    def _apply_bluewing(self, command: str, position_argument: str) -> str:
        """Record the native WorldMapScreen Blue Wing UI request without rendering it."""
        parts = position_argument.split()
        if len(parts) != 2:
            raise ValueError(
                f"#{command} requires exactly two integer coordinates in $pos(x y)"
            )
        try:
            x, y = (int(part, 10) for part in parts)
        except ValueError as exc:
            raise ValueError(
                f"#{command} $pos(...) contains a non-integer coordinate: {position_argument!r}"
            ) from exc

        position = {"x": x, "y": y}
        if command == "bluewing":
            # GameStage.showBlueWingAt: converts DLPoint to CGPoint, then
            # sends setBlueWingPosition: followed by showBlueWing to the
            # WorldMapScreen. The latter unhides the Blue Wing view.
            self.state.scene_events.append({
                "type": "bluewing_show_requested",
                "position": position,
                "game_stage_method": "GameStage.showBlueWingAt:",
                "world_map_methods": ["setBlueWingPosition:", "showBlueWing"],
                "visibility_requested": "visible",
                "position_applied_to_game_unit": False,
                "ui_rendered": False,
            })
            return (
                f"WorldMapScreen.setBlueWingPosition:({x}, {y}) and showBlueWing requested; "
                "world-map UI not rendered"
            )

        if command == "movebluewing":
            # GameStage.moveBlueWingTo: sends moveBlueWingTo: then
            # showBlueWing to WorldMapScreen. The screen method animates the
            # image and invokes its native wait helper; neither is run here.
            self.state.scene_events.append({
                "type": "bluewing_move_requested",
                "position": position,
                "game_stage_method": "GameStage.moveBlueWingTo:",
                "world_map_methods": ["moveBlueWingTo:", "showBlueWing"],
                "visibility_requested": "visible",
                "native_wait_invoked": True,
                "animation_simulated": False,
                "native_wait_simulated": False,
                "position_applied_to_game_unit": False,
                "ui_rendered": False,
            })
            return (
                f"WorldMapScreen.moveBlueWingTo:({x}, {y}) and showBlueWing requested; "
                "animation and native wait omitted"
            )

        raise ValueError(f"unsupported Blue Wing command #{command}")

    def _apply_outburst(self, unit_name: str) -> str:
        """Mirror GameStage.unitOutburst: and the logical Unit.doOutburst effects."""
        unit = self.state.units.get(unit_name)
        if unit is None:
            raise ValueError(f"#outburst unit {unit_name!r} is not a loaded normal Unit")

        # GameStage.unitOutburst: only calls Unit.doOutburst when the Unit is
        # attached to the map. This checks native Map.unitList, not liveUnits.
        if unit_name not in self.state.stage.map_units:
            self.state.scene_events.append({
                "type": "unit_outburst_ignored",
                "unit": unit_name,
                "reason": "unit is not in native Map.unitList",
                "native_map_membership_gate": True,
            })
            return "native Map.unitList gate declined outburst; no Unit state changed"

        # Unit.doOutburst makes the Unit visible, requests effect 20, waits
        # for the animation, then sends setOutburst:YES to its Pilot.
        # Apply the confirmed logical state only; no wait, renderer or sound.
        unit.visible = True
        pilot = self.state.pilots.get(unit.pilot_name) if unit.pilot_name else None
        if unit.pilot_name and pilot is None:
            raise ValueError(
                f"unit {unit_name!r} references unloaded pilot {unit.pilot_name!r}"
            )
        if pilot is not None:
            pilot.outburst = True

        self.state.scene_events.append({
            "type": "unit_outburst_requested",
            "unit": unit_name,
            "effect_id": 20,
            "pilot": None if pilot is None else pilot.name,
            "pilot_outburst_set": pilot is not None,
            "visual_wait_simulated": False,
            "effect_rendered": False,
        })
        return "Unit made visible; effect 20 requested; mounted Pilot.outburst set when present"

    def _apply_ignite(self, reference_kind: str, reference_name: str) -> str:
        # ScriptInterpreter resolves #ignite to a normal Unit and calls
        # GameStage.unitIgnite:. The stage method checks its internal effect
        # executor before invoking Unit.doIgnite. Unit.doIgnite makes the unit
        # visible, sets effect 19, and waits for the effect timing. The gate,
        # renderer, and timing are not simulated here; keep this as a request.
        if reference_kind == "unit":
            unit_name = reference_name
        elif reference_kind == "pilot":
            pilot = self._pilot(reference_name)
            if not pilot.unit_name:
                raise ValueError(f"pilot {pilot.name!r} has no mounted unit for #ignite")
            unit_name = pilot.unit_name
        else:
            raise ValueError(f"#ignite requires $unit(...) or mounted $pilot(...), got ${reference_kind}")

        self._unit(unit_name)
        self.state.scene_events.append({
            "type": "unit_ignite_requested",
            "unit": unit_name,
            "effect_id": 19,
            "native_execution_gate_simulated": False,
            "effect_rendered": False,
            "effect_wait_simulated": False,
        })
        return "Unit.doIgnite effect 19 recorded; native execution gate, rendering, and wait are not simulated"

    def _register_when(self, directive: Directive, section: str, source: str) -> str:
        semantic = semantic_command(source, section, directive)
        trigger = semantic.event_trigger
        if trigger is None:
            raise ValueError("#when expression could not be represented")

        def reference_value(reference: Any) -> dict[str, str] | None:
            if reference is None:
                return None
            return {"kind": reference.kind, "value": reference.value}

        registration = {
            "source_line": directive.line,
            "condition_id": EVENT_CONDITION_IDS.get((trigger.predicate or "").lower()),
            "subject": reference_value(trigger.subject),
            "predicate": trigger.predicate or None,
            "object": reference_value(trigger.object),
            "action": trigger.action,
            "argument": trigger.argument,
            "target_section": trigger.target_section,
            "runtime_handler": trigger.runtime_handler,
            "raw_expression": trigger.raw_expression,
            "condition_evaluated": False,
        }
        # GameEvent.action: 0 = go/runSection:, 1 = save/addFlag:.
        # Matching and flushing are separate from registration.
        self.state.stage.event_set.append(registration)
        self.state.scene_events.append({"type": "event_registration_added", **registration})
        detail = "event descriptor retained in GameStage.eventSet"
        if registration["condition_id"] is None:
            detail += "; predicate spelling has no verified native condition ID"
        if registration["action"] is None:
            detail += "; action suffix is unsupported or malformed"
        return detail

    def collect_pair_event(
        self, predicate: str, subject_unit_name: str, object_unit_name: str
    ) -> list[dict[str, object]]:
        """Queue matching paired #when registrations for one native callback."""
        return collect_pair_events(
            self.state, predicate, subject_unit_name, object_unit_name
        )
    def check_game_over(self) -> bool:
        """Mirror -[GameStage checkGameOver] at ARMv7 0x1b8e4.

        The native method enumerates GameStage.destroyedUnits in order
        (ivar +0x48; liveUnits is the separate ivar at +0x44). For each
        destroyed Unit it asks the mounted Pilot isAlly first (faction == 0);
        only an ally is queried for isLuke (pilotId == 1). The first match sets
        isGameOver to YES. There is no branch that writes NO, so the state is
        monotonic. A nil Pilot follows Objective-C nil-message behavior and
        matches neither predicate. Missing non-nil Pilot data fails closed.
        """
        current = self.state.stage.is_game_over
        if not isinstance(current, bool):
            raise ValueError("GameStage.isGameOver is unresolved")

        matched_unit: str | None = None
        matched_pilot: str | None = None
        for unit_name in list(self.state.stage.destroyed_units):
            unit = self.state.units.get(unit_name)
            if unit is None:
                raise ValueError(
                    f"destroyed Unit {unit_name!r} is not loaded during checkGameOver"
                )
            if unit.pilot_name is None:
                continue
            pilot = self.state.pilots.get(unit.pilot_name)
            if pilot is None:
                raise ValueError(
                    f"Unit {unit_name!r} references unloaded Pilot "
                    f"{unit.pilot_name!r} during checkGameOver"
                )
            faction = pilot.faction
            if (
                isinstance(faction, bool)
                or not isinstance(faction, int)
            ):
                raise ValueError(
                    f"Pilot {pilot.name!r}.faction is unresolved during checkGameOver"
                )
            # Pilot.isAlly is native faction == 0. isLuke is not messaged
            # for non-allies, matching the original short-circuit branch.
            if faction != 0:
                continue
            pilot_id = pilot.pilot_id
            if (
                isinstance(pilot_id, bool)
                or not isinstance(pilot_id, int)
            ):
                raise ValueError(
                    f"ally Pilot {pilot.name!r}.pilot_id is unresolved during checkGameOver"
                )
            if pilot_id == 1:
                matched_unit = unit_name
                matched_pilot = pilot.name
                self.state.stage.is_game_over = True
                break

        self.state.scene_events.append({
            "type": "game_over_checked",
            "method": "checkGameOver",
            "matched_unit": matched_unit,
            "matched_pilot": matched_pilot,
            "is_game_over": self.state.stage.is_game_over,
        })
        return self.state.stage.is_game_over

    def collect_destroyed_events(self) -> list[dict[str, object]]:
        """Mirror GameStage.collectDestroyed's supported event pass and game-over tail."""
        matches = collect_destroyed_events(self.state)
        # Native flushSceneEvents calls collectDestroyed before dispatching its
        # queued callbacks; collectDestroyed reaches checkGameOver on its
        # normal completion path, even when eventSet has no isdestroyed event.
        self.check_game_over()
        return matches

    def collect_moved_events(
        self, unit_name: str, to_cell: tuple[int, int] | list[int] | Position
    ) -> list[dict[str, object]]:
        """Queue moved registrations for an externally resolved destination cell."""
        return collect_moved_events(self.state, unit_name, to_cell)

    def apply_resolved_movement_path(
        self,
        unit_name: str,
        waypoints: list[Position | tuple[int, int] | list[int]],
        *,
        require_map_membership: bool = True,
    ) -> list[Position]:
        """Apply logical positions for an already-resolved map movement path.

        Map.moveUnit:toCell: obtains the route, then calls
        FieldMapScreen.animateUnit:toCell:duration: for each route cell.
        That screen method calls Unit.setCellPosition: before starting the
        visual animation. This method applies only those confirmed logical
        position updates; route finding, map constraints, audio, and animation
        remain in their respective external layers.
        """
        unit = self.state.units.get(unit_name)
        if unit is None:
            raise ValueError(f"movement unit {unit_name!r} is not loaded")
        # GameStage.unit:moveToCell: gates on Map.includesUnit:, which checks
        # Map.unitList, not GameStage.liveUnits.
        if require_map_membership and unit_name not in self.state.stage.map_units:
            return []

        resolved: list[Position] = []
        for waypoint in waypoints:
            if isinstance(waypoint, Position):
                cell = waypoint
            elif isinstance(waypoint, (tuple, list)) and len(waypoint) == 2:
                x, y = waypoint
                if (
                    isinstance(x, bool) or isinstance(y, bool)
                    or not isinstance(x, int) or not isinstance(y, int)
                ):
                    raise ValueError("movement waypoints must contain two integer coordinates")
                cell = Position(x, y)
            else:
                raise ValueError("movement waypoints must be Position or two-integer coordinate pairs")
            resolved.append(cell)

        # Validate the entire externally supplied path before changing state.
        for index, cell in enumerate(resolved):
            unit.cell_position = cell
            self.state.scene_events.append({
                "type": "unit_position_updated",
                "method": "setCellPosition:",
                "unit": unit_name,
                "position": {"x": cell.x, "y": cell.y},
                "waypoint_index": index,
                "visual_animation_simulated": False,
            })
        return resolved

    def apply_backpointer_movement_path(
        self,
        unit_name: str,
        backpointers: list[int] | bytes | bytearray,
        width: int,
        height: int,
        destination: Position | tuple[int, int] | list[int],
    ) -> list[Position]:
        """Decode a native predecessor grid, then apply its resolved waypoints.

        The predecessor grid must already have been built by the movement
        layer. This method does not compute reachability or terrain costs.
        """
        unit = self.state.units.get(unit_name)
        if unit is None:
            raise ValueError(f"movement unit {unit_name!r} is not loaded")
        if unit_name not in self.state.stage.map_units:
            return []
        if unit.cell_position is None:
            raise ValueError(f"movement unit {unit_name!r} has no starting cellPosition")
        waypoints = reconstruct_backpointer_path(
            backpointers, width, height, unit.cell_position, destination
        )
        return self.apply_resolved_movement_path(unit_name, waypoints)

    def calculate_unit_mobility_map(
        self,
        unit_name: str,
        terrain_types: list[int] | tuple[int, ...],
        width: int,
        height: int,
        mobility: int | None = None,
        movement_type: int | None = None,
    ) -> MobilityMap:
        """Run native mobility propagation using current Unit and Map state.

        Omitted mobility and/or movement_type values are calculated from the
        recovered UnitInfo, upgrades, equipment increment, pilot PP arrays,
        and boss delegation. Explicit values remain supported for fixtures or
        partially recovered scenario data. The native preparePathFindingForUnit:
        method rebuilds unitPlaced from Map.unitList before searching.
        """
        unit = self.state.units.get(unit_name)
        if unit is None:
            raise ValueError(f"movement unit {unit_name!r} is not loaded")
        if unit_name not in self.state.stage.map_units:
            raise ValueError(f"movement unit {unit_name!r} is not in native Map.unitList")
        if unit.cell_position is None:
            raise ValueError(f"movement unit {unit_name!r} has no starting cellPosition")

        positions: list[Position] = []
        for map_unit_name in self.state.stage.map_units:
            map_unit = self.state.units.get(map_unit_name)
            if map_unit is None:
                raise ValueError(f"Map.unitList entry {map_unit_name!r} has no UnitState")
            if map_unit.cell_position is None:
                raise ValueError(f"Map.unitList unit {map_unit_name!r} has no cellPosition")
            positions.append(map_unit.cell_position)

        unit_placed = build_unit_placement_grid(width, height, positions)
        if mobility is None:
            mobility = calculate_mobility(self.state, unit_name)
        if movement_type is None:
            movement_type = calculate_movement_type(self.state, unit_name)
        return build_mobility_map(
            terrain_types,
            width,
            height,
            unit.cell_position,
            mobility,
            movement_type,
            unit_placed=unit_placed,
        )

    def move_unit_for_event_attack(
        self,
        attacker_unit_name: str,
        opponent_unit_name: str,
        weapon_index: int,
    ) -> EventAttackMovementExecution:
        """Run the recovered Map.moveUnitForEventAttackBy:opponent:weapon: path.

        The original Map method copies the selected Unit.weaponInfo: record,
        reads its own inclusive minimum/maximum distance (WeaponInfo +0x08 /
        +0x0c), and returns immediately when the current Manhattan distance
        is already inside that interval. Otherwise it calls
        preparePathFindingForUnit:, builds a mobility map with mobility 10000
        and Unit.movementType, scans unoccupied target-centred Manhattan
        rings, then calls Map.moveUnit:toCell: for the best point.

        Only the extracted Tianerx Optimus weapon table is currently known.
        This is a callable event-movement leaf; it does not create an event
        Battle, calculate damage, or dispatch the scenario #attack command.
        """
        attacker = self.state.units.get(attacker_unit_name)
        opponent = self.state.units.get(opponent_unit_name)
        if attacker is None:
            raise ValueError(f"event-attack attacker Unit {attacker_unit_name!r} is not loaded")
        if opponent is None:
            raise ValueError(f"event-attack opponent Unit {opponent_unit_name!r} is not loaded")
        if attacker.cell_position is None:
            raise ValueError(f"event-attack attacker Unit {attacker_unit_name!r} has no cellPosition")
        if opponent.cell_position is None:
            raise ValueError(f"event-attack opponent Unit {opponent_unit_name!r} has no cellPosition")
        if isinstance(weapon_index, bool) or not isinstance(weapon_index, int):
            raise ValueError("event-attack weapon index must be an integer")
        if attacker.weapon_info_set != "tianerx_optimus":
            raise ValueError(
                f"event-attack weapon table for {attacker_unit_name!r} is not reconstructed; "
                "only tianerx_optimus is supported"
            )
        if attacker.num_weapons != len(OPTIMUS_TIANERX_WEAPONS):
            raise ValueError(
                f"event-attack Unit {attacker_unit_name!r} weapon count disagrees with Optimus table"
            )
        if not 0 <= weapon_index < attacker.num_weapons:
            raise ValueError(
                f"event-attack weapon index {weapon_index} is outside native range "
                f"0..{attacker.num_weapons - 1}"
            )

        # Map.moveUnitForEventAttackBy:opponent:weapon: sends Unit.weaponInfo:
        # and reads the returned struct directly; it does not ask for the
        # target-adjusted weaponInfo:againstUnit: copy.
        weapon = OPTIMUS_TIANERX_WEAPONS[weapon_index]
        if len(weapon.values) < 3:
            raise ValueError(f"native WeaponInfo for {weapon.name!r} is incomplete")
        minimum_range = weapon.values[1]
        maximum_range = weapon.values[2]
        if (
            isinstance(minimum_range, bool) or not isinstance(minimum_range, int)
            or isinstance(maximum_range, bool) or not isinstance(maximum_range, int)
            or minimum_range < 0 or maximum_range < minimum_range
        ):
            raise ValueError(f"native WeaponInfo range for {weapon.name!r} is invalid")
        if minimum_range == 0:
            raise ValueError(
                f"event-area weapon {weapon.name!r} requires the separate generic event-area path"
            )

        attacker_position = attacker.cell_position
        opponent_position = opponent.cell_position
        current_distance = (
            abs(attacker_position.x - opponent_position.x)
            + abs(attacker_position.y - opponent_position.y)
        )
        if minimum_range <= current_distance <= maximum_range:
            selection = EventAttackCellSelection(
                destination=attacker_position,
                already_in_range=True,
                found_candidate=False,
                remaining_mobility=0,
                scanned_candidates=0,
            )
            execution = EventAttackMovementExecution(
                selection=selection,
                waypoints=(),
                movement_applied=False,
            )
            self.state.scene_events.append({
                "type": "event_attack_movement_skipped",
                "method": "Map.moveUnitForEventAttackBy:opponent:weapon:",
                "attacker": attacker_unit_name,
                "opponent": opponent_unit_name,
                "weapon_index": weapon_index,
                "weapon_name": weapon.name,
                "current_distance": current_distance,
                "minimum_range": minimum_range,
                "maximum_range": maximum_range,
                "reason": "attacker is already within selected weapon range",
            })
            return execution

        grid = self._load_current_map_grid()
        positions: list[Position] = []
        for map_unit_name in self.state.stage.map_units:
            map_unit = self.state.units.get(map_unit_name)
            if map_unit is None:
                raise ValueError(f"Map.unitList entry {map_unit_name!r} has no UnitState")
            if map_unit.cell_position is None:
                raise ValueError(f"Map.unitList unit {map_unit_name!r} has no cellPosition")
            positions.append(map_unit.cell_position)

        # preparePathFindingForUnit: rebuilds unitPlaced from Map.unitList.
        # The event-move selector itself does not gate on Map.includesUnit:;
        # it initializes pathfinding from the supplied attacker regardless.
        unit_placed = build_unit_placement_grid(
            grid.width, grid.height, positions
        )
        movement_type = calculate_movement_type(self.state, attacker_unit_name)
        mobility_map = build_mobility_map(
            grid.field_types,
            grid.width,
            grid.height,
            attacker_position,
            mobility=10000,
            movement_type=movement_type,
            unit_placed=unit_placed,
        )
        selection = select_event_attack_cell(
            attacker_position,
            opponent_position,
            minimum_range,
            maximum_range,
            mobility_map,
            unit_placed,
        )

        waypoints: tuple[Position, ...] = ()
        movement_applied = False
        failure_reason = None
        if selection.found_candidate:
            moved = self.apply_mobility_map_path(
                attacker_unit_name,
                mobility_map,
                selection.destination,
                require_map_membership=False,
            )
            waypoints = tuple(moved)
            movement_applied = attacker.cell_position == selection.destination
            if not movement_applied:
                failure_reason = "selected cell had no reconstructable path"
        else:
            # The native method presents an alert when no candidate has a
            # positive cellMobility score, then falls through with its output
            # point still initialized to the attacker's starting position.
            failure_reason = "no reachable unoccupied cell within selected weapon range"

        execution = EventAttackMovementExecution(
            selection=selection,
            waypoints=waypoints,
            movement_applied=movement_applied,
            failure_reason=failure_reason,
        )
        self.state.scene_events.append({
            "type": "event_attack_movement_processed",
            "method": "Map.moveUnitForEventAttackBy:opponent:weapon:",
            "attacker": attacker_unit_name,
            "opponent": opponent_unit_name,
            "weapon_index": weapon_index,
            "weapon_name": weapon.name,
            "minimum_range": minimum_range,
            "maximum_range": maximum_range,
            "mobility_argument": 10000,
            "movement_type": movement_type,
            "start": {"x": attacker_position.x, "y": attacker_position.y},
            "destination": {
                "x": selection.destination.x,
                "y": selection.destination.y,
            },
            "already_in_range": selection.already_in_range,
            "found_candidate": selection.found_candidate,
            "remaining_mobility": selection.remaining_mobility,
            "scanned_candidates": selection.scanned_candidates,
            "waypoints": [
                {"x": point.x, "y": point.y} for point in waypoints
            ],
            "movement_applied": movement_applied,
            "failure_reason": failure_reason,
            "visual_animation_simulated": False,
            "move_sound_simulated": False,
            "native_alert_requested": not selection.found_candidate,
        })
        return execution

    def _execute_event_attack_command_inplace(
        self,
        document: ScenarioDocument,
        attacker_unit_name: str,
        opponent_unit_name: str,
        weapon_index: int,
        damage_argument: int,
        rolls: EventAttackRolls,
    ) -> EventAttackCommandReport:
        """Execute the ordinary eventAttackBy: path on this runtime's state."""
        stage = self.state.stage
        if stage.battle is not None:
            raise ValueError("GameStage already has a Battle; scripted event attack cannot replace it")
        if attacker_unit_name not in stage.live_units:
            raise ValueError(
                f"native GameStage.unitAttack liveUnits gate rejected attacker {attacker_unit_name!r}"
            )
        if opponent_unit_name not in stage.live_units:
            raise ValueError(
                f"native GameStage.unitAttack liveUnits gate rejected opponent {opponent_unit_name!r}"
            )
        if isinstance(weapon_index, bool) or not isinstance(weapon_index, int):
            raise ValueError("scripted event-attack weapon index must be an integer")
        if not 0 <= weapon_index < 5:
            if weapon_index == 5:
                raise ValueError(
                    "Arch Thunder is an area weapon; generic event-area execution is a separate unsupported path"
                )
            raise ValueError(
                "ordinary scripted event attacks currently support extracted Tianerx Optimus weapons 0..4"
            )
        if isinstance(damage_argument, bool) or not isinstance(damage_argument, int):
            raise ValueError("$hit argument must resolve to a signed integer")
        if not -(1 << 31) <= damage_argument <= (1 << 31) - 1:
            raise ValueError("$hit argument must fit a signed 32-bit native integer")
        for label, value in (
            ("hit_die_roll", rolls.hit_die_roll),
            ("critical_die_roll", rolls.critical_die_roll),
            ("force_destroy_die_roll", rolls.force_destroy_die_roll),
        ):
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, int) or not 0 <= value < 100
            ):
                raise ValueError(f"{label} must be an integer in 0..99")

        movement = self.move_unit_for_event_attack(
            attacker_unit_name, opponent_unit_name, weapon_index
        )
        field_grid = self._load_current_map_grid()
        result = attack_result_with_weapon(
            self.state,
            attacker_unit_name,
            opponent_unit_name,
            weapon_index,
            field_grid,
            hit_die_roll=rolls.hit_die_roll,
            critical_die_roll=rolls.critical_die_roll,
            counter_weapon=-1,
        )
        damage_report = apply_event_attack_damage_argument(
            self.state,
            opponent_unit_name,
            result,
            damage_argument,
            force_destroy_die_roll=rolls.force_destroy_die_roll,
        )
        self.state.scene_events.append({
            "type": "event_attack_result_built",
            "method": "Unit.attackResultWithWeapon:againstUnit:damage:",
            "attacker": attacker_unit_name,
            "opponent": opponent_unit_name,
            "weapon_index": weapon_index,
            "hit": result.hit,
            "critical": result.critical,
            "damage": result.damage,
            "destroyed": result.destroyed,
            "damage_argument": damage_argument,
            "damage_override_branch": damage_report.branch,
        })

        # Native eventAttackBy: calls Unit.usedWeapon: only after the final
        # AttackResult (including the $hit override) has been constructed.
        resources = use_weapon_resources(
            self.state, attacker_unit_name, weapon_index
        )
        self.state.scene_events.append({
            "type": "event_attack_weapon_resources_consumed",
            "method": "Unit.usedWeapon:",
            "unit": attacker_unit_name,
            "weapon_index": weapon_index,
            "ammo_after": resources.ammo_after,
            "energy_after": resources.energy_after,
            "will_power_change_delta": resources.will_power_change_delta,
        })

        # Native Battle.initWithUnit:weapon:againstUnit:counterWeapon: uses
        # counterWeapon=-1 for this one-way event Battle. showEventBattleScene:
        # stores the result, marks isEvent, saves player status and requests
        # the event battle animation. There is no ordinary turn Battle finish.
        battle = BattleState(
            attack_unit=attacker_unit_name,
            attack_weapon=weapon_index,
            opponent_unit=opponent_unit_name,
            counter_weapon=-1,
            attack_result=result,
            counter_result=AttackResult(damage=-1),
            is_event=True,
        )
        stage.battle = battle
        stage.user_touch_condition_signaled = False
        stage.user_touch_wait_prepared = True
        stage.turn_results_shown = False
        stage.turn_presentation_completed = False
        self.state.scene_events.append({
            "type": "event_battle_created",
            "method": "Battle.initWithUnit:weapon:againstUnit:counterWeapon:",
            "attacker": attacker_unit_name,
            "opponent": opponent_unit_name,
            "weapon_index": weapon_index,
            "counter_weapon": -1,
            "is_event": True,
        })
        self.state.scene_events.append({
            "type": "event_battle_scene_requested",
            "method": "Battle.showEventBattleSceneWithResult:",
            "attacker": attacker_unit_name,
            "opponent": opponent_unit_name,
            "result_destroyed": result.destroyed,
            "player_status_save_requested": True,
            "battle_animation_requested": True,
            "rendered": False,
        })
        self.state.scene_events.append({
            "type": "event_attack_waiting_for_user_touch",
            "method": "GameStage.waitForUserTouch",
            "condition": "userTouchCondition",
            "nonblocking": True,
        })
        return EventAttackCommandReport(
            attacker_unit=attacker_unit_name,
            opponent_unit=opponent_unit_name,
            weapon_index=weapon_index,
            damage_argument=damage_argument,
            movement=movement,
            attack_result=result,
            damage_override=damage_report,
            resources=resources,
            battle_created=True,
            waiting_for_user_touch=True,
        )

    def _execute_generic_event_area_attack_command_inplace(
        self,
        document: ScenarioDocument,
        attacker_unit_name: str,
        opponent_unit_name: str,
        weapon_index: int,
        damage_argument: int,
        rolls_by_target: Mapping[str, EventAttackRolls],
        *,
        field_grid=None,
    ) -> EventAreaAttackCommandReport:
        """Mirror the non-nil-target generic event-area branch of #attack.

        Each selected Unit receives its own native AttackResult and script
        damage-argument adjustment. The direct event-area hit/evade/HP/crash
        consumer is then run for that target. Native Unit.usedWeapon: is
        consumed exactly once after the target loop; no Battle is created.
        """
        stage = self.state.stage
        if stage.battle is not None:
            raise ValueError(
                "GameStage already has a Battle; scripted event-area attack cannot replace it"
            )
        if attacker_unit_name not in stage.live_units:
            raise ValueError(
                f"native GameStage.unitAttack liveUnits gate rejected attacker {attacker_unit_name!r}"
            )
        if opponent_unit_name not in stage.live_units:
            raise ValueError(
                f"native GameStage.unitAttack liveUnits gate rejected opponent {opponent_unit_name!r}"
            )
        if isinstance(weapon_index, bool) or not isinstance(weapon_index, int):
            raise ValueError("scripted event-area weapon index must be an integer")
        if isinstance(damage_argument, bool) or not isinstance(damage_argument, int):
            raise ValueError("$hit argument must resolve to a signed integer")
        if not -(1 << 31) <= damage_argument <= (1 << 31) - 1:
            raise ValueError("$hit argument must fit a signed 32-bit native integer")
        if not isinstance(rolls_by_target, Mapping):
            raise ValueError("generic event-area rolls must map target Unit names to EventAttackRolls")

        attacker = self.state.units.get(attacker_unit_name)
        if attacker is None:
            raise ValueError(f"generic event-area attacker {attacker_unit_name!r} is not loaded")
        if attacker.weapon_info_set is None:
            resolve_unit_info(attacker)

        area_selection = unit_area_weapon_selection(self.state, attacker_unit_name)
        if area_selection.weapon_index != weapon_index:
            raise ValueError(
                f"weapon {weapon_index} is not the attacker's final native area-weapon slot"
            )
        area_id = area_selection.area_weapon_id
        if area_id == 0:
            raise ValueError(
                "Arch Thunder areaWeaponId 0 uses the separate active-turn path"
            )
        shape = resolve_mass_attack_area_shape(area_id)
        if not 1 <= area_id <= 6:
            raise ValueError(
                f"generic scripted event-area attack does not support areaWeaponId {area_id}"
            )

        reach = area_weapon_range(self.state, attacker_unit_name)
        selection = select_event_area_attack_targets(
            self.state,
            attacker_unit_name,
            opponent_unit_name,
            area_id,
            reach,
        )
        expected_targets = set(selection.target_unit_names)
        supplied_targets = set(rolls_by_target)
        if supplied_targets != expected_targets:
            missing = sorted(expected_targets - supplied_targets)
            extra = sorted(supplied_targets - expected_targets)
            raise ValueError(
                f"generic event-area deterministic rolls must exactly match selected targets "
                f"(missing={missing}, extra={extra})"
            )
        for target_name, rolls in rolls_by_target.items():
            if not isinstance(target_name, str) or not target_name:
                raise ValueError("generic event-area target roll keys must be non-empty Unit names")
            if not isinstance(rolls, EventAttackRolls):
                raise ValueError(
                    f"generic event-area rolls for {target_name!r} must be EventAttackRolls"
                )
            for label, value in (
                ("hit_die_roll", rolls.hit_die_roll),
                ("critical_die_roll", rolls.critical_die_roll),
                ("force_destroy_die_roll", rolls.force_destroy_die_roll),
            ):
                if value is not None and (
                    isinstance(value, bool) or not isinstance(value, int) or not 0 <= value < 100
                ):
                    raise ValueError(
                        f"{target_name} {label} must be an integer in 0..99"
                    )

        resolved_grid = field_grid
        if selection.target_unit_names and resolved_grid is None:
            resolved_grid = self._load_current_map_grid()

        self.state.scene_events.append({
            "type": "generic_event_area_attack_aim_requested",
            "method": "aimAreaAttackBy:target:",
            "attacker": attacker_unit_name,
            "opponent_aim_unit": opponent_unit_name,
            "weapon_index": weapon_index,
            "area_weapon_id": area_id,
            "area_class_name": shape.class_name,
            "attack_position": (selection.attack_position.x, selection.attack_position.y),
            "aim_point": (selection.aim_point.x, selection.aim_point.y),
            "reach": reach,
            "rendered": False,
        })
        self.state.scene_events.append({
            "type": "generic_event_area_scene_requested",
            "method": "FieldMapScreen.showAreaAttackSceneByUnit:",
            "unit": attacker_unit_name,
            "area_weapon_id": area_id,
            "rendered": False,
            "wait_simulated": False,
        })

        target_reports: list[EventAreaAttackTargetCommandReport] = []
        for target_name in selection.target_unit_names:
            rolls = rolls_by_target[target_name]
            result = attack_result_with_weapon(
                self.state,
                attacker_unit_name,
                target_name,
                weapon_index,
                resolved_grid,
                hit_die_roll=rolls.hit_die_roll,
                critical_die_roll=rolls.critical_die_roll,
                counter_weapon=-1,
            )
            damage_report = apply_event_attack_damage_argument(
                self.state,
                target_name,
                result,
                damage_argument,
                force_destroy_die_roll=rolls.force_destroy_die_roll,
            )
            self.state.scene_events.append({
                "type": "generic_event_area_target_result_built",
                "method": "Unit.attackResultWithWeapon:againstUnit:damage:",
                "attacker": attacker_unit_name,
                "target": target_name,
                "weapon_index": weapon_index,
                "area_weapon_id": area_id,
                "hit": result.hit,
                "critical": result.critical,
                "damage": result.damage,
                "destroyed": result.destroyed,
                "damage_argument": damage_argument,
                "damage_override_branch": damage_report.branch,
            })
            target_application = self.process_generic_event_area_target(
                document, attacker_unit_name, target_name, result
            )
            target_reports.append(EventAreaAttackTargetCommandReport(
                target_unit_name=target_name,
                attack_result=result,
                damage_override=damage_report,
                target_application=target_application,
            ))

        # Native areaAttackByAI:isEvent:damage: consumes Unit.usedWeapon:
        # once, after genericAreaAttackByUnit: has completed the whole loop.
        resources = use_weapon_resources(
            self.state, attacker_unit_name, weapon_index
        )
        self.state.scene_events.append({
            "type": "generic_event_area_weapon_resources_consumed",
            "method": "Unit.usedWeapon:",
            "unit": attacker_unit_name,
            "weapon_index": weapon_index,
            "ammo_after": resources.ammo_after,
            "energy_after": resources.energy_after,
            "will_power_change_delta": resources.will_power_change_delta,
            "after_target_count": len(target_reports),
        })

        stage.active_weapon = weapon_index
        stage.did_attack = True
        stage.user_touch_condition_signaled = False
        stage.user_touch_wait_prepared = True
        stage.event_area_user_touch_pending = True
        self.state.scene_events.append({
            "type": "generic_event_area_waiting_for_user_touch",
            "method": "GameStage.waitForUserTouch",
            "condition": "userTouchCondition",
            "nonblocking": True,
        })
        return EventAreaAttackCommandReport(
            attacker_unit=attacker_unit_name,
            opponent_unit=opponent_unit_name,
            weapon_index=weapon_index,
            area_weapon_id=area_id,
            area_class_name=shape.class_name,
            area_reach=reach,
            target_selection=selection,
            target_reports=tuple(target_reports),
            resources=resources,
            battle_created=False,
            waiting_for_user_touch=True,
        )

    def execute_generic_event_area_attack_command(
        self,
        document: ScenarioDocument,
        attacker_unit_name: str,
        opponent_unit_name: str,
        weapon_index: int,
        damage_argument: int,
        *,
        rolls_by_target: Mapping[str, EventAttackRolls],
        field_grid=None,
    ) -> EventAreaAttackCommandReport:
        """Atomically compose a complete scripted generic event-area attack.

        The clone protects target HP, kill/event queues, attacker resources and
        the user-touch handoff from partial mutation if any target calculation
        or required native input is unresolved.
        """
        if not isinstance(rolls_by_target, Mapping):
            raise ValueError("rolls_by_target must be a mapping")
        starting_event_count = len(self.state.scene_events)
        shadow = HeadlessScenarioRuntime(
            state=deepcopy(self.state),
            allow_placeholders=self.allow_placeholders,
            map_directory=self.map_directory,
        )
        report = shadow._execute_generic_event_area_attack_command_inplace(
            document,
            attacker_unit_name,
            opponent_unit_name,
            weapon_index,
            damage_argument,
            rolls_by_target,
            field_grid=field_grid,
        )

        # Commit the validated clone while preserving references held by callers.
        for unit_name, shadow_unit in shadow.state.units.items():
            original_unit = self.state.units.get(unit_name)
            if original_unit is None:
                self.state.units[unit_name] = deepcopy(shadow_unit)
                continue
            for field_name, value in vars(shadow_unit).items():
                setattr(original_unit, field_name, deepcopy(value))
        for pilot_name, shadow_pilot in shadow.state.pilots.items():
            original_pilot = self.state.pilots.get(pilot_name)
            if original_pilot is None:
                self.state.pilots[pilot_name] = deepcopy(shadow_pilot)
                continue
            for field_name, value in vars(shadow_pilot).items():
                setattr(original_pilot, field_name, deepcopy(value))
        for field_name, value in vars(shadow.state.stage).items():
            setattr(self.state.stage, field_name, deepcopy(value))
        self.state.flags = deepcopy(shadow.state.flags)
        self.state.arch_thunder_aim_point = deepcopy(shadow.state.arch_thunder_aim_point)
        self.state.scene_events.extend(
            deepcopy(shadow.state.scene_events[starting_event_count:])
        )
        return report

    def execute_event_attack_command(
        self,
        document: ScenarioDocument,
        attacker_unit_name: str,
        opponent_unit_name: str,
        weapon_index: int,
        damage_argument: int,
        *,
        rolls: EventAttackRolls,
    ) -> EventAttackCommandReport:
        """Compose the ordinary Tianerx Optimus scripted event-Battle route.

        Mirrors GameStage.unitAttack -> eventAttackBy:opponent:weapon:damage:
        for the extracted ordinary Optimus weapons 0..4: apply the liveUnits
        gate, run Map.moveUnitForEventAttackBy:, build the AttackResult with
        the script's $hit damage argument, consume Unit.usedWeapon:, create
        an event Battle with counterWeapon=-1, and request its presentation.

        A cloned state is used for preflight so an unknown formula input,
        missing map cell, invalid deterministic roll or resource error cannot
        leave a half-moved Unit or partially consumed weapon resources. Only
        the confirmed logical movement, resource, Battle and event-log delta
        are committed after the whole sequence validates.
        """
        if not isinstance(rolls, EventAttackRolls):
            raise ValueError("scripted event attacks require an EventAttackRolls value")
        original_attacker = self.state.units.get(attacker_unit_name)
        if original_attacker is None:
            raise ValueError(f"event-attack attacker Unit {attacker_unit_name!r} is not loaded")
        pilot_name = original_attacker.pilot_name
        starting_event_count = len(self.state.scene_events)
        shadow = HeadlessScenarioRuntime(
            state=deepcopy(self.state),
            allow_placeholders=self.allow_placeholders,
            map_directory=self.map_directory,
        )
        report = shadow._execute_event_attack_command_inplace(
            document,
            attacker_unit_name,
            opponent_unit_name,
            weapon_index,
            damage_argument,
            rolls,
        )

        # Commit only the mutations performed by the native path. Keeping the
        # existing Unit/Pilot objects stable avoids invalidating caller refs.
        shadow_attacker = shadow.state.units[attacker_unit_name]
        original_attacker.cell_position = shadow_attacker.cell_position
        original_attacker.ammo = shadow_attacker.ammo
        original_attacker.current_energy = shadow_attacker.current_energy
        if pilot_name is not None:
            original_pilot = self.state.pilots.get(pilot_name)
            shadow_pilot = shadow.state.pilots.get(pilot_name)
            if original_pilot is None or shadow_pilot is None:
                raise ValueError(
                    f"event-attack Pilot {pilot_name!r} disappeared during validated execution"
                )
            original_pilot.will_power_change = shadow_pilot.will_power_change

        self.state.stage.battle = deepcopy(shadow.state.stage.battle)
        self.state.stage.user_touch_condition_signaled = shadow.state.stage.user_touch_condition_signaled
        self.state.stage.user_touch_wait_prepared = shadow.state.stage.user_touch_wait_prepared
        self.state.stage.turn_results_shown = shadow.state.stage.turn_results_shown
        self.state.stage.turn_presentation_completed = shadow.state.stage.turn_presentation_completed
        self.state.scene_events.extend(
            deepcopy(shadow.state.scene_events[starting_event_count:])
        )
        return report

    def signal_event_user_touch(self) -> None:
        """Signal userTouchCondition for an event Battle or generic area event."""
        stage = self.state.stage
        if stage.user_touch_wait_prepared is not True:
            raise ValueError("event attack has no pending user-touch wait")
        if stage.user_touch_condition_signaled is True:
            raise ValueError("event attack user-touch condition is already signaled")
        battle = stage.battle
        is_event_battle = isinstance(battle, BattleState) and battle.is_event is True
        is_event_area = stage.event_area_user_touch_pending is True and battle is None
        if not (is_event_battle or is_event_area):
            raise ValueError(
                "event user-touch signal requires an event Battle or pending generic area attack"
            )
        stage.user_touch_condition_signaled = True
        if is_event_area:
            stage.event_area_user_touch_pending = False
        self.state.scene_events.append({
            "type": "native_condition_signaled",
            "method": "signalUserTouch",
            "condition": "userTouchCondition",
            "event_battle": is_event_battle,
            "event_area_attack": is_event_area,
            "predicate": True,
        })

    def calculate_unit_movement_stats(self, unit_name: str) -> tuple[int, int]:
        """Return native (Unit.mobility, Unit.movementType) values."""
        return calculate_unit_movement_stats(self.state, unit_name)

    def calculate_unit_mobility(self, unit_name: str) -> int:
        return calculate_mobility(self.state, unit_name)

    def calculate_unit_movement_type(self, unit_name: str) -> int:
        return calculate_movement_type(self.state, unit_name)

    def apply_mobility_map_path(
        self,
        unit_name: str,
        mobility_map: MobilityMap,
        destination: Position | tuple[int, int] | list[int],
        *,
        require_map_membership: bool = True,
    ) -> list[Position]:
        """Apply a destination route only when the native mobility map reached it."""
        unit = self.state.units.get(unit_name)
        if unit is None:
            raise ValueError(f"movement unit {unit_name!r} is not loaded")
        if require_map_membership and unit_name not in self.state.stage.map_units:
            return []
        if unit.cell_position is None:
            raise ValueError(f"movement unit {unit_name!r} has no starting cellPosition")
        if isinstance(destination, Position):
            target = destination
        elif isinstance(destination, (tuple, list)) and len(destination) == 2:
            x, y = destination
            if (
                isinstance(x, bool) or isinstance(y, bool)
                or not isinstance(x, int) or not isinstance(y, int)
            ):
                raise ValueError("movement destination must contain two integer coordinates")
            target = Position(x, y)
        else:
            raise ValueError("movement destination must be Position or a two-integer coordinate pair")
        if unit.cell_position != mobility_map.start:
            raise ValueError("mobility map was calculated from a different starting cell")
        if mobility_map.remaining_at(target) <= 0:
            return []
        waypoints = reconstruct_backpointer_path(
            mobility_map.backpointers,
            mobility_map.width,
            mobility_map.height,
            unit.cell_position,
            target,
        )
        return self.apply_resolved_movement_path(
            unit_name, waypoints, require_map_membership=require_map_membership
        )

    def collect_moved_events_for_active_unit(self) -> list[dict[str, object]]:
        """Mirror the finishTurn moved-collector input for the active Unit.

        GameStage.finishTurn passes its active Unit and that Unit's current
        cellPosition to collectMovedWithUnit:toCell:. The caller remains
        responsible for invoking this at the appropriate finishTurn branch;
        this helper does not run other turn logic or flush scene events.
        """
        unit_name = self.state.stage.active_unit
        if unit_name is None:
            return []
        unit = self.state.units.get(unit_name)
        if unit is None:
            raise ValueError(f"active movement unit {unit_name!r} is not loaded")
        if unit.cell_position is None:
            raise ValueError(f"active movement unit {unit_name!r} has no resolved cellPosition")
        return self.collect_moved_events(unit_name, unit.cell_position)

    def collect_timeelapsed_events(self, time_tick: float) -> list[dict[str, object]]:
        """Apply one externally measured native timeTick to #when $time events."""
        return collect_timeelapsed_events(self.state, time_tick)
    def killed_unit(self, unit_name: str) -> None:
        """Apply the collection changes in native GameStage.killedUnit:.

        The native method adds the Unit to destroyedUnits, asks the effect
        executor to run unitGotDestroyed:, then removes it from liveUnits.
        This records the effect request but does not render its animation.
        """
        if unit_name not in self.state.units:
            raise ValueError(f"killed unit {unit_name!r} is not loaded")
        self.state.stage.destroyed_units.append(unit_name)
        self.state.scene_events.append({
            "type": "native_effect_requested",
            "method": "unitGotDestroyed:",
            "unit": unit_name,
        })
        self.state.stage.live_units = [
            live_name for live_name in self.state.stage.live_units if live_name != unit_name
        ]

    def process_kill_with_subject_object(
        self, document: ScenarioDocument, subject_unit_name: str, object_unit_name: str
    ) -> KillEventReport:
        """Mirror GameStage.processKillWithSubject:object: at the event/state layer.

        Native order is: collect `killing` for the supplied pair; flush pending
        scene events; invoke crashUnit: for the callback's object Unit; then
        collect `killed` for the same pair. The visual crash animation is not
        simulated, but killedUnit:'s confirmed stage collection transition is.
        """
        report = KillEventReport(subject_unit_name, object_unit_name)
        object_unit = self.state.units.get(object_unit_name)
        if object_unit is None:
            raise ValueError(f"killed object Unit {object_unit_name!r} is not loaded")
        # GameStage.crashUnit: reads Unit.storedItem before killedUnit: mutates
        # the live/destroyed collections; processKillWithSubject:object:
        # returns that exact Item object to its caller.
        report.returned_item_name = object_unit.stored_item
        report.returned_item_id = object_unit.stored_item_id
        report.killing_matches = self.collect_pair_event("killing", subject_unit_name, object_unit_name)
        report.pre_kill_flush = self.flush_scene_events(document)
        self.state.scene_events.append({
            "type": "unit_crash_animation_requested",
            "method": "crashUnit:",
            "unit": object_unit_name,
            "returned_item": report.returned_item_name,
        })
        self.killed_unit(object_unit_name)
        report.killed_matches = self.collect_pair_event("killed", subject_unit_name, object_unit_name)
        return report

    def process_generic_event_area_target(
        self,
        document: ScenarioDocument,
        attacker_unit_name: str,
        target_unit_name: str,
        result: AttackResult,
    ) -> GenericEventAreaTargetReport:
        """Mirror one direct generic event-area target call at ARMv7 0x1d40c.

        The outer genericAreaAttackByUnit:isEvent:damage: caller selects
        targets in liveUnits order. For each selected target, native code
        builds an AttackResult, then:
          - on hit: dismissFormationOfUnit:, showHitEffectWithDamage:isCritical:,
            adjustHP: with negative damage, and crashUnit: if destroyed;
          - on miss: showEvadeEffect only.

        This is not a Battle scene, does not call Battle.applyAttackResult,
        does not award EXP / kill count, and does not consume weapon resources.
        The outer area caller's single Unit.usedWeapon: remains a separate
        post-loop step. All visual requests and native waits remain headless.
        """
        if not isinstance(attacker_unit_name, str) or not attacker_unit_name:
            raise ValueError("generic event-area attacker Unit name is unknown")
        if not isinstance(target_unit_name, str) or not target_unit_name:
            raise ValueError("generic event-area target Unit name is unknown")
        if attacker_unit_name == target_unit_name:
            raise ValueError("generic event-area target selection excludes the attacker")
        if attacker_unit_name not in self.state.stage.live_units:
            raise ValueError(
                f"generic event-area attacker {attacker_unit_name!r} is not in GameStage.liveUnits"
            )
        if target_unit_name not in self.state.stage.live_units:
            raise ValueError(
                f"generic event-area target {target_unit_name!r} is not in GameStage.liveUnits"
            )
        if attacker_unit_name not in self.state.units:
            raise ValueError(f"generic event-area attacker {attacker_unit_name!r} is not loaded")

        # Preflight the Unit.adjustHP: projection before recording effects.
        # This branch intentionally ignores AttackResult.hp: the native method
        # consumes damage and critical/destroyed flags, then calls adjustHP:.
        hp_application = prepare_event_area_target_hp_application(
            self.state, target_unit_name, result
        )
        critical = result.critical if isinstance(result.critical, bool) else None
        destroyed = (
            hp_application.destroyed if hp_application.hit
            else (result.destroyed if isinstance(result.destroyed, bool) else None)
        )
        kill_event = None

        if hp_application.hit:
            assert hp_application.damage is not None
            assert critical is not None
            self.state.scene_events.append({
                "type": "unit_formation_dismiss_requested",
                "method": "dismissFormationOfUnit:",
                "unit": target_unit_name,
                "rendered": False,
            })
            self.state.scene_events.append({
                "type": "event_area_hit_effect_requested",
                "method": "showHitEffectWithDamage:isCritical:",
                "unit": target_unit_name,
                "damage": hp_application.damage,
                "critical": critical,
                "rendered": False,
                "wait_simulated": False,
            })
            commit_event_area_target_hp_application(self.state, hp_application)
            native_delta = (-hp_application.damage) & 0xFFFFFFFF
            if native_delta & 0x80000000:
                native_delta -= 0x100000000
            self.state.scene_events.append({
                "type": "unit_hp_adjusted",
                "method": "adjustHP:",
                "unit": target_unit_name,
                "delta": native_delta,
                "before": hp_application.hp_before,
                "after": hp_application.hp_after,
            })
            if hp_application.destroyed:
                kill_event = self.process_kill_with_subject_object(
                    document, attacker_unit_name, target_unit_name
                )
        else:
            self.state.scene_events.append({
                "type": "event_area_evade_effect_requested",
                "method": "showEvadeEffect",
                "unit": target_unit_name,
                "rendered": False,
                "wait_simulated": False,
            })

        return GenericEventAreaTargetReport(
            attacker_unit_name=attacker_unit_name,
            target_unit_name=target_unit_name,
            hit=hp_application.hit,
            critical=critical,
            destroyed=destroyed,
            damage=hp_application.damage,
            defender_hp_before=hp_application.hp_before,
            defender_hp_after=hp_application.hp_after,
            kill_event=kill_event,
        )

    def add_temp_item(self, item_name: str, item_id: int | None = None) -> bool:
        """Mirror GameStage.addTempItem: for the returned stored Item.

        GameStage.tempItemBag is an NSCountedSet. The native method adds every
        consumable occurrence, but checks containsObject: first for equipment
        so an equipment item is present at most once. addAcquiredItem: is a UI
        notification; this headless implementation records the request only.
        """
        if not isinstance(item_name, str) or not item_name:
            raise ValueError("temporary item name must be non-empty")
        resolved_id = find_item_id(item_name)
        if resolved_id is None:
            raise ValueError(f"temporary item {item_name!r} has no native ItemInfo ID")
        if item_id is not None:
            if (
                isinstance(item_id, bool)
                or not isinstance(item_id, int)
                or item_id != resolved_id
            ):
                raise ValueError("temporary item name and native ItemInfo ID disagree")
        equipment = is_equipment_item(resolved_id)
        if equipment and item_name in self.state.stage.temp_item_bag:
            self.state.scene_events.append({
                "type": "temporary_item_duplicate_ignored",
                "item": item_name,
                "item_id": resolved_id,
            })
            return False
        self.state.stage.temp_item_bag.append(item_name)
        self.state.scene_events.append({
            "type": "temporary_item_added",
            "item": item_name,
            "item_id": resolved_id,
            "equipment": equipment,
            "count": self.state.stage.temp_item_bag.count(item_name),
        })
        self.state.scene_events.append({
            "type": "native_effect_requested",
            "method": "addAcquiredItem:",
            "item": item_name,
        })
        return True

    def add_temp_item_from_kill(self, report: KillEventReport) -> bool:
        """Apply the later Battle.finishBattle addTempItem: call for a kill result."""
        if not isinstance(report, KillEventReport):
            raise ValueError("report must be a KillEventReport")
        if report.returned_item_name is None:
            return False
        return self.add_temp_item(report.returned_item_name, report.returned_item_id)




    def produce_generic_area_attack_results(
        self,
        field_grid: FieldTypeGrid,
        rolls_by_target: dict[str, tuple[int, int | None]],
        *,
        aim_selection: NativeAIAreaAimSelection | None = None,
    ) -> GenericAreaAttackProductionReport:
        """Mirror genericAreaAttackByUnit:weapon:isEvent:damage: for isEvent=NO.

        The caller's aimAreaAttackByAI:target:nil result may be supplied as
        aim_selection; direct generic-area callers can omit it and let this
        helper perform the nil-target aim search itself. The generic method
        snapshots liveUnits, skips activeUnit, tests each cell against the
        selected shape, builds one AttackResult per target and queues its
        copied 0x30-byte record. Weapon resources are spent by the enclosing
        areaAttack or areaAttackByAI wrapper, not by this target loop.
        """
        attacker_name = self.state.stage.active_unit
        if not isinstance(attacker_name, str) or not attacker_name:
            raise ValueError("GameStage.activeUnit is unknown during generic area attack")
        weapon_index = self.state.stage.active_weapon
        if isinstance(weapon_index, bool) or not isinstance(weapon_index, int):
            raise ValueError("GameStage.activeWeapon is unresolved for generic area attack")
        selection = unit_area_weapon_selection(self.state, attacker_name)
        if selection.weapon_index != weapon_index:
            raise ValueError("GameStage.activeWeapon does not match Unit.areaWeaponIndex")
        area_id = selection.area_weapon_id
        if area_id == 0:
            raise ValueError("generic non-event producer does not accept Arch Thunder ID0")
        shape = resolve_mass_attack_area_shape(area_id)
        if not 1 <= area_id <= 6:
            raise ValueError(
                f"generic non-event area producer does not support areaWeaponId {area_id}"
            )
        if not isinstance(rolls_by_target, dict):
            raise ValueError("generic area rolls must map target Unit names to (hit, critical) pairs")

        if aim_selection is None:
            aim_selection = select_ai_area_attack_aim_point(
                self.state,
                attacker_name,
                area_id,
                field_grid=field_grid,
            )
        elif (
            aim_selection.attacker_unit_name != attacker_name
            or aim_selection.area_weapon_id != area_id
            or not aim_selection.selected
        ):
            raise ValueError(
                "provided AI area aim selection does not match the active Unit/weapon or was not selected"
            )
        target_selection = select_ai_area_attack_targets(self.state, aim_selection)
        target_names = tuple(target.unit_name for target in target_selection.targets)
        if set(rolls_by_target) != set(target_names):
            missing = sorted(set(target_names) - set(rolls_by_target))
            extra = sorted(set(rolls_by_target) - set(target_names))
            raise ValueError(
                f"generic AI area rolls must exactly match selected targets "
                f"(missing={missing}, extra={extra})"
            )

        produced: list[tuple[str, int, AttackResult, AreaAttackResultRecord]] = []
        for target in target_selection.targets:
            rolls = rolls_by_target[target.unit_name]
            if not isinstance(rolls, tuple) or len(rolls) != 2:
                raise ValueError(
                    f"generic AI area target {target.unit_name!r} requires (hit, critical) rolls"
                )
            hit_roll, critical_roll = rolls
            if (
                isinstance(hit_roll, bool) or not isinstance(hit_roll, int)
                or not 0 <= hit_roll < 100
            ):
                raise ValueError(
                    f"generic AI area target {target.unit_name!r} hit roll must be in 0..99"
                )
            if critical_roll is not None and (
                isinstance(critical_roll, bool) or not isinstance(critical_roll, int)
                or not 0 <= critical_roll < 100
            ):
                raise ValueError(
                    f"generic AI area target {target.unit_name!r} critical roll must be in 0..99"
                )
            result = area_attack_result_with_weapon(
                self.state,
                attacker_name,
                target.unit_name,
                weapon_index,
                field_grid,
                hit_die_roll=hit_roll,
                critical_die_roll=critical_roll,
            )
            record = make_area_attack_result_record(target.unit_name, result)
            produced.append((
                target.unit_name,
                target.distance_from_attacker,
                result,
                record,
            ))

        queued: list[ArchThunderProducedTarget] = []
        for target_name, distance, result, _prevalidated_record in produced:
            record = self.queue_area_attack_result(target_name, result)
            queued.append(ArchThunderProducedTarget(
                unit_name=target_name,
                distance=distance,
                result=result,
                record=record,
            ))
        self.state.scene_events.append({
            "type": "generic_area_attack_results_produced",
            "method": "-[GameStage genericAreaAttackByUnit:weapon:isEvent:damage:]",
            "attacker": attacker_name,
            "area_weapon_id": area_id,
            "area_class_name": shape.class_name,
            "aim_point": {"x": aim_selection.aim_point.x, "y": aim_selection.aim_point.y},
            "gain": aim_selection.gain,
            "candidate_points_tested": aim_selection.candidate_points_tested,
            "queued_target_count": len(queued),
            "target_order": [target.unit_name for target in queued],
            "is_event": False,
        })
        return GenericAreaAttackProductionReport(
            attacker_unit_name=attacker_name,
            area_weapon_id=area_id,
            area_class_name=shape.class_name,
            aim_point=aim_selection.aim_point,
            area_reach=aim_selection.reach,
            gain=aim_selection.gain,
            candidate_points_tested=aim_selection.candidate_points_tested,
            targets=tuple(queued),
        )

    def produce_player_mass_attack_results(
        self,
        field_grid: FieldTypeGrid,
        rolls_by_target: dict[str, tuple[int, int | None]],
        *,
        attack_area: AttackAreaState,
    ) -> GenericAreaAttackProductionReport:
        """Produce player MassAttack results from the selected MapEffectView area.

        This deliberately bypasses aimAreaAttackByAI:target:nil. The selected
        AttackArea already owns its origin, aim point, shape and reach.
        """
        attacker_name = self.state.stage.active_unit
        if not isinstance(attacker_name, str) or not attacker_name:
            raise ValueError("GameStage.activeUnit is unknown during player area attack")
        active_weapon = self.state.stage.active_weapon
        if isinstance(active_weapon, bool) or not isinstance(active_weapon, int):
            raise ValueError("GameStage.activeWeapon is unresolved during player area attack")
        weapon_selection = unit_area_weapon_selection(self.state, attacker_name)
        if weapon_selection.weapon_index != active_weapon:
            raise ValueError("GameStage.activeWeapon does not match Unit.areaWeaponIndex")
        if not isinstance(attack_area, AttackAreaState):
            raise ValueError("player generic area producer requires selected AttackAreaState")
        if (
            attack_area.attacker_unit_name != attacker_name
            or attack_area.weapon_index != active_weapon
            or attack_area.area_weapon_id != weapon_selection.area_weapon_id
        ):
            raise ValueError("selected AttackArea does not match active Unit/weapon")
        if not isinstance(rolls_by_target, dict):
            raise ValueError("player area rolls must map target Unit names to (hit, critical) pairs")

        target_selection: NativePlayerAreaTargetSelection = select_player_area_attack_targets(
            self.state, attack_area
        )
        target_names = target_selection.target_unit_names
        if set(rolls_by_target) != set(target_names):
            missing = sorted(set(target_names) - set(rolls_by_target))
            extra = sorted(set(rolls_by_target) - set(target_names))
            raise ValueError(
                f"player area rolls must exactly match selected AttackArea targets "
                f"(missing={missing}, extra={extra})"
            )

        produced: list[tuple[str, AttackResult, AreaAttackResultRecord]] = []
        for target_name in target_names:
            rolls = rolls_by_target[target_name]
            if not isinstance(rolls, tuple) or len(rolls) != 2:
                raise ValueError(
                    f"player area target {target_name!r} requires (hit, critical) rolls"
                )
            hit_roll, critical_roll = rolls
            if (
                isinstance(hit_roll, bool) or not isinstance(hit_roll, int)
                or not 0 <= hit_roll < 100
            ):
                raise ValueError(
                    f"player area target {target_name!r} hit roll must be in 0..99"
                )
            if critical_roll is not None and (
                isinstance(critical_roll, bool) or not isinstance(critical_roll, int)
                or not 0 <= critical_roll < 100
            ):
                raise ValueError(
                    f"player area target {target_name!r} critical roll must be in 0..99"
                )
            result = area_attack_result_with_weapon(
                self.state,
                attacker_name,
                target_name,
                active_weapon,
                field_grid,
                hit_die_roll=hit_roll,
                critical_die_roll=critical_roll,
            )
            record = make_area_attack_result_record(target_name, result)
            produced.append((target_name, result, record))

        queued: list[ArchThunderProducedTarget] = []
        for target_name, result, _record in produced:
            record = self.queue_area_attack_result(target_name, result)
            target = self.state.units[target_name]
            assert target.cell_position is not None
            distance = abs(target.cell_position.x - target_selection.attack_position.x) + abs(
                target.cell_position.y - target_selection.attack_position.y
            )
            queued.append(ArchThunderProducedTarget(
                unit_name=target_name,
                distance=distance,
                result=result,
                record=record,
            ))

        self.state.scene_events.append({
            "type": "player_mass_attack_results_produced",
            "method": "-[GameStage genericAreaAttackByUnit:weapon:isEvent:damage:]",
            "attacker": attacker_name,
            "weapon_index": active_weapon,
            "area_weapon_id": target_selection.area_weapon_id,
            "area_class_name": target_selection.area_class_name,
            "aim_point": {
                "x": target_selection.aim_point.x,
                "y": target_selection.aim_point.y,
            },
            "reach": target_selection.reach,
            "aim_source": "MapEffectView.massAttackArea.attackArea",
            "queued_target_count": len(queued),
            "target_order": [target.unit_name for target in queued],
            "is_event": False,
        })
        return GenericAreaAttackProductionReport(
            attacker_unit_name=attacker_name,
            area_weapon_id=target_selection.area_weapon_id,
            area_class_name=target_selection.area_class_name,
            aim_point=target_selection.aim_point,
            area_reach=target_selection.reach,
            gain=None,
            candidate_points_tested=0,
            targets=tuple(queued),
        )

    def execute_area_attack_by_ai(
        self,
        field_grid: FieldTypeGrid,
        rolls_by_target: dict[str, tuple[int, int | None]],
        *,
        aim_selection: NativeAIAreaAimSelection,
    ) -> NonPlayerAIAreaAttackExecutionReport:
        """Mirror GameStage.areaAttackByAI:isEvent:damage: for non-event AI.

        Native method order (IMP 0x178bd):
        1. Request FieldMapScreen.showAreaAttackSceneByUnit:.
        2. Read Unit.areaWeaponIndex (the runNonPlayerTurn caller has already
           stored the expected index in GameStage.activeWeapon).
        3. Call genericAreaAttackByUnit:weapon:isEvent:damage: with isEvent=NO
           and damage=0; that method builds/queues each live target result.
        4. Call Unit.usedWeapon: once after the complete target loop.

        Unlike GameStage.areaAttack, this AI wrapper does not save the Player
        Pilot, set didAttack, clear attackArea, or signal turnFinishedCondition.
        The surrounding runNonPlayerTurn caller performs didAttack and the
        turn-finished signal after this method returns.
        """
        stage = self.state.stage
        active_name = stage.active_unit
        if not isinstance(active_name, str) or not active_name:
            raise ValueError("GameStage.activeUnit is unknown during areaAttackByAI")
        active_unit = self.state.units.get(active_name)
        if active_unit is None:
            raise ValueError(f"GameStage.activeUnit {active_name!r} is not loaded")
        weapon_index = stage.active_weapon
        if isinstance(weapon_index, bool) or not isinstance(weapon_index, int):
            raise ValueError("GameStage.activeWeapon must be set by runNonPlayerTurn before areaAttackByAI")
        if stage.area_attack_resources_consumed:
            raise ValueError("previous area-attack resource handoff has not been finalized")
        if stage.area_attack_results:
            raise ValueError("GameStage.areaAttackResults must be empty before areaAttackByAI")
        if stage.turn_finished_condition_signaled:
            raise ValueError("turnFinishedCondition must be unsignaled before areaAttackByAI")

        # First native side effect in this wrapper: request the area scene.
        self.state.scene_events.append({
            "type": "area_attack_scene_requested",
            "method": "FieldMapScreen.showAreaAttackSceneByUnit:",
            "unit": active_name,
            "weapon_index": weapon_index,
            "rendered": False,
            "blocking_wait_simulated": False,
            "source": "GameStage.areaAttackByAI",
        })

        # The wrapper re-reads areaWeaponIndex after the scene request.
        selection = unit_area_weapon_selection(self.state, active_name)
        self.state.scene_events.append({
            "type": "ai_area_attack_weapon_index_read",
            "method": "Unit.areaWeaponIndex",
            "unit": active_name,
            "weapon_index": selection.weapon_index,
            "area_weapon_id": selection.area_weapon_id,
            "source": "GameStage.areaAttackByAI",
        })
        if selection.weapon_index != weapon_index:
            raise ValueError(
                "GameStage.activeWeapon does not match the wrapper's Unit.areaWeaponIndex"
            )
        if not 1 <= selection.area_weapon_id <= 6:
            raise ValueError(
                f"AI generic area wrapper does not support areaWeaponId {selection.area_weapon_id}"
            )

        preview_state = deepcopy(self.state)
        preview_resources = use_weapon_resources(
            preview_state, active_name, weapon_index
        )

        producer = self.produce_generic_area_attack_results(
            field_grid,
            rolls_by_target,
            aim_selection=aim_selection,
        )
        resources = use_weapon_resources(self.state, active_name, weapon_index)
        if resources != preview_resources:
            raise AssertionError(
                "Unit.usedWeapon: result changed after AI area-result producer preflight"
            )

        stage.area_attack_resources_consumed = True
        stage.area_attack_resource_unit = active_name
        stage.area_attack_resource_weapon = weapon_index
        self.state.scene_events.append({
            "type": "area_attack_weapon_resources_consumed",
            "method": "Unit.usedWeapon:",
            "unit": resources.unit_name,
            "weapon_index": resources.weapon_index,
            "weapon": resources.weapon_name,
            "ammo_before": resources.ammo_before,
            "ammo_after": resources.ammo_after,
            "energy_before": resources.energy_before,
            "energy_cost": resources.energy_cost,
            "energy_after": resources.energy_after,
            "will_power_change_delta": resources.will_power_change_delta,
            "source": "GameStage.areaAttackByAI",
        })
        self.state.scene_events.append({
            "type": "ai_area_attack_wrapper_completed",
            "method": "GameStage.areaAttackByAI:isEvent:damage:",
            "unit": active_name,
            "weapon_index": weapon_index,
            "area_weapon_id": selection.area_weapon_id,
            "is_event": False,
            "damage_argument": 0,
            "queued_target_count": len(producer.targets),
            "did_attack_set_by_wrapper": False,
            "turn_finished_signaled_by_wrapper": False,
        })
        return NonPlayerAIAreaAttackExecutionReport(
            active_unit_name=active_name,
            weapon_index=weapon_index,
            area_weapon_id=selection.area_weapon_id,
            producer=producer,
            resources=resources,
            presentation_requested=True,
            area_results_queued=len(producer.targets),
        )

    def area_attack(
        self,
        field_grid: Any,
        rolls_by_target: dict[str, tuple[int, int | None]],
    ) -> AreaAttackTurnReport:
        """Mirror the supported native branches of GameStage.areaAttack.

        Native caller order at ARMv7 0x17a80:
          1. Read activeUnit.pilot.isPlayerControlled; save a non-player Pilot
             through FieldMapScreen.savePlayerPilot:.
          2. Read Unit.areaWeaponIndex and store it as GameStage.activeWeapon.
          3. Request showAreaAttackSceneByUnit:.
          4. Branch on areaWeaponId: ID0 runs the dedicated Arch Thunder
             producer; generic IDs1..6 use the player's selected
             MapEffectView AttackArea when the active Pilot is player-controlled,
             and the reconstructed nil-target aim search for the non-player
             active-turn caller. Both queue copied 0x30-byte AttackResults.
          5. Call activeUnit.usedWeapon:activeWeapon exactly once after the
             selected producer has returned.
          6. Set didAttack, clear attackArea, then signal turnFinishedCondition.

        The non-rendered FieldMapScreen request does not simulate waits or
        animation. Rolls are injected for deterministic headless replays.
        Hecatomb ID7 fails closed because its native shape factory returns nil.
        The runNonPlayerTurn callback that chooses and invokes this path is
        still a recorded request, not executed AI.
        """
        stage = self.state.stage
        active_name = stage.active_unit
        if not isinstance(active_name, str) or not active_name:
            raise ValueError("GameStage.activeUnit is unknown during areaAttack")
        active_unit = self.state.units.get(active_name)
        if active_unit is None:
            raise ValueError(f"GameStage.activeUnit {active_name!r} is not loaded")
        if stage.area_attack_resources_consumed:
            raise ValueError(
                "the previous GameStage.areaAttack resource step has not been finalized"
            )
        if stage.area_attack_results:
            raise ValueError(
                "GameStage.areaAttackResults must be empty before a new areaAttack"
            )
        if stage.turn_finished_condition_signaled:
            raise ValueError(
                "turnFinishedCondition must be reset before a new GameStage.areaAttack"
            )

        pilot_name = active_unit.pilot_name
        active_pilot = None
        if pilot_name is not None:
            active_pilot = self.state.pilots.get(pilot_name)
            if active_pilot is None:
                raise ValueError(
                    f"active Unit {active_name!r} references unloaded Pilot {pilot_name!r}"
                )
            if type(active_pilot.player_controlled) is not bool:
                raise ValueError(
                    f"Pilot {pilot_name!r}.player_controlled is unresolved during areaAttack"
                )
            player_controlled = active_pilot.player_controlled
        else:
            # Objective-C nil-message behavior: [nil isPlayerControlled] is NO.
            player_controlled = False

        selection: NativeAreaWeaponSelection = unit_area_weapon_selection(
            self.state, active_name
        )
        stage.active_weapon = selection.weapon_index
        self.state.scene_events.append({
            "type": "area_attack_weapon_selected",
            "method": "Unit.areaWeaponIndex",
            "unit": active_name,
            "weapon_index": selection.weapon_index,
            "weapon_name": selection.weapon_name,
            "area_weapon_id": selection.area_weapon_id,
            "native_area_marker": selection.native_area_marker,
        })
        if selection.weapon_index < 0:
            raise ValueError(
                f"active Unit {active_name!r} has no native area weapon"
            )

        player_save_requested = not player_controlled
        if player_save_requested:
            self.state.scene_events.append({
                "type": "player_pilot_save_requested",
                "method": "FieldMapScreen.savePlayerPilot:",
                "pilot": pilot_name,
                "rendered": False,
            })

        # Native showAreaAttackSceneByUnit: occurs after activeWeapon is set,
        # before areaWeaponId selects the Arch Thunder/generic path.
        self.state.scene_events.append({
            "type": "area_attack_scene_requested",
            "method": "FieldMapScreen.showAreaAttackSceneByUnit:",
            "unit": active_name,
            "weapon_index": selection.weapon_index,
            "rendered": False,
            "blocking_wait_simulated": False,
        })
        if not isinstance(rolls_by_target, dict):
            raise ValueError("area-attack rolls must map target Unit names to deterministic dice")
        # Validate Unit.usedWeapon: inputs on a private copy before target
        # records are queued. Native resource mutation occurs after the entire
        # per-target result producer returns.
        resource_preview_state = deepcopy(self.state)
        preview_resources = use_weapon_resources(
            resource_preview_state, active_name, selection.weapon_index
        )

        if selection.area_weapon_id == 0:
            if selection.weapon_index != 5:
                raise ValueError(
                    "areaWeaponId 0 is only reconstructed for Tianerx Optimus Arch Thunder index 5"
                )
            producer = self.produce_arch_thunder_attack_results(
                field_grid, rolls_by_target
            )
        elif player_controlled:
            selected_area = stage.attack_area
            if not isinstance(selected_area, AttackAreaState):
                raise ValueError(
                    "player GameStage.areaAttack requires the selected MapEffectView.massAttackArea"
                )
            producer = self.produce_player_mass_attack_results(
                field_grid,
                rolls_by_target,
                attack_area=selected_area,
            )
        else:
            # The non-player caller reaches GameStage.areaAttack with the
            # AI-computed nil-target selection, not a player MapEffectView.
            producer = self.produce_generic_area_attack_results(
                field_grid,
                rolls_by_target,
            )
        resources = use_weapon_resources(
            self.state, active_name, selection.weapon_index
        )
        if resources != preview_resources:
            raise AssertionError(
                "Unit.usedWeapon: result changed after area-result producer preflight"
            )
        stage.area_attack_resources_consumed = True
        stage.area_attack_resource_unit = active_name
        stage.area_attack_resource_weapon = selection.weapon_index
        self.state.scene_events.append({
            "type": "area_attack_weapon_resources_consumed",
            "method": "Unit.usedWeapon:",
            "unit": resources.unit_name,
            "weapon_index": resources.weapon_index,
            "weapon": resources.weapon_name,
            "ammo_before": resources.ammo_before,
            "ammo_after": resources.ammo_after,
            "energy_before": resources.energy_before,
            "energy_cost": resources.energy_cost,
            "energy_after": resources.energy_after,
            "will_power_change_delta": resources.will_power_change_delta,
        })

        did_attack_before = stage.did_attack
        stage.did_attack = True
        self.state.scene_events.append({
            "type": "area_attack_did_attack_set",
            "method": "GameStage.didAttack",
            "before": did_attack_before,
            "after": True,
        })
        stage.attack_area = None
        self.state.scene_events.append({
            "type": "area_attack_selection_cleared",
            "method": "setAttackArea:nil",
        })
        stage.turn_finished_condition_signaled = True
        self.state.scene_events.append({
            "type": "turn_finished_condition_signaled",
            "method": "signalTurnFinished",
            "source": "GameStage.areaAttack",
        })
        return AreaAttackTurnReport(
            active_unit_name=active_name,
            pilot_name=pilot_name,
            player_controlled=player_controlled,
            weapon_index=selection.weapon_index,
            area_weapon_id=selection.area_weapon_id,
            producer=producer,
            resources=resources,
            did_attack_set=stage.did_attack is True,
            attack_area_cleared=stage.attack_area is None,
            turn_finished_condition_signaled=stage.turn_finished_condition_signaled,
            player_pilot_save_requested=player_save_requested,
        )

    def set_arch_thunder_aim_point(self, aim_point: Position) -> None:
        """Mirror +[Unit setArchThunderAimPoint:] at ARMv7 0x0e014.

        The original stores a class-global CGPoint in _archThunderAimPoint;
        this is not a GameStage.focusCell or a per-Unit property.
        """
        if not isinstance(aim_point, Position):
            raise ValueError("Arch Thunder aim point must be a Position record")
        self.state.arch_thunder_aim_point = aim_point
        self.state.scene_events.append({
            "type": "arch_thunder_aim_point_set",
            "method": "+[Unit setArchThunderAimPoint:]",
            "aim_point": {"x": aim_point.x, "y": aim_point.y},
        })

    def produce_arch_thunder_attack_results(
        self,
        field_grid: Any,
        rolls_by_target: dict[str, tuple[int, int | None]],
    ) -> ArchThunderAttackProductionReport:
        """Mirror GameStage.archThunderAttack's per-live-Unit result producer.

        The native method reads activeUnit and focusCell, copies focusCell to
        the class-global Unit.archThunderAimPoint, reads activeWeapon and the
        attacker's archThunderAttackRange, and walks a snapshot of liveUnits in
        current order. It excludes the attacker, selects every Unit within
        Manhattan range (without a faction filter), calls
        Unit.areaAttackResultWithWeapon:againstUnit: for each selected target,
        and stores the returned 0x30-byte result through
        GameStage.areaAttackResult:withUnit:.

        Rolls are injected per target for deterministic tests; the game binary
        uses DLRollDice(100) for hit and (only after a hit) critical. All
        results are built and validated before the first queue mutation so an
        unknown target roll cannot leave a partial areaAttackResults set.
        """
        attacker_name = self.state.stage.active_unit
        if not isinstance(attacker_name, str) or not attacker_name:
            raise ValueError("GameStage.activeUnit is unknown during Arch Thunder attack")
        # GameStage.archThunderAttack reads GameStage.fieldScreen.focusCell.
        # FieldMapScreen owns the CGPoint; it is not a GameStage focusCell ivar.
        focus_cell = self.state.field_screen_focus_cell
        if not isinstance(focus_cell, Position):
            raise ValueError(
                "GameStage.fieldScreen.focusCell is unresolved for archThunderAttack"
            )
        if self.state.map_controller_focus_cell != focus_cell:
            raise ValueError(
                "MapUiController.focusCell disagrees with GameStage.fieldScreen.focusCell"
            )
        self.set_arch_thunder_aim_point(focus_cell)
        aim_point = self.state.arch_thunder_aim_point
        if not isinstance(aim_point, Position):
            raise ValueError(
                "Arch Thunder class-global aim point was not initialized by focusCell"
            )
        weapon_index = self.state.stage.active_weapon
        if (
            isinstance(weapon_index, bool)
            or not isinstance(weapon_index, int)
            or weapon_index != 5
        ):
            raise ValueError(
                f"GameStage.activeWeapon must be Arch Thunder index 5, got {weapon_index!r}"
            )
        if not isinstance(rolls_by_target, dict):
            raise ValueError("rolls_by_target must map each selected Unit to deterministic dice")

        selection: ArchThunderTargetSelection = select_arch_thunder_targets(
            self.state, attacker_name, aim_point
        )
        produced: list[tuple[str, int, AttackResult, AreaAttackResultRecord]] = []
        for target in selection.targets:
            rolls = rolls_by_target.get(target.unit_name)
            if (
                not isinstance(rolls, tuple)
                or len(rolls) != 2
            ):
                raise ValueError(
                    f"Arch Thunder target {target.unit_name!r} has no (hit, critical) roll pair"
                )
            hit_roll, critical_roll = rolls
            if (
                isinstance(hit_roll, bool)
                or not isinstance(hit_roll, int)
                or not 0 <= hit_roll < 100
            ):
                raise ValueError(
                    f"Arch Thunder target {target.unit_name!r} hit roll must be in 0..99"
                )
            if critical_roll is not None and (
                isinstance(critical_roll, bool)
                or not isinstance(critical_roll, int)
                or not 0 <= critical_roll < 100
            ):
                raise ValueError(
                    f"Arch Thunder target {target.unit_name!r} critical roll must be in 0..99"
                )
            result = area_attack_result_with_weapon(
                self.state,
                attacker_name,
                target.unit_name,
                weapon_index,
                field_grid,
                hit_die_roll=hit_roll,
                critical_die_roll=critical_roll,
                aim_point=aim_point,
            )
            record = make_area_attack_result_record(target.unit_name, result)
            produced.append((target.unit_name, target.distance, result, record))

        self.state.scene_events.append({
            "type": "arch_thunder_attack_started",
            "method": "-[GameStage archThunderAttack]",
            "attacker": attacker_name,
            "aim_point": {"x": aim_point.x, "y": aim_point.y},
            "aim_source": "GameStage.fieldScreen.focusCell",
            "attack_range": selection.attack_range,
            "selected_target_count": len(produced),
        })
        queued: list[ArchThunderProducedTarget] = []
        for target_name, distance, result, _prevalidated_record in produced:
            # Use the same public queue path used by external headless fixtures;
            # it takes a fresh immutable 0x30-byte NSData-equivalent snapshot.
            record = self.queue_area_attack_result(target_name, result)
            queued.append(ArchThunderProducedTarget(
                unit_name=target_name,
                distance=distance,
                result=result,
                record=record,
            ))
        self.state.scene_events.append({
            "type": "arch_thunder_attack_results_produced",
            "method": "-[GameStage archThunderAttack]",
            "attacker": attacker_name,
            "queued_target_count": len(queued),
            "target_order": [target.unit_name for target in queued],
        })
        return ArchThunderAttackProductionReport(
            attacker_unit_name=attacker_name,
            aim_point=aim_point,
            attack_range=selection.attack_range,
            targets=tuple(queued),
        )

    def queue_area_attack_result(
        self,
        target_unit_name: str,
        result: AttackResult,
    ) -> AreaAttackResultRecord:
        """Mirror GameStage.areaAttackResult:withUnit: and append its record.

        The original copies all 0x30 bytes into NSData before retaining the
        target Unit reference, so later mutation of the source result is not
        reflected in the queued entry.
        """
        if not isinstance(target_unit_name, str) or not target_unit_name:
            raise ValueError("area-attack target Unit name is unknown")
        if target_unit_name not in self.state.units:
            raise ValueError(f"area-attack target Unit {target_unit_name!r} is not loaded")
        record = make_area_attack_result_record(target_unit_name, result)
        self.state.stage.area_attack_results.append(record)
        self.state.scene_events.append({
            "type": "area_attack_result_queued",
            "method": "areaAttackResult:withUnit:",
            "target": target_unit_name,
            "data_length": len(record.attack_result_data),
            "keys": ["unit", "attackResult"],
        })
        return record

    @staticmethod
    def _area_result_int32(value: object, label: str) -> int:
        if (
            isinstance(value, bool) or not isinstance(value, int)
            or not -(1 << 31) <= value <= (1 << 31) - 1
        ):
            raise ValueError(f"{label} must be a signed 32-bit integer")
        return value

    def process_area_attack_result(
        self,
        document: ScenarioDocument,
        record: AreaAttackResultRecord,
    ) -> AreaAttackTargetReport:
        """Mirror one GameStage.processAreaAttackResult: invocation (0x17928).

        This processes one previously copied 0x30-byte target record. A hit
        dismisses the target's formation and applies Unit.adjustHP:. A kill
        then runs processKillWithSubject:object:, increments the active Pilot's
        kill count, and conditionally grants the returned stored Item. A
        non-kill hit/miss collects its paired scenario event. Finally, one
        adjustWillAfterAttackBy:target:result: call is committed. The result's
        experience word is returned unchanged for finishAreaAttack aggregation.
        """
        result = decode_area_attack_result_record(record)
        attacker_name = self.state.stage.active_unit
        if not isinstance(attacker_name, str) or not attacker_name:
            raise ValueError("GameStage.activeUnit is unknown during area-result processing")
        attacker = self.state.units.get(attacker_name)
        target = self.state.units.get(record.unit_name)
        if attacker is None or target is None:
            missing = attacker_name if attacker is None else record.unit_name
            raise ValueError(f"area-attack result references unloaded Unit {missing!r}")

        damage = self._area_result_int32(result.damage, "AttackResult.damage")
        experience = self._area_result_int32(result.experience, "AttackResult.experience")
        if not isinstance(result.hit, bool):
            raise ValueError("AttackResult.hit flag is unknown")
        if not isinstance(result.destroyed, bool):
            raise ValueError("AttackResult.destroyed flag is unknown")
        if result.damage != 0 and not result.destroyed and not isinstance(result.critical, bool):
            raise ValueError("AttackResult.critical flag is unknown")

        attacker_pilot = None
        if attacker.pilot_name is not None:
            attacker_pilot = self.state.pilots.get(attacker.pilot_name)
            if attacker_pilot is None:
                raise ValueError(
                    f"active Unit {attacker_name!r} references unloaded Pilot {attacker.pilot_name!r}"
                )

        hp_before = None
        hp_after = None
        if result.hit:
            hp_before = self._area_result_int32(
                target.current_hp, f"{target.name}.current_hp"
            )
            # Unit.adjustHP: calls adjustedHP: and stores the clamped result.
            hp_after = self._area_result_int32(
                adjusted_hp(self.state, target.name, self._area_result_int32(
                    -damage if damage != -(1 << 31) else -(1 << 31),
                    "Unit.adjustHP delta",
                )),
                f"{target.name}.adjustedHP",
            )

        kill_count_after = None
        grant_item = False
        if result.hit and result.destroyed and attacker_pilot is not None:
            kill_count_before = self._area_result_int32(
                attacker_pilot.kill_count,
                f"{attacker_pilot.name}.kill_count",
            )
            kill_count_after = (
                ((kill_count_before + 1) & 0xFFFFFFFF)
            )
            if kill_count_after & 0x80000000:
                kill_count_after -= 0x100000000
            if target.stored_item is not None:
                if not isinstance(attacker_pilot.player_controlled, bool):
                    raise ValueError(
                        f"{attacker_pilot.name}.player_controlled is unknown for area kill reward"
                    )
                if attacker_pilot.player_controlled:
                    grant_item = _unit_is_enemy(self.state, target)

        # Preflight the Will branch against the post-kill liveUnits list before
        # any HP/event/collection mutation; commit occurs at native call order.
        will_plan = prepare_area_attack_will_adjustment(
            self.state,
            attacker_name,
            record.unit_name,
            result,
            target_will_be_removed=bool(result.hit and result.destroyed),
        )

        self.state.scene_events.append({
            "type": "area_attack_effect_requested",
            "method": "showEffectWithAttackResultData:",
            "target": target.name,
            "data_length": len(record.attack_result_data),
            "rendered": False,
        })

        kill_event = None
        event_matches: list[dict[str, object]] = []
        temporary_item_name = None
        temporary_item_added = False
        if result.hit:
            self.state.scene_events.append({
                "type": "unit_formation_dismiss_requested",
                "method": "dismissFormationOfUnit:",
                "unit": target.name,
                "rendered": False,
            })
            assert hp_after is not None and hp_before is not None
            target.current_hp = hp_after
            self.state.scene_events.append({
                "type": "unit_hp_adjusted",
                "method": "adjustHP:",
                "unit": target.name,
                "delta": -damage,
                "before": hp_before,
                "after": hp_after,
            })
            if result.destroyed:
                kill_event = self.process_kill_with_subject_object(
                    document, attacker_name, target.name
                )
                if attacker_pilot is not None:
                    assert kill_count_after is not None
                    attacker_pilot.kill_count = kill_count_after
                    self.state.scene_events.append({
                        "type": "pilot_kill_count_incremented",
                        "method": "incrementKillCount",
                        "pilot": attacker_pilot.name,
                        "before": kill_count_before,
                        "after": kill_count_after,
                    })
                if grant_item and kill_event.returned_item_name is not None:
                    temporary_item_name = kill_event.returned_item_name
                    temporary_item_added = self.add_temp_item(
                        temporary_item_name, kill_event.returned_item_id
                    )
            else:
                event_matches = self.collect_pair_event(
                    "attacked", attacker_name, target.name
                )
        else:
            event_matches = self.collect_pair_event(
                "missed", attacker_name, target.name
            )

        will_adjustment = commit_area_attack_will_adjustment(will_plan)
        self.state.scene_events.append({
            "type": "area_attack_will_adjusted",
            "method": "adjustWillAfterAttackBy:target:result:",
            "attacker": attacker_name,
            "target": target.name,
            "destroyed": result.destroyed,
            "trigger_indices": [
                application.trigger_index
                for application in will_adjustment.applications
            ],
        })
        return AreaAttackTargetReport(
            attacker_unit_name=attacker_name,
            target_unit_name=target.name,
            hit=result.hit,
            destroyed=result.destroyed,
            damage=damage,
            experience=experience,
            defender_hp_before=hp_before,
            defender_hp_after=hp_after,
            kill_event=kill_event,
            event_matches=event_matches,
            temporary_item_name=temporary_item_name,
            temporary_item_added=temporary_item_added,
            will_adjustment=will_adjustment,
        )



    @staticmethod
    def _area_add_int32(left: int, right: int) -> int:
        value = (left + right) & 0xFFFFFFFF
        return value - 0x100000000 if value & 0x80000000 else value

    def finish_area_attack(
        self,
        document: ScenarioDocument,
    ) -> AreaAttackFinishReport:
        """Mirror the native finishAreaAttack loop and final Pilot cleanup.

        The function consumes the records previously queued by
        areaAttackResult:withUnit:. For each record it calls
        processAreaAttackResult:, adds the returned EXP word with ARM signed
        32-bit wrap, then checks the already-resolved GameStage.isGameOver
        state. An unknown game-over result is fail-closed before any record is
        processed because this method cannot safely decide whether to continue.

        After the enumeration (including a native game-over early stop), the
        original clears only the active Unit Pilot's pending Will delta, calls
        Pilot.addExperience: once with the aggregate, requests the experience
        display for a player-controlled Pilot, calls Pilot.battlePPUsed, and
        finally removes all areaAttackResults. The actual blocking/presentation
        work remains represented as scene-event requests only.
        """
        records = list(self.state.stage.area_attack_results)
        active_name = self.state.stage.active_unit
        active_unit = self.state.units.get(active_name) if isinstance(active_name, str) else None
        if records and active_unit is None:
            raise ValueError("GameStage.activeUnit is required while area results are queued")
        if records and not isinstance(self.state.stage.is_game_over, bool):
            return AreaAttackFinishReport(
                active_unit_name=active_name,
                active_pilot_name=None if active_unit is None else active_unit.pilot_name,
                processed_targets=[],
                total_experience_before_pilot=0,
                experience_application=None,
                will_power_change_before_clear=None,
                will_power_change_after_clear=None,
                pp_used_indices=(),
                stopped_for_game_over=False,
                queue_cleared=False,
                completed=False,
                unsupported_reason=(
                    "GameStage.isGameOver is unresolved; area records were left untouched"
                ),
            )

        decoded_records = []
        for record in records:
            decoded = decode_area_attack_result_record(record)
            if record.unit_name not in self.state.units:
                raise ValueError(
                    f"area-attack result target {record.unit_name!r} is not loaded"
                )
            decoded_records.append((record, decoded))

        active_pilot = None
        pilot_name = None
        if active_unit is not None and active_unit.pilot_name is not None:
            pilot_name = active_unit.pilot_name
            active_pilot = self.state.pilots.get(pilot_name)
            if active_pilot is None:
                raise ValueError(
                    f"active Unit {active_unit.name!r} references unloaded Pilot {pilot_name!r}"
                )

        # The native loop only stops after processing a record. If the
        # resolved game-over value is already true, only the first entry can
        # contribute EXP; otherwise the current list is consumed in order.
        expected_count = min(1, len(records)) if records and self.state.stage.is_game_over else len(records)
        expected_total = 0
        for _record, decoded in decoded_records[:expected_count]:
            expected_total = self._area_add_int32(expected_total, self._area_result_int32(
                decoded.experience, "AttackResult.experience"
            ))

        experience_plan = prepare_pilot_experience_gain(
            self.state, pilot_name, expected_total
        )
        pp_used_preview: tuple[int, ...] = ()
        if active_pilot is not None:
            # Preview on a dataclass copy so malformed PP state cannot leave
            # partially processed area records behind.
            pp_used_preview = pilot_battle_pp_used(replace(active_pilot))

        target_reports: list[AreaAttackTargetReport] = []
        total_experience = 0
        stopped_for_game_over = False
        for record, _decoded in decoded_records:
            target_report = self.process_area_attack_result(document, record)
            target_reports.append(target_report)
            total_experience = self._area_add_int32(
                total_experience, target_report.experience
            )
            if self.state.stage.is_game_over is True:
                stopped_for_game_over = True
                break
            if self.state.stage.is_game_over is not False:
                # The original checks after each processed result. If a
                # callback left the condition unresolved, do not process more.
                break

        if total_experience != expected_total:
            experience_plan = prepare_pilot_experience_gain(
                self.state, pilot_name, total_experience
            )

        will_before = None
        will_after = None
        experience_application = None
        pp_indices: tuple[int, ...] = ()
        if active_pilot is not None:
            will_before = self._area_result_int32(
                active_pilot.will_power_change,
                f"{active_pilot.name}.willPowerChange",
            )
            # Unit.clearWillPowerChange sends Pilot.clearWillPowerChange:
            # it resets the pending field; it does not commit it to Will.
            active_pilot.will_power_change = 0
            will_after = active_pilot.will_power_change
            experience_application = commit_pilot_experience_gain(
                self.state, experience_plan
            )
            if active_pilot.player_controlled is True:
                self.state.scene_events.append({
                    "type": "area_attack_experience_display_requested",
                    "method": "FieldMapScreen.setExperience:",
                    "experience": experience_application.gain_after_pp6,
                    "rendered": False,
                })
            elif active_pilot.player_controlled not in (False, None):
                raise ValueError(
                    f"Pilot {active_pilot.name!r}.player_controlled is not a Boolean"
                )
            pp_indices = pilot_battle_pp_used(active_pilot)
            self.state.scene_events.append({
                "type": "area_attack_pp_used",
                "method": "battlePPUsed",
                "pilot": active_pilot.name,
                "cleared_indices": list(pp_indices),
            })
        else:
            experience_application = commit_pilot_experience_gain(
                self.state, experience_plan
            )

        self.state.stage.area_attack_results.clear()
        self.state.scene_events.append({
            "type": "area_attack_results_cleared",
            "method": "removeAllObjects",
            "count": len(records),
            "processed_count": len(target_reports),
        })
        return AreaAttackFinishReport(
            active_unit_name=active_name,
            active_pilot_name=pilot_name,
            processed_targets=target_reports,
            total_experience_before_pilot=total_experience,
            experience_application=experience_application,
            will_power_change_before_clear=will_before,
            will_power_change_after_clear=will_after,
            pp_used_indices=pp_indices,
            stopped_for_game_over=stopped_for_game_over,
            queue_cleared=True,
            completed=True,
        )

    @staticmethod
    def _require_battle_result_flag(result: AttackResult, field_name: str) -> bool:
        if not isinstance(result, AttackResult):
            raise ValueError(f"Battle {field_name} is not a native AttackResult")
        value = getattr(result, field_name)
        if not isinstance(value, bool):
            raise ValueError(f"Battle {field_name}.{field_name} flag is unknown")
        return value

    def process_battle_finish_events(
        self, document: ScenarioDocument
    ) -> BattleFinishEventReport:
        """Mirror the paired event/kill branch in Battle.finishBattle (0x279e4).

        Native branch order:
          1. If the primary AttackResult is destroyed, processKill(attack, opponent).
          2. Otherwise test opponentCountered from counterResult.damage >= 0.
             If the counter result is destroyed, processKill(opponent, attack).
          3. If neither result destroyed, collect attacked/missed for the main
             attack and, when countered, for the reverse counter direction.
          4. Always collect foughtwith(attack, opponent).

        A kill callback performs its native killing -> pre-kill flush ->
        crash/killedUnit -> killed order. This method does not apply HP,
        resources, Pilot EXP, temporary items/will, or later scene-finished
        result application. Those are distinct calls in the native flow.
        """
        battle = self.state.stage.battle
        if not isinstance(battle, BattleState):
            raise ValueError("GameStage has no native Battle state")
        attacker = battle.attack_unit
        opponent = battle.opponent_unit
        if not isinstance(attacker, str) or not attacker:
            raise ValueError("Battle.attackUnit is unknown")
        if not isinstance(opponent, str) or not opponent:
            raise ValueError("Battle.opponentUnit is unknown")
        if attacker not in self.state.units or opponent not in self.state.units:
            raise ValueError("Battle event callback references an unloaded Unit")

        primary = battle.attack_result
        if not isinstance(primary, AttackResult):
            raise ValueError("Battle.attackResult is not a native AttackResult")
        primary_destroyed = self._require_battle_result_flag(primary, "destroyed")

        # Validate every value the selected native branch will read before
        # any event queue or collection is mutated.
        countered = False
        counter_destroyed = False
        primary_hit = False
        counter_hit = False
        if not primary_destroyed:
            counter = battle.counter_result
            if not isinstance(counter, AttackResult):
                raise ValueError("Battle.counterResult is not a native AttackResult")
            counter_damage = counter.damage
            if (
                isinstance(counter_damage, bool)
                or not isinstance(counter_damage, int)
                or not -(1 << 31) <= counter_damage <= (1 << 31) - 1
            ):
                raise ValueError("Battle.counterResult.damage is unknown or not signed 32-bit")
            countered = counter_damage >= 0
            if countered:
                counter_destroyed = self._require_battle_result_flag(
                    counter, "destroyed"
                )
            if not countered or not counter_destroyed:
                primary_hit = self._require_battle_result_flag(primary, "hit")
                if countered:
                    counter_hit = self._require_battle_result_flag(counter, "hit")

        report = BattleFinishEventReport(
            attacker_unit_name=attacker,
            opponent_unit_name=opponent,
            primary_outcome="destroyed" if primary_destroyed else (
                "attacked" if primary_hit else "missed"
            ),
            countered=countered,
            counter_outcome=(
                "destroyed" if counter_destroyed else
                ("attacked" if counter_hit else "missed")
            ) if countered else None,
        )

        if primary_destroyed:
            report.kill_event = self.process_kill_with_subject_object(
                document, attacker, opponent
            )
        elif countered and counter_destroyed:
            report.kill_event = self.process_kill_with_subject_object(
                document, opponent, attacker
            )
        else:
            report.primary_matches = self.collect_pair_event(
                "attacked" if primary_hit else "missed", attacker, opponent
            )
            if countered:
                report.counter_matches = self.collect_pair_event(
                    "attacked" if counter_hit else "missed", opponent, attacker
                )

        # The binary unconditionally collects foughtwith after the preceding
        # destroy/hit/miss branch, retaining the original attacker/opponent order.
        report.fought_matches = self.collect_pair_event(
            "foughtwith", attacker, opponent
        )
        return report

    def resolve_primary_battle_attack(
        self,
        field_grid: object,
        *,
        hit_die_roll: int,
        critical_die_roll: int | None = None,
        counter_weapon: int = -1,
    ) -> PrimaryBattleAttackReport:
        """Compose the ordinary Tianerx primary result builder and usedWeapon:.

        Mirrors the confirmed primary side of Battle.showBattleScene:
        calculate AttackResult first, then call Unit.usedWeapon: on attackUnit.
        Only ordinary Optimus weapons 0..4 are supported by the extracted
        calculation table; Arch Thunder and counter orchestration remain separate.
        """
        battle = self.state.stage.battle
        if not isinstance(battle, BattleState):
            raise ValueError("GameStage has no active native Battle state")
        if battle.primary_weapon_resources_consumed:
            raise ValueError("Battle primary weapon resources were already consumed")
        if not isinstance(battle.attack_unit, str) or not battle.attack_unit:
            raise ValueError("Battle.attackUnit is unknown")
        if not isinstance(battle.opponent_unit, str) or not battle.opponent_unit:
            raise ValueError("Battle.opponentUnit is unknown")
        if isinstance(battle.attack_weapon, bool) or not isinstance(battle.attack_weapon, int):
            raise ValueError("Battle.attackWeapon is unknown")
        if not 0 <= battle.attack_weapon < 5:
            raise ValueError(
                "the ordinary primary attack builder currently supports Optimus weapons 0..4"
            )
        if (
            self.state.stage.active_unit is not None
            and self.state.stage.active_unit != battle.attack_unit
        ):
            raise ValueError("Battle.attackUnit does not match GameStage.activeUnit")

        # attack_result_with_weapon is a pure result builder. Store its 0x30-byte
        # result before the resource-use call, matching the native call order.
        result = attack_result_with_weapon(
            self.state,
            battle.attack_unit,
            battle.opponent_unit,
            battle.attack_weapon,
            field_grid,
            hit_die_roll=hit_die_roll,
            critical_die_roll=critical_die_roll,
            counter_weapon=counter_weapon,
        )
        previous_result = battle.attack_result
        battle.attack_result = result
        result_event = {
            "type": "battle_primary_attack_result_built",
            "method": "attackResultWithWeapon:againstUnit:counterWeapon:",
            "attacker": battle.attack_unit,
            "opponent": battle.opponent_unit,
            "weapon_index": battle.attack_weapon,
            "hit": result.hit,
            "critical": result.critical,
            "damage": result.damage,
            "destroyed": result.destroyed,
        }
        self.state.scene_events.append(result_event)
        try:
            resources = self.consume_primary_battle_weapon_resources()
        except Exception:
            # use_weapon_resources validates before committing, so restoring the
            # result object and removing this uncommitted record preserves state.
            battle.attack_result = previous_result
            self.state.scene_events.pop()
            raise

        return PrimaryBattleAttackReport(
            attacker_unit=battle.attack_unit,
            opponent_unit=battle.opponent_unit,
            weapon_index=battle.attack_weapon,
            hit_die_roll=hit_die_roll,
            critical_die_roll=critical_die_roll,
            result=result,
            resources=resources,
        )

    def consume_primary_battle_weapon_resources(self) -> WeaponResourceUse:
        """Apply Unit.usedWeapon: after Battle.showBattleScene's primary result build.

        Battle.showBattleScene calculates attackResult first, then calls
        Unit.usedWeapon: on attackUnit. The caller must have stored the resolved
        primary AttackResult and the active Battle weapon before this method.
        The helper is deliberately one-shot; it does not calculate the attack.
        """
        battle = self.state.stage.battle
        if not isinstance(battle, BattleState):
            raise ValueError("GameStage has no active native Battle state")
        if type(battle.primary_weapon_resources_consumed) is not bool:
            raise ValueError("Battle primary-resource guard state is unknown")
        if battle.primary_weapon_resources_consumed:
            raise ValueError("Battle primary weapon resources were already consumed")
        if not isinstance(battle.attack_unit, str) or not battle.attack_unit:
            raise ValueError("Battle.attackUnit is unknown")
        if not isinstance(battle.attack_weapon, int) or isinstance(battle.attack_weapon, bool):
            raise ValueError("Battle.attackWeapon is unknown")
        result = battle.attack_result
        if result.damage is None or type(result.hit) is not bool:
            raise ValueError(
                "Battle primary AttackResult must be calculated before Unit.usedWeapon:"
            )
        if (
            self.state.stage.active_unit is not None
            and self.state.stage.active_unit != battle.attack_unit
        ):
            raise ValueError("Battle.attackUnit does not match GameStage.activeUnit")

        # use_weapon_resources preflights ammo/EN/Pilot values before committing.
        report = use_weapon_resources(
            self.state,
            battle.attack_unit,
            battle.attack_weapon,
        )
        battle.primary_weapon_resources_consumed = True
        self.state.scene_events.append({
            "type": "battle_primary_weapon_resources_consumed",
            "method": "Unit.usedWeapon:",
            "unit": report.unit_name,
            "weapon_index": report.weapon_index,
            "weapon": report.weapon_name,
            "ammo_before": report.ammo_before,
            "ammo_after": report.ammo_after,
            "energy_before": report.energy_before,
            "energy_cost": report.energy_cost,
            "energy_after": report.energy_after,
            "will_power_change_delta": report.will_power_change_delta,
        })
        return report

    def resolve_counter_battle_attack(
        self,
        field_grid: object,
        *,
        hit_die_roll: int,
        critical_die_roll: int | None = None,
    ) -> CounterBattleAttackReport | None:
        """Compose the reverse side of Battle.showBattleScene for supported units.

        Native behavior: if the primary AttackResult is destroyed, no counter is
        built. Otherwise a nonnegative GameStage.opponentWeapon selects the
        defender's weapon; Battle builds the reverse AttackResult using
        counterWeapon=-1, then calls Unit.usedWeapon: on the defender.
        The Tianerx Optimus ordinary table (weapon indices 0..4) is the only
        counter table currently reconstructed.
        """
        battle = self.state.stage.battle
        if not isinstance(battle, BattleState):
            raise ValueError("GameStage has no active native Battle state")
        if type(battle.counter_weapon_resources_consumed) is not bool:
            raise ValueError("Battle counter-resource guard state is unknown")
        if battle.counter_weapon_resources_consumed:
            raise ValueError("Battle counter weapon resources were already consumed")
        if not battle.primary_weapon_resources_consumed:
            raise ValueError("primary Unit.usedWeapon: must run before counter resolution")
        primary = battle.attack_result
        if type(primary.destroyed) is not bool:
            raise ValueError("primary AttackResult destroyed state is unknown")
        if primary.destroyed:
            battle.counter_result.damage = -1
            self.state.scene_events.append({
                "type": "battle_counter_skipped",
                "reason": "primary_attack_destroyed_target",
            })
            return None

        opponent_weapon = self.state.stage.opponent_weapon
        if isinstance(opponent_weapon, bool) or not isinstance(opponent_weapon, int):
            raise ValueError("GameStage.opponentWeapon is unknown")
        if opponent_weapon < 0:
            battle.counter_result.damage = -1
            self.state.scene_events.append({
                "type": "battle_counter_skipped",
                "reason": "no_opponent_weapon_selected",
            })
            return None
        if opponent_weapon >= 5:
            raise ValueError(
                "counter attack builder currently supports ordinary Optimus weapons 0..4"
            )
        if not isinstance(battle.opponent_unit, str) or not battle.opponent_unit:
            raise ValueError("Battle.opponentUnit is unknown")
        if not isinstance(battle.attack_unit, str) or not battle.attack_unit:
            raise ValueError("Battle.attackUnit is unknown")
        if (
            self.state.stage.opponent_unit is not None
            and self.state.stage.opponent_unit != battle.opponent_unit
        ):
            raise ValueError("GameStage.opponentUnit and Battle.opponentUnit disagree")

        # The defender becomes the counter-attacker and the original attacker
        # becomes the target. Native Battle.showBattleScene uses counterWeapon=-1.
        result = attack_result_with_weapon(
            self.state,
            battle.opponent_unit,
            battle.attack_unit,
            opponent_weapon,
            field_grid,
            hit_die_roll=hit_die_roll,
            critical_die_roll=critical_die_roll,
            counter_weapon=-1,
        )
        previous_result = battle.counter_result
        battle.counter_result = result
        result_event = {
            "type": "battle_counter_attack_result_built",
            "method": "attackResultWithWeapon:againstUnit:counterWeapon:",
            "attacker": battle.opponent_unit,
            "opponent": battle.attack_unit,
            "weapon_index": opponent_weapon,
            "hit": result.hit,
            "critical": result.critical,
            "damage": result.damage,
            "destroyed": result.destroyed,
        }
        self.state.scene_events.append(result_event)
        try:
            resources = use_weapon_resources(
                self.state,
                battle.opponent_unit,
                opponent_weapon,
            )
        except Exception:
            battle.counter_result = previous_result
            self.state.scene_events.pop()
            raise

        battle.counter_weapon_resources_consumed = True
        self.state.scene_events.append({
            "type": "battle_counter_weapon_resources_consumed",
            "method": "Unit.usedWeapon:",
            "unit": resources.unit_name,
            "weapon_index": resources.weapon_index,
            "weapon": resources.weapon_name,
            "ammo_before": resources.ammo_before,
            "ammo_after": resources.ammo_after,
            "energy_before": resources.energy_before,
            "energy_cost": resources.energy_cost,
            "energy_after": resources.energy_after,
            "will_power_change_delta": resources.will_power_change_delta,
        })
        return CounterBattleAttackReport(
            attacker_unit=battle.opponent_unit,
            opponent_unit=battle.attack_unit,
            weapon_index=opponent_weapon,
            hit_die_roll=hit_die_roll,
            critical_die_roll=critical_die_roll,
            result=result,
            resources=resources,
        )

    def execute_battle_show_battle_scene(
        self,
        field_grid: object,
        *,
        primary_hit_die_roll: int,
        primary_critical_die_roll: int | None = None,
        counter_hit_die_roll: int | None = None,
        counter_critical_die_roll: int | None = None,
    ) -> BattleShowSceneReport:
        """Compose the recovered ordinary Battle.showBattleScene call (0x28989).

        Verified native order:
          1. savePlayerStatus (which persists the active Pilot only when its
             isPlayerControlled getter is true);
          2. attackUnit.attackResultWithWeapon:againstUnit:counterWeapon:
             using GameStage.opponentWeapon as counterWeapon;
          3. store Battle.attackResult, then attackUnit.usedWeapon:;
          4. unless the primary result destroyed the opponent or
             GameStage.opponentWeapon is negative, build the reverse result
             on opponentUnit with counterWeapon=-1, store Battle.counterResult,
             then opponentUnit.usedWeapon:;
          5. call Battle.showBattleAnimation.

        Dice are injected. The battle-screen animation / wait is represented
        as a request only; the later Battle.battleSceneFinished callback is
        exposed separately by finish_battle_scene().
        """
        stage = self.state.stage
        battle = stage.battle
        if not isinstance(battle, BattleState):
            raise ValueError("Battle.showBattleScene requires an active BattleState")
        if battle.is_event is not False:
            raise ValueError("Battle.showBattleScene ordinary path requires Battle.isEvent == NO")
        for label, value in (
            ("Battle.attackUnit", battle.attack_unit),
            ("Battle.opponentUnit", battle.opponent_unit),
        ):
            if not isinstance(value, str) or not value:
                raise ValueError(f"{label} is unresolved")
            if value not in self.state.units:
                raise ValueError(f"{label} {value!r} is not loaded")
        if stage.active_unit != battle.attack_unit:
            raise ValueError("Battle.attackUnit does not match GameStage.activeUnit")
        if stage.opponent_unit != battle.opponent_unit:
            raise ValueError("Battle.opponentUnit does not match GameStage.opponentUnit")
        if stage.active_weapon != battle.attack_weapon:
            raise ValueError("Battle.attackWeapon does not match GameStage.activeWeapon")
        if (
            isinstance(stage.opponent_weapon, bool)
            or not isinstance(stage.opponent_weapon, int)
            or stage.opponent_weapon != battle.counter_weapon
        ):
            raise ValueError(
                "Battle.counterWeapon must match the resolved GameStage.opponentWeapon"
            )
        if battle.primary_weapon_resources_consumed:
            raise ValueError("Battle primary weapon resources were already consumed")
        if battle.counter_weapon_resources_consumed:
            raise ValueError("Battle counter weapon resources were already consumed")

        attacker_name = battle.attack_unit
        opponent_name = battle.opponent_unit
        primary_weapon = battle.attack_weapon
        counter_weapon = battle.counter_weapon
        if isinstance(primary_weapon, bool) or not isinstance(primary_weapon, int):
            raise ValueError("Battle.attackWeapon is unresolved")
        if isinstance(counter_weapon, bool) or not isinstance(counter_weapon, int):
            raise ValueError("Battle.counterWeapon is unresolved")

        attacker = self.state.units[attacker_name]
        player_pilot_save = False
        if attacker.pilot_name is not None:
            pilot = self.state.pilots.get(attacker.pilot_name)
            if pilot is None:
                raise ValueError(
                    f"Battle attackUnit {attacker_name!r} references an unloaded Pilot"
                )
            if type(pilot.player_controlled) is not bool:
                raise ValueError(
                    f"Pilot {pilot.name!r} player-controlled state is unknown"
                )
            player_pilot_save = pilot.player_controlled

        # Preflight the complete primary + optional counter sequence on a
        # detached RuntimeState. An unsupported defender weapon or missing
        # resource value must not leave the attacker's ammo/EN partially spent.
        preview_state = deepcopy(self.state)
        preview_primary = attack_result_with_weapon(
            preview_state,
            attacker_name,
            opponent_name,
            primary_weapon,
            field_grid,
            hit_die_roll=primary_hit_die_roll,
            critical_die_roll=primary_critical_die_roll,
            counter_weapon=counter_weapon,
        )
        preview_primary_resources = use_weapon_resources(
            preview_state,
            attacker_name,
            primary_weapon,
        )

        should_counter = not preview_primary.destroyed and counter_weapon >= 0
        preview_counter = None
        preview_counter_resources = None
        if should_counter:
            if counter_hit_die_roll is None:
                raise ValueError(
                    "counter_hit_die_roll must be supplied when the defender has an opponent weapon"
                )
            preview_counter = attack_result_with_weapon(
                preview_state,
                opponent_name,
                attacker_name,
                counter_weapon,
                field_grid,
                hit_die_roll=counter_hit_die_roll,
                critical_die_roll=counter_critical_die_roll,
                counter_weapon=-1,
            )
            preview_counter_resources = use_weapon_resources(
                preview_state,
                opponent_name,
                counter_weapon,
            )
        elif counter_hit_die_roll is not None or counter_critical_die_roll is not None:
            raise ValueError(
                "counter dice must be omitted when the primary destroys the target "
                "or no opponent weapon was selected"
            )

        self.state.scene_events.append({
            "type": "battle_show_battle_scene_started",
            "method": "Battle.showBattleScene",
            "attacker": attacker_name,
            "opponent": opponent_name,
        })
        self.state.scene_events.append({
            "type": "battle_save_player_status_called",
            "method": "Battle.savePlayerStatus",
            "attacker": attacker_name,
        })
        if player_pilot_save:
            self.state.scene_events.append({
                "type": "field_screen_player_pilot_save_requested",
                "method": "FieldScreen.savePlayerPilot:",
                "pilot": attacker.pilot_name,
                "source": "Battle.savePlayerStatus",
                "persisted": False,
            })

        primary = self.resolve_primary_battle_attack(
            field_grid,
            hit_die_roll=primary_hit_die_roll,
            critical_die_roll=primary_critical_die_roll,
            counter_weapon=counter_weapon,
        )
        if primary.result != preview_primary or primary.resources != preview_primary_resources:
            raise AssertionError("primary Battle.showBattleScene result differs from preflight")

        counter = None
        skipped_reason = None
        if should_counter:
            # At this point the actual primary usedWeapon: has run, matching
            # the native ordering before the reverse AttackResult calculation.
            counter = self.resolve_counter_battle_attack(
                field_grid,
                hit_die_roll=counter_hit_die_roll,
                critical_die_roll=counter_critical_die_roll,
            )
            if counter is None:
                raise AssertionError("preflight selected a counter but runtime skipped it")
            if (
                counter.result != preview_counter
                or counter.resources != preview_counter_resources
            ):
                raise AssertionError("counter Battle.showBattleScene result differs from preflight")
        else:
            self.resolve_counter_battle_attack(
                field_grid,
                hit_die_roll=0,
                critical_die_roll=None,
            )
            skipped_reason = (
                "primary_attack_destroyed_target"
                if preview_primary.destroyed
                else "no_opponent_weapon_selected"
            )

        self.state.scene_events.append({
            "type": "battle_animation_requested",
            "method": "Battle.showBattleAnimation",
            "attacker": attacker_name,
            "opponent": opponent_name,
            "primary_result_ready": True,
            "counter_result_ready": True,
            "rendered": False,
            "battle_scene_finished": False,
        })
        return BattleShowSceneReport(
            attacker_unit=attacker_name,
            opponent_unit=opponent_name,
            player_pilot_save_requested=player_pilot_save,
            primary_attack=primary,
            counter_attack=counter,
            counter_skipped_reason=skipped_reason,
            animation_requested=True,
            awaiting_battle_scene_finish=True,
        )

    def finish_turn_combat_branch(
        self,
        document: ScenarioDocument,
    ) -> FinishTurnCombatExecutionReport | None:
        """Execute the verified GameStage.finishTurn combat branch after signaling.

        GameStage.finishTurn runs after the active Unit's attack path signals
        turnFinishedCondition. It checks didAttack, then activeUnit.isAreaWeapon:
        area weapons go to finishAreaAttack; ordinary weapons message Battle
        with finishBattle. The Arch Thunder caller is GameStage.areaAttack,
        which queues the target records and consumes Unit.usedWeapon: before
        signaling; its resource evidence is held on GameStage, not Battle.
        """
        if not wait_for_turn_finished_signal(self.state):
            return None

        branch_report = select_finish_turn_combat_branch(self.state)
        self.state.scene_events.append({
            "type": "finish_turn_combat_branch_selected",
            "did_attack": branch_report.did_attack,
            "active_unit": branch_report.active_unit,
            "weapon_index": branch_report.weapon_index,
            "weapon": (
                branch_report.weapon_classification.weapon_name
                if branch_report.weapon_classification is not None else None
            ),
            "selector": branch_report.dispatch_selector,
            "supported_here": branch_report.supported_here,
        })

        if not branch_report.did_attack or branch_report.dispatch_selector is None:
            return FinishTurnCombatExecutionReport(
                branch=branch_report,
                resource_costs_verified=False,
            )

        if branch_report.dispatch_selector == "finishAreaAttack":
            stage = self.state.stage
            if not stage.area_attack_resources_consumed:
                reason = (
                    "GameStage.areaAttack Unit.usedWeapon: resource step is missing; "
                    "finishAreaAttack was not dispatched"
                )
                self.state.scene_events.append({
                    "type": "finish_area_attack_not_dispatched",
                    "unit": branch_report.active_unit,
                    "weapon_index": branch_report.weapon_index,
                    "reason": reason,
                })
                return FinishTurnCombatExecutionReport(
                    branch=branch_report,
                    resource_costs_verified=False,
                    unsupported_reason=reason,
                )
            if stage.area_attack_resource_unit != branch_report.active_unit:
                raise ValueError(
                    "GameStage.areaAttack resource Unit does not match finishAreaAttack activeUnit"
                )
            if stage.area_attack_resource_weapon != branch_report.weapon_index:
                raise ValueError(
                    "GameStage.areaAttack resource weapon does not match finishAreaAttack activeWeapon"
                )

            area_report = self.finish_area_attack(document)
            completed_branch = replace(
                branch_report,
                supported_here=area_report.completed,
                unsupported_reason=area_report.unsupported_reason,
            )
            if not area_report.completed:
                self.state.scene_events.append({
                    "type": "finish_area_attack_not_completed",
                    "unit": branch_report.active_unit,
                    "weapon_index": branch_report.weapon_index,
                    "reason": area_report.unsupported_reason,
                })
                return FinishTurnCombatExecutionReport(
                    branch=completed_branch,
                    area_attack_finish=area_report,
                    resource_costs_verified=True,
                    unsupported_reason=area_report.unsupported_reason,
                )

            self.state.scene_events.append({
                "type": "finish_area_attack_completed_from_finish_turn",
                "unit": branch_report.active_unit,
                "weapon_index": branch_report.weapon_index,
                "processed_target_count": len(area_report.processed_targets),
                "experience": area_report.total_experience_before_pilot,
                "stopped_for_game_over": area_report.stopped_for_game_over,
            })
            stage.area_attack_resources_consumed = False
            stage.area_attack_resource_unit = None
            stage.area_attack_resource_weapon = None
            return FinishTurnCombatExecutionReport(
                branch=completed_branch,
                area_attack_finish=area_report,
                resource_costs_verified=True,
            )

        battle = self.state.stage.battle
        if not isinstance(battle, BattleState):
            raise ValueError("GameStage.finishTurn selected finishBattle without a Battle")
        if battle.is_event is True:
            # Event battles do not set didAttack in battleSceneFinished; if the
            # flag is true here, the caller's turn state is inconsistent.
            raise ValueError("event Battle cannot take the ordinary finishBattle branch")
        if battle.attack_unit != branch_report.active_unit:
            raise ValueError(
                "Battle.attackUnit must be the active Unit selected for finishBattle"
            )
        if not battle.primary_weapon_resources_consumed:
            raise ValueError(
                "Battle.showBattleScene Unit.usedWeapon: primary resource step is missing"
            )

        # A nonnegative counterResult means the defender also fired. The reverse
        # Unit.usedWeapon: call/weapon choice remains a separate missing edge.
        if battle.counter_result.damage is None:
            raise ValueError("Battle counter AttackResult damage is unknown")
        if battle.counter_result.damage >= 0:
            if not battle.counter_weapon_resources_consumed:
                reason = (
                    "the reverse-counter AttackResult / Unit.usedWeapon: sequence "
                    "has not been executed"
                )
            else:
                reason = (
                    "counter AttackResult and Unit.usedWeapon: are applied; "
                    "the regular Battle.finishBattle stage transition can proceed"
                )
                finish_report = self.finish_battle(document)
                self.state.scene_events.append({
                    "type": "finish_battle_completed_from_finish_turn",
                    "attacker": battle.attack_unit,
                    "opponent": battle.opponent_unit,
                    "countered": True,
                })
                return FinishTurnCombatExecutionReport(
                    branch=branch_report,
                    battle_finish=finish_report,
                    resource_costs_verified=True,
                )
            self.state.scene_events.append({
                "type": "counter_weapon_resource_step_not_reconstructed",
                "reason": reason,
            })
            return FinishTurnCombatExecutionReport(
                branch=branch_report,
                resource_costs_verified=False,
                unsupported_reason=reason,
            )

        finish_report = self.finish_battle(document)
        self.state.scene_events.append({
            "type": "finish_battle_completed_from_finish_turn",
            "attacker": battle.attack_unit,
            "opponent": battle.opponent_unit,
        })
        return FinishTurnCombatExecutionReport(
            branch=branch_report,
            battle_finish=finish_report,
            resource_costs_verified=True,
        )

    def finish_battle(self, document: ScenarioDocument) -> BattleFinishReport:
        """Run the verified Battle.finishBattle portion in native call order.

        Order from ARMv7 0x279e4..0x27c7c:
          1. event outcome / kill processing and unconditional foughtwith;
          2. player-controlled attacker XP/level selection and optional
             FieldScreen.setExperience: request;
          3. addTempItem: for the stored item returned from the selected kill;
          4. adjustWillAfterAttackBy:target:result: for primary, then counter;
          5. battlePPUsed for attacker/opponent, then consumeTempActPPsCost
             for attacker/opponent.

        This does not execute Battle.battleSceneFinished (HP/actual XP/kill
        result application) or its later GameStage turn-finished signaling.
        Visual crash, acquired-item, and experience animations are recorded as
        requests rather than rendered.
        """
        battle = self.state.stage.battle
        if not isinstance(battle, BattleState):
            raise ValueError("GameStage has no active native Battle state")
        attacker_name = battle.attack_unit
        opponent_name = battle.opponent_unit
        if not isinstance(attacker_name, str) or not attacker_name:
            raise ValueError("Battle.attackUnit is unknown")
        if not isinstance(opponent_name, str) or not opponent_name:
            raise ValueError("Battle.opponentUnit is unknown")

        events = self.process_battle_finish_events(document)
        if not events.completed:
            raise ValueError("Battle.finishBattle event callback did not complete")

        experience = prepare_battle_finish_experience(
            self.state, attacker_name, battle.attack_result, battle.counter_result
        )
        if experience.display_experience is not None:
            self.state.scene_events.append({
                "type": "experience_display_requested",
                "method": "setExperience:",
                "experience": experience.display_experience,
            })

        temporary_item_name = None
        temporary_item_added = False
        if events.kill_event is not None:
            # The native r8 item return is inherited from the main kill branch.
            # A counter-kill returns the counter branch's item in r11 and is
            # promoted to r8 only for a player-controlled original attacker
            # when opponentCountered is true.
            if events.primary_outcome == "destroyed":
                if not (
                    experience.attacker_player_controlled
                    and experience.opponent_countered
                ):
                    temporary_item_name = events.kill_event.returned_item_name
            elif (
                events.counter_outcome == "destroyed"
                and experience.attacker_player_controlled
                and experience.opponent_countered
            ):
                temporary_item_name = events.kill_event.returned_item_name

        if temporary_item_name is not None:
            # Validate the object before recording the native addTempItem call.
            returned_id = events.kill_event.returned_item_id if events.kill_event else None
            temporary_item_added = self.add_temp_item(
                temporary_item_name, returned_id
            )

        will_adjustment = apply_battle_finish_will_adjustments(
            self.state, attacker_name, opponent_name,
            battle.attack_result, battle.counter_result,
        )

        attacker_unit = self.state.units[attacker_name]
        opponent_unit = self.state.units[opponent_name]
        attacker_pilot = (
            self.state.pilots.get(attacker_unit.pilot_name)
            if attacker_unit.pilot_name is not None else None
        )
        opponent_pilot = (
            self.state.pilots.get(opponent_unit.pilot_name)
            if opponent_unit.pilot_name is not None else None
        )
        if attacker_unit.pilot_name is not None and attacker_pilot is None:
            raise ValueError(f"attacking Unit {attacker_name!r} has an unloaded Pilot")
        if opponent_unit.pilot_name is not None and opponent_pilot is None:
            raise ValueError(f"opponent Unit {opponent_name!r} has an unloaded Pilot")
        pp_usage = apply_battle_pilot_pp_usage(attacker_pilot, opponent_pilot)
        return BattleFinishReport(
            events=events,
            experience=experience,
            temporary_item_name=temporary_item_name,
            temporary_item_added=temporary_item_added,
            will_adjustment=will_adjustment,
            pp_usage=pp_usage,
        )

    def finish_turn_before_user_touch(
        self,
        document: ScenarioDocument,
    ) -> FinishTurnBeforeUserTouchReport | None:
        """Execute the verified GameStage.finishTurn path up to user input.

        Native order after turnFinishedCondition is signaled:
          1. finishAreaAttack / Battle.finishBattle when didAttack is set;
          2. active-Unit finish effects (final-cell moved events / PP10,
             idle Will trigger 10, and action-gauge decrement);
          3. prepareWaitingUserTouch, then showTurnResults / Will flush;
          4. stop at waitForUserTouch. The external UI callback must signal
             userTouchCondition before finish_turn_presentation() is called.

        Existing leaves remain the source of truth; this method only connects
        them in native order. It never blocks or fabricates a touch event.
        """
        if not wait_for_turn_finished_signal(self.state):
            return None

        stage = self.state.stage
        if (
            stage.user_touch_wait_prepared is True
            or stage.turn_results_shown is True
            or stage.turn_presentation_completed is True
        ):
            raise ValueError("finishTurn user-touch phase has already been prepared")

        combat = self.finish_turn_combat_branch(document)
        if combat is None:
            return None
        if combat.unsupported_reason is not None or not combat.branch.supported_here:
            reason = combat.unsupported_reason or combat.branch.unsupported_reason or (
                "native finishTurn combat branch is not supported by the headless runtime"
            )
            self.state.scene_events.append({
                "type": "finish_turn_pipeline_stopped",
                "reason": reason,
                "after_combat_branch": True,
                "unit_accounting_applied": False,
                "turn_results_shown": False,
            })
            return FinishTurnBeforeUserTouchReport(
                combat=combat,
                unit_effects=None,
                turn_results=None,
                awaiting_user_touch=False,
                completed=False,
                unsupported_reason=reason,
            )

        unit_effects = self.apply_signaled_finish_turn_accounting()
        if unit_effects is None:
            raise RuntimeError(
                "turnFinishedCondition became unsignaled during finishTurn execution"
            )

        self.prepare_waiting_user_touch()
        turn_results = self.show_turn_results()
        awaiting_user_touch = not self.wait_for_user_touch()
        self.state.scene_events.append({
            "type": "finish_turn_waiting_for_user_touch",
            "method": "waitForUserTouch",
            "condition": "userTouchCondition",
            "blocking_wait_simulated": False,
            "awaiting_user_touch": awaiting_user_touch,
        })
        return FinishTurnBeforeUserTouchReport(
            combat=combat,
            unit_effects=unit_effects,
            turn_results=turn_results,
            awaiting_user_touch=awaiting_user_touch,
            completed=True,
        )

    def prepare_waiting_turn_finished(self) -> None:
        """Mirror GameStage.prepareWaitingTurnFinished / BooleanCondition.prepareWaiting.

        The native condition clears its predicate under NSCondition lock before
        a caller begins waiting for the next turn-finished signal.
        """
        self.state.stage.turn_finished_condition_signaled = False
        self.state.scene_events.append({
            "type": "native_condition_reset",
            "method": "prepareWaitingTurnFinished",
            "condition": "turnFinishedCondition",
            "predicate": False,
        })

    def wait_till_turn_finished(self) -> bool:
        """Expose the native condition wait as a nonblocking event-pump check."""
        return wait_for_turn_finished_signal(self.state)

    def apply_signaled_finish_turn_accounting(
        self,
    ) -> FinishTurnUnitEffects | None:
        """Apply the reconstructed active-Unit finishTurn tail after signaling."""
        report = apply_signaled_finish_turn_effects(self.state)
        if report is not None:
            self.state.scene_events.append({
                "type": "finish_turn_unit_accounting_applied",
                "active_unit": report.active_unit,
                "action_gauge_after": report.action_gauge_after,
            })
        return report

    def prepare_non_player_turn_pp_activations(
        self,
        *,
        random_nibbles: tuple[int, ...] = (),
    ) -> NonPlayerTurnPPReport:
        """Run only the verified Pilot PP activation prefix of runNonPlayerTurn.

        This does not execute repair target selection, AI movement, attack
        choice, target choice, battle setup, or the native blocking/UI waits.
        Random values are the low four bits of successive native arc4random()
        calls, injected only when the corresponding PP branch reaches them.
        """
        report = _prepare_non_player_turn_pp_activations(
            self.state,
            random_nibbles=random_nibbles,
        )
        self.state.scene_events.append({
            "type": "non_player_turn_pp_prefix_completed",
            "method": "GameStage.runNonPlayerTurn",
            "active_unit": report.active_unit_name,
            "pilot": report.pilot_name,
            "activated_pp_indices": list(report.activated_indices),
            "random_nibbles": list(report.random_nibbles_consumed),
            "will_before": report.initial_will_power,
            "will_after": report.final_will_power,
            "hp_before": report.initial_hp,
            "hp_after": report.final_hp,
            "pp7_healing_loop_count": report.pp7_healing_loop_count,
            "offensive_pp_gate_open": report.offensive_pp_gate_open,
            "complete_ai_callback": False,
        })
        return report

    def execute_map_repair_by_ai(
        self,
        terrain_types: list[int] | tuple[int, ...],
        width: int,
        height: int,
        *,
        terrain_costs: Mapping[int, tuple[int, ...] | list[int]] | None = None,
    ) -> AIRepairExecution:
        """Execute the complete native Map.repairByAI: action when a target exists.

        The native Map method builds reachability, selects one ally and an
        adjacent approach cell, moves the active Unit only when the chosen
        cell differs from its start, then calls GameStage.repairUnit: and
        returns YES. This does not execute the surrounding runNonPlayerTurn
        policy/canRepair gate or its subsequent signalTurnFinished callback.
        """
        prepared = prepare_ai_repair_map(
            self.state,
            terrain_types,
            width,
            height,
            terrain_costs=terrain_costs,
        )
        selection = select_ai_repair_action(
            self.state,
            prepared.mobility_map,
            prepared.unit_placed,
        )
        if selection is None:
            self.state.scene_events.append({
                "type": "map_repair_by_ai_no_target",
                "method": "Map.repairByAI:",
                "active_unit": self.state.stage.active_unit,
                "returned": False,
            })
            return AIRepairExecution(
                selection=None,
                movement_path=(),
                repair=None,
            )

        movement_path: tuple[Position, ...] = ()
        if selection.move_required:
            # Map.moveUnit:toCell: first constructs the back-path and makes
            # the moving Unit visible, then requests the move sound and
            # animates each decoded waypoint. Rendering/audio are not run.
            self.state.scene_events.append({
                "type": "map_unit_visibility_requested",
                "method": "Map.makeUnitVisible:",
                "unit": selection.active_unit_name,
                "rendered": False,
            })
            self.state.scene_events.append({
                "type": "map_movement_sound_requested",
                "method": "Map.playMoveSound",
                "unit": selection.active_unit_name,
                "played": False,
            })
            moved = self.apply_backpointer_movement_path(
                selection.active_unit_name,
                prepared.mobility_map.backpointers,
                width,
                height,
                selection.destination,
            )
            movement_path = tuple(moved)
            if movement_path:
                self.state.scene_events.append({
                    "type": "map_focus_cell_requested",
                    "method": "FieldMapScreen.setFocusOnCell:",
                    "position": {
                        "x": selection.destination.x,
                        "y": selection.destination.y,
                    },
                    "rendered": False,
                })

        repair = apply_game_stage_repair(
            self.state,
            selection.repair_unit_name,
        )
        self.state.scene_events.append({
            "type": "map_repair_by_ai_completed",
            "method": "Map.repairByAI:",
            "active_unit": selection.active_unit_name,
            "repair_unit": selection.repair_unit_name,
            "destination": {
                "x": selection.destination.x,
                "y": selection.destination.y,
            },
            "moved": selection.move_required,
            "repair_amount": repair.repair_amount,
            "hp_restored": repair.hp_restored,
            "returned": True,
        })
        return AIRepairExecution(
            selection=selection,
            movement_path=movement_path,
            repair=repair,
        )

    def try_non_player_turn_defensive_pp_sequence(
        self,
        initial_expectation: NativeBattleExpectation | None = None,
        evaluate_candidate=None,
        *,
        field_grid: FieldTypeGrid | None = None,
    ) -> NativeDefensivePPActionsReport:
        """Run PP9 -> PP10 -> PP12, retaining the native Map result in force.

        When no evaluator is supplied, use evaluate_native_map_battle_expectation
        for the baseline and each temporary-PP candidate. The selected native
        Map report advances only when its score strictly improves the currently
        accepted expectation. If a baseline score is supplied explicitly, it
        must agree with the freshly calculated Map score.
        """
        active_name = self.state.stage.active_unit
        if not isinstance(active_name, str) or not active_name:
            raise ValueError("GameStage.activeUnit is unknown during defensive PP sequence")

        evaluator_injected = evaluate_candidate is not None
        resolved_grid = field_grid
        accepted_map_report: NativeMapBattleExpectationReport | None = None
        accepted_score: float | None = None

        if evaluate_candidate is None:
            if resolved_grid is None:
                resolved_grid = self._load_current_map_grid()

            def run_native_map_evaluation(candidate_state, candidate_unit, kind):
                nonlocal accepted_map_report, accepted_score
                native_report = evaluate_native_map_battle_expectation(
                    candidate_state,
                    candidate_unit,
                    resolved_grid,
                )
                if (
                    accepted_score is None
                    or native_report.expectation.score > accepted_score
                ):
                    accepted_score = native_report.expectation.score
                    accepted_map_report = native_report
                selected = native_report.selected_unit_report
                pilot_name = candidate_state.units[candidate_unit].pilot_name
                pilot = candidate_state.pilots.get(pilot_name) if pilot_name else None
                self.state.scene_events.append({
                    "type": "non_player_turn_map_battle_expectation_evaluated",
                    "method": "Map.battleExpectation:",
                    "unit": candidate_unit,
                    "evaluation_kind": kind,
                    "score": native_report.expectation.score,
                    "selected_position": (
                        None if native_report.selected_position is None else {
                            "x": native_report.selected_position.x,
                            "y": native_report.selected_position.y,
                        }
                    ),
                    "selected_opponent": (
                        None if selected is None else selected.opponent_unit_name
                    ),
                    "selected_own_weapon_index": (
                        -1 if selected is None else selected.selected_weapon_index
                    ),
                    "selected_opponent_weapon_index": (
                        -1 if selected is None else selected.opponent_weapon_index
                    ),
                    "evaluated_position_count": len(native_report.evaluated_positions),
                    "field_grid": resolved_grid.path,
                    "temporary_pp_flags": (
                        list(pilot.temp_pp_flags) if pilot is not None else None
                    ),
                    "active_pp_flags": (
                        list(pilot.pp_flags) if pilot is not None else None
                    ),
                })
                return native_report

            baseline_map_report = run_native_map_evaluation(
                self.state, active_name, "initial"
            )
            if initial_expectation is None:
                initial_expectation = baseline_map_report.expectation
            elif initial_expectation.score != baseline_map_report.expectation.score:
                raise ValueError(
                    "supplied initial expectation does not match the native Map.battleExpectation: score"
                )

            def evaluate_candidate(candidate_state, candidate_unit):
                return run_native_map_evaluation(
                    candidate_state, candidate_unit, "temporary_pp_candidate"
                ).expectation

        if initial_expectation is None:
            initial_expectation = evaluate_candidate(self.state, active_name)
            if not isinstance(initial_expectation, NativeBattleExpectation):
                raise ValueError(
                    "initial Map expectation evaluator must return NativeBattleExpectation"
                )

        report = evaluate_native_defensive_pp_sequence(
            self.state,
            active_name,
            initial_expectation,
            evaluate_candidate,
        )
        if accepted_map_report is not None:
            report = replace(report, map_expectation_report=accepted_map_report)
        self.state.scene_events.append({
            "type": "non_player_turn_defensive_pp_sequence_reported",
            "method": "GameStage.runNonPlayerTurn",
            "active_unit": active_name,
            "attempted_indices": [
                attempt.ability_index for attempt in report.attempts
            ],
            "activated_indices": list(report.activated_indices),
            "initial_score": report.initial_expectation.score,
            "final_score": report.final_expectation.score,
            "map_expectation_evaluator_injected": evaluator_injected,
            "native_map_scorer_used": not evaluator_injected,
            "field_grid": (
                resolved_grid.path if not evaluator_injected and resolved_grid is not None
                else None
            ),
        })
        return report

    def execute_non_player_turn_defensive_pp_fallback(
        self,
        area_branch: NonPlayerTurnAreaAttackBranchReport,
        *,
        initial_expectation: NativeBattleExpectation | None = None,
        evaluate_candidate=None,
        field_grid: FieldTypeGrid | None = None,
    ) -> NativeDefensivePPActionsReport:
        """Continue runNonPlayerTurn after repair and area-weapon branches decline.

        The ARMv7 branch at 0x1de3c first evaluates Map.battleExpectation:,
        then calls unit:mayUsePP:minWill:expectation: for PP9 (Will >110),
        PP10 (>110) and PP12 (>125), with PP9 improvement short-circuiting the
        later probes. This method requires the preceding area-branch report to
        prove the callback actually reached that continuation.

        It intentionally stops after the defensive PP sequence. The returned
        28-byte native struct contains process-local Unit identity in its
        opaque tail; the headless scorer preserves the selected Unit by stable
        name in its report but does not fabricate a host pointer or claim the
        following move / ordinary attack / battle wait is implemented.
        """
        if not isinstance(area_branch, NonPlayerTurnAreaAttackBranchReport):
            raise ValueError("area_branch must be a NonPlayerTurnAreaAttackBranchReport")
        if area_branch.callback_returned_early or not area_branch.ai_policy_continues:
            raise ValueError(
                "defensive PP fallback is only reachable when the area branch continues"
            )
        active_name = self.state.stage.active_unit
        if active_name != area_branch.active_unit_name:
            raise ValueError(
                "area branch active Unit does not match the current GameStage.activeUnit"
            )
        self.state.scene_events.append({
            "type": "non_player_turn_defensive_pp_fallback_entered",
            "method": "GameStage.runNonPlayerTurn",
            "active_unit": active_name,
            "after": "repair_and_area_weapon_branches_declined",
            "area_weapon_index": area_branch.area_weapon_index,
            "area_weapon_id": area_branch.area_weapon_id,
        })
        return self.try_non_player_turn_defensive_pp_sequence(
            initial_expectation,
            evaluate_candidate,
            field_grid=field_grid,
        )

    def execute_non_player_turn_post_pp_action(
        self,
        composed_report: NonPlayerTurnAreaAndDefensivePPReport,
        *,
        full_force_random_value: int | None = None,
        field_grid: FieldTypeGrid | None = None,
    ) -> NonPlayerTurnPostPPActionReport:
        """Mirror the immediate runNonPlayerTurn branch after PP9/PP10/PP12.

        With an opponent, the native sequence calls Unit.aiUseFullForce,
        optionally waits, hides focus, moves to the winning cell, focuses the
        active Unit, then calls aiUsePsychicsAgainst:opponentWeapon:withWeapon:.
        The actual call passes expectation +0x08 (active Unit weapon) as the
        second explicit argument and +0x18 (opponent counter weapon) as the
        third stack argument. It stores opponentUnit/opponentWeapon=-1 and
        calls maybeDoBattle. Although runNonPlayerTurn loads the
        showAttackPanelForAIAttack selector, it never sends it.

        maybeDoBattle calls endUserTurn. With a non-nil opponent it clears
        didAttack, removes sys_battledisagreed and schedules processProvoking
        on a background thread. With no opponent it signals
        turnFinishedCondition immediately. The provoking thread and its later
        finishedProvoking -> enterBattle / signalTurnFinished continuation
        remain asynchronous requests, not simulated UI work.
        """
        if not isinstance(composed_report, NonPlayerTurnAreaAndDefensivePPReport):
            raise ValueError("composed_report must be a NonPlayerTurnAreaAndDefensivePPReport")
        if composed_report.callback_returned_early:
            raise ValueError("post-PP continuation is unreachable after a repair/area early return")
        defensive = composed_report.defensive_pp
        if defensive is None or defensive.map_expectation_report is None:
            raise ValueError(
                "post-PP continuation requires the native Map expectation report; "
                "injected evaluator results do not contain a selected opponent or cell"
            )

        map_report = defensive.map_expectation_report
        stage = self.state.stage
        active_name = stage.active_unit
        if active_name != map_report.unit_name or active_name != defensive.unit_name:
            raise ValueError("native Map expectation report does not match GameStage.activeUnit")
        active = self.state.units.get(active_name)
        if active is None or active.cell_position is None:
            raise ValueError("active Unit has no current cellPosition")

        selected = map_report.selected_unit_report
        selected_position = map_report.selected_position
        movement_waypoints: tuple[Position, ...] = ()
        logical_movement_applied = False
        full_force_requested = False
        full_force_report: NativeAIFullForceReport | None = None
        psychics_requested = False
        veto_report: NativeAIVetoReport | None = None
        aim_report: NativeAIAimReport | None = None
        strengthen_report: NativeAIStrengthenReport | None = None
        elude_fortify_report: NativeAIEludeFortifyReport | None = None
        elude_fortify_expectation: AttackExpectation | None = None
        elude_fortify_gate: str | None = None
        panel_requested = False
        pattern_move_requested = False
        provoking_background_requested = False
        wait_argument: int | None = None
        action = "move_as_move_pattern"
        opponent_name: str | None = None

        if selected is not None and selected.opponent_unit_name is not None:
            if selected_position is None:
                raise ValueError("selected opponent exists without a native selected position")
            opponent_name = selected.opponent_unit_name
            if opponent_name not in self.state.units:
                raise ValueError(f"selected opponent Unit {opponent_name!r} is not loaded")

            # Unit.aiUseFullForce is called before the selected-cell comparison.
            full_force_requested = True
            full_force_report = evaluate_native_ai_use_full_force(
                self.state,
                active_name,
                random_value=full_force_random_value,
            )
            self.state.scene_events.append({
                "type": "unit_ai_use_full_force_requested",
                "method": "Unit.aiUseFullForce",
                "unit": active_name,
                "ability_index": 5,
                "can_use_pp": full_force_report.can_use_pp,
                "will_power_level": full_force_report.will_power_level,
                "attack_type": full_force_report.attack_type,
                "threshold": full_force_report.threshold,
                "random_value": full_force_report.random_value,
                "random_modulo": full_force_report.random_modulo,
                "rolled": full_force_report.rolled,
                "pp_activated": full_force_report.activated,
            })
            stage.active_weapon = selected.selected_weapon_index

            if selected_position != active.cell_position:
                stage.did_move = True
                wait_argument = 0x33333333
                self.state.scene_events.append({
                    "type": "native_wait_requested",
                    "method": "_DLWaitTime",
                    "raw_argument_u32": wait_argument,
                    "duration_seconds_decoded": None,
                })
                self.state.scene_events.append({
                    "type": "map_focus_hidden_requested",
                    "method": "Map.hideFocus",
                    "unit": active_name,
                    "visual_focus_simulated": False,
                })
                self.state.scene_events.append({
                    "type": "map_move_unit_to_cell_requested",
                    "method": "Map.moveUnit:toCell:",
                    "unit": active_name,
                    "destination": {
                        "x": selected_position.x,
                        "y": selected_position.y,
                    },
                    "path_source": "Map.battleExpectation: mobility backpointers",
                    "visual_animation_simulated": False,
                })
                waypoints = self.apply_backpointer_movement_path(
                    active_name,
                    map_report.mobility_map.backpointers,
                    map_report.mobility_map.width,
                    map_report.mobility_map.height,
                    selected_position,
                )
                movement_waypoints = tuple(waypoints)
                logical_movement_applied = active.cell_position == selected_position
                self.state.scene_events.append({
                    "type": "game_stage_focus_active_unit_requested",
                    "method": "GameStage.focusActiveUnit",
                    "unit": active_name,
                    "visual_focus_simulated": False,
                })

            # Native Unit.aiUsePsychicsAgainst: order is Veto -> Aim(isFirst=YES)
            # -> Strengthen -> conditional Elude/Fortify. The caller ABI is
            # recovered from runNonPlayerTurn: expectation +0x18 is passed in
            # r3 as opponentWeapon (the defender counter slot), while +0x08 is
            # copied to the stack as withWeapon (the active Unit's weapon).
            veto_report = evaluate_native_ai_use_veto_against_unit(
                self.state,
                active_name,
                opponent_name,
            )
            self.state.scene_events.append({
                "type": "unit_ai_use_veto_completed",
                "method": "Unit.aiUseVetoAgainstUnit:",
                "unit": active_name,
                "opponent_unit": opponent_name,
                "native_return_value": veto_report.native_return_value,
                "pp4_level": veto_report.pp4_level,
                "doom_pilot": veto_report.doom_pilot,
                "overlap_sum": veto_report.overlap_sum,
                "will_margin": veto_report.will_margin,
                "margin_threshold": veto_report.margin_threshold,
                "temporary_activation_succeeded": veto_report.temporary_activation_succeeded,
            })

            # Aim and Strengthen calculate against the selected target with
            # the active Unit's +0x08 weapon slot. They need the original map
            # FieldTypeGrid for terrain-sensitive AttackCalculation.
            psychics_field_grid = field_grid
            if (
                psychics_field_grid is None
                and self.map_directory is not None
                and self.state.stage.map_data_filename is not None
            ):
                psychics_field_grid = self._load_current_map_grid()

            if psychics_field_grid is not None:
                aim_report = evaluate_native_ai_use_aim_against_unit(
                    self.state,
                    active_name,
                    opponent_name,
                    selected.selected_weapon_index,
                    psychics_field_grid,
                    is_first=True,
                )
                self.state.scene_events.append({
                    "type": "unit_ai_use_aim_completed",
                    "method": "Unit.aiUseAimAgainstUnit:withWeapon:isFirst:",
                    "unit": active_name,
                    "opponent_unit": opponent_name,
                    "weapon_index": selected.selected_weapon_index,
                    "is_first": True,
                    "pp0_level": aim_report.pp0_level,
                    "baseline_hit_chance": aim_report.baseline_hit_chance,
                    "candidate_hit_chance": aim_report.candidate_hit_chance,
                    "native_score": aim_report.native_score,
                    "score_threshold": aim_report.score_threshold,
                    "selection_passed": aim_report.selection_passed,
                    "native_return_value": aim_report.native_return_value,
                    "skip_reason": aim_report.skip_reason,
                })

                strengthen_report = evaluate_native_ai_use_strengthen_against_unit(
                    self.state,
                    active_name,
                    opponent_name,
                    selected.selected_weapon_index,
                    psychics_field_grid,
                )
                self.state.scene_events.append({
                    "type": "unit_ai_use_strengthen_completed",
                    "method": "Unit.aiUseStrengthenAgainstUnit:withWeapon:",
                    "unit": active_name,
                    "opponent_unit": opponent_name,
                    "weapon_index": selected.selected_weapon_index,
                    "pp2_level": strengthen_report.pp2_level,
                    "lethal_candidate": strengthen_report.lethal_candidate,
                    "hit_threshold": strengthen_report.hit_threshold,
                    "will_margin": strengthen_report.will_margin,
                    "will_threshold": strengthen_report.will_threshold,
                    "selection_passed": strengthen_report.selection_passed,
                    "native_return_value": strengthen_report.native_return_value,
                    "skip_reason": strengthen_report.skip_reason,
                })

            # The outer selector uses the native per-weapon expectation leaf
            # for the active Unit's outgoing weapon. Its nested calculation
            # supplies the raw damage/hit words used by the conditional
            # Elude/Fortify branch; the expectation also preserves the native
            # lethal reward, accuracy band and binary64 score for diagnostics.
            if psychics_field_grid is not None and selected.opponent_weapon_index >= 0:
                elude_fortify_expectation = attack_expectation_with_weapon(
                    self.state,
                    active_name,
                    opponent_name,
                    selected.selected_weapon_index,
                    psychics_field_grid,
                    is_counter=False,
                )
                own_attack = elude_fortify_expectation.calculation
                target_hp = elude_fortify_expectation.defender_hp
                if not elude_fortify_expectation.lethal:
                    elude_fortify_gate = "own_attack_nonlethal"
                else:
                    attack_type = active.attack_type
                    thresholds = {3: 39, 2: 69, 1: 89}
                    if attack_type in thresholds and own_attack.hit_chance <= thresholds[attack_type]:
                        elude_fortify_gate = "lethal_hit_chance_gate"
                    else:
                        elude_fortify_gate = "lethal_attack_declined"
                self.state.scene_events.append({
                    "type": "unit_ai_elude_fortify_gate_evaluated",
                    "method": "Unit.attackExpectationWithWeapon:againstUnit:isCounter:",
                    "unit": active_name,
                    "opponent_unit": opponent_name,
                    "own_weapon_index": selected.selected_weapon_index,
                    "opponent_weapon_index": selected.opponent_weapon_index,
                    "is_counter": elude_fortify_expectation.is_counter,
                    "normal_damage": own_attack.normal_damage,
                    "raw_hit_chance": own_attack.hit_chance,
                    "expectation_damage_value": elude_fortify_expectation.expectation_damage_value,
                    "expectation_hit_chance": elude_fortify_expectation.expectation_hit_chance,
                    "accuracy_multiplier": elude_fortify_expectation.accuracy_multiplier,
                    "expectation_score": elude_fortify_expectation.score,
                    "lethal": elude_fortify_expectation.lethal,
                    "opponent_hp": target_hp,
                    "gate": elude_fortify_gate,
                })
                if elude_fortify_gate in ("own_attack_nonlethal", "lethal_hit_chance_gate"):
                    elude_fortify_report = evaluate_native_ai_use_elude_and_fortify_against_unit(
                        self.state,
                        active_name,
                        opponent_name,
                        selected.opponent_weapon_index,
                        psychics_field_grid,
                    )
                    self.state.scene_events.append({
                        "type": "unit_ai_use_elude_fortify_completed",
                        "method": "Unit.aiUseEludeAndFortifyAgainstUnit:opponentWeapon:",
                        "unit": active_name,
                        "opponent_unit": opponent_name,
                        "opponent_weapon_index": selected.opponent_weapon_index,
                        "branch": elude_fortify_report.branch,
                        "selected_pp_indices": list(elude_fortify_report.selected_pp_indices),
                        "activation_results": [
                            {"ability_index": index, "succeeded": succeeded}
                            for index, succeeded in elude_fortify_report.final_activation_results
                        ],
                    })
            psychics_requested = True
            self.state.scene_events.append({
                "type": "unit_ai_use_psychics_requested",
                "method": "Unit.aiUsePsychicsAgainst:opponentWeapon:withWeapon:",
                "unit": active_name,
                "opponent_unit": opponent_name,
                "opponentWeapon_argument": selected.opponent_weapon_index,
                "withWeapon_argument": selected.selected_weapon_index,
                "native_struct_active_weapon_index": selected.selected_weapon_index,
                "native_struct_opponent_weapon_index": selected.opponent_weapon_index,
                "veto_leaf_simulated": True,
                "aim_leaf_simulated": aim_report is not None,
                "strengthen_leaf_simulated": strengthen_report is not None,
                "elude_fortify_gate": elude_fortify_gate,
                "elude_fortify_leaf_simulated": elude_fortify_report is not None,
            })

            # runNonPlayerTurn loads the showAttackPanelForAIAttack selector
            # address but does not issue objc_msgSend with it. The panel state
            # belongs to the later provoking/battle presentation path.
            stage.opponent_unit = opponent_name
            stage.opponent_weapon = -1
            action = "attack_selected_opponent"
        else:
            pattern_move_requested = True
            self.state.scene_events.append({
                "type": "map_move_as_move_pattern_requested",
                "method": "Map.moveAsMovePattern:",
                "unit": active_name,
                "move_pattern": active.move_pattern,
                "native_method_imp": "0xabed",
                "movement_policy_simulated": False,
                "reason": "native targetless movement policy is not yet ported",
            })

        movement_pattern_selection: NativeAIMovePatternSelection | None = None
        movement_pattern_route: NativeAIMovePatternRoute | None = None
        move_pattern_attack_panel_argument: int | None = None
        move_unit_to_cell_called = False
        if pattern_move_requested:
            resolved_field_grid = field_grid
            if (
                resolved_field_grid is None
                and self.map_directory is not None
                and self.state.stage.map_data_filename is not None
            ):
                resolved_field_grid = self._load_current_map_grid()

            if resolved_field_grid is None:
                self.state.scene_events.append({
                    "type": "map_move_pattern_target_selection_skipped",
                    "method": "Map.moveAsMovePattern:",
                    "unit": active_name,
                    "move_pattern": active.move_pattern,
                    "reason": "original .fd FieldTypeGrid was not supplied",
                    "approach_routing_simulated": False,
                })
            else:
                movement_pattern_selection = select_native_ai_move_pattern_target(
                    self.state,
                    resolved_field_grid,
                )
                self.state.scene_events.append({
                    "type": "map_move_pattern_target_selected",
                    "method": "Map.moveAsMovePattern:",
                    "unit": active_name,
                    "move_pattern": movement_pattern_selection.move_pattern,
                    "selection_kind": movement_pattern_selection.selection_kind,
                    "selected_unit": movement_pattern_selection.selected_unit_name,
                    "selected_position": (
                        None if movement_pattern_selection.selected_position is None else {
                            "x": movement_pattern_selection.selected_position.x,
                            "y": movement_pattern_selection.selected_position.y,
                        }
                    ),
                    "selection_score": movement_pattern_selection.selection_score,
                    "ai_mobility_plus_10000": True,
                    "approach_routing_simulated": True,
                    "move_unit_to_cell_called": False,
                })

                movement_pattern_route = route_native_ai_move_pattern(
                    self.state,
                    movement_pattern_selection,
                )
                approach = movement_pattern_route.selected_approach_position
                resolved = movement_pattern_route.resolved_destination
                self.state.scene_events.append({
                    "type": "map_move_pattern_approach_selected",
                    "method": "Map.moveAsMovePattern:",
                    "unit": active_name,
                    "target": {
                        "x": movement_pattern_route.target_position.x,
                        "y": movement_pattern_route.target_position.y,
                    },
                    "approach_position": (
                        None if approach is None else {"x": approach.x, "y": approach.y}
                    ),
                    "resolved_destination": (
                        None if resolved is None else {"x": resolved.x, "y": resolved.y}
                    ),
                    "queue_positions": [
                        {"x": point.x, "y": point.y}
                        for point in movement_pattern_route.queue_positions
                    ],
                    "route_backpointers": True,
                })

                requested = movement_pattern_route.move_unit_requested_position
                if requested is not None:
                    # MoveAsMovePattern's caller owns the wait/focus transition;
                    # Map.moveUnit:toCell: resolves the enemy-safe landing cell.
                    stage.did_move = True
                    wait_argument = 0x33333333
                    self.state.scene_events.append({
                        "type": "native_wait_requested",
                        "method": "_DLWaitTime",
                        "raw_argument_u32": wait_argument,
                        "duration_seconds_decoded": None,
                        "source": "Map.moveAsMovePattern:",
                    })
                    self.state.scene_events.append({
                        "type": "field_map_focus_hidden_requested",
                        "method": "FieldMapScreen.hideFocus",
                        "unit": active_name,
                        "visual_focus_simulated": False,
                        "source": "Map.moveAsMovePattern:",
                    })
                    self.state.scene_events.append({
                        "type": "map_move_unit_to_cell_requested",
                        "method": "Map.moveUnit:toCell:",
                        "unit": active_name,
                        "requested_position": {"x": requested.x, "y": requested.y},
                        "destination": (
                            None if resolved is None else {"x": resolved.x, "y": resolved.y}
                        ),
                        "path_source": "Map.moveAsMovePattern: target-rooted scratchPad",
                        "visual_animation_simulated": False,
                    })
                    move_unit_to_cell_called = True
                    applied = self.apply_resolved_movement_path(
                        active_name,
                        list(movement_pattern_route.movement_waypoints),
                    )
                    movement_waypoints = tuple(applied)
                    logical_movement_applied = (
                        resolved is not None and active.cell_position == resolved
                    )
                    self.state.scene_events.append({
                        "type": "map_move_unit_to_cell_completed",
                        "method": "Map.moveUnit:toCell:",
                        "unit": active_name,
                        "logical_destination": (
                            None if active.cell_position is None else {
                                "x": active.cell_position.x, "y": active.cell_position.y
                            }
                        ),
                        "logical_movement_applied": logical_movement_applied,
                        "visual_animation_simulated": False,
                    })
                    # Map.moveAsMovePattern: sends FieldMapScreen.showAttackPanel:2
                    # only after the non-origin approach point has been moved.
                    move_pattern_attack_panel_argument = 2
                    self.state.scene_events.append({
                        "type": "field_map_attack_panel_requested",
                        "method": "FieldMapScreen.showAttackPanel:",
                        "unit": active_name,
                        "argument": move_pattern_attack_panel_argument,
                        "visual_panel_simulated": False,
                        "source": "Map.moveAsMovePattern:",
                    })
                else:
                    self.state.scene_events.append({
                        "type": "map_move_pattern_no_move_required",
                        "method": "Map.moveAsMovePattern:",
                        "unit": active_name,
                        "selected_approach_position": (
                            None if approach is None else {"x": approach.x, "y": approach.y}
                        ),
                        "reason": (
                            "no target/approach position"
                            if approach is None else "approach point equals current Unit position"
                        ),
                    })

        # GameStage.maybeDoBattle first asks the map UI controller to end the
        # user's turn; it then branches on its stored opponentUnit ivar.
        self.state.scene_events.append({
            "type": "map_ui_end_user_turn_requested",
            "method": "endUserTurn",
            "source": "GameStage.maybeDoBattle",
            "ui_transition_simulated": False,
        })
        self.state.scene_events.append({
            "type": "game_stage_maybe_do_battle_requested",
            "method": "GameStage.maybeDoBattle",
            "active_unit": active_name,
            "selected_opponent": stage.opponent_unit,
            "battle_dispatch_simulated": False,
        })

        if stage.opponent_unit is not None:
            # Native maybeDoBattle resets didAttack before removing the
            # disagreement marker and scheduling processProvoking.
            stage.did_attack = False
            self.state.flags.discard("sys_battledisagreed")
            self.state.scene_events.append({
                "type": "native_flag_removed",
                "method": "removeFlag:",
                "flag": "sys_battledisagreed",
                "source": "GameStage.maybeDoBattle",
            })
            provoking_background_requested = True
            self.state.scene_events.append({
                "type": "native_background_selector_requested",
                "method": "performSelectorInBackground:withObject:",
                "selector": "processProvoking",
                "source": "GameStage.maybeDoBattle",
                "provoking_thread_simulated": False,
            })
        else:
            # The nil-opponent arm calls signalTurnFinished synchronously.
            stage.turn_finished_condition_signaled = True
            self.state.scene_events.append({
                "type": "native_condition_signaled",
                "method": "signalTurnFinished",
                "condition": "turnFinishedCondition",
                "predicate": True,
                "source": "GameStage.maybeDoBattle",
            })

        return NonPlayerTurnPostPPActionReport(
            active_unit_name=active_name,
            action=action,
            opponent_unit_name=opponent_name,
            selected_position=selected_position,
            selected_own_weapon_index=(
                -1 if selected is None else selected.selected_weapon_index
            ),
            selected_opponent_weapon_index=(
                -1 if selected is None else selected.opponent_weapon_index
            ),
            movement_waypoints=movement_waypoints,
            logical_movement_applied=logical_movement_applied,
            ai_use_full_force_requested=full_force_requested,
            ai_use_full_force_report=full_force_report,
            ai_use_psychics_requested=psychics_requested,
            ai_use_veto_report=veto_report,
            attack_panel_requested=panel_requested,
            move_as_move_pattern_requested=pattern_move_requested,
            movement_pattern_selection=movement_pattern_selection,
            movement_pattern_route=movement_pattern_route,
            move_pattern_attack_panel_argument=move_pattern_attack_panel_argument,
            maybe_do_battle_requested=True,
            provoking_background_requested=provoking_background_requested,
            wait_argument_u32=wait_argument,
            turn_finished_condition_signaled=stage.turn_finished_condition_signaled,
            ai_use_aim_report=aim_report,
            ai_use_strengthen_report=strengthen_report,
            ai_use_elude_fortify_report=elude_fortify_report,
            ai_use_elude_fortify_expectation=elude_fortify_expectation,
        )

    def execute_non_player_turn_area_then_defensive_pp_fallback(
        self,
        terrain_types: list[int] | tuple[int, ...],
        width: int,
        height: int,
        *,
        field_grid: FieldTypeGrid | None = None,
        rolls_by_target: dict[str, tuple[int, int | None]] | None = None,
        terrain_costs: Mapping[int, tuple[int, ...] | list[int]] | None = None,
        random_nibbles: tuple[int, ...] = (),
        initial_expectation: NativeBattleExpectation | None = None,
        evaluate_candidate=None,
        full_force_random_value: int | None = None,
    ) -> NonPlayerTurnAreaAndDefensivePPReport:
        """Compose the recovered runNonPlayerTurn callback through maybeDoBattle.

        The single call executes the PP activation prefix, repair early-return
        branch, shortest-path preparation, generic area-weapon branch, native
        Map expectation with PP9/PP10/PP12 probes, selected-target movement or
        MovePattern fallback, PP5 and psychic PP decisions, then the native
        maybeDoBattle state changes. A successful repair or area attack takes
        its native early signal-and-return path and skips later branches.

        The final processProvoking work is recorded as a background-selector
        request. Its actual worker thread, main-thread finishedProvoking
        callback, UI/animation/audio and blocking waits are not executed.

        Native GameStage.runNonPlayerTurn (ARMv7 IMP 0x1dc21) clears the
        GameStage.opponentUnit ivar at 0x1dc46 before the repair/area/Map
        decision chain. This must happen for every NPC turn, including early
        repair/area returns and the targetless MovePattern fallback, so a
        previous turn's opponent is never reused accidentally.
        """

        stage = self.state.stage
        previous_opponent = stage.opponent_unit
        stage.opponent_unit = None
        self.state.scene_events.append({
            "type": "native_non_player_turn_opponent_cleared",
            "method": "GameStage.runNonPlayerTurn",
            "native_ivar": "opponentUnit",
            "previous_opponent": previous_opponent,
            "opponent_unit": None,
            "native_store_address": "0x1dc46",
        })

        area_report = self.execute_non_player_turn_area_attack_branch(
            terrain_types,
            width,
            height,
            field_grid=field_grid,
            rolls_by_target=rolls_by_target,
            terrain_costs=terrain_costs,
            random_nibbles=random_nibbles,
        )
        defensive_report = None
        if area_report.ai_policy_continues and not area_report.callback_returned_early:
            defensive_report = self.execute_non_player_turn_defensive_pp_fallback(
                area_report,
                initial_expectation=initial_expectation,
                evaluate_candidate=evaluate_candidate,
                field_grid=field_grid,
            )
        post_pp_action = None
        if (
            defensive_report is not None
            and isinstance(
                defensive_report.map_expectation_report,
                NativeMapBattleExpectationReport,
            )
        ):
            composed = NonPlayerTurnAreaAndDefensivePPReport(
                area_branch=area_report,
                defensive_pp=defensive_report,
            )
            post_pp_action = self.execute_non_player_turn_post_pp_action(
                composed,
                full_force_random_value=full_force_random_value,
                field_grid=field_grid,
            )

        return NonPlayerTurnAreaAndDefensivePPReport(
            area_branch=area_report,
            defensive_pp=defensive_report,
            post_pp_action=post_pp_action,
        )

    def try_non_player_turn_pp_for_better_expectation(
        self,
        ability_index: int,
        minimum_will: int,
        current_expectation: NativeBattleExpectation,
        evaluate_candidate,
    ) -> NativePPExpectationAttempt:
        """Expose GameStage.unit:mayUsePP:minWill:expectation: as a headless leaf.

        The exact temporary-PP / cancellation / strict-improvement / permanent
        activation sequence is modeled here. This single-attempt convenience
        still accepts an evaluator explicitly; the complete PP9/PP10/PP12
        continuation can use the native Map scorer through
        try_non_player_turn_defensive_pp_sequence(...).
        """
        active_name = self.state.stage.active_unit
        if not isinstance(active_name, str) or not active_name:
            raise ValueError("GameStage.activeUnit is unknown during defensive PP evaluation")
        report = try_activate_pp_for_better_expectation(
            self.state,
            active_name,
            ability_index,
            minimum_will,
            current_expectation,
            evaluate_candidate,
        )
        self.state.scene_events.append({
            "type": "non_player_turn_pp_expectation_attempt",
            "method": "GameStage.unit:mayUsePP:minWill:expectation:",
            "active_unit": active_name,
            "ability_index": ability_index,
            "minimum_will": minimum_will,
            "current_score": report.current_expectation.score,
            "candidate_score": (
                report.candidate_expectation.score
                if report.candidate_expectation is not None
                else None
            ),
            "can_use_pp": report.can_use_pp,
            "will_gate_passed": report.will_gate_passed,
            "temporary_activation_cancelled": report.temporary_activation_cancelled,
            "expectation_improved": report.expectation_improved,
            "activated": report.activated,
            "map_expectation_evaluator_injected": True,
        })
        return report

    def execute_non_player_turn_repair_branch(
        self,
        terrain_types: list[int] | tuple[int, ...],
        width: int,
        height: int,
        *,
        terrain_costs: Mapping[int, tuple[int, ...] | list[int]] | None = None,
        random_nibbles: tuple[int, ...] = (),
    ) -> NonPlayerTurnRepairBranchReport:
        """Execute the PP prefix and the verified early repair branch of runNonPlayerTurn.

        ARMv7 order after the PP activation prefix:
        1. Ask activeUnit.canRepair (the nonzero repair-module ivar).
        2. Only when true, call Map.repairByAI: with activeUnit.
        3. If Map.repairByAI: returns YES, call signalTurnFinished and return.
        4. If the gate is false or no repair target exists, continue into the
           still-unimplemented remainder of the native AI decision callback.

        This deliberately stops at that next-policy boundary; it does not
        guess movement/attack/defend choices when the repair branch declines.
        """
        stage = self.state.stage
        if type(stage.turn_finished_condition_signaled) is not bool:
            raise ValueError("GameStage turnFinishedCondition state is unresolved")
        if stage.turn_finished_condition_signaled:
            raise ValueError("runNonPlayerTurn repair branch requires an unsignaled turn condition")

        active_name = stage.active_unit
        if not isinstance(active_name, str) or not active_name:
            raise ValueError("GameStage.activeUnit is unknown during runNonPlayerTurn")
        active_unit = self.state.units.get(active_name)
        if active_unit is None:
            raise ValueError(f"active Unit {active_name!r} is not loaded")
        repair_module = active_unit.repair_module
        if isinstance(repair_module, bool) or not isinstance(repair_module, int):
            raise ValueError(f"active Unit {active_name!r} repair-module ivar is unresolved")

        # Native PP13/PP8 randomness is consumed before Unit.canRepair is read.
        pp_report = self.prepare_non_player_turn_pp_activations(
            random_nibbles=random_nibbles,
        )
        can_repair = repair_module != 0
        self.state.scene_events.append({
            "type": "non_player_turn_repair_gate_evaluated",
            "method": "Unit.canRepair",
            "unit": active_name,
            "repair_module": repair_module,
            "returned": can_repair,
        })
        if not can_repair:
            return NonPlayerTurnRepairBranchReport(
                pp_report=pp_report,
                active_unit_name=active_name,
                can_repair=False,
                repair_execution=None,
                turn_finished_condition_signaled=False,
                callback_returned_early=False,
                ai_policy_continues=True,
            )

        repair_execution = self.execute_map_repair_by_ai(
            terrain_types,
            width,
            height,
            terrain_costs=terrain_costs,
        )
        if not repair_execution.repaired:
            return NonPlayerTurnRepairBranchReport(
                pp_report=pp_report,
                active_unit_name=active_name,
                can_repair=True,
                repair_execution=repair_execution,
                turn_finished_condition_signaled=False,
                callback_returned_early=False,
                ai_policy_continues=True,
            )

        # Map.repairByAI: returned YES. Native runNonPlayerTurn branches to
        # its shared signalTurnFinished call and returns immediately here.
        stage.turn_finished_condition_signaled = True
        self.state.scene_events.append({
            "type": "native_condition_signaled",
            "method": "signalTurnFinished",
            "condition": "turnFinishedCondition",
            "predicate": True,
            "source": "GameStage.runNonPlayerTurn",
        })
        return NonPlayerTurnRepairBranchReport(
            pp_report=pp_report,
            active_unit_name=active_name,
            can_repair=True,
            repair_execution=repair_execution,
            turn_finished_condition_signaled=True,
            callback_returned_early=True,
            ai_policy_continues=False,
        )

    def execute_non_player_turn_area_attack_branch(
        self,
        terrain_types: list[int] | tuple[int, ...],
        width: int,
        height: int,
        *,
        field_grid: FieldTypeGrid | None = None,
        rolls_by_target: dict[str, tuple[int, int | None]] | None = None,
        terrain_costs: Mapping[int, tuple[int, ...] | list[int]] | None = None,
        random_nibbles: tuple[int, ...] = (),
    ) -> NonPlayerTurnAreaAttackBranchReport:
        """Execute the verified runNonPlayerTurn repair + generic area branch.

        ARMv7 order after the PP prelude:
        1. Try Unit.canRepair -> Map.repairByAI:. A successful repair has
           already signaled turnFinishedCondition and returned from the AI
           callback, so no attack work may follow it.
        2. On the repair fallback, prepare the Map shortest-path query.
        3. Require movePattern != 0 and attackPreference == 2.
        4. Read Unit.areaWeaponIndex; require a nonnegative slot and
           Unit.isWeaponAvailable:index distance:0 moved:NO isCounter:NO.
        5. Call aimAreaAttackByAI:target:nil. Only a selected aim point
           reaches the distinct areaAttackByAI:isEvent:NO damage:0 wrapper.
        6. That wrapper requests the area scene, re-reads areaWeaponIndex,
           runs genericAreaAttackByUnit and consumes Unit.usedWeapon: once.
        7. The outer runNonPlayerTurn caller then sets didAttack, signals
           turnFinishedCondition and returns early.

        Any false gate leaves the callback at the explicit continuation
        boundary. Ordinary single-target selection, movement, defend fallback
        and battle setup are deliberately not inferred here.
        """
        repair_branch = self.execute_non_player_turn_repair_branch(
            terrain_types,
            width,
            height,
            terrain_costs=terrain_costs,
            random_nibbles=random_nibbles,
        )
        active_name = repair_branch.active_unit_name
        if repair_branch.callback_returned_early:
            move_pattern = self.state.units[active_name].move_pattern
            if isinstance(move_pattern, bool) or not isinstance(move_pattern, int):
                move_pattern = -1
            return NonPlayerTurnAreaAttackBranchReport(
                repair_branch=repair_branch,
                active_unit_name=active_name,
                pathfinding_preparation_requested=False,
                move_pattern=move_pattern,
                attack_preference=None,
                area_weapon_index=-1,
                area_weapon_id=-1,
                weapon_available=False,
                aim_selection=None,
                area_attack=None,
                callback_returned_early=True,
                ai_policy_continues=False,
            )

        stage = self.state.stage
        active_unit = self.state.units[active_name]
        move_pattern = active_unit.move_pattern
        if isinstance(move_pattern, bool) or not isinstance(move_pattern, int):
            raise ValueError(f"active Unit {active_name!r} movePattern is unresolved")

        # The native callback obtains the Map shortest-path result before its
        # movePattern / attackPreference branches. This area-attack branch does
        # not consume the returned path; it is retained as a named headless
        # handoff rather than fabricating a path result.
        self.state.scene_events.append({
            "type": "non_player_turn_shortest_path_requested",
            "method": "Map.getShortestPathFromUnit:",
            "unit": active_name,
            "result_materialized": False,
        })
        pathfinding_requested = True

        if move_pattern == 0:
            return NonPlayerTurnAreaAttackBranchReport(
                repair_branch=repair_branch,
                active_unit_name=active_name,
                pathfinding_preparation_requested=pathfinding_requested,
                move_pattern=move_pattern,
                attack_preference=None,
                area_weapon_index=-1,
                area_weapon_id=-1,
                weapon_available=False,
                aim_selection=None,
                area_attack=None,
                callback_returned_early=False,
                ai_policy_continues=True,
            )

        attack_preference = active_unit.attack_preference
        if (
            isinstance(attack_preference, bool)
            or not isinstance(attack_preference, int)
        ):
            raise ValueError(
                f"active Unit {active_name!r} attackPreference is unresolved"
            )
        self.state.scene_events.append({
            "type": "non_player_turn_attack_preference_read",
            "method": "Unit.attackPreference",
            "unit": active_name,
            "value": attack_preference,
        })
        if attack_preference != 2:
            return NonPlayerTurnAreaAttackBranchReport(
                repair_branch=repair_branch,
                active_unit_name=active_name,
                pathfinding_preparation_requested=pathfinding_requested,
                move_pattern=move_pattern,
                attack_preference=attack_preference,
                area_weapon_index=-1,
                area_weapon_id=-1,
                weapon_available=False,
                aim_selection=None,
                area_attack=None,
                callback_returned_early=False,
                ai_policy_continues=True,
            )

        area_selection = unit_area_weapon_selection(self.state, active_name)
        self.state.scene_events.append({
            "type": "non_player_turn_area_weapon_checked",
            "method": "Unit.areaWeaponIndex",
            "unit": active_name,
            "weapon_index": area_selection.weapon_index,
            "area_weapon_id": area_selection.area_weapon_id,
        })
        if area_selection.weapon_index < 0:
            return NonPlayerTurnAreaAttackBranchReport(
                repair_branch, active_name, pathfinding_requested,
                move_pattern, attack_preference, -1, -1, False, None, None,
                False, True,
            )

        weapon_available = unit_is_weapon_available(
            self.state,
            active_name,
            area_selection.weapon_index,
            distance=0,
            moved=False,
            is_counter=False,
        )
        self.state.scene_events.append({
            "type": "non_player_turn_area_weapon_availability_checked",
            "method": "Unit.isWeaponAvailable:distance:moved:isCounter:",
            "unit": active_name,
            "weapon_index": area_selection.weapon_index,
            "distance": 0,
            "moved": False,
            "is_counter": False,
            "available": weapon_available,
        })
        if not weapon_available:
            return NonPlayerTurnAreaAttackBranchReport(
                repair_branch, active_name, pathfinding_requested,
                move_pattern, attack_preference, area_selection.weapon_index,
                area_selection.area_weapon_id, False, None, None, False, True,
            )

        # The native aim method returns NO for Arch Thunder ID0 and for a
        # nil/unsupported shape. Those are normal branch fallbacks, not errors.
        if area_selection.area_weapon_id not in range(1, 7):
            self.state.scene_events.append({
                "type": "non_player_turn_area_aim_rejected",
                "method": "aimAreaAttackByAI:target:nil",
                "area_weapon_id": area_selection.area_weapon_id,
                "reason": "native area shape is separate or unsupported",
            })
            return NonPlayerTurnAreaAttackBranchReport(
                repair_branch, active_name, pathfinding_requested,
                move_pattern, attack_preference, area_selection.weapon_index,
                area_selection.area_weapon_id, True, None, None, False, True,
            )

        if field_grid is None:
            raise ValueError(
                "a native FieldTypeGrid is required when the AI area-attack branch reaches aim selection"
            )
        aim_selection = select_ai_area_attack_aim_point(
            self.state,
            active_name,
            area_selection.area_weapon_id,
            field_grid=field_grid,
        )
        self.state.scene_events.append({
            "type": "non_player_turn_area_aim_evaluated",
            "method": "aimAreaAttackByAI:target:nil",
            "unit": active_name,
            "area_weapon_id": area_selection.area_weapon_id,
            "aim_point": {
                "x": aim_selection.aim_point.x,
                "y": aim_selection.aim_point.y,
            },
            "gain": aim_selection.gain,
            "selected": aim_selection.selected,
            "candidate_points_tested": aim_selection.candidate_points_tested,
        })
        if not aim_selection.selected:
            return NonPlayerTurnAreaAttackBranchReport(
                repair_branch, active_name, pathfinding_requested,
                move_pattern, attack_preference, area_selection.weapon_index,
                area_selection.area_weapon_id, True, aim_selection, None,
                False, True,
            )
        if rolls_by_target is None:
            raise ValueError(
                "deterministic per-target attack rolls are required after a successful AI area aim"
            )

        # runNonPlayerTurn writes GameStage.activeWeapon before entering
        # the distinct areaAttackByAI wrapper.
        stage.active_weapon = area_selection.weapon_index
        self.state.scene_events.append({
            "type": "non_player_turn_active_weapon_set",
            "method": "GameStage.activeWeapon",
            "unit": active_name,
            "weapon_index": area_selection.weapon_index,
        })
        attack_report = self.execute_area_attack_by_ai(
            field_grid,
            rolls_by_target,
            aim_selection=aim_selection,
        )

        # didAttack and the turn-finished signal belong to the outer
        # runNonPlayerTurn callback, after areaAttackByAI returns.
        did_attack_before = stage.did_attack
        stage.did_attack = True
        self.state.scene_events.append({
            "type": "ai_area_attack_did_attack_set",
            "method": "GameStage.didAttack",
            "before": did_attack_before,
            "after": True,
            "source": "GameStage.runNonPlayerTurn",
        })
        stage.turn_finished_condition_signaled = True
        self.state.scene_events.append({
            "type": "native_condition_signaled",
            "method": "signalTurnFinished",
            "condition": "turnFinishedCondition",
            "predicate": True,
            "source": "GameStage.runNonPlayerTurn",
        })
        self.state.scene_events.append({
            "type": "non_player_turn_area_attack_completed",
            "method": "areaAttackByAI:isEvent:damage:",
            "unit": active_name,
            "weapon_index": attack_report.weapon_index,
            "area_weapon_id": attack_report.area_weapon_id,
            "did_attack": stage.did_attack is True,
            "turn_finished_condition_signaled": stage.turn_finished_condition_signaled,
            "callback_returned_early": True,
        })
        return NonPlayerTurnAreaAttackBranchReport(
            repair_branch=repair_branch,
            active_unit_name=active_name,
            pathfinding_preparation_requested=pathfinding_requested,
            move_pattern=move_pattern,
            attack_preference=attack_preference,
            area_weapon_index=area_selection.weapon_index,
            area_weapon_id=area_selection.area_weapon_id,
            weapon_available=True,
            aim_selection=aim_selection,
            area_attack=attack_report,
            callback_returned_early=True,
            ai_policy_continues=False,
        )

    def prepare_active_unit_turn(
        self,
        *,
        auto_play_mode: bool | None = None,
    ) -> TurnStartReport:
        """Prepare native playATurn state and return its player/AI callback request.

        This does not execute startPlayerTurn / runNonPlayerTurn. The caller
        receives the exact selector request after EN recovery, temporary-PP
        cleanup, action-flag reset, and turnFinishedCondition preparation.
        """
        report = prepare_active_unit_turn(
            self.state,
            auto_play_mode=auto_play_mode,
        )
        self.state.scene_events.append({
            "type": "native_turn_dispatch_requested",
            "method": "playATurn",
            "active_unit": report.active_unit,
            "pilot": report.pilot_name,
            "selector": report.dispatch_selector,
            "player_controlled": report.player_controlled,
            "auto_play_mode": report.auto_play_mode,
            "turn_pp_flags_cleared": list(report.turn_pp_flags_cleared),
            "energy_before": report.became_active.current_energy_before,
            "energy_recovery": report.became_active.energy_recovery,
            "energy_after": report.became_active.current_energy_after,
            "condition_prepared": report.wait_condition_prepared,
        })
        return report

    def find_next_active_unit(self) -> ActiveUnitSelectionReport:
        """Run findNextActiveUnit, Unit.timeElapsed: and GameStage.timeElapsed.

        Native GameStage.findNextActiveUnit updates every live Unit with the
        selected timeTick, then sends GameStage.timeElapsed before returning.
        That method decrements registered $time event predicates and flushes
        any due scene events synchronously. Keep the event dispatch here rather
        than requiring a test or caller to invoke the timer collector manually.
        """
        report = select_next_active_unit(self.state)
        self.state.scene_events.append({
            "type": "active_unit_selection",
            "active_unit": report.active_unit,
            "ordered_units": list(report.ordered_units),
            "remaining_turn": report.remaining_turn,
            "time_tick": report.time_tick,
            "stage_time": report.stage_time,
            "game_over": report.game_over,
            "stage_over": report.stage_over,
        })
        if report.time_tick is not None:
            matches = self.collect_timeelapsed_events(report.time_tick)
            self.state.scene_events.append({
                "type": "game_stage_time_elapsed_completed",
                "method": "GameStage.timeElapsed",
                "time_tick": report.time_tick,
                "matched_event_lines": [
                    event.get("source_line") for event in matches
                ],
                "matched_count": len(matches),
            })
            if self.state.stage.scene_event_queue:
                document = self._active_scenario_document
                if document is None:
                    raise RuntimeError(
                        "GameStage.timeElapsed queued scene events without an active ScenarioDocument"
                    )
                flush = self.flush_scene_events(document)
                self.state.scene_events.append({
                    "type": "time_elapsed_scene_events_flushed",
                    "method": "GameStage.flushSceneEvents",
                    "completed": flush.completed,
                    "dispatched_event_count": len(flush.dispatched_events),
                    "stopped_reason": flush.stopped_reason,
                })
                if not flush.completed:
                    raise RuntimeError(
                        "GameStage.timeElapsed scene-event flush failed: "
                        + "; ".join(flush.diagnostics or [flush.stopped_reason or "unknown reason"])
                    )
        return report

    def prepare_waiting_user_touch(self) -> None:
        """Mirror GameStage.prepareWaitingUserTouch without a blocking OS wait."""
        prepare_waiting_user_touch(self.state)
        self.state.scene_events.append({
            "type": "native_condition_reset",
            "method": "prepareWaitingUserTouch",
            "condition": "userTouchCondition",
            "predicate": False,
        })

    def show_turn_results(self) -> TurnResultsFlushReport:
        """Apply Pilot.flushWillPowerChange and record the screen display request."""
        if self.state.stage.user_touch_wait_prepared is not True:
            raise ValueError("prepareWaitingUserTouch must precede showTurnResults")
        if self.state.stage.turn_results_shown:
            raise ValueError("showTurnResults has already run for this turn")
        report = flush_live_unit_will_power_changes(self.state)
        for item in report.flushed:
            self.state.scene_events.append({
                "type": "pilot_will_power_flushed",
                "unit": item.unit_name,
                "pilot": item.pilot_name,
                "will_before": item.report.will_power_before,
                "pending_change": item.report.pending_will_change,
                "will_after": item.report.will_power_after,
                "displayed_change": item.report.displayed_change,
                "ignored_special_pilot": item.report.ignored_special_pilot,
            })
        for unit_name in report.display_requests:
            self.state.scene_events.append({
                "type": "unit_will_power_display_requested",
                "unit": unit_name,
            })
        mark_turn_results_shown(self.state)
        self.state.scene_events.append({
            "type": "turn_results_screen_show_requested",
            "method": "showTurnResults",
            "units": list(self.state.stage.live_units),
        })
        return report

    def signal_user_touch(self) -> None:
        """Mirror GameStage.signalUserTouch; this is the external UI callback."""
        signal_user_touch(self.state)
        self.state.scene_events.append({
            "type": "native_condition_signaled",
            "method": "signalUserTouch",
            "condition": "userTouchCondition",
            "predicate": True,
        })

    def wait_for_user_touch(self) -> bool:
        """Nonblocking readiness check for native GameStage.waitForUserTouch."""
        return wait_for_user_touch_signal(self.state)

    def finish_turn_presentation(
        self,
        document: ScenarioDocument,
        *,
        max_dispatch_cycles: int = 256,
    ) -> FinishTurnPresentationReport | None:
        """Finish the native hide/music/event tail after the user-touch signal.

        The original order is hideTurnResults, stopBattleMusic, flushSceneEvents.
        The headless runtime records the UI/audio requests and executes the
        existing deterministic scene-event dispatcher; it never blocks for UI.
        """
        stage = self.state.stage
        if not wait_for_user_touch_signal(self.state):
            return None
        if stage.turn_results_shown is not True:
            raise ValueError("showTurnResults must run before finishTurn presentation")
        if stage.turn_presentation_completed:
            raise ValueError("finishTurn presentation has already completed")

        hidden_units = tuple(stage.live_units)
        self.state.scene_events.append({
            "type": "turn_result_screen_hide_requested",
            "method": "hideTurnResults",
        })
        for unit_name in hidden_units:
            self.state.scene_events.append({
                "type": "unit_will_power_hide_requested",
                "method": "hideWillPowerChange",
                "unit": unit_name,
            })
        self.state.scene_events.append({
            "type": "turn_result_battle_reference_clear_requested",
            "method": "setBattle:nil",
        })
        self.state.scene_events.append({
            "type": "battle_music_stop_requested",
            "method": "stopBattleMusic",
        })
        flush_report = self.flush_scene_events(
            document,
            max_dispatch_cycles=max_dispatch_cycles,
        )
        stage.turn_presentation_completed = True
        self.state.scene_events.append({
            "type": "turn_presentation_completed",
            "event_flush_completed": flush_report.completed,
            "event_flush_stopped_reason": flush_report.stopped_reason,
        })
        return FinishTurnPresentationReport(
            hidden_units=hidden_units,
            battle_screen_cleared=True,
            battle_music_stop_requested=True,
            event_flush=flush_report,
        )

    def process_provoking(
        self,
        document: ScenarioDocument,
        *,
        max_dispatch_cycles: int = 256,
    ) -> ProcessProvokingReport:
        """Execute the worker portion of GameStage.processProvoking (ARMv7 0x16729).

        The worker collects the native provokedwith pair using
        GameStage.collectProvokedWithSubject:object:, flushes scene events,
        then schedules finishedProvoking on the main thread without waiting.
        The OS thread and autorelease pool are not created in headless mode;
        the event and state transitions are still executed in native order.
        """
        stage = self.state.stage
        active_name = stage.active_unit
        opponent_name = stage.opponent_unit
        if not isinstance(active_name, str) or not active_name:
            raise ValueError("processProvoking requires a resolved GameStage.activeUnit")
        if not isinstance(opponent_name, str) or not opponent_name:
            raise ValueError("processProvoking requires a resolved GameStage.opponentUnit")
        if active_name not in self.state.units:
            raise ValueError(f"processProvoking active Unit {active_name!r} is not loaded")
        if opponent_name not in self.state.units:
            raise ValueError(f"processProvoking opponent Unit {opponent_name!r} is not loaded")
        # GameStage.battle may still reference the preceding ordinary Battle:
        # native processProvoking does not inspect or clear that property.
        # enterBattle later overwrites it through GameStage.setBattle:.

        matched = collect_pair_events(
            self.state,
            "provokedwith",
            active_name,
            opponent_name,
        )
        self.state.scene_events.append({
            "type": "provoked_events_collected",
            "method": "GameStage.collectProvokedWithSubject:object:",
            "active_unit": active_name,
            "opponent_unit": opponent_name,
            "matched_event_lines": [event.get("source_line") for event in matched],
        })

        flush = self.flush_scene_events(
            document,
            max_dispatch_cycles=max_dispatch_cycles,
        )
        completed = flush.completed
        self.state.scene_events.append({
            "type": "provoking_scene_events_flushed",
            "method": "GameStage.flushSceneEvents",
            "active_unit": active_name,
            "opponent_unit": opponent_name,
            "dispatched_event_count": len(flush.dispatched_events),
            "completed": completed,
            "stopped_reason": flush.stopped_reason,
        })

        callback_requested = False
        if completed:
            # processProvoking calls performSelectorOnMainThread:
            # withObject:waitUntilDone: for finishedProvoking, with nil and NO.
            callback_requested = True
            self.state.scene_events.append({
                "type": "native_main_thread_selector_requested",
                "method": "performSelectorOnMainThread:withObject:waitUntilDone:",
                "selector": "finishedProvoking",
                "object": None,
                "wait_until_done": False,
                "source": "GameStage.processProvoking",
                "thread_handoff_simulated": False,
            })
        else:
            self.state.scene_events.append({
                "type": "process_provoking_stopped",
                "reason": flush.stopped_reason or "scene event dispatch did not complete",
            })

        return ProcessProvokingReport(
            active_unit_name=active_name,
            opponent_unit_name=opponent_name,
            matched_event_lines=tuple(event.get("source_line") for event in matched),
            event_flush=flush,
            main_thread_callback_requested=callback_requested,
            completed=completed and callback_requested,
        )

    def enter_battle(self) -> EnterBattleReport:
        """Mirror GameStage.enterBattle object setup and scene request (ARMv7 0x18071).

        Native order dismisses the active and opponent formations, allocates
        Battle, initializes it with activeUnit/activeWeapon/opponentUnit/
        opponentWeapon, stores GameStage.battle, then calls showBattleScene.
        Attack-result generation, random rolls and Unit.usedWeapon resources
        remain in the existing explicit battle-resolution leaves.
        """
        stage = self.state.stage
        active_name = stage.active_unit
        opponent_name = stage.opponent_unit
        active_weapon = stage.active_weapon
        opponent_weapon = stage.opponent_weapon
        if not isinstance(active_name, str) or not active_name:
            raise ValueError("enterBattle requires a resolved GameStage.activeUnit")
        if not isinstance(opponent_name, str) or not opponent_name:
            raise ValueError("enterBattle requires a resolved GameStage.opponentUnit")
        if active_name == opponent_name:
            raise ValueError("enterBattle attacker and opponent must be different Units")
        if active_name not in self.state.units or opponent_name not in self.state.units:
            raise ValueError("enterBattle requires both UnitState records to be loaded")
        if isinstance(active_weapon, bool) or not isinstance(active_weapon, int):
            raise ValueError("enterBattle requires a resolved GameStage.activeWeapon")
        if isinstance(opponent_weapon, bool) or not isinstance(opponent_weapon, int):
            raise ValueError("enterBattle requires a resolved GameStage.opponentWeapon")
        # The native enterBattle path allocates a fresh Battle and unconditionally
        # stores it through GameStage.setBattle:. The previous GameStage.battle
        # reference can remain populated after an ordinary finishTurn; it is
        # replaced here rather than treated as an active-scene conflict.

        # Preflight completes before the native object graph is mutated.
        battle = BattleState(
            attack_unit=active_name,
            attack_weapon=active_weapon,
            opponent_unit=opponent_name,
            counter_weapon=opponent_weapon,
            is_event=False,
        )

        self.state.scene_events.append({
            "type": "unit_formation_dismiss_requested",
            "method": "GameStage.dismissFormationOfUnit:",
            "unit": active_name,
            "rendered": False,
        })
        self.state.scene_events.append({
            "type": "unit_formation_dismiss_requested",
            "method": "GameStage.dismissFormationOfUnit:",
            "unit": opponent_name,
            "rendered": False,
        })
        stage.battle = battle
        self.state.scene_events.append({
            "type": "battle_initialized",
            "method": "Battle.initWithUnit:weapon:againstUnit:counterWeapon:",
            "attacker": active_name,
            "opponent": opponent_name,
            "weapon_index": active_weapon,
            "counter_weapon": opponent_weapon,
            "is_event": False,
        })
        self.state.scene_events.append({
            "type": "battle_scene_requested",
            "method": "Battle.showBattleScene",
            "attacker": active_name,
            "opponent": opponent_name,
            "primary_attack_result_simulated": False,
            "weapon_resources_consumed": False,
            "rendered": False,
        })
        return EnterBattleReport(
            active_unit_name=active_name,
            opponent_unit_name=opponent_name,
            active_weapon_index=active_weapon,
            opponent_weapon_index=opponent_weapon,
            battle_created=True,
            battle_scene_requested=True,
        )

    def finished_provoking(
        self,
        process_report: ProcessProvokingReport,
    ) -> FinishedProvokingReport:
        """Mirror the main-thread GameStage.finishedProvoking branch (ARMv7 0x18205).

        If the provokedwith event flow re-added sys_battledisagreed, the native
        method signals turnFinishedCondition and skips battle creation.
        Otherwise it calls enterBattle. The event flush and main-thread
        handoff must have completed before this method can run.
        """
        if not isinstance(process_report, ProcessProvokingReport):
            raise ValueError("finishedProvoking requires its processProvoking worker report")
        if not process_report.completed or not process_report.main_thread_callback_requested:
            raise ValueError("finishedProvoking cannot run before processProvoking completes")
        stage = self.state.stage
        if (
            stage.active_unit != process_report.active_unit_name
            or stage.opponent_unit != process_report.opponent_unit_name
        ):
            raise ValueError("processProvoking report no longer matches active/opponent Unit")

        disagreed = "sys_battledisagreed" in self.state.flags
        if disagreed:
            if type(stage.turn_finished_condition_signaled) is not bool:
                raise ValueError("turnFinishedCondition predicate is unresolved")
            if stage.turn_finished_condition_signaled:
                raise ValueError("finishedProvoking cannot signal an already-finished turn")
            stage.turn_finished_condition_signaled = True
            self.state.scene_events.append({
                "type": "native_condition_signaled",
                "method": "signalTurnFinished",
                "condition": "turnFinishedCondition",
                "predicate": True,
                "source": "GameStage.finishedProvoking",
            })
            selector = "signalTurnFinished"
            battle_entry = None
        else:
            battle_entry = self.enter_battle()
            selector = "enterBattle"

        self.state.scene_events.append({
            "type": "finished_provoking_branch_selected",
            "method": "GameStage.finishedProvoking",
            "active_unit": process_report.active_unit_name,
            "opponent_unit": process_report.opponent_unit_name,
            "disagreed_flag_present": disagreed,
            "selector": selector,
        })
        return FinishedProvokingReport(
            active_unit_name=process_report.active_unit_name,
            opponent_unit_name=process_report.opponent_unit_name,
            disagreed_flag_present=disagreed,
            dispatch_selector=selector,
            turn_finished_condition_signaled=stage.turn_finished_condition_signaled,
            battle_entry=battle_entry,
        )

    def continue_after_finished_provoking(
        self,
        process_report: ProcessProvokingReport,
        field_grid: object | None = None,
        *,
        primary_hit_die_roll: int | None = None,
        primary_critical_die_roll: int | None = None,
        counter_hit_die_roll: int | None = None,
        counter_critical_die_roll: int | None = None,
    ) -> FinishedProvokingBattleHandoffReport:
        """Connect finishedProvoking to the real ordinary Battle producer.

        Native main-thread continuation:
          * if sys_battledisagreed is present, finishedProvoking calls
            signalTurnFinished and no Battle is created;
          * otherwise it calls enterBattle, which creates/stores Battle, then
            calls Battle.showBattleScene. That method builds primary and
            optional counter AttackResults, consumes weapon resources and
            requests showBattleAnimation.

        The helper deliberately returns at the asynchronous battleSceneFinished
        boundary. The UI/animation completion callback is still supplied by
        the caller through finish_battle_scene(); it is never fabricated here.
        """
        finished = self.finished_provoking(process_report)
        if finished.dispatch_selector == "signalTurnFinished":
            return FinishedProvokingBattleHandoffReport(
                finished_provoking=finished,
                battle_scene=None,
                awaiting_battle_scene_finish=False,
                turn_finished_condition_signaled=finished.turn_finished_condition_signaled,
            )
        if finished.dispatch_selector != "enterBattle":
            raise ValueError(
                f"finishedProvoking selected unsupported continuation "
                f"{finished.dispatch_selector!r}"
            )
        if finished.battle_entry is None or not finished.battle_entry.battle_created:
            raise RuntimeError("finishedProvoking selected enterBattle without a Battle object")

        if field_grid is None:
            raise ValueError("field_grid is required when finishedProvoking enters battle")
        if (
            isinstance(primary_hit_die_roll, bool)
            or not isinstance(primary_hit_die_roll, int)
            or not 0 <= primary_hit_die_roll < 100
        ):
            raise ValueError(
                "primary_hit_die_roll in 0..99 is required when finishedProvoking enters battle"
            )
        scene = self.execute_battle_show_battle_scene(
            field_grid,
            primary_hit_die_roll=primary_hit_die_roll,
            primary_critical_die_roll=primary_critical_die_roll,
            counter_hit_die_roll=counter_hit_die_roll,
            counter_critical_die_roll=counter_critical_die_roll,
        )
        return FinishedProvokingBattleHandoffReport(
            finished_provoking=finished,
            battle_scene=scene,
            awaiting_battle_scene_finish=scene.awaiting_battle_scene_finish,
            turn_finished_condition_signaled=self.state.stage.turn_finished_condition_signaled,
        )

    def finish_battle_scene(self) -> BattleSceneFinishReport:
        """Mirror Battle.battleSceneFinished (ARMv7 0x27ccc) and its GameStage tail.

        Native order:
          1. apply the primary result to attackUnit -> opponentUnit;
          2. if opponentCountered (counterResult.damage >= 0), apply the
             counter result to opponentUnit -> attackUnit;
          3. read Battle.isEvent; if false set GameStage.didAttack = YES;
          4. always call GameStage.signalTurnFinished, which sets the
             turnFinishedCondition predicate and signals its NSCondition.

        The native signal method waits briefly for the battle-screen transition
        before signaling. Headless execution records the signal state without
        simulating UI timing, threads, or NSCondition blocking.
        """
        battle = self.state.stage.battle
        if not isinstance(battle, BattleState):
            raise ValueError("GameStage has no active native Battle state")
        if not isinstance(battle.is_event, bool):
            raise ValueError("Battle.isEvent flag is unknown")
        if not isinstance(self.state.stage.turn_finished_condition_signaled, bool):
            raise ValueError("GameStage turnFinishedCondition state is unknown")

        did_attack_before = self.state.stage.did_attack
        results = apply_battle_scene_results(self.state)

        if not battle.is_event:
            self.state.stage.did_attack = True

        # Mirror GameStage.signalTurnFinished -> BooleanCondition.signal:
        # set predicate=YES, then signal the underlying NSCondition.
        self.state.stage.turn_finished_condition_signaled = True
        self.state.scene_events.append({
            "type": "native_condition_signaled",
            "method": "signalTurnFinished",
            "condition": "turnFinishedCondition",
            "predicate": True,
        })
        return BattleSceneFinishReport(
            results=results,
            is_event_battle=battle.is_event,
            did_attack_before=did_attack_before,
            did_attack_after=self.state.stage.did_attack,
            turn_finished_condition_signaled=True,
        )


    def finish_event_attack(
        self, document: ScenarioDocument
    ) -> EventAttackFinishReport | None:
        """Mirror GameStage.finishEventAttack (ARMv7 0x1d4f0).

        Native order after waitForUserTouch:
        1. Read the stored Battle AttackResult.
        2. If its destroyed byte is set, call GameStage.crashUnit: on
           Battle.opponentUnit. crashUnit: returns its stored Item and runs
           processKillWithSubject:object:; this is not Battle.finishBattle
           and does not add the returned Item to tempItemBag.
        3. Always call GameStage.checkGameOver.
        4. Clear GameStage.battle.

        Non-destroying event results are presentation-only at this boundary:
        this method does not apply the projected AttackResult HP, ordinary
        Battle result callbacks, finishBattle rewards/Will, or didAttack.
        The UI wait is a nonblocking headless readiness check.
        """
        if not wait_for_user_touch_signal(self.state):
            return None

        stage = self.state.stage
        battle = stage.battle
        if not isinstance(battle, BattleState):
            raise ValueError("finishEventAttack requires the active event Battle")
        if battle.is_event is not True:
            raise ValueError("finishEventAttack requires Battle.isEvent == YES")
        if not isinstance(battle.attack_unit, str) or not battle.attack_unit:
            raise ValueError("event Battle.attackUnit is unknown")
        if not isinstance(battle.opponent_unit, str) or not battle.opponent_unit:
            raise ValueError("event Battle.opponentUnit is unknown")
        if not isinstance(battle.attack_result.destroyed, bool):
            raise ValueError("event Battle AttackResult.destroyed is unknown")

        attacker_name = battle.attack_unit
        opponent_name = battle.opponent_unit
        destroyed = battle.attack_result.destroyed
        kill_report = None
        if destroyed:
            kill_report = self.process_kill_with_subject_object(
                document, attacker_name, opponent_name
            )

        # The original finishEventAttack calls this even when the target
        # survived; checkGameOver is independent of the current event result.
        game_over = self.check_game_over()
        stage.battle = None
        self.state.scene_events.append({
            "type": "event_attack_finished",
            "method": "finishEventAttack",
            "attacker": attacker_name,
            "opponent": opponent_name,
            "destroyed": destroyed,
            "game_over": game_over,
            "battle_cleared": True,
        })
        return EventAttackFinishReport(
            attacker_unit=attacker_name,
            opponent_unit=opponent_name,
            destroyed=destroyed,
            kill_event=kill_report,
            game_over_after=game_over,
            battle_cleared=stage.battle is None,
            completed=kill_report is None or kill_report.completed,
        )

    def _is_stage_over(self) -> bool:
        """Mirror isStageOver: endingName || nextScenarioName || gameOver || isGameStopped."""
        stage = self.state.stage
        return bool(
            stage.ending_name is not None
            or stage.next_scenario_name is not None
            or stage.is_game_over
            or (stage.stop_command or 0) != 0
        )

    @staticmethod
    def _remove_event_identity(
        events: list[dict[str, object]], target: dict[str, object]
    ) -> bool:
        for index, event in enumerate(events):
            if event is target:
                del events[index]
                return True
        return False

    def flush_scene_events(
        self, document: ScenarioDocument, *, max_dispatch_cycles: int = 256
    ) -> EventFlushReport:
        """Dispatch queued native GameEvents with their confirmed action types.

        Action 0 runs the target section; action 1 adds a flag. Each registration
        is removed from eventSet unless the dispatched action re-adds
        sys_preserveevent. The loop repeats while sceneEvents remains non-empty.
        """
        if max_dispatch_cycles < 1:
            raise ValueError("max_dispatch_cycles must be at least one")
        report = EventFlushReport()
        try:
            self.collect_destroyed_events()
        except ValueError as exc:
            report.diagnostics.append(str(exc))
            report.stopped_reason = "destroyed_event_collection_failed"
            return report

        queue = self.state.stage.scene_event_queue
        registrations = self.state.stage.event_set
        cycles = 0
        while queue:
            if self._is_stage_over():
                queue.clear()
                report.stopped_reason = "stage_over"
                self.state.scene_events.append({"type": "scene_events_cleared", "reason": "stage_over"})
                break

            cycles += 1
            if cycles > max_dispatch_cycles:
                report.diagnostics.append(
                    f"sceneEvents did not drain within {max_dispatch_cycles} dispatch cycles"
                )
                report.stopped_reason = "dispatch_cycle_limit"
                break

            # NSMutableSet order is unspecified; source order makes headless
            # replays deterministic while preserving a snapshot for each cycle.
            snapshot = list(registrations)
            progressed = False
            for event in snapshot:
                if self._is_stage_over():
                    queue.clear()
                    report.stopped_reason = "stage_over"
                    self.state.scene_events.append({"type": "scene_events_cleared", "reason": "stage_over"})
                    break
                if not any(pending is event for pending in queue):
                    continue

                self._remove_event_identity(queue, event)
                progressed = True
                self.state.flags.discard("sys_preserveevent")
                action = event.get("action")
                argument = event.get("argument")

                if action == 0:
                    target = event.get("target_section") or argument
                    if not isinstance(target, str) or not target:
                        report.diagnostics.append(
                            f"event at line {event.get('source_line')} has no valid go target"
                        )
                        report.stopped_reason = "invalid_go_target"
                        break
                    target_report = self.execute_section(document, target)
                    report.target_reports.append(target_report)
                    if not target_report.completed:
                        report.diagnostics.extend(target_report.diagnostics)
                        if target_report.stopped_at is not None:
                            report.diagnostics.append(
                                f"target section {target!r} stopped at line "
                                f"{target_report.stopped_at.line}: {target_report.stopped_at.detail}"
                            )
                        report.stopped_reason = "target_section_failed"
                elif action == 1:
                    if not isinstance(argument, str) or not argument:
                        report.diagnostics.append(
                            f"event at line {event.get('source_line')} has no valid save flag"
                        )
                        report.stopped_reason = "invalid_save_argument"
                        break
                    self.state.flags.add(argument)
                else:
                    report.diagnostics.append(
                        f"event at line {event.get('source_line')} has unsupported native action {action!r}"
                    )
                    report.stopped_reason = "unsupported_event_action"
                    break

                preserved = "sys_preserveevent" in self.state.flags
                if not preserved:
                    self._remove_event_identity(registrations, event)
                dispatch = {
                    "source_line": event.get("source_line"),
                    "action": action,
                    "argument": argument,
                    "preserved": preserved,
                }
                report.dispatched_events.append(dispatch)
                self.state.scene_events.append({"type": "event_dispatched", **dispatch})
                if report.stopped_reason == "target_section_failed":
                    break

            if report.stopped_reason is not None:
                break
            if queue and not progressed:
                report.diagnostics.append(
                    "sceneEvents contains an event that is not present in the eventSet snapshot"
                )
                report.stopped_reason = "orphaned_scene_event"
                break
        return report


    def execute_section(
        self,
        document: ScenarioDocument,
        section_label: str,
        *,
        event_attack_rolls: Mapping[int, EventAttackRolls] | None = None,
        event_area_attack_rolls: Mapping[int, Mapping[str, EventAttackRolls]] | None = None,
        event_area_attack_field_grids: Mapping[int, FieldTypeGrid] | None = None,
    ) -> ExecutionReport:
        report = ExecutionReport(document.source, section_label)
        plan = build_scenario_plan(document)
        if document.diagnostics:
            report.diagnostics.extend(document.diagnostics)
            return report
        section = next((s for s in document.sections if s.label == section_label), None)
        if section is None:
            report.diagnostics.append(f"{document.source}: section {section_label!r} not found")
            return report
        self._active_scenario_document = document
        # Do not reject semantic warnings in branches that the native
        # conditional interpreter will skip. Active commands are validated at
        # their own dispatch point below.

        # GameStage metadata is set from the header before event block execution.
        meta = plan.metadata
        self.state.stage.scenario_name = Path(document.source).stem
        self.state.stage.stage_title = meta.title
        self.state.stage.map_image_filename = meta.map_image
        self.state.stage.map_data_filename = meta.map_data
        self.state.stage.bgm_name = meta.bgm
        self.state.stage.win_condition = meta.win_condition
        self.state.stage.lose_condition = meta.lose_condition

        conditional_stack: list[_ConditionalFrame] = []

        def branch_is_active() -> bool:
            return all(frame.active for frame in conditional_stack)

        def record_control(node: Directive, detail: str) -> None:
            report.executed.append(
                ExecutionRecord(section_label, node.line, node.name, "executed", detail)
            )

        for node in section.nodes:
            if not isinstance(node, Directive):
                # Dialogue and comment lines belong to the UI layer and are
                # preserved by the parser, but are not executed in this runner.
                continue
            name = node.name
            try:
                if name == "if":
                    parent_active = branch_is_active()
                    condition = evaluate_condition(node.payload, self.state) if parent_active else False
                    conditional_stack.append(_ConditionalFrame(
                        parent_active=parent_active,
                        branch_taken=condition,
                        active=parent_active and condition,
                    ))
                    record_control(node, f"#if evaluated to {condition}" if parent_active
                                   else "#if nested in an inactive parent; expression not evaluated")
                    continue

                if name == "elseif":
                    if not conditional_stack:
                        raise ValueError("#elseif without an open #if")
                    frame = conditional_stack[-1]
                    if frame.else_seen:
                        raise ValueError("#elseif after #else")
                    should_evaluate = frame.parent_active and not frame.branch_taken
                    condition = evaluate_condition(node.payload, self.state) if should_evaluate else False
                    frame.active = should_evaluate and condition
                    frame.branch_taken = frame.branch_taken or condition
                    record_control(node, f"#elseif evaluated to {condition}" if should_evaluate
                                   else "#elseif skipped because a prior branch was selected or parent is inactive")
                    continue

                if name == "else":
                    if not conditional_stack:
                        raise ValueError("#else without an open #if")
                    frame = conditional_stack[-1]
                    if frame.else_seen:
                        raise ValueError("duplicate #else")
                    frame.else_seen = True
                    frame.active = frame.parent_active and not frame.branch_taken
                    frame.branch_taken = True
                    record_control(node, f"#else active={frame.active}")
                    continue

                if name == "endif":
                    if not conditional_stack:
                        raise ValueError("#endif without an open #if")
                    conditional_stack.pop()
                    record_control(node, "conditional block closed")
                    continue

                if not branch_is_active():
                    continue

                refs = [t for t in node.tokens if t.kind == "REFERENCE"]
                if name == "attack":
                    expected = ("unit", "unit", "weapon", "hit")
                    actual = tuple(token.name for token in refs)
                    if actual != expected or len(refs) != 4 or any(
                        not token.argument for token in refs
                    ):
                        raise ValueError(
                            "#attack requires $unit(attacker) $unit(opponent) "
                            "$weapon(index) $hit(damage)"
                        )
                    try:
                        weapon_index = int(refs[2].argument or "", 10)
                        damage_argument = int(refs[3].argument or "", 10)
                    except ValueError as exc:
                        raise ValueError("#attack $weapon and $hit arguments must be decimal integers") from exc
                    attacker_name = refs[0].argument or ""
                    opponent_name = refs[1].argument or ""
                    attacker_state = self.state.units.get(attacker_name)
                    if attacker_state is not None and attacker_state.weapon_info_set is None:
                        resolve_unit_info(attacker_state)
                    area_selection = unit_area_weapon_selection(self.state, attacker_name)
                    if area_selection.weapon_index == weapon_index:
                        area_rolls = (
                            None if event_area_attack_rolls is None
                            else event_area_attack_rolls.get(node.line)
                        )
                        if area_rolls is None:
                            raise ValueError(
                                f"per-target EventAttackRolls were not supplied for generic area #attack at line {node.line}"
                            )
                        area_grid = (
                            None if event_area_attack_field_grids is None
                            else event_area_attack_field_grids.get(node.line)
                        )
                        attack_report = self.execute_generic_event_area_attack_command(
                            document,
                            attacker_name,
                            opponent_name,
                            weapon_index,
                            damage_argument,
                            rolls_by_target=area_rolls,
                            field_grid=area_grid,
                        )
                        detail = (
                            f"generic event-area attack ID {attack_report.area_weapon_id}; "
                            f"targets={len(attack_report.target_reports)}; "
                            f"resources consumed once; waiting for external user touch"
                        )
                    else:
                        rolls = None if event_attack_rolls is None else event_attack_rolls.get(node.line)
                        if rolls is None:
                            raise ValueError(
                                f"deterministic EventAttackRolls were not supplied for #attack at line {node.line}"
                            )
                        attack_report = self.execute_event_attack_command(
                            document,
                            attacker_name,
                            opponent_name,
                            weapon_index,
                            damage_argument,
                            rolls=rolls,
                        )
                        detail = (
                            f"ordinary event Battle created for weapon {weapon_index}; "
                            f"damage branch={attack_report.damage_override.branch}; "
                            "waiting for external user touch (UI/animation not rendered)"
                        )
                elif name == "join" and len(refs) == 1 and refs[0].name == "pilot":
                    detail = self._apply_join(refs[0].argument or "")
                elif name == "mount" and len(refs) == 2 and refs[0].name == "unit" and refs[1].name == "pilot":
                    detail = self._apply_mount(refs[0].argument or "", refs[1].argument or "")
                elif name == "set":
                    detail = self._apply_set(node, section_label, document.source)
                elif name == "move":
                    detail = self._apply_move(node)
                elif name == "place":
                    detail = self._apply_place(node)
                elif name == "earn":
                    detail = self._apply_earn(node)
                elif name in {"upgrade", "enhance"} and len(refs) == 1 and refs[0].name == "unit":
                    detail = self._apply_unit_transformation(name, refs[0].argument or "")
                elif name == "optimus" and len(refs) == 1 and refs[0].name == "unit":
                    detail = self._apply_unit_optimus(refs[0].argument or "")
                elif name == "appear" and len(refs) == 1 and refs[0].name in {"unit", "pilot"}:
                    if refs[0].name == "pilot":
                        pilot = self._pilot(refs[0].argument or "")
                        if not pilot.unit_name:
                            raise ValueError(f"pilot {pilot.name!r} has no mounted unit for #appear")
                        unit_name = pilot.unit_name
                    else:
                        unit_name = refs[0].argument or ""
                    detail = self._apply_appear(unit_name)
                elif name == "disappear" and len(refs) == 1 and refs[0].name == "unit":
                    detail = self._apply_disappear(refs[0].argument or "")
                elif name == "ignite" and len(refs) == 1 and refs[0].name in {"unit", "pilot"}:
                    detail = self._apply_ignite(refs[0].name or "", refs[0].argument or "")
                elif name in {"bluewing", "movebluewing"} and len(refs) == 1 and refs[0].name == "pos":
                    detail = self._apply_bluewing(name, refs[0].argument or "")
                elif name == "outburst" and len(refs) == 1 and refs[0].name == "unit":
                    detail = self._apply_outburst(refs[0].argument or "")
                elif name == "dismount" and len(refs) == 1 and refs[0].name == "pilot":
                    detail = self._apply_dismount(refs[0].argument or "")
                elif name == "board" and len(refs) == 2 and refs[0].name == "unit" and refs[1].name == "pilot":
                    detail = self._apply_board(refs[0].argument or "", refs[1].argument or "")
                elif name == "resurrect" and len(refs) == 1 and refs[0].name == "unit":
                    detail = self._apply_resurrect(refs[0].argument or "")
                elif name == "retreat" and not refs:
                    detail = self._apply_retreat()
                elif name == "depart" and len(refs) == 1 and refs[0].name == "pilot":
                    detail = self._apply_depart(refs[0].argument or "")
                elif name in {"save", "delete"}:
                    if len(refs) != 1 or refs[0].name != "flag" or not refs[0].argument:
                        raise ValueError(f"#{name} requires exactly one non-empty $flag(...) reference")
                    flag_name = refs[0].argument
                    if name == "save":
                        self.state.flags.add(flag_name)
                    else:
                        self.state.flags.discard(flag_name)
                    self.state.scene_events.append({
                        "type": "flag_saved" if name == "save" else "flag_deleted",
                        "flag": flag_name,
                    })
                    detail = "GameStage.flagSet updated"
                elif name == "gostage":
                    detail = self._apply_go_stage(node)
                elif name == "addvis":
                    detail = self._apply_add_visual(node)
                elif name == "subvis":
                    detail = self._apply_remove_visual(node)
                elif name == "when":
                    detail = self._register_when(node, section_label, document.source)
                elif name == "endchat":
                    # No chat UI is present in headless mode; this is a known
                    # control marker, not a game-state mutation.
                    detail = "chat UI marker consumed (no UI in headless mode)"
                else:
                    record = ExecutionRecord(section_label, node.line, name, "unsupported",
                                             "runtime semantics are not implemented; execution halted")
                    report.stopped_at = record
                    break
                status = "partial" if name == "set" and "unsupported attribute(s) retained raw" in detail else "executed"
                if name == "mount":
                    status = "partial"  # Visual/resource reset side effects are not rendered.
                if name == "earn":
                    status = "partial"  # Inventory state is mirrored; acquired-item popup is not rendered.
                if name in {"upgrade", "enhance", "optimus"}:
                    status = "partial"  # Native state mutation is modeled; sprite/weapon presentation is not rendered.
                if name in {"appear", "disappear"}:
                    status = "partial"  # Map membership changes are mirrored; animations are not rendered.
                if name in {"ignite", "when", "move", "place", "outburst", "bluewing", "movebluewing", "attack", "addvis", "subvis"}:
                    status = "partial"  # Effects, battle UI/animations, and the event user-touch wait are not rendered.
                report.executed.append(ExecutionRecord(section_label, node.line, name, status, detail))
            except (ValueError, KeyError) as exc:
                report.diagnostics.append(f"{document.source}:{node.line}: #{name}: {exc}")
                report.stopped_at = ExecutionRecord(section_label, node.line, name, "error", str(exc))
                break

        if report.stopped_at is None and conditional_stack:
            report.diagnostics.append(
                f"{document.source}: section {section_label!r} ended with {len(conditional_stack)} open conditional block(s)"
            )
        return report


def execute_file(
    path: Path,
    section_label: str = "1",
    *,
    allow_placeholders: bool = True,
    map_directory: Path | None = None,
) -> tuple[RuntimeState, ExecutionReport]:
    runtime = HeadlessScenarioRuntime(
        allow_placeholders=allow_placeholders, map_directory=map_directory
    )
    report = runtime.execute_section(parse_file(path), section_label)
    return runtime.state, report