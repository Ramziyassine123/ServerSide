# UNIFIED Performance Test Runner - Separates test environments
# File: ServerSide/unified_performance_runner.py

import json
import time
from datetime import datetime
from typing import Dict, List, Any
from concurrent.futures import ThreadPoolExecutor

# Import the real testers
from websocket_performance_test import test_websocket_performance
from firebase_performance_test import test_firebase_performance
from longpolling_performance_test import test_longpolling_performance


class UnifiedPerformanceRunner:
    """Unified runner for all performance tests with consistent metrics"""

    def __init__(self):
        self.results = {}
        self.start_time = None
        self.end_time = None

    def run_all_tests(self, technologies: List[str] = None) -> Dict[str, Any]:
        """Run performance tests for specified technologies"""
        if technologies is None:
            technologies = ['websocket', 'longpolling', 'firebase']

        print("=" * 80)
        print("UNIFIED PERFORMANCE TEST SUITE")
        print("=" * 80)
        print(f"Testing technologies: {', '.join(technologies)}")
        print(f"Start time: {datetime.now().isoformat()}")

        self.start_time = time.time()

        # Run tests for each technology
        for tech in technologies:
            print(f"\n{'='*20} Testing {tech.upper()} {'='*20}")

            try:
                if tech == 'websocket':
                    result = test_websocket_performance()
                elif tech == 'longpolling':
                    result = test_longpolling_performance()
                elif tech == 'firebase':
                    result = test_firebase_performance()
                else:
                    print(f"Unknown technology: {tech}")
                    continue

                self.results[tech] = result
                print(f"✓ {tech} testing completed")

            except Exception as e:
                print(f"✗ {tech} testing failed: {e}")
                self.results[tech] = {
                    'test_type': tech,
                    'success': False,
                    'error': str(e),
                    'timestamp': datetime.now().isoformat()
                }

        self.end_time = time.time()

        # Generate comprehensive comparison
        comparison = self.generate_technology_comparison()

        # Create final unified results
        unified_results = {
            'test_suite': 'unified_performance',
            'start_time': datetime.fromtimestamp(self.start_time).isoformat(),
            'end_time': datetime.fromtimestamp(self.end_time).isoformat(),
            'total_duration_seconds': self.end_time - self.start_time,
            'technologies_tested': technologies,
            'individual_results': self.results,
            'technology_comparison': comparison,
            'recommendations': self.generate_recommendations(comparison)
        }

        self.print_unified_summary(unified_results)
        return unified_results

    def generate_technology_comparison(self) -> Dict[str, Any]:
        """Generate fair comparison between technologies"""
        comparison = {
            'metrics': {},
            'rankings': {},
            'use_case_recommendations': {}
        }

        # Extract comparable metrics from each technology
        tech_metrics = {}

        for tech, result in self.results.items():
            if not result.get('success', True):
                continue

            metrics = {}

            if tech == 'websocket':
                # Extract WebSocket metrics
                if 'connection' in result:
                    metrics['connection_time_ms'] = result['connection'].get('connection_time_ms', 0)

                if 'latency' in result and result['latency'].get('success'):
                    metrics['message_latency_ms'] = result['latency'].get('avg_latency_ms', 0)
                    metrics['latency_success_rate'] = result['latency'].get('success_rate', 0)

                if 'throughput' in result and result['throughput'].get('success'):
                    metrics['throughput_msg_per_sec'] = result['throughput'].get('throughput_msg_per_sec', 0)

                metrics['persistent_connection'] = True
                metrics['protocol'] = 'WebSocket'

            elif tech == 'longpolling':
                # Extract Long Polling metrics
                metrics['connection_time_ms'] = 0  # No persistent connection

                if 'immediate_response' in result and result['immediate_response'].get('success'):
                    metrics['message_latency_ms'] = result['immediate_response'].get('avg_response_time_ms', 0)
                    metrics['latency_success_rate'] = result['immediate_response'].get('success_rate', 0)

                if 'concurrent_polling' in result and result['concurrent_polling'].get('success'):
                    metrics['throughput_msg_per_sec'] = result['concurrent_polling'].get('successful_requests_per_second', 0)

                metrics['persistent_connection'] = False
                metrics['protocol'] = 'HTTP'

                # Add long polling specific metrics
                if 'long_poll_timeout' in result and result['long_poll_timeout'].get('success'):
                    metrics['timeout_accuracy_sec'] = result['long_poll_timeout'].get('timeout_accuracy', 0)

            elif tech == 'firebase':
                # Extract Firebase metrics
                if 'token_registration' in result and result['token_registration'].get('success'):
                    metrics['connection_time_ms'] = result['token_registration'].get('avg_registration_time_ms', 0)
                    metrics['latency_success_rate'] = result['token_registration'].get('success_rate', 0)

                if 'notification_sending' in result and result['notification_sending'].get('success'):
                    metrics['message_latency_ms'] = result['notification_sending'].get('send_request_time_ms', 0)

                if 'end_to_end_latency' in result and result['end_to_end_latency'].get('success'):
                    metrics['throughput_msg_per_sec'] = 1000 / result['end_to_end_latency'].get('avg_latency_ms', 1000)

                metrics['persistent_connection'] = True  # Firebase maintains connection
                metrics['protocol'] = 'Firebase'

            tech_metrics[tech] = metrics

        comparison['metrics'] = tech_metrics

        # Generate rankings for key metrics
        metrics_to_rank = ['connection_time_ms', 'message_latency_ms', 'throughput_msg_per_sec']

        for metric in metrics_to_rank:
            values = {}
            for tech, metrics in tech_metrics.items():
                if metric in metrics and metrics[metric] > 0:
                    values[tech] = metrics[metric]

            if values:
                if metric in ['connection_time_ms', 'message_latency_ms']:
                    # Lower is better
                    sorted_techs = sorted(values.items(), key=lambda x: x[1])
                else:
                    # Higher is better
                    sorted_techs = sorted(values.items(), key=lambda x: x[1], reverse=True)

                comparison['rankings'][metric] = {
                    'best': sorted_techs[0][0] if sorted_techs else None,
                    'worst': sorted_techs[-1][0] if sorted_techs else None,
                    'ranking': [tech for tech, _ in sorted_techs]
                }

        # Generate use case recommendations
        comparison['use_case_recommendations'] = self.generate_use_case_recommendations(tech_metrics)

        return comparison

    def generate_use_case_recommendations(self, tech_metrics: Dict[str, Dict]) -> Dict[str, str]:
        """Generate use case recommendations based on performance characteristics"""
        recommendations = {}

        # Real-time applications (low latency priority)
        latencies = {tech: metrics.get('message_latency_ms', float('inf'))
                     for tech, metrics in tech_metrics.items()}
        best_latency_tech = min(latencies, key=latencies.get) if latencies else None

        if best_latency_tech and latencies[best_latency_tech] < 100:
            recommendations['real_time_applications'] = f"{best_latency_tech} - Best latency ({latencies[best_latency_tech]:.1f}ms)"

        # High throughput applications
        throughputs = {tech: metrics.get('throughput_msg_per_sec', 0)
                       for tech, metrics in tech_metrics.items()}
        best_throughput_tech = max(throughputs, key=throughputs.get) if throughputs else None

        if best_throughput_tech and throughputs[best_throughput_tech] > 5:
            recommendations['high_throughput_applications'] = f"{best_throughput_tech} - Best throughput ({throughputs[best_throughput_tech]:.1f} msg/s)"

        # Web applications (HTTP-friendly)
        if 'longpolling' in tech_metrics:
            recommendations['web_applications'] = "longpolling - HTTP-based, firewall-friendly, works with existing infrastructure"

        # Mobile applications (background notifications)
        if 'firebase' in tech_metrics:
            recommendations['mobile_applications'] = "firebase - Push notifications work in background, cross-platform"

        # Bidirectional communication
        if 'websocket' in tech_metrics:
            recommendations['bidirectional_communication'] = "websocket - Full duplex, low overhead, real-time chat/collaboration"

        return recommendations

    def generate_recommendations(self, comparison: Dict[str, Any]) -> List[str]:
        """Generate overall recommendations based on test results"""
        recommendations = []

        # Performance-based recommendations
        rankings = comparison.get('rankings', {})

        if 'message_latency_ms' in rankings:
            best_latency = rankings['message_latency_ms']['best']
            recommendations.append(f"For lowest latency: Use {best_latency}")

        if 'throughput_msg_per_sec' in rankings:
            best_throughput = rankings['throughput_msg_per_sec']['best']
            recommendations.append(f"For highest throughput: Use {best_throughput}")

        # Technology-specific recommendations
        metrics = comparison.get('metrics', {})

        for tech, tech_metrics in metrics.items():
            overall_rating = 'unknown'

            # Simple rating based on key metrics
            latency = tech_metrics.get('message_latency_ms', 0)
            success_rate = tech_metrics.get('latency_success_rate', 0)

            if latency < 100 and success_rate > 90:
                overall_rating = 'excellent'
            elif latency < 500 and success_rate > 80:
                overall_rating = 'good'
            elif latency < 1000 and success_rate > 70:
                overall_rating = 'acceptable'
            else:
                overall_rating = 'needs improvement'

            recommendations.append(f"{tech.title()} performance: {overall_rating}")

        return recommendations

    def print_unified_summary(self, results: Dict[str, Any]):
        """Print comprehensive unified summary"""
        print("\n" + "=" * 80)
        print("UNIFIED PERFORMANCE TEST RESULTS")
        print("=" * 80)

        print(f"\nTest Duration: {results['total_duration_seconds']:.2f} seconds")
        print(f"Technologies Tested: {', '.join(results['technologies_tested'])}")

        # Performance Summary Table
        print(f"\n{'Technology':<15} {'Connection':<12} {'Latency':<12} {'Throughput':<15} {'Success Rate':<12}")
        print("-" * 75)

        metrics = results['technology_comparison']['metrics']
        for tech, tech_metrics in metrics.items():
            conn_time = tech_metrics.get('connection_time_ms', 0)
            latency = tech_metrics.get('message_latency_ms', 0)
            throughput = tech_metrics.get('throughput_msg_per_sec', 0)
            success_rate = tech_metrics.get('latency_success_rate', 0)

            print(f"{tech.title():<15} {conn_time:<12.1f} {latency:<12.1f} {throughput:<15.2f} {success_rate:<12.1f}%")

        # Rankings
        rankings = results['technology_comparison']['rankings']
        print(f"\nPerformance Rankings:")

        for metric, ranking in rankings.items():
            metric_name = metric.replace('_', ' ').title()
            best = ranking['best']
            print(f"  {metric_name}: {best} (best)")

        # Use Case Recommendations
        use_cases = results['technology_comparison']['use_case_recommendations']
        print(f"\nUse Case Recommendations:")
        for use_case, recommendation in use_cases.items():
            print(f"  {use_case.replace('_', ' ').title()}: {recommendation}")

        # Overall Recommendations
        print(f"\nOverall Recommendations:")
        for rec in results['recommendations']:
            print(f"  • {rec}")

        print(f"\nTest completed at: {results['end_time']}")


def run_unified_performance_tests(technologies: List[str] = None) -> Dict[str, Any]:
    """Main entry point for unified performance testing"""
    runner = UnifiedPerformanceRunner()
    return runner.run_all_tests(technologies)


if __name__ == "__main__":
    # Run all tests
    results = run_unified_performance_tests()

    # Save results to file
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"unified_performance_results_{timestamp}.json"

    try:
        with open(filename, 'w') as f:
            json.dump(results, f, indent=2, default=str)
        print(f"\n✓ Results saved to {filename}")
    except Exception as e:
        print(f"✗ Failed to save results: {e}")
