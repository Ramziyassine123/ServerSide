"""
Views for HTTP Long Polling alert delivery
"""
import json
import time
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from django.conf import settings
import logging

logger = logging.getLogger(__name__)

# Global variable to track alert index for cycling
current_alert_index = 0


def load_alerts():
    """Load alerts from JSON file"""
    try:
        with open(settings.ALERTS_JSON_FILE, 'r') as file:
            data = json.load(file)
            return data.get('alerts', [])
    except Exception as e:
        logger.error(f"Error loading alerts: {e}")
        return []


@csrf_exempt
@require_http_methods(["GET", "POST"])
def long_poll_alerts(request):
    """
    Long polling endpoint for alerts
    Returns one alert at a time, cycling through the available alerts
    """
    global current_alert_index

    try:
        alerts = load_alerts()

        if not alerts:
            return JsonResponse({'error': 'No alerts available'}, status=404)

        # Get the current alert
        current_alert = alerts[current_alert_index]

        # Move to next alert for next request
        current_alert_index = (current_alert_index + 1) % len(alerts)

        # Simulate processing time (long polling delay)
        time.sleep(2)

        response_data = {
            'alert': {
                'title': current_alert.get('title', 'Alert'),
                'message': current_alert.get('message', 'Alert message'),
                'sequence': current_alert_index + 1,
                'total': len(alerts),
                'timestamp': time.time()
            },
            'has_more': True,
            'next_index': current_alert_index
        }

        return JsonResponse(response_data)

    except Exception as e:
        logger.error(f"Error in long polling: {e}")
        return JsonResponse({'error': str(e)}, status=500)


@require_http_methods(["GET"])
def get_all_alerts(request):
    """Get all available alerts at once"""
    try:
        alerts = load_alerts()
        return JsonResponse({
            'alerts': alerts,
            'total_count': len(alerts)
        })
    except Exception as e:
        logger.error(f"Error getting all alerts: {e}")
        return JsonResponse({'error': str(e)}, status=500)


@csrf_exempt
@require_http_methods(["POST"])
def reset_alert_index(request):
    """Reset the alert index to start from beginning"""
    global current_alert_index
    current_alert_index = 0

    return JsonResponse({
        'message': 'Alert index reset to 0',
        'current_index': current_alert_index
    })


@require_http_methods(["GET"])
def poll_status(request):
    """Get current polling status"""
    global current_alert_index
    alerts = load_alerts()

    return JsonResponse({
        'current_index': current_alert_index,
        'total_alerts': len(alerts),
        'next_alert_title': alerts[current_alert_index].get('title', 'N/A') if alerts else 'No alerts'
    })
