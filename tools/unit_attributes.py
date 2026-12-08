"""Verified Unit.setAttribute:value:withInterpreter: operations.

This module applies only attributes whose native setter path and enum values
have been traced in the original ARMv7 binary. Unknown attributes stay in the
raw script dictionary and are reported as unsupported by the caller.
"""
from __future__ import annotations

try:
    from tools.runtime_state import (
        PilotState, Position, Region, RuntimeState, UnitState, UnitTarget,
    )
    from tools.unit_movement_stats import (
        calculate_max_energy, calculate_max_hp, calculate_movement_type,
        resolve_unit_info,
    )
    from tools.pilot_info import resolve_pilot_info, set_pilot_level
except ModuleNotFoundError:  # pragma: no cover - direct script execution
    from runtime_state import (
        PilotState, Position, Region, RuntimeState, UnitState, UnitTarget,
    )
    from unit_movement_stats import (
        calculate_max_energy, calculate_max_hp, calculate_movement_type,
        resolve_unit_info,
    )
    from pilot_info import resolve_pilot_info, set_pilot_level


def _integer(raw_value: str, attribute: str) -> int:
    token = raw_value.strip().split(maxsplit=1)[0] if raw_value.strip() else ""
    try:
        return int(token, 10)
    except ValueError as exc:
        raise ValueError(f"{attribute} expects an integer, got {raw_value!r}") from exc


def _ensure_info(unit: UnitState) -> None:
    if unit.base_stats.max_hp is None or unit.base_stats.max_energy is None:
        resolve_unit_info(unit)


def _pilot_for_unit(state: RuntimeState, unit: UnitState) -> PilotState | None:
    return state.pilots.get(unit.pilot_name) if unit.pilot_name else None


def _adjust_will(pilot: PilotState, delta: int) -> None:
    # Pilot.adjustWillPower: returns without changing Doom Pilots or Mad
    # Elementals. Other pilots are clamped to 20..180, or 150..300 in outburst.
    if pilot.pilot_id is None:
        resolve_pilot_info(pilot)
    if pilot.is_doom_pilot is True or pilot.is_mad_elemental is True:
        return
    low, high = (150, 300) if pilot.outburst is True else (20, 180)
    current = pilot.will_power
    if current is None:
        current = pilot.ability.initial_will_power
    if current is None:
        raise ValueError(f"pilot {pilot.name!r} has no decoded base willPower")
    pilot.will_power = min(high, max(low, current + delta))


def _apply_move_pattern(
    state: RuntimeState,
    unit: UnitState,
    raw_value: str,
) -> None:
    parts = raw_value.split()
    if not parts:
        raise ValueError("movepattern requires a pattern name")
    name = parts[0].lower()
    simple = {
        "nearenemy": 0,
        "mincostenemy": 1,
        "nomovement": 5,
    }
    if name in simple:
        if len(parts) != 1:
            raise ValueError(f"movepattern {name} takes no arguments")
        unit.move_pattern = simple[name]
        unit.target = UnitTarget()
        unit.stay_until_time = None
        return

    if name == "specificunit":
        # Scenario Unit names can contain spaces (for example, the original
        # Stage01 target "Huben Draknir"). The native attribute consumes the
        # entire remainder after the pattern token as one Unit name; splitting
        # on every whitespace incorrectly treats that valid name as two args.
        target_name_parts = raw_value.strip().split(maxsplit=1)
        if len(target_name_parts) != 2 or not target_name_parts[1].strip():
            raise ValueError("movepattern specificunit expects one unit name")
        target_name = target_name_parts[1].strip()
        if target_name not in state.units:
            raise ValueError(
                f"movepattern specificunit references unloaded unit {target_name!r}"
            )
        unit.move_pattern = 2
        unit.target = UnitTarget(kind="unit", unit_name=target_name)
        return

    if name == "specificpos":
        if len(parts) != 3:
            raise ValueError("movepattern specificpos expects x y")
        try:
            position = Position(int(parts[1]), int(parts[2]))
        except ValueError as exc:
            raise ValueError("movepattern specificpos expects integer x y") from exc
        unit.move_pattern = 3
        unit.target = UnitTarget(kind="position", position=position)
        return

    if name == "specificregion":
        if len(parts) != 5:
            raise ValueError("movepattern specificregion expects x y width height")
        try:
            region = Region(*(int(part) for part in parts[1:]))
        except ValueError as exc:
            raise ValueError(
                "movepattern specificregion expects four integer values"
            ) from exc
        if region.width < 0 or region.height < 0:
            raise ValueError("movepattern specificregion dimensions cannot be negative")
        unit.move_pattern = 4
        unit.target = UnitTarget(kind="region", region=region)
        return

    if name == "stayuntil":
        if len(parts) != 2:
            raise ValueError("movepattern stayuntil expects one time value")
        try:
            until = int(parts[1], 10)
        except ValueError as exc:
            raise ValueError("movepattern stayuntil expects an integer time value") from exc
        unit.move_pattern = 5
        unit.stay_until_time = float(until)
        unit.target = UnitTarget()
        return

    raise ValueError(f"unsupported native movepattern value {name!r}")


