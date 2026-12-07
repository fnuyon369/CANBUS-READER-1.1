"""Dekode Capture menjadi tabel sinyal (per pesan dan satu tabel lebar per siklus)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from .dbc import Dbc, decode_signal
from .recorder_csv import Capture, read_capture

ANCHOR_MESSAGE = "cell_1-4"          # frame pertama tiap siklus pengiriman BMS
_RE_CELL = re.compile(r"^cell_?(\d+)$")
_RE_TEMP = re.compile(r"^tempSensing(\d+)$")


def normalize_name(name: str) -> str:
    """cell1 / cell_9 -> cell_01 / cell_09; tempSensing3 -> temp_3."""
    if m := _RE_CELL.match(name):
        return f"cell_{int(m[1]):02d}"
    if m := _RE_TEMP.match(name):
        return f"temp_{int(m[1])}"
    return name


def decode_capture(dbc: Dbc, cap: Capture) -> dict[str, pd.DataFrame]:
    """Dekode semua frame dikenal -> {nama_pesan: DataFrame(time + sinyal)}."""
    out: dict[str, pd.DataFrame] = {}
    for cid, msg in dbc.messages.items():
        sel = cap.ids == cid
        if not sel.any():
            continue
        data, dlc = cap.data[sel], cap.dlc[sel]
        cols = {"time": cap.time[sel].astype("datetime64[ns]")}
        for sig in msg.signals:
            cols[normalize_name(sig.name)] = decode_signal(sig, data, dlc)
        out[msg.name] = pd.DataFrame(cols).sort_values("time", kind="stable").reset_index(drop=True)
    return out


def build_wide(messages: dict[str, pd.DataFrame], tolerance_ms: int = 100) -> pd.DataFrame:
    """Gabungkan semua pesan ke satu baris per siklus, berpatokan pada pesan jangkar."""
    if not messages:
        return pd.DataFrame()
    anchor_name = ANCHOR_MESSAGE if ANCHOR_MESSAGE in messages else max(messages, key=lambda k: len(messages[k]))
    wide = messages[anchor_name]
    tol = pd.Timedelta(milliseconds=tolerance_ms)
    for name, df in messages.items():
        if name == anchor_name:
            continue
        # buang kolom yang seluruhnya kosong (mis. sel 24 saat DLC pendek) agar tidak menimpa
        df = df.dropna(axis=1, how="all")
        wide = pd.merge_asof(wide, df, on="time", direction="nearest", tolerance=tol,
                             suffixes=("", f"__{name}"))
    # sel/sensor yang tidak pernah ada di data dibuang
    return wide.dropna(axis=1, how="all")


def add_derived(wide: pd.DataFrame) -> pd.DataFrame:
    """Kolom turunan yang dihitung aplikasi (bukan dari BMS)."""
    w = wide.copy()
    cells = [c for c in w.columns if re.fullmatch(r"cell_\d\d", c)]
    temps = [c for c in w.columns if re.fullmatch(r"temp_\d", c)]
    if cells:
        cv = w[cells]
        w["cell_sum_v"] = cv.sum(axis=1, min_count=1) / 1000.0
        w["cell_min_mv"] = cv.min(axis=1)
        w["cell_max_mv"] = cv.max(axis=1)
        w["cell_avg_mv"] = cv.mean(axis=1)
        w["cell_delta_mv"] = w["cell_max_mv"] - w["cell_min_mv"]
        arr = cv.to_numpy(dtype=float)
        empty = np.isnan(arr).all(axis=1)
        nums = np.array([int(c[-2:]) for c in cells])
        lo = nums[np.argmin(np.where(np.isnan(arr), np.inf, arr), axis=1)]
        hi = nums[np.argmax(np.where(np.isnan(arr), -np.inf, arr), axis=1)]
        w["cell_min_no"] = pd.array(np.where(empty, 0, lo), dtype="Int64").astype("Int64")
        w["cell_max_no"] = pd.array(np.where(empty, 0, hi), dtype="Int64").astype("Int64")
        w.loc[empty, ["cell_min_no", "cell_max_no"]] = pd.NA
    if temps:
        tv = w[temps]
        w["temp_min_c"] = tv.min(axis=1)
        w["temp_max_c"] = tv.max(axis=1)
        w["temp_delta_c"] = w["temp_max_c"] - w["temp_min_c"]
    if {"totalVoltage", "totalCurrent"} <= set(w.columns):
        w["power_kw"] = w["totalVoltage"] * w["totalCurrent"] / 1000.0
    return w


def find_gaps(time: pd.Series, threshold_s: float) -> pd.DataFrame:
    """Celah waktu antar-sampel yang lebih besar dari threshold."""
    dt = time.diff().dt.total_seconds()
    idx = dt.index[dt > threshold_s]
    return pd.DataFrame({
        "start": [time[i - 1] for i in idx],
        "end": [time[i] for i in idx],
        "duration_s": [float(dt[i]) for i in idx],
    })


@dataclass
class Recording:
    name: str
    files: list[dict]
    total_frames: int
    messages: dict[str, pd.DataFrame]
    wide: pd.DataFrame
    gaps: pd.DataFrame
    id_stats: pd.DataFrame
    units: dict[str, str] = field(default_factory=dict)

    @property
    def start(self) -> pd.Timestamp:
        return self.wide["time"].iloc[0]

    @property
    def end(self) -> pd.Timestamp:
        return self.wide["time"].iloc[-1]

    @property
    def coverage(self) -> float:
        """Porsi frame yang bisa didekode oleh DBC (0..1)."""
        s = self.id_stats
        return float(s.loc[s["known"], "frames"].sum() / max(s["frames"].sum(), 1))


def load_recording(paths: list[str | Path], dbc: Dbc, gap_threshold_s: float = 5.0,
                   chunksize: int = 250_000) -> Recording:
    """Baca file CSV berurutan -> Recording siap pakai."""
    cap = read_capture(paths, dbc.ids, chunksize=chunksize)
    messages = decode_capture(dbc, cap)
    wide = add_derived(build_wide(messages))
    units = {normalize_name(s.name): s.unit for m in dbc.messages.values() for s in m.signals}
    return Recording(
        name=Path(paths[0]).stem, files=cap.files, total_frames=cap.total_frames,
        messages=messages, wide=wide, gaps=find_gaps(wide["time"], gap_threshold_s),
        id_stats=cap.id_stats, units=units,
    )
