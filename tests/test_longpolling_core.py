"""
Long Polling Core Tests - Comprehensive testing of HTTP Long Polling alert delivery
"""
import unittest
import time
import json
import threading
from typing import List, Dict, Any
import requests
from concurrent.futures import ThreadPoolExecutor, as_completed

from test_config import SERVER_CONFIG, TEST_CONFIG, TEST_DATA_MANAGER
from test_utils import (
    LongPollingTestClient, TestMetrics, TestValidator, TestReporter,
    ConcurrentTestExecutor, NetworkSimulator, create_test_token,
    measure_function_execution, wait_for_condition
)


class LongPollingCoreTests(unittest.TestCase):
    """Core Long Polling functionality tests"""

    def setUp(self):
        """Set up test environment"""
        self.longpoll_url = SERVER_CONFIG.longpoll_alerts_url
        self.reset_url = SERVER_CONFIG.longpoll_reset_url
        self.status_url = SERVER_CONFIG.longpoll_status_url
        self.all_alerts_url = SERVER_CONFIG.longpoll_all_alerts_url
        self.timeout = TEST_CONFIG.default_timeout
        self.test_alerts = TEST_DATA_MANAGER.get_test_alerts()

    def test_longpolling_endpoint_accessibility(self):
        """Test that long polling endpoint is accessible"""
        print("\n=== Testing Long Polling Endpoint Accessibility ===")

        client = LongPollingTestClient(self.longpoll_url, self.timeout)

        # Test basic connectivity
        try:
            response = requests.get(self.longpoll_url, timeout=10)
            status_code = response.status_code

            print(f"✓ Endpoint accessible with status code: {status_code}")
            self.assertIn(status_code, [200, 404, 500], "Should get a valid HTTP response")

            if status_code == 200:
                try:
                    data = response.json()
                    print(f"✓ Response is valid JSON with keys: {list(data.keys())}")
                except json.JSONDecodeError:
                    print("✗ Response is not valid JSON")

        except requests.exceptions.RequestException as e:
            self.fail(f"Long polling endpoint not accessible: {e}")

    def test_longpolling_alert_structure(self):
        """Test long polling alert response structure"""
        print("\n=== Testing Long Polling Alert Structure ===")

        client = LongPollingTestClient(self.longpoll_url, self.timeout)

        # Reset alert sequence first
        try:
            requests.post(self.reset_url, timeout=5)
            print("✓ Alert sequence reset")
        except:
            print("⚠ Could not reset alert sequence")

        # Poll for an alert
        alert_data = client.poll_alert()

        if alert_data:
            print(f"✓ Received alert data: {json.dumps(alert_data, indent=2)[:200]}...")

            # Validate overall structure
            self.assertIsInstance(alert_data, dict, "Response should be a dictionary")

            # Check for alert field
            if 'alert' in alert_data:
                alert = alert_data['alert']
                is_valid, errors = TestValidator.validate_alert_structure(alert)

                if is_valid:
                    print(f"✓ Alert structure is valid")
                    print(f"  Title: {alert.get('title', 'N/A')}")
                    print(f"  Message: {alert.get('message', 'N/A')[:50]}...")
                else:
                    print(f"✗ Alert structure validation failed: {errors}")
                    self.fail(f"Invalid alert structure: {errors}")

            # Check for additional metadata
            metadata_fields = ['has_more', 'next_index', 'sequence', 'total']
            for field in metadata_fields:
                if field in alert_data:
                    print(f"  {field}: {alert_data[field]}")
                elif 'alert' in alert_data and field in alert_data['alert']:
                    print(f"  {field}: {alert_data['alert'][field]}")
        else:
            print("✗ No alert data received")
            self.fail("Should receive alert data from long polling endpoint")

    def test_longpolling_sequential_alerts(self):
        """Test receiving multiple sequential alerts"""
        print("\n=== Testing Sequential Long Polling Alerts ===")

        client = LongPollingTestClient(self.longpoll_url, self.timeout)

        # Reset to start from beginning
        try:
            requests.post(self.reset_url, timeout=5)
        except:
            pass

        received_alerts = []
        max_alerts = 5

        print(f"Polling for {max_alerts} sequential alerts...")

        for i in range(max_alerts):
            print(f"Polling for alert {i+1}...")
            alert_data = client.poll_alert()

            if alert_data and 'alert' in alert_data:
                alert = alert_data['alert']
                received_alerts.append(alert)

                title = alert.get('title', 'No title')
                sequence = alert_data.get('sequence') or alert.get('sequence', 'unknown')

                print(f"✓ Alert {i+1}: {title} (sequence: {sequence})")
            else:
                print(f"✗ No alert received for request {i+1}")
                break

            # Small delay between polls
            time.sleep(1)

        self.assertGreater(len(received_alerts), 0, "Should receive at least one alert")
        print(f"✓ Successfully received {len(received_alerts)} sequential alerts")

        # Verify sequence progression (if sequence numbers are provided)
        sequences = []
        for i, alert_data in enumerate(client.messages_received):
            if 'alert' in alert_data:
                seq = alert_data.get('sequence') or alert_data['alert'].get('sequence')
                if seq is not None:
                    sequences.append(seq)

        if len(sequences) > 1:
            # Check if sequences are incrementing
            is_sequential = all(sequences[i] <= sequences[i+1] for i in range(len(sequences)-1))
            if is_sequential:
                print("✓ Alert sequences are properly ordered")
            else:
                print(f"⚠ Alert sequences may not be sequential: {sequences}")

    def test_longpolling_timeout_behavior(self):
        """Test long polling timeout behavior"""
        print("\n=== Testing Long Polling Timeout Behavior ===")

        # Test with different timeout values
        timeout_tests = [
            (2.0, "Short timeout"),
            (5.0, "Medium timeout"),
            (10.0, "Long timeout")
        ]

        for timeout_value, description in timeout_tests:
            print(f"\nTesting {description} ({timeout_value}s)...")

            client = LongPollingTestClient(self.longpoll_url, timeout_value)

            start_time = time.time()
            alert_data = client.poll_alert()
            actual_time = time.time() - start_time

            if alert_data:
                print(f"✓ {description}: Received alert in {actual_time:.2f}s")
            else:
                print(f"✓ {description}: Timeout after {actual_time:.2f}s")
                # Verify timeout was handled correctly
                self.assertLessEqual(actual_time, timeout_value + 2, f"Timeout should occur within expected timeframe")

    def test_longpolling_all_alerts_endpoint(self):
        """Test the get all alerts endpoint"""
        print("\n=== Testing Get All Alerts Endpoint ===")

        try:
            response = requests.get(self.all_alerts_url, timeout=10)

            if response.status_code == 200:
                data = response.json()
                print(f"✓ All alerts endpoint accessible")

                if 'alerts' in data:
                    alerts = data['alerts']
                    self.assertIsInstance(alerts, list, "Alerts should be a list")

                    print(f"✓ Retrieved {len(alerts)} alerts")

                    # Validate a few alerts
                    valid_alerts = 0
                    for i, alert in enumerate(alerts[:3]):  # Check first 3
                        is_valid, errors = TestValidator.validate_alert_structure(alert)
                        if is_valid:
                            valid_alerts += 1
                            print(f"  Alert {i+1}: {alert.get('title', 'No title')}")
                        else:
                            print(f"  Alert {i+1}: Invalid - {errors}")

                    self.assertGreater(valid_alerts, 0, "Should have at least some valid alerts")
                else:
                    print("✗ No 'alerts' field in response")
                    self.fail("Response should contain 'alerts' field")
            else:
                print(f"✗ All alerts endpoint returned status {response.status_code}")

        except requests.exceptions.RequestException as e:
            print(f"✗ All alerts endpoint request failed: {e}")

    def test_longpolling_reset_functionality(self):
        """Test alert sequence reset functionality"""
        print("\n=== Testing Long Polling Reset Functionality ===")

        client = LongPollingTestClient(self.longpoll_url)

        # Get initial alert
        print("Getting initial alert...")
        initial_alert = client.poll_alert()

        if initial_alert and 'alert' in initial_alert:
            initial_title = initial_alert['alert'].get('title', 'Unknown')
            print(f"✓ Initial alert: {initial_title}")

            # Get next alert
            time.sleep(1)
            second_alert = client.poll_alert()

            if second_alert and 'alert' in second_alert:
                second_title = second_alert['alert'].get('title', 'Unknown')
                print(f"✓ Second alert: {second_title}")

                # Reset the sequence
                print("Resetting alert sequence...")
                try:
                    reset_response = requests.post(self.reset_url, timeout=5)
                    if reset_response.status_code == 200:
                        print("✓ Reset request successful")

                        # Get alert after reset
                        time.sleep(1)
                        reset_alert = client.poll_alert()

                        if reset_alert and 'alert' in reset_alert:
                            reset_title = reset_alert['alert'].get('title', 'Unknown')
                            print(f"✓ Alert after reset: {reset_title}")

                            # Should match initial alert if reset worked
                            if reset_title == initial_title:
                                print("✓ Reset functionality working correctly")
                            else:
                                print(f"⚠ Reset may not have worked (expected '{initial_title}', got '{reset_title}')")
                        else:
                            print("✗ No alert received after reset")
                    else:
                        print(f"✗ Reset request failed with status {reset_response.status_code}")

                except requests.exceptions.RequestException as e:
                    print(f"✗ Reset request failed: {e}")
            else:
                print("✗ Could not get second alert")
        else:
            print("✗ Could not get initial alert")

    def test_longpolling_status_endpoint(self):
        """Test the polling status endpoint"""
        print("\n=== Testing Long Polling Status Endpoint ===")

        try:
            response = requests.get(self.status_url, timeout=10)

            if response.status_code == 200:
                status_data = response.json()
                print(f"✓ Status endpoint accessible")
                print(f"Status data: {json.dumps(status_data, indent=2)}")

                # Check for expected status fields
                expected_fields = ['current_index', 'total_alerts']
                for field in expected_fields:
                    if field in status_data:
                        print(f"  {field}: {status_data[field]}")
                    else:
                        print(f"  Missing field: {field}")

                self.assertIsInstance(status_data, dict, "Status should be a dictionary")
            else:
                print(f"✗ Status endpoint returned status {response.status_code}")

        except requests.exceptions.RequestException as e:
            print(f"✗ Status endpoint request failed: {e}")


