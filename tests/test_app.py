import json
import unittest
from app import create_app


class TestCommuteEstimator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.app.config["TESTING"] = True
        cls.client = cls.app.test_client()

    def test_index_renders(self):
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"NammaCommute", res.data)

    def test_health_endpoint(self):
        res = self.client.get("/api/health")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["status"], "ok")
        self.assertGreater(data["database"]["stops"], 25)
        self.assertGreaterEqual(data["database"]["historical_records"], 5000)
        self.assertTrue(data["ml"]["loaded"])

    def test_network_and_search(self):
        res = self.client.get("/api/network")
        self.assertEqual(res.status_code, 200)
        net = res.get_json()
        self.assertGreater(len(net["stops"]), 25)
        self.assertGreater(len(net["lines"]), 8)

        sres = self.client.get("/api/stops/search?q=indira")
        self.assertEqual(sres.status_code, 200)
        self.assertTrue(any("Indiranagar" in s["name"] for s in sres.get_json()["results"]))

    def test_nearby_stops_and_validation(self):
        res = self.client.get("/api/stops/nearby?lat=12.978&lng=77.638&limit=3")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.get_json()["stops"]), 3)

        bad = self.client.get("/api/stops/nearby?lat=40.7128&lng=-74.0060")
        self.assertEqual(bad.status_code, 400)

    def test_multimodal_routes(self):
        res = self.client.post(
            "/api/routes",
            data=json.dumps({
                "origin_stop_id": "IND",
                "dest_stop_id": "ELC",
                "departure_time": "09:00",
                "day_of_week": 0,
                "weather": "rain",
                "use_smart_card": True,
            }),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertGreaterEqual(data["route_count"], 2)
        first = data["routes"][0]
        self.assertIn("ml_prediction", first)
        self.assertGreater(first["fare"]["total_fare"], 0)
        self.assertGreater(first["emissions"]["co2_saved_vs_car_g"], 0)
        self.assertTrue(any(r["badges"] for r in data["routes"]))

    def test_custom_map_pin_routes(self):
        res = self.client.post(
            "/api/routes",
            data=json.dumps({
                "origin_coords": {"lat": 12.9716, "lng": 77.6412, "label": "Indiranagar 100ft Rd"},
                "dest_coords": {"lat": 12.9279, "lng": 77.6271, "label": "Koramangala 4th Block"},
                "departure_time": "18:30",
                "day_of_week": 4,
            }),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertGreaterEqual(data["route_count"], 1)

    def test_same_origin_dest_error(self):
        res = self.client.post(
            "/api/routes",
            data=json.dumps({"origin_stop_id": "MAJ", "dest_stop_id": "MAJ"}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 400)

    def test_ml_predict_and_metrics(self):
        mres = self.client.get("/api/ml/metrics")
        self.assertEqual(mres.status_code, 200)
        metrics = mres.get_json()
        self.assertIn("linear_regression", metrics["models"])
        self.assertIn("random_forest", metrics["models"])
        self.assertIn("xgboost", metrics["models"])

        pres = self.client.post(
            "/api/predict",
            data=json.dumps({
                "origin_id": "KOR",
                "dest_id": "WFD",
                "distance_km": 16.5,
                "departure_hour": 18,
                "day_of_week": 4,
                "mode_type": "combined",
                "transfers": 1,
                "weather": "heavy_rain",
            }),
            content_type="application/json",
        )
        self.assertEqual(pres.status_code, 200)
        pred = pres.get_json()
        self.assertGreater(pred["predicted_min"], 15)
        self.assertIn("xgboost", pred["all_models_min"])

    def test_analytics_and_live_buses(self):
        self.assertEqual(self.client.get("/api/analytics/peak-hours").status_code, 200)
        self.assertEqual(self.client.get("/api/analytics/historical").status_code, 200)
        lres = self.client.get("/api/live-buses")
        self.assertEqual(lres.status_code, 200)
        self.assertGreater(lres.get_json()["vehicle_count"], 5)

    def test_saved_trips_crud(self):
        create = self.client.post(
            "/api/saved-trips",
            data=json.dumps({
                "origin_label": "Majestic (Kempegowda)",
                "dest_label": "Whitefield (Kadugodi)",
                "route_summary": "Metro Purple",
                "mode_type": "Metro Only",
                "duration_min": 42.5,
                "fare_inr": 50.0,
                "distance_km": 22.1,
                "co2_saved_g": 3290.0,
                "departure_time": "09:15",
            }),
            content_type="application/json",
        )
        self.assertEqual(create.status_code, 201)
        trip_id = create.get_json()["trip"]["id"]

        listed = self.client.get("/api/saved-trips").get_json()["trips"]
        self.assertTrue(any(t["id"] == trip_id for t in listed))

        deleted = self.client.delete(f"/api/saved-trips/{trip_id}")
        self.assertEqual(deleted.status_code, 200)
        self.assertTrue(deleted.get_json()["deleted"])


if __name__ == "__main__":
    unittest.main()
