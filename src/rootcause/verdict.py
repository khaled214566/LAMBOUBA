"""The root-cause verdict shared by the rule baseline, the LLM investigator, the report and the console."""

from __future__ import annotations

import random
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

from src.data_gen.v5.causes import CAUSES, FAMILY_NAMES, candidates

FAMILY_LOOKS_WRONG = "family_looks_wrong"
FAMILY_LOOKS_WRONG_TEXT = ("The anomaly class itself looks wrong: the evidence points to a different family "
                           "of problem.")


@dataclass
class Verdict:
    cause: str
    runner_up: Optional[str]
    confidence: float
    suggested_family: Optional[str]
    evidence: List[Dict[str, str]]
    discarded: List[Dict[str, str]]
    explanation: str
    source: str  # "llm" | "rule" | "rule_fallback"
    tool_trail: List[Dict[str, Any]] = field(default_factory=list)
    validator: Dict[str, Any] = field(default_factory=dict)
    latency_s: float = 0.0
    provider: Optional[str] = None
    model: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["cause_description"] = describe(self.cause)
        d["runner_up_description"] = describe(self.runner_up) if self.runner_up else None
        d["suggested_family_name"] = FAMILY_NAMES.get(self.suggested_family or "", None)
        return d

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Verdict":
        keys = cls.__dataclass_fields__.keys()
        return cls(**{k: d[k] for k in keys if k in d})


CAUSE_TEXT_FR: Dict[str, str] = {
    FAMILY_LOOKS_WRONG: "La classe d'anomalie elle-même semble fausse : les éléments indiquent un autre type de problème.",
    "end_of_life": "Le compteur est arrivé en fin de vie et est tombé en panne de lui-même.",
    "surge_damage": "Une surtension sur le réseau a détruit l'électronique du compteur.",
    "bad_batch": "Un défaut de fabrication commun aux compteurs d'un même lot.",
    "firmware_regression": "Une mise à jour récente du micrologiciel fait tomber en panne les compteurs qui l'utilisent.",
    "water_ingress": "De l'eau a pénétré dans le boîtier du compteur et a causé la panne.",
    "sensor_ageing": "Le capteur de mesure a vieilli et a lentement perdu sa précision.",
    "heat_stress": "La chaleur fait sortir le circuit de mesure de sa tolérance tant qu'il est chaud.",
    "bad_calibration_after_swap": "Le compteur a été mal étalonné lors de sa pose ou de son remplacement.",
    "batch_calibration": "Tout un lot de production est sorti d'usine avec la même erreur d'étalonnage.",
    "loose_terminal": "Une borne de raccordement desserrée rend la mesure instable.",
    "upstream_supply": "L'alimentation moyenne tension du poste est hors de sa plage normale.",
    "tap_misset": "Une prise de transformateur ou de régleur est sur la mauvaise position.",
    "feeder_overload": "Le départ est surchargé : la tension chute d'autant plus que la maison est loin.",
    "floating_neutral": "Un neutre coupé sur un câble de branchement fait varier les tensions.",
    "light_load_night": "La nuit, avec très peu de charge, la tension monte en bout de départ.",
    "substation_outage": "Tout le poste a perdu son alimentation.",
    "feeder_breaker_trip": "Le disjoncteur de protection du départ a déclenché.",
    "cable_fault": "Un défaut sur un câble de branchement a coupé les maisons qu'il alimente.",
    "planned_outage": "Le gestionnaire du réseau a coupé l'alimentation pour des travaux programmés.",
    "customer_disconnection": "Seul ce client a été déconnecté.",
    "dcu_failure": "Le concentrateur qui relaie ces compteurs a cessé de fonctionner.",
    "plc_noise": "Du bruit électrique sur le départ perturbe la communication par courant porteur.",
    "gprs_outage": "Le réseau cellulaire qui dessert la zone est en panne.",
    "comms_module_fault": "Le module de communication du compteur est en panne.",
    "genuine_magnet_fraud": "Quelqu'un a posé un aimant sur le compteur pour réduire l'énergie mesurée.",
    "external_field_false_alarm": "Un fort champ magnétique d'un équipement voisin déclenche le capteur.",
    "repeat_offender": "Un client déjà pris pour fraude a de nouveau manipulé le compteur.",
    "device_sensor_glitch": "Le capteur magnétique du compteur se déclenche tout seul.",
}


def describe(cause_id: Optional[str], lang: str = "en") -> str:
    if lang == "fr" and cause_id in CAUSE_TEXT_FR:
        return CAUSE_TEXT_FR[cause_id]
    if cause_id == FAMILY_LOOKS_WRONG:
        return FAMILY_LOOKS_WRONG_TEXT
    return CAUSES[cause_id].description if cause_id in CAUSES else str(cause_id)


def candidate_list(family: str, seed: int) -> List[Dict[str, str]]:
    """The family's causes in a per-case shuffled order, then the ``family_looks_wrong`` option."""
    items = [{"id": c.id, "description": c.description} for c in candidates(family)]
    random.Random(seed).shuffle(items)
    return items + [{"id": FAMILY_LOOKS_WRONG, "description": FAMILY_LOOKS_WRONG_TEXT}]
