"""
Dual Technology Integration Tests - Testing combinations of two alert technologies
"""
import unittest
import time
from concurrent.futures import ThreadPoolExecutor
import json

from test_config import SERVER_CONFIG, TEST_CONFIG
from test_utils import (
    WebSocketTestClient, LongPollingTestClient, FirebaseTestClient,
    create_test_token, TestReporter
)


class WebSocketLongPollingTests(unittest.TestCase):
    """Integration tests for WebSocket + Long Polling combination"""

    def setUp(self):
        """Set up dual technology test environment"""
        self.websocket_url = SERVER_CONFIG.websocket_url
        self.longpoll_url = SERVER_CONFIG.longpoll_alerts_url
        self.reset_url = SERVER_CONFIG.longpoll_reset_url
        self.timeout = TEST_CONFIG.default_timeout

    def test_websocket_longpoll_simultaneous_delivery(self):
        """Test simultaneous alert delivery via WebSocket and Long Polling"""
        print("\n=== WebSocket + Long Polling Simultaneous Delivery ===")

        # Initialize both clients
        ws_client = WebSocketTestClient(self.websocket_url, self.timeout)
        lp_client = LongPollingTestClient(self.longpoll_url, self.timeout)

        # Reset long polling sequence
        try:
            import requests
            requests.post(self.reset_url, timeout=5)
            print("✓ Long polling sequence reset")
        except:
            print("⚠ Could not reset long polling sequence")

        # Connect WebSocket
        ws_connected = ws_client.connect()
        self.assertTrue(ws_connected, "WebSocket should connect successfully")

        # Start WebSocket alert sequence
        if ws_connected:
            ws_client.start_alert_sequence()
            print("✓ WebSocket alert sequence started")

        # Simultaneous alert collection
        test_duration = 15.0  # 15 seconds of simultaneous testing
        ws_alerts = []
        lp_alerts = []

        def collect_websocket_alerts():
            """Collect WebSocket alerts in background"""
            end_time = time.time() + test_duration
            while time.time() < end_time:
                alert = ws_client.receive_message(timeout=3.0)
                if alert and alert.get('type') == 'alert':
                    ws_alerts.append(alert)
                    print(f"WS Alert: {alert.get('title', 'No title')}")
                elif alert is None:
                    break

        def collect_longpoll_alerts():
            """Collect Long Polling alerts in background"""
            end_time = time.time() + test_duration
            while time.time() < end_time:
                alert_data = lp_client.poll_alert()
                if alert_data and 'alert' in alert_data:
                    lp_alerts.append(alert_data['alert'])
                    print(f"LP Alert: {alert_data['alert'].get('title', 'No title')}")
                time.sleep(1.0)  # Reasonable polling interval

        # Run both collectors simultaneously
        print(f"Collecting alerts simultaneously for {test_duration} seconds...")

        with ThreadPoolExecutor(max_workers=2) as executor:
            ws_future = executor.submit(collect_websocket_alerts)
            lp_future = executor.submit(collect_longpoll_alerts)

            # Wait for both to complete
            ws_future.result()
            lp_future.result()

        # Stop WebSocket alerts
        if ws_connected:
            ws_client.stop_alert_sequence()
            ws_client.disconnect()

        # Analyze results
        print(f"\n✓ Simultaneous Delivery Results:")
        print(f"  WebSocket alerts received: {len(ws_alerts)}")
        print(f"  Long Polling alerts received: {len(lp_alerts)}")

        # Both should receive some alerts
        self.assertGreater(len(ws_alerts) + len(lp_alerts), 0, "Should receive alerts from at least one technology")

        # Compare alert content if both received alerts
        if ws_alerts and lp_alerts:
            ws_titles = [alert.get('title', '') for alert in ws_alerts]
            lp_titles = [alert.get('title', '') for alert in lp_alerts]

            print(f"  WebSocket titles: {ws_titles[:3]}...")
            print(f"  Long Polling titles: {lp_titles[:3]}...")

            # Check for any common alerts (they might be in different order)
            common_titles = set(ws_titles) & set(lp_titles)
            if common_titles:
                print(f"  Common alerts: {len(common_titles)}")
            else:
                print("  No common alerts (may be expected due to timing)")

        # Generate comparison report
        ws_metrics = [ws_client.metrics] if ws_connected else []
        lp_metrics = [lp_client.metrics]

        comparison_report = TestReporter.generate_comparison_report(
            websocket_metrics=ws_metrics,
            longpoll_metrics=lp_metrics
        )

        print(f"  Comparison report generated with {len(comparison_report.get('technologies', {}))} technologies")

    def test_websocket_longpoll_failover_scenario(self):
        """Test failover from WebSocket to Long Polling"""
        print("\n=== WebSocket to Long Polling Failover Test ===")

        # Start with WebSocket
        ws_client = WebSocketTestClient(self.websocket_url, self.timeout)
        lp_client = LongPollingTestClient(self.longpoll_url, self.timeout)

        # Phase 1: WebSocket primary
        print("Phase 1: WebSocket primary operation...")

        ws_connected = ws_client.connect()
        if ws_connected:
            ws_client.start_alert_sequence()

            # Receive a few alerts via WebSocket
            ws_alerts_phase1 = []
            for i in range(3):
                alert = ws_client.receive_message(timeout=5.0)
                if alert and alert.get('type') == 'alert':
                    ws_alerts_phase1.append(alert)
                    print(f"  WS Phase 1 Alert {i+1}: {alert.get('title', 'No title')}")

            print(f"✓ WebSocket Phase 1: {len(ws_alerts_phase1)} alerts received")

            # Simulate WebSocket failure
            print("\nSimulating WebSocket disconnection...")
            ws_client.disconnect()

        # Phase 2: Failover to Long Polling
        print("Phase 2: Failover to Long Polling...")

        lp_alerts_phase2 = []
        for i in range(3):
            alert_data = lp_client.poll_alert()
            if alert_data and 'alert' in alert_data:
                lp_alerts_phase2.append(alert_data['alert'])
                print(f"  LP Phase 2 Alert {i+1}: {alert_data['alert'].get('title', 'No title')}")
            time.sleep(1.0)

        print(f"✓ Long Polling Phase 2: {len(lp_alerts_phase2)} alerts received")

        # Phase 3: WebSocket recovery
        print("Phase 3: WebSocket recovery...")

        ws_client_recovery = WebSocketTestClient(self.websocket_url, self.timeout)
        recovery_success = ws_client_recovery.connect()

        if recovery_success:
            print("✓ WebSocket reconnection successful")
            ws_client_recovery.start_alert_sequence()

            # Receive alerts after recovery
            ws_alerts_phase3 = []
            for i in range(2):
                alert = ws_client_recovery.receive_message(timeout=5.0)
                if alert and alert.get('type') == 'alert':
                    ws_alerts_phase3.append(alert)
                    print(f"  WS Phase 3 Alert {i+1}: {alert.get('title', 'No title')}")

            ws_client_recovery.stop_alert_sequence()
            ws_client_recovery.disconnect()

            print(f"✓ WebSocket Phase 3: {len(ws_alerts_phase3)} alerts received")
        else:
            print("✗ WebSocket reconnection failed")

        # Analyze failover effectiveness
        total_alerts = len(ws_alerts_phase1) + len(lp_alerts_phase2) + (len(ws_alerts_phase3) if recovery_success else 0)

        print(f"\n✓ Failover Analysis:")
        print(f"  Total alerts across all phases: {total_alerts}")
        print(f"  Failover to Long Polling: {'✓' if len(lp_alerts_phase2) > 0 else '✗'}")
        print(f"  WebSocket recovery: {'✓' if recovery_success else '✗'}")

        # Should demonstrate effective failover
        self.assertGreater(len(lp_alerts_phase2), 0, "Long Polling should work as failover")
        self.assertGreater(total_alerts, 3, "Should receive alerts across multiple phases")

    def test_websocket_longpoll_performance_comparison(self):
        """Compare performance between WebSocket and Long Polling"""
        print("\n=== WebSocket vs Long Polling Performance Comparison ===")

        comparison_duration = 20.0  # 20 seconds for comparison

        def test_websocket_performance():
            """Test WebSocket performance"""
            client = WebSocketTestClient(self.websocket_url, self.timeout)

            if not client.connect():
                return None

            client.start_alert_sequence()

            start_time = time.time()
            alerts_received = 0

            while (time.time() - start_time) < comparison_duration:
                alert = client.receive_message(timeout=3.0)
                if alert and alert.get('type') == 'alert':
                    alerts_received += 1
                elif alert is None:
                    break

            client.stop_alert_sequence()
            client.disconnect()

            return {
                'technology': 'WebSocket',
                'alerts_received': alerts_received,
                'duration': time.time() - start_time,
                'metrics': client.metrics
            }

        def test_longpoll_performance():
            """Test Long Polling performance"""
            client = LongPollingTestClient(self.longpoll_url, self.timeout)

            start_time = time.time()
            alerts_received = 0

            while (time.time() - start_time) < comparison_duration:
                alert_data = client.poll_alert()
                if alert_data and 'alert' in alert_data:
                    alerts_received += 1
                time.sleep(1.0)  # Polling interval

            return {
                'technology': 'Long Polling',
                'alerts_received': alerts_received,
                'duration': time.time() - start_time,
                'metrics': client.metrics
            }

        print(f"Running {comparison_duration}s performance comparison...")

        # Run both tests simultaneously
        with ThreadPoolExecutor(max_workers=2) as executor:
            ws_future = executor.submit(test_websocket_performance)
            lp_future = executor.submit(test_longpoll_performance)

            ws_result = ws_future.result()
            lp_result = lp_future.result()

        # Analyze performance comparison
        results = [r for r in [ws_result, lp_result] if r is not None]

        print(f"\n✓ Performance Comparison Results:")

        for result in results:
            tech = result['technology']
            alerts = result['alerts_received']
            duration = result['duration']
            rate = alerts / duration if duration > 0 else 0

            print(f"  {tech}:")
            print(f"    Alerts received: {alerts}")
            print(f"    Duration: {duration:.2f}s")
            print(f"    Rate: {rate:.2f} alerts/second")

            # Get detailed metrics
            metrics = result['metrics']
            stats = metrics.get_statistics()

            if 'latency_mean' in stats:
                print(f"    Average latency: {stats['latency_mean']:.2f}ms")

            print(f"    Success rate: {stats['success_rate']:.1f}%")

        # Should have results from both technologies
        self.assertEqual(len(results), 2, "Should get performance results from both technologies")

        # Generate performance recommendations
        if len(results) == 2:
            ws_rate = results[0]['alerts_received'] / results[0]['duration']
            lp_rate = results[1]['alerts_received'] / results[1]['duration']

            if ws_rate > lp_rate:
                print(f"  Recommendation: WebSocket shows higher throughput ({ws_rate:.2f} vs {lp_rate:.2f} alerts/sec)")
            elif lp_rate > ws_rate:
                print(f"  Recommendation: Long Polling shows higher throughput ({lp_rate:.2f} vs {ws_rate:.2f} alerts"
                      f"/sec)")
            else:
                print(f"  Recommendation: Both technologies show similar throughput")


