import re
import sys
import termios
import tty


def _getch():
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        ch = sys.stdin.read(1)
        if ch == "\x1b":
            seq = sys.stdin.read(2)
            ch = ch + seq
        return ch
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def pick(items: list[str], prompt: str = "Search") -> int | None:
    if not items:
        print("  (empty list)")
        return None

    filtered = items
    while True:
        print()
        for i, item in enumerate(filtered):
            print(f"  {i+1:>3}) {item}")
        print()

        if len(filtered) == 1:
            print(f"  -> {filtered[0]}")
            return items.index(filtered[0])

        choice = input(f"  {prompt} [#=select, text=filter, Enter=all, q=back]: ").strip()

        if choice.lower() in ("q", "quit", "exit"):
            return None
        if choice == "":
            return -1
        if choice.isdigit():
            idx = int(choice) - 1
            if 0 <= idx < len(filtered):
                return items.index(filtered[idx])
            print("  (invalid number)")

        query = choice.lower()
        filtered = [s for s in items if query in s.lower()]
        if not filtered:
            filtered = items
            print("  (no matches)")


def pick_years(items: list[int]) -> list[int] | None:
    if not items:
        return []

    items_str = [str(y) for y in items]
    selected = [False] * len(items)
    idx = 0
    scroll = 0
    page = 15
    mode = "checkbox"

    while True:
        if mode == "range":
            print()
            print("  RANGE MODE | type range (2003-2005), list (2003,2006), or 03-05")
            print("  Enter to go back to checkbox | q to cancel")
            inp = input("  Years: ").strip()
            if inp.lower() == "q":
                return None
            if inp == "":
                mode = "checkbox"
                continue
            result = []
            for p in re.split(r"[, ]+", inp):
                m = re.match(r"(\d{2,4})\s*-\s*(\d{2,4})", p)
                if m:
                    a, b = int(m.group(1)), int(m.group(2))
                    if a < 100:
                        a += 2000
                    if b < 100:
                        b += 2000
                    result.extend(y for y in items if min(a, b) <= y <= max(a, b))
                elif p.isdigit():
                    y = int(p)
                    if y < 100:
                        y += 2000
                    if y in items:
                        result.append(y)
            if result:
                return sorted(set(result))
            print("  (no matches)")
            continue

        total = len(items)
        scroll = max(0, min(scroll, total - page, idx - page + 1 if idx >= scroll + page else scroll))
        scroll = max(0, min(scroll, total - 1))
        if idx < scroll:
            scroll = idx
        if idx >= scroll + page:
            scroll = idx - page + 1

        print()
        header = f"  [{'x' if any(selected) else ' '}] {sum(selected)} selected"
        print(f"  {header}  |  \u2191\u2193 move  space toggle  / range  \u2190\u2192 switch  Enter confirm  q back")
        print()
        for i in range(scroll, min(scroll + page, total)):
            y = items_str[i]
            mark = "\u2713" if selected[i] else " "
            ptr = "\u25b6" if i == idx else " "
            print(f"  {ptr}[{mark}] {y}")
        print()

        ch = _getch()
        if ch == "q":
            return None
        if ch in ("\r", "\n"):
            picked = [items[i] for i, s in enumerate(selected) if s]
            return picked if picked else items
        if ch == " ":
            selected[idx] = not selected[idx]
        if ch == "/":
            mode = "range"
        if ch == "\x1b[A":
            idx = (idx - 1) % total
        elif ch == "\x1b[B":
            idx = (idx + 1) % total
        elif ch == "\x1b[D":
            mode = "range"
        elif ch == "\x1b[C":
            pass
