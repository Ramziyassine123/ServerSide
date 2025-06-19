"""
URL patterns for WebSocket alerts - UPDATED with metrics
"""
from django.urls import path
from . import views

urlpatterns = [
    path('info/', views.websocket_info, name='websocket_info'),

    # NEW: Performance metrics endpoints
    path('metrics/', views.websocket_metrics, name='websocket_metrics'),
    path('metrics/reset/', views.reset_websocket_metrics, name='reset_websocket_metrics'),
]
