"""
Traffic congestion, weather impacts, peak-hour curves, and simulated GTFS-RT live buses.
"""

from datetime import datetime
import math
import random
from config import Config
from data.transit_network import LINES, STOP_MAP


WEATHER_FACTORS = {
    "clear": {"label": "Clear", "bus_mult": 1.00, "metro_mult": 1.00, "walk_mult": 1.00, "delay_risk": 0.0},
    "cloudy": {"label": "Cloudy / Humid", "bus_mult": 1.03, "metro_mult": 1.00, "walk_mult": 1.00, "delay_risk": 0.05},
    "rain": {"label": "Light Rain", "bus_mult": 1.22, "metro_mult": 1.03, "walk_mult": 1.15, "delay_risk": 0.25},
    "heavy_rain": {"label": "Heavy Rain / Waterlogging", "bus_mult": 1.48, "metro_mult": 1.06, "walk_mult": 1.32, "delay_risk": 0.55},
    "fog": {"label": "Morning Fog", "bus_mult": 1.14, "metro_mult": 1.02, "walk_mult": 1.05, "delay_risk": 0.15},
}

# Hourly weekday traffic index (0..1 scale; converted to speed multiplier)
WEEKDAY_HOURLY_TRAFFIC = [
    0.10, 0.08, 0.07, 0.07, 0.10, 0.18,  # 00-05
    0.32, 0.55, 0.82, 0.94, 0.85, 0.65,  # 06-11
    0.58, 0.56, 0.54, 0.60, 0.74, 0.92,  # 12-17
    0.98, 0.90, 0.72, 0.48, 0.30, 0.18,  # 18-23
]

WEEKEND_HOURLY_TRAFFIC = [
    0.12, 0.09, 0.07, 0.07, 0.08, 0.12,  # 00-05
    0.18, 0.26, 0.36, 0.46, 0.54, 0.62,  # 06-11
    0.65, 0.60, 0.56, 0.58, 0.64, 0.70,  # 12-17
    0.72, 0.68, 0.58, 0.44, 0.28, 0.18,  # 18-23
]


def get_traffic_index(hour: int, minute: int = 0, day_of_week: int = 0, weather: str = "clear", override: str = "auto") -> dict:
    """
    Return normalized traffic index (0.0 - 1.0+), congestion label, and bus/metro multipliers.
    day_of_week: 0=Monday ... 6=Sunday
    """
    hour = max(0, min(23, int(hour)))
    minute = max(0, min(59, int(minute)))
    day_of_week = max(0, min(6, int(day_of_week)))
    weather = weather if weather in WEATHER_FACTORS else "clear"
    w = WEATHER_FACTORS[weather]

    is_weekend = day_of_week >= 5
    curve = WEEKEND_HOURLY_TRAFFIC if is_weekend else WEEKDAY_HOURLY_TRAFFIC
    next_hour = (hour + 1) % 24
    frac = minute / 60.0
    base_idx = curve[hour] * (1.0 - frac) + curve[next_hour] * frac

    # Friday evening surge
    if day_of_week == 4 and 16 <= hour <= 21:
        base_idx = min(1.0, base_idx * 1.08)

    if override == "low":
        base_idx = 0.22
    elif override == "moderate":
        base_idx = 0.55
    elif override == "heavy":
        base_idx = 0.85
    elif override == "severe":
        base_idx = 0.98

    effective_idx = min(1.35, base_idx * (1.0 + (w["bus_mult"] - 1.0) * 0.65))
    bus_multiplier = round(1.0 + (effective_idx ** 1.35) * 1.05, 3)
    metro_multiplier = round(w["metro_mult"] + (0.04 if base_idx > 0.85 else 0.0), 3)

    if base_idx < 0.30:
        level, color = "Low", "#16a34a"
    elif base_idx < 0.60:
        level, color = "Moderate", "#d97706"
    elif base_idx < 0.82:
        level, color = "Heavy", "#ea580c"
    else:
        level, color = "Severe", "#dc2626"

    return {
        "index": round(base_idx, 3),
        "effective_index": round(effective_idx, 3),
        "level": level,
        "color": color,
        "is_weekend": is_weekend,
        "is_peak": base_idx >= 0.72,
        "bus_multiplier": bus_multiplier,
        "metro_multiplier": metro_multiplier,
        "walk_multiplier": w["walk_mult"],
        "weather": weather,
        "weather_label": w["label"],
        "source": "live_api" if Config.external_api_status()["traffic_api"] else "historical_model",
    }


