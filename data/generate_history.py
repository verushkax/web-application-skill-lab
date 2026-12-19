"""
Generate a realistic historical transportation commute dataset calibrated to
Bengaluru's Namma Metro and BMTC Bus corridors, peak-hour congestion, weather,
and transfer delays. Saves to CSV and seeds SQLite `historical_commutes`.
"""

import random
from datetime import datetime, timedelta
import pandas as pd
from config import Config
from data.transit_network import STOPS, haversine_km
from database.db import get_connection, init_db
from services.fare_calc import bus_fare_inr, metro_fare_inr
from services.traffic import WEATHER_FACTORS, get_traffic_index


# Representative real-world commute corridors
POPULAR_CORRIDORS = [
    ("MAJ", "WFD"), ("MGR", "WFD"), ("IND", "WFD"), ("IND", "ELC"),
    ("KOR", "WFD"), ("KOR", "ELC"), ("KOR", "HEB"), ("MGR", "ELC"),
    ("HEB", "SLK"), ("HEB", "ELC"), ("KIA", "MAJ"), ("KIA", "ELC"),
    ("KIA", "IND"), ("YPR", "ELC"), ("YPR", "WFD"), ("BSK", "WFD"),
    ("JAY", "MGR"), ("HSR", "MGR"), ("HSR", "WFD"), ("BLR", "IND"),
    ("MAR", "MAJ"), ("MTP", "SLK"), ("MTP", "ELC"), ("KEN", "MGR"),
    ("NAG", "JAY"), ("BTM", "IND"), ("BTM", "WFD"), ("SLK", "MAJ"),
    ("KRP", "ELC"), ("DOM", "MGR"), ("VJN", "IND"), ("RAJ", "SLK"),
]


