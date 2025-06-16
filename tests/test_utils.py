"""
Test Utilities - Shared utilities and helper functions for alert system testing
"""
import time
import json
import statistics
import uuid
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional, Callable, Tuple
from dataclasses import dataclass, field
from concurrent.futures import ThreadPoolExecutor, as_completed

import self as self
import websocket
import requests

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class TestMetrics:
    """Container for test execution metrics"""
    start_time: float = field(default_factory=time.time)
    end_time: Optional[float] = None
    latencies: List[float] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    success_count: int = 0
    failure_count: int = 0
    timeout_count: int = 0
    total_messages: int = 0
    bytes_sent: int = 0
    bytes_received: int = 0
    connection_times: List[float] = field(default_factory=list)

    def add_latency(self, latency: float):
        """Add a latency measurement"""
        self.latencies.append(latency)

    def add_error(self, error: str):
        """Add an error message"""
        self.errors.append(error)
        self.failure_count += 1

    def add_success(self):
        """Record a successful operation"""
        self.success_count += 1

    def add_timeout(self):
        """Record a timeout"""
        self.timeout_count += 1
        self.failure_count += 1

    def finish(self):
        """Mark the test as finished"""
        self.end_time = time.time()

    def get_duration(self) -> float:
        """Get total test duration"""
        end = self.end_time if self.end_time else time.time()
        return end - self.start_time

    def get_statistics(self) -> Dict[str, Any]:
        """Get statistical analysis of the metrics"""
        duration = self.get_duration()
        total_operations = self.success_count + self.failure_count

        stats = {
            'duration_seconds': duration,
            'total_operations': total_operations,
            'success_count': self.success_count,
            'failure_count': self.failure_count,
            'timeout_count': self.timeout_count,
            'success_rate': (self.success_count / total_operations * 100) if total_operations > 0 else 0,
            'error_rate': (self.failure_count / total_operations * 100) if total_operations > 0 else 0,
            'operations_per_second': total_operations / duration if duration > 0 else 0,
            'total_messages': self.total_messages,
            'bytes_sent': self.bytes_sent,
            'bytes_received': self.bytes_received
        }

        # Latency statistics
        if self.latencies:
            stats.update({
                'latency_min': min(self.latencies),
                'latency_max': max(self.latencies),
                'latency_mean': statistics.mean(self.latencies),
                'latency_median': statistics.median(self.latencies),
                'latency_std_dev': statistics.stdev(self.latencies) if len(self.latencies) > 1 else 0,
                'latency_percentile_50': statistics.quantiles(self.latencies, n=2)[0] if len(
                    self.latencies) >= 2 else 0,
                'latency_percentile_75': statistics.quantiles(self.latencies, n=4)[2] if len(
                    self.latencies) >= 4 else 0,
                'latency_percentile_90': statistics.quantiles(self.latencies, n=10)[8] if len(
                    self.latencies) >= 10 else 0,
                'latency_percentile_95': statistics.quantiles(self.latencies, n=20)[18] if len(
                    self.latencies) >= 20 else 0,
                'latency_percentile_99': statistics.quantiles(self.latencies, n=100)[98] if len(
                    self.latencies) >= 100 else 0
            })

        # Connection time statistics
        if self.connection_times:
            stats.update({
                'connection_time_mean': statistics.mean(self.connection_times),
                'connection_time_min': min(self.connection_times),
                'connection_time_max': max(self.connection_times)
            })

        return stats


