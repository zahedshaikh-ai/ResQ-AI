"use strict";

const mapEsc = (v) => (window.escapeHTML ? window.escapeHTML(v) : String(v ?? ""));

const SEVERITY_COLORS = {
    LOW: "#10B981",
    MEDIUM: "#FACC15",
    HIGH: "#F97316",
    CRITICAL: "#EF4444"
};

const DISASTER_ICONS = {
    FIRE: "🔥",
    FLOOD: "🌊",
    EARTHQUAKE: "⛰️",
    CYCLONE: "🌪️",
    STORM: "🌪️",
    LANDSLIDE: "🪨",
    HEATWAVE: "🌡️",
    LIGHTNING: "⚡",
    "ROAD ACCIDENT": "🚗",
    ACCIDENT: "🚗",
    HAZMAT: "☣️",
    DEFAULT: "📍"
};

// Category colors matching operational legend
const CATEGORY_COLORS = {
    flood: "#3B82F6",      // blue
    fire: "#EF4444",       // red
    earthquake: "#F97316", // orange
    cyclone: "#A855F7",    // purple
    storm: "#A855F7",
    landslide: "#92400E",  // brown
    heatwave: "#EAB308",   // yellow
    other: "#64748B",      // gray
};

const _mapNotify = (msg, type = "info") => {
    if (window.showToast) window.showToast(msg, type);
};

