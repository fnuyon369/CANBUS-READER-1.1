"""Jendela utama BMS Analyzer."""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd
from PySide6 import QtCore, QtGui, QtWidgets

from ..analysis import key_events
from ..dataset import Recording
from ..dbc import Dbc
from ..exporter import export_csv, export_xlsx
from ..paths import DEFAULT_DBC, resource_path
from ..signals import DEFAULT_SELECTION, KPI, SERIES, fmt_num
from .chart import MultiAxisChart
from .widgets import CellBars, KpiCard, SeriesChecklist, make_card
from .worker import LoadWorker

BULAN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
WINDOWS = [("Semua", None), ("1 jam", 3600), ("15 mnt", 900), ("5 mnt", 300)]
GAP_S = 5.0


def fmt_int(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def h_label(text: str, cls: str = "h") -> QtWidgets.QLabel:
    lab = QtWidgets.QLabel(text.upper() if cls == "h" else text)
    lab.setProperty("class", cls)
    return lab


def hms(t: float) -> str:
    return pd.Timestamp(t, unit="s").strftime("%H:%M:%S")


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self, dbc_path: str | Path | None = None):
        super().__init__()
        self.setWindowTitle("CANBus READER Developed by Triono")
        self.resize(1360, 860)
        self.setAcceptDrops(True)
        icon = resource_path("assets/icon.ico")
        if icon.exists():
            self.setWindowIcon(QtGui.QIcon(str(icon)))
        self.dbc_path = Path(dbc_path) if dbc_path else resource_path(DEFAULT_DBC)
        self.dbc = Dbc.load(self.dbc_path)
        self.recs: list[Recording] = []
        self.rec: Recording | None = None
        self.paths: list[str] = []
        self.worker: LoadWorker | None = None
        self.x = np.empty(0)
        self.win_len: float | None = None
        self.cell_cols: list[str] = []
        self._build()
        self.checklist.set_selected(list(DEFAULT_SELECTION))

    # ------------------------------------------------------------ UI
    def _build(self) -> None:
        root = QtWidgets.QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        outer = QtWidgets.QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_bar())
        body = QtWidgets.QHBoxLayout()
        body.setSpacing(0)
        body.addWidget(self._build_side())
        body.addWidget(self._build_main(), 1)
        outer.addLayout(body, 1)
        self.progress = QtWidgets.QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setFixedWidth(160)
        self.progress.hide()
        self.statusBar().addPermanentWidget(self.progress)
        self.statusBar().showMessage("Buka file CSV CAN Recorder (Drag File Here.")

    def _build_bar(self) -> QtWidgets.QFrame:
        bar = QtWidgets.QFrame()
        bar.setObjectName("bar")
        bar.setFixedHeight(56)
        lay = QtWidgets.QHBoxLayout(bar)
        lay.setContentsMargins(20, 0, 20, 0)
        title = QtWidgets.QLabel("CANBus READER Developed by Triono")
        title.setObjectName("title")
        self.btn_open = QtWidgets.QPushButton("Buka CSV…")
        self.btn_dbc = QtWidgets.QPushButton("Muat DBC…")
        self.btn_export = QtWidgets.QPushButton("Ekspor…")
        self.btn_export.setEnabled(False)
        self.bar_info = QtWidgets.QLabel("")
        for w in (title, self.btn_open, self.btn_dbc, self.btn_export):
            lay.addWidget(w)
        lay.addStretch(1)
        lay.addWidget(self.bar_info)
        self.btn_open.clicked.connect(self.open_csv)
        self.btn_dbc.clicked.connect(self.load_dbc)
        self.btn_export.clicked.connect(self.export)
        return bar

    def _build_side(self) -> QtWidgets.QFrame:
        side = QtWidgets.QFrame()
        side.setObjectName("side")
        side.setFixedWidth(264)
        lay = QtWidgets.QVBoxLayout(side)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(8)
        lay.addWidget(h_label("Rekaman"))
        self.rec_list = QtWidgets.QListWidget()
        self.rec_list.setWordWrap(True)
        self.rec_list.setTextElideMode(QtCore.Qt.ElideNone)
        self.rec_list.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.rec_list.currentRowChanged.connect(self._select)
        lay.addWidget(self.rec_list)
        lay.addWidget(h_label("Definisi sinyal"))
        self.dbc_label = h_label("", "m")
        lay.addWidget(self.dbc_label)
        lay.addWidget(h_label("Sumber data"))
        src = QtWidgets.QPushButton("File CSV (aktif)")
        src.setObjectName("primary")
        live = QtWidgets.QPushButton("Live CAN USB (Under Development)")
        live.setEnabled(False)
        lay.addWidget(src)
        lay.addWidget(live)
        lay.addWidget(h_label("ID di luar DBC"))
        self.unk_label = h_label("", "m")
        lay.addWidget(self.unk_label)
        lay.addStretch(1)
        self._refresh_side_labels()
        return side

    def _build_main(self) -> QtWidgets.QWidget:
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 12)
        lay.setSpacing(12)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(12)
        self.kpis = {}
        for name, unit, col, dec in KPI:
            card = KpiCard(name, unit)
            self.kpis[col] = (card, dec)
            row.addWidget(card)
        lay.addLayout(row)
        self.tabs = QtWidgets.QTabWidget()
        self.tabs.addTab(self._build_chart_tab(), "Grafik")
        self.gap_table = self._table(["Mulai", "Selesai", "Durasi (detik)"])
        self.tabs.addTab(self.gap_table, "Celah")
        self.id_table = self._table(["CAN ID", "Frame", "Periode (ms)", "DLC", "Contoh data", "Didekode DBC"])
        self.tabs.addTab(self.id_table, "ID mentah")
        lay.addWidget(self.tabs, 1)
        return w

    @staticmethod
    def _table(headers: list[str]) -> QtWidgets.QTableWidget:
        t = QtWidgets.QTableWidget(0, len(headers))
        t.setHorizontalHeaderLabels(headers)
        t.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        t.horizontalHeader().setStretchLastSection(True)
        t.verticalHeader().hide()
        return t

    def _build_chart_tab(self) -> QtWidgets.QWidget:
        tab = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(tab)
        lay.setContentsMargins(0, 8, 0, 0)
        lay.setSpacing(12)
        card = make_card()
        cl = QtWidgets.QVBoxLayout(card)
        cl.setContentsMargins(16, 12, 16, 12)
        head = QtWidgets.QHBoxLayout()
        title = QtWidgets.QLabel("Grafik waktu")
        title.setStyleSheet("font-size:15px;font-weight:700;")
        self.count_label = h_label("", "m")
        self.hint_label = h_label("", "m")
        head.addWidget(title)
        head.addWidget(self.count_label)
        head.addWidget(self.hint_label)
        head.addStretch(1)
        head.addWidget(h_label("Timeframe", "m"))
        self.tf_group = QtWidgets.QButtonGroup(self)
        for i, (label, length) in enumerate(WINDOWS):
            b = QtWidgets.QPushButton(label)
            b.setCheckable(True)
            b.setChecked(i == 0)
            b.clicked.connect(lambda _=False, ln=length: self._set_timeframe(ln))
            self.tf_group.addButton(b)
            head.addWidget(b)
        self.btn_prev = QtWidgets.QPushButton("◀")
        self.btn_next = QtWidgets.QPushButton("▶")
        self.btn_prev.clicked.connect(lambda: self._pan(-1))
        self.btn_next.clicked.connect(lambda: self._pan(1))
        head.addWidget(self.btn_prev)
        head.addWidget(self.btn_next)
        cl.addLayout(head)
        self.checklist = SeriesChecklist()
        self.checklist.selectionChanged.connect(self._on_selection)
        cl.addWidget(self.checklist)
        self.chart = MultiAxisChart()
        self.chart.setMinimumHeight(250)
        self.chart.cursorMoved.connect(self._on_cursor)
        cl.addWidget(self.chart, 1)
        self.cursor_label = h_label("", "m")
        cl.addWidget(self.cursor_label)
        lay.addWidget(card, 1)

        bottom = QtWidgets.QHBoxLayout()
        bottom.setSpacing(12)
        c1 = make_card()
        l1 = QtWidgets.QVBoxLayout(c1)
        self.cell_title = QtWidgets.QLabel("Tegangan 23 sel (mV) pada kursor")
        self.cell_title.setStyleSheet("font-weight:700;")
        self.cells = CellBars()
        l1.addWidget(self.cell_title)
        l1.addWidget(self.cells, 1)
        c2 = make_card()
        l2 = QtWidgets.QVBoxLayout(c2)
        t2 = QtWidgets.QLabel("Peristiwa")
        t2.setStyleSheet("font-weight:700;")
        self.events = QtWidgets.QLabel("—")
        self.events.setWordWrap(True)
        self.events.setAlignment(QtCore.Qt.AlignTop)
        self.events.setStyleSheet("color:#596170;")
        l2.addWidget(t2)
        l2.addWidget(self.events, 1)
        bottom.addWidget(c1, 3)
        bottom.addWidget(c2, 2)
        wrap = QtWidgets.QWidget()
        wrap.setLayout(bottom)
        wrap.setFixedHeight(190)
        lay.addWidget(wrap)
        return tab

    # ------------------------------------------------------------ memuat data
    def dragEnterEvent(self, e: QtGui.QDragEnterEvent) -> None:
        if e.mimeData().hasUrls() and any(u.toLocalFile().lower().endswith(".csv") for u in e.mimeData().urls()):
            e.acceptProposedAction()

    def dropEvent(self, e: QtGui.QDropEvent) -> None:
        self.load_paths([u.toLocalFile() for u in e.mimeData().urls() if u.toLocalFile().lower().endswith(".csv")])

    def open_csv(self) -> None:
        files, _ = QtWidgets.QFileDialog.getOpenFileNames(self, "Pilih file CSV CAN Recorder", "", "CSV (*.csv)")
        self.load_paths(files)

    def load_dbc(self) -> None:
        f, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Pilih file DBC", "", "DBC (*.dbc)")
        if not f:
            return
        try:
            self.dbc, self.dbc_path = Dbc.load(f), Path(f)
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "DBC tidak bisa dibaca", str(e))
            return
        self._refresh_side_labels()
        if self.paths:
            self.load_paths(self.paths)

    def load_paths(self, paths: list[str]) -> None:
        if not paths or (self.worker and self.worker.isRunning()):
            return
        self.paths = list(paths)
        self.progress.show()
        for b in (self.btn_open, self.btn_dbc, self.btn_export):
            b.setEnabled(False)
        self.statusBar().showMessage(f"Membaca {len(paths)} file…")
        self.worker = LoadWorker(self.paths, self.dbc, self)
        self.worker.done.connect(self._loaded)
        self.worker.failed.connect(self._failed)
        self.worker.start()

    def _finish_loading(self) -> None:
        self.progress.hide()
        self.btn_open.setEnabled(True)
        self.btn_dbc.setEnabled(True)
        self.btn_export.setEnabled(self.rec is not None)

    def _loaded(self, recs: list) -> None:
        self._finish_loading()
        self.set_recordings(recs)

    def _failed(self, msg: str) -> None:
        self._finish_loading()
        self.statusBar().showMessage("Gagal membaca file.")
        QtWidgets.QMessageBox.critical(self, "Gagal membaca file", msg)

    # ------------------------------------------------------------ data -> tampilan
    def set_recordings(self, recs: list[Recording]) -> None:
        self.recs = recs
        self.rec_list.blockSignals(True)
        self.rec_list.clear()
        for n, r in enumerate(recs):
            s, e = r.start, r.end
            item = QtWidgets.QListWidgetItem(
                f"{chr(65 + n)} · {s.day} {BULAN[s.month - 1]} {s.year}\n"
                f"{s:%H:%M}–{e:%H:%M}\n{fmt_int(len(r.wide))} siklus · {len(r.files)} file")
            item.setSizeHint(QtCore.QSize(220, 84))
            self.rec_list.addItem(item)
        self.rec_list.setFixedHeight(min(90 * max(len(recs), 1) + 6, 330))
        self.rec_list.blockSignals(False)
        self.bar_info.setText(f"{len(recs)} rekaman · {self.dbc_path.name}")
        if recs:
            self.rec_list.setCurrentRow(0)
            self._select(0)

    def _select(self, i: int) -> None:
        if i < 0 or i >= len(self.recs):
            return
        self.rec = rec = self.recs[i]
        w = rec.wide
        self.x = w["time"].to_numpy().astype("datetime64[ns]").astype(np.int64) / 1e9
        series = {s.key: w[s.column].to_numpy(float) for s in SERIES if s.column in w.columns}
        gaps = [(g.start.timestamp() if False else pd.Timestamp(g.start).value / 1e9,
                 pd.Timestamp(g.end).value / 1e9) for g in rec.gaps.itertuples(index=False)]
        self.cell_cols = [c for c in w.columns if re.fullmatch(r"cell_\d\d", c)]
        self.chart.set_data(self.x, series, gaps, GAP_S)
        self.chart.set_selection(self.checklist.selected())
        self._set_timeframe(self.win_len)
        self.chart.set_cursor(float(self.x[len(self.x) // 2]))
        self._on_cursor(self.chart.cursor_time())
        self.events.setText("<br>".join("• " + e for e in key_events(rec)) or "—")
        self._fill_tables(rec)
        self._refresh_side_labels()
        self.btn_export.setEnabled(True)
        self.statusBar().showMessage(
            f"{fmt_int(rec.total_frames)} frame · {fmt_int(len(w))} siklus · cakupan DBC {rec.coverage:.0%}")

    def _fill_tables(self, rec: Recording) -> None:
        self.gap_table.setRowCount(len(rec.gaps))
        for r, g in enumerate(rec.gaps.itertuples(index=False)):
            for c, v in enumerate((f"{g.start:%d/%m/%Y %H:%M:%S}", f"{g.end:%d/%m/%Y %H:%M:%S}", fmt_num(g.duration_s, 1))):
                self.gap_table.setItem(r, c, QtWidgets.QTableWidgetItem(v))
        st = rec.id_stats.sort_values("id")
        self.id_table.setRowCount(len(st))
        for r, row in enumerate(st.itertuples(index=False)):
            vals = (row.id_hex, fmt_int(int(row.frames)), fmt_num(row.mean_period_ms, 1), row.dlc, row.sample,
                    "Ya" if row.known else "Tidak (belum ada definisi)")
            for c, v in enumerate(vals):
                self.id_table.setItem(r, c, QtWidgets.QTableWidgetItem(str(v)))
        self.id_table.resizeColumnsToContents()

    def _refresh_side_labels(self) -> None:
        n_msg = len(self.dbc.messages)
        if self.rec is None:
            self.dbc_label.setText(f"{self.dbc_path.name}\n{n_msg} pesan didefinisikan")
            self.unk_label.setText("—")
            return
        s = self.rec.id_stats
        known = int(s["known"].sum())
        self.dbc_label.setText(f"{self.dbc_path.name}\n{known} dari {n_msg} pesan muncul · {len(self.cell_cols)} sel\n"
                               f"Cakupan frame: {self.rec.coverage:.0%}")
        unk = s[~s["known"]]
        pct = unk["frames"].sum() / max(s["frames"].sum(), 1)
        self.unk_label.setText(f"{len(unk)} ID · {pct:.0%} frame\nTampil mentah di tab “ID mentah”")

    # ------------------------------------------------------------ interaksi
    def _on_selection(self, keys: list) -> None:
        n = len(keys)
        self.count_label.setText(f"{n}/3 data dipilih")
        self.hint_label.setText("· Maksimal 3, hapus centang untuk mengganti" if n >= 3 else "")
        self.chart.set_selection([k for k in keys if k in self.chart._series])

    def _set_timeframe(self, length: float | None) -> None:
        self.win_len = length
        if len(self.x) == 0:
            return
        x0, x1 = float(self.x[0]), float(self.x[-1])
        if length is None or length >= x1 - x0:
            self.chart.set_window(x0, x1)
        else:
            c = self.chart.cursor_time() if x0 <= self.chart.cursor_time() <= x1 else (x0 + x1) / 2
            t0 = min(max(c - length / 2, x0), x1 - length)
            self.chart.set_window(t0, t0 + length)
        self.btn_prev.setEnabled(length is not None)
        self.btn_next.setEnabled(length is not None)

    def _pan(self, direction: int) -> None:
        if len(self.x) == 0 or self.win_len is None:
            return
        t0, t1 = self.chart.window()
        x0, x1 = float(self.x[0]), float(self.x[-1])
        span = t1 - t0
        n0 = min(max(t0 + direction * span / 2, x0), max(x1 - span, x0))
        self.chart.set_window(n0, n0 + span)

    def _on_cursor(self, t: float) -> None:
        if self.rec is None or len(self.x) == 0:
            return
        i = int(np.clip(np.searchsorted(self.x, t), 0, len(self.x) - 1))
        if i > 0 and abs(self.x[i - 1] - t) < abs(self.x[i] - t):
            i -= 1
        in_gap = abs(self.x[i] - t) > GAP_S
        w = self.rec.wide
        for col, (card, dec) in self.kpis.items():
            card.set_text("—" if in_gap or col not in w else fmt_num(float(w[col].iloc[i]), dec))
        self.cursor_label.setText(f"Kursor {hms(t)}" + ("  ·  di dalam celah waktu (tidak ada data)" if in_gap else ""))
        if in_gap or not self.cell_cols:
            self.cells.set_values(np.empty(0))
            return
        v = w[self.cell_cols].iloc[i].to_numpy(float)
        self.cells.set_values(v)
        lo, hi = int(np.nanargmin(v)), int(np.nanargmax(v))
        self.cell_title.setText(f"Tegangan {len(v)} sel (mV) · min sel {lo + 1} = {fmt_num(v[lo], 0)} · "
                                f"maks sel {hi + 1} = {fmt_num(v[hi], 0)}")

    # ------------------------------------------------------------ ekspor
    def export(self) -> None:
        if self.rec is None:
            return
        default = f"hasil_decode_{self.rec.name[:17]}.xlsx"
        path, flt = QtWidgets.QFileDialog.getSaveFileName(self, "Ekspor hasil decode", default,
                                                          "Excel (*.xlsx);;CSV (*.csv)")
        if not path:
            return
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            if path.lower().endswith(".csv") or "CSV" in flt and not path.lower().endswith(".xlsx"):
                export_csv(self.rec, path)
            else:
                export_xlsx(self.rec, path, ", ".join(Path(f["path"]).name for f in self.rec.files), self.dbc_path.name)
            self.statusBar().showMessage(f"Tersimpan: {path}")
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Ekspor gagal", f"{type(e).__name__}: {e}")
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