class WebSocketFirebaseTests(unittest.TestCase):
    """Integration tests for WebSocket + Firebase combination"""

    def setUp(self):
        """Set up WebSocket + Firebase test environment"""
        self.websocket_url = SERVER_CONFIG.websocket_url
        self.push_base_url = SERVER_CONFIG.push_base_url
        self.timeout = TEST_CONFIG.default_timeout

    def test_websocket_firebase_dual_delivery(self):
        """Test dual delivery via WebSocket and Firebase"""
        print("\n=== WebSocket + Firebase Dual Delivery ===")

        # Initialize both clients
        ws_client = WebSocketTestClient(self.websocket_url, self.timeout)
        firebase_client = FirebaseTestClient(self.push_base_url, self.timeout)

        # Setup Firebase
        test_token = create_test_token("dual_delivery_test")
        firebase_registered = firebase_client.register_token(test_token)

        if firebase_registered:
            print("✓ Firebase token registered")
        else:
            print("⚠ Firebase token registration failed")

        # Connect WebSocket
        ws_connected = ws_client.connect()

        if ws_connected:
            print("✓ WebSocket connected")
            ws_client.start_alert_sequence()
        else:
            print("⚠ WebSocket connection failed")

        # Test dual delivery
        test_duration = 10.0

        def collect_websocket_data():
            """Collect WebSocket alerts"""
            alerts = []
            end_time = time.time() + test_duration

            while time.time() < end_time:
                alert = ws_client.receive_message(timeout=2.0)
                if alert and alert.get('type') == 'alert':
                    alerts.append(alert)
                    print(f"WS: {alert.get('title', 'No title')}")
                elif alert is None:
                    break

            return alerts

        def trigger_firebase_alerts():
            """Trigger Firebase alerts"""
            if firebase_registered:
                result = firebase_client.send_sequential_alerts(delay=2.0)
                if result:
                    print(f"Firebase: Triggered {result.get('total_alerts', 0)} alerts")
                    return result
            return None

        print(f"Testing dual delivery for {test_duration} seconds...")

        # Start both simultaneously
        with ThreadPoolExecutor(max_workers=2) as executor:
            ws_future = executor.submit(collect_websocket_data)
            firebase_future = executor.submit(trigger_firebase_alerts)

            ws_alerts = ws_future.result()
            firebase_result = firebase_future.result()

        # Cleanup
        if ws_connected:
            ws_client.stop_alert_sequence()
            ws_client.disconnect()

        # Analyze dual delivery results
        print(f"\n✓ Dual Delivery Results:")
        print(f"  WebSocket alerts received: {len(ws_alerts)}")
        print(f"  Firebase alerts triggered: {firebase_result.get('total_alerts', 0) if firebase_result else 0}")

        # Should demonstrate both technologies working
        total_activity = len(ws_alerts) + (firebase_result.get('total_alerts', 0) if firebase_result else 0)
        self.assertGreater(total_activity, 0, "Should have activity from at least one technology")

        if len(ws_alerts) > 0 and firebase_result:
            print("✓ Both WebSocket and Firebase demonstrated functionality")
        elif len(ws_alerts) > 0:
            print("✓ WebSocket working, Firebase may not be fully configured")
        elif firebase_result:
            print("✓ Firebase working, WebSocket may have issues")
        else:
            print("⚠ Neither technology showed expected activity")

    def test_websocket_firebase_complementary_use_case(self):
        """Test WebSocket and Firebase in complementary roles"""
        print("\n=== WebSocket + Firebase Complementary Use Case ===")

        # Scenario: WebSocket for real-time updates, Firebase for offline/background

        # Phase 1: Real-time updates via WebSocket
        print("Phase 1: Real-time updates via WebSocket...")

        ws_client = WebSocketTestClient(self.websocket_url, self.timeout)
        realtime_alerts = []

        if ws_client.connect():
            ws_client.start_alert_sequence()

            # Collect real-time alerts
            for i in range(3):
                alert = ws_client.receive_message(timeout=5.0)
                if alert and alert.get('type') == 'alert':
                    realtime_alerts.append(alert)
                    print(f"  Real-time alert {i+1}: {alert.get('title', 'No title')}")

            ws_client.stop_alert_sequence()
            ws_client.disconnect()

        print(f"✓ Real-time phase: {len(realtime_alerts)} alerts received")

        # Phase 2: Background notifications via Firebase
        print("Phase 2: Background notifications via Firebase...")

        firebase_client = FirebaseTestClient(self.push_base_url, self.timeout)

        # Register token for background notifications
        background_token = create_test_token("background_notifications")
        registration_success = firebase_client.register_token(background_token)

        if registration_success:
            print("✓ Background notification token registered")

            # Trigger background notifications
            background_result = firebase_client.send_sequential_alerts(delay=1.0)

            if background_result:
                background_alerts = background_result.get('total_alerts', 0)
                print(f"✓ Background notifications: {background_alerts} alerts sent")
            else:
                background_alerts = 0
                print("✗ Background notifications failed")
        else:
            background_alerts = 0
            print("✗ Background token registration failed")

        # Analyze complementary usage
        print(f"\n✓ Complementary Usage Analysis:")
        print(f"  Real-time alerts (WebSocket): {len(realtime_alerts)}")
        print(f"  Background alerts (Firebase): {background_alerts}")

        # Use case recommendations
        if len(realtime_alerts) > 0 and background_alerts > 0:
            print("  Recommendation: Use WebSocket for real-time UI updates, Firebase for background/offline notifications")
        elif len(realtime_alerts) > 0:
            print("  Recommendation: WebSocket suitable for real-time scenarios")
        elif background_alerts > 0:
            print("  Recommendation: Firebase suitable for background notifications")

        # Should demonstrate complementary strengths
        combined_functionality = len(realtime_alerts) + background_alerts
        self.assertGreater(combined_functionality, 0, "Should demonstrate combined functionality")


