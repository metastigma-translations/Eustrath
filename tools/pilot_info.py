"""Native Pilot identity, ability, and PP progression tables."""
from __future__ import annotations

import base64
import struct
import zlib
from dataclasses import dataclass

from tools.runtime_state import PilotAbility, PilotState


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
    "eNrNWolSGkEQ7XghIqICIgriAUHifRHjnRhNorkq0SQaYww/n99IT6W3aqrpZdudRaF8pTW7O8z0vH7zetZBAJhF7CEuEH+7AfAHRhBlxCHiD2IA8RTxnu7xQwavVxG7iDPEFSKF2EZ8s541n37EC6stJ/SdxLYS4jnirsV3D+O1dcRtwPgWhev7Ac94GMf7aohziolpS+PvVcS11YeZnhlPBfGaYjCIWGJz8GL62Wobw7+PFePponXTjJtjCJ87CvnskvDclNA2ShwIWg8Tl2csfjH8O0txfUvteQX3/GA+OeJQmOc1WFf2LcUqRdx9Z11LwH++mVz6RO01ZQxMDm4G5IvH06KivyRx7QTRoPu3hedixPEL65rh91aEcR8mLbmBZo04tOZstKWAqFvc2hPGEacYX1nXFqyY2xzydLLV+IqsL1cMOPRlcmuO9MRbN6PrK4hfVr99xLUDtnYcCdK039Y9VabhfkgL9yyTRrQrJw3mQdYD"
    "+zydm4ZZX8lfpWmvaGe+VR1qK21/3XTeadfZaYc9MC7seZ2EQfIHZxDsc3YU85hQvrNxfR9aZe8/Oun8qofOHuoB78emleeEEmIgx0WzRqMOMSjeo5bkOZNwmG/R4X8/nkC0tUsxYg5l6P2K5E9PH1g7ij6e8Ej5PyfzEXoVv7OHcYiuLQPyPLTrphnfY+EfNHxiWQ=="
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
    if pilot.pilot_id is not None:
        if pilot.pilot_id != info.pilot_id:
            raise ValueError(f"pilot {pilot.name!r} template and pilotId disagree")
        return info
    pilot.pilot_id = info.pilot_id
    pilot.ability = PilotAbility(**vars(info.ability))
    pilot.is_doom_pilot = info.pilot_id == 9
    pilot.is_mad_elemental = info.pilot_id == 33
    if pilot.level is None:
        pilot.level = 0
    if pilot.experience is None:
        pilot.experience = 0
    if pilot.will_power is None:
        pilot.will_power = info.ability.initial_will_power
    pilot.pp_levels = tuple(pilot_pp_level(info.pilot_id, index, pilot.level) for index in range(15))
    pilot.pp_flags = (0,) * 15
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
