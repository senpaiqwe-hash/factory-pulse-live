from __future__ import annotations

import numpy as np
import pandas as pd

from .schema import FAULTS


def baseline_predict(frame: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Organizers' transparent threshold baseline adapted to task columns."""
    x = frame.copy()
    def col(name: str) -> pd.Series:
        return pd.to_numeric(x[name], errors="coerce") if name in x else pd.Series(np.nan, index=x.index)
    vibration_high = col("vibration_max_mm_s")
    vibration_1x = col("vibration_1x_mm_s")
    vibration_2x = col("vibration_2x_mm_s")
    bearing = col("bearing_temp_mean_c")
    winding = col("winding_temp_mean_c")
    coupling = col("coupling_temp_c")
    current = col("current_a")
    nominal = col("nominal_current_a")
    if nominal.isna().all() and "current_norm" in x:
        nominal = col("current_norm")
    load = col("load_pct")
    pressure = col("pressure_bar")
    flow = col("flow_m3_h")
    scores = pd.DataFrame({
        "bearing_wear": (vibration_high - .4) / 2 + (bearing - 65) / 30,
        "imbalance": (vibration_1x - .5) / 2,
        "misalignment": (vibration_2x - .4) / 2 + (coupling - 60) / 30,
        "winding_overheat": (winding - 75) / 35,
        "lubrication_loss": (bearing - 75) / 25 - col("vibration_mean_mm_s") / 3,
        "overload": (load - 100) / 30 + (current / nominal - 1),
        "cavitation": (8 - pressure) / 5 + (.16 - flow) * 5 + vibration_high / 3,
    }, index=x.index).fillna(-5.0)
    best = scores.max(axis=1)
    risk = 1.0 / (1.0 + np.exp(-np.clip(4.0 * (best.to_numpy() - .8), -50.0, 50.0)))
    fault = scores.idxmax(axis=1).to_numpy(dtype=object)
    fault[risk < .5] = "healthy"
    return risk, fault
