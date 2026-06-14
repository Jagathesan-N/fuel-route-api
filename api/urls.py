from django.urls import path
from .views import FuelRouteView, FuelStationsView, HealthView

urlpatterns = [
    path('route/', FuelRouteView.as_view(), name='fuel-route'),
    path('stations/', FuelStationsView.as_view(), name='fuel-stations'),
    path('health/', HealthView.as_view(), name='health'),
]
