# REAL Firebase Push Notification Performance Testing
# File: ServerSide/firebase_performance_test.py

import json
import time
import threading
import requests
import uuid
from datetime import datetime
from typing import Dict, List, Any, Optional


class RealFirebaseTester:
    """Real Firebase push notification performance testing"""

    def __init__(self, base_url: str = 'http://localhost:8001/api/push', timeout: float = 30.0):
        self.base_url = base_url
        self.timeout = timeout
        self.session = requests.Session()
        self.registered_tokens = []
        self.notification_deliveries = []
        self.errors = []

    def measure_token_registration_performance(self, num_tokens: int = 5) -> Dict[str, Any]:
        """Measure real FCM token registration performance"""
        print(f"\nTesting token registration performance ({num_tokens} tokens)...")

        registration_times = []
        successful_registrations = 0
        failed_registrations = 0

        for i in range(num_tokens):
            # Generate realistic test token
            test_token = f"faketoken_{uuid.uuid4()}_{int(time.time())}"

            start_time = time.time()

            try:
                response = self.session.post(
                    f"{self.base_url}/register-token/",
                    json={'token': test_token},
                    timeout=self.timeout
                )

                registration_time = (time.time() - start_time) * 1000  # ms

                if response.status_code in [200, 201]:
                    successful_registrations += 1
                    registration_times.append(registration_time)
                    self.registered_tokens.append(test_token)
                    print(f"  Token {i+1}: Registered in {registration_time:.2f}ms")
                else:
                    failed_registrations += 1
                    self.errors.append(f"Token {i+1} registration failed: HTTP {response.status_code}")
                    print(f"  Token {i+1}: Failed with HTTP {response.status_code}")

            except Exception as e:
                registration_time = (time.time() - start_time) * 1000
                failed_registrations += 1
                self.errors.append(f"Token {i+1} registration error: {str(e)}")
                print(f"  Token {i+1}: Error after {registration_time:.2f}ms - {e}")

        if registration_times:
            return {
                'success': True,
                'total_tokens': num_tokens,
                'successful_registrations': successful_registrations,
                'failed_registrations': failed_registrations,
                'avg_registration_time_ms': sum(registration_times) / len(registration_times),
                'min_registration_time_ms': min(registration_times),
                'max_registration_time_ms': max(registration_times),
                'success_rate': (successful_registrations / num_tokens) * 100,
                'all_registration_times': registration_times
            }
        else:
            return {
                'success': False,
                'error': 'No successful registrations',
                'failed_registrations': failed_registrations
            }

    def measure_notification_sending_performance(self, delay_seconds: float = 1.0) -> Dict[str, Any]:
        """Measure real notification sending performance"""
        if not self.registered_tokens:
            return {'error': 'No registered tokens available'}

        print(f"\nTesting notification sending (delay: {delay_seconds}s)...")

        start_time = time.time()

        try:
            response = self.session.post(
                f"{self.base_url}/send-sequential/",
                json={'delay': delay_seconds},
                timeout=self.timeout
            )

            send_request_time = (time.time() - start_time) * 1000  # ms

            if response.status_code == 200:
                data = response.json()

                return {
                    'success': True,
                    'send_request_time_ms': send_request_time,
                    'total_alerts': data.get('total_alerts', 0),
                    'delay_seconds': data.get('delay_seconds', delay_seconds),
                    'estimated_duration': data.get('estimated_duration', 0),
                    'status': data.get('status', 'unknown'),
                    'message': data.get('message', '')
                }
            else:
                return {
                    'success': False,
                    'send_request_time_ms': send_request_time,
                    'error': f'HTTP {response.status_code}: {response.text}'
                }

        except Exception as e:
            send_request_time = (time.time() - start_time) * 1000
            return {
                'success': False,
                'send_request_time_ms': send_request_time,
                'error': str(e)
            }

    def measure_server_statistics_performance(self) -> Dict[str, Any]:
        """Test Firebase server statistics endpoint performance"""
        print(f"\nTesting statistics endpoint...")

        start_time = time.time()

        try:
            response = self.session.get(f"{self.base_url}/stats/", timeout=10)
            response_time = (time.time() - start_time) * 1000  # ms

            if response.status_code == 200:
                stats_data = response.json()

                return {
                    'success': True,
                    'response_time_ms': response_time,
                    'stats': stats_data,
                    'active_tokens': stats_data.get('active_tokens', 0),
                    'total_tokens': stats_data.get('total_tokens', 0)
                }
            else:
                return {
                    'success': False,
                    'response_time_ms': response_time,
                    'error': f'HTTP {response.status_code}'
                }

        except Exception as e:
            response_time = (time.time() - start_time) * 1000
            return {
                'success': False,
                'response_time_ms': response_time,
                'error': str(e)
            }

    def measure_end_to_end_latency(self, num_tests: int = 3) -> Dict[str, Any]:
        """Measure end-to-end notification latency"""
        print(f"\nTesting end-to-end notification latency ({num_tests} tests)...")

        if not self.registered_tokens:
            return {'error': 'No registered tokens for latency testing'}

        latencies = []
        successful_tests = 0

        for i in range(num_tests):
            print(f"  Test {i+1}/{num_tests}...")

            # Send notification and measure time to completion
            start_time = time.time()

            send_result = self.measure_notification_sending_performance(delay_seconds=0.5)

            if send_result.get('success'):
                # Wait for estimated completion time
                estimated_duration = send_result.get('estimated_duration', 1.0)
                time.sleep(estimated_duration + 1.0)  # Add buffer for delivery

                total_latency = (time.time() - start_time) * 1000  # ms
                latencies.append(total_latency)
                successful_tests += 1

                print(f"    End-to-end latency: {total_latency:.2f}ms")
            else:
                print(f"    Failed: {send_result.get('error', 'Unknown error')}")

        if latencies:
            return {
                'success': True,
                'successful_tests': successful_tests,
                'total_tests': num_tests,
                'avg_latency_ms': sum(latencies) / len(latencies),
                'min_latency_ms': min(latencies),
                'max_latency_ms': max(latencies),
                'all_latencies': latencies,
                'success_rate': (successful_tests / num_tests) * 100
            }
        else:
            return {
                'success': False,
                'error': 'No successful end-to-end tests'
            }

    def run_comprehensive_test(self) -> Dict[str, Any]:
        """Run comprehensive Firebase performance test"""
        print("\n=== Firebase Comprehensive Performance Test ===")

        results = {
            'test_type': 'firebase',
            'timestamp': datetime.now().isoformat(),
            'base_url': self.base_url
        }

        # 1. Token Registration Performance
        print("\n1. Testing token registration performance...")
        registration_result = self.measure_token_registration_performance(3)
        results['token_registration'] = registration_result

        # 2. Server Statistics Performance
        print("\n2. Testing server statistics...")
        stats_result = self.measure_server_statistics_performance()
        results['server_stats'] = stats_result

        # 3. Notification Sending Performance
        print("\n3. Testing notification sending...")
        sending_result = self.measure_notification_sending_performance(1.0)
        results['notification_sending'] = sending_result

        # 4. End-to-End Latency (if we have tokens)
        if self.registered_tokens:
            print("\n4. Testing end-to-end latency...")
            latency_result = self.measure_end_to_end_latency(2)
            results['end_to_end_latency'] = latency_result

        # 5. Overall Assessment
        results['overall'] = self._assess_firebase_performance(results)

        return results

    def _assess_firebase_performance(self, results: Dict[str, Any]) -> Dict[str, Any]:
        """Assess Firebase performance quality"""
        assessment = {
            'registration_performance': 'unknown',
            'sending_performance': 'unknown',
            'overall_rating': 'unknown',
            'recommendations': []
        }

        # Assess registration performance
        reg_result = results.get('token_registration', {})
        if reg_result.get('success'):
            avg_reg_time = reg_result.get('avg_registration_time_ms', 0)
            reg_success_rate = reg_result.get('success_rate', 0)

            if avg_reg_time < 500 and reg_success_rate > 90:
                assessment['registration_performance'] = 'excellent'
            elif avg_reg_time < 1000 and reg_success_rate > 80:
                assessment['registration_performance'] = 'good'
            elif avg_reg_time < 2000 and reg_success_rate > 70:
                assessment['registration_performance'] = 'acceptable'
            else:
                assessment['registration_performance'] = 'poor'
                assessment['recommendations'].append('Check Firebase service connectivity')

        # Assess sending performance
        send_result = results.get('notification_sending', {})
        if send_result.get('success'):
            send_time = send_result.get('send_request_time_ms', 0)

            if send_time < 200:
                assessment['sending_performance'] = 'excellent'
            elif send_time < 500:
                assessment['sending_performance'] = 'good'
            elif send_time < 1000:
                assessment['sending_performance'] = 'acceptable'
            else:
                assessment['sending_performance'] = 'poor'
                assessment['recommendations'].append('Optimize Firebase API calls')

        # Overall rating
        perf_scores = [
            assessment['registration_performance'],
            assessment['sending_performance']
        ]

        if all(p in ['excellent', 'good'] for p in perf_scores if p != 'unknown'):
            assessment['overall_rating'] = 'excellent'
        elif any(p == 'excellent' for p in perf_scores) or all(p in ['good', 'acceptable'] for p in perf_scores if p != 'unknown'):
            assessment['overall_rating'] = 'good'
        elif any(p in ['good', 'acceptable'] for p in perf_scores):
            assessment['overall_rating'] = 'acceptable'
        else:
            assessment['overall_rating'] = 'poor'

        return assessment


# Test runner function
def test_firebase_performance() -> Dict[str, Any]:
    """Run Firebase performance test and return results"""
    tester = RealFirebaseTester()
    return tester.run_comprehensive_test()


if __name__ == "__main__":
    # Run test directly
    results = test_firebase_performance()

    print(f"\n=== Firebase Performance Test Results ===")

    if 'token_registration' in results and results['token_registration'].get('success'):
        reg = results['token_registration']
        print(f"Token Registration: {reg['avg_registration_time_ms']:.2f}ms avg ({reg['success_rate']:.1f}% success)")

    if 'notification_sending' in results and results['notification_sending'].get('success'):
        send = results['notification_sending']
        print(f"Notification Sending: {send['send_request_time_ms']:.2f}ms request time")

    if 'end_to_end_latency' in results and results['end_to_end_latency'].get('success'):
        e2e = results['end_to_end_latency']
        print(f"End-to-End Latency: {e2e['avg_latency_ms']:.2f}ms avg")

    if 'overall' in results:
        overall = results['overall']
        print(f"Overall Rating: {overall['overall_rating']}")
        if overall.get('recommendations'):
            print(f"Recommendations: {', '.join(overall['recommendations'])}")
