"""Nearby healthcare lookup.

Providers (tried in this order):
  1. Google Places API (New) - Text Search, when GOOGLE_PLACES_API_KEY is set.
  2. OpenStreetMap (Overpass API + Nominatim geocoder) - free, no key. Used when there is no Google key, or Google fails.

Every result carries lat/lng so the page can draw it on a map.
Privacy: coordinates / area text are used only for the single request and are never stored or logged."""
import math
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import quote_plus

import requests
from django.conf import settings
from django.core.cache import cache
GOOGLE_ENDPOINT = "https://places.googleapis.com/v1/places:searchText"
GOOGLE_FIELDS = ",".join([
    "places.id", "places.displayName", "places.formattedAddress", "places.location",
    "places.nationalPhoneNumber", "places.rating", "places.userRatingCount",
    "places.currentOpeningHours.openNow", "places.googleMapsUri",
])
QUERY = {"hospital": "hospital", "clinic": "medical clinic", "pharmacy": "pharmacy"}

OVERPASS_URLS = [
    "https://overpass-api.de/api/interpreter",
    "https://lz4.overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "AIHealthcareBot-ICTExpo/1.0 (contact: rashmikesha.ict@gmail.com)"
OSM_FILTERS = {
    "hospital": ['["amenity"="hospital"]'],
    "clinic": ['["amenity"="clinic"]', '["amenity"="doctors"]', '["healthcare"="clinic"]'],
    "pharmacy": ['["amenity"="pharmacy"]', '["healthcare"="pharmacy"]'],
}
MAX_RESULTS = 15


class PlacesError(Exception):
    """The message is a UI-string key (see data/ui_en.json) so it can be shown in the visitor's language."""


def haversine_km(lat1, lng1, lat2, lng2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def maps_fallback_url(kind, lat=None, lng=None, area=None):
    q = QUERY.get(kind, kind)
    if lat is not None and lng is not None:
        return f"https://www.google.com/maps/search/{quote_plus(q)}/@{lat:.5f},{lng:.5f},14z"
    return f"https://www.google.com/maps/search/{quote_plus(q + ' near ' + (area or 'Sri Lanka'))}"


def directions_url(lat, lng):
    return f"https://www.google.com/maps/dir/?api=1&destination={lat:.6f},{lng:.6f}"


# ----------------------------------------------------------------------------- Google
def _google(kind, lat, lng, area, radius_m, language):
    body = {"maxResultCount": 20, "languageCode": language or "en", "regionCode": "LK"}
    if lat is not None and lng is not None:
        body["textQuery"] = QUERY[kind]
        body["locationBias"] = {"circle": {"center": {"latitude": lat, "longitude": lng}, "radius": float(min(radius_m, 50000))}}
        body["rankPreference"] = "DISTANCE"
    else:
        body["textQuery"] = f"{QUERY[kind]} near {area}, Sri Lanka"
    try:
        resp = requests.post(GOOGLE_ENDPOINT, json=body, timeout=8, headers={
            "Content-Type": "application/json", "X-Goog-Api-Key": settings.GOOGLE_PLACES_API_KEY,
            "X-Goog-FieldMask": GOOGLE_FIELDS})
    except requests.RequestException:
        raise PlacesError("err.places_unreachable")
    if resp.status_code != 200:
        raise PlacesError("err.places_error")
    results = []
    for p in resp.json().get("places", []):
        loc = p.get("location") or {}
        if "latitude" not in loc:
            continue
        plat, plng = loc["latitude"], loc["longitude"]
        dist = round(haversine_km(lat, lng, plat, plng), 1) if lat is not None else None
        results.append({
            "name": (p.get("displayName") or {}).get("text", "-"), "address": p.get("formattedAddress", ""),
            "phone": p.get("nationalPhoneNumber", ""), "rating": p.get("rating"),
            "open_now": (p.get("currentOpeningHours") or {}).get("openNow"), "hours": "",
            "lat": plat, "lng": plng, "distance_km": dist,
            "maps_url": directions_url(plat, plng)})
    return results


# ----------------------------------------------------------------------------- OpenStreetMap
def _geocode_nominatim(area, language, headers):
    try:
        resp = requests.get(
            NOMINATIM_URL,
            timeout=4,
            headers=headers,
            params={
                "q": f"{area}, Sri Lanka",
                "format": "jsonv2",
                "limit": 1,
                "countrycodes": "lk",
                "accept-language": language or "en",
            },
        )
        if resp.status_code == 200:
            hits = resp.json()
            if hits:
                return float(hits[0]["lat"]), float(hits[0]["lon"])
    except (requests.RequestException, ValueError, KeyError):
        return None
    return None


def _geocode_photon(area, headers):
    try:
        resp = requests.get(
            "https://photon.komoot.io/api/",
            timeout=4,
            headers=headers,
            params={"q": f"{area}, Sri Lanka", "limit": 5},
        )
        if resp.status_code == 200:
            features = resp.json().get("features", [])
            for f in features:
                props = f.get("properties") or {}
                coords = (f.get("geometry") or {}).get("coordinates") or []
                if len(coords) >= 2 and props.get("countrycode", "").upper() in ("LK", ""):
                    return float(coords[1]), float(coords[0])
            if features:
                coords = features[0]["geometry"]["coordinates"]
                return float(coords[1]), float(coords[0])
    except (requests.RequestException, ValueError, KeyError, IndexError):
        return None
    return None


def geocode(area, language="en"):
    """City / area name -> (lat, lng) racing Nominatim and Photon (cached)."""
    cache_key = f"hb_geo:{(language or 'en').lower()}:{area.strip().lower()}"
    cached = cache.get(cache_key)
    if cached:
        return cached

    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    with ThreadPoolExecutor(max_workers=2) as pool:
        futs = [
            pool.submit(_geocode_nominatim, area, language, headers),
            pool.submit(_geocode_photon, area, headers),
        ]
        for fut in as_completed(futs):
            coords = fut.result()
            if coords:
                cache.set(cache_key, coords, timeout=86400)
                return coords

    raise PlacesError("err.area_not_found")

def _overpass_query(kind, lat, lng, radius_m):
    parts = "".join(f"nwr{flt}(around:{int(radius_m)},{lat:.6f},{lng:.6f});" for flt in OSM_FILTERS[kind])
    return f"[out:json][timeout:20];({parts});out center tags 120;"


def _overpass_single(url, query):
    try:
        resp = requests.post(url, data={"data": query}, timeout=6, headers={"User-Agent": USER_AGENT})
        if resp.status_code == 200:
            return resp.json().get("elements", [])
    except (requests.RequestException, ValueError):
        return None
    return None


def _overpass(query):
    with ThreadPoolExecutor(max_workers=len(OVERPASS_URLS)) as pool:
        futures = [pool.submit(_overpass_single, url, query) for url in OVERPASS_URLS]
        for fut in as_completed(futures):
            elements = fut.result()
            if elements is not None:
                return elements
    raise PlacesError("err.search_unavailable")


def parse_overpass(elements, lat, lng, language="en"):
    """OSM elements -> result dicts, nearest first. Unnamed places are skipped (they are not useful to a patient)."""
    seen, results = set(), []
    for el in elements:
        tags = el.get("tags") or {}
        name = tags.get(f"name:{language}") or tags.get("name") or tags.get("name:en") or ""
        if not name:
            continue
        plat = el.get("lat", (el.get("center") or {}).get("lat"))
        plng = el.get("lon", (el.get("center") or {}).get("lon"))
        if plat is None or plng is None:
            continue
        key = (name.lower(), round(plat, 4), round(plng, 4))
        if key in seen:
            continue
        seen.add(key)
        street = " ".join(x for x in [tags.get("addr:housenumber"), tags.get("addr:street")] if x)
        town = tags.get("addr:city") or tags.get("addr:town") or tags.get("addr:suburb") or ""
        phone = (tags.get("phone") or tags.get("contact:phone") or "").split(";")[0].strip()
        results.append({
            "name": name, "address": ", ".join(x for x in [street, town] if x), "phone": phone, "rating": None,
            "open_now": None, "hours": tags.get("opening_hours", ""), "lat": plat, "lng": plng,
            "distance_km": round(haversine_km(lat, lng, plat, plng), 1), "maps_url": directions_url(plat, plng)})
    results.sort(key=lambda r: r["distance_km"])
    return results[:MAX_RESULTS]


def _photon_nearby_fallback(kind, lat, lng, area, language="en"):
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    q_word = QUERY.get(kind, kind)
    query_text = f"{q_word} {area} Sri Lanka" if area else f"{q_word} Sri Lanka"
    try:
        resp = requests.get(
            "https://photon.komoot.io/api/",
            timeout=10,
            headers=headers,
            params={"q": query_text, "lat": lat, "lon": lng, "limit": MAX_RESULTS},
        )
        if resp.status_code != 200:
            return []
        seen, results = set(), []
        for feat in resp.json().get("features", []):
            props = feat.get("properties") or {}
            coords = (feat.get("geometry") or {}).get("coordinates") or []
            if len(coords) < 2:
                continue
            plng, plat = float(coords[0]), float(coords[1])
            name = props.get("name") or ""
            if not name:
                continue
            key = (name.lower(), round(plat, 4), round(plng, 4))
            if key in seen:
                continue
            seen.add(key)
            addr_parts = [p for p in [props.get("street"), props.get("city") or props.get("district")] if p]
            results.append({
                "name": name,
                "address": ", ".join(addr_parts),
                "phone": "",
                "rating": None,
                "open_now": None,
                "hours": "",
                "lat": plat,
                "lng": plng,
                "distance_km": round(haversine_km(lat, lng, plat, plng), 1),
                "maps_url": directions_url(plat, plng),
            })
        results.sort(key=lambda r: r["distance_km"])
        return results[:MAX_RESULTS]
    except (requests.RequestException, ValueError, KeyError, IndexError):
        return []


def _osm(kind, lat, lng, area, radius_m, language):
    if lat is None or lng is None:
        lat, lng = geocode(area, language)
    try:
        elements = _overpass(_overpass_query(kind, lat, lng, radius_m))
        results = parse_overpass(elements, lat, lng, language)
        expanded = False
        if len(results) < 3 and radius_m < 30000:
            wider = min(radius_m * 3, 30000)
            results = parse_overpass(_overpass(_overpass_query(kind, lat, lng, wider)), lat, lng, language)
            expanded = True
        return results, {"lat": lat, "lng": lng}, expanded
    except PlacesError:
        fallback_results = _photon_nearby_fallback(kind, lat, lng, area, language)
        if fallback_results:
            return fallback_results, {"lat": lat, "lng": lng}, True
        raise


# ----------------------------------------------------------------------------- public entry point
def search_facilities(kind, lat=None, lng=None, area=None, radius_m=5000, language="en"):
    """Returns {"results": [...], "center": {lat, lng} | None, "source": "google" | "osm", "expanded": bool}."""
    if kind not in QUERY:
        raise PlacesError("err.unknown_type")
    if (lat is None or lng is None) and not area:
        raise PlacesError("err.provide_location")
    center = {"lat": lat, "lng": lng} if lat is not None and lng is not None else None
    if settings.GOOGLE_PLACES_API_KEY:
        try:
            results = _google(kind, lat, lng, area, radius_m, language)
            if results:
                return {"results": results[:MAX_RESULTS], "center": center, "source": "google", "expanded": False}
        except PlacesError:
            pass                                          # fall back to OpenStreetMap
    results, center, expanded = _osm(kind, lat, lng, area, radius_m, language)
    return {"results": results, "center": center, "source": "osm", "expanded": expanded}
