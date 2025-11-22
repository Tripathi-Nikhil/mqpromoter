# MQ Promoter Performance Testing Guide

## Overview
Performance testing suite for MQ Promoter to measure throughput, latency, and resource utilization.

## Prerequisites
```bash
pip install requests pyyaml
```

## Quick Start

### 1. Start Monitoring
Ensure Prometheus and Grafana are running:
```bash
docker-compose up -d prometheus grafana cadvisor
```

Access Grafana: http://localhost:3000
- Select "MQ Mon" dashboard
- Set container filter to "mqpromoter"

### 2. Run Performance Tests

**Basic validation test (10 requests):**
```bash
python perf_test.py --test validate --requests 10
```

**Concurrent load test (5 parallel requests):**
```bash
python perf_test.py --test concurrent --concurrent 5
```

**Stress test (60 seconds, 5 req/s):**
```bash
python perf_test.py --test stress --duration 60 --rps 5
```

**Memory leak test (100 iterations):**
```bash
python perf_test.py --test memory
```

**Run all tests:**
```bash
python perf_test.py --test all
```

## Test Types

### 1. Validate Performance Test
- Measures validation endpoint latency
- Tests with small/medium/large YAML configs
- Metrics: avg, min, max, P95 latency

### 2. Concurrent Test
- Tests parallel request handling
- Measures throughput (req/s)
- Identifies concurrency bottlenecks

### 3. Stress Test
- Sustained load over time
- Monitors resource usage
- Tests stability under load

### 4. Memory Leak Test
- Repeated large requests
- Monitor memory growth in Grafana
- Validates proper cleanup

## Test Parameters

```bash
--test [validate|concurrent|stress|memory|all]  # Test type
--requests N          # Number of sequential requests (default: 10)
--concurrent N        # Parallel requests (default: 5)
--duration N          # Stress test duration in seconds (default: 60)
--rps N              # Requests per second for stress test (default: 5)
--size [small|medium|large]  # YAML config size (default: medium)
```

## Example Scenarios

### Light Load Test
```bash
python perf_test.py --test validate --requests 20 --size small
```

### Heavy Load Test
```bash
python perf_test.py --test concurrent --concurrent 10 --size large
```

### Extended Stress Test
```bash
python perf_test.py --test stress --duration 300 --rps 10
```

## Monitoring Metrics

### In Grafana Dashboard
1. **CPU Usage %** - Should stay < 80%
2. **Memory Usage (MB)** - Check for growth over time
3. **Network I/O** - Monitor bandwidth usage
4. **Container Start Time** - Verify no restarts

### In Test Output
- **Latency**: Response time per request
- **Throughput**: Requests per second
- **Success Rate**: % of successful requests
- **P95 Latency**: 95th percentile response time

## Performance Baselines

### Expected Performance (baseline)
- **Validation (small YAML)**: < 0.5s
- **Validation (medium YAML)**: < 2s
- **Validation (large YAML)**: < 5s
- **Concurrent (5 parallel)**: > 2 req/s
- **Memory usage**: < 500MB under load

## Results Analysis

### Test Results Location
Results saved to: `perf_results_<test>_<timestamp>.json`

### Key Metrics to Check
1. **Latency trends** - Should be consistent
2. **Memory growth** - Should stabilize
3. **Error rate** - Should be 0%
4. **CPU spikes** - Identify bottlenecks

## Troubleshooting

### High Latency
- Check MQ connection pool
- Review validation logic complexity
- Monitor database queries

### Memory Growth
- Check for unclosed connections
- Review object lifecycle
- Monitor log file sizes

### Low Throughput
- Increase worker threads
- Optimize validation logic
- Check network latency to MQ

## Advanced Testing

### Custom YAML Test
Create `custom_test.yaml` and modify `perf_test.py`:
```python
with open('custom_test.yaml') as f:
    yaml_content = f.read()
result = validate_yaml(yaml_content)
```

### Load Profile Test
Gradually increase load:
```bash
for rps in 1 2 5 10 20; do
    python perf_test.py --test stress --duration 30 --rps $rps
    sleep 10
done
```

## CI/CD Integration

### Performance Gate
```bash
# Run test and check P95 < 3s
python perf_test.py --test validate --requests 50 > results.txt
grep "P95:" results.txt | awk '{if ($2 > 3.0) exit 1}'
```

## Reporting

### Generate Report
```bash
python perf_test.py --test all > perf_report_$(date +%Y%m%d).txt
```

### Compare Results
```bash
# Before optimization
python perf_test.py --test stress --duration 60 > before.txt

# After optimization
python perf_test.py --test stress --duration 60 > after.txt

# Compare
diff before.txt after.txt
```
