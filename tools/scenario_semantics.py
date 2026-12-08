"""Evidence-backed semantic layer for Eustrath scenario commands.

This module describes command structure; it does not execute game logic.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
import re
from pathlib import Path

try:
    from tools.scenario_parser import CommentLine, Directive, ScenarioDocument, Section, TextLine, Token
except ModuleNotFoundError:  # pragma: no cover
    from scenario_parser import CommentLine, Directive, ScenarioDocument, Section, TextLine, Token


@dataclass(frozen=True)
class CommandSpec:
    handler: str | None
    family: str
    runtime_methods: tuple[str, ...] = ()
    accepted_reference_shapes: tuple[tuple[str, ...], ...] = ()
    repeat_last: bool = False
    note: str = ""


COMMAND_SPECS: dict[str, CommandSpec] = {
    "showtitle": CommandSpec("showTitleCommand", "presentation"),
    "finalstage": CommandSpec("finalStageCommand", "stage-control"),
    "lose": CommandSpec("loseConditionCommand", "stage-metadata"),
    "win": CommandSpec("winConditionCommand", "stage-metadata"),
    "bgm": CommandSpec("backgroundMusicCommand", "stage-metadata"),
    "changemf": CommandSpec("changeMapDataCommand", "stage-control"),
    "changemi": CommandSpec("changeMapImageCommand", "stage-control"),
    "mapfield": CommandSpec("mapDataCommand", "stage-metadata"),
    "mapimage": CommandSpec("mapImageCommand", "stage-metadata"),
    "stage": CommandSpec("stageNameCommand", "stage-metadata"),
    "retreat": CommandSpec("retreatCommand", "pilot-control"),
    "gostage": CommandSpec("goStageCommand", "stage-control", ("GameStage.goStage:",)),
    "prompt": CommandSpec("promptCommand", "dialogue-ui"),
    "movebluewing": CommandSpec("moveBlueWingCommand", "presentation", ("GameStage.moveBlueWingTo:",), (("pos",),)),
    "bluewing": CommandSpec("blueWingCommand", "presentation", ("GameStage.showBlueWingAt:",), (("pos",),)),
    "flash": CommandSpec("flashCommand", "presentation"),
    "addvis": CommandSpec("addVisualCommand", "presentation", ("GameStage.addVisual:",)),
    "subvis": CommandSpec("removeVisualCommand", "presentation", ("GameStage.removeVisual",)),
    "visual": CommandSpec("visualCommand", "presentation", ("GameStage.addVisual:from:to:duration:",), (("pos", "pos", "time"),)),
    "playsound": CommandSpec("playSoundCommand", "audio"),
    "fieldexplode": CommandSpec("fieldExplodeCommand", "presentation", ("GameStage.showExplosionsAt:",), (("pos",),)),
    "wait": CommandSpec("waitCommand", "timing", (), (("time",),)),
    "delete": CommandSpec("deleteFlagCommand", "flag", ("GameStage.removeFlag:",), (("flag",),)),
    "save": CommandSpec("saveFlagCommand", "flag", ("GameStage.addFlag:",), (("flag",),)),
    "resurrect": CommandSpec("resurrectCommand", "unit-control", ("GameStage.resurrectUnit:",), (("unit",),)),
    "optimus": CommandSpec("optimusCommand", "unit-control", (), (("unit",),)),
    "enhance": CommandSpec("enhanceCommand", "unit-control", (), (("unit",),)),
    "upgrade": CommandSpec("upgradeCommand", "unit-control", (), (("unit",),)),
    "attack": CommandSpec("attackCommand", "combat", ("GameStage.unitAttack:opponent:weapon:damage:",), (("unit", "unit", "weapon", "hit"),)),
    "place": CommandSpec("placeCommand", "unit-control", ("GameStage.unit:placeNearUnit:",), (("unit", "unit"),)),
    "move": CommandSpec("moveCommand", "movement", ("GameStage.unit:moveToCell:", "GameStage.unit:moveToUnit:"), (("unit", "pos"), ("unit", "unit"))),
    "outburst": CommandSpec("outburstCommand", "unit-control", ("GameStage.unitOutburst",), (("unit",),)),
    "ignite": CommandSpec("igniteCommand", "unit-control", ("GameStage.unitIgnite",), (("unit",), ("pilot",))),
    "explode": CommandSpec("explodeCommand", "unit-control", ("GameStage.unitExplode",), (("unit",),)),
    "board": CommandSpec("boardCommand", "pilot-control", ("GameStage.boardPassenger:onUnit:",), (("unit", "pilot"),)),
    "dismount": CommandSpec("dismountCommand", "pilot-control", ("GameStage.dismountPilot",), (("pilot",),)),
    "mount": CommandSpec("mountCommand", "pilot-control", ("GameStage.mountPilot:onUnit:",), (("unit", "pilot"),)),
    "depart": CommandSpec("departCommand", "pilot-control", ("GameStage.pilotDepart",), (("pilot",),)),
    "join": CommandSpec("joinCommand", "pilot-control", ("GameStage.pilotJoin",), (("pilot",),)),
    "disappear": CommandSpec("disappearCommand", "visibility", ("GameStage.unitDisappear",), (("unit",),)),
    "appear": CommandSpec("appearCommand", "visibility", ("GameStage.unitAppear",), (("unit",), ("pilot",))),
    "earn": CommandSpec("earnCommand", "inventory", ("GameStage.addItem:", "GameStage.addItems:"), (("item",),), repeat_last=True),
    "set": CommandSpec("setCommand", "entity-configuration", ("Unit.setAttribute:value:withInterpreter:",)),
    "transition": CommandSpec("transitionCommand", "stage-control"),
    "messagebox": CommandSpec("messageBoxCommand", "dialogue-ui", (), (("region",),)),
    "endchat": CommandSpec("endChatCommand", "dialogue-ui"),
    "break": CommandSpec("breakCommand", "script-flow"),
    "when": CommandSpec("whenStatement", "event-trigger"),
    "if": CommandSpec("ifStatement", "conditional"),
    "else": CommandSpec(None, "conditional-branch"),
    "elseif": CommandSpec(None, "conditional-branch"),
    "endif": CommandSpec(None, "conditional-end"),
    "endchaat": CommandSpec(None, "unresolved-token", note="Single observed spelling; no matching handler was identified."),
}


@dataclass(frozen=True)
class ReferenceArgument:
    kind: str
    value: str


@dataclass(frozen=True)
class AttributeAssignment:
    name: str
    raw_value: str


@dataclass(frozen=True)
class PositionValue:
    x: int
    y: int


@dataclass(frozen=True)
class SetOperation:
    target: ReferenceArgument
    position: PositionValue | None
    attributes: tuple[AttributeAssignment, ...]
    items: tuple[str, ...]
    other_references: tuple[ReferenceArgument, ...]


@dataclass(frozen=True)
class EventTrigger:
    subject: ReferenceArgument | None
    predicate: str
    object: ReferenceArgument | None
    raw_expression: str
    target_section: str | None
    runtime_handler: str | None
    action: int | None = None
    argument: str | None = None


@dataclass(frozen=True)
class SemanticCommand:
    source: str
    section: str
    line: int
    name: str
    payload: str
    handler: str | None
    family: str
    references: tuple[ReferenceArgument, ...]
    tokens: tuple[Token, ...]
    diagnostics: tuple[str, ...] = ()
    set_operation: SetOperation | None = None
    event_trigger: EventTrigger | None = None


@dataclass(frozen=True)
class StageMetadata:
    title: str | None = None
    map_image: str | None = None
    map_data: str | None = None
    bgm: str | None = None
    win_condition: str | None = None
    lose_condition: str | None = None


@dataclass(frozen=True)
class SectionSummary:
    label: str
    begin_line: int
    end_line: int | None
    command_count: int
    text_line_count: int


@dataclass
class ScenarioPlan:
    source: str
    metadata: StageMetadata
    sections: list[SectionSummary] = field(default_factory=list)
    commands: list[SemanticCommand] = field(default_factory=list)
    diagnostics: list[str] = field(default_factory=list)
    unresolved_event_targets: list[str] = field(default_factory=list)

    def summary(self) -> dict[str, object]:
        by_command = Counter(command.name for command in self.commands)
        by_family = Counter(command.family for command in self.commands)
        by_handler = Counter(command.handler or "unmapped" for command in self.commands)
        return {
            "source": self.source,
            "metadata_fields_present": [
                name for name, value in (
                    ("title", self.metadata.title), ("map_image", self.metadata.map_image),
                    ("map_data", self.metadata.map_data), ("bgm", self.metadata.bgm),
                    ("win_condition", self.metadata.win_condition), ("lose_condition", self.metadata.lose_condition)
                ) if value is not None
            ],
            "section_count": len(self.sections),
            "command_count": len(self.commands),
            "command_counts": dict(sorted(by_command.items())),
            "family_counts": dict(sorted(by_family.items())),
            "handler_counts": dict(sorted(by_handler.items())),
            "diagnostics": self.diagnostics,
            "unresolved_event_targets": self.unresolved_event_targets,
        }


EVENT_RUNTIME_HANDLERS = {
    "attacked": "GameStage.collectAttackedWithSubject:object:",
    "killed": "GameStage.collectKilledWithSubject:object:",
    "killing": "GameStage.collectKillingWithSubject:object:",
    "missed": "GameStage.collectMissedWithSubject:object:",
    "foughtwith": "GameStage.collectFoughtWithSubject:object:",
    "provokedwith": "GameStage.collectProvokedWithSubject:object:",
    "moved": "GameStage.collectMovedWithUnit:toCell:",
    "isdestroyed": "GameStage.collectDestroyed",
    "timeelapsed": "GameStage.timeElapsed",
}


def _references(directive: Directive) -> tuple[ReferenceArgument, ...]:
    return tuple(ReferenceArgument(token.name or "", token.argument or "")
                 for token in directive.tokens if token.kind == "REFERENCE")


def _position(value: str) -> PositionValue | None:
    parts = value.split()
    if len(parts) != 2:
        return None
    try:
        return PositionValue(int(parts[0]), int(parts[1]))
    except ValueError:
        return None


def _set_operation(refs: tuple[ReferenceArgument, ...]) -> SetOperation | None:
    if not refs or refs[0].kind not in {"unit", "pilot"}:
        return None
    position = None
    attributes = []
    items = []
    other = []
    for ref in refs[1:]:
        if ref.kind == "pos":
            position = _position(ref.value) or position
        elif ref.kind == "attr":
            name, separator, value = ref.value.partition("=")
            attributes.append(AttributeAssignment(name.strip().lower(), value.strip() if separator else ""))
        elif ref.kind == "item":
            items.append(ref.value)
        else:
            other.append(ref)
    return SetOperation(refs[0], position, tuple(attributes), tuple(items), tuple(other))


def _event_trigger(payload: str, refs: tuple[ReferenceArgument, ...]) -> EventTrigger:
    """Parse the condition and native action suffix from one #when directive."""
    action_match = re.search(r",\s*(go|save)\b(.*?)\s*$", payload, re.I)
    action_name = action_match.group(1).lower() if action_match else None
    action_tail = action_match.group(2).strip() if action_match else None
    expression = payload[:action_match.start()].strip() if action_match else payload.strip()
    predicate = ""
    flag_ref = next((ref for ref in refs if ref.kind == "flag"), None) if action_name == "save" else None
    condition_refs = tuple(ref for ref in refs if ref is not flag_ref)
    if condition_refs:
        first = expression.find("$")
        first_end = expression.find(")", first) if first >= 0 else -1
        tail = expression[first_end + 1:] if first_end >= 0 else ""
        if len(condition_refs) > 1:
            second = tail.find("$")
            if second >= 0:
                tail = tail[:second]
        match = re.search(r"\b([A-Za-z][A-Za-z0-9_-]*)\b", tail)
        if match:
            predicate = match.group(1).lower()
    action = None
    argument = None
    target = None
    if action_name == "go":
        if action_tail and re.fullmatch(r"[A-Za-z0-9_-]+", action_tail):
            action = 0
            argument = action_tail
            target = action_tail
    elif action_name == "save" and flag_ref is not None and flag_ref.value:
        action = 1
        argument = flag_ref.value
    return EventTrigger(
        condition_refs[0] if condition_refs else None,
        predicate,
        condition_refs[1] if len(condition_refs) > 1 else None,
        expression,
        target,
        EVENT_RUNTIME_HANDLERS.get(predicate),
        action,
        argument,
    )

