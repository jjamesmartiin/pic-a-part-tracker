import time
import urllib.request
import pytest
from picapart.client import Vehicle
from picapart.image_server import ImageServer, start_image_server, stop_image_server, is_image_server_running


@pytest.fixture
def sample_vehicles():
    return [
        Vehicle(year=2004, model="ACCORD", row="12", store="Las Vegas", color="Red", stock="STK101", vin="VIN101", set_date="2026-07-20"),
        Vehicle(year=2008, model="CIVIC", row="15", store="Las Vegas", color="Blue", stock="STK102", vin="VIN102", set_date="2026-07-21"),
    ]


def test_image_server_lifecycle(sample_vehicles):
    server = ImageServer(sample_vehicles, selected_idx=0)
    port = server.start()
    assert port > 0
    assert server.running is True

    # Test GET /
    url = f"http://127.0.0.1:{port}/?idx=0"
    req = urllib.request.urlopen(url)
    assert req.status == 200
    html = req.read().decode('utf-8')
    assert "ACCORD" in html
    assert "STK101" in html

    # Test GET /heartbeat
    hb_url = f"http://127.0.0.1:{port}/heartbeat"
    hb_req = urllib.request.urlopen(hb_url)
    assert hb_req.status == 200
    assert hb_req.read() == b"OK"

    # Stop server
    server.stop()
    assert server.running is False


def test_global_image_server_helpers(sample_vehicles):
    port = start_image_server(sample_vehicles, selected_idx=1)
    assert port > 0
    assert is_image_server_running() is True

    url = f"http://127.0.0.1:{port}/?idx=1"
    req = urllib.request.urlopen(url)
    assert req.status == 200
    html = req.read().decode('utf-8')
    assert "CIVIC" in html

    stop_image_server()
    assert is_image_server_running() is False
