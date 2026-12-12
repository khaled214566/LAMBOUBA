"""Technician work order: the AI fix template, the frozen content snapshot and the printable page.

The page is a template, never an LLM: the engineer's instruction is printed exactly
as written, and only the fixed labels follow the chosen language. It deliberately
leaves out the evidence, confidence, model explanations and root-cause analysis.
"""

from __future__ import annotations

import html
import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.data.config import PROJECT_ROOT, TIER1_TARGET_MAP
from src.governance.store import OTHER_LABEL, RECTIFY_LABELS, normalize_fix
from src.models.report_knowledge import class_knowledge, tier1_text, urgency_text

WO_LANGS = ("en", "fr")
METERS_GEOJSON = PROJECT_ROOT / "data" / "geo" / "meters.geojson"

TEXT: Dict[str, Dict[str, str]] = {
    "brand": {"en": "ENERGYMIND // FIELD WORK ORDER", "fr": "ENERGYMIND // ORDRE D'INTERVENTION"},
    "subtitle": {"en": "Grid anomaly operations & meter intervention",
                 "fr": "Exploitation des anomalies réseau et intervention compteur"},
    "work_order": {"en": "Work order", "fr": "Ordre d'intervention"},
    "version": {"en": "Version", "fr": "Version"},
    "issued": {"en": "Issued", "fr": "Émis le"},
    "meter": {"en": "Meter ID", "fr": "N° compteur"},
    "episode": {"en": "Episode ID", "fr": "N° épisode"},
    "location": {"en": "Location", "fr": "Emplacement"},
    "feeder": {"en": "feeder", "fr": "départ"},
    "phase": {"en": "phase", "fr": "phase"},
    "substation": {"en": "substation", "fr": "poste"},
    "urgency": {"en": "Urgency", "fr": "Urgence"},
    "problem": {"en": "Problem / reason", "fr": "Problème / motif"},
    "action": {"en": "Required field action (engineer instruction)", "fr": "Intervention requise (consigne de l'ingénieur)"},
    "action_auto": {"en": "Required field action (AI instruction, issued automatically)",
                    "fr": "Intervention requise (consigne de l'IA, émise automatiquement)"},
    "auto_by": {"en": "Issued automatically: AI confidence 100 %, no engineer review",
                "fr": "Émis automatiquement : confiance de l'IA 100 %, sans revue par un ingénieur"},
    "author": {"en": "Author", "fr": "Auteur"},
    "author_role": {"en": "Engineer (console verified)", "fr": "Ingénieur (vérifié dans la console)"},
    "tools": {"en": "Required tools & equipment", "fr": "Outillage et matériel requis"},
    "safety": {"en": "Safety notice (critical)", "fr": "Consigne de sécurité (critique)"},
    "notes": {"en": "Field notes / on-site findings", "fr": "Notes terrain / constats sur site"},
    "chk_found": {"en": "Problem found as described", "fr": "Problème constaté comme décrit"},
    "chk_resolved": {"en": "Problem resolved / event cleared", "fr": "Problème résolu / événement levé"},
    "chk_seal_ok": {"en": "Seal intact", "fr": "Scellé intact"},
    "chk_seal_new": {"en": "Seal replaced (new seal ID:", "fr": "Scellé remplacé (n° nouveau scellé :"},
    "reading_before": {"en": "Reading before", "fr": "Index avant"},
    "reading_after": {"en": "Reading after", "fr": "Index après"},
    "tech_name": {"en": "Technician name / ID", "fr": "Nom / matricule du technicien"},
    "signature": {"en": "Signature", "fr": "Signature"},
    "on_site": {"en": "Date & time on site", "fr": "Date et heure sur site"},
    "print": {"en": "Print", "fr": "Imprimer"},
    "none": {"en": "—", "fr": "—"},
    "other": {"en": "Other (engineer diagnosis)", "fr": "Autre (diagnostic de l'ingénieur)"},
}


def tx(key: str, lang: str) -> str:
    return TEXT[key].get(lang) or TEXT[key]["en"]


def label_name(label: str, lang: str = "en") -> str:
    return class_knowledge(label).txt("name", lang)


def label_options(lang: str = "en") -> List[Dict[str, str]]:
    """The Rectify choices: every known class with its family, in the console language."""
    return [{"code": c, "name": label_name(c, lang), "family": tier1_text(TIER1_TARGET_MAP.get(c, ""), lang)}
            for c in RECTIFY_LABELS]


def ai_fix_text(label: Optional[str], lang: str = "en") -> str:
    """The AI/engine fix: the class checklist as numbered lines (empty for an engineer-defined diagnosis)."""
    if not label or label == OTHER_LABEL:
        return ""
    lines = []
    for i, step in enumerate(class_knowledge(label).steps, 1):
        expect = step.expect(lang)
        lines.append(f"{i}. {step.text(lang)}" + (f" ({expect})" if expect else ""))
    return "\n".join(lines)


