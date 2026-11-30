from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import (accuracy_score, average_precision_score, confusion_matrix,
                             f1_score)

from src.advanced_features import (add_causal_features, apply_feature_state,
                                   fit_feature_state, normalize_groups)
from src.baseline import baseline_predict
from src.features import make_features, model_matrix
from src.schema import CLASSES, FAULTS, load_table


def choose_heldout_assets(data: pd.DataFrame, fraction: float, seed: int) -> set[str]:
    rng = np.random.default_rng(seed)
    heldout: set[str] = set()
    assets = data[["asset_id", "asset_type"]].drop_duplicates()
    for _, group in assets.groupby("asset_type", sort=True):
        ids = np.asarray(sorted(group.asset_id.astype(str).unique()))
        n = int(round(len(ids) * fraction))
        if fraction > 0 and len(ids) > 1:
            n = min(max(n, 1), len(ids) - 1)
        heldout.update(rng.choice(ids, size=n, replace=False).tolist())
    return heldout


def score_faults(y_fault: pd.Series, risk_prob: np.ndarray, fault_pred: np.ndarray, threshold: float) -> dict:
    y_risk = (y_fault.to_numpy() != "healthy").astype(int)
    predicted = np.where(risk_prob >= threshold, fault_pred, "healthy")
    failures = y_risk == 1
    return {
        "risk_average_precision": float(average_precision_score(y_risk, risk_prob)),
        "fault_macro_f1_all_rows": float(f1_score(y_fault, predicted, labels=list(CLASSES), average="macro", zero_division=0)),
        "fault_accuracy_all_rows": float(accuracy_score(y_fault, predicted)),
        "fault_macro_f1_failures_only": float(f1_score(y_fault[failures], predicted[failures], labels=list(FAULTS), average="macro", zero_division=0)) if failures.any() else 0.0,
        "fault_accuracy_failures_only": float(accuracy_score(y_fault[failures], predicted[failures])) if failures.any() else 0.0,
        "nonhealthy_validation_rows": int(failures.sum()),
    }


def _segment_metrics(y_fault: pd.Series, risk_prob: np.ndarray, fault_pred: np.ndarray,
                     asset_ids: pd.Series, heldout: set[str], threshold: float) -> dict:
    unseen = asset_ids.astype(str).isin(heldout).to_numpy()
    masks = {"ALL": np.ones(len(y_fault), dtype=bool), "SEEN_ASSETS": ~unseen,
             "UNSEEN_ASSETS": unseen}
    result = {}
    for name, mask in masks.items():
        result[name] = {"rows": int(mask.sum()),
                        **score_faults(y_fault.iloc[mask], risk_prob[mask], fault_pred[mask], threshold)}
    return result


def _feature_gain_importance(model, feature_names: list[str]) -> list[dict]:
    """Sum HistGradientBoosting node gains by input feature."""
    gains = np.zeros(len(feature_names), dtype=float)
    for stage in getattr(model, "_predictors", []):
        for tree in stage:
            nodes = tree.nodes
            if "gain" not in (nodes.dtype.names or ()):
                continue
            for node in nodes:
                idx = int(node["feature_idx"])
                gain = float(node["gain"])
                if 0 <= idx < len(gains) and np.isfinite(gain) and gain > 0:
                    gains[idx] += gain
    order = np.argsort(gains)[::-1]
    total = gains.sum()
    return [{"feature": feature_names[i], "gain": float(gains[i]),
             "gain_share": float(gains[i] / total) if total > 0 else 0.0}
            for i in order[:20] if gains[i] > 0]


def _replace_cold_history_features(val_engineered: pd.DataFrame, cold_engineered: pd.DataFrame) -> pd.DataFrame:
    key = ["asset_id", "date"]
    replace_cols = [c for c in cold_engineered.columns if c in val_engineered.columns and c not in key]
    cold_index = cold_engineered.set_index(key)
    val_index = val_engineered.set_index(key)
    val_index.loc[cold_index.index, replace_cols] = cold_index[replace_cols]
    return val_index.reset_index()


