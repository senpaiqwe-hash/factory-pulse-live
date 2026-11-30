from __future__ import annotations

import argparse
import os
import tempfile
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from src.inference import predict_bundle
from src.schema import CLASSES, load_table


def validate_predictions(pred: pd.DataFrame, expected_row_ids: pd.Series) -> None:
    required = ["row_id", "risk_7d", "fault_type"]
    if list(pred.columns) != required:
        raise ValueError(f"predictions.csv columns must be exactly {required}")
    if pred.row_id.isna().any() or pred.row_id.duplicated().any():
        raise ValueError("predictions.csv must contain a unique, non-null row_id for every test row")
    expected = list(expected_row_ids)
    if len(pred) != len(expected) or set(pred.row_id) != set(expected):
        raise ValueError(f"row_id coverage mismatch: expected {len(expected)} test rows, got {len(pred)} predictions")
    risk = pd.to_numeric(pred.risk_7d, errors="coerce")
    if risk.isna().any() or not np.isfinite(risk).all() or not risk.between(0, 1).all():
        raise ValueError("all risk_7d values must be finite and in [0, 1]")
    invalid = sorted(set(pred.fault_type.astype(str)) - set(CLASSES))
    if invalid:
        raise ValueError(f"unsupported fault_type codes: {invalid}")