class WebSocketTestClient:
    """Test client for WebSocket connections"""

    def __init__(self, url: str, timeout: float = 30.0):
        self.url = url
        self.timeout = timeout
        self.ws = None
        self.connected = False
        self.metrics = TestMetrics()
        self.messages_received = []

    def connect(self) -> bool:
        """Establish WebSocket connection"""
        try:
            start_time = time.time()
            self.ws = websocket.create_connection(self.url, timeout=self.timeout)
            connection_time = (time.time() - start_time) * 1000  # Convert to ms

            self.connected = True
            self.metrics.connection_times.append(connection_time)
            self.metrics.add_success()

            logger.debug(f"WebSocket connected in {connection_time:.2f}ms")
            return True

        except Exception as e:
            self.metrics.add_error(f"Connection failed: {str(e)}")
            logger.error(f"WebSocket connection failed: {e}")
            return False

    def send_message(self, message: Dict[str, Any]) -> bool:
        """Send a message via WebSocket"""
        if not self.connected or not self.ws:
            self.metrics.add_error("Not connected")
            return False

        try:
            message_json = json.dumps(message)
            start_time = time.time()

            self.ws.send(message_json)

            latency = (time.time() - start_time) * 1000  # Convert to ms
            self.metrics.add_latency(latency)
            self.metrics.bytes_sent += len(message_json.encode('utf-8'))
            self.metrics.add_success()

            return True

        except Exception as e:
            self.metrics.add_error(f"Send failed: {str(e)}")
            return False

    def receive_message(self, timeout: float = None) -> Optional[Dict[str, Any]]:
        """Receive a message from WebSocket"""
        if not self.connected or not self.ws:
            return None

        try:
            if timeout:
                self.ws.settimeout(timeout)

            start_time = time.time()
            message = self.ws.recv()
            latency = (time.time() - start_time) * 1000  # Convert to ms

            data = json.loads(message)
            self.messages_received.append(data)
            self.metrics.add_latency(latency)
            self.metrics.bytes_received += len(message.encode('utf-8'))
            self.metrics.total_messages += 1

            return data

        except websocket.WebSocketTimeoutException:
            self.metrics.add_timeout()
            return None
        except Exception as e:
            self.metrics.add_error(f"Receive failed: {str(e)}")
            return None

    def start_alert_sequence(self) -> bool:
        """Send start alerts command"""
        return self.send_message({
            'type': 'start_alerts',
            'test_id': str(uuid.uuid4()),
            'timestamp': time.time()
        })

    def stop_alert_sequence(self) -> bool:
        """Send stop alerts command"""
        return self.send_message({'type': 'stop_alerts'})

    def disconnect(self):
        """Close WebSocket connection"""
        if self.ws:
            try:
                self.ws.close()
            except:
                pass
        self.connected = False
        self.metrics.finish()


class LongPollingTestClient:
    """Test client for HTTP Long Polling"""

    def __init__(self, url: str, timeout: float = 30.0):
        self.url = url
        self.timeout = timeout
        self.session = requests.Session()
        self.metrics = TestMetrics()
        self.messages_received = []

    def poll_alert(self) -> Optional[Dict[str, Any]]:
        """Poll for an alert"""
        try:
            start_time = time.time()
            response = self.session.get(self.url, timeout=self.timeout)
            latency = (time.time() - start_time) * 1000  # Convert to ms

            if response.status_code == 200:
                data = response.json()
                self.messages_received.append(data)
                self.metrics.add_latency(latency)
                self.metrics.add_success()
                self.metrics.total_messages += 1
                self.metrics.bytes_received += len(response.content)

                return data
            else:
                self.metrics.add_error(f"HTTP {response.status_code}: {response.text}")
                return None

        except requests.exceptions.Timeout:
            self.metrics.add_timeout()
            return None
        except Exception as e:
            self.metrics.add_error(f"Poll failed: {str(e)}")
            return None

    def reset_alerts(self) -> bool:
        """Reset alert sequence on server"""
        try:
            reset_url = self.url.replace('/alerts/', '/reset/')
            response = self.session.post(reset_url, timeout=10)
            return response.status_code == 200
        except:
            return False

    def get_all_alerts(self) -> Optional[List[Dict[str, Any]]]:
        """Get all available alerts"""
        try:
            all_alerts_url = self.url.replace('/alerts/', '/all-alerts/')
            response = self.session.get(all_alerts_url, timeout=10)
            if response.status_code == 200:
                return response.json().get('alerts', [])
            return None
        except:
            return None

    def finish(self):
        """Finish the polling session"""
        self.metrics.finish()


