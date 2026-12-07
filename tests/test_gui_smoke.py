from pathlib import Path

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")

from bms_analyzer import Dbc, load_recording
from bms_analyzer.sample import write_sample_csv

DBC = Path(__file__).resolve().parents[1] / "definitions" / "bms_batt_pack.dbc"


@pytest.fixture(scope="module")
def app():
    from PySide6 import QtWidgets
    from bms_analyzer.gui.theme import QSS
    a = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    a.setStyleSheet(QSS)
    return a


@pytest.fixture()
def window(app, tmp_path):
    from bms_analyzer.gui.main_window import MainWindow
    dbc = Dbc.load(DBC)
    f = tmp_path / "2025_01_01_080000_a.csv"
    write_sample_csv(f, dbc, 200, gap_after=100)
    w = MainWindow(DBC)
    w.show()
    w.set_recordings([load_recording([f], dbc)])
    app.processEvents()
    return w


def test_default_selection_and_kpi(window):
    assert window.checklist.selected() == ["vpack", "soc", "current"]
    assert window.kpis["totalVoltage"][0].value.text() != "—"
    assert window.count_label.text() == "3/3 data dipilih"


def test_max_three_checks(window):
    window.checklist.boxes["power"].setChecked(True)          # centang ke-4 harus ditolak
    assert len(window.checklist.selected()) == 3 and not window.checklist.boxes["power"].isChecked()
    assert not window.checklist.boxes["temp"].isEnabled()      # sisanya dinonaktifkan
    window.checklist.boxes["current"].setChecked(False)        # lepas satu -> bisa ganti
    assert window.checklist.boxes["temp"].isEnabled()
    window.checklist.boxes["temp"].setChecked(True)
    assert window.checklist.selected() == ["vpack", "soc", "temp"]


def test_timeframe_and_gap(window):
    x0, x1 = float(window.x[0]), float(window.x[-1])
    window._set_timeframe(60)
    t0, t1 = window.chart.window()
    assert t1 - t0 == pytest.approx(60, abs=1) and x0 <= t0 and t1 <= x1
    window._set_timeframe(None)
    g0, g1 = window.chart._gaps[0]
    window.chart.set_cursor((g0 + g1) / 2)                      # kursor di celah
    assert window.kpis["totalVoltage"][0].value.text() == "—"


def test_screenshot(window, tmp_path):
    assert window.grab().save(str(tmp_path / "shot.png"))


def test_selftest(tmp_path):
    from bms_analyzer.gui.app import selftest
    out = tmp_path / "r.txt"
    assert selftest(str(out)) == 0 and out.read_text().startswith("SELFTEST OK")
