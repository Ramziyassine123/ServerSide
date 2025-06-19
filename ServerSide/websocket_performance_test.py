#  WebSocket Performance Testing
# File: ServerSide/websocket_performance_test.py

import json
import time
import threading
import websocket
import uuid
from datetime import datetime
from typing import Dict, List, Any, Optional


class RealWebSocketTester:
    """Real WebSocket performance testing - no simulated values"""

    def __init__(self, url: str, timeout: float = 30.0):
        self.url = url
        self.timeout = timeout
        self.ws = None
        self.connected = False
        self.connection_time = 0
        self.message_times = {}  # Track message send times by ID
        self.received_messages = []
        self.latencies = []
        self.errors = []
        self.lock = threading.Lock()

    def measure_connection_performance(self) -> Dict[str, Any]:
        """Measure real WebSocket connection establishment time"""
        start_time = time.time()

        try:
            # Measure actual connection time
            self.ws = websocket.create_connection(self.url, timeout=self.timeout)
            self.connection_time = (time.time() - start_time) * 1000  # ms
            self.connected = True

            print(f"✓ WebSocket connected in {self.connection_time:.2f}ms")
            return {
                'success': True,
                'connection_time_ms': self.connection_time,
                'url': self.url
            }

        except Exception as e:
            self.connection_time = (time.time() - start_time) * 1000
            self.errors.append(f"Connection failed: {str(e)}")
            print(f"✗ WebSocket connection failed in {self.connection_time:.2f}ms: {e}")
            return {
                'success': False,
                'connection_time_ms': self.connection_time,
                'error': str(e)
            }

    def measure_message_latency(self, num_messages: int = 10) -> Dict[str, Any]:
        """Measure real message round-trip latency"""
        if not self.connected:
            return {'error': 'Not connected'}

        print(f"Measuring message latency for {num_messages} messages...")

        # Set up message receiver in separate thread
        self.ws.settimeout(2.0)  # 2 second timeout per message

        successful_messages = 0
        failed_messages = 0

        for i in range(num_messages):
            message_id = f"latency_test_{uuid.uuid4()}"
            send_time = time.time()

            try:
                # Send message with timestamp and unique ID
                test_message = {
                    'type': 'latency_test',
                    'message_id': message_id,
                    'send_time': send_time,
                    'sequence': i + 1
                }

                self.ws.send(json.dumps(test_message))

                # Try to receive response (server should echo or respond)
                response = self.ws.recv()
                receive_time = time.time()

                # Calculate real latency
                latency_ms = (receive_time - send_time) * 1000

                with self.lock:
                    self.latencies.append(latency_ms)
                    self.received_messages.append({
                        'message_id': message_id,
                        'latency_ms': latency_ms,
                        'sequence': i + 1
                    })

                successful_messages += 1
                print(f"  Message {i+1}: {latency_ms:.2f}ms")

            except websocket.WebSocketTimeoutException:
                failed_messages += 1
                print(f"  Message {i+1}: Timeout")

            except Exception as e:
                failed_messages += 1
                self.errors.append(f"Message {i+1} error: {str(e)}")
                print(f"  Message {i+1}: Error - {e}")

            # Small delay between messages to avoid overwhelming
            time.sleep(0.1)

        # Calculate statistics
        if self.latencies:
            avg_latency = sum(self.latencies) / len(self.latencies)
            min_latency = min(self.latencies)
            max_latency = max(self.latencies)

            return {
                'success': True,
                'total_messages': num_messages,
                'successful_messages': successful_messages,
                'failed_messages': failed_messages,
                'avg_latency_ms': avg_latency,
                'min_latency_ms': min_latency,
                'max_latency_ms': max_latency,
                'success_rate': (successful_messages / num_messages) * 100,
                'all_latencies': self.latencies
            }
        else:
            return {
                'success': False,
                'error': 'No successful messages',
                'total_messages': num_messages,
                'failed_messages': failed_messages
            }

    def measure_throughput(self, duration_seconds: int = 30) -> Dict[str, Any]:
        """Measure real WebSocket message throughput"""
        if not self.connected:
            return {'error': 'Not connected'}

        print(f"Measuring throughput for {duration_seconds} seconds...")

        start_time = time.time()
        end_time = start_time + duration_seconds
        messages_sent = 0
        messages_received = 0

        # Start alert sequence to get continuous messages
        try:
            start_command = {
                'type': 'start_alerts',
                'test_id': f'throughput_test_{int(time.time())}',
                'timestamp': start_time
            }
            self.ws.send(json.dumps(start_command))
        except Exception as e:
            return {'error': f'Failed to start alert sequence: {e}'}

        # Count messages received during test period
        self.ws.settimeout(1.0)

        while time.time() < end_time:
            try:
                message = self.ws.recv()
                data = json.loads(message)

                if data.get('type') == 'alert':
                    messages_received += 1

                    if messages_received % 10 == 0:
                        print(f"  Received {messages_received} messages...")

            except websocket.WebSocketTimeoutException:
                # Timeout is expected - continue
                continue
            except Exception as e:
                self.errors.append(f"Throughput test error: {str(e)}")
                break

        # Stop alert sequence
        try:
            stop_command = {'type': 'stop_alerts'}
            self.ws.send(json.dumps(stop_command))
        except:
            pass

        actual_duration = time.time() - start_time
        throughput_msg_per_sec = messages_received / actual_duration if actual_duration > 0 else 0

        return {
            'success': True,
            'duration_seconds': actual_duration,
            'messages_received': messages_received,
            'throughput_msg_per_sec': throughput_msg_per_sec,
            'avg_interval_ms': (actual_duration * 1000) / messages_received if messages_received > 0 else 0
        }

    def run_comprehensive_test(self) -> Dict[str, Any]:
        """Run comprehensive WebSocket performance test"""
        print("\n=== WebSocket Comprehensive Performance Test ===")

        results = {
            'test_type': 'websocket',
            'timestamp': datetime.now().isoformat(),
            'url': self.url
        }

        # 1. Connection Performance
        print("\n1. Testing connection performance...")
        connection_result = self.measure_connection_performance()
        results['connection'] = connection_result

        if not connection_result['success']:
            return results

        # 2. Message Latency
        print("\n2. Testing message latency...")
        latency_result = self.measure_message_latency(10)
        results['latency'] = latency_result

        # 3. Throughput
        print("\n3. Testing throughput...")
        throughput_result = self.measure_throughput(20)
        results['throughput'] = throughput_result

        # 4. Overall Assessment
        if latency_result.get('success') and throughput_result.get('success'):
            results['overall'] = {
                'connection_time_ms': connection_result['connection_time_ms'],
                'avg_latency_ms': latency_result['avg_latency_ms'],
                'throughput_msg_per_sec': throughput_result['throughput_msg_per_sec'],
                'success_rate': latency_result['success_rate'],
                'assessment': self._assess_performance(connection_result, latency_result, throughput_result)
            }

        self.disconnect()
        return results

    def _assess_performance(self, connection, latency, throughput) -> str:
        """Assess WebSocket performance quality"""
        conn_time = connection['connection_time_ms']
        avg_latency = latency['avg_latency_ms']
        msg_per_sec = throughput['throughput_msg_per_sec']
        success_rate = latency['success_rate']

        if conn_time < 100 and avg_latency < 50 and msg_per_sec > 10 and success_rate > 95:
            return "Excellent WebSocket performance"
        elif conn_time < 500 and avg_latency < 200 and msg_per_sec > 5 and success_rate > 90:
            return "Good WebSocket performance"
        elif conn_time < 1000 and avg_latency < 1000 and msg_per_sec > 1 and success_rate > 80:
            return "Acceptable WebSocket performance"
        else:
            return "Poor WebSocket performance - investigate network/server issues"

    def disconnect(self):
        """Close WebSocket connection"""
        if self.ws:
            try:
                self.ws.close()
            except:
                pass
        self.connected = False


# Test runner function
def test_websocket_performance() -> Dict[str, Any]:
    """Run WebSocket performance test and return results"""
    tester = RealWebSocketTester('ws://localhost:8001/ws/alerts/')
    return tester.run_comprehensive_test()


if __name__ == "__main__":
    # Run test directly
    results = test_websocket_performance()

    print(f"\n=== WebSocket Performance Test Results ===")
    print(f"Connection Time: {results.get('connection', {}).get('connection_time_ms', 'N/A')}ms")

    if 'latency' in results and results['latency'].get('success'):
        lat = results['latency']
        print(f"Message Latency: {lat['avg_latency_ms']:.2f}ms avg ({lat['min_latency_ms']:.2f}-{lat['max_latency_ms']:.2f}ms)")

    if 'throughput' in results and results['throughput'].get('success'):
        thr = results['throughput']
        print(f"Throughput: {thr['throughput_msg_per_sec']:.2f} messages/second")

    if 'overall' in results:
        print(f"Assessment: {results['overall']['assessment']}")