def _shape_ok(refs: tuple[ReferenceArgument, ...], spec: CommandSpec) -> bool:
    actual = tuple(ref.kind for ref in refs)
    for expected in spec.accepted_reference_shapes:
        if spec.repeat_last:
            if len(actual) >= len(expected) and actual[:len(expected)] == expected:
                return True
        elif actual == expected:
            return True
    return False


def semantic_command(source: str, section: str, directive: Directive) -> SemanticCommand:
    spec = COMMAND_SPECS.get(directive.name)
    refs = _references(directive)
    if spec is None:
        return SemanticCommand(source, section, directive.line, directive.name,
                               directive.payload, None, "unmapped", refs, directive.tokens,
                               (f"unmapped directive #{directive.name}",))
    diagnostics = []
    if spec.accepted_reference_shapes and directive.name not in {"set", "when", "if", "elseif"}:
        if not _shape_ok(refs, spec):
            actual = " ".join("$" + ref.kind for ref in refs) or "(no references)"
            expected = " or ".join(" ".join("$" + name for name in shape)
                                   for shape in spec.accepted_reference_shapes)
            diagnostics.append(f"{source}:{directive.line}: #{directive.name} reference shape {actual}; expected {expected}")
    set_op = _set_operation(refs) if directive.name == "set" else None
    if directive.name == "set" and set_op is None:
        diagnostics.append(f"{source}:{directive.line}: #set must begin with $unit(...) or $pilot(...)")
    event = _event_trigger(directive.payload, refs) if directive.name == "when" else None
    return SemanticCommand(source, section, directive.line, directive.name,
                           directive.payload, spec.handler, spec.family, refs, directive.tokens,
                           tuple(diagnostics), set_op, event)


