map.on("click", function (e) {

    const type = prompt("Incident Type (Flood / Fire / Shelter):");

    if (!type) return;

    const severity = prompt("Severity (LOW / MEDIUM / HIGH / CRITICAL):");

    if (!severity) return;

    const description = prompt("Description:");

    fetch("/api/incidents", {

        method: "POST",

        headers: {
            "Content-Type": "application/json"
        },

        body: JSON.stringify({

            type:      type,
            severity:  severity,
            description: description,
            latitude:  e.latlng.lat,
            longitude: e.latlng.lng

        })

    })

    .then(response => response.json())

    .then(data => {

        if (data.success) {
            // Sprint 3: live refresh — no page reload needed
            if (typeof window.refreshAll === 'function') {
                window.refreshAll();
            }
            // Add the new marker immediately with pan + highlight
            fetch('/api/incidents')
                .then(r => r.json())
                .then(incidents => {
                    if (!Array.isArray(incidents) || !incidents.length) return;
                    const newest = incidents[incidents.length - 1];
                    window.addIncidentMarker(newest, { panTo: true, highlight: true });
                });
        } else {
            alert(data.message || 'Failed to create incident.');
        }

    })

    .catch(err => {
        console.error('Map-click incident error:', err);
        alert('Network error. Please try again.');
    });

});