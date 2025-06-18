"""
Test Configuration - Centralized settings for all alert system tests
"""
import os
from dataclasses import dataclass, field
from typing import Dict, List, Any
import json


@dataclass
class ServerConfig:
    """Server endpoint configuration"""
    # WebSocket endpoints
    websocket_url: str = 'ws://localhost:8001/ws/alerts/'

    # Long Polling endpoints
    longpoll_base_url: str = 'http://localhost:8001/api/poll'
    longpoll_alerts_url: str = 'http://localhost:8001/api/poll/alerts/'
    longpoll_reset_url: str = 'http://localhost:8001/api/poll/reset/'
    longpoll_status_url: str = 'http://localhost:8001/api/poll/status/'
    longpoll_all_alerts_url: str = 'http://localhost:8001/api/poll/all-alerts/'

    # Firebase Push endpoints
    push_base_url: str = 'http://localhost:8001/api/push'
    push_register_url: str = 'http://localhost:8001/api/push/register-token/'
    push_send_url: str = 'http://localhost:8001/api/push/send-sequential/'
    push_stats_url: str = 'http://localhost:8001/api/push/stats/'

    # General API
    api_status_url: str = 'http://localhost:8001/api/status/'


@dataclass
class ClientConfig:
    """Configuration for client-side testing"""
    base_url: str = 'http://localhost:8000'

    # Updated to match your ACTUAL URLs:
    connection_type_url: str = 'http://localhost:8000/connection-type/'
    alerts_longpolling_url: str = 'http://localhost:8000/alerts/poll/'
    alerts_websocket_url: str = 'http://localhost:8000/alerts/websocket/'
    alerts_push_url: str = 'http://localhost:8000/alerts/push/'
    performance_test_url: str = 'http://localhost:8000/test/'

    # These don't exist in your app (tests will handle gracefully):
    login_url: str = 'http://localhost:8000/login/'
    alerts_url: str = 'http://localhost:8000/connection-type/'
    create_alert_url: str = 'http://localhost:8000/alerts/websocket/'
    logout_url: str = 'http://localhost:8000/logout/'


@dataclass
class TestConfig:
    """Main test configuration parameters"""

    use_real_firebase_tokens: bool = False
    real_firebase_tokens: List[str] = field(default_factory=lambda: [
        "dAIi5KTwhEh3WAJEur1WoF:APA91bFi8m"  # real token
        "-KdDoFBtq0adeLkMp2rcAIvppd6NghIQ1bg7MGvbzgC1LV3dbvVbMNdJHaRTytjTrODR1YLz2l1D9cCmFVTBqMC0Lt06FedKecqV3U63MO8QU", ])
    # Replace with token from Step 2
    # Add more tokens if you get them from different browsers/devices

    # Test execution parameters
    default_timeout: float = 30.0  # seconds
    quick_timeout: float = 10.0  # seconds
    stress_timeout: float = 120.0  # seconds (2 minutes)

    # Client simulation parameters
    max_concurrent_clients: int = 100
    default_concurrent_clients: int = 10
    stress_concurrent_clients: int = 50

    # Performance test parameters
    latency_test_iterations: int = 20
    throughput_test_duration: float = 30.0
    stress_test_duration: float = 60.0
    endurance_test_duration: float = 120.0

    # Message timing parameters
    websocket_message_interval: float = 3.0  # seconds between alerts
    longpoll_request_interval: float = 2.0  # seconds between polls
    firebase_send_interval: float = 1.0  # seconds between notifications

    # Network simulation parameters
    network_delay_min: float = 0.1  # minimum simulated network delay
    network_delay_max: float = 2.0  # maximum simulated network delay
    connection_retry_attempts: int = 3
    connection_retry_delay: float = 1.0

    # Test data parameters
    test_alert_count: int = 10
    large_alert_count: int = 50
    stress_alert_count: int = 100

    # Metrics collection parameters
    metrics_collection_interval: float = 1.0  # seconds
    percentiles: List[float] = None

    def __post_init__(self):
        if self.percentiles is None:
            self.percentiles = [50.0, 75.0, 90.0, 95.0, 99.0]


