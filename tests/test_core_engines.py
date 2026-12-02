"""Unit tests for Entity Resolution, Evidence Verification, Tenure Overlap, Contact Discovery, and Graph DB."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from backend.agent.contact_finder import ContactDiscoveryEngine
from backend.agent.entity_resolver import EntityResolutionEngine
from backend.agent.verifier import EvidenceVerificationEngine, check_tenure_overlap
from backend.database import GraphDatabase
from backend.seed.verified_accounts import seed_hul_investigation, seed_infosys_investigation


class TestCoreEngines(unittest.TestCase):
    def test_entity_resolution_homonym_protection(self):
        resolver = EntityResolutionEngine()
        existing = [
            {
                "id": "per_rajesh_1",
                "name": "Rajesh Sharma",
                "node_type": "person",
                "current_company": "Hindustan Unilever Limited",
                "aliases": [],
                "career_history": [{"company": "Hindustan Unilever Limited", "title": "VP Sales"}],
                "board_memberships": [],
            }
        ]
        same = resolver.resolve_existing_node(existing, "Rajesh Sharma", "person", current_company="Hindustan Unilever")
        self.assertIsNotNone(same)
        self.assertEqual(same["id"], "per_rajesh_1")

        diff = resolver.resolve_existing_node(existing, "Rajesh Sharma", "person", current_company="Reliance Retail")
        self.assertIsNone(diff)

    def test_tenure_overlap_verification(self):
        career_a = [{"company": "Hindustan Unilever Limited", "title": "ED Home Care", "start_year": 2014, "end_year": 2020}]
        career_b = [{"company": "Hindustan Unilever Limited", "title": "CMD", "start_year": 2013, "end_year": 2023}]
        career_c = [{"company": "Hindustan Unilever Limited", "title": "CFO", "start_year": 2000, "end_year": 2009}]

        ok_ab, span_ab = check_tenure_overlap(career_a, career_b, "Hindustan Unilever Limited")
        self.assertTrue(ok_ab)
        self.assertEqual(span_ab, "2014 – 2020")

        ok_ac, span_ac = check_tenure_overlap(career_a, career_c, "Hindustan Unilever Limited")
        self.assertFalse(ok_ac)
        self.assertEqual(span_ac, "")

    def test_verifier_confidence_and_conflict_detection(self):
        verifier = EvidenceVerificationEngine()
        conf, is_conf, src_type = verifier.score_confidence(
            source_url="https://www.hul.co.in/our-company/leadership/",
            evidence_text="Priya Nair assumed office as CEO and Managing Director on August 1, 2025.",
            company_website="https://www.hul.co.in",
            category="current_company",
        )
        self.assertEqual(conf, "confirmed")
        self.assertTrue(is_conf)
        self.assertEqual(src_type, "official_company")

        inf_conf, inf_flag, _ = verifier.score_confidence(
            source_url="https://randomblog.example.org/post",
            evidence_text="Mentioned in passing.",
            category="public_social",
        )
        self.assertEqual(inf_conf, "possible_inferred")
        self.assertFalse(inf_flag)

        conflict = verifier.detect_title_conflicts("Chief Financial Officer", "Chief Marketing Officer", "https://example.com")
        self.assertIsNotNone(conflict)
        self.assertIn("Title variation observed", conflict)

    def test_contact_discovery_marks_inferred_email_unverified(self):
        finder = ContactDiscoveryEngine()
        channels = finder.extract_from_texts(
            person_name="Priya Nair",
            company_name="Hindustan Unilever Limited",
            company_website="https://www.hul.co.in",
            fetched_pages=[
                {
                    "url": "https://www.hul.co.in/contact/",
                    "text": "Investor Relations Desk: investor.relations@hul.co.in Phone: +91 22 5043 3000",
                }
            ],
            search_results=[],
        )
        official_emails = [c for c in channels if c["channel_type"] == "official_email"]
        inferred_emails = [c for c in channels if c["channel_type"] == "inferred_email"]
        self.assertTrue(any(c["value"] == "investor.relations@hul.co.in" and c["verified"] is True for c in official_emails))
        self.assertEqual(len(inferred_emails), 1)
        self.assertFalse(inferred_emails[0]["verified"])
        self.assertTrue(inferred_emails[0]["is_inferred"])

    def test_hul_and_infosys_graphs_and_shortest_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = GraphDatabase(db_path=Path(tmp) / "test_graph.db")
            hul = seed_hul_investigation(db)
            infy = seed_infosys_investigation(db)

            self.assertEqual(hul["verified_target_name"], "Priya Nair")
            self.assertGreaterEqual(hul["stats"]["node_count"], 25)
            self.assertGreaterEqual(hul["stats"]["edge_count"], 30)

            self.assertEqual(infy["verified_target_name"], "Salil Parekh")
            self.assertGreaterEqual(infy["stats"]["node_count"], 14)

            nodes = db.get_nodes(hul["id"])
            priya = next(n for n in nodes if n["name"] == "Priya Nair")
            salil = next(n for n in nodes if n["name"] == "Salil Parekh")
            path = db.find_shortest_path(hul["id"], priya["id"], salil["id"], confirmed_only=True)
            self.assertTrue(path["found"])
            self.assertEqual(path["hop_count"], 3)
            path_names = [n["name"] for n in path["nodes"]]
            self.assertIn("Priya Nair", path_names)
            self.assertIn("Salil Parekh", path_names)
            self.assertIn("Infosys Limited", path_names)
