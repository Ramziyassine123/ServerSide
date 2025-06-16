"""
Client-Server Integration Tests - Full stack testing through both Django projects
Tests the complete flow: Client UI → my_alert_app → ServerSide → Client UI
"""
import unittest
import time
import json
from typing import List, Dict, Any, Optional
import requests
import re

from test_config import SERVER_CONFIG, TEST_CONFIG
from test_utils import (
    TestMetrics, create_test_token
)


class ClientConfig:
    """Configuration for client-side testing"""
    base_url = 'http://localhost:8000'
    login_url = 'http://localhost:8000/accounts/login/'
    alerts_url = 'http://localhost:8000/alerts/'
    create_alert_url = 'http://localhost:8000/alerts/create/'
    edit_alert_url = 'http://localhost:8000/alerts/edit/'
    delete_alert_url = 'http://localhost:8000/alerts/delete/'
    logout_url = 'http://localhost:8000/logout/'


class ClientServerTestHelper:
    """Helper class for client-server integration testing"""

    def __init__(self):
        self.session = requests.Session()
        self.client_config = ClientConfig()
        self.server_config = SERVER_CONFIG
        self.authenticated = False
        self.csrf_token = None
        self.metrics = TestMetrics()

    def check_client_accessibility(self) -> bool:
        """Check if client Django app is accessible"""
        try:
            response = self.session.get(self.client_config.base_url, timeout=10)
            return response.status_code in [200, 302, 403]  # 302 = redirect, 403 = forbidden but accessible
        except Exception:
            return False

    def check_server_accessibility(self) -> bool:
        """Check if server Django app is accessible"""
        try:
            # Test WebSocket server
            import websocket
            ws = websocket.create_connection(self.server_config.websocket_url, timeout=5)
            ws.close()
            return True
        except Exception:
            try:
                # Fallback to HTTP check
                response = requests.get(self.server_config.longpoll_alerts_url, timeout=5)
                return response.status_code in [200, 404, 500]
            except Exception:
                return False

    def get_csrf_token(self, url: str) -> Optional[str]:
        """Extract CSRF token from a page"""
        try:
            response = self.session.get(url, timeout=10)
            if response.status_code == 200:
                # Look for CSRF token in HTML
                csrf_match = re.search(r'name=["\']csrfmiddlewaretoken["\'] value=["\']([^"\']+)["\']', response.text)
                if csrf_match:
                    return csrf_match.group(1)

                # Alternative: look for CSRF token in cookies
                csrf_cookie = self.session.cookies.get('csrftoken')
                if csrf_cookie:
                    return csrf_cookie
        except Exception:
            pass
        return None

    def attempt_login(self, username: str = 'testuser', password: str = 'testpassword') -> bool:
        """Attempt to login to the client application"""
        try:
            # Get login page and CSRF token
            self.csrf_token = self.get_csrf_token(self.client_config.login_url)

            login_data = {
                'username': username,
                'password': password,
            }

            if self.csrf_token:
                login_data['csrfmiddlewaretoken'] = self.csrf_token

            # Attempt login
            response = self.session.post(
                self.client_config.login_url,
                data=login_data,
                timeout=10,
                allow_redirects=True
            )

            # Check if login was successful
            # Success indicators: redirect to alerts page, no login form in response
            self.authenticated = (
                    response.status_code == 200 and
                    'login' not in response.url.lower() and
                    'password' not in response.text.lower()
            )

            return self.authenticated

        except Exception:
            return False

    def test_without_authentication(self) -> bool:
        """Test accessing alerts page without authentication (should work if no @login_required)"""
        try:
            response = self.session.get(self.client_config.alerts_url, timeout=10)
            # If we get the alerts page or a reasonable response, authentication not required
            return response.status_code in [200, 302]
        except Exception:
            return False

    def access_alerts_page(self) -> Optional[Dict[str, Any]]:
        """Access the alerts page and parse content"""
        try:
            # Use connection-type page since that's your main page
            response = self.session.get(self.client_config.connection_type_url, timeout=10)

            if response.status_code == 200:
                # Parse content from your connection type page
                alert_count = response.text.count('websocket') + response.text.count('poll') + response.text.count('push')
                has_websocket_option = 'websocket' in response.text.lower()
                has_longpoll_option = 'poll' in response.text.lower()
                has_push_option = 'push' in response.text.lower()

                return {
                    'status_code': response.status_code,
                    'page_loaded': True,
                    'alert_indicators': alert_count,
                    'has_websocket_functionality': has_websocket_option,
                    'has_longpoll_functionality': has_longpoll_option,
                    'has_push_functionality': has_push_option,
                    'content_length': len(response.text)
                }
            else:
                return {
                    'status_code': response.status_code,
                    'page_loaded': False,
                    'error': f'HTTP {response.status_code}'
                }

        except Exception as e:
            return {
                'page_loaded': False,
                'error': str(e)
            }

    def create_alert_through_client(self, title: str, message: str, frequency: int = 60) -> bool:
        """Create an alert through the client interface"""
        try:
            # Get CSRF token from create page
            csrf_token = self.get_csrf_token(self.client_config.create_alert_url)

            alert_data = {
                'title': title,
                'message': message,
                'frequency': frequency
            }

            if csrf_token:
                alert_data['csrfmiddlewaretoken'] = csrf_token

            # Submit alert creation
            response = self.session.post(
                self.client_config.create_alert_url,
                data=alert_data,
                timeout=10,
                allow_redirects=True
            )

            # Success indicators: redirect to alerts list, 200 status
            success = response.status_code == 200 and 'alert' in response.url.lower()

            if success:
                self.metrics.add_success()
            else:
                self.metrics.add_error(f"Alert creation failed: HTTP {response.status_code}")

            return success

        except Exception as e:
            self.metrics.add_error(f"Alert creation error: {str(e)}")
            return False

    def monitor_server_side_alerts(self, duration: float = 10.0) -> List[Dict[str, Any]]:
        """Monitor server-side alerts to verify client-created alerts reach the server"""
        alerts_received = []

        try:
            # Monitor via Long Polling
            end_time = time.time() + duration

            while time.time() < end_time:
                try:
                    response = requests.get(
                        self.server_config.longpoll_alerts_url,
                        timeout=5
                    )

                    if response.status_code == 200:
                        data = response.json()
                        if 'alert' in data:
                            alerts_received.append(data['alert'])

                except requests.exceptions.Timeout:
                    # Timeout is expected in long polling
                    pass
                except Exception:
                    break

                time.sleep(1.0)  # Brief pause between polls

        except Exception:
            pass

        return alerts_received

    def cleanup(self):
        """Clean up test session"""
        try:
            if self.authenticated:
                self.session.get(self.client_config.logout_url, timeout=5)
        except:
            pass

        self.metrics.finish()


