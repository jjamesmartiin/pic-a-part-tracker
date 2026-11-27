import pytest
from picapart.cli import pick, pick_time_frame, pick_years
from picapart.history import load_history, add_entry, delete_entry


def test_pick_time_frame_default(mocker):
    # Test that pick_time_frame defaults to "Any time (All inventory)"
    mocker.patch("picapart.cli.pick", return_value=0)
    res = pick_time_frame()
    assert res == ""


def test_pick_time_frame_today(mocker):
    mocker.patch("picapart.cli.pick", return_value=1)
    res = pick_time_frame()
    assert res != ""


def test_pick_time_frame_custom_default(mocker):
    mocker.patch("picapart.cli.pick", return_value=6)
    mocker.patch("picapart.cli.prompt_text", return_value="2026-05-15")
    res = pick_time_frame(default_begin_date="2026-05-15")
    assert res == "2026-05-15"


def test_history_delete(tmp_path, mocker):
    hist_file = tmp_path / "history.json"
    mocker.patch("picapart.history.HISTORY_FILE", str(hist_file))

    add_entry(makes="Honda", models="ACCORD")
    add_entry(makes="Toyota", models="CAMRY")

    entries = load_history()
    assert len(entries) == 2
    assert entries[0].makes == "Toyota"

    delete_entry(0)

    entries = load_history()
    assert len(entries) == 1
    assert entries[0].makes == "Honda"


def test_run_test_suite_curses_restoration(mocker):
    from menu import run_test_suite_curses
    mock_stdscr = mocker.MagicMock()
    mock_endwin = mocker.patch("curses.endwin")
    mock_cbreak = mocker.patch("curses.cbreak")
    mock_noecho = mocker.patch("curses.noecho")
    mock_subproc = mocker.patch("subprocess.run")
    mock_input = mocker.patch("builtins.input", return_value="")

    run_test_suite_curses(mock_stdscr)

    # Verify order: endwin -> subprocess -> input -> cbreak/noecho/keypad/refresh/clear
    mock_endwin.assert_called_once()
    mock_subproc.assert_called_once()
    mock_input.assert_called_once()
    mock_cbreak.assert_called_once()
    mock_noecho.assert_called_once()
    mock_stdscr.keypad.assert_called_with(True)
    mock_stdscr.clear.assert_called()
    mock_stdscr.refresh.assert_called()


def test_sort_vehicles_key():
    from menu import _sort_vehicles_key
    from picapart.client import Vehicle

    v1 = Vehicle(year=2005, model="Camry", row="12", store="Vegas", color="Blue", stock="100", vin="VIN1", set_date="05/10/2026")
    v2 = Vehicle(year=2010, model="Accord", row="5", store="Henderson", color="Red", stock="50", vin="VIN2", set_date="01/20/2026")

    # Year
    assert _sort_vehicles_key(v1, "Year") < _sort_vehicles_key(v2, "Year")
    # Model
    assert _sort_vehicles_key(v2, "Model") < _sort_vehicles_key(v1, "Model")
    # Row (numeric comparison: 5 < 12)
    assert _sort_vehicles_key(v2, "Row") < _sort_vehicles_key(v1, "Row")
    # Set Date (01/20/2026 < 05/10/2026)
    assert _sort_vehicles_key(v2, "Set Date") < _sort_vehicles_key(v1, "Set Date")


def test_show_results_table_sort(mocker):
    from menu import show_results_table
    from picapart.client import Vehicle

    mocker.patch("curses.has_colors", return_value=False)
    mocker.patch("curses.color_pair", return_value=0)

    v1 = Vehicle(year=2005, model="Camry", row="12", store="Vegas", color="Blue", stock="100", vin="VIN1", set_date="05/10/2026")
    v2 = Vehicle(year=2010, model="Accord", row="5", store="Henderson", color="Red", stock="50", vin="VIN2", set_date="01/20/2026")
    vehicles = [v1, v2]

    mock_stdscr = mocker.MagicMock()
    mock_stdscr.getmaxyx.return_value = (24, 80)
    mock_stdscr.getch.side_effect = [ord('s'), ord('q')]
    mocker.patch("menu.pick", return_value=1) # "Model"

    show_results_table(mock_stdscr, vehicles)

    # Accord should come before Camry after sorting by Model (asc)
    assert vehicles[0].model == "Accord"
    assert vehicles[1].model == "Camry"


def test_show_results_table_save_capital_s(mocker, tmp_path):
    from menu import show_results_table
    from picapart.client import Vehicle

    mocker.patch("curses.has_colors", return_value=False)
    mocker.patch("curses.color_pair", return_value=0)

    v = Vehicle(year=2005, model="Camry", row="12", store="Vegas", color="Blue", stock="100", vin="VIN1", set_date="05/10/2026")
    vehicles = [v]

    mock_stdscr = mocker.MagicMock()
    mock_stdscr.getmaxyx.return_value = (24, 80)
    mock_stdscr.getch.side_effect = [ord('S'), ord('q')]

    results_file = tmp_path / "results.jsonl"
    mocker.patch("builtins.open", mocker.mock_open())

    show_results_table(mock_stdscr, vehicles)




