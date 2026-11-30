from __future__ import annotations

import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import shap

from src.advanced_features import add_causal_features, apply_feature_state
from src.features import make_features, model_matrix
from src.schema import load_table


def _positive_shap(explainer, model, matrix):
    values = explainer.shap_values(matrix, check_additivity=False)
    classes = [int(value) for value in model.classes_]
    if isinstance(values, list):
        return np.asarray(values[classes.index(1)], dtype=float)
    values = np.asarray(values, dtype=float)
    if values.ndim == 3:
        values = values[:, :, classes.index(1)]
    return values


def _positive_expected(explainer, model):
    values = np.asarray(explainer.expected_value)
    if values.ndim == 0:
        return float(values)
    classes = [int(value) for value in model.classes_]
    return float(values.reshape(-1)[classes.index(1)])


def _positive_probability(model, matrix):
    classes = [int(value) for value in model.classes_]
    return np.asarray(model.predict_proba(matrix))[:, classes.index(1)]


def compute(root: Path, model_path: Path, predictions_path: Path,
            output_path: Path, metrics_path: Path, batch_size: int = 384,
            background_rows: int = 8) -> dict:
    root = root.resolve()
    bundle = joblib.load(model_path)
    groups = bundle["risk_feature_groups"]
    columns = bundle["risk_feature_columns"]
    state = bundle["risk_feature_state"]
    xgb_weight = float(bundle["risk_blend_weight"])
    cat_weight = 1.0 - xgb_weight

    print("Preparing causal train/test features...", flush=True)
    train = load_table(root / "train.csv", root / "assets.csv", require_labels=True)
    test = load_table(root / "test.csv", root / "assets.csv", require_labels=False)
    train["_is_test_row"] = False
    test["_is_test_row"] = True
    test["_prediction_order"] = test["_source_order"]
    combined = pd.concat([train, test], ignore_index=True, sort=False)
    features = add_causal_features(make_features(combined), groups)
    features = apply_feature_state(features, groups, state)

    test_mask = features["_is_test_row"].astype(bool)
    test_features = features.loc[test_mask].sort_values("_prediction_order").copy()
    train_features = features.loc[~test_mask]
    X_test = model_matrix(test_features, columns)
    X_train_background = model_matrix(train_features, columns)
    background = X_train_background.sample(
        min(background_rows, len(X_train_background)), random_state=42)

    predictions = pd.read_csv(predictions_path)
    expected_ids = test_features.row_id.astype(str).to_numpy()
    if predictions.row_id.astype(str).tolist() != expected_ids.tolist():
        raise RuntimeError("Candidate predictions do not align with test.csv order")
    if len(predictions) != len(X_test):
        raise RuntimeError("Candidate prediction count differs from test feature count")

    cat_model = bundle["risk_model"]
    xgb_model = bundle["risk_blend_model"]
    cat_explainer = shap.TreeExplainer(
        cat_model, data=background, model_output="probability",
        feature_perturbation="interventional")
    xgb_explainer = shap.TreeExplainer(
        xgb_model, data=background, model_output="probability",
        feature_perturbation="interventional")
    cat_base = _positive_expected(cat_explainer, cat_model)
    xgb_base = _positive_expected(xgb_explainer, xgb_model)
    risk_base = cat_weight * cat_base + xgb_weight * xgb_base
    asset_ids = test_features.asset_id.astype(str).to_numpy()
    dates = pd.to_datetime(test_features.date).dt.strftime("%Y-%m-%d").to_numpy()
    feature_values = X_test.to_numpy(dtype=float)
    rows = []
    max_cat_error = 0.0
    max_xgb_error = 0.0
    max_risk_error = 0.0
    max_prediction_difference = 0.0
    for start in range(0, len(X_test), batch_size):
        stop = min(start + batch_size, len(X_test))
        matrix = X_test.iloc[start:stop]
        cat_sv = _positive_shap(cat_explainer, cat_model, matrix)
        xgb_sv = _positive_shap(xgb_explainer, xgb_model, matrix)
        cat_probability = _positive_probability(cat_model, matrix)
        xgb_probability = _positive_probability(xgb_model, matrix)
        risk_sv = cat_weight * cat_sv + xgb_weight * xgb_sv
        risk = cat_weight * cat_probability + xgb_weight * xgb_probability
        max_cat_error = max(
            max_cat_error,
            float(np.max(np.abs(cat_base + cat_sv.sum(axis=1) - cat_probability))))
        max_xgb_error = max(
            max_xgb_error,
            float(np.max(np.abs(xgb_base + xgb_sv.sum(axis=1) - xgb_probability))))
        max_risk_error = max(
            max_risk_error,
            float(np.max(np.abs(risk_base + risk_sv.sum(axis=1) - risk))))
        reference = predictions.risk_7d.to_numpy(dtype=float)[start:stop]
        max_prediction_difference = max(
            max_prediction_difference, float(np.max(np.abs(risk - reference))))

        for local_i in range(stop - start):
            top = np.argsort(np.abs(risk_sv[local_i]))[-5:][::-1]
            for rank, feature_index in enumerate(top, start=1):
                value = feature_values[start + local_i, feature_index]
                rows.append({
                    "row_id": expected_ids[start + local_i],
                    "asset_id": asset_ids[start + local_i],
                    "date": dates[start + local_i],
                    "risk_7d": float(risk[local_i]),
                    "rank": rank,
                    "feature": str(columns[feature_index]),
                    "feature_value": float(value) if np.isfinite(value) else None,
                    "risk_contribution": float(risk_sv[local_i, feature_index]),
                    "catboost_probability_shap": float(cat_sv[local_i, feature_index]),
                    "xgboost_probability_shap": float(xgb_sv[local_i, feature_index]),
                    "risk_base_value": float(risk_base),
                })
        print(f"SHAP rows {stop:,}/{len(X_test):,}", flush=True)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(output_path, index=False)
    report = {
        "path": str(output_path),
        "rows": int(len(X_test)),
        "top_factors_per_row": 5,
        "records": int(len(rows)),
        "risk_blend_weight_xgboost": xgb_weight,
        "background_rows": int(len(background)),
        "risk_base_value": float(risk_base),
        "max_catboost_probability_shap_error": float(max_cat_error),
        "max_xgboost_probability_shap_error": float(max_xgb_error),
        "max_risk_additivity_error": float(max_risk_error),
        "max_prediction_csv_risk_difference": float(max_prediction_difference),
        "method": "TreeExplainer interventional SHAP in probability space, weighted by final CatBoost/XGBoost blend",
    }
    if metrics_path.exists():
        metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
        metrics["test_shap"] = report
        metrics_path.write_text(json.dumps(metrics, indent=2, ensure_ascii=False) + "\n",
                                encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False), flush=True)
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--metrics", type=Path, required=True)
    parser.add_argument("--batch-size", type=int, default=384)
    parser.add_argument("--background-rows", type=int, default=8)
    args = parser.parse_args()
    compute(args.root, args.model, args.predictions, args.out, args.metrics,
            batch_size=args.batch_size, background_rows=args.background_rows)


if __name__ == "__main__":
    main()
