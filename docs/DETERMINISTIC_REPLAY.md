# Deterministic headless replay logs

The headless core now exposes a versioned JSONL recorder in
`tools/deterministic_replay.py`.

## Record format

Each log starts with one header record:

- schema identifier: `eustrath-headless-replay/v1`
- optional canonicalized run metadata
- SHA-256 of the initial and final complete `RuntimeState`
- number of recorded callback steps

Each subsequent record captures one explicitly invoked callback:

- stable step index and label
- explicit input values supplied to that callback
- complete runtime-state SHA-256 before and after the callback
- callback result, canonicalized for JSON
- only the newly appended `scene_events` for that step
- exception type and message, when the callback fails

A failed callback is logged and its original exception is re-raised. The recorder
does not catch up or fabricate later callbacks.

## Canonical state representation

`canonicalize_replay_value` preserves dataclass field order and list/tuple
order. Mapping keys and set members are sorted by canonical JSON. Tuples, sets,
bytes, enum values, and dataclasses carry explicit type markers. Floats use
`float.hex()` so hashes reflect the exact stored binary value. Unsupported
objects fail closed; an unstable `repr()` is never used as a fallback.

The log is deterministic for the same initial state, callback inputs and
callback outcomes. It does not generate dice or random seeds, start worker
threads, render UI, or reproduce real blocking waits. Any random values used by
a scenario must still be provided explicitly to the underlying runtime API.

## Example

```python
from tools.deterministic_replay import DeterministicReplayRecorder

recorder = DeterministicReplayRecorder(
    runtime.state,
    metadata={
        "scenario": "Stage01 event lifecycle",
        "source_sha256": scenario_source_sha256,
    },
)
recorder.record_step(
    "register-startup-events",
    {"section": "1"},
    lambda: runtime.execute_section(document, "1"),
)
recorder.record_step(
    "destroy-unpiloted-enemy",
    {"unit": "Scout-1"},
    lambda: runtime.killed_unit("Scout-1"),
)
jsonl_text = recorder.to_jsonl()
```

The caller decides where the returned text is saved; the recorder itself does
not perform file I/O.

## First regression slice

`tests/test_deterministic_replay.py` records a compact Stage01-shaped
event-lifecycle regression fixture in five explicit steps. It mirrors the
relevant destroyed-enemy and fixed-timer event patterns; it does **not** load
the original encrypted `Stage01.isn` or claim an original-data mission replay:

1. Register the `any-enemy isdestroyed` and `timeelapsed` events.
2. Destroy the unpiloted enemy Scout-1.
3. Flush events and dispatch the conditional branch to section 2.
4. Collect the fixed time delta of 100 ticks.
5. Flush events and dispatch section 7.

The test runs this slice twice from independently constructed states and
requires byte-identical JSONL output and identical final state hashes. It also
checks mapping/set ordering, preservation of native list order, unsupported
object rejection, and fail-closed exception recording.

This is a synthetic deterministic event fixture, not a replay of the original
encrypted `Stage01.isn`, and not a complete Stage01 mission replay. The
separate opt-in original-archive test still provides the original-data startup
and map validation; public CI skips it because the archive is not present on
the runner. The mission exit condition remains: run an entire early mission
from original startup data to a verified win or loss with deterministic state
transitions.
