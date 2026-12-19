"""
SQLite database layer for transit network metadata, historical commutes, and saved trips.
"""

import json
import sqlite3
from datetime import datetime
from config import Config
from data.transit_network import STOPS, LINES, EDGES


def get_connection():
    Config.DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(Config.DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_connection()
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS stops (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            area TEXT NOT NULL,
            lat REAL NOT NULL,
            lng REAL NOT NULL,
            modes_json TEXT NOT NULL,
            is_hub INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS lines (
            id TEXT PRIMARY KEY,
            code TEXT NOT NULL,
            name TEXT NOT NULL,
            mode TEXT NOT NULL,
            bus_type TEXT,
            color TEXT NOT NULL,
            avg_speed_kmh REAL NOT NULL,
            headway_peak_min INTEGER NOT NULL,
            headway_offpeak_min INTEGER NOT NULL,
            traffic_sensitivity REAL NOT NULL,
            stops_json TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS edges (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            from_stop TEXT NOT NULL,
            to_stop TEXT NOT NULL,
            line_id TEXT NOT NULL,
            mode TEXT NOT NULL,
            bus_type TEXT,
            distance_km REAL NOT NULL,
            base_time_min REAL NOT NULL,
            hotspot_factor REAL DEFAULT 0.0
        );

        CREATE TABLE IF NOT EXISTS historical_commutes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            origin_id TEXT NOT NULL,
            dest_id TEXT NOT NULL,
            mode_type TEXT NOT NULL,
            distance_km REAL NOT NULL,
            departure_hour INTEGER NOT NULL,
            day_of_week INTEGER NOT NULL,
            is_weekend INTEGER NOT NULL,
            traffic_index REAL NOT NULL,
            weather TEXT NOT NULL,
            transfers INTEGER NOT NULL,
            bus_ratio REAL NOT NULL,
            scheduled_min REAL NOT NULL,
            actual_min REAL NOT NULL,
            delay_min REAL NOT NULL,
            fare_inr REAL NOT NULL,
            recorded_date TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS saved_trips (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            origin_label TEXT NOT NULL,
            dest_label TEXT NOT NULL,
            origin_lat REAL,
            origin_lng REAL,
            dest_lat REAL,
            dest_lng REAL,
            route_summary TEXT NOT NULL,
            mode_type TEXT NOT NULL,
            duration_min REAL NOT NULL,
            fare_inr REAL NOT NULL,
            distance_km REAL NOT NULL,
            co2_saved_g REAL NOT NULL,
            departure_time TEXT,
            created_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_hist_od ON historical_commutes(origin_id, dest_id);
        CREATE INDEX IF NOT EXISTS idx_hist_hour ON historical_commutes(departure_hour);
        CREATE INDEX IF NOT EXISTS idx_hist_mode ON historical_commutes(mode_type);
        """
    )

    # Seed stops if empty or outdated
    cur.execute("SELECT COUNT(*) FROM stops")
    if cur.fetchone()[0] != len(STOPS):
        cur.execute("DELETE FROM stops")
        cur.executemany(
            """
            INSERT INTO stops (id, name, area, lat, lng, modes_json, is_hub)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (s["id"], s["name"], s["area"], s["lat"], s["lng"], json.dumps(s["modes"]), 1 if s["hub"] else 0)
                for s in STOPS
            ],
        )

    cur.execute("SELECT COUNT(*) FROM lines")
    if cur.fetchone()[0] != len(LINES):
        cur.execute("DELETE FROM lines")
        cur.executemany(
            """
            INSERT INTO lines (id, code, name, mode, bus_type, color, avg_speed_kmh, headway_peak_min, headway_offpeak_min, traffic_sensitivity, stops_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    l["id"], l["code"], l["name"], l["mode"], l["bus_type"], l["color"],
                    l["avg_speed_kmh"], l["headway_peak_min"], l["headway_offpeak_min"],
                    l["traffic_sensitivity"], json.dumps(l["stops"]),
                )
                for l in LINES
            ],
        )

    cur.execute("SELECT COUNT(*) FROM edges")
    if cur.fetchone()[0] != len(EDGES):
        cur.execute("DELETE FROM edges")
        cur.executemany(
            """
            INSERT INTO edges (from_stop, to_stop, line_id, mode, bus_type, distance_km, base_time_min, hotspot_factor)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    e["from_stop"], e["to_stop"], e["line_id"], e["mode"], e["bus_type"],
                    e["distance_km"], e["base_time_min"], e["hotspot_factor"],
                )
                for e in EDGES
            ],
        )

    conn.commit()
    conn.close()


def fetch_all_stops():
    conn = get_connection()
    rows = conn.execute("SELECT * FROM stops ORDER BY is_hub DESC, name ASC").fetchall()
    conn.close()
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "area": r["area"],
            "lat": r["lat"],
            "lng": r["lng"],
            "modes": json.loads(r["modes_json"]),
            "hub": bool(r["is_hub"]),
        }
        for r in rows
    ]


def fetch_all_lines():
    conn = get_connection()
    rows = conn.execute("SELECT * FROM lines ORDER BY mode DESC, code ASC").fetchall()
    conn.close()
    return [
        {
            "id": r["id"],
            "code": r["code"],
            "name": r["name"],
            "mode": r["mode"],
            "bus_type": r["bus_type"],
            "color": r["color"],
            "avg_speed_kmh": r["avg_speed_kmh"],
            "headway_peak_min": r["headway_peak_min"],
            "headway_offpeak_min": r["headway_offpeak_min"],
            "traffic_sensitivity": r["traffic_sensitivity"],
            "stops": json.loads(r["stops_json"]),
        }
        for r in rows
    ]


def save_trip(trip_data: dict) -> dict:
    conn = get_connection()
    now = datetime.now().isoformat(timespec="seconds")
    cur = conn.execute(
        """
        INSERT INTO saved_trips (
            origin_label, dest_label, origin_lat, origin_lng, dest_lat, dest_lng,
            route_summary, mode_type, duration_min, fare_inr, distance_km,
            co2_saved_g, departure_time, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            trip_data["origin_label"],
            trip_data["dest_label"],
            trip_data.get("origin_lat"),
            trip_data.get("origin_lng"),
            trip_data.get("dest_lat"),
            trip_data.get("dest_lng"),
            trip_data["route_summary"],
            trip_data["mode_type"],
            trip_data["duration_min"],
            trip_data["fare_inr"],
            trip_data["distance_km"],
            trip_data["co2_saved_g"],
            trip_data.get("departure_time", "09:00"),
            now,
        ),
    )
    trip_id = cur.lastrowid
    conn.commit()
    row = conn.execute("SELECT * FROM saved_trips WHERE id = ?", (trip_id,)).fetchone()
    conn.close()
    return dict(row)


def list_saved_trips(limit: int = 20):
    conn = get_connection()
    rows = conn.execute("SELECT * FROM saved_trips ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def delete_saved_trip(trip_id: int) -> bool:
    conn = get_connection()
    cur = conn.execute("DELETE FROM saved_trips WHERE id = ?", (trip_id,))
    conn.commit()
    deleted = cur.rowcount > 0
    conn.close()
    return deleted
