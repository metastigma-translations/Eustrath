# Native desktop client — C++17 / SDL3

The repository contains a native C++17 desktop executable named Eustrath. Python remains the analysis, extraction and headless reference toolchain; it is not embedded in the game executable. Tkinter is not the shipping UI.

## Build

CMake 3.21+ and a C++17 compiler are required. When compatible packages are not already installed, CMake fetches pinned SDL3 3.4.0 and SDL3_image 3.2.4. The fetched SDL build explicitly enables Vulkan and OpenGL; on Windows it also explicitly enables Direct3D 9, 11 and 12. **Vulkan is the application's default renderer.** Select another backend explicitly with `--renderer opengl` or `--renderer direct3d`; Direct3D tries 12, then 11, then 9. There is no automatic switch to a different backend if the selected one fails: the error lists the renderer drivers available in that SDL build. A working Vulkan loader/driver is required when using the default. Windows uses the system Media Foundation AAC decoder and statically links the MSVC runtime (`/MT`), so the packaged executable does not require the separate Visual C++ Redistributable DLLs. Linux requires FFmpeg development packages (`libavformat`, `libavcodec`, `libavutil`, `libswresample`) for AAC-in-M4A decoding. These are the current native client's decoder choices, not a verified property of the original soundtrack: the original Mach-O proves the `.m4a` resource extension, but the original audio payloads are absent, so their internal codec (AAC vs. ALAC or another supported M4A codec) is not established.

    cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
    cmake --build build --config Release
    ctest --test-dir build -C Release --output-on-failure

The PR CI builds Windows x64 and Linux x64. Linux CTest runs the core tests and `Eustrath --startup-smoke-test`; this creates a hidden SDL window and verifies that the default Vulkan renderer initializes, then exits before loading game resources. Linux then runs the same startup probe with the explicit OpenGL backend under Xvfb/Mesa. The standard GitHub-hosted Windows runner currently lacks a Vulkan implementation of `VK_KHR_surface`, so Windows CI does not launch the Vulkan default there; it runs the core tests, smoke-tests the explicit Direct3D backend, and audits the installed PE imports. Thus CI exercises Vulkan on Linux, OpenGL on Linux, and Direct3D on Windows without requiring proprietary assets. CI packages only the executable. No game textures, music, or other copyrighted game resources are copied into the build or install package.

## Run

The application can start without command-line arguments; the default renderer is Vulkan. Use `Eustrath.exe --renderer opengl` to select OpenGL, or `Eustrath.exe --renderer direct3d` to select the Windows Direct3D backend family. A smoke test can target the same backends, for example `Eustrath.exe --startup-smoke-test --renderer opengl`. A normal launch requires the original title-screen PNGs supplied separately by the user; keep those files outside the repository and place them in one of the searched resource folders beside the executable or in the working directory. Keep the original encrypted scenario and matching field map next to the executable:

    Eustrath/
    ├── Eustrath.exe
    ├── Stage01.isn
    └── Stage01.fd

The automatic lookup also checks GameData, Data, data, scenarios and maps beside the executable and in the current working directory. Stage01.isn and Stage01.fd can be in separate scenarios and maps folders.

Explicit paths remain supported:

    Eustrath.exe --renderer vulkan --scenario C:\GameData\Stage01.isn --map C:\GameData\Stage01.fd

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

