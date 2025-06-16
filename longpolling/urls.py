"""
URL patterns for long polling alerts
"""
from django.urls import path
from . import views

urlpatterns = [
    path('alerts/', views.long_poll_alerts, name='long_poll_alerts'),  # This creates /api/poll/alerts/
    path('all-alerts/', views.get_all_alerts, name='get_all_alerts'),
    path('reset/', views.reset_alert_index, name='reset_alert_index'),
    path('status/', views.poll_status, name='poll_status'),
]
