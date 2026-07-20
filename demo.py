"""Demo: fetch vehicle inventory from nvpap.com Pic-A-Part."""

from picapart import PicAPartClient, Tracker, SearchQuery, StdoutNotifier


def main():
    client = PicAPartClient(store=0)
    tracker = Tracker(client)
    notifier = StdoutNotifier()

    makes_data = client.get_manufacturers()
    print(f"Loaded {len(makes_data.manufacturers)} manufacturers")

    queries = [
        SearchQuery.by_vehicle("Honda", "ACCORD"),
        SearchQuery.by_vehicle("Toyota", "CAMRY"),
        SearchQuery(makes="Ford"),
    ]

    for q in queries:
        result = tracker.search(q)
        notifier.notify(result)


if __name__ == "__main__":
    main()
