import os
import psycopg2
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise ValueError("DATABASE_URL not set in .env")

print(f"Connecting to Neon...")
conn = psycopg2.connect(DATABASE_URL)
conn.autocommit = True
cur = conn.cursor()

# Read and execute schema.sql
schema_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "db", "schema.sql")
with open(schema_path, "r") as f:
    schema_sql = f.read()

print("Applying schema...")
cur.execute(schema_sql)
print("Schema applied successfully!")

cur.close()
conn.close()