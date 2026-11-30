"""As-of-day (t inclusive) feature engineering. No fitted/global test statistics."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

DYNAMIC = (
    "vibration", "temperature_c", "winding_temp_c", "current_a", "load", "operating_hours", "starts", "pressure_kpa", "flow_rate",
    "oil_pressure_kpa", "oil_quality_index", "pressure_bar", "bearing_temp_mean_c", "bearing_temp_max_c", "winding_temp_mean_c", "winding_temp_max_c",
    "vibration_max_mm_s", "vibration_1x_mm_s", "vibration_2x_mm_s", "vibration_high_mm_s", "coupling_temp_c", "rpm",
)
CATEGORICAL = ("asset_type", "shop", "operating_mode")


def _calendar_rolling(df: pd.DataFrame, column: str, days: int) -> pd.Series:
    """Calendar-time window ending at each row's date, including the date itself."""
    parts = []
    for _, group in df.groupby("asset_id", sort=False):
        values = group.set_index("date")[column].rolling(f"{days}D", closed="right", min_periods=1).mean().to_numpy()
        parts.append(pd.Series(values, index=group.index))
    return pd.concat(parts).sort_index()


def _calendar_lag(df: pd.DataFrame, column: str, days: int) -> pd.Series:
    """Exact calendar-day lag; missing dates stay missing instead of shifting rows."""
    source = df.set_index(["asset_id", "date"])[column]
    query = pd.MultiIndex.from_arrays(
        [df["asset_id"].to_numpy(), (df["date"] - pd.Timedelta(days=days)).to_numpy()],
        names=["asset_id", "date"],
    )
    return pd.Series(source.reindex(query).to_numpy(), index=df.index)


def make_features(frame: pd.DataFrame) -> pd.DataFrame:
    df = frame.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values(["asset_id", "date"]).reset_index(drop=True)
    if df.duplicated(["asset_id", "date"]).any():
        raise ValueError("Expected at most one telemetry row per asset_id and date")
    doy = df["date"].dt.dayofyear
    df["season_sin"] = np.sin(2 * math.pi * doy / 365.25)
    df["season_cos"] = np.cos(2 * math.pi * doy / 365.25)
    load_factor = .65 + .65 * df["load"].clip(0, 1.5)
    expected_vib = df["vibration_norm"].clip(lower=.1) * load_factor
    expected_temp = df["temp_norm"] + 25 * (df["load"] - .55) + .72 * (df["ambient_temp_c"] - 17)
    expected_current = df["current_norm"].clip(lower=.1) * load_factor
    df["vibration_expected"] = expected_vib
    df["vibration_deviation"] = df["vibration"] - expected_vib
    df["vibration_norm_ratio"] = df["vibration"] / expected_vib.clip(lower=.1)
    df["temperature_expected"] = expected_temp
    df["temperature_deviation"] = df["temperature_c"] - expected_temp
    df["temperature_norm_delta"] = df["temperature_deviation"]
    df["winding_temperature_deviation"] = df["winding_temp_c"] - expected_temp
    df["current_expected"] = expected_current
    df["current_deviation"] = df["current_a"] - expected_current
    df["current_norm_ratio"] = df["current_a"] / expected_current.clip(lower=.1)
    df["rpm_norm_ratio"] = df["rpm"] / df["nominal_rpm"].replace(0, np.nan)
    df["days_since_repair_log"] = np.log1p(df["days_since_repair"].clip(lower=0))
    df["repair_age_load_interaction"] = df["days_since_repair_log"] * df["load"]
    df["vibration_repair_interaction"] = df["vibration_deviation"] * df["days_since_repair_log"]
    df["temperature_repair_interaction"] = df["temperature_deviation"] * df["days_since_repair_log"]
    df["current_repair_interaction"] = df["current_deviation"] * df["days_since_repair_log"]
    dynamic_features = {}
    for col in DYNAMIC:
        if col not in df:
            df[col] = np.nan

    # Build each calendar-day lookup once for all telemetry channels.
    lag_source = df.set_index(["asset_id", "date"])[list(DYNAMIC)]
    for lag in (1, 3, 7):
        query = pd.MultiIndex.from_arrays(
            [df["asset_id"].to_numpy(), (df["date"] - pd.Timedelta(days=lag)).to_numpy()],
            names=["asset_id", "date"],
        )
        lagged = lag_source.reindex(query)
        for col in DYNAMIC:
            dynamic_features[f"{col}_lag_{lag}"] = lagged[col].to_numpy()

    # Roll all channels together per asset, then restore the sorted input order.
    rolling_index = pd.MultiIndex.from_frame(df[["asset_id", "date"]])
    rolling_source = df.groupby("asset_id", sort=False)[["date", *DYNAMIC]]
    for window in (7, 14):
        rolled = rolling_source.rolling(
            f"{window}D", on="date", closed="right", min_periods=1
        )[list(DYNAMIC)].mean()
        rolled.index = rolled.index.set_names(["asset_id", "date"])
        rolled = rolled.reindex(rolling_index)
        for col in DYNAMIC:
            dynamic_features[f"{col}_mean_{window}d"] = rolled[col].to_numpy()

    for col in DYNAMIC:
        dynamic_features[f"{col}_change_7d"] = df[col] - dynamic_features[f"{col}_lag_7"]
    df = pd.concat([df, pd.DataFrame(dynamic_features, index=df.index)], axis=1).copy()
    # Normalize known anomaly channels to stable physical scales (no fit over train or test).
    df["pressure_low"] = (100. - df["pressure_kpa"]).clip(lower=0) / 100.
    df["flow_low"] = (1. - df["flow_rate"]).clip(lower=0)
    df["oil_pressure_low"] = (100. - df["oil_pressure_kpa"]).clip(lower=0) / 100.
    df["oil_quality_loss"] = (1. - df["oil_quality_index"]).clip(lower=0)
    return df


def model_matrix(features: pd.DataFrame, columns: list[str] | None = None) -> pd.DataFrame:
    # asset_id, row_id, dates and targets are deliberately excluded.
    numeric = [c for c in features.columns if c in {
        "age_years", "load", "ambient_temp_c", "vibration", "temperature_c", "winding_temp_c", "current_a", "operating_hours", "starts",
        "nominal_power_kw", "nominal_rpm", "winding_temperature_deviation", "rpm_norm_ratio",
        "days_since_repair", "season_sin", "season_cos", "vibration_expected", "vibration_deviation", "vibration_norm_ratio",
        "temperature_expected", "temperature_deviation", "temperature_norm_delta", "current_expected", "current_deviation",
        "current_norm_ratio", "days_since_repair_log", "repair_age_load_interaction", "pressure_low", "flow_low",
        "vibration_repair_interaction", "temperature_repair_interaction", "current_repair_interaction",
        "oil_pressure_low", "oil_quality_loss", *DYNAMIC,
    } or c.startswith("adv_") or any(c.startswith(f"{s}_") for s in DYNAMIC)]
    categorical = [c for c in CATEGORICAL if c in features]
    X = pd.get_dummies(features[numeric + categorical], columns=categorical, dtype=float)
    X = X.replace([np.inf, -np.inf], np.nan)
    if columns is not None:
        X = X.reindex(columns=columns, fill_value=0)
    return X.astype(float)
