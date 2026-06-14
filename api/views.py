import time
from urllib.parse import quote
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status

from .geocoder import geocode_location
from .routing import get_route, find_optimal_fuel_stops, MPG, VEHICLE_RANGE_MILES
from .fuel_data import find_stations_near_point, load_fuel_stations


def build_google_maps_url(start, stops, end):
    """
    Build a Google Maps URL showing the full route
    with all fuel stops as waypoints.
    Clickable link - no API key needed!
    """
    waypoints = [start]
    for stop in stops:
        waypoints.append(f"{stop['city']},{stop['state']}")
    waypoints.append(end)
    
    base = "https://www.google.com/maps/dir/"
    path = "/".join(quote(w) for w in waypoints)
    return base + path


class FuelRouteView(APIView):
    """
    POST /api/route/

    Find cheapest fuel stops for a US road trip.

    Request Body:
    {
        "start": "New York, NY",
        "end":   "Los Angeles, CA"
    }

    Returns:
    - Route summary (distance, cost, gallons)
    - All fuel stops (cheapest stations)
    - Google Maps URL (clickable map)
    - GeoJSON map data (for rendering)
    """

    def post(self, request):
        # --- Validate Input ---
        start_input = request.data.get('start', '').strip()
        end_input   = request.data.get('end',   '').strip()

        if not start_input or not end_input:
            return Response({
                'error': 'Both "start" and "end" are required.',
                'example': {
                    'start': 'New York, NY',
                    'end':   'Los Angeles, CA'
                }
            }, status=status.HTTP_400_BAD_REQUEST)

        try:
            t0 = time.time()

            # --- Step 1: Geocode locations ---
            # Uses local 48,458-city database (0 API calls, instant!)
            start_lat, start_lon, start_display = geocode_location(start_input)
            end_lat,   end_lon,   end_display   = geocode_location(end_input)

            # Validate within USA
            for lat, lon, name in [
                (start_lat, start_lon, start_input),
                (end_lat,   end_lon,   end_input)
            ]:
                if not (18.0 <= lat <= 72.0 and -180.0 <= lon <= -65.0):
                    return Response({
                        'error': f'"{name}" is not within the USA.',
                        'hint': 'Use format: "City, ST" e.g. "Dallas, TX"'
                    }, status=status.HTTP_400_BAD_REQUEST)

            # --- Step 2: Get driving route ---
            # ONE call to OSRM free routing API
            route = get_route(start_lat, start_lon, end_lat, end_lon)
            coords      = route['coordinates']
            total_miles = route['distance_miles']

            # --- Step 3: Find optimal fuel stops ---
            # Pure local computation - 0 extra API calls
            # Picks cheapest stations from 6,738-station database
            fuel_stops, final_leg_miles, final_leg_gallons = find_optimal_fuel_stops(
                coords, total_miles, find_stations_near_point
            )

            # --- Step 4: Calculate total fuel cost ---
            if fuel_stops:
                last_price = fuel_stops[-1]['retail_price']
            else:
                df = load_fuel_stations()
                last_price = float(df['Retail Price'].mean())

            total_cost    = round(
                sum(s['cost_usd'] for s in fuel_stops) + 
                final_leg_gallons * last_price, 2
            )
            total_gallons = round(total_miles / MPG, 2)
            elapsed       = round(time.time() - t0, 3)

            # --- Step 5: Build Google Maps URL ---
            # Shows full route with all fuel stops as waypoints
            # No API key needed!
            google_maps_url = build_google_maps_url(
                start_display,
                fuel_stops,
                end_display
            )

            # --- Build Response ---
            return Response({
                'request': {
                    'start': start_display,
                    'end':   end_display,
                },

                'route_summary': {
                    'total_distance_miles':  total_miles,
                    'estimated_drive_hours': route['duration_hours'],
                    'vehicle_range_miles':   VEHICLE_RANGE_MILES,
                    'vehicle_mpg':           MPG,
                    'total_gallons_needed':  total_gallons,
                    'total_fuel_cost_usd':   total_cost,
                    'number_of_fuel_stops':  len(fuel_stops),
                },

                'fuel_stops': [
                    {
                        'stop_number':             i + 1,
                        'name':                    s['name'],
                        'address':                 s['address'],
                        'city':                    s['city'],
                        'state':                   s['state'],
                        'retail_price_per_gallon': s['retail_price'],
                        'gallons_purchased':        s['gallons_purchased'],
                        'cost_usd':                s['cost_usd'],
                        'cumulative_route_miles':  s['cumulative_route_miles'],
                        'coordinates': {
                            'lat': s['lat'],
                            'lon': s['lon'],
                        },
                    }
                    for i, s in enumerate(fuel_stops)
                ],

                'map': {
                    'google_maps_url': google_maps_url,
                    'note': 'Click the URL to see the full route with all fuel stops on Google Maps',
                    'geojson': {
                        'type': 'FeatureCollection',
                        'features': [
                            # Route line
                            {
                                'type': 'Feature',
                                'geometry': {
                                    'type': 'LineString',
                                    'coordinates': coords,
                                },
                                'properties': {
                                    'distance_miles': total_miles,
                                    'duration_hours': route['duration_hours'],
                                }
                            },
                            # Start marker
                            {
                                'type': 'Feature',
                                'geometry': {
                                    'type': 'Point',
                                    'coordinates': [start_lon, start_lat],
                                },
                                'properties': {
                                    'type':  'start',
                                    'label': start_display,
                                }
                            },
                            # End marker
                            {
                                'type': 'Feature',
                                'geometry': {
                                    'type': 'Point',
                                    'coordinates': [end_lon, end_lat],
                                },
                                'properties': {
                                    'type':  'end',
                                    'label': end_display,
                                }
                            },
                            # Fuel stop markers
                            *[
                                {
                                    'type': 'Feature',
                                    'geometry': {
                                        'type': 'Point',
                                        'coordinates': [s['lon'], s['lat']],
                                    },
                                    'properties': {
                                        'type':        'fuel_stop',
                                        'stop_number': i + 1,
                                        'name':        s['name'],
                                        'city':        s['city'],
                                        'state':       s['state'],
                                        'price':       s['retail_price'],
                                        'cost_usd':    s['cost_usd'],
                                        'mile_marker': s['cumulative_route_miles'],
                                    }
                                }
                                for i, s in enumerate(fuel_stops)
                            ]
                        ]
                    }
                },

                'meta': {
                    'processing_time_seconds': elapsed,
                    'route_source':            route['source'],
                    'external_api_calls':      route['api_calls'],
                    'fuel_stations_in_db':     6738,
                }

            }, status=status.HTTP_200_OK)

        except ValueError as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )
        except Exception as e:
            return Response({
                'error':  'Something went wrong.',
                'detail': str(e)
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class FuelStationsView(APIView):
    """
    GET /api/stations/?lat=40.7&lon=-74.0&radius=50
    Find fuel stations near any coordinate.
    """
    def get(self, request):
        try:
            lat    = float(request.query_params.get('lat', 0))
            lon    = float(request.query_params.get('lon', 0))
            radius = float(request.query_params.get('radius', 50))
        except (TypeError, ValueError):
            return Response(
                {'error': 'lat, lon and radius must be numbers.'},
                status=400
            )
        stations = find_stations_near_point(lat, lon, radius_miles=min(radius, 200))
        return Response({
            'count':    len(stations),
            'query':    {'lat': lat, 'lon': lon, 'radius_miles': radius},
            'stations': stations[:50],
        })


class HealthView(APIView):
    """GET /api/health/"""
    def get(self, request):
        df = load_fuel_stations()
        return Response({
            'status':               'ok',
            'fuel_stations_loaded': len(df),
            'average_fuel_price':   round(float(df['Retail Price'].mean()), 3),
            'vehicle_range_miles':  VEHICLE_RANGE_MILES,
            'vehicle_mpg':          MPG,
        })