@lru_cache(maxsize=1)
def _meter_locations(path: Path = METERS_GEOJSON) -> Dict[str, Dict[str, Any]]:
    try:
        features = json.loads(Path(path).read_text(encoding="utf-8"))["features"]
    except (OSError, ValueError, KeyError, TypeError):
        return {}
    return {f["properties"]["meter_id"]: f["properties"] for f in features if f.get("properties", {}).get("meter_id")}


def meter_location(meter_id: str) -> Optional[Dict[str, Any]]:
    p = _meter_locations().get(meter_id)
    if not p:
        return None
    return {k: p.get(k) for k in ("quarter_name", "feeder_id", "phase", "substation_id")}


def build_content(*, meter_id: str, episode_id: str, incident_timestamp: str, ai_label: str,
                  ai_urgency: Optional[str], decision: Dict[str, Any]) -> Dict[str, Any]:
    """The frozen snapshot of everything the work order prints, in every work-order language."""
    label = decision.get("corrected_label") if decision["decision"] == "RECTIFY" else ai_label
    kn = class_knowledge(label) if label and label != OTHER_LABEL else None
    if decision["decision"] == "CONFIRM" and ai_urgency:
        urgency = ai_urgency  # the episode's own urgency, as the engineer report showed it
    else:
        urgency = kn.urgency if kn else "within_72h"
    per_lang = {}
    for lang in WO_LANGS:
        if kn is None:
            problem, family = decision.get("corrected_other") or "", tx("other", lang)
        else:
            problem, family = kn.txt("name", lang), tier1_text(TIER1_TARGET_MAP.get(label, ""), lang)
        per_lang[lang] = {
            "problem": problem,
            "family": family,
            "urgency_text": urgency_text(urgency, lang),
            "tools": [s.strip() for s in kn.txt("tools", lang).split(",") if s.strip()] if kn and kn.tools else [],
            "safety_note": kn.txt("safety_note", lang) if kn and kn.safety_note else "",
        }
    return {
        "meter_id": meter_id,
        "episode_id": episode_id,
        "incident_timestamp": incident_timestamp,
        "label": label,
        "urgency": urgency,
        "location": meter_location(meter_id),
        "text": per_lang,
    }


_CSS = """
@page{size:A4;margin:10mm}
*{box-sizing:border-box}
body{margin:0;background:#e9ebee;color:#111;font:10.5pt/1.4 "IBM Plex Sans","Segoe UI",Arial,sans-serif}
.sheet{width:190mm;max-width:100%;margin:18px auto;background:#fff;padding:7mm;box-shadow:0 2px 14px rgba(0,0,0,.12)}
.box{border:1.5px solid #111;margin-bottom:4mm}
.row{display:flex;justify-content:space-between;align-items:center;gap:6mm;padding:3mm 4mm}
.row+.row{border-top:1.5px solid #111}
.brand{font-weight:700;font-size:14pt;letter-spacing:.01em;display:flex;align-items:center;gap:8px}
.brand svg{width:22px;height:22px}
.wo-id{font-family:"IBM Plex Mono",Consolas,monospace;font-size:9pt;border:1px solid #111;padding:2px 6px}
.sub{font-size:12pt;text-transform:uppercase;max-width:55%}
.meta{text-align:end;font-size:10pt}
.meta b{font-size:11pt}
.cols{display:grid;grid-template-columns:1fr 1fr}
.cols>div{padding:3mm 4mm}
.cols>div+div{border-inline-start:1.5px solid #111}
.k{font-weight:700;margin-top:2mm}
.k:first-child{margin-top:0}
.mono{font-family:"IBM Plex Mono",Consolas,monospace}
.big{font-size:17pt;font-weight:700}
.urgent{display:inline-block;margin:1.5mm 0 2mm;padding:2mm 4mm;border:2px solid #111;font-family:"IBM Plex Mono",Consolas,monospace;
  font-size:14pt;font-weight:700;text-transform:uppercase;outline:3px dashed #111;outline-offset:2px}
.action{border:3px solid #111;padding:4mm;margin-bottom:4mm}
.action h2{margin:0 0 2mm;font-size:12.5pt;text-transform:uppercase}
.action .text{white-space:pre-wrap;font-size:11pt}
.action .by{margin-top:3mm}
h3{margin:0 0 1.5mm;font-size:10.5pt;text-transform:uppercase}
ul{margin:0;padding-inline-start:5mm}
.lines div{border-bottom:1px solid #111;height:7mm}
.checks{display:grid;grid-template-columns:1fr 1fr;gap:2.5mm 6mm;margin-top:4mm}
.cb{display:inline-block;width:3.4mm;height:3.4mm;border:1.2px solid #111;margin-inline-end:2mm;vertical-align:-.4mm}
.blank{display:inline-block;min-width:28mm;border-bottom:1px solid #111;height:4mm;vertical-align:bottom}
.blank.wide{min-width:55mm}
.toolbar{position:fixed;top:12px;inset-inline-end:12px}
.toolbar button{font:inherit;padding:6px 14px;border:1.5px solid #111;background:#fff;cursor:pointer}
@media print{body{background:#fff}.sheet{margin:0;box-shadow:none;width:auto;padding:0}.toolbar{display:none}}
"""

