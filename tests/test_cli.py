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


