#!/usr/bin/env python3
"""Interactive Pic-A-Part tracker with history, browser, and image download (Full Screen TUI)."""

import curses
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from picapart import (
    PicAPartClient,
    Tracker,
    SearchQuery,
    StdoutNotifier,
    DesktopNotifier,
    EmailNotifier,
    MultiNotifier,
    photo_urls,
    add_alert,
    edit_alert,
    load_alerts,
    delete_alert,
    toggle_alert,
    check_alert,
    check_all_alerts,
    parse_years,
    year_of,
    start_image_server,
    stop_image_server,
    is_image_server_running,
    PHOTOS_DIR,
    count_photos,
    clear_photos,
)
from picapart.cli import (
    _init_colors,
    set_cursor,
    safe_addstr,
    draw_header,
    draw_footer,
    show_message,
    confirm,
    show_popup_dialog,
    prompt_text,
    pick,
    pick_years,
    pick_time_frame,
)
from picapart.history import load_history, add_entry, delete_entry, HistoryEntry


def get_available_years(client, make_name: str, model_name: str):
    try:
        data = client.get_parts_for_vehicle(make_name, model_name)
        years = data.get("parts_dropdowns", {}).keys()
        return sorted(int(y) for y in years if y.isdigit())
    except Exception:
        return []


def download_images(vehicles, out_dir: str | Path = PHOTOS_DIR) -> int:
    """Fetch yard photos for each vehicle. Returns how many files are available."""
    import requests

    if not vehicles:
        return 0
    dest = Path(out_dir)
    dest.mkdir(exist_ok=True)
    saved = 0
    for v in vehicles:
        for url in photo_urls(v):
            path = dest / f"{Path(url).stem}.jpg"
            if not path.is_file():
                try:
                    r = requests.get(url, timeout=10)
                except Exception:
                    continue
                if r.status_code != 200:
                    continue
                path.write_bytes(r.content)
            saved += 1
    return saved


SORT_COLUMNS = ["Year", "Model", "Row", "Store", "Color", "Stock#", "Set Date", "VIN"]


def _build_notifier():
    """Desktop notifications, plus email when PICAPART_SMTP_HOST/PICAPART_EMAIL_TO are set."""
    chain = [DesktopNotifier()]
    email = EmailNotifier.from_env()
    if email:
        chain.append(email)
    return MultiNotifier(chain) if len(chain) > 1 else chain[0]



def _sort_vehicles_key(v, col: str):
    if col == "Year":
        return (v.year or 0, "")
    elif col == "Model":
        return (v.model or "").lower()
    elif col == "Row":
        r = str(v.row or "")
        return (0, int(r)) if r.isdigit() else (1, r.lower())
    elif col == "Store":
        return (v.store or "").lower()
    elif col == "Color":
        return (v.color or "").lower()
    elif col == "Stock#":
        s = str(v.stock or "")
        return (0, int(s)) if s.isdigit() else (1, s.lower())
    elif col == "Set Date":
        d = str(v.set_date or "")
        parts = d.split("/")
        if len(parts) == 3 and all(p.isdigit() for p in parts):
            return (0, int(parts[2]), int(parts[0]), int(parts[1]))
        return (1, d.lower())
    elif col == "VIN":
        return (v.vin or "").lower()
    return ""


