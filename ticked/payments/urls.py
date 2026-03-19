from django.urls import path
from .views import mock_pay

urlpatterns = [
    path('payments/mock-pay/', mock_pay),
]