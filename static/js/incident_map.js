/**
 * ResQ AI – Sprint 3: Incident Map Module
 *
 * Exposes global helper functions for:
 *   - addIncidentMarker(incident)   → puts a colour-coded marker on the Leaflet map
 *   - refreshIncidentList()         → re-fetches /api/incidents and rebuilds the list panel
 *   - refreshDashboard()            → re-fetches /api/incidents/analytics and updates stat cards
 *   - refreshAll()                  → calls all three above in sequence
 *   - createIncidentFromVision(va)  → POSTs a new incident from Vision Analysis data
 *
 * All functions are attached to `window` so they are accessible from chat.js and report.js.
 */

// ─────────────────────────────────────────────────────────────
// Constants
// ─────────────────────────────────────────────────────────────

/** Severity → Leaflet circle-marker colour */
const SEVERITY_COLORS = {
    LOW:      '#22C55E',   // green
    MEDIUM:   '#FBBF24',   // yellow
    HIGH:     '#FB923C',   // orange
    CRITICAL: '#EF4444'    // red
};

/** Disaster type → emoji icon for the popup header */
const DISASTER_ICONS = {
    FIRE:              '🔥',
    FLOOD:             '🌊',
    CYCLONE:           '🌪️',
    HURRICANE:         '🌪️',
    TORNADO:           '🌪️',
    EARTHQUAKE:        '⛰️',
    LANDSLIDE:         '⛰️',
    'BUILDING COLLAPSE': '🏢',
    'ROAD ACCIDENT':   '🚗',
    HEATWAVE:          '🌡️',
    LIGHTNING:         '⚡',
    'GAS LEAK':        '💨'
};

/** Returns the emoji for a given incident type string, or 📍 as fallback */
function getDisasterIcon(type) {
    if (!type) return '📍';
    return DISASTER_ICONS[type.toUpperCase()] || '📍';
}

/** Returns the hex colour for a given severity string */
function getMarkerColor(severity) {
    return SEVERITY_COLORS[(severity || 'LOW').toUpperCase()] || SEVERITY_COLORS.LOW;
}

// Keep references to all markers so we can clear them on full reload
const incidentMarkers = [];


// ─────────────────────────────────────────────────────────────
// addIncidentMarker(incident, [opts])
//
// Adds a coloured circle-marker + rich popup to the Leaflet map.
// If opts.panTo is true (default), the map smoothly pans to it
// and the popup auto-opens.
//
// @param {Object} incident   – shape: { id, type, severity, description, lat, lng, timestamp }
// @param {Object} [opts]     – { panTo: bool, highlight: bool }
// ─────────────────────────────────────────────────────────────
window.addIncidentMarker = function (incident, opts = {}) {

    const { panTo = true, highlight = false } = opts;

    // Guard: the existing map.js puts all incidents at (0,0) if coords unknown.
    // We still render those but don't pan to them.
    const lat = parseFloat(incident.lat) || 0;
    const lng = parseFloat(incident.lng) || 0;
    const hasCords = lat !== 0 || lng !== 0;

    const color   = getMarkerColor(incident.severity);
    const icon    = getDisasterIcon(incident.type);
    const ts      = incident.timestamp
        ? new Date(incident.timestamp).toLocaleString()
        : 'Unknown';

    // Build the popup HTML
    const popupHTML = `
        <div class="inc-popup">
            <div class="inc-popup-title">${icon} <strong>${incident.type || 'Unknown'}</strong></div>
            <div class="inc-popup-row">
                <span class="inc-popup-label">Severity</span>
                <span class="inc-popup-badge inc-sev-${(incident.severity||'LOW').toUpperCase()}">${incident.severity || 'LOW'}</span>
            </div>
            <div class="inc-popup-row">
                <span class="inc-popup-label">Status</span>
                <span>${incident.status || 'ACTIVE'}</span>
            </div>
            <div class="inc-popup-row">
                <span class="inc-popup-label">Description</span>
                <span>${incident.description || '—'}</span>
            </div>
            <div class="inc-popup-row">
                <span class="inc-popup-label">Detected by</span>
                <span>Vision AI ✓</span>
            </div>
            <div class="inc-popup-row">
                <span class="inc-popup-label">Created</span>
                <span>${ts}</span>
            </div>
            <div class="inc-popup-actions">
                <button class="inc-popup-btn" onclick="map.setView([${lat}, ${lng}], 16)">🔍 Zoom</button>
            </div>
        </div>`;

    // Create the Leaflet marker
    const marker = L.circleMarker([lat, lng], {
        radius:      11,
        color:       color,
        fillColor:   color,
        fillOpacity: 0.85,
        weight:      2
    })
    .addTo(map)
    .bindPopup(popupHTML, { maxWidth: 280 });

    // Pulse ring for new / highlighted markers
    if (highlight) {
        marker.setStyle({ weight: 4 });
        setTimeout(() => marker.setStyle({ weight: 2 }), 2500);
    }

    incidentMarkers.push(marker);

    // Pan and open popup
    if (panTo && hasCords) {
        map.flyTo([lat, lng], 14, { animate: true, duration: 1.2 });
        setTimeout(() => marker.openPopup(), 1300);
    }

    return marker;
};


