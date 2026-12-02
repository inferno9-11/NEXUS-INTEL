"""Production security, SSRF, session isolation, recovery, and header tests."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from backend.app import create_app
from backend.config import CONFIG
from backend.database import GraphDatabase
from backend.security import is_safe_public_url


class TestProductionSecurity(unittest.TestCase):
    def test_ssrf_blocks_private_and_metadata_urls(self):
        for bad in (
            "http://127.0.0.1:5000",
            "http://localhost:8080/admin",
            "http://169.254.169.254/latest/meta-data/",
            "http://10.0.0.1/internal",
            "http://192.168.1.1/",
            "file:///etc/passwd",
        ):
            ok, _ = is_safe_public_url(bad)
            self.assertFalse(ok, f"Expected SSRF block for {bad}")

        ok_pub, _ = is_safe_public_url("https://www.stl.tech")
        self.assertTrue(ok_pub)

    def test_session_isolation_demo_protection_and_interrupted_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "prod.db"
            db = GraphDatabase(db_path=db_path)

            # Simulate a job interrupted by container restart
            interrupted = db.create_investigation(
                company_name="Interrupted Corp",
                target_input_name="Jane Doe",
                target_input_title="CEO",
                session_id="sess_alpha",
            )
            db.update_investigation(interrupted["id"], status="researching")

            app = create_app(db=db, seed_demos=True)
            client = app.test_client()

            # Interrupted job should be recovered as 'interrupted'
            recovered = db.get_investigation(interrupted["id"])
            self.assertEqual(recovered["status"], "interrupted")

            # Security headers present on /api/health
            h = client.get("/api/health")
            self.assertEqual(h.status_code, 200)
            self.assertEqual(h.headers.get("X-Content-Type-Options"), "nosniff")
            self.assertEqual(h.headers.get("X-Frame-Options"), "DENY")

            # Runtime config modification blocked when allow_runtime_key_edit is False
            prev_edit = CONFIG.allow_runtime_key_edit
            CONFIG.allow_runtime_key_edit = False
            try:
                res_cfg = client.post("/api/config", json={"gemini_api_key": "evil"})
                self.assertEqual(res_cfg.status_code, 403)
            finally:
                CONFIG.allow_runtime_key_edit = prev_edit

            # Demo accounts cannot be deleted
            res_del_demo = client.delete("/api/investigations/inv_hul_priya_nair")
            self.assertEqual(res_del_demo.status_code, 403)

            # Session isolation: sess_beta cannot see or delete sess_alpha's investigation
            res_beta_list = client.get("/api/investigations", headers={"X-Session-Id": "sess_beta"})
            beta_ids = {i["id"] for i in res_beta_list.get_json()["investigations"]}
            self.assertIn("inv_hul_priya_nair", beta_ids)
            self.assertNotIn(interrupted["id"], beta_ids)

            res_beta_del = client.delete(
                f"/api/investigations/{interrupted['id']}", headers={"X-Session-Id": "sess_beta"}
            )
            self.assertEqual(res_beta_del.status_code, 403)

            # SSRF check via POST /api/investigations
            res_ssrf = client.post(
                "/api/investigations",
                headers={"X-Session-Id": "sess_beta"},
                json={
                    "company_name": "Evil Corp",
                    "company_website": "http://169.254.169.254/latest/meta-data/",
                    "target_input_name": "Admin",
                    "target_input_title": "CEO",
                    "auto_start": False,
                },
            )
            self.assertEqual(res_ssrf.status_code, 400)
