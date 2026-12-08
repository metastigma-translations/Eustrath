"""Native GameStage defensive-PP expectation probe semantics.

The original ARMv7 GameStage.unit:mayUsePP:minWill:expectation: temporarily
activates a Pilot PP, evaluates Map.battleExpectation:, cancels the temporary
activation, and permanently activates the PP only when the returned score is
strictly better than the caller's current expectation. The Map expectation
scorer is implemented as a separate headless operation; callers may inject
results for isolated tests, while HeadlessScenarioRuntime uses the native
outer Map scorer by default.
"""
from __future__ import annotations

from dataclasses import dataclass
from collections import deque
from collections.abc import Mapping, Sequence
import math
import struct
from typing import Callable

from tools.combat_calculation import (
    arch_thunder_manhattan_distance,
    attack_expectation_with_weapon,
    calculate_attack_with_weapon,
    unit_attack_accuracy_thresholds,
    weapon_info_against_unit,
)
from tools.combat_resources import unit_is_area_weapon, unit_is_weapon_available
from tools.runtime_state import Position
from tools.validate_maps import FieldTypeGrid
from tools.unit_movement_stats import active_pp_level, calculate_unit_movement_stats
from tools.mobility_map import (
    MobilityMap,
    build_mobility_map,
    build_unit_placement_grid,
)

from tools.pilot_info import (
    PilotPPActivationReport,
    activate_pilot_pp,
    pilot_cancel_temp_act_pp,
    pilot_can_use_pp,
    pilot_temp_act_pp,
)
from tools.runtime_state import RuntimeState


@dataclass(frozen=True)
class NativeBattleExpectation:
    """The 28-byte ARMv7 struct returned by Map.battleExpectation:.

    Objective-C encoding: `{?=di{?=ii}@i}`
    - +0x00: binary64 expectation score
    - +0x08..+0x1b: five opaque 32-bit native payload words

    The payload is retained byte-for-byte; only the double at +0x00 is
    interpreted by GameStage.unit:mayUsePP:minWill:expectation:.
    """

    score: float
    opaque_tail: bytes = bytes(20)

    def __post_init__(self) -> None:
        if isinstance(self.score, bool) or not isinstance(self.score, (int, float)):
            raise ValueError("native battle expectation score must be a number")
        if not isinstance(self.opaque_tail, bytes) or len(self.opaque_tail) != 20:
            raise ValueError("native battle expectation payload must be exactly 20 bytes")

    def to_native_bytes(self) -> bytes:
        return struct.pack("<d", float(self.score)) + self.opaque_tail

    @classmethod
    def from_native_bytes(cls, data: bytes) -> "NativeBattleExpectation":
        if not isinstance(data, bytes) or len(data) != 28:
            raise ValueError("native battle expectation must be exactly 28 bytes")
        score = struct.unpack_from("<d", data, 0)[0]
        return cls(score=score, opaque_tail=data[8:])


@dataclass(frozen=True)
class NativePPExpectationAttempt:
    """Outcome of one GameStage.unit:mayUsePP:minWill:expectation: probe."""

    unit_name: str
    pilot_name: str | None
    ability_index: int
    minimum_will: int
    current_expectation: NativeBattleExpectation
    candidate_expectation: NativeBattleExpectation | None
    can_use_pp: bool
    will_gate_passed: bool
    temporary_activation_succeeded: bool
    temporary_activation_cancelled: bool
    expectation_improved: bool
    pp_activation: PilotPPActivationReport | None

    @property
    def activated(self) -> bool:
        return self.pp_activation is not None


ExpectationEvaluator = Callable[[RuntimeState, str], NativeBattleExpectation]


@dataclass(frozen=True)
class NativeDefensivePPActionsReport:
    """Ordered PP9 / PP10 / PP12 defensive expectation probes in runNonPlayerTurn."""

    unit_name: str
    initial_expectation: NativeBattleExpectation
    final_expectation: NativeBattleExpectation
    attempts: tuple[NativePPExpectationAttempt, ...]
    map_expectation_report: NativeMapBattleExpectationReport | None = None

    @property
    def activated_indices(self) -> tuple[int, ...]:
        return tuple(
            attempt.ability_index for attempt in self.attempts if attempt.activated
        )