// ─────────────────────────────────────────────────────────────
// refreshIncidentList()
//
// Re-fetches GET /api/incidents and rebuilds the #incident-list
// panel in the dashboard. Newest incidents appear on top.
// ─────────────────────────────────────────────────────────────
window.refreshIncidentList = function () {

    const listEl  = document.getElementById('incident-list');
    const countEl = document.getElementById('incident-panel-count');

    if (!listEl) return;   // Panel not on this page

    fetch('/api/incidents')
        .then(r => r.json())
        .then(incidents => {

            if (!Array.isArray(incidents) || incidents.length === 0) {
                listEl.innerHTML = '<p class="inc-empty">No incidents recorded yet.</p>';
                if (countEl) countEl.textContent = '0 incidents';
                return;
            }

            if (countEl) countEl.textContent = `${incidents.length} incident${incidents.length !== 1 ? 's' : ''}`;

            // Newest first
            const sorted = [...incidents].reverse();

            listEl.innerHTML = sorted.map((inc, idx) => {
                const icon  = getDisasterIcon(inc.type);
                const color = getMarkerColor(inc.severity);
                const sev   = (inc.severity || 'LOW').toUpperCase();
                const ts    = inc.timestamp
                    ? new Date(inc.timestamp).toLocaleString()
                    : '—';
                const isNew = idx === 0;   // highlight the most recent

                return `
                    <div class="inc-list-row ${isNew ? 'inc-new' : ''}" id="inc-row-${inc.id}">
                        <span class="inc-list-icon" style="color:${color}">${icon}</span>
                        <div class="inc-list-info">
                            <strong>${inc.type || 'Unknown'}</strong>
                            <small>${inc.description || '—'}</small>
                        </div>
                        <div class="inc-list-meta">
                            <span class="inc-sev-badge inc-sev-${sev}">${sev}</span>
                            <small class="inc-list-time">${ts}</small>
                        </div>
                    </div>`;
            }).join('');

        })
        .catch(err => {
            console.error('[incident_map] refreshIncidentList error:', err);
        });
};


// ─────────────────────────────────────────────────────────────
// refreshDashboard()
//
// Re-fetches GET /api/incidents/analytics and updates the stat
// counter cards that were added to dashboard.html in Sprint 3.
// ─────────────────────────────────────────────────────────────
window.refreshDashboard = function () {

    fetch('/api/incidents/analytics')
        .then(r => r.json())
        .then(res => {

            if (!res.success) return;

            const a = res.analytics;

            const totalEl    = document.getElementById('stat-total');
            const activeEl   = document.getElementById('stat-active');
            const criticalEl = document.getElementById('stat-critical');

            if (totalEl)    totalEl.textContent    = a.total_incidents    ?? '—';
            if (activeEl)   activeEl.textContent   = a.active_incidents   ?? '—';
            if (criticalEl) criticalEl.textContent =
                (a.severity_distribution && a.severity_distribution['CRITICAL']) || 0;

        })
        .catch(err => {
            console.error('[incident_map] refreshDashboard error:', err);
        });
};


