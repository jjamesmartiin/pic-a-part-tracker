from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field, asdict
from typing import Optional, List

from .client import PicAPartClient, Vehicle
from .tracker import Tracker, SearchQuery, SearchResult
from .notifier import Notifier, StdoutNotifier, FileNotifier, MultiNotifier


import uuid

ALERTS_FILE = os.path.expanduser("~/.picapart_alerts")


def parse_years(spec: str) -> set[int]:
    """Parse a year spec into a set of years.

    Accepts "2016-2026", "2016,2018", and mixes like "2016-2018,2022".
    Empty or unparseable input yields an empty set, meaning "all years".
    """
    years: set[int] = set()
    for part in spec.replace(" ", "").split(","):
        if not part:
            continue
        low, _, high = part.partition("-")
        if low.isdigit() and high.isdigit():
            years.update(range(int(low), int(high) + 1))
        elif low.isdigit():
            years.add(int(low))
    return years


def year_of(vehicle: Vehicle) -> Optional[int]:
    text = str(vehicle.year).strip()
    return int(text) if text.isdigit() else None


def _default_alert_name(makes: str, models: str, years: str, begin_date: str, part_name: str) -> str:
    parts = []
    if makes:
        parts.append(makes)
    if models:
        parts.append(models)
    if years:
        parts.append(f"({years})")
    if begin_date:
        parts.append(f"since {begin_date}")
    if part_name:
        parts.append(f"part: {part_name}")
    return " ".join(parts) if parts else "Vehicle Search Alert"


@dataclass
class Alert:
    id: str
    name: str = ""
    makes: str = ""
    models: str = ""
    years: str = ""
    begin_date: str = ""
    part_name: str = ""
    created_at: float = field(default_factory=time.time)
    last_checked: float = 0.0
    seen_vins: list[str] = field(default_factory=list)
    enabled: bool = True

    @property
    def label(self) -> str:
        status = "● ON" if self.enabled else "○ OFF"
        name_str = self.name or _default_alert_name(self.makes, self.models, self.years, self.begin_date, self.part_name)
        if self.begin_date and f"since {self.begin_date}" not in name_str and "since" not in name_str:
            name_str = f"{name_str} since {self.begin_date}"
        
        last_str = time.strftime("%Y-%m-%d %H:%M", time.localtime(self.last_checked)) if self.last_checked else "Never"
        return f"[{status}] {name_str} (Last checked: {last_str})"


def load_alerts() -> list[Alert]:
    try:
        with open(ALERTS_FILE, "r") as f:
            data = json.load(f)
            return [Alert(**e) for e in data]
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_alerts(alerts: list[Alert]) -> None:
    os.makedirs(os.path.dirname(ALERTS_FILE) or ".", exist_ok=True)
    with open(ALERTS_FILE, "w") as f:
        json.dump([asdict(a) for a in alerts], f, indent=2)


def add_alert(
    makes: str = "",
    models: str = "",
    years: str = "",
    begin_date: str = "",
    part_name: str = "",
    name: str = "",
    seen_vins: list[str] | None = None,
) -> Alert:
    alerts = load_alerts()
    alert_id = f"alert_{int(time.time() * 1000)}_{uuid.uuid4().hex[:6]}"
    
    if not name:
        name = _default_alert_name(makes, models, years, begin_date, part_name)

    alert = Alert(
        id=alert_id,
        name=name,
        makes=makes,
        models=models,
        years=years,
        begin_date=begin_date,
        part_name=part_name,
        created_at=time.time(),
        last_checked=0.0,
        seen_vins=seen_vins or [],
        enabled=True,
    )
    alerts.insert(0, alert)
    save_alerts(alerts)
    return alert


def delete_alert(index: int) -> bool:
    alerts = load_alerts()
    if 0 <= index < len(alerts):
        alerts.pop(index)
        save_alerts(alerts)
        return True
    return False


def edit_alert(
    index: int,
    makes: str = "",
    models: str = "",
    years: str = "",
    begin_date: str = "",
    part_name: str = "",
    name: str = "",
) -> Alert | None:
    alerts = load_alerts()
    if 0 <= index < len(alerts):
        alert = alerts[index]
        alert.makes = makes
        alert.models = models
        alert.years = years
        alert.begin_date = begin_date
        alert.part_name = part_name
        
        alert.name = name or _default_alert_name(makes, models, years, begin_date, part_name)

        save_alerts(alerts)
        return alert
    return None


update_alert = edit_alert



def toggle_alert(index: int) -> bool:
    alerts = load_alerts()
    if 0 <= index < len(alerts):
        alerts[index].enabled = not alerts[index].enabled
        save_alerts(alerts)
        return True
    return False


def check_alert(
    alert: Alert,
    tracker: Tracker,
    notifier: Optional[Notifier] = None
) -> tuple[list[Vehicle], SearchResult]:
    if not alert.enabled:
        return [], SearchResult(query=SearchQuery())

    query = SearchQuery(makes=alert.makes, models=alert.models, years=alert.years, begin_date=alert.begin_date)
    # One request for all years, then filter locally: the API's `years` parameter
    # takes a single year and returns nothing for a range like "2016-2026".
    res = tracker.search(
        SearchQuery(makes=alert.makes, models=alert.models, begin_date=alert.begin_date)
    )
    wanted = parse_years(alert.years)
    all_vehicles = [v for v in res.vehicles if not wanted or year_of(v) in wanted]
    result = SearchResult(query=query, vehicles=all_vehicles, timestamp=res.timestamp)

    seen = set(alert.seen_vins)
    new_vehicles = [v for v in all_vehicles if v.vin not in seen and v.stock not in seen]

    # Update alert state
    alert.last_checked = time.time()
    for v in all_vehicles:
        if v.vin and v.vin not in alert.seen_vins:
            alert.seen_vins.append(v.vin)
        elif v.stock and v.stock not in alert.seen_vins:
            alert.seen_vins.append(v.stock)

    # Save updated alert
    alerts = load_alerts()
    for i, a in enumerate(alerts):
        if a.id == alert.id:
            alerts[i] = alert
            break
    save_alerts(alerts)

    if new_vehicles and notifier:
        new_result = SearchResult(query=query, vehicles=new_vehicles, timestamp=result.timestamp)
        notifier.notify(new_result)

    return new_vehicles, result


def check_all_alerts(
    tracker: Tracker,
    notifier: Optional[Notifier] = None
) -> dict[str, list[Vehicle]]:
    alerts = load_alerts()
    results = {}
    for alert in alerts:
        if alert.enabled:
            new_vehicles, _ = check_alert(alert, tracker, notifier)
            results[alert.id] = new_vehicles
    return results
