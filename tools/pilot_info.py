"""Native Pilot identity, ability, and PP progression tables."""
from __future__ import annotations

import base64
import struct
import zlib
from dataclasses import dataclass

try:
    from tools.runtime_state import PilotAbility, PilotState
except ModuleNotFoundError:  # pragma: no cover - direct script execution
    from runtime_state import PilotAbility, PilotState


@dataclass(frozen=True)
class PilotInfo:
    pilot_id: int
    name: str
    common_name: str | None
    ability: PilotAbility


_NAMES = (
    ("Tiana", "Anesis"), ("Luke", "Braferd"), ("Harvein", "Darlington"),
    ("Sarah", "Pye"), ("Wenceslas", "Diefendorf"), ("Ellion", "Houghstrom"),
    ("Felder", "Agros"), ("Duran", "Yager"), ("Millia", "Aldenhart"),
    ("Ascard", None), ("Tys", None), ("Evelin", "Ethelstan"),
    ("Elvin", "Fergus"), ("Esteban", "Sol"), ("Robin", "Randal"),
    ("Clause", "Owen"), ("Frederick", "Braferd"), ("Arvel", "Hurst"),
    ("Karl", "Wiberich"), ("Wilbert", "Wibert"), ("Halbert", "Herbert"),
    ("Phyllis", "Baldwin"), ("Libria", "Vesper"), ("Rinia", "Vesper"),
    ("Officer A", None), ("Officer B", None), ("Officer C", None),
    ("Swordsman", None), ("Defender", None), ("Sniper", None),
    ("Cavalry", None), ("Infantry", None), ("Scout", None),
    ("Mad Elemental", None),
)
# PilotAbility: offensePower, defensePower, accuracy, dexterity, agility,
# wavePower, initialWillPower, minCritical, pilotExp (nine signed shorts).
_ABILITY = (
    (115,99,117,120,111,125,113,5,500), (120,106,108,110,103,118,115,3,500),
    (114,120,116,86,99,106,103,1,450), (90,89,114,125,120,112,96,4,450),
    (117,113,107,108,110,121,116,10,550), (123,109,109,99,109,117,105,6,500),
    (116,112,106,101,114,108,107,4,500), (121,125,98,93,92,107,114,1,500),
    (98,92,120,126,123,119,106,3,500), (155,147,152,161,164,171,150,12,600),
    (80,83,104,118,128,113,95,0,300), (84,86,103,109,106,97,99,11,400),
    (110,107,102,103,95,104,101,2,400), (103,96,113,97,116,111,94,4,400),
    (96,102,119,105,96,122,86,7,400), (111,110,111,107,108,102,108,4,450),
    (106,111,112,112,107,110,102,3,450), (102,103,96,91,93,98,98,4,400),
    (107,94,115,83,97,103,93,9,400), (105,101,99,98,94,93,109,2,400),
    (112,108,105,102,102,114,90,5,400), (93,98,101,106,113,109,97,1,400),
    (87,114,90,104,90,115,110,1,400), (104,93,118,87,112,105,111,4,400),
    (113,116,92,111,101,92,92,3,350), (99,97,91,95,98,99,112,2,350),
    (94,115,95,90,115,89,104,4,350), (97,95,89,92,91,116,88,5,300),
    (92,105,81,79,85,94,91,1,300), (89,90,110,84,88,96,87,4,300),
    (91,85,94,94,105,101,89,8,300), (86,91,82,80,87,85,85,1,300),
    (88,87,83,88,104,95,84,2,300), (100,100,100,100,100,100,100,10,350),
)
# 34 pilot IDs x 15 PP abilities x 5 signed 32-bit unlock levels.
_PP_B64 = (
    "eNrNWolSGkEQ7XghIqICIgriAUHifRHjnRhNorkq0SQaYww/n99IT6W3aqrpZdudRaF8pTW7O8z0vH7zetZBAJhF7CEuEH+7AfAH"
    "RhBlxCHiD2IA8RTxnu7xQwavVxG7iDPEFSKF2EZ8s541n37EC6stJ/SdxLYS4jnirsV3D+O1dcRtwPgWhev7Ac94GMf7aohziolp"
    "S+PvVcS11YeZnhlPBfGaYjCIWGJz8GL62Wobw7+PFePponXTjJtjCJ87CvnskvDclNA2ShwIWg8Tl2csfjH8O0txfUvteQX3/GA+"
    "OeJQmOc1WFf2LcUqRdx9Z11LwH++mVz6RO01ZQxMDm4G5IvH06KivyRx7QTRoPu3hedixPEL65rh91aEcR8mLbmBZo04tOZstKWA"
    "qFvc2hPGEacYX1nXFqyY2xzydLLV+IqsL1cMOPRlcmuO9MRbN6PrK4hfVr99xLUDtnYcCdK039Y9VabhfkgL9yyTRrQrJw3mQdYD"
    "KVZmbt+ZDpVYXmphcnpZwQXzWWD35JXfl3XQtJxD3D1t/xrQh+HamsU9L9/4Pjjvsx6HoNP2dvInCr3aZ3nVQ/uRyZsP9xx/kmJ/"
    "Yj136qNrGm03uT9Jue9pah3kvWJdwedx4XpVOcdJgVNdpGGXLH4Z4tEPxi8+5jVojovEoYoyVrxtg2mpp9kLEfJS4vgt6fAdedEG"
    "uLUNU6zstl7ixkurzXziFP+DFv2VQo7FzG1WuE9aY8lzNZRx76P8OFb4JCmnT5XaZLg6HbBHrjH/63mQC8W+ANZaRMG1OK3dF6u/"
    "CjRrQpbqILutIOhDnmqgRojxmdyfeQR91+au5x3tuaUFzfHT8R327BCt412IOUu14JhVP0WBfAfttVnKq20rTyq0JxyQf/f0Kkm1"
    "wK7lgTfbPJdV0HlRv/qtxvLfxP4V40aMYvAxIL88H2afv6RA72ProPOTZdDt8dcQ7pzBT4unyQc3rNpvnPmVBI3vEoLrlF2Ibp+e"
    "hPB1igv8zhkMD35CsK7VGKdmSK+4vvDaKM32jlbavtUhejIijMN4nwniwg20noepVaYoT87BP6brIeebcOCk1ntrzxK19daIUjeS"
    "Qo1o/LPJhzfsjEITv0HhnkLEftxvfbX125JQE4fNhTTTdc9HaM5k5h4g/8rg5jd4PsUo17ZD9DumPPceUnI35ZCXxZBzaKX3daEO"
    "XVR4b5NrGyDvAfWIxlgSvqOs7L8QMU97yQ8G5VwXvQdbZe9oJL6Ezd+Sw9wyIPtMjW+f8/EHEq84x3OCF/B0jWsT99lFxRl6K8/f"
    "KfXHtI+/32Ee09Mquy7OKHWj4BAryf+tgH5PkbRTq2ua++YC3jVo3hleQbMW23th/R5eZRmC/fiUg4ebdeDukOCRJPRTDgb5+zyd"
    "m4ZZX8lfpWmvaGe+VR1qK21/3XTeadfZaYc9MC7seZ2EQfIHZxDsc3YU85hQvrNxfR9aZe8/Oun8qofOHuoB78emleeEEmIgx0Wz"
    "RqMOMSjeo5bkOZNwmG/R4X8/nkC0tUsxYg5l6P2K5E9PH1g7ij6e8Ej5PyfzEXoVv7OHcYiuLQPyPLTrphnfY+EfNHxiWQ=="
)