def _temporary_path(target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(prefix=f".{target.stem}.", suffix=target.suffix + ".pending", dir=target.parent)
    os.close(handle)
    return Path(name)


def _make_demo_cache(engineered: pd.DataFrame, combined: pd.DataFrame, test: pd.DataFrame, train_assets: set[str],
                     predictions: pd.DataFrame, shap_path: Path, model: dict) -> dict:
    if not shap_path.exists():
        raise FileNotFoundError(f"Local SHAP file is required to build the demo cache: {shap_path}")
    shap = pd.read_csv(shap_path)
    required_shap = {"row_id", "asset_id", "date", "rank", "feature", "feature_value", "risk_contribution"}
    if not required_shap.issubset(shap.columns):
        raise ValueError(f"SHAP file is missing columns: {sorted(required_shap - set(shap.columns))}")
    if shap.duplicated(["row_id", "rank"]).any() or shap.groupby("row_id").size().ne(5).any():
        raise ValueError("SHAP file must contain exactly five ranked factors per test row")

    test_rows = engineered.loc[engineered["_is_test_row"].astype(bool)].sort_values("_prediction_order").copy()
    if len(test_rows) != len(test):
        raise ValueError("Engineered test rows do not align with test.csv")
    forecast_columns = [
        "row_id", "date", "asset_id", "asset_type", "shop", "load", "ambient_temp_c",
        "vibration", "temperature_c", "current_a", "days_since_repair",
        "vibration_change_7d", "temperature_c_change_7d", "current_a_change_7d",
        "vibration_expected", "temperature_expected", "current_expected",
    ]
    forecast = test_rows[[c for c in forecast_columns if c in test_rows]].copy().reset_index(drop=True)
    forecast["risk_7d"] = predictions.risk_7d.to_numpy(dtype=float)
    forecast["fault_type"] = predictions.fault_type.astype(str).to_numpy()
    forecast["date"] = pd.to_datetime(forecast.date)
    forecast = forecast.sort_values(["date", "asset_id"]).reset_index(drop=True)

    forbidden = {"fault_7d", "risk_7d", "row_id", "_source_order", "_prediction_order", "_is_test_row"}
    history_columns = [c for c in combined.columns if c not in forbidden and not c.startswith("_")]
    history = combined[history_columns].copy()
    history["date"] = pd.to_datetime(history.date)
    history = history.sort_values(["asset_id", "date"]).reset_index(drop=True)
    if {"fault_7d", "risk_7d", "row_id"}.intersection(history.columns):
        raise RuntimeError("Demo history cache must not contain targets or row identifiers")

    test_assets = set(test.asset_id.astype(str))
    unseen = sorted(test_assets - train_assets)
    shap["date"] = pd.to_datetime(shap.date)
    shap = shap.sort_values(["asset_id", "date", "rank"]).reset_index(drop=True)
    return {
        "schema_version": 1,
        "model_name": str(model.get("model_name", "Predictive Maintenance")),
        "fault_threshold": float(model.get("fault_threshold", 0.55)),
        "history": history,
        "predictions": forecast,
        "shap": shap,
        "unseen_assets": unseen,
        "forecast_dates": sorted(forecast.date.dt.strftime("%Y-%m-%d").unique().tolist()),
        "prediction_rows": int(len(forecast)),
        "history_rows": int(len(history)),
    }


def generate_predictions(test_path: Path, output: Path = Path("predictions.csv"),
                         model_path: Path = Path("models/maintenance_models.joblib"),
                         assets_path: Path | None = Path("assets.csv"),
                         history_path: Path | None = None,
                         cache_path: Path | None = None,
                         shap_path: Path | None = None) -> pd.DataFrame:
    started = time.perf_counter()
    test = load_table(test_path, assets_path)
    if "row_id" not in test or test.row_id.isna().any() or test.row_id.duplicated().any():
        raise ValueError("test.csv must have a unique, non-null row_id column (or supported id alias)")
    expected_ids = test.row_id.copy()
    test = test.copy()
    test["_prediction_order"] = test["_source_order"]
    test["_is_test_row"] = True
    row_id_by_order = dict(zip(test["_prediction_order"], test["row_id"]))
    parts = []
    train_assets: set[str] = set()
    if history_path and Path(history_path).exists():
        history = load_table(history_path, assets_path, require_labels=True)
        train_assets = set(history.asset_id.astype(str))
        history["_is_test_row"] = False
        parts.append(history)
    parts.append(test)
    combined = pd.concat(parts, ignore_index=True, sort=False)
    bundle = joblib.load(model_path)
    engineered, risk, raw_fault = predict_bundle(bundle, combined)
    test_mask = engineered._is_test_row.to_numpy(dtype=bool)
    order = np.argsort(engineered.loc[test_mask, "_prediction_order"].to_numpy())
    risk = risk[test_mask][order]
    raw_fault = raw_fault[test_mask][order]
    fault = np.where(risk >= float(bundle.get("fault_threshold", 0.5)), raw_fault, "healthy")
    test_features = engineered.loc[test_mask].sort_values("_prediction_order")
    ordered_ids = test_features["_prediction_order"].map(row_id_by_order).to_numpy()
    predictions = pd.DataFrame({"row_id": ordered_ids, "risk_7d": risk, "fault_type": fault})
    validate_predictions(predictions, expected_ids)

    tmp_output = _temporary_path(Path(output))
    tmp_cache = _temporary_path(Path(cache_path)) if cache_path is not None else None
    try:
        predictions.to_csv(tmp_output, index=False)
        if cache_path is not None:
            chosen_shap = Path(shap_path) if shap_path is not None else Path("models/test_shap_top5.csv")
            demo_cache = _make_demo_cache(engineered, combined, test, train_assets, predictions, chosen_shap, bundle)
            joblib.dump(demo_cache, tmp_cache, compress=1)
        os.replace(tmp_output, output)
        if tmp_cache is not None:
            os.replace(tmp_cache, cache_path)
    finally:
        for temporary in (tmp_output, tmp_cache):
            if temporary is not None and temporary.exists():
                temporary.unlink()

    print(f"Validated {len(predictions):,} predictions -> {Path(output).resolve()}")
    if cache_path is not None:
        print(f"Prepared offline demo cache -> {Path(cache_path).resolve()} ({demo_cache['history_rows']:,} sensor rows, {demo_cache['prediction_rows']:,} forecasts)")
    print(f"Prediction and cache preparation: {time.perf_counter() - started:.2f}s")
    return predictions


if __name__ == "__main__":
    default_test = next((p for p in (Path("test.csv"), Path("data/test.csv")) if p.exists()), Path("test.csv"))
    default_history = next((p for p in (Path("train.csv"), Path("data/train.csv"), Path("data/telemetry.csv")) if p.exists()), Path("train.csv"))
    default_assets = next((p for p in (Path("assets.csv"), Path("data/assets.csv")) if p.exists()), Path("assets.csv"))
    parser = argparse.ArgumentParser(description="Create test predictions and an offline demo cache")
    parser.add_argument("--test", type=Path, default=default_test)
    parser.add_argument("--history", type=Path, default=default_history)
    parser.add_argument("--assets", type=Path, default=default_assets)
    parser.add_argument("--model", type=Path, default=Path("models/maintenance_models.joblib"))
    parser.add_argument("--out", type=Path, default=Path("predictions.csv"))
    parser.add_argument("--cache", type=Path, default=Path("models/demo_cache.joblib"))
    parser.add_argument("--shap", type=Path, default=Path("models/test_shap_top5.csv"))
    parser.add_argument("--no-demo-cache", action="store_true", help="Only generate the competition prediction file")
    args = parser.parse_args()
    generate_predictions(args.test, args.out, args.model, args.assets if args.assets.exists() else None,
                         args.history if args.history.exists() else None,
                         None if args.no_demo_cache else args.cache,
                         None if args.no_demo_cache else args.shap)