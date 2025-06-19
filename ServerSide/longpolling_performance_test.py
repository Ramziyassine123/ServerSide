# REAL Long Polling Performance Testing
# File: ServerSide/longpolling_performance_test.py

import json
import time
import requests
import threading
import uuid
from datetime import datetime
from typing import Dict, List, Any
from concurrent.futures import ThreadPoolExecutor


class RealLongPollingTester:
    """Real Long Polling performance testing - measures actual HTTP performance"""

    def __init__(self, base_url: str = 'http://localhost:8001/api/poll', timeout: float = 30.0):
        self.base_url = base_url
        self.alerts_url = f"{base_url}/alerts/"
        self.reset_url = f"{base_url}/reset/"
        self.status_url = f"{base_url}/status/"
        self.timeout = timeout
        self.session = requests.Session()
        self.response_times = []
        self.poll_results = []
        self.errors = []

    def measure_immediate_response_performance(self, num_requests: int = 10) -> Dict[str, Any]:
        """Measure performance when data is immediately available"""
        print(f"\nTesting immediate response performance ({num_requests} requests)...")

        # Reset to ensure data is available
        try:
            self.session.post(self.reset_url, timeout=5)
            print("  Alert sequence reset")
        except:
            print("  Warning: Could not reset alert sequence")

        response_times = []
        successful_requests = 0
        failed_requests = 0

        for i in range(num_requests):
            client_id = f"immediate_test_{i}_{uuid.uuid4()}"
            start_time = time.time()

            try:
                response = self.session.get(
                    self.alerts_url,
                    params={'client_id': client_id, 'timeout': 5},
                    timeout=10
                )

                response_time = (time.time() - start_time) * 1000  # ms

                if response.status_code == 200:
                    data = response.json()

                    if 'alert' in data and data['alert'] is not None:
                        # Immediate data available
                        response_times.append(response_time)
                        successful_requests += 1
                        immediate = data.get('immediate', False)
                        wait_time = data.get('wait_time', 0)

                        print(f"  Request {i+1}: {response_time:.2f}ms (immediate: {immediate}, wait: {wait_time:.3f}s)")
                    else:
                        # No data available - this is expected for later requests
                        print(f"  Request {i+1}: {response_time:.2f}ms (no data - expected)")
                        failed_requests += 1
                else:
                    failed_requests += 1
                    self.errors.append(f"Request {i+1}: HTTP {response.status_code}")
                    print(f"  Request {i+1}: Failed with HTTP {response.status_code}")

            except Exception as e:
                response_time = (time.time() - start_time) * 1000
                failed_requests += 1
                self.errors.append(f"Request {i+1}: {str(e)}")
                print(f"  Request {i+1}: Error after {response_time:.2f}ms - {e}")

        if response_times:
            return {
                'success': True,
                'test_type': 'immediate_response',
                'total_requests': num_requests,
                'successful_requests': successful_requests,
                'failed_requests': failed_requests,
                'avg_response_time_ms': sum(response_times) / len(response_times),
                'min_response_time_ms': min(response_times),
                'max_response_time_ms': max(response_times),
                'success_rate': (successful_requests / num_requests) * 100,
                'all_response_times': response_times
            }
        else:
            return {
                'success': False,
                'error': 'No successful immediate responses',
                'failed_requests': failed_requests
            }

    def measure_long_poll_behavior(self, timeout_seconds: int = 10) -> Dict[str, Any]:
        """Measure actual long polling behavior when no data is available"""
        print(f"\nTesting long polling behavior (timeout: {timeout_seconds}s)...")

        # Exhaust available data first
        client_id = f"longpoll_exhaust_{uuid.uuid4()}"

        print("  Exhausting available data...")
        for _ in range(20):  # Try to get all available alerts
            try:
                response = self.session.get(
                    self.alerts_url,
                    params={'client_id': client_id, 'timeout': 1},
                    timeout=3
                )

                if response.status_code == 200:
                    data = response.json()
                    if not data.get('alert') or data.get('timeout'):
                        break  # No more data available
                else:
                    break
            except:
                break

        print("  Testing long poll timeout behavior...")

        # Now test long polling with no data available
        start_time = time.time()

        try:
            response = self.session.get(
                self.alerts_url,
                params={'client_id': client_id, 'timeout': timeout_seconds},
                timeout=timeout_seconds + 5  # Give extra time for HTTP timeout
            )

            actual_wait_time = time.time() - start_time

            if response.status_code == 200:
                data = response.json()

                return {
                    'success': True,
                    'test_type': 'long_poll_timeout',
                    'requested_timeout': timeout_seconds,
                    'actual_wait_time': actual_wait_time,
                    'timeout_occurred': data.get('timeout', False),
                    'server_wait_time': data.get('wait_time', 0),
                    'timeout_accuracy': abs(actual_wait_time - timeout_seconds),
                    'response_data': data
                }
            else:
                return {
                    'success': False,
                    'error': f'HTTP {response.status_code}',
                    'actual_wait_time': actual_wait_time
                }

        except requests.exceptions.Timeout:
            actual_wait_time = time.time() - start_time
            return {
                'success': True,
                'test_type': 'long_poll_timeout',
                'requested_timeout': timeout_seconds,
                'actual_wait_time': actual_wait_time,
                'timeout_occurred': True,
                'http_timeout': True,
                'timeout_accuracy': abs(actual_wait_time - timeout_seconds)
            }

        except Exception as e:
            actual_wait_time = time.time() - start_time
            return {
                'success': False,
                'error': str(e),
                'actual_wait_time': actual_wait_time
            }

    def measure_concurrent_polling_performance(self, num_clients: int = 5, duration_seconds: int = 20) -> Dict[str, Any]:
        """Measure concurrent long polling performance"""
        print(f"\nTesting concurrent polling ({num_clients} clients, {duration_seconds}s)...")

        # Reset for fresh data
        try:
            self.session.post(self.reset_url, timeout=5)
        except:
            pass

        def client_worker(client_id: int) -> Dict[str, Any]:
            """Individual client polling worker"""
            client_session = requests.Session()
            client_name = f"concurrent_client_{client_id}"

            requests_made = 0
            successful_requests = 0
            response_times = []
            start_time = time.time()

            while (time.time() - start_time) < duration_seconds:
                request_start = time.time()

                try:
                    response = client_session.get(
                        self.alerts_url,
                        params={'client_id': client_name, 'timeout': 3},
                        timeout=5
                    )

                    response_time = (time.time() - request_start) * 1000
                    requests_made += 1

                    if response.status_code == 200:
                        data = response.json()
                        if 'alert' in data:
                            successful_requests += 1
                            response_times.append(response_time)

                            if data.get('alert'):
                                alert_title = data['alert'].get('title', 'Unknown')
                                print(f"    Client {client_id}: Got '{alert_title}' in {response_time:.2f}ms")

                    # Brief pause between requests
                    time.sleep(1.0)

                except Exception as e:
                    requests_made += 1
                    print(f"    Client {client_id}: Error - {e}")
                    break

            return {
                'client_id': client_id,
                'requests_made': requests_made,
                'successful_requests': successful_requests,
                'avg_response_time_ms': sum(response_times) / len(response_times) if response_times else 0,
                'total_response_times': response_times,
                'success_rate': (successful_requests / requests_made * 100) if requests_made > 0 else 0
            }

        # Run concurrent clients
        with ThreadPoolExecutor(max_workers=num_clients) as executor:
            futures = [executor.submit(client_worker, i) for i in range(num_clients)]
            client_results = [future.result() for future in futures]

        # Aggregate results
        total_requests = sum(r['requests_made'] for r in client_results)
        total_successful = sum(r['successful_requests'] for r in client_results)
        all_response_times = []
        for r in client_results:
            all_response_times.extend(r['total_response_times'])

        return {
            'success': True,
            'test_type': 'concurrent_polling',
            'num_clients': num_clients,
            'duration_seconds': duration_seconds,
            'total_requests': total_requests,
            'total_successful': total_successful,
            'overall_success_rate': (total_successful / total_requests * 100) if total_requests > 0 else 0,
            'avg_response_time_ms': sum(all_response_times) / len(all_response_times) if all_response_times else 0,
            'requests_per_second': total_requests / duration_seconds,
            'successful_requests_per_second': total_successful / duration_seconds,
            'client_results': client_results
        }

    def run_comprehensive_test(self) -> Dict[str, Any]:
        """Run comprehensive Long Polling performance test"""
        print("\n=== Long Polling Comprehensive Performance Test ===")

        results = {
            'test_type': 'longpolling',
            'timestamp': datetime.now().isoformat(),
            'base_url': self.base_url
        }

        # 1. Immediate Response Performance
        print("\n1. Testing immediate response performance...")
        immediate_result = self.measure_immediate_response_performance(8)
        results['immediate_response'] = immediate_result

        # 2. Long Poll Timeout Behavior
        print("\n2. Testing long poll timeout behavior...")
        timeout_result = self.measure_long_poll_behavior(8)
        results['long_poll_timeout'] = timeout_result

        # 3. Concurrent Polling Performance
        print("\n3. Testing concurrent polling...")
        concurrent_result = self.measure_concurrent_polling_performance(3, 15)
        results['concurrent_polling'] = concurrent_result

        # 4. Overall Assessment
        results['overall'] = self._assess_longpolling_performance(results)

        return results

    def _assess_longpolling_performance(self, results: Dict[str, Any]) -> Dict[str, Any]:
        """Assess Long Polling performance quality"""
        assessment = {
            'immediate_response_performance': 'unknown',
            'timeout_behavior': 'unknown',
            'concurrent_performance': 'unknown',
            'overall_rating': 'unknown',
            'recommendations': []
        }

        # Assess immediate response performance
        immediate = results.get('immediate_response', {})
        if immediate.get('success'):
            avg_time = immediate.get('avg_response_time_ms', 0)
            success_rate = immediate.get('success_rate', 0)

            if avg_time < 100 and success_rate > 90:
                assessment['immediate_response_performance'] = 'excellent'
            elif avg_time < 300 and success_rate > 80:
                assessment['immediate_response_performance'] = 'good'
            elif avg_time < 1000 and success_rate > 70:
                assessment['immediate_response_performance'] = 'acceptable'
            else:
                assessment['immediate_response_performance'] = 'poor'
                assessment['recommendations'].append('Optimize HTTP response time when data is available')

        # Assess timeout behavior
        timeout = results.get('long_poll_timeout', {})
        if timeout.get('success'):
            accuracy = timeout.get('timeout_accuracy', float('inf'))

            if accuracy < 1.0:  # Within 1 second
                assessment['timeout_behavior'] = 'excellent'
            elif accuracy < 3.0:  # Within 3 seconds
                assessment['timeout_behavior'] = 'good'
            elif accuracy < 5.0:  # Within 5 seconds
                assessment['timeout_behavior'] = 'acceptable'
            else:
                assessment['timeout_behavior'] = 'poor'
                assessment['recommendations'].append('Improve timeout accuracy in long polling implementation')

        # Assess concurrent performance
        concurrent = results.get('concurrent_polling', {})
        if concurrent.get('success'):
            success_rate = concurrent.get('overall_success_rate', 0)
            req_per_sec = concurrent.get('successful_requests_per_second', 0)

            if success_rate > 85 and req_per_sec > 5:
                assessment['concurrent_performance'] = 'excellent'
            elif success_rate > 75 and req_per_sec > 3:
                assessment['concurrent_performance'] = 'good'
            elif success_rate > 60 and req_per_sec > 1:
                assessment['concurrent_performance'] = 'acceptable'
            else:
                assessment['concurrent_performance'] = 'poor'
                assessment['recommendations'].append('Improve concurrent request handling')

        # Overall rating
        performances = [
            assessment['immediate_response_performance'],
            assessment['timeout_behavior'],
            assessment['concurrent_performance']
        ]

        valid_performances = [p for p in performances if p != 'unknown']

        if all(p in ['excellent', 'good'] for p in valid_performances):
            assessment['overall_rating'] = 'excellent'
        elif any(p == 'excellent' for p in valid_performances) or all(p in ['good', 'acceptable'] for p in valid_performances):
            assessment['overall_rating'] = 'good'
        elif any(p in ['good', 'acceptable'] for p in valid_performances):
            assessment['overall_rating'] = 'acceptable'
        else:
            assessment['overall_rating'] = 'poor'

        return assessment