def _model_matrix_for_groups(features: pd.DataFrame, groups: tuple[str, ...],
                             columns: list[str] | None = None) -> pd.DataFrame:
    matrix = model_matrix(features)
    allowed = tuple(f"adv_{group}_" for group in groups)
    keep = [not name.startswith("adv_") or name.startswith(allowed) for name in matrix.columns]
    matrix = matrix.loc[:, keep]
    if columns is not None:
        matrix = matrix.reindex(columns=columns, fill_value=0)
    return matrix.astype(float)


def run(data_path: Path, assets_path: Path | None, output_dir: Path, validation_days: int = 50,
        purge_days: int = 7, heldout_fraction: float = 0.2, seed: int = 42,
        feature_groups: str | None = None, risk_feature_groups: str | None = None,
        fault_feature_groups: str | None = None, risk_blend_groups: str | None = None,
        risk_blend_weight: float = 0.0, threshold_floor: float | None = None) -> dict:
    started = time.perf_counter()
    common_groups = normalize_groups(feature_groups)
    risk_groups = normalize_groups(risk_feature_groups) if risk_feature_groups is not None else common_groups
    fault_groups = normalize_groups(fault_feature_groups) if fault_feature_groups is not None else common_groups
    blend_groups = normalize_groups(risk_blend_groups) if risk_blend_groups is not None else ()
    if not 0.0 <= risk_blend_weight <= 1.0:
        raise ValueError("risk_blend_weight must be in [0, 1]")
    if risk_blend_weight and not blend_groups:
        raise ValueError("risk_blend_groups must be set when risk_blend_weight is nonzero")
    groups = tuple(group for group in "ABCDEF" if group in set(risk_groups + fault_groups + blend_groups))
    raw = load_table(data_path, assets_path, require_labels=True)
    if raw.empty:
        raise ValueError("Training data is empty")
    cutoff = raw.date.max().normalize() - pd.Timedelta(days=validation_days - 1)
    train_end = cutoff - pd.Timedelta(days=purge_days)
    heldout = choose_heldout_assets(raw, heldout_fraction, seed)
    validation_mask = raw.date >= cutoff
    fit_mask = (raw.date < train_end) & ~raw.asset_id.isin(heldout)
    if not fit_mask.any() or not validation_mask.any():
        raise ValueError("Time split produced an empty train or validation partition")

    # Compute chronological features once. Held-out validation devices are then
    # recomputed from the validation period only to represent true cold starts.
    engineered = add_causal_features(make_features(raw), groups)
    val_engineered = engineered.loc[validation_mask].copy()
    if heldout:
        cold_raw = raw.loc[validation_mask & raw.asset_id.isin(heldout)]
        cold_engineered = add_causal_features(make_features(cold_raw), groups)
        val_engineered = _replace_cold_history_features(val_engineered, cold_engineered)

    pre_state_train = engineered.loc[fit_mask].copy()
    risk_state = fit_feature_state(pre_state_train, risk_groups)
    fault_state = fit_feature_state(pre_state_train, fault_groups)
    blend_state = fit_feature_state(pre_state_train, blend_groups) if risk_blend_weight else None
    train_risk_features = apply_feature_state(pre_state_train, risk_groups, risk_state)
    val_risk_features = apply_feature_state(val_engineered, risk_groups, risk_state)
    train_fault_features = apply_feature_state(pre_state_train, fault_groups, fault_state)
    val_fault_features = apply_feature_state(val_engineered, fault_groups, fault_state)
    X_train_risk = _model_matrix_for_groups(train_risk_features, risk_groups)
    risk_feature_columns = list(X_train_risk.columns)
    X_val_risk = _model_matrix_for_groups(val_risk_features, risk_groups, risk_feature_columns)
    X_train_fault = _model_matrix_for_groups(train_fault_features, fault_groups)
    fault_feature_columns = list(X_train_fault.columns)
    X_val_fault = _model_matrix_for_groups(val_fault_features, fault_groups, fault_feature_columns)
    y_fault_train = train_risk_features.fault_7d.astype(str)
    y_risk_train = (y_fault_train != "healthy").astype(int)
    y_fault_val = val_risk_features.fault_7d.astype(str)
    y_risk_val = (y_fault_val != "healthy").astype(int)
    if y_risk_train.nunique() < 2 or y_fault_train.nunique() < 2:
        raise ValueError("Training split does not contain enough target classes")

    params = {"learning_rate": 0.06, "max_iter": 250, "max_leaf_nodes": 31,
              "min_samples_leaf": 30, "l2_regularization": 1.0,
              "early_stopping": False, "random_state": seed, "class_weight": "balanced"}
    risk_model = HistGradientBoostingClassifier(**params)
    fault_model = HistGradientBoostingClassifier(**params)
    risk_model.fit(X_train_risk, y_risk_train)
    failures = y_fault_train != "healthy"
    fault_model.fit(X_train_fault.loc[failures], y_fault_train.loc[failures])

    risk_idx = list(risk_model.classes_).index(1)
    risk_prob = risk_model.predict_proba(X_val_risk)[:, risk_idx]
    risk_blend_model = None
    blend_feature_columns: list[str] = []
    if risk_blend_weight:
        train_blend_features = apply_feature_state(pre_state_train, blend_groups, blend_state)
        val_blend_features = apply_feature_state(val_engineered, blend_groups, blend_state)
        X_train_blend = _model_matrix_for_groups(train_blend_features, blend_groups)
        blend_feature_columns = list(X_train_blend.columns)
        X_val_blend = _model_matrix_for_groups(val_blend_features, blend_groups, blend_feature_columns)
        risk_blend_model = HistGradientBoostingClassifier(**params)
        risk_blend_model.fit(X_train_blend, y_risk_train)
        blend_idx = list(risk_blend_model.classes_).index(1)
        blend_prob = risk_blend_model.predict_proba(X_val_blend)[:, blend_idx]
        risk_prob = ((1.0 - risk_blend_weight) * risk_prob + risk_blend_weight * blend_prob)
    fault_prob = fault_model.predict_proba(X_val_fault)
    fault_codes = np.asarray(fault_model.classes_, dtype=object)
    fault_pred = fault_codes[np.argmax(fault_prob, axis=1)]

    # Tune the healthy/fault threshold using validation only; AP uses raw scores.
    candidates = np.arange(0.01, 1.0, 0.01)
    best_threshold, best_f1 = 0.5, -1.0
    best_secondary = -1.0
    for threshold in candidates:
        score = score_faults(y_fault_val, risk_prob, fault_pred, float(threshold))
        if threshold_floor is not None:
            if score["fault_macro_f1_all_rows"] < threshold_floor:
                continue
            if (score["fault_macro_f1_failures_only"] > best_secondary or
                    (score["fault_macro_f1_failures_only"] == best_secondary and score["fault_macro_f1_all_rows"] > best_f1)):
                best_threshold = float(threshold)
                best_f1 = score["fault_macro_f1_all_rows"]
                best_secondary = score["fault_macro_f1_failures_only"]
        elif score["fault_macro_f1_all_rows"] > best_f1:
            best_threshold, best_f1 = float(threshold), score["fault_macro_f1_all_rows"]
    if best_f1 < 0:
        raise ValueError("No healthy/fault threshold satisfies threshold_floor")
    model_metrics = score_faults(y_fault_val, risk_prob, fault_pred, best_threshold)
    groups_metrics = _segment_metrics(y_fault_val, risk_prob, fault_pred,
                                     val_engineered.asset_id, heldout, best_threshold)
    predicted_label = np.where(risk_prob >= best_threshold, fault_pred, "healthy")
    per_class_f1 = {name: float(value) for name, value in zip(
        CLASSES, f1_score(y_fault_val, predicted_label, labels=list(CLASSES),
                          average=None, zero_division=0))}
    fault_cm = confusion_matrix(y_fault_val, predicted_label, labels=[*FAULTS, "healthy"])
    confusion = {"labels": [*FAULTS, "healthy"], "matrix": fault_cm.tolist()}
    failure_rows = y_fault_val.ne("healthy")
    per_class_failure_f1 = {name: float(value) for name, value in zip(
        FAULTS, f1_score(y_fault_val[failure_rows], predicted_label[failure_rows],
                         labels=list(FAULTS), average=None, zero_division=0))}
    failure_cm = confusion_matrix(y_fault_val[failure_rows], predicted_label[failure_rows],
                                  labels=[*FAULTS, "healthy"])
    failure_confusion = {"labels": [*FAULTS, "healthy"], "matrix": failure_cm.tolist()}

    baseline_risk, baseline_fault = baseline_predict(raw.loc[validation_mask])
    baseline_thresholds = np.arange(0.01, 1.0, 0.01)
    base_threshold = max(baseline_thresholds, key=lambda t: score_faults(y_fault_val, baseline_risk, baseline_fault, float(t))["fault_macro_f1_all_rows"])
    baseline_metrics = score_faults(y_fault_val, baseline_risk, baseline_fault, float(base_threshold))

    output_dir.mkdir(parents=True, exist_ok=True)
    validation_output = pd.DataFrame({
        "asset_id": val_engineered.asset_id.astype(str).to_numpy(),
        "date": val_engineered.date.to_numpy(),
        "asset_group": np.where(val_engineered.asset_id.astype(str).isin(heldout), "UNSEEN_ASSETS", "SEEN_ASSETS"),
        "actual_fault": y_fault_val.to_numpy(), "risk_7d": risk_prob,
        "fault_class_raw": fault_pred, "predicted_fault": predicted_label,
    })
    validation_output.to_csv(output_dir / "validation_predictions.csv", index=False)
    report = {
        "validation_start": str(cutoff.date()), "validation_days": int(validation_days),
        "purge_days": int(purge_days), "train_rows": int(fit_mask.sum()),
        "validation_rows": int(validation_mask.sum()), "heldout_assets": len(heldout),
        "features": len(risk_feature_columns),
        "task_feature_counts": {"risk": len(risk_feature_columns), "fault": len(fault_feature_columns),
                                 "risk_blend": len(blend_feature_columns)},
        "feature_groups": {"risk": list(risk_groups), "fault": list(fault_groups),
                           "risk_blend": list(blend_groups) if risk_blend_weight else []},
        "split": "forward time split; labels within purge horizon excluded; 20% of assets held out by type; cold-start history for held-out validation assets; asset_id excluded",
        "model": {**model_metrics, "fault_threshold": best_threshold},
        "subgroups": groups_metrics, "per_class_f1": per_class_f1,
        "per_class_f1_fault_rows": per_class_failure_f1,
        "confusion_matrix": confusion,
        "fault_rows_confusion_matrix": failure_confusion,
        "feature_importance_risk_gain": _feature_gain_importance(risk_model, risk_feature_columns),
        "feature_importance_fault_gain": _feature_gain_importance(fault_model, fault_feature_columns),
        "baseline": {**baseline_metrics, "fault_threshold": float(base_threshold)},
        "model_params": params, "classes": list(CLASSES),
        "threshold_selection": ("maximize fault-only Macro-F1 subject to all-class Macro-F1 >= "
                                 f"{threshold_floor:.6f}" if threshold_floor is not None else
                                 "maximize all-class Macro-F1 on validation"),
        "fit_seconds": round(time.perf_counter() - started, 2),
    }
    bundle = {"risk_model": risk_model, "fault_model": fault_model,
              "fault_threshold": best_threshold,
              "risk_feature_columns": risk_feature_columns,
              "fault_feature_columns": fault_feature_columns,
              "risk_feature_groups": list(risk_groups), "fault_feature_groups": list(fault_groups),
              "risk_feature_state": risk_state, "fault_feature_state": fault_state,
              "risk_blend_model": risk_blend_model, "risk_blend_weight": float(risk_blend_weight),
              "risk_blend_feature_columns": blend_feature_columns,
              "risk_blend_feature_groups": list(blend_groups) if risk_blend_weight else [],
              "risk_blend_feature_state": blend_state,
              # Keep fields used by earlier bundles and helper scripts.
              "feature_columns": risk_feature_columns,
              "feature_groups": list(risk_groups) if risk_groups == fault_groups else [],
              "feature_state": risk_state,
              "fault_classes": list(fault_model.classes_), "model_name": "HistGradientBoostingClassifier",
              "model_params": params, "training_cutoff": str(cutoff.date()), "purge_days": purge_days}
    joblib.dump(bundle, output_dir / "maintenance_models.joblib", compress=3)
    (output_dir / "metrics.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return report


def _train_final_ensemble() -> None:
    """Rebuild the frozen production blend using stored parameters, with staged promotion."""
    import json
    import shutil
    import sys
    import time
    from datetime import datetime

    import joblib
    import numpy as np
    import pandas as pd

    from finalize_ensemble import main as finalize_main
    from predict import validate_predictions
    from src.feature_labels import build_feature_catalog
    from src.schema import load_table

    root = Path(__file__).resolve().parent
    models = root / "models"
    build = models / "reproducible_75_25"
    active_model = models / "maintenance_models.joblib"
    active_metrics = models / "metrics.json"
    active_shap = models / "test_shap_top5.csv"
    frozen_metrics = json.loads(active_metrics.read_text(encoding="utf-8"))

    print("Training frozen CatBoost 75% + XGBoost 25% risk blend and XGBoost fault7; no Optuna/search is run.", flush=True)
    started = time.perf_counter()
    previous_argv = sys.argv[:]
    sys.argv = [
        "finalize_ensemble.py", "--root", str(root), "--out", str(build),
        "--risk-blend-weight", "0.25", "--threshold", "0.55",
    ]
    try:
        finalize_main()
    finally:
        sys.argv = previous_argv

    candidate_model = build / "maintenance_models.joblib"
    candidate_metrics = build / "metrics.json"
    candidate_predictions = build / "predictions.csv"
    candidate_shap = build / "explainability" / "test_shap_top5.csv"
    for required in (candidate_model, candidate_metrics, candidate_predictions, candidate_shap):
        if not required.exists():
            raise FileNotFoundError(f"Final model build did not create required artifact: {required}")

    bundle = joblib.load(candidate_model)
    report = json.loads(candidate_metrics.read_text(encoding="utf-8"))
    if abs(float(bundle.get("risk_blend_weight", -1)) - .25) > 1e-12:
        raise RuntimeError("Candidate risk blend weight is not the frozen 75/25 setting")
    if abs(float(bundle.get("fault_threshold", -1)) - .55) > 1e-12:
        raise RuntimeError("Candidate fault threshold is not the frozen 0.55 setting")
    if "CatBoost" not in bundle.get("model_name", "") or "XGBoost" not in bundle.get("model_name", ""):
        raise RuntimeError("Candidate model bundle is not the frozen ensemble family")
    acceptance = report.get("validation", {}).get("acceptance", {})
    if not acceptance or not all(bool(value) for value in acceptance.values()):
        raise RuntimeError(f"Frozen model did not satisfy its validation guards: {acceptance}")

    candidate_groups = report["validation"]["subgroups"]
    frozen_groups = frozen_metrics["validation"]["subgroups"]
    check_keys = ("average_precision", "macro_f1_fault_only", "macro_f1_all")
    for group in ("ALL", "SEEN_ASSETS", "UNSEEN_ASSETS"):
        for key in check_keys:
            old = float(frozen_groups[group][key])
            new = float(candidate_groups[group][key])
            if not np.isclose(old, new, rtol=0, atol=1e-12):
                raise RuntimeError(f"Frozen validation metric drift in {group}/{key}: {old} -> {new}")

    test = load_table(root / "test.csv", root / "assets.csv")
    submission = pd.read_csv(candidate_predictions)
    validate_predictions(submission, test.row_id)
    shap = pd.read_csv(candidate_shap)
    if len(shap) != len(test) * 5 or shap.groupby("row_id").size().ne(5).any():
        raise RuntimeError("Candidate SHAP file must contain exactly five factors for each test row")
    feature_names = set(bundle.get("risk_feature_columns", []))
    feature_names.update(bundle.get("risk_blend_feature_columns", []))
    feature_names.update(bundle.get("fault_feature_columns", []))
    feature_names.update(shap.feature.astype(str).unique())
    catalog = build_feature_catalog(feature_names)
    if set(shap.feature.astype(str).unique()) - set(catalog):
        raise RuntimeError("SHAP label catalog is incomplete")
    if any("_" in label[lang] for label in catalog.values() for lang in ("ru", "kk")):
        raise RuntimeError("A technical feature label still contains a raw underscore")

    report["test_shap"]["path"] = "models/test_shap_top5.csv"
    report["reproducibility"] = {
        "workflow": "python train.py -> fixed finalizer; no parameter search",
        "risk_blend_weight_xgboost": 0.25,
        "fault_threshold": 0.55,
        "seed": 42,
        "feature_catalog_entries": len(catalog),
    }
    metrics_stage = build / "metrics.production.json"
    metrics_stage.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    labels_stage = build / "feature_labels.json"
    labels_stage.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Keep rollback copies, then atomically replace only after all candidate checks pass.
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    sources = [
        (candidate_model, active_model),
        (metrics_stage, active_metrics),
        (candidate_shap, active_shap),
        (labels_stage, root / "static" / "feature_labels.json"),
    ]
    staged = []
    for source, target in sources:
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(target.name + ".pending")
        shutil.copy2(source, temporary)
        staged.append((temporary, target))
    for _, target in staged:
        if target.exists():
            backup = target.with_name(target.name + f".pre-train-{stamp}")
            shutil.copy2(target, backup)
            print(f"Saved rollback copy: {backup}", flush=True)
    for temporary, target in staged:
        temporary.replace(target)

    print(json.dumps({
        "model": bundle["model_name"], "risk_blend_weight_xgboost": .25,
        "fault_threshold": .55, "features_labeled": len(catalog),
        "shap_rows": len(shap), "validation": candidate_groups,
        "acceptance": acceptance,
    }, ensure_ascii=False, indent=2), flush=True)
    print(f"Frozen ensemble training and promotion completed in {time.perf_counter() - started:.2f}s", flush=True)


def _run_hgb_cli() -> None:
        parser = argparse.ArgumentParser(description="Train predictive-maintenance models with purged temporal validation")
        parser.add_argument("--data", type=Path, default=Path("train.csv"))
        parser.add_argument("--assets", type=Path, default=Path("assets.csv"))
        parser.add_argument("--out", type=Path, default=Path("models"))
        parser.add_argument("--validation-days", type=int, default=50)
        parser.add_argument("--purge-days", type=int, default=7)
        parser.add_argument("--heldout-fraction", type=float, default=0.2)
        parser.add_argument("--seed", type=int, default=42)
        parser.add_argument("--feature-groups", type=str, default="",
                            help="Cumulative feature groups, e.g. A, AB, ABC, ABCD, ABCDE")
        parser.add_argument("--risk-feature-groups", type=str, default=None,
                            help="Optional feature groups used by the primary risk model")
        parser.add_argument("--fault-feature-groups", type=str, default=None,
                            help="Optional feature groups used by the fault model")
        parser.add_argument("--risk-blend-groups", type=str, default=None,
                            help="Optional feature groups used by a second risk model for score blending")
        parser.add_argument("--risk-blend-weight", type=float, default=0.0)
        parser.add_argument("--threshold-floor", type=float, default=None,
                            help="Maximize fault-only Macro-F1 while requiring all-class Macro-F1 >= this value")
        args = parser.parse_args()
        run(args.data, args.assets if args.assets.exists() else None, args.out,
            args.validation_days, args.purge_days, args.heldout_fraction, args.seed,
            args.feature_groups, args.risk_feature_groups, args.fault_feature_groups,
            args.risk_blend_groups, args.risk_blend_weight, args.threshold_floor)


def main() -> None:
    import sys
    if "--hgb-baseline" in sys.argv[1:]:
        sys.argv.remove("--hgb-baseline")
        _run_hgb_cli()
    else:
        _train_final_ensemble()


if __name__ == "__main__":
    main()
