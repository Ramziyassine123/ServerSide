"""
Views for HTTP Long Polling alert delivery - REAL PERFORMANCE TESTING
"""
import json
import time
import threading
import psutil
import os
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from django.conf import settings
import logging

logger = logging.getLogger(__name__)


# Performance Metrics Collection
class RealTimeMetrics:
    def __init__(self):
        self.request_times = []
        self.response_sizes = []
        self.memory_usage = []
        self.cpu_usage = []
        self.active_connections = 0
        self.total_requests = 0
        self.failed_requests = 0
        self.start_time = time.time()

    def record_request(self, response_time_ms, response_size_bytes, success=True):
        """Record real request metrics"""
        self.request_times.append(response_time_ms)
        self.response_sizes.append(response_size_bytes)
        self.total_requests += 1

        if not success:
            self.failed_requests += 1

        # Capture system metrics
        process = psutil.Process(os.getpid())
        self.memory_usage.append(process.memory_info().rss / 1024 / 1024)  # MB
        self.cpu_usage.append(process.cpu_percent())

    def get_real_metrics(self):
        """Get real-time performance metrics"""
        if not self.request_times:
            return self._empty_metrics()

        import statistics

        duration = time.time() - self.start_time

        return {
            'connection_time_ms': min(self.request_times) if self.request_times else 0,
            'message_latency_ms': statistics.mean(self.request_times),
            'latency_min_ms': min(self.request_times),
            'latency_max_ms': max(self.request_times),
            'latency_p95_ms': self._percentile(self.request_times, 95),
            'throughput_msg_per_sec': self.total_requests / duration if duration > 0 else 0,
            'success_rate_percent': (self.total_requests - self.failed_requests) / self.total_requests * 100 if self.total_requests > 0 else 0,
            'memory_usage_mb': statistics.mean(self.memory_usage) if self.memory_usage else 0,
            'cpu_usage_percent': statistics.mean(self.cpu_usage) if self.cpu_usage else 0,
            'network_bytes_sent': sum(self.response_sizes),
            'network_bytes_received': self.total_requests * 100,  # Estimate request size
            'error_rate_percent': self.failed_requests / self.total_requests * 100 if self.total_requests > 0 else 0,
            'reconnection_count': 0,  # HTTP doesn't have persistent connections
            'total_requests': self.total_requests,
            'active_connections': self.active_connections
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

    def _empty_metrics(self):
        """Return empty metrics structure"""
        return {
            'connection_time_ms': 0,
            'message_latency_ms': 0,
            'latency_min_ms': 0,
            'latency_max_ms': 0,
            'latency_p95_ms': 0,
            'throughput_msg_per_sec': 0,
            'success_rate_percent': 0,
            'memory_usage_mb': 0,
            'cpu_usage_percent': 0,
            'network_bytes_sent': 0,
            'network_bytes_received': 0,
            'error_rate_percent': 0,
            'reconnection_count': 0,
            'total_requests': 0,
            'active_connections': 0
        }


# Global metrics instance
metrics_collector = RealTimeMetrics()


# Smart Alert Management System
class AlertManager:
    def __init__(self):
        self.alerts = []
        self.client_positions = {}  # Track where each client is in the sequence
        self.last_update_time = time.time()
        self._lock = threading.Lock()

    def load_alerts(self):
        """Load alerts from JSON file"""
        try:
            with open(settings.ALERTS_JSON_FILE, 'r') as f:
                data = json.load(f)
                with self._lock:
                    self.alerts = data.get('alerts', [])
                    self.last_update_time = time.time()
                logger.info(f"Loaded {len(self.alerts)} alerts")
        except Exception as e:
            logger.error(f"Error loading alerts: {e}")
            self.alerts = []

    def get_next_alert_for_client(self, client_id):
        """Get next alert for specific client"""
        with self._lock:
            if client_id not in self.client_positions:
                self.client_positions[client_id] = 0

            if self.client_positions[client_id] < len(self.alerts):
                alert = self.alerts[self.client_positions[client_id]]
                self.client_positions[client_id] += 1
                return alert

        return None  # No more alerts for this client

    def has_new_data_for_client(self, client_id):
        """Check if client has unseen alerts"""
        with self._lock:
            position = self.client_positions.get(client_id, 0)
            return position < len(self.alerts)

    def reset_client_position(self, client_id=None):
        """Reset client position(s)"""
        with self._lock:
            if client_id:
                self.client_positions[client_id] = 0
            else:
                self.client_positions.clear()


# Global alert manager
alert_manager = AlertManager()
alert_manager.load_alerts()


@csrf_exempt
@require_http_methods(["GET", "POST"])
def long_poll_alerts(request):
    """
    REAL Long polling endpoint with REAL performance measurement
    """
    request_start_time = time.time()
    metrics_collector.active_connections += 1

    try:
        # Get parameters
        client_id = request.GET.get('client_id', f'client_{int(time.time() * 1000)}')
        timeout = min(int(request.GET.get('timeout', 30)), 60)  # Max 60 seconds

        # Check for immediate data availability
        if alert_manager.has_new_data_for_client(client_id):
            alert = alert_manager.get_next_alert_for_client(client_id)

            response_data = {
                'alert': {
                    'title': alert.get('title', 'Alert'),
                    'message': alert.get('message', 'Alert message'),
                    'sequence': alert_manager.client_positions.get(client_id, 1),
                    'total': len(alert_manager.alerts),
                    'timestamp': time.time() * 1000,
                    'server_process_time': (time.time() - request_start_time) * 1000
                },
                'has_more': alert_manager.has_new_data_for_client(client_id),
                'client_id': client_id,
                'wait_time': time.time() - request_start_time,
                'immediate': True,
                'server_timestamp': time.time() * 1000
            }

            response = JsonResponse(response_data)

            # Record real metrics
            response_time = (time.time() - request_start_time) * 1000
            response_size = len(response.content)
            metrics_collector.record_request(response_time, response_size, True)

            logger.info(f"Immediate alert for {client_id}: {alert.get('title', 'Unknown')} - {response_time:.2f}ms")
            return response

        # No immediate data - implement REAL long polling
        poll_start_time = time.time()
        poll_interval = 0.5  # Check every 500ms

        while (time.time() - poll_start_time) < timeout:
            # Real polling check
            if alert_manager.has_new_data_for_client(client_id):
                alert = alert_manager.get_next_alert_for_client(client_id)

                response_data = {
                    'alert': {
                        'title': alert.get('title', 'Alert'),
                        'message': alert.get('message', 'Alert message'),
                        'sequence': alert_manager.client_positions.get(client_id, 1),
                        'total': len(alert_manager.alerts),
                        'timestamp': time.time() * 1000,
                        'server_process_time': (time.time() - request_start_time) * 1000
                    },
                    'has_more': alert_manager.has_new_data_for_client(client_id),
                    'client_id': client_id,
                    'wait_time': time.time() - request_start_time,
                    'immediate': False,
                    'server_timestamp': time.time() * 1000,
                    'poll_cycles': int((time.time() - poll_start_time) / poll_interval)
                }

                response = JsonResponse(response_data)
                response_time = (time.time() - request_start_time) * 1000
                response_size = len(response.content)
                metrics_collector.record_request(response_time, response_size, True)

                logger.info(f"Polled alert for {client_id} after {time.time() - request_start_time:.2f}s - {response_time:.2f}ms")
                return response

            # Real sleep with performance tracking
            time.sleep(poll_interval)

        # Timeout reached - return empty response
        timeout_response_data = {
            'alert': None,
            'timeout': True,
            'client_id': client_id,
            'wait_time': timeout,
            'message': 'No new alerts available',
            'server_timestamp': time.time() * 1000,
            'poll_cycles': int(timeout / poll_interval)
        }

        response = JsonResponse(timeout_response_data)
        response_time = (time.time() - request_start_time) * 1000
        response_size = len(response.content)
        metrics_collector.record_request(response_time, response_size, True)

        logger.info(f"Long poll timeout for {client_id} after {timeout}s - {response_time:.2f}ms")
        return response

    except Exception as e:
        logger.error(f"Error in long polling for {client_id}: {e}")
        error_response = JsonResponse({'error': str(e)}, status=500)

        response_time = (time.time() - request_start_time) * 1000
        response_size = len(error_response.content)
        metrics_collector.record_request(response_time, response_size, False)

        return error_response
    finally:
        metrics_collector.active_connections -= 1


@require_http_methods(["GET"])
def get_all_alerts(request):
    """Get all available alerts at once"""
    request_start_time = time.time()

    try:
        alert_manager.load_alerts()  # Refresh alerts
        response_data = {
            'alerts': alert_manager.alerts,
            'total_count': len(alert_manager.alerts),
            'server_timestamp': time.time() * 1000
        }

        response = JsonResponse(response_data)
        response_time = (time.time() - request_start_time) * 1000
        response_size = len(response.content)
        metrics_collector.record_request(response_time, response_size, True)

        return response
    except Exception as e:
        logger.error(f"Error getting all alerts: {e}")
        error_response = JsonResponse({'error': str(e)}, status=500)

        response_time = (time.time() - request_start_time) * 1000
        response_size = len(error_response.content)
        metrics_collector.record_request(response_time, response_size, False)

        return error_response


@csrf_exempt
@require_http_methods(["POST"])
def reset_alert_index(request):
    """Reset the alert index for a client or all clients"""
    request_start_time = time.time()

    try:
        client_id = request.POST.get('client_id')

        if client_id:
            alert_manager.reset_client_position(client_id)
            message = f'Alert position reset for client {client_id}'
        else:
            alert_manager.reset_client_position()
            message = 'Alert positions reset for all clients'

        response_data = {
            'message': message,
            'timestamp': time.time() * 1000,
            'server_timestamp': time.time() * 1000
        }

        response = JsonResponse(response_data)
        response_time = (time.time() - request_start_time) * 1000
        response_size = len(response.content)
        metrics_collector.record_request(response_time, response_size, True)

        logger.info(message)
        return response
    except Exception as e:
        logger.error(f"Error resetting alert index: {e}")
        error_response = JsonResponse({'error': str(e)}, status=500)

        response_time = (time.time() - request_start_time) * 1000
        response_size = len(error_response.content)
        metrics_collector.record_request(response_time, response_size, False)

        return error_response


@require_http_methods(["GET"])
def poll_status(request):
    """Get current polling status"""
    request_start_time = time.time()

    try:
        client_id = request.GET.get('client_id', 'unknown')

        with alert_manager._lock:
            current_position = alert_manager.client_positions.get(client_id, 0)
            total_alerts = len(alert_manager.alerts)
            has_more = current_position < total_alerts

        response_data = {
            'client_id': client_id,
            'current_position': current_position,
            'total_alerts': total_alerts,
            'has_more_alerts': has_more,
            'next_alert_title': (
                alert_manager.alerts[current_position].get('title', 'N/A')
                if has_more else 'No more alerts'
            ),
            'server_timestamp': time.time() * 1000
        }

        response = JsonResponse(response_data)
        response_time = (time.time() - request_start_time) * 1000
        response_size = len(response.content)
        metrics_collector.record_request(response_time, response_size, True)

        return response
    except Exception as e:
        logger.error(f"Error getting poll status: {e}")
        error_response = JsonResponse({'error': str(e)}, status=500)

        response_time = (time.time() - request_start_time) * 1000
        response_size = len(error_response.content)
        metrics_collector.record_request(response_time, response_size, False)

        return error_response


@csrf_exempt
@require_http_methods(["POST"])
def simulate_new_alert(request):
    """Simulate adding a new alert (for testing purposes)"""
    request_start_time = time.time()

    try:
        data = json.loads(request.body)
        new_alert = {
            'title': data.get('title', 'Test Alert'),
            'message': data.get('message', 'Test message'),
            'timestamp': time.time() * 1000
        }

        with alert_manager._lock:
            alert_manager.alerts.append(new_alert)

        response_data = {
            'message': 'New alert added',
            'alert': new_alert,
            'total_alerts': len(alert_manager.alerts),
            'server_timestamp': time.time() * 1000
        }

        response = JsonResponse(response_data)
        response_time = (time.time() - request_start_time) * 1000
        response_size = len(response.content)
        metrics_collector.record_request(response_time, response_size, True)

        logger.info(f"Simulated new alert: {new_alert['title']}")
        return response
    except Exception as e:
        logger.error(f"Error simulating new alert: {e}")
        error_response = JsonResponse({'error': str(e)}, status=500)

        response_time = (time.time() - request_start_time) * 1000
        response_size = len(error_response.content)
        metrics_collector.record_request(response_time, response_size, False)

        return error_response


@require_http_methods(["GET"])
def get_performance_metrics(request):
    """Get real-time performance metrics for long polling"""
    request_start_time = time.time()

    try:
        real_metrics = metrics_collector.get_real_metrics()

        response_data = {
            'technology': 'longpolling',
            'metrics': real_metrics,
            'timestamp': time.time() * 1000,
            'uptime_seconds': time.time() - metrics_collector.start_time
        }

        response = JsonResponse(response_data)
        response_time = (time.time() - request_start_time) * 1000
        response_size = len(response.content)
        metrics_collector.record_request(response_time, response_size, True)

        return response
    except Exception as e:
        logger.error(f"Error getting performance metrics: {e}")
        error_response = JsonResponse({'error': str(e)}, status=500)

        response_time = (time.time() - request_start_time) * 1000
        response_size = len(error_response.content)
        metrics_collector.record_request(response_time, response_size, False)

        return error_response


@csrf_exempt
@require_http_methods(["POST"])
def reset_performance_metrics(request):
    """Reset performance metrics"""
    global metrics_collector
    metrics_collector = RealTimeMetrics()

    return JsonResponse({
        'message': 'Performance metrics reset',
        'timestamp': time.time() * 1000
    })
