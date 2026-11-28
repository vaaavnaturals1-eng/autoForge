# AutoForge — Autonomous Job Search & Application Platform

> **Scraper (Playwright + AI extraction)** runs as a local HTTP service; **n8n orchestrates everything on schedules**; **Neon PostgreSQL** is the single source of truth.

## Architecture

```
+-----------------------------------------------------------------------------------+
|                         LOCAL MACHINE (Windows)                                   |
+-----------------------------------------------------------------------------------+
|                                                                                   |
|  +------------------+     +------------------+     +--------------+               |
|  | GitHub Actions   |---->|   Local Scraper  |---->|   Local n8n  |               |
|  | (daily 8 AM IST) |     |   HTTP Service   |     |   (port 5678)  |               |
|  |                  |     |   (port 5000)    |     |              |               |
|  +------------------+     +------------------+     +------+-------+               |
|                                                           |                      |
|                    +--------------------------------------+                      |
|                    v                                                                |
|         +------------------------------------------------------+                  |
|         |           Neon PostgreSQL (Cloud)                    |                  |
|         |  jobs . outreach . replies . pipeline_log . health   |                  |
|         +------------------------------------------------------+                  |
|                                                                                   |
+-----------------------------------------------------------------------------------+
```

## Pipeline Workflows

| # | Workflow | Schedule (TZ: `Asia/Kolkata`) | Purpose |
|---|----------|-------------------------------|---------|
| 0 | **Error Alert** | On any failure | Throttled email notifications (first occurrence only) |
| 1 | **Job Discovery** | Every 6h (`0 */6 * * *`) | Calls local scraper, saves posts to Neon |
| 2 | **Job Processing** | Every 6h at :30 (`30 */6 * * *`) | Gemini scores jobs -> `qualified` (>=70) / `review` / `skipped` |
| 3 | **Email Outreach** | Mon-Fri 09:30 draft, 10:00 send | Drafts with Gemini; sends via Gmail SMTP if `DRY_RUN=false` |
| 4 | **Reply Monitor** | IMAP Push (real-time) | Classifies replies, stops follow-ups, notifies on positive |
| 5 | **Follow-ups** | Mon-Fri 11:00 | Max 2 follow-ups, 2 days apart, only if no reply |

## Key Features

- **No duplicate emails**: One email per unique recruiter per 30 days (enforced in SQL + workflow)
- **Daily caps**: `DAILY_OUTREACH_LIMIT` (default 25) prevents spam
- **Rate limiting**: 30-90s random delay between sends
- **DRY_RUN mode**: Test without sending real emails
- **Session recovery**: LinkedIn 401 triggers error alert for re-auth
- **GitHub Actions trigger**: Daily 8 AM IST webhook to n8n (exposed via ngrok)

## Quick Start

### 1. Prerequisites
- Python 3.12+, Node.js 18+, n8n (`npm install -g n8n`)
- Neon PostgreSQL account (free tier)
- Gmail account with App Password
- Google AI Studio API keys (Gemini)
- ngrok account (for GitHub Actions -> local n8n tunnel)

### 2. Configure Environment
```bash
cd autoForge
cp .env.example .env
# Edit .env with your actual values:
# - DATABASE_URL (Neon connection string)
# - GEMINI_API_KEYS (comma-separated, get from https://aistudio.google.com/apikey)
# - GMAIL_USER, GMAIL_APP_PASSWORD (App Password from https://myaccount.google.com/apppasswords)
# - SCRAPER_URL=http://localhost:5000
# - N8N_WEBHOOK_SECRET (generate: openssl rand -hex 32)
```

### 3. Authenticate LinkedIn (one-time, or when session expires)
```bash
# Requires a display (run on your local machine with browser)
python scraper/login.py
# This creates/updates data/linkedin/storage_state.json
```

### 4. Expose Local n8n for GitHub Actions
```bash
# Terminal 1: Start ngrok tunnel to n8n port
ngrok http 5678
# Copy the HTTPS URL (e.g., https://abc123.ngrok.io)
```

### 5. Set GitHub Secrets
Go to your repo **Settings > Secrets and variables > Actions > New repository secret**:
| Secret | Value |
|--------|-------|
| `N8N_WEBHOOK_URL` | `https://your-ngrok-url.ngrok.io/webhook/trigger-discovery` |
| `N8N_WEBHOOK_SECRET` | (your 32-char secret from step 2) |
| `N8N_PROCESSING_WEBHOOK_URL` (optional) | Separate webhook for job processing |

### 6. Start Local Services
```bash
# Terminal 2: Start scraper HTTP service (port 5000)
python scraper/app.py

# Terminal 3: Start n8n (port 5678)
n8n start
```

### 7. Configure n8n Credentials
Open http://localhost:5678, create credentials:
| Name | Type | Used By |
|------|------|---------|
| `afPostgres` | PostgreSQL | All workflows (Neon) |
| `afSmtp` | SMTP | Email outreach, alerts, notifications |
| `afImap` | IMAP | Reply monitor (Workflow 4) |

**PostgreSQL**: Host/DB/User/Password from Neon, Port 5432, SSL Required  
**SMTP**: smtp.gmail.com:465 SSL or 587 STARTTLS, Gmail + App Password  
**IMAP**: imap.gmail.com:993 SSL, Gmail + App Password

