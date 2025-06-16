"""
Firebase Push Notification Core Tests - Comprehensive testing of Firebase push notifications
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
    FirebaseTestClient, TestMetrics, TestValidator, TestReporter,
    NetworkSimulator, create_test_token,
    measure_function_execution, wait_for_condition
)


class FirebaseCoreTests(unittest.TestCase):
    """Core Firebase Push Notification functionality tests"""

    def setUp(self):
        """Set up test environment"""
        self.push_base_url = SERVER_CONFIG.push_base_url
        self.register_url = SERVER_CONFIG.push_register_url
        self.send_url = SERVER_CONFIG.push_send_url
        self.stats_url = SERVER_CONFIG.push_stats_url
        self.timeout = TEST_CONFIG.default_timeout
        self.test_alerts = TEST_DATA_MANAGER.get_test_alerts()

    def test_firebase_endpoints_accessibility(self):
        """Test that Firebase push notification endpoints are accessible"""
        print("\n=== Testing Firebase Endpoints Accessibility ===")

        endpoints = {
            'register-token': self.register_url,
            'send-sequential': self.send_url,
            'stats': self.stats_url
        }

        endpoint_results = {}

        for endpoint_name, url in endpoints.items():
            print(f"Testing {endpoint_name} endpoint...")

            try:
                # Try GET request first
                response = requests.get(url, timeout=5)
                status_code = response.status_code

                # For some endpoints, 405 (Method Not Allowed) is expected for GET
                if status_code == 405:
                    # Try POST if GET returns 405
                    try:
                        post_response = requests.post(url, json={}, timeout=5)
                        status_code = post_response.status_code
                        print(f"✓ {endpoint_name}: Accessible via POST (status {status_code})")
                    except:
                        print(f"✓ {endpoint_name}: Accessible via GET but not POST (status {response.status_code})")
                else:
                    print(f"✓ {endpoint_name}: Accessible via GET (status {status_code})")

                endpoint_results[endpoint_name] = status_code

            except requests.exceptions.RequestException as e:
                print(f"✗ {endpoint_name}: Not accessible - {e}")
                endpoint_results[endpoint_name] = 'error'

        # Should have at least some accessible endpoints
        accessible_endpoints = sum(1 for status in endpoint_results.values()
                                   if isinstance(status, int) and status in [200, 405, 404])

        self.assertGreater(accessible_endpoints, 0, "At least one Firebase endpoint should be accessible")
        print(f"✓ {accessible_endpoints}/{len(endpoints)} endpoints accessible")

    def test_firebase_token_registration(self):
        """Test Firebase token registration functionality"""
        print("\n=== Testing Firebase Token Registration ===")

        client = FirebaseTestClient(self.push_base_url, self.timeout)

        # Test token registration with various token formats
        test_tokens = [
            create_test_token("firebase"),
            create_test_token("fcm"),
            f"test_token_{int(time.time())}_standard",
            f"long_test_token_{'x' * 50}_{int(time.time())}"
        ]

        successful_registrations = 0

        for i, token in enumerate(test_tokens):
            print(f"Registering token {i+1}: {token[:30]}...")

            result = client.register_token(token)
            if result:
                successful_registrations += 1
                print(f"✓ Token {i+1} registered successfully")
            else:
                print(f"✗ Token {i+1} registration failed")

            time.sleep(0.5)  # Brief pause between registrations

        print(f"✓ {successful_registrations}/{len(test_tokens)} tokens registered successfully")
        self.assertGreater(successful_registrations, 0, "At least one token should register successfully")

        # Verify client metrics
        self.assertGreater(client.metrics.success_count, 0, "Should record successful operations")
        self.assertEqual(len(client.registered_tokens), successful_registrations, "Should track registered tokens")

    def test_firebase_sequential_alert_sending(self):
        """Test Firebase sequential alert sending"""
        print("\n=== Testing Firebase Sequential Alert Sending ===")

        client = FirebaseTestClient(self.push_base_url, self.timeout)

        # Register a test token first
        test_token = create_test_token("sequential_test")
        registration_success = client.register_token(test_token)

        if not registration_success:
            print("⚠ Token registration failed, proceeding with send test anyway...")

        # Test sequential alert sending with different delays
        delay_tests = [
            (1.0, "Fast sequence"),
            (2.0, "Medium sequence"),
            (3.0, "Slow sequence")
        ]

        for delay, description in delay_tests:
            print(f"\nTesting {description} (delay: {delay}s)...")

            start_time = time.time()
            result = client.send_sequential_alerts(delay=delay)
            total_time = time.time() - start_time

            if result:
                total_alerts = result.get('total_alerts', 0)
                status = result.get('status', 'unknown')

                print(f"✓ {description}: {total_alerts} alerts sent in {total_time:.2f}s (status: {status})")

                # Verify reasonable timing
                expected_min_time = delay * max(1, total_alerts - 1)  # Minimum expected time
                if total_alerts > 0:
                    self.assertGreaterEqual(total_time, expected_min_time * 0.8,
                                            f"Should respect delay timing for {description}")
            else:
                print(f"✗ {description}: Failed to send alerts")

            time.sleep(2)  # Pause between different delay tests

    def test_firebase_stats_endpoint(self):
        """Test Firebase statistics endpoint"""
        print("\n=== Testing Firebase Stats Endpoint ===")

        client = FirebaseTestClient(self.push_base_url, self.timeout)

        # Get initial stats
        initial_stats = client.get_stats()

        if initial_stats:
            print("✓ Stats endpoint accessible")
            print(f"Initial stats: {json.dumps(initial_stats, indent=2)}")

            # Verify stats structure
            self.assertIsInstance(initial_stats, dict, "Stats should be a dictionary")

            # Register a token and check stats change
            test_token = create_test_token("stats_test")
            client.register_token(test_token)

            # Get updated stats
            time.sleep(1)
            updated_stats = client.get_stats()

            if updated_stats:
                print(f"Updated stats: {json.dumps(updated_stats, indent=2)}")

                # Check for common stats fields
                common_fields = ['registered_tokens', 'total_notifications_sent', 'last_activity']
                for field in common_fields:
                    if field in updated_stats:
                        print(f"  {field}: {updated_stats[field]}")
            else:
                print("⚠ Could not retrieve updated stats")
        else:
            print("✗ Stats endpoint not accessible")

    def test_firebase_error_handling(self):
        """Test Firebase error handling for invalid requests"""
        print("\n=== Testing Firebase Error Handling ===")

        client = FirebaseTestClient(self.push_base_url, self.timeout)

        # Test invalid token registration
        invalid_tokens = [
            "",  # Empty token
            None,  # Null token
            "   ",  # Whitespace only
            "x" * 1000  # Extremely long token
        ]

        for i, invalid_token in enumerate(invalid_tokens):
            print(f"Testing invalid token {i+1}: {str(invalid_token)[:30]}...")

            try:
                # This should fail gracefully
                result = client.register_token(invalid_token)
                if result:
                    print(f"⚠ Invalid token {i+1} was accepted (might be valid behavior)")
                else:
                    print(f"✓ Invalid token {i+1} properly rejected")
            except Exception as e:
                print(f"✓ Invalid token {i+1} caused expected error: {str(e)[:50]}")

        # Test invalid send requests
        print("\nTesting invalid send requests...")

        invalid_delays = [-1.0, 0, 1000]  # Negative, zero, very large

        for delay in invalid_delays:
            print(f"Testing delay value: {delay}")

            try:
                result = client.send_sequential_alerts(delay=delay)
                if result:
                    print(f"⚠ Delay {delay} was accepted")
                else:
                    print(f"✓ Delay {delay} properly rejected")
            except Exception as e:
                print(f"✓ Delay {delay} caused expected error: {str(e)[:50]}")

        print("✓ Error handling tests completed")

    def test_firebase_token_management(self):
        """Test Firebase token management and lifecycle"""
        print("\n=== Testing Firebase Token Management ===")

        client = FirebaseTestClient(self.push_base_url, self.timeout)

        # Register multiple tokens
        num_tokens = 5
        registered_tokens = []

        print(f"Registering {num_tokens} tokens...")

        for i in range(num_tokens):
            token = create_test_token(f"management_test_{i}")
            success = client.register_token(token)

            if success:
                registered_tokens.append(token)
                print(f"✓ Token {i+1} registered: {token[:30]}...")
            else:
                print(f"✗ Token {i+1} registration failed")

        print(f"✓ Successfully registered {len(registered_tokens)} tokens")

        # Verify token tracking
        self.assertEqual(len(client.registered_tokens), len(registered_tokens),
                         "Client should track all registered tokens")

        # Test sending to registered tokens
        if registered_tokens:
            print("Testing alert sending to registered tokens...")

            send_result = client.send_sequential_alerts(delay=1.0)
            if send_result:
                print(f"✓ Alerts sent to registered tokens: {send_result}")
            else:
                print("✗ Failed to send alerts to registered tokens")

        # Check final stats
        final_stats = client.get_stats()
        if final_stats:
            print(f"Final stats after token management: {json.dumps(final_stats, indent=2)}")


class FirebasePerformanceTests(unittest.TestCase):
    """Performance tests for Firebase Push Notifications"""

    def setUp(self):
        """Set up performance test environment"""
        self.push_base_url = SERVER_CONFIG.push_base_url
        self.timeout = TEST_CONFIG.default_timeout

    def test_firebase_registration_performance(self):
        """Measure Firebase token registration performance"""
        print("\n=== Firebase Registration Performance Test ===")

        client = FirebaseTestClient(self.push_base_url, self.timeout)

        num_registrations = 10
        registration_times = []

        print(f"Measuring registration performance for {num_registrations} tokens...")

        for i in range(num_registrations):
            token = create_test_token(f"perf_test_{i}")

            start_time = time.time()
            success = client.register_token(token)
            registration_time = (time.time() - start_time) * 1000  # Convert to ms

            if success:
                registration_times.append(registration_time)
                print(f"✓ Registration {i+1}: {registration_time:.2f}ms")
            else:
                print(f"✗ Registration {i+1}: Failed")

            time.sleep(0.1)  # Small delay between registrations

        if registration_times:
            avg_registration_time = sum(registration_times) / len(registration_times)
            min_registration_time = min(registration_times)
            max_registration_time = max(registration_times)

            print(f"\n✓ Registration Performance Analysis:")
            print(f"  Average: {avg_registration_time:.2f}ms")
            print(f"  Minimum: {min_registration_time:.2f}ms")
            print(f"  Maximum: {max_registration_time:.2f}ms")
            print(f"  Successful registrations: {len(registration_times)}/{num_registrations}")

            # Performance assertions
            self.assertLess(avg_registration_time, 10000, "Average registration time should be under 10 seconds")
            self.assertGreater(len(registration_times), num_registrations * 0.5, "Should succeed >50% of registrations")
        else:
            self.fail("No successful registrations to measure performance")

    def test_firebase_send_performance(self):
        """Measure Firebase alert sending performance"""
        print("\n=== Firebase Send Performance Test ===")

        client = FirebaseTestClient(self.push_base_url, self.timeout)

        # Register a test token first
        test_token = create_test_token("send_perf_test")
        registration_success = client.register_token(test_token)

        if not registration_success:
            print("⚠ Token registration failed, proceeding anyway...")

        # Test sending with different delay values
        delay_tests = [0.5, 1.0, 2.0, 3.0]
        send_performance = []

        for delay in delay_tests:
            print(f"\nTesting send performance with {delay}s delay...")

            start_time = time.time()
            result = client.send_sequential_alerts(delay=delay)
            total_send_time = (time.time() - start_time) * 1000  # Convert to ms

            if result:
                total_alerts = result.get('total_alerts', 0)
                send_performance.append({
                    'delay': delay,
                    'total_time': total_send_time,
                    'total_alerts': total_alerts,
                    'time_per_alert': total_send_time / max(1, total_alerts)
                })

                print(f"✓ Delay {delay}s: {total_alerts} alerts in {total_send_time:.2f}ms")
                print(f"  Time per alert: {total_send_time / max(1, total_alerts):.2f}ms")
            else:
                print(f"✗ Delay {delay}s: Send failed")

        if send_performance:
            print(f"\n✓ Send Performance Summary:")
            for perf in send_performance:
                print(f"  {perf['delay']}s delay: {perf['time_per_alert']:.2f}ms per alert")

            # Should complete sends in reasonable time
            avg_time_per_alert = sum(p['time_per_alert'] for p in send_performance) / len(send_performance)
            self.assertLess(avg_time_per_alert, 30000, "Average time per alert should be under 30 seconds")

    def test_firebase_concurrent_operations(self):
        """Test Firebase with concurrent operations"""
        print("\n=== Firebase Concurrent Operations Test ===")

        num_concurrent_clients = min(3, TEST_CONFIG.default_concurrent_clients // 3)

        def concurrent_client_test(client_id):
            """Individual client test function"""
            client = FirebaseTestClient(self.push_base_url, self.timeout)

            # Register a unique token
            token = create_test_token(f"concurrent_{client_id}")
            registration_success = client.register_token(token)

            # Attempt to send alerts
            send_success = False
            if registration_success:
                result = client.send_sequential_alerts(delay=1.0)
                send_success = result is not None

            client.finish()

            return {
                'client_id': client_id,
                'registration_success': registration_success,
                'send_success': send_success,
                'metrics': client.metrics
            }

        print(f"Testing {num_concurrent_clients} concurrent Firebase clients...")

        # Execute concurrent operations
        results = []
        with ThreadPoolExecutor(max_workers=num_concurrent_clients) as executor:
            futures = [executor.submit(concurrent_client_test, i) for i in range(num_concurrent_clients)]

            for future in as_completed(futures):
                try:
                    result = future.result()
                    results.append(result)
                except Exception as e:
                    print(f"Concurrent client failed: {e}")

        # Analyze concurrent operation results
        successful_registrations = sum(1 for r in results if r['registration_success'])
        successful_sends = sum(1 for r in results if r['send_success'])

        print(f"✓ Concurrent Operations Results:")
        print(f"  Successful registrations: {successful_registrations}/{num_concurrent_clients}")
        print(f"  Successful sends: {successful_sends}/{num_concurrent_clients}")

        for i, result in enumerate(results):
            reg_status = "✓" if result['registration_success'] else "✗"
            send_status = "✓" if result['send_success'] else "✗"
            print(f"  Client {i+1}: Registration {reg_status}, Send {send_status}")

        # Should handle some concurrent operations
        self.assertGreater(successful_registrations, 0, "At least one concurrent registration should succeed")


class FirebaseStressTests(unittest.TestCase):
    """Stress tests for Firebase Push Notifications"""

    def setUp(self):
        """Set up stress test environment"""
        self.push_base_url = SERVER_CONFIG.push_base_url
        self.stress_duration = min(TEST_CONFIG.stress_test_duration, 60.0)
        self.timeout = TEST_CONFIG.default_timeout

    def test_firebase_rapid_token_registration(self):
        """Test Firebase with rapid token registrations"""
        print("\n=== Firebase Rapid Token Registration Test ===")

        client = FirebaseTestClient(self.push_base_url, self.timeout)

        num_rapid_registrations = 20
        registration_interval = 0.1  # 100ms between registrations

        print(f"Rapid registration test: {num_rapid_registrations} tokens with {registration_interval}s intervals...")

        successful_registrations = 0
        failed_registrations = 0

        start_time = time.time()

        for i in range(num_rapid_registrations):
            token = create_test_token(f"rapid_{i}")

            success = client.register_token(token)
            if success:
                successful_registrations += 1
                print(f"✓ Rapid registration {i+1}: Success")
            else:
                failed_registrations += 1
                print(f"✗ Rapid registration {i+1}: Failed")

            time.sleep(registration_interval)

        total_time = time.time() - start_time
        registration_rate = successful_registrations / total_time
        success_rate = (successful_registrations / num_rapid_registrations) * 100

        print(f"✓ Rapid Registration Results:")
        print(f"  Successful: {successful_registrations}/{num_rapid_registrations}")
        print(f"  Failed: {failed_registrations}")
        print(f"  Success rate: {success_rate:.1f}%")
        print(f"  Registration rate: {registration_rate:.2f} registrations/second")

        # Should handle reasonable rate of registrations
        self.assertGreater(success_rate, 50, "Should handle >50% of rapid registrations")

    def test_firebase_bulk_operations(self):
        """Test Firebase with bulk operations"""
        print("\n=== Firebase Bulk Operations Test ===")

        client = FirebaseTestClient(self.push_base_url, self.timeout)

        # Register multiple tokens in bulk
        bulk_size = 10
        bulk_tokens = []

        print(f"Bulk registering {bulk_size} tokens...")

        successful_bulk_registrations = 0
        for i in range(bulk_size):
            token = create_test_token(f"bulk_{i}")
            success = client.register_token(token)

            if success:
                successful_bulk_registrations += 1
                bulk_tokens.append(token)

            time.sleep(0.2)  # Small delay to avoid overwhelming

        print(f"✓ Bulk registration: {successful_bulk_registrations}/{bulk_size} successful")

        # Test bulk sending
        if successful_bulk_registrations > 0:
            print("Testing bulk alert sending...")

            bulk_send_results = []
            for attempt in range(3):  # Multiple send attempts
                print(f"  Bulk send attempt {attempt + 1}...")

                start_time = time.time()
                result = client.send_sequential_alerts(delay=0.5)  # Fast sending
                send_time = time.time() - start_time

                if result:
                    total_alerts = result.get('total_alerts', 0)
                    bulk_send_results.append({
                        'attempt': attempt + 1,
                        'total_alerts': total_alerts,
                        'send_time': send_time
                    })
                    print(f"    ✓ Sent {total_alerts} alerts in {send_time:.2f}s")
                else:
                    print(f"    ✗ Send failed")

                time.sleep(2)  # Pause between attempts

            if bulk_send_results:
                avg_alerts_per_send = sum(r['total_alerts'] for r in bulk_send_results) / len(bulk_send_results)
                print(f"✓ Average alerts per bulk send: {avg_alerts_per_send:.1f}")

        self.assertGreater(successful_bulk_registrations, 0, "Should successfully register some tokens in bulk")

    def test_firebase_sustained_operations(self):
        """Test Firebase under sustained operational load"""
        print("\n=== Firebase Sustained Operations Test ===")

        test_duration = min(30.0, self.stress_duration)
        operation_interval = 2.0  # 2 seconds between operations

        client = FirebaseTestClient(self.push_base_url, self.timeout)

        print(f"Testing sustained operations for {test_duration} seconds...")

        start_time = time.time()
        end_time = start_time + test_duration

        operation_count = 0
        successful_operations = 0

        while time.time() < end_time:
            operation_start = time.time()

            # Alternate between registrations and sends
            if operation_count % 2 == 0:
                # Registration operation
                token = create_test_token(f"sustained_{operation_count}")
                success = client.register_token(token)
                operation_type = "registration"
            else:
                # Send operation
                result = client.send_sequential_alerts(delay=1.0)
                success = result is not None
                operation_type = "send"

            operation_count += 1
            if success:
                successful_operations += 1

            print(f"Operation {operation_count} ({operation_type}): {'✓' if success else '✗'}")

            # Maintain operation interval
            operation_duration = time.time() - operation_start
            if operation_duration < operation_interval:
                time.sleep(operation_interval - operation_duration)

        actual_duration = time.time() - start_time
        success_rate = (successful_operations / operation_count) * 100 if operation_count > 0 else 0
        operations_per_second = operation_count / actual_duration

        print(f"✓ Sustained Operations Results:")
        print(f"  Duration: {actual_duration:.2f}s")
        print(f"  Total operations: {operation_count}")
        print(f"  Successful operations: {successful_operations}")
        print(f"  Success rate: {success_rate:.1f}%")
        print(f"  Operations per second: {operations_per_second:.2f}")

        # Should maintain reasonable performance under sustained load
        self.assertGreater(success_rate, 40, "Should maintain >40% success rate under sustained load")
        self.assertGreater(operations_per_second, 0.1, "Should maintain reasonable operation rate")


class FirebaseNetworkTests(unittest.TestCase):
    """Network condition tests for Firebase Push Notifications"""

    def setUp(self):
        """Set up network test environment"""
        self.push_base_url = SERVER_CONFIG.push_base_url
        self.timeout = TEST_CONFIG.default_timeout

    def test_firebase_with_network_latency(self):
        """Test Firebase with simulated network latency"""
        print("\n=== Firebase with Network Latency Test ===")

        client = FirebaseTestClient(self.push_base_url, self.timeout)

        latency_conditions = [
            (0.1, 0.3, "Low latency"),
            (0.5, 1.0, "Medium latency"),
            (1.0, 2.0, "High latency")
        ]

        for min_delay, max_delay, description in latency_conditions:
            print(f"\nTesting {description} ({min_delay}-{max_delay}s)...")

            # Test registration with latency
            token = create_test_token(f"latency_test_{description.replace(' ', '_')}")

            # Add network simulation
            simulated_delay = NetworkSimulator.add_latency(min_delay, max_delay)

            start_time = time.time()
            registration_success = client.register_token(token)
            total_time = time.time() - start_time

            if registration_success:
                print(f"✓ {description} registration: Success in {total_time:.2f}s (includes {simulated_delay:.2f}s simulated delay)")
            else:
                print(f"✗ {description} registration: Failed in {total_time:.2f}s")

            # Test sending with latency
            if registration_success:
                simulated_delay = NetworkSimulator.add_latency(min_delay, max_delay)

                start_time = time.time()
                send_result = client.send_sequential_alerts(delay=1.0)
                total_time = time.time() - start_time

                if send_result:
                    print(f"✓ {description} send: Success in {total_time:.2f}s (includes {simulated_delay:.2f}s simulated delay)")
                else:
                    print(f"✗ {description} send: Failed in {total_time:.2f}s")

        print("✓ Network latency tests completed")

    def test_firebase_timeout_handling(self):
        """Test Firebase timeout handling"""
        print("\n=== Firebase Timeout Handling Test ===")

        timeout_tests = [
            (2.0, "Short timeout"),
            (5.0, "Medium timeout"),
            (10.0, "Long timeout")
        ]

        for timeout_value, description in timeout_tests:
            print(f"\nTesting {description} ({timeout_value}s)...")

            client = FirebaseTestClient(self.push_base_url, timeout_value)

            # Test registration with timeout
            token = create_test_token(f"timeout_test_{timeout_value}")

            start_time = time.time()
            registration_success = client.register_token(token)
            actual_time = time.time() - start_time

            if registration_success:
                print(f"✓ {description} registration: Success in {actual_time:.2f}s")
            else:
                print(f"✗ {description} registration: Failed/Timeout in {actual_time:.2f}s")
                # Verify timeout was reasonable
                self.assertLessEqual(actual_time, timeout_value + 5, "Should respect timeout setting")

            # Test sending with timeout
            if registration_success:
                start_time = time.time()
                send_result = client.send_sequential_alerts(delay=0.5)
                actual_time = time.time() - start_time

                if send_result:
                    print(f"✓ {description} send: Success in {actual_time:.2f}s")
                else:
                    print(f"✗ {description} send: Failed/Timeout in {actual_time:.2f}s")

        print("✓ Timeout handling tests completed")

    def test_firebase_reliability_under_stress(self):
        """Test Firebase reliability under network stress conditions"""
        print("\n=== Firebase Reliability Under Stress Test ===")

        client = FirebaseTestClient(self.push_base_url, self.timeout)

        # Simulate various stress conditions
        stress_conditions = [
            (0.0, 0.1, 10, "Minimal latency stress"),
            (0.2, 0.5, 8, "Moderate latency stress"),
            (0.5, 1.0, 5, "High latency stress")
        ]

        reliability_results = []

        for min_delay, max_delay, num_operations, description in stress_conditions:
            print(f"\nTesting {description}...")

            successful_operations = 0

            for i in range(num_operations):
                # Add stress simulation
                NetworkSimulator.add_latency(min_delay, max_delay)

                # Perform operation (alternating registration and send)
                if i % 2 == 0:
                    token = create_test_token(f"stress_{description.replace(' ', '_')}_{i}")
                    success = client.register_token(token)
                    operation_type = "registration"
                else:
                    result = client.send_sequential_alerts(delay=0.5)
                    success = result is not None
                    operation_type = "send"

                if success:
                    successful_operations += 1

                print(f"  Operation {i+1} ({operation_type}): {'✓' if success else '✗'}")

                time.sleep(0.5)  # Brief pause between operations

            success_rate = (successful_operations / num_operations) * 100
            reliability_results.append({
                'condition': description,
                'success_rate': success_rate,
                'successful_operations': successful_operations,
                'total_operations': num_operations
            })

            print(f"✓ {description}: {successful_operations}/{num_operations} ({success_rate:.1f}%)")

        # Analyze overall reliability
        overall_operations = sum(r['total_operations'] for r in reliability_results)
        overall_successful = sum(r['successful_operations'] for r in reliability_results)
        overall_reliability = (overall_successful / overall_operations) * 100 if overall_operations > 0 else 0

        print(f"\n✓ Overall Reliability Under Stress: {overall_successful}/{overall_operations} ({overall_reliability:.1f}%)")

        # Should maintain some reliability even under stress
        self.assertGreater(overall_reliability, 30, "Should maintain >30% reliability under stress conditions")


def run_firebase_tests():
    """Run all Firebase tests"""
    print("\n" + "="*60)
    print("FIREBASE PUSH NOTIFICATION CORE TESTS")
    print("="*60)

    # Create test suite
    test_suite = unittest.TestSuite()

    # Add test classes
    test_classes = [
        FirebaseCoreTests,
        FirebasePerformanceTests,
        FirebaseStressTests,
        FirebaseNetworkTests
    ]

    for test_class in test_classes:
        tests = unittest.TestLoader().loadTestsFromTestCase(test_class)
        test_suite.addTests(tests)

    # Run tests
    runner = unittest.TextTestRunner(verbosity=2, stream=open('firebase_test_output.txt', 'w'))
    result = runner.run(test_suite)

    # Print summary to console
    print(f"\nFirebase Tests Summary:")
    print(f"Tests run: {result.testsRun}")
    print(f"Failures: {len(result.failures)}")
    print(f"Errors: {len(result.errors)}")

    if result.testsRun > 0:
        success_rate = ((result.testsRun - len(result.failures) - len(result.errors)) / result.testsRun * 100)
        print(f"Success rate: {success_rate:.1f}%")

    return result


if __name__ == "__main__":
    # Run Firebase tests when executed directly
    result = run_firebase_tests()

    # Exit with appropriate code
    exit_code = len(result.failures) + len(result.errors)
    exit(min(exit_code, 1))  # Cap at 1 for shell compatibility
