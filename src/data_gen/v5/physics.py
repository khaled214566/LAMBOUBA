"""
EnergyMind v5 — physics on top of the v4 modules
================================================
v4's modules are not edited. These subclasses add what the causes need:

* ``LatchedSensorModel``: cover-tamper flags stay on for the whole episode, as
  on a real MS212. A magnetic flag can be forced on (external fields, sensor
  glitches).
* ``V5Integrator``: honours the episode parameters the scheduler sets
  (``v_range``, ``bias_scale``, ``drift_rate``, ``suppression``,
  ``neutral_scale``, ``comms_lost``) and raises the diagnostic WARNING/ERROR rate
  in precursor minutes.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np

_DATA_GEN_DIR = str(Path(__file__).resolve().parents[1])
if _DATA_GEN_DIR not in sys.path:
    sys.path.insert(0, _DATA_GEN_DIR)

from module2_stateful_integrator import StatefulRegisterIntegrator  # noqa: E402
from module3_spatial_sensor_engine import AntiTheftSensorModel  # noqa: E402

from src.data_gen.v5.scheduler import MeterEpisode  # noqa: E402


class LatchedSensorModel(AntiTheftSensorModel):
    def evaluate_tamper_flags(self, label: Optional[str], params: Optional[Dict[str, Any]] = None) -> Dict[str, int]:
        flags = super().evaluate_tamper_flags(label)
        if label == "tamper_top_cover":
            flags["top_cover_opened"] = 1
        elif label in ("tamper_terminal_cover", "tamper_multiple"):
            flags["terminal_cover_opened"] = 1
        elif label == "tamper_magnetic" and params and params.get("flag_always"):
            flags["magnetic_field_detected"] = 1
        return flags


class V5Integrator(StatefulRegisterIntegrator):
    def __init__(self, initial_states, seed: int = 42):
        super().__init__(initial_states, seed=seed)
        self._current: Dict[str, Optional[tuple]] = {}

    def step(  # type: ignore[override]
        self,
        meter_id: str,
        step_idx: int,
        p_data: Dict[str, float],
        flow_data: Dict[str, float],
        episode: Optional[MeterEpisode] = None,
        precursor_rate: float = 0.0,
        breaker_state: str = "CLOSED",
    ) -> Dict[str, Any]:
        label = episode.label if episode is not None else None
        params: Dict[str, Any] = dict(episode.params) if episode is not None else {}
        st = self.states[meter_id]

        # A new episode starts: set its drift/bias here so the parent does not draw them.
        ident = (episode.start, episode.label, params.get("_event")) if episode is not None else None
        if ident is not None and ident != self._current.get(meter_id):
            st.episode_active = True
            st.episode_label = label
            st.episode_start_step = step_idx
            st.drift_rate = float(params.get("drift_rate", self.rng.uniform(0.05, 0.25)))
            st.bias_scale = float(params.get("bias_scale", self.rng.choice([0.70, 0.80, 1.25, 1.35])))
        self._current[meter_id] = ident

        # An unsuppressed magnetic episode (external field, sensor glitch): the physics is normal.
        physics_label = label
        if label == "tamper_magnetic" and params.get("suppression") == 1.0:
            physics_label = None

        out = super().step(meter_id, step_idx, p_data, flow_data, anomaly_label=physics_label,
                           breaker_state=breaker_state)

        if label in ("overvoltage", "undervoltage") and "v_range" in params:
            lo, hi = params["v_range"]
            out["voltage_V"] = round(float(self.rng.uniform(lo, hi)), 1)
        if "neutral_scale" in params and out["neutral_current_A"] == out["neutral_current_A"]:
            lo, hi = params["neutral_scale"]
            out["neutral_current_A"] = round(out["neutral_current_A"] * float(self.rng.uniform(lo, hi)), 2)
        if params.get("comms_lost"):
            out["voltage_V"] = np.nan
            out["frequency_Hz"] = np.nan
            out["neutral_current_A"] = np.nan
        if label is None and precursor_rate > 0.0 and out["auto_diagnostic"] == "OK":
            r = self.rng.random()
            if r < precursor_rate / 3.0:
                out["auto_diagnostic"] = "ERROR"
            elif r < precursor_rate:
                out["auto_diagnostic"] = "WARNING"
        return out
