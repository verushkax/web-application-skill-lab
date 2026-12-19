import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-local-only-change-in-production")
    DEBUG = os.getenv("FLASK_DEBUG", "false").lower() == "true"
    PORT = int(os.getenv("PORT", "5001"))

    DATABASE_PATH = BASE_DIR / "database" / "commute.db"
    DATA_DIR = BASE_DIR / "data"
    HISTORICAL_CSV_PATH = DATA_DIR / "historical_commutes.csv"
    ML_ARTIFACTS_DIR = BASE_DIR / "ml" / "artifacts"
    METRICS_PATH = ML_ARTIFACTS_DIR / "metrics.json"

    OPENWEATHER_API_KEY = os.getenv("OPENWEATHER_API_KEY", "").strip()
    TRAFFIC_API_KEY = os.getenv("TRAFFIC_API_KEY", "").strip()
    GTFS_RT_FEED_URL = os.getenv("GTFS_RT_FEED_URL", "").strip()

    DEFAULT_CITY = os.getenv("DEFAULT_CITY", "Bengaluru")
    DEFAULT_LAT = float(os.getenv("DEFAULT_LAT", "12.9716"))
    DEFAULT_LNG = float(os.getenv("DEFAULT_LNG", "77.5946"))

    # Geographic bounds for Bengaluru metro region validation
    LAT_MIN, LAT_MAX = 12.75, 13.25
    LNG_MIN, LNG_MAX = 77.38, 77.88

    # Physical & emission constants
    WALKING_SPEED_KMH = 4.6
    CO2_CAR_G_PER_KM = 171.0
    CO2_AUTO_G_PER_KM = 98.0
    CO2_MOTORBIKE_G_PER_KM = 82.0
    CO2_BUS_G_PER_KM = 68.0
    CO2_METRO_G_PER_KM = 22.0
    CO2_WALK_G_PER_KM = 0.0

    @classmethod
    def external_api_status(cls):
        def _is_configured(val):
            return bool(val) and not val.startswith("your_")

        return {
            "weather_api": _is_configured(cls.OPENWEATHER_API_KEY),
            "traffic_api": _is_configured(cls.TRAFFIC_API_KEY),
            "gtfs_rt_feed": _is_configured(cls.GTFS_RT_FEED_URL),
        }
