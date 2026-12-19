"""
Analytics service computing peak-hour curves, historical patterns, and CO2 insights
from SQLite historical_commutes and calibrated transit curves.
"""

from database.db import get_connection
from config import Config
from services.traffic import WEEKDAY_HOURLY_TRAFFIC, WEEKEND_HOURLY_TRAFFIC


DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def get_peak_hour_analysis() -> dict:
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT departure_hour, mode_type,
               ROUND(AVG(actual_min), 1) AS avg_actual,
               ROUND(AVG(scheduled_min), 1) AS avg_scheduled,
               ROUND(AVG(delay_min), 1) AS avg_delay,
               ROUND(AVG(traffic_index), 3) AS avg_traffic,
               COUNT(*) AS trips
        FROM historical_commutes
        GROUP BY departure_hour, mode_type
        ORDER BY departure_hour ASC
        """
    ).fetchall()
    conn.close()

    hours = list(range(6, 23))
    by_mode = {"bus_only": {}, "metro_only": {}, "combined": {}}
    delay_by_mode = {"bus_only": {}, "metro_only": {}, "combined": {}}
    traffic_by_hour = {}

    for r in rows:
        h = r["departure_hour"]
        m = r["mode_type"]
        if m in by_mode:
            by_mode[m][h] = r["avg_actual"]
            delay_by_mode[m][h] = r["avg_delay"]
        traffic_by_hour[h] = r["avg_traffic"]

    return {
        "labels": [f"{h:02d}:00" for h in hours],
        "hours": hours,
        "duration_min": {
            "bus_only": [by_mode["bus_only"].get(h, 0) for h in hours],
            "metro_only": [by_mode["metro_only"].get(h, 0) for h in hours],
            "combined": [by_mode["combined"].get(h, 0) for h in hours],
        },
        "avg_delay_min": {
            "bus_only": [delay_by_mode["bus_only"].get(h, 0) for h in hours],
            "metro_only": [delay_by_mode["metro_only"].get(h, 0) for h in hours],
            "combined": [delay_by_mode["combined"].get(h, 0) for h in hours],
        },
        "weekday_traffic_pct": [round(WEEKDAY_HOURLY_TRAFFIC[h] * 100, 1) for h in hours],
        "weekend_traffic_pct": [round(WEEKEND_HOURLY_TRAFFIC[h] * 100, 1) for h in hours],
        "best_offpeak_windows": [
            {"window": "06:00 – 07:30", "reason": "Lowest road congestion; fast bus & empty metro"},
            {"window": "12:00 – 15:30", "reason": "Midday lull; ~28% shorter bus commutes vs peak"},
            {"window": "21:00 – 22:30", "reason": "Post-peak clearance; minimal delay variance"},
        ],
    }


def get_historical_summary() -> dict:
    conn = get_connection()

    totals = conn.execute(
        """
        SELECT COUNT(*) AS total_trips,
               ROUND(AVG(actual_min), 1) AS avg_duration,
               ROUND(AVG(delay_min), 1) AS avg_delay,
               ROUND(AVG(fare_inr), 1) AS avg_fare,
               ROUND(AVG(distance_km), 1) AS avg_distance
        FROM historical_commutes
        """
    ).fetchone()

    by_day = conn.execute(
        """
        SELECT day_of_week,
               ROUND(AVG(actual_min), 1) AS avg_duration,
               ROUND(AVG(delay_min), 1) AS avg_delay,
               COUNT(*) AS trips
        FROM historical_commutes
        GROUP BY day_of_week
        ORDER BY day_of_week ASC
        """
    ).fetchall()

    by_mode = conn.execute(
        """
        SELECT mode_type,
               ROUND(AVG(actual_min), 1) AS avg_duration,
               ROUND(AVG(scheduled_min), 1) AS avg_scheduled,
               ROUND(AVG(delay_min), 1) AS avg_delay,
               ROUND(AVG(fare_inr), 1) AS avg_fare,
               ROUND(AVG(distance_km), 1) AS avg_distance,
               COUNT(*) AS trips
        FROM historical_commutes
        GROUP BY mode_type
        """
    ).fetchall()

    by_weather = conn.execute(
        """
        SELECT weather,
               ROUND(AVG(delay_min), 1) AS avg_delay,
               ROUND(AVG(actual_min), 1) AS avg_duration,
               COUNT(*) AS trips
        FROM historical_commutes
        GROUP BY weather
        ORDER BY avg_delay ASC
        """
    ).fetchall()

    monthly = conn.execute(
        """
        SELECT SUBSTR(recorded_date, 1, 7) AS month,
               ROUND(AVG(actual_min), 1) AS avg_duration,
               ROUND(AVG(delay_min), 1) AS avg_delay,
               COUNT(*) AS trips
        FROM historical_commutes
        GROUP BY month
        ORDER BY month ASC
        """
    ).fetchall()

    top_corridors = conn.execute(
        """
        SELECT origin_id, dest_id,
               ROUND(AVG(actual_min), 1) AS avg_duration,
               ROUND(AVG(delay_min), 1) AS avg_delay,
               ROUND(AVG(distance_km), 1) AS avg_distance,
               COUNT(*) AS trips
        FROM historical_commutes
        GROUP BY origin_id, dest_id
        HAVING trips >= 15
        ORDER BY avg_delay DESC
        LIMIT 8
        """
    ).fetchall()

    conn.close()

    # Standard 15 km CO2 comparison
    sample_km = 15.0
    emissions_comparison = [
        {"mode": "Private Car (Petrol)", "co2_g": round(sample_km * Config.CO2_CAR_G_PER_KM, 0)},
        {"mode": "Auto-Rickshaw", "co2_g": round(sample_km * Config.CO2_AUTO_G_PER_KM, 0)},
        {"mode": "Motorbike", "co2_g": round(sample_km * Config.CO2_MOTORBIKE_G_PER_KM, 0)},
        {"mode": "BMTC Bus", "co2_g": round(sample_km * Config.CO2_BUS_G_PER_KM, 0)},
        {"mode": "Bus + Metro", "co2_g": round(sample_km * (0.4 * Config.CO2_BUS_G_PER_KM + 0.6 * Config.CO2_METRO_G_PER_KM), 0)},
        {"mode": "Namma Metro", "co2_g": round(sample_km * Config.CO2_METRO_G_PER_KM, 0)},
    ]

    return {
        "totals": dict(totals),
        "by_day": [
            {
                "day": DAY_NAMES[r["day_of_week"]],
                "avg_duration": r["avg_duration"],
                "avg_delay": r["avg_delay"],
                "trips": r["trips"],
            }
            for r in by_day
        ],
        "by_mode": [dict(r) for r in by_mode],
        "by_weather": [dict(r) for r in by_weather],
        "monthly_trend": [dict(r) for r in monthly],
        "delay_prone_corridors": [dict(r) for r in top_corridors],
        "emissions_15km": emissions_comparison,
    }
