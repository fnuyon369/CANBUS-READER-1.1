"""Pembuat data CSV sintetis (format CAN recorder) untuk uji otomatis dan selftest.

Nilai fisik di-encode kembali ke byte memakai definisi DBC, jadi hasilnya bisa
dibandingkan dengan hasil decode (uji bolak-balik).
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta
from pathlib import Path

from .dbc import Dbc, Message
from .dataset import normalize_name

# urutan frame dalam satu siklus (cell_1-4 sebagai jangkar)
CYCLE_IDS = [0x0E640D09, 0x0E650D09, 0x0E660D09, 0x0E670D09, 0x0E680D09, 0x0E690D09,
             0x0E6C0D09, 0x0A6D0D09, 0x0A6E0D09, 0x0A6F0D09, 0x0A700D09]
N_CELLS = 23
HEADER = "Index,System Time,Time Stamp,Channel,Direction,ID,Type,Format,DLC,Data"


def encode(msg: Message, values: dict[str, float]) -> bytes:
    """Encode nilai fisik (kunci = nama sinyal DBC) menjadi byte frame."""
    sigs = [s for s in msg.signals if s.name in values]
    if not sigs:
        return b""
    buf = bytearray(max(s.max_byte for s in sigs) + 1)
    for s in sigs:
        raw = round((values[s.name] - s.offset) / s.scale)
        raw &= (1 << s.length) - 1
        for i, p in enumerate(s.bit_positions()):  # MSB lebih dulu
            if (raw >> (s.length - 1 - i)) & 1:
                buf[p >> 3] |= 1 << (p & 7)
    return bytes(buf)


def cycle_values(k: int, n: int) -> dict[str, float]:
    """Nilai fisik sintetis untuk siklus ke-k dari n."""
    f = k / max(n - 1, 1)
    v = 75.6 - 12.0 * f + 0.4 * math.sin(k / 9)
    cur = -9 + 6 * math.sin(k / 15) + (5 if k % 97 < 6 else 0)
    soc = 99.0 - 50.0 * f
    base = v / N_CELLS * 1000
    vals: dict[str, float] = {}
    cells = [base + 3 * math.sin(i + k / 20) for i in range(N_CELLS)]
    for i, c in enumerate(cells, start=1):
        vals[f"cell{i}" if i <= 8 else f"cell_{i}"] = round(c)
    temps = [27 + 6 * f + i * 0.8 for i in range(5)]
    for i, t in enumerate(temps, start=1):
        vals[f"tempSensing{i}"] = round(t)
    vals.update(
        totalVoltage=v, totalCurrent=cur, remainCap=53.0 * soc / 100, fullCharge=53.0,
        soc=soc, soh=103.8, cycle=2977,
        higest=max(cells), lowest=min(cells), aveCellVoltage=sum(cells) / N_CELLS,
        highestCellNumber=cells.index(max(cells)), lowestCellNumber=cells.index(min(cells)),
        maxTempCell=max(temps), minTempCell=min(temps), maxTempCellNumber=4, minTempCellNumber=0,
        highCellVoltDiff=0, highTempDiff=0, lowTempDiff=0,
    )
    return vals


def write_sample_csv(path: str | Path, dbc: Dbc, n_cycles: int = 300, *, start: str = "08:00:00.000",
                     first_index: int = 1, gap_after: int | None = None, gap_s: float = 40.0,
                     period_ms: int = 300) -> int:
    """Tulis file CSV sintetis. Mengembalikan Index terakhir yang ditulis."""
    t = datetime.strptime(start, "%H:%M:%S.%f")
    idx, ticks = first_index, 50000
    lines = [HEADER]

    def row(ts: datetime, cid: int, data: bytes) -> None:
        nonlocal idx, ticks
        hexs = " ".join(f"{b:02X}" for b in data)
        stamp = f'="{ts.strftime("%H:%M:%S.%f")[:-3]}"'
        lines.append(f"{idx:010d},{stamp},{ticks:08X},ch2,recv,0x{cid:08X},data,extend,0x{len(data):02X},x| {hexs} ")
        idx += 1
        ticks += 10

    for k in range(n_cycles):
        vals = cycle_values(k, n_cycles)
        for j, cid in enumerate(CYCLE_IDS):
            data = encode(dbc.messages[cid], vals)
            if data:
                row(t + timedelta(milliseconds=j), cid, data)
        row(t + timedelta(milliseconds=12), 0x0A750D09, b"H:v21"[:5])  # ID di luar DBC
        t += timedelta(milliseconds=period_ms)
        if gap_after is not None and k == gap_after:
            t += timedelta(seconds=gap_s)
    Path(path).write_text("\r\n".join(lines) + "\r\n", encoding="latin1")
    return idx - 1
