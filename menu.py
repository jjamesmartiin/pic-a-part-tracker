#!/usr/bin/env python3
"""Interactive Pic-A-Part tracker with year range selection."""

import sys
from datetime import datetime

from picapart import PicAPartClient, Tracker, SearchQuery, StdoutNotifier, FileNotifier
from picapart.cli import pick, pick_years


def get_available_years(client, make_name: str, model_name: str):
    try:
        data = client.get_parts_for_vehicle(make_name, model_name)
        years = data.get("parts_dropdowns", {}).keys()
        return sorted(int(y) for y in years if y.isdigit())
    except Exception:
        return []


def main():
    client = PicAPartClient(store=0)
    tracker = Tracker(client)
    notifier = StdoutNotifier()

    print("Loading manufacturers ...")
    mfr_data = client.get_manufacturers()
    manufacturers = mfr_data.manufacturers
    models_data = mfr_data.models
    print(f"Loaded {len(manufacturers)} manufacturers")

    while True:
        try:
            print("\n" + "=" * 50)
            print("  Pic-A-Part Tracker")
            print("=" * 50)
            print("  1) Search new vehicle arrivals (since date)")
            print("  2) Search vehicle inventory")
            print("  3) Run tests")
            print("  4) Exit")
            choice = input("\n  Choose [1-4]: ").strip()

            if choice == "4":
                print("  Bye!")
                break
            if choice == "3":
                import subprocess
                subprocess.run(["python", "-m", "pytest", "tests/", "-v"])
                continue
            if choice not in ("1", "2"):
                continue

            make_idx = pick(manufacturers, "Search manufacturer")
            if make_idx is None:
                continue
            if make_idx == -1:
                make_name = ""
                model_name = ""
                years = []
            else:
                make_name = manufacturers[make_idx]
                models = [m[0] for m in models_data[make_idx]]
                model_idx = pick(models, "Search model")
                if model_idx is None:
                    continue
                if model_idx == -1:
                    model_name = ""
                    years = []
                else:
                    model_name = models[model_idx]
                    print("  Loading available years ...")
                    years = get_available_years(client, make_name, model_name)
                    if years:
                        years = pick_years(years)
                        if years is None:
                            continue

            begin_date = ""
            if choice == "1":
                date_str = input("  Since date [YYYY-MM-DD, Enter=today]: ").strip()
                begin_date = date_str if date_str else datetime.now().strftime("%Y-%m-%d")

            if years:
                for y in years:
                    q = SearchQuery(makes=make_name, models=model_name, years=str(y), begin_date=begin_date)
                    r = tracker.search(q)
                    notifier.notify(r)
                    if r.vehicles:
                        if input("  Save results to file? [y/N]: ").strip().lower() == "y":
                            FileNotifier("results.jsonl").notify(r)
                            print("  Saved to results.jsonl")
            else:
                q = SearchQuery(makes=make_name, models=model_name, begin_date=begin_date)
                r = tracker.search(q)
                notifier.notify(r)

        except (EOFError, KeyboardInterrupt):
            print("\n  Bye!")
            break


if __name__ == "__main__":
    main()