def evaluate_native_defensive_pp_sequence(
    state: RuntimeState,
    unit_name: str,
    initial_expectation: NativeBattleExpectation,
    evaluate_candidate: ExpectationEvaluator,
) -> NativeDefensivePPActionsReport:
    """Mirror the defensive PP9 / PP10 / PP12 sequence in runNonPlayerTurn.

    Disassembly at GameStage.runNonPlayerTurn (0x1dc20):
    - PP9 is always tried first with minimum Will 110.
    - If PP9 improves the expectation, branch directly to the next callback
      block and skip PP10 / PP12.
    - Otherwise, try PP10 with minimum Will 110, then PP12 with minimum Will
      125. PP12 is evaluated against the expectation value left by PP10,
      including an activated PP10, when PP10 improved it.

    This composes the order and thresholds around the exact mayUsePP helper.
    This leaf composes the order around an injected evaluator. The runtime's
    default evaluator now supplies the reconstructed native Map scorer.
    """
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if not isinstance(unit_name, str) or not unit_name:
        raise ValueError("unit_name must be non-empty")
    if not isinstance(initial_expectation, NativeBattleExpectation):
        raise ValueError("initial_expectation must be a NativeBattleExpectation")
    if not callable(evaluate_candidate):
        raise ValueError("evaluate_candidate must be callable")

    unit = state.units.get(unit_name)
    if unit is None:
        raise ValueError(f"Unit {unit_name!r} is not loaded")

    attempts: list[NativePPExpectationAttempt] = []
    current = initial_expectation
    for ability_index, minimum_will in ((9, 110), (10, 110), (12, 125)):
        attempt = try_activate_pp_for_better_expectation(
            state,
            unit_name,
            ability_index,
            minimum_will,
            current,
            evaluate_candidate,
        )
        attempts.append(attempt)
        if attempt.expectation_improved:
            assert attempt.candidate_expectation is not None
            current = attempt.candidate_expectation
            if ability_index == 9:
                break

    state.scene_events.append({
        "type": "non_player_defensive_pp_sequence_completed",
        "method": "GameStage.runNonPlayerTurn",
        "unit": unit_name,
        "attempted_indices": [attempt.ability_index for attempt in attempts],
        "activated_indices": [
            attempt.ability_index for attempt in attempts if attempt.activated
        ],
        "initial_score": initial_expectation.score,
        "final_score": current.score,
        "map_expectation_evaluator_injected": True,
    })
    return NativeDefensivePPActionsReport(
        unit_name=unit_name,
        initial_expectation=initial_expectation,
        final_expectation=current,
        attempts=tuple(attempts),
    )


