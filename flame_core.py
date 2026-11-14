"""Shared data layer for Flame in Freefall.

Everything that touches the experiment schema lives here so the ETL script,
the analytics engine and the dashboard cannot drift apart:

* the canonical column schema and the raw-column mapping
* unit standardisation and outcome parsing
* the fire-risk score, mission-profile tagging and cool-flame rule
* the illustrative sample dataset
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

# --------------------------------------------------------------------------- #
# Constants
# --------------------------------------------------------------------------- #
SUSTAINED = "Sustained"
EXTINGUISHED = "Extinguished"
UNKNOWN = "Unknown"

CONCURRENT = "Concurrent"
OPPOSED = "Opposed"
QUIESCENT = "Quiescent"

PROFILE_ISS = "ISS cabin (101 kPa, 21% O2)"
PROFILE_ARTEMIS = "Artemis habitat (56.5 kPa, 34% O2)"
PROFILE_LOW_O2 = "Low-O2 suppression atmosphere"
PROFILE_OTHER = "Other test atmosphere"
PROFILE_UNSPECIFIED = "Unspecified"

ISS_ATMOSPHERE = {"o2": 21.0, "pressure": 101.3}
ARTEMIS_ATMOSPHERE = {"o2": 34.0, "pressure": 56.5}

VISIBLE_FLAME_K = 800.0
COOL_FLAME_RANGE_K = (500.0, VISIBLE_FLAME_K)
COOL_FLAME_DROPLET_DELTA = -0.1  # relative droplet-diameter change that still counts as burning

CANONICAL_COLUMNS = [
    "Experiment_ID", "Source", "Fuel", "Fuel_Phase", "Thickness_mm",
    "Flow_Direction", "O2_pct", "Pressure_kPa", "Airflow_cms",
    "Spread_Rate_mms", "Spread_Uncertainty_mms", "Outcome", "Max_Temp_K",
    "Droplet_Delta", "Notes", "Risk_Score", "Mission_Profile", "Is_Illustrative",
]
NUMERIC_COLUMNS = [
    "Thickness_mm", "O2_pct", "Pressure_kPa", "Airflow_cms", "Spread_Rate_mms",
    "Spread_Uncertainty_mms", "Max_Temp_K", "Droplet_Delta",
]
# Inputs the ML model and the regime map need; reported when a file lacks them.
KEY_INPUTS = ["O2_pct", "Pressure_kPa", "Airflow_cms", "Outcome"]

# Raw column name (lower-case, underscored) -> canonical or intermediate name.
# Intermediate names start with "_" and are resolved in `harmonize_frame`.
COLUMN_MAPPING = {
    # identity
    "experiment_id": "Experiment_ID", "sample_id": "Experiment_ID",
    "test_id": "Experiment_ID", "run_id": "Experiment_ID", "run": "Experiment_ID",
    "source": "Source",
    "fuel": "Fuel", "material": "Fuel", "fuel_type": "Fuel",
    "fuel_phase": "Fuel_Phase", "phase": "Fuel_Phase",
    "thickness_mm": "Thickness_mm", "thickness": "Thickness_mm",
    "flow_direction": "Flow_Direction", "flow_dir": "Flow_Direction", "direction": "Flow_Direction",
    # atmosphere
    "o2_pct": "O2_pct", "o2": "O2_pct", "o2_percent": "O2_pct", "o2_conc": "O2_pct",
    "o2_mol_frac": "_o2_frac", "o2_fraction": "_o2_frac",
    "pressure_kpa": "Pressure_kPa", "pressure": "Pressure_kPa", "press_kpa": "Pressure_kPa",
    "p_atm": "_pressure_atm", "pressure_atm": "_pressure_atm",
    "airflow_cms": "Airflow_cms", "flow_vel": "Airflow_cms", "v_air": "Airflow_cms",
    "velocity_mms": "_airflow_mms", "airflow_mms": "_airflow_mms",
    # results
    "spread_rate_mms": "Spread_Rate_mms", "spread_rate": "Spread_Rate_mms", "vf_mms": "Spread_Rate_mms",
    "spread_uncertainty_mms": "Spread_Uncertainty_mms", "uncertainty": "Spread_Uncertainty_mms",
    "extinguished": "_extinguished", "extinction": "_extinguished",
    "burned": "_burned", "flame_sustained": "_burned", "sustained": "_burned",
    "outcome": "_outcome_text", "result": "_outcome_text",
    "max_temp_k": "Max_Temp_K", "max_temp": "Max_Temp_K", "t_max": "Max_Temp_K",
    "t_max_c": "_temp_c", "max_temp_c": "_temp_c",
    "droplet_delta": "Droplet_Delta",
    "notes": "Notes", "summary": "Notes",
    # derived columns we recompute, kept so our own CSVs round-trip
    "risk_score": "_ignored_risk", "mission_profile": "_ignored_profile",
    "is_illustrative": "Is_Illustrative",
}
_INTERMEDIATE = {v for v in COLUMN_MAPPING.values() if v.startswith("_")}


# --------------------------------------------------------------------------- #
# Parsing helpers
# --------------------------------------------------------------------------- #
def _normalize_name(name) -> str:
    return re.sub(r"[^0-9a-z]+", "_", str(name).strip().lower()).strip("_")


def _flag(value):
    """Parse a truthy/falsy cell. Returns True, False or None (unparseable)."""
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return None
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    try:
        return float(value) != 0.0  # handles 1, 0, "1", "1.0", 0.0
    except (TypeError, ValueError):
        pass
    text = str(value).strip().lower()
    if text in {"true", "yes", "y", "t"}:
        return True
    if text in {"false", "no", "n", "f"}:
        return False
    return None


def _text_outcome(value):
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return None
    text = str(value).strip().lower()
    if "extinguish" in text or text in {"out", "quenched"}:
        return EXTINGUISHED
    if "sustain" in text or "burn" in text or "continu" in text:
        return SUSTAINED
    return None


def _outcome_from_extinguished(value):
    flag = _flag(value)
    if flag is not None:
        return EXTINGUISHED if flag else SUSTAINED
    return _text_outcome(value)


def _outcome_from_burned(value):
    # "burned" is the inverse of "extinguished": burned=1 means the flame kept going.
    flag = _flag(value)
    if flag is not None:
        return SUSTAINED if flag else EXTINGUISHED
    return _text_outcome(value)


def _flow_direction(value):
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return UNKNOWN
    text = str(value).strip().lower()
    if any(k in text for k in ("concurrent", "co-flow", "coflow", "co flow")):
        return CONCURRENT
    if "opposed" in text or "counter" in text:
        return OPPOSED
    if any(k in text for k in ("quiescent", "still", "none", "no flow")):
        return QUIESCENT
    return UNKNOWN


def _fuel_phase(value):
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return UNKNOWN
    text = str(value).strip().lower()
    for phase, words in (("Solid", ("solid",)), ("Liquid", ("liquid",)), ("Gas", ("gas", "vapor", "vapour"))):
        if any(w in text for w in words):
            return phase
    return UNKNOWN


def _num(value, default=np.nan) -> float:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return default
    return default if np.isnan(out) else out


def rename_and_coalesce(raw: pd.DataFrame) -> pd.DataFrame:
    """Rename raw columns to the canonical schema.

    Several raw names can map to one target (``o2`` and ``o2_pct``). Plain
    ``DataFrame.rename`` would create duplicate columns; here the first non-null
    value per row wins instead.
    """
    merged: dict[str, pd.Series] = {}
    for i, col in enumerate(raw.columns):
        target = COLUMN_MAPPING.get(_normalize_name(col), _normalize_name(col))
        series = raw.iloc[:, i]
        merged[target] = merged[target].combine_first(series) if target in merged else series
    return pd.DataFrame(merged, index=raw.index)


# --------------------------------------------------------------------------- #
# Scoring rules
# --------------------------------------------------------------------------- #
def is_cool_flame(row) -> bool:
    """Visible flame is out, but the fuel is still reacting at low temperature."""
    temp = _num(row.get("Max_Temp_K"))
    delta = _num(row.get("Droplet_Delta"))
    return bool(
        row.get("Outcome") == EXTINGUISHED
        and COOL_FLAME_RANGE_K[0] <= temp <= COOL_FLAME_RANGE_K[1]
        and delta < COOL_FLAME_DROPLET_DELTA
    )


def cool_flame_mask(df: pd.DataFrame) -> pd.Series:
    if df.empty:
        return pd.Series([], dtype=bool, index=df.index)
    return df.apply(is_cool_flame, axis=1).astype(bool)


def fire_risk_score(row) -> float:
    """Heuristic 1-10 score. Higher = flame survives and spreads in lean or exotic atmospheres."""
    score = 5.0
    outcome = row.get("Outcome")
    if outcome == SUSTAINED:
        score += 2.5
    elif outcome == EXTINGUISHED:
        score -= 2.0
    o2 = _num(row.get("O2_pct"))
    if not np.isnan(o2):
        if o2 <= 21.0 and outcome == SUSTAINED:
            score += 1.5  # burns even at or below sea-level oxygen
        elif o2 > 30.0:
            score += 1.0  # exploration atmosphere
    spread = _num(row.get("Spread_Rate_mms"))
    if not np.isnan(spread):
        if spread > 10.0:
            score += 1.5
        elif spread > 3.0:
            score += 0.5
    if is_cool_flame(row):
        score += 3.5  # invisible, toxic-gas-producing combustion
    return round(float(np.clip(score, 1.0, 10.0)), 1)


def mission_profile(row) -> str:
    o2, p = _num(row.get("O2_pct")), _num(row.get("Pressure_kPa"))
    if np.isnan(o2) or np.isnan(p):
        return PROFILE_UNSPECIFIED
    if 95 <= p <= 105 and 20 <= o2 <= 22:
        return PROFILE_ISS
    if 50 <= p <= 65 and 30 <= o2 <= 36:
        return PROFILE_ARTEMIS
    if o2 < 20:
        return PROFILE_LOW_O2
    return PROFILE_OTHER


# --------------------------------------------------------------------------- #
# Harmonisation
# --------------------------------------------------------------------------- #
def harmonize_frame(raw: pd.DataFrame, source: str | None = None):
    """Convert a raw experiment table to the canonical schema.

    Returns ``(dataframe, report)``. Nothing is invented: a column the file does
    not contain stays NaN / "Unknown" and is listed in ``report["missing_inputs"]``.
    """
    df = rename_and_coalesce(raw)
    unmapped = [c for c in df.columns if c not in CANONICAL_COLUMNS and c not in _INTERMEDIATE]

    for col in NUMERIC_COLUMNS + ["_o2_frac", "_pressure_atm", "_airflow_mms", "_temp_c"]:
        if col in df:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    # Unit standardisation ------------------------------------------------- #
    if "O2_pct" in df and df["O2_pct"].notna().any() and df["O2_pct"].max() <= 1.0:
        df["O2_pct"] = df["O2_pct"] * 100.0  # given as mole fraction
    if "_o2_frac" in df:
        df["O2_pct"] = df.get("O2_pct", pd.Series(np.nan, index=df.index)).combine_first(df["_o2_frac"] * 100.0)
    if "_pressure_atm" in df:
        df["Pressure_kPa"] = df.get("Pressure_kPa", pd.Series(np.nan, index=df.index)).combine_first(df["_pressure_atm"] * 101.325)
    if "_airflow_mms" in df:
        df["Airflow_cms"] = df.get("Airflow_cms", pd.Series(np.nan, index=df.index)).combine_first(df["_airflow_mms"] / 10.0)
    if "_temp_c" in df:
        df["Max_Temp_K"] = df.get("Max_Temp_K", pd.Series(np.nan, index=df.index)).combine_first(df["_temp_c"] + 273.15)

    # Outcome: extinguished flag > burned flag > free text ------------------ #
    outcome = pd.Series([None] * len(df), index=df.index, dtype=object)
    for col, parser in (("_extinguished", _outcome_from_extinguished),
                        ("_burned", _outcome_from_burned),
                        ("_outcome_text", _text_outcome)):
        if col in df:
            outcome = outcome.combine_first(df[col].map(parser).astype(object))
    df["Outcome"] = outcome.fillna(UNKNOWN)

    # Categorical / text columns -------------------------------------------- #
    for col in CANONICAL_COLUMNS:
        if col not in df:
            df[col] = np.nan
    df["Fuel"] = df["Fuel"].fillna("Unspecified").astype(str)
    df["Fuel_Phase"] = df["Fuel_Phase"].map(_fuel_phase)
    df["Flow_Direction"] = df["Flow_Direction"].map(_flow_direction)
    df["Notes"] = df["Notes"].fillna("").astype(str)
    df["Source"] = df["Source"].fillna(source or "Unknown source").astype(str)
    prefix = re.sub(r"[^A-Za-z0-9]+", "-", (source or "EXP").rsplit(".", 1)[0]).strip("-")[:16] or "EXP"
    generated = pd.Series([f"{prefix}-{i + 1:03d}" for i in range(len(df))], index=df.index)
    df["Experiment_ID"] = df["Experiment_ID"].astype("object").where(df["Experiment_ID"].notna(), generated).astype(str)
    df["Is_Illustrative"] = df["Is_Illustrative"].map(_flag).map(lambda v: bool(v) if v is not None else False)

    df["Risk_Score"] = df.apply(fire_risk_score, axis=1) if len(df) else pd.Series(dtype=float)
    df["Mission_Profile"] = df.apply(mission_profile, axis=1) if len(df) else pd.Series(dtype=object)
    df = df[CANONICAL_COLUMNS].reset_index(drop=True)

    report = {
        "rows": len(df),
        "missing_inputs": [c for c in KEY_INPUTS if (df[c] == UNKNOWN).all() or df[c].isna().all()],
        "unknown_outcome_rows": int((df["Outcome"] == UNKNOWN).sum()),
        "unmapped_columns": unmapped,
    }
    return df, report


# --------------------------------------------------------------------------- #
# Illustrative sample data
# --------------------------------------------------------------------------- #
def sample_dataset() -> pd.DataFrame:
    """Hand-written rows that mimic the style of PSI combustion experiments.

    These are NOT NASA measurements. They exist so the dashboard runs before real
    data is downloaded, and every row is flagged ``Is_Illustrative = True``.
    """
    rows = [
        dict(Experiment_ID="ILL-01", Source="BASS-II style (illustrative)", Fuel="PMMA acrylic (thick)",
             Fuel_Phase="Solid", Thickness_mm=6.0, Flow_Direction=OPPOSED, O2_pct=21.0, Pressure_kPa=101.3,
             Airflow_cms=5.0, Spread_Rate_mms=4.2, Spread_Uncertainty_mms=0.4, Outcome=SUSTAINED,
             Max_Temp_K=1150, Droplet_Delta=0.0,
             Notes="A thick PMMA block kept burning at low airflow (5 cm/s). Turning the fan off increased smoldering and CO release."),
        dict(Experiment_ID="ILL-02", Source="BASS-II style (illustrative)", Fuel="Thin cotton fabric",
             Fuel_Phase="Solid", Thickness_mm=0.3, Flow_Direction=CONCURRENT, O2_pct=21.0, Pressure_kPa=101.3,
             Airflow_cms=1.5, Spread_Rate_mms=0.0, Spread_Uncertainty_mms=0.1, Outcome=EXTINGUISHED,
             Max_Temp_K=610, Droplet_Delta=0.0,
             Notes="With airflow below 2 cm/s the oxygen supply to a thin fabric dropped and the flame went out in about 12 s."),
        dict(Experiment_ID="ILL-03", Source="FLEX-2 style (illustrative)", Fuel="n-Heptane fuel droplet",
             Fuel_Phase="Liquid", Thickness_mm=3.2, Flow_Direction=QUIESCENT, O2_pct=19.0, Pressure_kPa=101.3,
             Airflow_cms=0.0, Spread_Rate_mms=0.0, Spread_Uncertainty_mms=0.2, Outcome=EXTINGUISHED,
             Max_Temp_K=685, Droplet_Delta=-0.45,
             Notes="The visible hot flame went out but the droplet kept shrinking: a cool flame near 685 K. Formaldehyde and CO risk."),
        dict(Experiment_ID="ILL-04", Source="SOFIE style (illustrative)", Fuel="Nomex cable insulation",
             Fuel_Phase="Solid", Thickness_mm=1.2, Flow_Direction=CONCURRENT, O2_pct=34.0, Pressure_kPa=56.5,
             Airflow_cms=8.0, Spread_Rate_mms=15.8, Spread_Uncertainty_mms=1.1, Outcome=SUSTAINED,
             Max_Temp_K=1480, Droplet_Delta=0.0,
             Notes="In a lunar-habitat atmosphere (34% O2, 56.5 kPa) flame spread tripled and the insulation melted and dripped."),
        dict(Experiment_ID="ILL-05", Source="SAFFIRE style (illustrative)", Fuel="Cotton-fiberglass fabric (SIBAL)",
             Fuel_Phase="Solid", Thickness_mm=0.8, Flow_Direction=CONCURRENT, O2_pct=21.0, Pressure_kPa=101.3,
             Airflow_cms=20.0, Spread_Rate_mms=12.5, Spread_Uncertainty_mms=0.9, Outcome=SUSTAINED,
             Max_Temp_K=1320, Droplet_Delta=0.0,
             Notes="At spacecraft duct-scale airflow (20 cm/s) the flame advanced steadily and produced dense smoke."),
        dict(Experiment_ID="ILL-06", Source="ACME style (illustrative)", Fuel="Methane gas burner",
             Fuel_Phase="Gas", Thickness_mm=0.0, Flow_Direction=CONCURRENT, O2_pct=17.5, Pressure_kPa=101.3,
             Airflow_cms=12.0, Spread_Rate_mms=0.0, Spread_Uncertainty_mms=0.3, Outcome=EXTINGUISHED,
             Max_Temp_K=920, Droplet_Delta=0.0,
             Notes="With nitrogen dilution below 17.5% O2 the gas flame went out through radiative heat loss."),
        dict(Experiment_ID="ILL-07", Source="SAME style (illustrative)", Fuel="Polyethylene wire insulation",
             Fuel_Phase="Solid", Thickness_mm=0.5, Flow_Direction=OPPOSED, O2_pct=25.0, Pressure_kPa=101.3,
             Airflow_cms=3.0, Spread_Rate_mms=6.1, Spread_Uncertainty_mms=0.6, Outcome=SUSTAINED,
             Max_Temp_K=1240, Droplet_Delta=0.0,
             Notes="Oxygen-enriched air let the flame spread against a weak 3 cm/s flow."),
        dict(Experiment_ID="ILL-08", Source="BASS style (illustrative)", Fuel="Nomex fabric",
             Fuel_Phase="Solid", Thickness_mm=0.4, Flow_Direction=OPPOSED, O2_pct=21.0, Pressure_kPa=101.3,
             Airflow_cms=2.0, Spread_Rate_mms=0.0, Spread_Uncertainty_mms=0.1, Outcome=EXTINGUISHED,
             Max_Temp_K=650, Droplet_Delta=0.0,
             Notes="Nomex fabric self-extinguished at 2 cm/s in standard cabin air."),
    ]
    df, _ = harmonize_frame(pd.DataFrame(rows).assign(Is_Illustrative=True))
    return df