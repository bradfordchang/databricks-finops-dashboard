"""Warehouse-picker modal screen.

Pops up on app launch when `--warehouse-id` is not provided. Blocks the cost
screen from rendering until a warehouse is chosen (or the user quits).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Footer, Label, ListItem, ListView, Static


@dataclass(frozen=True)
class WarehouseChoice:
    id: str
    name: str
    state: str
    serverless: bool


def warehouse_choices_from_client(client: Any) -> list[WarehouseChoice]:
    """Pull warehouses via the Databricks SDK and flatten into a UI-friendly shape.

    Any SDK/network error here is allowed to bubble up — the app's `on_mount`
    catches it and shows the error state.
    """
    out: list[WarehouseChoice] = []
    for w in client.warehouses.list():
        state = getattr(getattr(w, "state", None), "value", None) or str(getattr(w, "state", ""))
        out.append(
            WarehouseChoice(
                id=str(w.id),
                name=str(getattr(w, "name", "") or ""),
                state=state,
                serverless=bool(getattr(w, "enable_serverless_compute", False)),
            )
        )
    out.sort(key=lambda c: c.name.lower())
    return out


class WarehousePicker(ModalScreen[str]):
    """Modal that lists warehouses and returns the chosen id via `dismiss(id)`."""

    BINDINGS = [
        Binding("escape", "cancel", "Cancel"),
        Binding("q", "cancel", "Quit"),
        Binding("enter", "select", "Select"),
    ]

    DEFAULT_CSS = """
    WarehousePicker {
        align: center middle;
    }
    WarehousePicker > Vertical {
        width: 80;
        height: 24;
        border: round $accent;
        padding: 1 2;
        background: $surface;
    }
    WarehousePicker #picker-title {
        text-style: bold;
        color: $accent;
        padding-bottom: 1;
    }
    WarehousePicker #picker-hint {
        color: $text-muted;
        padding-top: 1;
    }
    """

    def __init__(self, warehouses: list[WarehouseChoice]) -> None:
        super().__init__()
        self._warehouses = warehouses

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Label("Pick a SQL warehouse", id="picker-title")
            if not self._warehouses:
                yield Static("[red]No warehouses available.[/red] Press q to quit.")
            else:
                items = []
                for w in self._warehouses:
                    flavor = "serverless" if w.serverless else "classic"
                    label = f"{w.name}  [dim]({flavor}, {w.state}, {w.id})[/dim]"
                    items.append(ListItem(Label(label), name=w.id))
                yield ListView(*items, id="warehouse-list")
            yield Label("enter=select  esc/q=quit", id="picker-hint")
            yield Footer()

    def on_mount(self) -> None:
        if self._warehouses:
            lv = self.query_one("#warehouse-list", ListView)
            lv.focus()
            lv.index = 0

    def action_select(self) -> None:
        if not self._warehouses:
            return
        lv = self.query_one("#warehouse-list", ListView)
        idx = lv.index or 0
        wh_id = self._warehouses[idx].id
        self.dismiss(wh_id)

    def action_cancel(self) -> None:
        # Dismiss with no selection — the app treats this as "quit".
        self.dismiss("")

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        # enter on a row also triggers Selected — route it through action_select.
        event.stop()
        self.action_select()
