"""
EnergyMind v5 — root-cause catalogue
====================================
Six anomaly families, 4–5 candidate causes each. ``clues`` lists the kinds of
evidence a cause leaves; every clue kind is shared by at least two causes, so no
single clue gives the answer away.

The descriptions are the one-line candidate texts the investigator sees. They
describe a mechanism; they do not say which data source proves it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple

FAMILY_LABELS: Dict[str, Tuple[str, ...]] = {
    "F1": ("device_fault",),
    "F2": ("meter_drift", "constant_bias"),
    "F3": ("overvoltage", "undervoltage"),
    "F4": ("power_cut",),
    "F5": ("dropout", "missing_data"),
    "F6": ("tamper_magnetic",),
}
LABEL_FAMILY: Dict[str, str] = {lab: fam for fam, labs in FAMILY_LABELS.items() for lab in labs}

FAMILY_NAMES: Dict[str, str] = {
    "F1": "device fault",
    "F2": "metering accuracy (drift / bias)",
    "F3": "voltage out of band",
    "F4": "power cut",
    "F5": "communications (dropout / missing data)",
    "F6": "magnetic tamper flag",
}


@dataclass(frozen=True)
class Cause:
    id: str
    family: str
    description: str
    clues: Tuple[str, ...]


_C = [
    # F1 device_fault
    Cause("end_of_life", "F1", "The meter reached the end of its service life and failed on its own.",
          ("old_meter", "isolated", "precursor_errors", "asset_record")),
    Cause("surge_damage", "F1", "A voltage surge on the network destroyed the meter's electronics.",
          ("weather_event", "segment_group", "head_voltage_excursion")),
    Cause("bad_batch", "F1", "A manufacturing defect shared by meters from the same production batch.",
          ("same_batch_elsewhere", "asset_record", "isolated")),
    Cause("firmware_regression", "F1", "A recent firmware update made meters running that firmware fail.",
          ("same_batch_elsewhere", "maintenance_record", "precursor_errors")),
    Cause("water_ingress", "F1", "Water got into the meter enclosure and caused the failure.",
          ("weather_event", "asset_record", "precursor_errors", "intermittent")),
    # F2 meter_drift / constant_bias
    Cause("sensor_ageing", "F2", "The measuring sensor has aged and slowly lost its accuracy.",
          ("old_meter", "isolated", "asset_record")),
    Cause("heat_stress", "F2", "High temperatures push the measuring circuit out of tolerance while it is hot.",
          ("weather_event", "hot_hours", "same_batch_elsewhere")),
    Cause("bad_calibration_after_swap", "F2", "The meter was badly calibrated when it was installed or replaced.",
          ("maintenance_record", "bias_from_start", "isolated")),
    Cause("batch_calibration", "F2", "A whole production batch left the factory with the same calibration error.",
          ("same_batch_elsewhere", "bias_from_start")),
    Cause("loose_terminal", "F2", "A loose terminal connection makes the measurement unstable.",
          ("intermittent", "neutral_oddity", "maintenance_record")),
    # F3 overvoltage / undervoltage
    Cause("upstream_supply", "F3", "The medium-voltage supply into the substation is out of its normal band.",
          ("substation_wide", "head_voltage_excursion")),
    Cause("tap_misset", "F3", "A transformer or regulator tap was set to the wrong position.",
          ("maintenance_record", "single_feeder", "head_voltage_excursion")),
    Cause("feeder_overload", "F3", "The feeder is overloaded, so voltage sags more the further a house is.",
          ("load_hours", "distance_profile", "head_current_high", "hot_hours", "single_feeder")),
    Cause("floating_neutral", "F3", "A broken neutral on a service cable shifts voltages up and down.",
          ("segment_group", "neutral_oddity")),
    Cause("light_load_night", "F3", "At night with very little load, voltage rises at the far end of the feeder.",
          ("load_hours", "distance_profile", "head_voltage_excursion")),
    # F4 power_cut
    Cause("substation_outage", "F4", "The whole substation lost supply.",
          ("substation_wide", "breaker_open_head")),
    Cause("feeder_breaker_trip", "F4", "The feeder's protection breaker tripped.",
          ("single_feeder", "breaker_open_head", "head_current_high")),
    Cause("cable_fault", "F4", "A fault on a service cable cut the houses it feeds.",
          ("segment_group", "power_present_at_head")),
    Cause("planned_outage", "F4", "The network operator cut supply for scheduled work.",
          ("maintenance_record", "single_feeder", "breaker_open_head")),
    Cause("customer_disconnection", "F4", "Only this customer's supply was disconnected.",
          ("customer_record", "isolated", "maintenance_record", "power_present_at_head")),
    # F5 dropout / missing_data
    Cause("dcu_failure", "F5", "The data concentrator that relays these meters stopped working.",
          ("dcu_log", "comm_path", "power_present_at_head")),
    Cause("plc_noise", "F5", "Electrical noise on the feeder disturbs power-line communication.",
          ("comm_path", "load_hours", "single_feeder", "intermittent", "dcu_log")),
    Cause("gprs_outage", "F5", "The cellular network serving the area is down.",
          ("comm_path", "power_present_at_head")),
    Cause("comms_module_fault", "F5", "The meter's own communication module failed.",
          ("isolated", "old_meter", "asset_record", "comm_path")),
    # F6 tamper_magnetic
    Cause("genuine_magnet_fraud", "F6", "Someone placed a magnet on the meter to reduce the measured energy.",
          ("consumption_drop", "isolated", "customer_record")),
    Cause("external_field_false_alarm", "F6", "A strong magnetic field from nearby equipment triggers the sensor.",
          ("segment_group", "consumption_normal")),
    Cause("repeat_offender", "F6", "A customer with earlier fraud cases tampered with the meter again.",
          ("customer_record", "consumption_drop")),
    Cause("device_sensor_glitch", "F6", "The meter's magnetic sensor misfires on its own.",
          ("consumption_normal", "same_batch_elsewhere", "isolated")),
]

CAUSES: Dict[str, Cause] = {c.id: c for c in _C}


def candidates(family: str) -> List[Cause]:
    return [c for c in _C if c.family == family]


def family_of_label(label: str) -> str:
    """The family of a 25-class label; raises ``KeyError`` for the 15 out-of-scope classes."""
    return LABEL_FAMILY[label]
