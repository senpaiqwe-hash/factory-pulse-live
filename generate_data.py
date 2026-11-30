"""Generate deterministic, daily synthetic telemetry for predictive maintenance."""
from __future__ import annotations

import argparse
import csv
import math
import random
from datetime import date, timedelta
from pathlib import Path

FAULTS = ("bearing_wear", "imbalance", "misalignment", "winding_overheat", "lubrication_loss", "overload", "cavitation")
TYPES = ("motor", "pump", "fan", "gearbox")
SHOPS = ("north", "south", "east", "west")


def generate(output: Path, n_assets: int = 320, days: int = 730, seed: int = 42) -> Path:
    rng = random.Random(seed)
    output.mkdir(parents=True, exist_ok=True)
    start = date(2024, 1, 1)
    assets = []
    for i in range(n_assets):
        typ = TYPES[i % len(TYPES)]
        assets.append({"asset_id": f"A{i+1:04d}", "asset_type": typ, "shop": SHOPS[(i // 4) % len(SHOPS)],
                       "age_years": round(rng.uniform(1, 18), 1), "nominal_load": round(rng.uniform(.42, .88), 3),
                       "vibration_norm": {"motor": 2.5, "pump": 3.0, "fan": 2.0, "gearbox": 3.5}[typ] * rng.uniform(.85, 1.15),
                       "temp_norm": {"motor": 62, "pump": 55, "fan": 48, "gearbox": 58}[typ] + rng.uniform(-4, 4),
                       "current_norm": {"motor": 18, "pump": 14, "fan": 9, "gearbox": 12}[typ] * rng.uniform(.85, 1.15),
                       "failure_events": [], "last_repair": 0})
    # Each asset has a small number of spaced failure events; degradation is visible for 1–7 days.
    for a in assets:
        n_events = rng.choices([0, 1, 2, 3], [0.12, 0.42, 0.34, 0.12])[0]
        candidates = list(range(80, max(81, days - 12)))
        rng.shuffle(candidates)
        chosen = []
        for d in candidates:
            if all(abs(d - x[0]) > 60 for x in chosen):
                chosen.append((d, rng.choice(FAULTS)))
                if len(chosen) == n_events:
                    break
        a["failure_events"] = sorted(chosen)
    rows_path = output / "telemetry.csv"
    with rows_path.open("w", newline="", encoding="utf-8") as f:
        fields = ["date", "asset_id", "asset_type", "shop", "age_years", "vibration_norm", "temp_norm", "current_norm", "load", "ambient_temp_c", "vibration", "temperature_c", "current_a", "pressure_kpa", "flow_rate", "oil_pressure_kpa", "oil_quality_index", "operating_hours", "days_since_repair", "fault_7d", "risk_7d"]
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader()
        for di in range(days):
            day = start + timedelta(days=di)
            seasonal = math.sin(2 * math.pi * (day.timetuple().tm_yday - 30) / 365.25)
            ambient = 17 + 10 * seasonal + rng.gauss(0, 2.2)
            for a in assets:
                event = next(((d, typ) for d, typ in a["failure_events"] if 1 <= d - di <= 7), None)
                # days-to-event controls a gradual, observable deterioration.
                severity = (8 - (event[0] - di)) / 7 if event else 0.0
                load = min(.99, max(.15, a["nominal_load"] + .13 * math.sin(di / 17 + int(a["asset_id"][-2:])) + rng.gauss(0, .07)))
                load_factor = .65 + .65 * load
                fault = event[1] if event else "healthy"
                vib_mult = 1 + .9 * severity if fault in ("bearing_wear", "imbalance") else 1 + .72 * severity if fault == "misalignment" else 1 + .55 * severity if fault in ("lubrication_loss", "cavitation") else 1 + .16 * severity
                temp_add = 20 * severity if fault == "winding_overheat" else 10 * severity if fault == "overload" else 6 * severity if fault == "lubrication_loss" else 2 * severity
                current_mult = 1 + .48 * severity if fault == "overload" else 1 + .12 * severity
                vib = max(.1, a["vibration_norm"] * load_factor * vib_mult + rng.gauss(0, .22))
                temp = a["temp_norm"] + 25 * (load - .55) + .72 * (ambient - 17) + temp_add + rng.gauss(0, 2.5)
                current = max(.1, a["current_norm"] * load_factor * current_mult + rng.gauss(0, .9))
                pressure = max(10, 112 + 24 * load - (58 * severity if fault == "cavitation" else 0) + rng.gauss(0, 4))
                flow = max(.05, .85 + .2 * load - (.48 * severity if fault == "cavitation" else 0) + rng.gauss(0, .04))
                oil_pressure = max(20, 285 - (150 * severity if fault == "lubrication_loss" else 0) + rng.gauss(0, 8))
                oil_quality = min(1, max(0, .96 - (.68 * severity if fault == "lubrication_loss" else 0) + rng.gauss(0, .025)))
                hours = max(0, 24 * load + rng.gauss(0, 1.2))
                if di == 0 or any(d == di for d, _ in a["failure_events"]):
                    a["last_repair"] = di
                w.writerow({"date": day.isoformat(), "asset_id": a["asset_id"], "asset_type": a["asset_type"], "shop": a["shop"], "age_years": a["age_years"], "vibration_norm": round(a["vibration_norm"], 3), "temp_norm": round(a["temp_norm"], 2), "current_norm": round(a["current_norm"], 3), "load": round(load, 4), "ambient_temp_c": round(ambient, 2), "vibration": round(vib, 3), "temperature_c": round(temp, 2), "current_a": round(current, 3), "pressure_kpa": round(pressure, 2), "flow_rate": round(flow, 3), "oil_pressure_kpa": round(oil_pressure, 2), "oil_quality_index": round(oil_quality, 3), "operating_hours": round(hours, 2), "days_since_repair": di - a["last_repair"], "fault_7d": fault, "risk_7d": int(event is not None)})
    with (output / "assets.csv").open("w", newline="", encoding="utf-8") as f:
        fields = ["asset_id", "asset_type", "shop", "age_years", "nominal_load", "vibration_norm", "temp_norm", "current_norm"]
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows({k: a[k] for k in fields} for a in assets)
    print(f"Generated {n_assets * days:,} rows at {rows_path}; assets: {output / 'assets.csv'}")
    return rows_path


if __name__ == "__main__":
    p = argparse.ArgumentParser(); p.add_argument("--output", type=Path, default=Path("data")); p.add_argument("--assets", type=int, default=320); p.add_argument("--days", type=int, default=730); p.add_argument("--seed", type=int, default=42)
    args = p.parse_args(); generate(args.output, args.assets, args.days, args.seed)
