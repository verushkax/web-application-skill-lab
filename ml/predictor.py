"""
Inference wrapper for trained commute duration ML models.
Automatically trains models on first startup if artifacts are missing.
"""

import json
import joblib
import pandas as pd
from config import Config
from ml.train_models import CATEGORICAL_FEATURES, NUMERIC_FEATURES, train_all_models


class CommutePredictor:
    def __init__(self):
        self.models = {}
        self.corridor_stats = None
        self.metrics = None
        self.best_model_key = "xgboost"
        self.ensure_loaded()

    def ensure_loaded(self):
        required = [
            Config.METRICS_PATH,
            Config.ML_ARTIFACTS_DIR / "corridor_stats.joblib",
            Config.ML_ARTIFACTS_DIR / "linear_regression.joblib",
            Config.ML_ARTIFACTS_DIR / "random_forest.joblib",
            Config.ML_ARTIFACTS_DIR / "xgboost.joblib",
        ]
        if not all(p.exists() for p in required):
            self.metrics = train_all_models(force_data=False)
        else:
            with open(Config.METRICS_PATH, "r", encoding="utf-8") as f:
                self.metrics = json.load(f)

        self.best_model_key = self.metrics["best_model"]
        self.corridor_stats = joblib.load(Config.ML_ARTIFACTS_DIR / "corridor_stats.joblib")
        for key in ("linear_regression", "random_forest", "xgboost"):
            self.models[key] = joblib.load(Config.ML_ARTIFACTS_DIR / f"{key}.joblib")

    def _corridor_avg(self, origin_id: str, dest_id: str, mode_type: str, fallback: float) -> float:
        key = f"{origin_id}|{dest_id}|{mode_type}"
        if key in self.corridor_stats["by_corridor_mode"]:
            return float(self.corridor_stats["by_corridor_mode"][key])
        if mode_type in self.corridor_stats["by_mode"]:
            return float(self.corridor_stats["by_mode"][mode_type])
        return float(fallback)

    def predict(self, payload: dict) -> dict:
        origin_id = payload["origin_id"]
        dest_id = payload["dest_id"]
        mode_type = payload["mode_type"]
        scheduled_min = float(payload["scheduled_min"])

        row = {
            "distance_km": float(payload["distance_km"]),
            "departure_hour": int(payload["departure_hour"]),
            "day_of_week": int(payload["day_of_week"]),
            "is_weekend": int(payload["is_weekend"]),
            "traffic_index": float(payload["traffic_index"]),
            "transfers": int(payload["transfers"]),
            "bus_ratio": float(payload["bus_ratio"]),
            "scheduled_min": scheduled_min,
            "hist_corridor_avg_min": self._corridor_avg(origin_id, dest_id, mode_type, scheduled_min),
            "origin_id": str(origin_id),
            "dest_id": str(dest_id),
            "mode_type": str(mode_type),
            "weather": str(payload.get("weather", "clear")),
        }

        X = pd.DataFrame([row])[NUMERIC_FEATURES + CATEGORICAL_FEATURES]
        model_preds = {}
        for key, model in self.models.items():
            pred_val = float(model.predict(X)[0])
            # Blend gently with physical scheduled floor so extreme OOD inputs stay realistic
            pred_val = max(scheduled_min * 0.90, min(scheduled_min * 2.45, pred_val))
            model_preds[key] = round(pred_val, 1)

        best_pred = model_preds[self.best_model_key]
        expected_delay = round(max(0.0, best_pred - scheduled_min), 1)
        best_rmse = float(self.metrics["models"][self.best_model_key]["rmse"])
        low_min = round(max(scheduled_min * 0.92, best_pred - best_rmse), 1)
        high_min = round(best_pred + best_rmse, 1)

        return {
            "model_used": self.best_model_key,
            "model_label": self.metrics["best_model_label"],
            "predicted_min": best_pred,
            "scheduled_min": round(scheduled_min, 1),
            "expected_delay_min": expected_delay,
            "confidence_band_min": [low_min, high_min],
            "all_models_min": model_preds,
            "hist_corridor_avg_min": round(row["hist_corridor_avg_min"], 1),
        }

    def get_metrics(self) -> dict:
        return self.metrics
