"""Lossless structural parser for scenario dialogue and choice prefixes."""
from __future__ import annotations

from dataclasses import dataclass
import re

_REFERENCE_RE = re.compile(r"\$([A-Za-z_][A-Za-z0-9_-]*)\(")


@dataclass(frozen=True)
class DialogueLine:
    line: int
    kind: str  # "speaker", "choice", or "unclassified"
    raw_line: str
    prefix_raw: str
    body_raw: str
    speaker_expression_raw: str | None = None
    display_name_raw: str | None = None
    anchor_raw: str | None = None
    choice_identifier_raw: str | None = None
    prefix_references: tuple[str, ...] = ()
    has_separator: bool = True


def _top_level_index(text: str, marker: str) -> int | None:
    """Find a delimiter outside parentheses and quoted strings."""
    depth = 0
    quote: str | None = None
    escaped = False
    for index, char in enumerate(text):
        if quote is not None:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue
        if char in ("'", '"'):
            previous = text[index - 1] if index else ""
            if not previous or previous.isspace() or previous in "(,:=":
                quote = char
        elif char == "(":
            depth += 1
        elif char == ")" and depth:
            depth -= 1
        elif char == marker and depth == 0:
            return index
    return None


def _prefix_references(prefix: str) -> tuple[str, ...]:
    """Return reference names only; leave complete reference text untouched."""
    return tuple(match.group(1).lower() for match in _REFERENCE_RE.finditer(prefix))


def parse_dialogue_line(raw_line: str, line: int = 0) -> DialogueLine:
    """Extract observed prefix fields while retaining the complete raw line.

    Speaker form: <speaker-expression>[, <display-name>][ @ <anchor>]:<body>
    Choice form:  - <opaque-choice-id>:<body>

    Speaker expressions and anchors remain opaque. This routine does not
    resolve portrait names, speakers, positions, sides, or body interpolation.
    """
    colon = _top_level_index(raw_line, ":")
    if colon is None:
        return DialogueLine(
            line=line, kind="unclassified", raw_line=raw_line,
            prefix_raw=raw_line, body_raw="",
            prefix_references=_prefix_references(raw_line),
            has_separator=False,
        )

    prefix, body = raw_line[:colon], raw_line[colon + 1:]
    stripped = prefix.strip()
    refs = _prefix_references(prefix)

    if stripped.startswith("- "):
        return DialogueLine(
            line=line, kind="choice", raw_line=raw_line,
            prefix_raw=prefix, body_raw=body,
            choice_identifier_raw=stripped[2:].strip(),
            prefix_references=refs,
        )

    anchor_index = _top_level_index(prefix, "@")
    before_anchor = prefix if anchor_index is None else prefix[:anchor_index]
    anchor = None if anchor_index is None else prefix[anchor_index + 1:].strip()
    comma_index = _top_level_index(before_anchor, ",")
    if comma_index is None:
        speaker_expression = before_anchor.strip()
        display_name = None
    else:
        speaker_expression = before_anchor[:comma_index].strip()
        display_name = before_anchor[comma_index + 1:].strip() or None

    return DialogueLine(
        line=line, kind="speaker", raw_line=raw_line,
        prefix_raw=prefix, body_raw=body,
        speaker_expression_raw=speaker_expression or None,
        display_name_raw=display_name,
        anchor_raw=anchor,
        prefix_references=refs,
    )
