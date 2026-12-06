"""Evidence-backed registration matching for #when event collectors.

Paired predicates mirror GameStage.collectEventsWithCondition:unit:unit: and
...:subject:object:. Destruction, movement, and time use separate native
collectors; movement and time consume externally supplied callbacks/deltas.
Collectors queue matches but never flush sceneEvents or execute target sections.
"""
from __future__ import annotations

from typing import Any

try:
    from tools.runtime_state import RuntimeState, UnitState, Position
except ModuleNotFoundError:  # pragma: no cover - direct script execution
    from runtime_state import RuntimeState, UnitState, Position


class UnsupportedEventMatch(ValueError):
    """The native matcher needs entity data not yet represented in this state."""


# Values passed by the original GameStage collector wrappers.
EVENT_CONDITION_IDS: dict[str, int] = {
    "provokedwith": 1,
    "foughtwith": 2,
    "missed": 3,
    "attacked": 4,
    "killing": 5,
    "moved": 0,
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
            # Unit.isSameModel: delegates to NSString isEqualToString:, so the native comparison is case-sensitive.
            return unit.model_name == requested_model
        return value == unit.name

    if kind == "pilot":
        if unit.pilot_name is None:
            return False
        expected_pilot = _resolve_pilot_name(state, value)
        return unit.pilot_name == expected_pilot

    raise UnsupportedEventMatch(f"unsupported event noun kind ${kind}(...)")


def _queue_events(state: RuntimeState, predicate: str, matches: list[dict[str, object]],
                  details: dict[str, object] | None = None) -> list[dict[str, object]]:
    """Append matching registrations once, preserving native set-like semantics."""
    newly_queued: list[dict[str, object]] = []
    queue = state.stage.scene_event_queue
    for event in matches:
        if any(existing is event for existing in queue):
            continue
        queue.append(event)
        newly_queued.append(event)
        record: dict[str, object] = {"type": "event_matched", "predicate": predicate,
                                      "source_line": event.get("source_line")}
        if details:
            record.update(details)
        state.scene_events.append(record)
    return newly_queued


def _event_noun(event: dict[str, object], key: str, predicate: str) -> dict[str, Any]:
    noun = event.get(key)
    if not isinstance(noun, dict):
        raise UnsupportedEventMatch(f"registered {predicate} event at line {event.get('source_line')} has no valid {key} noun")
    return noun


def _matching_destroyed_noun(state: RuntimeState, noun: dict[str, Any]) -> bool:
    """Apply collectDestroyed special all-* cases or its destroyedUnits scan."""
    if noun.get("kind") != "unit":
        return False
    value = noun.get("value")
    if not isinstance(value, str) or not value:
        raise UnsupportedEventMatch("isdestroyed subject needs a non-empty unit noun")
    if value in _ALL_ENEMY or value in _ALL_ALLY:
        wants_enemy = value in _ALL_ENEMY
        for name in state.stage.live_units:
            unit = state.units.get(name)
            if unit is None:
                raise UnsupportedEventMatch(f"live unit {name!r} has no UnitState for all-* destruction matching")
            if _unit_is_enemy(state, unit) == wants_enemy:
                return False
        return True
    if value.startswith("all-"):
        return False
    for name in state.stage.destroyed_units:
        unit = state.units.get(name)
        if unit is None:
            raise UnsupportedEventMatch(f"destroyed unit {name!r} has no UnitState for isdestroyed matching")
        if noun_matches_unit(state, noun, unit):
            return True
    return False


def collect_destroyed_events(state: RuntimeState) -> list[dict[str, object]]:
    """Queue isdestroyed registrations from caller-maintained post-destruction state."""
    matches: list[dict[str, object]] = []
    for event in state.stage.event_set:
        if event.get("condition_id") != EVENT_CONDITION_IDS["isdestroyed"]:
            continue
        if _matching_destroyed_noun(state, _event_noun(event, "subject", "isdestroyed")):
            matches.append(event)
    return _queue_events(state, "isdestroyed", matches)


def _parse_cell_pair(value: object, description: str) -> tuple[int, int]:
    if isinstance(value, (tuple, list)) and len(value) == 2:
        try:
            return int(value[0]), int(value[1])
        except (TypeError, ValueError) as exc:
            raise UnsupportedEventMatch(f"{description} must contain two integer coordinates") from exc
    if isinstance(value, str):
        parts = value.split()
        if len(parts) == 2:
            try:
                return int(parts[0]), int(parts[1])
            except ValueError as exc:
                raise UnsupportedEventMatch(f"{description} must contain two integer coordinates") from exc
    raise UnsupportedEventMatch(f"{description} must contain two integer coordinates")


def _parse_float_pair(value: object, description: str) -> tuple[float, float]:
    if isinstance(value, (tuple, list)) and len(value) == 2:
        try:
            return float(value[0]), float(value[1])
        except (TypeError, ValueError) as exc:
            raise UnsupportedEventMatch(f"{description} must contain two numeric coordinates") from exc
    if isinstance(value, str):
        parts = value.split()
        if len(parts) == 2:
            try:
                return float(parts[0]), float(parts[1])
            except ValueError as exc:
                raise UnsupportedEventMatch(f"{description} must contain two numeric coordinates") from exc
    raise UnsupportedEventMatch(f"{description} must contain two numeric coordinates")


def _movement_target_matches(target: dict[str, Any], cell: tuple[int, int]) -> bool:
    kind, value = target.get("kind"), target.get("value")
    x, y = cell
    if kind == "region":
        if not isinstance(value, str):
            raise UnsupportedEventMatch("moved $region(...) target is malformed")
        parts = value.split()
        if len(parts) != 4:
            raise UnsupportedEventMatch("moved $region(...) requires x y width height")
        try:
            left, top, width, height = (float(part) for part in parts)
        except ValueError as exc:
            raise UnsupportedEventMatch("moved $region(...) requires numeric coordinates") from exc
        if width <= 0 or height <= 0:
            return False
        # Native DLRectContainsPoint: includes origin, excludes maximum x/y edges.
        return left <= x < left + width and top <= y < top + height
    if kind in {"pos", "point"}:
        return (float(x), float(y)) == _parse_float_pair(value, "moved point target")
    if isinstance(kind, str):
        raise UnsupportedEventMatch(f"unsupported moved target noun ${kind}(...)")
    raise UnsupportedEventMatch("moved target noun is missing its kind")


def collect_timeelapsed_events(state: RuntimeState, time_tick: float) -> list[dict[str, object]]:
    """Apply one native GameStage.timeElapsed delta to registered $time values.

    The native method reads GameStage.timeTick, subtracts it from each time
    noun's current value, writes the remaining value back, and queues events
    whose value reaches zero or below. The caller supplies the measured delta;
    this function does not advance clocks, flush sceneEvents, or run go N.
    """
    import math

    if isinstance(time_tick, bool):
        raise UnsupportedEventMatch("timeTick must be a finite non-negative number")
    try:
        delta = float(time_tick)
    except (TypeError, ValueError, OverflowError) as exc:
        raise UnsupportedEventMatch("timeTick must be a finite non-negative number") from exc
    if not math.isfinite(delta) or delta < 0:
        raise UnsupportedEventMatch("timeTick must be a finite non-negative number")

    matches: list[dict[str, object]] = []
    for event in state.stage.event_set:
        if event.get("condition_id") != EVENT_CONDITION_IDS["timeelapsed"]:
            continue
        subject = _event_noun(event, "subject", "timeelapsed")
        if subject.get("kind") != "time":
            raise UnsupportedEventMatch(f"timeelapsed event at line {event.get('source_line')} must have a $time(...) subject")
        value = subject.get("value")
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            raise UnsupportedEventMatch("$time(...) value must be numeric")
        try:
            remaining = float(value) - delta
        except (TypeError, ValueError, OverflowError) as exc:
            raise UnsupportedEventMatch("$time(...) value must be numeric") from exc
        if not math.isfinite(remaining):
            raise UnsupportedEventMatch("$time(...) value must be finite")
        # Native Noun.setValue: stores the updated remaining numeric value.
        subject["value"] = remaining
        if remaining <= 0:
            matches.append(event)
    return _queue_events(state, "timeelapsed", matches)

def collect_moved_events(state: RuntimeState, unit_name: str,
                         to_cell: tuple[int, int] | list[int] | Position) -> list[dict[str, object]]:
    """Queue moved registrations matching a native Unit -> resolved destination-cell callback."""
    unit = state.units.get(unit_name)
    if unit is None:
        raise UnsupportedEventMatch(f"moved callback unit {unit_name!r} is not loaded")
    cell = (to_cell.x, to_cell.y) if isinstance(to_cell, Position) else _parse_cell_pair(to_cell, "moved callback cell")
    matches: list[dict[str, object]] = []
    for event in state.stage.event_set:
        if event.get("condition_id") != EVENT_CONDITION_IDS["moved"]:
            continue
        subject = _event_noun(event, "subject", "moved")
        target = _event_noun(event, "object", "moved")
        value = subject.get("value")
        if subject.get("kind") == "unit" and isinstance(value, str) and value.startswith("all-"):
            raise UnsupportedEventMatch("all-* moved subject handling has a separate native branch not yet reconstructed")
        if noun_matches_unit(state, subject, unit) and _movement_target_matches(target, cell):
            matches.append(event)
    return _queue_events(state, "moved", matches, {"unit": unit_name, "to_cell": cell})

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

    return _queue_events(state, key, matches, {
        "subject_unit": subject_unit_name,
        "object_unit": object_unit_name,
    })