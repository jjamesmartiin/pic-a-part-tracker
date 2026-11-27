import http.server
import json
import threading
import time
import webbrowser
from pathlib import Path
from typing import List, Optional

from .client import Vehicle, PHOTO_VIEWS, photo_urls

# Downloaded yard photos live here; the gallery serves them from disk when present.
PHOTOS_DIR = Path("photos")


def count_photos() -> int:
    return len(list(PHOTOS_DIR.glob("*.jpg"))) if PHOTOS_DIR.is_dir() else 0


def clear_photos() -> int:
    """Delete downloaded photos. Returns how many files were removed."""
    if not PHOTOS_DIR.is_dir():
        return 0
    removed = 0
    for path in PHOTOS_DIR.glob("*.jpg"):
        try:
            path.unlink()
            removed += 1
        except OSError:
            continue
    return removed


class ImageServerHandler(http.server.BaseHTTPRequestHandler):
    server_instance: Optional['ImageServer'] = None

    def log_message(self, format, *args):
        # Suppress standard HTTP access logs
        pass

    def do_GET(self):
        try:
            if self.path in ('/heartbeat', '/ping'):
                if self.server_instance:
                    self.server_instance.record_heartbeat()
                self.send_response(200)
                self.send_header('Content-Type', 'text/plain')
                self.send_header('Cache-Control', 'no-cache')
                self.end_headers()
                self.wfile.write(b'OK')
                return

            if self.path == '/close':
                self.send_response(200)
                self.send_header('Content-Type', 'text/plain')
                self.end_headers()
                self.wfile.write(b'BYE')
                if self.server_instance:
                    threading.Thread(target=self.server_instance.stop, daemon=True).start()
                return

            if self.path.startswith('/photo/'):
                name = self.path[len('/photo/'):].split('?')[0]
                data = self.server_instance.read_photo(name) if self.server_instance else None
                if data is None:
                    self.send_response(404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header('Content-Type', 'image/jpeg')
                self.send_header('Content-Length', str(len(data)))
                self.send_header('Cache-Control', 'no-cache')
                self.end_headers()
                self.wfile.write(data)
                return

            if self.path == '/' or self.path.startswith('/?'):
                idx = self.server_instance.selected_idx if self.server_instance else 0
                if 'idx=' in self.path:
                    try:
                        query_part = self.path.split('?', 1)[1]
                        for param in query_part.split('&'):
                            if param.startswith('idx='):
                                idx = int(param.split('=')[1])
                    except Exception:
                        pass

                html = self.server_instance.render_html(idx) if self.server_instance else "<h1>No content</h1>"
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.send_header('Cache-Control', 'no-cache')
                self.end_headers()
                self.wfile.write(html.encode('utf-8'))
                return

            self.send_response(404)
            self.end_headers()
        except Exception:
            pass

    def do_POST(self):
        try:
            if self.path == '/close':
                self.send_response(200)
                self.end_headers()
                if self.server_instance:
                    threading.Thread(target=self.server_instance.stop, daemon=True).start()
                return
            self.send_response(404)
            self.end_headers()
        except Exception:
            pass


class ImageServer:
    def __init__(self, vehicles: List[Vehicle], selected_idx: int = 0):
        self.vehicles = vehicles
        self.selected_idx = max(0, min(selected_idx, len(vehicles) - 1)) if vehicles else 0
        self.httpd: Optional[http.server.ThreadingHTTPServer] = None
        self.thread: Optional[threading.Thread] = None
        self.port: int = 0
        self.last_heartbeat: float = time.time()
        self.running: bool = False
        self._watcher_thread: Optional[threading.Thread] = None

    def record_heartbeat(self):
        self.last_heartbeat = time.time()

    def read_photo(self, name: str) -> Optional[bytes]:
        """Read a downloaded photo by bare filename, or None if unavailable/unsafe."""
        if not name or name in (".", "..") or "/" in name or "\\" in name or ".." in name:
            return None
        path = PHOTOS_DIR / name
        try:
            return path.read_bytes() if path.is_file() else None
        except OSError:
            return None

    def start(self) -> int:
        handler = type("ConfiguredHandler", (ImageServerHandler,), {"server_instance": self})
        # Use ThreadingHTTPServer for concurrent, non-blocking requests
        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.port = self.httpd.server_address[1]
        self.running = True
        self.last_heartbeat = time.time()

        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

        self._watcher_thread = threading.Thread(target=self._watch_heartbeat, daemon=True)
        self._watcher_thread.start()

        url = f"http://127.0.0.1:{self.port}/?idx={self.selected_idx}"
        webbrowser.open(url)
        return self.port

    def _watch_heartbeat(self):
        time.sleep(10.0)  # Initial grace period for page load and asset fetching
        while self.running:
            time.sleep(2.0)
            if self.running and (time.time() - self.last_heartbeat > 15.0):
                self.stop()
                break

    def stop(self):
        if not self.running:
            return
        self.running = False
        if self.httpd:
            try:
                self.httpd.shutdown()
                self.httpd.server_close()
            except Exception:
                pass
            self.httpd = None

    def render_html(self, active_idx: int) -> str:
        if not self.vehicles:
            return "<html><body><h1>No vehicles available</h1></body></html>"

        active_idx = max(0, min(active_idx, len(self.vehicles) - 1))
        v = self.vehicles[active_idx]

        image_cards_html = ""
        for view, url in zip(PHOTO_VIEWS, photo_urls(v)):
            title = f"{view.capitalize()} View"
            local = PHOTOS_DIR / f"{v.stock}_{view}.jpg"
            # Prefer the downloaded copy so the gallery needs no network access.
            src = f"/photo/{local.name}" if local.is_file() else url
            image_cards_html += f"""
            <div class="card">
                <div class="card-header">
                    <span class="view-tag">{title}</span>
                    <a href="{src}" target="_blank" class="external-link" title="Open image in new tab">↗ Open Full Res</a>
                </div>
                <div class="img-container">
                    <img src="{src}" alt="{v.year} {v.model} {title}" loading="lazy" onerror="this.onerror=null; this.parentElement.innerHTML='<div class=\\'no-img\\'>📷 Photo not available ({view})</div>';" />
                </div>
            </div>
            """

        sidebar_items_html = ""
        for i, veh in enumerate(self.vehicles):
            active_cls = " active" if i == active_idx else ""
            sidebar_items_html += f"""
            <a href="/?idx={i}" class="nav-item{active_cls}">
                <span class="nav-year">{veh.year}</span>
                <span class="nav-model">{veh.model}</span>
                <span class="nav-stock">#{veh.stock}</span>
            </a>
            """

        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Pic-A-Part Photos — {v.year} {v.model} ({v.stock})</title>
    <style>
        :root {{
            --bg-color: #0f172a;
            --card-bg: #1e293b;
            --accent: #06b6d4;
            --accent-hover: #0891b2;
            --text-main: #f8fafc;
            --text-sub: #94a3b8;
            --border-color: #334155;
            --badge-bg: #0e7490;
        }}
        * {{ box-sizing: border-box; margin: 0; padding: 0; }}
        body {{
            font-family: system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background-color: var(--bg-color);
            color: var(--text-main);
            min-height: 100vh;
            display: flex;
            flex-direction: column;
        }}
        header {{
            background-color: rgba(30, 41, 59, 0.8);
            backdrop-filter: blur(12px);
            border-bottom: 1px solid var(--border-color);
            padding: 1rem 2rem;
            position: sticky;
            top: 0;
            z-index: 100;
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 1rem;
            flex-wrap: wrap;
        }}
        .brand {{
            display: flex;
            align-items: center;
            gap: 0.75rem;
        }}
        .brand-logo {{
            background: linear-gradient(135deg, #06b6d4, #3b82f6);
            color: white;
            font-weight: 800;
            padding: 0.4rem 0.8rem;
            border-radius: 8px;
            font-size: 0.9rem;
            letter-spacing: 0.05em;
        }}
        .brand-title {{
            font-size: 1.25rem;
            font-weight: 700;
            color: var(--text-main);
        }}
        .specs-bar {{
            display: flex;
            gap: 0.75rem;
            flex-wrap: wrap;
        }}
        .spec-chip {{
            background-color: #0f172a;
            border: 1px solid var(--border-color);
            padding: 0.35rem 0.75rem;
            border-radius: 20px;
            font-size: 0.85rem;
            color: var(--text-sub);
        }}
        .spec-chip strong {{
            color: var(--accent);
        }}
        .main-container {{
            display: flex;
            flex: 1;
            overflow: hidden;
        }}
        .sidebar {{
            width: 280px;
            background-color: #111827;
            border-right: 1px solid var(--border-color);
            overflow-y: auto;
            padding: 1rem;
            display: flex;
            flex-direction: column;
            gap: 0.5rem;
        }}
        .sidebar-title {{
            font-size: 0.75rem;
            text-transform: uppercase;
            letter-spacing: 0.08em;
            color: var(--text-sub);
            margin-bottom: 0.5rem;
            padding-left: 0.5rem;
        }}
        .nav-item {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 0.6rem 0.8rem;
            border-radius: 8px;
            text-decoration: none;
            color: var(--text-sub);
            transition: all 0.2s ease;
            border: 1px solid transparent;
        }}
        .nav-item:hover {{
            background-color: #1e293b;
            color: var(--text-main);
        }}
        .nav-item.active {{
            background-color: var(--card-bg);
            border-color: var(--accent);
            color: var(--text-main);
        }}
        .nav-year {{ font-weight: 700; color: var(--accent); margin-right: 0.4rem; }}
        .nav-model {{ flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
        .nav-stock {{ font-size: 0.75rem; color: var(--text-sub); margin-left: 0.4rem; }}
        .content {{
            flex: 1;
            padding: 2rem;
            overflow-y: auto;
        }}
        .gallery-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(340px, 1fr));
            gap: 1.5rem;
        }}
        .card {{
            background-color: var(--card-bg);
            border: 1px solid var(--border-color);
            border-radius: 12px;
            overflow: hidden;
            box-shadow: 0 4px 20px rgba(0, 0, 0, 0.3);
            transition: transform 0.2s ease, box-shadow 0.2s ease;
            display: flex;
            flex-direction: column;
        }}
        .card:hover {{
            transform: translateY(-4px);
            box-shadow: 0 8px 30px rgba(6, 182, 212, 0.15);
        }}
        .card-header {{
            padding: 0.8rem 1rem;
            display: flex;
            justify-content: space-between;
            align-items: center;
            background-color: rgba(15, 23, 42, 0.5);
            border-bottom: 1px solid var(--border-color);
        }}
        .view-tag {{
            font-weight: 600;
            font-size: 0.9rem;
            color: var(--accent);
        }}
        .external-link {{
            color: var(--text-sub);
            text-decoration: none;
            font-size: 0.8rem;
            transition: color 0.2s ease;
        }}
        .external-link:hover {{ color: var(--accent); }}
        .img-container {{
            width: 100%;
            height: 280px;
            background-color: #0f172a;
            display: flex;
            align-items: center;
            justify-content: center;
            overflow: hidden;
            position: relative;
        }}
        .img-container img {{
            width: 100%;
            height: 100%;
            object-fit: cover;
            transition: transform 0.3s ease;
            cursor: pointer;
        }}
        .img-container img:hover {{
            transform: scale(1.03);
        }}
        .no-img {{
            color: var(--text-sub);
            font-size: 0.9rem;
        }}
        footer {{
            padding: 1rem 2rem;
            text-align: center;
            font-size: 0.8rem;
            color: var(--text-sub);
            border-top: 1px solid var(--border-color);
            background-color: #0f172a;
        }}
    </style>