_BOLT = ('<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M13 2 4 14h7l-1 8 9-12h-7z" fill="#111"/></svg>')


def action_text(content: Dict[str, Any], lang: str) -> str:
    """The instruction to print. A fix the engineer kept unchanged is the class checklist, so it is printed
    in the work order's language; an edited fix is the engineer's own words and is printed as written."""
    action, label = content.get("action") or "", content.get("label")
    if label and label != OTHER_LABEL:
        if any(normalize_fix(action) == normalize_fix(ai_fix_text(label, other)) for other in WO_LANGS):
            return ai_fix_text(label, lang)
    return action


def render_work_order_html(content: Dict[str, Any], lang: str = "en") -> str:
    lang = lang if lang in WO_LANGS else "en"
    e = html.escape
    T = lambda k: e(tx(k, lang))  # noqa: E731
    lt = content["text"].get(lang) or content["text"]["en"]
    loc = content.get("location") or {}
    feeder = str(loc.get("feeder_id") or "")
    loc_bits = [loc.get("quarter_name"),
                (feeder if feeder.lower().startswith("feeder") else f"{tx('feeder', lang)} {feeder}") if feeder else None,
                f"{tx('phase', lang)} {loc['phase']}" if loc.get("phase") else None,
                f"{tx('substation', lang)} {loc['substation_id']}" if loc.get("substation_id") else None]
    loc_html = e(" · ".join(b for b in loc_bits if b)) or T("none")
    issued = content["issued_at"].replace("T", " ").replace("+00:00", " UTC")
    family = f" — {e(lt['family'])}" if lt.get("family") else ""
    code = f" <span class='mono'>({e(content['label'])})</span>" if content.get("label") not in (None, OTHER_LABEL) else ""
    tools = "".join(f"<li>{e(t)}</li>" for t in lt.get("tools") or []) or f"<li>{T('none')}</li>"
    return f"""<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(content['number'])} · {e(content['meter_id'])}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;600;700&family=IBM+Plex+Mono:wght@500;700&display=swap" rel="stylesheet">
<style>{_CSS}</style></head><body>
<div class="toolbar"><button type="button" onclick="window.print()">{T('print')}</button></div>
<main class="sheet">
  <section class="box">
    <div class="row"><div class="brand">{_BOLT}<span>{T('brand')}</span></div><span class="wo-id">{e(content['number'])}</span></div>
    <div class="row"><div class="sub">{T('subtitle')}</div>
      <div class="meta"><b>{T('work_order')}: <span class="mono">{e(content['number'])}</span></b><br>
        {T('version')}: v{int(content.get('version', 1))}<br>{T('issued')}: <span class="mono">{e(issued)}</span></div></div>
  </section>
  <section class="box cols">
    <div>
      <div class="k">{T('meter')}:</div><div class="mono big">{e(content['meter_id'])}</div>
      <div class="k">{T('episode')}:</div><div class="mono">{e(content['episode_id'])}</div>
      <div class="k">{T('location')}:</div><div>{loc_html}</div>
    </div>
    <div>
      <div class="k">{T('urgency')}:</div><div class="urgent">{e(lt['urgency_text'])}</div>
      <div class="k">{T('problem')}:</div><div>{e(lt['problem'])}{code}{family}</div>
    </div>
  </section>
  <section class="action">
    <h2>{T('action_auto' if content.get('automatic') else 'action')}</h2>
    <div class="text" dir="auto">{e(action_text(content, lang))}</div>
    <div class="by">{T('auto_by') if content.get('automatic') else f"{T('author')}: {e(content['approved_by'])}, {T('author_role')}"}</div>
  </section>
  <section class="box">
    <div class="cols">
      <div><h3>{T('tools')}</h3><ul>{tools}</ul></div>
      <div><h3>{T('safety')}</h3><p style="margin:0">{e(lt.get('safety_note') or tx('none', lang))}</p></div>
    </div>
    <div style="border-top:1.5px solid #111;padding:3mm 4mm">
      <div>{T('notes')}</div>
      <div class="lines"><div></div><div></div><div></div><div></div></div>
      <div class="checks">
        <div><span class="cb"></span>{T('chk_found')}</div><div><span class="cb"></span>{T('chk_resolved')}</div>
        <div><span class="cb"></span>{T('chk_seal_ok')}</div><div><span class="cb"></span>{T('chk_seal_new')} <span class="blank"></span>)</div>
        <div>{T('reading_before')}: <span class="blank"></span> kWh</div><div>{T('reading_after')}: <span class="blank"></span> kWh</div>
      </div>
    </div>
    <div style="border-top:1.5px solid #111;padding:3mm 4mm">
      <div>{T('tech_name')}: <span class="blank wide"></span></div>
      <div class="checks" style="margin-top:3mm"><div>{T('signature')}: <span class="blank wide"></span></div>
        <div>{T('on_site')}: <span class="blank"></span></div></div>
    </div>
  </section>
</main></body></html>"""