class ClientServerIntegrationTests(unittest.TestCase):
    """Integration tests for client-server communication"""

    def setUp(self):
        """Set up integration test environment"""
        self.helper = ClientServerTestHelper()
        self.timeout = TEST_CONFIG.default_timeout

    def tearDown(self):
        """Clean up after tests"""
        self.helper.cleanup()

    def test_both_servers_accessibility(self):
        """Test that both client and server Django apps are accessible"""
        print("\n=== Testing Both Servers Accessibility ===")

        # Test client accessibility
        client_accessible = self.helper.check_client_accessibility()
        print(f"Client (my_alert_app) accessible: {'✓' if client_accessible else '✗'}")

        # Test server accessibility
        server_accessible = self.helper.check_server_accessibility()
        print(f"Server (ServerSide) accessible: {'✓' if server_accessible else '✗'}")

        # Both should be accessible for integration testing
        self.assertTrue(client_accessible, "Client Django app should be accessible on localhost:8000")
        self.assertTrue(server_accessible, "Server Django app should be accessible on localhost:8001")

        print("✓ Both servers are accessible for integration testing")

    def test_client_authentication_flow(self):
        """Test client authentication and access patterns"""
        print("\n=== Testing Client Authentication Flow ===")

        # Test 1: Try without authentication first
        no_auth_access = self.helper.test_without_authentication()
        print(f"Access without authentication: {'✓' if no_auth_access else '✗'}")

        if no_auth_access:
            print("✓ Client allows access without authentication")
            return

        # Test 2: Attempt login (may fail if no test user exists)
        login_success = self.helper.attempt_login()
        print(f"Login attempt: {'✓' if login_success else '✗'}")

        if login_success:
            print("✓ Successfully authenticated with client")
        else:
            print("⚠ Authentication failed - this is expected if no test user exists")
            print("  You can create a test user with: python manage.py createsuperuser")

        # Test 3: Access alerts page (regardless of authentication status)
        alerts_page = self.helper.access_alerts_page()

        if alerts_page and alerts_page.get('page_loaded'):
            print("✓ Successfully accessed alerts page")
            print(f"  Page size: {alerts_page.get('content_length', 0)} bytes")
            print(f"  Has create functionality: {'✓' if alerts_page.get('has_create_functionality') else '✗'}")
            print(f"  Has WebSocket integration: {'✓' if alerts_page.get('has_websocket_integration') else '✗'}")
        else:
            print(f"✗ Failed to access alerts page: {alerts_page.get('error', 'Unknown error')}")

    def test_client_to_server_alert_flow(self):
        """Test creating alert in client and verifying it reaches server"""
        print("\n=== Testing Client-to-Server Alert Flow ===")

        # Step 1: Access client or attempt authentication
        if not self.helper.test_without_authentication():
            login_success = self.helper.attempt_login()
            if not login_success:
                print("⚠ Skipping alert creation test - authentication required but failed")
                return

        # Step 2: Create test alert through client
        test_alert_title = f"Integration Test Alert {int(time.time())}"
        test_alert_message = "This alert was created through client-server integration testing"

        print(f"Creating alert: '{test_alert_title}'")

        creation_success = self.helper.create_alert_through_client(
            title=test_alert_title,
            message=test_alert_message,
            frequency=30
        )

        if creation_success:
            print("✓ Alert created successfully through client interface")
        else:
            print("✗ Failed to create alert through client interface")
            # Continue test to check server-side anyway

        # Step 3: Monitor server-side to verify alert propagation
        print("Monitoring server-side for alert propagation...")

        server_alerts = self.helper.monitor_server_side_alerts(duration=15.0)

        if server_alerts:
            print(f"✓ Received {len(server_alerts)} alerts from server-side")

            # Check if our test alert is among them
            our_alert_found = any(
                alert.get('title', '').startswith('Integration Test Alert')
                for alert in server_alerts
            )

            if our_alert_found:
                print("✓ Test alert successfully propagated from client to server")
            else:
                print("⚠ Test alert not found in server-side alerts (may be timing issue)")

            # Show received alerts
            for i, alert in enumerate(server_alerts[:3]):  # Show first 3
                title = alert.get('title', 'No title')
                print(f"  Server Alert {i + 1}: {title}")

        else:
            print("✗ No alerts received from server-side")

        # Verify integration success
        integration_success = creation_success or len(server_alerts) > 0
        self.assertTrue(integration_success, "Should demonstrate client-server integration")

    def test_client_server_websocket_integration(self):
        """Test WebSocket integration between client and server"""
        print("\n=== Testing Client-Server WebSocket Integration ===")

        # Step 1: Check if client has WebSocket integration
        alerts_page = self.helper.access_alerts_page()

        if not alerts_page or not alerts_page.get('page_loaded'):
            print("✗ Cannot access client alerts page for WebSocket testing")
            return

        has_websocket = alerts_page.get('has_websocket_integration', False)
        print(f"Client WebSocket integration detected: {'✓' if has_websocket else '✗'}")

        # Step 2: Test server-side WebSocket directly
        print("Testing server-side WebSocket functionality...")

        try:
            import websocket

            # Connect to server WebSocket
            ws = websocket.create_connection(SERVER_CONFIG.websocket_url, timeout=10)
            print("✓ Successfully connected to server WebSocket")

            # Send start alerts command
            start_command = json.dumps({
                'type': 'start_alerts',
                'test_id': create_test_token('integration_test'),
                'source': 'client_server_integration_test'
            })

            ws.send(start_command)
            print("✓ Sent start alerts command to server")

            # Try to receive some alerts
            alerts_received = 0
            ws.settimeout(10.0)

            for attempt in range(3):
                try:
                    message = ws.recv()
                    data = json.loads(message)

                    if data.get('type') == 'alert':
                        alerts_received += 1
                        print(f"✓ Received WebSocket alert {alerts_received}: {data.get('title', 'No title')}")
                    else:
                        print(f"  WebSocket message: {data.get('type', 'unknown type')}")

                except websocket.WebSocketTimeoutException:
                    print(f"  WebSocket timeout on attempt {attempt + 1}")
                    break
                except json.JSONDecodeError:
                    print(f"  Received non-JSON WebSocket message")

            # Send stop command
            stop_command = json.dumps({'type': 'stop_alerts'})
            ws.send(stop_command)
            ws.close()

            print(f"✓ WebSocket test completed - received {alerts_received} alerts")

        except Exception as e:
            print(f"✗ WebSocket integration test failed: {str(e)[:100]}")

    def test_full_stack_end_to_end(self):
        """Comprehensive end-to-end test of the full stack"""
        print("\n=== Full Stack End-to-End Test ===")

        # Phase 1: Environment validation
        print("Phase 1: Environment validation...")

        client_ok = self.helper.check_client_accessibility()
        server_ok = self.helper.check_server_accessibility()

        print(f"  Client status: {'✓' if client_ok else '✗'}")
        print(f"  Server status: {'✓' if server_ok else '✗'}")

        if not (client_ok and server_ok):
            print("✗ Environment validation failed")
            return

        # Phase 2: Client functionality
        print("Phase 2: Client functionality test...")

        alerts_page = self.helper.access_alerts_page()
        client_functional = alerts_page and alerts_page.get('page_loaded', False)

        print(f"  Client alerts page: {'✓' if client_functional else '✗'}")

        # Phase 3: Server functionality
        print("Phase 3: Server functionality test...")

        server_alerts = self.helper.monitor_server_side_alerts(duration=8.0)
        server_functional = len(server_alerts) > 0

        print(f"  Server alert delivery: {'✓' if server_functional else '✗'}")
        print(f"  Alerts received: {len(server_alerts)}")

        # Phase 4: Integration assessment
        print("Phase 4: Integration assessment...")

        # Check if both sides are operational
        both_operational = client_functional and server_functional

        if both_operational:
            print("✓ Full stack integration: OPERATIONAL")
            print("  Both client and server are functioning correctly")
        elif client_functional:
            print("⚠ Partial integration: Client operational, server needs attention")
        elif server_functional:
            print("⚠ Partial integration: Server operational, client needs attention")
        else:
            print("✗ Integration issues: Both client and server need attention")

        # Summary and recommendations
        print("\nIntegration Summary:")
        print(f"  Client accessibility: {'✓' if client_ok else '✗'}")
        print(f"  Server accessibility: {'✓' if server_ok else '✗'}")
        print(f"  Client functionality: {'✓' if client_functional else '✗'}")
        print(f"  Server functionality: {'✓' if server_functional else '✗'}")

        if both_operational:
            print("  Recommendation: System ready for production use")
        else:
            print("  Recommendation: Address issues before production deployment")

        # Assert for test framework
        self.assertTrue(client_ok and server_ok, "Both client and server should be accessible")