def _decode_pp_thresholds() -> tuple[tuple[tuple[int, ...], ...], ...]:
    raw = zlib.decompress(base64.b64decode("".join(_PP_B64)))
    values = struct.unpack("<" + "i" * (34 * 15 * 5), raw)
    return tuple(
        tuple(
            tuple(values[(pilot_id * 15 + ability_id) * 5 : (pilot_id * 15 + ability_id + 1) * 5])
            for ability_id in range(15)
        )
        for pilot_id in range(34)
    )


PILOT_PP_THRESHOLDS = _decode_pp_thresholds()
PILOT_INFOS = tuple(
    PilotInfo(
        pilot_id=index,
        name=name,
        common_name=common_name,
        ability=PilotAbility(
            offense_power=ability[0], defense_power=ability[1],
            accuracy=ability[2], dexterity=ability[3], agility=ability[4],
            wave_power=ability[5], initial_will_power=ability[6],
            min_critical=ability[7], pilot_exp=ability[8],
        ),
    )
    for index, ((name, common_name), ability) in enumerate(zip(_NAMES, _ABILITY))
)
PILOT_INFO_BY_NAME = {info.name: info for info in PILOT_INFOS}


def find_pilot_info(name: str) -> PilotInfo | None:
    """Return exact Pilot.initWithName: entry; commonName is display-only."""
    return PILOT_INFO_BY_NAME.get(name)


def pilot_pp_level(pilot_id: int, ability_index: int, level: int) -> int:
    """Mirror _pilotPPLevel: count this pilot/ability's reached thresholds."""
    if isinstance(pilot_id, bool) or not isinstance(pilot_id, int) or not 0 <= pilot_id < 34:
        raise ValueError("pilot_id must be in the native 0..33 range")
    if isinstance(ability_index, bool) or not isinstance(ability_index, int) or not 0 <= ability_index < 15:
        raise ValueError("ability_index must be in the native 0..14 range")
    if isinstance(level, bool) or not isinstance(level, int):
        raise ValueError("pilot level must be an integer")
    return sum(value <= level for value in PILOT_PP_THRESHOLDS[pilot_id][ability_index])


