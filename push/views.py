from .models import FCMToken
from .serializers import (
    FCMTokenSerializer,
    SequentialAlertRequestSerializer,
    SequentialAlertResponseSerializer,
    PushStatsSerializer
)
from .firebase import send_push_notification_multicast
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import AllowAny
from rest_framework.decorators import permission_classes
import logging
import json
import time

logger = logging.getLogger(__name__)


# Added explicit permission decorator to prevent auth issues
@permission_classes([AllowAny])
class FCMTokenViewSet(viewsets.ModelViewSet):
    """ViewSet for FCM token management"""
    queryset = FCMToken.objects.all()
    serializer_class = FCMTokenSerializer
    permission_classes = [AllowAny]

    def perform_authentication(self, request):
        """Skip authentication completely"""
        pass

    def create(self, request, *args, **kwargs):
        """Register a new FCM token"""
        serializer = self.get_serializer(data=request.data)

        if serializer.is_valid():
            # Check if token already exists
            token_value = serializer.validated_data['token']
            existing_token = FCMToken.objects.filter(token=token_value).first()

            if existing_token:
                # Reactivate existing token
                existing_token.is_active = True
                existing_token.save()

                return Response({
                    'message': 'Token reactivated successfully',
                    'token_id': existing_token.id,
                    'status': 'reactivated'
                }, status=status.HTTP_200_OK)
            else:
                # Create new token
                token = serializer.save()
                logger.info(f"New FCM token registered: {token.id}")

                return Response({
                    'message': 'Token registered successfully',
                    'token_id': token.id,
                    'status': 'created'
                }, status=status.HTTP_201_CREATED)

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=False, methods=['post'])
    def send_sequential(self, request):
        """Send sequential alerts to all active tokens"""
        serializer = SequentialAlertRequestSerializer(data=request.data)

        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        delay = serializer.validated_data['delay']

        try:
            # Load alerts from JSON file
            alerts = self._load_alerts()
            if not alerts:
                return Response({
                    'error': 'No alerts available'
                }, status=status.HTTP_404_NOT_FOUND)

            # Get active tokens
            active_tokens = FCMToken.objects.filter(is_active=True)
            if not active_tokens.exists():
                return Response({
                    'error': 'No active tokens available'
                }, status=status.HTTP_404_NOT_FOUND)

            # Start sending alerts in background
            self._send_alerts_background(alerts, active_tokens, delay)

            response_data = {
                'status': 'started',
                'message': f'Sequential alerts started for {active_tokens.count()} tokens',
                'total_alerts': len(alerts),
                'delay_seconds': delay,
                'estimated_duration': len(alerts) * delay
            }

            response_serializer = SequentialAlertResponseSerializer(response_data)
            return Response(response_serializer.data, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error(f"Error starting sequential alerts: {e}")
            return Response({
                'error': 'Failed to start sequential alerts',
                'details': str(e)
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=False, methods=['get'])
    def stats(self, request):
        """Get push notification statistics"""
        try:
            total_tokens = FCMToken.objects.count()
            active_tokens = FCMToken.objects.filter(is_active=True).count()
            inactive_tokens = total_tokens - active_tokens

            # Get last notification time
            last_token = FCMToken.objects.order_by('-created_at').first()
            last_notification_sent = last_token.created_at if last_token else None

            stats_data = {
                'total_tokens': total_tokens,
                'active_tokens': active_tokens,
                'inactive_tokens': inactive_tokens,
                'total_notifications_sent': 0,  # to implement tracking if needed
                'last_notification_sent': last_notification_sent,
                'server_status': 'operational'
            }

            serializer = PushStatsSerializer(stats_data)
            return Response(serializer.data, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error(f"Error getting stats: {e}")
            return Response({
                'error': 'Failed to get statistics',
                'details': str(e)
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def _load_alerts(self):
        """Load alerts from JSON file"""
        try:
            from django.conf import settings
            with open(settings.ALERTS_JSON_FILE, 'r') as file:
                data = json.load(file)
                return data.get('alerts', [])
        except Exception as e:
            logger.error(f"Error loading alerts: {e}")
            return []

    def _send_alerts_background(self, alerts, tokens, delay):
        """Send alerts in background thread"""
        import threading
        import time

        def send_alerts():
            token_list = [token.token for token in tokens]

            for i, alert in enumerate(alerts):
                try:
                    title = alert.get('title', f'Alert {i + 1}')
                    message = alert.get('message', 'Alert message')

                    # Send to all tokens
                    success, response = send_push_notification_multicast(
                        tokens=token_list,
                        title=title,
                        body=message,
                        data={
                            'alert_index': str(i),
                            'sequence_position': str(i + 1),
                            'total_alerts': str(len(alerts))
                        }
                    )

                    if success:
                        logger.info(f"Alert {i + 1} sent successfully")
                    else:
                        logger.error(f"Alert {i + 1} failed: {response}")

                    # Wait before next alert
                    if i < len(alerts) - 1:
                        time.sleep(delay)

                except Exception as e:
                    logger.error(f"Error sending alert {i + 1}: {e}")

        thread = threading.Thread(target=send_alerts)
        thread.daemon = True
        thread.start()
