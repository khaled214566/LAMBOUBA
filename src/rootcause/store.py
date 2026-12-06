"""
Read-only access to the v5 data sources.

Every frame loads lazily, once. The answer key is never readable from here:
``_read`` refuses any path under ``answer_key/``, and the telemetry ``label``
column is never loaded.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from src.data.config import PROJECT_ROOT

DEFAULT_ROOT = PROJECT_ROOT / "data" / "v5"

#: Telemetry columns the tools use. ``label`` is deliberately absent.
TELEMETRY_COLUMNS = [
    "meter_id", "event_timestamp", "voltage_V", "frequency_Hz", "neutral_current_A", "active_import_kWh",
    "auto_diagnostic", "magnetic_field_detected", "top_cover_opened", "terminal_cover_opened", "breaker_state",
]
REGISTRY_COLUMNS = ["meter_id", "feeder_id", "substation_id", "segment_id", "dcu_id", "comm_channel",
                    "distance_from_transformer_m"]


class V5Store:
    def __init__(self, root: Path = DEFAULT_ROOT):
        self.root = Path(root)
        self._lock = threading.Lock()
        self._frames: Dict[str, pd.DataFrame] = {}
        self._by_meter: Optional[Dict[str, pd.DataFrame]] = None
        self._registry: Optional[pd.DataFrame] = None

    # ── raw access ───────────────────────────────────────────────────────────
    def _read(self, name: str, columns: Optional[List[str]] = None) -> pd.DataFrame:
        if "answer_key" in str(name).replace("\\", "/"):
            raise PermissionError("The answer key is not readable by the investigation tools.")
        return pd.read_parquet(self.root / name, columns=columns)

    def _frame(self, name: str, ts_col: Optional[str] = "ts") -> pd.DataFrame:
        with self._lock:
            if name not in self._frames:
                df = self._read(f"{name}.parquet")
                if ts_col and ts_col in df.columns:
                    df[ts_col] = pd.to_datetime(df[ts_col], utc=True)
                self._frames[name] = df
            return self._frames[name]

    # ── frames ───────────────────────────────────────────────────────────────
    @property
    def registry(self) -> pd.DataFrame:
        if self._registry is None:
            reg = self._read("telemetry.parquet", columns=REGISTRY_COLUMNS).drop_duplicates("meter_id")
            self._registry = reg.set_index("meter_id").sort_index()
        return self._registry

    @property
    def meter_ids(self) -> List[str]:
        return list(self.registry.index)

    def has_meter(self, meter: str) -> bool:
        return meter in self.registry.index

    def feeder_of(self, meter: str) -> str:
        return str(self.registry.at[meter, "feeder_id"])

    def telemetry(self, meter: str) -> pd.DataFrame:
        """One meter's telemetry, indexed by UTC timestamp."""
        with self._lock:
            if self._by_meter is None:
                df = self._read("telemetry.parquet", columns=TELEMETRY_COLUMNS)
                df["event_timestamp"] = pd.to_datetime(df["event_timestamp"], utc=True)
                for c in ("voltage_V", "frequency_Hz", "neutral_current_A"):
                    df[c] = df[c].astype("float32")
                self._by_meter = {m: g.drop(columns="meter_id").set_index("event_timestamp").sort_index()
                                  for m, g in df.groupby("meter_id", sort=False)}
            return self._by_meter[meter]

    @property
    def feeder_head(self) -> pd.DataFrame:
        return self._frame("feeder_head")

    @property
    def substation(self) -> pd.DataFrame:
        return self._frame("substation")

    @property
    def assets(self) -> pd.DataFrame:
        return self._frame("assets", ts_col=None).set_index("meter_id", drop=False)

    @property
    def customers(self) -> pd.DataFrame:
        return self._frame("customers", ts_col=None).set_index("meter_id", drop=False)

    @property
    def maintenance(self) -> pd.DataFrame:
        return self._frame("maintenance_log")

    @property
    def dcu_log(self) -> pd.DataFrame:
        return self._frame("dcu_log")

    @property
    def weather(self) -> pd.DataFrame:
        return self._frame("weather", ts_col="hour_ts")

    @property
    def data_start(self) -> pd.Timestamp:
        return pd.Timestamp(self.weather["hour_ts"].iloc[0])


def finite(x) -> Optional[float]:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if np.isnan(v) else v
