from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional

from .client import PicAPartClient, Vehicle


@dataclass
class SearchQuery:
    makes: str = ""
    models: str = ""
    years: str = ""
    begin_date: str = ""
    part_name: Optional[str] = None
    part_id: Optional[int] = None

    @classmethod
    def new_arrivals(cls, **kwargs) -> SearchQuery:
        return cls(begin_date=datetime.now().strftime("%Y-%m-%d"), **kwargs)

    @classmethod
    def by_vehicle(cls, make: str, model: str) -> SearchQuery:
        return cls(makes=make, models=model)

    @classmethod
    def by_part(
        cls, make: str, model: str, part_name: str, part_id: int
    ) -> SearchQuery:
        return cls(makes=make, models=model, part_name=part_name, part_id=part_id)

    @property
    def key(self) -> str:
        return f"{self.makes}|{self.models}|{self.years}|{self.part_id or 0}"


@dataclass
class SearchResult:
    query: SearchQuery
    vehicles: list[Vehicle] = field(default_factory=list)
    parts: list[dict[str, Any]] = field(default_factory=list)
    timestamp: datetime = field(default_factory=datetime.now)

    @property
    def vin_count(self) -> int:
        return len({v.vin for v in self.vehicles})


class Tracker:
    def __init__(self, client: PicAPartClient):
        self.client = client
        self._results: dict[str, SearchResult] = {}

    def search(self, query: SearchQuery) -> SearchResult:
        vehicles = self.client.get_vehicles(
            makes=query.makes,
            models=query.models,
            years=query.years,
            begin_date=query.begin_date,
        )
        result = SearchResult(query=query, vehicles=vehicles)
        self._results[query.key] = result
        return result

    def get_new_vehicles(
        self, query: SearchQuery
    ) -> SearchResult:
        current = self.search(query)
        prev = self._results.get(query.key)
        if prev is None:
            return current
        prev_vins = {v.vin for v in prev.vehicles}
        new = SearchResult(
            query=query,
            vehicles=[v for v in current.vehicles if v.vin not in prev_vins],
            timestamp=current.timestamp,
        )
        return new

    def search_part(
        self, query: SearchQuery
    ) -> SearchResult:
        if query.part_id is None:
            raise ValueError("part_id is required for search_part")
        parts_data = self.client.get_part_options(
            query.makes, query.models, query.part_id
        )
        return SearchResult(query=query, parts=[parts_data])
