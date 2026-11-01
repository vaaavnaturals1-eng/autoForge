import json, sys
with open('storage_state.json') as f:
    data = json.load(f)
cookies = {c['name']: c for c in data.get('cookies', [])}
if 'li_at' not in cookies:
    print('ERROR: li_at cookie missing from storage_state.json', file=sys.stderr)
    sys.exit(1)
print('li_at cookie found')
