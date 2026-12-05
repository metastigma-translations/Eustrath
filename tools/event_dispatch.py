"""Evidence-backed matching for paired #when event predicates.

The original GameStage.collectEventsWithCondition:... methods:
- compare the registered numeric condition to the emitted condition;
- match GameEvent.subject against the native callback's object Unit;
- match GameEvent.object against the native callback's subject Unit;
- add matching GameEvent objects to GameStage.sceneEvents.

This module reproduces only that registration-to-queue matching step. It does
not model what causes the callback, event ordering, flushSceneEvents, or
runSection: dispatch. Global destroyed/time/moved events use separate native
paths and are not handled here.
"""
from __future__ import annotations

from typing import Any

try:
    from tools.runtime_state import RuntimeState, UnitState
except ModuleNotFoundError:  # pragma: no cover - direct script execution
    from runtime_state import RuntimeState, UnitState


class UnsupportedEventMatch(ValueError):
    """The native matcher needs entity data not yet represented in this state."""


# Values passed by the original GameStage collector wrappers.
EVENT_CONDITION_IDS: dict[str, int] = {
    "provokedwith": 1,
    "foughtwith": 2,
    "missed": 3,
    "attacked": 4,
    "killing": 5,
    "killed": 6,
    "isdestroyed": 7,
    "timeelapsed": 8,
}

_PAIR_EVENT_IDS = frozenset({1, 2, 3, 4, 5, 6})
_ANY_ENEMY = {"any-enemy", "any-enemies"}
_ANY_ALLY = {"any-ally", "any-allies"}
_ALL_ENEMY = {"all-enemy", "all-enemies"}
_ALL_ALLY = {"all-ally", "all-allies"}


def _unit_is_enemy(state: RuntimeState, unit: UnitState) -> bool:
    """Mirror Unit.isEnemyUnit -> Pilot.isEnemy from the ARMv7 binary.

    Unit.isEnemyUnit returns true for an unpiloted Unit. Otherwise it delegates
    to the mounted Pilot, whose isEnemy getter returns faction != 0.
    """
    if unit.pilot_name is None:
        return True
    pilot = state.pilots.get(unit.pilot_name)
    if pilot is None or pilot.faction is None:
        raise UnsupportedEventMatch(
            f"cannot classify {unit.name!r}: mounted pilot {unit.pilot_name!r} has no known faction"
        )
    return pilot.faction != 0


def _resolve_pilot_name(state: RuntimeState, reference: str) -> str:
    """Resolve a script pilot noun to one concrete Pilot instance.

    Native Noun.info retains a Pilot object pointer. Template aliases that map
to multiple instances are ambiguous in this reduced model and fail closed.
    """
    candidates = {
        pilot.name
        for pilot in state.pilots.values()
        if pilot.name == reference or (pilot.template_name or pilot.name) == reference
    }
    if len(candidates) != 1:
        if not candidates:
            raise UnsupportedEventMatch(f"pilot noun {reference!r} has no loaded Pilot instance")
        raise UnsupportedEventMatch(
            f"pilot noun {reference!r} resolves to multiple mounted instances"
        )
    return next(iter(candidates))


def noun_matches_unit(state: RuntimeState, noun: dict[str, Any], unit: UnitState) -> bool:
    """Reproduce the verified Noun.matchesUnit: cases for a candidate Unit.

    $unit(name) uses object identity in the native object graph, represented by
    an exact unit key here. $pilot(name) compares the Unit.pilot pointer.
    any-enemy / any-ally use Unit.isEnemyUnit; any-<model> uses Unit.isSameModel.
    all-enemy/all-ally are not per-unit matches in Noun.matchesUnit: and return
    false here; their special destroyed-event handling is separate.
    """
    if not isinstance(noun, dict):
        raise UnsupportedEventMatch("event noun is missing or malformed")
    kind = noun.get("kind")
    value = noun.get("value")
    if not isinstance(kind, str) or not isinstance(value, str) or not value:
        raise UnsupportedEventMatch("event noun requires a kind and non-empty value")

    if kind == "unit":
        if value in _ALL_ENEMY or value in _ALL_ALLY:
            return False
        if value in _ANY_ENEMY:
            return _unit_is_enemy(state, unit)
        if value in _ANY_ALLY:
            return not _unit_is_enemy(state, unit)
        if value.startswith("any-"):
            requested_model = value[4:]
            if not requested_model:
                raise UnsupportedEventMatch("empty any-<model> noun")
            if unit.model_name is None:
                raise UnsupportedEventMatch(
                    f"cannot match any-{requested_model}: model name for {unit.name!r} is unknown"
                )
            return unit.model_name.casefold() == requested_model.casefold()
        return value == unit.name

    if kind == "pilot":
        if unit.pilot_name is None:
            return False
        expected_pilot = _resolve_pilot_name(state, value)
        return unit.pilot_name == expected_pilot

    raise UnsupportedEventMatch(f"unsupported event noun kind ${kind}(...)")


def collect_pair_events(
    state: RuntimeState,
    predicate: str,
    subject_unit_name: str,
    object_unit_name: str,
) -> list[dict[str, object]]:
    """Queue registered pair events matching one native subject/object callback.

    The native collector's argument order is intentionally preserved. Although
    it is named ``...WithSubject:object:``, GameEvent.subject is compared with
    the callback's object Unit, while GameEvent.object is compared with its
    subject Unit. This reversal is visible in both native collector helpers.

    Returns the newly queued registrations. Duplicate registrations are not
    added twice, matching the native set-like sceneEvents collection.
    """
    key = predicate.strip().lower()
    condition_id = EVENT_CONDITION_IDS.get(key)
    if condition_id not in _PAIR_EVENT_IDS:
        raise UnsupportedEventMatch(
            f"predicate {predicate!r} is not handled by the generic pair-event collector"
        )
    try:
        native_subject = state.units[subject_unit_name]
        native_object = state.units[object_unit_name]
    except KeyError as exc:
        raise UnsupportedEventMatch(f"event callback unit {exc.args[0]!r} is not loaded") from exc

    matches: list[dict[str, object]] = []
    for event in state.stage.event_set:
        if event.get("condition_id") != condition_id:
            continue
        subject_noun = event.get("subject")
        object_noun = event.get("object")
        if subject_noun is None or object_noun is None:
            raise UnsupportedEventMatch(
                f"registered {key} event at line {event.get('source_line')} lacks a paired noun"
            )
        # Native call order: event.subject matches callback object; event.object
        # matches callback subject. Do not swap these to the intuitive reading.
        if noun_matches_unit(state, subject_noun, native_object) and noun_matches_unit(
            state, object_noun, native_subject
        ):
            matches.append(event)

    newly_queued: list[dict[str, object]] = []
    queue = state.stage.scene_event_queue
    for event in matches:
        if not any(existing is event for existing in queue):
            queue.append(event)
            newly_queued.append(event)
            state.scene_events.append({
                "type": "event_matched",
                "predicate": key,
                "source_line": event.get("source_line"),
                "subject_unit": subject_unit_name,
                "object_unit": object_unit_name,
            })
    return newly_queued