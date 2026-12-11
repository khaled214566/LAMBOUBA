# Prompt for Gemini — Engineer validation & technician work order designs

Copy everything below the line into Gemini.

---

You are a senior product designer working on **EnergyMind**, an operations console used by electrical utility engineers to investigate smart-meter anomalies (fraud/tampering, voltage problems, meter drift, etc.). An AI detects an anomaly, investigates the root cause, and produces a detailed **engineer report**. We are adding a human validation step and a short field document for technicians.

Produce **multiple distinct design variants** for the three screens described below. Each variant must be a **single self-contained HTML file** (inline CSS, optional minimal inline JS for state switching, no external assets other than Google Fonts). Use realistic sample data (given below), never lorem ipsum.

## Deliverables

For **each** of the 3 screens, produce **3 variants** that differ meaningfully in layout and interaction concept (not just colour). That is 9 HTML files in total. Before each file, write 2–3 sentences explaining the concept and its trade-offs. At the end, recommend one variant per screen and say why.

### Screen 1 — Login page (`/login`)
- Fields: username, password, "Sign in" button. Show an error state ("Incorrect username or password") and a loading state.
- No sign-up, no "forgot password", no social login. A single role: engineer.
- Product name "EnergyMind" and a subtitle like "Grid anomaly operations console".

### Screen 2 — Engineer decision panel (inside the existing console)
The console already exists: a dark, dense operations dashboard with an alert list on the left, a map/charts in the centre and an alert detail column on the right containing an "Investigate root cause" button and "Engineer report (EN / FR)" links. **The detail column is where the new panel lives.** Design the panel as a component that fits in a right-side column roughly 380–440 px wide, and show it inside a simplified mock of that console so its context is clear.

The panel has these **states — show all of them** in each variant (e.g. stacked, or with a small state switcher at the top of the mock):

1. **Locked** — the engineer has not opened the engineer report yet. Explain why it's locked and point to the "Open engineer report" link.
2. **Decision 1: diagnosis** — AI diagnosis shown (label + plain-language name + confidence). Three options:
   - **Confirm** — the diagnosis is correct. Optional comment.
   - **Rectify** — the diagnosis is wrong; engineer picks the correct one from a list of 17 labels (or "Other" + free text). Comment required.
   - **Dismiss — false alarm** — closes the case, no work order. Comment required, optional reason code (`sensor_glitch`, `data_gap`, `wrong_class`, `known_maintenance`, `other`).
3. **Confirmation dialog** — "This decision is final and cannot be changed." Confirm / Cancel.
4. **Awaiting fix — Decision 2: choose the fix** — a text editor pre-filled with the AI/engine's recommended fix (numbered checklist steps). It must be very clear that **the engineer is the author of the final instruction**, not merely approving AI wording: e.g. show the original AI recommendation as read-only reference and the editable "Your instruction to the technician" field, with a subtle "edited / unchanged from AI" indicator. One "Submit fix" button (final, with confirmation).
5. **Work order issued** — summary of decisions (who, when, confirmed/rectified label), the final instruction, and buttons "Open work order (EN / FR)" and "Print". Everything read-only.
6. **Dismissed** — read-only summary: who dismissed, when, reason, comment. No work order.

Also show how the **alert list** on the left displays a small status badge per alert: `New`, `Report opened`, `Awaiting fix`, `Work order issued`, `Dismissed`.

### Screen 3 — Technician work order (printable page)
A short, printable A4 page for a field technician. It must contain **only**:
- Work order number and version (v1), issue date/time
- Meter ID, episode ID
- Urgency (e.g. "Visit within 72 hours"), visually prominent
- Problem (plain language, e.g. "Magnet tampering")
- **Action** — the engineer's instruction text, verbatim (this is the most important block)
- Tools required and a safety note
- Approved by (engineer name)
- Optional blank area for technician notes / signature / date on site