const MapEngine = {
    map: null,
    userLocation: null,
    incidentMarkers: [],
    rawIncidents: [],
    rawShelters: [],
    externalEvents: [],

    // Layers
    incidentLayer: null,
    externalLayer: null,
    shelterLayer: null,
    riskLayer: null,
    radarLayer: null,
    radarTileUrl: null,
    searchMarker: null,
    pickMarker: null,

    layerState: {
        live: true,
        events: false,
        radar: false,
        risk: false
    },

    isPickMode: false,

    init() {
        this.map = L.map("map", {
            zoomControl: false,
            minZoom: 3,
            maxZoom: 19
        }).setView([20.5937, 78.9629], 5);

        L.control.zoom({ position: "bottomright" }).addTo(this.map);

        window.map = this.map;

        // Free open-source OpenStreetMap tiles (styled dark via CSS filter; zero API key required)
        L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
            attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
            maxZoom: 19,
            className: "resq-dark-tiles",
        }).addTo(this.map);

        this.incidentLayer = L.layerGroup().addTo(this.map);
        this.externalLayer = L.layerGroup();
        this.shelterLayer = L.layerGroup().addTo(this.map);
        this.riskLayer = L.layerGroup();

        this.initControls();
        this.loadUserLocation();
        this.loadIncidents();
        this.loadShelters();

        window.addEventListener("resize", () => {
            setTimeout(() => this.map.invalidateSize(), 150);
        });

        this.map.on("click", (e) => this.handleMapClick(e));
    },

    initControls() {
        const searchInput = document.querySelector(".map-floating-search input");
        if (searchInput) {
            searchInput.addEventListener("keydown", (e) => {
                if (e.key === "Enter") {
                    e.preventDefault();
                    this.handleSearch(searchInput.value.trim());
                }
            });
        }

        const layerButtons = document.querySelectorAll(".map-floating-layers .layer-btn");
        layerButtons.forEach((btn) => {
            btn.addEventListener("click", () => {
                const layerName = btn.textContent.trim().toLowerCase();
                this.toggleLayer(layerName, btn);
            });
        });

        const scrubber = document.querySelector(".map-floating-scrubber input.scrubber");
        if (scrubber) {
            scrubber.addEventListener("input", (e) => {
                this.handleScrubber(parseInt(e.target.value, 10));
            });
        }
    },

    loadUserLocation() {
        if (!navigator.geolocation) return;

        navigator.geolocation.getCurrentPosition(
            ({ coords }) => {
                const lat = coords.latitude;
                const lng = coords.longitude;
                this.userLocation = { lat, lng };

                const pulseIcon = L.divIcon({
                    className: "user-loc-pin",
                    html: `<div style="background:#22C7F2; width:14px; height:14px; border-radius:50%; box-shadow:0 0 16px #22C7F2; border:2px solid #fff;"></div>`,
                    iconSize: [14, 14],
                    iconAnchor: [7, 7]
                });

                L.marker([lat, lng], { icon: pulseIcon })
                    .addTo(this.map)
                    .bindPopup("<strong>📍 Current Location</strong><br>GPS Acquired");

                this.map.setView([lat, lng], 12);
                this.fetchNearestShelter(lat, lng);

                if (window.DashboardEngine) {
                    window.DashboardEngine.loadWeather(lat, lng);
                    window.DashboardEngine.loadPredictiveRisk(lat, lng);
                }
            },
            (error) => console.warn("Location unavailable:", error.message),
            { enableHighAccuracy: true, timeout: 8000 }
        );
    },

    async fetchNearestShelter(lat, lng) {
        try {
            const res = await fetch(`/api/shelters/nearest?lat=${encodeURIComponent(lat)}&lon=${encodeURIComponent(lng)}`);
            const data = await res.json();
            const s = data.nearest_shelter;

            const recName = document.getElementById("recommended-name");
            const recDist = document.getElementById("recommended-distance");
            const recBeds = document.getElementById("recommended-beds");
            const recStatus = document.getElementById("recommended-status");
            const recMedical = document.getElementById("recommended-medical");
            const recDir = document.getElementById("recommended-directions");

            if (data.success && s) {
                const distVal = s.distance_km ?? s.distance;
                if (recName) recName.textContent = s.name;
                if (recDist) recDist.textContent = distVal != null ? `${distVal} km` : "—";
                if (recBeds) recBeds.textContent = `${s.available ?? Math.max(0, (s.capacity || 0) - (s.occupied || 0))} / ${s.capacity || 0} beds free`;
                if (recStatus) recStatus.textContent = `Status: ${s.status || "OPEN"}`;
                if (recMedical) recMedical.textContent = s.medical ? " • 🏥 Medical Support" : "";
                if (recDir && s.latitude != null && s.longitude != null) {
                    recDir.href = `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(s.latitude)},${encodeURIComponent(s.longitude)}`;
                    recDir.style.display = "inline-block";
                }
            } else {
                if (recName) recName.textContent = "None Open";
                if (recDist) recDist.textContent = "—";
                if (recBeds) recBeds.textContent = "No open shelters found near coordinates.";
                if (recDir) recDir.style.display = "none";
            }
        } catch (err) {
            console.error("Nearest Shelter Error:", err);
        }
    },

    async loadIncidents() {
        try {
            const res = await fetch("/api/incidents");
            const data = await res.json();
            const incidents = Array.isArray(data) ? data : (data.incidents || []);
            this.rawIncidents = incidents;

            this.renderIncidents(incidents);
            this.updateIncidentList(incidents);
            this.renderRiskBuffers(incidents);
        } catch (error) {
            console.error("Failed to load incidents:", error);
        }
    },

    renderIncidents(incidents) {
        this.incidentLayer.clearLayers();
        this.incidentMarkers = [];

        incidents.forEach((inc) => {
            const lat = parseFloat(inc.lat ?? inc.latitude);
            const lng = parseFloat(inc.lng ?? inc.longitude);

            if (isNaN(lat) || isNaN(lng) || (lat === 0 && lng === 0) || lat < -90 || lat > 90 || lng < -180 || lng > 180) {
                return;
            }

            const sev = String(inc.severity || "LOW").toUpperCase();
            const catKey = String(inc.type || "other").toLowerCase().trim();
            const color = CATEGORY_COLORS[catKey] || SEVERITY_COLORS[sev] || SEVERITY_COLORS.LOW;
            const ringColor = SEVERITY_COLORS[sev] || color;
            const icon = DISASTER_ICONS[String(inc.type).toUpperCase()] || DISASTER_ICONS.DEFAULT;
            const status = inc.status || "ACTIVE";
            const ts = inc.timestamp ? new Date(inc.timestamp).toLocaleString() : "Recent";
            const incId = Number(inc.id);

            const popupHTML = `
                <div class="inc-popup">
                    <div class="inc-popup-title">${icon} ${mapEsc(inc.type || "Disaster")}</div>
                    <div class="inc-popup-row"><span class="inc-popup-label">Source</span><span class="feed-badge-user">User Report (Unverified)</span></div>
                    <div class="inc-popup-row"><span class="inc-popup-label">Severity</span><span class="inc-sev-badge inc-sev-${mapEsc(sev)}">${mapEsc(sev)}</span></div>
                    <div class="inc-popup-row"><span class="inc-popup-label">Status</span><strong>${mapEsc(status)}</strong></div>
                    <div class="inc-popup-row" style="margin-top:6px;"><span style="color:#CBD5E1; font-size:12px;">${mapEsc(inc.description || "No description provided.")}</span></div>
                    <div class="inc-popup-row" style="margin-top:6px; font-size:10px; color:#64748B;"><span>Reported</span><span>${mapEsc(ts)}</span></div>
                    <button type="button" class="popup-manage-btn" onclick="DashboardEngine.openIncidentDetailModal(${incId})">Inspect Timeline / Manage</button>
                </div>`;

            const marker = L.circleMarker([lat, lng], {
                radius: sev === "CRITICAL" ? 12 : sev === "HIGH" ? 10 : 8,
                color: ringColor,
                fillColor: color,
                fillOpacity: 0.85,
                weight: sev === "CRITICAL" ? 3 : 2
            }).bindPopup(popupHTML);

            marker.incidentData = inc;
            this.incidentMarkers.push(marker);
            this.incidentLayer.addLayer(marker);
        });
    },

    renderRiskBuffers(incidents) {
        this.riskLayer.clearLayers();

        incidents.forEach((inc) => {
            const lat = parseFloat(inc.lat ?? inc.latitude);
            const lng = parseFloat(inc.lng ?? inc.longitude);
            const sev = String(inc.severity || "LOW").toUpperCase();

            if (isNaN(lat) || isNaN(lng) || (lat === 0 && lng === 0)) return;

            if (sev === "CRITICAL" || sev === "HIGH") {
                const radiusMeters = sev === "CRITICAL" ? 6000 : 3000;
                const circleColor = sev === "CRITICAL" ? "#EF4444" : "#F97316";

                const circle = L.circle([lat, lng], {
                    radius: radiusMeters,
                    color: circleColor,
                    fillColor: circleColor,
                    fillOpacity: 0.15,
                    weight: 1.5,
                    dashArray: "4, 6"
                }).bindPopup(`<strong>Hazard Danger Zone</strong><br>Radius: ${radiusMeters / 1000} km buffer around ${mapEsc(inc.type)}`);

                this.riskLayer.addLayer(circle);
            }
        });
    },

    async loadShelters() {
        try {
            const res = await fetch("/api/shelters");
            const data = await res.json();
            if (!data.success && !Array.isArray(data)) return;

            const shelters = Array.isArray(data) ? data : (data.shelters || []);
            this.rawShelters = shelters;
            this.renderShelters(shelters);
        } catch (error) {
            console.error("Failed to load shelters:", error);
        }
    },

    renderShelters(shelters) {
        this.shelterLayer.clearLayers();

        shelters.forEach((s) => {
            const lat = parseFloat(s.latitude);
            const lng = parseFloat(s.longitude);
            if (isNaN(lat) || isNaN(lng)) return;

            const status = String(s.status || "OPEN").toUpperCase();
            const color = status === "OPEN" ? "#10B981" : status === "FULL" ? "#EF4444" : "#6B7280";
            const avail = s.available ?? Math.max(0, (s.capacity || 0) - (s.occupied || 0));

            const popupHTML = `
                <div class="shelter-popup">
                    <div class="inc-popup-title" style="color:#10B981;">🏠 ${mapEsc(s.name)}</div>
                    <div class="inc-popup-row"><span class="inc-popup-label">Status</span><strong style="color:${color};">${mapEsc(status)}</strong></div>
                    <div class="inc-popup-row"><span class="inc-popup-label">Capacity</span><strong>${Number(s.capacity || 0)} beds</strong></div>
                    <div class="inc-popup-row"><span class="inc-popup-label">Occupied</span><strong>${Number(s.occupied || 0)}</strong></div>
                    <div class="inc-popup-row"><span class="inc-popup-label">Available</span><strong style="color:#34D399;">${Number(avail)} beds</strong></div>
                    <div style="font-size:11px; color:#94A3B8; margin: 8px 0;">📍 ${mapEsc(s.address || "Designated Emergency Center")}</div>
                    <div class="inc-popup-row" style="font-size:11px; margin-bottom:8px;">
                        <span>${s.medical ? "🏥 Med" : ""} ${s.food ? "🍞 Food" : ""} ${s.water ? "💧 Water" : ""} ${s.electricity ? "⚡ Power" : ""}</span>
                    </div>
                    ${s.phone_is_demo
                        ? `<div style="font-size:10px; color:#F59E0B; background:rgba(245,158,11,0.12); border:1px solid rgba(245,158,11,0.3); padding:5px 7px; border-radius:6px; margin-bottom:8px;">⚠ Demo listing — placeholder contact excluded. Call <a href="tel:112" style="color:#FBBF24; font-weight:700;">112</a> for real emergencies.</div>`
                        : (s.phone
                            ? `<div style="font-size:11px; color:#60A5FA; margin-bottom:8px;">📞 ${mapEsc(s.phone)} <span style="color:#94A3B8; font-size:10px;">(unverified)</span></div>`
                            : `<div style="font-size:10px; color:#94A3B8; margin-bottom:8px;">Call <a href="tel:112" style="color:#FBBF24; font-weight:700;">112</a> for emergencies.</div>`)}
                    <a href="https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(lat)},${encodeURIComponent(lng)}" target="_blank" rel="noopener noreferrer"
                       style="display:block; text-align:center; background:rgba(34,199,242,0.15); color:#22C7F2; padding:6px; border-radius:6px; font-size:11px; font-weight:600; text-decoration:none;">
                       Get Directions ↗
                    </a>
                </div>`;

            const shelterMarker = L.circleMarker([lat, lng], {
                radius: 9,
                color: color,
                fillColor: color,
                fillOpacity: 0.9,
                weight: 2
            }).bindPopup(popupHTML);

            this.shelterLayer.addLayer(shelterMarker);
        });
    },

    updateIncidentList(incidents) {
        const listEl = document.getElementById("incident-list");
        const countEl = document.getElementById("incident-panel-count");
        if (!listEl) return;

        if (!incidents || incidents.length === 0) {
            listEl.innerHTML = '<p class="no-data">No matching incidents recorded.</p>';
            if (countEl) countEl.textContent = "0 incidents";
            return;
        }

        if (countEl) countEl.textContent = `${incidents.length} incident(s)`;
        const sorted = [...incidents];

        listEl.innerHTML = sorted.map((inc) => {
            const icon = DISASTER_ICONS[String(inc.type).toUpperCase()] || DISASTER_ICONS.DEFAULT;
            const sev = String(inc.severity || "LOW").toUpperCase();
            const ts = inc.timestamp ? new Date(inc.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "Recent";
            const lat = parseFloat(inc.lat ?? inc.latitude);
            const lng = parseFloat(inc.lng ?? inc.longitude);
            const incId = Number(inc.id);

            return `
                <div class="incident-item" onclick="DashboardEngine.openIncidentDetailModal(${incId})" style="cursor:pointer;" title="Click to manage incident">
                    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px;">
                        <strong>${icon} ${mapEsc(inc.type || "Unknown")}</strong>
                        <span class="inc-sev-badge inc-sev-${mapEsc(sev)}">${mapEsc(sev)}</span>
                    </div>
                    <div style="color:#9CA3AF; font-size:11px; margin-bottom:6px;">${mapEsc(inc.description || "—")}</div>
                    <div class="incident-card-actions">
                        <span style="font-size:10px; color:#64748B;">${mapEsc(inc.status || "ACTIVE")} • ${mapEsc(ts)}</span>
                        <button type="button" class="incident-mini-btn" onclick="event.stopPropagation(); MapEngine.flyToCoord(${lat}, ${lng});">Locate 📍</button>
                    </div>
                </div>`;
        }).join("");
    },

    flyToCoord(lat, lng) {
        if (!isNaN(lat) && !isNaN(lng) && lat !== 0 && lng !== 0) {
            this.map.flyTo([lat, lng], 14, { animate: true, duration: 1.2 });
            const found = this.incidentMarkers.find((m) => {
                const ll = m.getLatLng();
                return Math.abs(ll.lat - lat) < 0.0001 && Math.abs(ll.lng - lng) < 0.0001;
            });
            if (found) {
                setTimeout(() => found.openPopup(), 1250);
            }
        }
    },

    async toggleLayer(name, btn) {
        if (name === "live") {
            this.layerState.live = !this.layerState.live;
            if (this.layerState.live) {
                this.incidentLayer.addTo(this.map);
                this.shelterLayer.addTo(this.map);
                btn.classList.add("active");
            } else {
                this.map.removeLayer(this.incidentLayer);
                this.map.removeLayer(this.shelterLayer);
                btn.classList.remove("active");
            }
        } else if (name === "events") {
            this.layerState.events = !this.layerState.events;
            if (this.layerState.events) {
                const loaded = await this.loadExternalEvents();
                if (loaded) {
                    this.externalLayer.addTo(this.map);
                    btn.classList.add("active");
                } else {
                    this.layerState.events = false;
                    btn.classList.remove("active");
                }
            } else {
                this.map.removeLayer(this.externalLayer);
                btn.classList.remove("active");
            }
        } else if (name === "radar") {
            this.layerState.radar = !this.layerState.radar;
            if (this.layerState.radar) {
                const loaded = await this.enableRainViewerRadar();
                if (loaded) {
                    btn.classList.add("active");
                } else {
                    this.layerState.radar = false;
                    btn.classList.remove("active");
                }
            } else {
                if (this.radarLayer) this.map.removeLayer(this.radarLayer);
                btn.classList.remove("active");
            }
        } else if (name === "risk") {
            this.layerState.risk = !this.layerState.risk;
            if (this.layerState.risk) {
                this.riskLayer.addTo(this.map);
                btn.classList.add("active");
            } else {
                this.map.removeLayer(this.riskLayer);
                btn.classList.remove("active");
            }
        }
    },

    async loadExternalEvents() {
        try {
            const res = await fetch("/api/disasters/events?limit=50");
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            const data = await res.json();
            if (!data.available) {
                _mapNotify("Official global hazard feeds (USGS / NASA EONET) are currently offline.", "warning");
                return false;
            }
            const events = Array.isArray(data.events) ? data.events : [];
            this.externalEvents = events;
            this.externalLayer.clearLayers();

            events.forEach((ev) => {
                const lat = parseFloat(ev.latitude);
                const lng = parseFloat(ev.longitude);
                if (isNaN(lat) || isNaN(lng) || (lat === 0 && lng === 0)) return;
                const cat = String(ev.category || "other").toLowerCase();
                const color = CATEGORY_COLORS[cat] || CATEGORY_COLORS.other;
                const safeUrl = ev.source_url && /^https?:\/\//i.test(ev.source_url) ? ev.source_url : "https://earthquake.usgs.gov/";
                const ts = ev.timestamp ? new Date(ev.timestamp).toLocaleString() : "Recent";
                const magRow = ev.magnitude != null ? `<div class="inc-popup-row"><span class="inc-popup-label">Magnitude</span><strong>M ${mapEsc(ev.magnitude)}</strong></div>` : "";
                const popupHTML = `
                    <div class="inc-popup">
                        <div class="inc-popup-title">${mapEsc(ev.title || "Global Hazard Event")}</div>
                        <div class="inc-popup-row"><span class="inc-popup-label">Feed</span><span class="feed-badge-official">Official External Feed</span></div>
                        <div class="inc-popup-row"><span class="inc-popup-label">Category</span><strong>${mapEsc(cat.toUpperCase())}</strong></div>
                        ${magRow}
                        <div class="inc-popup-row"><span class="inc-popup-label">Source</span><span>${mapEsc(ev.source || "External Feed")}</span></div>
                        <div class="inc-popup-row"><span class="inc-popup-label">Updated</span><span>${mapEsc(ts)}</span></div>
                        <a href="${mapEsc(safeUrl)}" target="_blank" rel="noopener noreferrer" class="popup-manage-btn" style="display:block;text-align:center;text-decoration:none;">View Source ↗</a>
                    </div>`;
                L.circleMarker([lat, lng], {
                    radius: ev.severity === "CRITICAL" ? 11 : 8,
                    color: "#FFFFFF",
                    fillColor: color,
                    fillOpacity: 0.78,
                    weight: 2,
                    dashArray: "3, 3",
                }).bindPopup(popupHTML).addTo(this.externalLayer);
            });
            _mapNotify(
                data.stale
                    ? `Showing ${events.length} cached external hazard events (stale).`
                    : `Loaded ${events.length} live events from USGS & NASA EONET.`,
                data.stale ? "warning" : "success"
            );
            return true;
        } catch (err) {
            console.warn("External disaster feed error:", err.message);
            _mapNotify("Unable to load USGS / NASA EONET feeds right now.", "warning");
            return false;
        }
    },

    async enableRainViewerRadar() {
        try {
            const res = await fetch("https://api.rainviewer.com/public/weather-maps.json");
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            const data = await res.json();

            const nowcast = data.radar?.nowcast || [];
            const past = data.radar?.past || [];
            const latestFrame = nowcast.length > 0 ? nowcast[nowcast.length - 1] : (past.length > 0 ? past[past.length - 1] : null);
            if (!latestFrame || !latestFrame.path) {
                throw new Error("No radar frames published by RainViewer.");
            }

            const host = data.host || "https://tilecache.rainviewer.com";
            const tileUrl = `${host}${latestFrame.path}/256/{z}/{x}/{y}/2/1_1.png`;

            if (this.radarLayer && this.radarTileUrl !== tileUrl) {
                this.map.removeLayer(this.radarLayer);
                this.radarLayer = null;
            }
            if (!this.radarLayer) {
                this.radarTileUrl = tileUrl;
                this.radarLayer = L.tileLayer(tileUrl, {
                    opacity: 0.65,
                    zIndex: 400,
                    maxNativeZoom: 7,
                    maxZoom: 19,
                    attribution: '&copy; <a href="https://www.rainviewer.com/">RainViewer</a>'
                });
            }
            this.radarLayer.addTo(this.map);
            return true;
        } catch (err) {
            console.warn("RainViewer radar unavailable:", err.message);
            _mapNotify("Precipitation radar is temporarily unavailable (offline or unreachable).", "warning");
            return false;
        }
    },

    async handleSearch(query) {
        if (!query) return;

        const coordRegex = /^(-?\d+(\.\d+)?)[,\s]+(-?\d+(\.\d+)?)$/;
        const match = query.match(coordRegex);

        if (match) {
            const lat = parseFloat(match[1]);
            const lng = parseFloat(match[3]);
            if (lat >= -90 && lat <= 90 && lng >= -180 && lng <= 180) {
                this.setSearchPin(lat, lng, `Coordinates: ${lat.toFixed(4)}, ${lng.toFixed(4)}`);
                return;
            }
        }

        try {
            const url = `https://nominatim.openstreetmap.org/search?format=json&q=${encodeURIComponent(query)}&limit=1`;
            const res = await fetch(url);
            const data = await res.json();
            if (data && data.length > 0) {
                const lat = parseFloat(data[0].lat);
                const lon = parseFloat(data[0].lon);
                this.setSearchPin(lat, lon, data[0].display_name);
            } else {
                _mapNotify(`Location "${query}" not found.`, "warning");
            }
        } catch (err) {
            console.error("Geocoding failed:", err);
            _mapNotify("Location search is currently unavailable.", "warning");
        }
    },

    setSearchPin(lat, lng, title) {
        if (this.searchMarker) this.map.removeLayer(this.searchMarker);

        this.searchMarker = L.marker([lat, lng]).addTo(this.map)
            .bindPopup(`<strong>🔍 Location Found</strong><br><span style="font-size:11px;">${mapEsc(title)}</span>`)
            .openPopup();

        this.map.flyTo([lat, lng], 13, { animate: true, duration: 1.2 });
        this.fetchNearestShelter(lat, lng);

        if (window.DashboardEngine) {
            window.DashboardEngine.loadWeather(lat, lng);
            window.DashboardEngine.loadPredictiveRisk(lat, lng);
        }
    },

    handleScrubber(value) {
        const timeLabel = document.querySelector(".scrubber-time");
        if (!this.rawIncidents || this.rawIncidents.length === 0) return;

        if (value >= 98) {
            if (timeLabel) timeLabel.textContent = "Now";
            this.renderIncidents(this.rawIncidents);
            return;
        }

        const count = Math.max(1, Math.round((value / 100) * this.rawIncidents.length));
        const filtered = this.rawIncidents.slice(0, count);

        if (timeLabel) {
            timeLabel.textContent = `${filtered.length} / ${this.rawIncidents.length}`;
        }
        this.renderIncidents(filtered);
    },

    handleMapClick(e) {
        const lat = e.latlng.lat;
        const lng = e.latlng.lng;

        const modal = document.getElementById("emergency-modal");
        const modalLat = document.getElementById("modal-lat");
        const modalLng = document.getElementById("modal-lng");

        if (modal && modal.classList.contains("active") && modalLat && modalLng) {
            modalLat.value = lat.toFixed(5);
            modalLng.value = lng.toFixed(5);

            if (this.pickMarker) this.map.removeLayer(this.pickMarker);
            this.pickMarker = L.marker([lat, lng])
                .addTo(this.map)
                .bindPopup("📍 Selected Emergency Location")
                .openPopup();

            if (this.isPickMode) {
                this.isPickMode = false;
                const feedback = document.getElementById("modal-feedback");
                if (feedback) {
                    feedback.className = "modal-feedback success";
                    feedback.textContent = `Coordinates captured: ${lat.toFixed(4)}, ${lng.toFixed(4)}`;
                }
            }
        }
    }
};

