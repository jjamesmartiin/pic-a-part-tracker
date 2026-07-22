# Pic-A-Part Tracker & Monitoring Suite

An interactive Terminal User Interface (TUI) application and Python library for searching vehicle inventory at Pic-A-Part auto wrecking yards ([`nvpap.com`](https://nvpap.com)), setting persistent monitoring alerts, tracking new vehicle arrivals by VIN/stock number, sending desktop notifications, and launching an embedded multi-threaded HTML photo gallery server.

---

## Table of Contents

- [Overview](#overview)
- [Key Features](#key-features)
- [Architecture & Design](#architecture--design)
- [Module Breakdown](#module-breakdown)
- [How It Works](#how-it-works)
  - [Inventory Search & HTML Scraping](#inventory-search--html-scraping)
  - [Persistent Search Alerts & Arrival Tracking](#persistent-search-alerts--arrival-tracking)
  - [Embedded Image Web Server](#embedded-image-web-server)
  - [Resilient HTTP Network Layer](#resilient-http-network-layer)
- [Keyboard Shortcuts](#keyboard-shortcuts)
- [Installation & Setup](#installation--setup)
- [Running Tests](#running-tests)

---

## Overview

The **Pic-A-Part Tracker** provides a full-screen TUI for salvage yard inventory tracking. It automates searching vehicle arrivals by Make, Model, Year Range, and Timeframe, persisting queries as background alerts, and serving vehicle photo galleries locally for high-resolution inspection.

<img width="1541" height="646" alt="image" src="https://github.com/user-attachments/assets/a66d427f-e0ea-4d8e-a0ab-0c2d05d47e5c" />

---

## Key Features

- **Full-Screen Curses TUI**: Interactive full-screen terminal interface with fuzzy text search, scrollable tables, custom popups, and keyboard navigation.
- **Persistent Search Alerts**: Create, edit, toggle, run, and delete search alerts. Alert queries are saved to `~/.picapart_alerts`.
- **New Arrival Detection**: Tracks seen Vehicle Identification Numbers (VINs) and Stock numbers per alert so notifications fire **only** when new matching cars arrive in the yard.
- **Desktop Notifications**: System desktop notifications via `notify-send` (`DesktopNotifier`) when new vehicles are detected.
- **Embedded Photo Web Server**: Multi-threaded HTTP web server (`ThreadingHTTPServer`) launched via `[o]` key. Displays a responsive dark-mode HTML gallery with Back, Left, and Right vehicle views. Supports right-clicking to open/save full-res photos and navigating between matching search result cars directly in the browser.
- **Pre-Populated Alert Editing**: Press `[e]` on any saved alert to modify filters. Previous manufacturer, model, target year range (`[✓]`), and arrival date window are automatically pre-selected.
- **Resilient Connection Retry Engine**: Custom `HTTPAdapter` retry strategy with automatic session re-connection to handle `RemoteDisconnected` / stale keep-alive connection drops from `nvpap.com`.
- **Search History & Data Export**: Saves past queries (`~/.picapart_history`), converts search entries into alerts with `[a]`, or exports vehicle search results to `results.jsonl`.
- **Nix Shell Integration**: Reproducible development environment via `shell.nix`.

---

## Architecture & Design

```
                     ┌──────────────────────────────────────────┐
                     │            menu.py (TUI Entry)           │
                     └────────────────────┬─────────────────────┘
                                          │
        ┌─────────────────────────────────┼─────────────────────────────────┐
        │                                 │                                 │
┌───────▼────────┐              ┌─────────▼────────┐              ┌─────────▼────────┐
│  cli.py (TUI)  │              │    alerts.py     │              │ image_server.py  │
│ - Headers      │              │ - Alert Model    │              │ - ThreadingHTTP  │
│ - Table View   │              │ - VIN Diffing    │              │ - HTML Gallery   │
│ - Popups       │              │ - Alert Storage  │              │ - Heartbeat      │
└────────────────┘              └─────────┬────────┘              └──────────────────┘
                                          │
                                ┌─────────▼────────┐
                                │   tracker.py     │
                                │ - Search Engine  │
                                └─────────┬────────┘
                                          │
                                ┌─────────▼────────┐
                                │    client.py     │
                                │ - Session Retry  │
                                │ - HTML Parsing   │
                                └─────────┬────────┘
                                          │
                                ┌─────────▼────────┐
                                │    nvpap.com     │
                                └──────────────────┘
```

---

## Module Breakdown

| Module | Description |
| :--- | :--- |
| [`menu.py`](file:///home/jamesm/gitprojects/pic-a-part/menu.py) | Application entry point and Curses main event loop. Renders menus, tables, popups, and handles key bindings. |
| [`picapart/client.py`](file:///home/jamesm/gitprojects/pic-a-part/picapart/client.py) | Low-level HTTP client. Interfaces with `nvpap.com` AJAX endpoints and JSON lookup caches. Handles session retries and HTML regex table parsing. |
| [`picapart/tracker.py`](file:///home/jamesm/gitprojects/pic-a-part/picapart/tracker.py) | High-level search engine. Maps multi-year searches into parallel client queries and aggregates `Vehicle` objects. |
| [`picapart/alerts.py`](file:///home/jamesm/gitprojects/pic-a-part/picapart/alerts.py) | Search alert persistence engine. Manages `Alert` data objects, `seen_vins` diffing, alert toggling, editing, and execution. |
| [`picapart/image_server.py`](file:///home/jamesm/gitprojects/pic-a-part/picapart/image_server.py) | Multi-threaded HTTP server (`ThreadingHTTPServer`). Renders an HTML5/CSS3 gallery page with auto-assigned free port and JS heartbeat monitoring. |
| [`picapart/notifier.py`](file:///home/jamesm/gitprojects/pic-a-part/picapart/notifier.py) | Notification dispatcher supporting `StdoutNotifier`, `FileNotifier`, `DesktopNotifier`, and `MultiNotifier`. |
| [`picapart/cli.py`](file:///home/jamesm/gitprojects/pic-a-part/picapart/cli.py) | Curses UI helper component library (headers, footers, search filter pickers, multi-select year lists, date pickers, centered popup modal overlays). |
| [`picapart/history.py`](file:///home/jamesm/gitprojects/pic-a-part/picapart/history.py) | Search history manager backing `~/.picapart_history`. |

---

## How It Works

### Inventory Search & HTML Scraping

1. `PicAPartClient` fetches manufacturer and model definitions from `https://nvpap.com/vehicles_lookup_cache/Manufacturers.json`.
2. When a search is initiated, `PicAPartClient.get_vehicles()` sends a `POST` request to `https://nvpap.com/wp-admin/admin-ajax.php` with `action=getVehicles`.
3. The server returns raw HTML containing a `<table>` of results. `_parse_vehicle_results()` extracts Year, Model, Row, Store, Color, Stock #, VIN, and Set Date into `Vehicle` dataclass instances using regular expressions.

### Persistent Search Alerts & Arrival Tracking

1. Alerts are stored as JSON in `~/.picapart_alerts`.
2. Each `Alert` object contains search parameters (`makes`, `models`, `years`, `begin_date`, `part_name`) and a list of `seen_vins`.
3. When `check_alert()` runs:
   - Queries `Tracker.search()` for matching vehicles.
   - Filters out vehicles whose VIN or Stock number already exists in `seen_vins`.
   - Returns only **newly arrived** vehicles and appends their VINs/Stock numbers to `seen_vins`.
   - If new vehicles are found and a `Notifier` is present, dispatches desktop notifications via `notify-send`.

### Embedded Image Web Server

1. When `[o]` is pressed on a search result:
   - `start_image_server()` instantiates `ImageServer` and binds a `ThreadingHTTPServer` to `127.0.0.1:0` (OS-assigned free port).
   - Launches the web browser pointing to `http://127.0.0.1:<port>/?idx=<selected_idx>`.
   - Displays a centered modal popup window overlay (`show_popup_dialog`) in the TUI containing the single-line web server URL.
2. The web page renders:
   - Vehicle specs header (Stock#, VIN, Row, Store, Color, Set Date).
   - Image cards for **Back View**, **Left View**, and **Right View** fetched from `https://nvpap.com/photos/{stock}_{view}.JPG`.
   - Sidebar navigation allowing seamless switching between all vehicles in the search query results without reloading or closing the server.
3. The server runs concurrently using multi-threading (`ThreadingHTTPServer`) and tracks client heartbeat pings (`/heartbeat`). If the browser tab is closed and no heartbeats are received for 15 seconds, the background watcher thread automatically shuts down the HTTP server.

### Resilient HTTP Network Layer

To handle intermittent connection drops (`http.client.RemoteDisconnected` / TCP keep-alive timeouts from `nvpap.com`):
- `PicAPartClient` mounts an `HTTPAdapter` configured with `urllib3.util.Retry` (3 retries, exponential backoff).
- `_request_with_retry()` catches `ConnectionError` and `ChunkedEncodingError` exceptions. If `nvpap.com` drops an idle connection, the client re-initializes its `Session` with a fresh TCP connection pool and retries automatically.
- High-level Curses screens wrap network operations in `try...except` blocks to display user-friendly popups instead of crashing the interface.

---

## Keyboard Shortcuts

### Main Menu
- `↑ / ↓` or `k / j`: Move selection cursor
- `Enter`: Select menu item

### Search Results Screen
- `↑ / ↓` or `k / j`: Move row selection
- `PageUp / PageDown`: Scroll pages
- `[o]`: Start local HTML web server & open vehicle photo gallery
- `[a]`: Create persistent alert from current search criteria
- `[s]`: Save current vehicle results to `results.jsonl`
- `[d]`: Download vehicle photo files locally to `photos/`
- `Esc` / `q`: Return to previous menu

### Manage Alerts & Monitoring Screen
- `↑ / ↓` or `k / j`: Move alert selection
- `Enter`: Run manually for selected alert
- `[e]`: Edit selected alert (pre-populates make, model, years `[✓]`, date window)
- `[t]`: Toggle alert ON/OFF
- `[d]`: Delete selected alert
- `[c]`: Check all enabled alerts for new arrivals
- `[n]`: Create a new search alert
- `Esc` / `q`: Return to main menu

---

## Installation & Setup

### Prerequisites

- Python 3.12+
- `libncurses` (standard on Linux/macOS)
- `libnotify` / `notify-send` (optional, for desktop notifications)

### Quick Start (Nix Shell)

If you have [Nix](https://nixos.org/) installed:

```bash
nix-shell
```

The shell environment will automatically pull Python 3.12, `requests`, `pytest`, `pytest-mock`, and launch `menu.py`.

### Manual Setup

1. Clone the repository:
   ```bash
   git clone https://github.com/jamesm/pic-a-part.git
   cd pic-a-part
   ```

2. Run the application:
   ```bash
   python3 menu.py
   ```

---

## Running Tests

Run the complete pytest suite:

```bash
nix-shell --run "PYTHONPATH=. pytest" < /dev/null
```

Or using standard python:

```bash
PYTHONPATH=. pytest
```

The test suite (`tests/test_alerts.py`, `tests/test_cli.py`, `tests/test_client.py`, `tests/test_image_server.py`) covers:
- Alert creation, loading, saving, editing, toggling, and deletion.
- VIN diffing and new vehicle arrival detection logic.
- Pre-selection helpers (`pick_years`, `pick_time_frame`).
- `PicAPartClient` HTTP request parsing and session resilience.
- Embedded `ImageServer` lifecycle, HTTP endpoints (`/`, `/heartbeat`, `/close`), and multi-car rendering.
