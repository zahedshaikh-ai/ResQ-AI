async function loadWeather() {

    const response = await fetch("/api/weather");

    const data = await response.json();

    document.getElementById("temperature").innerHTML =
        data.temperature + " °C";

    document.getElementById("risk").innerHTML =
        data.risk;

    document.getElementById("wind").innerHTML =
        data.wind + " km/h";

}

loadWeather();