import csv
import os
import re
import requests
from functools import lru_cache
from django.conf import settings

# Valid US state codes ONLY
US_STATES = {
    'AL','AK','AZ','AR','CA','CO','CT','DE','FL','GA',
    'HI','ID','IL','IN','IA','KS','KY','LA','ME','MD',
    'MA','MI','MN','MS','MO','MT','NE','NV','NH','NJ',
    'NM','NY','NC','ND','OH','OK','OR','PA','RI','SC',
    'SD','TN','TX','UT','VT','VA','WA','WV','WI','WY',
    'DC','PR','GU','VI','AS','MP',
}

# Non-US codes that are NOT US states
NON_US_ONLY = {
    'UK','GB','FR','DE','AU','JP','CN','MX','BR',
    'IT','ES','PT','NL','BE','CH','AT','SE','NO','DK',
    'FI','PL','RU','ZA','NG','KE','EG','AE','SA','PK',
    'BD','LK','NP','AF','IR','IQ','TR','GR','CZ','HU',
    'RO','UA','BY','KZ','TH','VN','PH','MY','SG','NZ',
    'AR','CL','PE','VE','EC','BO','PY','UY',
}

US_LAT_MIN, US_LAT_MAX = 18.0, 72.0
US_LON_MIN, US_LON_MAX = -180.0, -65.0


@lru_cache(maxsize=1)
def _load_cities_db():
    """Load US cities CSV into memory. Cached."""
    db = {}
    csv_path = os.path.join(settings.BASE_DIR, 'us_cities.csv')
    with open(csv_path, newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            city  = row['CITY'].strip().lower()
            state = row['STATE_CODE'].strip().upper()
            lat   = float(row['LATITUDE'])
            lon   = float(row['LONGITUDE'])
            key   = f"{city}, {state}"
            db[key] = (lat, lon, f"{row['CITY']}, {state}")
            if city not in db:
                db[city] = (lat, lon, f"{row['CITY']}, {state}")
    return db


def _normalize(text):
    text = text.lower().strip()
    text = re.sub(r'\s+', ' ', text)
    text = re.sub(r',?\s*(usa|united states)$', '', text)
    return text.strip().rstrip(',').strip()


def geocode_location(location_str):
    """
    Convert US city name to (lat, lon, display_name).
    Raises ValueError for non-US or unknown locations.
    """
    # Extract the part after comma (state or country code)
    suffix = None
    if ',' in location_str:
        suffix = location_str.split(',')[-1].strip().upper()

    # Reject if suffix is a known non-US country code
    if suffix and suffix in NON_US_ONLY:
        raise ValueError(
            f'"{location_str}" is not a US location. '
            f'Only US cities are supported. '
            f'Example: "New York, NY" or "Los Angeles, CA"'
        )

    # If suffix given and it's not a valid US state, reject
    if suffix and len(suffix) == 2 and suffix not in US_STATES and suffix not in NON_US_ONLY:
        raise ValueError(
            f'"{suffix}" is not a valid US state code. '
            f'Use 2-letter state codes like TX, NY, CA. '
            f'Example: "Dallas, TX"'
        )

    normalized = _normalize(location_str)
    db = _load_cities_db()

    # Exact match "city, state"
    if normalized in db:
        return db[normalized]

    # Split and search
    if ',' in normalized:
        parts      = normalized.split(',', 1)
        city_part  = parts[0].strip()
        state_part = parts[1].strip().upper()

        if state_part in US_STATES:
            key = f"{city_part}, {state_part}"
            if key in db:
                return db[key]
            if city_part in db:
                return db[city_part]
    else:
        # City name only
        if normalized in db:
            return db[normalized]
        # Fuzzy
        for key, val in db.items():
            if key.startswith(normalized + ','):
                return val

    # Nominatim fallback
    try:
        resp = requests.get(
            'https://nominatim.openstreetmap.org/search',
            params={
                'q': location_str + ', USA',
                'format': 'json',
                'limit': 1,
                'countrycodes': 'us',
            },
            headers={'User-Agent': 'FuelRouteAPI/1.0'},
            timeout=10
        )
        if resp.status_code == 200:
            results = resp.json()
            if results:
                lat = float(results[0]['lat'])
                lon = float(results[0]['lon'])
                if US_LAT_MIN <= lat <= US_LAT_MAX and US_LON_MIN <= lon <= US_LON_MAX:
                    return lat, lon, results[0]['display_name']
    except Exception:
        pass

    raise ValueError(
        f'Could not find "{location_str}". '
        f'Please use format "City, ST" e.g. "Dallas, TX" or "Miami, FL"'
    )
