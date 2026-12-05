"""Conservative evaluator for the verified, non-attribute #if expressions.

Native checks from the supplied ARMv7 binary:
- $unit(name) is GameStage.unitIsLive: (membership in liveUnits)
- $pilot(name) is GameStage.pilotIsAlly: (membership in allyPilots)
- $flag(name) is GameStage.hasFlag: (membership in the stage flags set)
- comma combines terms with AND; colon combines terms with OR
- native boolean evaluation short-circuits false AND / true OR
- postfix `not` negates the immediately preceding term

Attribute expressions are parsed and retained, but deliberately raise an
unsupported-condition error until the exact object/attribute semantics and
source data are available. Wildcard nouns are likewise not collapsed into
ordinary string-name checks.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from tools.runtime_state import RuntimeState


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

    # Native ifStatement checks liveness/ally membership before requesting an
    # attribute value. A missing object therefore short-circuits the qualifier.
    if term.attribute is not None and result:
        attr_name, _attr_value = term.attribute
        # Native Unit.isAttribute:value:withInterpreter: obtains effective
        # gameplay values through runtime getters (hp/maxHP, faction, level).
        # The portable state model does not reconstruct these derived values
        # yet, so every attribute-qualified expression is deliberately refused.
        raise UnsupportedCondition(
            f"#if attribute {attr_name!r} requires native-derived runtime state"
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