from django.urls import path
from .views import city_list, route_search, trip_seats

urlpatterns = [
    path('cities/', city_list),
    path('routes/search/', route_search),
    path('trips/<int:trip_id>/seats/', trip_seats),
]