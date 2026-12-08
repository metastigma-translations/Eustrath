"""Tk desktop shell for the first native Stage01 map/movement slice.

This is deliberately a thin UI adapter: scenario setup, turn selection,
movement reachability, backpointer routing and finish-turn accounting remain
owned by the existing platform-neutral runtime.
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tools.eustrath_des import decrypt_scenario_bytes
from tools.headless_runtime import HeadlessScenarioRuntime
from tools.scenario_parser import ScenarioDocument, parse_scenario
from tools.validate_maps import FieldTypeGrid, parse_field_type_grid


# Temporary readable terrain palette until the original image payloads are
# available. These colors group native terrain categories; they are not art.
UI_FONT = "TkDefaultFont"
MONO_FONT = "TkFixedFont"


TERRAIN_COLORS: dict[str, str] = {
    "nl": "#18232b", "--": "#18232b",
    "pl": "#829568", "rd": "#a69a73", "wd": "#71845a",
    "hl": "#9ba574", "wo": "#52734d", "fr": "#42674a",
    "ff": "#405a4f", "fg": "#71817a", "fm": "#a2a46f",
    "fa": "#998b67", "rp": "#887c66", "bd": "#9a958a",
    "ob": "#777d7b", "rk": "#817d73", "pt": "#756e65",
    "l1": "#628f9d", "l2": "#47798d", "l3": "#365f78",
    "r1": "#5c8d9b", "r2": "#477d91", "ws": "#6e9a9e",
    "ic": "#a6c4c6", "s1": "#b0b9b0", "s2": "#d2d7d0",
    "v1": "#9ea89d", "v2": "#7f8d8a", "m1": "#8d927f",
    "m2": "#757d75", "cr": "#746e65", "cf": "#555b5a",
    "sp": "#9a967b", "w1": "#71816c", "w2": "#526c61",
    "ds": "#b09a70", "op": "#9380a2",
}


@dataclass
class DesktopSession:
    runtime: HeadlessScenarioRuntime
    document: ScenarioDocument
    field_grid: FieldTypeGrid
    tile_rows: tuple[tuple[str, ...], ...]
    scenario_path: Path
    map_path: Path

    @property
    def state(self):
        return self.runtime.state

    @property
    def active_unit_name(self) -> str:
        name = self.state.stage.active_unit
        if not isinstance(name, str) or name not in self.state.units:
            raise RuntimeError("The runtime has no resolved active Unit")
        return name

    def mobility_for_active_unit(self):
        return self.runtime.calculate_unit_mobility_map(
            self.active_unit_name,
            self.field_grid.field_types,
            self.field_grid.width,
            self.field_grid.height,
        )

    def move_active_unit(self, x: int, y: int):
        from tools.player_action_callbacks import execute_focused_command_move
        from tools.runtime_state import Position

        return execute_focused_command_move(
            self.runtime,
            self.field_grid.field_types,
            self.field_grid.width,
            self.field_grid.height,
            Position(x, y),
        )

    def end_active_turn(self) -> None:
        from tools.player_action_callbacks import execute_focused_command_finish_turn

        command = execute_focused_command_finish_turn(self.state)
        if not command.turn_finished_condition_signaled:
            raise RuntimeError("The player turn did not signal turnFinishedCondition")
        finish = self.runtime.finish_turn_before_user_touch(self.document)
        if finish is None or not finish.completed:
            reason = None if finish is None else finish.unsupported_reason
            raise RuntimeError(f"finishTurn did not complete: {reason or 'no report'}")
        # The button press is the actual desktop user's touch event.
        self.runtime.signal_user_touch()
        presentation = self.runtime.finish_turn_presentation(self.document)
        if presentation is None or not presentation.event_flush.completed:
            raise RuntimeError("Turn-result presentation did not finish its event flush")


def parse_tile_rows(text: str, source: str = "<memory>") -> tuple[tuple[str, ...], ...]:
    """Return the original short tile codes in row-major display order."""
    rows = tuple(tuple(line.strip().split()) for line in text.splitlines() if line.strip())
    if not rows:
        raise ValueError(f"{source}: map contains no rows")
    width = len(rows[0])
    for number, row in enumerate(rows, start=1):
        if len(row) != width:
            raise ValueError(f"{source}:{number}: expected {width} cells, got {len(row)}")
        for token in row:
            if len(token) != 2 or not token.isascii() or not token.isalnum() and token != "--":
                raise ValueError(f"{source}:{number}: invalid tile code {token!r}")
    return rows


def load_desktop_session(scenario_path: Path, map_path: Path) -> DesktopSession:
    """Load original Stage01 data and stop at the first real player input edge."""
    scenario_path = scenario_path.expanduser().resolve()
    map_path = map_path.expanduser().resolve()
    if not scenario_path.is_file():
        raise FileNotFoundError(f"scenario file not found: {scenario_path}")
    if not map_path.is_file():
        raise FileNotFoundError(f"map file not found: {map_path}")

    scenario_bytes = scenario_path.read_bytes()
    if scenario_path.suffix.lower() == ".isn":
        scenario_text = decrypt_scenario_bytes(scenario_bytes).decode("utf-8", "strict")
    else:
        scenario_text = scenario_bytes.decode("utf-8", "strict")
    document = parse_scenario(scenario_text, str(scenario_path))
    if document.diagnostics:
        raise ValueError("scenario parse diagnostics: " + "; ".join(document.diagnostics))

    map_text = map_path.read_text(encoding="utf-8", errors="strict")
    tile_rows = parse_tile_rows(map_text, str(map_path))
    field_grid = parse_field_type_grid(map_text, str(map_path))
    if len(tile_rows) != field_grid.height or len(tile_rows[0]) != field_grid.width:
        raise ValueError("tile-code grid and native field-type grid dimensions disagree")

    runtime = HeadlessScenarioRuntime(map_directory=map_path.parent)
    opening = runtime.execute_section(document, "1")
    if opening.stopped_at is not None or opening.diagnostics:
        raise RuntimeError(
            f"Stage01 opening could not be executed: stopped_at={opening.stopped_at!r}; "
            f"diagnostics={opening.diagnostics!r}"
        )

    # Native new-game startup state before the scheduler chooses the first Unit.
    runtime.state.stage.is_resuming = False
    runtime.state.stage.is_game_over = False
    runtime.state.stage.stop_command = 0
    selection = runtime.find_next_active_unit()
    active = selection.active_unit
    if not isinstance(active, str) or active not in runtime.state.units:
        raise RuntimeError(f"scheduler selected an unresolved Unit: {active!r}")
    unit = runtime.state.units[active]
    pilot = runtime.state.pilots.get(unit.pilot_name) if unit.pilot_name else None
    if pilot is None or pilot.player_controlled is not True:
        raise RuntimeError(
            "The first scheduled Unit is not a resolved player-controlled Unit; "
            f"scheduler selected {active!r}"
        )
    turn = runtime.prepare_active_unit_turn(auto_play_mode=False)
    if turn.dispatch_selector != "startPlayerTurn":
        raise RuntimeError(f"expected startPlayerTurn, received {turn.dispatch_selector!r}")

    from tools.player_turn_handoff import execute_start_player_turn_handoff
    handoff = execute_start_player_turn_handoff(runtime.state, turn)
    if not handoff.input_callback_requested or handoff.input_action_executed:
        raise RuntimeError("native player-turn handoff did not stop at the input boundary")

    return DesktopSession(
        runtime=runtime,
        document=document,
        field_grid=field_grid,
        tile_rows=tile_rows,
        scenario_path=scenario_path,
        map_path=map_path,
    )


class EustrathDesktopApp:
    """Small Tk view for the verified Stage01 setup and player move path."""

    def __init__(self, session: DesktopSession, *, tile_size: int = 24) -> None:
        try:
            import tkinter as tk
            from tkinter import messagebox
        except ImportError as exc:  # pragma: no cover - platform dependent
            raise RuntimeError(
                "Tkinter is required. On Linux install the python3-tk system package."
            ) from exc
        self.tk = tk
        self.messagebox = messagebox
        self.session = session
        self.tile_size = tile_size
        self.mobility = session.mobility_for_active_unit()
        self.selected_unit = session.active_unit_name
        self.finished = False
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:  # pragma: no cover - display/server dependent
            raise RuntimeError(
                "A desktop display is required to open the prototype window. "
                "On Linux, start it from a graphical session and install python3-tk."
            ) from exc
        self.root.title("The War of Eustrath — Desktop Prototype")
        self.root.geometry("1120x820")
        self.root.minsize(900, 680)
        self.root.configure(bg="#1b2024")
        self._build_layout()
        self._draw_map()
        self._refresh_sidebar()

    def _build_layout(self) -> None:
        tk = self.tk
        header = tk.Frame(self.root, bg="#252d32", padx=16, pady=10)
        header.pack(fill="x")
        tk.Label(
            header, text="THE WAR OF EUSTRATH", bg="#252d32", fg="#e7e1d1",
            font=(UI_FONT, 17, "bold"),
        ).pack(side="left")
        tk.Label(
            header, text="STAGE 01  /  DESKTOP PROTOTYPE", bg="#252d32", fg="#9eb2ad",
            font=(UI_FONT, 9, "bold"),
        ).pack(side="right", padx=6)

        body = tk.Frame(self.root, bg="#1b2024", padx=12, pady=12)
        body.pack(fill="both", expand=True)
        map_frame = tk.Frame(body, bg="#10171b", bd=1, relief="sunken")
        map_frame.pack(side="left", fill="both", expand=True)
        width = self.session.field_grid.width * self.tile_size
        height = self.session.field_grid.height * self.tile_size
        self.canvas = tk.Canvas(
            map_frame, width=width, height=height, bg="#10171b",
            highlightthickness=0, scrollregion=(0, 0, width, height),
        )
        map_frame.grid_rowconfigure(0, weight=1)
        map_frame.grid_columnconfigure(0, weight=1)
        vertical_scroll = tk.Scrollbar(
            map_frame, orient="vertical", command=self.canvas.yview
        )
        horizontal_scroll = tk.Scrollbar(
            map_frame, orient="horizontal", command=self.canvas.xview
        )
        self.canvas.configure(
            xscrollcommand=horizontal_scroll.set,
            yscrollcommand=vertical_scroll.set,
        )
        self.canvas.grid(row=0, column=0, sticky="nsew")
        vertical_scroll.grid(row=0, column=1, sticky="ns")
        horizontal_scroll.grid(row=1, column=0, sticky="ew")
        self.canvas.bind("<Button-1>", self._on_map_click)

        side = tk.Frame(body, bg="#252d32", width=300, padx=14, pady=14)
        side.pack(side="right", fill="y", padx=(12, 0))
        side.pack_propagate(False)
        tk.Label(side, text="FIELD UNITS", bg="#252d32", fg="#dcd7ca", font=(UI_FONT, 11, "bold")).pack(anchor="w")
        self.unit_list = tk.Listbox(
            side, bg="#182126", fg="#e0e4df", selectbackground="#486a73",
            selectforeground="#ffffff", relief="flat", font=(UI_FONT, 10),
            activestyle="none", height=12,
        )
        self.unit_list.pack(fill="x", pady=(8, 14))
        self.unit_list.bind("<<ListboxSelect>>", self._on_unit_selected)
        tk.Label(side, text="SELECTED UNIT", bg="#252d32", fg="#9eb2ad", font=(UI_FONT, 8, "bold")).pack(anchor="w")
        self.details = tk.Label(
            side, text="", justify="left", anchor="nw", bg="#182126", fg="#e7e1d1",
            padx=10, pady=10, font=(MONO_FONT, 10), height=7,
        )
        self.details.pack(fill="x", pady=(6, 14))
        self.status = tk.StringVar(value="Choose a highlighted cell to move the active unit.")
        tk.Label(
            side, textvariable=self.status, wraplength=265, justify="left", anchor="nw",
            bg="#252d32", fg="#c5cfc9", font=(UI_FONT, 9),
        ).pack(fill="x", pady=(0, 12))
        self.finish_button = tk.Button(
            side, text="END PLAYER TURN", command=self._end_turn,
            bg="#b28d54", fg="#171b1d", activebackground="#d0ac72",
            relief="flat", font=(UI_FONT, 10, "bold"), padx=10, pady=9,
        )
        self.finish_button.pack(fill="x", side="bottom")
        tk.Label(
            side,
            text="First playable slice: original Stage01 setup, field map, unit selection and native player movement. The next AI phase and combat UI are not connected to this window yet.",
            bg="#252d32", fg="#9aa7a4", wraplength=265, justify="left",
            font=(UI_FONT, 8),
        ).pack(fill="x", side="bottom", pady=(12, 12))

        self.canvas.bind("<Configure>", lambda _event: self._draw_map())

    def _unit_color(self, unit_name: str) -> str:
        state = self.session.state
        unit = state.units[unit_name]
        pilot = state.pilots.get(unit.pilot_name) if unit.pilot_name else None
        if unit_name == self.session.active_unit_name:
            return "#f2d27b"
        if pilot is not None and pilot.faction == 0:
            return "#5fc6c2"
        return "#d97868"

    def _draw_map(self) -> None:
        c = self.canvas
        s = self.tile_size
        c.delete("all")
        rows = self.session.tile_rows
        reachable = set()
        if not self.finished and not self.session.state.stage.did_move:
            for y in range(self.session.field_grid.height):
                for x in range(self.session.field_grid.width):
                    if self.mobility.remaining_at((x, y)) > 0:
                        reachable.add((x, y))
        for y, row in enumerate(rows):
            for x, code in enumerate(row):
                x0, y0 = x * s, y * s
                color = TERRAIN_COLORS.get(code, "#666d68")
                c.create_rectangle(x0, y0, x0 + s, y0 + s, fill=color, outline="#28343a", width=1)
                if (x, y) in reachable:
                    c.create_rectangle(x0 + 2, y0 + 2, x0 + s - 2, y0 + s - 2, outline="#d9e8a4", width=1)
        for name in self.session.state.stage.map_units:
            unit = self.session.state.units.get(name)
            if unit is None or unit.cell_position is None:
                continue
            x, y = unit.cell_position.x, unit.cell_position.y
            x0, y0 = x * s, y * s
            color = self._unit_color(name)
            pad = max(3, s // 6)
            c.create_oval(x0 + pad, y0 + pad, x0 + s - pad, y0 + s - pad,
                          fill=color, outline="#10171b", width=1, tags=(f"unit:{name}",))
            initials = "".join(part[0] for part in name.replace("-", " ").split()[:2]).upper()
            c.create_text(x0 + s / 2, y0 + s / 2, text=initials[:2], fill="#182126",
                          font=(UI_FONT, 7, "bold"), tags=(f"unit:{name}",))
        active = self.session.state.units[self.session.active_unit_name]
        if active.cell_position is not None:
            x, y = active.cell_position.x, active.cell_position.y
            c.create_rectangle(x * s + 1, y * s + 1, (x + 1) * s - 1, (y + 1) * s - 1,
                               outline="#fff0ad", width=3)

    def _refresh_sidebar(self) -> None:
        tk = self.tk
        self.unit_list.delete(0, tk.END)
        for name in self.session.state.stage.live_units:
            unit = self.session.state.units[name]
            pos = unit.cell_position
            coord = "off-map" if pos is None else f"{pos.x:02d},{pos.y:02d}"
            prefix = "▶ " if name == self.session.active_unit_name else "  "
            self.unit_list.insert(tk.END, f"{prefix}{name}   [{coord}]")
        try:
            index = self.session.state.stage.live_units.index(self.selected_unit)
        except ValueError:
            index = 0
        self.unit_list.selection_clear(0, tk.END)
        self.unit_list.selection_set(index)
        self._show_unit_details(self.selected_unit)

    def _show_unit_details(self, name: str) -> None:
        unit = self.session.state.units[name]
        pilot = self.session.state.pilots.get(unit.pilot_name) if unit.pilot_name else None
        pos = unit.cell_position
        hp = "?" if unit.current_hp is None else str(unit.current_hp)
        max_hp = "?" if unit.base_stats.max_hp is None else str(unit.base_stats.max_hp)
        en = "?" if unit.current_energy is None else str(unit.current_energy)
        max_en = "?" if unit.base_stats.max_energy is None else str(unit.base_stats.max_energy)
        location = "—" if pos is None else f"({pos.x}, {pos.y})"
        self.details.configure(text=(
            f"Unit: {name}\nPilot: {pilot.name if pilot else '—'}\n"
            f"Cell: {location}\nHP: {hp} / {max_hp}\nEN: {en} / {max_en}\n"
            f"Faction: {pilot.faction if pilot else '—'}"
        ))

    def _on_unit_selected(self, _event: Any) -> None:
        selection = self.unit_list.curselection()
        if not selection:
            return
        self.selected_unit = self.session.state.stage.live_units[selection[0]]
        self._show_unit_details(self.selected_unit)
        if self.selected_unit != self.session.active_unit_name:
            self.status.set("Only the scheduler-selected player unit can act in this first desktop slice.")
        elif self.finished or self.session.state.stage.did_move:
            self.status.set("The active unit has already moved or its turn has ended.")
        else:
            self.status.set("Choose a highlighted destination cell on the map.")

    def _on_map_click(self, event: Any) -> None:
        if self.finished:
            return
        if self.selected_unit != self.session.active_unit_name:
            self.status.set("Select the active player unit first.")
            return
        x = int(self.canvas.canvasx(event.x) // self.tile_size)
        y = int(self.canvas.canvasy(event.y) // self.tile_size)
        if not (0 <= x < self.session.field_grid.width and 0 <= y < self.session.field_grid.height):
            return
        if self.session.state.stage.did_move:
            self.status.set("This unit has already used its move action. End the turn or restart the prototype.")
            return
        try:
            report = self.session.move_active_unit(x, y)
        except (ValueError, RuntimeError) as exc:
            self.status.set(f"Move rejected: {exc}")
            return
        if not report.reachable or not report.did_move:
            self.status.set(f"Cell ({x}, {y}) is not reachable with the active unit's current mobility.")
            return
        self.mobility = None
        self._draw_map()
        self._refresh_sidebar()
        path = " → ".join(f"({p.x},{p.y})" for p in report.movement_path)
        self.status.set(f"Moved {self.session.active_unit_name} to ({x}, {y}). Native route: {path}")

    def _end_turn(self) -> None:
        if self.finished:
            return
        try:
            self.session.end_active_turn()
        except (ValueError, RuntimeError) as exc:
            self.messagebox.showerror("Turn could not finish", str(exc))
            return
        self.finished = True
        self.mobility = None
        self.finish_button.configure(state="disabled", text="TURN COMPLETE")
        self._draw_map()
        self.status.set("Player finishTurn accounting and result presentation completed. The next NPC phase is not yet attached to the desktop UI.")

    def run(self) -> None:
        self.root.mainloop()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", required=True, type=Path, help="original Stage01.isn or decoded UTF-8 scenario")
    parser.add_argument("--map", required=True, type=Path, help="original Stage01.fd field map")
    parser.add_argument("--tile-size", type=int, default=24, help="map cell size in pixels (default: 24)")
    args = parser.parse_args(argv)
    if not 12 <= args.tile_size <= 48:
        parser.error("--tile-size must be between 12 and 48")
    try:
        session = load_desktop_session(args.scenario, args.map)
        app = EustrathDesktopApp(session, tile_size=args.tile_size)
        app.run()
    except (OSError, UnicodeError, ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