def show_results_table(stdscr, vehicles: list, subtitle: str = "", query_info: dict | None = None):
    if not vehicles:
        show_message(stdscr, "Search Results", "No vehicles found matching your criteria.")
        return

    set_cursor(0)
    scroll_top = 0
    idx = 0
    status_msg = ""
    status_timer = 0.0
    current_sort_col = None
    sort_asc = True

    while True:
        stdscr.clear()
        max_y, max_x = stdscr.getmaxyx()

        header_sub = subtitle or f"Found {len(vehicles)} vehicle(s)"
        if status_msg and time.time() < status_timer:
            header_sub = f"{header_sub}  |  {status_msg}"

        draw_header(stdscr, "Search Results", header_sub)
        draw_footer(stdscr, "↑/↓ Move | [s] Sort | [S/Ctrl+S] Save JSONL | [a] Create Alert | [o] Open Photos | [d] Download Images | [x] Clear Photos | Esc/q Back")

        start_row = 3
        col_format = "{:<6} {:<14} {:<6} {:<15} {:<10} {:<10} {:<12} {:<18}"
        headers = ["Year", "Model", "Row", "Store", "Color", "Stock#", "Set Date", "VIN"]
        if current_sort_col:
            indicator = " ▲" if sort_asc else " ▼"
            headers = [f"{h}{indicator}" if h == current_sort_col else h for h in headers]

        tbl_header = col_format.format(*headers)

        attr = curses.A_BOLD | (curses.color_pair(1) if curses.has_colors() else curses.A_REVERSE)
        safe_addstr(stdscr, start_row, 2, tbl_header.ljust(max_x - 4), attr)

        visible_rows = max(1, max_y - start_row - 3)

        if idx < scroll_top:
            scroll_top = idx
        elif idx >= scroll_top + visible_rows:
            scroll_top = idx - visible_rows + 1
        scroll_top = max(0, min(scroll_top, max(0, len(vehicles) - visible_rows)))

        for line_idx in range(visible_rows):
            v_idx = scroll_top + line_idx
            if v_idx >= len(vehicles):
                break
            v = vehicles[v_idx]
            y = start_row + 1 + line_idx

            row_str = col_format.format(
                str(v.year),
                v.model[:14],
                str(v.row),
                v.store[:15],
                v.color[:10],
                v.stock[:10],
                v.set_date[:12],
                v.vin[:18]
            )
            is_selected = (v_idx == idx)

            row_attr = curses.color_pair(2) if is_selected and curses.has_colors() else (curses.A_REVERSE if is_selected else 0)
            safe_addstr(stdscr, y, 2, row_str.ljust(max_x - 4), row_attr)

        stdscr.refresh()

        ch = stdscr.getch()

        if ch in (curses.KEY_UP, ord('k')):
            if idx > 0:
                idx -= 1
        elif ch in (curses.KEY_DOWN, ord('j')):
            if idx < len(vehicles) - 1:
                idx += 1
        elif ch in (curses.KEY_PPAGE, 21):
            idx = max(0, idx - visible_rows)
        elif ch in (curses.KEY_NPAGE, 4):
            idx = min(len(vehicles) - 1, idx + visible_rows)
        elif ch == ord('s'):
            col_idx = pick(SORT_COLUMNS, prompt="Sort by column", default_idx=0, stdscr=stdscr, title="Sort Search Results")
            if col_idx is not None:
                selected_col = SORT_COLUMNS[col_idx]
                if current_sort_col == selected_col:
                    sort_asc = not sort_asc
                else:
                    current_sort_col = selected_col
                    sort_asc = True
                vehicles.sort(key=lambda v: _sort_vehicles_key(v, selected_col), reverse=not sort_asc)
                direction_str = "asc" if sort_asc else "desc"
                status_msg = f"✓ Sorted by {selected_col} ({direction_str})"
                status_timer = time.time() + 3.0
        elif ch in (ord('S'), 19):
            with open("results.jsonl", "a") as f:
                for v in vehicles:
                    f.write(json.dumps({"year": v.year, "model": v.model, "stock": v.stock, "vin": v.vin, "store": v.store, "color": v.color}) + "\n")
            status_msg = f"✓ Saved {len(vehicles)} vehicle(s) to results.jsonl"
            status_timer = time.time() + 3.0
        elif ch in (ord('a'), ord('A')):
            seen = [v.vin for v in vehicles if v.vin] or [v.stock for v in vehicles if v.stock]
            qi = query_info or {}
            add_alert(
                makes=qi.get("makes", ""),
                models=qi.get("models", ""),
                years=qi.get("years", ""),
                begin_date=qi.get("begin_date", ""),
                seen_vins=seen,
            )
            m_str = qi.get("makes", "")
            md_str = qi.get("models", "")
            label = f"{m_str} {md_str}".strip() or "Search"
            status_msg = f"✓ Created alert for {label}"
            status_timer = time.time() + 3.0
        elif ch in (ord('o'), ord('O')):
            # Fetch the shown vehicle's photos first so the gallery can serve them locally.
            show_message(stdscr, "Preparing Photos", "Downloading photos for this vehicle...", status_type="info", wait_key=False)
            download_images([vehicles[idx]])
            port = start_image_server(vehicles, selected_idx=idx)
            v = vehicles[idx]
            url = f"http://127.0.0.1:{port}/?idx={idx}"

            popup_lines = [
                f"Vehicle: {v.year} {v.model} (Stock #{v.stock}, Row {v.row})",
                "",
                "Web gallery running! View photos in browser at:",
                url,
                "",
                "Press any key to close this dialog"
            ]
            show_popup_dialog(stdscr, "Web Server Running", popup_lines, check_server_running=is_image_server_running)
            status_msg = f"✓ Web gallery active at http://127.0.0.1:{port}"
            status_timer = time.time() + 4.0
        elif ch in (ord('d'), ord('D')):
            show_message(stdscr, "Downloading Images", "Downloading photos... Please wait...", status_type="info", wait_key=False)
            saved = download_images(vehicles)
            if saved:
                status_msg = f"✓ {saved} photo(s) available in {PHOTOS_DIR}/"
            else:
                status_msg = "✗ No photos downloaded (check network)"
            status_timer = time.time() + 3.0
        elif ch in (ord('x'), ord('X')):
            cached = count_photos()
            if not cached:
                status_msg = "Photo cache already empty"
                status_timer = time.time() + 3.0
            elif confirm(stdscr, f"Delete {cached} cached photo(s) from {PHOTOS_DIR}/?"):
                status_msg = f"✓ Cleared {clear_photos()} cached photo(s)"
                status_timer = time.time() + 3.0
            else:
                status_msg = "Photo cache left alone"
                status_timer = time.time() + 3.0
        elif ch in (27, ord('q'), ord('Q'), 10, 13, curses.KEY_ENTER):
            stop_image_server()
            break

    stop_image_server()


