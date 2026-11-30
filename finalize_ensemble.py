\
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, confusion_matrix, f1_score
from sklearn.utils.class_weight import compute_sample_weight

from benchmark_models import model_factory
from src.advanced_features import add_causal_features, apply_feature_state, fit_feature_state
from src.features import make_features, model_matrix
from src.schema import CLASSES, FAULTS, load_table
from tune_risk_optuna import make_model


def _binary_probability(model, X):
    classes = [int(value) for value in model.classes_]
    return np.asarray(model.predict_proba(X))[:, classes.index(1)]


def _f1(y, prediction, labels):
    return float(f1_score(y, prediction, labels=labels, average="macro", zero_division=0))


def _metric_row(y, risk, raw_fault, threshold, mask):
    yy = np.asarray(y, dtype=str)[mask]
    rr = np.asarray(risk, dtype=float)[mask]
    ff = np.asarray(raw_fault, dtype=str)[mask]
    pred = np.where(rr >= threshold, ff, "healthy")
    failed = yy != "healthy"
    return {
        "rows": int(mask.sum()),
        "fault_rows": int(failed.sum()),
        "average_precision": float(average_precision_score(failed.astype(int), rr)) if failed.any() else 0.0,
        "macro_f1_fault_only": _f1(yy[failed], pred[failed], FAULTS) if failed.any() else 0.0,
        "macro_f1_all": _f1(yy, pred, CLASSES),
        "healthy_false_positives": int(((yy == "healthy") & (pred != "healthy")).sum()),
        "healthy_false_positive_rate": float(((yy == "healthy") & (pred != "healthy")).sum() / max(1, int((yy == "healthy").sum()))),
    }


def _positive_shap(explainer, values, model):
    if isinstance(values, list):
        classes = [int(value) for value in model.classes_]
        return np.asarray(values[classes.index(1)], dtype=float)
    values = np.asarray(values, dtype=float)
    if values.ndim == 3:
        classes = [int(value) for value in model.classes_]
        values = values[:, :, classes.index(1)]
    return values


def _positive_expected(explainer, model):
    value = np.asarray(explainer.expected_value)
    if value.ndim == 0:
        return float(value)
    classes = [int(item) for item in model.classes_]
    return float(value.reshape(-1)[classes.index(1)])


