from __future__ import annotations

import unittest
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd

from src.advanced_features import (add_causal_features, apply_feature_state,
                                   fit_feature_state)
from src.features import DYNAMIC, make_features, model_matrix
from src.schema import load_table


class NoLeakageTests(unittest.TestCase):
    def test_future_sensor_changes_do_not_change_day_t_features(self) -> None:
        dates = pd.date_range("2026-01-01", periods=18, freq="D")
        frame = pd.DataFrame({
            "date": dates,
            "asset_id": "TEST-1",
            "asset_type": "pump",
            "shop": "test",
            "operating_mode": "steady",
            "age_years": 4.0,
            "load": np.linspace(.55, .8, len(dates)),
            "ambient_temp_c": np.linspace(16, 22, len(dates)),
            "vibration": np.linspace(2.0, 2.8, len(dates)),
            "temperature_c": np.linspace(55, 61, len(dates)),
            "winding_temp_c": np.linspace(58, 64, len(dates)),
            "current_a": np.linspace(10, 15, len(dates)),
            "operating_hours": np.arange(len(dates), dtype=float) * 12,
            "starts": np.arange(len(dates), dtype=float),
            "pressure_kpa": np.linspace(760, 700, len(dates)),
            "flow_rate": np.linspace(1.2, 1.0, len(dates)),
            "oil_pressure_kpa": np.linspace(120, 110, len(dates)),
            "oil_quality_index": np.linspace(.98, .9, len(dates)),
            "pressure_bar": np.linspace(7.6, 7.0, len(dates)),
            "bearing_temp_mean_c": np.linspace(54, 60, len(dates)),
            "bearing_temp_max_c": np.linspace(58, 66, len(dates)),
            "winding_temp_mean_c": np.linspace(58, 64, len(dates)),
            "winding_temp_max_c": np.linspace(62, 70, len(dates)),
            "vibration_max_mm_s": np.linspace(2.5, 4.0, len(dates)),
            "vibration_1x_mm_s": np.linspace(1.1, 1.8, len(dates)),
            "vibration_2x_mm_s": np.linspace(.5, .9, len(dates)),
            "vibration_high_mm_s": np.linspace(.3, .6, len(dates)),
            "coupling_temp_c": np.linspace(52, 58, len(dates)),
            "rpm": np.full(len(dates), 1450.0),
            "nominal_rpm": np.full(len(dates), 1450.0),
            "nominal_power_kw": np.full(len(dates), 7.5),
            "vibration_norm": np.full(len(dates), 3.0),
            "temp_norm": np.full(len(dates), 55.0),
            "current_norm": np.full(len(dates), 14.0),
            "days_since_repair": np.arange(len(dates), dtype=float),
            "fault_7d": "healthy",
            "risk_7d": 0,
        })
        t = dates[10]
        changed = frame.copy(deep=True)
        future = changed.date > t
        sensor_cols = set(DYNAMIC) | {"flow_m3_h"}
        for col in sensor_cols:
            if col in changed and pd.api.types.is_numeric_dtype(changed[col]):
                changed.loc[future, col] = changed.loc[future, col] * 3.0 + 17.0

        groups = "ABCDEF"
        before_features = add_causal_features(make_features(frame), groups)
        after_features = add_causal_features(make_features(changed), groups)
        # Fit all train-derived normalization/residual state before t and reuse it.
        fit_rows = before_features.date < t
        state = fit_feature_state(before_features.loc[fit_rows], groups)
        before_features = apply_feature_state(before_features, groups, state)
        after_features = apply_feature_state(after_features, groups, state)
        before = model_matrix(before_features)
        after = model_matrix(after_features)
        row_before = before.loc[before_features.date.eq(t)].to_numpy(dtype=np.float64)
        row_after = after.loc[after_features.date.eq(t)].to_numpy(dtype=np.float64)
        self.assertEqual(row_before.tobytes(), row_after.tobytes())

    def test_test_start_uses_only_past_train_history(self) -> None:
        train = load_table(ROOT / "train.csv", ROOT / "assets.csv", require_labels=True)
        test = load_table(ROOT / "test.csv", ROOT / "assets.csv")
        common_assets = sorted(set(train.asset_id) & set(test.asset_id))
        self.assertTrue(common_assets, "Expected assets shared by train and test")
        pump_assets = set(train.loc[train.asset_type.eq("pump"), "asset_id"])
        pump_common_assets = sorted(set(common_assets) & pump_assets)
        self.assertTrue(pump_common_assets, "Expected at least one shared pump for pressure/flow history checks")
        asset = pump_common_assets[0]
        history = train.loc[train.asset_id.eq(asset)].sort_values("date").tail(20).copy()
        # Fit type baselines only on labelled train history, then ensure inference
        # history reaches feature generation with no targets attached.
        groups = "ABCDEF"
        state_features = add_causal_features(make_features(history), groups)
        state = fit_feature_state(state_features, groups)
        history = history.drop(columns=["fault_7d", "risk_7d"], errors="ignore")
        future = test.loc[test.asset_id.eq(asset)].sort_values("date").head(8).copy()
        first_test_date = future.date.min()
        prev = history.loc[history.date.eq(first_test_date - pd.Timedelta(days=1))]
        self.assertEqual(len(prev), 1, "Chosen device should have the day before test in train history")

        combined = pd.concat([history, future], ignore_index=True, sort=False)
        engineered = add_causal_features(make_features(combined), groups)
        engineered = apply_feature_state(engineered, groups, state)
        first = engineered.loc[engineered.date.eq(first_test_date)].iloc[0]
        self.assertAlmostEqual(float(first.vibration_lag_1), float(prev.iloc[0].vibration), places=12)
        window_start = first_test_date - pd.Timedelta(days=6)
        window_values = combined.loc[combined.date.between(window_start, first_test_date), "vibration"].dropna()
        self.assertAlmostEqual(float(first.vibration_mean_7d), float(window_values.mean()), places=12)
        pressure_values = combined.loc[
            combined.asset_id.eq(asset) & combined.date.between(window_start, first_test_date),
            "pressure_bar",
        ].dropna()
        flow_values = combined.loc[
            combined.asset_id.eq(asset) & combined.date.between(window_start, first_test_date),
            "flow_rate",
        ].dropna()
        self.assertAlmostEqual(float(first.adv_F_cavitation_pressure_std7), float(pressure_values.std()), places=12)
        self.assertAlmostEqual(float(first.adv_F_cavitation_flow_std7), float(flow_values.std()), places=12)
        self.assertIn("adv_A_current_to_load_power", engineered.columns)
        self.assertIn("adv_F_vibration_2x_to_1x", engineered.columns)
        non_pumps = engineered.asset_type.ne("pump")
        if non_pumps.any():
            pump_only = ["adv_F_cavitation_pressure_std7", "adv_F_cavitation_flow_std7",
                         "adv_F_cavitation_pressure_flow_ratio", "adv_F_cavitation_pressure_flow_delta14"]
            self.assertTrue(engineered.loc[non_pumps, pump_only].isna().all().all())

        # Changing later test observations cannot alter the first test-day features.
        changed = combined.copy(deep=True)
        mask = changed.date > first_test_date
        for col in DYNAMIC:
            if col in changed and pd.api.types.is_numeric_dtype(changed[col]):
                changed.loc[mask, col] = changed.loc[mask, col] * 4.0 + 23.0
        original_matrix = model_matrix(engineered)
        changed_features = add_causal_features(make_features(changed), groups)
        changed_features = apply_feature_state(changed_features, groups, state)
        changed_matrix = model_matrix(changed_features)
        row_mask = engineered.date.eq(first_test_date)
        changed_mask = changed_features.date.eq(first_test_date)
        self.assertEqual(
            original_matrix.loc[row_mask].to_numpy(dtype=np.float64).tobytes(),
            changed_matrix.loc[changed_mask].to_numpy(dtype=np.float64).tobytes(),
        )
        self.assertNotIn("fault_7d", original_matrix.columns)
        self.assertNotIn("risk_7d", original_matrix.columns)
        self.assertNotIn("asset_id", original_matrix.columns)
        self.assertNotIn("row_id", original_matrix.columns)


if __name__ == "__main__":
    unittest.main()