// ─────────────────────────────────────────────────────────────
// refreshMapMarkers()
//
// Clears all existing incident markers from the map and reloads
// them fresh from /api/incidents. Preserves the user-location
// marker added by map.js.
// ─────────────────────────────────────────────────────────────
window.refreshMapMarkers = function () {

    // Remove old incident markers
    incidentMarkers.forEach(m => map.removeLayer(m));
    incidentMarkers.length = 0;

    fetch('/api/incidents')
        .then(r => r.json())
        .then(incidents => {
            if (!Array.isArray(incidents)) return;
            incidents.forEach(inc =>
                window.addIncidentMarker(inc, { panTo: false, highlight: false })
            );
        })
        .catch(err => {
            console.error('[incident_map] refreshMapMarkers error:', err);
        });
};


// ─────────────────────────────────────────────────────────────
// refreshAll()
//
// Convenience wrapper — refreshes map markers, list panel, and
// dashboard stat cards in one call.
// ─────────────────────────────────────────────────────────────
window.refreshAll = function () {
    window.refreshMapMarkers();
    window.refreshIncidentList();
    window.refreshDashboard();
};


// ─────────────────────────────────────────────────────────────
// createIncidentFromVision(visionData)
//
// Called by the "Create Incident" button in the Vision Analysis
// Card (chat.js onCreateIncident). POSTs the incident to the
// backend using fields extracted from vision_analysis JSON, then
// immediately adds the new marker and refreshes the dashboard.
//
// TODO Sprint 4: ask user for geolocation or allow map-click
//               to supply precise lat/lng coordinates.
//
// @param {Object} visionData – the vision_analysis object from /api/chat
// ─────────────────────────────────────────────────────────────
window.createIncidentFromVision = function (visionData) {

    if (!visionData || !visionData.disaster) {
        alert('⚠️ No vision data available to create an incident.');
        return;
    }

    const payload = {
        type:        visionData.disaster.toUpperCase(),
        severity:    (visionData.severity || 'MEDIUM').toUpperCase(),
        description: [
            visionData.damage || '',
            visionData.victims && visionData.victims !== 'Unknown' ? `Victims: ${visionData.victims}` : '',
            visionData.hazards && visionData.hazards.length ? `Hazards: ${visionData.hazards.join(', ')}` : ''
        ].filter(Boolean).join(' | ') || `${visionData.disaster} detected by Vision AI`,
        // Coordinates unknown from image — set to 0,0
        // TODO Sprint 4: resolve coordinates via geolocation or map-click
        latitude:  0.0,
        longitude: 0.0
    };

    fetch('/api/incidents', {
        method:  'POST',
        headers: { 'Content-Type': 'application/json' },
        body:    JSON.stringify(payload)
    })
    .then(r => r.json())
    .then(res => {

        if (!res.success) {
            alert('❌ Failed to create incident.');
            return;
        }

        // Show toast
        showIncidentToast(`✅ Incident "${visionData.disaster}" created successfully!`);

        // Refresh everything without page reload
        window.refreshAll();

        // Fetch the newest incident to add its marker with pan + highlight
        fetch('/api/incidents')
            .then(r => r.json())
            .then(incidents => {
                if (!Array.isArray(incidents) || incidents.length === 0) return;
                const newest = incidents[incidents.length - 1];
                window.addIncidentMarker(newest, { panTo: true, highlight: true });
            });

    })
    .catch(err => {
        console.error('[incident_map] createIncidentFromVision error:', err);
        alert('❌ Network error creating incident.');
    });
};


// ─────────────────────────────────────────────────────────────
// showIncidentToast(message)
//
// Displays a temporary success notification in the corner.
// ─────────────────────────────────────────────────────────────
function showIncidentToast(message) {
    const toast = document.createElement('div');
    toast.className = 'inc-toast';
    toast.textContent = message;
    document.body.appendChild(toast);
    // Remove after 3.5 s
    setTimeout(() => toast.remove(), 3500);
}


// ─────────────────────────────────────────────────────────────
// Bootstrap on page load
//
// Re-uses /api/incidents to populate markers, list, and stats.
// map.js already does a similar fetch for basic markers — this
// replaces that population with the richer version.
// ─────────────────────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', function () {
    window.refreshAll();
});