def resolve_pilot_info(pilot: PilotState) -> PilotInfo:
    """Initialize a known PilotState from Pilot.initWithName:/initializeWithPilotId:."""
    info = find_pilot_info(pilot.template_name or pilot.name)
    if info is None:
        raise ValueError(f"pilot {pilot.name!r} has no exact native Pilot name")
    # Pilot.initializeWithPilotId: explicitly writes byte 0 to the
    # playerControlled ivar (+48) before GameStage.pilotJoin: may set it YES.
    # Preserve a later explicit True/False assignment from the game script.
    if pilot.player_controlled is None:
        pilot.player_controlled = False
    if pilot.pilot_id is not None:
        if pilot.pilot_id != info.pilot_id:
            raise ValueError(f"pilot {pilot.name!r} template and pilotId disagree")
        # Pilot.initializeWithPilotId: initializes a new native Pilot as
        # faction 1 (enemy); GameStage.pilotJoin: later changes it to faction 0.
        if pilot.faction is None:
            pilot.faction = 1
        pilot.is_placeholder = False
        return info
    pilot.is_placeholder = False
    pilot.pilot_id = info.pilot_id
    if pilot.faction is None:
        pilot.faction = 1
    for field_name, value in vars(info.ability).items():
        if getattr(pilot.ability, field_name) is None:
            setattr(pilot.ability, field_name, value)
    pilot.is_doom_pilot = info.pilot_id == 9
    pilot.is_mad_elemental = info.pilot_id == 33
    if pilot.outburst is None:
        pilot.outburst = False
    if pilot.level is None:
        pilot.level = 0
    if pilot.experience is None:
        pilot.experience = 0
    if pilot.will_power is None:
        pilot.will_power = info.ability.initial_will_power
    if pilot.pp_levels is None or pilot.pp_levels == (0,) * 15:
        pilot.pp_levels = tuple(
            pilot_pp_level(info.pilot_id, index, pilot.level) for index in range(15)
        )
    if pilot.pp_flags is None:
        pilot.pp_flags = (0,) * 15
    if pilot.temp_pp_flags is None:
        pilot.temp_pp_flags = (0,) * 15
    if pilot.all_pp_used is None:
        pilot.all_pp_used = False
    return info


def set_pilot_level(pilot: PilotState, level: int, *, clear_experience: bool) -> None:
    """Mirror Pilot.setLevel:clearExp:, including the level cap and PP recalculation."""
    if isinstance(level, bool) or not isinstance(level, int):
        raise ValueError("pilot level must be an integer")
    if pilot.pilot_id is None:
        resolve_pilot_info(pilot)
    assert pilot.pilot_id is not None
    pilot.level = min(level, 99)
    if clear_experience:
        pilot.experience = 0
    pilot.pp_levels = tuple(
        pilot_pp_level(pilot.pilot_id, index, pilot.level) for index in range(15)
    )

# Pilot.battlePPUsed passes this exact native index vector to
# clearPPFlags:count: (ARMv7 0xbc7c). The values are not a contiguous range.
PILOT_BATTLE_PP_USED_INDICES = (0, 1, 2, 3, 4, 6, 9, 12, 14)
# Pilot.turnPPUsed clears these three temporary action PP slots (ARMv7 0xbc98).
PILOT_TURN_PP_USED_INDICES = (5, 8, 13)
# Pilot.movePPUsed clears the movement-only temporary action PP slot (ARMv7 0xbc44).
PILOT_MOVE_PP_USED_INDICES = (10,)
# Pilot.repairPPUsed clears the one-element native PP slot vector (index 6).
PILOT_REPAIR_PP_USED_INDICES = (6,)


def clear_pilot_pp_flags(
    pilot: PilotState,
    indices: tuple[int, ...],
) -> tuple[int, ...]:
    """Mirror Pilot.clearPPFlags:count: for validated PP slots 0..14.

    The native method receives a pointer to a vector of integer PP indices and
    a count; it clears ppFlag[index] for each value. It does not alter
    ppLevel[index]. The observed native call sites pass only in-range indices.
    """
    if not isinstance(pilot, PilotState):
        raise ValueError("pilot must be a PilotState")
    if not isinstance(indices, tuple):
        raise ValueError("PP flag indices must be a tuple")
    flags = pilot.pp_flags
    if flags is None or len(flags) != 15:
        raise ValueError(
            f"Pilot {pilot.name!r} needs a decoded 15-entry PP flag array"
        )
    for index, value in enumerate(flags):
        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or not 0 <= value <= 255
        ):
            raise ValueError(f"Pilot {pilot.name!r} pp_flags[{index}] is not an unsigned byte")
    for slot in indices:
        if (
            isinstance(slot, bool)
            or not isinstance(slot, int)
            or not 0 <= slot < 15
        ):
            raise ValueError("native PP flag indices must be integers in 0..14")

    updated = list(flags)
    for slot in indices:
        updated[slot] = 0
    pilot.pp_flags = tuple(updated)
    return indices


def pilot_move_pp_used(pilot: PilotState) -> tuple[int, ...]:
    """Mirror Pilot.movePPUsed (ARMv7 0xbc44).

    Native call: clearPPFlags:count: with the one-element data vector at
    0x905ac, whose only slot is PP index 10. PP levels remain unchanged.
    """
    return clear_pilot_pp_flags(pilot, PILOT_MOVE_PP_USED_INDICES)