def try_activate_pp_for_better_expectation(
    state: RuntimeState,
    unit_name: str,
    ability_index: int,
    minimum_will: int,
    current_expectation: NativeBattleExpectation,
    evaluate_candidate: ExpectationEvaluator,
) -> NativePPExpectationAttempt:
    """Mirror GameStage.unit:mayUsePP:minWill:expectation: (IMP 0x1d981).

    Native order:
    1. Read Unit.pilot; nil Pilot messaging returns NO.
    2. Require Pilot.canUsePP:.
    3. Require current Pilot Will strictly greater than minimum_will.
    4. Call Pilot.tempActPP: (which itself rechecks canUsePP:).
    5. Evaluate the candidate Map battle expectation with the temporary PP.
    6. Always call Pilot.cancelTempActPP: before comparing results.
    7. Only when candidate score is strictly greater, permanently call
       Pilot.activatePP: and copy the complete 28-byte expectation result.

    `evaluate_candidate` supplies the result of the separate native Map
    expectation calculation. This helper does not approximate that scorer.
    """

    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if not isinstance(unit_name, str) or not unit_name:
        raise ValueError("unit_name must be non-empty")
    if (
        isinstance(ability_index, bool)
        or not isinstance(ability_index, int)
        or not 0 <= ability_index < 15
    ):
        raise ValueError("ability_index must be in the native 0..14 range")
    if isinstance(minimum_will, bool) or not isinstance(minimum_will, int):
        raise ValueError("minimum_will must be an integer")
    if not isinstance(current_expectation, NativeBattleExpectation):
        raise ValueError("current_expectation must be a NativeBattleExpectation")
    if not callable(evaluate_candidate):
        raise ValueError("evaluate_candidate must be callable")

    unit = state.units.get(unit_name)
    if unit is None:
        raise ValueError(f"Unit {unit_name!r} is not loaded")
    pilot_name = unit.pilot_name
    if pilot_name is None:
        return NativePPExpectationAttempt(
            unit_name, None, ability_index, minimum_will,
            current_expectation, None, False, False, False, False, False, None,
        )
    pilot = state.pilots.get(pilot_name)
    if pilot is None:
        raise ValueError(
            f"Unit {unit_name!r} references unloaded Pilot {pilot_name!r}"
        )

    can_use = pilot_can_use_pp(state, pilot_name, ability_index)
    if not can_use:
        state.scene_events.append({
            "type": "ai_pp_expectation_skipped",
            "method": "GameStage.unit:mayUsePP:minWill:expectation:",
            "unit": unit_name,
            "pilot": pilot_name,
            "ability_index": ability_index,
            "reason": "Pilot.canUsePP: returned NO",
        })
        return NativePPExpectationAttempt(
            unit_name, pilot_name, ability_index, minimum_will,
            current_expectation, None, False, False, False, False, False, None,
        )

    will_gate = pilot.will_power > minimum_will
    if not will_gate:
        state.scene_events.append({
            "type": "ai_pp_expectation_skipped",
            "method": "GameStage.unit:mayUsePP:minWill:expectation:",
            "unit": unit_name,
            "pilot": pilot_name,
            "ability_index": ability_index,
            "minimum_will": minimum_will,
            "will_power": pilot.will_power,
            "reason": "Pilot Will did not exceed minimum",
        })
        return NativePPExpectationAttempt(
            unit_name, pilot_name, ability_index, minimum_will,
            current_expectation, None, True, False, False, False, False, None,
        )

    temporary = pilot_temp_act_pp(state, pilot_name, ability_index)
    if not temporary:
        state.scene_events.append({
            "type": "ai_pp_expectation_skipped",
            "method": "GameStage.unit:mayUsePP:minWill:expectation:",
            "unit": unit_name,
            "pilot": pilot_name,
            "ability_index": ability_index,
            "reason": "Pilot.tempActPP: returned without enabling temporary PP",
        })
        return NativePPExpectationAttempt(
            unit_name, pilot_name, ability_index, minimum_will,
            current_expectation, None, True, True, False, False, False, None,
        )

    candidate: NativeBattleExpectation | None = None
    cancelled = False
    try:
        candidate = evaluate_candidate(state, unit_name)
        if not isinstance(candidate, NativeBattleExpectation):
            raise ValueError(
                "expectation evaluator must return a NativeBattleExpectation"
            )
    finally:
        cancelled = pilot_cancel_temp_act_pp(pilot, ability_index)
        state.scene_events.append({
            "type": "ai_pp_expectation_temporary_state_cancelled",
            "method": "Pilot.cancelTempActPP:",
            "pilot": pilot_name,
            "ability_index": ability_index,
            "cancelled": cancelled,
        })

    if not cancelled:
        raise AssertionError(
            "Pilot.tempActPP: succeeded but cancelTempActPP: did not clear its temporary flag"
        )

    improved = candidate.score > current_expectation.score
    activation = None
    if improved:
        activation = activate_pilot_pp(state, pilot_name, ability_index)
        state.scene_events.append({
            "type": "ai_pp_expectation_improved",
            "method": "GameStage.unit:mayUsePP:minWill:expectation:",
            "unit": unit_name,
            "pilot": pilot_name,
            "ability_index": ability_index,
            "current_score": current_expectation.score,
            "candidate_score": candidate.score,
            "pp_activated": True,
            "expectation_copied": True,
        })
    else:
        state.scene_events.append({
            "type": "ai_pp_expectation_not_improved",
            "method": "GameStage.unit:mayUsePP:minWill:expectation:",
            "unit": unit_name,
            "pilot": pilot_name,
            "ability_index": ability_index,
            "current_score": current_expectation.score,
            "candidate_score": candidate.score,
            "pp_activated": False,
            "expectation_copied": False,
        })

    return NativePPExpectationAttempt(
        unit_name=unit_name,
        pilot_name=pilot_name,
        ability_index=ability_index,
        minimum_will=minimum_will,
        current_expectation=current_expectation,
        candidate_expectation=candidate,
        can_use_pp=True,
        will_gate_passed=True,
        temporary_activation_succeeded=True,
        temporary_activation_cancelled=cancelled,
        expectation_improved=improved,
        pp_activation=activation,
    )


