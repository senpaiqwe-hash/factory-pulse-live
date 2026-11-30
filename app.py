"""FastAPI demo serving precomputed forecasts and model explanations."""
from __future__ import annotations

from datetime import timedelta
from pathlib import Path
import json

import joblib
import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from src.feature_labels import ASSET_TYPE_LABELS, FAULT_LABELS, FAULT_RECOMMENDATIONS, label_feature

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
MODEL_PATH = ROOT / "models" / "maintenance_models.joblib"
CACHE_PATH = ROOT / "models" / "demo_cache.joblib"
SHAP_PATH = ROOT / "models" / "test_shap_top5.csv"
ASSET_METADATA_PATH = ROOT / "assets.csv"

app = FastAPI(title="Predictive Maintenance", version="2.0.0", description="Локальная офлайн-демонстрация прогнозного обслуживания")
app.mount("/static", StaticFiles(directory=STATIC), name="static")

bundle: dict | None = None
history_by_asset: dict[str, pd.DataFrame] = {}
predictions_by_date: dict[str, pd.DataFrame] = {}
predictions_by_asset: dict[str, pd.DataFrame] = {}
shap_by_key: dict[tuple[str, str], list[dict]] = {}
unseen_assets: set[str] = set()
forecast_dates: list[str] = []
asset_ids: list[str] = []
cache_info: dict = {}
feature_labels: dict[str, dict] = {}
asset_metadata_by_id: dict[str, dict] = {}


def _date_key(value) -> str:
    return pd.Timestamp(value).strftime("%Y-%m-%d")


def _number(row, name: str, digits: int = 3):
    value = row.get(name) if isinstance(row, dict) else row.get(name, np.nan)
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return round(number, digits) if np.isfinite(number) else None


def _fault_name(code: str, lang: str) -> str:
    return FAULT_LABELS.get(str(code), FAULT_LABELS["healthy"])[lang]


def _explanation(record: dict, lang: str) -> str:
    missing = "нет данных" if lang == "ru" else "дерек жоқ"
    show = lambda value: missing if value is None else f"{value:g}"
    if lang == "ru":
        if record["fault_type"] == "healthy":
            opening = f"Модель оценила риск отказа в ближайшие 7 дней в {record['risk_percent']:.1f}% и не ожидает неисправности."
        else:
            opening = f"Модель оценила риск отказа в ближайшие 7 дней в {record['risk_percent']:.1f}% и ожидает: «{record['fault_type_label_ru']}»."
        return (f"{opening} Вибрация {record['vibration'] if record['vibration'] is not None else 'нет данных'} мм/с, "
                f"температура {record['temperature_c'] if record['temperature_c'] is not None else 'нет данных'} °C, "
                f"ток {record['current_a'] if record['current_a'] is not None else 'нет данных'} A; "
                f"нагрузка {record['load_percent'] if record['load_percent'] is not None else 'нет данных'}%. "
                f"Изменение за 7 дней: вибрация {show(record['vibration_delta_7d'])}, "
                f"температура {show(record['temperature_delta_7d'])} °C, ток {show(record['current_delta_7d'])} A.")
    if record["fault_type"] == "healthy":
        opening = f"Модель алдағы 7 күндегі істен шығу қаупін {record['risk_percent']:.1f}% деп бағалап, ақау күтпейді."
    else:
        opening = f"Модель алдағы 7 күндегі істен шығу қаупін {record['risk_percent']:.1f}% деп бағалады; күтілетін ақау: «{record['fault_type_label_kk']}»."
    return (f"{opening} Діріл {record['vibration'] if record['vibration'] is not None else 'дерек жоқ'} мм/с, "
            f"температура {record['temperature_c'] if record['temperature_c'] is not None else 'дерек жоқ'} °C, "
            f"ток {record['current_a'] if record['current_a'] is not None else 'дерек жоқ'} A; "
            f"жүктеме {record['load_percent'] if record['load_percent'] is not None else 'дерек жоқ'}%. "
            f"7 күндегі өзгеріс: діріл {show(record['vibration_delta_7d'])}, "
            f"температура {show(record['temperature_delta_7d'])} °C, ток {show(record['current_delta_7d'])} A.")


