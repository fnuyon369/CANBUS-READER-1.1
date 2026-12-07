"""Widget kecil: kartu KPI, checklist data (maks 3), diagram batang 23 sel.""" # Ganti warna Cells
from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtWidgets

from ..signals import MAX_SELECTED, SERIES
from .theme import GRAPHITE, MUTED, RED, SLOT_COLORS


def make_card() -> QtWidgets.QFrame:
    f = QtWidgets.QFrame()
    f.setObjectName("card")
    return f


class KpiCard(QtWidgets.QFrame):
    def __init__(self, caption: str, unit: str):
        super().__init__()
        self.setObjectName("card")
        self.unit = unit
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(16, 8, 16, 10)
        lay.setSpacing(2)
        accent = QtWidgets.QFrame()
        accent.setObjectName("accent")
        accent.setFixedHeight(2)
        self.caption = QtWidgets.QLabel(caption)
        self.caption.setProperty("class", "m")
        self.caption.setStyleSheet(f"color:{MUTED};font-size:12px;")
        self.value = QtWidgets.QLabel("—")
        self.value.setObjectName("kpiValue")
        for w in (accent, self.caption, self.value):
            lay.addWidget(w)

    def set_text(self, text: str) -> None:
        self.value.setText(f"{text} {self.unit}" if text != "—" else "—")


class SeriesChecklist(QtWidgets.QWidget):
    """8 checkbox; maksimal 3 boleh tercentang. Urutan centang = urutan slot sumbu."""

    selectionChanged = QtCore.Signal(list)

    def __init__(self):
        super().__init__()
        grid = QtWidgets.QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(6)
        self.boxes: dict[str, QtWidgets.QCheckBox] = {}
        self.order: list[str] = []
        for n, s in enumerate(SERIES):
            cb = QtWidgets.QCheckBox(s.title)
            cb.toggled.connect(lambda checked, key=s.key: self._toggled(key, checked))
            self.boxes[s.key] = cb
            grid.addWidget(cb, n // 4, n % 4)
        self._refresh()

    def selected(self) -> list[str]:
        return list(self.order)

    def set_selected(self, keys) -> None:
        for key, cb in self.boxes.items():
            cb.blockSignals(True)
            cb.setChecked(key in keys)
            cb.blockSignals(False)
        self.order = [k for k in keys if k in self.boxes][:MAX_SELECTED]
        self._refresh()
        self.selectionChanged.emit(self.selected())

    def _toggled(self, key: str, checked: bool) -> None:
        if checked:
            if len(self.order) >= MAX_SELECTED:  # tolak centang ke-4
                cb = self.boxes[key]
                cb.blockSignals(True)
                cb.setChecked(False)
                cb.blockSignals(False)
                return
            self.order.append(key)
        elif key in self.order:
            self.order.remove(key)
        self._refresh()
        self.selectionChanged.emit(self.selected())

    def _refresh(self) -> None:
        full = len(self.order) >= MAX_SELECTED
        for key, cb in self.boxes.items():
            on = key in self.order
            cb.setEnabled(on or not full)
            color = SLOT_COLORS[self.order.index(key)] if on else None
            cb.setStyleSheet(f"color:{color}; font-weight:700;" if color else "")


class CellBars(pg.PlotWidget):
    """Tegangan per sel (mV) pada posisi kursor; sel terendah dan tertinggi disorot.

    Sumbu Y bernilai TETAP (Y_MIN..Y_MAX), tidak berubah mengikuti data.
    Ubah tiga konstanta di bawah untuk mengganti rentang.
    """

    Y_MIN = 2400   # mV, batas bawah tetap (juga dasar bar)
    Y_MAX = 3650   # mV, batas atas tetap
    Y_STEP = 100   # jarak label tick utama (mV)

    def __init__(self, n_cells: int = 23):
        super().__init__(background="w")
        self.n = n_cells
        self.setMouseEnabled(False, False)
        self.hideButtons()
        self.getPlotItem().showGrid(y=True, alpha=0.2)
        self.getAxis("bottom").setTicks([[(i + 1, str(i + 1)) for i in range(n_cells)]])
        self.setXRange(0.2, n_cells + 0.8, padding=0)

        # Sumbu Y tetap: diset sekali, auto-range dimatikan
        self.getViewBox().disableAutoRange(axis=pg.ViewBox.YAxis)
        self.setYRange(self.Y_MIN, self.Y_MAX, padding=0)
       ax = self.getAxis("left")
f = QtGui.QFont(); f.setPixelSize(10)
ax.setTickFont(f)                      # font kecil agar muat
ax.setStyle(tickTextOffset=4)
ax.setTicks([[(y, str(y)) for y in range(self.Y_MIN, self.Y_MAX + 1, self.Y_STEP)]])

        self.items: list[pg.BarGraphItem] = []

    def set_values(self, v: np.ndarray) -> None:
        for it in self.items:
            self.removeItem(it)
        self.items = []
        if v.size == 0 or not np.isfinite(v).any():
            return
        base = self.Y_MIN
        vc = np.clip(v, self.Y_MIN, self.Y_MAX)  # cegah bar keluar area chart
        x = np.arange(1, len(v) + 1)
        imin, imax = int(np.nanargmin(v)), int(np.nanargmax(v))
        normal = np.ones(len(v), bool)
        normal[[imin, imax]] = False
        for mask, color in ((normal, "#2CFF05"), (np.arange(len(v)) == imin, "#168002"), (np.arange(len(v)) == imax, "#25D904")):
            if mask.any():
                it = pg.BarGraphItem(x=x[mask], height=vc[mask] - base, y0=base, width=0.7, brush=color, pen=None)
                self.addItem(it)
                self.items.append(it)