@dataclass(frozen=True)
class NativeWeaponForAttack:
    """Result of Unit.weaponForAttackAgainst:hasMoved:isCounter:."""

    unit_name: str
    target_unit_name: str
    weapon_index: int
    distance: int
    moved: bool
    is_counter: bool
    normal_damage: int
    hit_chance: int
    energy_consumption: int


@dataclass(frozen=True)
class NativeBattleExpectationOfUnitReport:
    """Semantic headless result of Map.battleExpectationOfUnit:atPosition:moved:.

    The native return also contains an Objective-C Unit pointer. The report
    keeps that target as a stable unit name rather than fabricating a process
    address. The numeric score is exact; its opaque native payload is retained
    as zero bytes until the process-pointer payload is represented separately.
    """

    unit_name: str
    queried_position: Position
    moved: bool
    expectation: NativeBattleExpectation
    selected_weapon_index: int
    opponent_unit_name: str | None
    opponent_weapon_index: int
    own_attack_score: float
    counter_attack_score: float


def native_unit_is_enemy(
    state: RuntimeState,
    unit_name: str,
    other_unit_name: str,
) -> bool:
    """Mirror Unit.isEnemyUnit: via Pilot.isEnemy: (ARMv7 IMPs 0xe4c1/0xc3b1).

    A Unit without its own Pilot returns NO. Otherwise Pilot.isEnemy: treats
    a missing opposing Pilot as an enemy and compares Pilot faction ivars.
    Unit.faction and playerControlled are not inputs to this predicate.
    """
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if unit_name == other_unit_name:
        return False
    unit = state.units.get(unit_name)
    other = state.units.get(other_unit_name)
    if unit is None or other is None:
        raise ValueError("both Units must be loaded")

    if unit.pilot_name is None:
        return False
    pilot = state.pilots.get(unit.pilot_name)
    if pilot is None:
        raise ValueError(
            f"unit {unit_name!r} references unloaded Pilot {unit.pilot_name!r}"
        )
    if other.pilot_name is None:
        return True
    other_pilot = state.pilots.get(other.pilot_name)
    if other_pilot is None:
        raise ValueError(
            f"unit {other_unit_name!r} references unloaded Pilot {other.pilot_name!r}"
        )
    if (
        isinstance(pilot.faction, bool)
        or not isinstance(pilot.faction, int)
        or isinstance(other_pilot.faction, bool)
        or not isinstance(other_pilot.faction, int)
    ):
        raise ValueError("Pilot faction values are unresolved")
    return pilot.faction != other_pilot.faction


def native_weapon_for_attack(
    state: RuntimeState,
    unit_name: str,
    target_unit_name: str,
    field_grid: FieldTypeGrid,
    *,
    moved: bool,
    is_counter: bool,
) -> NativeWeaponForAttack:
    """Mirror Unit.weaponForAttackAgainst:hasMoved:isCounter: (IMP 0x29469).

    The native loop scans weapon indexes in ascending order, applies
    isWeaponAvailable:distance:moved:isCounter:, excludes area entries, then
    compares normal damage, hit chance, target HP, energy and the attacker's
    good/excellent accuracy thresholds. Equal candidates keep the earlier
    weapon. moved and is_counter are independent native arguments.
    """
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if type(moved) is not bool or type(is_counter) is not bool:
        raise ValueError("moved and is_counter must be booleans")
    if not isinstance(field_grid, FieldTypeGrid):
        raise ValueError("field_grid must be a FieldTypeGrid")
    unit = state.units.get(unit_name)
    target = state.units.get(target_unit_name)
    if unit is None or target is None:
        raise ValueError("attacking and target Units must be loaded")
    if unit.cell_position is None or target.cell_position is None:
        raise ValueError("attacking and target Unit positions must be resolved")
    target_hp = target.current_hp
    if isinstance(target_hp, bool) or not isinstance(target_hp, int):
        raise ValueError(f"target Unit {target_unit_name!r} HP is unresolved")
    if (
        isinstance(unit.num_weapons, bool)
        or not isinstance(unit.num_weapons, int)
        or unit.num_weapons < 0
    ):
        raise ValueError(f"Unit {unit_name!r} numWeapons is unresolved")
    excellent, good, _poor = unit_attack_accuracy_thresholds(state, unit_name)
    distance = arch_thunder_manhattan_distance(
        unit.cell_position, target.cell_position
    )

    best_index = -1
    best_damage = 0
    best_hit = 0
    best_energy = 0
    for weapon_index in range(unit.num_weapons):
        if not unit_is_weapon_available(
            state,
            unit_name,
            weapon_index,
            distance=distance,
            moved=moved,
            is_counter=is_counter,
        ):
            continue
        if unit_is_area_weapon(state, unit_name, weapon_index).is_area_weapon:
            continue

        calculation = calculate_attack_with_weapon(
            state, unit_name, target_unit_name, weapon_index, field_grid
        )
        energy = weapon_info_against_unit(
            state, unit_name, target_unit_name, weapon_index
        ).energy_consumption
        if unit.pilot_name is not None and active_pp_level(
            state, unit.pilot_name, 14
        ) != 0:
            energy = 0
        candidate_damage = calculation.normal_damage
        candidate_hit = calculation.hit_chance

        replace = best_index < 0
        if not replace:
            if best_hit < good:
                if best_hit < candidate_hit:
                    replace = True
            elif target_hp <= candidate_damage:
                if candidate_hit >= excellent and best_energy > energy:
                    replace = True
                elif candidate_hit > best_hit:
                    replace = True
            elif target_hp > best_damage and best_damage < candidate_damage:
                if candidate_hit >= good or best_hit < candidate_hit:
                    replace = True

        if replace:
            best_index = weapon_index
            best_damage = candidate_damage
            best_hit = candidate_hit
            best_energy = energy

    return NativeWeaponForAttack(
        unit_name=unit_name,
        target_unit_name=target_unit_name,
        weapon_index=best_index,
        distance=distance,
        moved=moved,
        is_counter=is_counter,
        normal_damage=best_damage,
        hit_chance=best_hit,
        energy_consumption=best_energy,
    )