def _record(row, factors: list[dict] | None = None) -> dict:
    code = str(row.get("fault_type", "healthy"))
    kind = str(row.get("asset_type", ""))
    risk = float(row.get("risk_7d", 0.0))
    record = {
        "date": _date_key(row["date"]),
        "asset_id": str(row.get("asset_id", "")),
        "asset_type": kind,
        "asset_type_label_ru": ASSET_TYPE_LABELS.get(kind, {"ru": kind.replace("_", " "), "kk": kind.replace("_", " ")})["ru"],
        "asset_type_label_kk": ASSET_TYPE_LABELS.get(kind, {"ru": kind.replace("_", " "), "kk": kind.replace("_", " ")})["kk"],
        "shop": str(row.get("shop", "")),
        "risk_7d": risk,
        "risk_percent": risk * 100.0,
        "fault_type": code,
        "fault_type_label_ru": _fault_name(code, "ru"),
        "fault_type_label_kk": _fault_name(code, "kk"),
        "load": _number(row, "load", 3),
        "load_percent": None if _number(row, "load", 3) is None else round(float(row.get("load")) * 100.0, 1),
        "ambient_temp_c": _number(row, "ambient_temp_c", 1),
        "vibration": _number(row, "vibration", 3),
        "temperature_c": _number(row, "temperature_c", 1),
        "current_a": _number(row, "current_a", 2),
        "days_since_repair": _number(row, "days_since_repair", 0),
        "vibration_delta_7d": _number(row, "vibration_change_7d", 3),
        "temperature_delta_7d": _number(row, "temperature_c_change_7d", 1),
        "current_delta_7d": _number(row, "current_a_change_7d", 2),
        "explanation_ru": "",
        "explanation_kk": "",
        "recommendation_ru": FAULT_RECOMMENDATIONS.get(code, FAULT_RECOMMENDATIONS["healthy"])["ru"],
        "recommendation_kk": FAULT_RECOMMENDATIONS.get(code, FAULT_RECOMMENDATIONS["healthy"])["kk"],
        "shap": factors or [],
    }
    record["explanation_ru"] = _explanation(record, "ru")
    record["explanation_kk"] = _explanation(record, "kk")
    return record


def _passport_fields(record: dict, chosen: pd.Timestamp | str) -> dict:
    """Attach verifiable inventory and maintenance-source fields to an asset forecast."""
    asset_id = str(record.get("asset_id", ""))
    meta = asset_metadata_by_id.get(asset_id, {})
    risk = float(record.get("risk_7d", 0.0))
    status = "critical" if risk >= .7 else "attention" if risk >= .4 else "normal"
    status_labels = {
        "critical": {"ru": "Критический риск", "kk": "Қауіпті деңгей"},
        "attention": {"ru": "Требует внимания", "kk": "Назар аудару қажет"},
        "normal": {"ru": "Штатно", "kk": "Қалыпты"},
    }
    power = _number(meta, "nominal_power_kw", 2)
    rpm = _number(meta, "nominal_rpm", 0)
    model = meta.get("model_name", meta.get("model"))
    if model is not None and pd.isna(model):
        model = None
    shop = meta.get("workshop") or record.get("shop")
    if shop is not None and pd.isna(shop):
        shop = record.get("shop")

    as_of = pd.Timestamp(chosen)
    history = history_by_asset.get(asset_id)
    last_sensor_date = None
    last_repair_date = None
    if history is not None:
        known = history.loc[:as_of]
        if not known.empty:
            last = known.iloc[-1]
            last_sensor_date = _date_key(last["date"])
            days_since_repair = _number(last, "days_since_repair", 0)
            if days_since_repair is not None and days_since_repair >= 0:
                last_repair_date = _date_key(pd.Timestamp(last["date"]) - timedelta(days=int(round(days_since_repair))))

    return {
        "asset_model": None if model is None else str(model),
        "asset_model_available": model is not None,
        "nominal_power_kw": power,
        "nominal_rpm": rpm,
        "current_status_code": status,
        "current_status_ru": status_labels[status]["ru"],
        "current_status_kk": status_labels[status]["kk"],
        "workshop": None if shop is None else str(shop),
        "last_sensor_date": last_sensor_date,
        "last_repair_date": last_repair_date,
        "last_inspection_date": None,
        "last_inspection_status": "not_in_source",
        "last_inspection_note_ru": "Журнал проверок или инспекций в доступных данных отсутствует.",
        "last_inspection_note_kk": "Қолжетімді деректерде тексеру немесе инспекция журналы жоқ.",
        "last_failure_date": None,
        "last_failure_status": "not_in_source",
        "last_failure_note_ru": "Журнал фактических отказов отсутствует; поле fault_7d — метка прогнозного окна, а не дата события.",
        "last_failure_note_kk": "Нақты істен шығу журналы жоқ; fault_7d — болжам терезесінің белгісі, оқиға күні емес.",
    }


def _factors_for(asset_id: str, date: str) -> list[dict]:
    return shap_by_key.get((str(asset_id), str(date)), [])


