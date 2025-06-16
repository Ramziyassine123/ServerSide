"""
URL patterns for push notifications
"""
from django.urls import path
from . import views

urlpatterns = [
    path('register-token/', views.register_token, name='register_token'),
    path('send-sequential/', views.send_sequential_alerts, name='send_sequential_alerts'),
    path('alerts/', views.get_alerts, name='get_alerts'),
    path('stats/', views.get_stats, name='get_stats'),
]
