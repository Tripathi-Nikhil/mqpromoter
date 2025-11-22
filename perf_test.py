#!/usr/bin/env python3
"""Performance testing script for MQ Promoter."""

import requests
import time
import json
import yaml
import statistics
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
import argparse

BASE_URL = "http://localhost:4567"
SESSION = requests.Session()

# Test YAML configurations
SMALL_YAML = """
QM1:
  QUEUES:
    - TYPE: QLOCAL
      NAME: PERF.TEST.QUEUE.001
      STATE: present
      MAXDEPTH: 5000
"""

MEDIUM_YAML = """
QM1:
  QUEUES:
    - TYPE: QLOCAL
      NAME: PERF.TEST.QUEUE.{i:03d}
      STATE: present
      MAXDEPTH: 5000
      DESCR: "Performance test queue"
  AUTHREC:
    - profile: PERF.TEST.QUEUE.{i:03d}
      type: queue
      group: mqusers
      auths: [BROWSE, GET, PUT, INQ]
"""

LARGE_YAML_TEMPLATE = """
QM{qm}:
  QUEUES:
{queues}
  SUBSCRIPTIONS:
{subs}
  AUTHREC:
{authrec}
"""

def login(username="neha", password="neha123"):
    """Login and get session."""
    resp = SESSION.post(f"{BASE_URL}/login", data={"username": username, "password": password}, allow_redirects=False)
    return resp.status_code in [200, 302]

def validate_yaml(yaml_content):
    """Validate YAML configuration."""
    start = time.time()
    resp = SESSION.post(f"{BASE_URL}/api/validate", data=yaml_content.encode('utf-8'), headers={"Content-Type": "text/plain"})
    duration = time.time() - start
    try:
        response_data = resp.json() if resp.status_code == 200 else None
    except:
        response_data = None
    return {"status": resp.status_code, "duration": duration, "response": response_data}

def implement_mqsc(mqsc_commands):
    """Implement MQSC commands."""
    start = time.time()
    resp = SESSION.post(f"{BASE_URL}/api/implement", json={"mqsc_commands": mqsc_commands})
    duration = time.time() - start
    try:
        response_data = resp.json() if resp.status_code == 200 else None
    except:
        response_data = None
    return {"status": resp.status_code, "duration": duration, "response": response_data}

def generate_large_yaml(num_queues=50, num_qms=2):
    """Generate large YAML for stress testing."""
    result = {}
    for qm in range(1, num_qms + 1):
        queues = []
        subs = []
        authrec = []
        
        for i in range(num_queues):
            queues.append(f"    - TYPE: QLOCAL\n      NAME: PERF.Q{qm}.{i:04d}\n      STATE: present\n      MAXDEPTH: 10000")
            subs.append(f"    - TYPE: SUBSCRIPTION\n      NAME: PERF.SUB{qm}.{i:04d}\n      STATE: present\n      TOPICSTR: perf/test/{i}\n      DEST: PERF.Q{qm}.{i:04d}")
            authrec.append(f"    - profile: PERF.Q{qm}.{i:04d}\n      type: queue\n      group: mqusers\n      auths: [GET, PUT]")
        
        result[f"QM{qm}"] = {
            "QUEUES": "\n".join(queues),
            "SUBSCRIPTIONS": "\n".join(subs),
            "AUTHREC": "\n".join(authrec)
        }
    
    yaml_parts = []
    for qm, content in result.items():
        yaml_parts.append(f"{qm}:\n  QUEUES:\n{content['QUEUES']}\n  SUBSCRIPTIONS:\n{content['SUBSCRIPTIONS']}\n  AUTHREC:\n{content['AUTHREC']}")
    
    return "\n".join(yaml_parts)

def run_concurrent_requests(func, args_list, max_workers=10):
    """Run requests concurrently."""
    results = []
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(func, *args): args for args in args_list}
        for future in as_completed(futures):
            try:
                results.append(future.result())
            except Exception as e:
                results.append({"error": str(e)})
    return results

def test_validate_performance(num_requests=10, yaml_size="small"):
    """Test validation endpoint performance."""
    print(f"\n=== Validate Performance Test ({yaml_size}, {num_requests} requests) ===")
    
    if yaml_size == "small":
        yaml_content = SMALL_YAML
    elif yaml_size == "medium":
        yaml_content = MEDIUM_YAML.format(i=1)
    else:
        yaml_content = generate_large_yaml(50, 2)
    
    results = []
    for i in range(num_requests):
        result = validate_yaml(yaml_content)
        results.append(result)
        print(f"Request {i+1}: {result['status']} - {result['duration']:.3f}s")
    
    durations = [r['duration'] for r in results if 'duration' in r]
    print(f"\nResults:")
    print(f"  Total: {len(results)}")
    print(f"  Success: {sum(1 for r in results if r['status'] == 200)}")
    print(f"  Avg: {statistics.mean(durations):.3f}s")
    print(f"  Min: {min(durations):.3f}s")
    print(f"  Max: {max(durations):.3f}s")
    print(f"  P95: {statistics.quantiles(durations, n=20)[18]:.3f}s")
    
    return results