def apply_unit_attribute(
    state: RuntimeState,
    unit: UnitState,
    name: str,
    raw_value: str,
) -> bool:
    """Apply one confirmed native Unit attribute; return False if unknown."""
    key = name.lower().strip()

    if key == "maxhp":
        value = _integer(raw_value, key)
        _ensure_info(unit)
        unit.upgrades.max_hp = max(0, (unit.upgrades.max_hp or 0) + value)
        unit.current_hp = calculate_max_hp(state, unit.name)
        return True

    if key == "hp":
        value = _integer(raw_value, key)
        # Native Unit.adjustHP: writes the supplied current-HP value directly;
        # it is not a delta and is not clamped here.
        unit.current_hp = value
        return True

    if key == "maxen":
        value = _integer(raw_value, key)
        _ensure_info(unit)
        unit.upgrades.max_energy = max(0, (unit.upgrades.max_energy or 0) + value)
        unit.current_energy = calculate_max_energy(state, unit.name)
        return True

    if key in {"mobility", "armor", "barrier", "power", "wpower"}:
        value = _integer(raw_value, key)
        if key == "wpower":
            unit.attack_adjust = max(0, (unit.attack_adjust or 0) + value)
        else:
            field_name = key
            setattr(
                unit.upgrades,
                field_name,
                max(0, (getattr(unit.upgrades, field_name) or 0) + value),
            )
        return True

    if key == "actcount":
        unit.action_gauge = float(_integer(raw_value, key))
        return True

    if key in {"will", "abwill", "ablevel"}:
        pilot = _pilot_for_unit(state, unit)
        if pilot is None:
            # The native Unit setter does nothing when no Pilot is mounted.
            return True
        value = _integer(raw_value, key)
        if key == "will":
            _adjust_will(pilot, value)
        elif key == "abwill":
            pilot.will_power = value  # native Pilot.setWillPower: is a direct setter
        else:
            set_pilot_level(pilot, value, clear_experience=True)
        return True

    if key == "attackpreference":
        value = raw_value.strip().lower()
        mapping = {"passive": 0, "restricted": 1, "allout": 2}
        if value not in mapping:
            raise ValueError(f"invalid attackpreference value {raw_value!r}")
        unit.attack_preference = mapping[value]
        return True

    if key == "attacktype":
        value = raw_value.strip().lower()
        mapping = {"meek": 0, "coward": 1, "reasonable": 2, "fearless": 3}
        if value not in mapping:
            raise ValueError(f"invalid attacktype value {raw_value!r}")
        unit.attack_type = mapping[value]
        return True

    if key == "side":
        value = raw_value.strip().lower()
        mapping = {"ally": 0, "enemy": 1}
        if value not in mapping:
            raise ValueError(f"invalid side value {raw_value!r}")
        if unit.pilot_name is None:
            # Unit.setAttribute: sends setFaction: to Unit.pilot; nil messaging
            # is a no-op in the original Objective-C runtime.
            return True
        pilot = state.pilots.get(unit.pilot_name)
        if pilot is None:
            raise ValueError(
                f"unit {unit.name!r} references unloaded pilot {unit.pilot_name!r}"
            )
        pilot.faction = mapping[value]
        return True

    if key == "control":
        value = raw_value.strip().lower()
        mapping = {"ai": False, "user": True}
        if value not in mapping:
            raise ValueError(f"invalid control value {raw_value!r}")
        pilot = _pilot_for_unit(state, unit)
        if pilot is not None:
            pilot.player_controlled = mapping[value]
        return True

    if key == "movepattern":
        _apply_move_pattern(state, unit, raw_value)
        return True

    if key == "bossunit":
        boss_name = raw_value.strip()
        boss = state.units.get(boss_name)
        if not boss_name or boss is None:
            raise ValueError(f"bossunit references unloaded unit {boss_name!r}")
        if boss_name == unit.name:
            raise ValueError(f"unit {unit.name!r} cannot be its own bossUnit")
        unit.boss_unit_name = boss_name
        own_type = calculate_movement_type(state, unit.name)
        boss_type = calculate_movement_type(state, boss_name)
        if boss_type > own_type:
            unit.movement_type_as_boss = boss_type
        return True

    if key == "minhp":
        unit.min_hp = _integer(raw_value, key)
        return True

    if key == "repairmodule":
        unit.repair_module = _integer(raw_value, key)
        return True

    return False
