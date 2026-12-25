"""Pure-stdlib security and export unit tests for local login tokens and CSV/JSON exports."""

from __future__ import annotations

import csv
from datetime import datetime, timezone
from io import StringIO
import json
from types import SimpleNamespace
import unittest

from app.services.export_service import ExportService, neutralize_spreadsheet_formula
from app.services.security_tokens import (
    TokenValidationError,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


class LocalAuthTokensAndExportSecurityTest(unittest.TestCase):
    def test_scrypt_password_hashing_and_verification(self) -> None:
        encoded = hash_password("StrongPass!2026")
        self.assertTrue(encoded.startswith("scrypt$"))
        self.assertTrue(verify_password("StrongPass!2026", encoded))
        self.assertFalse(verify_password("WrongPass!2026", encoded))
        self.assertFalse(verify_password("StrongPass!2026", "invalid-format"))

    def test_hs256_jwt_roundtrip_and_tamper_rejection(self) -> None:
        secret = "unit-test-ephemeral-signing-key-32bytes!"
        token = create_access_token(
            user_id=7,
            email="admin@example.com",
            role="admin",
            secret_key=secret,
            expire_minutes=30,
        )
        claims = decode_access_token(token, secret_key=secret)
        self.assertEqual(claims["sub"], "7")
        self.assertEqual(claims["email"], "admin@example.com")
        self.assertEqual(claims["role"], "admin")

        # Tamper payload character
        parts = token.split(".")
        tampered = f"{parts[0]}.{parts[1][:-1]}A.{parts[2]}"
        with self.assertRaises(TokenValidationError):
            decode_access_token(tampered, secret_key=secret)

        # Wrong secret
        with self.assertRaises(TokenValidationError):
            decode_access_token(token, secret_key="wrong-secret")

        # Expired token
        expired = create_access_token(
            user_id=7,
            email="admin@example.com",
            role="admin",
            secret_key=secret,
            expire_minutes=-1,
        )
        with self.assertRaises(TokenValidationError):
            decode_access_token(expired, secret_key=secret)

    def test_formula_injection_neutralization_and_csv_json_exports(self) -> None:
        self.assertEqual(neutralize_spreadsheet_formula("=cmd|' /C calc'!A0"), "'=cmd|' /C calc'!A0")
        self.assertEqual(neutralize_spreadsheet_formula("+1+1"), "'+1+1")
        self.assertEqual(neutralize_spreadsheet_formula("@SUM(A1:A2)"), "'@SUM(A1:A2)")
        self.assertEqual(neutralize_spreadsheet_formula("Safe Title"), "Safe Title")

        now = datetime.now(timezone.utc)
        job = SimpleNamespace(
            id=12,
            job_type=SimpleNamespace(value="search"),
            status=SimpleNamespace(value="COMPLETED"),
            query_text="ai agents",
            target_url=None,
            total_found=1,
            duplicates_skipped=0,
            ai_summary="AI agents improved structured scraping.",
            ai_insights={"is_ai_generated": True, "key_takeaways": ["Bounded execution works."]},
            created_at=now,
            completed_at=now,
        )
        items = [
            SimpleNamespace(
                id=1,
                title="=HYPERLINK(\"http://evil.test\",\"Click\")",
                url="https://example.com/1",
                canonical_url="https://example.com/1",
                source_name="Hacker News",
                raw_excerpt="+cmd injection test",
                structured_data={"points": 42},
                published_at=now,
                collected_at=now,
            )
        ]

        svc = ExportService()
        csv_artifact = svc.export_job(job=job, results=items, fmt="csv")  # type: ignore[arg-type]
        self.assertEqual(csv_artifact.filename, "scoutai_job_12.csv")
        decoded_csv = csv_artifact.content.decode("utf-8-sig")
        rows = list(csv.DictReader(StringIO(decoded_csv)))
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["title"].startswith("'="))
        self.assertTrue(rows[0]["raw_excerpt"].startswith("'+"))

        json_artifact = svc.export_job(job=job, results=items, fmt="json")  # type: ignore[arg-type]
        parsed = json.loads(json_artifact.content.decode("utf-8"))
        self.assertEqual(parsed["job"]["id"], 12)
        self.assertTrue(parsed["ai_analysis"]["is_ai_generated"])
        self.assertEqual(len(parsed["results"]), 1)


if __name__ == "__main__":
    unittest.main()
