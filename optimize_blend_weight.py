from __future__ import annotations

import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

from src.schema import FAULTS


def probability(model, X):
    classes = [int(value) for value in model.classes_]
    return np.asarray(model.predict_proba(X))[:, classes.index(1)]


def evaluate_thresholds(y_code, pred_fault_code, risk, thresholds):
    failed = y_code < 7
    rows = []
    for threshold in thresholds:
        pred_code = np.where(risk >= threshold, pred_fault_code, 7)
        cm = np.bincount(y_code * 8 + pred_code, minlength=64).reshape(8, 8)
        diag = np.diag(cm)
        all_den = cm.sum(axis=0) + cm.sum(axis=1)
        all_f1 = np.divide(2 * diag, all_den, out=np.zeros(8, dtype=float), where=all_den > 0).mean()
        cf = np.bincount(y_code[failed] * 8 + pred_code[failed], minlength=64).reshape(8, 8)[:7, :]
        f_den = cf.sum(axis=0)[:7] + cf.sum(axis=1)
        f1_fault = np.divide(2 * np.diag(cf[:, :7]), f_den,
                             out=np.zeros(7, dtype=float), where=f_den > 0).mean()
        fp = int(((y_code == 7) & (pred_code != 7)).sum())
        rows.append((float(threshold), float(f1_fault), float(all_f1), fp))
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--step", type=float, default=.05)
    parser.add_argument("--out", type=Path, default=Path("models/feature_trials/blend_weight_search.json"))
    args = parser.parse_args()
    root, out = args.root.resolve(), args.out.resolve()
    trial = root / "models" / "feature_trials"
    prepared = joblib.load(trial / "families_AEF" / "prepared.joblib")
    family = pd.read_csv(trial / "families_AEF" / "validation_predictions.csv")
    tuned = trial / "optuna_risk"
    cat = joblib.load(tuned / "catboost_best.joblib")
    xgb = joblib.load(tuned / "xgboost_best.joblib")
    pc = probability(cat, prepared["X_val"])
    px = probability(xgb, prepared["X_val"])
    labels = list(FAULTS) + ["healthy"]
    code = {name: index for index, name in enumerate(labels)}
    y_names = family.actual_fault.astype(str).to_numpy()
    y = np.asarray([code[name] for name in y_names], dtype=np.int64)
    fault_names = family.XGBoost_fault7.astype(str).to_numpy()
    fault_pred = np.asarray([code[name] for name in fault_names], dtype=np.int64)
    group = family.asset_group.astype(str).to_numpy()
    seen = group == "SEEN_ASSETS"
    unseen = group == "UNSEEN_ASSETS"
    fail = y != 7
    metrics = json.loads((root / "models" / "metrics.json").read_text(encoding="utf-8"))
    baseline = metrics["validation"]["baseline"]
    ap_floor = float(baseline["risk_average_precision"])
    unseen_floor = float(baseline["unseen_average_precision"])
    all_floor = float(baseline["macro_f1_all"])
    fault_floor = float(baseline["macro_f1_fault_only"])
    thresholds = np.round(np.arange(.01, .991, .01), 2)
    candidates = []
    weights = np.round(np.arange(0.0, 1.0 + args.step / 2, args.step), 4)
    for weight in weights:
        risk = (1.0 - weight) * pc + weight * px
        ap_all = float(average_precision_score(fail.astype(int), risk))
        ap_seen = float(average_precision_score(fail[seen].astype(int), risk[seen]))
        ap_unseen = float(average_precision_score(fail[unseen].astype(int), risk[unseen]))
        threshold_rows = evaluate_thresholds(y, fault_pred, risk, thresholds)
        feasible = [row for row in threshold_rows if row[2] >= all_floor]
        selected = max(feasible, key=lambda row: (row[1], row[2], -row[0])) if feasible else None
        if selected is None:
            continue
        score = 40.0 * ap_all + 25.0 * selected[1]
        candidates.append({
            "xgboost_weight": float(weight),
            "catboost_weight": float(1.0 - weight),
            "average_precision_all": ap_all,
            "average_precision_seen": ap_seen,
            "average_precision_unseen": ap_unseen,
            "selected_threshold": selected[0],
            "macro_f1_fault_only": selected[1],
            "macro_f1_all": selected[2],
            "healthy_false_positives": selected[3],
            "competition_points_proxy_40ap_25f1": score,
            "passes_all_guards": bool(ap_all > ap_floor and ap_unseen >= unseen_floor
                                      and selected[1] > fault_floor and selected[2] >= all_floor),
            "threshold_grid": [
                {"threshold": row[0], "macro_f1_fault_only": row[1],
                 "macro_f1_all": row[2], "healthy_false_positives": row[3]}
                for row in threshold_rows
            ],
        })
    eligible = [row for row in candidates if row["passes_all_guards"]]
    eligible.sort(key=lambda row: row["competition_points_proxy_40ap_25f1"], reverse=True)
    report = {
        "validation_split": "2026-07-20 forward validation; 7-day purge; 48 held-out assets",
        "weight_step": args.step,
        "guards": {"baseline_ap_all": ap_floor, "baseline_ap_unseen": unseen_floor,
                   "baseline_macro_f1_fault_only": fault_floor, "baseline_macro_f1_all": all_floor},
        "objective": "maximize 40*AP_all + 25*fault_only_MacroF1, subject to AP_ALL and AP_UNSEEN improving/non-regressing and Macro-F1-all not below baseline",
        "best_feasible": eligible[0] if eligible else None,
        "ranked_feasible": eligible,
        "all_candidates": candidates,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
    print(json.dumps({
        "best": report["best_feasible"],
        "top5": [{
            "xgboost_weight": r["xgboost_weight"],
            "AP": r["average_precision_all"],
            "UNSEEN_AP": r["average_precision_unseen"],
            "threshold": r["selected_threshold"],
            "F1_fault": r["macro_f1_fault_only"],
            "F1_all": r["macro_f1_all"],
            "points_proxy": r["competition_points_proxy_40ap_25f1"],
        } for r in eligible[:5]],
        "report": str(out),
    }, indent=2, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
