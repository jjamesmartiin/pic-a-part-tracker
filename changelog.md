# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Search alert management module ([`picapart/alerts.py`](file:///home/jamesm/gitprojects/pic-a-part/picapart/alerts.py)) allowing users to save, manage, toggle, edit, and check search queries as persistent alerts.
- Interactive "Manage Alerts & Monitoring" menu screen in [`menu.py`](file:///home/jamesm/gitprojects/pic-a-part/menu.py) for viewing, creating, editing, running, toggling, and deleting alerts.
- Alert edit option `[e]` on the Manage Alerts screen with pre-populated manufacturer, model, target year range `[✓]`, and arrival timeframe filters.
- Pre-selection support in [`picapart/cli.py`](file:///home/jamesm/gitprojects/pic-a-part/picapart/cli.py) (`pick_years` and `pick_time_frame`) to preserve and display previously selected years and dates when modifying alerts.
- Vehicle arrival tracking using VINs and stock numbers to ensure alert notifications only fire when new matching inventory is added.
- Desktop notification notifier ([`DesktopNotifier`](file:///home/jamesm/gitprojects/pic-a-part/picapart/notifier.py)) using `notify-send` for vehicle arrival notifications.
- Quick alert creation hotkey `[a]` added to both the Search Results table and Recent Searches picker.
- Centered modal popup overlay (`show_popup_dialog` in [`picapart/cli.py`](file:///home/jamesm/gitprojects/pic-a-part/picapart/cli.py)) displayed when pressing `[o]`. Shows a smaller centered popup window over the results screen (keeping the background visible) displaying the full server URL on a single line with instructions.
- Multi-threaded web server (`ThreadingHTTPServer` in [`picapart/image_server.py`](file:///home/jamesm/gitprojects/pic-a-part/picapart/image_server.py)) for rock-solid stability when browsing between different vehicles, loading image assets, or opening multiple tabs.
- Smooth browser navigation: eliminated premature server shutdowns on in-page car link clicks, allowing continuous browsing across all search results.
- HTTP connection retry strategy (`HTTPAdapter` & `Retry` in [`picapart/client.py`](file:///home/jamesm/gitprojects/pic-a-part/picapart/client.py)) with automatic session re-initialization to handle `RemoteDisconnected` / stale keep-alive connection drops from `nvpap.com`.
- Safe exception handling in [`menu.py`](file:///home/jamesm/gitprojects/pic-a-part/menu.py) for alert checks and network queries to display helpful error messages without crashing the curses interface.
- Comprehensive unit test suite ([`tests/test_alerts.py`](file:///home/jamesm/gitprojects/pic-a-part/tests/test_alerts.py), [`tests/test_cli.py`](file:///home/jamesm/gitprojects/pic-a-part/tests/test_cli.py), and [`tests/test_image_server.py`](file:///home/jamesm/gitprojects/pic-a-part/tests/test_image_server.py)) covering alert storage, state management, editing, pre-selection, image web server lifecycle, and vehicle detection logic.
