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
        parts = []
        if self.makes:
            parts.append(self.makes)
        if self.models:
            parts.append(self.models)
        if self.years:
            parts.append(f"({self.years})")
        if self.begin_date:
            parts.append(f"since {self.begin_date}")
        if self.part_name:
            parts.append(f"part: {self.part_name}")
        search_desc = " ".join(parts) if parts else "All vehicles"
        
        last_str = time.strftime("%Y-%m-%d %H:%M", time.localtime(self.last_checked)) if self.last_checked else "Never"
        return f"[{status}] {self.name or search_desc} (Last checked: {last_str})"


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
        parts = []
        if makes:
            parts.append(makes)
        if models:
            parts.append(models)
        if years:
            parts.append(f"({years})")
        name = " ".join(parts) if parts else "Vehicle Search Alert"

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
        
        if not name:
            parts = []
            if makes:
                parts.append(makes)
            if models:
                parts.append(models)
            if years:
                parts.append(f"({years})")
            name = " ".join(parts) if parts else "Vehicle Search Alert"
        alert.name = name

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

    years_list = [int(y) for y in alert.years.split(",") if y.strip().isdigit()] if alert.years else []

    all_vehicles: list[Vehicle] = []
    if years_list:
        for y in years_list:
            q = SearchQuery(makes=alert.makes, models=alert.models, years=str(y), begin_date=alert.begin_date)
            res = tracker.search(q)
            all_vehicles.extend(res.vehicles)
    else:
        q = SearchQuery(makes=alert.makes, models=alert.models, begin_date=alert.begin_date)
        res = tracker.search(q)
        all_vehicles.extend(res.vehicles)

    query = SearchQuery(makes=alert.makes, models=alert.models, years=alert.years, begin_date=alert.begin_date)
    result = SearchResult(query=query, vehicles=all_vehicles)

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
