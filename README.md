# NammaCommute — Bus & Metro Commute Estimator

An intelligent, full-stack public transportation web application that estimates commute time, travel distance, ticket fares, delays, and carbon savings for **bus-only**, **metro-only**, and **combined bus + metro** journeys across Bengaluru (Namma Metro + BMTC).

Built with **Flask**, **Leaflet.js / OpenStreetMap**, **Chart.js**, **SQLite**, **Scikit-learn**, and **XGBoost**.

---

## Features

- **Multi-Modal Route Planning**
  - Discovers **Metro-only**, **Bus-only**, and **Combined Bus + Metro** alternatives using state-space Dijkstra routing.
  - Supports **autocomplete location search**, **interactive map pin selection**, and **GPS current location detection** (with user permission).
  - Calculates **first-mile / last-mile walking distances**, transfer hubs, number of transfers, waiting times, and traffic/weather multipliers.
- **Fare & Carbon Emissions Estimation**
  - Realistic slab-based **Namma Metro** fares (with optional **−5% Smart Card** discount) and stage-based **BMTC Ordinary / Vajra AC** fares.
  - Estimates passenger CO₂ emissions saved versus Private Car, Auto-Rickshaw, and Motorbike.
- **Smart Route Comparison & Recommendations**
  - Sortable side-by-side comparison matrix across total time, distance, fare, transfers, walking, waiting, CO₂ saved, and convenience score.
  - Automatically tags **Fastest**, **Cheapest**, and **Most Convenient** routes.
- **Interactive Leaflet.js Map**
  - Color-coded transit lines (Purple, Green, Yellow Metro + BMTC corridors), dashed teal walking/transfer connectors, highlighted transfer hubs, switchable basemaps (Light / OpenStreetMap / Dark).
  - **Live Bus Tracking** layer (clearly badged as simulated GTFS-RT unless a real `GTFS_RT_FEED_URL` is configured).
- **Machine Learning Commute Duration Lab**
  - Compares **Linear Regression (baseline)**, **Random Forest Regressor**, and **XGBoost Regressor** trained on 8,500 historical commute records stored in SQLite.
  - Reports **MAE**, **RMSE**, and **R²**, displays actual-vs-predicted scatter and feature importances, and includes an interactive **What-If ML Predictor**.
- **Peak-Hour & Historical Analytics**
  - Hour-by-hour Bus vs Metro vs Combined duration curves, weekday vs weekend congestion profiles, day-of-week trends, weather delay impacts, monthly reliability trends, and delay-prone corridor rankings.
- **Saved Commutes (SQLite CRUD)**
  - Bookmark daily routes, reload them directly onto the planner, or delete them.

---

## Model Performance (Held-out 20% Test Split)

Evaluated on 8,500 generated historical commute records calibrated to Bengaluru peak-hour congestion, corridor hotspots (Silk Board, Marathahalli, KR Puram, Hebbal), weather, and transfers:

| Model | MAE (min) | RMSE (min) | R² Score |
| :--- | :---: | :---: | :---: |
| Linear Regression (Baseline) | 6.43 | 9.41 | 0.9489 |
| Random Forest Regressor | 6.24 | 11.92 | 0.9181 |
| **XGBoost Regressor (Selected)** | **5.21** | **9.17** | **0.9515** |

---

## Project Structure

```
bus-metro-commute-estimator/
├── app.py                   # Flask server & REST API endpoints
├── config.py                # Environment-based settings
├── requirements.txt         # Python dependencies
├── .env.example             # Placeholder environment variables
├── data/
│   ├── transit_network.py   # Bengaluru Metro & BMTC stops, lines, edges, hotspots
│   ├── generate_history.py  # Generates historical dataset & seeds SQLite
│   └── historical_commutes.csv
├── database/
│   └── db.py                # SQLite schema initialization & CRUD helpers
├── ml/
│   ├── train_models.py      # Trains & evaluates Linear Reg, RF, and XGBoost
│   ├── predictor.py         # Runtime ML inference wrapper
│   └── artifacts/
│       └── metrics.json     # Saved metrics, scatter sample & feature importances
├── services/
│   ├── routing.py           # Multi-objective Dijkstra routing engine
│   ├── fare_calc.py         # Metro & BMTC fare calculation
│   ├── traffic.py           # Peak-hour congestion, weather & live bus sim
│   └── analytics.py         # Peak-hour, historical & CO₂ analytics
├── static/
│   ├── css/styles.css       # Responsive light/dark UI styles
│   └── js/
│       ├── app.js           # Dashboard controller, autocomplete, API calls
│       ├── map.js           # Leaflet.js map & live bus layer
│       └── charts.js        # Chart.js visualizations
├── templates/
│   └── index.html           # Single-page dashboard template
└── tests/
    └── test_app.py          # Automated backend & API test suite
```

---

## Getting Started Locally

### 1. Prerequisites
- Python 3.10+ (tested on Python 3.12)

### 2. Clone & Install Dependencies
```bash
git clone https://github.com/verushkax/web-application-skill-lab.git
cd web-application-skill-lab

python3 -m venv .venv
source .venv/bin/activate   # On Windows: .venv\Scripts\activate

pip install -r requirements.txt
```

### 3. Configure Environment Variables
```bash
cp .env.example .env
```
Edit `.env` if you want to customize the port or supply optional external API keys:

| Variable | Description | Default |
| :--- | :--- | :--- |
| `SECRET_KEY` | Flask session secret | `dev-local-only-...` |
| `PORT` | Server port | `5001` |
| `OPENWEATHER_API_KEY` | Optional live weather API key | *(falls back to selector/baseline)* |
| `TRAFFIC_API_KEY` | Optional live traffic API key | *(falls back to peak-hour model)* |
| `GTFS_RT_FEED_URL` | Optional GTFS-RT live vehicle feed | *(falls back to simulated live buses)* |

### 4. (Optional) Regenerate Data & Retrain ML Models
The app automatically seeds SQLite and trains models if artifacts are missing. To run manually:
```bash
python -m ml.train_models
```

### 5. Run the Application
```bash
python app.py
```
Open **http://127.0.0.1:5001** in your browser.

### 6. Run Tests
```bash
python -m unittest discover -s tests -v
```

---

## API Overview

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Health, DB counts, ML model status & API config flags |
| `GET` | `/api/network` | Full transit network (stops, lines, weather options) |
| `GET` | `/api/stops/search?q=` | Location autocomplete |
| `GET` | `/api/stops/nearby?lat=&lng=` | Nearest bus/metro stops around coordinates |
| `POST` | `/api/routes` | Multi-modal route planning with ML predictions & fares |
| `POST` | `/api/predict` | Standalone What-If ML commute duration prediction |
| `GET` | `/api/live-buses` | Bus vehicle locations (simulated GTFS-RT fallback) |
| `GET` | `/api/analytics/peak-hours` | Hourly travel time, delay & traffic curves |
| `GET` | `/api/analytics/historical` | Historical summaries, weather impact, CO₂ & corridors |
| `GET` | `/api/ml/metrics` | Model MAE, RMSE, R², scatter & feature importances |
| `GET/POST` | `/api/saved-trips` | List or save commutes in SQLite |
| `DELETE` | `/api/saved-trips/<id>` | Remove a saved commute |

---

## Data Transparency Note
This project uses a curated GTFS-style representation of Bengaluru's Namma Metro and BMTC network paired with calibrated historical trip records and clearly labeled simulated live bus telemetry. External API integrations are optional and configured safely through `.env`.
