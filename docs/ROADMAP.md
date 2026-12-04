# Reconstruction roadmap

## Stage 0 — preserve and characterize the evidence

- [x] Inventory the supplied archive.
- [x] Identify the original executable architecture and linked Apple frameworks.
- [x] Decode the scenario set in the investigation workspace.
- [x] Reproduce `.isn` decryption from the original executable's key and block behavior.
- [x] Validate the field-map shape and tile alphabet.
- [x] Inventory NIB names and external asset references.
- [ ] Record hashes and provenance for every investigated input file.

**Exit condition:** a clean checkout can inspect original map inputs and independently decode scenario files using a documented, tested implementation.

## Stage 1 — formalize the data formats

- [ ] Specify `.fd` token semantics without guessing unknown tile meanings.
- [ ] Specify `.isn` lexical rules, sections, directives, expressions, and references.
- [ ] Build a parser that reports source locations and preserves unknown directives.
- [ ] Build an asset-reference index from NIBs and scenario metadata.
- [ ] Add synthetic fixtures for valid and invalid inputs.

**Exit condition:** parsers are deterministic, tested, and do not require the original iOS frameworks.

## Stage 2 — reconstruct the headless game core

- [ ] Model map cells, units, pilots, equipment, teams, and stage state.
- [ ] Implement scenario section scheduling and event triggers.
- [ ] Reconstruct movement/pathfinding and terrain constraints.
- [ ] Reconstruct combat resolution, turn order, and battle state transitions.
- [ ] Add deterministic replay logs and regression tests for known scenario slices.

**Exit condition:** at least one small scenario slice can run headlessly with deterministic state transitions.

## Stage 3 — desktop prototype

- [ ] Choose rendering and audio backends based on the recovered requirements.
- [ ] Add keyboard, mouse, and controller input.
- [ ] Render maps, units, menus, dialogue, and battle effects.
- [ ] Add save/load with a versioned portable save format.
- [ ] Build and test on Windows and Linux.

**Exit condition:** a playable desktop prototype that runs a complete early mission, with missing original art/audio clearly marked.

## Stage 4 — Android

- [ ] Add Android lifecycle, filesystem, audio, and input adapters.
- [ ] Add touch controls and scalable UI layout.
- [ ] Reuse the same game core and content pipeline.
- [ ] Validate suspend/resume, save integrity, and device performance.

**Exit condition:** the desktop-tested mission runs on Android without a separate gameplay implementation.