def test_concurrent_validate(num_concurrent=5, yaml_size="small"):
    """Test concurrent validation requests."""
    print(f"\n=== Concurrent Validate Test ({num_concurrent} concurrent) ===")
    
    if yaml_size == "small":
        yaml_content = SMALL_YAML
    else:
        yaml_content = generate_large_yaml(20, 1)
    
    args_list = [(yaml_content,) for _ in range(num_concurrent)]
    
    start = time.time()
    results = run_concurrent_requests(validate_yaml, args_list, max_workers=num_concurrent)
    total_time = time.time() - start
    
    durations = [r['duration'] for r in results if 'duration' in r]
    print(f"\nResults:")
    print(f"  Total time: {total_time:.3f}s")
    print(f"  Requests: {len(results)}")
    print(f"  Success: {sum(1 for r in results if r.get('status') == 200)}")
    print(f"  Throughput: {len(results)/total_time:.2f} req/s")
    print(f"  Avg latency: {statistics.mean(durations):.3f}s")
    
    return results

def test_stress(duration_seconds=60, requests_per_second=5):
    """Stress test with sustained load."""
    print(f"\n=== Stress Test ({duration_seconds}s, {requests_per_second} req/s) ===")
    
    yaml_content = MEDIUM_YAML.format(i=1)
    results = []
    start_time = time.time()
    request_count = 0
    
    while time.time() - start_time < duration_seconds:
        result = validate_yaml(yaml_content)
        results.append(result)
        request_count += 1
        
        # Rate limiting
        elapsed = time.time() - start_time
        expected_requests = elapsed * requests_per_second
        if request_count > expected_requests:
            time.sleep((request_count - expected_requests) / requests_per_second)
        
        if request_count % 10 == 0:
            print(f"  {request_count} requests sent...")
    
    total_time = time.time() - start_time
    durations = [r['duration'] for r in results if 'duration' in r]
    success_count = sum(1 for r in results if r.get('status') == 200)
    
    print(f"\nResults:")
    print(f"  Duration: {total_time:.1f}s")
    print(f"  Total requests: {len(results)}")
    print(f"  Success: {success_count} ({success_count/len(results)*100:.1f}%)")
    print(f"  Throughput: {len(results)/total_time:.2f} req/s")
    print(f"  Avg latency: {statistics.mean(durations):.3f}s")
    print(f"  P95 latency: {statistics.quantiles(durations, n=20)[18]:.3f}s")
    print(f"  Max latency: {max(durations):.3f}s")
    
    return results

def test_memory_leak(iterations=100):
    """Test for memory leaks with repeated requests."""
    print(f"\n=== Memory Leak Test ({iterations} iterations) ===")
    
    yaml_content = generate_large_yaml(30, 2)
    
    for i in range(iterations):
        result = validate_yaml(yaml_content)
        if (i + 1) % 10 == 0:
            print(f"  Iteration {i+1}/{iterations}: {result['duration']:.3f}s")
    
    print("\nCheck Grafana for memory usage trends during this test")

def save_results(results, filename):
    """Save test results to file."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filepath = f"perf_results_{filename}_{timestamp}.json"
    
    with open(filepath, 'w') as f:
        json.dump(results, f, indent=2, default=str)
    
    print(f"\nResults saved to: {filepath}")

def main():
    parser = argparse.ArgumentParser(description="MQ Promoter Performance Testing")
    parser.add_argument("--test", choices=["validate", "concurrent", "stress", "memory", "all"], default="all")
    parser.add_argument("--requests", type=int, default=10, help="Number of requests")
    parser.add_argument("--concurrent", type=int, default=5, help="Concurrent requests")
    parser.add_argument("--duration", type=int, default=60, help="Stress test duration (seconds)")
    parser.add_argument("--rps", type=int, default=5, help="Requests per second for stress test")
    parser.add_argument("--size", choices=["small", "medium", "large"], default="medium")
    
    args = parser.parse_args()
    
    print("=== MQ Promoter Performance Test ===")
    print(f"Target: {BASE_URL}")
    print(f"Time: {datetime.now()}")
    
    # Login
    print("\nLogging in...")
    if not login():
        print("Login failed!")
        return
    print("Login successful")
    
    all_results = {}
    
    if args.test in ["validate", "all"]:
        all_results["validate"] = test_validate_performance(args.requests, args.size)
    
    if args.test in ["concurrent", "all"]:
        all_results["concurrent"] = test_concurrent_validate(args.concurrent, args.size)
    
    if args.test in ["stress", "all"]:
        all_results["stress"] = test_stress(args.duration, args.rps)
    
    if args.test in ["memory", "all"]:
        test_memory_leak(100)
    
    # Save results
    if all_results:
        save_results(all_results, args.test)
    
    print("\n=== Test Complete ===")
    print("Check Grafana dashboard for detailed metrics:")
    print("  - CPU usage")
    print("  - Memory usage")
    print("  - Network I/O")
    print("  - Container metrics")

if __name__ == "__main__":
    main()
