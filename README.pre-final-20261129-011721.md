# Predictive Maintenance

Локальная модель оценивает риск отказа оборудования в ближайшие 7 дней (`risk_7d`) и ожидаемый класс (`fault_type`) по ежедневной телеметрии. Демо показывает топ-10 оборудования для осмотра, динамику показателей, локальный сценарий «Что если?» и объяснения на русском и казахском.

## Данные и структура

- `train.csv` — 60 000 строк телеметрии с целевой меткой `fault_7d`.
- `test.csv` — 12 000 строк без целевой метки.
- `assets.csv` — справочник и номинальные параметры устройств.
- `data/telemetry.csv` — дополнительный синтетический набор для разработки; он не заменяет данные хакатона.
- `src/schema.py` адаптирует таблицы; `src/features.py` строит причинные временные признаки; `train.py` обучает модели и оценивает временную валидацию; `predict.py` формирует файл сдачи; `validate.py` проверяет результат.
- `app.py` и `static/` содержат локальное демо.

Классы: `bearing_wear`, `imbalance`, `misalignment`, `winding_overheat`, `lubrication_loss`, `overload`, `cavitation`, `healthy`. В тесте 48 новых устройств из 240; их ID не входят в признаки.

## Признаки и модели

Признаки включают датчики, поправки температуры/вибрации/тока на нагрузку и среду, календарные лаги на 1/3/7 дней, скользящие средние за 7/14 календарных дней, разности к прошлым датам, режим/сезон и срок после ремонта. Все окна заканчиваются днём прогноза; ID устройства и будущие значения не используются.

Текущая production-сборка использует бленд бинарного риска `0.75 × CatBoost + 0.25 × XGBoost` и отдельный 7-классовый XGBoost, обученный только на строках отказов. Порог `risk_7d` для вывода `healthy` равен 0.55. Используются причинные признаки A/E/F, состояния нормировки fit-ятся на обучающем наборе; `asset_id` исключён. `train.py` сохраняет HGB baseline для сравнения, а `finalize_ensemble.py` воспроизводимо строит candidate-бандл и локальные SHAP-объяснения, не перезаписывая production-файлы.

## Честная временная валидация

Validation — последние 50 дней начиная с 2026-07-20 (12 000 строк). 48 устройств, равномерно выбранных по типу, исключены из fit; их validation-признаки рассчитываются с холодного старта. Из обучения исключены 7 дней перед validation, чтобы горизонты меток не пересекали границу. Получено 37 056 обучающих строк и 267 строк с отказом в validation. Целевая fault-only Macro-F1 считается строго на строках с отказом; Macro-F1 по всем строкам и всем 8 классам используется как дополнительный guardrail.

| Метрика | HGB hybrid (baseline) | Финальный ensemble |
|---|---:|---:|
| Average Precision (`risk_7d`) | 0.8343 | **0.8463** |
| Macro-F1 (`fault_type`, все строки) | 0.7996 | **0.8032** |
| Macro-F1 (только строки с отказом; целевая fault-only) | 0.9005 | **0.9213** |
| Average Precision на 48 `UNSEEN_ASSETS` | 0.9220 | **0.9308** |

Порог 0.55 выбран на validation: максимизирует fault-only Macro-F1 при ограничении Macro-F1 по всем строкам не ниже baseline. В исследованной сетке 0.15–0.35 fault-only F1 выше, но all-row F1 снижается до 0.740–0.783; для production выбран порог 0.55.

Фактические параметры и результаты записаны в `models/metrics.json`; обученная модель — `models/maintenance_models.joblib`.

## Windows: установка и запуск

Проверенный стек — Windows x64, Python 3.13.17; обучение и inference используют `.venv-win`. SciPy, scikit-learn, CatBoost, LightGBM, XGBoost, Optuna и SHAP установлены из Windows wheels. Внешние API не используются.

```powershell
.\.venv-win\Scripts\Activate.ps1
python -m pip install --only-binary=:all: -r requirements.txt
python tests/test_no_leakage.py
python optimize_blend_weight.py --root . --step 0.05 --out models/feature_trials/blend_weight_search.json
python finalize_ensemble.py --root . --out models/feature_trials/final_ensemble_75_25 --risk-blend-weight 0.25
python validate.py models/feature_trials/final_ensemble_75_25/predictions.csv --test test.csv
```

`optimize_blend_weight.py` выбирает вес по proxy-цели 40×AP + 25×fault-F1 с guardrails по unseen и all-F1. `finalize_ensemble.py` сохраняет модель, метрики, predictions.csv и probability-SHAP top-5 для каждой тестовой строки в `models/feature_trials/final_ensemble_75_25/`. Candidate переносится в production после `validate.py`, leakage tests и SHA256-проверки. Демо запускается командой `python -m uvicorn app:app --host 127.0.0.1 --port 8000` и открывается на `http://127.0.0.1:8000`.

## Результат сдачи

`predictions.csv` содержит ровно `row_id,risk_7d,fault_type`, ID в исходном порядке `test.csv`, риск в `[0, 1]` и только допустимые классы. Текущий файл прошёл `validate.py` на всех 12 000 строках.

Не публикуйте датасеты, код и предсказания в открытых репозиториях.
