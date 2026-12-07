"""Pemuatan file di thread terpisah supaya jendela tidak membeku."""
from __future__ import annotations

from PySide6 import QtCore

from ..dataset import load_recording
from ..dbc import Dbc
from ..recorder_csv import group_files


class LoadWorker(QtCore.QThread):
    done = QtCore.Signal(list)
    failed = QtCore.Signal(str)

    def __init__(self, paths: list[str], dbc: Dbc, parent=None):
        super().__init__(parent)
        self.paths, self.dbc = paths, dbc

    def run(self) -> None:
        try:
            recs = [load_recording(g, self.dbc) for g in group_files(self.paths)]
            self.done.emit(recs)
        except Exception as e:  # tampilkan pesan, jangan crash
            self.failed.emit(f"{type(e).__name__}: {e}")
