import math
import requests

OSRM_BASE = "http://router.project-osrm.org"
VEHICLE_RANGE_MILES = 500
MPG = 10
TANK_GALLONS = 50


def get_route(start_lat, start_lon, end_lat, end_lon):
    """
    Get driving route from OSRM.
    Uses simplified geometry for speed.
    Falls back to interpolation if OSRM unreachable.
    """
    try:
        url = f"{OSRM_BASE}/route/v1/driving/{start_lon},{start_lat};{end_lon},{end_lat}"
        resp = requests.get(url, params={
            'overview': 'simplified',  # simplified = fewer points = faster!
            'geometries': 'geojson',
            'steps': 'false'
        }, timeout=10)
        resp.raise_for_status()
        data = resp.json()

        if data.get('code') == 'Ok':
            route = data['routes'][0]
            return {
                'coordinates': route['geometry']['coordinates'],
                'distance_miles': round(route['distance'] * 0.000621371, 2),
                'duration_hours': round(route['duration'] / 3600, 2),
                'source': 'osrm',
                'api_calls': 1,
            }
    except Exception:
        pass

    # Fallback: straight line * 1.2 road factor
    dist = haversine(start_lat, start_lon, end_lat, end_lon) * 1.2
    n = 100  # fewer points for speed
    coords = [
        [start_lon + (end_lon - start_lon) * i / (n-1),
         start_lat + (end_lat - start_lat) * i / (n-1)]
        for i in range(n)
    ]
    return {
        'coordinates': coords,
        'distance_miles': round(dist, 2),
        'duration_hours': round(dist / 60, 2),
        'source': 'interpolated_fallback',
        'api_calls': 0,
    }


def haversine(lat1, lon1, lat2, lon2):
    """Distance in miles between two GPS points."""
    R = 3958.8
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi/2)**2 + math.cos(phi1)*math.cos(phi2)*math.sin(dlam/2)**2
    return 2 * R * math.asin(math.sqrt(a))


def sample_route(coordinates, interval_miles=25):
    """
    Sample route every interval_miles.
    Input:  [[lon, lat], ...]
    Output: [(lat, lon), ...]
    """
    if not coordinates:
        return []
    pts = [(c[1], c[0]) for c in coordinates]
    sampled = [pts[0]]
    accum = 0.0
    for i in range(1, len(pts)):
        accum += haversine(pts[i-1][0], pts[i-1][1], pts[i][0], pts[i][1])
        if accum >= interval_miles:
            sampled.append(pts[i])
            accum = 0.0
    if sampled[-1] != pts[-1]:
        sampled.append(pts[-1])
    return sampled


def find_optimal_fuel_stops(route_coords, total_miles, fuel_stations_fn):
    """
    Find cheapest fuel stops along the route.
    Pure local computation - no API calls.
    """
    waypoints = sample_route(route_coords, interval_miles=25)
    if not waypoints:
        return [], total_miles, total_miles / MPG

    # Build cumulative mileage
    cum = [0.0]
    for i in range(1, len(waypoints)):
        cum.append(cum[-1] + haversine(
            waypoints[i-1][0], waypoints[i-1][1],
            waypoints[i][0], waypoints[i][1]
        ))

    total = cum[-1]
    stops = []
    remaining = VEHICLE_RANGE_MILES  # start full tank
    last_fill_mile = 0.0

    i = 0
    while i < len(waypoints):
        miles_here = cum[i]
        range_left = remaining - (miles_here - last_fill_mile)
        miles_to_end = total - miles_here

        # Can reach destination?
        if range_left >= miles_to_end:
            break

        # Running low - find cheapest station
        if range_left <= 100:
            search_window = max(20, range_left - 30)
            best = None
            best_price = float('inf')
            best_mile = 0.0

            for j in range(i, len(waypoints)):
                if cum[j] - miles_here > search_window:
                    break
                nearby = fuel_stations_fn(
                    waypoints[j][0], waypoints[j][1], radius_miles=45
                )
                for stn in nearby:
                    if stn['retail_price'] < best_price:
                        best_price = stn['retail_price']
                        best = dict(stn)
                        best_mile = cum[j]

            if best:
                miles_driven = best_mile - last_fill_mile
                gallons = round(miles_driven / MPG, 2)
                best.update({
                    'cumulative_route_miles': round(best_mile, 1),
                    'gallons_purchased': gallons,
                    'cost_usd': round(gallons * best['retail_price'], 2),
                })
                stops.append(best)
                last_fill_mile = best_mile
                remaining = VEHICLE_RANGE_MILES
                while i < len(waypoints) and cum[i] <= best_mile:
                    i += 1
                continue

        i += 1

    final_miles = total - last_fill_mile
    return stops, round(final_miles, 2), round(final_miles / MPG, 2)