def _history_series(asset_id: str, chosen: pd.Timestamp, limit: int = 30) -> list[dict]:
    frame = history_by_asset.get(str(asset_id))
    if frame is None:
        return []
    subset = frame.loc[:chosen].tail(max(2, min(int(limit), 30))).copy()
    if subset.empty:
        return []
    days = pd.to_numeric(subset.get("days_since_repair", pd.Series(np.nan, index=subset.index)), errors="coerce")
    previous = days.shift(1)
    repair = days.diff().lt(0) | (days.le(1) & previous.gt(4))
    if len(repair):
        repair.iloc[0] = bool(pd.notna(days.iloc[0]) and days.iloc[0] <= 1)
    records = []
    forecasts = predictions_by_asset.get(str(asset_id))
    risk_by_day = {}
    if forecasts is not None:
        risk_by_day = {_date_key(r.date): float(r.risk_7d) for r in forecasts.itertuples(index=False)}
    for position, (_, row) in enumerate(subset.iterrows()):
        load = _number(row, "load", 3)
        load_factor = .65 + .65 * min(1.5, max(0.0, load)) if load is not None else np.nan
        vibration_expected = _number(row, "vibration_norm", 3)
        vibration_expected = max(.1, vibration_expected) * load_factor if vibration_expected is not None and np.isfinite(load_factor) else np.nan
        current_expected = _number(row, "current_norm", 3)
        current_expected = max(.1, current_expected) * load_factor if current_expected is not None and np.isfinite(load_factor) else np.nan
        temp_norm = _number(row, "temp_norm", 2)
        ambient = _number(row, "ambient_temp_c", 1)
        temperature_expected = temp_norm + 25.0 * (load - .55) + .72 * (ambient - 17.0) if temp_norm is not None and load is not None and ambient is not None else np.nan
        day = _date_key(row["date"])
        records.append({
            "date": day,
            "vibration": _number(row, "vibration", 3),
            "vibration_expected": None if not np.isfinite(vibration_expected) else round(float(vibration_expected), 3),
            "temperature_c": _number(row, "temperature_c", 1),
            "temperature_expected": None if not np.isfinite(temperature_expected) else round(float(temperature_expected), 1),
            "current_a": _number(row, "current_a", 2),
            "current_expected": None if not np.isfinite(current_expected) else round(float(current_expected), 2),
            "risk_7d": risk_by_day.get(day),
            "days_since_repair": _number(row, "days_since_repair", 0),
            "repair_event": bool(repair.iloc[position]),
        })
    return records


@app.on_event("startup")
def startup() -> None:
    global bundle, history_by_asset, predictions_by_date, predictions_by_asset
    global shap_by_key, unseen_assets, forecast_dates, asset_ids, cache_info, feature_labels, asset_metadata_by_id
    if ASSET_METADATA_PATH.exists():
        metadata = pd.read_csv(ASSET_METADATA_PATH)
        if "asset_id" in metadata.columns:
            metadata["asset_id"] = metadata.asset_id.astype(str)
            asset_metadata_by_id = metadata.set_index("asset_id").to_dict(orient="index")
    if MODEL_PATH.exists():
        bundle = joblib.load(MODEL_PATH)
    if CACHE_PATH.exists():
        cached = joblib.load(CACHE_PATH)
        if int(cached.get("schema_version", 0)) != 1:
            raise RuntimeError("Unsupported demo cache schema; run python predict.py")
        history = cached["history"].copy()
        forecasts = cached["predictions"].copy()
        history["date"] = pd.to_datetime(history.date)
        forecasts["date"] = pd.to_datetime(forecasts.date)
        history_by_asset = {
            str(asset): group.sort_values("date").set_index("date", drop=False)
            for asset, group in history.groupby("asset_id", sort=False)
        }
        predictions_by_date = {
            _date_key(day): group.sort_values(["risk_7d", "asset_id"], ascending=[False, True]).reset_index(drop=True)
            for day, group in forecasts.groupby("date", sort=False)
        }
        predictions_by_asset = {
            str(asset): group.sort_values("date").reset_index(drop=True)
            for asset, group in forecasts.groupby("asset_id", sort=False)
        }
        unseen_assets = set(map(str, cached.get("unseen_assets", [])))
        forecast_dates = list(cached.get("forecast_dates", []))
        asset_ids = sorted(predictions_by_asset)
        cache_info = {k: cached.get(k) for k in ("model_name", "fault_threshold", "history_rows", "prediction_rows")}
    if SHAP_PATH.exists():
        shap = pd.read_csv(SHAP_PATH)
        labels_path = STATIC / "feature_labels.json"
        feature_labels = json.loads(labels_path.read_text(encoding="utf-8")) if labels_path.exists() else {}
        shap["date"] = pd.to_datetime(shap.date)
        for (asset, day), group in shap.groupby(["asset_id", "date"], sort=False):
            factors = []
            for row in group.sort_values("rank").itertuples(index=False):
                name = str(row.feature)
                label = feature_labels.get(name) or label_feature(name)
                factors.append({
                    "rank": int(row.rank),
                    "feature_label_ru": label["ru"],
                    "feature_label_kk": label["kk"],
                    "feature_value": None if pd.isna(row.feature_value) else float(row.feature_value),
                    "risk_contribution": float(row.risk_contribution),
                })
            shap_by_key[(str(asset), _date_key(day))] = factors