def evaluate_native_battle_expectation_of_unit(
    state: RuntimeState,
    unit_name: str,
    position: Position,
    moved: bool,
    field_grid: FieldTypeGrid,
) -> NativeBattleExpectationOfUnitReport:
    """Mirror Map.battleExpectationOfUnit:atPosition:moved: (IMP 0x9cfd).

    The active Unit is temporarily moved to the candidate cell. The method
    scans liveUnits in order, ignores itself and non-enemies, obtains each
    enemy's counter weapon with hasMoved=NO/isCounter=YES, and scores that
    counter. It then obtains the active Unit's weapon using the caller's moved
    flag and isCounter=NO. A candidate is discarded when that own weapon index
    is negative (native branch at Thumb 0x9e28 -> 0x9e9e); an enemy's counter
    weapon alone does not make it an eligible target. The active Unit.attackType
    combines the two scores:
    type 0/default: own; type 1: own/3-counter; type 2: own-counter/2;
    type 3: own-counter/10. Strict greater-than preserves the first tie.
    The original position is restored on all exits, including exceptions.
    """
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if not isinstance(position, Position):
        raise ValueError("position must be a Position")
    if type(moved) is not bool:
        raise ValueError("moved must be a boolean")
    if not isinstance(field_grid, FieldTypeGrid):
        raise ValueError("field_grid must be a FieldTypeGrid")
    unit = state.units.get(unit_name)
    if unit is None:
        raise ValueError(f"active Unit {unit_name!r} is not loaded")
    original_position = unit.cell_position
    if original_position is None:
        raise ValueError(f"active Unit {unit_name!r} position is unresolved")
    attack_type = unit.attack_type
    if isinstance(attack_type, bool) or not isinstance(attack_type, int):
        raise ValueError(f"active Unit {unit_name!r} attackType is unresolved")

    best_score: float | None = None
    best_weapon = -1
    best_opponent: str | None = None
    best_counter_weapon = -1
    best_own_score = 0.0
    best_counter_score = 0.0
    try:
        unit.cell_position = position
        for other_name in tuple(state.stage.live_units):
            if other_name == unit_name:
                continue
            if other_name not in state.units:
                raise ValueError(f"live Unit {other_name!r} is not loaded")
            if not native_unit_is_enemy(state, unit_name, other_name):
                continue

            counter = native_weapon_for_attack(
                state,
                other_name,
                unit_name,
                field_grid,
                moved=False,
                is_counter=True,
            )
            counter_score = 0.0
            if counter.weapon_index >= 0:
                counter_score = attack_expectation_with_weapon(
                    state,
                    other_name,
                    unit_name,
                    counter.weapon_index,
                    field_grid,
                    is_counter=True,
                ).score

            own = native_weapon_for_attack(
                state,
                unit_name,
                other_name,
                field_grid,
                moved=moved,
                is_counter=False,
            )
            # Native Map.battleExpectationOfUnit branches out at Thumb
            # 0x9e28 when Unit.weaponForAttackAgainst: returns a negative
            # index for the active Unit. The opposing counter selection is
            # diagnostic input only; it cannot make an otherwise unattainable
            # enemy a selected target.
            if own.weapon_index < 0:
                continue

            own_score = attack_expectation_with_weapon(
                state,
                unit_name,
                other_name,
                own.weapon_index,
                field_grid,
                is_counter=False,
            ).score

            if attack_type == 3:
                score = own_score - counter_score / 10.0
            elif attack_type == 2:
                score = own_score - counter_score * 0.5
            elif attack_type == 1:
                score = own_score / 3.0 - counter_score
            else:
                score = own_score

            if best_score is None or score > best_score:
                best_score = score
                best_weapon = own.weapon_index
                best_opponent = other_name
                best_counter_weapon = counter.weapon_index
                best_own_score = own_score
                best_counter_score = counter_score
    finally:
        unit.cell_position = original_position

    expectation = NativeBattleExpectation(
        score=0.0 if best_score is None else best_score,
        opaque_tail=bytes(20),
    )
    return NativeBattleExpectationOfUnitReport(
        unit_name=unit_name,
        queried_position=position,
        moved=moved,
        expectation=expectation,
        selected_weapon_index=best_weapon,
        opponent_unit_name=best_opponent,
        opponent_weapon_index=best_counter_weapon,
        own_attack_score=best_own_score,
        counter_attack_score=best_counter_score,
    )


