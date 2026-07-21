#!/usr/bin/env python3
"""Interactive Pic-A-Part tracker with history, browser, and image download (Full Screen TUI)."""

import curses
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from picapart import PicAPartClient, Tracker, SearchQuery, StdoutNotifier
from picapart.cli import (
    _init_colors,
    set_cursor,
    safe_addstr,
    draw_header,
    draw_footer,
    show_message,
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


def open_images(vehicles):
    if not vehicles:
        return
    seen = set()
    urls = []
    for v in vehicles:
        stock = v.stock
        if stock in seen:
            continue
        seen.add(stock)
        for view in ("back", "left", "right"):
            urls.append(f"https://nvpap.com/photos/{stock}_{view}.JPG")
    if urls:
        subprocess.run(["xdg-open", urls[0]] + urls[1:], stderr=subprocess.DEVNULL)


def download_images(vehicles, out_dir: str = "photos"):
    if not vehicles:
        return
    import requests
    dest = Path(out_dir)
    dest.mkdir(exist_ok=True)
    seen = set()
    for v in vehicles:
        stock = v.stock
        if stock in seen:
            continue
        seen.add(stock)
        for view in ("back", "left", "right"):
            url = f"https://nvpap.com/photos/{stock}_{view}.JPG"
            try:
                r = requests.get(url, timeout=10)
                if r.status_code == 200:
                    path = dest / f"{stock}_{view}.jpg"
                    path.write_bytes(r.content)
            except Exception:
                pass


def show_results_table(stdscr, vehicles: list, subtitle: str = ""):
    if not vehicles:
        show_message(stdscr, "Search Results", "No vehicles found matching your criteria.")
        return

    set_cursor(0)
    scroll_top = 0
    idx = 0
    status_msg = ""
    status_timer = 0.0

    while True:
        stdscr.clear()
        max_y, max_x = stdscr.getmaxyx()

        header_sub = subtitle or f"Found {len(vehicles)} vehicle(s)"
        if status_msg and time.time() < status_timer:
            header_sub = f"{header_sub}  |  {status_msg}"

        draw_header(stdscr, "Search Results", header_sub)
        draw_footer(stdscr, "↑/↓ Move | [s] Save JSONL | [o] Open Photos | [d] Download Images | Esc/q Back")

        start_row = 3
        col_format = "{:<6} {:<14} {:<6} {:<15} {:<10} {:<10} {:<12} {:<18}"
        tbl_header = col_format.format("Year", "Model", "Row", "Store", "Color", "Stock#", "Set Date", "VIN")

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
        elif ch in (ord('s'), ord('S')):
            with open("results.jsonl", "a") as f:
                for v in vehicles:
                    f.write(json.dumps({"year": v.year, "model": v.model, "stock": v.stock, "vin": v.vin, "store": v.store, "color": v.color}) + "\n")
            status_msg = f"✓ Saved {len(vehicles)} vehicle(s) to results.jsonl"
            status_timer = time.time() + 3.0
        elif ch in (ord('o'), ord('O')):
            open_images(vehicles)
            status_msg = "✓ Opening photos in browser"
            status_timer = time.time() + 3.0
        elif ch in (ord('d'), ord('D')):
            show_message(stdscr, "Downloading Images", "Downloading photos... Please wait...", status_type="info", wait_key=False)
            download_images(vehicles)
            status_msg = "✓ Saved photos to photos/ directory"
            status_timer = time.time() + 3.0
        elif ch in (27, ord('q'), ord('Q'), 10, 13, curses.KEY_ENTER):
            break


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
        draw_footer(stdscr, "↑/↓ Navigate | Enter Re-run Search | d Delete Entry | Esc/q Back")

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
        "Run Tests",
        "Exit"
    ]

    menu_idx = 0

    while True:
        idx = pick(main_menu_options, prompt="Select Option", default_idx=menu_idx, stdscr=stdscr, title="Main Menu")

        if idx is None or idx == 3:  # Exit
            break

        menu_idx = idx

        if idx == 2:  # Run Tests
            curses.def_shell_mode()
            curses.endwin()
            print("\n" + "=" * 50)
            print("  Running pytest suite ...")
            print("=" * 50 + "\n")
            subprocess.run(["python", "-m", "pytest", "tests/", "-v"], env={**os.environ, "PYTHONPATH": "."})
            input("\nPress Enter to return to menu...")
            curses.reset_shell_mode()
            stdscr.refresh()
            continue

        if idx == 1:  # Recent Searches
            entry = show_history_picker(stdscr)
            if not entry:
                continue

            make_name = entry.makes
            model_name = entry.models
            year_str = entry.years
            begin_date = entry.begin_date
            years = [int(y) for y in year_str.split(",") if y.strip().isdigit()] if year_str else []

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

            show_results_table(
                stdscr,
                all_vehicles,
                subtitle=f"{make_name} {model_name} ({year_str or 'All years'}) — {f'since {begin_date}' if begin_date else 'All inventory'}"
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

            add_entry(
                makes=make_name,
                models=model_name,
                years=",".join(str(y) for y in years) if years else "",
                begin_date=begin_date,
            )

            show_results_table(
                stdscr,
                all_vehicles,
                subtitle=f"{make_name} {model_name} ({','.join(str(y) for y in years) if years else 'All years'}) — {f'since {begin_date}' if begin_date else 'All inventory'}"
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
