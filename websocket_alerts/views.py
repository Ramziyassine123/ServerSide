"""
WebSocket views for metrics and performance data
"""
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt
import time
import logging

logger = logging.getLogger(__name__)


@require_http_methods(["GET"])
def websocket_info(request):
    """Provide WebSocket connection information"""
    return JsonResponse({
        'websocket_url': 'ws://localhost:8001/ws/alerts/',
        'protocol': 'WebSocket',
        'description': 'Real-time alert delivery via WebSocket connection',
        'server_timestamp': time.time() * 1000
    })


@require_http_methods(["GET"])
def websocket_metrics(request):
    """Get real-time WebSocket performance metrics"""
    try:
        # Import here to avoid circular imports
        from .consumers import websocket_metrics

        metrics_data = websocket_metrics.get_real_metrics()

        return JsonResponse({
            'technology': 'websocket',
            'metrics': metrics_data,
            'server_timestamp': time.time() * 1000,
            'uptime_seconds': time.time() - websocket_metrics.start_time
        })

    except Exception as e:
        logger.error(f"Error getting WebSocket metrics: {e}")
        return JsonResponse({
            'error': 'Failed to get WebSocket metrics',
            'details': str(e),
            'server_timestamp': time.time() * 1000
        }, status=500)


@csrf_exempt
@require_http_methods(["POST"])
def reset_websocket_metrics(request):
    """Reset WebSocket performance metrics"""
    try:
        from .consumers import websocket_metrics

        # Reset metrics
        websocket_metrics.__init__()

        return JsonResponse({
            'message': 'WebSocket metrics reset successfully',
            'server_timestamp': time.time() * 1000
        })

    except Exception as e:
        logger.error(f"Error resetting WebSocket metrics: {e}")
        return JsonResponse({
            'error': 'Failed to reset WebSocket metrics',
            'details': str(e),
            'server_timestamp': time.time() * 1000
        }, status=500)
