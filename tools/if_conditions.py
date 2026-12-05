"""Evaluator for the verified native #if expression subset.

Native checks from the supplied ARMv7 binary:
- $unit(name) is GameStage.unitIsLive: (membership in liveUnits)
- $pilot(name) is GameStage.pilotIsAlly: (membership in allyPilots)
- $flag(name) is GameStage.hasFlag: (membership in the stage flags set)
- comma combines terms with AND; colon combines terms with OR
- native boolean evaluation short-circuits false AND / true OR
- postfix `not` negates the immediately preceding term

The Unit.isAttribute:value:withInterpreter: branches for hpisbelow,
levelisabove, and side use effective Unit HP/maxHP, the mounted Pilot.level,
and the mounted Pilot.faction. The observed Pilot side-ally condition uses
GameStage.pilotIsAlly: (ally-roster membership). Other attribute names
(including the scenario typo hpinsbelow) and wildcard nouns remain fail-closed.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from tools.runtime_state import RuntimeState
from tools.pilot_info import find_pilot_info, resolve_pilot_info
from tools.unit_movement_stats import calculate_max_hp


class ConditionSyntaxError(ValueError):
    """The supplied #if expression is malformed or has unknown syntax."""


class UnsupportedCondition(ValueError):
    """The expression is valid but its native evaluation is not implemented."""


@dataclass(frozen=True)
class ConditionTerm:
    kind: Literal["unit", "pilot", "flag"]
    name: str
    attribute: tuple[str, str] | None = None
    negated: bool = False


@dataclass(frozen=True)
class ConditionExpression:
    terms: tuple[ConditionTerm, ...]
    connectors: tuple[Literal[",", ":"], ...]


def _read_reference(source: str, index: int) -> tuple[str, str, int]:
    if index >= len(source) or source[index] != "$":
        raise ConditionSyntaxError(f"expected a $reference at offset {index}")
    open_paren = source.find("(", index + 1)
    if open_paren < 0:
        raise ConditionSyntaxError(f"missing '(' after reference at offset {index}")
    kind = source[index + 1:open_paren].strip().lower()
    if not kind or not kind.replace("_", "").isalnum():
        raise ConditionSyntaxError(f"invalid reference name at offset {index}")
    depth = 1
    quote: str | None = None
    escaped = False
    cursor = open_paren + 1
    while cursor < len(source):
        char = source[cursor]
        if quote is not None:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
        elif char in ("'", '"'):
            quote = char
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return kind, source[open_paren + 1:cursor].strip(), cursor + 1
        cursor += 1
    raise ConditionSyntaxError(f"unterminated ${kind}(...) reference")


def parse_condition(payload: str) -> ConditionExpression:
    """Parse one original #if / #elseif condition expression."""
    source = payload.strip()
    if not source:
        raise ConditionSyntaxError("empty conditional expression")

    terms: list[ConditionTerm] = []
    connectors: list[Literal[",", ":"]] = []
    index = 0
    while index < len(source):
        while index < len(source) and source[index].isspace():
            index += 1
        kind, name, index = _read_reference(source, index)
        if kind not in {"unit", "pilot", "flag"}:
            raise UnsupportedCondition(f"${kind}(...) is not supported in #if")
        if not name:
            raise ConditionSyntaxError(f"empty ${kind}(...) reference")

        while index < len(source) and source[index].isspace():
            index += 1
        attribute: tuple[str, str] | None = None
        if source[index:index + 2].lower() == "is" and (
            index + 2 == len(source) or source[index + 2].isspace()
        ):
            index += 2
            while index < len(source) and source[index].isspace():
                index += 1
            attr_kind, attr_payload, index = _read_reference(source, index)
            if attr_kind != "attr":
                raise ConditionSyntaxError("the 'is' qualifier must be followed by $attr(...)")
            if "=" not in attr_payload:
                raise ConditionSyntaxError("$attr(...) must contain name=value")
            attr_name, attr_value = attr_payload.split("=", 1)
            attr_name, attr_value = attr_name.strip().lower(), attr_value.strip()
            if not attr_name or not attr_value:
                raise ConditionSyntaxError("$attr(...) has an empty name or value")
            attribute = (attr_name, attr_value)

        while index < len(source) and source[index].isspace():
            index += 1
        negated = False
        if source[index:index + 3].lower() == "not" and (
            index + 3 == len(source) or source[index + 3].isspace()
            or source[index + 3] in ",:"
        ):
            negated = True
            index += 3

        terms.append(ConditionTerm(kind=kind, name=name, attribute=attribute, negated=negated))
        while index < len(source) and source[index].isspace():
            index += 1
        if index == len(source):
            break
        if source[index] not in ",:":
            raise ConditionSyntaxError(f"unexpected text at offset {index}: {source[index:]!r}")
        connectors.append(source[index])  # type: ignore[arg-type]
        index += 1

    if not terms or len(connectors) != len(terms) - 1:
        raise ConditionSyntaxError("condition has an incomplete term or connector")
    return ConditionExpression(tuple(terms), tuple(connectors))


def _integer_attribute_value(attribute: str, raw_value: str) -> int:
    """Parse the integer payload expected by native NSString integerValue."""
    try:
        return int(raw_value.strip(), 10)
    except ValueError as exc:
        raise UnsupportedCondition(
            f"#if attribute {attribute!r} requires an integer value, got {raw_value!r}"
        ) from exc


