from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any, Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

BASE_URL = "https://nvpap.com"
AJAX_URL = f"{BASE_URL}/wp-admin/admin-ajax.php"
CACHE_URL = f"{BASE_URL}/vehicles_lookup_cache"

STORE_ALL = 0
STORE_LAS_VEGAS = 1074
STORE_HENDERSON = 1075


@dataclass
class Vehicle:
    year: int
    model: str
    row: str
    store: str
    color: str
    stock: str
    vin: str
    set_date: str
    images: list[str] = field(default_factory=list)


PHOTO_VIEWS = ("back", "left", "right")


def photo_urls(vehicle: Vehicle) -> list[str]:
    """Yard photo URLs for a vehicle, in PHOTO_VIEWS order."""
    return [f"https://nvpap.com/photos/{vehicle.stock}_{view}.JPG" for view in PHOTO_VIEWS]


@dataclass
class PartOption:
    description: str
    inventory_number: str
    compatible_vehicles: list[str]


@dataclass
class ManufacturerData:
    manufacturers: list[str]
    models: list[list[list]]


def _parse_vehicle_results(html: str) -> list[Vehicle]:
    vehicles = []
    if "<h2>I'm sorry but there are no matching vehicles" in html:
        return vehicles
    if "<h2>Vehicle Results</h2>" not in html:
        return vehicles

    import re

    def strip_html(s: str) -> str:
        return re.sub(r"<[^>]+>", "", s).strip()

    rows = re.findall(
        r"<tr>(.*?)</tr>", html.split("<tbody>")[1].split("</tbody>")[0], re.DOTALL
    )
    for row in rows:
        cols = re.findall(r"<td[^>]*>(.*?)</td>", row, re.DOTALL)
        if len(cols) >= 8:
            vin_match = re.search(r"([A-HJ-NPR-Z0-9]{17})", cols[6])
            vin = vin_match.group(1) if vin_match else cols[6]
            vehicles.append(
                Vehicle(
                    year=int(strip_html(cols[0])) if strip_html(cols[0]).isdigit() else 0,
                    model=strip_html(cols[1]),
                    row=strip_html(cols[2]),
                    store=strip_html(cols[3]),
                    color=strip_html(cols[4]),
                    stock=strip_html(cols[5]),
                    vin=vin,
                    set_date=strip_html(cols[7]),
                )
            )
    return vehicles


class PicAPartClient:
    def __init__(self, store: int = STORE_ALL, timeout: int = 30):
        self.store = store
        self.timeout = timeout
        self._init_session()
        self._manufacturer_data: Optional[ManufacturerData] = None
        self._vehicle_cache: dict[str, Any] = {}

    def _init_session(self):
        self.session = requests.Session()
        retry_strategy = Retry(
            total=3,
            backoff_factor=0.5,
            status_forcelist=[500, 502, 503, 504],
            raise_on_status=False,
        )
        adapter = HTTPAdapter(max_retries=retry_strategy)
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)
        self.session.headers.update(
            {
                "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Accept": "application/json, text/html, */*",
            }
        )

    def _request_with_retry(self, method: str, url: str, **kwargs):
        if "timeout" not in kwargs:
            kwargs["timeout"] = self.timeout
        try:
            if method.upper() == "GET":
                resp = self.session.get(url, **kwargs)
            elif method.upper() == "POST":
                resp = self.session.post(url, **kwargs)
            else:
                resp = self.session.request(method, url, **kwargs)
            resp.raise_for_status()
            return resp
        except (requests.exceptions.ConnectionError, requests.exceptions.ChunkedEncodingError):
            # If server dropped remote connection, reset session & retry once
            self._init_session()
            if method.upper() == "GET":
                resp = self.session.get(url, **kwargs)
            elif method.upper() == "POST":
                resp = self.session.post(url, **kwargs)
            else:
                resp = self.session.request(method, url, **kwargs)
            resp.raise_for_status()
            return resp

    def get_manufacturers(self) -> ManufacturerData:
        if self._manufacturer_data:
            return self._manufacturer_data
        resp = self._request_with_retry("GET", f"{CACHE_URL}/Manufacturers.json")
        data = resp.json()
        self._manufacturer_data = ManufacturerData(
            manufacturers=data["manufacturers"],
            models=data["models"],
        )
        return self._manufacturer_data

    def _folder_name(self, make: str, model: str) -> str:
        name = f"{make}_{model}"
        for ch in [" ", ")", "(", "/", "&", "."]:
            name = name.replace(ch, "_")
        return name

    def get_parts_for_vehicle(self, make: str, model: str) -> dict[str, Any]:
        folder = self._folder_name(make, model)
        url = f"{CACHE_URL}/make_models/{folder}/{folder}.json"
        resp = self._request_with_retry("GET", url)
        return resp.json()

    def get_part_options(
        self, make: str, model: str, part_id: int
    ) -> dict[str, Any]:
        folder = self._folder_name(make, model)
        url = f"{CACHE_URL}/make_models/{folder}/{folder}_{part_id}.json"
        resp = self._request_with_retry("GET", url)
        return resp.json()

    def get_vehicles(
        self,
        makes: str = "",
        models: str = "",
        years: str = "",
        begin_date: str = "",
    ) -> list[Vehicle]:
        data = {
            "action": "getVehicles",
            "makes": makes,
            "models": models,
            "years": str(years) if years else "0",
            "beginDate": begin_date,
            "store": str(self.store),
        }
        resp = self._request_with_retry(
            "POST",
            AJAX_URL,
            data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"},
        )
        return _parse_vehicle_results(resp.text)

    def get_vehicle_by_stock(self, stock_number: str) -> Optional[Vehicle]:
        data = {
            "action": "getVehicles",
            "InventoryNumber": stock_number,
            "store": str(self.store),
        }
        resp = self._request_with_retry(
            "POST",
            AJAX_URL,
            data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"},
        )
        results = _parse_vehicle_results(resp.text)
        return results[0] if results else None
