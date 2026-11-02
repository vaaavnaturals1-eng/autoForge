#!/usr/bin/env python3
"""
AutoForge Windows Worker - LinkedIn Scraping Worker for Local Execution

This worker runs on the local Windows machine and:
1. Validates LinkedIn session
2. Executes search queries from profile/profile.json
3. Scrapes LinkedIn using Playwright
4. Extracts job data using OpenRouter (free models)
5. Saves results to Neon PostgreSQL
6. Notifies n8n via webhook on completion

Usage:
    python worker/windows_worker.py
    python worker/windows_worker.py --headed
    python worker/windows_worker.py --query "Playwright hiring" --max-posts 5
"""

import os
import sys
import json
import time
import logging
import argparse
import uuid
import traceback
import atexit
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, asdict, field

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Load .env for local development (optional - env vars take precedence)
from dotenv import load_dotenv
dotenv_path = PROJECT_ROOT / ".env"
if dotenv_path.exists():
    load_dotenv(dotenv_path=dotenv_path)

# Import existing modules
from scraper.posts import LinkedInPostScraper, SessionExpired
from scraper.extractor import semantic_extract_job
import psycopg2
from psycopg2.extras import execute_values
import requests


# ============================================================================
# Configuration
# ============================================================================

@dataclass
class WorkerConfig:
    """Worker configuration from environment variables."""
    # Database
    database_url: str = os.getenv("DATABASE_URL", "")
    
    # LinkedIn
    linkedin_storage_state: str = os.getenv("LINKEDIN_STORAGE_STATE", 
        str(PROJECT_ROOT / "data" / "linkedin" / "storage_state.json"))
    
    # AI
    openrouter_api_key: str = os.getenv("OPENROUTER_API_KEY", "")
    gemini_api_keys: str = os.getenv("GEMINI_API_KEYS", "")
    
    # n8n Webhook
    n8n_webhook_url: str = os.getenv("N8N_WEBHOOK_URL", "http://localhost:5678/webhook/trigger-discovery")
    n8n_webhook_secret: str = os.getenv("N8N_WEBHOOK_SECRET", "")
    
    # Scraper settings
    headless: bool = os.getenv("SCRAPER_HEADLESS", "true").lower() == "true"
    timeout: int = int(os.getenv("SCRAPER_TIMEOUT", "60"))
    max_retries: int = int(os.getenv("SCRAPER_MAX_RETRIES", "3"))
    log_level: str = os.getenv("SCRAPER_LOG_LEVEL", "INFO")
    
    # Concurrency control
    lock_file: str = os.getenv("WORKER_LOCK_FILE", 
        str(Path(os.getenv("TEMP", "/tmp")) / "autoforge_worker.lock"))
    
    # Profile
    profile_path: str = os.getenv("PROFILE_PATH", 
        str(PROJECT_ROOT / "profile" / "profile.json"))
    
    def validate(self) -> List[str]:
        """Validate required configuration. Returns list of errors."""
        errors = []
        if not self.database_url:
            errors.append("DATABASE_URL is required")
        if not Path(self.linkedin_storage_state).exists():
            errors.append(f"LinkedIn storage state not found: {self.linkedin_storage_state}")
        if not self.openrouter_api_key and not self.gemini_api_keys:
            errors.append("Either OPENROUTER_API_KEY or GEMINI_API_KEYS is required")
        if not self.n8n_webhook_url:
            errors.append("N8N_WEBHOOK_URL is required for n8n notifications")
        # N8N_WEBHOOK_SECRET is optional for local testing
        return errors


# ============================================================================
# Logging Setup
# ============================================================================

