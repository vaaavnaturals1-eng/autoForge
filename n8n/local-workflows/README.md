# AutoForge Local n8n Workflows

This directory contains n8n workflows designed to run **locally** on your machine, using the local LinkedIn scraper HTTP service (`scraper/app.py`) and local n8n instance.

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                      LOCAL MACHINE (Windows)                    │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────────┐  │
│  │  Windows     │    │   Local      │    │   Local n8n      │  │
│  │  Task        │───▶│   Scraper    │───▶│   (port 5678)    │  │
│  │  Scheduler   │    │   HTTP       │    │                  │  │
│  │  (8 AM IST)  │    │   Service    │    │  6 Workflows:    │  │
│  └──────────────┘    │  (port 5000) │    │  1. Job Discovery│  │
│         │            └──────────────┘    │  2. Job Proc.    │  │
│         ▼                   │            │  3. Email Outreach│  │
│  ┌──────────────┐          │            │  4. Reply Monitor│  │
│  │  Worker      │          ▼            │  5. Follow-ups   │  │
│  │  (Python)    │    ┌──────────────┐  │  6. Error Alert  │  │
│  │  - Validate  │    │  Neon PG     │  │                  │  │
│  │  - Scrape    │    │  (Cloud)     │  │  All read/write  │  │
│  │  - Save to   │    │              │  │  Neon directly   │  │
│  │    Neon      │    └──────────────┘  └──────────────────┘  │
│  └──────────────┘                                               │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

## Workflows

| # | File | Schedule | Description |
|---|------|----------|-------------|
| 0 | `00-error-alert.json` | On error | Throttled error notifications via email |
| 1 | `01-job-discovery.json` | Every 6h (`0 */6 * * *`) | Calls local scraper, saves jobs to Neon |
| 2 | `02-job-processing.json` | Every 6h at :30 (`30 */6 * * *`) | Gemini scores discovered jobs → qualified/review/skipped |
| 3 | `03-email-outreach.json` | Mon-Fri 09:30 draft, 10:00 send | Drafts with Gemini, sends via Gmail SMTP |
| 4 | `04-reply-monitor.json` | IMAP Push | Classifies replies, stops follow-ups, notifies on positive |
| 5 | `05-followups.json` | Mon-Fri 11:00 | Max 2 follow-ups, 2 days apart, only if no reply |

## Prerequisites

1. **Neon PostgreSQL** - Cloud database (already configured in `.env`)
2. **Local n8n** - Running on `http://localhost:5678`
3. **Local Scraper HTTP Service** - Run `python scraper/app.py` (port 5000)
4. **Gmail App Password** - For SMTP and IMAP
5. **Gemini API Keys** - For AI scoring and drafting
6. **LinkedIn Session** - Valid `storage_state.json` from `python scraper/login.py`

## Setup

### 1. Start Local Services

```bash
# Terminal 1: Start scraper HTTP service
cd /c/Users/dssri/Desktop/autoForge
python scraper/app.py
# Runs on http://localhost:5000

# Terminal 2: Start n8n
n8n start
# Runs on http://localhost:5678
```

### 2. Configure n8n Credentials

In n8n UI (`http://localhost:5678`), add these credentials:

| Credential Name | Type | Required For |
|-----------------|------|--------------|
| `afPostgres` | PostgreSQL | All workflows (read/write Neon) |
| `afSmtp` | SMTP | Email outreach, error alerts, reply notifications |
| `afImap` | IMAP | Reply monitor (workflow 4) |

**PostgreSQL (afPostgres):**
- Host: Your Neon host
- Database: Your Neon database
- User: Your Neon user
- Password: Your Neon password
- Port: 5432
- SSL: Required

**SMTP (afSmtp):**
- Host: smtp.gmail.com
- Port: 465 (SSL) or 587 (STARTTLS)
- User: Your Gmail address
- Password: Your Gmail App Password

**IMAP (afImap):**
- Host: imap.gmail.com
- Port: 993 (SSL)
- User: Your Gmail address
- Password: Your Gmail App Password

### 3. Import Workflows

In n8n UI:
1. Go to **Workflows** → **Import from File**
2. Import all 6 workflows from `n8n/local-workflows/`
3. Open each workflow and verify credentials are linked correctly

### 4. Configure Environment Variables

