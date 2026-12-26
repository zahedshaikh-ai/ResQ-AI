"use strict";

const esc = (v) => (window.escapeHTML ? window.escapeHTML(v) : String(v ?? ""));

const DashboardEngine = {
    currentCoords: { lat: null, lon: null },
    activeIncidentId: null,
    activeIncidentData: null,
    deleteArmedId: null,
    deleteShelterArmedId: null,
    cachedShelters: [],
    filterTimer: null,

    init() {
        this.initDate();
        this.initSidebarNav();
        this.initMobileDrawer();
        this.loadWeather();
        this.loadPredictiveRisk();
        this.loadShelterStatistics();
        this.loadIncidentAnalytics();
        this.initEmergencyModal();
        this.initIncidentFilters();
        this.initIncidentDetailModal();
        this.initSheltersModal();

        // Auto-refresh interval (every 60 seconds)
        setInterval(() => {
            this.loadWeather(this.currentCoords.lat, this.currentCoords.lon);
            this.loadPredictiveRisk(this.currentCoords.lat, this.currentCoords.lon);
            this.loadShelterStatistics();
            this.loadIncidentAnalytics();
        }, 60000);
    },

    initDate() {
        const dateEl = document.getElementById("current-date");
        if (dateEl) {
            const now = new Date();
            const options = { weekday: "short", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" };
            dateEl.textContent = now.toLocaleDateString("en-US", options);
        }
    },

    initSidebarNav() {
        const links = document.querySelectorAll(".sidebar-nav-p4 a");
        links.forEach((link) => {
            link.addEventListener("click", () => {
                if (link.getAttribute("href")?.startsWith("#") || link.id === "nav-shelters-link") {
                    links.forEach((l) => l.classList.remove("active"));
                    link.classList.add("active");
                }
            });
        });
    },

    initMobileDrawer() {
        const sidebar = document.getElementById("cc-sidebar");
        const backdrop = document.getElementById("sidebar-backdrop");
        const openBtn = document.getElementById("mobile-nav-toggle");
        const closeBtn = document.getElementById("mobile-nav-close");
        if (!sidebar || !openBtn) return;

        const setOpen = (open) => {
            sidebar.classList.toggle("drawer-open", open);
            backdrop?.classList.toggle("active", open);
            openBtn.setAttribute("aria-expanded", open ? "true" : "false");
        };

        openBtn.addEventListener("click", () => setOpen(!sidebar.classList.contains("drawer-open")));
        closeBtn?.addEventListener("click", () => setOpen(false));
        backdrop?.addEventListener("click", () => setOpen(false));
        sidebar.querySelectorAll("nav a").forEach((a) => {
            a.addEventListener("click", () => setOpen(false));
        });
    },

    _coordQuery(lat, lon) {
        if (lat !== null && lat !== undefined && lon !== null && lon !== undefined) {
            return `?lat=${encodeURIComponent(lat)}&lon=${encodeURIComponent(lon)}`;
        }
        return "";
    },

    async loadWeather(lat = this.currentCoords.lat, lon = this.currentCoords.lon) {
        if (lat !== null && lat !== undefined && lon !== null && lon !== undefined) {
            this.currentCoords = { lat, lon };
        }
        const qs = this._coordQuery(this.currentCoords.lat, this.currentCoords.lon);

        try {
            const response = await fetch(`/api/weather${qs}`);
            if (!response.ok) throw new Error(`HTTP ${response.status}`);

            const data = await response.json();
            const cityBadge = document.getElementById("weather-city-label");

            if (data.success && data.weather) {
                const w = data.weather;
                const isOnline = w.available !== false;

                if (cityBadge) {
                    cityBadge.textContent = isOnline ? (w.city || "Live Station") : "Weather Offline";
                }

                const setEl = (id, val) => {
                    const el = document.getElementById(id);
                    if (el) el.textContent = val;
                };

                setEl("temperature", isOnline && w.temperature != null ? `${w.temperature} °C` : "Offline");
                setEl("feels-like", isOnline && w.feels_like != null ? `${w.feels_like} °C` : "—");
                setEl("humidity", isOnline && w.humidity != null ? `${w.humidity}%` : "—");
                setEl("wind", isOnline && w.wind != null ? `${w.wind} km/h` : "—");
                setEl("precipitation", isOnline && w.precipitation != null ? `Precip: ${w.precipitation} mm` : "Precip: —");
                setEl("pressure", isOnline && w.pressure != null ? `${w.pressure} hPa` : "—");
                setEl("visibility", isOnline && w.visibility != null ? `${w.visibility} km` : "—");
                setEl("wind-direction", w.wind_direction || "—");
                setEl("clouds", isOnline && w.clouds != null ? `${w.clouds}%` : "—");
                setEl("sunrise", w.sunrise || "—");
                setEl("sunset", w.sunset || "—");

                const srcEl = document.getElementById("weather-source-note");
                if (srcEl) {
                    const updated = w.last_updated ? new Date(w.last_updated).toLocaleTimeString() : "";
                    const staleLabel = w.stale ? " [STALE CACHE]" : (w.cached ? " [cached]" : "");
                    srcEl.textContent = isOnline
                        ? `${w.attribution || w.source || "Live Weather"}${staleLabel}${updated ? ` • Updated ${updated}` : ""}`
                        : "Weather feeds currently unreachable — no fabricated readings shown.";
                }

                this.updateAlerts(w.alerts, isOnline);
            }

            if (data.air_quality) {
                const aqiEl = document.getElementById("aqi");
                const aqiStat = document.getElementById("aqi-status");
                if (aqiEl) aqiEl.textContent = data.air_quality.aqi != null ? data.air_quality.aqi : "N/A";
                if (aqiStat) aqiStat.textContent = data.air_quality.status || "Unavailable";
            }

            if (data.uv) {
                const uvEl = document.getElementById("uv-index");
                const uvStat = document.getElementById("uv-level");
                if (uvEl) uvEl.textContent = data.uv.uv_index != null ? data.uv.uv_index : "N/A";
                if (uvStat) uvStat.textContent = data.uv.uv_level || "Unavailable";
            }
        } catch (error) {
            console.error("Failed to load weather:", error);
            const alertsEl = document.getElementById("weather-alerts");
            if (alertsEl) {
                alertsEl.innerHTML = `<div class="weather-alert high">⚠️ Live weather service unavailable.</div>`;
            }
        }

        await this.loadForecast(this.currentCoords.lat, this.currentCoords.lon);
    },

    async loadForecast(lat = this.currentCoords.lat, lon = this.currentCoords.lon) {
        const container = document.getElementById("weather-forecast-strip");
        if (!container) return;

        const qs = this._coordQuery(lat, lon);
        try {
            const res = await fetch(`/api/weather/forecast${qs}`);
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            const data = await res.json();
            const days = Array.isArray(data.forecast) ? data.forecast : [];

            if (days.length === 0) {
                container.innerHTML = `<span class="no-data">5-day forecast unavailable while meteorological telemetry is offline.</span>`;
                return;
            }

            container.innerHTML = days.slice(0, 5).map((d) => `
                <div class="forecast-day-card">
                    <span class="forecast-day-name">${esc((d.day_name || d.date || "").slice(0, 3))} <small style="color:var(--text-muted);">${esc((d.date || "").slice(5))}</small></span>
                    <span class="forecast-day-cond">${esc(d.condition || "Clear")}</span>
                    <span class="forecast-day-temps">${esc(d.min_temp)}° / ${esc(d.max_temp)}°C</span>
                    <span class="forecast-day-rain">Rain: ${esc(d.rain_mm ?? 0)} mm</span>
                </div>
            `).join("");
        } catch (err) {
            console.error("Forecast Error:", err);
            container.innerHTML = `<span class="no-data">Unable to load 5-day forecast.</span>`;
        }
    },

    async loadPredictiveRisk(lat = this.currentCoords.lat, lon = this.currentCoords.lon) {
        const qs = this._coordQuery(lat, lon);
        try {
            const res = await fetch(`/api/weather/risk-prediction${qs}`);
            if (!res.ok) return;
            const data = await res.json();
            if (data.success && data.risk_level) {
                this.displayMLRiskAlert(data);
            }
        } catch (err) {
            console.error("Predictive Risk Error:", err);
        }
    },

    displayMLRiskAlert(riskData) {
        const level = String(riskData.risk_level || "UNKNOWN").toUpperCase();
        const isAvailable = riskData.available !== false && level !== "UNKNOWN";
        const confPct = Math.round((riskData.confidence || 0) * 100);
        const factorsList = Array.isArray(riskData.contributing_factors) ? riskData.contributing_factors : [];

        // Update Operational Overview ML Risk card
        const riskEl = document.getElementById("risk");
        if (riskEl) {
            riskEl.textContent = level;
            riskEl.className = `ov-risk-badge ${level.toLowerCase()}`;
        }
        const confEl = document.getElementById("risk-confidence");
        if (confEl) {
            confEl.textContent = isAvailable ? `${confPct}% confidence` : "Telemetry Offline";
        }
        const sumEl = document.getElementById("risk-factors-summary");
        if (sumEl) {
            sumEl.textContent = factorsList.length > 0 ? factorsList[0] : "Nominal thresholds.";
        }
        const updEl = document.getElementById("risk-updated");
        if (updEl) {
            updEl.textContent = riskData.predicted_at
                ? `Updated: ${new Date(riskData.predicted_at).toLocaleTimeString()}`
                : "";
        }
        const discEl = document.getElementById("risk-disclaimer");
        if (discEl) {
            discEl.textContent = riskData.disclaimer || "";
        }

        // Update Intelligence Feed alert card
        const container = document.getElementById("weather-alerts");
        if (!container) return;

        const existingML = container.querySelector(".ml-risk-alert-card");
        if (existingML) existingML.remove();

        const borderColor = level === "CRITICAL" ? "#EF4444" : level === "HIGH" ? "#F97316" : level === "MEDIUM" ? "#FACC15" : level === "LOW" ? "#10B981" : "#64748B";
        const factorsHTML = factorsList.slice(0, 2).map((f) => `• ${esc(f)}`).join("<br>");

        const mlDiv = document.createElement("div");
        mlDiv.className = `weather-alert ml-risk-alert-card ${level.toLowerCase()}`;
        mlDiv.style.marginBottom = "8px";
        mlDiv.style.borderLeft = `4px solid ${borderColor}`;
        mlDiv.innerHTML = `
            <div style="display:flex; justify-content:space-between; align-items:center;">
                <strong>🤖 ML RISK: ${esc(level)}</strong>
                <span style="font-size:10px; color:#94A3B8;">${isAvailable ? `${confPct}% Confidence` : "Offline"}</span>
            </div>
            <div style="font-size:11px; margin-top:4px; color:#CBD5E1;">
                ${factorsHTML}
            </div>
        `;
        container.prepend(mlDiv);
    },

    updateAlerts(alerts, weatherOnline = true) {
        const container = document.getElementById("weather-alerts");
        if (!container) return;

        const existingML = container.querySelector(".ml-risk-alert-card");
        const mlHTML = existingML ? existingML.outerHTML : "";

        if (!weatherOnline) {
            container.innerHTML = `${mlHTML}<div class="weather-alert medium">Weather feed unreachable — automated severe weather alerts suspended until connection resumes.</div>`;
            return;
        }

        if (!alerts || alerts.length === 0) {
            container.innerHTML = `${mlHTML}<div class="alert-success" style="margin-top:6px;">✅ No active severe weather warnings</div>`;
            return;
        }

        const alertsHTML = alerts.map((alert) => `
            <div class="weather-alert ${esc((alert.severity || "medium").toLowerCase())}">
                <strong>${esc(alert.type || "Alert")}</strong><br>${esc(alert.message || "")}
            </div>
        `).join("");

        container.innerHTML = mlHTML + alertsHTML;
    },

    async loadShelterStatistics() {
        try {
            const response = await fetch("/api/shelters/statistics");
            const data = await response.json();
            if (data.statistics) {
                const s = data.statistics;
                const setEl = (id, v) => {
                    const el = document.getElementById(id);
                    if (el) el.textContent = v;
                };
                setEl("total-shelters", s.total ?? "—");
                setEl("open-shelters", s.open ?? "—");
                setEl("available-beds", s.available_beds ?? "—");
                setEl("medical-shelters", s.medical ?? "—");
            }
        } catch (error) {
            console.error("Shelter Statistics Error:", error);
        }
    },

    async loadIncidentAnalytics() {
        try {
            const response = await fetch("/api/incidents/analytics");
            const data = await response.json();
            if (data.success && data.analytics) {
                const a = data.analytics;
                const tot = document.getElementById("stat-total");
                if (tot) tot.textContent = a.total_incidents ?? "0";

                const act = document.getElementById("stat-active");
                if (act) act.textContent = a.active_incidents ?? "0";

                const crit = document.getElementById("stat-critical");
                if (crit) {
                    crit.textContent = (a.severity_distribution && a.severity_distribution["CRITICAL"]) || "0";
                }
            }
        } catch (error) {
            console.error("Incident Analytics Error:", error);
        }
    },

    initIncidentFilters() {
        const searchInput = document.getElementById("inc-search-input");
        const sevSelect = document.getElementById("inc-filter-severity");
        const statusSelect = document.getElementById("inc-filter-status");
        if (!searchInput && !sevSelect && !statusSelect) return;

        const runFilter = async () => {
            const keyword = searchInput ? searchInput.value.trim() : "";
            const severity = sevSelect ? sevSelect.value : "";
            const status = statusSelect ? statusSelect.value : "";

            if (!keyword && !severity && !status) {
                if (window.MapEngine && Array.isArray(window.MapEngine.rawIncidents)) {
                    window.MapEngine.updateIncidentList(window.MapEngine.rawIncidents);
                    window.MapEngine.renderIncidents(window.MapEngine.rawIncidents);
                }
                return;
            }

            const params = new URLSearchParams();
            if (keyword) params.set("keyword", keyword);
            if (severity) params.set("severity", severity);
            if (status) params.set("status", status);

            try {
                const res = await fetch(`/api/incidents/search?${params.toString()}`);
                const data = await res.json();
                if (res.ok && data.success && window.MapEngine) {
                    const matched = data.incidents || [];
                    window.MapEngine.updateIncidentList(matched);
                    window.MapEngine.renderIncidents(matched);
                }
            } catch (err) {
                console.error("Incident filter error:", err);
            }
        };

        if (searchInput) {
            searchInput.addEventListener("input", () => {
                clearTimeout(this.filterTimer);
                this.filterTimer = setTimeout(runFilter, 250);
            });
        }
        if (sevSelect) sevSelect.addEventListener("change", runFilter);
        if (statusSelect) statusSelect.addEventListener("change", runFilter);
    },

    _formatAuthError(res, fallbackMsg) {
        if (res.status === 401) {
            return "Authentication required (401). Please log in as Responder, Dispatcher, or Admin.";
        }
        if (res.status === 403) {
            return "Insufficient permissions (403) for this role action.";
        }
        if (res.status === 429) {
            return "Rate limit exceeded (429). Please wait briefly before retrying.";
        }
        return fallbackMsg;
    },

    initEmergencyModal() {
        const modal = document.getElementById("emergency-modal");
        const openBtns = document.querySelectorAll(".cta-emergency-btn, #sidebar-report-btn");
        const closeBtn = document.getElementById("btn-modal-close");
        const cancelBtn = document.getElementById("btn-modal-cancel");
        const submitBtn = document.getElementById("btn-modal-submit");
        const gpsBtn = document.getElementById("btn-modal-gps");
        const pickBtn = document.getElementById("btn-modal-pick");
        const feedback = document.getElementById("modal-feedback");

        if (!modal) return;

        const openModal = () => {
            modal.classList.add("active");
            if (feedback) {
                feedback.className = "modal-feedback";
                feedback.textContent = "";
            }
            if (window.MapEngine && window.MapEngine.userLocation) {
                const latInput = document.getElementById("modal-lat");
                const lngInput = document.getElementById("modal-lng");
                if (latInput && !latInput.value) latInput.value = window.MapEngine.userLocation.lat.toFixed(5);
                if (lngInput && !lngInput.value) lngInput.value = window.MapEngine.userLocation.lng.toFixed(5);
            }
        };

        const closeModal = () => {
            modal.classList.remove("active");
            if (window.MapEngine) window.MapEngine.isPickMode = false;
        };

        openBtns.forEach((btn) => btn.addEventListener("click", openModal));
        if (closeBtn) closeBtn.addEventListener("click", closeModal);
        if (cancelBtn) cancelBtn.addEventListener("click", closeModal);

        modal.addEventListener("click", (e) => {
            if (e.target === modal) closeModal();
        });

        if (gpsBtn) {
            gpsBtn.addEventListener("click", () => {
                if (!navigator.geolocation) {
                    alert("Geolocation is not supported by your browser.");
                    return;
                }
                gpsBtn.textContent = "Acquiring GPS...";
                navigator.geolocation.getCurrentPosition(
                    (pos) => {
                        document.getElementById("modal-lat").value = pos.coords.latitude.toFixed(5);
                        document.getElementById("modal-lng").value = pos.coords.longitude.toFixed(5);
                        gpsBtn.innerHTML = "<span>📍</span> GPS Acquired";
                        setTimeout(() => { gpsBtn.innerHTML = "<span>📍</span> Use GPS Location"; }, 2000);
                    },
                    (err) => {
                        console.warn("GPS lookup failed:", err.message);
                        gpsBtn.innerHTML = "<span>📍</span> GPS Failed";
                        setTimeout(() => { gpsBtn.innerHTML = "<span>📍</span> Use GPS Location"; }, 2000);
                    },
                    { enableHighAccuracy: true, timeout: 8000 }
                );
            });
        }

        if (pickBtn) {
            pickBtn.addEventListener("click", () => {
                if (window.MapEngine) window.MapEngine.isPickMode = true;
                if (feedback) {
                    feedback.className = "modal-feedback success";
                    feedback.textContent = "Click anywhere on the Disaster Map to select incident coordinates.";
                }
            });
        }

        if (submitBtn) {
            submitBtn.addEventListener("click", async () => {
                const type = document.getElementById("modal-type")?.value || "OTHER";
                const severity = document.getElementById("modal-severity")?.value || "MEDIUM";
                const locationDesc = document.getElementById("modal-location-desc")?.value.trim() || "";
                const description = document.getElementById("modal-description")?.value.trim();
                const latVal = parseFloat(document.getElementById("modal-lat")?.value);
                const lngVal = parseFloat(document.getElementById("modal-lng")?.value);

                if (!description) {
                    if (feedback) {
                        feedback.className = "modal-feedback error";
                        feedback.textContent = "Please provide a situation description.";
                    }
                    return;
                }

                if (isNaN(latVal) || isNaN(lngVal) || (latVal === 0 && lngVal === 0) || latVal < -90 || latVal > 90 || lngVal < -180 || lngVal > 180) {
                    if (feedback) {
                        feedback.className = "modal-feedback error";
                        feedback.textContent = "Please enter valid non-zero coordinates.";
                    }
                    return;
                }

                submitBtn.disabled = true;
                submitBtn.textContent = "SUBMITTING...";

                try {
                    const response = await fetch("/api/incidents", {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({
                            type,
                            severity,
                            description,
                            location_description: locationDesc,
                            latitude: latVal,
                            longitude: lngVal
                        })
                    });

                    const result = await response.json();
                    if (response.ok && result.success) {
                        if (feedback) {
                            feedback.className = "modal-feedback success";
                            feedback.textContent = result.message || "Incident logged on ResQ AI (no responder dispatched).";
                        }
                        if (window.refreshAll) window.refreshAll();
                        setTimeout(() => {
                            closeModal();
                            document.getElementById("emergency-form")?.reset();
                            submitBtn.disabled = false;
                            submitBtn.textContent = "SUBMIT REPORT";
                        }, 1000);
                    } else {
                        throw new Error(this._formatAuthError(response, result.error || result.message || "Failed to submit incident."));
                    }
                } catch (err) {
                    if (feedback) {
                        feedback.className = "modal-feedback error";
                        feedback.textContent = `Submission error: ${err.message}`;
                    }
                    submitBtn.disabled = false;
                    submitBtn.textContent = "SUBMIT REPORT";
                }
            });
        }
    },

    initIncidentDetailModal() {
        const modal = document.getElementById("incident-detail-modal");
        if (!modal) return;

        const close = () => {
            modal.classList.remove("active");
            this.deleteArmedId = null;
        };

        document.getElementById("btn-inc-detail-close")?.addEventListener("click", close);
        document.getElementById("btn-inc-detail-done")?.addEventListener("click", close);
        modal.addEventListener("click", (e) => {
            if (e.target === modal) close();
        });

        document.getElementById("btn-inc-focus-map")?.addEventListener("click", () => {
            if (this.activeIncidentData && window.MapEngine) {
                const lat = parseFloat(this.activeIncidentData.lat ?? this.activeIncidentData.latitude);
                const lng = parseFloat(this.activeIncidentData.lng ?? this.activeIncidentData.longitude);
                close();
                window.MapEngine.flyToCoord(lat, lng);
            }
        });

        document.getElementById("btn-inc-update-status")?.addEventListener("click", async () => {
            if (!this.activeIncidentId) return;
            const status = document.getElementById("inc-detail-status-select")?.value;
            const note = document.getElementById("inc-detail-note")?.value.trim() || "";
            const fb = document.getElementById("inc-detail-feedback");

            try {
                const res = await fetch(`/api/incidents/${this.activeIncidentId}/status`, {
                    method: "PUT",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ status, note })
                });
                const data = await res.json();
                if (!res.ok || !data.success) {
                    throw new Error(this._formatAuthError(res, data.error || "Failed to update status."));
                }
                if (fb) {
                    fb.className = "modal-feedback success";
                    fb.textContent = `Status updated to ${status}.`;
                }
                document.getElementById("inc-detail-note").value = "";
                await this.openIncidentDetailModal(this.activeIncidentId);
                if (window.refreshAll) window.refreshAll();
            } catch (err) {
                if (fb) {
                    fb.className = "modal-feedback error";
                    fb.textContent = err.message;
                }
            }
        });

        document.getElementById("btn-inc-save-details")?.addEventListener("click", async () => {
            if (!this.activeIncidentId) return;
            const severity = document.getElementById("inc-detail-edit-severity")?.value;
            const description = document.getElementById("inc-detail-edit-desc")?.value.trim();
            const fb = document.getElementById("inc-detail-feedback");

            if (!description) {
                if (fb) {
                    fb.className = "modal-feedback error";
                    fb.textContent = "Description cannot be empty.";
                }
                return;
            }

            try {
                const res = await fetch(`/api/incidents/${this.activeIncidentId}`, {
                    method: "PUT",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ severity, description })
                });
                const data = await res.json();
                if (!res.ok || !data.success) {
                    throw new Error(this._formatAuthError(res, data.error || "Failed to update incident."));
                }
                if (fb) {
                    fb.className = "modal-feedback success";
                    fb.textContent = "Incident details updated.";
                }
                await this.openIncidentDetailModal(this.activeIncidentId);
                if (window.refreshAll) window.refreshAll();
            } catch (err) {
                if (fb) {
                    fb.className = "modal-feedback error";
                    fb.textContent = err.message;
                }
            }
        });

        document.getElementById("btn-inc-delete")?.addEventListener("click", async () => {
            if (!this.activeIncidentId) return;
            const delBtn = document.getElementById("btn-inc-delete");
            const fb = document.getElementById("inc-detail-feedback");

            if (this.deleteArmedId !== this.activeIncidentId) {
                this.deleteArmedId = this.activeIncidentId;
                if (delBtn) delBtn.textContent = "Confirm Delete?";
                if (fb) {
                    fb.className = "modal-feedback error";
                    fb.textContent = "Click 'Confirm Delete?' again to permanently remove this incident.";
                }
                return;
            }

            try {
                const res = await fetch(`/api/incidents/${this.activeIncidentId}`, { method: "DELETE" });
                const data = await res.json();
                if (!res.ok || !data.success) {
                    throw new Error(this._formatAuthError(res, data.error || "Delete failed."));
                }
                close();
                if (window.refreshAll) window.refreshAll();
            } catch (err) {
                this.deleteArmedId = null;
                if (delBtn) delBtn.textContent = "Delete Incident";
                if (fb) {
                    fb.className = "modal-feedback error";
                    fb.textContent = err.message;
                }
            }
        });
    },

    async openIncidentDetailModal(incidentId) {
        const modal = document.getElementById("incident-detail-modal");
        if (!modal || !incidentId) return;

        this.activeIncidentId = incidentId;
        this.deleteArmedId = null;
        const delBtn = document.getElementById("btn-inc-delete");
        if (delBtn) delBtn.textContent = "Delete Incident";
        const fb = document.getElementById("inc-detail-feedback");
        if (fb) {
            fb.className = "modal-feedback";
            fb.textContent = "";
        }

        modal.classList.add("active");

        try {
            const [detailRes, timelineRes, summaryRes] = await Promise.all([
                fetch(`/api/incidents/${incidentId}`),
                fetch(`/api/incidents/${incidentId}/timeline`),
                fetch(`/api/incidents/${incidentId}/summary`)
            ]);

            if (!detailRes.ok) throw new Error(`HTTP ${detailRes.status}`);
            const detailJson = await detailRes.json();
            const inc = detailJson.incident || detailJson;
            this.activeIncidentData = inc;

            const titleEl = document.getElementById("inc-detail-title");
            if (titleEl) titleEl.textContent = `#${inc.id} • ${inc.type || "INCIDENT"}`;

            const sev = String(inc.severity || "LOW").toUpperCase();
            const sevBadge = document.getElementById("inc-detail-severity");
            if (sevBadge) {
                sevBadge.textContent = sev;
                sevBadge.className = `inc-sev-badge inc-sev-${sev}`;
            }

            const statusBadge = document.getElementById("inc-detail-status-badge");
            if (statusBadge) statusBadge.textContent = inc.status || "ACTIVE";

            const uidEl = document.getElementById("inc-detail-uid");
            if (uidEl) uidEl.textContent = inc.incident_uid || `RESQ-LEGACY-${inc.id}`;

            const lat = inc.lat ?? inc.latitude;
            const lng = inc.lng ?? inc.longitude;
            const coordsEl = document.getElementById("inc-detail-coords");
            if (coordsEl) coordsEl.textContent = `${Number(lat).toFixed(4)}, ${Number(lng).toFixed(4)}`;

            const tsEl = document.getElementById("inc-detail-timestamp");
            if (tsEl) tsEl.textContent = inc.timestamp || "Recent";

            const statusSel = document.getElementById("inc-detail-status-select");
            if (statusSel && inc.status) statusSel.value = inc.status;

            const editSev = document.getElementById("inc-detail-edit-severity");
            if (editSev) editSev.value = sev;

            const editDesc = document.getElementById("inc-detail-edit-desc");
            if (editDesc) editDesc.value = inc.description || "";

            const summaryEl = document.getElementById("inc-detail-summary");
            if (summaryRes.ok && summaryEl) {
                const sumJson = await summaryRes.json();
                summaryEl.textContent = sumJson.summary || inc.description || "No summary recorded.";
            } else if (summaryEl) {
                summaryEl.textContent = inc.description || "No summary recorded.";
            }

            const timelineEl = document.getElementById("inc-detail-timeline");
            if (timelineEl) {
                if (timelineRes.ok) {
                    const tlJson = await timelineRes.json();
                    const events = Array.isArray(tlJson.timeline) ? tlJson.timeline : (Array.isArray(tlJson.events) ? tlJson.events : []);
                    if (events.length === 0) {
                        timelineEl.innerHTML = `<p class="no-data">No timeline events recorded.</p>`;
                    } else {
                        timelineEl.innerHTML = events.map((ev) => `
                            <div class="timeline-event-item">
                                <strong>${esc(ev.event_type || ev.status || "EVENT")}</strong>
                                <span style="color:var(--text-muted); margin-left:6px;">${esc(ev.timestamp || ev.created_at || "")}</span>
                                <div>${esc(ev.notes || ev.description || `${ev.old_value || ""} -> ${ev.new_value || ""}`)}</div>
                            </div>
                        `).join("");
                    }
                } else {
                    timelineEl.innerHTML = `<p class="no-data">Unable to load event timeline.</p>`;
                }
            }
        } catch (err) {
            if (fb) {
                fb.className = "modal-feedback error";
                fb.textContent = `Could not load incident details: ${err.message}`;
            }
        }
    },

    initSheltersModal() {
        const modal = document.getElementById("shelters-modal");
        if (!modal) return;

        const close = () => modal.classList.remove("active");
        document.getElementById("nav-shelters-link")?.addEventListener("click", (e) => {
            e.preventDefault();
            this.openSheltersModal();
        });
        document.getElementById("btn-open-shelters")?.addEventListener("click", () => this.openSheltersModal());
        document.getElementById("btn-shelters-close")?.addEventListener("click", close);
        document.getElementById("btn-shelters-done")?.addEventListener("click", close);
        modal.addEventListener("click", (e) => {
            if (e.target === modal) close();
        });

        document.getElementById("shelter-search-input")?.addEventListener("input", () => this.renderSheltersModalList());
        document.getElementById("shelter-open-only")?.addEventListener("change", () => this.renderSheltersModalList());

        document.getElementById("btn-toggle-add-shelter")?.addEventListener("click", () => {
            const box = document.getElementById("add-shelter-form-box");
            if (box) box.style.display = box.style.display === "none" ? "block" : "none";
        });

        document.getElementById("btn-add-shelter-submit")?.addEventListener("click", async () => {
            const fb = document.getElementById("shelters-modal-feedback");
            const payload = {
                name: document.getElementById("new-shelter-name")?.value.trim(),
                address: document.getElementById("new-shelter-address")?.value.trim(),
                phone: document.getElementById("new-shelter-phone")?.value.trim(),
                latitude: parseFloat(document.getElementById("new-shelter-lat")?.value),
                longitude: parseFloat(document.getElementById("new-shelter-lng")?.value),
                capacity: parseInt(document.getElementById("new-shelter-capacity")?.value || "100", 10),
                occupied: parseInt(document.getElementById("new-shelter-occupied")?.value || "0", 10),
                status: document.getElementById("new-shelter-status")?.value || "OPEN",
                medical: document.getElementById("new-shelter-medical")?.checked ? 1 : 0,
                food: document.getElementById("new-shelter-food")?.checked ? 1 : 0,
                water: document.getElementById("new-shelter-water")?.checked ? 1 : 0,
                electricity: document.getElementById("new-shelter-electricity")?.checked ? 1 : 0,
                internet: document.getElementById("new-shelter-internet")?.checked ? 1 : 0,
            };

            if (!payload.name || isNaN(payload.latitude) || isNaN(payload.longitude)) {
                if (fb) {
                    fb.className = "modal-feedback error";
                    fb.textContent = "Please provide shelter name and valid coordinates.";
                }
                return;
            }

            try {
                const res = await fetch("/api/shelters", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify(payload)
                });
                const data = await res.json();
                if (!res.ok || !data.success) {
                    throw new Error(this._formatAuthError(res, data.error || "Failed to add shelter."));
                }
                if (fb) {
                    fb.className = "modal-feedback success";
                    fb.textContent = "Shelter created successfully.";
                }
                document.getElementById("add-shelter-form")?.reset();
                document.getElementById("add-shelter-form-box").style.display = "none";
                await this.openSheltersModal();
                if (window.refreshAll) window.refreshAll();
            } catch (err) {
                if (fb) {
                    fb.className = "modal-feedback error";
                    fb.textContent = err.message;
                }
            }
        });
    },

    async openSheltersModal() {
        const modal = document.getElementById("shelters-modal");
        if (!modal) return;
        modal.classList.add("active");

        const fb = document.getElementById("shelters-modal-feedback");
        if (fb) {
            fb.className = "modal-feedback";
            fb.textContent = "";
        }

        const loc = window.MapEngine?.userLocation || (this.currentCoords.lat != null ? { lat: this.currentCoords.lat, lng: this.currentCoords.lon } : null);
        const qs = loc ? `?lat=${encodeURIComponent(loc.lat)}&lon=${encodeURIComponent(loc.lng)}` : "";

        try {
            const res = await fetch(`/api/shelters${qs}`);
            const data = await res.json();
            this.cachedShelters = Array.isArray(data) ? data : (data.shelters || []);
            this.renderSheltersModalList();
        } catch (err) {
            const listEl = document.getElementById("shelters-modal-list");
            if (listEl) listEl.innerHTML = `<p class="no-data">Error loading shelters: ${esc(err.message)}</p>`;
        }
    },

    renderSheltersModalList() {
        const listEl = document.getElementById("shelters-modal-list");
        if (!listEl) return;

        const q = (document.getElementById("shelter-search-input")?.value || "").trim().toLowerCase();
        const openOnly = document.getElementById("shelter-open-only")?.checked || false;

        const filtered = this.cachedShelters.filter((s) => {
            if (openOnly && String(s.status || "").toUpperCase() !== "OPEN") return false;
            if (q) {
                const hay = `${s.name || ""} ${s.address || ""}`.toLowerCase();
                if (!hay.includes(q)) return false;
            }
            return true;
        });

        if (filtered.length === 0) {
            listEl.innerHTML = `<p class="no-data">No matching shelters found.</p>`;
            return;
        }

        listEl.innerHTML = filtered.map((s) => {
            const cap = Number(s.capacity || 0);
            const occ = Number(s.occupied || 0);
            const avail = s.available ?? Math.max(0, cap - occ);
            const pct = cap > 0 ? Math.min(100, Math.round((occ / cap) * 100)) : 0;
            const status = String(s.status || "OPEN").toUpperCase();
            const distVal = s.distance_km ?? s.distance;
            const distText = distVal != null ? `${distVal} km away` : "";

            return `
                <div class="shelter-card-item">
                    <div class="shelter-card-head">
                        <strong style="font-size:13px;">${esc(s.name)}</strong>
                        <span class="inc-status-pill">${esc(status)}</span>
                    </div>
                    <div class="inc-meta-text">📍 ${esc(s.address || "Emergency Safe Zone")} ${distText ? `• <strong>${esc(distText)}</strong>` : ""}</div>
                    <div class="inc-meta-text">
                        ${s.medical ? "🏥 Medical " : ""}${s.food ? "🍞 Food " : ""}${s.water ? "💧 Water " : ""}${s.electricity ? "⚡ Power " : ""}${s.internet ? "📶 Net" : ""}
                    </div>
                    <div>
                        <div style="display:flex; justify-content:space-between; font-size:11px; margin-bottom:4px;">
                            <span>Occupancy: <strong>${occ} / ${cap}</strong></span>
                            <span style="color:#34D399;">${avail} beds free</span>
                        </div>
                        <div class="shelter-progress-track">
                            <div class="shelter-progress-fill ${pct >= 85 ? "high" : ""}" style="width:${pct}%;"></div>
                        </div>
                    </div>
                    <div class="shelter-cap-editor">
                        <input type="number" min="0" max="${cap}" value="${occ}" id="shelter-occ-${Number(s.id)}" class="modal-input" aria-label="Occupied beds">
                        <select id="shelter-status-${Number(s.id)}" class="modal-select" aria-label="Shelter status">
                            <option value="OPEN" ${status === "OPEN" ? "selected" : ""}>OPEN</option>
                            <option value="FULL" ${status === "FULL" ? "selected" : ""}>FULL</option>
                            <option value="CLOSED" ${status === "CLOSED" ? "selected" : ""}>CLOSED</option>
                        </select>
                        <button type="button" class="ov-action-btn" onclick="DashboardEngine.saveShelterCapacity(${Number(s.id)})">Save</button>
                        <button type="button" class="incident-mini-btn" onclick="DashboardEngine.focusShelter(${Number(s.latitude)}, ${Number(s.longitude)})">Map</button>
                        <button type="button" class="incident-mini-btn" style="color:#FCA5A5;" id="shelter-del-btn-${Number(s.id)}" onclick="DashboardEngine.deleteShelter(${Number(s.id)})">Delete</button>
                    </div>
                </div>
            `;
        }).join("");
    },

    async saveShelterCapacity(shelterId) {
        const fb = document.getElementById("shelters-modal-feedback");
        const occupied = parseInt(document.getElementById(`shelter-occ-${shelterId}`)?.value || "0", 10);
        const status = document.getElementById(`shelter-status-${shelterId}`)?.value || "OPEN";

        try {
            const res = await fetch(`/api/shelters/${shelterId}/capacity`, {
                method: "PUT",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ occupied, status })
            });
            const data = await res.json();
            if (!res.ok || !data.success) {
                throw new Error(this._formatAuthError(res, data.error || "Failed to update capacity."));
            }
            if (fb) {
                fb.className = "modal-feedback success";
                fb.textContent = "Shelter capacity updated.";
            }
            await this.openSheltersModal();
            if (window.refreshAll) window.refreshAll();
        } catch (err) {
            if (fb) {
                fb.className = "modal-feedback error";
                fb.textContent = err.message;
            }
        }
    },

    async deleteShelter(shelterId) {
        const fb = document.getElementById("shelters-modal-feedback");
        const delBtn = document.getElementById(`shelter-del-btn-${shelterId}`);
        if (this.deleteShelterArmedId !== shelterId) {
            this.deleteShelterArmedId = shelterId;
            if (delBtn) delBtn.textContent = "Confirm?";
            if (fb) {
                fb.className = "modal-feedback error";
                fb.textContent = "Click 'Confirm?' again to permanently remove this shelter.";
            }
            return;
        }
        try {
            const res = await fetch(`/api/shelters/${shelterId}`, { method: "DELETE" });
            const data = await res.json();
            if (!res.ok || !data.success) {
                throw new Error(this._formatAuthError(res, data.error || "Failed to delete shelter."));
            }
            this.deleteShelterArmedId = null;
            if (fb) {
                fb.className = "modal-feedback success";
                fb.textContent = "Shelter deleted.";
            }
            await this.openSheltersModal();
            if (window.refreshAll) window.refreshAll();
        } catch (err) {
            this.deleteShelterArmedId = null;
            if (delBtn) delBtn.textContent = "Delete";
            if (fb) {
                fb.className = "modal-feedback error";
                fb.textContent = err.message;
            }
        }
    },

    focusShelter(lat, lng) {
        document.getElementById("shelters-modal")?.classList.remove("active");
        if (window.MapEngine) {
            window.MapEngine.map.flyTo([lat, lng], 14, { animate: true, duration: 1.0 });
        }
    }
};

document.addEventListener("DOMContentLoaded", () => DashboardEngine.init());
window.DashboardEngine = DashboardEngine;

window.refreshDashboard = () => {
    DashboardEngine.loadIncidentAnalytics();
    DashboardEngine.loadShelterStatistics();
    DashboardEngine.loadWeather();
    DashboardEngine.loadPredictiveRisk();
};
