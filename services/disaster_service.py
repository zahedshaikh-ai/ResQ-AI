"""
services/disaster_service.py
----------------------------
Fetches live verified global disaster events from free, open-access public feeds:
  - USGS Earthquake Hazards Program GeoJSON Feed (past 24 hours, no API key)
  - NASA EONET v3 Open Natural Events API (no API key)

Provides TTL caching, coordinate validation, deduplication, stale-data labeling,
source attribution, and graceful offline degradation (never fabricates events).
"""

from datetime import datetime, timezone
import logging
import time
from typing import Any, Dict, List, Optional, Tuple

import requests

from config import Config
from services.weather_service import sanitize_error

logger = logging.getLogger(__name__)

USGS_EARTHQUAKES_URL = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson"
NASA_EONET_URL = "https://eonet.gsfc.nasa.gov/api/v3/events"

CACHE_TTL_SECONDS = 600  # 10 minutes
_EVENTS_CACHE: Dict[str, Any] = {"timestamp": 0.0, "events": [], "sources": {}}


def clear_disaster_cache() -> None:
    """Clear cached external disaster events."""
    _EVENTS_CACHE["timestamp"] = 0.0
    _EVENTS_CACHE["events"] = []
    _EVENTS_CACHE["sources"] = {}


def _valid_coords(lat: Any, lon: Any) -> Optional[Tuple[float, float]]:
    try:
        lat_f = float(lat)
        lon_f = float(lon)
    except (TypeError, ValueError):
        return None
    if not (-90.0 <= lat_f <= 90.0) or not (-180.0 <= lon_f <= 180.0):
        return None
    if lat_f == 0.0 and lon_f == 0.0:
        return None
    return round(lat_f, 5), round(lon_f, 5)


def _map_eonet_category(categories: List[Dict[str, Any]]) -> str:
    if not categories:
        return "other"
    first_id = str(categories[0].get("id") or "").lower()
    first_title = str(categories[0].get("title") or "").lower()
    text = f"{first_id} {first_title}"
    if "flood" in text:
        return "flood"
    if "wildfire" in text or "fire" in text:
        return "fire"
    if "earthquake" in text or "quake" in text:
        return "earthquake"
    if "storm" in text or "cyclone" in text or "hurricane" in text:
        return "cyclone"
    if "landslide" in text or "mudslide" in text:
        return "landslide"
    if "temp" in text or "heat" in text:
        return "heatwave"
    return "other"


def _earthquake_severity(magnitude: Optional[float]) -> str:
    if magnitude is None:
        return "LOW"
    if magnitude >= 6.5:
        return "CRITICAL"
    if magnitude >= 5.0:
        return "HIGH"
    if magnitude >= 3.5:
        return "MEDIUM"
    return "LOW"


def fetch_usgs_earthquakes(limit: int = 30) -> Tuple[List[Dict[str, Any]], bool]:
    """Fetch recent earthquakes from USGS GeoJSON feed (free, public domain)."""
    try:
        resp = requests.get(USGS_EARTHQUAKES_URL, timeout=8)
        resp.raise_for_status()
        payload = resp.json() or {}
        features = payload.get("features") or []

        events: List[Dict[str, Any]] = []
        for feat in features:
            props = feat.get("properties") or {}
            geom = feat.get("geometry") or {}
            coords = geom.get("coordinates") or []
            if len(coords) < 2:
                continue
            validated = _valid_coords(coords[1], coords[0])
            if not validated:
                continue

            mag = props.get("mag")
            try:
                mag_val = round(float(mag), 1) if mag is not None else None
            except (TypeError, ValueError):
                mag_val = None

            ts_ms = props.get("time")
            try:
                ts_iso = datetime.fromtimestamp(float(ts_ms) / 1000.0, tz=timezone.utc).isoformat()
            except (TypeError, ValueError, OSError):
                ts_iso = datetime.now(timezone.utc).isoformat()

            events.append({
                "external_id": str(feat.get("id") or f"eq-{validated[0]}-{validated[1]}-{ts_iso}"),
                "title": str(props.get("title") or props.get("place") or "Earthquake Event"),
                "category": "earthquake",
                "severity": _earthquake_severity(mag_val),
                "magnitude": mag_val,
                "latitude": validated[0],
                "longitude": validated[1],
                "timestamp": ts_iso,
                "source": "USGS Earthquake Hazards Program",
                "source_url": str(props.get("url") or "https://earthquake.usgs.gov/"),
                "is_official": True,
                "data_type": "external_feed",
            })

        # Prioritize stronger earthquakes first
        events.sort(key=lambda e: (e.get("magnitude") or 0.0), reverse=True)
        return events[:limit], True
    except requests.exceptions.RequestException as exc:
        logger.warning("USGS Earthquake feed failed: %s", sanitize_error(exc))
    except Exception as exc:
        logger.warning("Unexpected error parsing USGS feed: %s", sanitize_error(exc))
    return [], False


