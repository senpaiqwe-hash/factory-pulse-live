"""Causal, fold-fitted feature groups for predictive maintenance."""
from __future__ import annotations

from typing import Iterable

import numpy as np
import pandas as pd

GROUPS = tuple("ABCDEF")
B_CHANNELS = (
    "vibration", "temperature_c", "winding_temp_c", "current_a",
    "bearing_temp_mean_c", "winding_temp_mean_c", "vibration_max_mm_s",
    "vibration_1x_mm_s", "vibration_2x_mm_s", "vibration_high_mm_s",
    "pressure_bar", "flow_m3_h",
)
E_CHANNELS = (
    "vibration", "temperature_c", "winding_temp_c", "current_a",
    "bearing_temp_mean_c", "winding_temp_mean_c", "vibration_max_mm_s",
    "vibration_1x_mm_s", "vibration_2x_mm_s", "vibration_high_mm_s",
    "pressure_bar", "flow_m3_h", "vibration_deviation",
    "temperature_deviation", "current_deviation", "vibration_change_7d",
    "temperature_c_change_7d", "current_a_change_7d",
    "adv_B_vibration_slope_7d", "adv_B_temperature_c_slope_7d",
    "adv_B_current_a_slope_7d",
)
A_MODELS = {
    "vibration": ("load", "ambient_temp_c"),
    "temperature_c": ("load", "ambient_temp_c"),
    "winding_temp_c": ("load", "ambient_temp_c"),
    "current_a": ("load", "nominal_power_kw"),
}
D_CHANNELS = ("vibration", "temperature_c", "winding_temp_c", "current_a", "pressure_bar", "flow_m3_h")


def normalize_groups(groups: Iterable[str] | str | None) -> tuple[str, ...]:
    if groups is None:
        return ()
    if isinstance(groups, str):
        values = list(groups.upper().replace(",", "").replace(" ", ""))
    else:
        values = [str(x).upper() for x in groups]
    invalid = sorted(set(values) - set(GROUPS))
    if invalid:
        raise ValueError(f"Unknown feature groups: {invalid}; expected A-F")
    return tuple(group for group in GROUPS if group in values)


def _calendar_stat(frame: pd.DataFrame, column: str, days: int, stat: str) -> pd.Series:
    parts = []
    for _, group in frame.groupby("asset_id", sort=False):
        series = group.set_index("date")[column].astype(float)
        rolling = series.rolling(f"{days}D", closed="right", min_periods=2 if stat == "std" else 1)
        values = getattr(rolling, stat)().to_numpy()
        parts.append(pd.Series(values, index=group.index))
    return pd.concat(parts).sort_index()


def _calendar_ewm(frame: pd.DataFrame, column: str, days: int) -> pd.Series:
    parts = []
    for _, group in frame.groupby("asset_id", sort=False):
        series = group.set_index("date")[column].astype(float)
        values = series.ewm(halflife=pd.Timedelta(days=days), times=series.index, adjust=True, min_periods=1).mean().to_numpy()
        parts.append(pd.Series(values, index=group.index))
    return pd.concat(parts).sort_index()


def _calendar_slope(frame: pd.DataFrame, column: str, days: int) -> pd.Series:
    parts = []
    for _, group in frame.groupby("asset_id", sort=False):
        dates = pd.DatetimeIndex(group.date)
        x_values = (dates - dates.min()).days.astype(float)
        y = group[column].astype(float).to_numpy()
        valid = np.isfinite(y).astype(float)
        y0 = np.nan_to_num(y, nan=0.0)
        indexed = lambda values: pd.Series(values, index=dates)
        window = f"{days}D"
        rolling = lambda values: indexed(values).rolling(window, closed="right", min_periods=2).sum().to_numpy()
        n = rolling(valid)
        sx = rolling(x_values * valid)
        sy = rolling(y0 * valid)
        sxx = rolling(x_values * x_values * valid)
        sxy = rolling(x_values * y0 * valid)
        denom = n * sxx - sx * sx
        slope = np.divide(n * sxy - sx * sy, denom, out=np.full(len(group), np.nan), where=denom > 0)
        parts.append(pd.Series(slope, index=group.index))
    return pd.concat(parts).sort_index()


