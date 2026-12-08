# Legacy Python desktop prototype

This Tkinter window is retained only as a temporary research/debugging adapter over the Python headless runtime. It is not the shipping client and is not the architecture for the port.

The native desktop target is the C++17/SDL3 executable described in [NATIVE_CLIENT.md](NATIVE_CLIENT.md), built from the repository root with CMake.

## Run the research adapter

Python 3.10+ is required. Tkinter is included in most Windows Python installations; on Linux install the distribution's `python3-tk` package if it is absent.

    python -m tools.desktop_prototype --scenario /path/to/Stage01.isn --map /path/to/Stage01.fd

It loads the supplied Stage01 scenario and map, executes the evidence-backed Python setup/runtime subset, and offers a temporary inspection view of the first player turn.

## Why this remains separate

The Python code is useful as a reference implementation while native C++ behavior is ported and compared against the recovered ARMv7 control flow. It is not embedded in the native executable and should not be expanded into the production game UI. Original graphics, audio, combat screens, full NPC/player loop, save/load, and packaged game assets are not provided by this prototype.
