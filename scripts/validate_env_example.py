#!/usr/bin/env python3
"""Validate .env.example has all required variables."""
import sys

required_vars = [
    'DATABASE_URL', 'OPENROUTER_API_KEY', 'GEMINI_API_KEYS',
    'GMAIL_USER', 'GMAIL_APP_PASSWORD', 'N8N_ENCRYPTION_KEY',
    'N8N_WEBHOOK_URL', 'N8N_WEBHOOK_SECRET'
]

try:
    with open('.env.example') as f:
        content = f.read()

    missing = []
    for var in required_vars:
        if var not in content:
            missing.append(var)

    if missing:
        print(f'Missing variables in .env.example: {", ".join(missing)}')
        sys.exit(1)

    print('.env.example validation passed')
    for var in required_vars:
        print(f'  Found: {var}')

except Exception as e:
    print(f'Env example validation failed: {e}')
    sys.exit(1)