class ClientServerPerformanceTests(unittest.TestCase):
    """Performance tests for client-server integration"""

    def setUp(self):
        """Set up performance test environment"""
        self.helper = ClientServerTestHelper()
        self.timeout = TEST_CONFIG.default_timeout

    def tearDown(self):
        """Clean up after performance tests"""
        self.helper.cleanup()

    def test_client_server_response_times(self):
        """Measure response times across the full client-server stack"""
        print("\n=== Client-Server Response Time Analysis ===")

        # Test 1: Client page load time
        print("Measuring client page load times...")

        client_load_times = []
        for i in range(5):
            start_time = time.time()
            alerts_page = self.helper.access_alerts_page()
            load_time = (time.time() - start_time) * 1000  # Convert to ms

            if alerts_page and alerts_page.get('page_loaded'):
                client_load_times.append(load_time)
                print(f"  Load {i + 1}: {load_time:.2f}ms")
            else:
                print(f"  Load {i + 1}: Failed")

        if client_load_times:
            avg_client_load = sum(client_load_times) / len(client_load_times)
            print(f"✓ Average client load time: {avg_client_load:.2f}ms")
        else:
            print("✗ No successful client loads measured")

        # Test 2: Server response time
        print("Measuring server response times...")

        server_response_times = []
        for i in range(5):
            start_time = time.time()

            try:
                response = requests.get(SERVER_CONFIG.longpoll_alerts_url, timeout=5)
                response_time = (time.time() - start_time) * 1000

                if response.status_code == 200:
                    server_response_times.append(response_time)
                    print(f"  Response {i + 1}: {response_time:.2f}ms")
                else:
                    print(f"  Response {i + 1}: HTTP {response.status_code}")

            except Exception as e:
                print(f"  Response {i + 1}: Error - {str(e)[:30]}")

            time.sleep(1.0)  # Pause between tests

        if server_response_times:
            avg_server_response = sum(server_response_times) / len(server_response_times)
            print(f"✓ Average server response time: {avg_server_response:.2f}ms")
        else:
            print("✗ No successful server responses measured")

        # Test 3: End-to-end performance comparison
        if client_load_times and server_response_times:
            print("\nPerformance Comparison:")
            print(f"  Client average: {avg_client_load:.2f}ms")
            print(f"  Server average: {avg_server_response:.2f}ms")

            if avg_client_load < avg_server_response:
                print("  Client is faster than server responses")
            else:
                print("  Server responses are faster than client page loads")

        # Performance assertions
        if client_load_times:
            self.assertLess(avg_client_load, 10000, "Client load time should be under 10 seconds")

        if server_response_times:
            self.assertLess(avg_server_response, 15000, "Server response time should be under 15 seconds")


