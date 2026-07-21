import json
import os
import time
from dataclasses import dataclass, field, asdict
from typing import Optional


HISTORY_FILE = os.path.expanduser("~/.picapart_history")


@dataclass
class HistoryEntry:
    makes: str = ""
    models: str = ""
    years: str = ""
    begin_date: str = ""
    part_name: str = ""
    timestamp: float = 0.0

    @property
    def label(self) -> str:
        ts = time.strftime("%m/%d %H:%M", time.localtime(self.timestamp))
        parts = []
        if self.makes:
            parts.append(self.makes)
        if self.models:
            parts.append(self.models)
        if self.years:
            parts.append(self.years)
        if self.begin_date:
            parts.append(f"since {self.begin_date}")
        if self.part_name:
            parts.append(f"part: {self.part_name}")
        return f"[{ts}] {' '.join(parts)}" if parts else f"[{ts}] (empty)"


def load_history() -> list[HistoryEntry]:
    try:
        with open(HISTORY_FILE) as f:
            data = json.load(f)
            return [HistoryEntry(**e) for e in data]
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_history(entries: list[HistoryEntry]):
    os.makedirs(os.path.dirname(HISTORY_FILE) or ".", exist_ok=True)
    with open(HISTORY_FILE, "w") as f:
        json.dump([asdict(e) for e in entries], f, indent=2)


def add_entry(makes="", models="", years="", begin_date="", part_name=""):
    entries = load_history()
    entry = HistoryEntry(
        makes=makes, models=models, years=years,
        begin_date=begin_date, part_name=part_name,
        timestamp=time.time(),
    )
    entries.insert(0, entry)
    save_history(entries[:50])


def delete_entry(index: int):
    entries = load_history()
    if 0 <= index < len(entries):
        entries.pop(index)
        save_history(entries)

