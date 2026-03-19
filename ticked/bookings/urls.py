from django.urls import path
from .views import hold_booking, lookup_booking, booking_detail, expire_cleanup

urlpatterns = [
    path('bookings/hold/', hold_booking),
    path('bookings/lookup/', lookup_booking),
    path('bookings/expire-cleanup/', expire_cleanup),
    path('bookings/<str:booking_code>/', booking_detail),
]