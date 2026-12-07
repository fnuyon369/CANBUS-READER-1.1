"""Analisis ringan di atas Recording: peristiwa penting dan statistik ringkasan."""
from __future__ import annotations

import pandas as pd

from .dataset import Recording
from .signals import SUMMARY, fmt_num


def _dur(seconds: float) -> str:
    s = int(round(seconds))
    if s >= 3600:
        return f"{s // 3600} j {s % 3600 // 60} mnt"
    if s >= 60:
        return f"{s // 60} mnt {s % 60} dtk"
    return f"{s} dtk"


def key_events(rec: Recording) -> list[str]:
    """Daftar peristiwa penting (teks) untuk panel 'Peristiwa'."""
    w, out = rec.wide, []
    hms = lambda ts: pd.Timestamp(ts).strftime("%H:%M:%S")

    def peak(col: str, label: str, unit: str, dec: int, largest: bool = True) -> None:
        if col in w and w[col].notna().any():
            i = w[col].idxmax() if largest else w[col].idxmin()
            out.append(f"{label} {fmt_num(w[col][i], dec)} {unit} · {hms(w['time'][i])}")

    peak("cell_delta_mv", "Diff Voltage puncak", "mV", 0)
    peak("temp_max_c", "Temperature puncak", "°C", 0)
    peak("soc", "SOC terendah", "%", 1, largest=False)
    peak("totalCurrent", "Current terendah", "A", 1, largest=False)
    peak("totalCurrent", "Current tertinggi", "A", 1)
    for g in rec.gaps.itertuples(index=False):
        out.append(f"Celah {_dur(g.duration_s)} · {hms(g.start)}–{hms(g.end)}")
    return out


def summary_stats(rec: Recording) -> list[tuple[str, str, float, float, float, int]]:
    """(nama, satuan, min, rata-rata, maks, jumlah) untuk tabel ringkasan."""
    rows = []
    for name, unit, col, _ in SUMMARY:
        if col in rec.wide:
            s = rec.wide[col].dropna()
            rows.append((name, unit, float(s.min()), float(s.mean()), float(s.max()), int(s.size)))
    return rows
