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


@pytest.fixture
def photos_dir(tmp_path, monkeypatch):
    monkeypatch.setattr("picapart.image_server.PHOTOS_DIR", tmp_path)
    return tmp_path


def test_count_and_clear_photos(photos_dir):
    from picapart.image_server import count_photos, clear_photos

    assert count_photos() == 0
    assert clear_photos() == 0

    for name in ("A1_back.jpg", "A1_left.jpg", "A1_right.jpg", "notes.txt"):
        (photos_dir / name).write_bytes(b"x")

    assert count_photos() == 3
    assert clear_photos() == 3
    assert count_photos() == 0
    assert (photos_dir / "notes.txt").exists()  # only image files are removed


def test_gallery_serves_local_photo(photos_dir, sample_vehicles):
    (photos_dir / "STK101_back.jpg").write_bytes(b"\xff\xd8\xff\xe0FAKEJPEG")

    server = ImageServer(sample_vehicles, selected_idx=0)
    port = server.start()
    try:
        html = urllib.request.urlopen(f"http://127.0.0.1:{port}/?idx=0", timeout=10).read().decode()
        assert "/photo/STK101_back.jpg" in html
        assert "https://nvpap.com/photos/STK101_back.JPG" not in html

        img = urllib.request.urlopen(f"http://127.0.0.1:{port}/photo/STK101_back.jpg", timeout=10)
        assert img.status == 200
        assert img.headers["Content-Type"] == "image/jpeg"
        assert img.read() == b"\xff\xd8\xff\xe0FAKEJPEG"
    finally:
        server.stop()


def test_gallery_falls_back_to_remote_and_blocks_traversal(photos_dir, sample_vehicles):
    server = ImageServer(sample_vehicles, selected_idx=0)
    port = server.start()
    try:
        html = urllib.request.urlopen(f"http://127.0.0.1:{port}/?idx=0", timeout=10).read().decode()
        assert "https://nvpap.com/photos/STK101_back.JPG" in html

        for bad in ("/photo/../alerts.json", "/photo/..%2F", "/photo/nope.jpg"):
            with pytest.raises(urllib.error.HTTPError) as exc:
                urllib.request.urlopen(f"http://127.0.0.1:{port}{bad}", timeout=10)
            assert exc.value.code == 404
    finally:
        server.stop()
