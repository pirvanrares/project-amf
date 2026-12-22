"""Seed vulnerability entries populated on first startup for demo dashboards."""

from __future__ import annotations

from db import VulnerabilityDB

SAMPLE_FINDINGS = [
    {
        "vuln_key": "CVE-2026-1042",
        "title": "Unparameterized query in legacy billing report endpoint",
        "severity": "CRITICAL",
        "cvss": 9.6,
        "status": "open",
        "asset": "billing-api",
        "source": "advisory-feed",
        "file_path": "services/billing/reports.py",
        "line_no": 84,
        "recommendation": "Convert formatted SQL string to parameterized placeholders.",
    },
    {
        "vuln_key": "CVE-2026-1188",
        "title": "Subprocess shell expansion in archive export worker",
        "severity": "HIGH",
        "cvss": 8.4,
        "status": "triaged",
        "asset": "export-worker",
        "source": "sast-audit",
        "file_path": "workers/exporter.py",
        "line_no": 41,
        "recommendation": "Use subprocess.run argument list with shell=False.",
    },
    {
        "vuln_key": "CVE-2026-0914",
        "title": "Unsafe pickle deserialization on cached session token",
        "severity": "HIGH",
        "cvss": 8.0,
        "status": "open",
        "asset": "auth-gateway",
        "source": "sast-audit",
        "file_path": "gateway/sessions.py",
        "line_no": 127,
        "recommendation": "Replace pickle with signed JSON tokens.",
    },
    {
        "vuln_key": "EXP-TLS-019",
        "title": "Legacy MD5 digest used for webhook signature checksum",
        "severity": "MEDIUM",
        "cvss": 5.4,
        "status": "mitigated",
        "asset": "webhook-relay",
        "source": "internal-review",
        "file_path": "relay/signatures.py",
        "line_no": 23,
        "recommendation": "Upgrade checksums to HMAC-SHA256.",
    },
    {
        "vuln_key": "EXP-HDR-007",
        "title": "Missing Content-Security-Policy header on dashboard responses",
        "severity": "MEDIUM",
        "cvss": 4.9,
        "status": "verified",
        "asset": "admin-portal",
        "source": "dast-check",
        "file_path": "web/headers.py",
        "line_no": 15,
        "recommendation": "Apply restrictive default-src 'self' CSP policy.",
    },
    {
        "vuln_key": "EXP-LOG-003",
        "title": "Verbose stack trace exposed in non-production health route",
        "severity": "LOW",
        "cvss": 3.1,
        "status": "verified",
        "asset": "telemetry-svc",
        "source": "internal-review",
        "file_path": "telemetry/health.py",
        "line_no": 52,
        "recommendation": "Return generic error payload and log trace internally.",
    },
]


def ensure_seeded(db: VulnerabilityDB) -> int:
    if db.count() > 0:
        return 0
    for item in SAMPLE_FINDINGS:
        db.upsert_vulnerability(item)
    return len(SAMPLE_FINDINGS)