def pilot_repair_pp_used(pilot: PilotState) -> tuple[int, ...]:
    """Mirror Pilot.repairPPUsed (ARMv7 0xbc61).

    The native one-element index vector at 0x905a8 contains PP slot 6.
    Only ppFlag[6] is cleared; ppLevel[6] is unchanged.
    """
    return clear_pilot_pp_flags(pilot, PILOT_REPAIR_PP_USED_INDICES)



def pilot_turn_pp_used(pilot: PilotState) -> tuple[int, ...]:
    """Mirror Pilot.turnPPUsed (ARMv7 0xbc98).

    Native call: clearPPFlags(PILOT_TURN_PP_USED_INDICES, 3), clearing PP
    flags 5, 8 and 13 without changing the corresponding PP levels.
    """
    return clear_pilot_pp_flags(pilot, PILOT_TURN_PP_USED_INDICES)


def pilot_battle_pp_used(pilot: PilotState) -> tuple[int, ...]:
    """Mirror Pilot.battlePPUsed (ARMv7 0xbc7c).

    Native call: clearPPFlags(PILOT_BATTLE_PP_USED_INDICES, 9), which clears
    [0, 1, 2, 3, 4, 6, 9, 12, 14] and leaves all other PP flags and every
    ppLevel byte unchanged.
    """
    return clear_pilot_pp_flags(pilot, PILOT_BATTLE_PP_USED_INDICES)

# +[Pilot abilityCost:] reads the cost word at record +0x08 from the
# 15-entry native ability-cost table (ARMv7 0xb730; base table 0x8d9cc).
PILOT_ABILITY_COSTS = (1, 1, 2, 2, 2, 5, 3, 4, 3, 2, 2, 5, 4, 9, 5)


def pilot_ability_cost(ability_index: int) -> int:
    """Mirror +[Pilot abilityCost:] for native PP ability indices 0..14."""
    if (
        isinstance(ability_index, bool)
        or not isinstance(ability_index, int)
        or not 0 <= ability_index < 15
    ):
        raise ValueError("ability index must be an integer in the native 0..14 range")
    return PILOT_ABILITY_COSTS[ability_index]


@dataclass(frozen=True)
class TempActPPConsumption:
    pilot_name: str
    consumed_indices: tuple[int, ...]
    will_power_change_before: int
    will_power_change_after: int
    total_cost: int



def _validate_temp_act_pp_state(pilot: PilotState) -> None:
    """Validate all inputs used by clearPPFlags:/consumeTempActPPsCost."""
    if not isinstance(pilot, PilotState):
        raise ValueError("pilot must be a PilotState")
    flags = pilot.pp_flags
    levels = pilot.pp_levels
    if flags is None or len(flags) != 15:
        raise ValueError(
            f"Pilot {pilot.name!r} needs a decoded 15-entry PP flag array"
        )
    if levels is None or len(levels) != 15:
        raise ValueError(
            f"Pilot {pilot.name!r} needs a decoded 15-entry PP level array"
        )
    for index, value in enumerate(flags):
        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or not 0 <= value <= 255
        ):
            raise ValueError(f"Pilot {pilot.name!r} pp_flags[{index}] is not an unsigned byte")
    for index, value in enumerate(levels):
        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or not -128 <= value <= 127
        ):
            raise ValueError(f"Pilot {pilot.name!r} pp_levels[{index}] is not a signed byte")
    before = pilot.will_power_change
    if (
        isinstance(before, bool)
        or not isinstance(before, int)
        or not -(1 << 31) <= before <= (1 << 31) - 1
    ):
        raise ValueError(f"Pilot {pilot.name!r} willPowerChange is not signed 32-bit")


def pilot_consume_temp_act_pps_cost(pilot: PilotState) -> TempActPPConsumption:

    """Mirror Pilot.consumeTempActPPsCost (ARMv7 0xbd10).

    For each of the 15 PP slots, native code checks ppFlag[index]. If the flag
    is nonzero and the signed ppLevel[index] byte is exactly zero, it subtracts
    +[Pilot abilityCost:](index) from willPowerChange and writes that zero
    ppLevel byte back into ppFlag[index]. Slots with an active/nonzero PP level
    are left untouched. PP levels themselves are never modified.
    """
    if not isinstance(pilot, PilotState):
        raise ValueError("pilot must be a PilotState")
    flags = pilot.pp_flags
    levels = pilot.pp_levels
    if flags is None or len(flags) != 15:
        raise ValueError(
            f"Pilot {pilot.name!r} needs a decoded 15-entry PP flag array"
        )
    if levels is None or len(levels) != 15:
        raise ValueError(
            f"Pilot {pilot.name!r} needs a decoded 15-entry PP level array"
        )
    for index, value in enumerate(flags):
        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or not 0 <= value <= 255
        ):
            raise ValueError(f"Pilot {pilot.name!r} pp_flags[{index}] is not an unsigned byte")
    for index, value in enumerate(levels):
        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or not -128 <= value <= 127
        ):
            raise ValueError(f"Pilot {pilot.name!r} pp_levels[{index}] is not a signed byte")
    before = pilot.will_power_change
    if (
        isinstance(before, bool)
        or not isinstance(before, int)
        or not -(1 << 31) <= before <= (1 << 31) - 1
    ):
        raise ValueError(f"Pilot {pilot.name!r} willPowerChange is not signed 32-bit")

    updated_flags = list(flags)
    consumed = []
    total_cost = 0
    for index, flag in enumerate(flags):
        if flag != 0 and levels[index] == 0:
            total_cost += pilot_ability_cost(index)
            updated_flags[index] = levels[index]
            consumed.append(index)

    after_unsigned = (before - total_cost) & 0xFFFFFFFF
    after = after_unsigned - 0x100000000 if after_unsigned & 0x80000000 else after_unsigned

    # Native mutations occur only after the state shape and all inputs validate.
    pilot.pp_flags = tuple(updated_flags)
    pilot.will_power_change = after
    return TempActPPConsumption(
        pilot_name=pilot.name,
        consumed_indices=tuple(consumed),
        will_power_change_before=before,
        will_power_change_after=after,
        total_cost=total_cost,
    )