</head>
<body>
    <header>
        <div class="brand">
            <div class="brand-logo">PIC-A-PART</div>
            <div class="brand-title">{v.year} {v.model}</div>
        </div>
        <div class="specs-bar">
            <div class="spec-chip">Stock# <strong>{v.stock}</strong></div>
            <div class="spec-chip">VIN <strong>{v.vin or 'N/A'}</strong></div>
            <div class="spec-chip">Row <strong>{v.row}</strong></div>
            <div class="spec-chip">Store <strong>{v.store}</strong></div>
            <div class="spec-chip">Color <strong>{v.color}</strong></div>
            <div class="spec-chip">Set Date <strong>{v.set_date}</strong></div>
        </div>
    </header>

    <div class="main-container">
        <div class="sidebar">
            <div class="sidebar-title">Search Results ({len(self.vehicles)})</div>
            {sidebar_items_html}
        </div>
        <div class="content">
            <div class="gallery-grid">
                {image_cards_html}
            </div>
        </div>
    </div>

    <footer>
        Right-click any image to open in full resolution, copy, or save.
    </footer>

    <script>
        setInterval(async () => {{
            try {{
                await fetch('/heartbeat');
            }} catch(e) {{}}
        }}, 2000);
    </script>
</body>
</html>"""
        return html


_ACTIVE_SERVER: Optional[ImageServer] = None
_SERVER_LOCK = threading.Lock()


def start_image_server(vehicles: List[Vehicle], selected_idx: int = 0) -> int:
    global _ACTIVE_SERVER
    with _SERVER_LOCK:
        if _ACTIVE_SERVER is not None and _ACTIVE_SERVER.running:
            _ACTIVE_SERVER.vehicles = vehicles
            _ACTIVE_SERVER.selected_idx = max(0, min(selected_idx, len(vehicles) - 1)) if vehicles else 0
            _ACTIVE_SERVER.record_heartbeat()
            url = f"http://127.0.0.1:{_ACTIVE_SERVER.port}/?idx={_ACTIVE_SERVER.selected_idx}"
            webbrowser.open(url)
            return _ACTIVE_SERVER.port

        server = ImageServer(vehicles, selected_idx=selected_idx)
        port = server.start()
        _ACTIVE_SERVER = server
        return port


def stop_image_server():
    global _ACTIVE_SERVER
    with _SERVER_LOCK:
        if _ACTIVE_SERVER is not None:
            _ACTIVE_SERVER.stop()
            _ACTIVE_SERVER = None


def is_image_server_running() -> bool:
    with _SERVER_LOCK:
        return _ACTIVE_SERVER is not None and _ACTIVE_SERVER.running