class FirebaseTestClient:
    """Test client for Firebase Push Notifications"""

    def __init__(self, base_url: str, timeout: float = 30.0):
        self.base_url = base_url
        self.timeout = timeout
        self.session = requests.Session()
        self.metrics = TestMetrics()
        self.registered_tokens = []

        from test_config import TEST_CONFIG

        if hasattr(TEST_CONFIG, 'use_real_firebase_tokens') and TEST_CONFIG.use_real_firebase_tokens:
            if hasattr(TEST_CONFIG, 'real_firebase_tokens'):
                self.real_tokens = [token for token in TEST_CONFIG.real_firebase_tokens if
                                    token and token != "PASTE_YOUR_REAL_TOKEN_HERE"]
            else:
                self.real_tokens = []
        else:
            self.real_tokens = []

    def register_token(self, token: str = None) -> bool:
        """Register a FCM token"""
        if not token:
            if self.real_tokens:
                # Use a real token (cycle through them)
                token = self.real_tokens[len(self.registered_tokens) % len(self.real_tokens)]
                print(f"Using real Firebase token: {token[:20]}...")
            else:
                # Fallback to test token
                token = f"test_token_{uuid.uuid4()}"
                print(f"Using test token: {token}")

        try:
            start_time = time.time()
            response = self.session.post(
                f"{self.base_url}/register-token/",
                json={'token': token},
                timeout=self.timeout
            )
            latency = (time.time() - start_time) * 1000

            if response.status_code == 200:
                self.registered_tokens.append(token)
                self.metrics.add_latency(latency)
                self.metrics.add_success()
                return True
            else:
                self.metrics.add_error(f"Token registration failed: {response.status_code}")
                return False

        except Exception as e:
            self.metrics.add_error(f"Token registration error: {str(e)}")
            return False

    def send_sequential_alerts(self, delay: float = 1.0) -> Optional[Dict[str, Any]]:
        """Trigger sequential alert sending"""
        try:
            start_time = time.time()
            response = self.session.post(
                f"{self.base_url}/send-sequential/",
                json={'delay': delay},
                timeout=self.timeout
            )
            latency = (time.time() - start_time) * 1000

            if response.status_code == 200:
                data = response.json()
                self.metrics.add_latency(latency)
                self.metrics.add_success()
                self.metrics.total_messages += data.get('total_alerts', 0)
                return data
            else:
                self.metrics.add_error(f"Send sequential failed: {response.status_code}")
                return None

        except Exception as e:
            self.metrics.add_error(f"Send sequential error: {str(e)}")
            return None

    def get_stats(self) -> Optional[Dict[str, Any]]:
        """Get push notification statistics"""
        try:
            response = self.session.get(f"{self.base_url}/stats/", timeout=10)
            if response.status_code == 200:
                return response.json()
            return None
        except:
            return None

    def finish(self):
        """Finish the Firebase session"""
        self.metrics.finish()


class ConcurrentTestExecutor:
    """Utility for executing concurrent tests"""

    @staticmethod
    def execute_concurrent_websocket_test(
            url: str,
            num_clients: int,
            test_duration: float,
            message_interval: float = 3.0
    ) -> List[TestMetrics]:
        """Execute concurrent WebSocket test"""

        def client_test_function(client_id: int) -> TestMetrics:
            client = WebSocketTestClient(url)

            if not client.connect():
                return client.metrics

            # Start alert sequence
            client.start_alert_sequence()

            # Receive messages for specified duration
            end_time = time.time() + test_duration
            while time.time() < end_time:
                message = client.receive_message(timeout=message_interval + 1)
                if message is None:
                    break
                time.sleep(0.1)  # Small delay between receives

            # Stop alert sequence
            client.stop_alert_sequence()
            client.disconnect()

            return client.metrics

        # Execute concurrent clients
        results = []
        with ThreadPoolExecutor(max_workers=num_clients) as executor:
            futures = [executor.submit(client_test_function, i) for i in range(num_clients)]

            for future in as_completed(futures):
                try:
                    result = future.result()
                    results.append(result)
                except Exception as e:
                    logger.error(f"Concurrent client failed: {e}")

        return results

    @staticmethod
    def execute_concurrent_longpoll_test(
            url: str,
            num_clients: int,
            test_duration: float,
            poll_interval: float = 2.0
    ) -> List[TestMetrics]:
        """Execute concurrent Long Polling test"""

        def client_test_function(client_id: int) -> TestMetrics:
            client = LongPollingTestClient(url)

            end_time = time.time() + test_duration
            while time.time() < end_time:
                alert = client.poll_alert()
                if alert is None:
                    break
                time.sleep(poll_interval)

            client.finish()
            return client.metrics

        # Execute concurrent clients
        results = []
        with ThreadPoolExecutor(max_workers=num_clients) as executor:
            futures = [executor.submit(client_test_function, i) for i in range(num_clients)]

            for future in as_completed(futures):
                try:
                    result = future.result()
                    results.append(result)
                except Exception as e:
                    logger.error(f"Concurrent client failed: {e}")

        return results


class NetworkSimulator:
    """Simulate network conditions for testing"""

    @staticmethod
    def add_latency(min_delay: float, max_delay: float):
        """Add random network latency"""
        import random
        delay = random.uniform(min_delay, max_delay)
        time.sleep(delay)
        return delay

    @staticmethod
    def simulate_connection_drop(probability: float = 0.1) -> bool:
        """Simulate random connection drops"""
        import random
        return random.random() < probability