@dataclass(frozen=True)
class BattlePilotPPUsage:
    """The PP cleanup tail called by Battle.finishBattle."""

    attacker_pilot_name: str | None
    opponent_pilot_name: str | None
    attacker_battle_indices: tuple[int, ...]
    opponent_battle_indices: tuple[int, ...]
    attacker_temp_consumption: TempActPPConsumption | None
    opponent_temp_consumption: TempActPPConsumption | None


def apply_battle_pilot_pp_usage(
    attacker_pilot: PilotState | None,
    opponent_pilot: PilotState | None,
) -> BattlePilotPPUsage:
    """Mirror the final PP-cleanup call order in Battle.finishBattle (0x27c24..0x27c70).

    Native order:
      1. attackUnit.pilot -> battlePPUsed
      2. opponentUnit.pilot -> battlePPUsed
      3. attackUnit.pilot -> consumeTempActPPsCost
      4. opponentUnit.pilot -> consumeTempActPPsCost

    Nil Pilot messages are no-ops. Both non-nil Pilot states are validated
    before any mutation. The same Pilot object in both roles is deliberately
    processed twice in native order (the second pass is naturally idempotent).
    This is only the PP-use tail; earlier event/EXP/item/will operations and
    later battle-scene result application are separate.
    """
    for pilot in (attacker_pilot, opponent_pilot):
        if pilot is not None:
            _validate_temp_act_pp_state(pilot)

    attacker_indices = (
        pilot_battle_pp_used(attacker_pilot)
        if attacker_pilot is not None else ()
    )
    opponent_indices = (
        pilot_battle_pp_used(opponent_pilot)
        if opponent_pilot is not None else ()
    )
    attacker_temp = (
        pilot_consume_temp_act_pps_cost(attacker_pilot)
        if attacker_pilot is not None else None
    )
    opponent_temp = (
        pilot_consume_temp_act_pps_cost(opponent_pilot)
        if opponent_pilot is not None else None
    )
    return BattlePilotPPUsage(
        attacker_pilot_name=attacker_pilot.name if attacker_pilot is not None else None,
        opponent_pilot_name=opponent_pilot.name if opponent_pilot is not None else None,
        attacker_battle_indices=attacker_indices,
        opponent_battle_indices=opponent_indices,
        attacker_temp_consumption=attacker_temp,
        opponent_temp_consumption=opponent_temp,
    )



@dataclass(frozen=True)
class PilotWillPowerFlushReport:
    pilot_name: str
    will_power_before: int
    pending_will_change: int
    will_power_after: int
    displayed_change: int
    ignored_special_pilot: bool


def _signed_i32(value: int) -> int:
    value &= 0xFFFFFFFF
    return value - 0x100000000 if value & 0x80000000 else value


def adjust_pilot_will_power(pilot: PilotState, delta: int) -> int:
    """Mirror Pilot.adjustWillPower: (ARMv7 0xcca4).

    Doom Pilot and Mad Elemental ignore Will adjustment. Normal Pilots clamp
    to 20..180; an Outburst Pilot clamps to 150..300. Addition is native int32.
    """
    if not isinstance(pilot, PilotState):
        raise ValueError("pilot must be a PilotState")
    if pilot.pilot_id is None:
        if find_pilot_info(pilot.template_name or pilot.name) is not None:
            resolve_pilot_info(pilot)
    if (
        isinstance(delta, bool)
        or not isinstance(delta, int)
        or not -(1 << 31) <= delta < (1 << 31)
    ):
        raise ValueError("Will adjustment must be a signed 32-bit integer")
    current = pilot.will_power
    if isinstance(current, bool) or not isinstance(current, int):
        raise ValueError(f"Pilot {pilot.name!r} Will power is unknown")
    if not -(1 << 31) <= current < (1 << 31):
        raise ValueError(f"Pilot {pilot.name!r} Will power is outside int32")

    if type(pilot.is_doom_pilot) is not bool or type(pilot.is_mad_elemental) is not bool:
        raise ValueError(f"Pilot {pilot.name!r} special Will immunity state is unknown")
    if pilot.is_doom_pilot or pilot.is_mad_elemental:
        return current

    if pilot.outburst is None:
        # Native Pilot objects are zero-initialized; absent scenario assignment
        # means the Outburst flag is false.
        pilot.outburst = False
    if type(pilot.outburst) is not bool:
        raise ValueError(f"Pilot {pilot.name!r} Outburst state is unknown")

    candidate = _signed_i32(current + delta)
    minimum, maximum = (150, 300) if pilot.outburst else (20, 180)
    return min(max(candidate, minimum), maximum)