def _evaluate_unit_side(
    unit_name: str,
    raw_value: str,
    state: RuntimeState,
) -> bool:
    """Mirror Unit.isAttribute side comparisons against the mounted Pilot.faction."""
    unit = state.units.get(unit_name)
    if unit is None:
        raise UnsupportedCondition(
            f"live unit {unit_name!r} has no resolved runtime state for #if side"
        )

    if unit.pilot_name is None:
        # The native getter sends faction to nil and receives Objective-C's
        # zero default.
        faction = 0
    else:
        pilot = state.pilots.get(unit.pilot_name)
        if pilot is None:
            raise UnsupportedCondition(
                f"unit {unit_name!r} references unloaded pilot {unit.pilot_name!r}"
            )
        faction = pilot.faction
        if isinstance(faction, bool) or not isinstance(faction, int):
            raise UnsupportedCondition(
                f"pilot {pilot.name!r} has no resolved integer faction for side"
            )

    # The predicate's own ARMv7 branch maps ally -> 0, enemy -> -1, and
    # every other value -> 1. This is intentionally distinct from the
    # #set side setter, which writes enemy as faction 1.
    value = raw_value.strip().casefold()
    expected_faction = 0 if value == "ally" else -1 if value == "enemy" else 1
    return faction == expected_faction


def _evaluate_unit_attribute(
    unit_name: str,
    attribute: tuple[str, str],
    state: RuntimeState,
) -> bool:
    """Mirror verified Unit.isAttribute:value:withInterpreter: integer branches."""
    unit = state.units.get(unit_name)
    if unit is None:
        raise UnsupportedCondition(
            f"live unit {unit_name!r} has no resolved runtime state for #if attributes"
        )

    attr_name, raw_value = attribute

    if attr_name == "side":
        return _evaluate_unit_side(unit_name, raw_value, state)

    if attr_name == "hpisbelow":
        threshold = _integer_attribute_value(attr_name, raw_value)
        current_hp = unit.current_hp
        if isinstance(current_hp, bool) or not isinstance(current_hp, int):
            raise UnsupportedCondition(
                f"unit {unit_name!r} has no resolved current HP for hpisbelow"
            )
        try:
            max_hp = calculate_max_hp(state, unit_name)
        except (ValueError, KeyError) as exc:
            raise UnsupportedCondition(
                f"unit {unit_name!r} has no resolved native maxHP for hpisbelow: {exc}"
            ) from exc
        # Native ARMv7 computes currentHP*100 and threshold*maxHP,
        # returning true only for signed-less-than. Equality is not below.
        return current_hp * 100 < threshold * max_hp

    if attr_name == "levelisabove":
        threshold = _integer_attribute_value(attr_name, raw_value)
        if unit.pilot_name is None:
            # Messaging nil for Pilot.level yields the native zero default.
            level = 0
        else:
            pilot = state.pilots.get(unit.pilot_name)
            if pilot is None:
                raise UnsupportedCondition(
                    f"unit {unit_name!r} references unloaded pilot {unit.pilot_name!r}"
                )
            if pilot.level is None and find_pilot_info(pilot.template_name or pilot.name) is not None:
                resolve_pilot_info(pilot)
            if pilot.level is None:
                raise UnsupportedCondition(
                    f"pilot {pilot.name!r} has no resolved level for levelisabove"
                )
            if isinstance(pilot.level, bool) or not isinstance(pilot.level, int):
                raise UnsupportedCondition(f"pilot {pilot.name!r} level is not an integer")
            level = pilot.level
        return level > threshold

    raise UnsupportedCondition(
        f"#if attribute {attr_name!r} has no verified Unit predicate"
    )


def _evaluate_term(term: ConditionTerm, state: RuntimeState) -> bool:
    if term.kind == "unit":
        if term.name.lower() in {"any-enemy", "any-enemies", "any-ally", "any-allies",
                                 "all-enemy", "all-enemies", "all-ally", "all-allies"}:
            raise UnsupportedCondition(
                f"wildcard noun ${term.kind}({term.name}) requires Noun.matchesUnit: semantics"
            )
        result = term.name in state.stage.live_units
    elif term.kind == "pilot":
        result = term.name in state.stage.ally_pilots
    else:
        result = term.name in state.flags

    # Native ifStatement checks presence before asking the referenced object
    # to evaluate its attribute. Preserve that order for missing entities.
    if term.attribute is not None and result:
        if term.kind == "unit":
            result = _evaluate_unit_attribute(term.name, term.attribute, state)
        elif term.kind == "pilot":
            attr_name, raw_value = term.attribute
            if attr_name != "side" or raw_value.strip().casefold() != "ally":
                raise UnsupportedCondition(
                    f"pilot attribute qualifier {attr_name}={raw_value!r} "
                    "has no verified native condition path"
                )
            # ScriptInterpreter.ifStatement dispatches type-4 Pilot nouns
            # through GameStage.pilotIsAlly:. The headless roster mirrors that
            # selector; do not substitute Pilot.faction or Unit.faction here.
            result = term.name in state.stage.ally_pilots
        else:
            raise UnsupportedCondition(
                f"attribute-qualified ${term.kind} references have no verified native predicate"
            )

    return not result if term.negated else result


def evaluate_condition(payload: str, state: RuntimeState) -> bool:
    """Evaluate a verified subset of original #if expressions.

    Connector precedence follows the interpreter's actual sequential fold:
    comma applies AND, colon applies OR, with no inferred operator precedence.
    """
    expression = parse_condition(payload)
    result = _evaluate_term(expression.terms[0], state)
    for connector, term in zip(expression.connectors, expression.terms[1:]):
        # The native interpreter short-circuits the expression: false AND
        # skips the remaining terms, and true OR does the same. This matters
        # because later terms can contain attributes not supported headlessly.
        if connector == "," and not result:
            return False
        if connector == ":" and result:
            return True
        result = _evaluate_term(term, state)
    return result