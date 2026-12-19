"""
Train and evaluate three regression models for commute duration prediction:
  1. Linear Regression (baseline)
  2. Random Forest Regressor
  3. XGBoost Regressor

Evaluates using MAE, RMSE, and R², saves trained pipelines via joblib,
and writes metrics, feature importances, and scatter samples to metrics.json.
"""

import json
import math
from datetime import datetime
import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBRegressor

from config import Config
from data.generate_history import seed_historical_db

NUMERIC_FEATURES = [
    "distance_km",
    "departure_hour",
    "day_of_week",
    "is_weekend",
    "traffic_index",
    "transfers",
    "bus_ratio",
    "scheduled_min",
    "hist_corridor_avg_min",
]
CATEGORICAL_FEATURES = ["origin_id", "dest_id", "mode_type", "weather"]
TARGET_COL = "actual_min"


def _compute_corridor_stats(train_df: pd.DataFrame) -> dict:
    """Compute historical mean duration per (origin, dest, mode_type) on train split only."""
    global_mean = float(train_df[TARGET_COL].mean())
    grouped = train_df.groupby(["origin_id", "dest_id", "mode_type"])[TARGET_COL].mean()
    corridor_map = {f"{k[0]}|{k[1]}|{k[2]}": round(float(v), 2) for k, v in grouped.items()}
    mode_grouped = train_df.groupby("mode_type")[TARGET_COL].mean()
    mode_map = {str(k): round(float(v), 2) for k, v in mode_grouped.items()}
    return {
        "global_mean": round(global_mean, 2),
        "by_corridor_mode": corridor_map,
        "by_mode": mode_map,
    }


def _attach_corridor_avg(df: pd.DataFrame, stats: dict) -> pd.DataFrame:
    out = df.copy()
    keys = out["origin_id"] + "|" + out["dest_id"] + "|" + out["mode_type"]
    fallback = out["mode_type"].map(stats["by_mode"]).fillna(stats["global_mean"])
    out["hist_corridor_avg_min"] = keys.map(stats["by_corridor_mode"]).fillna(fallback)
    return out


def _clean_feature_label(raw_name: str) -> str:
    name = raw_name.replace("num__", "").replace("cat__", "")
    mapping = {
        "distance_km": "Travel Distance (km)",
        "departure_hour": "Departure Hour",
        "day_of_week": "Day of Week",
        "is_weekend": "Weekend Flag",
        "traffic_index": "Traffic Index",
        "transfers": "Number of Transfers",
        "bus_ratio": "Bus Share Ratio",
        "scheduled_min": "Scheduled Duration",
        "hist_corridor_avg_min": "Historical Corridor Avg",
    }
    if name in mapping:
        return mapping[name]
    return name.replace("_", " ").title()