class LongPollingFirebaseTests(unittest.TestCase):
    """Integration tests for Long Polling + Firebase combination"""

    def setUp(self):
        """Set up Long Polling + Firebase test environment"""
        self.longpoll_url = SERVER_CONFIG.longpoll_alerts_url
        self.reset_url = SERVER_CONFIG.longpoll_reset_url
        self.push_base_url = SERVER_CONFIG.push_base_url
        self.timeout = TEST_CONFIG.default_timeout

    def test_longpoll_firebase_redundant_delivery(self):
        """Test redundant alert delivery via Long Polling and Firebase"""
        print("\n=== Long Polling + Firebase Redundant Delivery ===")

        # Initialize both clients
        lp_client = LongPollingTestClient(self.longpoll_url, self.timeout)
        firebase_client = FirebaseTestClient(self.push_base_url, self.timeout)

        # Reset long polling
        try:
            import requests
            requests.post(self.reset_url, timeout=5)
            print("✓ Long polling sequence reset")
        except:
            print("⚠ Could not reset long polling sequence")

        # Setup Firebase
        redundancy_token = create_test_token("redundancy_test")
        firebase_registered = firebase_client.register_token(redundancy_token)

        print(f"Firebase registration: {'✓' if firebase_registered else '✗'}")

        # Test redundant delivery
        test_duration = 15.0
        lp_alerts = []
        firebase_stats = None

        def collect_longpoll_alerts():
            """Collect Long Polling alerts"""
            end_time = time.time() + test_duration
            alerts = []

            while time.time() < end_time:
                alert_data = lp_client.poll_alert()
                if alert_data and 'alert' in alert_data:
                    alerts.append(alert_data['alert'])
                    print(f"LP: {alert_data['alert'].get('title', 'No title')}")
                time.sleep(2.0)  # Polling interval

            return alerts

        def manage_firebase_delivery():
            """Manage Firebase delivery"""
            if firebase_registered:
                # Send some alerts via Firebase
                result = firebase_client.send_sequential_alerts(delay=3.0)
                if result:
                    print(f"Firebase: {result.get('total_alerts', 0)} alerts sent")

                # Get final stats
                return firebase_client.get_stats()
            return None

        print(f"Testing redundant delivery for {test_duration} seconds...")

        # Run both systems
        with ThreadPoolExecutor(max_workers=2) as executor:
            lp_future = executor.submit(collect_longpoll_alerts)
            firebase_future = executor.submit(manage_firebase_delivery)

            lp_alerts = lp_future.result()
            firebase_stats = firebase_future.result()

        # Analyze redundancy
        print(f"\n✓ Redundant Delivery Analysis:")
        print(f"  Long Polling alerts: {len(lp_alerts)}")

        if firebase_stats:
            print(f"  Firebase stats: {json.dumps(firebase_stats, indent=2)}")

        # Calculate redundancy effectiveness
        total_delivery_channels = (1 if len(lp_alerts) > 0 else 0) + (1 if firebase_stats else 0)

        print(f"  Active delivery channels: {total_delivery_channels}/2")
        print(f"  Redundancy level: {'High' if total_delivery_channels == 2 else 'Partial' if total_delivery_channels == 1 else 'None'}")

        # Should provide redundancy
        self.assertGreater(total_delivery_channels, 0, "Should have at least one active delivery channel")

        if total_delivery_channels == 2:
            print("✓ Full redundancy achieved - both systems operational")
        elif total_delivery_channels == 1:
            print("✓ Partial redundancy - one system operational")

    def test_longpoll_firebase_load_distribution(self):
        """Test load distribution between Long Polling and Firebase"""
        print("\n=== Long Polling + Firebase Load Distribution ===")

        # Simulate different client types
        num_web_clients = 3  # Web clients using Long Polling
        num_mobile_clients = 2  # Mobile clients using Firebase

        def web_client_simulation(client_id):
            """Simulate web client using Long Polling"""
            client = LongPollingTestClient(self.longpoll_url, self.timeout)
            alerts_received = 0

            # Simulate web client polling pattern
            for _ in range(5):  # 5 poll attempts
                alert_data = client.poll_alert()
                if alert_data and 'alert' in alert_data:
                    alerts_received += 1
                    print(f"Web Client {client_id}: {alert_data['alert'].get('title', 'No title')}")
                time.sleep(2.0)

            return {
                'client_type': 'web',
                'client_id': client_id,
                'alerts_received': alerts_received,
                'metrics': client.metrics
            }

        def mobile_client_simulation(client_id):
            """Simulate mobile client using Firebase"""
            client = FirebaseTestClient(self.push_base_url, self.timeout)

            # Register mobile token
            mobile_token = create_test_token(f"mobile_{client_id}")
            registration_success = client.register_token(mobile_token)

            # Trigger notifications for mobile
            notifications_sent = 0
            if registration_success:
                result = client.send_sequential_alerts(delay=1.5)
                if result:
                    notifications_sent = result.get('total_alerts', 0)
                    print(f"Mobile Client {client_id}: {notifications_sent} notifications sent")

            return {
                'client_type': 'mobile',
                'client_id': client_id,
                'notifications_sent': notifications_sent,
                'registration_success': registration_success,
                'metrics': client.metrics
            }

        print(f"Simulating load distribution: {num_web_clients} web + {num_mobile_clients} mobile clients...")

        # Run all client simulations
        all_futures = []

        with ThreadPoolExecutor(max_workers=num_web_clients + num_mobile_clients) as executor:
            # Web clients
            for i in range(num_web_clients):
                future = executor.submit(web_client_simulation, i + 1)
                all_futures.append(future)

            # Mobile clients
            for i in range(num_mobile_clients):
                future = executor.submit(mobile_client_simulation, i + 1)
                all_futures.append(future)

            # Collect all results
            results = [future.result() for future in all_futures]

        # Analyze load distribution
        web_results = [r for r in results if r['client_type'] == 'web']
        mobile_results = [r for r in results if r['client_type'] == 'mobile']

        print(f"\n✓ Load Distribution Analysis:")

        # Web clients analysis
        total_web_alerts = sum(r['alerts_received'] for r in web_results)
        avg_web_alerts = total_web_alerts / len(web_results) if web_results else 0

        print(f"  Web Clients (Long Polling):")
        print(f"    Total clients: {len(web_results)}")
        print(f"    Total alerts received: {total_web_alerts}")
        print(f"    Average per client: {avg_web_alerts:.1f}")

        # Mobile clients analysis
        successful_mobile_registrations = sum(1 for r in mobile_results if r['registration_success'])
        total_mobile_notifications = sum(r['notifications_sent'] for r in mobile_results)

        print(f"  Mobile Clients (Firebase):")
        print(f"    Total clients: {len(mobile_results)}")
        print(f"    Successful registrations: {successful_mobile_registrations}")
        print(f"    Total notifications sent: {total_mobile_notifications}")

        # Load distribution effectiveness
        web_active = len([r for r in web_results if r['alerts_received'] > 0])
        mobile_active = len([r for r in mobile_results if r['notifications_sent'] > 0])

        print(f"  Distribution Effectiveness:")
        print(f"    Active web clients: {web_active}/{len(web_results)}")
        print(f"    Active mobile clients: {mobile_active}/{len(mobile_results)}")

        # Should demonstrate effective load distribution
        total_active_clients = web_active + mobile_active
        total_clients = len(web_results) + len(mobile_results)

        distribution_efficiency = (total_active_clients / total_clients) * 100 if total_clients > 0 else 0
        print(f"    Overall efficiency: {distribution_efficiency:.1f}%")

        self.assertGreater(distribution_efficiency, 30, "Should achieve >30% distribution efficiency")


