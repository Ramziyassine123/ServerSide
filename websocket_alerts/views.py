"""
WebSocket views (for any HTTP endpoints if needed)
"""
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods


@require_http_methods(["GET"])
def websocket_info(request):
    """Provide WebSocket connection information"""
    return JsonResponse({
        'websocket_url': 'ws://localhost:8001/ws/alerts/',
        'protocol': 'WebSocket',
        'description': 'Real-time alert delivery via WebSocket connection'
    })
