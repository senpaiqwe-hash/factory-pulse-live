"""Optuna tuning for direct binary risk on the saved purged split."""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import joblib
import numpy as np
import optuna
from sklearn.metrics import average_precision_score
from sklearn.utils.class_weight import compute_sample_weight


def suggest_params(trial: optuna.Trial, family: str) -> dict:
    if family == "XGBoost":
        return {
            "n_estimators": trial.suggest_int("n_estimators", 180, 600, step=20),
            "max_depth": trial.suggest_int("max_depth", 3, 7),
            "learning_rate": trial.suggest_float("learning_rate", .02, .10, log=True),
            "subsample": trial.suggest_float("subsample", .65, .95),
            "colsample_bytree": trial.suggest_float("colsample_bytree", .45, .95),
            "min_child_weight": trial.suggest_float("min_child_weight", 1., 16., log=True),
            "reg_alpha": trial.suggest_float("reg_alpha", 0., 4.),
            "reg_lambda": trial.suggest_float("reg_lambda", 1., 20., log=True),
        }
    if family == "CatBoost":
        return {
            "iterations": trial.suggest_int("iterations", 180, 520, step=20),
            "depth": trial.suggest_int("depth", 4, 8),
            "learning_rate": trial.suggest_float("learning_rate", .02, .10, log=True),
            "rsm": trial.suggest_float("rsm", .5, .95),
            "l2_leaf_reg": trial.suggest_float("l2_leaf_reg", 1., 20., log=True),
            "random_strength": trial.suggest_float("random_strength", .1, 3., log=True),
        }
    if family == "HistGradientBoosting":
        return {
            "max_iter": trial.suggest_int("max_iter", 100, 320, step=10),
            "max_leaf_nodes": trial.suggest_int("max_leaf_nodes", 15, 63, step=4),
            "learning_rate": trial.suggest_float("learning_rate", .025, .10, log=True),
            "max_features": trial.suggest_float("max_features", .35, .95),
            "min_samples_leaf": trial.suggest_int("min_samples_leaf", 15, 70, step=5),
            "l2_regularization": trial.suggest_float("l2_regularization", .1, 20., log=True),
        }
    raise ValueError(f"No tuning space for {family}")


def make_model(family: str, params: dict, seed: int = 42):
    if family == "XGBoost":
        from xgboost import XGBClassifier
        return XGBClassifier(objective="binary:logistic", eval_metric="logloss",
            tree_method="hist", device="cpu", n_jobs=4, random_state=seed,
            verbosity=0, **params)
    if family == "CatBoost":
        from catboost import CatBoostClassifier
        return CatBoostClassifier(loss_function="Logloss", random_seed=seed,
            verbose=False, thread_count=4, allow_writing_files=False, **params)
    from sklearn.ensemble import HistGradientBoostingClassifier
    return HistGradientBoostingClassifier(early_stopping=False, random_state=seed, **params)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepared", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--families", nargs="+", default=["XGBoost", "HistGradientBoosting"])
    parser.add_argument("--trials", type=int, default=20)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--unseen-floor", type=float, default=.911966)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    data = joblib.load(args.prepared)
    X_train, X_val = data["X_train"], data["X_val"]
    y_train = data["y_train_risk"]
    y_val = (np.asarray(data["y_val_fault"]) != "healthy").astype(int)
    asset_ids = data["val_asset_ids"].astype(str).to_numpy()
    heldout = set(data["heldout_assets"])
    unseen = np.isin(asset_ids, list(heldout))
    weights = compute_sample_weight(class_weight="balanced", y=y_train)
    reports = {}

    for family_index, family in enumerate(args.families):
        print(f"\n=== Optuna {family}: {args.trials} trials ===", flush=True)
        sampler = optuna.samplers.TPESampler(seed=args.seed + family_index, n_startup_trials=6)
        study = optuna.create_study(direction="maximize", sampler=sampler,
                                    study_name=f"risk_{family.lower()}_seed{args.seed}")
        started = time.perf_counter()

        def objective(trial: optuna.Trial) -> float:
            params = suggest_params(trial, family)
            model = make_model(family, params, args.seed)
            fit_started = time.perf_counter()
            model.fit(X_train, y_train, sample_weight=weights)
            classes = [int(x) for x in model.classes_]
            risk = model.predict_proba(X_val)[:, classes.index(1)]
            ap_all = float(average_precision_score(y_val, risk))
            ap_unseen = float(average_precision_score(y_val[unseen], risk[unseen]))
            penalty = max(0., args.unseen_floor - ap_unseen) * 0.5
            trial.set_user_attr("ap_all", ap_all)
            trial.set_user_attr("ap_unseen", ap_unseen)
            trial.set_user_attr("fit_seconds", round(time.perf_counter()-fit_started, 2))
            value = ap_all - penalty
            print(f"{family} trial {trial.number+1}/{args.trials}: AP={ap_all:.6f}, "
                  f"UNSEEN_AP={ap_unseen:.6f}, objective={value:.6f}", flush=True)
            return value

        study.optimize(objective, n_trials=args.trials, n_jobs=1, show_progress_bar=False)
        best_params = study.best_params
        best = make_model(family, best_params, args.seed)
        best.fit(X_train, y_train, sample_weight=weights)
        classes = [int(x) for x in best.classes_]
        risk = best.predict_proba(X_val)[:, classes.index(1)]
        record = {"family": family, "trials": args.trials, "seed": args.seed,
            "unseen_ap_floor": args.unseen_floor, "best_params": best_params,
            "objective": float(study.best_value),
            "ap_all": float(average_precision_score(y_val, risk)),
            "ap_seen": float(average_precision_score(y_val[~unseen], risk[~unseen])),
            "ap_unseen": float(average_precision_score(y_val[unseen], risk[unseen])),
            "fit_seconds": round(time.perf_counter()-started, 2),
            "trials_detail": [{"number": t.number, "value": t.value,
                "params": t.params, **t.user_attrs} for t in study.trials]}
        reports[family] = record
        joblib.dump(best, args.out / f"{family.lower()}_best.joblib", compress=1)
        (args.out / f"{family.lower()}_study.json").write_text(
            json.dumps(record, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
        print(json.dumps({k:v for k,v in record.items() if k!="trials_detail"},
                         indent=2, ensure_ascii=False), flush=True)

    (args.out / "study_summary.json").write_text(json.dumps(reports, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()
