from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

CODES = ["healthy", "bearing_wear", "imbalance", "misalignment", "winding_overheat", "lubrication_loss", "overload", "cavitation"]


def validate(path: str | Path, test_path: str | Path = "test.csv") -> pd.DataFrame:
    predictions = pd.read_csv(path)
    test = pd.read_csv(test_path)
    required = ["row_id", "risk_7d", "fault_type"]
    if list(predictions.columns) != required:
        raise ValueError(f"Wrong columns: expected {required}")
    if "row_id" not in test:
        raise ValueError("Test data is missing row_id")
    if predictions.row_id.isna().any() or predictions.row_id.duplicated().any():
        raise ValueError("Prediction row_id values must be unique and non-null")
    expected = test.row_id.astype(str).tolist()
    actual = predictions.row_id.astype(str).tolist()
    if actual != expected:
        raise ValueError("Prediction row_ids must match test.csv exactly and remain in its row order")
    risk = pd.to_numeric(predictions.risk_7d, errors="coerce")
    if risk.isna().any() or not np.isfinite(risk.to_numpy(dtype=float)).all() or not risk.between(0, 1).all():
        raise ValueError("risk_7d must contain finite numbers in [0, 1]")
    if predictions.fault_type.isna().any() or not predictions.fault_type.isin(CODES).all():
        raise ValueError(f"fault_type must use only {CODES}")
    return predictions


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Validate competition prediction format")
    parser.add_argument("predictions", type=Path)
    parser.add_argument("--test", type=Path, default=Path("test.csv"))
    args = parser.parse_args()
    validate(args.predictions, args.test)
    print("OK")