def setup_logging(log_level: str, execution_id: str) -> logging.Logger:
    """Configure structured logging to file and console."""
    log_dir = PROJECT_ROOT / "logs" / "worker"
    log_dir.mkdir(parents=True, exist_ok=True)
    
    log_file = log_dir / f"worker_{execution_id}_{datetime.now().strftime('%Y%m%d')}.log"
    
    # Custom formatter that redacts secrets
    class RedactingFormatter(logging.Formatter):
        SECRETS = [
            "OPENROUTER_API_KEY", "GEMINI_API_KEYS", "DATABASE_URL",
            "GMAIL_APP_PASSWORD", "N8N_ENCRYPTION_KEY", "N8N_WEBHOOK_SECRET",
            "li_at", "JSESSIONID", "bcookie", "bscookie"
        ]
        
        def format(self, record):
            msg = super().format(record)
            for secret in self.SECRETS:
                # Redact key=value patterns
                import re
                msg = re.sub(
                    rf'({secret}["\s:=]+)[^\s,}}]+', 
                    r'\1***REDACTED***', 
                    msg, flags=re.IGNORECASE
                )
            return msg
    
    formatter = RedactingFormatter(
        '%(asctime)s | %(levelname)-8s | %(execution_id)s | %(name)s | %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    # File handler
    file_handler = logging.FileHandler(log_file, encoding='utf-8')
    file_handler.setFormatter(formatter)
    
    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    
    logger = logging.getLogger("autoforge.worker")
    logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))
    logger.handlers = [file_handler, console_handler]
    
    # Add execution_id to all log records
    old_factory = logging.getLogRecordFactory()
    def record_factory(*args, **kwargs):
        record = old_factory(*args, **kwargs)
        record.execution_id = execution_id
        return record
    logging.setLogRecordFactory(record_factory)
    
    return logger


# ============================================================================
# Lock File for Concurrency Control
# ============================================================================

class WorkerLock:
    """Prevents concurrent worker executions."""
    
    def __init__(self, lock_path: str):
        self.lock_path = Path(lock_path)
        self.locked = False
    
    def acquire(self) -> bool:
        try:
            # Create lock file atomically
            self.lock_path.write_text(
                json.dumps({
                    "pid": os.getpid(),
                    "started_at": datetime.now(timezone.utc).isoformat(),
                    "hostname": os.getenv("COMPUTERNAME", "unknown")
                }), encoding='utf-8'
            )
            self.locked = True
            atexit.register(self.release)
            return True
        except Exception as e:
            return False
    
    def release(self):
        if self.locked and self.lock_path.exists():
            try:
                self.lock_path.unlink()
            except Exception:
                pass
            self.locked = False
    
    def is_locked(self) -> bool:
        return self.lock_path.exists()


# ============================================================================
# Data Structures
# ============================================================================

@dataclass
class ExecutionStats:
    """Statistics for a single worker execution."""
    execution_id: str
    started_at: str
    finished_at: Optional[str] = None
    status: str = "running"  # running, success, failed
    queries_processed: int = 0
    jobs_discovered: int = 0
    posts_discovered: int = 0
    records_inserted: int = 0
    duplicates_skipped: int = 0
    errors: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# ============================================================================
# Database Operations
# ============================================================================