def train_all_models(force_data: bool = False) -> dict:
    df = seed_historical_db(force=force_data)
    Config.ML_ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)

    train_df, test_df = train_test_split(df, test_size=0.2, random_state=42)
    stats = _compute_corridor_stats(train_df)
    train_df = _attach_corridor_avg(train_df, stats)
    test_df = _attach_corridor_avg(test_df, stats)

    X_train = train_df[NUMERIC_FEATURES + CATEGORICAL_FEATURES]
    y_train = train_df[TARGET_COL]
    X_test = test_df[NUMERIC_FEATURES + CATEGORICAL_FEATURES]
    y_test = test_df[TARGET_COL]

    preprocessor = ColumnTransformer(
        transformers=[
            ("num", StandardScaler(), NUMERIC_FEATURES),
            ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATEGORICAL_FEATURES),
        ]
    )

    model_specs = {
        "linear_regression": {
            "label": "Linear Regression (Baseline)",
            "estimator": LinearRegression(),
        },
        "random_forest": {
            "label": "Random Forest Regressor",
            "estimator": RandomForestRegressor(
                n_estimators=140,
                max_depth=16,
                min_samples_leaf=2,
                random_state=42,
                n_jobs=-1,
            ),
        },
        "xgboost": {
            "label": "XGBoost Regressor",
            "estimator": XGBRegressor(
                n_estimators=260,
                max_depth=6,
                learning_rate=0.06,
                subsample=0.85,
                colsample_bytree=0.85,
                random_state=42,
                n_jobs=4,
                verbosity=0,
            ),
        },
    }

    results = {}
    best_key = None
    best_rmse = float("inf")
    predictions_cache = {}
    feature_importances = {}

    for key, spec in model_specs.items():
        pipe = Pipeline([("prep", preprocessor), ("model", spec["estimator"])])
        pipe.fit(X_train, y_train)
        preds = pipe.predict(X_test)
        preds = np.clip(preds, 3.0, 240.0)

        mae = float(mean_absolute_error(y_test, preds))
        rmse = float(math.sqrt(mean_squared_error(y_test, preds)))
        r2 = float(r2_score(y_test, preds))

        results[key] = {
            "key": key,
            "label": spec["label"],
            "mae": round(mae, 2),
            "rmse": round(rmse, 2),
            "r2": round(r2, 4),
        }
        predictions_cache[key] = preds

        joblib.dump(pipe, Config.ML_ARTIFACTS_DIR / f"{key}.joblib")

        if hasattr(spec["estimator"], "feature_importances_"):
            raw_names = pipe.named_steps["prep"].get_feature_names_out()
            importances = spec["estimator"].feature_importances_
            # Aggregate one-hot categorical features back into parent groups
            agg = {}
            for rname, imp in zip(raw_names, importances):
                if rname.startswith("cat__"):
                    parent = rname.replace("cat__", "").split("_")[0]
                    if parent == "origin":
                        parent = "Origin Station"
                    elif parent == "dest":
                        parent = "Destination Station"
                    elif parent == "mode":
                        parent = "Transit Mode Type"
                    elif parent == "weather":
                        parent = "Weather Condition"
                    agg[parent] = agg.get(parent, 0.0) + float(imp)
                else:
                    label = _clean_feature_label(rname)
                    agg[label] = agg.get(label, 0.0) + float(imp)
            top = sorted(agg.items(), key=lambda x: x[1], reverse=True)[:10]
            feature_importances[key] = [
                {"feature": f, "importance": round(val * 100, 2)} for f, val in top
            ]

        if rmse < best_rmse:
            best_rmse = rmse
            best_key = key

    # Save corridor stats for inference
    joblib.dump(stats, Config.ML_ARTIFACTS_DIR / "corridor_stats.joblib")

    # Save representative actual vs predicted scatter sample from best model
    best_preds = predictions_cache[best_key]
    sample_idx = np.linspace(0, len(y_test) - 1, num=min(120, len(y_test)), dtype=int)
    scatter_sample = [
        {
            "actual": round(float(y_test.iloc[i]), 1),
            "predicted": round(float(best_preds[i]), 1),
            "scheduled": round(float(test_df["scheduled_min"].iloc[i]), 1),
            "mode": str(test_df["mode_type"].iloc[i]),
        }
        for i in sample_idx
    ]

    metrics = {
        "trained_at": datetime.now().isoformat(timespec="seconds"),
        "dataset_size": int(len(df)),
        "train_size": int(len(train_df)),
        "test_size": int(len(test_df)),
        "best_model": best_key,
        "best_model_label": results[best_key]["label"],
        "models": results,
        "feature_importances": feature_importances.get(best_key, []),
        "actual_vs_predicted": scatter_sample,
        "features_used": NUMERIC_FEATURES + CATEGORICAL_FEATURES,
    }

    with open(Config.METRICS_PATH, "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)

    return metrics


if __name__ == "__main__":
    summary = train_all_models(force_data=False)
    print(f"Trained {len(summary['models'])} models on {summary['dataset_size']} rows.")
    for m in summary["models"].values():
        print(f"  - {m['label']}: MAE={m['mae']}m | RMSE={m['rmse']}m | R²={m['r2']}")
    print(f"Best model: {summary['best_model_label']}")