def add_causal_features(features: pd.DataFrame, groups: Iterable[str] | str | None) -> pd.DataFrame:
    """Add groups B/C/D. Every value uses sensors from the same or earlier date only."""
    selected = normalize_groups(groups)
    df = features.copy()
    if not selected:
        return df
    added: dict[str, pd.Series | float] = {}
    if "B" in selected:
        for col in B_CHANNELS:
            if col not in df:
                continue
            means = {}
            for window in (3, 7, 14, 30):
                means[window] = (df[f"{col}_mean_{window}d"] if window in (7, 14) and f"{col}_mean_{window}d" in df
                                 else _calendar_stat(df, col, window, "mean"))
                if window not in (7, 14):  # base features already contain these means
                    added[f"adv_B_{col}_mean_{window}d"] = means[window]
                added[f"adv_B_{col}_std_{window}d"] = _calendar_stat(df, col, window, "std")
                added[f"adv_B_{col}_max_{window}d"] = _calendar_stat(df, col, window, "max")
                added[f"adv_B_{col}_ewm_{window}d"] = _calendar_ewm(df, col, window)
            added[f"adv_B_{col}_ratio_mean14"] = df[col] / means[14].abs().clip(lower=1e-6)
            added[f"adv_B_{col}_mean7_minus_mean30"] = means[7] - means[30]
            for window in (7, 14):
                added[f"adv_B_{col}_slope_{window}d"] = _calendar_slope(df, col, window)

    if "C" in selected:
        eps = 1e-6
        vib = df.get("vibration_mean_mm_s", df.get("vibration"))
        vib_max = df.get("vibration_max_mm_s", df.get("vibration"))
        bearing = df.get("bearing_temp_mean_c", df.get("temperature_c"))
        vib_change = df.get("vibration_change_7d", pd.Series(np.nan, index=df.index))
        temp_change = df.get("bearing_temp_mean_c_change_7d", df.get("temperature_c_change_7d", pd.Series(np.nan, index=df.index)))
        added["adv_C_lubrication_temp_vibration_ratio"] = bearing / vib.abs().clip(lower=eps)
        added["adv_C_lubrication_temp_gain_stable_vibration"] = temp_change / (vib_change.abs() + .1)
        added["adv_C_peak_factor"] = vib_max / vib.abs().clip(lower=eps)
        band1 = df.get("vibration_1x_mm_s", pd.Series(np.nan, index=df.index)).abs()
        band2 = df.get("vibration_2x_mm_s", pd.Series(np.nan, index=df.index)).abs()
        high = df.get("vibration_high_mm_s", pd.Series(np.nan, index=df.index)).abs()
        band_sum = (band1 + band2 + high).clip(lower=eps)
        added["adv_C_vib_1x_share"] = band1 / band_sum
        added["adv_C_vib_2x_share"] = band2 / band_sum
        added["adv_C_vib_high_share"] = high / band_sum
        added["adv_C_vib_2x_to_1x"] = band2 / band1.clip(lower=eps)
        added["adv_C_vib_high_to_1x"] = high / band1.clip(lower=eps)

        pressure = df.get("pressure_bar", pd.Series(np.nan, index=df.index))
        flow = df.get("flow_rate", df.get("flow_m3_h", pd.Series(np.nan, index=df.index)))
        added["adv_C_cavitation_pressure_std7"] = _calendar_stat(df, "pressure_bar", 7, "std") if "pressure_bar" in df else np.nan
        flow_col = "flow_rate" if "flow_rate" in df else "flow_m3_h"
        added["adv_C_cavitation_flow_std7"] = _calendar_stat(df, flow_col, 7, "std") if flow_col in df else np.nan
        ratio = pressure / flow.abs().clip(lower=eps)
        added["adv_C_pressure_flow_ratio"] = ratio
        ratio_mean14 = _calendar_stat(pd.DataFrame({"asset_id":df.asset_id,"date":df.date,"ratio":ratio}), "ratio", 14, "mean")
        added["adv_C_pressure_flow_ratio_delta14"] = ratio - ratio_mean14
        current_expected = df.get("current_expected", pd.Series(np.nan, index=df.index))
        winding = df.get("winding_temp_c", pd.Series(np.nan, index=df.index))
        winding_expected = df.get("temperature_expected", pd.Series(np.nan, index=df.index))
        added["adv_C_overload_current_excess_load"] = df.get("current_a", pd.Series(np.nan, index=df.index)) - current_expected
        added["adv_C_winding_temp_excess_load"] = winding - winding_expected

    if added:
        df = pd.concat([df, pd.DataFrame(added, index=df.index)], axis=1)

    if "D" in selected:
        df = _add_repair_cycle_features(df)
    if "F" in selected:
        df = _add_targeted_failure_features(df)
    return df


