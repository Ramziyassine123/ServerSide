"""
Views for Firebase push notifications - CLEANED VERSION
"""
import json
import time
import threading
import os
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from django.conf import settings
from .models import FCMToken, AlertLog
import logging

logger = logging.getLogger(__name__)

# Only import Firebase functions if the service account file exists
try:
    if hasattr(settings, 'FIREBASE_SERVICE_ACCOUNT_KEY') and os.path.exists(settings.FIREBASE_SERVICE_ACCOUNT_KEY):
        from .firebase import send_push_notification_multicast

        FIREBASE_AVAILABLE = True
    else:
        FIREBASE_AVAILABLE = False
        logger.warning("Firebase service account file not found - push notifications disabled")
except ImportError as e:
    FIREBASE_AVAILABLE = False
    logger.warning(f"Firebase import failed: {e}")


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
@require_http_methods(["POST"])
def register_token(request):
    """Register FCM token for push notifications"""
    try:
        data = json.loads(request.body)
        token = data.get('token')

        if not token:
            return JsonResponse({
                'status': 'error',
                'message': 'Token is required'
            }, status=400)

        # Create or get the token
        fcm_token, created = FCMToken.objects.get_or_create(
            token=token,
            defaults={'is_active': True}
        )

        if not created:
            # Token already exists, update it to active
            fcm_token.is_active = True
            fcm_token.save()

        # After saving new token
        FCMToken.cleanup_old_tokens()  # Add this line

        logger.info(f"FCM token registered: {token[:20]}...")

        return JsonResponse({
            'status': 'success',
            'message': 'Token registered successfully',
            'token_id': fcm_token.id,
            'created': created
        })

    except json.JSONDecodeError:
        return JsonResponse({
            'status': 'error',
            'message': 'Invalid JSON'
        }, status=400)
    except Exception as e:
        logger.error(f"Error registering token: {e}")
        return JsonResponse({
            'status': 'error',
            'message': 'Registration failed'
        }, status=500)


def send_alerts_sequential_worker(delay_seconds):
    """Worker function to send alerts sequentially"""
    if not FIREBASE_AVAILABLE:
        logger.error("Firebase not available - cannot send sequential alerts")
        return

    alerts = load_alerts()
    if not alerts:
        logger.error("No alerts found in JSON file")
        return

    active_tokens = list(FCMToken.objects.filter(is_active=True).values_list('token', flat=True))
    if not active_tokens:
        logger.error("No active tokens found")
        return

    for i, alert in enumerate(alerts):
        try:
            title = alert.get('title', f'Alert {i + 1}')
            message = alert.get('message', 'You have a new alert')

            # Add sequence information
            data = {
                'alert_index': str(i),
                'sequence_position': str(i + 1),
                'total_alerts': str(len(alerts))
            }

            success, response = send_push_notification_multicast(
                active_tokens,
                title,
                message,
                data
            )

            if success:
                AlertLog.objects.create(
                    alert_title=title,
                    alert_message=message,
                    alert_type='push_sequential',
                    recipient_count=len(active_tokens)
                )
                logger.info(f"Sent alert {i + 1}/{len(alerts)}: {title}")
            else:
                logger.error(f"Failed to send alert {i + 1}: {response}")

            # Wait before sending next alert (except for the last one)
            if i < len(alerts) - 1:
                time.sleep(delay_seconds)

        except Exception as e:
            logger.error(f"Error sending alert {i + 1}: {e}")


@csrf_exempt
@require_http_methods(["POST"])
def send_sequential_alerts(request):
    """Send alerts sequentially to registered FCM tokens with limited token processing"""
    try:
        data = json.loads(request.body)
        delay = data.get('delay', 3.0)  # Default 3-second delay

        # Validate delay
        if delay < 0.5:
            delay = 0.5
        elif delay > 60:
            delay = 60

        # LIMIT THE TOKENS BEING PROCESSED - Only use last 10 active tokens
        all_tokens = FCMToken.objects.filter(is_active=True).order_by('-created_at')[:10]

        if not all_tokens.exists():
            return JsonResponse({
                'status': 'no_tokens',
                'message': 'No valid FCM tokens found',
                'total_alerts': 0,
                'delay_seconds': delay
            })

        # Load alerts from JSON file
        try:
            with open(settings.ALERTS_JSON_FILE, 'r') as file:
                data = json.load(file)
                alerts = data.get('alerts', [])
        except FileNotFoundError:
            return JsonResponse({
                'status': 'error',
                'message': 'Alerts file not found',
                'total_alerts': 0
            }, status=404)
        except json.JSONDecodeError:
            return JsonResponse({
                'status': 'error',
                'message': 'Invalid alerts file format',
                'total_alerts': 0
            }, status=400)

        if not alerts:
            return JsonResponse({
                'status': 'no_alerts',
                'message': 'No alerts found in file',
                'total_alerts': 0
            })

        # Start sequential sending in background thread
        def send_alerts_thread():
            tokens = [token.token for token in all_tokens]
            logger.info(f"Starting sequential alerts to {len(tokens)} tokens with {delay}s delay")

            for i, alert in enumerate(alerts):
                try:
                    title = alert.get('title', f'Alert {i + 1}')
                    message = alert.get('message', 'Alert message')

                    # Send to all active tokens
                    success, response = send_push_notification_multicast(
                        tokens,
                        title,
                        message,
                        data={
                            'alert_index': str(i + 1),
                            'sequence_position': str(i + 1),
                            'total_alerts': str(len(alerts))
                        }
                    )

                    if success:
                        logger.info(f"Sent alert {i + 1}/{len(alerts)}: {title}")
                    else:
                        logger.error(f"Failed to send alert {i + 1}/{len(alerts)}: {response}")

                    # Wait before sending next alert (except for the last one)
                    if i < len(alerts) - 1:
                        time.sleep(delay)

                except Exception as e:
                    logger.error(f"Error sending alert {i + 1}: {e}")
                    continue

            logger.info(f"Completed sending {len(alerts)} alerts to {len(tokens)} tokens")

        # Start background thread
        thread = threading.Thread(target=send_alerts_thread)
        thread.daemon = True
        thread.start()

        return JsonResponse({
            'status': 'started',
            'message': f'Sequential alerts started for {len(all_tokens)} tokens',
            'total_alerts': len(alerts),
            'delay_seconds': delay,
            'active_tokens': len(all_tokens)
        })

    except json.JSONDecodeError:
        return JsonResponse({
            'status': 'error',
            'message': 'Invalid JSON in request body',
            'total_alerts': 0
        }, status=400)
    except Exception as e:
        logger.error(f"Error in send_sequential_alerts: {e}")
        return JsonResponse({
            'status': 'error',
            'message': f'Server error: {str(e)}',
            'total_alerts': 0
        }, status=500)


@require_http_methods(["GET"])
def get_alerts(request):
    """Get all available alerts"""
    alerts = load_alerts()
    return JsonResponse({'alerts': alerts})


@require_http_methods(["GET"])
def get_stats(request):
    """Get push notification statistics"""
    active_tokens = FCMToken.objects.filter(is_active=True).count()
    total_tokens = FCMToken.objects.count()
    recent_alerts = AlertLog.objects.filter(alert_type__startswith='push').count()

    return JsonResponse({
        'active_tokens': active_tokens,
        'total_tokens': total_tokens,
        'total_alerts_sent': recent_alerts,
        'firebase_available': FIREBASE_AVAILABLE,
        'firebase_status': 'Configured' if FIREBASE_AVAILABLE else 'Not configured'
    })