def fetch_nasa_eonet_events(limit: int = 30) -> Tuple[List[Dict[str, Any]], bool]:
    """Fetch open global natural events from NASA EONET v3 API (free, no key)."""
    try:
        resp = requests.get(
            NASA_EONET_URL,
            params={"status": "open", "limit": limit},
            timeout=8,
        )
        resp.raise_for_status()
        payload = resp.json() or {}
        raw_events = payload.get("events") or []

        events: List[Dict[str, Any]] = []
        for ev in raw_events:
            geoms = ev.get("geometry") or []
            if not geoms:
                continue
            latest = geoms[-1]
            coords = latest.get("coordinates") or []
            if not isinstance(coords, list) or len(coords) < 2:
                continue
            # GeoJSON Point is [lon, lat]; skip nested polygons gracefully
            if isinstance(coords[0], list):
                continue
            validated = _valid_coords(coords[1], coords[0])
            if not validated:
                continue

            sources = ev.get("sources") or []
            source_url = (
                str(sources[0].get("url"))
                if sources and isinstance(sources[0], dict) and sources[0].get("url")
                else "https://eonet.gsfc.nasa.gov/"
            )
            cat = _map_eonet_category(ev.get("categories") or [])

            events.append({
                "external_id": str(ev.get("id") or f"eonet-{validated[0]}-{validated[1]}"),
                "title": str(ev.get("title") or "Natural Event"),
                "category": cat,
                "severity": "HIGH" if cat in ("cyclone", "fire", "flood", "landslide") else "MEDIUM",
                "magnitude": None,
                "latitude": validated[0],
                "longitude": validated[1],
                "timestamp": str(latest.get("date") or datetime.now(timezone.utc).isoformat()),
                "source": "NASA EONET v3",
                "source_url": source_url,
                "is_official": True,
                "data_type": "external_feed",
            })

        return events[:limit], True
    except requests.exceptions.RequestException as exc:
        logger.warning("NASA EONET feed failed: %s", sanitize_error(exc))
    except Exception as exc:
        logger.warning("Unexpected error parsing NASA EONET feed: %s", sanitize_error(exc))
    return [], False


def get_external_disaster_events(
    category: Optional[str] = None,
    limit: int = 50,
) -> Dict[str, Any]:
    """
    Aggregate, deduplicate, and cache live verified external disaster events.
    Never fabricates events when upstream feeds are offline.
    """
    if not Config.DISASTER_FEEDS_ENABLED:
        return {
            "available": False,
            "stale": False,
            "count": 0,
            "events": [],
            "sources": {},
            "last_updated": datetime.now(timezone.utc).isoformat(),
            "message": "External disaster feeds are disabled by configuration.",
        }

    now = time.time()
    cached_events = _EVENTS_CACHE["events"]
    cached_ts = _EVENTS_CACHE["timestamp"]

    stale = False
    if cached_events and (now - cached_ts < CACHE_TTL_SECONDS):
        events = list(cached_events)
        sources = dict(_EVENTS_CACHE["sources"])
        last_updated = datetime.fromtimestamp(cached_ts, tz=timezone.utc).isoformat()
    else:
        usgs_events, usgs_ok = fetch_usgs_earthquakes(limit=30)
        eonet_events, eonet_ok = fetch_nasa_eonet_events(limit=30)
        sources = {
            "usgs": {"available": usgs_ok, "count": len(usgs_events), "url": "https://earthquake.usgs.gov/"},
            "nasa_eonet": {"available": eonet_ok, "count": len(eonet_events), "url": "https://eonet.gsfc.nasa.gov/"},
        }

        if usgs_ok or eonet_ok:
            dedup: Dict[Tuple[str, str], Dict[str, Any]] = {}
            for ev in usgs_events + eonet_events:
                key = (ev["source"], ev["external_id"])
                if key not in dedup:
                    dedup[key] = ev
            events = list(dedup.values())
            _EVENTS_CACHE["timestamp"] = now
            _EVENTS_CACHE["events"] = events
            _EVENTS_CACHE["sources"] = sources
            last_updated = datetime.fromtimestamp(now, tz=timezone.utc).isoformat()
        elif cached_events:
            events = list(cached_events)
            stale = True
            last_updated = datetime.fromtimestamp(cached_ts, tz=timezone.utc).isoformat()
        else:
            return {
                "available": False,
                "stale": False,
                "count": 0,
                "events": [],
                "sources": sources,
                "last_updated": datetime.now(timezone.utc).isoformat(),
                "message": "External disaster feeds (USGS / NASA EONET) are currently unreachable.",
            }

    if category:
        cat_clean = category.strip().lower()
        events = [e for e in events if e.get("category", "").lower() == cat_clean]

    safe_limit = max(1, min(int(limit or 50), 100))
    events = events[:safe_limit]

    return {
        "available": True,
        "stale": stale,
        "count": len(events),
        "events": events,
        "sources": sources,
        "last_updated": last_updated,
        "attribution": "Global event feeds: USGS Earthquake Hazards Program & NASA EONET v3",
    }