def _header_value(header: Section | None, name: str) -> str | None:
    if header is None:
        return None
    for node in header.nodes:
        if isinstance(node, Directive) and node.name == name and node.colon_form:
            return node.payload
    return None


def build_scenario_plan(document: ScenarioDocument) -> ScenarioPlan:
    header = next((s for s in document.sections if s.label.lower() == "header"), None)
    metadata = StageMetadata(
        title=_header_value(header, "stage"), map_image=_header_value(header, "mapimage"),
        map_data=_header_value(header, "mapfield"), bgm=_header_value(header, "bgm"),
        win_condition=_header_value(header, "win"), lose_condition=_header_value(header, "lose"),
    )
    plan = ScenarioPlan(document.source, metadata, diagnostics=list(document.diagnostics))
    for section in document.sections:
        commands = 0
        text_lines = 0
        for node in section.nodes:
            if isinstance(node, Directive):
                commands += 1
                call = semantic_command(document.source, section.label, node)
                plan.commands.append(call)
                plan.diagnostics.extend(call.diagnostics)
            elif isinstance(node, TextLine):
                text_lines += 1
            elif isinstance(node, CommentLine):
                pass
        plan.sections.append(SectionSummary(section.label, section.begin_line, section.end_line, commands, text_lines))
    numeric_sections = {s.label for s in document.sections if s.label.isdigit()}
    for command in plan.commands:
        trigger = command.event_trigger
        if trigger and trigger.target_section and trigger.target_section.isdigit():
            if trigger.target_section not in numeric_sections:
                plan.unresolved_event_targets.append(trigger.target_section)
    plan.unresolved_event_targets = sorted(set(plan.unresolved_event_targets), key=int)
    return plan


def build_plan_from_file(path: Path) -> ScenarioPlan:
    try:
        from tools.scenario_parser import parse_file
    except ModuleNotFoundError:  # pragma: no cover
        from scenario_parser import parse_file
    return build_scenario_plan(parse_file(path))
