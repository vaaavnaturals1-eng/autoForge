#!/usr/bin/env python3
"""Validate profile.json structure."""
import json
import sys

try:
    with open('profile/profile.json') as f:
        profile = json.load(f)

    required = ['name', 'title', 'skills', 'preferences', 'search_queries']
    for r in required:
        assert r in profile, f'Missing required field: {r}'

    assert isinstance(profile['skills'], list), 'skills must be a list'
    assert isinstance(profile['search_queries'], list), 'search_queries must be a list'
    assert 'target_roles' in profile['preferences'], 'preferences.target_roles required'
    assert isinstance(profile['preferences']['target_roles'], list), 'target_roles must be a list'

    print('Profile validation passed')
    print(f'  Name: {profile["name"]}')
    print(f'  Title: {profile["title"]}')
    print(f'  Skills: {len(profile["skills"])}')
    print(f'  Search queries: {len(profile["search_queries"])}')
    print(f'  Target roles: {len(profile["preferences"]["target_roles"])}')

except Exception as e:
    print(f'Profile validation failed: {e}')
    sys.exit(1)