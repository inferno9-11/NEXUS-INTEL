"""End-to-end Flask API tests for investigations, profiles, shortest paths, and config."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from backend.app import create_app
from backend.config import CONFIG
from backend.database import GraphDatabase


class TestApiE2E(unittest.TestCase):
    def test_api_end_to_end_flows(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = GraphDatabase(db_path=Path(tmp) / "e2e.db")
            app = create_app(db=db, seed_demos=True)
            client = app.test_client()

            res = client.get("/api/health")
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.get_json()["status"], "ok")

            prev_edit = CONFIG.allow_runtime_key_edit
            CONFIG.allow_runtime_key_edit = True
            try:
                res_cfg = client.post("/api/config", json={"gemini_api_key": "secret_test_value"})
                self.assertEqual(res_cfg.status_code, 200)
                cfg_body = res_cfg.get_json()
                self.assertTrue(cfg_body["has_gemini_key"])
                self.assertNotIn("secret_test_value", str(cfg_body))
                client.post("/api/config", json={"gemini_api_key": ""})
            finally:
                CONFIG.allow_runtime_key_edit = prev_edit

            res_list = client.get("/api/investigations")
            self.assertEqual(res_list.status_code, 200)
            invs = res_list.get_json()["investigations"]
            companies = {i["company_name"] for i in invs}
            assert "Hindustan Unilever Limited" in companies
            assert "Infosys Limited" in companies

            hul_inv = next(i for i in invs if i["company_name"] == "Hindustan Unilever Limited")
            res_hul = client.get(f"/api/investigations/{hul_inv['id']}")
            self.assertEqual(res_hul.status_code, 200)
            hul_data = res_hul.get_json()
            self.assertGreaterEqual(len(hul_data["nodes"]), 25)
            self.assertGreaterEqual(len(hul_data["edges"]), 30)

            neelam = next(n for n in hul_data["nodes"] if n["name"] == "Neelam Dhawan")
            res_prof = client.get(f"/api/investigations/{hul_inv['id']}/nodes/{neelam['id']}")
            self.assertEqual(res_prof.status_code, 200)
            prof = res_prof.get_json()
            self.assertEqual(prof["node"]["name"], "Neelam Dhawan")
            self.assertTrue(prof["path_from_target"]["found"])
            self.assertGreaterEqual(len(prof["relationships"]), 3)

            fractal = next(n for n in hul_data["nodes"] if n["name"] == "Fractal Analytics Limited")
            res_path = client.get(
                f"/api/investigations/{hul_inv['id']}/path?source={hul_inv['target_node_id']}&target={fractal['id']}&confirmed_only=1"
            )
            self.assertEqual(res_path.status_code, 200)
            path = res_path.get_json()
            self.assertTrue(path["found"])
            self.assertEqual(path["hop_count"], 2)

            res_create = client.post(
                "/api/investigations",
                headers={"X-Session-Id": "test_session_1"},
                json={
                    "company_name": "Tata Motors Limited",
                    "company_website": "https://www.tatamotors.com",
                    "target_input_name": "Current CEO",
                    "target_input_title": "Managing Director and CEO",
                    "sales_offering": "Connected Vehicle AI",
                    "depth_mode": "level_2",
                    "auto_start": False,
                },
            )
            self.assertEqual(res_create.status_code, 201)
            created = res_create.get_json()
            self.assertEqual(created["company_name"], "Tata Motors Limited")

            res_del = client.delete(f"/api/investigations/{created['id']}", headers={"X-Session-Id": "test_session_1"})
            self.assertEqual(res_del.status_code, 200)
            self.assertTrue(res_del.get_json()["deleted"])
