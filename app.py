"""
NammaCommute — Bus & Metro Commute Estimator
Flask web application serving the interactive dashboard and REST API.
"""

from datetime import datetime
from flask import Flask, jsonify, render_template, request
from config import Config
from data.generate_history import seed_historical_db
from data.transit_network import STOP_MAP
from database.db import (
    delete_saved_trip,
    fetch_all_lines,
    fetch_all_stops,
    get_connection,
    init_db,
    list_saved_trips,
    save_trip,
)
from ml.predictor import CommutePredictor
from services.analytics import get_historical_summary, get_peak_hour_analysis
from services.routing import find_nearby_stops, find_routes
from services.traffic import WEATHER_FACTORS, get_simulated_live_buses, get_traffic_index


def create_app() -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)

    # Ensure database & historical dataset exist
    init_db()
    seed_historical_db(force=False)
    predictor = CommutePredictor()
    app.config["PREDICTOR"] = predictor

    def _validate_coords(lat, lng):
        try:
            lat = float(lat)
            lng = float(lng)
        except (TypeError, ValueError):
            return None, "Latitude and longitude must be valid numbers."
        if not (Config.LAT_MIN <= lat <= Config.LAT_MAX and Config.LNG_MIN <= lng <= Config.LNG_MAX):
            return None, (
                f"Coordinates ({lat:.4f}, {lng:.4f}) are outside the supported "
                f"{Config.DEFAULT_CITY} service area."
            )
        return (lat, lng), None

    @app.route("/")
    def index():
        return render_template(
            "index.html",
            city=Config.DEFAULT_CITY,
            default_lat=Config.DEFAULT_LAT,
            default_lng=Config.DEFAULT_LNG,
        )

    @app.route("/api/health")
    def health():
        conn = get_connection()
        stops_count = conn.execute("SELECT COUNT(*) FROM stops").fetchone()[0]
        lines_count = conn.execute("SELECT COUNT(*) FROM lines").fetchone()[0]
        hist_count = conn.execute("SELECT COUNT(*) FROM historical_commutes").fetchone()[0]
        saved_count = conn.execute("SELECT COUNT(*) FROM saved_trips").fetchone()[0]
        conn.close()

        return jsonify({
            "status": "ok",
            "city": Config.DEFAULT_CITY,
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "database": {
                "stops": stops_count,
                "lines": lines_count,
                "historical_records": hist_count,
                "saved_trips": saved_count,
            },
            "ml": {
                "loaded": True,
                "best_model": predictor.get_metrics()["best_model_label"],
                "r2": predictor.get_metrics()["models"][predictor.best_model_key]["r2"],
            },
            "external_apis": Config.external_api_status(),
        })

    @app.route("/api/network")
    def network():
        stops = fetch_all_stops()
        lines = fetch_all_lines()
        weather_options = [{"key": k, "label": v["label"]} for k, v in WEATHER_FACTORS.items()]
        return jsonify({
            "city": Config.DEFAULT_CITY,
            "center": {"lat": Config.DEFAULT_LAT, "lng": Config.DEFAULT_LNG},
            "stops": stops,
            "lines": lines,
            "weather_options": weather_options,
            "external_apis": Config.external_api_status(),
        })

    @app.route("/api/stops/search")
    def search_stops():
        q = (request.args.get("q") or "").strip().lower()
        stops = fetch_all_stops()
        if not q:
            return jsonify({"results": stops[:12]})

        matches = []
        for s in stops:
            haystack = f"{s['name']} {s['area']} {s['id']}".lower()
            if q in haystack:
                score = 0 if s["name"].lower().startswith(q) else (1 if q in s["name"].lower() else 2)
                matches.append((score, 0 if s["hub"] else 1, s))
        matches.sort(key=lambda item: (item[0], item[1], item[2]["name"]))
        return jsonify({"results": [m[2] for m in matches[:12]]})

    @app.route("/api/stops/nearby")
    def nearby_stops():
        coords, err = _validate_coords(request.args.get("lat"), request.args.get("lng"))
        if err:
            return jsonify({"error": err}), 400
        try:
            limit = max(1, min(10, int(request.args.get("limit", 5))))
        except ValueError:
            limit = 5
        mode = request.args.get("mode")
        if mode not in ("bus", "metro"):
            mode = None
        results = find_nearby_stops(coords[0], coords[1], limit=limit, mode_filter=mode)
        return jsonify({"lat": coords[0], "lng": coords[1], "stops": results})

    @app.route("/api/routes", methods=["POST"])
    def calculate_routes():
        body = request.get_json(silent=True) or {}
        origin_stop_id = body.get("origin_stop_id")
        dest_stop_id = body.get("dest_stop_id")
        origin_coords = body.get("origin_coords")
        dest_coords = body.get("dest_coords")

        # Validate stop IDs or coordinates
        if origin_stop_id and origin_stop_id not in STOP_MAP:
            return jsonify({"error": f"Unknown origin stop ID: {origin_stop_id}"}), 400
        if dest_stop_id and dest_stop_id not in STOP_MAP:
            return jsonify({"error": f"Unknown destination stop ID: {dest_stop_id}"}), 400

        if not origin_stop_id and origin_coords:
            coords, err = _validate_coords(origin_coords.get("lat"), origin_coords.get("lng"))
            if err:
                return jsonify({"error": f"Origin error: {err}"}), 400
            origin_coords = {"lat": coords[0], "lng": coords[1], "label": str(origin_coords.get("label") or "Map Origin")[:80]}
        if not dest_stop_id and dest_coords:
            coords, err = _validate_coords(dest_coords.get("lat"), dest_coords.get("lng"))
            if err:
                return jsonify({"error": f"Destination error: {err}"}), 400
            dest_coords = {"lat": coords[0], "lng": coords[1], "label": str(dest_coords.get("label") or "Map Destination")[:80]}

        if not (origin_stop_id or origin_coords):
            return jsonify({"error": "Please select a starting location."}), 400
        if not (dest_stop_id or dest_coords):
            return jsonify({"error": "Please select a destination."}), 400

        departure_time = str(body.get("departure_time") or "09:00")
        try:
            day_of_week = max(0, min(6, int(body.get("day_of_week", datetime.now().weekday()))))
        except (TypeError, ValueError):
            day_of_week = datetime.now().weekday()

        weather = str(body.get("weather") or "clear")
        if weather not in WEATHER_FACTORS:
            weather = "clear"

        traffic_override = str(body.get("traffic_override") or "auto")
        if traffic_override not in ("auto", "low", "moderate", "heavy", "severe"):
            traffic_override = "auto"

        use_smart_card = bool(body.get("use_smart_card", False))

        try:
            result = find_routes(
                origin_stop_id=origin_stop_id,
                dest_stop_id=dest_stop_id,
                origin_coords=origin_coords,
                dest_coords=dest_coords,
                departure_time=departure_time,
                day_of_week=day_of_week,
                weather=weather,
                traffic_override=traffic_override,
                use_smart_card=use_smart_card,
                predictor=predictor,
            )
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        except Exception:
            return jsonify({"error": "Unable to compute routes right now. Please try another location pair."}), 500

        return jsonify(result)

    @app.route("/api/predict", methods=["POST"])
    def ml_predict():
        body = request.get_json(silent=True) or {}
        try:
            distance_km = float(body.get("distance_km", 12.0))
            if not (0.5 <= distance_km <= 80.0):
                return jsonify({"error": "Distance must be between 0.5 km and 80 km."}), 400
            departure_hour = max(0, min(23, int(body.get("departure_hour", 9))))
            day_of_week = max(0, min(6, int(body.get("day_of_week", 0))))
            transfers = max(0, min(4, int(body.get("transfers", 1))))
            mode_type = str(body.get("mode_type", "combined"))
            if mode_type not in ("bus_only", "metro_only", "combined"):
                mode_type = "combined"
            weather = str(body.get("weather", "clear"))
            if weather not in WEATHER_FACTORS:
                weather = "clear"
            origin_id = str(body.get("origin_id", "IND"))
            dest_id = str(body.get("dest_id", "ELC"))
        except (TypeError, ValueError):
            return jsonify({"error": "Invalid prediction parameters."}), 400

        bus_ratio = 1.0 if mode_type == "bus_only" else (0.0 if mode_type == "metro_only" else float(body.get("bus_ratio", 0.45)))
        bus_ratio = max(0.0, min(1.0, bus_ratio))
        traffic = get_traffic_index(departure_hour, 0, day_of_week, weather=weather)
        base_speed = 33.5 * (1 - bus_ratio) + 20.0 * bus_ratio
        default_sched = round((distance_km / base_speed) * 60.0 + 4.5 + transfers * 5.0, 1)
        scheduled_min = float(body.get("scheduled_min", default_sched))

        pred = predictor.predict({
            "origin_id": origin_id,
            "dest_id": dest_id,
            "mode_type": mode_type,
            "distance_km": distance_km,
            "departure_hour": departure_hour,
            "day_of_week": day_of_week,
            "is_weekend": int(day_of_week >= 5),
            "traffic_index": traffic["effective_index"],
            "weather": weather,
            "transfers": transfers,
            "bus_ratio": bus_ratio,
            "scheduled_min": scheduled_min,
        })
        pred["traffic"] = traffic
        return jsonify(pred)

    @app.route("/api/live-buses")
    def live_buses():
        return jsonify(get_simulated_live_buses())

    @app.route("/api/analytics/peak-hours")
    def peak_hours():
        return jsonify(get_peak_hour_analysis())

    @app.route("/api/analytics/historical")
    def historical():
        return jsonify(get_historical_summary())

    @app.route("/api/ml/metrics")
    def ml_metrics():
        return jsonify(predictor.get_metrics())

    @app.route("/api/saved-trips", methods=["GET"])
    def get_saved_trips():
        return jsonify({"trips": list_saved_trips()})

    @app.route("/api/saved-trips", methods=["POST"])
    def create_saved_trip():
        body = request.get_json(silent=True) or {}
        required = ("origin_label", "dest_label", "route_summary", "mode_type", "duration_min", "fare_inr", "distance_km")
        missing = [k for k in required if k not in body]
        if missing:
            return jsonify({"error": f"Missing fields: {', '.join(missing)}"}), 400
        try:
            trip = save_trip({
                "origin_label": str(body["origin_label"])[:100],
                "dest_label": str(body["dest_label"])[:100],
                "origin_lat": body.get("origin_lat"),
                "origin_lng": body.get("origin_lng"),
                "dest_lat": body.get("dest_lat"),
                "dest_lng": body.get("dest_lng"),
                "route_summary": str(body["route_summary"])[:160],
                "mode_type": str(body["mode_type"])[:30],
                "duration_min": round(float(body["duration_min"]), 1),
                "fare_inr": round(float(body["fare_inr"]), 2),
                "distance_km": round(float(body["distance_km"]), 2),
                "co2_saved_g": round(float(body.get("co2_saved_g", 0.0)), 1),
                "departure_time": str(body.get("departure_time", "09:00"))[:10],
            })
        except (TypeError, ValueError):
            return jsonify({"error": "Invalid numeric values in trip data."}), 400
        return jsonify({"trip": trip}), 201

    @app.route("/api/saved-trips/<int:trip_id>", methods=["DELETE"])
    def remove_saved_trip(trip_id):
        if delete_saved_trip(trip_id):
            return jsonify({"deleted": True, "id": trip_id})
        return jsonify({"error": "Trip not found."}), 404

    @app.errorhandler(404)
    def not_found(_err):
        if request.path.startswith("/api/"):
            return jsonify({"error": "API endpoint not found."}), 404
        return render_template("index.html", city=Config.DEFAULT_CITY, default_lat=Config.DEFAULT_LAT, default_lng=Config.DEFAULT_LNG), 404

    @app.errorhandler(500)
    def server_error(_err):
        return jsonify({"error": "Internal server error."}), 500

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=Config.PORT, debug=Config.DEBUG)
