# Fuel Route Optimizer API

Django REST API that finds the optimal (cheapest) fuel stops along a US driving route.

## Requirements
- Python 3.10+
- See `requirements.txt`

## Setup

```bash
pip install -r requirements.txt
python manage.py runserver
```

## Endpoints

### POST /api/route/
Find optimal fuel stops between two US locations.

**Request:**
```json
{
  "start": "New York, NY",
  "end": "Los Angeles, CA"
}
```

**Response:**
```json
{
  "request": { "start": "...", "end": "..." },
  "route_summary": {
    "total_distance_miles": 2789.5,
    "estimated_drive_hours": 40.2,
    "vehicle_range_miles": 500,
    "vehicle_mpg": 10,
    "total_gallons_needed": 278.95,
    "total_fuel_cost_usd": 847.23,
    "number_of_fuel_stops": 5
  },
  "fuel_stops": [
    {
      "stop_number": 1,
      "name": "PILOT TRAVEL CENTER #42",
      "city": "Columbus",
      "state": "OH",
      "retail_price_per_gallon": 2.899,
      "gallons_purchased": 48.5,
      "cost_usd": 140.60,
      "cumulative_route_miles": 487.3,
      "coordinates": { "lat": 39.96, "lon": -82.99 }
    }
  ],
  "map_data": {
    "type": "FeatureCollection",
    "features": [
      { "type": "Feature", "geometry": { "type": "LineString", "coordinates": [[...]] } },
      { "type": "Feature", "geometry": { "type": "Point", "coordinates": [...] } }
    ]
  },
  "meta": { "processing_time_seconds": 1.2, "external_api_calls": 1 }
}
```

### GET /api/stations/?lat=40.7&lon=-74.0&radius=50
Find fuel stations near a coordinate (radius in miles).

### GET /api/health/
Health check + stats.

## Architecture

- **Geocoding**: Built-in city database (100+ major US cities) + Nominatim fallback
- **Routing**: OSRM public API (1 call) + fallback to interpolated path
- **Fuel optimization**: Greedy local algorithm — scans route every 25 miles, picks cheapest station when fuel < 100 miles remaining
- **Fuel data**: 6,738 truckstop price records loaded from CSV at startup (cached in memory)

## Vehicle Assumptions
- Range: 500 miles per full tank
- Fuel efficiency: 10 MPG
- Tank capacity: 50 gallons
