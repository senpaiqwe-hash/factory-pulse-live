"""Same-split, purged benchmark of binary, multiclass and OvR risk models."""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import (accuracy_score, average_precision_score,
                             confusion_matrix, f1_score)
from sklearn.utils.class_weight import compute_sample_weight

from src.advanced_features import add_causal_features, apply_feature_state, fit_feature_state
from src.features import make_features, model_matrix
from src.schema import CLASSES, FAULTS, load_table
from train import choose_heldout_assets, _replace_cold_history_features


def model_factory(family: str, task: str, seed: int = 42):
    if family == "LightGBM":
        from lightgbm import LGBMClassifier
        objective = "binary" if task == "binary" else "multiclass"
        return LGBMClassifier(objective=objective, n_estimators=350, learning_rate=.04,
            num_leaves=15, max_depth=6, colsample_bytree=.72, subsample=.82,
            subsample_freq=1, reg_alpha=.2, reg_lambda=4., min_child_samples=25,
            random_state=seed, n_jobs=4, verbosity=-1, deterministic=True,
            force_col_wise=True)
    if family == "XGBoost":
        from xgboost import XGBClassifier
        objective = "binary:logistic" if task == "binary" else "multi:softprob"
        kwargs = {"objective": objective, "n_estimators": 350, "learning_rate": .04,
            "max_depth": 5, "subsample": .82, "colsample_bytree": .72,
            "min_child_weight": 5., "reg_alpha": .2, "reg_lambda": 4.,
            "tree_method": "hist", "device": "cpu", "n_jobs": 4,
            "random_state": seed, "verbosity": 0}
        if task == "binary": kwargs["eval_metric"] = "logloss"
        else: kwargs["eval_metric"] = "mlogloss"
        return XGBClassifier(**kwargs)
    if family == "CatBoost":
        from catboost import CatBoostClassifier
        loss = "Logloss" if task == "binary" else "MultiClass"
        return CatBoostClassifier(loss_function=loss, iterations=350, learning_rate=.04,
            depth=6, rsm=.72, l2_leaf_reg=5., random_seed=seed,
            verbose=False, thread_count=4, allow_writing_files=False)
    if family == "HistGradientBoosting":
        from sklearn.ensemble import HistGradientBoostingClassifier
        return HistGradientBoostingClassifier(learning_rate=.05, max_iter=200,
            max_leaf_nodes=31, max_features=.72, min_samples_leaf=30,
            l2_regularization=3., early_stopping=False, random_state=seed)
    raise ValueError(f"Unknown model family: {family}")


def fit_model(family: str, task: str, X: pd.DataFrame, y: np.ndarray, seed: int = 42):
    model = model_factory(family, task, seed)
    weights = compute_sample_weight(class_weight="balanced", y=y)
    started = time.perf_counter()
    model.fit(X, y, sample_weight=weights)
    print(f"fit {family}/{task}: {len(y):,} rows in {time.perf_counter()-started:.1f}s", flush=True)
    return model


def class_probability(model, X: pd.DataFrame, class_code: int) -> np.ndarray:
    classes = [int(c) for c in model.classes_]
    return model.predict_proba(X)[:, classes.index(int(class_code))]


def aligned_probability(model, X: pd.DataFrame, count: int) -> np.ndarray:
    raw = model.predict_proba(X)
    classes = [int(c) for c in model.classes_]
    out = np.zeros((len(X), count), dtype=float)
    for j, c in enumerate(classes):
        out[:, c] = raw[:, j]
    return out