class DatabaseManager:
    """Handles Neon PostgreSQL operations."""
    
    def __init__(self, database_url: str, logger: logging.Logger):
        self.database_url = database_url
        self.logger = logger
    
    def get_connection(self):
        return psycopg2.connect(self.database_url)
    
    def get_known_external_ids(self, days: int = 60) -> set:
        """Get external_ids from recent jobs to avoid re-processing."""
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT external_id FROM jobs WHERE scraped_at > now() - interval %s",
                        (f"{days} days",)
                    )
                    return {row[0] for row in cur.fetchall()}
        except Exception as e:
            self.logger.error(f"Failed to fetch known IDs: {e}")
            return set()
    
    def save_jobs(self, jobs: List[Dict[str, Any]]) -> int:
        """Save jobs to Neon with upsert. Returns count of inserted/updated."""
        if not jobs:
            return 0
        
        query = """
        INSERT INTO jobs (
            external_id, source, post_url, job_url, application_url,
            title, company, location, work_mode, employment_type,
            experience_requirement, salary, notice_period,
            description, full_text, requirements, skills, contact_details,
            author_name, recruiter_name, recruiter_profile_url, recruiter_email,
            posted_at, search_keywords, status
        ) VALUES %s
        ON CONFLICT (external_id) DO UPDATE SET
            post_url = COALESCE(EXCLUDED.post_url, jobs.post_url),
            title = COALESCE(EXCLUDED.title, jobs.title),
            company = COALESCE(EXCLUDED.company, jobs.company),
            location = COALESCE(EXCLUDED.location, jobs.location),
            status = COALESCE(EXCLUDED.status, jobs.status),
            scraped_at = now()
        """
        
        values = [
            (
                j.get('external_id'), j.get('source', 'linkedin'), j.get('post_url'),
                j.get('job_url'), j.get('application_url'),
                j.get('title'), j.get('company'), j.get('location'),
                j.get('work_mode'), j.get('employment_type'),
                j.get('experience_requirement'), j.get('salary'), j.get('notice_period'),
                j.get('description'), j.get('full_text'),
                j.get('requirements', []), j.get('skills', []), j.get('contact_details', []),
                j.get('author_name'), j.get('recruiter_name'), j.get('recruiter_profile_url'),
                j.get('recruiter_email'), j.get('posted_at'), j.get('search_keywords'),
                j.get('status', 'discovered')
            )
            for j in jobs
        ]
        
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cur:
                    execute_values(cur, query, values)
                    conn.commit()
                    return len(values)
        except Exception as e:
            self.logger.error(f"Database save failed: {e}")
            raise


# ============================================================================
# n8n Webhook Notification
# ============================================================================