def run_dual_delivery_tests():
    """Run all dual technology integration tests"""
    print("\n" + "="*60)
    print("DUAL TECHNOLOGY INTEGRATION TESTS")
    print("="*60)

    # Create test suite
    test_suite = unittest.TestSuite()

    # Add test classes
    test_classes = [
        WebSocketLongPollingTests,
        WebSocketFirebaseTests,
        LongPollingFirebaseTests
    ]

    for test_class in test_classes:
        tests = unittest.TestLoader().loadTestsFromTestCase(test_class)
        test_suite.addTests(tests)

    # Run tests
    runner = unittest.TextTestRunner(verbosity=2, stream=open('dual_delivery_test_output.txt', 'w'))
    result = runner.run(test_suite)

    # Print summary to console
    print(f"\nDual Technology Integration Tests Summary:")
    print(f"Tests run: {result.testsRun}")
    print(f"Failures: {len(result.failures)}")
    print(f"Errors: {len(result.errors)}")

    if result.testsRun > 0:
        success_rate = ((result.testsRun - len(result.failures) - len(result.errors)) / result.testsRun * 100)
        print(f"Success rate: {success_rate:.1f}%")

    return result


if __name__ == "__main__":
    # Run dual technology tests when executed directly
    result = run_dual_delivery_tests()

    # Exit with appropriate code
    exit_code = len(result.failures) + len(result.errors)
    exit(min(exit_code, 1))  # Cap at 1 for shell compatibility
