# Native desktop client — C++17 / SDL3

The repository now contains a native C++17 desktop executable target named `Eustrath`. Python remains the analysis, extraction, test-fixture, and headless reference toolchain. It is not embedded in the game executable and Tkinter is not the shipping UI.

## Build

CMake 3.21+ and a C++17 compiler are required. When SDL3 is not already available as a CMake package, CMake fetches the pinned SDL3 release.

    cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
    cmake --build build --config Release
    ctest --test-dir build -C Release --output-on-failure

The GitHub Actions workflow `.github/workflows/build-native.yml` is configured to build Windows x64 and Linux x64 and publish platform archives. **The current Actions runs have failed at runner startup before any job was created; they are not compile failures, but they also do not validate the build.**

## Run with original files

Keep the commercial game data outside the repository. Supply the original encrypted scenario and matching field map:

    Eustrath.exe --scenario C:\GameData\Stage01.isn --map C:\GameData\Stage01.fd

On Linux:

    ./Eustrath --scenario /path/to/Stage01.isn --map /path/to/Stage01.fd

The native DES implementation decrypts full 8-byte blocks and preserves the original 1–7-byte tail unchanged. Plain UTF-8 scenario text is also accepted for development.

## Implemented native opening slice

- Parses the scenario header and the matching rectangular `.fd` map.
- Executes the evidence-backed Stage01 section-1 setup subset: two `#join`, eight `#mount`, ten `#set`, eight `#appear`, one ignition effect request, six `#when` registrations, and two `#endchat` markers.
- Builds 8 Unit instances and 9 Pilot instances, including separate Pilot objects for the four `Scout-1`…`Scout-4` mounts.
- Resolves all starting UnitInfo model names; applies coordinates, faction, level-derived HP/EN, `will`, `actcount`, attack preference, movement pattern, boss relation, and the stored Fire Jewel.
- Opens an SDL3 window, requesting SDL's OpenGL renderer and falling back to SDL's default renderer if OpenGL is unavailable.
- Draws the actual field-map grid and diagnostic faction markers at the scenario Unit positions. The markers are inspection aids, not original sprites or replacement art.
- Hovering/selecting a cell exposes its tile code and, when occupied, Unit/Pilot, HP/EN, Will, action gauge, and faction in the window title.
- Supports zoom via mouse wheel or `+` / `-`, panning via arrow keys, and exit via `Esc`.

## Verification

The native core has a focused C++ test executable for the DES known-answer vector, preservation of the partial-block tail, `.fd` validation, annotated section markers, and synthetic startup setup.

A separate local smoke harness was compiled with GCC 14.2.0 using `-std=c++17 -Wall -Wextra -Wpedantic -Werror`. It loaded the **actual user-supplied encrypted `Stage01.isn`** and matching `Stage01.fd` extracted from `Eustrath HD.7z`; the native DES and opening-setup code reported:

    Native DES + original Stage01 OK: units=8 live=8 pilots=9 events=6 commands=37 map=30x30

The original-data assertions checked Huben's (11,22) placement, level-derived stats, Will and action gauge; PyroKnight's (23,10) placement, AI settings and Fire Jewel; Scout's mechanical HP rule; all 8 live Units; 9 Pilot instances; six events; and the 30×30 map.

**Limit of this local smoke test:** it compiled the native DES, field-map and Stage01 setup sources with a small local scenario-validator stub. It did not build the full CMake/SDL3 window target or run the full CTest executable.

## Explicit limits

This is a native executable source milestone, not yet a playable mission. The current SDL client does not yet execute subsequent sections, player movement commands, turn scheduling, NPC AI, combat, dialogue, save/load, original art/audio, or stage transitions. Android and complete mission integration remain future work.

The original commercial files and extracted media are not committed. The old Tkinter prototype is retained only as a research/debugging adapter over the Python reference runtime.
