"""Shared offline inference for single-model and task-specific model bundles."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .advanced_features import add_causal_features, apply_feature_state
from .features import make_features, model_matrix


def _model_predictions(bundle: dict, features: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Score already engineered rows with a saved, fixed model bundle."""
    legacy_groups = bundle.get("feature_groups", [])
    risk_groups = bundle.get("risk_feature_groups", legacy_groups)
    fault_groups = bundle.get("fault_feature_groups", legacy_groups)
    blend_model = bundle.get("risk_blend_model")
    blend_groups = bundle.get("risk_blend_feature_groups", [])
    risk_features = apply_feature_state(features, risk_groups, bundle.get("risk_feature_state", bundle.get("feature_state")))
    fault_features = apply_feature_state(features, fault_groups, bundle.get("fault_feature_state", bundle.get("feature_state")))
    X_risk = model_matrix(risk_features, bundle.get("risk_feature_columns", bundle.get("feature_columns")))
    X_fault = model_matrix(fault_features, bundle.get("fault_feature_columns", bundle.get("feature_columns")))
    risk_model = bundle["risk_model"]
    risk_classes = list(risk_model.classes_)
    if 1 not in risk_classes:
        raise ValueError("Risk model does not contain positive class 1")
    risk = risk_model.predict_proba(X_risk)[:, risk_classes.index(1)]

    blend_weight = float(bundle.get("risk_blend_weight", 0.0))
    if blend_model is not None and blend_weight:
        blend_features = apply_feature_state(features, blend_groups, bundle.get("risk_blend_feature_state"))
        X_blend = model_matrix(blend_features, bundle.get("risk_blend_feature_columns"))
        blend_classes = list(blend_model.classes_)
        if 1 not in blend_classes:
            raise ValueError("Risk blend model does not contain positive class 1")
        blend_risk = blend_model.predict_proba(X_blend)[:, blend_classes.index(1)]
        risk = (1.0 - blend_weight) * risk + blend_weight * blend_risk

    fault_raw = bundle["fault_model"].predict(X_fault)
    label_map = bundle.get("fault_label_map")
    if label_map is not None:
        codes = np.asarray(label_map, dtype=object)
        indexes = np.asarray(fault_raw, dtype=int)
        if (indexes < 0).any() or (indexes >= len(codes)).any():
            raise ValueError("Fault model returned an unknown encoded class")
        fault = codes[indexes].astype(str)
    else:
        fault = np.asarray(fault_raw).astype(str)
    return risk, fault


def _engineer(bundle: dict, frame: pd.DataFrame) -> pd.DataFrame:
    groups = set(bundle.get("risk_feature_groups", bundle.get("feature_groups", [])))
    groups.update(bundle.get("fault_feature_groups", bundle.get("feature_groups", [])))
    groups.update(bundle.get("risk_blend_feature_groups", []))
    groups_union = tuple(group for group in "ABCDEF" if group in groups)
    return add_causal_features(make_features(frame), groups_union)


def predict_bundle(bundle: dict, frame: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray, np.ndarray]:
    """Return causal features, 7-day risk probabilities and raw fault classes."""
    features = _engineer(bundle, frame)
    risk, fault = _model_predictions(bundle, features)
    return features, risk, fault


def predict_latest(bundle: dict, single_asset_history: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray, np.ndarray]:
    """Build causal features from one asset's history but score only its final row."""
    if single_asset_history.empty:
        raise ValueError("Cannot infer from empty asset history")
    if "asset_id" in single_asset_history and single_asset_history.asset_id.astype(str).nunique() != 1:
        raise ValueError("predict_latest expects history for exactly one asset")
    features = _engineer(bundle, single_asset_history)
    latest = features.tail(1).copy()
    risk, fault = _model_predictions(bundle, latest)
    return latest, risk, fault