def _add_targeted_failure_features(frame: pd.DataFrame) -> pd.DataFrame:
    """Small pump and motor signatures for cavitation, overload, and misalignment."""
    df = frame.copy()
    eps = 1e-6
    pump = df["asset_type"].astype(str).str.lower().eq("pump")
    pressure_col = "pressure_bar" if "pressure_bar" in df else None
    flow_col = "flow_rate" if "flow_rate" in df else ("flow_m3_h" if "flow_m3_h" in df else None)
    pressure = pd.to_numeric(df[pressure_col], errors="coerce") if pressure_col else pd.Series(np.nan, index=df.index)
    flow = pd.to_numeric(df[flow_col], errors="coerce") if flow_col else pd.Series(np.nan, index=df.index)

    pressure_std = _calendar_stat(df, pressure_col, 7, "std") if pressure_col else pd.Series(np.nan, index=df.index)
    flow_std = _calendar_stat(df, flow_col, 7, "std") if flow_col else pd.Series(np.nan, index=df.index)
    ratio = pressure / (flow + eps)
    ratio = ratio.where(pump)
    ratio_frame = pd.DataFrame({"asset_id": df.asset_id, "date": df.date, "ratio": ratio}, index=df.index)
    ratio_mean14 = _calendar_stat(ratio_frame, "ratio", 14, "mean")

    df["adv_F_cavitation_pressure_std7"] = pressure_std.where(pump)
    df["adv_F_cavitation_flow_std7"] = flow_std.where(pump)
    df["adv_F_cavitation_pressure_flow_ratio"] = ratio
    df["adv_F_cavitation_pressure_flow_delta14"] = (ratio - ratio_mean14).where(pump)
    vib1 = pd.to_numeric(df.get("vibration_1x_mm_s", pd.Series(np.nan, index=df.index)), errors="coerce")
    vib2 = pd.to_numeric(df.get("vibration_2x_mm_s", pd.Series(np.nan, index=df.index)), errors="coerce")
    df["adv_F_vibration_2x_to_1x"] = vib2 / (vib1 + eps)
    return df


def _add_repair_cycle_features(frame: pd.DataFrame) -> pd.DataFrame:
    df = frame.copy()
    if "days_since_repair" not in df:
        return df
    columns = [c for c in D_CHANNELS if c in df]
    baselines = {c: pd.Series(np.nan, index=df.index, dtype=float) for c in columns}
    for _, asset in df.groupby("asset_id", sort=False):
        days = pd.to_numeric(asset.days_since_repair, errors="coerce")
        prior = days.shift(1)
        reset = days.diff().lt(0) | (days.le(4) & prior.gt(4))
        # A truncated history that starts well after a repair cannot recover the
        # real post-repair baseline. Start a cycle only when its first observed
        # day is within the first five repair days.
        if len(days) and pd.notna(days.iloc[0]) and days.iloc[0] <= 4:
            reset.iloc[0] = True
        cycle = reset.fillna(False).cumsum()
        for _, cycle_rows in asset.groupby(cycle, sort=False):
            first_day = pd.to_numeric(cycle_rows.days_since_repair, errors="coerce").iloc[0]
            for col in columns:
                values = pd.to_numeric(cycle_rows[col], errors="coerce").to_numpy(dtype=float)
                known = []
                first5_values = []
                for i, value in enumerate(values):
                    if pd.notna(first_day) and first_day <= 4 and i < 5 and np.isfinite(value):
                        first5_values.append(value)
                    if not pd.notna(first_day) or first_day > 4:
                        baseline = np.nan
                    elif i < 5:
                        baseline = float(np.mean(first5_values)) if first5_values else np.nan
                    else:
                        baseline = float(np.mean(first5_values)) if first5_values else np.nan
                    known.append(baseline)
                baselines[col].loc[cycle_rows.index] = known
    for col, baseline in baselines.items():
        df[f"adv_D_{col}_postrepair_baseline"] = baseline
        df[f"adv_D_{col}_postrepair_delta"] = df[col] - baseline
    return df


def _design(frame: pd.DataFrame, predictors: tuple[str, ...], medians: dict[str, float]) -> np.ndarray:
    cols = [np.ones(len(frame), dtype=float)]
    for name in predictors:
        values = pd.to_numeric(frame[name], errors="coerce").to_numpy(dtype=float)
        values = np.where(np.isfinite(values), values, medians[name])
        cols.append(values)
    return np.column_stack(cols)


def fit_feature_state(training_features: pd.DataFrame, groups: Iterable[str] | str | None) -> dict:
    """Fit A/E parameters on the supplied training fold only."""
    selected = normalize_groups(groups)
    state: dict = {"groups": list(selected)}
    if "A" in selected:
        healthy = training_features.loc[training_features.get("fault_7d", "healthy").astype(str).eq("healthy")] if "fault_7d" in training_features else training_features
        models = {}
        for target, predictors in A_MODELS.items():
            global_model = _fit_linear(healthy, target, predictors)
            by_type = {}
            for asset_type, group in healthy.groupby("asset_type", sort=False):
                candidate = _fit_linear(group, target, predictors)
                if candidate["n"] >= max(30, len(predictors) * 5):
                    by_type[str(asset_type)] = candidate
            models[target] = {"global": global_model, "by_type": by_type}
        state["A"] = models
    if "E" in selected:
        global_stats = {}
        type_stats = {}
        channels = [c for c in E_CHANNELS if c in training_features]
        for col in channels:
            values = pd.to_numeric(training_features[col], errors="coerce")
            global_stats[col] = _mean_std(values)
        for asset_type, group in training_features.groupby("asset_type", sort=False):
            type_stats[str(asset_type)] = {col: _mean_std(pd.to_numeric(group[col], errors="coerce")) for col in channels}
        state["E"] = {"global": global_stats, "by_type": type_stats, "channels": channels}
    return state


