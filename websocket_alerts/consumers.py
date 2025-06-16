"""
WebSocket consumers for real-time alert delivery - CLEANED VERSION
"""
import json
import asyncio
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from django.conf import settings
import logging

logger = logging.getLogger(__name__)

class AlertConsumer(AsyncWebsocketConsumer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.sending_alerts = False  # Flag to prevent duplicate sending
        self.alert_task = None       # Store the task reference

    async def connect(self):
        """Handle WebSocket connection"""
        self.group_name = 'alerts'

        # Join the alerts group
        await self.channel_layer.group_add(
            self.group_name,
            self.channel_name
        )

        await self.accept()
        logger.info(f"WebSocket client connected: {self.channel_name}")

        # Send a welcome message
        await self.send(text_data=json.dumps({
            'type': 'status',
            'message': 'Connected to Alert Server'
        }))

    async def disconnect(self, close_code):
        """Handle WebSocket disconnection"""
        # Cancel any running alert task
        if self.alert_task and not self.alert_task.done():
            self.alert_task.cancel()

        # Leave the alerts group
        await self.channel_layer.group_discard(
            self.group_name,
            self.channel_name
        )
        logger.info(f"WebSocket client disconnected: {self.channel_name} (code: {close_code})")

    async def receive(self, text_data):
        """Handle messages from WebSocket client"""
        try:
            data = json.loads(text_data)
            message_type = data.get('type')

            if message_type == 'start_alerts':
                # Client requested to start receiving alerts
                if not self.sending_alerts:
                    logger.info(f"Starting alert sequence for {self.channel_name}")
                    self.sending_alerts = True
                    self.alert_task = asyncio.create_task(self.send_alerts_sequence())
                else:
                    logger.info(f"Alert sequence already running for {self.channel_name}")

            elif message_type == 'stop_alerts':
                # Stop sending alerts
                if self.alert_task and not self.alert_task.done():
                    self.alert_task.cancel()
                self.sending_alerts = False
                logger.info(f"Stopped alert sequence for {self.channel_name}")

        except json.JSONDecodeError:
            logger.error("Invalid JSON received from WebSocket client")
        except Exception as e:
            logger.error(f"Error handling WebSocket message: {e}")

    async def send_alerts_sequence(self):
        """Send all alerts from JSON file sequentially - ONCE PER CONNECTION"""
        try:
            alerts = await self.load_alerts()

            if not alerts:
                await self.send(text_data=json.dumps({
                    'type': 'error',
                    'message': 'No alerts available'
                }))
                return

            logger.info(f"Sending {len(alerts)} alerts to {self.channel_name}")

            for i, alert in enumerate(alerts):
                if not self.sending_alerts:  # Check if we should stop
                    break

                try:
                    await self.send(text_data=json.dumps({
                        'type': 'alert',
                        'title': alert.get('title', f'Alert {i+1}'),
                        'message': alert.get('message', 'Alert message'),
                        'sequence': i + 1,
                        'total': len(alerts),
                        'alert_id': f"ws_{self.channel_name}_{i}"  # Unique ID
                    }))

                    logger.info(f"Sent alert {i+1}/{len(alerts)} to {self.channel_name}")

                    # Wait 3 seconds before sending next alert
                    await asyncio.sleep(3)

                except Exception as e:
                    logger.error(f"Error sending alert {i+1}: {e}")

            # Mark as completed
            self.sending_alerts = False
            await self.send(text_data=json.dumps({
                'type': 'status',
                'message': f'All {len(alerts)} alerts sent successfully'
            }))

        except Exception as e:
            logger.error(f"Error in alerts sequence: {e}")
            self.sending_alerts = False
            await self.send(text_data=json.dumps({
                'type': 'error',
                'message': f'Error loading alerts: {str(e)}'
            }))

    @database_sync_to_async
    def load_alerts(self):
        """Load alerts from JSON file"""
        try:
            with open(settings.ALERTS_JSON_FILE, 'r') as file:
                data = json.load(file)
                return data.get('alerts', [])
        except Exception as e:
            logger.error(f"Error loading alerts: {e}")
            return []

    async def send_alert(self, event):
        """Handle alert messages sent to the group (from external sources)"""
        await self.send(text_data=json.dumps({
            'type': 'alert',
            'title': event['title'],
            'message': event['message'],
            'data': event.get('data', {}),
            'source': 'group_message'
        }))
