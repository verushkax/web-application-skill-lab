/**
 * Leaflet.js interactive transit map module.
 * Handles basemaps, transit network layers, stop markers, route highlighting,
 * transfer rings, walking connectors, custom origin/dest pins, and live buses.
 */

window.TransitMap = (function () {
  let map = null;
  let basemapLayers = {};
  let currentBasemap = "light";

  let metroLayer = null;
  let busLayer = null;
  let stopsLayer = null;
  let routeLayer = null;
  let pinsLayer = null;
  let liveBusLayer = null;

  let stopMap = {};
  let mapClickHandler = null;
  let pinSelectCallback = null;

  const TILE_URLS = {
    light: {
      url: "https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png",
      attribution: "&copy; OpenStreetMap &copy; CARTO",
    },
    osm: {
      url: "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
      attribution: "&copy; OpenStreetMap contributors",
    },
    dark: {
      url: "https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png",
      attribution: "&copy; OpenStreetMap &copy; CARTO",
    },
  };

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function init(centerLat, centerLng, onMapClick, onPinStop) {
    mapClickHandler = onMapClick;
    pinSelectCallback = onPinStop;

    map = L.map("map", {
      center: [centerLat, centerLng],
      zoom: 12,
      zoomControl: true,
    });

    Object.entries(TILE_URLS).forEach(([key, cfg]) => {
      basemapLayers[key] = L.tileLayer(cfg.url, {
        attribution: cfg.attribution,
        maxZoom: 18,
      });
    });
    basemapLayers.light.addTo(map);

    metroLayer = L.layerGroup().addTo(map);
    busLayer = L.layerGroup(); // Hidden by default for cleaner canvas
    stopsLayer = L.layerGroup().addTo(map);
    routeLayer = L.layerGroup().addTo(map);
    pinsLayer = L.layerGroup().addTo(map);
    liveBusLayer = L.layerGroup().addTo(map);

    map.on("click", (e) => {
      if (mapClickHandler) {
        mapClickHandler(e.latlng.lat, e.latlng.lng);
      }
    });

    return map;
  }

  function setBasemap(style) {
    if (!basemapLayers[style] || style === currentBasemap) return;
    map.removeLayer(basemapLayers[currentBasemap]);
    basemapLayers[style].addTo(map);
    currentBasemap = style;
  }

  function renderNetwork(stops, lines) {
    stopMap = {};
    stops.forEach((s) => (stopMap[s.id] = s));

    metroLayer.clearLayers();
    busLayer.clearLayers();
    stopsLayer.clearLayers();

    lines.forEach((line) => {
      const latlngs = line.stops
        .filter((id) => stopMap[id])
        .map((id) => [stopMap[id].lat, stopMap[id].lng]);
      if (latlngs.length < 2) return;

      if (line.mode === "metro") {
        L.polyline(latlngs, {
          color: line.color,
          weight: 4,
          opacity: 0.45,
        })
          .bindTooltip(`${line.name}`, { sticky: true })
          .addTo(metroLayer);
      } else {
        L.polyline(latlngs, {
          color: line.color,
          weight: 2.5,
          opacity: 0.35,
          dashArray: "6, 6",
        })
          .bindTooltip(`${line.name}`, { sticky: true })
          .addTo(busLayer);
      }
    });

    stops.forEach((s) => {
      const hasMetro = s.modes.includes("metro");
      const hasBus = s.modes.includes("bus");
      const fillColor = hasMetro && hasBus ? "#2563eb" : hasMetro ? "#7c3aed" : "#0284c7";
      const marker = L.circleMarker([s.lat, s.lng], {
        radius: s.hub ? 5.5 : 4,
        color: "#ffffff",
        weight: 1.5,
        fillColor,
        fillOpacity: 0.9,
      });

      const modeBadges = s.modes
        .map((m) => `<span style="font-size:10px;font-weight:700;text-transform:uppercase;padding:1px 5px;border-radius:4px;background:${m === "metro" ? "#ede9fe" : "#e0f2fe"};color:${m === "metro" ? "#6d28d9" : "#0369a1"};margin-right:3px;">${m}</span>`)
        .join("");

      const popupContent = document.createElement("div");
      popupContent.style.minWidth = "175px";
      popupContent.innerHTML = `
        <div style="font-weight:700;font-size:13px;margin-bottom:2px;">${escapeHtml(s.name)}</div>
        <div style="font-size:11px;color:#64748b;margin-bottom:6px;">${escapeHtml(s.area)} • ${modeBadges}</div>
        <div style="display:flex;gap:6px;">
          <button data-role="origin" style="flex:1;padding:4px 6px;border:none;border-radius:6px;background:#16a34a;color:#fff;font-size:11px;font-weight:700;cursor:pointer;">Set Origin</button>
          <button data-role="dest" style="flex:1;padding:4px 6px;border:none;border-radius:6px;background:#dc2626;color:#fff;font-size:11px;font-weight:700;cursor:pointer;">Set Dest</button>
        </div>
      `;
      popupContent.querySelector('[data-role="origin"]').addEventListener("click", () => {
        if (pinSelectCallback) pinSelectCallback("origin", s);
        marker.closePopup();
      });
      popupContent.querySelector('[data-role="dest"]').addEventListener("click", () => {
        if (pinSelectCallback) pinSelectCallback("dest", s);
        marker.closePopup();
      });

      marker.bindPopup(popupContent);
      marker.bindTooltip(s.name, { direction: "top", offset: [0, -5] });
      marker.addTo(stopsLayer);
    });
  }

  function renderRoute(route, originInfo, destInfo) {
    routeLayer.clearLayers();
    pinsLayer.clearLayers();

    if (!route) return;

    const bounds = [];

    // Draw each segment
    route.segments.forEach((seg) => {
      if (!seg.coords || seg.coords.length < 2) return;
      seg.coords.forEach((c) => bounds.push(c));

      if (seg.mode === "walk") {
        L.polyline(seg.coords, {
          color: "#0d9488",
          weight: 5,
          opacity: 0.95,
          dashArray: "4, 9",
        })
          .bindTooltip(`${seg.line_name} • ${seg.distance_km} km (${seg.walk_min} min)`)
          .addTo(routeLayer);
      } else {
        // White outline for high contrast
        L.polyline(seg.coords, {
          color: "#ffffff",
          weight: 9.5,
          opacity: 0.85,
          lineJoin: "round",
          lineCap: "round",
        }).addTo(routeLayer);

        L.polyline(seg.coords, {
          color: seg.color,
          weight: 6,
          opacity: 0.96,
          lineJoin: "round",
          lineCap: "round",
        })
          .bindTooltip(
            `<b>${escapeHtml(seg.line_name)}</b><br/>${escapeHtml(seg.from_stop)} → ${escapeHtml(seg.to_stop)}<br/>${seg.distance_km} km • ${seg.in_vehicle_min} min`,
            { sticky: true }
          )
          .addTo(routeLayer);

        // Intermediate stop dots along active route
        (seg.stops || []).forEach((st) => {
          L.circleMarker([st.lat, st.lng], {
            radius: 4.2,
            color: seg.color,
            weight: 2,
            fillColor: "#ffffff",
            fillOpacity: 1,
          })
            .bindTooltip(st.name)
            .addTo(routeLayer);
        });
      }
    });

    // Highlight transfer hubs
    (route.transfer_points || []).forEach((tp) => {
      L.circleMarker([tp.lat, tp.lng], {
        radius: 9,
        color: "#f59e0b",
        weight: 3.5,
        fillColor: "#ffffff",
        fillOpacity: 1,
      })
        .bindPopup(
          `<div style="font-size:12px;">
            <strong style="color:#d97706;">Transfer Hub</strong><br/>
            <b>${escapeHtml(tp.name)}</b><br/>
            Switch: <b>${escapeHtml(tp.from_line)}</b> → <b>${escapeHtml(tp.to_line)}</b><br/>
            Walk: ${tp.walk_distance_km} km • ~${tp.transfer_time_min} min total
          </div>`
        )
        .addTo(routeLayer);
    });

    // Origin / Destination pins
    if (originInfo) {
      bounds.push([originInfo.lat, originInfo.lng]);
      const iconA = L.divIcon({
        className: "",
        html: `<div class="pin-marker" style="background:#16a34a;">A</div>`,
        iconSize: [22, 22],
        iconAnchor: [11, 11],
      });
      L.marker([originInfo.lat, originInfo.lng], { icon: iconA })
        .bindPopup(`<b>Origin:</b> ${escapeHtml(originInfo.name)}`)
        .addTo(pinsLayer);
    }

    if (destInfo) {
      bounds.push([destInfo.lat, destInfo.lng]);
      const iconB = L.divIcon({
        className: "",
        html: `<div class="pin-marker" style="background:#dc2626;">B</div>`,
        iconSize: [22, 22],
        iconAnchor: [11, 11],
      });
      L.marker([destInfo.lat, destInfo.lng], { icon: iconB })
        .bindPopup(`<b>Destination:</b> ${escapeHtml(destInfo.name)}`)
        .addTo(pinsLayer);
    }

    if (bounds.length >= 2) {
      map.fitBounds(bounds, { padding: [45, 45], maxZoom: 14 });
    }
  }

  function setTempPin(kind, lat, lng, label) {
    // Re-render marker on pinsLayer without wiping the other
    const tag = kind === "origin" ? "A" : "B";
    const bg = kind === "origin" ? "#16a34a" : "#dc2626";
    const icon = L.divIcon({
      className: "",
      html: `<div class="pin-marker" style="background:${bg};">${tag}</div>`,
      iconSize: [22, 22],
      iconAnchor: [11, 11],
    });
    L.marker([lat, lng], { icon })
      .bindPopup(`<b>${kind === "origin" ? "Origin" : "Destination"}:</b> ${escapeHtml(label)}`)
      .addTo(pinsLayer);
  }

  function renderLiveBuses(vehicles) {
    liveBusLayer.clearLayers();
    (vehicles || []).forEach((v) => {
      const icon = L.divIcon({
        className: "",
        html: `<div class="bus-marker-icon" style="background:${v.color};">${escapeHtml(v.line_code)}</div>`,
        iconSize: [36, 16],
        iconAnchor: [18, 8],
      });
      L.marker([v.lat, v.lng], { icon })
        .bindPopup(
          `<div style="font-size:12px;">
            <strong>${escapeHtml(v.line_name)}</strong><br/>
            Vehicle: ${escapeHtml(v.vehicle_id)}<br/>
            Next stop: ${escapeHtml(v.next_stop)}<br/>
            Speed: ${v.speed_kmh} km/h • Delay: +${v.delay_min} min<br/>
            Occupancy: ${escapeHtml(v.occupancy)}<br/>
            <span style="color:#d97706;font-size:10px;font-weight:700;">SIMULATED GTFS-RT</span>
          </div>`
        )
        .addTo(liveBusLayer);
    });
  }

  function toggleLayer(name, visible) {
    const mapObj = {
      metro: metroLayer,
      bus: busLayer,
      stops: stopsLayer,
      liveBuses: liveBusLayer,
    };
    const layer = mapObj[name];
    if (!layer) return;
    if (visible && !map.hasLayer(layer)) map.addLayer(layer);
    if (!visible && map.hasLayer(layer)) map.removeLayer(layer);
  }

  function fitCurrentRoute() {
    const layers = routeLayer.getLayers();
    if (layers.length === 0) {
      map.setView([window.APP_CONFIG.defaultLat, window.APP_CONFIG.defaultLng], 12);
      return;
    }
    const group = L.featureGroup(layers);
    map.fitBounds(group.getBounds(), { padding: [45, 45], maxZoom: 14 });
  }

  function invalidate() {
    if (map) setTimeout(() => map.invalidateSize(), 120);
  }

  return {
    init,
    setBasemap,
    renderNetwork,
    renderRoute,
    setTempPin,
    renderLiveBuses,
    toggleLayer,
    fitCurrentRoute,
    invalidate,
  };
})();
