content = """name: Scraper Workflow

on:
  schedule:
    - cron: '30 2 * * *'   # 8:00 AM IST (GitHub cron runs in UTC)
  workflow_dispatch:

jobs:
  scrape:
    runs-on: ubuntu-latest
    timeout-minutes: 60
    steps:
      - uses: actions/checkout@v4

      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.12'
          cache: pip

      - name: Install Python dependencies
        run: pip install -r requirements.txt

      - name: Install Playwright Chromium
        run: python -m playwright install --with-deps chromium

      - name: Decode LinkedIn storage state
        id: linkedin_state
        run: |
          echo "${{ secrets.LINKEDIN_STORAGE_STATE }}" | base64 -d > storage_state.json
          # Assert li_at cookie exists
          if ! python3 -c "
import json, sys
with open('storage_state.json') as f:
    data = json.load(f)
cookies = {c['name']: c for c in data.get('cookies', [])}
if 'li_at' not in cookies:
    print('ERROR: li_at cookie missing from storage_state.json', file=sys.stderr)
    sys.exit(1)
print('li_at cookie found')
"; then
            echo "ERROR: li_at cookie validation failed" >&2
            exit 1
          fi
          echo "storage_state.json decoded and validated"

      - name: Run Scraper
        env:
          LINKEDIN_STORAGE_STATE: ${{ runner.workspace }}/storage_state.json
          GEMINI_API_KEYS: ${{ secrets.GEMINI_API_KEYS }}
          DATABASE_URL: ${{ secrets.DATABASE_URL }}
        run: python scripts/run_all_profiles.py

      - name: Check for auth failure
        if: failure()
        run: |
          echo "Checking for LinkedIn auth failure..."
          # The scraper will exit non-zero if login/authwall/checkpoint detected
"""

with open('.github/workflows/scraper.yml', 'w') as f:
    f.write(content)
print('Written')