def _ready() -> None:
    if bundle is None:
        raise HTTPException(503, "Модель не загружена. Сначала выполните python train.py.")
    if not predictions_by_date or not history_by_asset:
        raise HTTPException(503, "Кэш демо не найден. Сначала выполните python predict.py.")


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/health")
def health():
    return {
        "status": "ok" if bundle is not None and bool(predictions_by_date) else "not_ready",
        "data_loaded": bool(history_by_asset), "models_loaded": bundle is not None,
        "cache_loaded": bool(predictions_by_date), "shap_loaded": bool(shap_by_key),
        "assets": len(asset_ids), "forecast_dates": len(forecast_dates),
    }


@app.get("/api/meta")
def meta():
    _ready()
    return {"dates": forecast_dates, "assets": asset_ids, "unseen_assets": sorted(unseen_assets),
            "rows": int(cache_info.get("history_rows") or 0), "prediction_rows": int(cache_info.get("prediction_rows") or 0),
            "fault_threshold": float(cache_info.get("fault_threshold") or .55)}


@app.get("/api/ranking")
def ranking(date: str | None = None, limit: int = 10):
    _ready()
    chosen = date or (forecast_dates[-1] if forecast_dates else None)
    if chosen not in predictions_by_date:
        raise HTTPException(404, "Для выбранной даты нет предрассчитанных прогнозов.")
    frame = predictions_by_date[chosen]
    high_risk = int((pd.to_numeric(frame.risk_7d, errors="coerce") >= .6).sum())
    count = int(len(frame))
    items = []
    for _, row in frame.head(max(1, min(int(limit), 10))).iterrows():
        item = _record(row)
        item.update(_passport_fields(item, chosen))
        item["is_unseen"] = item["asset_id"] in unseen_assets
        items.append(item)
    return {"date": chosen, "items": items, "high_risk_count": high_risk, "asset_count": count}


@app.get("/api/forecasts")
def forecasts(date: str | None = None):
    """Return all cached asset forecasts grouped by equipment type for the selected day."""
    _ready()
    chosen = date or (forecast_dates[-1] if forecast_dates else None)
    if chosen not in predictions_by_date:
        raise HTTPException(404, "Для выбранной даты нет предрассчитанных прогнозов.")
    frame = predictions_by_date[chosen]
    groups = []
    for kind, group in frame.groupby("asset_type", sort=True, dropna=False):
        group = group.sort_values(["risk_7d", "asset_id"], ascending=[False, True])
        items = []
        for _, row in group.iterrows():
            item = _record(row)
            item.update(_passport_fields(item, chosen))
            item["is_unseen"] = item["asset_id"] in unseen_assets
            items.append(item)
        groups.append({
            "asset_type": str(kind),
            "asset_type_label_ru": ASSET_TYPE_LABELS.get(str(kind), {"ru": str(kind), "kk": str(kind)})["ru"],
            "asset_type_label_kk": ASSET_TYPE_LABELS.get(str(kind), {"ru": str(kind), "kk": str(kind)})["kk"],
            "asset_count": int(len(group)),
            "max_risk_7d": float(group.risk_7d.max()),
            "items": items,
        })
    return {
        "date": chosen,
        "risk_horizon_days": 7,
        "daily_risk_breakdown_available": False,
        "groups": groups,
    }


@app.get("/api/assets/{asset_id}")
def asset_detail(asset_id: str, date: str | None = None):
    _ready()
    chosen_text = date or (forecast_dates[-1] if forecast_dates else None)
    if chosen_text not in predictions_by_date:
        raise HTTPException(404, "Для выбранной даты нет предрассчитанных прогнозов.")
    chosen = pd.Timestamp(chosen_text)
    history = history_by_asset.get(asset_id)
    forecasts = predictions_by_asset.get(asset_id)
    if history is None or forecasts is None:
        raise HTTPException(404, "Оборудование отсутствует в локальном кэше демо.")
    available = forecasts.loc[forecasts.date <= chosen]
    sensor_rows = history.loc[:chosen]
    if available.empty or sensor_rows.empty:
        raise HTTPException(404, "Для устройства нет данных на выбранную дату.")
    current = available.iloc[-1]
    current_date = _date_key(current.date)
    rec = _record(current, _factors_for(asset_id, current_date))
    rec.update(_passport_fields(rec, chosen))
    rec["is_unseen"] = asset_id in unseen_assets
    return {"current": rec, "history": _history_series(asset_id, chosen, 30), "is_unseen": asset_id in unseen_assets}
