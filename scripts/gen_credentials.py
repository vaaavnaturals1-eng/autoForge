import json
import os
from urllib.parse import urlparse
from dotenv import load_dotenv

load_dotenv()

e = os.environ
u = urlparse(e["DATABASE_URL"])

creds = [
  {"id": "afPostgres", "name": "AutoForge Neon Postgres", "type": "postgres", "data": {
     "host": u.hostname, "port": u.port or 5432, "database": u.path.lstrip("/"),
     "user": u.username, "password": u.password, "ssl": "require", "maxConnections": 4}},
  {"id": "afSmtp", "name": "AutoForge Gmail SMTP", "type": "smtp", "data": {
     "host": "smtp.gmail.com", "port": 465, "secure": True, "user": e["GMAIL_USER"], "password": e["GMAIL_APP_PASSWORD"]}},
  {"id": "afImap", "name": "AutoForge Gmail IMAP", "type": "imap", "data": {
     "host": "imap.gmail.com", "port": 993, "secure": True, "user": e["GMAIL_USER"], "password": e["GMAIL_APP_PASSWORD"]}},
]

seed_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "seed")
os.makedirs(seed_dir, exist_ok=True)

out_path = os.path.join(seed_dir, "credentials.json")
with open(out_path, "w") as f:
    json.dump(creds, f, indent=2)

print(f"Credentials written to {out_path}")