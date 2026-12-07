"""Penamaan sinyal acuan aplikasi (tabel yang ditetapkan pemilik proyek)."""
from __future__ import annotations

from dataclasses import dataclass

MAX_SELECTED = 3  # maksimal data yang boleh dicentang di grafik


@dataclass(frozen=True)
class SeriesDef:
    key: str
    label: str
    unit: str
    column: str     # nama kolom di Recording.wide
    decimals: int

    @property
    def title(self) -> str:
        return f"{self.label} ({self.unit})"


# 8 data yang bisa dipilih di grafik (urutan = urutan checklist)
SERIES: tuple[SeriesDef, ...] = (
    SeriesDef("vpack", "Vpack", "V", "totalVoltage", 1),
    SeriesDef("current", "Current", "A", "totalCurrent", 1),
    SeriesDef("power", "Power", "kW", "power_kw", 2),
    SeriesDef("remain", "Remain Cap", "Ah", "remainCap", 1),
    SeriesDef("full", "FullCharge", "Ah", "fullCharge", 1),
    SeriesDef("soc", "SOC", "%", "soc", 1),
    SeriesDef("soh", "SOH", "%", "soh", 1),
    SeriesDef("temp", "Temperature Max", "°C", "temp_max_c", 0),
)
SERIES_BY_KEY = {s.key: s for s in SERIES}
DEFAULT_SELECTION = ("vpack", "soc", "current")

# Tabel ringkasan: (nama tampilan, satuan, kolom, desimal) - nama persis acuan
SUMMARY: tuple[tuple[str, str, str, int], ...] = (
    ("Vpack", "V", "totalVoltage", 1),
    ("Current", "A", "totalCurrent", 1),
    ("SOC", "%", "soc", 1),
    ("SOH", "%", "soh", 1),
    ("Cycle", "siklus", "cycle", 0),
    ("VCell MAX", "mV", "cell_max_mv", 0),
    ("VCell MIN", "mV", "cell_min_mv", 0),
    ("Diff Voltage", "mV", "cell_delta_mv", 0),
    ("Temperature", "°C", "temp_max_c", 0),
    ("Power (KW)", "kW", "power_kw", 1),
)

# Kartu ringkasan di atas grafik: (nama, satuan, kolom, desimal)
KPI = (
    ("Vpack", "V", "totalVoltage", 1),
    ("SOC", "%", "soc", 1),
    ("Current", "A", "totalCurrent", 1),
    ("Diff Voltage", "mV", "cell_delta_mv", 0),
    ("Temperature", "°C", "temp_max_c", 0),
)

# Nama kolom di file ekspor (kolom lain memakai nama DBC + satuan)
HEADER_NAMES = {
    "time": "Waktu",
    "totalVoltage": "Vpack (V)",
    "totalCurrent": "Current (A)",
    "soc": "SOC (%)",
    "soh": "SOH (%)",
    "cycle": "Cycle",
    "cell_max_mv": "VCell MAX (mV)",
    "cell_min_mv": "VCell MIN (mV)",
    "cell_delta_mv": "Diff Voltage (mV)",
    "temp_max_c": "Temperature (°C)",
    "power_kw": "Power (kW)",
}

DERIVED_UNITS = {
    "power_kw": "kW", "cell_sum_v": "V", "cell_min_mv": "mV", "cell_max_mv": "mV",
    "cell_avg_mv": "mV", "cell_delta_mv": "mV", "temp_min_c": "°C", "temp_max_c": "°C",
    "temp_delta_c": "°C",
}


def fmt_num(x: float, decimals: int = 1) -> str:
    """Angka gaya Indonesia: koma desimal, minus tipografis; NaN -> tanda hubung."""
    if x != x:  # NaN
        return "—"
    return f"{x:.{decimals}f}".replace(".", ",").replace("-", "−")
