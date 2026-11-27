import curses
import datetime
import re
import sys
import time
from typing import Optional, List, Tuple


def _init_colors():
    if curses.has_colors():
        curses.start_color()
        curses.use_default_colors()
        curses.init_pair(1, curses.COLOR_CYAN, -1)                      # Header / Title
        curses.init_pair(2, curses.COLOR_BLACK, curses.COLOR_CYAN)      # Highlight bar
        curses.init_pair(3, curses.COLOR_GREEN, -1)                     # Checkmarks / Selected accent
        curses.init_pair(4, curses.COLOR_YELLOW, -1)                    # Warning / Subtitles
        curses.init_pair(5, curses.COLOR_WHITE, curses.COLOR_BLUE)       # Footer status bar


def set_cursor(visibility: int):
    try:
        curses.curs_set(visibility)
    except Exception:
        pass


def safe_addstr(stdscr, y: int, x: int, text: str, attr: int = 0):
    try:
        max_y, max_x = stdscr.getmaxyx()
        if 0 <= y < max_y and 0 <= x < max_x:
            available = max_x - x
            if y == max_y - 1:
                available = max(0, available - 1)
            if available > 0:
                if attr:
                    stdscr.addstr(y, x, text[:available], attr)
                else:
                    stdscr.addstr(y, x, text[:available])
    except Exception:
        pass


def draw_header(stdscr, title: str, subtitle: str = ""):
    max_y, max_x = stdscr.getmaxyx()
    title_str = f" Pic-A-Part Tracker — {title} "
    attr = curses.color_pair(1) | curses.A_BOLD if curses.has_colors() else curses.A_REVERSE
    safe_addstr(stdscr, 0, 0, title_str.center(max_x), attr)

    if subtitle and max_y > 1:
        sub_attr = curses.color_pair(4) if curses.has_colors() else 0
        safe_addstr(stdscr, 1, 2, subtitle, sub_attr)


def draw_footer(stdscr, key_hints: str):
    max_y, max_x = stdscr.getmaxyx()
    if max_y > 0:
        attr = curses.color_pair(5) if curses.has_colors() else curses.A_REVERSE
        safe_addstr(stdscr, max_y - 1, 0, f" {key_hints}".ljust(max_x), attr)


def confirm(stdscr, question: str) -> bool:
    """Single-key yes/no prompt. Returns True only on an explicit 'y'."""
    if stdscr is None or not sys.stdin.isatty():
        return True
    set_cursor(0)
    stdscr.clear()
    draw_header(stdscr, "Confirm")
    draw_footer(stdscr, "y = Yes | any other key = Cancel")
    safe_addstr(stdscr, 4, 4, question, curses.A_BOLD)
    stdscr.refresh()
    return stdscr.getch() in (ord('y'), ord('Y'))