Copy `.env.example` to `.env` and fill in:
```bash
cp .env.example .env
# Edit .env with your actual values
```

Key variables for local n8n:
- `SCRAPER_URL=http://localhost:5000` - Points to local scraper
- `GEMINI_API_KEYS=key1,key2,key3` - Comma-separated Gemini keys
- `AI_MODEL=gemini-2.5-flash` - Model for scoring/drafting
- `DAILY_OUTREACH_LIMIT=75` - Max emails per day
- `DRY_RUN=true` - Set to `false` to actually send emails

### 5. Activate Workflows

In n8n UI, toggle **Active** to **On** for all 6 workflows.

## Running the Pipeline

### Automatic (Scheduled)
- **Worker**: Runs daily at 8 AM IST via Windows Task Scheduler (triggers job discovery webhook)
- **n8n Workflows**: Run on their own schedules automatically

### Manual Testing
```bash
# Test scraper directly
curl -X POST http://localhost:5000/scrape \
  -H "Content-Type: application/json" \
  -d '{"query": "Playwright hiring", "max_posts": 5, "known_ids": []}'

# Trigger job discovery webhook
curl -X POST http://localhost:5678/webhook/trigger-discovery

# Run workflows manually in n8n UI
```

## Data Flow

```
1. Job Discovery (every 6h)
   └─▶ Calls SCRAPER_URL/scrape for each query
   └─▶ Saves to Neon jobs table (status: 'discovered')

2. Job Processing (every 6h at :30)
   └─▶ Fetches 'discovered' jobs from Neon
   └─▶ Gemini scores each job (0-100)
   └─▶ Updates status: 'qualified' (≥70), 'review' (40-69), 'skipped' (<40)

3. Email Outreach (Mon-Fri 09:30/10:00)
   └─▶ Drafts emails for 'qualified' jobs with recruiter_email
   └─▶ Sends via Gmail SMTP (if DRY_RUN=false)
   └─▶ 30-90s delay between emails, 1 per recipient per 30 days

4. Reply Monitor (IMAP Push)
   └─▶ Real-time email monitoring
   └─▶ Classifies sentiment via Gemini
   └─▶ Updates outreach status to 'replied' (stops follow-ups)
   └─▶ Notifies you on positive/interview/screening replies

5. Follow-ups (Mon-Fri 11:00)
   └─▶ Finds sent emails with no reply after 2 days
   └─▶ Max 2 follow-ups per outreach
   └─▶ Gemini generates polite follow-up text

6. Error Alert (On any failure)
   └─▶ Throttled: only first occurrence alerts
   └─▶ Emails you with workflow, node, error details
   └─▶ Sends recovery alert when workflow succeeds again
```

## Monitoring

- **n8n UI**: `http://localhost:5678` - View executions, logs, errors
- **Neon Dashboard**: View jobs, outreach, replies tables
- **Email**: Error alerts and positive reply notifications
- **Worker Logs**: `logs/worker/worker_<execution_id>_<date>.log`

## Troubleshooting

| Issue | Solution |
|-------|----------|
| Scraper returns 401/session expired | Re-run `python scraper/login.py` to refresh storage_state.json |
| n8n can't connect to Neon | Check Neon credentials, IP allowlist, SSL mode |
| Emails not sending | Verify Gmail App Password, check DRY_RUN=false |
| IMAP not receiving | Enable IMAP in Gmail settings, check App Password |
| Gemini quota exceeded | Add more API keys to GEMINI_API_KEYS (comma-separated) |

## File Structure

```
n8n/local-workflows/
├── 00-error-alert.json       # Error notification workflow
├── 01-job-discovery.json     # LinkedIn scraping via local HTTP service
├── 02-job-processing.json    # Gemini scoring
├── 03-email-outreach.json    # Email drafting + sending
├── 04-reply-monitor.json     # IMAP reply monitoring
└── 05-followups.json         # Automated follow-ups
```

## Differences from Cloud Workflows

| Aspect | Cloud (seed/workflows/) | Local (this dir) |
|--------|------------------------|------------------|
| Job Discovery | Remotive/Arbeitnow APIs | Local Playwright scraper |
| Scraper | None (API only) | `scraper/app.py` HTTP service |
| SCRAPER_URL | Not used | `http://localhost:5000` |
| Profile | Fetched via HTTP | Read from local file |
| Deployment | n8n Cloud | Local n8n on your machine |