@dataclass
class TestEnvironment:
    """Test environment detection and validation"""

    @staticmethod
    def detect_environment() -> Dict[str, Any]:
        """Detect the current test environment"""
        return {
            'os': os.name,
            'python_version': os.sys.version,
            'working_directory': os.getcwd(),
            'environment_variables': {
                'DJANGO_SETTINGS_MODULE': os.getenv('DJANGO_SETTINGS_MODULE'),
                'PATH': os.getenv('PATH')[:100] + '...' if os.getenv('PATH') else None
            }
        }

    @staticmethod
    def validate_server_config(server_config: ServerConfig) -> Dict[str, bool]:
        """Validate server configuration (basic URL format checks)"""
        import re

        url_pattern = re.compile(
            r'^https?://'  # http:// or https://
            r'(?:(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+[A-Z]{2,6}\.?|'  # domain...
            r'localhost|'  # localhost...
            r'\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})'  # ...or ip
            r'(?::\d+)?'  # optional port
            r'(?:/?|[/?]\S+)$', re.IGNORECASE)

        ws_pattern = re.compile(r'^wss?://.*', re.IGNORECASE)

        validation_results = {}

        # Check WebSocket URL
        validation_results['websocket_url'] = bool(ws_pattern.match(server_config.websocket_url))

        # Check HTTP URLs
        http_urls = [
            'longpoll_alerts_url', 'longpoll_reset_url', 'longpoll_status_url',
            'push_register_url', 'push_send_url', 'push_stats_url', 'api_status_url'
        ]

        for url_name in http_urls:
            url_value = getattr(server_config, url_name)
            validation_results[url_name] = bool(url_pattern.match(url_value))

        return validation_results


class TestDataManager:
    """Manages test data and scenarios"""

    def __init__(self, config: TestConfig):
        self.config = config

    def get_test_alerts(self, count: int = None) -> List[Dict[str, str]]:
        """Get test alert data"""
        if count is None:
            count = self.config.test_alert_count

        base_alerts = [
            {"title": "Emergency Alert", "message": "This is an emergency alert requiring immediate attention."},
            {"title": "Weather Warning", "message": "Severe weather conditions expected in your area."},
            {"title": "System Maintenance", "message": "Scheduled system maintenance will begin in 30 minutes."},
            {"title": "Security Notice", "message": "Please update your password for enhanced security."},
            {"title": "Traffic Update", "message": "Heavy traffic reported on main routes. Consider alternate paths."},
            {"title": "Fire Alert", "message": "This is a fire alert, please evacuate the building."},
            {"title": "Network Outage", "message": "Network connectivity issues detected in your area."},
            {"title": "Software Update", "message": "A critical software update is available for download."},
            {"title": "Meeting Reminder", "message": "Your scheduled meeting starts in 15 minutes."},
            {"title": "System Status", "message": "All systems are operating normally."}
        ]

        # Extend alerts if we need more than the base set
        alerts = []
        for i in range(count):
            base_alert = base_alerts[i % len(base_alerts)]
            alert = base_alert.copy()
            if count > len(base_alerts):
                alert['title'] = f"{alert['title']} #{i + 1}"
                alert['message'] = f"{alert['message']} (Alert sequence {i + 1})"
            alerts.append(alert)

        return alerts

    def get_stress_test_alerts(self) -> List[Dict[str, str]]:
        """Get alerts specifically designed for stress testing"""
        return self.get_test_alerts(self.config.stress_alert_count)

    def get_large_message_alerts(self) -> List[Dict[str, str]]:
        """Get alerts with large message content for payload testing"""
        large_message = "This is a very long alert message designed to test the system's ability to handle larger payloads. " * 10

        return [
            {"title": "Large Message Test 1", "message": large_message},
            {"title": "Large Message Test 2", "message": large_message + " Additional content."},
            {"title": "Unicode Test 🚨", "message": f"Unicode content: 🔥⚠️📢 {large_message}"},
        ]

    def get_malformed_test_data(self) -> List[Dict[str, Any]]:
        """Get test data designed to test error handling"""
        return [
            {"title": "", "message": "Empty title test"},
            {"title": "Empty message test", "message": ""},
            {"title": None, "message": "Null title test"},
            {"title": "Null message test", "message": None},
            {"message": "Missing title test"},
            {"title": "Missing message test"},
            {},  # Empty object
            {"title": 123, "message": "Numeric title"},
            {"title": "Numeric message", "message": 456},
            {"title": "Special chars", "message": "Message with special chars: <>&\"'"},
        ]


