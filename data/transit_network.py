"""
Bengaluru Namma Metro & BMTC Bus multi-modal transit network seed data.

Coordinates are geographically accurate WGS84 (lat, lng) points representing
major hubs, metro stations, and bus stops across Bengaluru.
"""

from math import radians, sin, cos, sqrt, atan2


def haversine_km(lat1, lng1, lat2, lng2):
    """Calculate great-circle distance in kilometers between two coordinates."""
    r = 6371.0
    dlat = radians(lat2 - lat1)
    dlng = radians(lng2 - lng1)
    a = (
        sin(dlat / 2) ** 2
        + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlng / 2) ** 2
    )
    return 2 * r * atan2(sqrt(a), sqrt(1 - a))


# Stops & Stations: id, name, area, lat, lng, modes (list), has_parking, accessibility
STOPS = [
    # --- Central & CBD ---
    {"id": "MAJ", "name": "Majestic (Kempegowda)", "area": "Central", "lat": 12.9756, "lng": 77.5728, "modes": ["metro", "bus"], "hub": True},
    {"id": "VID", "name": "Vidhana Soudha", "area": "CBD", "lat": 12.9794, "lng": 77.5907, "modes": ["metro", "bus"], "hub": False},
    {"id": "CUB", "name": "Cubbon Park", "area": "CBD", "lat": 12.9809, "lng": 77.5975, "modes": ["metro"], "hub": False},
    {"id": "MGR", "name": "MG Road", "area": "CBD", "lat": 12.9756, "lng": 77.6066, "modes": ["metro", "bus"], "hub": True},
    {"id": "TRI", "name": "Trinity", "area": "CBD", "lat": 12.9729, "lng": 77.6170, "modes": ["metro"], "hub": False},
    {"id": "RCH", "name": "Richmond Circle", "area": "CBD", "lat": 12.9669, "lng": 77.5983, "modes": ["bus"], "hub": False},
    {"id": "SHN", "name": "Shantinagar", "area": "Central", "lat": 12.9556, "lng": 77.5944, "modes": ["bus"], "hub": False},

    # --- East (Purple Line + IT Corridor) ---
    {"id": "IND", "name": "Indiranagar", "area": "East", "lat": 12.9784, "lng": 77.6387, "modes": ["metro", "bus"], "hub": True},
    {"id": "DOM", "name": "Domlur", "area": "East", "lat": 12.9609, "lng": 77.6387, "modes": ["bus"], "hub": False},
    {"id": "BYP", "name": "Baiyappanahalli", "area": "East", "lat": 12.9908, "lng": 77.6525, "modes": ["metro", "bus"], "hub": True},
    {"id": "KRP", "name": "KR Puram", "area": "East", "lat": 12.9999, "lng": 77.6776, "modes": ["metro", "bus"], "hub": True},
    {"id": "HAL", "name": "HAL Airport", "area": "East", "lat": 12.9592, "lng": 77.6683, "modes": ["bus"], "hub": False},
    {"id": "MAR", "name": "Marathahalli", "area": "ORR East", "lat": 12.9569, "lng": 77.7011, "modes": ["bus"], "hub": True},
    {"id": "KDL", "name": "Kundalahalli", "area": "Whitefield", "lat": 12.9682, "lng": 77.7166, "modes": ["bus"], "hub": False},
    {"id": "HOD", "name": "Hoodi", "area": "Whitefield", "lat": 12.9896, "lng": 77.7158, "modes": ["metro"], "hub": False},
    {"id": "WFD", "name": "Whitefield (Kadugodi)", "area": "Whitefield", "lat": 12.9851, "lng": 77.7574, "modes": ["metro", "bus"], "hub": True},

    # --- West (Purple Line West) ---
    {"id": "VJN", "name": "Vijayanagar", "area": "West", "lat": 12.9708, "lng": 77.5374, "modes": ["metro", "bus"], "hub": False},
    {"id": "MYS", "name": "Mysuru Road", "area": "West", "lat": 12.9466, "lng": 77.5300, "modes": ["metro", "bus"], "hub": True},
    {"id": "KEN", "name": "Kengeri", "area": "West", "lat": 12.9080, "lng": 77.4765, "modes": ["metro", "bus"], "hub": False},

    # --- North (Green Line North + Airport Corridor) ---
    {"id": "MLW", "name": "Malleshwaram", "area": "North", "lat": 12.9985, "lng": 77.5680, "modes": ["metro", "bus"], "hub": False},
    {"id": "RAJ", "name": "Rajajinagar", "area": "North-West", "lat": 12.9982, "lng": 77.5529, "modes": ["metro", "bus"], "hub": False},
    {"id": "YPR", "name": "Yeshwanthpur", "area": "North-West", "lat": 13.0238, "lng": 77.5499, "modes": ["metro", "bus"], "hub": True},
    {"id": "NAG", "name": "Nagasandra", "area": "North-West", "lat": 13.0481, "lng": 77.5001, "modes": ["metro"], "hub": False},
    {"id": "MEK", "name": "Mekhri Circle", "area": "North", "lat": 13.0127, "lng": 77.5847, "modes": ["bus"], "hub": False},
    {"id": "HEB", "name": "Hebbal", "area": "North", "lat": 13.0358, "lng": 77.5970, "modes": ["bus"], "hub": True},
    {"id": "MTP", "name": "Manyata Tech Park", "area": "North", "lat": 13.0451, "lng": 77.6203, "modes": ["bus"], "hub": False},
    {"id": "YEL", "name": "Yelahanka", "area": "North", "lat": 13.1007, "lng": 77.5963, "modes": ["bus"], "hub": False},
    {"id": "KIA", "name": "Kempegowda Airport", "area": "Airport", "lat": 13.1986, "lng": 77.7066, "modes": ["bus"], "hub": True},

    # --- South (Green Line South + Yellow Line + Tech Hubs) ---
    {"id": "KRM", "name": "KR Market", "area": "South-Central", "lat": 12.9634, "lng": 77.5762, "modes": ["metro"], "hub": False},
    {"id": "LAL", "name": "Lalbagh", "area": "South", "lat": 12.9462, "lng": 77.5800, "modes": ["metro", "bus"], "hub": False},
    {"id": "JAY", "name": "Jayanagar", "area": "South", "lat": 12.9299, "lng": 77.5802, "modes": ["metro", "bus"], "hub": True},
    {"id": "RVR", "name": "RV Road", "area": "South", "lat": 12.9212, "lng": 77.5801, "modes": ["metro"], "hub": True},
    {"id": "BSK", "name": "Banashankari", "area": "South", "lat": 12.9152, "lng": 77.5736, "modes": ["metro", "bus"], "hub": True},
    {"id": "SKI", "name": "Silk Institute", "area": "South", "lat": 12.8617, "lng": 77.5299, "modes": ["metro"], "hub": False},
    {"id": "JYD", "name": "Jayadeva Hospital", "area": "South", "lat": 12.9165, "lng": 77.5997, "modes": ["metro", "bus"], "hub": True},
    {"id": "BTM", "name": "BTM Layout", "area": "South", "lat": 12.9166, "lng": 77.6101, "modes": ["metro", "bus"], "hub": True},
    {"id": "KOR", "name": "Koramangala", "area": "South-East", "lat": 12.9352, "lng": 77.6245, "modes": ["bus"], "hub": True},
    {"id": "SLK", "name": "Silk Board", "area": "ORR South", "lat": 12.9172, "lng": 77.6228, "modes": ["metro", "bus"], "hub": True},
    {"id": "HSR", "name": "HSR Layout", "area": "ORR South", "lat": 12.9121, "lng": 77.6446, "modes": ["metro", "bus"], "hub": True},
    {"id": "BLR", "name": "Bellandur", "area": "ORR East", "lat": 12.9304, "lng": 77.6784, "modes": ["bus"], "hub": False},
    {"id": "BGR", "name": "Bannerghatta Road", "area": "South", "lat": 12.8914, "lng": 77.5970, "modes": ["bus"], "hub": False},
    {"id": "KDG", "name": "Kudlu Gate", "area": "South-East", "lat": 12.8891, "lng": 77.6388, "modes": ["metro", "bus"], "hub": False},
    {"id": "ELC", "name": "Electronic City", "area": "South-East", "lat": 12.8452, "lng": 77.6602, "modes": ["metro", "bus"], "hub": True},
    {"id": "BMS", "name": "Bommasandra", "area": "South-East", "lat": 12.8161, "lng": 77.6902, "modes": ["metro"], "hub": False},
]

