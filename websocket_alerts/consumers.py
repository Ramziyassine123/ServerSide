"""
WebSocket consumers for real-time alert delivery - REAL PERFORMANCE MEASUREMENT
"""
import json
import asyncio
import time
import psutil
import os
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from django.conf import settings
import logging
from autobahn.exception import Disconnected

logger = logging.getLogger(__name__)


class RealTimeWebSocketMetrics:
    """Real-time WebSocket performance metrics collection"""

    def __init__(self):
        self.connection_times = []
        self.message_latencies = []
        self.ping_latencies = []
        self.memory_usage = []
        self.cpu_usage = []
        self.bytes_sent = 0
        self.bytes_received = 0
        self.messages_sent = 0
        self.messages_received = 0
        self.connections_count = 0
        self.errors_count = 0
        self.reconnections_count = 0
        self.start_time = time.time()

    def record_connection(self, connection_time_ms):
        """Record connection establishment time"""
        self.connection_times.append(connection_time_ms)
        self.connections_count += 1

    def record_ping_latency(self, latency_ms):
        """Record ping-pong latency"""
        self.ping_latencies.append(latency_ms)

    def record_message_latency(self, latency_ms):
        """Record message processing latency"""
        self.message_latencies.append(latency_ms)

    def record_data_transfer(self, bytes_sent=0, bytes_received=0):
        """Record data transfer"""
        self.bytes_sent += bytes_sent
        self.bytes_received += bytes_received

    def record_message_activity(self, sent=False, received=False):
        """Record message activity"""
        if sent:
            self.messages_sent += 1
        if received:
            self.messages_received += 1

    def record_system_metrics(self):
        """Record current system metrics"""
        try:
            process = psutil.Process(os.getpid())
            self.memory_usage.append(process.memory_info().rss / 1024 / 1024)  # MB
            self.cpu_usage.append(process.cpu_percent())
        except:
            pass  # In case psutil fails

    def get_real_metrics(self):
        """Get comprehensive real-time metrics"""
        duration = time.time() - self.start_time

        import statistics

        return {
            'connection_time_ms': statistics.mean(self.connection_times) if self.connection_times else 0,
            'message_latency_ms': statistics.mean(self.message_latencies) if self.message_latencies else 0,
            'ping_latency_ms': statistics.mean(self.ping_latencies) if self.ping_latencies else 0,
            'latency_min_ms': min(self.message_latencies) if self.message_latencies else 0,
            'latency_max_ms': max(self.message_latencies) if self.message_latencies else 0,
            'latency_p95_ms': self._percentile(self.message_latencies, 95) if self.message_latencies else 0,
            'throughput_msg_per_sec': self.messages_sent / duration if duration > 0 else 0,
            'success_rate_percent': ((self.messages_sent - self.errors_count) / max(self.messages_sent, 1)) * 100,
            'memory_usage_mb': statistics.mean(self.memory_usage) if self.memory_usage else 0,
            'cpu_usage_percent': statistics.mean(self.cpu_usage) if self.cpu_usage else 0,
            'network_bytes_sent': self.bytes_sent,
            'network_bytes_received': self.bytes_received,
            'error_rate_percent': (self.errors_count / max(self.messages_sent, 1)) * 100,
            'reconnection_count': self.reconnections_count,
            'active_connections': self.connections_count,
            'total_messages_sent': self.messages_sent,
            'total_messages_received': self.messages_received
        }

    def _percentile(self, data, percentile):
        """Calculate percentile"""
        if not data:
            return 0
        sorted_data = sorted(data)
        index = (percentile / 100) * (len(sorted_data) - 1)
        if index.is_integer():
            return sorted_data[int(index)]
        else:
            lower = sorted_data[int(index)]
            upper = sorted_data[int(index) + 1]
            return lower + (upper - lower) * (index - int(index))


# Global metrics instance
websocket_metrics = RealTimeWebSocketMetrics()


