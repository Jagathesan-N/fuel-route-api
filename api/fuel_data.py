import os
import math
import pandas as pd
from functools import lru_cache
from django.conf import settings

# State centroids fallback only
STATE_CENTROIDS = {
    'AL': (32.806671, -86.791130), 'AK': (61.370716, -152.404419),
    'AZ': (33.729759, -111.431221), 'AR': (34.969704, -92.373123),
    'CA': (36.116203, -119.681564), 'CO': (39.059811, -105.311104),
    'CT': (41.597782, -72.755371), 'DE': (39.318523, -75.507141),
    'FL': (27.766279, -81.686783), 'GA': (33.040619, -83.643074),
    'HI': (21.094318, -157.498337), 'ID': (44.240459, -114.478828),
    'IL': (40.349457, -88.986137), 'IN': (39.849426, -86.258278),
    'IA': (42.011539, -93.210526), 'KS': (38.526600, -96.726486),
    'KY': (37.668140, -84.670067), 'LA': (31.169960, -91.867805),
    'ME': (44.693947, -69.381927), 'MD': (39.063946, -76.802101),
    'MA': (42.230171, -71.530106), 'MI': (43.326618, -84.536095),
    'MN': (45.694454, -93.900192), 'MS': (32.741646, -89.678696),
    'MO': (38.456085, -92.288368), 'MT': (46.921925, -110.454353),
    'NE': (41.125370, -98.268082), 'NV': (38.313515, -117.055374),
    'NH': (43.452492, -71.563896), 'NJ': (40.298904, -74.521011),
    'NM': (34.840515, -106.248482), 'NY': (42.165726, -74.948051),
    'NC': (35.630066, -79.806419), 'ND': (47.528912, -99.784012),
    'OH': (40.388783, -82.764915), 'OK': (35.565342, -96.928917),
    'OR': (44.572021, -122.070938), 'PA': (40.590752, -77.209755),
    'RI': (41.680893, -71.511780), 'SC': (33.856892, -80.945007),
    'SD': (44.299782, -99.438828), 'TN': (35.747845, -86.692345),
    'TX': (31.054487, -97.563461), 'UT': (40.150032, -111.862434),
    'VT': (44.045876, -72.710686), 'VA': (37.769337, -78.169968),
    'WA': (47.400902, -121.490494), 'WV': (38.491226, -80.954453),
    'WI': (44.268543, -89.616508), 'WY': (42.755966, -107.302490),
    'DC': (38.897438, -77.026817),
    # Canadian provinces (some stations are near border)
    'BC': (53.7267, -127.6476), 'ON': (51.2538, -85.3232),
    'AB': (53.9333, -116.5765), 'SK': (52.9399, -106.4509),
    'MB': (53.7609, -98.8139), 'QC': (52.9399, -73.5491),
}


@lru_cache(maxsize=1)
def _load_city_coords():
    """Build city->coords lookup from US cities database."""
    city_db_path = os.path.join(os.path.dirname(settings.FUEL_PRICES_CSV), 'us_cities.csv')
    if not os.path.exists(city_db_path):
        return {}
    df = pd.read_csv(city_db_path)
    lookup = {}
    for _, row in df.iterrows():
        key = (str(row['CITY']).strip().lower(), str(row['STATE_CODE']).strip().upper())
        if key not in lookup:
            lookup[key] = (float(row['LATITUDE']), float(row['LONGITUDE']))
    return lookup


@lru_cache(maxsize=1)
def load_fuel_stations():
    """Load and preprocess fuel station data from CSV. Cached after first load."""
    csv_path = settings.FUEL_PRICES_CSV
    df = pd.read_csv(csv_path)
    df.columns = df.columns.str.strip()
    df['City'] = df['City'].str.strip()
    df['State'] = df['State'].str.strip()
    df['Retail Price'] = pd.to_numeric(df['Retail Price'], errors='coerce')
    df = df.dropna(subset=['Retail Price'])

    # Keep lowest price per truckstop ID
    df = df.sort_values('Retail Price').drop_duplicates(subset=['OPIS Truckstop ID'], keep='first')

    city_coords = _load_city_coords()

    def get_coords(row):
        city = row['City'].lower()
        state = row['State'].upper()
        # Try city+state lookup first
        coords = city_coords.get((city, state))
        if coords:
            return coords
        # Fall back to state centroid
        return STATE_CENTROIDS.get(state, (39.5, -98.35))

    coords = df.apply(get_coords, axis=1)
    df['lat'] = coords.apply(lambda c: c[0])
    df['lon'] = coords.apply(lambda c: c[1])

    return df.reset_index(drop=True)


def haversine(lat1, lon1, lat2, lon2):
    """Distance in miles between two lat/lon points."""
    R = 3958.8
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi/2)**2 + math.cos(phi1)*math.cos(phi2)*math.sin(dlambda/2)**2
    return 2 * R * math.asin(math.sqrt(a))


def find_stations_near_point(lat, lon, radius_miles=50):
    """Find fuel stations within radius_miles of a point, sorted by price."""
    df = load_fuel_stations()
    results = []
    for _, row in df.iterrows():
        dist = haversine(lat, lon, row['lat'], row['lon'])
        if dist <= radius_miles:
            results.append({
                'truckstop_id': int(row['OPIS Truckstop ID']),
                'name': row['Truckstop Name'],
                'address': row['Address'],
                'city': row['City'],
                'state': row['State'],
                'retail_price': round(float(row['Retail Price']), 3),
                'lat': round(float(row['lat']), 6),
                'lon': round(float(row['lon']), 6),
                'distance_from_point_miles': round(dist, 1),
            })
    results.sort(key=lambda x: x['retail_price'])
    return results