STOP_MAP = {s["id"]: s for s in STOPS}

# Transit lines with realistic speeds, headways, colors, and congestion profiles
LINES = [
    {
        "id": "M-PURPLE",
        "code": "Purple",
        "name": "Namma Metro Purple Line",
        "mode": "metro",
        "bus_type": None,
        "color": "#7c3aed",
        "avg_speed_kmh": 34.0,
        "headway_peak_min": 5,
        "headway_offpeak_min": 9,
        "traffic_sensitivity": 0.05,
        "stops": ["KEN", "MYS", "VJN", "MAJ", "VID", "CUB", "MGR", "TRI", "IND", "BYP", "KRP", "HOD", "WFD"],
    },
    {
        "id": "M-GREEN",
        "code": "Green",
        "name": "Namma Metro Green Line",
        "mode": "metro",
        "bus_type": None,
        "color": "#16a34a",
        "avg_speed_kmh": 33.0,
        "headway_peak_min": 5,
        "headway_offpeak_min": 10,
        "traffic_sensitivity": 0.05,
        "stops": ["NAG", "YPR", "RAJ", "MLW", "MAJ", "KRM", "LAL", "JAY", "RVR", "BSK", "SKI"],
    },
    {
        "id": "M-YELLOW",
        "code": "Yellow",
        "name": "Namma Metro Yellow Line",
        "mode": "metro",
        "bus_type": None,
        "color": "#d97706",
        "avg_speed_kmh": 35.0,
        "headway_peak_min": 7,
        "headway_offpeak_min": 12,
        "traffic_sensitivity": 0.05,
        "stops": ["RVR", "JYD", "BTM", "SLK", "HSR", "KDG", "ELC", "BMS"],
    },
    {
        "id": "B-500D",
        "code": "500-D",
        "name": "BMTC Vajra AC 500-D (ORR)",
        "mode": "bus",
        "bus_type": "ac",
        "color": "#0284c7",
        "avg_speed_kmh": 21.0,
        "headway_peak_min": 8,
        "headway_offpeak_min": 15,
        "traffic_sensitivity": 1.25,
        "stops": ["HEB", "MTP", "KRP", "MAR", "BLR", "HSR", "SLK", "BTM", "JYD", "BSK"],
    },
    {
        "id": "B-335E",
        "code": "335-E",
        "name": "BMTC 335-E (Majestic–Whitefield)",
        "mode": "bus",
        "bus_type": "ordinary",
        "color": "#ea580c",
        "avg_speed_kmh": 18.5,
        "headway_peak_min": 7,
        "headway_offpeak_min": 14,
        "traffic_sensitivity": 1.15,
        "stops": ["MAJ", "RCH", "MGR", "IND", "DOM", "HAL", "MAR", "KDL", "WFD"],
    },
    {
        "id": "B-356C",
        "code": "356-C",
        "name": "BMTC 356-C (Majestic–E-City)",
        "mode": "bus",
        "bus_type": "ordinary",
        "color": "#dc2626",
        "avg_speed_kmh": 19.5,
        "headway_peak_min": 9,
        "headway_offpeak_min": 16,
        "traffic_sensitivity": 1.20,
        "stops": ["MAJ", "LAL", "SHN", "KOR", "SLK", "KDG", "ELC"],
    },
    {
        "id": "B-KIA7",
        "code": "KIA-7",
        "name": "BMTC Vajra AC KIA-7 (Airport)",
        "mode": "bus",
        "bus_type": "ac",
        "color": "#0891b2",
        "avg_speed_kmh": 30.0,
        "headway_peak_min": 12,
        "headway_offpeak_min": 20,
        "traffic_sensitivity": 0.90,
        "stops": ["MAJ", "MEK", "HEB", "YEL", "KIA"],
    },
    {
        "id": "B-KIA8",
        "code": "KIA-8",
        "name": "BMTC Vajra AC KIA-8 (Airport–E-City)",
        "mode": "bus",
        "bus_type": "ac",
        "color": "#4f46e5",
        "avg_speed_kmh": 27.0,
        "headway_peak_min": 18,
        "headway_offpeak_min": 28,
        "traffic_sensitivity": 1.10,
        "stops": ["KIA", "MTP", "KRP", "MAR", "BLR", "SLK", "ELC"],
    },
    {
        "id": "B-G4",
        "code": "G-4",
        "name": "BMTC G-4 (MG Rd–Bannerghatta)",
        "mode": "bus",
        "bus_type": "ordinary",
        "color": "#db2777",
        "avg_speed_kmh": 18.0,
        "headway_peak_min": 10,
        "headway_offpeak_min": 16,
        "traffic_sensitivity": 1.05,
        "stops": ["MGR", "RCH", "SHN", "KOR", "JAY", "JYD", "BTM", "BGR"],
    },
    {
        "id": "B-201R",
        "code": "201-R",
        "name": "BMTC 201-R (Yeshwanthpur–HSR)",
        "mode": "bus",
        "bus_type": "ordinary",
        "color": "#ca8a04",
        "avg_speed_kmh": 19.0,
        "headway_peak_min": 11,
        "headway_offpeak_min": 18,
        "traffic_sensitivity": 1.05,
        "stops": ["YPR", "MLW", "MEK", "VID", "MGR", "DOM", "KOR", "HSR"],
    },
    {
        "id": "B-401K",
        "code": "401-K",
        "name": "BMTC 401-K (Yelahanka–Kengeri)",
        "mode": "bus",
        "bus_type": "ordinary",
        "color": "#65a30d",
        "avg_speed_kmh": 22.0,
        "headway_peak_min": 12,
        "headway_offpeak_min": 20,
        "traffic_sensitivity": 0.95,
        "stops": ["YEL", "HEB", "YPR", "RAJ", "VJN", "MYS", "KEN"],
    },
]

