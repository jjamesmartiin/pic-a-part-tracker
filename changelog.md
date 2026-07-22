# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Search alert management module ([`picapart/alerts.py`](file:///home/jamesm/gitprojects/pic-a-part/picapart/alerts.py)) allowing users to save, manage, toggle, and check search queries as persistent alerts.
- Vehicle arrival tracking using VINs and stock numbers to ensure alert notifications only fire when new matching inventory is added.
- Desktop notification notifier ([`DesktopNotifier`](file:///home/jamesm/gitprojects/pic-a-part/picapart/notifier.py)) using `notify-send` for vehicle arrival notifications.
- Interactive "Manage Alerts & Monitoring" menu screen in [`menu.py`](file:///home/jamesm/gitprojects/pic-a-part/menu.py) for viewing, creating, editing, running, toggling, and deleting alerts.
- Added alert editing option `[e]` to Manage Alerts screen with pre-populated manufacturer, model, years, and arrival date filters.
- Quick alert creation hotkey `[a]` added to both the Search Results table and Recent Searches picker.
- Unit test suite ([`tests/test_alerts.py`](file:///home/jamesm/gitprojects/pic-a-part/tests/test_alerts.py)) covering alert storage, state management, editing, and vehicle detection logic.