class TestValidator:
    """Validate test results and data"""

    @staticmethod
    def validate_alert_structure(alert: Dict[str, Any]) -> Tuple[bool, List[str]]:
        """Validate alert data structure"""
        errors = []

        if not isinstance(alert, dict):
            errors.append("Alert is not a dictionary")
            return False, errors

        required_fields = ['title', 'message']
        for field in required_fields:
            if field not in alert:
                errors.append(f"Missing required field: {field}")
            elif not isinstance(alert[field], str):
                errors.append(f"Field {field} is not a string")
            elif len(alert[field].strip()) == 0:
                errors.append(f"Field {field} is empty")

        return len(errors) == 0, errors

    @staticmethod
    def validate_metrics(metrics: TestMetrics) -> Tuple[bool, List[str]]:
        """Validate test metrics"""
        errors = []

        if metrics.get_duration() <= 0:
            errors.append("Test duration is invalid")

        if metrics.success_count + metrics.failure_count == 0:
            errors.append("No operations recorded")

        if metrics.latencies and min(metrics.latencies) < 0:
            errors.append("Negative latency values detected")

        return len(errors) == 0, errors


class TestReporter:
    """Generate test reports and summaries"""

    @staticmethod
    def generate_summary_report(
            test_name: str,
            metrics_list: List[TestMetrics]
    ) -> Dict[str, Any]:
        """Generate a summary report from multiple test metrics"""

        if not metrics_list:
            return {'error': 'No metrics provided'}

        # Aggregate statistics
        total_success = sum(m.success_count for m in metrics_list)
        total_failure = sum(m.failure_count for m in metrics_list)
        total_timeouts = sum(m.timeout_count for m in metrics_list)
        total_messages = sum(m.total_messages for m in metrics_list)
        total_bytes_sent = sum(m.bytes_sent for m in metrics_list)
        total_bytes_received = sum(m.bytes_received for m in metrics_list)

        # Aggregate latencies
        all_latencies = []
        for m in metrics_list:
            all_latencies.extend(m.latencies)

        # Aggregate connection times
        all_connection_times = []
        for m in metrics_list:
            all_connection_times.extend(m.connection_times)

        # Calculate aggregated durations
        durations = [m.get_duration() for m in metrics_list]
        avg_duration = statistics.mean(durations) if durations else 0
        max_duration = max(durations) if durations else 0
        min_duration = min(durations) if durations else 0

        report = {
            'test_name': test_name,
            'timestamp': datetime.now().isoformat(),
            'client_count': len(metrics_list),
            'summary': {
                'total_operations': total_success + total_failure,
                'total_success': total_success,
                'total_failure': total_failure,
                'total_timeouts': total_timeouts,
                'success_rate': (total_success / (total_success + total_failure) * 100) if (
                                                                                                       total_success + total_failure) > 0 else 0,
                'total_messages': total_messages,
                'total_bytes_sent': total_bytes_sent,
                'total_bytes_received': total_bytes_received,
                'avg_duration': avg_duration,
                'min_duration': min_duration,
                'max_duration': max_duration
            }
        }

        # Latency statistics
        if all_latencies:
            report['latency'] = {
                'count': len(all_latencies),
                'min': min(all_latencies),
                'max': max(all_latencies),
                'mean': statistics.mean(all_latencies),
                'median': statistics.median(all_latencies),
                'std_dev': statistics.stdev(all_latencies) if len(all_latencies) > 1 else 0
            }

            # Percentiles
            if len(all_latencies) >= 2:
                report['latency']['percentile_50'] = statistics.quantiles(all_latencies, n=2)[0]
            if len(all_latencies) >= 4:
                report['latency']['percentile_75'] = statistics.quantiles(all_latencies, n=4)[2]
            if len(all_latencies) >= 10:
                report['latency']['percentile_90'] = statistics.quantiles(all_latencies, n=10)[8]
            if len(all_latencies) >= 20:
                report['latency']['percentile_95'] = statistics.quantiles(all_latencies, n=20)[18]
            if len(all_latencies) >= 100:
                report['latency']['percentile_99'] = statistics.quantiles(all_latencies, n=100)[98]

        # Connection time statistics
        if all_connection_times:
            report['connection_times'] = {
                'count': len(all_connection_times),
                'min': min(all_connection_times),
                'max': max(all_connection_times),
                'mean': statistics.mean(all_connection_times),
                'median': statistics.median(all_connection_times)
            }

        # Throughput calculations
        if avg_duration > 0:
            report['throughput'] = {
                'messages_per_second': total_messages / avg_duration,
                'operations_per_second': (total_success + total_failure) / avg_duration,
                'bytes_per_second_sent': total_bytes_sent / avg_duration,
                'bytes_per_second_received': total_bytes_received / avg_duration
            }

        return report

    @staticmethod
    def generate_comparison_report(
            websocket_metrics: Optional[List[TestMetrics]] = None,
            longpoll_metrics: Optional[List[TestMetrics]] = None,
            firebase_metrics: Optional[List[TestMetrics]] = None
    ) -> Dict[str, Any]:
        """Generate a comparison report between technologies"""

        comparison = {
            'timestamp': datetime.now().isoformat(),
            'technologies': {}
        }

        if websocket_metrics:
            comparison['technologies']['websocket'] = TestReporter.generate_summary_report(
                'WebSocket', websocket_metrics
            )

        if longpoll_metrics:
            comparison['technologies']['longpoll'] = TestReporter.generate_summary_report(
                'Long Polling', longpoll_metrics
            )

        if firebase_metrics:
            comparison['technologies']['firebase'] = TestReporter.generate_summary_report(
                'Firebase Push', firebase_metrics
            )

        # Generate recommendations based on comparison
        recommendations = TestReporter._generate_technology_recommendations(comparison)
        comparison['recommendations'] = recommendations

        return comparison

    @staticmethod
    def _generate_technology_recommendations(comparison: Dict[str, Any]) -> Dict[str, str]:
        """Generate technology recommendations based on performance data"""
        recommendations = {}
        technologies = comparison.get('technologies', {})

        if not technologies:
            return recommendations

        # Find best latency
        latency_scores = {}
        for tech_name, tech_data in technologies.items():
            if 'latency' in tech_data and 'mean' in tech_data['latency']:
                latency_scores[tech_name] = tech_data['latency']['mean']

        if latency_scores:
            best_latency_tech = min(latency_scores, key=latency_scores.get)
            recommendations[
                'lowest_latency'] = f"{best_latency_tech.title()} - Average latency: {latency_scores[best_latency_tech]:.2f}ms"

        # Find best reliability
        reliability_scores = {}
        for tech_name, tech_data in technologies.items():
            if 'summary' in tech_data and 'success_rate' in tech_data['summary']:
                reliability_scores[tech_name] = tech_data['summary']['success_rate']

        if reliability_scores:
            best_reliability_tech = max(reliability_scores, key=reliability_scores.get)
            recommendations[
                'highest_reliability'] = f"{best_reliability_tech.title()} - Success rate: {reliability_scores[best_reliability_tech]:.1f}%"

        # Find best throughput
        throughput_scores = {}
        for tech_name, tech_data in technologies.items():
            if 'throughput' in tech_data and 'messages_per_second' in tech_data['throughput']:
                throughput_scores[tech_name] = tech_data['throughput']['messages_per_second']

        if throughput_scores:
            best_throughput_tech = max(throughput_scores, key=throughput_scores.get)
            recommendations[
                'highest_throughput'] = f"{best_throughput_tech.title()} - {throughput_scores[best_throughput_tech]:.2f} messages/sec"

        return recommendations

    @staticmethod
    def export_to_json(data: Dict[str, Any], filename: str):
        """Export test data to JSON file"""
        try:
            with open(filename, 'w') as f:
                json.dump(data, f, indent=2, default=str)
            logger.info(f"Test results exported to {filename}")
        except Exception as e:
            logger.error(f"Failed to export to JSON: {e}")

    @staticmethod
    def export_to_csv(metrics_list: List[TestMetrics], filename: str):
        """Export test metrics to CSV file"""
        import csv

        try:
            with open(filename, 'w', newline='') as f:
                writer = csv.writer(f)

                # Write header
                header = [
                    'client_id', 'duration', 'success_count', 'failure_count', 'timeout_count',
                    'total_messages', 'bytes_sent', 'bytes_received', 'avg_latency',
                    'min_latency', 'max_latency', 'median_latency'
                ]
                writer.writerow(header)

                # Write data
                for i, metrics in enumerate(metrics_list):
                    stats = metrics.get_statistics()
                    row = [
                        i + 1,
                        stats['duration_seconds'],
                        stats['success_count'],
                        stats['failure_count'],
                        stats['timeout_count'],
                        stats['total_messages'],
                        stats['bytes_sent'],
                        stats['bytes_received'],
                        stats.get('latency_mean', 0),
                        stats.get('latency_min', 0),
                        stats.get('latency_max', 0),
                        stats.get('latency_median', 0)
                    ]
                    writer.writerow(row)

            logger.info(f"Test results exported to {filename}")
        except Exception as e:
            logger.error(f"Failed to export to CSV: {e}")