@dataclass(frozen=True)
class NativeMapBattleExpectationReport:
    """Headless result for Map.battleExpectation: (ARMv7 IMP 0x9939)."""

    unit_name: str
    origin: Position
    mobility: int
    movement_type: int
    mobility_map: MobilityMap
    mobility_occupancy: bytes
    unit_placed: bytes
    queue_positions: tuple[Position, ...]
    evaluated_positions: tuple[Position, ...]
    selected_position: Position | None
    selected_unit_report: NativeBattleExpectationOfUnitReport | None
    expectation: NativeBattleExpectation


def _native_map_expectation_queue(
    mobility_map: MobilityMap,
    unit_placed: bytes,
) -> tuple[Position, ...]:
    """Mirror the second PointQueue pass in Map.battleExpectation:.

    Unlike buildMobilityMap's sorted addPoint:priority: pass, the outer
    scorer calls PointQueue.addPoint:, which appends at the tail. It seeds the
    origin, removes from the head, and considers right/down/left/up neighbours.
    A reachable unoccupied neighbour is marked visited by clearing its
    cellMobility word when it is enqueued. The seed itself is not cleared by
    the initial addPoint: call.
    """
    if len(unit_placed) != mobility_map.width * mobility_map.height:
        raise ValueError("unit_placed dimensions do not match mobility map")

    remaining = list(mobility_map.cell_mobility)
    origin = mobility_map.start
    queue = deque([origin])
    removed: list[Position] = []

    # The ARM loop uses this fixed order for every removed point:
    # addPoint:(x+1,y), addPoint:(x,y+1), addPoint:(x-1,y), addPoint:(x,y-1).
    directions = ((1, 0), (0, 1), (-1, 0), (0, -1))
    while queue:
        current = queue.popleft()
        removed.append(current)
        for dx, dy in directions:
            x = current.x + dx
            y = current.y + dy
            if not (0 <= x < mobility_map.width and 0 <= y < mobility_map.height):
                continue
            index = y * mobility_map.width + x
            if remaining[index] <= 0 or unit_placed[index] != 0:
                continue
            queue.append(Position(x, y))
            remaining[index] = 0
    return tuple(removed)


