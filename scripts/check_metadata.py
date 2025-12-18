#!/usr/bin/env python3
"""Check if metadata endpoint is working"""

import requests
import json

print("🔍 Testing HTTP endpoints.. .\n")

endpoints = {
    'status': 'http://localhost:5000/status',
    'battery': 'http://localhost:5000/battery',
    'metadata': 'http://localhost:5000/metadata',
}

for name, url in endpoints.items():
    print(f"Testing {name}...")
    try:
        response = requests.get(url, timeout=5)
        print(f"  Status Code: {response.status_code}")
        print(f"  Content-Type: {response.headers.get('Content-Type')}")
        print(f"  Response Length: {len(response.text)} bytes")
        
        if response.text:
            try:
                data = response.json()
                print(f"  ✅ Valid JSON")
                print(f"  Keys: {list(data.keys())}")
            except:
                print(f"  ❌ Invalid JSON")
                print(f"  Raw: {response.text[:100]}")
        else:
            print(f"  ⚠️  Empty response")
    except Exception as e:
        print(f"  ❌ Error: {e}")
    print()

print("✅ Test complete")