class TestSuiteRunner:
    """Coordinate and run test suites"""

    def __init__(self, config_file: str = None):
        self.start_time = None
        self.end_time = None
        self.results = {}

    def run_test_suite(
            self,
            test_functions: List[Callable],
            suite_name: str = "Test Suite"
    ) -> Dict[str, Any]:
        """Run a collection of test functions"""

        self.start_time = datetime.now()
        logger.info(f"Starting {suite_name} at {self.start_time}")

        suite_results = {
            'suite_name': suite_name,
            'start_time': self.start_time.isoformat(),
            'tests': {},
            'summary': {}
        }

        for test_func in test_functions:
            test_name = test_func.__name__
            logger.info(f"Running test: {test_name}")

            try:
                test_start = time.time()
                result = test_func()
                test_duration = time.time() - test_start

                suite_results['tests'][test_name] = {
                    'status': 'passed',
                    'duration': test_duration,
                    'result': result
                }

                logger.info(f"Test {test_name} passed in {test_duration:.2f}s")

            except Exception as e:
                test_duration = time.time() - test_start if 'test_start' in locals() else 0

                suite_results['tests'][test_name] = {
                    'status': 'failed',
                    'duration': test_duration,
                    'error': str(e)
                }

                logger.error(f"Test {test_name} failed: {e}")

        self.end_time = datetime.now()
        total_duration = (self.end_time - self.start_time).total_seconds()

        # Generate summary
        total_tests = len(suite_results['tests'])
        passed_tests = sum(1 for t in suite_results['tests'].values() if t['status'] == 'passed')
        failed_tests = total_tests - passed_tests

        suite_results['end_time'] = self.end_time.isoformat()
        suite_results['summary'] = {
            'total_duration': total_duration,
            'total_tests': total_tests,
            'passed_tests': passed_tests,
            'failed_tests': failed_tests,
            'success_rate': (passed_tests / total_tests * 100) if total_tests > 0 else 0
        }

        self.results[suite_name] = suite_results
        return suite_results