def show_history_picker(stdscr) -> HistoryEntry | None:
    curses.curs_set(0)
    idx = 0
    scroll_top = 0
    status_msg = ""
    status_timer = 0.0

    while True:
        entries = load_history()
        if not entries:
            show_message(stdscr, "Recent Searches", "No search history found.")
            return None

        if idx >= len(entries):
            idx = len(entries) - 1

        stdscr.clear()
        max_y, max_x = stdscr.getmaxyx()

        subtitle = "Select search to re-run"
        if status_msg and time.time() < status_timer:
            subtitle = f"{subtitle}  |  {status_msg}"

        draw_header(stdscr, "Recent Searches", subtitle)
        draw_footer(stdscr, "↑/↓ Move | Enter Re-run | [a] Set Alert | [d] Delete Entry | Esc/q Back")

        start_row = 3
        visible_rows = max(1, max_y - start_row - 2)

        if idx < scroll_top:
            scroll_top = idx
        elif idx >= scroll_top + visible_rows:
            scroll_top = idx - visible_rows + 1
        scroll_top = max(0, min(scroll_top, max(0, len(entries) - visible_rows)))

        for line_idx in range(visible_rows):
            entry_idx = scroll_top + line_idx
            if entry_idx >= len(entries):
                break
            entry = entries[entry_idx]
            y = start_row + line_idx

            is_selected = (entry_idx == idx)
            prefix = "▶ " if is_selected else "  "
            display_text = f"{prefix}{entry_idx + 1:>2}) {entry.label}".ljust(max_x - 4)[: max_x - 4]

            if is_selected:
                if curses.has_colors():
                    stdscr.attron(curses.color_pair(2))
                else:
                    stdscr.attron(curses.A_REVERSE)
                stdscr.addstr(y, 2, display_text)
                if curses.has_colors():
                    stdscr.attroff(curses.color_pair(2))
                else:
                    stdscr.attroff(curses.A_REVERSE)
            else:
                stdscr.addstr(y, 2, display_text)

        stdscr.refresh()

        ch = stdscr.getch()

        if ch in (curses.KEY_UP, ord('k')):
            if idx > 0:
                idx -= 1
        elif ch in (curses.KEY_DOWN, ord('j')):
            if idx < len(entries) - 1:
                idx += 1
        elif ch in (ord('a'), ord('A')):
            entry = entries[idx]
            add_alert(
                makes=entry.makes,
                models=entry.models,
                years=entry.years,
                begin_date=entry.begin_date,
                part_name=entry.part_name,
            )
            status_msg = f"✓ Created alert for {entry.makes} {entry.models}".strip()
            status_timer = time.time() + 3.0
        elif ch in (ord('d'), ord('D'), curses.KEY_DC):
            delete_entry(idx)
            status_msg = "✓ Deleted history entry"
            status_timer = time.time() + 3.0
            if idx >= len(entries) - 1 and idx > 0:
                idx -= 1
        elif ch in (10, 13, curses.KEY_ENTER):
            return entries[idx]
        elif ch in (27, ord('q'), ord('Q')):
            return None


