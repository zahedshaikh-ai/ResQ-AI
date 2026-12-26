from math import radians
from math import sin
from math import cos
from math import sqrt
from math import atan2


EARTH_RADIUS = 6371


def calculate_distance(lat1, lon1, lat2, lon2):
    """
    Calculate distance between two coordinates in kilometers.
    """

    lat1 = radians(lat1)
    lon1 = radians(lon1)
    lat2 = radians(lat2)
    lon2 = radians(lon2)

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = (
        sin(dlat / 2) ** 2
        + cos(lat1)
        * cos(lat2)
        * sin(dlon / 2) ** 2
    )
    a = min(1.0, max(0.0, a))

    c = 2 * atan2(sqrt(a), sqrt(1 - a))

    return round(EARTH_RADIUS * c, 2)

if __name__ == "__main__":

    distance = calculate_distance(

        19.8800,
        75.3400,

        19.8762,
        75.3433

    )

    print(distance)