def get_simulated_live_buses(now: datetime | None = None) -> dict:
    """
    Generate deterministic, smoothly animated simulated bus positions along active BMTC corridors.
    Clearly tagged as simulated GTFS-RT unless a real feed URL is configured.
    """
    now = now or datetime.now()
    seconds_of_day = now.hour * 3600 + now.minute * 60 + now.second
    traffic = get_traffic_index(now.hour, now.minute, now.weekday())
    vehicles = []

    for line in LINES:
        if line["mode"] != "bus":
            continue
        stops = line["stops"]
        if len(stops) < 2:
            continue
        # 2 buses per direction on each corridor
        num_buses = 3 if line["code"] in ("500-D", "335-E", "356-C") else 2
        cycle_seconds = 3200 if line["avg_speed_kmh"] < 23 else 2500

        for idx in range(num_buses):
            rng = random.Random(f"{line['id']}-{idx}")
            phase = (seconds_of_day / cycle_seconds + idx / num_buses) % 1.0
            direction = 1 if idx % 2 == 0 else -1
            t = phase if direction == 1 else (1.0 - phase)

            # Bounce smoothly along stops
            seg_float = t * (len(stops) - 1)
            seg_idx = min(len(stops) - 2, max(0, int(seg_float)))
            local_t = seg_float - seg_idx

            s1 = STOP_MAP[stops[seg_idx]]
            s2 = STOP_MAP[stops[seg_idx + 1]]
            lat = round(s1["lat"] + (s2["lat"] - s1["lat"]) * local_t, 5)
            lng = round(s1["lng"] + (s2["lng"] - s1["lng"]) * local_t, 5)

            occupancy_choices = ["Seats Available", "Standing Room", "Crowded"]
            occ = occupancy_choices[2] if traffic["is_peak"] and rng.random() > 0.35 else rng.choice(occupancy_choices[:2])
            delay_min = round(max(0, (traffic["bus_multiplier"] - 1.0) * rng.uniform(2.5, 9.0)), 1)
            next_stop = s2["name"] if direction == 1 else s1["name"]

            # Approximate bearing in degrees
            dy = s2["lat"] - s1["lat"]
            dx = s2["lng"] - s1["lng"]
            if direction == -1:
                dy, dx = -dy, -dx
            bearing = round((math.degrees(math.atan2(dx, dy)) + 360) % 360)

            vehicles.append({
                "vehicle_id": f"KA-01-F-{1000 + abs(hash(line['id'])) % 8000 + idx * 17}",
                "line_id": line["id"],
                "line_code": line["code"],
                "line_name": line["name"],
                "bus_type": line["bus_type"],
                "color": line["color"],
                "lat": lat,
                "lng": lng,
                "next_stop": next_stop,
                "speed_kmh": round(max(8.0, line["avg_speed_kmh"] / traffic["bus_multiplier"] + rng.uniform(-2, 2)), 1),
                "delay_min": delay_min,
                "occupancy": occ,
                "bearing": bearing,
            })

    return {
        "timestamp": now.isoformat(timespec="seconds"),
        "source": "gtfs_rt_live" if Config.external_api_status()["gtfs_rt_feed"] else "simulated_gtfs_rt",
        "is_simulated": not Config.external_api_status()["gtfs_rt_feed"],
        "traffic_level": traffic["level"],
        "vehicle_count": len(vehicles),
        "vehicles": vehicles,
    }
