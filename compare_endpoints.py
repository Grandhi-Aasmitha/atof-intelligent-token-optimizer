#!/usr/bin/env python
"""
Check what path is being taken in the API
"""
import requests

# Simple error request
payload = {
    'task': 'Debug this error',
    'error_output': 'TypeError: test error',
    'optimization_enabled': True,
    'agent': 'custom_api',
    'token_budget': 2000,
    'execute': True
}

# Call analyze endpoint (dry run)
print("=" * 80)
print("Call 1: /v1/analyze (execute=False)")
print("=" * 80)

payload_analyze = {**payload, 'execute': False}
response = requests.post('http://127.0.0.1:8080/v1/analyze', json=payload_analyze)
result = response.json()
report1 = result['report']

print(f"Decisions returned: {len(report1.get('decisions', []))}")
for d in report1.get('decisions', []):
    print(f"  - {d.get('feature_id')}: {d.get('status')}")

# Call optimize endpoint (execute=True)
print("\n" + "=" * 80)
print("Call 2: /v1/optimize (execute=True)")
print("=" * 80)

response = requests.post('http://127.0.0.1:8080/v1/optimize', json=payload)
result = response.json()
report2 = result['report']

print(f"Decisions returned: {len(report2.get('decisions', []))}")
for d in report2.get('decisions', []):
    print(f"  - {d.get('feature_id')}: {d.get('status')}")

print("\n" + "=" * 80)
print("Analysis:")
print(f"  Analyze endpoint (dry run): {len(report1.get('decisions', []))} decisions")
print(f"  Optimize endpoint (execute): {len(report2.get('decisions', []))} decisions")

if len(report1.get('decisions', [])) > 0 and len(report2.get('decisions', [])) == 0:
    print("\n  ISSUE: Decisions are lost when execute=True")
    print("         The planner is NOT returning decisions in optimize mode")
print("=" * 80)