It must **not** contain AI confidence, evidence, charts, model explanations or root-cause analysis. Must look good both on screen and printed (`@media print`: black on white, no shadows, fits one A4 page). Show at least one variant in **French** in addition to English across your 3 variants — the labels translate, but the engineer's action text stays exactly as written (in the sample, English).

## Visual system (match the existing console)

- Fonts: **IBM Plex Sans** (UI, 400/500/600) and **IBM Plex Mono** (IDs, numbers, timestamps, tabular-nums).
- The console supports dark and light themes via CSS variables. Use these exact tokens and make screens 1 and 2 work in **both** (include a theme toggle):

```css
:root[data-theme="dark"] {
  --bg:#16191d; --surface:#1c2025; --raised:#22272d; --line:#2f353d; --line-strong:#3d444d;
  --text:#e4e2dc; --text-muted:#969ca5; --accent:#3fa08f; --accent-strong:#52b8a6; --on-accent:#0c1f1b;
  --red-status:#e0645a; --orange-status:#d9a23a; --green-status:#74b27a;
}
:root[data-theme="light"] {
  --bg:#eceef0; --surface:#f7f8f9; --raised:#ffffff; --line:#d5dade; --line-strong:#bfc6cc;
  --text:#1c2126; --text-muted:#5b646e; --accent:#1f7a6c; --accent-strong:#186357; --on-accent:#ffffff;
  --red-status:#c0392f; --orange-status:#a86f00; --green-status:#3d8645;
}
```
- Tone: calm, professional, information-dense operations tool. Small radii (4–8 px), thin borders, no gradients, no glassmorphism, no emoji, no stock illustrations. Status colours only for status.
- Suggested semantic mapping: Confirm → green-status, Rectify → accent, Dismiss → red-status, Awaiting fix → orange-status.
- Accessibility: WCAG AA contrast, visible focus rings, real `<label>`s, buttons are `<button>`s, final/destructive actions clearly separated from secondary ones.

## Sample data

- Engineer: **engineer** (username)
- Alert: `ALR-00412`, meter `MS212-TN-0063`, episode `EP-MS212-TN-0063-12180`, timestamp `2026-12-08 09:33`
- AI diagnosis: `tamper_magnetic` — "Magnet tampering" (family: Fraud / tampering), confidence 0.91, urgency "within 72 hours"
- AI recommended fix (checklist):
  1. Inspect the meter case and surroundings for magnets, adhesive residue or shielding.
  2. Photograph any device found before removing it.
  3. Remove the device and confirm the magnetic-field event clears on the meter display.
  4. Record active import register readings before and after the intervention.
- Engineer's edited instruction: "Inspect the meter case for magnets or shielding and photograph anything found. Remove the magnet, confirm the magnetic-field event clears, and record the register readings before and after. If the seal is broken, replace it and note the new seal number."
- Tools: insulated gloves, magnetic field detector, camera, seal kit. Safety note: "Treat the meter as live. Do not open the terminal cover without isolation."
- The 17 labels for the Rectify list (show a human-readable name next to each code, grouped e.g. Tampering / Power quality / Measurement / Normal): `tamper_magnetic`, `tamper_io_swap`, `tamper_phase_neutral_swap`, `tamper_terminal_cover`, `tamper_top_cover`, `overvoltage`, `overcurrent`, `frequency_deviation`, `neutral_disturbance`, `neutral_current_imbalance`, `meter_drift`, `constant_bias`, `energy_power_mismatch`, `normal`, `normal_capacitive_q4`, `normal_export_q2`, `normal_export_q3` — plus "Other (describe)".
- Dismissed example: by engineer, 2026-12-08 10:05, reason `sensor_glitch`, comment "Magnetic flag cleared on its own; no consumption change in 10 days."

## Constraints

- Do not redesign the engineer report itself — it is out of scope and must stay unchanged.
- No technician login, no email/SMS sending, no edit-after-submit, no version history UI (only v1 exists).
- Keep every file runnable by opening it directly in a browser.
