from __future__ import annotations

import json
import typing
from abc import ABC, abstractmethod
from datetime import datetime
from pathlib import Path

if typing.TYPE_CHECKING:
    from .tracker import SearchResult


class Notifier(ABC):
    @abstractmethod
    def notify(self, result: SearchResult) -> None:
        ...


class StdoutNotifier(Notifier):
    def notify(self, result: SearchResult) -> None:
        if result.vehicles:
            print(f"\n[{result.timestamp.isoformat()}] Found {len(result.vehicles)} vehicle(s):")
            for v in result.vehicles:
                print(f"  {v.year} {v.model} - {v.color} ({v.store}) Stock#{v.stock}")
        elif result.parts:
            print(f"\n[{result.timestamp.isoformat()}] Part data: {len(result.parts)} options")
        else:
            print(f"\n[{result.timestamp.isoformat()}] No results")


class FileNotifier(Notifier):
    def __init__(self, path: str | Path):
        self.path = Path(path)

    def notify(self, result: SearchResult) -> None:
        data = {
            "timestamp": result.timestamp.isoformat(),
            "query": {
                "makes": result.query.makes,
                "models": result.query.models,
                "years": result.query.years,
                "part_name": result.query.part_name,
            },
            "vehicles": [
                {
                    "year": v.year,
                    "model": v.model,
                    "row": v.row,
                    "store": v.store,
                    "color": v.color,
                    "stock": v.stock,
                    "vin": v.vin,
                    "set_date": v.set_date,
                }
                for v in result.vehicles
            ],
            "part_count": len(result.parts),
        }
        with self.path.open("a") as f:
            f.write(json.dumps(data) + "\n")


class MultiNotifier(Notifier):
    def __init__(self, notifiers: list[Notifier]):
        self.notifiers = notifiers

    def notify(self, result: SearchResult) -> None:
        for n in self.notifiers:
            n.notify(result)