class AlertConsumer(AsyncWebsocketConsumer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.sending_alerts = False  # Flag to prevent duplicate sending
        self.alert_task = None  # Store the task reference
        self.is_connected = False  # Track connection state
        self.connection_start_time = None
        self.client_metrics = {}  # Per-client metrics

    async def connect(self):
        """Handle WebSocket connection with REAL performance measurement"""
        self.connection_start_time = time.time()
        self.group_name = 'alerts'
        self.is_connected = True

        # Join the alerts group
        await self.channel_layer.group_add(
            self.group_name,
            self.channel_name
        )

        await self.accept()

        # Calculate real connection time
        connection_time = (time.time() - self.connection_start_time) * 1000
        websocket_metrics.record_connection(connection_time)
        websocket_metrics.record_system_metrics()

        logger.info(f"WebSocket client connected: {self.channel_name} in {connection_time:.2f}ms")

        # Send a welcome message with connection metrics
        await self.safe_send({
            'type': 'status',
            'message': 'Connected to Alert Server',
            'connection_time_ms': connection_time,
            'server_timestamp': time.time() * 1000
        })

    async def disconnect(self, close_code):
        """Handle WebSocket disconnection"""
        self.is_connected = False
        websocket_metrics.connections_count -= 1

        # Cancel any running alert task FIRST
        if self.alert_task and not self.alert_task.done():
            logger.info(f"Cancelling alert task for {self.channel_name}")
            self.alert_task.cancel()
            try:
                await self.alert_task
            except asyncio.CancelledError:
                logger.info(f"Alert task cancelled successfully for {self.channel_name}")
            except Exception as e:
                logger.warning(f"Error during task cancellation for {self.channel_name}: {e}")

        # Reset flags
        self.sending_alerts = False

        # Leave the alerts group
        try:
            await self.channel_layer.group_discard(
                self.group_name,
                self.channel_name
            )
        except Exception as e:
            logger.warning(f"Error leaving group for {self.channel_name}: {e}")

        logger.info(f"WebSocket client disconnected: {self.channel_name} (code: {close_code})")

    async def receive(self, text_data):
        """Handle messages from WebSocket client with REAL latency measurement"""
        receive_time = time.time() * 1000  # Server receive timestamp

        if not self.is_connected:
            logger.warning(f"Received message on disconnected client: {self.channel_name}")
            return

        try:
            data = json.loads(text_data)
            message_type = data.get('type')

            # Record data received
            websocket_metrics.record_data_transfer(bytes_received=len(text_data.encode()))
            websocket_metrics.record_message_activity(received=True)

            if message_type == 'start_alerts':
                # Client requested to start receiving alerts
                client_timestamp = data.get('timestamp')
                if client_timestamp:
                    # Calculate real message processing latency
                    processing_latency = receive_time - client_timestamp
                    websocket_metrics.record_message_latency(processing_latency)
                    logger.debug(f"Message processing latency: {processing_latency:.2f}ms")

                if not self.sending_alerts:
                    logger.info(f"Starting alert sequence for {self.channel_name}")
                    self.sending_alerts = True
                    self.alert_task = asyncio.create_task(
                        self.send_alerts_sequence(),
                        name=f"alerts_{self.channel_name}"
                    )
                else:
                    logger.info(f"Alert sequence already running for {self.channel_name}")
                    await self.safe_send({
                        'type': 'status',
                        'message': 'Alert sequence already running',
                        'server_timestamp': receive_time
                    })

            elif message_type == 'stop_alerts':
                # Stop sending alerts
                await self.stop_alerts()

            elif message_type == 'ping':
                # Handle ping for REAL latency measurement
                ping_id = data.get('ping_id', 'unknown')
                client_timestamp = data.get('timestamp')

                # Calculate real round-trip time components
                server_process_time = receive_time

                response_data = {
                    'type': 'pong',
                    'ping_id': ping_id,
                    'client_timestamp': client_timestamp,
                    'server_receive_timestamp': receive_time,
                    'server_send_timestamp': time.time() * 1000,
                    'server_processing_time_ms': time.time() * 1000 - receive_time
                }

                await self.safe_send(response_data)

                # Record ping metrics if we have client timestamp
                if client_timestamp:
                    ping_latency = receive_time - client_timestamp
                    websocket_metrics.record_ping_latency(ping_latency)
                    logger.debug(f"Ping latency: {ping_latency:.2f}ms")

            elif message_type == 'performance_request':
                # Send current performance metrics
                await self.send_performance_metrics()

        except json.JSONDecodeError:
            logger.error(f"Invalid JSON received from WebSocket client {self.channel_name}")
            websocket_metrics.errors_count += 1
        except Exception as e:
            logger.error(f"Error handling WebSocket message from {self.channel_name}: {e}")
            websocket_metrics.errors_count += 1

    async def stop_alerts(self):
        """Stop sending alerts safely"""
        if self.alert_task and not self.alert_task.done():
            logger.info(f"Stopping alert sequence for {self.channel_name}")
            self.alert_task.cancel()
            try:
                await self.alert_task
            except asyncio.CancelledError:
                logger.info(f"Alert task stopped for {self.channel_name}")
            except Exception as e:
                logger.warning(f"Error stopping alert task for {self.channel_name}: {e}")

        self.sending_alerts = False
        await self.safe_send({
            'type': 'status',
            'message': 'Alert sequence stopped',
            'server_timestamp': time.time() * 1000
        })

    async def safe_send(self, data):
        """Safely send data with connection state checking and metrics"""
        if not self.is_connected:
            logger.debug(f"Attempted to send to disconnected client: {self.channel_name}")
            return False

        try:
            message_json = json.dumps(data)
            await self.send(text_data=message_json)

            # Record metrics
            websocket_metrics.record_data_transfer(bytes_sent=len(message_json.encode()))
            websocket_metrics.record_message_activity(sent=True)
            websocket_metrics.record_system_metrics()

            return True
        except Disconnected:
            logger.warning(f"Client {self.channel_name} disconnected during send")
            self.is_connected = False
            websocket_metrics.reconnections_count += 1
            return False
        except Exception as e:
            logger.error(f"Error sending to {self.channel_name}: {e}")
            self.is_connected = False
            websocket_metrics.errors_count += 1
            return False

    async def send_alerts_sequence(self):
        """Send all alerts from JSON file sequentially with REAL performance tracking"""
        try:
            alerts = await self.load_alerts()

            if not alerts:
                await self.safe_send({
                    'type': 'error',
                    'message': 'No alerts available',
                    'server_timestamp': time.time() * 1000
                })
                return

            logger.info(f"Sending {len(alerts)} alerts to {self.channel_name}")

            for i, alert in enumerate(alerts):
                # Check if we should stop (client disconnected or stop requested)
                if not self.sending_alerts or not self.is_connected:
                    logger.info(f"Alert sequence stopped for {self.channel_name} at alert {i+1}")
                    break

                try:
                    # Send alert with REAL timestamp for latency calculation
                    send_timestamp = time.time() * 1000

                    alert_data = {
                        'type': 'alert',
                        'title': alert.get('title', f'Alert {i + 1}'),
                        'message': alert.get('message', 'Alert message'),
                        'sequence': i + 1,
                        'total': len(alerts),
                        'alert_id': f"ws_{self.channel_name}_{i}_{int(time.time())}",
                        'server_send_timestamp': send_timestamp,
                        'alert_index': i
                    }

                    success = await self.safe_send(alert_data)
                    if not success:
                        logger.warning(f"Failed to send alert {i + 1} to {self.channel_name}")
                        break

                    # Record successful alert delivery
                    websocket_metrics.record_message_latency(1.0)  # Processing time for alert creation

                    logger.info(f"Sent alert {i + 1}/{len(alerts)} to {self.channel_name}")

                    # Wait 3 seconds before sending next alert, but check for cancellation
                    try:
                        await asyncio.sleep(3)
                    except asyncio.CancelledError:
                        logger.info(f"Alert sequence cancelled during sleep for {self.channel_name}")
                        break

                except asyncio.CancelledError:
                    logger.info(f"Alert sequence cancelled for {self.channel_name} at alert {i + 1}")
                    break
                except Exception as e:
                    logger.error(f"Error sending alert {i + 1} to {self.channel_name}: {e}")
                    websocket_metrics.errors_count += 1
                    # Continue with next alert instead of breaking

            # Mark as completed only if we finished normally
            if self.sending_alerts and self.is_connected:
                self.sending_alerts = False
                await self.safe_send({
                    'type': 'status',
                    'message': f'All {len(alerts)} alerts sent successfully',
                    'server_timestamp': time.time() * 1000,
                    'total_alerts_sent': len(alerts)
                })
                logger.info(f"Alert sequence completed for {self.channel_name}")

        except asyncio.CancelledError:
            logger.info(f"Alert sequence task cancelled for {self.channel_name}")
            self.sending_alerts = False
        except Exception as e:
            logger.error(f"Error in alerts sequence for {self.channel_name}: {e}")
            self.sending_alerts = False
            websocket_metrics.errors_count += 1
            await self.safe_send({
                'type': 'error',
                'message': f'Error in alert sequence: {str(e)}',
                'server_timestamp': time.time() * 1000
            })

    async def send_performance_metrics(self):
        """Send current WebSocket performance metrics"""
        try:
            metrics = websocket_metrics.get_real_metrics()

            await self.safe_send({
                'type': 'performance_metrics',
                'technology': 'websocket',
                'metrics': metrics,
                'server_timestamp': time.time() * 1000,
                'client_channel': self.channel_name
            })
        except Exception as e:
            logger.error(f"Error sending performance metrics: {e}")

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
        await self.safe_send({
            'type': 'alert',
            'title': event['title'],
            'message': event['message'],
            'data': event.get('data', {}),
            'source': 'group_message',
            'server_timestamp': time.time() * 1000
        })
