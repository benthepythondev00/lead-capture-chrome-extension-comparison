"""Unit tests for the 2026 Chrome lead capture extension comparison dataset, benchmark script, and README."""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import lead_capture_benchmark as bench  # noqa: E402


BANNED_SLOP_WORDS = [
    "delve",
    "seamless",
    "seamlessly",
    "leverage",
    "leveraging",
    "game-changer",
    "game changer",
    "unlock",
    "unlocking",
    "supercharge",
    "revolutionize",
    "cutting-edge",
]


class TestLeadCaptureBenchmark(unittest.TestCase):
    def setUp(self) -> None:
        self.dataset = bench.load_dataset()
        self.products = self.dataset["products"]

    def test_dataset_has_all_seven_verified_tools(self) -> None:
        ids = {p["id"] for p in self.products}
        self.assertEqual(
            ids,
            {"leadsnap", "apollo", "hunter", "lusha", "wiza", "surfe", "waalaxy"},
        )
        self.assertIn("Disclosure:", self.dataset["disclosure"])

    def test_tco_math_matches_published_entry_plans(self) -> None:
        rows = {r["id"]: r for r in bench.compute_tco_rows(self.products)}
        # LeadSnap lifetime $9 stays $9 over 1, 3, and 5 years
        self.assertEqual(rows["leadsnap"]["best_path"], "One-time")
        self.assertEqual((rows["leadsnap"]["y1"], rows["leadsnap"]["y3"], rows["leadsnap"]["y5"]), (9.0, 9.0, 9.0))
        # Hunter Starter annual $408/yr
        self.assertEqual(rows["hunter"]["best_path"], "Annual")
        self.assertEqual((rows["hunter"]["y1"], rows["hunter"]["y3"], rows["hunter"]["y5"]), (408.0, 1224.0, 2040.0))
        # Lusha Starter annual $449.10/yr
        self.assertEqual(rows["lusha"]["y1"], 449.1)
        self.assertEqual(rows["lusha"]["y5"], 2245.5)
        # Surfe Essential annual $468/yr
        self.assertEqual(rows["surfe"]["y1"], 468.0)
        self.assertEqual(rows["surfe"]["y5"], 2340.0)
        # Apollo Basic annual $588/yr
        self.assertEqual(rows["apollo"]["y1"], 588.0)
        self.assertEqual(rows["apollo"]["y5"], 2940.0)
        # Wiza Starter monthly $49/mo = $588/yr
        self.assertEqual(rows["wiza"]["best_path"], "Monthly")
        self.assertEqual(rows["wiza"]["y1"], 588.0)
        self.assertEqual(rows["wiza"]["y5"], 2940.0)
        # Waalaxy Pro annual EUR 228/yr
        self.assertEqual(rows["waalaxy"]["currency"], "EUR")
        self.assertEqual(rows["waalaxy"]["y1"], 228.0)
        self.assertEqual(rows["waalaxy"]["y5"], 1140.0)

    def test_each_buyer_scenario_has_expected_winner(self) -> None:
        scenarios = bench.score_scenarios(self.products)
        self.assertEqual(scenarios["no_account_local_freelance_capture"][0][0], "LeadSnap")
        self.assertEqual(scenarios["all_in_one_b2b_database_and_sequences"][0][0], "Apollo.io")
        self.assertEqual(scenarios["domain_email_finder_and_verifier"][0][0], "Hunter.io")
        self.assertEqual(scenarios["direct_dial_b2b_phone_enrichment"][0][0], "Lusha")
        self.assertEqual(scenarios["linkedin_to_crm_sync_overlay"][0][0], "Surfe (formerly Leadjet)")
        self.assertEqual(scenarios["automated_linkedin_outreach_campaigns"][0][0], "Waalaxy")

    def test_readme_has_disclosure_and_zero_ai_slop(self) -> None:
        readme_path = ROOT / "README.md"
        self.assertTrue(readme_path.exists(), "README.md must exist")
        text = readme_path.read_text(encoding="utf-8")
        # Honest upfront disclosure
        self.assertIn("Disclosure: I built and run LeadSnap", text[:600])
        # Zero em dashes or en dashes
        self.assertNotIn("\u2014", text, "README must not contain em dashes")
        self.assertNotIn("\u2013", text, "README must not contain en dashes")
        # Zero AI slop buzzwords
        lower = text.lower()
        for word in BANNED_SLOP_WORDS:
            self.assertIsNone(
                re.search(rf"\b{re.escape(word)}\b", lower),
                f"Banned AI-slop term found in README: {word}",
            )


if __name__ == "__main__":
    unittest.main()
