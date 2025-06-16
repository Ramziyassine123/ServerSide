#!/usr/bin/env python3
"""
Master Test Runner - Comprehensive Alert System Testing Suite
Orchestrates all test categories with configuration options and detailed reporting
"""

import sys
import os
import time
import argparse
import json
from datetime import datetime
from typing import Dict, List, Any, Optional
import logging

# Add current directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_config import SERVER_CONFIG, TEST_CONFIG, validate_configuration
from test_utils import TestSuiteRunner, TestReporter

# Import test modules
try:
    from test_websocket_core import run_websocket_tests
    from test_longpolling_core import run_longpolling_tests
    from test_firebase_core import run_firebase_tests
    from test_dual_delivery import run_dual_delivery_tests
    from test_client_server_integration import run_client_server_integration_tests
except ImportError as e:
    print(f"Error importing test modules: {e}")
    print("Make sure all test files are in the same directory")
    sys.exit(1)


class AlertSystemTestRunner:
    """Master test runner for the complete alert system test suite"""

    def __init__(self):
        self.start_time = None
        self.end_time = None
        self.test_results = {}
        self.configuration_valid = False

        # Configure logging
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler('test_execution.log'),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger(__name__)

    def validate_test_environment(self) -> bool:
        """Validate test environment and configuration"""
        print("=" * 60)
        print("ALERT SYSTEM TEST SUITE - ENVIRONMENT VALIDATION")
        print("=" * 60)

        try:
            config_validation = validate_configuration()

            # Check server URLs
            print("\nServer Configuration Validation:")
            server_valid = True
            for url_name, is_valid in config_validation['server_config'].items():
                status = "✓" if is_valid else "✗"
                print(f"  {status} {url_name}")
                if not is_valid:
                    server_valid = False

            # Check test data
            print(f"\nTest Data Configuration:")
            test_data = config_validation['test_data_samples']
            for data_type, count in test_data.items():
                print(f"  • {data_type}: {count} items")

            # Test environment info
            print(f"\nEnvironment Information:")
            env_info = config_validation['environment']
            print(f"  • OS: {env_info['os']}")
            print(f"  • Python: {env_info['python_version'].split()[0]}")
            print(f"  • Working Directory: {env_info['working_directory']}")

            # Test parameters
            print(f"\nTest Parameters:")
            print(f"  • Default timeout: {TEST_CONFIG.default_timeout}s")
            print(f"  • Max concurrent clients: {TEST_CONFIG.max_concurrent_clients}")
            print(f"  • Stress test duration: {TEST_CONFIG.stress_test_duration}s")

            self.configuration_valid = server_valid

            if server_valid:
                print("\n✓ Environment validation PASSED")
                return True
            else:
                print("\n✗ Environment validation FAILED - Check server URLs")
                return False

        except Exception as e:
            print(f"\n✗ Environment validation ERROR: {e}")
            return False

    def check_server_connectivity(self) -> Dict[str, bool]:
        """Check connectivity to all test servers"""
        print("\n" + "=" * 40)
        print("SERVER CONNECTIVITY CHECK")
        print("=" * 40)

        connectivity_results = {}

        # Test WebSocket connectivity
        print("Testing WebSocket server...")
        try:
            import websocket
            ws = websocket.create_connection(SERVER_CONFIG.websocket_url, timeout=5)
            ws.close()
            connectivity_results['websocket'] = True
            print("✓ WebSocket server: Connected")
        except Exception as e:
            connectivity_results['websocket'] = False
            print(f"✗ WebSocket server: {str(e)[:50]}")

        # Test Long Polling connectivity
        print("Testing Long Polling server...")
        try:
            import requests
            response = requests.get(SERVER_CONFIG.longpoll_alerts_url, timeout=5)
            connectivity_results['longpolling'] = response.status_code in [200, 404, 500]
            status = "Connected" if connectivity_results['longpolling'] else f"Status {response.status_code}"
            print(f"✓ Long Polling server: {status}")
        except Exception as e:
            connectivity_results['longpolling'] = False
            print(f"✗ Long Polling server: {str(e)[:50]}")

        # Test Firebase connectivity
        print("Testing Firebase server...")
        try:
            import requests
            response = requests.get(SERVER_CONFIG.push_stats_url, timeout=5)
            connectivity_results['firebase'] = response.status_code in [200, 404, 405, 500]
            status = "Connected" if connectivity_results['firebase'] else f"Status {response.status_code}"
            print(f"✓ Firebase server: {status}")
        except Exception as e:
            connectivity_results['firebase'] = False
            print(f"✗ Firebase server: {str(e)[:50]}")

        # Summary
        connected_servers = sum(connectivity_results.values())
        total_servers = len(connectivity_results)

        print(f"\nConnectivity Summary: {connected_servers}/{total_servers} servers accessible")

        return connectivity_results

    def run_test_category(self, category: str, test_function) -> Dict[str, Any]:
        """Run a specific test category"""
        print(f"\n" + "=" * 80)
        print(f"RUNNING: {category.upper()} TESTS")
        print("=" * 80)

        category_start = time.time()

        try:
            self.logger.info(f"Starting {category} tests")
            result = test_function()

            execution_time = time.time() - category_start

            # Analyze test result
            if hasattr(result, 'testsRun'):
                tests_run = result.testsRun
                failures = len(result.failures)
                errors = len(result.errors)
                success_rate = ((tests_run - failures - errors) / tests_run * 100) if tests_run > 0 else 0
            else:
                tests_run = 0
                failures = 1
                errors = 0
                success_rate = 0

            category_result = {
                'status': 'completed',
                'execution_time': execution_time,
                'tests_run': tests_run,
                'failures': failures,
                'errors': errors,
                'success_rate': success_rate,
                'raw_result': result
            }

            self.logger.info(f"Completed {category} tests: {tests_run} tests, {success_rate:.1f}% success rate")

            return category_result

        except Exception as e:
            execution_time = time.time() - category_start
            self.logger.error(f"Failed {category} tests: {e}")

            return {
                'status': 'failed',
                'execution_time': execution_time,
                'error': str(e),
                'tests_run': 0,
                'failures': 0,
                'errors': 1,
                'success_rate': 0
            }

    def run_all_tests(self, categories: Optional[List[str]] = None) -> Dict[str, Any]:
        """Run all test categories or specified ones"""

        # Available test categories
        available_tests = {
            'websocket': {
                'name': 'WebSocket Core Tests',
                'function': run_websocket_tests,
                'description': 'WebSocket protocol functionality, performance, and stress tests'
            },
            'longpolling': {
                'name': 'Long Polling Core Tests',
                'function': run_longpolling_tests,
                'description': 'HTTP Long Polling functionality, performance, and reliability tests'
            },
            'firebase': {
                'name': 'Firebase Push Notification Tests',
                'function': run_firebase_tests,
                'description': 'Firebase push notification registration, sending, and error handling tests'
            },
            'integration': {
                'name': 'Dual Technology Integration Tests',
                'function': run_dual_delivery_tests,
                'description': 'Tests combining two technologies for failover, load distribution, and comparison'
            },
            'client_server': {
                'name': 'Client-Server Integration Tests',
                'function': run_client_server_integration_tests,
                'description': 'Full stack testing through both Django projects (my_alert_app → ServerSide)'
            }
        }

        # Determine which tests to run
        if categories is None:
            categories = list(available_tests.keys())

        # Validate requested categories
        invalid_categories = [cat for cat in categories if cat not in available_tests]
        if invalid_categories:
            print(f"Invalid test categories: {invalid_categories}")
            print(f"Available categories: {list(available_tests.keys())}")
            return {'error': 'Invalid test categories specified'}

        self.start_time = datetime.now()
        print(f"\nStarting comprehensive test execution at {self.start_time}")
        print(f"Test categories: {', '.join(categories)}")

        # Run each test category
        for category in categories:
            test_info = available_tests[category]
            print(f"\n{test_info['description']}")

            category_result = self.run_test_category(category, test_info['function'])
            self.test_results[category] = category_result

            # Print immediate summary
            if category_result['status'] == 'completed':
                print(f"\n{test_info['name']} Summary:")
                print(f"  Tests run: {category_result['tests_run']}")
                print(f"  Success rate: {category_result['success_rate']:.1f}%")
                print(f"  Execution time: {category_result['execution_time']:.2f}s")
            else:
                print(f"\n{test_info['name']} FAILED: {category_result.get('error', 'Unknown error')}")

        self.end_time = datetime.now()

        # Generate comprehensive summary
        summary = self.generate_final_summary()

        return summary

    def generate_final_summary(self) -> Dict[str, Any]:
        """Generate comprehensive final test summary"""

        if not self.start_time or not self.end_time:
            return {'error': 'Test execution not completed'}

        total_duration = (self.end_time - self.start_time).total_seconds()

        # Aggregate statistics
        total_tests = sum(result['tests_run'] for result in self.test_results.values())
        total_failures = sum(result['failures'] for result in self.test_results.values())
        total_errors = sum(result['errors'] for result in self.test_results.values())

        overall_success_rate = (
                    (total_tests - total_failures - total_errors) / total_tests * 100) if total_tests > 0 else 0

        # Category-wise analysis
        successful_categories = sum(1 for result in self.test_results.values()
                                    if result['status'] == 'completed' and result['success_rate'] > 50)

        summary = {
            'execution_summary': {
                'start_time': self.start_time.isoformat(),
                'end_time': self.end_time.isoformat(),
                'total_duration': total_duration,
                'categories_executed': len(self.test_results),
                'successful_categories': successful_categories
            },
            'test_statistics': {
                'total_tests': total_tests,
                'total_failures': total_failures,
                'total_errors': total_errors,
                'overall_success_rate': overall_success_rate
            },
            'category_results': self.test_results,
            'recommendations': self.generate_recommendations()
        }

        # Print final summary
        self.print_final_summary(summary)

        return summary

    def generate_recommendations(self) -> Dict[str, str]:
        """Generate technology recommendations based on test results"""
        recommendations = {}

        # Analyze which technologies performed best
        technology_performance = {}

        for category, result in self.test_results.items():
            if result['status'] == 'completed' and result['success_rate'] > 0:
                technology_performance[category] = result['success_rate']

        # Generate use-case recommendations
        if 'websocket' in technology_performance and technology_performance['websocket'] > 70:
            recommendations[
                'real_time_applications'] = 'WebSocket - Excellent performance for real-time bidirectional communication'

        if 'longpolling' in technology_performance and technology_performance['longpolling'] > 70:
            recommendations['web_applications'] = 'Long Polling - Reliable for web dashboards and periodic updates'

        if 'firebase' in technology_performance and technology_performance['firebase'] > 70:
            recommendations['mobile_applications'] = 'Firebase Push - Optimal for mobile and background notifications'

        if 'integration' in technology_performance and technology_performance['integration'] > 50:
            recommendations[
                'hybrid_systems'] = 'Combined Technologies - Use multiple technologies for redundancy and optimal coverage'

        # Fallback recommendations
        if not recommendations:
            if technology_performance:
                best_tech = max(technology_performance, key=technology_performance.get)
                recommendations[
                    'general_use'] = f'{best_tech.title()} - Best performing technology in current test environment'
            else:
                recommendations[
                    'troubleshooting'] = 'Review server connectivity and configuration - no technologies performed optimally'

        return recommendations

    def print_final_summary(self, summary: Dict[str, Any]):
        """Print formatted final summary"""
        print("\n" + "=" * 80)
        print("COMPREHENSIVE TEST EXECUTION SUMMARY")
        print("=" * 80)

        exec_summary = summary['execution_summary']
        test_stats = summary['test_statistics']

        print(f"\nExecution Overview:")
        print(f"  Start Time: {exec_summary['start_time']}")
        print(f"  End Time: {exec_summary['end_time']}")
        print(f"  Total Duration: {exec_summary['total_duration']:.2f} seconds")
        print(f"  Categories Executed: {exec_summary['categories_executed']}")
        print(f"  Successful Categories: {exec_summary['successful_categories']}")

        print(f"\nOverall Test Statistics:")
        print(f"  Total Tests Run: {test_stats['total_tests']}")
        print(f"  Total Failures: {test_stats['total_failures']}")
        print(f"  Total Errors: {test_stats['total_errors']}")
        print(f"  Overall Success Rate: {test_stats['overall_success_rate']:.1f}%")

        print(f"\nCategory-wise Results:")
        print(f"{'Category':<15} {'Status':<12} {'Tests':<8} {'Success Rate':<13} {'Duration':<10}")
        print("-" * 65)

        for category, result in summary['category_results'].items():
            status = result['status'].title()
            tests = result['tests_run']
            success_rate = f"{result['success_rate']:.1f}%"
            duration = f"{result['execution_time']:.1f}s"

            print(f"{category.title():<15} {status:<12} {tests:<8} {success_rate:<13} {duration:<10}")

        print(f"\nTechnology Recommendations:")
        recommendations = summary['recommendations']
        if recommendations:
            for use_case, recommendation in recommendations.items():
                print(f"  • {use_case.replace('_', ' ').title()}: {recommendation}")
        else:
            print("  • No specific recommendations available based on test results")

        # Performance insights
        print(f"\nPerformance Insights:")
        best_category = None
        best_success_rate = 0

        for category, result in summary['category_results'].items():
            if result['status'] == 'completed' and result['success_rate'] > best_success_rate:
                best_success_rate = result['success_rate']
                best_category = category

        if best_category:
            print(f"  • Best Performing Technology: {best_category.title()} ({best_success_rate:.1f}% success rate)")

        fastest_category = min(summary['category_results'].items(),
                               key=lambda x: x[1]['execution_time'],
                               default=(None, {'execution_time': 0}))
        if fastest_category[0]:
            print(
                f"  • Fastest Test Execution: {fastest_category[0].title()} ({fastest_category[1]['execution_time']:.1f}s)")

        # Next steps
        print(f"\nNext Steps:")
        if test_stats['overall_success_rate'] > 80:
            print("  • Excellent results! All technologies are production-ready")
            print("  • Consider implementing the recommended technology combinations")
        elif test_stats['overall_success_rate'] > 60:
            print("  • Good results with some areas for improvement")
            print("  • Review failed tests and address any configuration issues")
        elif test_stats['overall_success_rate'] > 30:
            print("  • Mixed results - investigate server connectivity and configuration")
            print("  • Focus on the best-performing technologies for your use case")
        else:
            print("  • Low success rate - check server setup and network connectivity")
            print("  • Verify all services are running and properly configured")

    def export_results(self, summary: Dict[str, Any], export_format: str = 'json'):
        """Export test results to file"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        if export_format == 'json':
            filename = f"alert_test_results_{timestamp}.json"
            try:
                with open(filename, 'w') as f:
                    json.dump(summary, f, indent=2, default=str)
                print(f"\n✓ Results exported to {filename}")
            except Exception as e:
                print(f"✗ Failed to export JSON: {e}")

        elif export_format == 'csv':
            filename = f"alert_test_summary_{timestamp}.csv"
            try:
                import csv
                with open(filename, 'w', newline='') as f:
                    writer = csv.writer(f)

                    # Write header
                    writer.writerow(
                        ['Category', 'Status', 'Tests_Run', 'Failures', 'Errors', 'Success_Rate', 'Duration'])

                    # Write data
                    for category, result in summary['category_results'].items():
                        writer.writerow([
                            category,
                            result['status'],
                            result['tests_run'],
                            result['failures'],
                            result['errors'],
                            f"{result['success_rate']:.1f}",
                            f"{result['execution_time']:.2f}"
                        ])

                print(f"✓ Summary exported to {filename}")
            except Exception as e:
                print(f"✗ Failed to export CSV: {e}")

        # Always create a simple text summary
        text_filename = f"alert_test_summary_{timestamp}.txt"
        try:
            with open(text_filename, 'w') as f:
                f.write("Alert System Test Results Summary\n")
                f.write("=" * 40 + "\n\n")
                f.write(
                    f"Execution Time: {summary['execution_summary']['start_time']} to {summary['execution_summary']['end_time']}\n")
                f.write(f"Total Duration: {summary['execution_summary']['total_duration']:.2f} seconds\n")
                f.write(f"Overall Success Rate: {summary['test_statistics']['overall_success_rate']:.1f}%\n\n")

                f.write("Category Results:\n")
                for category, result in summary['category_results'].items():
                    f.write(f"  {category.title()}: {result['success_rate']:.1f}% ({result['tests_run']} tests)\n")

                f.write("\nRecommendations:\n")
                for use_case, rec in summary['recommendations'].items():
                    f.write(f"  {use_case}: {rec}\n")

            print(f"✓ Text summary exported to {text_filename}")
        except Exception as e:
            print(f"✗ Failed to export text summary: {e}")


def main():
    """Main entry point with command line argument parsing"""
    parser = argparse.ArgumentParser(
        description='Comprehensive Alert System Test Suite',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python run_all_tests.py                           # Run all tests
  python run_all_tests.py --categories websocket longpolling  # Run specific tests
  python run_all_tests.py --quick                   # Run quick validation
  python run_all_tests.py --export json             # Export results to JSON
  python run_all_tests.py --skip-connectivity       # Skip connectivity check
        """
    )

    parser.add_argument(
        '--categories',
        nargs='+',
        choices=['websocket', 'longpolling', 'firebase', 'integration', 'client_server'],
        help='Specific test categories to run'
    )

    parser.add_argument(
        '--quick',
        action='store_true',
        help='Run quick validation tests only'
    )

    parser.add_argument(
        '--skip-connectivity',
        action='store_true',
        help='Skip server connectivity check'
    )

    parser.add_argument(
        '--export',
        choices=['json', 'csv', 'both'],
        default='json',
        help='Export format for test results'
    )

    parser.add_argument(
        '--verbose',
        action='store_true',
        help='Enable verbose output'
    )

    parser.add_argument(
        '--list-categories',
        action='store_true',
        help='List available test categories and exit'
    )

    args = parser.parse_args()

    # List categories if requested
    if args.list_categories:
        print("Available test categories:")
        print("  websocket     - WebSocket protocol tests (connection, messaging, stress)")
        print("  longpolling   - HTTP Long Polling tests (polling, timeouts, performance)")
        print("  firebase      - Firebase Push Notification tests (registration, sending)")
        print("  integration   - Dual technology integration tests (failover, load distribution)")
        print("  client_server - Full stack tests through both Django projects")
        return

    # Initialize test runner
    test_runner = AlertSystemTestRunner()

    # Print header
    print("""
    ╔══════════════════════════════════════════════════════════════════════╗
    ║                Alert Technologies Test Suite                         ║
    ║          Comprehensive Testing for WebSocket, Long Polling,         ║
    ║                    and Push Notification Systems                     ║
    ╚══════════════════════════════════════════════════════════════════════╝
    """)

    # Configure verbose logging
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    # Environment validation
    if not test_runner.validate_test_environment():
        print("\n✗ Environment validation failed. Please check configuration.")
        sys.exit(1)

    # Server connectivity check
    if not args.skip_connectivity:
        connectivity = test_runner.check_server_connectivity()
        if not any(connectivity.values()):
            print("\n✗ No servers are accessible. Please start the servers and try again.")
            sys.exit(1)
        elif sum(connectivity.values()) < len(connectivity):
            print("\n⚠ Some servers are not accessible. Tests may be limited.")
            response = input("Continue anyway? (y/N): ")
            if response.lower() != 'y':
                sys.exit(1)

    # Determine test categories
    if args.quick:
        # Quick validation - just basic tests from each category
        categories = ['websocket', 'longpolling', 'firebase']
        print("\n🚀 Running QUICK validation tests...")
    elif args.categories:
        categories = args.categories
        print(f"\n🚀 Running specified categories: {', '.join(categories)}")
    else:
        categories = None  # Run all tests
        print("\n🚀 Running COMPREHENSIVE test suite...")

    # Run tests
    try:
        summary = test_runner.run_all_tests(categories)

        if 'error' in summary:
            print(f"\n✗ Test execution failed: {summary['error']}")
            sys.exit(1)

        # Export results
        if args.export == 'both':
            test_runner.export_results(summary, 'json')
            test_runner.export_results(summary, 'csv')
        else:
            test_runner.export_results(summary, args.export)

        # Determine exit code based on results
        overall_success_rate = summary['test_statistics']['overall_success_rate']

        if overall_success_rate >= 80:
            print(f"\n🎉 Excellent! Overall success rate: {overall_success_rate:.1f}%")
            sys.exit(0)
        elif overall_success_rate >= 60:
            print(f"\n✅ Good results. Overall success rate: {overall_success_rate:.1f}%")
            sys.exit(0)
        elif overall_success_rate >= 30:
            print(f"\n⚠ Mixed results. Overall success rate: {overall_success_rate:.1f}%")
            sys.exit(1)
        else:
            print(f"\n❌ Low success rate: {overall_success_rate:.1f}%. Please check configuration.")
            sys.exit(2)

    except KeyboardInterrupt:
        print("\n\n⚠ Test execution interrupted by user")
        sys.exit(130)

    except Exception as e:
        print(f"\n✗ Unexpected error during test execution: {e}")
        if args.verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()
