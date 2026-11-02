# AutoForge Windows Worker - Implementation Plan

## Repository Inspection Summary

### Existing Components (Reusable)
| Module | Purpose | Reusable? |
|--------|---------|-----------|
| `scraper/posts.py` | LinkedInPostScraper - Playwright scraping, session handling, extraction | ✅ Yes |
| `scraper/extractor.py` | semantic_extract_job - AI extraction via OpenRouter | ✅ Yes |
| `scraper/ai_client.py` | OpenRouterKeyManager - Free model rotation, retry logic | ✅ Yes |
| `scripts/run_all_profiles.py` | Orchestration: load profile, generate queries, save to Neon | ✅ Yes |
| `scraper/login.py` | Interactive LinkedIn login → storage_state.json | ✅ Yes |
| `validate_session.py` | Validates li_at cookie in storage_state.json | ✅ Yes |
| `profile/profile.json` | Search queries, target roles, preferences | ✅ Yes |
| `db/schema.sql` | Neon schema (jobs, outreach, replies, pipeline_log, etc.) | ✅ Yes |
| `scraper/app.py` | Flask API (for n8n webhook if needed) | ✅ Yes |

### Current Flow
1. **GitHub Actions** → `run_all_profiles.py` → `LinkedInPostScraper` → Neon
2. **n8n (Oracle)** → 6 workflows process Neon data (Remotive API for discovery, Gemini for scoring)
3. **n8n reads/writes Neon** directly via Postgres node

### Key Configuration
- `.env` - All secrets (OPENROUTER_API_KEY, DATABASE_URL, GEMINI_API_KEYS, GMAIL_*, N8N_ENCRYPTION_KEY)
- `LINKEDIN_STORAGE_STATE` - Path to storage_state.json (local file, not committed)
- `data/linkedin/storage_state.json` - Authenticated LinkedIn session

---

## Proposed Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    WINDOWS WORKER (Local PC)                    │
├─────────────────────────────────────────────────────────────────┤
│  Windows Task Scheduler (daily at 8 AM IST)                     │
│       │                                                          │
│       ▼                                                          │
│  worker/windows_worker.py                                        │
│       │                                                          │
│       ├── validate_session.py  →  li_at cookie check            │
│       ├── scraper/posts.py     →  LinkedInPostScraper           │
│       ├── scraper/extractor.py →  OpenRouter AI extraction      │
│       ├── scripts/run_all_profiles.py logic (adapted)           │
│       └── Neon PostgreSQL      →  Direct DB writes              │
│       │                                                          │
│       ▼                                                          │
│  HTTPS Webhook  ──►  n8n (Oracle VM)  ──►  Neon (jobs table)    │
│       │                                                          │
│       ▼                                                          │
│  Logs: logs/worker/                                              │
└─────────────────────────────────────────────────────────────────┘
```

---

## Implementation Plan

### Phase 1: Core Worker (`worker/windows_worker.py`)
- [ ] Create `worker/` directory
- [ ] Build `windows_worker.py` entry point
  - Reuse `run_all_profiles.py` logic but as a class
  - Add execution ID, structured logging
  - Add session validation at startup
  - Add n8n webhook notification (success/failure)
  - Add retry logic for transient failures
  - Add lock file to prevent concurrent runs
  - Support headless/headed mode via env var
- [ ] Environment variable handling (`.env` optional, env vars required)

### Phase 2: Windows Task Scheduler Scripts
- [ ] `scripts/install_windows_worker.ps1` - Registers scheduled task
- [ ] `scripts/run_windows_worker.ps1` - Wrapper for manual runs
- [ ] `scripts/uninstall_windows_worker.ps1` - Removes scheduled task
- [ ] Configure: daily at 8 AM IST, run only if network available

### Phase 3: GitHub Actions Migration
- [ ] Modify `.github/workflows/scraper.yml`
  - Remove Playwright installation and scraping steps
  - Keep: Python syntax check, dependency validation, unit tests
  - Add: Database migration check (if schema changes)

### Phase 4: n8n Integration
- [ ] Add webhook endpoint to n8n (or use existing error workflow)
- [ ] Worker sends execution summary to n8n webhook
- [ ] Webhook includes: execution_id, status, counts, errors, log path

### Phase 5: Logging & Monitoring
- [ ] Create `logs/worker/` directory
- [ ] Structured JSON logging with rotation
- [ ] Never log secrets/cookies

### Phase 6: Testing & Documentation
- [ ] Test worker locally on Windows
- [ ] Verify Neon insertion, duplicate prevention
- [ ] Verify n8n webhook reception
- [ ] Document all environment variables
- [ ] Provide rollback instructions

---

## New Files to Create

1. `worker/windows_worker.py` - Main worker
2. `worker/__init__.py` - Package init
3. `scripts/install_windows_worker.ps1` - Task Scheduler install
4. `scripts/run_windows_worker.ps1` - Manual run wrapper
5. `scripts/uninstall_windows_worker.ps1` - Task Scheduler removal
6. `.github/workflows/scraper.yml` - Modified (CI only)
7. `logs/worker/.gitkeep` - Log directory

## Modified Files

1. `scripts/run_all_profiles.py` - Extract reusable functions (optional, or import directly)
2. `.env.example` - Add new vars (N8N_WEBHOOK_URL, SCRAPER_HEADLESS, etc.)

---

## Environment Variables (New)

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `N8N_WEBHOOK_URL` | Yes | - | n8n webhook endpoint for execution notifications |
| `N8N_WEBHOOK_SECRET` | Yes | - | Shared secret for webhook auth |
| `SCRAPER_HEADLESS` | No | `true` | `true`/`false` - browser headless mode |
| `SCRAPER_TIMEOUT` | No | `60` | Seconds for page load timeout |
| `SCRAPER_MAX_RETRIES` | No | `3` | Retry attempts for transient failures |
| `SCRAPER_LOG_LEVEL` | No | `INFO` | Logging level |
| `WORKER_LOCK_FILE` | No | `%TEMP%\autoforge_worker.lock` | Prevent concurrent runs |

---

## Rollback Plan

1. Revert `.github/workflows/scraper.yml` to previous version
2. Delete Windows Task Scheduler task: `Uninstall-WindowsWorker.ps1`
3. Worker code can remain (no breaking changes to shared modules)
4. n8n workflows unchanged

---

## Risk Assessment

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| LinkedIn IP challenge on Windows | Medium | High | Use existing session; headed mode for manual recovery |
| Browser crash on Windows | Low | Medium | Retry logic, lock file, cleanup on exit |
| n8n webhook unreachable | Low | Medium | Log locally, retry webhook, don't fail scraping |
| Duplicate job insertion | Low | Low | ON CONFLICT (external_id) in schema |
| Secret leakage in logs | Low | Critical | Structured logging, explicit secret filtering |

---

## Next Steps

1. **Create `worker/windows_worker.py`** - Core implementation
2. **Create PowerShell scripts** - Task Scheduler integration
3. **Modify GitHub Actions** - CI only
4. **Test end-to-end** - Local run → Neon → n8n webhook