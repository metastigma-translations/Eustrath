"""Typed, loss-preserving decoding for observed scenario reference arguments."""
from __future__ import annotations

from dataclasses import dataclass

INTEGER_REFERENCE_ARITY = {"pos": 2, "region": 4, "time": 1, "weapon": 1, "hit": 1}
INTEGER_REFERENCE_KIND = {"pos": "coordinate_pair", "region": "rectangle", "time": "integer", "weapon": "integer", "hit": "integer"}
NAME_REFERENCE_KINDS = {"unit", "pilot", "item", "flag"}

@dataclass(frozen=True)
class ParsedReference:
    name: str
    raw_argument: str
    value_kind: str
    integer_values: tuple[int, ...] = ()
    attribute_name: str | None = None
    attribute_value_raw: str | None = None
    error: str | None = None

    @property
    def valid(self) -> bool:
        return self.error is None

    @property
    def integer_value(self) -> int | None:
        return self.integer_values[0] if len(self.integer_values) == 1 and self.error is None else None


def parse_reference_value(name: str, argument: str) -> ParsedReference:
    """Decode only established primitive shapes and preserve all raw text.

    Coordinates and numeric operands use signed base-10 integers. This routine
    deliberately does not convert time units, resolve named objects, normalize
    attribute values, or guess types for unknown reference names.
    """
    normalized = name.lower()
    if normalized in INTEGER_REFERENCE_ARITY:
        expected = INTEGER_REFERENCE_ARITY[normalized]
        parts = argument.split()
        if len(parts) != expected:
            return ParsedReference(normalized, argument, INTEGER_REFERENCE_KIND[normalized], error=f"expected {expected} integer value(s), got {len(parts)}")
        try:
            values = tuple(int(part, 10) for part in parts)
        except ValueError:
            return ParsedReference(normalized, argument, INTEGER_REFERENCE_KIND[normalized], error="argument contains a non-integer token")
        return ParsedReference(normalized, argument, INTEGER_REFERENCE_KIND[normalized], integer_values=values)

    if normalized == "attr":
        attr_name, separator, raw_value = argument.partition("=")
        if not separator or not attr_name.strip():
            return ParsedReference(normalized, argument, "attribute_assignment", error="expected name=value")
        return ParsedReference(normalized, argument, "attribute_assignment", attribute_name=attr_name.strip(), attribute_value_raw=raw_value)

    if normalized in NAME_REFERENCE_KINDS:
        return ParsedReference(normalized, argument, "named_reference")

    return ParsedReference(normalized, argument, "opaque")


__all__ = ["ParsedReference", "parse_reference_value"]