def flush_pilot_will_power_change(pilot: PilotState) -> PilotWillPowerFlushReport:
    """Mirror Pilot.flushWillPowerChange (ARMv7 0xba5c).

    Apply pending Will through adjustWillPower:, clear willPowerChange, and
    return the actual post-clamp delta displayed by UnitSprite.
    """
    if not isinstance(pilot, PilotState):
        raise ValueError("pilot must be a PilotState")
    pending = pilot.will_power_change
    if (
        isinstance(pending, bool)
        or not isinstance(pending, int)
        or not -(1 << 31) <= pending < (1 << 31)
    ):
        raise ValueError(
            f"Pilot {pilot.name!r}.willPowerChange must be a signed 32-bit integer"
        )
    before = pilot.will_power
    if isinstance(before, bool) or not isinstance(before, int):
        raise ValueError(f"Pilot {pilot.name!r} Will power is unknown")
    if not -(1 << 31) <= before < (1 << 31):
        raise ValueError(f"Pilot {pilot.name!r} Will power is outside int32")

    after = adjust_pilot_will_power(pilot, pending)
    displayed = _signed_i32(after - before)
    pilot.will_power = after
    pilot.will_power_change = 0
    return PilotWillPowerFlushReport(
        pilot_name=pilot.name,
        will_power_before=before,
        pending_will_change=pending,
        will_power_after=after,
        displayed_change=displayed,
        ignored_special_pilot=pilot.is_doom_pilot or pilot.is_mad_elemental,
    )


@dataclass(frozen=True)
class PilotPPActivationReport:
    """One native Pilot.activatePP: call (ARMv7 IMP 0xbe05 / Thumb 0xbe04)."""

    pilot_name: str
    ability_index: int
    pp_level: int
    will_before: int
    will_after: int
    will_cost: int
    pp_flag_before: int
    pp_flag_after: int
    unit_name: str | None
    hp_before: int | None
    hp_after: int | None
    restore_amount: int
    effect_requested: bool


def _validate_pp_slot_arrays(pilot: PilotState) -> tuple[tuple[int, ...], tuple[int, ...]]:
    if not isinstance(pilot, PilotState):
        raise ValueError("pilot must be a PilotState")
    levels = pilot.pp_levels
    flags = pilot.pp_flags
    if levels is None or len(levels) != 15:
        raise ValueError(f"Pilot {pilot.name!r} needs a decoded 15-entry PP level array")
    if flags is None or len(flags) != 15:
        raise ValueError(f"Pilot {pilot.name!r} needs a decoded 15-entry PP flag array")
    for index, value in enumerate(levels):
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 127:
            raise ValueError(f"Pilot {pilot.name!r} pp_levels[{index}] must be a non-negative signed byte")
    for index, value in enumerate(flags):
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 255:
            raise ValueError(f"Pilot {pilot.name!r} pp_flags[{index}] must be an unsigned byte")
    return tuple(levels), tuple(flags)


def pilot_pp_disabled(state, pilot_name: str, ability_index: int) -> bool:
    """Mirror Pilot.ppDisabled: (ARMv7 IMP 0xbf4d / Thumb 0xbf4c).

    PP7 is disabled exactly when the mounted Unit reports isMaxHP. PP11 is
    never disabled. Other PP slots return their corresponding ppFlag byte.
    """
    from tools.runtime_state import RuntimeState

    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if isinstance(ability_index, bool) or not isinstance(ability_index, int) or not 0 <= ability_index < 15:
        raise ValueError("PP ability index must be an integer in 0..14")
    pilot = state.pilots.get(pilot_name)
    if pilot is None:
        raise ValueError(f"Pilot {pilot_name!r} is not loaded")
    _levels, flags = _validate_pp_slot_arrays(pilot)

    if ability_index == 11:
        return False
    if ability_index == 7:
        # [nil isMaxHP] returns NO, so a Pilot with no linked Unit is not
        # disabled by this special predicate.
        unit_name = pilot.unit_name
        if unit_name is None:
            return False
        unit = state.units.get(unit_name)
        if unit is None:
            raise ValueError(f"Pilot {pilot_name!r} references unloaded Unit {unit_name!r}")
        if unit.current_hp is None:
            raise ValueError(f"Unit {unit_name!r} HP is unknown for PP7 availability")
        from tools.unit_movement_stats import calculate_max_hp
        maximum_hp = calculate_max_hp(state, unit_name)
        return unit.current_hp == maximum_hp
    return flags[ability_index] != 0


