# Native desktop client — first C++ milestone

The repository now has a native C++17 desktop executable target named `Eustrath`. Python remains the research, extraction, and reference-runtime toolchain; it is not embedded in the game executable.

## Build

CMake fetches the pinned SDL3 release when no SDL3 CMake package is installed.

    cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
    cmake --build build --config Release
    ctest --test-dir build -C Release --output-on-failure

The GitHub Actions workflow builds Windows x64 and Linux x64 and publishes one archive per platform.

## Run with original files

Keep the commercial game data outside the repository. Supply the original encrypted scenario and matching field map:

    Eustrath.exe --scenario /path/to/Stage01.isn --map /path/to/Stage01.fd

On Linux the executable is named `Eustrath`:

    ./Eustrath --scenario /path/to/Stage01.isn --map /path/to/Stage01.fd

The native core decrypts `.isn` data with the recovered DES key and original block/tail behavior, checks balanced scenario section markers (including their observed trailing semicolon annotations) and requires a complete section `1`, then parses the `.fd` grid. Plain UTF-8 scenario text is also accepted for development.

## What this milestone does

- Opens a real SDL3 desktop window, requesting SDL's OpenGL renderer and falling back to SDL's default renderer if OpenGL is unavailable.
- Draws the actual `.fd` grid as a neutral diagnostic grid. It deliberately does not invent terrain artwork, tile colors, Unit sprites, or battle visuals.
- Supports map inspection by hovering/selecting cells; the window title reports the selected coordinate and original two-character tile code.
- Supports zoom with the mouse wheel or `+` / `-`, panning with arrow keys, and exit with `Esc`.
- Keeps scenario decryption, section inspection, and map parsing in a platform-neutral C++ library with unit tests.

## Explicit limits

This is a native executable and a first data/rendering slice, not yet a playable mission. It does not currently instantiate Stage01 Units, interpret gameplay commands, run turns or combat, render original art, play audio, or save/load. Those systems must be ported from the evidence-backed research code into the native core in later milestones. The original archive/media is not committed; the user supplies local paths at runtime.

The old Tkinter prototype and Python headless runtime remain available as research/reference tooling while native gameplay is brought across incrementally.