def generate_historical_dataset(num_records: int = 8500, seed: int = 42) -> pd.DataFrame:
    rng = random.Random(seed)
    stop_lookup = {s["id"]: s for s in STOPS}
    weather_choices = list(WEATHER_FACTORS.keys())
    weather_weights = [0.58, 0.22, 0.11, 0.04, 0.05]

    rows = []
    start_date = datetime(2026, 6, 1)

    for i in range(num_records):
        if rng.random() < 0.72:
            o_id, d_id = rng.choice(POPULAR_CORRIDORS)
            if rng.random() < 0.5:
                o_id, d_id = d_id, o_id
        else:
            o_stop, d_stop = rng.sample(STOPS, 2)
            o_id, d_id = o_stop["id"], d_stop["id"]

        s1, s2 = stop_lookup[o_id], stop_lookup[d_id]
        straight_km = max(1.2, haversine_km(s1["lat"], s1["lng"], s2["lat"], s2["lng"]))

        day_offset = rng.randint(0, 180)
        rec_date = start_date + timedelta(days=day_offset)
        day_of_week = rec_date.weekday()
        is_weekend = int(day_of_week >= 5)

        # Peak-heavy realistic departure distribution
        if rng.random() < 0.58 and not is_weekend:
            hour = rng.choice([8, 9, 10, 17, 18, 19, 20])
        else:
            hour = rng.randint(6, 22)
        minute = rng.choice([0, 15, 30, 45])

        weather = rng.choices(weather_choices, weights=weather_weights, k=1)[0]
        traffic = get_traffic_index(hour, minute, day_of_week, weather=weather)

        # Choose mode realistically
        both_metro = ("metro" in s1["modes"]) and ("metro" in s2["modes"])
        either_metro = ("metro" in s1["modes"]) or ("metro" in s2["modes"])
        if both_metro:
            mode_type = rng.choices(["metro_only", "bus_only", "combined"], weights=[0.48, 0.24, 0.28], k=1)[0]
        elif either_metro:
            mode_type = rng.choices(["combined", "bus_only"], weights=[0.55, 0.45], k=1)[0]
        else:
            mode_type = "bus_only"

        if mode_type == "metro_only":
            distance_km = round(straight_km * rng.uniform(1.08, 1.24), 2)
            bus_ratio = 0.0
            transfers = rng.choices([0, 1], weights=[0.65, 0.35], k=1)[0]
            base_speed = 33.5
            wait_min = rng.uniform(2.5, 6.0)
            fare = metro_fare_inr(distance_km)
        elif mode_type == "bus_only":
            distance_km = round(straight_km * rng.uniform(1.16, 1.38), 2)
            bus_ratio = 1.0
            transfers = rng.choices([0, 1, 2], weights=[0.52, 0.38, 0.10], k=1)[0]
            is_ac = distance_km > 12 and rng.random() < 0.45
            base_speed = 23.0 if is_ac else 19.0
            wait_min = rng.uniform(4.5, 11.0)
            fare = bus_fare_inr(distance_km, "ac" if is_ac else "ordinary")
        else:
            distance_km = round(straight_km * rng.uniform(1.12, 1.32), 2)
            bus_ratio = round(rng.uniform(0.25, 0.65), 3)
            transfers = rng.choices([1, 2], weights=[0.74, 0.26], k=1)[0]
            base_speed = 33.5 * (1 - bus_ratio) + 20.5 * bus_ratio
            wait_min = rng.uniform(5.0, 10.5)
            fare = metro_fare_inr(distance_km * (1 - bus_ratio)) + bus_fare_inr(distance_km * bus_ratio, "ordinary")

        scheduled_in_veh = (distance_km / base_speed) * 60.0
        transfer_pen = transfers * (3.8 + rng.uniform(0.8, 3.0))
        scheduled_min = round(scheduled_in_veh + wait_min + transfer_pen, 1)

        # Realistic non-linear traffic + weather + bottleneck delay physics
        hotspot_hit = 1.0 if any(x in (o_id, d_id) for x in ("SLK", "MAR", "KRP", "HEB", "BLR", "HSR")) else 0.0
        bus_congestion_delay = (
            scheduled_in_veh
            * bus_ratio
            * ((traffic["effective_index"] ** 1.42) * 0.72 + hotspot_hit * traffic["effective_index"] * 0.26)
        )
        metro_crowding_delay = (
            scheduled_in_veh * (1 - bus_ratio) * (0.04 if traffic["is_peak"] else 0.01)
            + (1.2 if weather == "heavy_rain" else 0.0)
        )
        weather_extra = (
            WEATHER_FACTORS[weather]["delay_risk"]
            * (bus_ratio * 10.5 + transfers * 2.2)
            * (0.6 + traffic["index"] * 0.6)
        )
        noise = rng.gauss(0, 1.6 + bus_ratio * 2.4 + transfers * 0.7)
        delay_min = max(-2.5, bus_congestion_delay + metro_crowding_delay + weather_extra + noise)
        actual_min = round(max(scheduled_min * 0.88, scheduled_min + delay_min), 1)
        delay_min = round(actual_min - scheduled_min, 1)

        rows.append({
            "origin_id": o_id,
            "dest_id": d_id,
            "mode_type": mode_type,
            "distance_km": distance_km,
            "departure_hour": hour,
            "day_of_week": day_of_week,
            "is_weekend": is_weekend,
            "traffic_index": round(traffic["effective_index"], 3),
            "weather": weather,
            "transfers": transfers,
            "bus_ratio": bus_ratio,
            "scheduled_min": scheduled_min,
            "actual_min": actual_min,
            "delay_min": delay_min,
            "fare_inr": round(fare, 2),
            "recorded_date": rec_date.strftime("%Y-%m-%d"),
        })

    df = pd.DataFrame(rows)
    Config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(Config.HISTORICAL_CSV_PATH, index=False)
    return df


def seed_historical_db(force: bool = False) -> pd.DataFrame:
    init_db()
    conn = get_connection()
    count = conn.execute("SELECT COUNT(*) FROM historical_commutes").fetchone()[0]
    if count >= 5000 and not force and Config.HISTORICAL_CSV_PATH.exists():
        conn.close()
        return pd.read_csv(Config.HISTORICAL_CSV_PATH)

    df = generate_historical_dataset()
    conn.execute("DELETE FROM historical_commutes")
    conn.executemany(
        """
        INSERT INTO historical_commutes (
            origin_id, dest_id, mode_type, distance_km, departure_hour,
            day_of_week, is_weekend, traffic_index, weather, transfers,
            bus_ratio, scheduled_min, actual_min, delay_min, fare_inr, recorded_date
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        df.itertuples(index=False, name=None),
    )
    conn.commit()
    conn.close()
    return df


if __name__ == "__main__":
    data = seed_historical_db(force=True)
    print(f"Generated and seeded {len(data)} historical commute records -> {Config.HISTORICAL_CSV_PATH}")