def pilot_can_use_pp(state, pilot_name: str, ability_index: int) -> bool:
    """Mirror Pilot.canUsePP: (ARMv7 IMP 0xbf01 / Thumb 0xbf00).

    The native short-circuit order is Will > 49, ppLevel[index] > 0, and
    ppDisabled[index] == NO.
    """
    from tools.runtime_state import RuntimeState

    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if isinstance(ability_index, bool) or not isinstance(ability_index, int) or not 0 <= ability_index < 15:
        raise ValueError("PP ability index must be an integer in 0..14")
    pilot = state.pilots.get(pilot_name)
    if pilot is None:
        raise ValueError(f"Pilot {pilot_name!r} is not loaded")
    levels, _flags = _validate_pp_slot_arrays(pilot)
    if isinstance(pilot.will_power, bool) or not isinstance(pilot.will_power, int):
        raise ValueError(f"Pilot {pilot_name!r} Will power is unknown")
    if pilot.will_power <= 49:
        return False
    if levels[ability_index] <= 0:
        return False
    return not pilot_pp_disabled(state, pilot_name, ability_index)


def _validate_temp_pp_flags(pilot: PilotState) -> tuple[int, ...]:
    flags = pilot.temp_pp_flags
    if flags is None or len(flags) != 15:
        raise ValueError(
            f"Pilot {pilot.name!r} needs a decoded 15-entry temporary PP flag array"
        )
    for index, value in enumerate(flags):
        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or not 0 <= value <= 255
        ):
            raise ValueError(
                f"Pilot {pilot.name!r} temp_pp_flags[{index}] must be an unsigned byte"
            )
    return tuple(flags)


def pilot_temp_act_pp(state, pilot_name: str, ability_index: int) -> bool:
    """Mirror Pilot.tempActPP: (ARMv7 IMP 0xcd11 / Thumb 0xcd10).

    This is the temporary activation used by GameStage.unit:mayUsePP:...
    while it compares a projected Map.battleExpectation:. It is deliberately
    distinct from activate_pilot_pp: no Will is charged and no scene effect is
    requested. Native PP7 and PP11 are special cases and are rejected here.
    For other indices, a successful canUsePP: check sets both ppFlag[index]
    and tempPPFlag[index]. The paired cancel method must restore them.
    """
    from tools.runtime_state import RuntimeState

    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if (
        isinstance(ability_index, bool)
        or not isinstance(ability_index, int)
        or not 0 <= ability_index < 15
    ):
        raise ValueError("temporary PP ability index must be in 0..14")
    pilot = state.pilots.get(pilot_name)
    if pilot is None:
        raise ValueError(f"Pilot {pilot_name!r} is not loaded")
    levels, flags = _validate_pp_slot_arrays(pilot)
    temp_flags = _validate_temp_pp_flags(pilot)

    # Native code explicitly logs and skips these two special PP indices.
    if ability_index in (7, 11):
        state.scene_events.append({
            "type": "pilot_temp_pp_rejected",
            "method": "Pilot.tempActPP:",
            "pilot": pilot_name,
            "ability_index": ability_index,
            "reason": "special PP branch cannot be temporarily activated",
        })
        return False

    if not pilot_can_use_pp(state, pilot_name, ability_index):
        return False

    next_flags = list(flags)
    next_temp_flags = list(temp_flags)
    next_flags[ability_index] = 1
    next_temp_flags[ability_index] = 1
    pilot.pp_flags = tuple(next_flags)
    pilot.temp_pp_flags = tuple(next_temp_flags)
    state.scene_events.append({
        "type": "pilot_temp_pp_activated",
        "method": "Pilot.tempActPP:",
        "pilot": pilot_name,
        "ability_index": ability_index,
        "pp_level": levels[ability_index],
        "will_unchanged": pilot.will_power,
    })
    return True


def pilot_cancel_temp_act_pp(pilot: PilotState, ability_index: int) -> bool:
    """Mirror Pilot.cancelTempActPP: (ARMv7 IMP 0xb7c1 / Thumb 0xb7c0).

    Only a set tempPPFlag[index] causes cancellation. Native code clears the
    corresponding ppFlag and tempPPFlag bytes together; PP levels and Will
    remain unchanged. This restores the state after a temporary expectation
    probe, not after a real activatePP: call.
    """
    if not isinstance(pilot, PilotState):
        raise ValueError("pilot must be a PilotState")
    if (
        isinstance(ability_index, bool)
        or not isinstance(ability_index, int)
        or not 0 <= ability_index < 15
    ):
        raise ValueError("temporary PP ability index must be in 0..14")
    _levels, flags = _validate_pp_slot_arrays(pilot)
    temp_flags = _validate_temp_pp_flags(pilot)
    if temp_flags[ability_index] == 0:
        return False

    next_flags = list(flags)
    next_temp_flags = list(temp_flags)
    next_flags[ability_index] = 0
    next_temp_flags[ability_index] = 0
    pilot.pp_flags = tuple(next_flags)
    pilot.temp_pp_flags = tuple(next_temp_flags)
    return True