LINE_MAP = {line["id"]: line for line in LINES}

# Extra road/corridor congestion hotspots (multiplier added during peak hours)
CONGESTION_HOTSPOTS = {
    "SLK": 0.55,  # Silk Board infamous bottleneck
    "MAR": 0.45,  # Marathahalli bridge
    "KRP": 0.42,  # KR Puram / Tin Factory
    "HEB": 0.40,  # Hebbal flyover
    "BLR": 0.35,  # Bellandur ORR
    "HSR": 0.30,  # HSR Agara junction
    "MGR": 0.25,  # CBD
    "MAJ": 0.28,  # Majestic bus terminus
    "KOR": 0.25,  # Koramangala Sony World
    "BYP": 0.24,  # Baiyappanahalli
    "DOM": 0.22,  # Domlur
    "BTM": 0.26,  # BTM junction
    "MTP": 0.30,  # Manyata
}

# Explicit walking transfer connectors between nearby distinct stops/stations
WALKING_TRANSFERS = [
    ("VID", "RCH"),
    ("MGR", "RCH"),
    ("IND", "DOM"),
    ("BTM", "JYD"),
    ("JAY", "RVR"),
    ("BTM", "SLK"),
    ("KOR", "DOM"),
    ("KOR", "SHN"),
    ("MLW", "MEK"),
    ("RVR", "BSK"),
    ("KRP", "BYP"),
    ("MAJ", "KRM"),
    ("CUB", "VID"),
    ("MGR", "CUB"),
    ("TRI", "MGR"),
]