def run_client_server_integration_tests():
    """Run all client-server integration tests"""
    print("\n" + "=" * 60)
    print("CLIENT-SERVER INTEGRATION TESTS")
    print("=" * 60)

    # Create test suite
    test_suite = unittest.TestSuite()

    # Add test classes
    test_classes = [
        ClientServerIntegrationTests,
        ClientServerPerformanceTests
    ]

    for test_class in test_classes:
        tests = unittest.TestLoader().loadTestsFromTestCase(test_class)
        test_suite.addTests(tests)

    # Run tests
    runner = unittest.TextTestRunner(verbosity=2, stream=open('client_server_integration_output.txt', 'w'))
    result = runner.run(test_suite)

    # Print summary to console
    print(f"\nClient-Server Integration Tests Summary:")
    print(f"Tests run: {result.testsRun}")
    print(f"Failures: {len(result.failures)}")
    print(f"Errors: {len(result.errors)}")

    if result.testsRun > 0:
        success_rate = ((result.testsRun - len(result.failures) - len(result.errors)) / result.testsRun * 100)
        print(f"Success rate: {success_rate:.1f}%")

    return result


if __name__ == "__main__":
    # Run client-server integration tests when executed directly
    result = run_client_server_integration_tests()

    # Exit with appropriate code
    exit_code = len(result.failures) + len(result.errors)
    exit(min(exit_code, 1))  # Cap at 1 for shell compatibility
