# Native desktop client — C++17 / SDL3

The repository contains a native C++17 desktop executable named `Eustrath`. Python remains the analysis, extraction and headless reference toolchain; it is not embedded in the game executable. Tkinter is not the shipping UI.

## Build from source

CMake 3.21+ and a C++17 compiler are required. If SDL3 is not already available as a CMake package, CMake fetches the pinned SDL3 release.

    cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
    cmake --build build --config Release
    ctest --test-dir build -C Release --output-on-failure

The GitHub Actions workflow builds Windows x64 and Linux x64. For the code head `b1c8daa9f2803267a2a1f577d0ef7c6cd0fd8fcf`, both platform jobs completed successfully: Configure, Build, Test native core, Install package, Archive and Upload artifact all passed.

## Run with original files

Keep the commercial game data outside the repository. Supply the original encrypted scenario and matching field map:

    Eustrath.exe --scenario C:\GameData\Stage01.isn --map C:\GameData\Stage01.fd

On Linux:

    ./Eustrath --scenario /path/to/Stage01.isn --map /path/to/Stage01.fd

The native DES implementation decrypts full 8-byte blocks and preserves the original 1–7-byte tail unchanged. Plain UTF-8 scenario text is also accepted for development.

## Implemented native opening and movement slice

- Parses the scenario header and the matching rectangular `.fd` map.
- Executes the evidence-backed Stage01 section-1 subset: 2 `#join`, 8 `#mount`, 10 `#set`, 8 `#appear`, one ignition effect request, 6 `#when` registrations, and 2 `#endchat` markers.
- Builds 8 Unit instances and 9 Pilot instances, including separate Pilot objects for the four Scout mounts.
- Resolves all starting UnitInfo model names; applies coordinates, factions, level-derived HP/EN, `will`, `actcount`, attack preference, movement pattern, boss relation and stored Fire Jewel.
- Resolves all 37 original field codes to native fieldType IDs and Walk/Hover/Fly movement costs.
- Implements the recovered mobility expansion: four cardinal directions, direction-dependent expansion order, PointQueue priority/tie behavior, occupied-cell cost 36, and backpointer path reconstruction.
- Resolves Unit mobility from base mobility, upgrade and boss delegation; resolves Walk/Hover/Fly from UnitInfo plus the verified boss movement-type override.
- Identifies Huben Draknir as the first player-controlled Unit in Stage01's appearance order. The SDL window highlights reachable unoccupied cells; the title reports remaining mobility when hovering a reachable cell.
- A left click on an available cell commits one logical movement route and outlines the traversed cells. The movement action is one-shot in this current slice.
- The SDL window requests SDL's OpenGL renderer and falls back to SDL's default renderer if OpenGL is unavailable. Faction markers are diagnostic inspection markers, not original sprites or replacement art.
- Supports map inspection, zoom via mouse wheel or `+` / `-`, panning via arrow keys, and exit via `Esc`.

## Verification and packages

The native CTest executable covers the DES known-answer vector, the unchanged short tail, field-code/cost lookup, rectangular map validation, annotated section markers, synthetic Stage01 setup, mobility scores, occupied-cell cost 36, and backpointer route order.

The original supplied encrypted `Stage01.isn` and matching `Stage01.fd` were also tested through a local C++ smoke harness. It reported 8 Units, 9 Pilots, 6 events, 37 opening commands, a 30×30 map, Huben mobility 6 / Walk, and a 6-step move to (11,16). The local harness used a small scenario-structure stub; it is supplementary to, not a replacement for, the full CI build.

A Linux package was additionally launched with SDL's dummy video driver and software renderer using the original Stage01 files. The process reached the interactive loop and reported 62 reachable cells for Huben. The command was stopped after the smoke window remained running. The Windows build was verified by CI and inspected as a PE32+ x86-64 GUI executable; it was not run on a Windows desktop in this environment.

## Explicit limits

This is not yet a playable mission. The SDL client currently performs only one logical move for the first player-controlled Unit in the opening appearance list; it does not yet execute the native `findNextActiveUnit` scheduler, end-turn progression, NPC phase, subsequent scenario sections, attacks/abilities, combat, dialogue, save/load, original art/audio, or stage transitions. It has no original sprite or animation assets. Android and complete mission integration remain future work.

The original commercial files and extracted media are not committed. The old Tkinter prototype is retained only as a research/debugging adapter over the Python reference runtime.