def show_alerts_manager(stdscr, tracker, client):
    curses.curs_set(0)
    idx = 0
    scroll_top = 0
    status_msg = ""
    status_timer = 0.0

    while True:
        alerts = load_alerts()
        if idx >= len(alerts):
            idx = max(0, len(alerts) - 1)

        stdscr.clear()
        max_y, max_x = stdscr.getmaxyx()

        subtitle = f"{len(alerts)} alert(s) configured"
        if status_msg and time.time() < status_timer:
            subtitle = f"{subtitle}  |  {status_msg}"

        draw_header(stdscr, "Manage Alerts & Monitoring", subtitle)
        draw_footer(stdscr, "↑/↓ Move | Enter Run Alert | [c] Check All | [e] Edit | [t] Toggle | [d] Delete | [n] New Alert | Esc/q Back")

        start_row = 3
        visible_rows = max(1, max_y - start_row - 2)

        if not alerts:
            attr = curses.color_pair(4) if curses.has_colors() else 0
            safe_addstr(stdscr, start_row + 1, 4, "No active alerts configured. Press [n] to create a new search alert.", attr)
        else:
            if idx < scroll_top:
                scroll_top = idx
            elif idx >= scroll_top + visible_rows:
                scroll_top = idx - visible_rows + 1
            scroll_top = max(0, min(scroll_top, max(0, len(alerts) - visible_rows)))

            for line_idx in range(visible_rows):
                alert_idx = scroll_top + line_idx
                if alert_idx >= len(alerts):
                    break
                alert = alerts[alert_idx]
                y = start_row + line_idx

                is_selected = (alert_idx == idx)
                prefix = "▶ " if is_selected else "  "
                display_text = f"{prefix}{alert_idx + 1:>2}) {alert.label}".ljust(max_x - 4)[: max_x - 4]

                if is_selected:
                    row_attr = curses.color_pair(2) if curses.has_colors() else curses.A_REVERSE
                elif alert.enabled and curses.has_colors():
                    row_attr = curses.color_pair(3)
                else:
                    row_attr = 0

                safe_addstr(stdscr, y, 2, display_text, row_attr)

        stdscr.refresh()
        ch = stdscr.getch()

        if ch in (curses.KEY_UP, ord('k')):
            if idx > 0:
                idx -= 1
        elif ch in (curses.KEY_DOWN, ord('j')):
            if idx < len(alerts) - 1:
                idx += 1
        elif ch in (ord('e'), ord('E')):
            if alerts:
                curr_alert = alerts[idx]
                mfr_data = client.get_manufacturers()
                manufacturers = mfr_data.manufacturers
                models_data = mfr_data.models

                default_mfr_idx = 0
                if curr_alert.makes and curr_alert.makes in manufacturers:
                    default_mfr_idx = manufacturers.index(curr_alert.makes)

                make_idx = pick(manufacturers, prompt="Search manufacturer", default_idx=default_mfr_idx, stdscr=stdscr, title=f"Edit Alert — Select Manufacturer")
                if make_idx is None:
                    continue
                make_name = manufacturers[make_idx]

                models_list = [m[0] for m in models_data[make_idx]]
                default_model_idx = 0
                if curr_alert.models and curr_alert.models in models_list:
                    default_model_idx = models_list.index(curr_alert.models)

                model_idx = pick(models_list, prompt="Search model", default_idx=default_model_idx, stdscr=stdscr, title=f"Edit Alert — Select Model ({make_name})")
                if model_idx is None:
                    continue
                model_name = models_list[model_idx]

                years = get_available_years(client, make_name, model_name)
                if years:
                    picked = pick_years(years, stdscr=stdscr, selected_years=curr_alert.years)
                    if picked is None:
                        continue
                    years_str = ",".join(str(y) for y in picked)
                else:
                    years_str = prompt_text(
                        stdscr,
                        "Year range (e.g. 2016-2026, blank = all years)",
                        default=curr_alert.years,
                    )
                    if years_str is None:
                        continue

                begin_date = pick_time_frame(stdscr=stdscr, default_begin_date=curr_alert.begin_date)
                if begin_date is None:
                    continue

                updated_alert = edit_alert(idx, makes=make_name, models=model_name, years=years_str, begin_date=begin_date)
                if updated_alert:
                    status_msg = f"✓ Updated Alert '{updated_alert.name}'"
                    status_timer = time.time() + 3.0
        elif ch in (ord('t'), ord('T')):
            if alerts:
                toggle_alert(idx)
                status_msg = f"✓ Toggled alert '{alerts[idx].name}'"
                status_timer = time.time() + 3.0
        elif ch in (ord('d'), ord('D'), curses.KEY_DC):
            if alerts:
                deleted_name = alerts[idx].name
                delete_alert(idx)
                status_msg = f"✓ Deleted alert '{deleted_name}'"
                status_timer = time.time() + 3.0
                if idx >= len(alerts) - 1 and idx > 0:
                    idx -= 1
        elif ch in (ord('c'), ord('C')):
            if alerts:
                show_message(stdscr, "Checking Alerts", "Checking all alerts for new vehicle arrivals...", status_type="info", wait_key=False)
                notifier = _build_notifier()
                try:
                    results = check_all_alerts(tracker, notifier)
                    total_new = sum(len(v) for v in results.values())
                    status_msg = f"✓ Checked {len(alerts)} alert(s). Found {total_new} new vehicle(s)!"
                except Exception as e:
                    status_msg = f"⚠️ Connection error checking alerts"
                status_timer = time.time() + 4.0
        elif ch in (10, 13, curses.KEY_ENTER):
            if alerts:
                alert = alerts[idx]
                show_message(stdscr, "Checking Alert", f"Running check for '{alert.name}'...", status_type="info", wait_key=False)
                notifier = _build_notifier()
                try:
                    new_vehicles, full_result = check_alert(alert, tracker, notifier)
                    show_results_table(
                        stdscr,
                        full_result.vehicles,
                        subtitle=f"Alert '{alert.name}' ({len(new_vehicles)} new vehicles found)",
                        query_info={"makes": alert.makes, "models": alert.models, "years": alert.years, "begin_date": alert.begin_date}
                    )
                except Exception as e:
                    show_message(stdscr, "Connection Error", f"Failed to connect to Pic-A-Part server:\n{e}\n\nPlease check network connection and try again.")
        elif ch in (ord('n'), ord('N')):
            mfr_data = client.get_manufacturers()
            manufacturers = mfr_data.manufacturers
            models_data = mfr_data.models

            make_idx = pick(manufacturers, prompt="Search manufacturer", default_idx=0, stdscr=stdscr, title="Create Alert — Select Manufacturer")
            if make_idx is None:
                continue
            make_name = manufacturers[make_idx]

            models_list = [m[0] for m in models_data[make_idx]]
            model_idx = pick(models_list, prompt="Search model", default_idx=0, stdscr=stdscr, title=f"Create Alert — Select Model ({make_name})")
            if model_idx is None:
                continue
            model_name = models_list[model_idx]

            years = get_available_years(client, make_name, model_name)
            if years:
                picked = pick_years(years, stdscr=stdscr)
                if picked is None:
                    continue
                years_str = ",".join(str(y) for y in picked)
            else:
                years_str = prompt_text(
                    stdscr,
                    "Year range (e.g. 2016-2026, blank = all years)",
                    default="",
                )
                if years_str is None:
                    continue

            begin_date = pick_time_frame(stdscr=stdscr)
            if begin_date is None:
                continue

            alert = add_alert(makes=make_name, models=model_name, years=years_str, begin_date=begin_date)
            status_msg = f"✓ Created Alert for {make_name} {model_name} {years_str}".strip()
            status_timer = time.time() + 3.0
        elif ch in (27, ord('q'), ord('Q')):
            break