def evaluate_native_map_battle_expectation(
    state: RuntimeState,
    unit_name: str,
    field_grid: FieldTypeGrid,
    *,
    terrain_costs: Mapping[int, Sequence[int]] | None = None,
) -> NativeMapBattleExpectationReport:
    """Mirror Map.battleExpectation: (ARMv7 IMP 0x9939).

    The shortest-path preparation first creates the mobility map with the
    native sorted-priority PointQueue. The outer expectation then rebuilds
    unitPlaced from Map.unitList while excluding the active Unit, resets that
    queue and performs a separate FIFO traversal using PointQueue.addPoint:.

    During the mobility preparation, occupied cells from Map.unitList cost
    the native fixed 0x24 movement points. During the outer candidate sweep,
    occupied cells are not enqueued at all. The active Unit is excluded from
    the outer bitmap, so its original position is evaluated first with moved=NO.

    Map.unitList and GameStage.liveUnits remain separate: Map.unitList supplies
    both occupancy passes; the inner per-unit scorer enumerates liveUnits.
    """
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if not isinstance(field_grid, FieldTypeGrid):
        raise ValueError("field_grid must be a FieldTypeGrid")
    if not isinstance(unit_name, str) or not unit_name:
        raise ValueError("unit_name must be a non-empty string")
    if field_grid.width <= 0 or field_grid.height <= 0:
        raise ValueError("field grid dimensions must be positive")
    if len(field_grid.field_types) != field_grid.width * field_grid.height:
        raise ValueError("field grid dimensions do not match its field-type array")

    active = state.units.get(unit_name)
    if active is None:
        raise ValueError(f"active Unit {unit_name!r} is not loaded")
    origin = active.cell_position
    if origin is None:
        raise ValueError(f"active Unit {unit_name!r} cellPosition is unresolved")

    mobility, movement_type = calculate_unit_movement_stats(state, unit_name)

    map_unit_positions: list[Position] = []
    candidate_positions: list[Position] = []
    for mapped_name in tuple(state.stage.map_units):
        mapped_unit = state.units.get(mapped_name)
        if mapped_unit is None:
            raise ValueError(
                f"Map.unitList references unloaded Unit {mapped_name!r}"
            )
        if mapped_unit.cell_position is None:
            raise ValueError(
                f"Map.unitList Unit {mapped_name!r} cellPosition is unresolved"
            )
        map_unit_positions.append(mapped_unit.cell_position)
        if mapped_name != unit_name:
            candidate_positions.append(mapped_unit.cell_position)

    # Map.getShortestPathFromUnit: runs before the outer method rebuilds
    # unitPlaced. The map's pre-existing occupancy includes every Map.unitList
    # Unit, including the active Unit, for visitCell's 36-point occupied cost.
    mobility_occupancy = build_unit_placement_grid(
        field_grid.width,
        field_grid.height,
        map_unit_positions,
    )
    movement_map = build_mobility_map(
        field_grid.field_types,
        field_grid.width,
        field_grid.height,
        origin,
        mobility,
        movement_type,
        terrain_costs=terrain_costs,
        unit_placed=mobility_occupancy,
    )

    # The outer selector clears/rebuilds unitPlaced from Map.unitList but skips
    # the active object (seen in the pointer identity comparison at 0x99ca).
    unit_placed = build_unit_placement_grid(
        field_grid.width,
        field_grid.height,
        candidate_positions,
    )
    queue_positions = _native_map_expectation_queue(movement_map, unit_placed)

    evaluated: list[Position] = []
    best_report: NativeBattleExpectationOfUnitReport | None = None
    best_position: Position | None = None

    for candidate in queue_positions:
        index = movement_map.index(candidate)
        # The seed is the active Unit's original cell and is deliberately
        # unmarked in unitPlaced; all subsequent cells were enqueued only
        # after the native positive-cellMobility / unoccupied checks.
        if unit_placed[index] != 0:
            continue
        moved = candidate.x != origin.x or candidate.y != origin.y
        candidate_report = evaluate_native_battle_expectation_of_unit(
            state,
            unit_name,
            candidate,
            moved,
            field_grid,
        )
        evaluated.append(candidate)

        if candidate_report.opponent_unit_name is None:
            continue
        if (
            best_report is None
            or candidate_report.expectation.score
            > best_report.expectation.score
        ):
            best_report = candidate_report
            best_position = candidate

    expectation = (
        best_report.expectation
        if best_report is not None
        else NativeBattleExpectation(0.0, bytes(20))
    )
    return NativeMapBattleExpectationReport(
        unit_name=unit_name,
        origin=origin,
        mobility=mobility,
        movement_type=movement_type,
        mobility_map=movement_map,
        mobility_occupancy=mobility_occupancy,
        unit_placed=unit_placed,
        queue_positions=queue_positions,
        evaluated_positions=tuple(evaluated),
        selected_position=best_position,
        selected_unit_report=best_report,
        expectation=expectation,
    )