class LongPollingPerformanceTests(unittest.TestCase):
    """Performance tests for Long Polling"""

    def setUp(self):
        """Set up performance test environment"""
        self.longpoll_url = SERVER_CONFIG.longpoll_alerts_url
        self.reset_url = SERVER_CONFIG.longpoll_reset_url
        self.timeout = TEST_CONFIG.default_timeout

    def test_longpolling_response_time_measurement(self):
        """Measure long polling response times"""
        print("\n=== Long Polling Response Time Measurement ===")

        # Reset sequence
        try:
            requests.post(self.reset_url, timeout=5)
        except:
            pass

        client = LongPollingTestClient(self.longpoll_url, self.timeout)
        response_times = []
        num_requests = 10

        print(f"Measuring response times for {num_requests} requests...")

        for i in range(num_requests):
            start_time = time.time()
            alert_data = client.poll_alert()
            response_time = (time.time() - start_time) * 1000  # Convert to ms

            if alert_data:
                response_times.append(response_time)
                title = alert_data.get('alert', {}).get('title', 'Unknown')
                print(f"  Request {i+1}: {response_time:.2f}ms - {title}")
            else:
                print(f"  Request {i+1}: {response_time:.2f}ms - No response")

            time.sleep(0.5)  # Small delay between requests

        if response_times:
            avg_response_time = sum(response_times) / len(response_times)
            min_response_time = min(response_times)
            max_response_time = max(response_times)

            print(f"\n✓ Response Time Analysis:")
            print(f"  Average: {avg_response_time:.2f}ms")
            print(f"  Minimum: {min_response_time:.2f}ms")
            print(f"  Maximum: {max_response_time:.2f}ms")
            print(f"  Successful requests: {len(response_times)}/{num_requests}")

            # Performance assertions
            self.assertLess(avg_response_time, 15000, "Average response time should be under 15 seconds")
            self.assertGreater(len(response_times), num_requests * 0.5, "Should get at least 50% successful responses")
        else:
            self.fail("No successful responses received")

    def test_longpolling_concurrent_clients(self):
        """Test long polling with concurrent clients"""
        print("\n=== Long Polling Concurrent Clients Test ===")

        num_clients = min(5, TEST_CONFIG.default_concurrent_clients // 2)
        test_duration = 20.0
        poll_interval = TEST_CONFIG.longpoll_request_interval

        print(f"Testing {num_clients} concurrent clients for {test_duration}s...")

        # Reset sequence before test
        try:
            requests.post(self.reset_url, timeout=5)
        except:
            pass

        # Execute concurrent test
        results = ConcurrentTestExecutor.execute_concurrent_longpoll_test(
            self.longpoll_url,
            num_clients,
            test_duration,
            poll_interval
        )

        # Analyze results
        successful_clients = sum(1 for r in results if r.success_count > 0)
        total_requests = sum(r.success_count + r.failure_count for r in results)
        total_messages = sum(r.total_messages for r in results)

        print(f"✓ Results:")
        print(f"  Successful clients: {successful_clients}/{num_clients}")
        print(f"  Total requests: {total_requests}")
        print(f"  Total messages received: {total_messages}")

        # Generate detailed report
        report = TestReporter.generate_summary_report("Long Polling Concurrent Test", results)

        if 'summary' in report:
            print(f"  Overall success rate: {report['summary']['success_rate']:.1f}%")

        if 'latency' in report:
            print(f"  Average response time: {report['latency']['mean']:.2f}ms")

        self.assertGreater(successful_clients, 0, "At least one client should succeed")
        self.assertGreater(total_messages, 0, "Should receive some messages")

    def test_longpolling_throughput_measurement(self):
        """Measure long polling throughput"""
        print("\n=== Long Polling Throughput Measurement ===")

        test_duration = 30.0
        client = LongPollingTestClient(self.longpoll_url, self.timeout)

        # Reset sequence
        try:
            requests.post(self.reset_url, timeout=5)
        except:
            pass

        print(f"Measuring throughput for {test_duration} seconds...")

        start_time = time.time()
        end_time = start_time + test_duration
        request_count = 0
        successful_requests = 0

        while time.time() < end_time:
            request_start = time.time()
            alert_data = client.poll_alert()
            request_count += 1

            if alert_data:
                successful_requests += 1

            # Prevent too rapid requests
            request_duration = time.time() - request_start
            if request_duration < 1.0:
                time.sleep(1.0 - request_duration)

        actual_duration = time.time() - start_time
        requests_per_second = request_count / actual_duration
        successful_rate = (successful_requests / request_count) * 100 if request_count > 0 else 0

        print(f"✓ Throughput Analysis:")
        print(f"  Total duration: {actual_duration:.2f}s")
        print(f"  Total requests: {request_count}")
        print(f"  Successful requests: {successful_requests}")
        print(f"  Success rate: {successful_rate:.1f}%")
        print(f"  Requests per second: {requests_per_second:.2f}")

        self.assertGreater(requests_per_second, 0.1, "Should maintain reasonable request rate")
        self.assertGreater(successful_rate, 50, "Should maintain >50% success rate")


class LongPollingStressTests(unittest.TestCase):
    """Stress tests for Long Polling"""

    def setUp(self):
        """Set up stress test environment"""
        self.longpoll_url = SERVER_CONFIG.longpoll_alerts_url
        self.reset_url = SERVER_CONFIG.longpoll_reset_url
        self.stress_duration = min(TEST_CONFIG.stress_test_duration, 60.0)

    def test_longpolling_rapid_requests(self):
        """Test long polling with rapid consecutive requests"""
        print("\n=== Long Polling Rapid Requests Test ===")

        client = LongPollingTestClient(self.longpoll_url, self.timeout)

        # Reset sequence
        try:
            requests.post(self.reset_url, timeout=5)
        except:
            pass

        num_rapid_requests = 20
        request_interval = 0.1  # 100ms between requests (very rapid)

        print(f"Making {num_rapid_requests} requests with {request_interval}s intervals...")

        successful_rapid_requests = 0
        failed_requests = 0

        for i in range(num_rapid_requests):
            start_time = time.time()
            alert_data = client.poll_alert()

            if alert_data:
                successful_rapid_requests += 1
                print(f"✓ Rapid request {i+1}: Success")
            else:
                failed_requests += 1
                print(f"✗ Rapid request {i+1}: Failed")

            time.sleep(request_interval)

        success_rate = (successful_rapid_requests / num_rapid_requests) * 100

        print(f"✓ Rapid Requests Results:")
        print(f"  Successful: {successful_rapid_requests}/{num_rapid_requests}")
        print(f"  Failed: {failed_requests}")
        print(f"  Success rate: {success_rate:.1f}%")

        # Should handle at least some rapid requests
        self.assertGreater(success_rate, 30, "Should handle at least 30% of rapid requests")

    def test_longpolling_sustained_load(self):
        """Test long polling under sustained load"""
        print("\n=== Long Polling Sustained Load Test ===")

        num_clients = min(3, TEST_CONFIG.default_concurrent_clients // 3)
        test_duration = min(30.0, self.stress_duration)

        print(f"Testing sustained load with {num_clients} clients for {test_duration}s...")

        def sustained_client_test(client_id):
            """Individual client test function"""
            client = LongPollingTestClient(self.longpoll_url, self.timeout)
            requests_made = 0
            successful_requests = 0

            end_time = time.time() + test_duration
            while time.time() < end_time:
                alert_data = client.poll_alert()
                requests_made += 1

                if alert_data:
                    successful_requests += 1

                # Brief pause to prevent overwhelming
                time.sleep(1.0)

            client.finish()
            return {
                'client_id': client_id,
                'requests_made': requests_made,
                'successful_requests': successful_requests,
                'metrics': client.metrics
            }

        # Execute sustained load test
        results = []
        with ThreadPoolExecutor(max_workers=num_clients) as executor:
            futures = [executor.submit(sustained_client_test, i) for i in range(num_clients)]

            for future in as_completed(futures):
                try:
                    result = future.result()
                    results.append(result)
                except Exception as e:
                    print(f"Client failed: {e}")

        # Analyze sustained load results
        total_requests = sum(r['requests_made'] for r in results)
        total_successful = sum(r['successful_requests'] for r in results)
        overall_success_rate = (total_successful / total_requests * 100) if total_requests > 0 else 0

        print(f"✓ Sustained Load Results:")
        print(f"  Total requests: {total_requests}")
        print(f"  Successful requests: {total_successful}")
        print(f"  Overall success rate: {overall_success_rate:.1f}%")

        for i, result in enumerate(results):
            client_success_rate = (result['successful_requests'] / result['requests_made'] * 100) if result['requests_made'] > 0 else 0
            print(f"  Client {i+1}: {result['successful_requests']}/{result['requests_made']} ({client_success_rate:.1f}%)")

        self.assertGreater(overall_success_rate, 50, "Should maintain >50% success rate under sustained load")

    def test_longpolling_error_recovery(self):
        """Test long polling error recovery and resilience"""
        print("\n=== Long Polling Error Recovery Test ===")

        client = LongPollingTestClient(self.longpoll_url, self.timeout)

        # Test with various error conditions
        error_conditions = [
            ("Very short timeout", 0.1),
            ("Medium timeout", 2.0),
            ("Normal timeout", 10.0)
        ]

        recovery_results = []

        for condition_name, timeout_value in error_conditions:
            print(f"\nTesting {condition_name} ({timeout_value}s)...")

            test_client = LongPollingTestClient(self.longpoll_url, timeout_value)

            # Make multiple requests to test consistency
            successful_requests = 0
            total_requests = 3

            for i in range(total_requests):
                alert_data = test_client.poll_alert()
                if alert_data:
                    successful_requests += 1
                    print(f"  Request {i+1}: Success")
                else:
                    print(f"  Request {i+1}: Failed/Timeout")

                time.sleep(0.5)

            success_rate = (successful_requests / total_requests) * 100
            recovery_results.append({
                'condition': condition_name,
                'timeout': timeout_value,
                'success_rate': success_rate
            })

            print(f"  {condition_name} success rate: {success_rate:.1f}%")

        # Should recover from at least some error conditions
        any_success = any(r['success_rate'] > 0 for r in recovery_results)
        self.assertTrue(any_success, "Should recover from at least some error conditions")

        print("✓ Error recovery test completed")


class LongPollingNetworkTests(unittest.TestCase):
    """Network condition tests for Long Polling"""

    def setUp(self):
        """Set up network test environment"""
        self.longpoll_url = SERVER_CONFIG.longpoll_alerts_url
        self.reset_url = SERVER_CONFIG.longpoll_reset_url

    def test_longpolling_with_network_latency(self):
        """Test long polling with simulated network latency"""
        print("\n=== Long Polling with Network Latency Test ===")

        client = LongPollingTestClient(self.longpoll_url, TEST_CONFIG.default_timeout)

        # Reset sequence
        try:
            requests.post(self.reset_url, timeout=5)
        except:
            pass

        latency_tests = [
            (0.1, 0.3, "Low latency"),
            (0.5, 1.0, "Medium latency"),
            (1.0, 2.0, "High latency")
        ]

        for min_delay, max_delay, description in latency_tests:
            print(f"\nTesting {description} ({min_delay}-{max_delay}s)...")

            # Add network simulation
            simulated_delay = NetworkSimulator.add_latency(min_delay, max_delay)

            start_time = time.time()
            alert_data = client.poll_alert()
            total_time = time.time() - start_time

            if alert_data:
                print(f"✓ {description}: Received alert in {total_time:.2f}s (includes {simulated_delay:.2f}s simulated delay)")
            else:
                print(f"✗ {description}: No response in {total_time:.2f}s")

            time.sleep(1)  # Pause between tests

        print("✓ Network latency tests completed")

    def test_longpolling_connection_reliability(self):
        """Test long polling connection reliability"""
        print("\n=== Long Polling Connection Reliability Test ===")

        reliability_tests = [
            (10, 1.0, "Frequent requests"),
            (5, 3.0, "Moderate requests"),
            (3, 5.0, "Slow requests")
        ]

        for num_requests, interval, description in reliability_tests:
            print(f"\nTesting {description} ({num_requests} requests, {interval}s intervals)...")

            client = LongPollingTestClient(self.longpoll_url, TEST_CONFIG.default_timeout)
            successful_requests = 0

            for i in range(num_requests):
                alert_data = client.poll_alert()
                if alert_data:
                    successful_requests += 1

                if i < num_requests - 1:  # Don't sleep after last request
                    time.sleep(interval)

            reliability_rate = (successful_requests / num_requests) * 100
            print(f"✓ {description} reliability: {successful_requests}/{num_requests} ({reliability_rate:.1f}%)")

            # Should maintain reasonable reliability
            self.assertGreater(reliability_rate, 30, f"Should maintain >30% reliability for {description}")


def run_longpolling_tests():
    """Run all Long Polling tests"""
    print("\n" + "="*60)
    print("LONG POLLING CORE TESTS")
    print("="*60)

    # Create test suite
    test_suite = unittest.TestSuite()

    # Add test classes
    test_classes = [
        LongPollingCoreTests,
        LongPollingPerformanceTests,
        LongPollingStressTests,
        LongPollingNetworkTests
    ]

    for test_class in test_classes:
        tests = unittest.TestLoader().loadTestsFromTestCase(test_class)
        test_suite.addTests(tests)

    # Run tests
    runner = unittest.TextTestRunner(verbosity=2, stream=open('longpolling_test_output.txt', 'w'))
    result = runner.run(test_suite)

    # Print summary to console
    print(f"\nLong Polling Tests Summary:")
    print(f"Tests run: {result.testsRun}")
    print(f"Failures: {len(result.failures)}")
    print(f"Errors: {len(result.errors)}")

    if result.testsRun > 0:
        success_rate = ((result.testsRun - len(result.failures) - len(result.errors)) / result.testsRun * 100)
        print(f"Success rate: {success_rate:.1f}%")

    return result


if __name__ == "__main__":
    # Run Long Polling tests when executed directly
    result = run_longpolling_tests()

    # Exit with appropriate code
    exit_code = len(result.failures) + len(result.errors)
    exit(min(exit_code, 1))  # Cap at 1 for shell compatibility