def run_test_suite_curses(stdscr):
    try:
        curses.endwin()
        print("\n" + "=" * 60)
        print("  Running pytest suite ...")
        print("=" * 60 + "\n")
        try:
            subprocess.run([sys.executable, "-m", "pytest", "tests/", "-v"], env={**os.environ, "PYTHONPATH": "."})
        except Exception as e:
            print(f"Error running tests: {e}")

        print("\n" + "-" * 60)
        input("Press Enter to return to main menu...")
    finally:
        try:
            curses.cbreak()
            curses.noecho()
            if hasattr(stdscr, "keypad"):
                stdscr.keypad(True)
            set_cursor(0)
            _init_colors()
        except Exception:
            pass
        try:
            stdscr.clear()
            stdscr.refresh()
        except Exception:
            pass


def main_curses(stdscr):
    _init_colors()

    client = PicAPartClient(store=0)
    tracker = Tracker(client)

    show_message(stdscr, "Pic-A-Part Tracker", "Loading manufacturers... Please wait...", status_type="info", wait_key=False)
    mfr_data = client.get_manufacturers()
    manufacturers = mfr_data.manufacturers
    models_data = mfr_data.models

    main_menu_options = [
        "Search Vehicles (Inventory & Arrivals)",
        "Recent Searches",
        "Manage Alerts & Monitoring",
        "Run Tests",
        "Exit"
    ]

    menu_idx = 0

    while True:
        idx = pick(main_menu_options, prompt="Select Option", default_idx=menu_idx, stdscr=stdscr, title="Main Menu")

        if idx is None or idx == 4:  # Exit
            break

        menu_idx = idx

        if idx == 3:  # Run Tests
            run_test_suite_curses(stdscr)
            continue

        if idx == 2:  # Manage Alerts & Monitoring
            show_alerts_manager(stdscr, tracker, client)
            continue

        if idx == 1:  # Recent Searches
            entry = show_history_picker(stdscr)
            if not entry:
                continue

            make_name = entry.makes
            model_name = entry.models
            year_str = entry.years
            begin_date = entry.begin_date

            show_message(stdscr, "Searching", f"Searching {make_name} {model_name}... Please wait...", status_type="info", wait_key=False)

            r = tracker.search(SearchQuery(makes=make_name, models=model_name, begin_date=begin_date))
            wanted = parse_years(year_str)
            all_vehicles = [v for v in r.vehicles if not wanted or year_of(v) in wanted]

            show_results_table(
                stdscr,
                all_vehicles,
                subtitle=f"{make_name} {model_name} ({year_str or 'All years'}) — {f'since {begin_date}' if begin_date else 'All inventory'}",
                query_info={"makes": make_name, "models": model_name, "years": year_str, "begin_date": begin_date}
            )
            continue

        if idx == 0:  # Search Vehicles (Inventory & Arrivals)
            make_idx = pick(manufacturers, prompt="Search manufacturer", default_idx=0, stdscr=stdscr, title="Select Manufacturer")
            if make_idx is None:
                continue
            make_name = manufacturers[make_idx]

            models_list = [m[0] for m in models_data[make_idx]]
            model_idx = pick(models_list, prompt="Search model", default_idx=0, stdscr=stdscr, title=f"Select Model ({make_name})")
            if model_idx is None:
                continue
            model_name = models_list[model_idx]

            show_message(stdscr, "Loading", f"Loading available years for {make_name} {model_name}...", status_type="info", wait_key=False)
            years = get_available_years(client, make_name, model_name)
            if years:
                years = pick_years(years, stdscr=stdscr)
                if years is None:
                    continue

            begin_date = pick_time_frame(stdscr=stdscr)
            if begin_date is None:
                continue

            show_message(stdscr, "Searching", f"Searching {make_name} {model_name}... Please wait...", status_type="info", wait_key=False)

            all_vehicles = []
            if years:
                for y in years:
                    q = SearchQuery(makes=make_name, models=model_name, years=str(y), begin_date=begin_date)
                    r = tracker.search(q)
                    all_vehicles.extend(r.vehicles)
            else:
                q = SearchQuery(makes=make_name, models=model_name, begin_date=begin_date)
                r = tracker.search(q)
                all_vehicles.extend(r.vehicles)

            years_str = ",".join(str(y) for y in years) if years else ""
            add_entry(
                makes=make_name,
                models=model_name,
                years=years_str,
                begin_date=begin_date,
            )

            show_results_table(
                stdscr,
                all_vehicles,
                subtitle=f"{make_name} {model_name} ({years_str if years_str else 'All years'}) — {f'since {begin_date}' if begin_date else 'All inventory'}",
                query_info={"makes": make_name, "models": model_name, "years": years_str, "begin_date": begin_date}
            )
            continue


def main():
    if sys.stdin.isatty():
        try:
            curses.wrapper(main_curses)
        except KeyboardInterrupt:
            pass
    else:
        print("Non-interactive mode not supported for TUI.")


if __name__ == "__main__":
    main()

