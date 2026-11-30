from __future__ import annotations

import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy.stats import rankdata
from sklearn.metrics import average_precision_score, f1_score

from src.schema import CLASSES, FAULTS


def binary_probability(model, X):
    classes = [int(value) for value in model.classes_]
    return np.asarray(model.predict_proba(X))[:, classes.index(1)]


def metric_row(y, scores, type_prediction, threshold, mask):
    yy = np.asarray(y, dtype=str)[mask]
    rr = np.asarray(scores, dtype=float)[mask]
    ff = np.asarray(type_prediction, dtype=str)[mask]
    pred = np.where(rr >= threshold, ff, "healthy")
    failed = yy != "healthy"
    healthy = yy == "healthy"
    return {
        "rows": int(mask.sum()),
        "fault_rows": int(failed.sum()),
        "average_precision": float(average_precision_score(failed.astype(int), rr)),
        "macro_f1_fault_only": float(f1_score(yy[failed], pred[failed], labels=FAULTS, average="macro", zero_division=0)) if failed.any() else 0.0,
        "macro_f1_all": float(f1_score(yy, pred, labels=CLASSES, average="macro", zero_division=0)),
        "accuracy_all": float(np.mean(yy == pred)),
        "accuracy_fault_only": float(np.mean(yy[failed] == pred[failed])) if failed.any() else 0.0,
        "healthy_false_positives": int((healthy & (pred != "healthy")).sum()),
        "healthy_false_positive_rate": float((healthy & (pred != "healthy")).sum() / max(1, int(healthy.sum()))),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--out", type=Path, default=Path("models/feature_trials/final_ensemble/risk_aggregation_comparison.json"))
    args = parser.parse_args()
    root, out = args.root.resolve(), args.out.resolve()
    validation = root / "models" / "feature_trials" / "families_AEF"
    optuna = root / "models" / "feature_trials" / "optuna_risk"
    prepared = joblib.load(validation / "prepared.joblib")
    family = pd.read_csv(validation / "validation_predictions.csv")
    targeted = pd.read_csv(root / "models" / "feature_trials" / "targeted_F_HGB" / "validation_predictions.csv")
    if not family[["asset_id", "date"]].astype(str).equals(targeted[["asset_id", "date"]].astype(str)):
        raise RuntimeError("Validation key mismatch")
    cat = joblib.load(optuna / "catboost_best.joblib")
    xgb = joblib.load(optuna / "xgboost_best.joblib")
    pc = binary_probability(cat, prepared["X_val"])
    px = binary_probability(xgb, prepared["X_val"])
    ph = targeted.risk_7d.to_numpy(dtype=float)
    y = family.actual_fault.astype(str).to_numpy()
    type_pred = family.XGBoost_fault7.astype(str).to_numpy()
    unseen = family.asset_group.astype(str).to_numpy() == "UNSEEN_ASSETS"
    masks = {
        "ALL": np.ones(len(y), dtype=bool),
        "SEEN_ASSETS": ~unseen,
        "UNSEEN_ASSETS": unseen,
    }
    baseline = json.loads((root / "models" / "metrics.json").read_text(encoding="utf-8"))
    floor = float(baseline["validation"]["baseline"]["macro_f1_all"])
    candidates = {
        "probability_90_cat_10_xgb": .9 * pc + .1 * px,
        "probability_50_cat_50_xgb": .5 * pc + .5 * px,
        "probability_75_cat_25_xgb": .75 * pc + .25 * px,
        "power2_90_cat_10_xgb": np.sqrt(.9 * pc**2 + .1 * px**2),
        "power0.5_90_cat_10_xgb": (.9 * np.sqrt(pc) + .1 * np.sqrt(px))**2,
        "geometric_90_cat_10_xgb": np.exp(.9 * np.log(np.clip(pc, 1e-12, 1.0)) + .1 * np.log(np.clip(px, 1e-12, 1.0))),
        "rank_mean_cat_xgb_hgb": np.mean(np.stack([
            rankdata(values, method="average") / (len(values) + 1.0) for values in (pc, px, ph)
        ]), axis=0),
        "power2_equal_cat_xgb_hgb": np.sqrt(np.mean(np.stack([pc, px, ph])**2, axis=0)),
        "power0.5_equal_cat_xgb_hgb": np.mean(np.sqrt(np.stack([pc, px, ph])), axis=0)**2,
    }
    variants = []
    threshold_grid = []
    for name, scores in candidates.items():
        best = None
        for threshold in np.round(np.arange(.01, .991, .01), 2):
            row = metric_row(y, scores, type_pred, float(threshold), masks["ALL"])
            if row["macro_f1_all"] >= floor:
                key = (row["macro_f1_fault_only"], row["macro_f1_all"], -float(threshold))
                if best is None or key > best[0]:
                    best = (key, float(threshold), row)
        entry = {
            "name": name,
            "score_kind": "rank score" if name.startswith("rank_") else "probability aggregation",
            "formula": {
                "probability_90_cat_10_xgb": "0.9*P(CatBoost)+0.1*P(XGBoost)",
                "probability_50_cat_50_xgb": "0.5*P(CatBoost)+0.5*P(XGBoost)",
                "probability_75_cat_25_xgb": "0.75*P(CatBoost)+0.25*P(XGBoost)",
                "power2_90_cat_10_xgb": "sqrt(0.9*P(CatBoost)^2+0.1*P(XGBoost)^2)",
                "power0.5_90_cat_10_xgb": "(0.9*sqrt(P(CatBoost))+0.1*sqrt(P(XGBoost)))^2",
                "geometric_90_cat_10_xgb": "P(CatBoost)^0.9*P(XGBoost)^0.1",
                "rank_mean_cat_xgb_hgb": "mean normalized validation ranks of CatBoost, XGBoost, HGB",
                "power2_equal_cat_xgb_hgb": "quadratic power mean of CatBoost, XGBoost, HGB",
                "power0.5_equal_cat_xgb_hgb": "0.5 power mean of CatBoost, XGBoost, HGB",
            }[name],
            "subgroups_ap": {
                subgroup: float(average_precision_score((y[mask] != "healthy").astype(int), scores[mask]))
                for subgroup, mask in masks.items()
            },
        }
        if best is not None:
            entry["selected_threshold_under_baseline_all_f1_floor"] = best[1]
            entry["subgroups_at_selected_threshold"] = {
                subgroup: metric_row(y, scores, type_pred, best[1], mask)
                for subgroup, mask in masks.items()
            }
        variants.append(entry)
        if name == "probability_75_cat_25_xgb":
            for threshold in [.15, .20, .25, .30, .35, best[1], .75, .77]:
                m = metric_row(y, scores, type_pred, threshold, masks["ALL"])
                threshold_grid.append({
                    "threshold": threshold,
                    "macro_f1_fault_only": m["macro_f1_fault_only"],
                    "macro_f1_all": m["macro_f1_all"],
                    "healthy_false_positives": m["healthy_false_positives"],
                    "healthy_false_positive_rate": m["healthy_false_positive_rate"],
                })
    report = {
        "validation_split": "same 2026-07-20 forward split, 7-day purge, 48 held-out assets",
        "threshold_constraint": f"maximize fault-only Macro-F1 subject to all-class Macro-F1 >= baseline {floor:.8f}",
        "variants": variants,
        "selected_probability_blend_threshold_grid": threshold_grid,
        "final_selection": {
            "name": "probability_75_cat_25_xgb",
            "reason": "75/25 probability mixture is best under the 40*AP+25*fault-F1 validation search and supports exact additive weighted TreeSHAP",
        },
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "comparison_file": str(out),
        "variants": [{
            "name": item["name"],
            "ap_all": item["subgroups_ap"]["ALL"],
            "ap_seen": item["subgroups_ap"]["SEEN_ASSETS"],
            "ap_unseen": item["subgroups_ap"]["UNSEEN_ASSETS"],
            "threshold": item.get("selected_threshold_under_baseline_all_f1_floor"),
            "f1_fault": item.get("subgroups_at_selected_threshold", {}).get("ALL", {}).get("macro_f1_fault_only"),
            "f1_all": item.get("subgroups_at_selected_threshold", {}).get("ALL", {}).get("macro_f1_all"),
        } for item in variants]
    }, indent=2), flush=True)


if __name__ == "__main__":
    main()