def build_edges():
    """Generate bidirectional transit and walking edges with road-adjusted distances."""
    edges = []
    # Transit edges along each line
    for line in LINES:
        stops = line["stops"]
        road_factor = 1.18 if line["mode"] == "bus" else 1.10
        for i in range(len(stops) - 1):
            a, b = stops[i], stops[i + 1]
            sa, sb = STOP_MAP[a], STOP_MAP[b]
            dist_km = round(max(0.6, haversine_km(sa["lat"], sa["lng"], sb["lat"], sb["lng"]) * road_factor), 2)
            base_time_min = round((dist_km / line["avg_speed_kmh"]) * 60.0 + (0.7 if line["mode"] == "metro" else 1.1), 2)
            hotspot = max(CONGESTION_HOTSPOTS.get(a, 0.0), CONGESTION_HOTSPOTS.get(b, 0.0))

            for u, v in ((a, b), (b, a)):
                edges.append({
                    "from_stop": u,
                    "to_stop": v,
                    "line_id": line["id"],
                    "mode": line["mode"],
                    "bus_type": line["bus_type"],
                    "distance_km": dist_km,
                    "base_time_min": base_time_min,
                    "hotspot_factor": hotspot if line["mode"] == "bus" else 0.0,
                })

    # Explicit walking connectors (plus any pair within 1.15 km? Keep curated + short)
    seen = set()
    for a, b in WALKING_TRANSFERS:
        key = tuple(sorted((a, b)))
        if key in seen:
            continue
        seen.add(key)
        sa, sb = STOP_MAP[a], STOP_MAP[b]
        walk_km = round(max(0.25, haversine_km(sa["lat"], sa["lng"], sb["lat"], sb["lng"]) * 1.25), 2)
        if walk_km > 2.8:
            continue
        walk_min = round((walk_km / 4.6) * 60.0, 2)
        for u, v in ((a, b), (b, a)):
            edges.append({
                "from_stop": u,
                "to_stop": v,
                "line_id": "WALK",
                "mode": "walk",
                "bus_type": None,
                "distance_km": walk_km,
                "base_time_min": walk_min,
                "hotspot_factor": 0.0,
            })

    return edges


EDGES = build_edges()