def show_message(stdscr, title: str, message: str, status_type: str = "info", wait_key: bool = True):
    if stdscr is None or not sys.stdin.isatty():
        print(f"[{title}] {message}")
        return

    set_cursor(0)
    stdscr.clear()
    max_y, max_x = stdscr.getmaxyx()

    draw_header(stdscr, title)
    draw_footer(stdscr, "Press any key to continue..." if wait_key else "Please wait...")

    msg_lines = message.split("\n")
    start_y = max(2, (max_y - len(msg_lines)) // 2)

    for i, line in enumerate(msg_lines):
        y = start_y + i
        if y < max_y - 1:
            safe_addstr(stdscr, y, max(2, (max_x - len(line)) // 2), line)

    stdscr.refresh()
    if wait_key:
        stdscr.getch()


def show_popup_dialog(stdscr, title: str, lines: List[str], check_server_running=None) -> None:
    if stdscr is None or not sys.stdin.isatty():
        print(f"=== {title} ===")
        for l in lines:
            print(l)
        return

    set_cursor(0)
    stdscr.nodelay(True)

    max_y, max_x = stdscr.getmaxyx()

    max_line_len = max(len(l) for l in lines) if lines else 0
    box_w = max(64, min(max_x - 2, max_line_len + 6))
    box_h = len(lines) + 2

    start_y = max(0, (max_y - box_h) // 2)
    start_x = max(0, (max_x - box_w) // 2)

    border_attr = curses.color_pair(1) | curses.A_BOLD if curses.has_colors() else curses.A_BOLD

    title_str = f" {title} "
    dash_len = max(0, box_w - 2 - len(title_str))
    left_dash = dash_len // 2
    right_dash = dash_len - left_dash
    top_line = "┌" + ("─" * left_dash) + title_str + ("─" * right_dash) + "┐"
    safe_addstr(stdscr, start_y, start_x, top_line[:box_w], border_attr)

    for i, line_text in enumerate(lines):
        y = start_y + 1 + i
        content_space = box_w - 2
        padded_line = f" {line_text}".ljust(content_space)[:content_space]
        
        safe_addstr(stdscr, y, start_x, "│", border_attr)
        
        if "http://" in line_text or "https://" in line_text:
            url_attr = (curses.color_pair(3) | curses.A_BOLD) if curses.has_colors() else curses.A_UNDERLINE
            safe_addstr(stdscr, y, start_x + 1, padded_line, url_attr)
        else:
            safe_addstr(stdscr, y, start_x + 1, padded_line, 0)

        safe_addstr(stdscr, y, start_x + box_w - 1, "│", border_attr)

    bottom_line = "└" + ("─" * max(0, box_w - 2)) + "┘"
    safe_addstr(stdscr, start_y + len(lines) + 1, start_x, bottom_line[:box_w], border_attr)

    stdscr.refresh()

    try:
        while True:
            ch = stdscr.getch()
            if ch != -1:
                break
            if check_server_running and not check_server_running():
                time.sleep(0.3)
                break
            time.sleep(0.05)
    finally:
        stdscr.nodelay(False)


def prompt_text(stdscr, prompt_label: str, default: str = "") -> Optional[str]:
    if stdscr is None or not sys.stdin.isatty():
        try:
            val = input(f"{prompt_label}: ").strip()
            return val if val else default
        except (EOFError, KeyboardInterrupt):
            return None

    set_cursor(1)
    text = default
    while True:
        stdscr.clear()
        max_y, max_x = stdscr.getmaxyx()

        draw_header(stdscr, prompt_label)
        draw_footer(stdscr, "Enter Confirm | Esc Cancel | Backspace Edit")

        safe_addstr(stdscr, 4, 4, f"{prompt_label}: ", curses.A_BOLD)
        safe_addstr(stdscr, 4, 4 + len(prompt_label) + 2, f"{text}_")
        stdscr.refresh()

        ch = stdscr.getch()
        if ch in (10, 13, curses.KEY_ENTER):
            set_cursor(0)
            return text.strip()
        elif ch in (27,):  # Esc
            set_cursor(0)
            return None
        elif ch in (curses.KEY_BACKSPACE, 127, 8, ord('\b')):
            text = text[:-1]
        elif 32 <= ch <= 126:
            text += chr(ch)


def _pick_curses(stdscr, items: list[str], title: str = "Select Item", prompt: str = "Filter", default_idx: int = 0) -> Optional[int]:
    if not items:
        return None

    set_cursor(0)
    filter_str = ""
    idx = max(0, min(default_idx, len(items) - 1))
    scroll_top = 0

    while True:
        stdscr.clear()
        max_y, max_x = stdscr.getmaxyx()

        if filter_str:
            filtered = [(i, item) for i, item in enumerate(items) if filter_str.lower() in item.lower()]
        else:
            filtered = list(enumerate(items))

        if not filtered:
            idx = 0
        else:
            idx = max(0, min(idx, len(filtered) - 1))

        subtitle = f"{prompt}: {filter_str}_ ({len(filtered)} matches)" if filter_str else f"{prompt}: (type to search)"
        draw_header(stdscr, title, subtitle)
        draw_footer(stdscr, "↑/↓ Navigate | Type to search | Enter Select | Esc/q Back | Backspace Clear")

        start_row = 3
        visible_rows = max(1, max_y - start_row - 2)

        if idx < scroll_top:
            scroll_top = idx
        elif idx >= scroll_top + visible_rows:
            scroll_top = idx - visible_rows + 1
        scroll_top = max(0, min(scroll_top, max(0, len(filtered) - visible_rows)))

        for line_idx in range(visible_rows):
            item_idx = scroll_top + line_idx
            if item_idx >= len(filtered):
                break
            orig_i, item_text = filtered[item_idx]
            y = start_row + line_idx

            is_selected = (item_idx == idx)
            prefix = "▶ " if is_selected else "  "
            display_text = f"{prefix}{orig_i + 1:>3}) {item_text}".ljust(max_x - 4)

            attr = curses.color_pair(2) if is_selected and curses.has_colors() else (curses.A_REVERSE if is_selected else 0)
            safe_addstr(stdscr, y, 2, display_text, attr)

        if not filtered:
            attr = curses.color_pair(4) if curses.has_colors() else 0
            safe_addstr(stdscr, start_row + 1, 4, "(No matching items)", attr)

        stdscr.refresh()

        ch = stdscr.getch()

        if ch in (curses.KEY_UP, ord('k')):
            if idx > 0:
                idx -= 1
        elif ch in (curses.KEY_DOWN, ord('j')):
            if idx < len(filtered) - 1:
                idx += 1
        elif ch in (curses.KEY_PPAGE, 21):
            idx = max(0, idx - visible_rows)
        elif ch in (curses.KEY_NPAGE, 4):
            idx = min(len(filtered) - 1, idx + visible_rows)
        elif ch in (curses.KEY_HOME,):
            idx = 0
        elif ch in (curses.KEY_END,):
            idx = max(0, len(filtered) - 1)
        elif ch in (10, 13, curses.KEY_ENTER):
            if filtered:
                return filtered[idx][0]
        elif ch in (27,):  # Esc
            return None
        elif ch in (ord('q'), ord('Q')):
            if not filter_str:
                return None
            else:
                filter_str = ""
                idx = 0
        elif ch in (curses.KEY_BACKSPACE, 127, 8, ord('\b')):
            if filter_str:
                filter_str = filter_str[:-1]
                idx = 0
        elif 32 <= ch <= 126:
            filter_str += chr(ch)
            idx = 0


def _pick_fallback(items: list[str], prompt: str = "Search") -> Optional[int]:
    if not items:
        return None
    for i, item in enumerate(items):
        print(f"  {i+1:>3}) {item}")
    try:
        choice = input(f"  {prompt} [#=select, q=back]: ").strip()
        if choice.lower() in ("q", "quit", "exit"):
            return None
        if choice.isdigit():
            idx = int(choice) - 1
            if 0 <= idx < len(items):
                return idx
    except (EOFError, KeyboardInterrupt):
        return None
    return 0


def pick(items: list[str], prompt: str = "Search", default_idx: int = 0, stdscr=None, title: str = "Select Item") -> Optional[int]:
    if not items:
        return None
    if stdscr is not None:
        return _pick_curses(stdscr, items, title=title, prompt=prompt, default_idx=default_idx)
    elif sys.stdin.isatty():
        try:
            return curses.wrapper(lambda scr: (_init_colors(), _pick_curses(scr, items, title=title, prompt=prompt, default_idx=default_idx))[1])
        except Exception:
            return _pick_fallback(items, prompt)
    else:
        return _pick_fallback(items, prompt)


def pick_time_frame(stdscr=None, default_begin_date: str = "") -> Optional[str]:
    """
    Presents date/time range options with "Any time (All inventory)" at the VERY TOP as default.
    Returns begin_date string (YYYY-MM-DD) or "" for Any time.
    """
    options = [
        "Any time (All inventory)",
        "Today",
        "Last 3 days",
        "Last 7 days",
        "Last 14 days",
        "Last 30 days",
        "Custom date (YYYY-MM-DD)..."
    ]

    default_idx = 0
    if default_begin_date:
        now = datetime.datetime.now()
        today = now.strftime("%Y-%m-%d")
        d3 = (now - datetime.timedelta(days=3)).strftime("%Y-%m-%d")
        d7 = (now - datetime.timedelta(days=7)).strftime("%Y-%m-%d")
        d14 = (now - datetime.timedelta(days=14)).strftime("%Y-%m-%d")
        d30 = (now - datetime.timedelta(days=30)).strftime("%Y-%m-%d")

        if default_begin_date == today:
            default_idx = 1
        elif default_begin_date == d3:
            default_idx = 2
        elif default_begin_date == d7:
            default_idx = 3
        elif default_begin_date == d14:
            default_idx = 4
        elif default_begin_date == d30:
            default_idx = 5
        else:
            default_idx = 6

    idx = pick(options, prompt="Select time range", default_idx=default_idx, stdscr=stdscr, title="Select Vehicle Arrival Time Frame")
    if idx is None:
        return None

    now = datetime.datetime.now()
    if idx == 0:
        return ""
    elif idx == 1:
        return now.strftime("%Y-%m-%d")
    elif idx == 2:
        return (now - datetime.timedelta(days=3)).strftime("%Y-%m-%d")
    elif idx == 3:
        return (now - datetime.timedelta(days=7)).strftime("%Y-%m-%d")
    elif idx == 4:
        return (now - datetime.timedelta(days=14)).strftime("%Y-%m-%d")
    elif idx == 5:
        return (now - datetime.timedelta(days=30)).strftime("%Y-%m-%d")
    elif idx == 6:
        return prompt_text(stdscr, "Enter custom date (YYYY-MM-DD)", default=default_begin_date or now.strftime("%Y-%m-%d"))
    return ""


def _pick_years_curses(stdscr, items: list[int], selected_years: list[int] | str | None = None) -> Optional[list[int]]:
    if not items:
        return []

    set_cursor(0)
    items_str = [str(y) for y in items]
    
    sel_set = set()
    if selected_years:
        if isinstance(selected_years, str):
            sel_set = {int(y) for y in selected_years.split(",") if y.strip().isdigit()}
        else:
            sel_set = set(selected_years)

    selected = [y in sel_set for y in items]
    idx = 0
    scroll_top = 0

    while True:
        stdscr.clear()
        max_y, max_x = stdscr.getmaxyx()

        selected_count = sum(selected)
        subtitle = f"[{'✓' if any(selected) else ' '}] {selected_count} selected (Press Enter to confirm all if none checked)"
        draw_header(stdscr, "Select Vehicle Years", subtitle)
        draw_footer(stdscr, "↑/↓ Move | Space Toggle | a Toggle All | / Range Input | Enter Confirm | Esc/q Cancel")

        start_row = 3
        visible_rows = max(1, max_y - start_row - 2)

        if idx < scroll_top:
            scroll_top = idx
        elif idx >= scroll_top + visible_rows:
            scroll_top = idx - visible_rows + 1
        scroll_top = max(0, min(scroll_top, max(0, len(items) - visible_rows)))

        for line_idx in range(visible_rows):
            item_idx = scroll_top + line_idx
            if item_idx >= len(items):
                break
            y = start_row + line_idx
            year_val = items_str[item_idx]

            mark = "✓" if selected[item_idx] else " "
            is_selected = (item_idx == idx)
            prefix = "▶ " if is_selected else "  "
            display_text = f"{prefix}[{mark}] {year_val}".ljust(max_x - 4)

            if is_selected:
                attr = curses.color_pair(2) if curses.has_colors() else curses.A_REVERSE
            elif selected[item_idx] and curses.has_colors():
                attr = curses.color_pair(3)
            else:
                attr = 0
            safe_addstr(stdscr, y, 2, display_text, attr)

        stdscr.refresh()

        ch = stdscr.getch()

        if ch in (curses.KEY_UP, ord('k')):
            if idx > 0:
                idx -= 1
        elif ch in (curses.KEY_DOWN, ord('j')):
            if idx < len(items) - 1:
                idx += 1
        elif ch in (ord(' '),):
            selected[idx] = not selected[idx]
        elif ch in (ord('a'), ord('A')):
            all_sel = all(selected)
            selected = [not all_sel] * len(items)
        elif ch in (ord('/'),):
            range_str = prompt_text(stdscr, "Range (e.g. 2003-2005 or 03-05)")
            if range_str:
                for p in re.split(r"[, ]+", range_str):
                    m = re.match(r"(\d{2,4})\s*-\s*(\d{2,4})", p)
                    if m:
                        a, b = int(m.group(1)), int(m.group(2))
                        if a < 100: a += 2000
                        if b < 100: b += 2000
                        for i, y_val in enumerate(items):
                            if min(a, b) <= y_val <= max(a, b):
                                selected[i] = True
                    elif p.isdigit():
                        y_val = int(p)
                        if y_val < 100: y_val += 2000
                        if y_val in items:
                            selected[items.index(y_val)] = True
        elif ch in (10, 13, curses.KEY_ENTER):
            picked = [items[i] for i, s in enumerate(selected) if s]
            return picked if picked else items
        elif ch in (27, ord('q'), ord('Q')):
            return None


def pick_years(items: list[int], stdscr=None, selected_years: list[int] | str | None = None) -> Optional[list[int]]:
    if not items:
        return []
    if stdscr is not None:
        return _pick_years_curses(stdscr, items, selected_years=selected_years)
    elif sys.stdin.isatty():
        try:
            return curses.wrapper(lambda scr: (_init_colors(), _pick_years_curses(scr, items, selected_years=selected_years))[1])
        except Exception:
            return items
    else:
        return items
