"""
Every tunable clue magnitude and noise level of the v5 generator, in one place.

The rule baseline is tuned against these: its top-1 accuracy on the eval set must
be clearly above chance and below 90 %. Change values here, regenerate, and
re-score (plan Task 9).
"""

# ── Weather ────────────────────────────────────────────────────────────────────
HEAT_C = 30.0                 # an hour at or above this is "hot"
HEAVY_RAIN_MM = 4.0           # an hour at or above this is "heavy rain"
HOT_SPELL_DAYS = 3
RAIN_SPELLS = 3
STORM_HOURS = (4, 8)          # total storm hours over the run, inclusive range

# ── Background ("decoy") records: clue-shaped events that no cause produced ────
DECOY_FIRMWARE_PUSHES = 6
DECOY_METER_REPLACEMENTS = 25
DECOY_TAP_CHANGES = 4
DECOY_INSPECTIONS = 30
DECOY_TERMINAL_TIGHTENED = 10
DECOY_PACKET_LOSS_BURSTS = 40
DECOY_LINK_FLAPS = 6          # DCU link down for 1-3 minutes, no outage

# ── Cause clue magnitudes ──────────────────────────────────────────────────────
SURGE_HEAD_SPIKE_V = (12.0, 25.0)     # feeder-head voltage spike before surge damage
SURGE_LEAD_MIN = (1, 8)               # spike this many minutes before the failures
TAP_STEP_V = 0.025 * 230.0            # one tap position, in volts at LV
MV_OFFSET_KV = (3.2, 4.4)             # upstream supply excursion (≈ 25-34 V at LV)
TAP_POSITIONS = (4, 6)                # misset tap: 4 or 5 positions off nominal
LIGHT_LOAD_HEAD_V = (4.0, 6.0)        # head voltage rise on light-load nights
OVERLOAD_CURRENT_SPIKE_A = (60.0, 120.0)
TRIP_CURRENT_SPIKE_A = (150.0, 260.0)
PRECURSOR_RATE = (0.04, 0.12)         # WARNING/ERROR share of minutes before a hard fault
PRECURSOR_HOURS = (12, 72)
OLD_METER_YEARS = 9.0
AGEING_METER_YEARS = 7.0            # sensor ageing can start earlier than end of life
TRAP_FRACTION = 0.15
CROSS_FAMILY_MIN = 12

# ── Noise ──────────────────────────────────────────────────────────────────────
HEAD_VOLTAGE_SIGMA_V = 0.3
MV_NOMINAL_KV = 30.0
MV_SIGMA_KV = 0.05
