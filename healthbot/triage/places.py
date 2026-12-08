"""Nearby healthcare lookup using the Google Places API (New) - Text Search.

Privacy: coordinates / area text are used only for the single request and are never stored or logged."""
import math

import requests
from django.conf import settings

ENDPOINT = "https://places.googleapis.com/v1/places:searchText"
FIELDS = ",".join([
    "places.id", "places.displayName", "places.formattedAddress", "places.location",
    "places.nationalPhoneNumber", "places.rating", "places.userRatingCount",
    "places.currentOpeningHours.openNow", "places.googleMapsUri",
])
QUERY = {"hospital": "hospital", "clinic": "medical clinic", "pharmacy": "pharmacy"}


class PlacesError(Exception):
    """The message is a UI-string key (see data/ui_en.json) so it can be shown in the visitor's language."""


def haversine_km(lat1, lng1, lat2, lng2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def maps_fallback_url(kind, lat=None, lng=None, area=None):
    from urllib.parse import quote_plus
    q = QUERY.get(kind, kind)
    if lat is not None and lng is not None:
        return f"https://www.google.com/maps/search/{quote_plus(q)}/@{lat:.5f},{lng:.5f},14z"
    return f"https://www.google.com/maps/search/{quote_plus(q + ' near ' + (area or 'Sri Lanka'))}"


def search_facilities(kind, lat=None, lng=None, area=None, radius_m=5000, limit=10, language="en"):
    if kind not in QUERY:
        raise PlacesError("err.unknown_type")
    if not settings.GOOGLE_PLACES_API_KEY:
        raise PlacesError("err.places_key")
    body = {"maxResultCount": limit, "languageCode": language or "en", "regionCode": "LK"}
    if lat is not None and lng is not None:
        body["textQuery"] = QUERY[kind]
        body["locationBias"] = {"circle": {"center": {"latitude": lat, "longitude": lng}, "radius": float(radius_m)}}
        body["rankPreference"] = "DISTANCE"
    elif area:
        body["textQuery"] = f"{QUERY[kind]} near {area}, Sri Lanka"
    else:
        raise PlacesError("err.provide_location")
    try:
        resp = requests.post(ENDPOINT, json=body, timeout=8, headers={
            "Content-Type": "application/json",
            "X-Goog-Api-Key": settings.GOOGLE_PLACES_API_KEY,
            "X-Goog-FieldMask": FIELDS,
        })
    except requests.RequestException:
        raise PlacesError("err.places_unreachable")
    if resp.status_code != 200:
        raise PlacesError("err.places_error")
    results = []
    for p in resp.json().get("places", []):
        loc = p.get("location") or {}
        dist = None
        if lat is not None and lng is not None and "latitude" in loc:
            dist = round(haversine_km(lat, lng, loc["latitude"], loc["longitude"]), 1)
        results.append({
            "name": (p.get("displayName") or {}).get("text", "Unnamed place"),
            "address": p.get("formattedAddress", ""),
            "phone": p.get("nationalPhoneNumber", ""),
            "rating": p.get("rating"),
            "open_now": (p.get("currentOpeningHours") or {}).get("openNow"),
            "maps_url": p.get("googleMapsUri", ""),
            "distance_km": dist,
        })
    if lat is not None:
        results.sort(key=lambda r: (r["distance_km"] is None, r["distance_km"] or 0))
    return results