def _fit_linear(frame: pd.DataFrame, target: str, predictors: tuple[str, ...]) -> dict:
    if target not in frame:
        return {"medians": {p: 0.0 for p in predictors}, "coef": [0.0] * (len(predictors) + 1), "n": 0}
    medians = {}
    for name in predictors:
        values = pd.to_numeric(frame[name], errors="coerce")
        medians[name] = float(values.median()) if values.notna().any() else 0.0
    y = pd.to_numeric(frame[target], errors="coerce").to_numpy(dtype=float)
    valid = np.isfinite(y)
    x = _design(frame, predictors, medians)
    valid &= np.isfinite(x).all(axis=1)
    if valid.sum() < len(predictors) + 2:
        return {"medians": medians, "coef": [0.0] * (len(predictors) + 1), "n": int(valid.sum())}
    coef, *_ = np.linalg.lstsq(x[valid], y[valid], rcond=None)
    return {"medians": medians, "coef": coef.astype(float).tolist(), "n": int(valid.sum())}


def _mean_std(values: pd.Series) -> dict[str, float]:
    return {"mean": float(values.mean()) if values.notna().any() else 0.0,
            "std": float(values.std(ddof=0)) if values.notna().any() else 1.0}


def apply_feature_state(features: pd.DataFrame, groups: Iterable[str] | str | None, state: dict | None) -> pd.DataFrame:
    """Apply train-fitted groups A/E; state must come from fit_feature_state."""
    selected = normalize_groups(groups)
    if not selected:
        return features.copy()
    if state is None or tuple(state.get("groups", ())) != selected:
        raise ValueError("Feature-state groups do not match requested groups")
    df = features.copy()
    if "A" in selected:
        for target, predictors in A_MODELS.items():
            target_state = state["A"][target]
            asset_type = df["asset_type"].astype(str)
            expectation = np.empty(len(df), dtype=float)
            for kind, positions in asset_type.groupby(asset_type, sort=False).groups.items():
                model = target_state["by_type"].get(str(kind), target_state["global"])
                x = _design(df.loc[positions], predictors, model["medians"])
                expectation[df.index.get_indexer(positions)] = x @ np.asarray(model["coef"], dtype=float)
            df[f"adv_A_{target}_expected_fit"] = expectation
            df[f"adv_A_{target}_residual_fit"] = df[target].to_numpy(dtype=float) - expectation
        eps = 1e-6
        df["adv_A_temp_minus_ambient"] = df["temperature_c"] - df["ambient_temp_c"]
        df["adv_A_winding_minus_ambient"] = df["winding_temp_c"] - df["ambient_temp_c"]
        load = pd.to_numeric(df.load, errors="coerce").abs().clip(lower=.1)
        power = pd.to_numeric(df.nominal_power_kw, errors="coerce").abs().clip(lower=1.0)
        df["adv_A_vibration_per_load"] = df.vibration / load
        df["adv_A_temperature_per_load"] = df.temperature_c / load
        df["adv_A_winding_temp_per_load"] = df.winding_temp_c / load
        df["adv_A_current_per_load"] = df.current_a / load
        df["adv_A_temperature_per_kw"] = df.temperature_c / power
        df["adv_A_winding_temp_per_kw"] = df.winding_temp_c / power
        df["adv_A_current_per_kw"] = df.current_a / power
        df["adv_A_vibration_per_kw"] = df.vibration / power
        # Stable small denominator for ratios with actual sensor readings.
        df["adv_A_current_to_load_power"] = df.current_a / (load * power + eps)
    if "E" in selected:
        stats = state["E"]
        kinds = df.asset_type.astype(str)
        for col in stats["channels"]:
            means = kinds.map({k: v[col]["mean"] for k, v in stats["by_type"].items()}).fillna(stats["global"][col]["mean"])
            stds = kinds.map({k: v[col]["std"] for k, v in stats["by_type"].items()}).fillna(stats["global"][col]["std"])
            stds = stds.replace(0, 1.0).clip(lower=1e-8)
            df[f"adv_E_{col}_z_by_type"] = (pd.to_numeric(df[col], errors="coerce") - means) / stds
    return df
