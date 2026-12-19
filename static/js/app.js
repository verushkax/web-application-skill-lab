/**
 * NammaCommute main frontend application controller.
 */

(function () {
  const state = {
    stops: [],
    lines: [],
    origin: null, // { type: 'stop'|'coords', id?, lat?, lng?, label }
    dest: null,
    mapPickMode: null, // 'origin' | 'dest' | null
    currentResult: null,
    selectedRouteIdx: 0,
    sortState: { key: "time", asc: true },
    analyticsLoaded: false,
    mlLoaded: false,
    liveTimer: null,
    peakCache: null,
    histCache: null,
    mlCache: null,
  };

  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function showToast(msg, duration = 2800) {
    const t = document.getElementById("toast");
    t.textContent = msg;
    t.classList.remove("hidden");
    clearTimeout(t._timer);
    t._timer = setTimeout(() => t.classList.add("hidden"), duration);
  }

  function setPlannerError(msg) {
    const box = document.getElementById("plannerError");
    if (!msg) {
      box.classList.add("hidden");
      box.textContent = "";
      return;
    }
    box.textContent = msg;
    box.classList.remove("hidden");
  }

  // --- Theme ---
  function initTheme() {
    const saved = localStorage.getItem("nc_theme") || "light";
    applyTheme(saved);
    document.getElementById("themeToggle").addEventListener("click", () => {
      const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
      applyTheme(next);
      localStorage.setItem("nc_theme", next);
      // Redraw visible charts to match theme
      if (state.currentResult?.routes?.length) {
        const r = state.currentResult.routes[state.selectedRouteIdx];
        if (r) window.CommuteCharts.renderRouteModelChart(r);
        window.CommuteCharts.renderRouteCompareChart(state.currentResult.routes);
      }
      if (state.peakCache && state.histCache) {
        window.CommuteCharts.renderAnalyticsCharts(state.peakCache, state.histCache);
      }
      if (state.mlCache) {
        window.CommuteCharts.renderMlCharts(state.mlCache);
      }
    });
  }

  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    document.getElementById("themeIconSun").classList.toggle("hidden", theme === "dark");
    document.getElementById("themeIconMoon").classList.toggle("hidden", theme !== "dark");
    if (theme === "dark") {
      window.TransitMap.setBasemap("dark");
      document.getElementById("basemapSelect").value = "dark";
    } else if (document.getElementById("basemapSelect").value === "dark") {
      window.TransitMap.setBasemap("light");
      document.getElementById("basemapSelect").value = "light";
    }
  }

  // --- Tabs ---
  function initTabs() {
    document.querySelectorAll(".nav-tab").forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = btn.dataset.tab;
        document.querySelectorAll(".nav-tab").forEach((b) => {
          b.classList.toggle("active", b === btn);
          b.setAttribute("aria-selected", b === btn ? "true" : "false");
        });
        document.querySelectorAll(".tab-panel").forEach((p) => {
          p.classList.toggle("active", p.id === `tab-${target}`);
        });
        if (target === "planner") window.TransitMap.invalidate();
        if (target === "analytics" && !state.analyticsLoaded) loadAnalytics();
        if (target === "ml" && !state.mlLoaded) loadMlLab();
        if (target === "saved") loadSavedTrips();
      });
    });
  }

  // --- Autocomplete ---
  function setupAutocomplete(inputId, listId, kind) {
    const input = document.getElementById(inputId);
    const list = document.getElementById(listId);
    let activeIdx = -1;
    let items = [];

    function renderList(results) {
      items = results;
      activeIdx = -1;
      if (!results.length) {
        list.innerHTML = `<li class="muted-sm">No matching stops found</li>`;
        list.classList.remove("hidden");
        return;
      }
      list.innerHTML = results
        .map((s) => {
          const badges = s.modes
            .map((m) => `<span class="badge-xs badge-${m}">${m}</span>`)
            .join("");
          return `<li data-id="${esc(s.id)}">
            <span><strong>${esc(s.name)}</strong><br/><small class="muted-xs">${esc(s.area)}</small></span>
            <span class="mode-mini">${badges}</span>
          </li>`;
        })
        .join("");
      list.classList.remove("hidden");

      list.querySelectorAll("li[data-id]").forEach((li) => {
        li.addEventListener("mousedown", (e) => {
          e.preventDefault();
          const stop = state.stops.find((x) => x.id === li.dataset.id);
          if (stop) selectStop(kind, stop);
          list.classList.add("hidden");
        });
      });
    }

    let debounceTimer = null;
    input.addEventListener("input", () => {
      // Clear selected stop until user picks again
      if (kind === "origin") state.origin = null;
      else state.dest = null;

      clearTimeout(debounceTimer);
      debounceTimer = setTimeout(async () => {
        const q = input.value.trim();
        try {
          const res = await fetch(`/api/stops/search?q=${encodeURIComponent(q)}`);
          const data = await res.json();
          renderList(data.results || []);
        } catch {
          const fallback = state.stops.filter((s) =>
            `${s.name} ${s.area}`.toLowerCase().includes(q.toLowerCase())
          );
          renderList(fallback.slice(0, 10));
        }
      }, 150);
    });

    input.addEventListener("focus", () => {
      if (!input.value.trim()) renderList(state.stops.slice(0, 10));
    });

    input.addEventListener("keydown", (e) => {
      const lis = list.querySelectorAll("li[data-id]");
      if (!lis.length || list.classList.contains("hidden")) return;
      if (e.key === "ArrowDown") {
        e.preventDefault();
        activeIdx = Math.min(lis.length - 1, activeIdx + 1);
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        activeIdx = Math.max(0, activeIdx - 1);
      } else if (e.key === "Enter" && activeIdx >= 0) {
        e.preventDefault();
        const id = lis[activeIdx].dataset.id;
        const stop = state.stops.find((x) => x.id === id);
        if (stop) selectStop(kind, stop);
        list.classList.add("hidden");
        return;
      } else if (e.key === "Escape") {
        list.classList.add("hidden");
        return;
      } else {
        return;
      }
      lis.forEach((el, idx) => el.classList.toggle("highlighted", idx === activeIdx));
      lis[activeIdx]?.scrollIntoView({ block: "nearest" });
    });

    input.addEventListener("blur", () => {
      setTimeout(() => list.classList.add("hidden"), 150);
    });
  }

  function selectStop(kind, stop) {
    const input = document.getElementById(kind === "origin" ? "originInput" : "destInput");
    input.value = stop.name;
    const obj = { type: "stop", id: stop.id, label: stop.name, lat: stop.lat, lng: stop.lng };
    if (kind === "origin") state.origin = obj;
    else state.dest = obj;
    setPlannerError("");
  }

  function selectCustomCoords(kind, lat, lng, label) {
    const input = document.getElementById(kind === "origin" ? "originInput" : "destInput");
    input.value = label;
    const obj = { type: "coords", lat, lng, label };
    if (kind === "origin") state.origin = obj;
    else state.dest = obj;
    window.TransitMap.setTempPin(kind, lat, lng, label);
    setPlannerError("");
  }

  // --- Map Pick Mode ---
  function setMapPickMode(mode) {
    state.mapPickMode = state.mapPickMode === mode ? null : mode;
    document.getElementById("pickOriginBtn").classList.toggle("active", state.mapPickMode === "origin");
    document.getElementById("pickDestBtn").classList.toggle("active", state.mapPickMode === "dest");
    const hint = document.getElementById("mapModeHint");
    if (state.mapPickMode) {
      hint.textContent = `Click anywhere on the map to set ${state.mapPickMode === "origin" ? "Starting Location" : "Destination"}`;
      hint.classList.remove("hidden");
    } else {
      hint.classList.add("hidden");
    }
  }

  async function handleMapClick(lat, lng) {
    if (!state.mapPickMode) return;
    const mode = state.mapPickMode;
    setMapPickMode(null);
    try {
      const res = await fetch(`/api/stops/nearby?lat=${lat}&lng=${lng}&limit=1`);
      const data = await res.json();
      if (!res.ok) {
        setPlannerError(data.error || "Selected point is outside the service area.");
        return;
      }
      const nearest = data.stops?.[0];
      const label = nearest
        ? `Map Pin (near ${nearest.name}, ${nearest.walk_distance_km} km walk)`
        : `Map Pin (${lat.toFixed(4)}, ${lng.toFixed(4)})`;
      selectCustomCoords(mode, lat, lng, label);
      showToast(`${mode === "origin" ? "Origin" : "Destination"} set on map`);
    } catch {
      selectCustomCoords(mode, lat, lng, `Map Pin (${lat.toFixed(4)}, ${lng.toFixed(4)})`);
    }
  }

  // --- Geolocation ---
  function initGeolocation() {
    document.getElementById("locateBtn").addEventListener("click", () => {
      if (!navigator.geolocation) {
        showToast("Geolocation is not supported by your browser.");
        return;
      }
      showToast("Requesting location permission...");
      navigator.geolocation.getCurrentPosition(
        async (pos) => {
          const { latitude, longitude } = pos.coords;
          try {
            const res = await fetch(`/api/stops/nearby?lat=${latitude}&lng=${longitude}&limit=1`);
            const data = await res.json();
            if (!res.ok) {
              setPlannerError("Your current location appears outside Bengaluru. Please pick a stop or pin on the map.");
              return;
            }
            const nearest = data.stops?.[0];
            selectCustomCoords("origin", latitude, longitude, `Current Location (near ${nearest.name})`);
            showToast(`Located near ${nearest.name}`);
          } catch {
            setPlannerError("Unable to look up nearby transit stops for your GPS location.");
          }
        },
        () => {
          showToast("Location access denied or unavailable. You can search or pin on the map.");
        },
        { enableHighAccuracy: true, timeout: 8000 }
      );
    });
  }

  // --- Load Initial Network & Live Buses ---
  async function loadNetwork() {
    const res = await fetch("/api/network");
    const data = await res.json();
    state.stops = data.stops || [];
    state.lines = data.lines || [];
    window.TransitMap.renderNetwork(state.stops, state.lines);

    // Populate ML lab dropdowns
    const mlOrigin = document.getElementById("mlOrigin");
    const mlDest = document.getElementById("mlDest");
    const opts = state.stops
      .map((s) => `<option value="${esc(s.id)}">${esc(s.name)}</option>`)
      .join("");
    mlOrigin.innerHTML = opts;
    mlDest.innerHTML = opts;
    mlOrigin.value = "IND";
    mlDest.value = "ELC";

    // Default initial commute so dashboard looks rich right away
    const ind = state.stops.find((s) => s.id === "IND");
    const elc = state.stops.find((s) => s.id === "ELC");
    if (ind && elc) {
      selectStop("origin", ind);
      selectStop("dest", elc);
      searchRoutes();
    }
  }

  async function refreshLiveBuses() {
    try {
      const res = await fetch("/api/live-buses");
      const data = await res.json();
      window.TransitMap.renderLiveBuses(data.vehicles || []);
    } catch {
      // Ignore transient telemetry errors
    }
  }

  async function loadHealthBadge() {
    try {
      const res = await fetch("/api/health");
      const h = await res.json();
      document.getElementById("savedCountBadge").textContent = h.database.saved_trips || 0;
      const anyLive = h.external_apis.weather_api || h.external_apis.traffic_api || h.external_apis.gtfs_rt_feed;
      const pill = document.getElementById("apiStatusPill");
      pill.querySelector("span:last-child").textContent = anyLive
        ? `Live APIs + ML (R² ${h.ml.r2})`
        : `Estimated + ML (R² ${h.ml.r2})`;
    } catch {
      // noop
    }
  }

  // --- Route Search ---
  async function searchRoutes() {
    setPlannerError("");
    if (!state.origin || !state.dest) {
      setPlannerError("Please select both a starting location and a destination from suggestions or via map Pin.");
      return;
    }

    const payload = {
      departure_time: document.getElementById("departureTime").value || "09:00",
      day_of_week: parseInt(document.getElementById("daySelect").value, 10),
      weather: document.getElementById("weatherSelect").value,
      traffic_override: document.getElementById("trafficSelect").value,
      use_smart_card: document.getElementById("smartCardCheck").checked,
    };

    if (state.origin.type === "stop") payload.origin_stop_id = state.origin.id;
    else payload.origin_coords = { lat: state.origin.lat, lng: state.origin.lng, label: state.origin.label };

    if (state.dest.type === "stop") payload.dest_stop_id = state.dest.id;
    else payload.dest_coords = { lat: state.dest.lat, lng: state.dest.lng, label: state.dest.label };

    const btn = document.getElementById("findRoutesBtn");
    const spinner = document.getElementById("searchSpinner");
    btn.disabled = true;
    spinner.classList.remove("hidden");

    try {
      const res = await fetch("/api/routes", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) {
        setPlannerError(data.error || "Could not find routes.");
        return;
      }
      state.currentResult = data;
      state.selectedRouteIdx = 0;
      renderTrafficBanner(data.traffic);
      renderRouteCards();
      renderComparisonTable();
      selectRoute(0);
    } catch {
      setPlannerError("Network error while calculating routes. Is the Flask server running?");
    } finally {
      btn.disabled = false;
      spinner.classList.add("hidden");
    }
  }

  function renderTrafficBanner(traffic) {
    const el = document.getElementById("trafficBanner");
    if (!traffic) {
      el.classList.add("hidden");
      return;
    }
    el.innerHTML = `
      <div>
        <strong style="color:${traffic.color};">● ${esc(traffic.level)} Traffic</strong>
        <span class="muted-xs"> • ${esc(traffic.weather_label)}</span>
      </div>
      <div class="muted-xs">
        Bus ×${traffic.bus_multiplier.toFixed(2)} • Metro ×${traffic.metro_multiplier.toFixed(2)}
        ${traffic.source === "historical_model" ? " (Estimated)" : " (Live)"}
      </div>
    `;
    el.classList.remove("hidden");
  }

  function badgeClass(label) {
    if (label === "Fastest") return "rec-fastest";
    if (label === "Cheapest") return "rec-cheapest";
    return "rec-convenient";
  }

  function renderRouteCards() {
    const res = state.currentResult;
    const container = document.getElementById("routesList");
    document.getElementById("routeCountLabel").textContent = `${res.route_count} option${res.route_count === 1 ? "" : "s"} found`;

    if (!res.routes.length) {
      container.innerHTML = `<div class="empty-state">No public transit routes found between these locations.</div>`;
      return;
    }

    container.innerHTML = res.routes
      .map((r, idx) => {
        const badges = (r.badges || [])
          .map((b) => `<span class="rec-badge ${badgeClass(b)}">${esc(b)}</span>`)
          .join("");
        const segPills = r.segments
          .filter((s) => s.mode !== "walk")
          .map((s) => `<span class="seg-pill" style="background:${s.color}">${esc(s.line_code)}</span>`)
          .join("");
        const delayTxt = r.time_breakdown.expected_delay_min > 0 ? `+${r.time_breakdown.expected_delay_min}m delay` : "On time";

        return `
          <div class="route-card ${idx === state.selectedRouteIdx ? "selected" : ""}" data-idx="${idx}">
            <div class="route-top">
              <div>
                <div class="route-summary">${esc(r.summary)}</div>
                <span class="muted-xs">${esc(r.mode_label)} • Dep ${r.departure_time} → ETA ${r.eta}</span>
              </div>
              <div class="route-time">${r.time_breakdown.predicted_total_min} min</div>
            </div>
            ${badges ? `<div class="badges-inline">${badges}</div>` : ""}
            <div class="seg-pills">${segPills}</div>
            <div class="route-meta-row">
              <span><strong>₹${r.fare.total_fare}</strong></span>
              <span>${r.total_distance_km} km</span>
              <span>${r.transfers} transfer${r.transfers === 1 ? "" : "s"}</span>
              <span>Walk ${r.walking_distance_km} km</span>
              <span style="color:${r.time_breakdown.expected_delay_min >= 8 ? "#dc2626" : "#16a34a"};font-weight:600;">${delayTxt}</span>
            </div>
          </div>
        `;
      })
      .join("");

    container.querySelectorAll(".route-card").forEach((card) => {
      card.addEventListener("click", () => selectRoute(parseInt(card.dataset.idx, 10)));
    });
  }

  function selectRoute(idx) {
    if (!state.currentResult?.routes?.[idx]) return;
    state.selectedRouteIdx = idx;
    const route = state.currentResult.routes[idx];

    document.querySelectorAll(".route-card").forEach((c) => {
      c.classList.toggle("selected", parseInt(c.dataset.idx, 10) === idx);
    });
    document.querySelectorAll("#compareTableBody tr").forEach((tr) => {
      tr.classList.toggle("selected", parseInt(tr.dataset.idx, 10) === idx);
    });

    window.TransitMap.renderRoute(route, state.currentResult.origin, state.currentResult.destination);
    renderRouteDetail(route);
  }

  function renderRouteDetail(r) {
    document.getElementById("routeDetailPanel").classList.remove("hidden");
    document.getElementById("detailTitle").textContent = r.summary;
    document.getElementById("detailSubtitle").textContent = `${r.mode_label} • Score ${r.convenience_score}/100 • ${r.transfers} transfer${r.transfers === 1 ? "" : "s"}`;
    document.getElementById("detailBadges").innerHTML = (r.badges || [])
      .map((b) => `<span class="rec-badge ${badgeClass(b)}">${esc(b)}</span>`)
      .join("");

    const tb = r.time_breakdown;
    document.getElementById("kpiPredicted").textContent = `${tb.predicted_total_min} min`;
    document.getElementById("kpiEta").textContent = `ETA ${r.eta} (band ${r.ml_prediction?.confidence_band_min?.join("–") || "—"}m)`;
    document.getElementById("kpiScheduled").textContent = `${tb.scheduled_total_min} min`;
    document.getElementById("kpiDelay").textContent = tb.expected_delay_min > 0 ? `+${tb.expected_delay_min} min expected delay` : "Minimal delay risk";
    document.getElementById("kpiFare").textContent = `₹${r.fare.total_fare}`;
    document.getElementById("kpiFareSplit").textContent = `Metro ₹${r.fare.metro_fare} • Bus ₹${r.fare.bus_fare}`;
    document.getElementById("kpiDistance").textContent = `${r.total_distance_km} km`;
    document.getElementById("kpiWalkWait").textContent = `Walk ${r.walking_distance_km} km • Wait ${tb.wait_min}m`;
    document.getElementById("kpiCo2").textContent = `${(r.emissions.co2_saved_vs_car_g / 1000).toFixed(2)} kg`;
    document.getElementById("kpiCo2Pct").textContent = `${r.emissions.co2_saved_pct}% less than car`;

    // Timeline
    const tl = document.getElementById("itineraryTimeline");
    tl.innerHTML = r.segments
      .map((seg, i) => {
        const isWalk = seg.mode === "walk";
        const timeTxt = isWalk ? `${seg.walk_min} min walk` : `${seg.in_vehicle_min} min ride • wait ${seg.wait_min} min`;
        const stopsCount = seg.stops?.length ? `${seg.stops.length} stops` : "";
        const tpAfter =
          i < r.segments.length - 1 &&
          r.transfer_points.find((tp) => tp.stop_id === seg.to_id || tp.name.startsWith(seg.to_stop));

        return `
          <div class="tl-step">
            <div class="tl-line-col">
              <div class="tl-node" style="background:${seg.color};"></div>
              ${i < r.segments.length - 1 ? `<div class="tl-bar" style="background:${seg.color};"></div>` : ""}
            </div>
            <div class="tl-content">
              <div class="tl-title">
                <span>${esc(seg.line_name)}</span>
                <span class="muted-xs">${seg.distance_km} km</span>
              </div>
              <div class="tl-meta">
                ${esc(seg.from_stop)} → ${esc(seg.to_stop)} • ${timeTxt} ${stopsCount ? `• ${stopsCount}` : ""}
              </div>
              ${tpAfter && !isWalk ? `<div class="transfer-callout">⇄ Transfer at ${esc(tpAfter.name)} (${esc(tpAfter.from_line)} → ${esc(tpAfter.to_line)}, walk ${tpAfter.walk_distance_km} km)</div>` : ""}
            </div>
          </div>
        `;
      })
      .join("");

    // Fare breakdown
    const fList = document.getElementById("fareBreakdownList");
    fList.innerHTML =
      r.fare.breakdown
        .map((item) => `<div class="fare-row"><span>${esc(item.label)} (${item.distance_km} km)</span><strong>₹${item.fare_inr}</strong></div>`)
        .join("") +
      `<div class="fare-row total"><span>Total Estimated Fare</span><span>₹${r.fare.total_fare}</span></div>` +
      (r.fare.smart_card_potential_saving > 0
        ? `<div class="muted-xs" style="color:#16a34a;">Save ₹${r.fare.smart_card_potential_saving} by enabling Namma Metro Smart Card above.</div>`
        : "");

    const prov = state.currentResult.data_notice;
    document.getElementById("dataProvenance").innerHTML = `
      <strong>Data &amp; Prediction:</strong> ${esc(r.ml_prediction?.model_label || "Heuristic")} •
      ${esc(prov.network)} • Traffic: ${esc(prov.traffic)}.
    `;

    window.CommuteCharts.renderRouteModelChart(r);
  }

  function renderComparisonTable() {
    const routes = state.currentResult.routes;
    document.getElementById("comparisonPanel").classList.remove("hidden");

    const indexed = routes.map((r, idx) => ({ r, idx }));
    const { key, asc } = state.sortState;
    const valFn = (r) => {
      if (key === "time") return r.time_breakdown.predicted_total_min;
      if (key === "dist") return r.total_distance_km;
      if (key === "fare") return r.fare.total_fare;
      if (key === "transfers") return r.transfers;
      if (key === "walk") return r.walking_distance_km;
      if (key === "wait") return r.time_breakdown.wait_min;
      if (key === "co2") return r.emissions.co2_saved_vs_car_g;
      return r.convenience_score;
    };
    indexed.sort((a, b) => (asc ? valFn(a.r) - valFn(b.r) : valFn(b.r) - valFn(a.r)));

    const tbody = document.getElementById("compareTableBody");
    tbody.innerHTML = indexed
      .map(({ r, idx }) => {
        return `<tr data-idx="${idx}" class="${idx === state.selectedRouteIdx ? "selected" : ""}">
          <td><strong>${esc(r.summary)}</strong></td>
          <td><span class="badge-xs badge-${r.mode_type === "metro_only" ? "metro" : r.mode_type === "bus_only" ? "bus" : "combined"}">${esc(r.mode_label)}</span></td>
          <td><strong>${r.time_breakdown.predicted_total_min}m</strong></td>
          <td>${r.total_distance_km} km</td>
          <td>₹${r.fare.total_fare}</td>
          <td>${r.transfers}</td>
          <td>${r.walking_distance_km} km</td>
          <td>${r.time_breakdown.wait_min}m</td>
          <td style="color:#16a34a;">${(r.emissions.co2_saved_vs_car_g / 1000).toFixed(2)} kg</td>
          <td><strong>${r.convenience_score}</strong></td>
        </tr>`;
      })
      .join("");

    tbody.querySelectorAll("tr").forEach((tr) => {
      tr.addEventListener("click", () => selectRoute(parseInt(tr.dataset.idx, 10)));
    });

    window.CommuteCharts.renderRouteCompareChart(routes);
  }

  // --- Save Trip ---
  async function saveCurrentTrip() {
    if (!state.currentResult?.routes?.[state.selectedRouteIdx]) return;
    const r = state.currentResult.routes[state.selectedRouteIdx];
    const o = state.currentResult.origin;
    const d = state.currentResult.destination;
    try {
      const res = await fetch("/api/saved-trips", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          origin_label: o.name,
          dest_label: d.name,
          origin_lat: o.lat,
          origin_lng: o.lng,
          dest_lat: d.lat,
          dest_lng: d.lng,
          route_summary: r.summary,
          mode_type: r.mode_label,
          duration_min: r.time_breakdown.predicted_total_min,
          fare_inr: r.fare.total_fare,
          distance_km: r.total_distance_km,
          co2_saved_g: r.emissions.co2_saved_vs_car_g,
          departure_time: r.departure_time,
        }),
      });
      if (!res.ok) throw new Error();
      showToast("Trip saved to SQLite!");
      loadHealthBadge();
    } catch {
      showToast("Failed to save trip.");
    }
  }

  // --- Analytics Tab ---
  async function loadAnalytics() {
    const [pRes, hRes] = await Promise.all([
      fetch("/api/analytics/peak-hours"),
      fetch("/api/analytics/historical"),
    ]);
    const peak = await pRes.json();
    const hist = await hRes.json();
    state.peakCache = peak;
    state.histCache = hist;
    state.analyticsLoaded = true;

    const t = hist.totals;
    document.getElementById("analyticsKpis").innerHTML = `
      <div class="card kpi-big"><span class="kpi-label">Historical Trips Analyzed</span><span class="big-val">${t.total_trips.toLocaleString()}</span><span class="muted-xs">Stored in SQLite</span></div>
      <div class="card kpi-big"><span class="kpi-label">Average Journey Time</span><span class="big-val">${t.avg_duration} min</span><span class="muted-xs">Avg distance ${t.avg_distance} km</span></div>
      <div class="card kpi-big"><span class="kpi-label">Average Delay vs Schedule</span><span class="big-val">+${t.avg_delay} min</span><span class="muted-xs">Higher during peak + rain</span></div>
      <div class="card kpi-big"><span class="kpi-label">Average Public Fare</span><span class="big-val">₹${t.avg_fare}</span><span class="muted-xs">BMTC + Namma Metro</span></div>
    `;

    document.querySelector("#hotCorridorsTable tbody").innerHTML = hist.delay_prone_corridors
      .map(
        (c) => `<tr>
          <td><strong>${esc(c.origin_id)} → ${esc(c.dest_id)}</strong></td>
          <td>${c.avg_distance} km</td>
          <td>${c.avg_duration} min</td>
          <td style="color:#dc2626;font-weight:700;">+${c.avg_delay} min</td>
          <td>${c.trips}</td>
        </tr>`
      )
      .join("");

    document.getElementById("offPeakCards").innerHTML = peak.best_offpeak_windows
      .map(
        (w) => `<div class="offpeak-card"><strong>${esc(w.window)}</strong><span>${esc(w.reason)}</span></div>`
      )
      .join("");

    window.CommuteCharts.renderAnalyticsCharts(peak, hist);
  }

  // --- ML Lab Tab ---
  async function loadMlLab() {
    const res = await fetch("/api/ml/metrics");
    const metrics = await res.json();
    state.mlCache = metrics;
    state.mlLoaded = true;

    document.getElementById("mlBestBadge").textContent = `Best Model: ${metrics.best_model_label}`;
    document.getElementById("mlModelCards").innerHTML = Object.values(metrics.models)
      .map((m) => {
        const isBest = m.key === metrics.best_model;
        return `<div class="card kpi-big ${isBest ? "best" : ""}">
          <span class="kpi-label">${esc(m.label)} ${isBest ? "★ BEST" : ""}</span>
          <span class="big-val">R² ${m.r2}</span>
          <div class="metrics-inline">
            <span>MAE: <strong>${m.mae}m</strong></span>
            <span>RMSE: <strong>${m.rmse}m</strong></span>
          </div>
        </div>`;
      })
      .join("");

    window.CommuteCharts.renderMlCharts(metrics);
  }

  async function runWhatIfPrediction(e) {
    e.preventDefault();
    const body = {
      origin_id: document.getElementById("mlOrigin").value,
      dest_id: document.getElementById("mlDest").value,
      distance_km: parseFloat(document.getElementById("mlDistance").value),
      departure_hour: parseInt(document.getElementById("mlHour").value, 10),
      day_of_week: parseInt(document.getElementById("mlDay").value, 10),
      mode_type: document.getElementById("mlMode").value,
      transfers: parseInt(document.getElementById("mlTransfers").value, 10),
      weather: document.getElementById("mlWeather").value,
    };

    const res = await fetch("/api/predict", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const out = await res.json();
    const box = document.getElementById("mlPredictOutput");
    if (!res.ok) {
      box.innerHTML = `<div class="error-box">${esc(out.error || "Prediction error")}</div>`;
      box.classList.remove("hidden");
      return;
    }

    box.innerHTML = `
      <div class="ml-output-head">
        <div>
          <div class="muted-xs">${esc(out.model_label)} Prediction</div>
          <div class="pred-val">${out.predicted_min} min</div>
        </div>
        <div style="text-align:right;">
          <div class="muted-xs">Scheduled: ${out.scheduled_min}m</div>
          <div style="color:${out.expected_delay_min >= 8 ? "#dc2626" : "#16a34a"};font-weight:700;font-size:0.86rem;">
            +${out.expected_delay_min}m delay • ${esc(out.traffic.level)} traffic
          </div>
        </div>
      </div>
      <div class="muted-xs">Confidence range: ${out.confidence_band_min[0]} – ${out.confidence_band_min[1]} min • Historical corridor avg: ${out.hist_corridor_avg_min} min</div>
      <div class="ml-model-grid">
        <div class="ml-model-chip">Linear Reg<strong>${out.all_models_min.linear_regression}m</strong></div>
        <div class="ml-model-chip">Random Forest<strong>${out.all_models_min.random_forest}m</strong></div>
        <div class="ml-model-chip">XGBoost<strong>${out.all_models_min.xgboost}m</strong></div>
      </div>
    `;
    box.classList.remove("hidden");
  }

  // --- Saved Trips Tab ---
  async function loadSavedTrips() {
    const res = await fetch("/api/saved-trips");
    const data = await res.json();
    const trips = data.trips || [];
    document.getElementById("savedCountBadge").textContent = trips.length;
    const container = document.getElementById("savedTripsContainer");

    if (!trips.length) {
      container.innerHTML = `<div class="empty-state">No saved commutes yet. Plan a route and click <strong>Save Trip</strong> to store it here.</div>`;
      return;
    }

    container.innerHTML = trips
      .map(
        (t) => `<div class="card saved-card">
          <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;">
            <div>
              <strong>${esc(t.origin_label)} → ${esc(t.dest_label)}</strong>
              <div class="muted-xs">${esc(t.route_summary)} • ${esc(t.mode_type)}</div>
            </div>
            <strong style="color:var(--primary);">${t.duration_min}m</strong>
          </div>
          <div class="route-meta-row">
            <span>Fare <strong>₹${t.fare_inr}</strong></span>
            <span>${t.distance_km} km</span>
            <span>Dep ${esc(t.departure_time || "09:00")}</span>
            <span style="color:#16a34a;">${(t.co2_saved_g / 1000).toFixed(2)} kg CO₂ saved</span>
          </div>
          <div class="saved-actions">
            <button class="secondary-btn-sm" data-reload="${t.id}">Reload</button>
            <button class="danger-btn-sm" data-delete="${t.id}">Delete</button>
          </div>
        </div>`
      )
      .join("");

    container.querySelectorAll("[data-delete]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        await fetch(`/api/saved-trips/${btn.dataset.delete}`, { method: "DELETE" });
        showToast("Saved trip deleted");
        loadSavedTrips();
      });
    });

    container.querySelectorAll("[data-reload]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const trip = trips.find((x) => String(x.id) === btn.dataset.reload);
        if (!trip) return;
        const oStop = state.stops.find((s) => s.name === trip.origin_label);
        const dStop = state.stops.find((s) => s.name === trip.dest_label);
        if (oStop) selectStop("origin", oStop);
        else if (trip.origin_lat != null) selectCustomCoords("origin", trip.origin_lat, trip.origin_lng, trip.origin_label);
        if (dStop) selectStop("dest", dStop);
        else if (trip.dest_lat != null) selectCustomCoords("dest", trip.dest_lat, trip.dest_lng, trip.dest_label);
        if (trip.departure_time) document.getElementById("departureTime").value = trip.departure_time;
        document.querySelector('.nav-tab[data-tab="planner"]').click();
        searchRoutes();
      });
    });
  }

  // --- Wire Events ---
  function init() {
    initTheme();
    initTabs();

    window.TransitMap.init(
      window.APP_CONFIG.defaultLat,
      window.APP_CONFIG.defaultLng,
      handleMapClick,
      (kind, stop) => {
        selectStop(kind, stop);
        showToast(`${kind === "origin" ? "Origin" : "Destination"}: ${stop.name}`);
      }
    );

    setupAutocomplete("originInput", "originSuggestions", "origin");
    setupAutocomplete("destInput", "destSuggestions", "dest");
    initGeolocation();

    document.getElementById("pickOriginBtn").addEventListener("click", () => setMapPickMode("origin"));
    document.getElementById("pickDestBtn").addEventListener("click", () => setMapPickMode("dest"));

    document.getElementById("swapBtn").addEventListener("click", () => {
      const tmp = state.origin;
      state.origin = state.dest;
      state.dest = tmp;
      const oIn = document.getElementById("originInput");
      const dIn = document.getElementById("destInput");
      [oIn.value, dIn.value] = [dIn.value, oIn.value];
    });

    document.querySelectorAll(".quick-presets .chip").forEach((chip) => {
      chip.addEventListener("click", () => {
        const o = state.stops.find((s) => s.id === chip.dataset.from);
        const d = state.stops.find((s) => s.id === chip.dataset.to);
        if (o && d) {
          selectStop("origin", o);
          selectStop("dest", d);
          searchRoutes();
        }
      });
    });

    document.getElementById("findRoutesBtn").addEventListener("click", searchRoutes);
    document.getElementById("saveTripBtn").addEventListener("click", saveCurrentTrip);
    document.getElementById("mlPredictForm").addEventListener("submit", runWhatIfPrediction);

    // Map controls
    document.getElementById("toggleMetroLines").addEventListener("change", (e) => window.TransitMap.toggleLayer("metro", e.target.checked));
    document.getElementById("toggleBusLines").addEventListener("change", (e) => window.TransitMap.toggleLayer("bus", e.target.checked));
    document.getElementById("toggleStops").addEventListener("change", (e) => window.TransitMap.toggleLayer("stops", e.target.checked));
    document.getElementById("toggleLiveBuses").addEventListener("change", (e) => window.TransitMap.toggleLayer("liveBuses", e.target.checked));
    document.getElementById("basemapSelect").addEventListener("change", (e) => window.TransitMap.setBasemap(e.target.value));
    document.getElementById("fitRouteBtn").addEventListener("click", () => window.TransitMap.fitCurrentRoute());

    // Comparison table sorting
    document.querySelectorAll("#compareTable th[data-sort]").forEach((th) => {
      th.addEventListener("click", () => {
        const key = th.dataset.sort;
        if (state.sortState.key === key) state.sortState.asc = !state.sortState.asc;
        else state.sortState = { key, asc: key !== "co2" && key !== "score" };
        if (state.currentResult) renderComparisonTable();
      });
    });

    // Set default day to today
    const jsDay = new Date().getDay();
    const pyDay = (jsDay + 6) % 7;
    document.getElementById("daySelect").value = String(pyDay);

    loadNetwork();
    loadHealthBadge();
    refreshLiveBuses();
    state.liveTimer = setInterval(refreshLiveBuses, 5000);
  }

  document.addEventListener("DOMContentLoaded", init);
})();
