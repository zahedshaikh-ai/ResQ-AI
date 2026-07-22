// ============================
// Initialize Map
// ============================

const map = L.map("map").setView([20.5937, 78.9629], 5);

// OpenStreetMap Tiles
L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: "&copy; OpenStreetMap contributors",
    maxZoom: 19
}).addTo(map);


// ============================
// Get User Location
// ============================

if (navigator.geolocation) {

    navigator.geolocation.getCurrentPosition(

        function(position) {

            const lat = position.coords.latitude;
            const lng = position.coords.longitude;

            map.setView([lat, lng], 13);

            L.marker([lat, lng])
                .addTo(map)
                .bindPopup("📍 <b>You are here</b>")
                .openPopup();

        },

        function(error) {

            console.log("Location not available:", error.message);

            L.popup()
                .setLatLng([20.5937, 78.9629])
                .setContent("Unable to get your location.")
                .openOn(map);

        }

    );

}


// ============================
// Load Disaster Incidents
// ============================

fetch("/api/incidents")
    .then(response => {

        if (!response.ok) {
            throw new Error("Failed to fetch incidents.");
        }

        return response.json();

    })

    .then(data => {

        data.forEach(item => {

            let color = "blue";

switch(item.type){

    case "Flood":
        color = "red";
        break;

    case "Fire":
        color = "orange";
        break;

    case "Shelter":
        color = "green";
        break;

    default:
        color = "blue";
}

L.circleMarker([item.lat, item.lng], {

    radius: 10,
    color: color,
    fillColor: color,
    fillOpacity: 0.9

})
.addTo(map)
.bindPopup(`
<b>${item.type}</b><br>
Severity: ${item.severity}<br>
${item.description}
`);

        });

    })

    .catch(error => {

        console.error("Error loading incidents:", error);

    });