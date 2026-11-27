import pytest
from unittest.mock import MagicMock
from picapart.alerts import (
    Alert,
    load_alerts,
    save_alerts,
    add_alert,
    edit_alert,
    delete_alert,
    toggle_alert,
    check_alert,
    check_all_alerts,
)
from picapart.client import Vehicle
from picapart.tracker import Tracker, SearchResult, SearchQuery
from picapart.notifier import Notifier


@pytest.fixture
def mock_alerts_file(tmp_path, mocker):
    alert_path = tmp_path / "alerts.json"
    mocker.patch("picapart.alerts.ALERTS_FILE", str(alert_path))
    return alert_path


def test_add_and_load_alert(mock_alerts_file):
    alert = add_alert(makes="Honda", models="ACCORD", years="2003,2004", begin_date="2026-01-01")
    assert alert.makes == "Honda"
    assert alert.models == "ACCORD"
    assert alert.years == "2003,2004"
    assert alert.enabled is True

    alerts = load_alerts()
    assert len(alerts) == 1
    assert alerts[0].id == alert.id
    assert alerts[0].makes == "Honda"


def test_toggle_and_delete_alert(mock_alerts_file):
    a1 = add_alert(makes="Honda", models="CIVIC")
    a2 = add_alert(makes="Toyota", models="CAMRY")

    alerts = load_alerts()
    assert len(alerts) == 2

    # Toggle first (which was inserted at index 0, so Toyota)
    assert toggle_alert(0) is True
    alerts = load_alerts()
    assert alerts[0].enabled is False

    # Delete second (Honda)
    assert delete_alert(1) is True
    alerts = load_alerts()
    assert len(alerts) == 1
    assert alerts[0].makes == "Toyota"


def test_edit_alert(mock_alerts_file):
    add_alert(makes="Honda", models="CIVIC", years="2000,2001", begin_date="2026-01-01")
    alerts = load_alerts()
    assert len(alerts) == 1

    updated = edit_alert(0, makes="Toyota", models="CAMRY", years="2010", begin_date="2026-05-01")
    assert updated is not None
    assert updated.makes == "Toyota"
    assert updated.models == "CAMRY"
    assert updated.years == "2010"
    assert updated.begin_date == "2026-05-01"

    reloaded = load_alerts()
    assert reloaded[0].makes == "Toyota"
    assert reloaded[0].models == "CAMRY"
    assert reloaded[0].years == "2010"


def test_alert_label_includes_begin_date(mock_alerts_file):
    alert = add_alert(makes="Ford", models="MUSTANG", years="2015", begin_date="2026-07-01")
    assert "since 2026-07-01" in alert.label

    alerts = load_alerts()
    assert "since 2026-07-01" in alerts[0].label




def test_check_alert_finds_new_vehicles(mock_alerts_file):
    alert = add_alert(makes="Honda", models="ACCORD")

    mock_client = MagicMock()
    vehicle1 = Vehicle(year=2004, model="ACCORD", row="12", store="Las Vegas", color="Red", stock="STK001", vin="VIN001", set_date="2026-07-20")
    vehicle2 = Vehicle(year=2005, model="ACCORD", row="14", store="Las Vegas", color="Blue", stock="STK002", vin="VIN002", set_date="2026-07-21")
    mock_client.get_vehicles.return_value = [vehicle1, vehicle2]

    tracker = Tracker(mock_client)
    mock_notifier = MagicMock(spec=Notifier)

    new_vehicles, result = check_alert(alert, tracker, mock_notifier)

    assert len(new_vehicles) == 2
    assert mock_notifier.notify.called

    # Second run with same vehicles -> should find 0 new vehicles
    mock_notifier.reset_mock()
    alerts = load_alerts()
    new_vehicles2, _ = check_alert(alerts[0], tracker, mock_notifier)
    assert len(new_vehicles2) == 0
    assert not mock_notifier.notify.called


def test_check_all_alerts(mock_alerts_file):
    add_alert(makes="Honda", models="ACCORD")
    add_alert(makes="Ford", models="MUSTANG")

    mock_client = MagicMock()
    mock_client.get_vehicles.return_value = [
        Vehicle(year=2005, model="MUSTANG", row="10", store="LV", color="Black", stock="STK003", vin="VIN003", set_date="2026-07-21")
    ]
    tracker = Tracker(mock_client)
    notifier = MagicMock(spec=Notifier)

    results = check_all_alerts(tracker, notifier)
    assert len(results) == 2
    total_found = sum(len(v) for v in results.values())
    assert total_found == 2


def test_parse_years_range_comma_and_mixed():
    from picapart.alerts import parse_years

    assert parse_years("2016-2026") == set(range(2016, 2027))
    assert parse_years("2016,2018") == {2016, 2018}
    assert parse_years("2016-2018,2022") == {2016, 2017, 2018, 2022}
    assert parse_years(" 2016 - 2018 ") == {2016, 2017, 2018}
    assert parse_years("") == set()
    assert parse_years("all") == set()
    assert parse_years("2020-2018") == set()


def test_check_alert_filters_by_year_range(mock_alerts_file):
    from picapart.alerts import parse_years  # noqa: F401

    vehicles = [
        Vehicle(year="2015", model="MX-5 MIATA", row="1", store="Las Vegas", color="RED", stock="A1", vin="V1", set_date=""),
        Vehicle(year="2018", model="MX-5 MIATA", row="2", store="Las Vegas", color="BLUE", stock="A2", vin="V2", set_date=""),
        Vehicle(year="2021", model="MX-5 MIATA", row="3", store="Las Vegas", color="WHITE", stock="A3", vin="V3", set_date=""),
    ]
    tracker = MagicMock(spec=Tracker)
    tracker.search.return_value = SearchResult(query=SearchQuery(), vehicles=vehicles)

    alert = add_alert(makes="Mazda", models="MAZDA MX-5 MIATA", years="2016-2026")
    new_vehicles, result = check_alert(alert, tracker)

    assert [v.stock for v in new_vehicles] == ["A2", "A3"]
    assert [v.stock for v in result.vehicles] == ["A2", "A3"]
    # single unfiltered request, not one request per year
    assert tracker.search.call_count == 1