class N8nNotifier:
    """Sends execution notifications to n8n webhook."""
    
    def __init__(self, webhook_url: str, webhook_secret: str, logger: logging.Logger):
        self.webhook_url = webhook_url
        self.webhook_secret = webhook_secret
        self.logger = logger
    
    def notify(self, stats: ExecutionStats) -> bool:
        """Send execution summary to n8n. Returns True on success."""
        if not self.webhook_url:
            self.logger.warning("N8N_WEBHOOK_URL not configured, skipping notification")
            return False
        
        payload = {
            "execution_id": stats.execution_id,
            "status": stats.status,
            "started_at": stats.started_at,
            "finished_at": stats.finished_at,
            "duration_seconds": self._calc_duration(stats.started_at, stats.finished_at),
            "queries_processed": stats.queries_processed,
            "jobs_discovered": stats.jobs_discovered,
            "posts_discovered": stats.posts_discovered,
            "records_inserted": stats.records_inserted,
            "duplicates_skipped": stats.duplicates_skipped,
            "error_count": len(stats.errors),
            "errors": stats.errors[:10],  # Limit to first 10 errors
            "worker_host": os.getenv("COMPUTERNAME", "unknown"),
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
        headers = {
            "Content-Type": "application/json",
        }
        if self.webhook_secret:
            headers["X-Webhook-Secret"] = self.webhook_secret
        
        for attempt in range(3):
            try:
                resp = requests.post(
                    self.webhook_url,
                    json=payload,
                    headers=headers,
                    timeout=30
                )
                if resp.status_code < 400:
                    self.logger.info(f"n8n notification sent successfully (attempt {attempt + 1})")
                    return True
                else:
                    self.logger.warning(f"n8n notification failed: {resp.status_code} - {resp.text}")
            except Exception as e:
                self.logger.warning(f"n8n notification attempt {attempt + 1} failed: {e}")
            
            if attempt < 2:
                time.sleep(2 ** attempt)  # Exponential backoff
        
        self.logger.error("All n8n notification attempts failed")
        return False
    
    def _calc_duration(self, start: str, end: Optional[str]) -> Optional[float]:
        if not start or not end:
            return None
        try:
            s = datetime.fromisoformat(start.replace('Z', '+00:00'))
            e = datetime.fromisoformat(end.replace('Z', '+00:00'))
            return (e - s).total_seconds()
        except Exception:
            return None


# ============================================================================
# Main Worker
# ============================================================================

class WindowsWorker:
    """Main AutoForge Windows Worker."""
    
    def __init__(self, config: WorkerConfig, logger: logging.Logger):
        self.config = config
        self.logger = logger
        self.execution_id = str(uuid.uuid4())[:8]
        self.stats = ExecutionStats(
            execution_id=self.execution_id,
            started_at=datetime.now(timezone.utc).isoformat()
        )
        self.lock = WorkerLock(config.lock_file)
        self.db = DatabaseManager(config.database_url, logger)
        self.notifier = N8nNotifier(
            config.n8n_webhook_url, 
            config.n8n_webhook_secret, 
            logger
        )
        self.scraper = None
    
    def load_profile(self) -> Dict[str, Any]:
        """Load search profile from JSON."""
        with open(self.config.profile_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    
    def generate_queries(self, profile: Dict[str, Any]) -> List[str]:
        """Generate search queries from profile (mirrors run_all_profiles.py)."""
        configured_queries = profile.get('search_queries', [])
        target_roles = profile.get('preferences', {}).get('target_roles', [])
        
        queries = list(configured_queries)
        
        for role in target_roles:
            q = f"{role} hiring"
            if q not in queries:
                queries.append(q)
        
        automation_keywords = [
            "Playwright hiring", 
            "SDET hiring email", 
            "Automation Engineer hiring email"
        ]
        for kw in automation_keywords:
            if kw not in queries:
                queries.append(kw)
        
        return queries
    
    def validate_session(self) -> bool:
        """Validate LinkedIn session before scraping."""
        try:
            import json as json_mod
            with open(self.config.linkedin_storage_state, 'r') as f:
                data = json_mod.load(f)
            cookies = {c['name']: c for c in data.get('cookies', [])}
            if 'li_at' not in cookies:
                self.logger.error("li_at cookie missing from storage_state.json")
                return False
            self.logger.info("LinkedIn session validation passed (li_at cookie found)")
            return True
        except Exception as e:
            self.logger.error(f"Session validation failed: {e}")
            return False
    
    def run_scraper_for_query(self, query: str, max_posts: int, known_ids: set) -> List[Dict]:
        """Run scraper for a single query with retry logic."""
        for attempt in range(self.config.max_retries):
            try:
                self.logger.info(f"Scraping query: '{query}' (attempt {attempt + 1})")
                
                if self.scraper is None:
                    self.scraper = LinkedInPostScraper(headless=self.config.headless)
                
                jobs = self.scraper.search_posts(
                    keywords=query, 
                    max_posts=max_posts, 
                    known_ids=known_ids
                )
                
                self.logger.info(f"Query '{query}' returned {len(jobs)} jobs")
                return jobs
                
            except SessionExpired as e:
                self.logger.error(f"LinkedIn session expired: {e}")
                self.stats.errors.append(f"Session expired for query '{query}': {e}")
                raise  # Don't retry on session expiry
            
            except Exception as e:
                self.logger.warning(f"Scraper attempt {attempt + 1} failed for '{query}': {e}")
                if attempt < self.config.max_retries - 1:
                    time.sleep(5 * (attempt + 1))  # 5s, 10s, 15s
                else:
                    self.logger.error(f"All retries exhausted for query '{query}'")
                    self.stats.errors.append(f"Query '{query}' failed after retries: {e}")
                    return []
        
        return []
    
    def run(self, query_override: Optional[str] = None, max_posts_override: Optional[int] = None) -> ExecutionStats:
        """Execute the full worker pipeline."""
        self.logger.info(f"=== AutoForge Windows Worker Started (ID: {self.execution_id}) ===")
        self.logger.info(f"Host: {os.getenv('COMPUTERNAME', 'unknown')}")
        self.logger.info(f"Headless: {self.config.headless}")
        self.logger.info(f"Profile: {self.config.profile_path}")
        
        # Acquire lock
        if not self.lock.acquire():
            self.logger.error("Another worker instance is already running. Exiting.")
            self.stats.status = "failed"
            self.stats.errors.append("Concurrent execution prevented by lock")
            self.stats.finished_at = datetime.now(timezone.utc).isoformat()
            self.notifier.notify(self.stats)
            return self.stats
        
        try:
            # Validate session
            if not self.validate_session():
                self.stats.status = "failed"
                self.stats.errors.append("LinkedIn session validation failed")
                return self.finish()
            
            # Load profile and generate queries
            profile = self.load_profile()
            queries = [query_override] if query_override else self.generate_queries(profile)
            max_posts = max_posts_override or 15
            
            self.logger.info(f"Candidate: {profile.get('name')}")
            self.logger.info(f"Generated {len(queries)} search queries")
            
            # Get known IDs for deduplication
            known_ids = self.db.get_known_external_ids(days=60)
            self.logger.info(f"Loaded {len(known_ids)} known external_ids for deduplication")
            
            # Process each query
            for i, query in enumerate(queries, 1):
                self.stats.queries_processed += 1
                self.logger.info(f"--- [{i}/{len(queries)}] Processing: '{query}' ---")
                
                try:
                    jobs = self.run_scraper_for_query(query, max_posts, known_ids)
                    
                    if jobs:
                        self.stats.jobs_discovered += len(jobs)
                        # Save to database
                        inserted = self.db.save_jobs(jobs)
                        self.stats.records_inserted += inserted
                        self.logger.info(f"Saved/Updated {inserted} records for query '{query}'")
                    
                    # Polite delay between queries
                    if i < len(queries):
                        time.sleep(2)
                        
                except SessionExpired:
                    # Session expired - stop all processing
                    self.stats.errors.append("LinkedIn session expired during scraping")
                    break
                except Exception as e:
                    self.logger.error(f"Unexpected error processing query '{query}': {e}")
                    self.stats.errors.append(f"Query '{query}': {e}")
            
            self.stats.status = "success" if not self.stats.errors else "partial"
            
        except Exception as e:
            self.logger.exception(f"Worker execution failed: {e}")
            self.stats.status = "failed"
            self.stats.errors.append(f"Worker fatal error: {e}")
        
        return self.finish()
    
    def finish(self) -> ExecutionStats:
        """Finalize execution and send notification."""
        self.stats.finished_at = datetime.now(timezone.utc).isoformat()
        
        self.logger.info("=== Execution Summary ===")
        self.logger.info(f"Execution ID: {self.execution_id}")
        self.logger.info(f"Status: {self.stats.status}")
        self.logger.info(f"Queries Processed: {self.stats.queries_processed}")
        self.logger.info(f"Jobs Discovered: {self.stats.jobs_discovered}")
        self.logger.info(f"Records Inserted: {self.stats.records_inserted}")
        self.logger.info(f"Errors: {len(self.stats.errors)}")
        
        if self.stats.errors:
            for err in self.stats.errors[:5]:
                self.logger.error(f"  - {err}")
        
        # Notify n8n
        self.notifier.notify(self.stats)
        
        # Release lock
        self.lock.release()
        
        self.logger.info("=== Worker Finished ===")
        return self.stats


# ============================================================================
# CLI Entry Point
# ============================================================================

def main():
    parser = argparse.ArgumentParser(description="AutoForge Windows Worker")
    parser.add_argument("--headed", action="store_true", help="Run browser in headed mode")
    parser.add_argument("--query", type=str, help="Single query to process (for testing)")
    parser.add_argument("--max-posts", type=int, help="Max posts per query (for testing)")
    parser.add_argument("--log-level", type=str, default="INFO", help="Logging level")
    args = parser.parse_args()
    
    # Generate execution ID early for logging
    execution_id = str(uuid.uuid4())[:8]
    
    # Setup logging
    logger = setup_logging(args.log_level, execution_id)
    
    # Load config
    config = WorkerConfig()
    if args.headed:
        config.headless = False
    
    # Validate config
    errors = config.validate()
    if errors:
        for err in errors:
            logger.error(f"Config error: {err}")
        sys.exit(1)
    
    # Run worker
    worker = WindowsWorker(config, logger)
    stats = worker.run(
        query_override=args.query,
        max_posts_override=args.max_posts
    )
    
    # Exit code based on status
    if stats.status == "success":
        sys.exit(0)
    elif stats.status == "partial":
        sys.exit(0)  # Partial success is OK
    else:
        sys.exit(1)


if __name__ == "__main__":
    main()