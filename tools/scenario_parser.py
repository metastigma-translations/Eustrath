#!/usr/bin/env python3
"""Structural parser for decoded The War of Eustrath scenario text.

This parses the observed line/section structure and lexes command payloads.
It deliberately does not claim to implement the runtime semantics of commands.
Dialogue and unknown commands are preserved verbatim in the in-memory AST.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
from pathlib import Path
from typing import TypeAlias

DIRECTIVE_RE = re.compile(r"^\s*#([A-Za-z][A-Za-z0-9_-]*)(:)?(.*)$")
SECTION_RE = re.compile(r"^\s*<(begin|end)\s+([^>]+)>\s*$", re.IGNORECASE)
REF_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*")
ATOM_STOP = set('(),:="')


@dataclass(frozen=True)
class Token:
    kind: str
    value: str
    name: str | None = None
    argument: str | None = None


@dataclass(frozen=True)
class Directive:
    name: str
    payload: str
    tokens: tuple[Token, ...]
    line: int
    comment: str | None = None
    colon_form: bool = False


@dataclass(frozen=True)
class TextLine:
    value: str
    line: int


@dataclass(frozen=True)
class CommentLine:
    value: str
    line: int


Node: TypeAlias = Directive | TextLine | CommentLine


@dataclass
class Section:
    label: str
    begin_line: int
    end_line: int | None = None
    begin_comment: str | None = None
    nodes: list[Node] = field(default_factory=list)


@dataclass
class ScenarioDocument:
    source: str
    sections: list[Section] = field(default_factory=list)
    preamble: list[Node] = field(default_factory=list)
    diagnostics: list[str] = field(default_factory=list)

    def directives(self) -> list[Directive]:
        return [
            node
            for section in self.sections
            for node in section.nodes
            if isinstance(node, Directive)
        ]


def _split_inline_comment(value: str) -> tuple[str, str | None]:
    """Split at the first semicolon outside parenthesis and quoted strings."""
    depth = 0
    quote: str | None = None
    escaped = False
    for index, char in enumerate(value):
        if quote is not None:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue
        if char in ("'", '"'):
            previous = value[index - 1] if index else ""
            if not previous or previous.isspace() or previous in "(,:=":
                quote = char
        elif char == "(":
            depth += 1
        elif char == ")" and depth:
            depth -= 1
        elif char == ";" and depth == 0:
            return value[:index].rstrip(), value[index + 1 :].strip()
    return value.rstrip(), None


def _read_balanced_reference(text: str, start: int) -> tuple[int, str, str] | None:
    """Read $name(...), allowing whitespace and nested parentheses."""
    if start >= len(text) or text[start] != "$":
        return None
    match = REF_NAME_RE.match(text, start + 1)
    if not match:
        return None
    open_index = match.end()
    if open_index >= len(text) or text[open_index] != "(":
        return None
    depth = 1
    quote: str | None = None
    escaped = False
    index = open_index + 1
    while index < len(text):
        char = text[index]
        if quote is not None:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
        elif char in ("'", '"'):
            # Apostrophes inside unquoted names (e.g. Knight's Ring) are
            # literal. Begin quote mode only at a value boundary.
            previous = text[open_index + 1:index].rstrip()[-1:] or "("
            if previous in "(,:=":
                quote = char
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return index + 1, match.group(0), text[open_index + 1 : index]
        index += 1
    return None


def tokenize_payload(payload: str) -> tuple[Token, ...]:
    """Lex references, quoted atoms, punctuation, and ordinary atoms.

    Tokenization is intentionally loss-minimizing: command payload text remains
    available unchanged on Directive.payload even when an unfamiliar form is
    encountered here.
    """
    tokens: list[Token] = []
    index = 0
    while index < len(payload):
        char = payload[index]
        if char.isspace():
            index += 1
            continue
        if char == "$":
            reference = _read_balanced_reference(payload, index)
            if reference is not None:
                end, name, argument = reference
                tokens.append(Token("REFERENCE", payload[index:end], name=name, argument=argument))
                index = end
                continue
        if char in ("'", '"') and (
            index == 0 or payload[index - 1].isspace() or payload[index - 1] in "(,:="
        ):
            quote = char
            end = index + 1
            escaped = False
            while end < len(payload):
                current = payload[end]
                if escaped:
                    escaped = False
                elif current == "\\":
                    escaped = True
                elif current == quote:
                    end += 1
                    break
                end += 1
            tokens.append(Token("STRING", payload[index:end]))
            index = end
            continue
        if char in ",:=" or char in "()":
            tokens.append(Token("PUNCT", char))
            index += 1
            continue
        end = index + 1
        while end < len(payload) and not payload[end].isspace() and payload[end] not in ATOM_STOP:
            if payload[end] == "$":
                break
            end += 1
        tokens.append(Token("ATOM", payload[index:end]))
        index = end
    return tuple(tokens)


def _parse_directive(line: str, line_number: int) -> Directive | None:
    code, comment = _split_inline_comment(line)
    match = DIRECTIVE_RE.match(code)
    if not match:
        return None
    name = match.group(1).lower()
    colon_form = bool(match.group(2))
    payload = match.group(3).strip()
    return Directive(
        name=name,
        payload=payload,
        tokens=tokenize_payload(payload),
        line=line_number,
        comment=comment,
        colon_form=colon_form,
    )


def _section_tag(line: str) -> tuple[str, str, str | None] | None:
    code, comment = _split_inline_comment(line)
    match = SECTION_RE.match(code)
    if not match:
        return None
    return match.group(1).lower(), match.group(2).strip(), comment


def parse_scenario(text: str, source: str = "<memory>") -> ScenarioDocument:
    """Parse one decoded scenario, preserving dialogue and unknown directives."""
    document = ScenarioDocument(source=source)
    current: Section | None = None
    section_stack: list[Section] = []
    condition_stack: list[tuple[int, bool]] = []

    def destination() -> list[Node]:
        return current.nodes if current is not None else document.preamble

    def close_conditions(at_line: int) -> None:
        if condition_stack:
            for opening_line, _ in condition_stack:
                document.diagnostics.append(
                    f"{source}:{at_line}: conditional opened at line {opening_line} is not closed before section boundary"
                )
            condition_stack.clear()

    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped:
            continue
        if stripped.startswith(";"):
            destination().append(CommentLine(raw_line, line_number))
            continue

        tag = _section_tag(raw_line)
        if tag is not None:
            kind, label, comment = tag
            if kind == "begin":
                if current is not None:
                    document.diagnostics.append(
                        f"{source}:{line_number}: nested section <begin {label}> while <{current.label}> is open"
                    )
                section = Section(label=label, begin_line=line_number, begin_comment=comment)
                document.sections.append(section)
                section_stack.append(section)
                current = section
            else:
                if current is None:
                    document.diagnostics.append(
                        f"{source}:{line_number}: unmatched section end </{label}>"
                    )
                elif current.label != label:
                    document.diagnostics.append(
                        f"{source}:{line_number}: section end </{label}> does not match <begin {current.label}> at line {current.begin_line}"
                    )
                    current.end_line = line_number
                    if section_stack:
                        section_stack.pop()
                    current = section_stack[-1] if section_stack else None
                    close_conditions(line_number)
                else:
                    current.end_line = line_number
                    if section_stack:
                        section_stack.pop()
                    current = section_stack[-1] if section_stack else None
                    close_conditions(line_number)
            continue

        if stripped.startswith("#"):
            node = _parse_directive(raw_line, line_number)
            if node is None:
                destination().append(TextLine(raw_line, line_number))
                continue
            destination().append(node)
            if node.name == "if":
                condition_stack.append((line_number, False))
            elif node.name in {"else", "elseif"}:
                if not condition_stack:
                    document.diagnostics.append(
                        f"{source}:{line_number}: #{node.name} without an open #if"
                    )
                elif node.name == "else":
                    opening_line, already_else = condition_stack[-1]
                    if already_else:
                        document.diagnostics.append(
                            f"{source}:{line_number}: duplicate #else for #if at line {opening_line}"
                        )
                    condition_stack[-1] = (opening_line, True)
                elif condition_stack[-1][1]:
                    document.diagnostics.append(
                        f"{source}:{line_number}: #elseif after #else for #if at line {condition_stack[-1][0]}"
                    )
            elif node.name == "endif":
                if condition_stack:
                    condition_stack.pop()
                else:
                    document.diagnostics.append(
                        f"{source}:{line_number}: #endif without an open #if"
                    )
            continue

        destination().append(TextLine(raw_line, line_number))

    for open_section in section_stack:
        document.diagnostics.append(
            f"{source}:EOF: section <begin {open_section.label}> at line {open_section.begin_line} has no matching end"
        )
    if condition_stack:
        for opening_line, _ in condition_stack:
            document.diagnostics.append(
                f"{source}:EOF: conditional opened at line {opening_line} has no #endif"
            )
    return document


def parse_file(path: Path) -> ScenarioDocument:
    return parse_scenario(path.read_text(encoding="utf-8"), str(path))