def _importance(cat_model, xgb_model, columns, xgb_weight):
    cat_values = np.asarray(cat_model.get_feature_importance(), dtype=float)
    cat_values = cat_values / max(float(cat_values.sum()), 1e-12)
    raw_gain = xgb_model.get_booster().get_score(importance_type="gain")
    xgb_values = np.asarray([
        float(raw_gain.get(col, raw_gain.get(f"f{i}", 0.0)))
        for i, col in enumerate(columns)
    ], dtype=float)
    xgb_values = xgb_values / max(float(xgb_values.sum()), 1e-12)
    blend = (1.0 - xgb_weight) * cat_values + xgb_weight * xgb_values
    order = np.argsort(blend)[::-1][:20]
    return [
        {"rank": int(i + 1), "feature": str(columns[index]),
         "weighted_importance": float(blend[index]),
         "catboost_importance": float(cat_values[index]),
         "xgboost_gain_importance": float(xgb_values[index])}
        for i, index in enumerate(order)
    ]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--out", type=Path, default=Path("models/feature_trials/final_ensemble"))
    parser.add_argument("--risk-blend-weight", type=float, default=.25)
    parser.add_argument("--baseline", type=Path, default=None)
    parser.add_argument("--threshold", type=float, default=None,
                        help="Use a fixed operating threshold; otherwise maximize fault-only F1 subject to baseline all-class F1")
    parser.add_argument("--skip-shap", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()

    if not 0.0 <= args.risk_blend_weight <= 1.0:
        raise ValueError("--risk-blend-weight must be in [0, 1]")
    groups = "AEF"
    print("Loading labelled training data and fitting A/E states on train only...", flush=True)
    raw = load_table(root / "train.csv", root / "assets.csv", require_labels=True)
    engineered = add_causal_features(make_features(raw), groups)
    state = fit_feature_state(engineered, groups)
    train_features = apply_feature_state(engineered, groups, state)
    X_train = model_matrix(train_features)
    columns = list(X_train.columns)
    y_fault = train_features.fault_7d.astype(str).to_numpy()
    y_risk = (y_fault != "healthy").astype(np.int64)
    risk_weights = compute_sample_weight(class_weight="balanced", y=y_risk)

    optuna_dir = root / "models" / "feature_trials" / "optuna_risk"
    studies = json.loads((optuna_dir / "study_summary.json").read_text(encoding="utf-8"))
    cat_model = make_model("CatBoost", studies["CatBoost"]["best_params"], seed=43)
    xgb_model = make_model("XGBoost", studies["XGBoost"]["best_params"], seed=42)
    print(f"Fitting final risk models on {len(X_train):,} labelled rows...", flush=True)
    cat_model.fit(X_train, y_risk, sample_weight=risk_weights)
    xgb_model.fit(X_train, y_risk, sample_weight=risk_weights)

    fail_mask = y_fault != "healthy"
    code = {name: i for i, name in enumerate(FAULTS)}
    y_fault_code = np.asarray([code[name] for name in y_fault[fail_mask]], dtype=np.int64)
    fault_weights = compute_sample_weight(class_weight="balanced", y=y_fault_code)
    fault_model = model_factory("XGBoost", "multiclass", seed=42)
    print(f"Fitting 7-class fault model on {int(fail_mask.sum()):,} failure rows...", flush=True)
    fault_model.fit(X_train.loc[fail_mask], y_fault_code, sample_weight=fault_weights)

    bundle = {
        "risk_model": cat_model,
        "risk_blend_model": xgb_model,
        "risk_blend_weight": float(args.risk_blend_weight),
        "fault_model": fault_model,
        "fault_label_map": list(FAULTS),
        "fault_threshold": .5 if args.threshold is None else float(args.threshold),
        "risk_feature_groups": list(groups),
        "risk_blend_feature_groups": list(groups),
        "fault_feature_groups": list(groups),
        "risk_feature_columns": columns,
        "risk_blend_feature_columns": columns,
        "fault_feature_columns": columns,
        "risk_feature_state": state,
        "risk_blend_feature_state": state,
        "fault_feature_state": state,
        "feature_groups": list(groups),
        "feature_columns": columns,
        "feature_state": state,
        "fault_classes": list(FAULTS),
        "model_name": f"CatBoost {(1.0-args.risk_blend_weight):.0%} + XGBoost {args.risk_blend_weight:.0%} risk; XGBoost 7-class fault model",
        "model_params": {
            "catboost_risk": studies["CatBoost"]["best_params"],
            "xgboost_risk": studies["XGBoost"]["best_params"],
            "risk_blend_weight": float(args.risk_blend_weight),
            "fault_model_family": "XGBoost",
            "fault_model_params": fault_model.get_params(),
        },
        "training_rows": int(len(X_train)),
        "failure_training_rows": int(fail_mask.sum()),
        "training_cutoff": str(raw.date.max().date()),
        "feature_group_name": groups,
        "seed": 42,
    }
    model_path = out / "maintenance_models.joblib"
    joblib.dump(bundle, model_path, compress=3)
    print(f"Saved candidate model: {model_path}", flush=True)

    validation_dir = root / "models" / "feature_trials" / "families_AEF"
    prepared = joblib.load(validation_dir / "prepared.joblib")
    family_pred = pd.read_csv(validation_dir / "validation_predictions.csv")
    targeted_pred = pd.read_csv(root / "models" / "feature_trials" / "targeted_F_HGB" / "validation_predictions.csv")
    if not family_pred[["asset_id", "date"]].astype(str).equals(targeted_pred[["asset_id", "date"]].astype(str)):
        raise RuntimeError("Validation rows do not align by (asset_id, date)")
    if not np.array_equal(np.asarray(prepared["y_val_fault"], dtype=str), family_pred.actual_fault.astype(str).to_numpy()):
        raise RuntimeError("Prepared validation labels do not align with benchmark prediction rows")
    if not np.array_equal(pd.Series(prepared["val_asset_ids"]).astype(str).to_numpy(),
                          family_pred.asset_id.astype(str).to_numpy()):
        raise RuntimeError("Prepared validation asset IDs do not align with prediction rows")

    X_val = prepared["X_val"]
    cat_val = joblib.load(optuna_dir / "catboost_best.joblib")
    xgb_val = joblib.load(optuna_dir / "xgboost_best.joblib")
    cat_val_prob = _binary_probability(cat_val, X_val)
    xgb_val_prob = _binary_probability(xgb_val, X_val)
    risk = (1.0 - args.risk_blend_weight) * cat_val_prob + args.risk_blend_weight * xgb_val_prob
    y_val = family_pred.actual_fault.astype(str).to_numpy()
    raw_fault = family_pred.XGBoost_fault7.astype(str).to_numpy()
    val_groups = family_pred.asset_group.astype(str).to_numpy()
    masks = {
        "ALL": np.ones(len(y_val), dtype=bool),
        "SEEN_ASSETS": val_groups == "SEEN_ASSETS",
        "UNSEEN_ASSETS": val_groups == "UNSEEN_ASSETS",
    }
    baseline_path = args.baseline.resolve() if args.baseline is not None else (
        root / "models" / "metrics.pre-ensemble-20261128.json"
        if (root / "models" / "metrics.pre-ensemble-20261128.json").exists()
        else root / "models" / "metrics.json"
    )
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    baseline_all = float(baseline["model"]["fault_macro_f1_all_rows"])
    baseline_fault = float(baseline["model"]["fault_macro_f1_failures_only"])
    baseline_ap = float(baseline["model"]["risk_average_precision"])
    feasible = []
    for threshold in np.round(np.arange(.01, .991, .01), 2):
        all_metric = _metric_row(y_val, risk, raw_fault, float(threshold), masks["ALL"])
        if all_metric["macro_f1_all"] >= baseline_all:
            feasible.append((all_metric["macro_f1_fault_only"], all_metric["macro_f1_all"], -threshold, float(threshold)))
    selected_threshold = float(args.threshold) if args.threshold is not None else max(feasible)[3]
    bundle["fault_threshold"] = selected_threshold
    joblib.dump(bundle, model_path, compress=3)
    final_validation = {name: _metric_row(y_val, risk, raw_fault, selected_threshold, mask)
                        for name, mask in masks.items()}
    risk_ap = {name: metric["average_precision"] for name, metric in final_validation.items()}
    final_pred = np.where(risk >= selected_threshold, raw_fault, "healthy")
    failure_rows = y_val != "healthy"
    per_class = {
        name: float(value) for name, value in zip(
            FAULTS,
            f1_score(y_val[failure_rows], final_pred[failure_rows],
                     labels=list(FAULTS), average=None, zero_division=0))
    }
    confusion = confusion_matrix(y_val, final_pred, labels=list(CLASSES)).tolist()
    threshold_rows = []
    for threshold in [0.15, 0.20, 0.25, 0.30, 0.35, selected_threshold, 0.75, 0.77]:
        result = _metric_row(y_val, risk, raw_fault, float(threshold), masks["ALL"])
        threshold_rows.append({
            "threshold": float(threshold),
            "macro_f1_fault_only": result["macro_f1_fault_only"],
            "macro_f1_all": result["macro_f1_all"],
            "healthy_false_positives": result["healthy_false_positives"],
            "healthy_false_positive_rate": result["healthy_false_positive_rate"],
        })

    schemes = {}
    family_report = json.loads((validation_dir / "metrics.json").read_text(encoding="utf-8"))
    for name, result in family_report["risk_schemes"].items():
        schemes[name] = result["subgroups"]
    target_report = json.loads((root / "models" / "feature_trials" / "targeted_F_HGB" / "metrics.json").read_text(encoding="utf-8"))
    benchmark_rows = []
    benchmark_rows.append({
        "name": "Current HGB hybrid",
        "risk_ap": baseline_ap,
        "risk_ap_seen": baseline["subgroups"]["SEEN_ASSETS"]["risk_average_precision"],
        "risk_ap_unseen": baseline["subgroups"]["UNSEEN_ASSETS"]["risk_average_precision"],
        "macro_f1_fault_only": baseline_fault,
        "macro_f1_all": baseline["model"]["fault_macro_f1_all_rows"],
    })
    target_model = target_report["model"]
    target_groups = target_report["subgroups"]
    benchmark_rows.append({
        "name": "Prompt 1 HGB + A/E/F",
        "risk_ap": target_model["risk_average_precision"],
        "risk_ap_seen": target_groups["SEEN_ASSETS"]["risk_average_precision"],
        "risk_ap_unseen": target_groups["UNSEEN_ASSETS"]["risk_average_precision"],
        "macro_f1_fault_only": target_model["fault_macro_f1_failures_only"],
        "macro_f1_all": target_model["fault_macro_f1_all_rows"],
    })
    for name, subgroup in schemes.items():
        all_scores = subgroup["ALL"]
        benchmark_rows.append({
            "name": name,
            "risk_ap": all_scores["risk_average_precision"],
            "risk_ap_seen": subgroup["SEEN_ASSETS"]["risk_average_precision"],
            "risk_ap_unseen": subgroup["UNSEEN_ASSETS"]["risk_average_precision"],
            "macro_f1_fault_only": all_scores["fault_macro_f1_failures_only"],
            "macro_f1_all": all_scores["fault_macro_f1_all_rows"],
        })
    for name, report in studies.items():
        benchmark_rows.append({
            "name": f"Optuna {name} direct binary",
            "risk_ap": report["ap_all"],
            "risk_ap_seen": report["ap_seen"],
            "risk_ap_unseen": report["ap_unseen"],
            "macro_f1_fault_only": None,
            "macro_f1_all": None,
        })
    benchmark_rows.append({
        "name": "Final risk blend + XGBoost fault7",
        "risk_ap": risk_ap["ALL"],
        "risk_ap_seen": risk_ap["SEEN_ASSETS"],
        "risk_ap_unseen": risk_ap["UNSEEN_ASSETS"],
        "macro_f1_fault_only": final_validation["ALL"]["macro_f1_fault_only"],
        "macro_f1_all": final_validation["ALL"]["macro_f1_all"],
    })

    importance = _importance(cat_model, xgb_model, columns, args.risk_blend_weight)
    report = {
        "model_name": bundle["model_name"],
        "feature_groups": groups,
        "feature_count": len(columns),
        "validation": {
            "split": "same 2026-07-20 forward split, 7-day purge, 48 held-out assets; validation rows key-checked",
            "baseline_source": str(baseline_path),
            "baseline": {
                "risk_average_precision": baseline_ap,
                "macro_f1_fault_only": baseline_fault,
                "macro_f1_all": baseline_all,
                "unseen_average_precision": baseline["subgroups"]["UNSEEN_ASSETS"]["risk_average_precision"],
            },
            "risk_sources": {
                "optuna_catboost_binary": studies["CatBoost"],
                "optuna_xgboost_binary": studies["XGBoost"],
                "blend": {"formula": f"{1.0-args.risk_blend_weight:.6g} * CatBoost_probability + {args.risk_blend_weight:.6g} * XGBoost_probability",
                          "xgboost_weight": float(args.risk_blend_weight),
                          "ALL_AP": risk_ap["ALL"], "SEEN_AP": risk_ap["SEEN_ASSETS"],
                          "UNSEEN_AP": risk_ap["UNSEEN_ASSETS"]},
            },
            "selected_threshold": selected_threshold,
            "threshold_selection": "maximize fault-only Macro-F1 subject to all-row Macro-F1 >= current baseline",
            "subgroups": final_validation,
            "threshold_grid": threshold_rows,
            "per_class_f1_fault_rows": per_class,
            "confusion_matrix": {"labels": list(CLASSES), "matrix": confusion},
            "family_risk_schemes": schemes,
            "comparison_table": benchmark_rows,
            "acceptance": {
                "ap_all_improved": bool(risk_ap["ALL"] > baseline_ap),
                "ap_unseen_not_worse": bool(risk_ap["UNSEEN_ASSETS"] >= baseline["subgroups"]["UNSEEN_ASSETS"]["risk_average_precision"]),
                "fault_macro_f1_improved": bool(final_validation["ALL"]["macro_f1_fault_only"] > baseline_fault),
                "all_macro_f1_not_worse": bool(final_validation["ALL"]["macro_f1_all"] >= baseline_all),
            },
        },
        "training": {
            "train_rows": int(len(X_train)),
            "failure_rows": int(fail_mask.sum()),
            "training_cutoff": bundle["training_cutoff"],
            "risk_params": bundle["model_params"],
            "fit_seconds": round(time.perf_counter() - started, 2),
        },
        "top20_weighted_feature_importance": importance,
    }
    metrics_path = out / "metrics.json"
    metrics_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("Validation candidate metrics:")
    print(json.dumps({
        "threshold": selected_threshold,
        "subgroups": final_validation,
        "per_class_f1_fault_rows": per_class,
        "acceptance": report["validation"]["acceptance"],
        "top20": importance,
    }, indent=2, ensure_ascii=False), flush=True)

    if not args.skip_shap:
        print("Generating candidate predictions and local TreeSHAP risk contributions...", flush=True)
        from predict import generate_predictions
        from compute_test_shap import compute as compute_test_shap
        candidate_predictions = out / "predictions.csv"
        generate_predictions(root / "test.csv", candidate_predictions, model_path,
                             root / "assets.csv", root / "train.csv")
        shap_path = out / "explainability" / "test_shap_top5.csv"
        shap_metrics = compute_test_shap(
            root, model_path, candidate_predictions, shap_path, metrics_path, batch_size=384)
        report["test_shap"] = shap_metrics
        metrics_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                                encoding="utf-8")

    print(f"Finalizer complete in {time.perf_counter()-started:.1f}s", flush=True)


if __name__ == "__main__":
    main()