# Test runner function
def test_longpolling_performance() -> Dict[str, Any]:
    """Run Long Polling performance test and return results"""
    tester = RealLongPollingTester()
    return tester.run_comprehensive_test()


if __name__ == "__main__":
    # Run test directly
    results = test_longpolling_performance()

    print(f"\n=== Long Polling Performance Test Results ===")

    if 'immediate_response' in results and results['immediate_response'].get('success'):
        immediate = results['immediate_response']
        print(f"Immediate Response: {immediate['avg_response_time_ms']:.2f}ms avg ({immediate['success_rate']:.1f}% success)")

    if 'long_poll_timeout' in results and results['long_poll_timeout'].get('success'):
        timeout = results['long_poll_timeout']
        print(f"Long Poll Timeout: {timeout['actual_wait_time']:.1f}s actual vs {timeout['requested_timeout']}s requested")

    if 'concurrent_polling' in results and results['concurrent_polling'].get('success'):
        concurrent = results['concurrent_polling']
        print(f"Concurrent Performance: {concurrent['successful_requests_per_second']:.2f} req/s ({concurrent['overall_success_rate']:.1f}% success)")

    if 'overall' in results:
        overall = results['overall']
        print(f"Overall Rating: {overall['overall_rating']}")
        if overall.get('recommendations'):
            print(f"Recommendations: {', '.join(overall['recommendations'])}")
            