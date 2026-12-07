# Native desktop client — C++17 / SDL3

The repository contains a native C++17 desktop executable named Eustrath. Python remains the analysis, extraction and headless reference toolchain; it is not embedded in the game executable. Tkinter is not the shipping UI.

## Build

CMake 3.21+ and a C++17 compiler are required. If SDL3 is not already available as a CMake package, CMake fetches the pinned SDL3 release.

    cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
    cmake --build build --config Release
    ctest --test-dir build -C Release --output-on-failure

The PR CI builds Windows x64 and Linux x64. The preceding verified desktop build passed CMake Configure, Build, CTest, Install, Archive and Upload on both platforms. The title-menu changes are being validated on the current PR head.

## Run

The application can start without command-line arguments. Keep the original encrypted scenario and matching field map next to the executable:

    Eustrath.exe
    ├── Eustrath.exe
    ├── Stage01.isn
    └── Stage01.fd

The automatic lookup also checks GameData, Data, data, scenarios and maps beside the executable and in the current working directory. Stage01.isn and Stage01.fd can be in separate scenarios and maps folders.

Explicit paths remain supported:

    Eustrath.exe --scenario C:\GameData\Stage01.isn --map C:\GameData\Stage01.fd

On Linux:

    ./Eustrath --scenario /path/to/Stage01.isn --map /path/to/Stage01.fd

The native DES implementation decrypts full 8-byte blocks and preserves the original 1–7-byte tail unchanged. Plain UTF-8 scenario text is also accepted for development.

## Native opening flow

The application now starts at a title screen rather than immediately opening the map:

1. Title — New Game, Continue, Options, About, Test Battle and Exit. The original TitleScreen.nib contains the corresponding Start / Continue / Option / About / Test controls and action selectors.
2. Stage selection — New Game opens the Stage01 selection screen. It reports whether the paired scenario and map files were found.
3. Opening story — after loading Stage01, the client displays the Russian Opening.txt story text in three pages, with Next / Back controls.
4. Field map — the existing SDL map view opens after the final story page. Esc returns to the preceding menu; F11 toggles fullscreen.

Continue and Test Battle are visibly disabled in the title menu because save/load and a separate test-battle flow have not been implemented. Options currently expose fullscreen mode only.

The supplied archive contains the UIKit TitleScreen.nib and OpeningScreen.nib layout metadata and the Russian Opening.txt. The NIBs reference background and button PNG files, but those PNG resources are not present in the supplied archive. Therefore the current title, menu buttons and opening layout are a native SDL reconstruction with an embedded pixel font; they are not the original artwork and the UIKit NIB files are not loaded by SDL.

## Implemented Stage01 map slice

- Parses the scenario header and the matching rectangular .fd map.
- Executes the evidence-backed Stage01 section-1 subset: 2 #join, 8 #mount, 10 #set, 8 #appear, one ignition effect request, 6 #when registrations, and 2 #endchat markers.
- Builds 8 Unit instances and 9 Pilot instances, including separate Pilot objects for the four Scout mounts.
- Resolves all starting UnitInfo model names; applies coordinates, factions, level-derived HP/EN, will, actcount, attack preference, movement pattern, boss relation and stored Fire Jewel.
- Resolves all 37 original field codes to native fieldType IDs and Walk/Hover/Fly movement costs.
- Implements the recovered mobility expansion: four cardinal directions, direction-dependent expansion order, PointQueue priority/tie behavior, occupied-cell cost 36, and backpointer path reconstruction.
- Identifies Huben Draknir as the first player-controlled Unit in Stage01's appearance order. The SDL window highlights reachable unoccupied cells; the title reports remaining mobility when hovering a reachable cell.
- A left click on an available cell commits one logical movement route and outlines the traversed cells. The movement action is one-shot in the current slice.
- The SDL window requests its OpenGL renderer and falls back to SDL's default renderer if OpenGL is unavailable. Faction markers are diagnostic inspection markers, not original sprites or replacement art.
- Map inspection, zoom via mouse wheel or + / -, and panning via arrow keys remain available.

## Verification and limits

The native CTest executable covers the DES known-answer vector, the unchanged short tail, field-code/cost lookup, rectangular map validation, annotated section markers, synthetic Stage01 setup, mobility scores, occupied-cell cost 36 and backpointer route order.

This is not yet a playable mission. The native client still lacks the complete findNextActiveUnit turn scheduler, end-turn/NPC phase, subsequent scenario sections, player attacks and abilities, full combat/UI animation, dialogue beyond the opening story, save/load, original sprites/backgrounds/audio and stage transitions. Android and complete mission integration remain future work.

The original commercial files and extracted media are not committed. Keep them outside the repository and pass their paths at runtime when they are not stored in the standard auto-detected locations.
