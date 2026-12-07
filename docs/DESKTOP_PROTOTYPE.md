# Stage01 desktop prototype

This is the first Windows/Linux UI slice of the portable runtime. It is a real Tkinter desktop window over the platform-neutral runtime, not a rendered capture or a mock map.

## Run

Use Python 3.10 or later. Tkinter is included in most Windows Python installations. On Linux, install the distribution's python3-tk package if it is not present.

Keep the original game data outside the repository. Point the prototype at the already extracted original files:

    python -m tools.desktop_prototype --scenario /path/to/Stage01.isn --map /path/to/Stage01.fd

A decoded UTF-8 Stage01 scenario can be supplied instead of the encrypted .isn file.

## Included in this slice

- Decrypts and parses the supplied original Stage01 scenario when given .isn.
- Executes the real opening section and runs the native-derived scheduler to the first player-controlled Unit.
- Loads the original 30×30 .fd map and native field-type grid.
- Displays terrain cells and the original starting Unit positions; the terrain colors are an explicitly temporary palette because the supplied archive does not contain the referenced art payloads.
- Shows Unit/Pilot, coordinates, HP and EN in the side panel.
- Highlights cells returned by the existing native-derived mobility map.
- Clicking a reachable cell calls the existing player commandMove callback and applies its recovered backpointer route; it does not interpolate a fake straight-line path.
- The end-turn button calls the existing player finish-turn callback, turn accounting, result preparation, user-touch signal and final event flush.

## Not included yet

This is not a complete game or mission. The current UI stops after the first player's turn. The following still need integration into the live desktop loop: NPC-turn execution and its ordinary action policy, battle/area-action screens, dialogue and menus, original graphics, animation/audio, save/load, and Windows/Linux packaging and runtime validation. No proprietary scenario, map, executable, or extracted media is committed.