def evaluate(y_fault: np.ndarray, risk: np.ndarray, fault_pred: np.ndarray,
             asset_ids: pd.Series, heldout: set[str]) -> dict:
    labels = list(CLASSES)
    fault_labels = list(FAULTS)
    candidates = np.arange(.01, .991, .01)
    best = None
    for threshold in candidates:
        predicted = np.where(risk >= threshold, fault_pred, "healthy")
        all_f1 = f1_score(y_fault, predicted, labels=labels, average="macro", zero_division=0)
        if best is None or all_f1 > best[0]:
            failure_rows = y_fault != "healthy"
            fault_f1 = f1_score(y_fault[failure_rows], predicted[failure_rows],
                                labels=fault_labels, average="macro", zero_division=0)
            best = (float(all_f1), float(threshold), float(fault_f1), predicted)
    _, threshold, _, predicted = best
    failure_rows = y_fault != "healthy"
    groups = {
        "ALL": np.ones(len(y_fault), dtype=bool),
        "SEEN_ASSETS": ~asset_ids.astype(str).isin(heldout).to_numpy(),
        "UNSEEN_ASSETS": asset_ids.astype(str).isin(heldout).to_numpy(),
    }
    metrics = {}
    for name, mask in groups.items():
        yy, rr, pp = y_fault[mask], risk[mask], predicted[mask]
        fail = yy != "healthy"
        metrics[name] = {
            "rows": int(mask.sum()),
            "risk_average_precision": float(average_precision_score(fail.astype(int), rr)),
            "fault_macro_f1_failures_only": float(f1_score(yy[fail], pp[fail], labels=fault_labels, average="macro", zero_division=0)) if fail.any() else 0.,
            "fault_macro_f1_all_rows": float(f1_score(yy, pp, labels=labels, average="macro", zero_division=0)),
            "fault_accuracy_all_rows": float(accuracy_score(yy, pp)),
            "healthy_false_positives": int(((yy == "healthy") & (pp != "healthy")).sum()),
            "nonhealthy_rows": int(fail.sum()),
        }
    all_pred = np.where(risk >= threshold, fault_pred, "healthy")
    per_class = {name: float(value) for name, value in zip(
        fault_labels, f1_score(y_fault[failure_rows], all_pred[failure_rows],
                               labels=fault_labels, average=None, zero_division=0))}
    return {"threshold": threshold, "subgroups": metrics, "per_class_f1_fault_rows": per_class,
            "confusion_matrix": {"labels": [*fault_labels, "healthy"],
                                 "matrix": confusion_matrix(y_fault, all_pred,
                                     labels=[*fault_labels, "healthy"]).tolist()}}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--out", type=Path, default=Path("models/feature_trials/families_AEF"))
    parser.add_argument("--families", nargs="+", default=["LightGBM", "XGBoost", "CatBoost", "HistGradientBoosting"])
    args = parser.parse_args()
    root, out = args.root.resolve(), args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    raw = load_table(root / "train.csv", root / "assets.csv", require_labels=True)
    cutoff = raw.date.max().normalize() - pd.Timedelta(days=49)
    train_end = cutoff - pd.Timedelta(days=7)
    heldout = choose_heldout_assets(raw, .2, 42)
    val_mask = raw.date >= cutoff
    fit_mask = (raw.date < train_end) & ~raw.asset_id.isin(heldout)

    groups = "AEF"
    engineered = add_causal_features(make_features(raw), groups)
    val_engineered = engineered.loc[val_mask].copy()
    cold_raw = raw.loc[val_mask & raw.asset_id.isin(heldout)]
    if len(cold_raw):
        cold = add_causal_features(make_features(cold_raw), groups)
        val_engineered = _replace_cold_history_features(val_engineered, cold)
    state = fit_feature_state(engineered.loc[fit_mask].copy(), groups)
    train_features = apply_feature_state(engineered.loc[fit_mask].copy(), groups, state)
    val_features = apply_feature_state(val_engineered, groups, state)
    X_train = model_matrix(train_features)
    columns = list(X_train.columns)
    X_val = model_matrix(val_features, columns)
    labels = list(CLASSES)
    label_to_code = {name: i for i, name in enumerate(labels)}
    y_train_fault = train_features.fault_7d.astype(str).to_numpy()
    y_val_fault = val_features.fault_7d.astype(str).to_numpy()
    y_train_code = np.asarray([label_to_code[x] for x in y_train_fault], dtype=np.int64)
    y_val_code = np.asarray([label_to_code[x] for x in y_val_fault], dtype=np.int64)
    y_train_risk = (y_train_fault != "healthy").astype(np.int64)
    fault_codes = {name: i for i, name in enumerate(FAULTS)}
    train_failures = y_train_fault != "healthy"
    y_train_fault_code = np.asarray([fault_codes[x] for x in y_train_fault[train_failures]], dtype=np.int64)

    prepared = {"X_train": X_train, "X_val": X_val, "feature_columns": columns,
        "y_train_fault": y_train_fault, "y_val_fault": y_val_fault,
        "y_train_code": y_train_code, "y_val_code": y_val_code,
        "y_train_risk": y_train_risk, "train_failures": train_failures,
        "y_train_fault_code": y_train_fault_code,
        "val_asset_ids": val_features.asset_id.astype(str).reset_index(drop=True),
        "heldout_assets": sorted(heldout), "feature_groups": groups,
        "feature_state": state, "validation_start": str(cutoff.date()),
        "purge_days": 7}
    joblib.dump(prepared, out / "prepared.joblib", compress=1)
    del prepared

    report = {"validation_start": str(cutoff.date()), "validation_days": 50,
        "purge_days": 7, "train_rows": int(fit_mask.sum()),
        "validation_rows": int(val_mask.sum()), "heldout_assets": len(heldout),
        "features": len(columns), "feature_groups": list(groups), "risk_schemes": {}}
    pred = pd.DataFrame({"asset_id": val_features.asset_id.astype(str).to_numpy(),
        "date": val_features.date.to_numpy(), "actual_fault": y_val_fault,
        "asset_group": np.where(val_features.asset_id.astype(str).isin(heldout), "UNSEEN_ASSETS", "SEEN_ASSETS")})
    model_objects = {}
    healthy_code = label_to_code["healthy"]

    for family in args.families:
        print(f"\n=== {family} ===", flush=True)
        binary_model = fit_model(family, "binary", X_train, y_train_risk)
        multi_model = fit_model(family, "multiclass", X_train, y_train_code)
        fault_model = fit_model(family, "multiclass", X_train.loc[train_failures], y_train_fault_code)
        p_binary = class_probability(binary_model, X_val, 1)
        p_multi = aligned_probability(multi_model, X_val, len(CLASSES))
        risk_multi = np.clip(1. - p_multi[:, healthy_code], 0., 1.)
        p_fault = aligned_probability(fault_model, X_val, len(FAULTS))
        fault_multi_pred = np.asarray(FAULTS, dtype=object)[np.argmax(p_multi[:, :len(FAULTS)], axis=1)]
        fault7_pred = np.asarray(FAULTS, dtype=object)[np.argmax(p_fault, axis=1)]

        report["risk_schemes"][f"{family}/binary"] = evaluate(y_val_fault, p_binary, fault7_pred,
            val_features.asset_id, heldout)
        report["risk_schemes"][f"{family}/1-P_healthy"] = evaluate(y_val_fault, risk_multi, fault_multi_pred,
            val_features.asset_id, heldout)
        pred[f"{family}_binary"] = p_binary
        pred[f"{family}_multi"] = risk_multi
        pred[f"{family}_fault7"] = fault7_pred
        pred[f"{family}_multi_fault"] = fault_multi_pred

        ovr_models, ovr_probs = [], []
        for fault_name, code in fault_codes.items():
            target = (y_train_fault == fault_name).astype(np.int64)
            model = fit_model(family, "binary", X_train, target)
            ovr_models.append(model)
            ovr_probs.append(class_probability(model, X_val, 1))
        ovr_probs = np.column_stack(ovr_probs)
        risk_product = 1. - np.prod(1. - np.clip(ovr_probs, 0., 1.), axis=1)
        risk_max = ovr_probs.max(axis=1)
        fault_ovr_pred = np.asarray(FAULTS, dtype=object)[np.argmax(ovr_probs, axis=1)]
        report["risk_schemes"][f"{family}/OvR_union"] = evaluate(y_val_fault, risk_product,
            fault_ovr_pred, val_features.asset_id, heldout)
        report["risk_schemes"][f"{family}/OvR_max"] = evaluate(y_val_fault, risk_max,
            fault_ovr_pred, val_features.asset_id, heldout)
        pred[f"{family}_ovr_union"] = risk_product
        pred[f"{family}_ovr_max"] = risk_max
        pred[f"{family}_ovr_fault"] = fault_ovr_pred
        model_objects[family] = {"binary": binary_model, "multiclass": multi_model,
                                 "fault7": fault_model, "ovr": ovr_models}
        joblib.dump(model_objects[family], out / f"{family.lower()}_models.joblib", compress=1)
        (out / "metrics.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        pred.to_csv(out / "validation_predictions.csv", index=False)

    (out / "metrics.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    pred.to_csv(out / "validation_predictions.csv", index=False)
    print(json.dumps(report, indent=2, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
