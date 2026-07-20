"""Tests for picapart - uses stubs to avoid hitting the real API."""

import json
from pathlib import Path

import pytest

from picapart.client import (
    PicAPartClient,
    Vehicle,
    ManufacturerData,
    _parse_vehicle_results,
)
from picapart.tracker import SearchQuery, Tracker

SAMPLE_VEHICLE_HTML = """
<h2>Vehicle Results</h2>
<table class='footable table' id='vehicletable1'>
<thead>
<tr>
<th>Year</th><th>Model</th><th>Row</th><th>Store</th>
<th data-hide='phone,tablet'>Color</th><th data-hide='phone,tablet'>Stock#</th>
<th data-hide='phone,tablet'>VIN</th><th data-hide='phone'>Set Date</th><th data-hide='phone'>Image</th>
</tr>
</thead>
<tbody>
<tr>
<td>2003</td>
<td><span class='notranslate'>ACCORD</span></td>
<td>513</td>
<td>Las Vegas</td>
<td>SILVER</td>
<td>L126991</td>
<td>JHMCM56693C051203</td>
<td data-value='2026-05-27'>05-27-26</td>
<td></td>
</tr>
<tr>
<td>2005</td>
<td><span class='notranslate'>CIVIC</span></td>
<td>12</td>
<td>Henderson</td>
<td>BLUE</td>
<td>H063156</td>
<td>2HGEJ667XWH123456</td>
<td data-value='2026-06-01'>06-01-26</td>
<td></td>
</tr>
</tbody>
</table>
"""

NO_RESULTS_HTML = "<h2>I'm sorry but there are no matching vehicles at our 0 location at this time</h2>"

SAMPLE_MANUFACTURERS = {
    "manufacturers": ["Honda", "Toyota"],
    "models": [
        [["ACCORD", 0], ["CIVIC", 1]],
        [["CAMRY", 2], ["COROLLA", 3]],
    ],
}

SAMPLE_PARTS = {
    "parts_dropdowns": {
        "2003": [
            ["AC Compressor", 682],
            ["Alternator", 601],
        ]
    }
}

SAMPLE_PART_OPTIONS = {
    "2003": {
        "q": [
            [
                [-1],
                1,
                "3.2L (6 cylinder)",
                "682-58784",
                ["ACCORD 01-03"],
            ]
        ]
    }
}


class TestVehicleParsing:
    def test_parses_vehicles_from_html(self):
        results = _parse_vehicle_results(SAMPLE_VEHICLE_HTML)
        assert len(results) == 2
        assert results[0].year == 2003
        assert results[0].model == "ACCORD"
        assert results[0].vin == "JHMCM56693C051203"
        assert results[0].store == "Las Vegas"
        assert results[0].stock == "L126991"

    def test_no_results_message(self):
        results = _parse_vehicle_results(NO_RESULTS_HTML)
        assert results == []

    def test_empty_html(self):
        results = _parse_vehicle_results("<html></html>")
        assert results == []


class TestClientStubbed:
    @staticmethod
    def _make_client(mocker):
        client = PicAPartClient()
        client.session = mocker.Mock()
        return client

    def test_get_manufacturers(self, mocker):
        client = self._make_client(mocker)
        client.session.get.return_value.json.return_value = SAMPLE_MANUFACTURERS

        data = client.get_manufacturers()
        assert len(data.manufacturers) == 2
        assert data.manufacturers[0] == "Honda"
        assert data.models[0][0] == ["ACCORD", 0]

    def test_get_vehicles_stubbed(self, mocker):
        client = self._make_client(mocker)
        client.session.post.return_value.text = SAMPLE_VEHICLE_HTML

        results = client.get_vehicles(makes="Honda", models="ACCORD")
        assert len(results) == 2
        assert results[0].year == 2003

    def test_get_parts_for_vehicle(self, mocker):
        client = self._make_client(mocker)
        client.session.get.return_value.json.return_value = SAMPLE_PARTS

        data = client.get_parts_for_vehicle("Honda", "ACCORD")
        assert "parts_dropdowns" in data
        assert data["parts_dropdowns"]["2003"][0][0] == "AC Compressor"


class TestTracker:
    def test_search_query_defaults(self):
        q = SearchQuery()
        assert q.makes == ""
        assert q.models == ""

    def test_by_vehicle_query(self):
        q = SearchQuery.by_vehicle("Honda", "ACCORD")
        assert q.makes == "Honda"
        assert q.models == "ACCORD"

    def test_new_arrivals_query(self):
        q = SearchQuery.new_arrivals(makes="Honda")
        assert q.makes == "Honda"
        assert q.begin_date != ""

    def test_search_stubbed(self, mocker):
        mocker.patch(
            "picapart.client.PicAPartClient.get_vehicles",
            return_value=[
                Vehicle(2003, "ACCORD", "513", "Las Vegas", "SILVER", "L126991", "JHMCM56693C051203", "05-27-26")
            ],
        )
        client = PicAPartClient()
        tracker = Tracker(client)
        result = tracker.search(SearchQuery.by_vehicle("Honda", "ACCORD"))
        assert len(result.vehicles) == 1
        assert result.vehicles[0].vin == "JHMCM56693C051203"


def test_parse_vehicle_results_standalone():
    """Test the module-level parse function directly."""
    results = _parse_vehicle_results(SAMPLE_VEHICLE_HTML)
    assert len(results) == 2
    assert results[1].year == 2005
    assert results[1].model == "CIVIC"
    assert results[1].stock == "H063156"
