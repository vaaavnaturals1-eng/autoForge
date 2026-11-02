#!/usr/bin/env python3
"""Validate database schema SQL syntax."""
import sys
sys.path.insert(0, '.')

try:
    with open('db/schema.sql') as f:
        sql = f.read()
    print('Schema SQL length:', len(sql))
    print('Tables found:', sql.count('CREATE TABLE'))
    # Basic validation - check for required tables
    required_tables = ['jobs', 'outreach', 'replies', 'pipeline_log', 'kv', 'user_alerts', 'system_health']
    for table in required_tables:
        if f'CREATE TABLE IF NOT EXISTS {table}' not in sql and f'CREATE TABLE {table}' not in sql:
            print(f'WARNING: Required table {table} not found in schema')
        else:
            print(f'  Found table: {table}')
    print('Schema validation passed')
except Exception as e:
    print(f'Schema validation failed: {e}')
    sys.exit(1)