window.refreshAll = () => {
    MapEngine.loadIncidents();
    MapEngine.loadShelters();
    if (window.refreshDashboard) window.refreshDashboard();
};

window.createIncidentFromVision = async function(visionData) {
    const validTypes = ["FLOOD", "FIRE", "EARTHQUAKE", "STORM", "ROAD ACCIDENT", "HAZMAT", "OTHER"];
    const rawType = String(visionData.disaster || "OTHER").toUpperCase();
    const mappedType = validTypes.includes(rawType) ? rawType : "OTHER";
    const severity = String(visionData.severity || "MEDIUM").toUpperCase();
    const desc = `Vision AI Detection (${visionData.scene || "Field Photo"}): ${visionData.damage || "Damage reported."}`;

    if (MapEngine.userLocation?.lat == null || MapEngine.userLocation?.lng == null) {
        const modal = document.getElementById("emergency-modal");
        if (modal) {
            const typeEl = document.getElementById("modal-type");
            const sevEl = document.getElementById("modal-severity");
            const descEl = document.getElementById("modal-description");
            const fb = document.getElementById("modal-feedback");
            if (typeEl) typeEl.value = mappedType;
            if (sevEl && ["LOW", "MEDIUM", "HIGH", "CRITICAL"].includes(severity)) sevEl.value = severity;
            if (descEl) descEl.value = desc;
            modal.classList.add("active");
            if (fb) {
                fb.className = "modal-feedback error";
                fb.textContent = "GPS location unavailable — click 'Pick on Map' or enter coordinates before dispatching this Vision AI incident.";
            }
        }
        return;
    }

    const payload = {
        type: mappedType,
        severity: ["LOW", "MEDIUM", "HIGH", "CRITICAL"].includes(severity) ? severity : "MEDIUM",
        description: desc,
        latitude: MapEngine.userLocation.lat,
        longitude: MapEngine.userLocation.lng
    };

    try {
        const res = await fetch("/api/incidents", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (res.ok && data.success) {
            window.refreshAll();
            _mapNotify(`Incident #${data.incident?.id || ""} logged from Vision AI (no responder dispatched).`, "success");
        } else {
            _mapNotify(data.error || `Could not create incident (HTTP ${res.status}).`, "error");
        }
    } catch (err) {
        console.error("Failed to create incident from vision:", err);
        _mapNotify("Failed to create incident from Vision AI analysis.", "error");
    }
};

window.MapEngine = MapEngine;
document.addEventListener("DOMContentLoaded", () => MapEngine.init());