def activate_pilot_pp(state, pilot_name: str, ability_index: int) -> PilotPPActivationReport:
    """Mirror Pilot.activatePP: including its three special selector branches.

    PP7 calls Unit.restoreByAbility: with the raw ppLevel[7] value and does not
    set a PP flag. PP11 skips both the Unit effect and PP-flag write. All other
    slots request Unit.setEffect:, set ppFlag[index] = 1, then all slots pay
    +[Pilot abilityCost:] through Pilot.adjustWillPower:.
    """
    from copy import deepcopy
    from tools.attack_result import adjusted_hp
    from tools.runtime_state import RuntimeState
    from tools.unit_movement_stats import calculate_max_hp

    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if isinstance(ability_index, bool) or not isinstance(ability_index, int) or not 0 <= ability_index < 15:
        raise ValueError("Pilot.activatePP: ability index must be an integer in 0..14")
    pilot = state.pilots.get(pilot_name)
    if pilot is None:
        raise ValueError(f"Pilot {pilot_name!r} is not loaded")
    levels, flags = _validate_pp_slot_arrays(pilot)
    if isinstance(pilot.will_power, bool) or not isinstance(pilot.will_power, int):
        raise ValueError(f"Pilot {pilot_name!r} Will power is unknown")

    unit_name = pilot.unit_name
    unit = state.units.get(unit_name) if unit_name is not None else None
    if unit_name is not None and unit is None:
        raise ValueError(f"Pilot {pilot_name!r} references unloaded Unit {unit_name!r}")

    hp_before = None
    hp_after = None
    restore_amount = 0
    effect_requested = False
    next_flags = list(flags)

    if ability_index == 7:
        if unit is not None:
            if unit.current_hp is None:
                raise ValueError(f"Unit {unit.name!r} HP is unknown for Pilot.restoreByAbility:")
            maximum_hp = calculate_max_hp(state, unit.name)
            restore_amount = ((levels[7] + 1) * maximum_hp) // 10
            hp_before = unit.current_hp
            hp_after = adjusted_hp(state, unit.name, restore_amount)
    elif ability_index == 11:
        # This native branch pays PP cost without setting a transient flag or
        # forwarding Unit.setEffect:.
        pass
    else:
        next_flags[ability_index] = 1
        effect_requested = unit is not None and unit.map_name is not None

    # Preflight the Will adjustment on a copy: no HP / PP flag / event is
    # committed if a special Pilot's Will state is unresolved.
    pilot_copy = deepcopy(pilot)
    will_after = adjust_pilot_will_power(
        pilot_copy, -pilot_ability_cost(ability_index)
    )
    will_before = pilot.will_power
    will_cost = pilot_ability_cost(ability_index)

    # Native Unit.restoreByAbility: delegates to Unit.repair: -> adjustHP:.
    if unit is not None and ability_index == 7 and hp_after is not None:
        unit.current_hp = hp_after
        # Unit.repair: requests these presentation effects only when the
        # Unit belongs to Map.unitList and its HP increased.
        if unit.name in state.stage.map_units and hp_after > hp_before:
            state.scene_events.append({
                "type": "unit_pp_repair_effect_requested",
                "method": "Map.addEffect:wait:",
                "unit": unit.name,
                "effect": 11,
                "wait": True,
                "rendered": False,
            })
            state.scene_events.append({
                "type": "map_unit_hp_animation_requested",
                "method": "animateHPChangeForUnit:from:to:",
                "unit": unit.name,
                "hp_before": hp_before,
                "hp_after": hp_after,
                "rendered": False,
            })
    if unit is not None and ability_index not in (7, 11) and effect_requested:
        state.scene_events.append({
            "type": "unit_pp_effect_requested",
            "method": "Map.addEffect:wait:",
            "unit": unit.name,
            "effect": ability_index,
            "wait": True,
            "rendered": False,
        })

    if ability_index not in (7, 11):
        pilot.pp_flags = tuple(next_flags)
    # adjustWillPower: writes the clamped value; it does not accumulate a
    # pending willPowerChange delta.
    pilot.will_power = will_after
    state.scene_events.append({
        "type": "pilot_pp_activated",
        "method": "Pilot.activatePP:",
        "pilot": pilot_name,
        "ability_index": ability_index,
        "pp_level": levels[ability_index],
        "will_before": will_before,
        "will_after": will_after,
        "will_cost": will_cost,
        "pp_flag_before": flags[ability_index],
        "pp_flag_after": pilot.pp_flags[ability_index],
        "restore_amount": restore_amount,
        "hp_before": hp_before,
        "hp_after": hp_after,
    })
    return PilotPPActivationReport(
        pilot_name=pilot_name,
        ability_index=ability_index,
        pp_level=levels[ability_index],
        will_before=will_before,
        will_after=will_after,
        will_cost=will_cost,
        pp_flag_before=flags[ability_index],
        pp_flag_after=pilot.pp_flags[ability_index],
        unit_name=unit_name,
        hp_before=hp_before,
        hp_after=hp_after,
        restore_amount=restore_amount,
        effect_requested=effect_requested,
    )