# Utility functions for quick operations
def create_test_token(prefix: str = "test") -> str:
    """Create a unique test token"""
    return f"{prefix}_{uuid.uuid4()}"


def measure_function_execution(func: Callable, *args, **kwargs) -> Tuple[Any, float]:
    """Measure execution time of a function"""
    start_time = time.time()
    try:
        result = func(*args, **kwargs)
        execution_time = (time.time() - start_time) * 1000  # Convert to ms
        return result, execution_time
    except Exception as e:
        execution_time = (time.time() - start_time) * 1000
        raise e


def wait_for_condition(
        condition_func: Callable[[], bool],
        timeout: float = 30.0,
        check_interval: float = 0.1
) -> bool:
    """Wait for a condition to become true"""
    end_time = time.time() + timeout
    while time.time() < end_time:
        if condition_func():
            return True
        time.sleep(check_interval)
    return False


def retry_operation(
        operation: Callable,
        max_retries: int = 3,
        delay: float = 1.0,
        exceptions: Tuple = (Exception,)
) -> Any:
    """Retry an operation with exponential backoff"""
    for attempt in range(max_retries):
        try:
            return operation()
        except exceptions as e:
            if attempt == max_retries - 1:
                raise e
            time.sleep(delay * (2 ** attempt))
    return None


if __name__ == "__main__":
    # Quick test of utilities
    print("Alert System Test Utilities")
    print("=" * 40)

    # Test metrics
    metrics = TestMetrics()
    metrics.add_latency(100.0)
    metrics.add_latency(150.0)
    metrics.add_latency(120.0)
    metrics.add_success()
    metrics.add_success()
    metrics.add_error("Test error")
    metrics.finish()

    stats = metrics.get_statistics()
    print(f"Sample metrics:")
    print(f"  Duration: {stats['duration_seconds']:.2f}s")
    print(f"  Success rate: {stats['success_rate']:.1f}%")
    print(f"  Average latency: {stats['latency_mean']:.2f}ms")

    print("\nUtilities loaded successfully.")
