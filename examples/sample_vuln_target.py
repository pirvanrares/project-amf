"""INTENTIONALLY VULNERABLE sample file for live EXPOSURE scanner demos.

Do NOT execute this script in production. Use it only as input to:
  - EXPOSURE dashboard Local Static Scanner (`POST /api/scan`)
  - `amf.security_rules.scan_directory(...)`
"""

import hashlib
import pickle
import sqlite3
import subprocess

PASSWORD = "hardcoded_demo_value_9988"


def dangerous_expression(user_expr: str):
    return eval(user_expr)


def dangerous_command(target: str):
    return subprocess.run(f"echo {target}", shell=True, capture_output=True)


def weak_digest(raw: bytes) -> str:
    return hashlib.md5(raw).hexdigest()


def unsafe_unpickle(blob: bytes):
    return pickle.loads(blob)


def unsafe_query(db_path: str, username: str):
    conn = sqlite3.connect(db_path)
    return conn.execute(f"SELECT * FROM users WHERE name = '{username}'").fetchall()