class TestResultsConfig:
    """Configuration for test results and reporting"""

    @staticmethod
    def get_metrics_config() -> Dict[str, Any]:
        """Get configuration for metrics collection"""
        return {
            'latency_metrics': [
                'min', 'max', 'mean', 'median', 'std_dev',
                'percentile_50', 'percentile_75', 'percentile_90',
                'percentile_95', 'percentile_99'
            ],
            'throughput_metrics': [
                'messages_per_second', 'total_messages', 'duration',
                'peak_throughput', 'average_throughput'
            ],
            'reliability_metrics': [
                'success_rate', 'error_rate', 'timeout_rate',
                'connection_success_rate', 'reconnection_success_rate'
            ],
            'resource_metrics': [
                'memory_usage', 'cpu_usage', 'network_bytes_sent',
                'network_bytes_received', 'connection_count'
            ]
        }

    @staticmethod
    def get_report_config() -> Dict[str, Any]:
        """Get configuration for test reporting"""
        return {
            'output_formats': ['json', 'csv', 'html'],
            'include_raw_data': True,
            'include_charts': False,  # Set to True if you want to add plotting
            'precision': 4,  # Decimal places for metrics
            'timestamp_format': '%Y-%m-%d %H:%M:%S.%f'
        }


# Global configuration instances
SERVER_CONFIG = ServerConfig()
CLIENT_CONFIG = ClientConfig()
TEST_CONFIG = TestConfig()
TEST_DATA_MANAGER = TestDataManager(TEST_CONFIG)
TEST_ENVIRONMENT = TestEnvironment()


# Export configuration validation
def validate_configuration() -> Dict[str, Any]:
    """Validate the entire test configuration"""
    validation_results = {
        'server_config': TEST_ENVIRONMENT.validate_server_config(SERVER_CONFIG),
        'environment': TEST_ENVIRONMENT.detect_environment(),
        'test_data_samples': {
            'basic_alerts_count': len(TEST_DATA_MANAGER.get_test_alerts()),
            'stress_alerts_count': len(TEST_DATA_MANAGER.get_stress_test_alerts()),
            'malformed_data_count': len(TEST_DATA_MANAGER.get_malformed_test_data())
        }
    }

    return validation_results


if __name__ == "__main__":
    # Quick configuration validation when run directly
    print("Alert System Test Configuration")
    print("=" * 50)

    validation = validate_configuration()

    print(f"Server URLs validation:")
    for url_name, is_valid in validation['server_config'].items():
        status = "✓" if is_valid else "✗"
        print(f"  {status} {url_name}")

    print(f"\nTest Data:")
    for data_type, count in validation['test_data_samples'].items():
        print(f"  • {data_type}: {count} items")

    print(f"\nTest Parameters:")
    print(f"  • Default timeout: {TEST_CONFIG.default_timeout}s")
    print(f"  • Max concurrent clients: {TEST_CONFIG.max_concurrent_clients}")
    print(f"  • Stress test duration: {TEST_CONFIG.stress_test_duration}s")

    print("\nConfiguration validation complete.")
