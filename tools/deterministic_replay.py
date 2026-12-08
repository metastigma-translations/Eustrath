"""Stable JSONL replay records for deterministic headless scenario slices.

This module records state hashes and event deltas around explicitly supplied
callbacks. It does not schedule game threads, synthesize random values, or
make unsupported runtime actions executable.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping
from dataclasses import fields, is_dataclass
from enum import Enum
from typing import TypeVar

from tools.runtime_state import RuntimeState


REPLAY_SCHEMA = "eustrath-headless-replay/v1"
T = TypeVar("T")


def _qualified_type(value: object) -> str:
    cls = type(value)
    return f"{cls.__module__}.{cls.__qualname__}"


def _json_text(value: object) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def canonicalize_replay_value(value: object, *, path: str = "$") -> object:
    """Convert supported state/report values into a deterministic JSON value.

    Dataclass field order and list/tuple order are retained. Mapping keys and
    sets are sorted by canonical JSON representation. Floats are stored with
    float.hex so their exact binary value is not changed by decimal formatting.
    Unknown objects fail closed rather than using unstable repr output.
    """
    if value is None or isinstance(value, (bool, int, str)):
        return value

    if isinstance(value, float):
        return {"$float": value.hex()}

    if isinstance(value, bytes):
        return {"$bytes": value.hex()}

    if isinstance(value, Enum):
        return {
            "$enum": _qualified_type(value),
            "value": canonicalize_replay_value(value.value, path=f"{path}.value"),
        }

    if is_dataclass(value) and not isinstance(value, type):
        return {
            "$dataclass": _qualified_type(value),
            "fields": [
                [
                    field.name,
                    canonicalize_replay_value(
                        getattr(value, field.name),
                        path=f"{path}.{field.name}",
                    ),
                ]
                for field in fields(value)
            ],
        }

    if isinstance(value, Mapping):
        pairs = [
            (
                canonicalize_replay_value(key, path=f"{path}.<key>"),
                canonicalize_replay_value(item, path=f"{path}[{key!r}]"),
            )
            for key, item in value.items()
        ]
        pairs.sort(key=lambda pair: _json_text(pair[0]))
        return {"$mapping": [[key, item] for key, item in pairs]}

    if isinstance(value, list):
        return [
            canonicalize_replay_value(item, path=f"{path}[{index}]")
            for index, item in enumerate(value)
        ]

    if isinstance(value, tuple):
        return {
            "$tuple": [
                canonicalize_replay_value(item, path=f"{path}[{index}]")
                for index, item in enumerate(value)
            ]
        }

    if isinstance(value, (set, frozenset)):
        items = [
            canonicalize_replay_value(item, path=f"{path}.<set-item>")
            for item in value
        ]
        items.sort(key=_json_text)
        return {"$set": items}

    raise TypeError(
        f"unsupported replay value at {path}: {_qualified_type(value)}"
    )


def canonical_replay_json(value: object) -> str:
    """Return canonical JSON text for a supported value."""
    return _json_text(canonicalize_replay_value(value))


def replay_value_sha256(value: object) -> str:
    """Hash a supported value's canonical JSON representation."""
    return hashlib.sha256(canonical_replay_json(value).encode("utf-8")).hexdigest()


def runtime_state_sha256(state: RuntimeState) -> str:
    """Return the deterministic digest of the complete headless RuntimeState."""
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    return replay_value_sha256(state)


class ReplayStep:
    """One callback invocation and its deterministic before/after evidence."""

    __slots__ = (
        "index",
        "label",
        "inputs",
        "before_state_sha256",
        "after_state_sha256",
        "result",
        "events",
        "error",
    )

    def __init__(
        self,
        *,
        index: int,
        label: str,
        inputs: object,
        before_state_sha256: str,
        after_state_sha256: str,
        result: object,
        events: object,
        error: object,
    ) -> None:
        self.index = index
        self.label = label
        self.inputs = inputs
        self.before_state_sha256 = before_state_sha256
        self.after_state_sha256 = after_state_sha256
        self.result = result
        self.events = events
        self.error = error

    def to_record(self) -> dict[str, object]:
        return {
            "schema": REPLAY_SCHEMA,
            "step": self.index,
            "label": self.label,
            "inputs": self.inputs,
            "before_state_sha256": self.before_state_sha256,
            "after_state_sha256": self.after_state_sha256,
            "result": self.result,
            "events": self.events,
            "error": self.error,
        }


class DeterministicReplayRecorder:
    """Record deterministic callback steps without owning runtime scheduling."""

    def __init__(
        self,
        state: RuntimeState,
        *,
        metadata: Mapping[str, object] | None = None,
    ) -> None:
        if not isinstance(state, RuntimeState):
            raise ValueError("state must be a RuntimeState")
        if metadata is not None and not isinstance(metadata, Mapping):
            raise ValueError("metadata must be a mapping or None")
        self._state = state
        self._metadata = canonicalize_replay_value(
            {} if metadata is None else metadata,
            path="$.metadata",
        )
        self._initial_state_sha256 = runtime_state_sha256(state)
        self._steps: list[ReplayStep] = []

    @property
    def initial_state_sha256(self) -> str:
        return self._initial_state_sha256

    @property
    def final_state_sha256(self) -> str:
        return runtime_state_sha256(self._state)

    @property
    def steps(self) -> tuple[ReplayStep, ...]:
        return tuple(self._steps)

    def record_step(
        self,
        label: str,
        inputs: object,
        callback: Callable[[], T],
    ) -> T:
        """Run and record one callback; re-raise failures after recording them."""
        if not isinstance(label, str) or not label.strip():
            raise ValueError("replay step label must be a non-empty string")
        if not callable(callback):
            raise ValueError("replay step callback must be callable")

        encoded_inputs = canonicalize_replay_value(inputs, path="$.inputs")
        before_digest = runtime_state_sha256(self._state)
        event_start = len(self._state.scene_events)

        result_value: object = None
        error_value: object = None
        callback_error: Exception | None = None
        result: T
        try:
            result = callback()
            result_value = canonicalize_replay_value(result, path="$.result")
        except Exception as exc:
            callback_error = exc
            error_value = {
                "type": _qualified_type(exc),
                "message": str(exc),
            }

        after_digest = runtime_state_sha256(self._state)
        emitted_events = canonicalize_replay_value(
            self._state.scene_events[event_start:],
            path="$.events",
        )
        self._steps.append(
            ReplayStep(
                index=len(self._steps),
                label=label,
                inputs=encoded_inputs,
                before_state_sha256=before_digest,
                after_state_sha256=after_digest,
                result=result_value,
                events=emitted_events,
                error=error_value,
            )
        )

        if callback_error is not None:
            raise callback_error
        return result

    def to_jsonl(self) -> str:
        """Serialize a replay header and its steps as stable JSON Lines."""
        header = {
            "schema": REPLAY_SCHEMA,
            "record": "header",
            "metadata": self._metadata,
            "initial_state_sha256": self._initial_state_sha256,
            "final_state_sha256": self.final_state_sha256,
            "step_count": len(self._steps),
        }
        records = [header, *(step.to_record() for step in self._steps)]
        return "".join(f"{_json_text(record)}\n" for record in records)
