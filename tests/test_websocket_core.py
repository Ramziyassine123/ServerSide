"""
WebSocket Core Tests - Comprehensive testing of WebSocket alert delivery
"""
import unittest
import time
import json
import threading
from typing import List, Dict, Any
import websocket

from test_config import SERVER_CONFIG, TEST_CONFIG, TEST_DATA_MANAGER
from test_utils import (
    WebSocketTestClient, TestMetrics, TestValidator, TestReporter,
    ConcurrentTestExecutor, NetworkSimulator, create_test_token,
    measure_function_execution, wait_for_condition
)


class WebSocketCoreTests(unittest.TestCase):
    """Core WebSocket functionality tests"""

    def setUp(self):
        """Set up test environment"""
        self.websocket_url = SERVER_CONFIG.websocket_url
        self.timeout = TEST_CONFIG.default_timeout
        self.test_alerts = TEST_DATA_MANAGER.get_test_alerts()

    def test_websocket_connection_establishment(self):
        """Test WebSocket connection establishment and basic connectivity"""
        print("\n=== Testing WebSocket Connection ===")

        client = WebSocketTestClient(self.websocket_url, self.timeout)

        # Measure connection time
        result, connection_time = measure_function_execution(client.connect)

        self.assertTrue(result, "WebSocket connection should succeed")
        self.assertTrue(client.connected, "Client should be in connected state")
        self.assertLess(connection_time, 5000, "Connection should be established within 5 seconds")

        print(f"✓ Connection established in {connection_time:.2f}ms")

        # Test connection properties
        self.assertIsNotNone(client.ws, "WebSocket object should exist")
        self.assertEqual(client.metrics.success_count, 1, "Should record one successful operation")

        client.disconnect()
        self.assertFalse(client.connected, "Client should be disconnected")

        print(f"✓ Connection and disconnection successful")

    def test_websocket_message_sending(self):
        """Test sending messages to WebSocket server"""
        print("\n=== Testing WebSocket Message Sending ===")

        client = WebSocketTestClient(self.websocket_url)
        self.assertTrue(client.connect(), "Should connect successfully")

        # Test different message types
        test_messages = [
            {'type': 'ping', 'data': 'test'},
            {'type': 'start_alerts', 'test_id': create_test_token()},
            {'type': 'custom', 'message': 'custom test message'},
            {'type': 'stop_alerts'}
        ]

        successful_sends = 0
        for i, message in enumerate(test_messages):
            result = client.send_message(message)
            if result:
                successful_sends += 1
                print(f"✓ Message {i+1} sent successfully: {message['type']}")
            else:
                print(f"✗ Message {i+1} failed: {message['type']}")

        self.assertGreater(successful_sends, 0, "At least one message should be sent successfully")
        self.assertEqual(client.metrics.success_count, successful_sends + 1, "Should record correct number of successes")  # +1 for connection

        client.disconnect()
        print(f"✓ Sent {successful_sends}/{len(test_messages)} messages successfully")

    def test_websocket_alert_reception(self):
        """Test receiving alerts from WebSocket server"""
        print("\n=== Testing WebSocket Alert Reception ===")

        client = WebSocketTestClient(self.websocket_url)
        self.assertTrue(client.connect(), "Should connect successfully")

        # Start alert sequence
        start_success = client.start_alert_sequence()
        self.assertTrue(start_success, "Should start alert sequence successfully")

        # Receive alerts for a limited time
        received_alerts = []
        timeout_per_message = TEST_CONFIG.websocket_message_interval + 2  # Extra buffer
        max_alerts = 5  # Limit to avoid long test times

        print(f"Listening for alerts (max {max_alerts}, timeout {timeout_per_message}s per alert)...")

        for i in range(max_alerts):
            alert = client.receive_message(timeout=timeout_per_message)
            if alert is None:
                print(f"  No more alerts received after {i} alerts")
                break

            # Validate alert structure
            is_valid, errors = TestValidator.validate_alert_structure(alert)
            if is_valid:
                received_alerts.append(alert)
                print(f"✓ Alert {i+1}: {alert.get('title', 'No title')}")
            else:
                print(f"✗ Invalid alert {i+1}: {errors}")

        # Stop alert sequence
        client.stop_alert_sequence()
        client.disconnect()

        self.assertGreater(len(received_alerts), 0, "Should receive at least one valid alert")
        print(f"✓ Received {len(received_alerts)} valid alerts")

        # Validate metrics
        self.assertGreater(client.metrics.total_messages, 0, "Should record received messages")
        self.assertGreater(len(client.metrics.latencies), 0, "Should record latency measurements")

    def test_websocket_connection_persistence(self):
        """Test WebSocket connection persistence over time"""
        print("\n=== Testing WebSocket Connection Persistence ===")

        client = WebSocketTestClient(self.websocket_url)
        self.assertTrue(client.connect(), "Should connect successfully")

        # Keep connection alive and periodically send ping messages
        persistence_duration = min(30.0, TEST_CONFIG.default_timeout)  # 30 seconds max
        ping_interval = 5.0  # Send ping every 5 seconds

        start_time = time.time()
        last_ping = start_time
        ping_count = 0

        print(f"Testing connection persistence for {persistence_duration} seconds...")

        while (time.time() - start_time) < persistence_duration:
            current_time = time.time()

            # Send periodic ping
            if (current_time - last_ping) >= ping_interval:
                ping_message = {
                    'type': 'ping',
                    'timestamp': current_time,
                    'sequence': ping_count
                }

                result = client.send_message(ping_message)
                if result:
                    ping_count += 1
                    print(f"✓ Ping {ping_count} sent successfully")
                else:
                    print(f"✗ Ping {ping_count} failed")
                    break

                last_ping = current_time

            time.sleep(0.5)  # Small delay to prevent busy waiting

        self.assertTrue(client.connected, "Connection should still be active")
        self.assertGreater(ping_count, 0, "Should have sent at least one ping")

        client.disconnect()
        print(f"✓ Connection persisted for {time.time() - start_time:.1f}s with {ping_count} pings")

    def test_websocket_error_handling(self):
        """Test WebSocket error handling and recovery"""
        print("\n=== Testing WebSocket Error Handling ===")

        # Test connection to invalid URL
        invalid_client = WebSocketTestClient("ws://localhost:9999/invalid/")
        result = invalid_client.connect()
        self.assertFalse(result, "Connection to invalid URL should fail")
        self.assertGreater(len(invalid_client.metrics.errors), 0, "Should record connection error")
        print("✓ Invalid URL connection properly failed")

        # Test sending message without connection
        disconnected_client = WebSocketTestClient(self.websocket_url)
        result = disconnected_client.send_message({'type': 'test'})
        self.assertFalse(result, "Sending message without connection should fail")
        print("✓ Send without connection properly failed")

        # Test malformed message handling
        client = WebSocketTestClient(self.websocket_url)
        if client.connect():
            # Send malformed messages and verify they don't crash the connection
            malformed_messages = [
                {'type': None},
                {'invalid': 'structure'},
                {},  # Empty message
                {'type': 'test', 'data': None}
            ]

            for i, message in enumerate(malformed_messages):
                try:
                    result = client.send_message(message)
                    print(f"✓ Malformed message {i+1} handled (sent: {result})")
                except Exception as e:
                    print(f"✓ Malformed message {i+1} properly rejected: {str(e)[:50]}")

            client.disconnect()

        print("✓ Error handling tests completed")

    def test_websocket_concurrent_connections(self):
        """Test multiple concurrent WebSocket connections"""
        print("\n=== Testing Concurrent WebSocket Connections ===")

        num_clients = min(10, TEST_CONFIG.default_concurrent_clients)
        test_duration = 15.0  # 15 seconds for concurrent test

        print(f"Testing {num_clients} concurrent connections for {test_duration}s...")

        # Execute concurrent test
        results = ConcurrentTestExecutor.execute_concurrent_websocket_test(
            self.websocket_url,
            num_clients,
            test_duration,
            TEST_CONFIG.websocket_message_interval
        )

        # Analyze results
        successful_connections = sum(1 for r in results if r.success_count > 0)
        total_messages = sum(r.total_messages for r in results)

        self.assertGreater(successful_connections, 0, "At least one connection should succeed")
        self.assertGreaterEqual(successful_connections / num_clients, 0.5, "At least 50% of connections should succeed")

        print(f"✓ {successful_connections}/{num_clients} connections successful")
        print(f"✓ Total messages received: {total_messages}")

        # Generate summary report
        report = TestReporter.generate_summary_report("Concurrent WebSocket Test", results)
        self.assertIsInstance(report, dict, "Should generate valid report")

        if 'latency' in report:
            print(f"✓ Average latency: {report['latency']['mean']:.2f}ms")
        if 'summary' in report:
            print(f"✓ Overall success rate: {report['summary']['success_rate']:.1f}%")

    def test_websocket_performance_baseline(self):
        """Establish WebSocket performance baseline metrics"""
        print("\n=== WebSocket Performance Baseline ===")

        client = WebSocketTestClient(self.websocket_url)
        self.assertTrue(client.connect(), "Should connect for performance test")

        # Measure connection establishment time
        connection_times = []
        num_connection_tests = 5

        for i in range(num_connection_tests):
            test_client = WebSocketTestClient(self.websocket_url)
            _, conn_time = measure_function_execution(test_client.connect)
            if test_client.connected:
                connection_times.append(conn_time)
                test_client.disconnect()

        # Start alert sequence and measure message latencies
        client.start_alert_sequence()

        latencies = []
        num_messages = 10

        print(f"Measuring latency for {num_messages} messages...")

        for i in range(num_messages):
            start_time = time.time()
            alert = client.receive_message(timeout=TEST_CONFIG.websocket_message_interval + 5)

            if alert:
                latency = (time.time() - start_time) * 1000  # Convert to ms
                latencies.append(latency)
                print(f"  Message {i+1}: {latency:.2f}ms")
            else:
                print(f"  Message {i+1}: timeout")
                break

        client.stop_alert_sequence()
        client.disconnect()

        # Analyze performance metrics
        if connection_times:
            avg_connection_time = sum(connection_times) / len(connection_times)
            print(f"✓ Average connection time: {avg_connection_time:.2f}ms")
            self.assertLess(avg_connection_time, 5000, "Average connection time should be under 5 seconds")

        if latencies:
            avg_latency = sum(latencies) / len(latencies)
            max_latency = max(latencies)
            min_latency = min(latencies)

            print(f"✓ Message latency - Avg: {avg_latency:.2f}ms, Min: {min_latency:.2f}ms, Max: {max_latency:.2f}ms")

            # Performance assertions
            self.assertLess(avg_latency, 5000, "Average message latency should be under 5 seconds")
            self.assertGreater(len(latencies), 0, "Should receive at least some messages")

    def test_websocket_large_message_handling(self):
        """Test WebSocket handling of large messages"""
        print("\n=== Testing Large Message Handling ===")

        client = WebSocketTestClient(self.websocket_url)
        self.assertTrue(client.connect(), "Should connect successfully")

        # Create large messages
        large_messages = [
            {'type': 'large_test', 'data': 'x' * 1000},      # 1KB
            {'type': 'large_test', 'data': 'y' * 10000},     # 10KB
            {'type': 'large_test', 'data': 'z' * 50000},     # 50KB (might fail on some systems)
        ]

        successful_large_sends = 0

        for i, message in enumerate(large_messages):
            message_size = len(json.dumps(message).encode('utf-8'))
            print(f"Testing message {i+1} ({message_size} bytes)...")

            try:
                result = client.send_message(message)
                if result:
                    successful_large_sends += 1
                    print(f"✓ Large message {i+1} sent successfully")
                else:
                    print(f"✗ Large message {i+1} failed to send")
            except Exception as e:
                print(f"✗ Large message {i+1} caused exception: {str(e)[:100]}")

        client.disconnect()

        self.assertGreaterEqual(successful_large_sends, 1, "Should handle at least small large messages")
        print(f"✓ {successful_large_sends}/{len(large_messages)} large messages handled successfully")