The supplied archive contains TitleScreen.nib, OpeningScreen.nib, AboutPanel.nib, the Russian Opening.txt and About.html. The client now loads Opening.txt and About.html automatically when they are extracted beside Eustrath or into Resources, Assets, Data or GameData. The original title PNG payloads are not in the supplied archive and are not distributed by this repository. The native client looks for the exact TitleScreen.nib names: `Title_Background.png`, `Title_Start_Normal.png`, `Title_Start_Highlighted.png`, `Title_Continue_Normal.png`, `Title_Continue_Highlighted.png`, `Title_Option_Normal.png`, `Title_Option_Highlighted.png`, `Title_About_Normal.png` and `Title_About_Highlighted.png`. Keep your own legally obtained copies outside Git, in `Resources/`, `Assets/`, `Data/`, `GameData/`, `Textures/`, `Texture/`, `Images/`, `UI/`, or beside the executable. CMake does not copy these directories or files into the build/install package. Every one of the nine files must exist and decode successfully for a normal title-screen launch; otherwise startup stops and prints the exact missing/unreadable filenames. There is no geometric replacement menu. Controls with no image name in the original nib (Test Battle and the desktop Exit item) remain caption-only rather than receiving fabricated button panels.

Background music follows the original Mach-O resource lookup: the scenario header `#bgm: N` supplies the identifier, and the original SoundManager requests `Music_N.m4a` (prefix `Music_`, extension `.m4a`). Named scenario sound effects use `<name>.wav` via the original `SoundManager.soundDataNamed:` path. The reconstructed call chains and exact CFString constants are documented in [MEDIA_RESOURCE_FORMAT.md](MEDIA_RESOURCE_FORMAT.md). The native client uses that exact identifier from the loaded scenario and looks for the exact M4A resource beside the executable or in Resources, Assets, Data, GameData, Music, BGM or Audio. Stage01's recovered original header is `#bgm: 08`, so its requested file is `Music_08.m4a`. Windows decodes AAC with Media Foundation; Linux decodes it with FFmpeg. The soundtrack itself is absent from the supplied archive, so actual playback cannot be exercised until the original M4A is supplied; compatibility with the current AAC decoder remains conditional on that file actually containing AAC. No invented menu music filename is used.

## Implemented Stage01 map slice

- Parses the scenario header and the matching rectangular .fd map.
- Executes the evidence-backed Stage01 section-1 subset: 2 #join, 8 #mount, 10 #set, 8 #appear, one ignition effect request, 6 #when registrations, and 2 #endchat markers.
- Builds 8 Unit instances and 9 Pilot instances, including separate Pilot objects for the four Scout mounts.
- Resolves all starting UnitInfo model names; applies coordinates, factions, level-derived HP/EN, will, actcount, attack preference, movement pattern, boss relation and stored Fire Jewel.
- Resolves all 37 original field codes to native fieldType IDs and Walk/Hover/Fly movement costs.
- Implements the recovered mobility expansion: four cardinal directions, direction-dependent expansion order, PointQueue priority/tie behavior, occupied-cell cost 36, and backpointer path reconstruction.
- Identifies Huben Draknir as the first player-controlled Unit in Stage01's appearance order. The SDL window highlights reachable unoccupied cells; the title reports remaining mobility when hovering a reachable cell.
- A left click on an available cell commits one logical movement route and outlines the traversed cells. The movement action is one-shot in the current slice.
- The SDL window explicitly requests the Vulkan renderer and fails with the Vulkan initialization error if that backend cannot be created. It never switches to OpenGL or Direct3D. Faction markers are diagnostic inspection markers, not original sprites or replacement art.
- Map inspection, zoom via mouse wheel or + / -, and panning via arrow keys remain available.

## Verification and limits

The native CTest suite covers the DES known-answer vector, the unchanged short tail, field-code/cost lookup, rectangular map validation, annotated section markers, synthetic Stage01 setup, mobility scores, occupied-cell cost 36, backpointer route order, and a real SDL application startup smoke test.

This is not yet a playable mission. The native client still lacks the complete findNextActiveUnit turn scheduler, end-turn/NPC phase, subsequent scenario sections, player attacks and abilities, full combat/UI animation, dialogue beyond the opening story, save/load, original unit sprites, soundtrack assets and stage transitions. Android and complete mission integration remain future work.

The original commercial files and extracted media are not committed. Keep them outside the repository and pass their paths at runtime when they are not stored in the standard auto-detected locations.
