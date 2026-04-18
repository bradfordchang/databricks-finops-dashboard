"""List, pick, and validate SQL warehouses."""

from __future__ import annotations

from typing import Any


class WarehouseError(RuntimeError):
    pass


def list_warehouses(client: Any, running_only: bool = False) -> list[Any]:
    whs = list(client.warehouses.list())
    if running_only:
        whs = [w for w in whs if w.state.value == "RUNNING"]
    whs.sort(key=lambda w: (w.name or "").lower())
    return whs


def pick_warehouse_interactive(warehouses: list[Any]) -> str:
    if not warehouses:
        raise WarehouseError("No warehouses available to pick from.")
    print("Available SQL warehouses:")
    for i, w in enumerate(warehouses, 1):
        serverless = "serverless" if getattr(w, "enable_serverless_compute", False) else "classic"
        print(f"  [{i}] {w.name} ({serverless}, state={w.state.value}, id={w.id})")
    choice = input("Pick one by number: ").strip()
    try:
        idx = int(choice) - 1
        if idx < 0 or idx >= len(warehouses):
            raise ValueError
    except ValueError as e:
        raise WarehouseError(f"Invalid choice: {choice!r}") from e
    warehouse_id: str = warehouses[idx].id
    return warehouse_id


def validate_warehouse(client: Any, warehouse_id: str) -> None:
    try:
        client.warehouses.get(id=warehouse_id)
    except Exception as e:
        raise WarehouseError(f"Warehouse {warehouse_id!r} not accessible: {e}") from e
