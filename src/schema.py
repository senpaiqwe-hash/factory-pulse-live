"""Adapt task CSV variants to a shared telemetry schema without test-set fitting."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

FAULTS = ("bearing_wear", "imbalance", "misalignment", "winding_overheat", "lubrication_loss", "overload", "cavitation")
CLASSES = (*FAULTS, "healthy")
TYPE_DEFAULTS = {
    "motor": {"vibration_norm": 2.5, "temp_norm": 62., "current_norm": 18.},
    "pump": {"vibration_norm": 3., "temp_norm": 55., "current_norm": 14.},
    "fan": {"vibration_norm": 2., "temp_norm": 48., "current_norm": 9.},
    "gearbox": {"vibration_norm": 3.5, "temp_norm": 58., "current_norm": 12.},
}
ALIASES = {
    "date": ("date", "timestamp", "datetime", "day", "observation_date"),
    "asset_id": ("asset_id", "machine_id", "equipment_id", "device_id"),
    "asset_type": ("asset_type", "equipment_type", "machine_type", "type"),
    "shop": ("shop", "workshop", "site", "plant"),
    "operating_mode": ("operating_mode", "mode", "state", "work_mode"),
    "age_years": ("age_years", "asset_age_years", "age"),
    "load": ("load", "load_factor", "load_pct", "load_percent", "workload"),
    "ambient_temp_c": ("ambient_temp_c", "ambient_temperature_c", "ambient_temp", "ambient_temperature", "outside_temp_c"),
    "vibration": ("vibration", "vibration_mean_mm_s", "vibration_mm_s", "vibration_rms", "vib"),
    "temperature_c": ("temperature_c", "motor_temp_c", "motor_temperature_c", "temperature", "temp_c", "temp"),
    "winding_temp_c": ("winding_temp_c", "winding_temp", "coil_temp_c", "coil_temperature"),
    "current_a": ("current_a", "current", "current_rms", "current_rms_a", "current_amp"),
    "operating_hours": ("operating_hours", "run_hours", "hours_operated"),
    "starts": ("starts", "start_count", "starts_since_repair", "daily_starts"),
    "days_since_repair": ("days_since_repair", "days_since_last_repair", "days_after_repair", "days_from_repair", "days_from_last_repair", "days_since_maintenance"),
    "last_repair_date": ("last_repair_date", "last_maintenance_date", "repair_date"),
    "commissioning_date": ("commissioning_date", "commissioned_at", "commissioning_day"),
    "vibration_norm": ("vibration_norm", "normal_vibration", "vibration_baseline"),
    "temp_norm": ("temp_norm", "temperature_norm", "normal_temperature", "temperature_baseline"),
    "current_norm": ("current_norm", "normal_current", "current_baseline", "nominal_current_a"),
    "nominal_power_kw": ("nominal_power_kw", "rated_power_kw"),
    "nominal_rpm": ("nominal_rpm", "rated_rpm"),
    "pressure_kpa": ("pressure_kpa", "pressure", "inlet_pressure_kpa"),
    "flow_rate": ("flow_rate", "flow", "flow_rate_m3_h", "flow_m3_h"),
    "oil_pressure_kpa": ("oil_pressure_kpa", "oil_pressure", "lubrication_pressure"),
    "oil_quality_index": ("oil_quality_index", "oil_quality", "lubricant_quality"),
    "risk_7d": ("risk_7d", "target_risk_7d", "risk_label"),
    "fault_7d": ("fault_7d", "fault_type_7d", "target_fault_type", "fault_type", "fault_label"),
    "row_id": ("row_id", "id"),
}
FAULT_ALIASES = {"overheating": "winding_overheat", "electrical_overload": "overload",
                 "lubrication_degradation": "lubrication_loss", "imbalance_misalignment": "misalignment"}


def _rename_aliases(df: pd.DataFrame) -> pd.DataFrame:
    lower = {str(c).strip().lower(): c for c in df.columns}
    rename = {}
    for canonical, names in ALIASES.items():
        if canonical in df.columns:
            continue
        found = next((lower[n.lower()] for n in names if n.lower() in lower), None)
        if found is not None:
            rename[found] = canonical
    return df.rename(columns=rename)


def load_table(path: str | Path, assets_path: str | Path | None = None, require_labels: bool = False) -> pd.DataFrame:
    df = pd.read_csv(path)
    df = _rename_aliases(df)
    df["_source_order"] = np.arange(len(df))
    if assets_path and Path(assets_path).exists():
        assets = _rename_aliases(pd.read_csv(assets_path))
        if "asset_id" in assets and "asset_id" in df:
            assets = assets.drop_duplicates("asset_id", keep="last")
            add = [c for c in assets if c == "asset_id" or c not in df.columns]
            df = df.merge(assets[add], on="asset_id", how="left", validate="many_to_one")
    required = ["date", "asset_id"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"{path}: missing required columns {missing}; supported aliases are in src/schema.py")
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    if df["date"].isna().any():
        raise ValueError(f"{path}: invalid or missing dates")
    df["asset_id"] = df["asset_id"].astype(str)
    df["asset_type"] = df.get("asset_type", pd.Series("motor", index=df.index)).fillna("motor").astype(str).str.lower()
    df["shop"] = df.get("shop", pd.Series("unknown", index=df.index)).fillna("unknown").astype(str)
    if "operating_mode" not in df: df["operating_mode"] = "unknown"
    df["operating_mode"] = df["operating_mode"].fillna("unknown").astype(str)

    if "temperature_c" not in df:
        fallback_temp = next((c for c in ("winding_temp_mean_c", "winding_temp_c", "bearing_temp_mean_c", "coupling_temp_c") if c in df), None)
        if fallback_temp: df["temperature_c"] = df[fallback_temp]
    if "winding_temp_c" not in df and "winding_temp_mean_c" in df:
        df["winding_temp_c"] = df["winding_temp_mean_c"]
    if "pressure_kpa" not in df and "pressure_bar" in df:
        df["pressure_kpa"] = pd.to_numeric(df["pressure_bar"], errors="coerce") * 100.
    if "load" in df:
        df["load"] = pd.to_numeric(df["load"], errors="coerce")
        # Canonical load is a fraction; accepts task load_pct in either 0..1 or 0..100 form.
        df["load"] = df["load"].where(df["load"] <= 1.5, df["load"] / 100.)

    if "days_since_repair" not in df and "last_repair_date" in df:
        repair_date = pd.to_datetime(df["last_repair_date"], errors="coerce")
        df["days_since_repair"] = (df["date"] - repair_date).dt.days.clip(lower=0)
    defaults = {"load": np.nan, "ambient_temp_c": np.nan, "operating_hours": np.nan, "starts": np.nan, "days_since_repair": np.nan,
                "nominal_power_kw": np.nan, "nominal_rpm": np.nan, "rpm": np.nan}
    for col, default in defaults.items():
        if col not in df: df[col] = default
        else: df[col] = pd.to_numeric(df[col], errors="coerce")
    for col in ("vibration_norm", "temp_norm", "current_norm"):
        if col not in df: df[col] = np.nan
        fallback = df["asset_type"].map(lambda t: TYPE_DEFAULTS.get(t, TYPE_DEFAULTS["motor"])[col])
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(fallback)

    # Sensor NaNs remain NaN: some are structural (e.g. pump-only pressure) and
    # others are missing readings. HistGradientBoosting can branch on missingness.
    for col in ("vibration", "temperature_c", "winding_temp_c", "current_a", "pressure_kpa", "flow_rate",
                "oil_pressure_kpa", "oil_quality_index", "bearing_temp_mean_c", "bearing_temp_max_c",
                "winding_temp_mean_c", "winding_temp_max_c", "vibration_max_mm_s", "vibration_1x_mm_s",
                "vibration_2x_mm_s", "vibration_high_mm_s", "coupling_temp_c", "pressure_bar"):
        if col not in df: df[col] = np.nan
        df[col] = pd.to_numeric(df[col], errors="coerce")
    if "commissioning_date" in df:
        commissioning = pd.to_datetime(df["commissioning_date"], errors="coerce")
        tenure = (df["date"] - commissioning).dt.days.clip(lower=0) / 365.25
        if "age_years" not in df: df["age_years"] = tenure
        else: df["age_years"] = pd.to_numeric(df["age_years"], errors="coerce").fillna(tenure)
    if "age_years" not in df: df["age_years"] = 0.
    df["age_years"] = pd.to_numeric(df["age_years"], errors="coerce").fillna(0.)

    if "risk_7d" in df: df["risk_7d"] = pd.to_numeric(df["risk_7d"], errors="coerce")
    if "fault_7d" in df:
        df["fault_7d"] = df["fault_7d"].astype(str).str.strip().str.lower().replace(FAULT_ALIASES)
        if require_labels:
            invalid = sorted(set(df.fault_7d) - set(CLASSES))
            if invalid: raise ValueError(f"{path}: unsupported fault_7d codes {invalid}; expected {list(CLASSES)}")
    if require_labels:
        if "fault_7d" not in df:
            raise ValueError(f"{path}: fault_7d/fault_type label is required for training")
        # The risk target is defined by the task from the class label itself.
        df["risk_7d"] = (df.fault_7d != "healthy").astype(int)
        if df.risk_7d.isna().any() or not df.risk_7d.isin([0, 1]).all():
            raise ValueError(f"{path}: risk_7d labels must be binary 0/1")
    return df.sort_values(["asset_id", "date"]).reset_index(drop=True)
