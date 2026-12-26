"""
AI Context Service

Collects live application data
for the AI Assistant.
"""

from services.weather_service import get_weather
from services.shelter_service import find_nearest_shelter


def build_ai_context(latitude, longitude):

    weather = get_weather(
        latitude,
        longitude
    )

    shelter = find_nearest_shelter(
        latitude,
        longitude
    )

    return {

        "weather": weather,

        "nearest_shelter": shelter

    }