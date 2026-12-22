"""SQLite persistence layer for EXPOSURE Cybersecurity Vulnerability Manager.

Uses strictly parameterized SQL queries (`?` placeholders) to prevent SQL injection.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


VALID_SEVERITIES = ("CRITICAL", "HIGH", "MEDIUM", "LOW")
VALID_STATUSES = ("open", "triaged", "mitigated", "verified")
SEVERITY_CVSS_DEFAULTS = {
    "CRITICAL": 9.4,
    "HIGH": 7.8,
    "MEDIUM": 5.3,
    "LOW": 2.9,
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


class VulnerabilityDB:
    """Thread-safe SQLite repository creating short-lived connections per operation."""

    def __init__(self, db_path: str | Path = "exposure.db") -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=15)
        conn.row_factory = sqlite3.Row
        return conn

    def init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS vulnerabilities (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    vuln_key TEXT NOT NULL UNIQUE,
                    title TEXT NOT NULL,
                    severity TEXT NOT NULL CHECK(severity IN ('CRITICAL','HIGH','MEDIUM','LOW')),
                    cvss REAL NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('open','triaged','mitigated','verified')),
                    asset TEXT NOT NULL,
                    source TEXT NOT NULL,
                    file_path TEXT DEFAULT '',
                    line_no INTEGER DEFAULT 0,
                    recommendation TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS scan_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    target_path TEXT NOT NULL,
                    findings_count INTEGER NOT NULL,
                    critical_count INTEGER NOT NULL,
                    high_count INTEGER NOT NULL,
                    scanned_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def count(self) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM vulnerabilities").fetchone()
            return int(row["cnt"])

    def list_vulnerabilities(
        self,
        severity: str | None = None,
        status: str | None = None,
        query: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []

        if severity and severity.upper() in VALID_SEVERITIES:
            clauses.append("severity = ?")
            params.append(severity.upper())

        if status and status.lower() in VALID_STATUSES:
            clauses.append("status = ?")
            params.append(status.lower())

        if query and query.strip():
            like = f"%{query.strip()}%"
            clauses.append("(vuln_key LIKE ? OR title LIKE ? OR asset LIKE ? OR file_path LIKE ?)")
            params.extend([like, like, like, like])

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT id, vuln_key, title, severity, cvss, status, asset, source,
                   file_path, line_no, recommendation, created_at, updated_at
            FROM vulnerabilities
            {where}
            ORDER BY
                CASE severity
                    WHEN 'CRITICAL' THEN 1
                    WHEN 'HIGH' THEN 2
                    WHEN 'MEDIUM' THEN 3
                    ELSE 4
                END,
                cvss DESC,
                id DESC
        """
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def get_vulnerability(self, vuln_id: int) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM vulnerabilities WHERE id = ?",
                (vuln_id,),
            ).fetchone()
            return dict(row) if row else None

    def upsert_vulnerability(self, payload: dict[str, Any]) -> dict[str, Any]:
        vuln_key = str(payload.get("vuln_key", "")).strip()
        title = str(payload.get("title", "")).strip()
        if not vuln_key or not title:
            raise ValueError("Fields 'vuln_key' and 'title' are required.")

        severity = str(payload.get("severity", "MEDIUM")).upper()
        if severity not in VALID_SEVERITIES:
            raise ValueError(f"Invalid severity '{severity}'. Allowed: {VALID_SEVERITIES}")

        status = str(payload.get("status", "open")).lower()
        if status not in VALID_STATUSES:
            raise ValueError(f"Invalid status '{status}'. Allowed: {VALID_STATUSES}")

        raw_cvss = payload.get("cvss")
        if raw_cvss is None or raw_cvss == "":
            cvss = SEVERITY_CVSS_DEFAULTS[severity]
        else:
            cvss = float(raw_cvss)
            if not (0.0 <= cvss <= 10.0):
                raise ValueError("CVSS score must be between 0.0 and 10.0.")

        asset = str(payload.get("asset", "core-service")).strip() or "core-service"
        source = str(payload.get("source", "manual")).strip() or "manual"
        file_path = str(payload.get("file_path", "")).strip()
        line_no = int(payload.get("line_no", 0) or 0)
        recommendation = str(payload.get("recommendation", "")).strip()
        now = utc_now()

        with self._connect() as conn:
            existing = conn.execute(
                "SELECT id FROM vulnerabilities WHERE vuln_key = ?",
                (vuln_key,),
            ).fetchone()
            if existing:
                conn.execute(
                    """
                    UPDATE vulnerabilities
                    SET title = ?, severity = ?, cvss = ?, asset = ?, source = ?,
                        file_path = ?, line_no = ?, recommendation = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        title, severity, round(cvss, 1), asset, source,
                        file_path, line_no, recommendation, now, existing["id"],
                    ),
                )
                row_id = int(existing["id"])
            else:
                cur = conn.execute(
                    """
                    INSERT INTO vulnerabilities
                        (vuln_key, title, severity, cvss, status, asset, source,
                         file_path, line_no, recommendation, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        vuln_key, title, severity, round(cvss, 1), status, asset, source,
                        file_path, line_no, recommendation, now, now,
                    ),
                )
                row_id = int(cur.lastrowid)
            conn.commit()
            row = conn.execute("SELECT * FROM vulnerabilities WHERE id = ?", (row_id,)).fetchone()
            return dict(row)

    def update_status(self, vuln_id: int, status: str) -> dict[str, Any] | None:
        normalized = status.strip().lower()
        if normalized not in VALID_STATUSES:
            raise ValueError(f"Invalid status '{status}'. Allowed: {VALID_STATUSES}")
        now = utc_now()
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE vulnerabilities SET status = ?, updated_at = ? WHERE id = ?",
                (normalized, now, vuln_id),
            )
            conn.commit()
            if cur.rowcount == 0:
                return None
            row = conn.execute("SELECT * FROM vulnerabilities WHERE id = ?", (vuln_id,)).fetchone()
            return dict(row)

    def delete_vulnerability(self, vuln_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM vulnerabilities WHERE id = ?", (vuln_id,))
            conn.commit()
            return cur.rowcount > 0

    def record_scan(self, target_path: str, findings: list[dict[str, Any]]) -> dict[str, Any]:
        crit = sum(1 for f in findings if f.get("severity") == "CRITICAL")
        high = sum(1 for f in findings if f.get("severity") == "HIGH")
        now = utc_now()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO scan_runs (target_path, findings_count, critical_count, high_count, scanned_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (target_path, len(findings), crit, high, now),
            )
            conn.commit()
            return {
                "id": int(cur.lastrowid),
                "target_path": target_path,
                "findings_count": len(findings),
                "critical_count": crit,
                "high_count": high,
                "scanned_at": now,
            }

    def summary(self) -> dict[str, Any]:
        items = self.list_vulnerabilities()
        by_severity = {k: 0 for k in VALID_SEVERITIES}
        by_status = {k: 0 for k in VALID_STATUSES}
        for item in items:
            sev = item["severity"]
            st = item["status"]
            if sev in by_severity:
                by_severity[sev] += 1
            if st in by_status:
                by_status[st] += 1

        total = len(items)
        resolved = by_status["mitigated"] + by_status["verified"]
        avg_cvss = round(sum(float(i["cvss"]) for i in items) / total, 2) if total else 0.0
        unresolved = [i for i in items if i["status"] in ("open", "triaged")]
        penalty = sum(
            14 if i["severity"] == "CRITICAL" else
            8 if i["severity"] == "HIGH" else
            3 if i["severity"] == "MEDIUM" else 1
            for i in unresolved
        )
        posture_score = max(0, min(100, 100 - penalty))

        with self._connect() as conn:
            scans = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM scan_runs ORDER BY id DESC LIMIT 5"
                ).fetchall()
            ]

        return {
            "total": total,
            "unresolved": len(unresolved),
            "remediation_rate": round((resolved / total) * 100, 1) if total else 100.0,
            "avg_cvss": avg_cvss,
            "posture_score": posture_score,
            "by_severity": by_severity,
            "by_status": by_status,
            "recent_scans": scans,
        }