### 8. Import & Activate Workflows
In n8n UI: **Workflows > Import from File** > select all 6 from `n8n/local-workflows/` > **Activate** each.

### 9. Test the Pipeline
```bash
# Option A: Manual test via GitHub Actions UI
# Go to Actions > "Trigger Job Discovery Pipeline" > Run workflow > Select "test-webhook"

# Option B: Direct webhook test
curl -X POST https://your-ngrok-url.ngrok.io/webhook/trigger-discovery \
  -H "Content-Type: application/json" \
  -H "X-Webhook-Secret: your-secret" \
  -d '"'"'{"triggered_by": "test", "max_posts": 5}'"'"'

# Option C: Trigger full pipeline manually
# In GitHub Actions, run with "full-pipeline" trigger_type
```

## Monitoring & Verification

### Check Pipeline Status
```bash
# Neon SQL (run in Neon console or psql)
SELECT * FROM pipeline;                    -- Overall counts
SELECT * FROM jobs WHERE status='"'"'qualified'"'"' ORDER BY match_score DESC;  -- Top matches
SELECT * FROM outreach WHERE status='"'"'sent'"'"' ORDER BY sent_at DESC;       -- Sent emails
SELECT * FROM replies ORDER BY received_at DESC;                        -- Replies
SELECT * FROM system_health;               -- Workflow health
```

### n8n UI
- http://localhost:5678 > Executions tab > View each workflow run
- Check for errors (red) and debug node outputs

### GitHub Actions
- Actions tab > "Trigger Job Discovery Pipeline" > View run logs
- Step summary shows pipeline flow and troubleshooting links

### Email
- Error alerts (throttled) > your Gmail
- Positive reply notifications > your Gmail

## Configuration Files

| File | Purpose |
|------|---------|
| `.env` | All secrets & config (not committed) |
| `.env.example` | Template with all variables documented |
| `profile/profile.json` | Search queries, target roles, candidate profile |
| `n8n/local-workflows/*.json` | 6 n8n workflow definitions |
| `scraper/app.py` | Flask HTTP service (port 5000) |
| `scraper/posts.py` | LinkedIn Playwright scraper |
| `worker/windows_worker.py` | Optional: Windows Task Scheduler worker |
| `db/schema.sql` | Neon PostgreSQL schema |

## Customization

### Search Queries
Edit `profile/profile.json`:
```json
{
  "search_queries": [
    "Playwright Test Engineer Hiring",
    "SDET Playwright Hiring",
    "Automation Test Engineer Playwright"
  ],
  "preferences": {
    "target_roles": ["SDET", "Playwright Engineer", "QA Automation"]
  }
}
```

### Schedule Changes
Edit cron expressions in `n8n/local-workflows/*.json`:
- Workflow 1: `"expression": "0 */6 * * *"` (every 6 hours)
- Workflow 2: `"expression": "30 */6 * * *"` (every 6h at :30)
- Workflow 3: `"expression": "30 9 * * 1-5"` (Mon-Fri 09:30)
- Workflow 5: `"expression": "0 11 * * 1-5"` (Mon-Fri 11:00)

### Daily Limits
In `.env`:
```bash
DAILY_OUTREACH_LIMIT=25
DRY_RUN=false
```

## Troubleshooting

| Issue | Solution |
|-------|----------|
| Scraper 401 / "Session expired" | Re-run `python scraper/login.py` to refresh `storage_state.json` |
| n8n can'"'"'t connect to Neon | Check Neon credentials, IP allowlist (0.0.0.0/0), SSL mode |
| Emails not sending | Verify Gmail App Password, set `DRY_RUN=false` in .env |
| IMAP not receiving | Enable IMAP in Gmail settings, check App Password |
| Gemini quota exceeded | Add more keys to `GEMINI_API_KEYS` (comma-separated) |
| GitHub Actions webhook fails | Check ngrok tunnel is running, secrets are set correctly |
| No jobs discovered | Verify LinkedIn session valid, check search queries in profile.json |

## Project Structure

```
autoForge/
+-- .github/workflows/
|   +-- trigger-pipeline.yml    # GitHub Actions daily trigger
|   +-- scraper.yml             # CI: lint, test, schema validation
+-- n8n/local-workflows/
|   +-- 00-error-alert.json
|   +-- 01-job-discovery.json
|   +-- 02-job-processing.json
|   +-- 03-email-outreach.json
|   +-- 04-reply-monitor.json
|   +-- 05-followups.json
|   +-- README.md
+-- scraper/
|   +-- app.py                  # Flask HTTP service
|   +-- posts.py                # LinkedIn Playwright scraper
|   +-- extractor.py            # Gemini extraction
|   +-- ai_client.py            # OpenRouter/Gemini client
|   +-- login.py                # LinkedIn session creator
+-- worker/
|   +-- windows_worker.py       # Windows Task Scheduler worker
+-- db/schema.sql               # Neon PostgreSQL schema
+-- profile/profile.json        # Candidate profile & search queries
+-- .env.example                # Config template
+-- README.md                   # This file
```

## License

MIT -- Use responsibly. Respect LinkedIn ToS and recruiter privacy.
