"""
Astronomy Service
Provides wind direction and sunrise/sunset information.
"""

from datetime import datetime


def get_wind_direction(degrees):
    """
    Convert wind degrees into compass direction.
    """

    directions = [
        "N", "NE", "E", "SE",
        "S", "SW", "W", "NW"
    ]

    index = round(degrees / 45) % 8

    return directions[index]


def format_time(timestamp):

    return datetime.fromtimestamp(
        timestamp
    ).strftime("%I:%M %p")


def is_daytime(current, sunrise, sunset):

    return sunrise <= current <= sunset