class WebSocketStressTests(unittest.TestCase):
    """Stress tests for WebSocket implementation"""

    def setUp(self):
        """Set up stress test environment"""
        self.websocket_url = SERVER_CONFIG.websocket_url
        self.stress_duration = min(TEST_CONFIG.stress_test_duration, 60.0)  # Cap at 60 seconds

    def test_websocket_high_frequency_messages(self):
        """Test WebSocket with high frequency message sending"""
        print("\n=== WebSocket High Frequency Message Test ===")

        client = WebSocketTestClient(self.websocket_url)
        self.assertTrue(client.connect(), "Should connect for stress test")

        # Send messages at high frequency
        message_count = 50
        send_interval = 0.1  # 100ms between messages
        successful_sends = 0

        print(f"Sending {message_count} messages at {send_interval}s intervals...")

        start_time = time.time()
        for i in range(message_count):
            message = {
                'type': 'stress_test',
                'sequence': i,
                'timestamp': time.time(),
                'data': f'stress_message_{i}'
            }

            if client.send_message(message):
                successful_sends += 1

            time.sleep(send_interval)

        total_time = time.time() - start_time

        client.disconnect()

        # Analyze results
        success_rate = (successful_sends / message_count) * 100
        messages_per_second = successful_sends / total_time

        print(f"✓ Sent {successful_sends}/{message_count} messages ({success_rate:.1f}% success)")
        print(f"✓ Rate: {messages_per_second:.2f} messages/second")

        self.assertGreater(success_rate, 80, "Should maintain >80% success rate under high frequency")

    def test_websocket_sustained_load(self):
        """Test WebSocket under sustained load"""
        print("\n=== WebSocket Sustained Load Test ===")

        num_clients = min(5, TEST_CONFIG.default_concurrent_clients // 2)
        test_duration = min(30.0, self.stress_duration)

        print(f"Testing {num_clients} clients with sustained load for {test_duration}s...")

        # Execute sustained load test
        results = ConcurrentTestExecutor.execute_concurrent_websocket_test(
            self.websocket_url,
            num_clients,
            test_duration,
            TEST_CONFIG.websocket_message_interval
        )

        # Analyze sustained load performance
        successful_clients = sum(1 for r in results if r.success_count > 0)
        total_messages = sum(r.total_messages for r in results)
        total_errors = sum(len(r.errors) for r in results)

        overall_success_rate = (successful_clients / num_clients) * 100

        print(f"✓ {successful_clients}/{num_clients} clients successful ({overall_success_rate:.1f}%)")
        print(f"✓ Total messages received: {total_messages}")
        print(f"✓ Total errors: {total_errors}")

        self.assertGreater(overall_success_rate, 60, "Should maintain >60% client success under sustained load")

        # Generate performance report
        report = TestReporter.generate_summary_report("WebSocket Sustained Load", results)
        if 'summary' in report:
            print(f"✓ Overall message success rate: {report['summary']['success_rate']:.1f}%")

    def test_websocket_connection_recovery(self):
        """Test WebSocket connection recovery after interruption"""
        print("\n=== WebSocket Connection Recovery Test ===")

        client = WebSocketTestClient(self.websocket_url)
        self.assertTrue(client.connect(), "Initial connection should succeed")

        # Send some initial messages
        initial_success = client.send_message({'type': 'before_disconnect', 'data': 'test'})
        self.assertTrue(initial_success, "Initial message should succeed")

        # Simulate disconnection
        print("Simulating connection interruption...")
        client.disconnect()
        self.assertFalse(client.connected, "Client should be disconnected")

        # Wait a moment
        time.sleep(2)

        # Attempt reconnection
        print("Attempting reconnection...")
        reconnect_success = client.connect()

        if reconnect_success:
            print("✓ Reconnection successful")

            # Test functionality after reconnection
            recovery_success = client.send_message({'type': 'after_reconnect', 'data': 'recovery_test'})
            self.assertTrue(recovery_success, "Should be able to send messages after reconnection")
            print("✓ Message sending works after reconnection")

            client.disconnect()
        else:
            print("✗ Reconnection failed")
            self.fail("WebSocket reconnection should be possible")


class WebSocketNetworkTests(unittest.TestCase):
    """Network condition tests for WebSocket"""

    def setUp(self):
        """Set up network test environment"""
        self.websocket_url = SERVER_CONFIG.websocket_url

    def test_websocket_with_simulated_latency(self):
        """Test WebSocket performance with simulated network latency"""
        print("\n=== WebSocket with Simulated Network Latency ===")

        client = WebSocketTestClient(self.websocket_url)
        self.assertTrue(client.connect(), "Should connect despite latency simulation")

        # Simulate network conditions
        min_delay = TEST_CONFIG.network_delay_min
        max_delay = TEST_CONFIG.network_delay_max

        print(f"Simulating network latency ({min_delay}-{max_delay}s)...")

        latency_affected_messages = 0
        total_simulated_delay = 0

        for i in range(5):  # Test with 5 messages
            # Add simulated network delay
            simulated_delay = NetworkSimulator.add_latency(min_delay, max_delay)
            total_simulated_delay += simulated_delay

            message = {
                'type': 'latency_test',
                'sequence': i,
                'simulated_delay': simulated_delay
            }

            start_time = time.time()
            result = client.send_message(message)
            actual_time = time.time() - start_time

            if result:
                latency_affected_messages += 1
                print(f"✓ Message {i+1}: {actual_time*1000:.2f}ms (including {simulated_delay*1000:.2f}ms simulated delay)")
            else:
                print(f"✗ Message {i+1}: failed with simulated delay")

        client.disconnect()

        success_rate = (latency_affected_messages / 5) * 100
        print(f"✓ {latency_affected_messages}/5 messages successful under latency ({success_rate:.1f}%)")

        self.assertGreater(success_rate, 50, "Should handle reasonable network latency")

    def test_websocket_timeout_handling(self):
        """Test WebSocket timeout handling"""
        print("\n=== WebSocket Timeout Handling ===")

        # Test with very short timeout
        short_timeout_client = WebSocketTestClient(self.websocket_url, timeout=1.0)

        # This might succeed or fail depending on network speed
        connection_result = short_timeout_client.connect()
        print(f"Short timeout (1s) connection: {'succeeded' if connection_result else 'failed'}")

        if connection_result:
            short_timeout_client.disconnect()

        # Test message receiving with timeout
        client = WebSocketTestClient(self.websocket_url)
        if client.connect():
            print("Testing message receive timeout...")

            # Try to receive with very short timeout (should timeout quickly)
            start_time = time.time()
            message = client.receive_message(timeout=0.5)  # 500ms timeout
            actual_timeout_time = time.time() - start_time

            if message is None:
                print(f"✓ Timeout handled correctly in {actual_timeout_time:.2f}s")
                self.assertLess(actual_timeout_time, 1.0, "Timeout should occur within reasonable time")
            else:
                print(f"✓ Message received before timeout: {message.get('type', 'unknown')}")

            client.disconnect()

        print("✓ Timeout handling tests completed")


def run_websocket_tests():
    """Run all WebSocket tests"""
    print("\n" + "="*60)
    print("WEBSOCKET CORE TESTS")
    print("="*60)

    # Create test suite
    test_suite = unittest.TestSuite()

    # Add test classes
    test_classes = [
        WebSocketCoreTests,
        WebSocketStressTests,
        WebSocketNetworkTests
    ]

    for test_class in test_classes:
        tests = unittest.TestLoader().loadTestsFromTestCase(test_class)
        test_suite.addTests(tests)

    # Run tests
    runner = unittest.TextTestRunner(verbosity=2, stream=open('websocket_test_output.txt', 'w'))
    result = runner.run(test_suite)

    # Print summary to console
    print(f"\nWebSocket Tests Summary:")
    print(f"Tests run: {result.testsRun}")
    print(f"Failures: {len(result.failures)}")
    print(f"Errors: {len(result.errors)}")

    if result.testsRun > 0:
        success_rate = ((result.testsRun - len(result.failures) - len(result.errors)) / result.testsRun * 100)
        print(f"Success rate: {success_rate:.1f}%")

    return result


if __name__ == "__main__":
    # Run WebSocket tests when executed directly
    result = run_websocket_tests()

    # Exit with appropriate code
    exit_code = len(result.failures) + len(result.errors)
    exit(min(exit_code, 1))  # Cap at 1 for shell compatibility
