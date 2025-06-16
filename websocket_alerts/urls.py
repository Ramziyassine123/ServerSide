"""
URL patterns for WebSocket alerts (HTTP endpoints)
"""
from django.urls import path
from . import views

urlpatterns = [
    path('info/', views.websocket_info, name='websocket_info'),
]
