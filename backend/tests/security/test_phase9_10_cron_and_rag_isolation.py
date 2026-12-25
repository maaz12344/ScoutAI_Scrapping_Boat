"""Pure-stdlib security and unit tests for Phase 9 cron/diffing & Phase 10 vector math."""

from __future__ import annotations

from datetime import datetime, timezone
import math
import unittest

from app.services.cron_utils import CronValidationError, compute_next_run, parse_cron_expression
from app.services.monitoring_service import compute_content_change
from app.services.vector_math import cosine_similarity, hash_text_embedding


class Phase9And10CoreUnitTests(unittest.TestCase):
    def test_cron_parser_aliases_ranges_and_validation(self) -> None:
        daily_mins, daily_hrs, *_ = parse_cron_expression("@daily")
        self.assertEqual(daily_mins, {0})
        self.assertEqual(daily_hrs, {9})

        step_mins, step_hrs, *_ = parse_cron_expression("*/15 9-17 * * 1-5")
        self.assertEqual(step_mins, {0, 15, 30, 45})
        self.assertEqual(step_hrs, set(range(9, 18)))

        base = datetime(2026, 12, 25, 8, 50, tzinfo=timezone.utc)
        next_dt = compute_next_run("0 9 * * *", after=base)
        self.assertEqual(next_dt, datetime(2026, 12, 25, 9, 0, tzinfo=timezone.utc))

        with self.assertRaises(CronValidationError):
            parse_cron_expression("invalid cron")

        with self.assertRaises(CronValidationError):
            parse_cron_expression("99 25 * * *")

    def test_website_change_monitoring_baseline_and_diff(self) -> None:
        baseline = compute_content_change(
            previous_hash=None,
            previous_excerpt=None,
            current_text="Release v1.0. Pricing starts at $20 per month.",
        )
        self.assertFalse(baseline.changed)
        self.assertFalse(baseline.meaningful)

        same = compute_content_change(
            previous_hash=baseline.new_hash,
            previous_excerpt=baseline.new_excerpt,
            current_text="  Release   v1.0.   Pricing starts at $20 per month. ",
        )
        self.assertFalse(same.changed)
        self.assertEqual(same.change_ratio, 0.0)

        changed = compute_content_change(
            previous_hash=baseline.new_hash,
            previous_excerpt=baseline.new_excerpt,
            current_text="Release v2.0! New enterprise tier announced with annual discount and API access.",
        )
        self.assertTrue(changed.changed)
        self.assertTrue(changed.meaningful)
        self.assertGreater(changed.change_ratio, 0.1)
        self.assertIn("Content changed", changed.diff_summary)

    def test_hash_embedding_normalization_and_similarity_ranking(self) -> None:
        v_rust_a = hash_text_embedding("Remote Rust systems engineer distributed storage")
        v_rust_b = hash_text_embedding("Senior Rust developer remote backend systems")
        v_cooking = hash_text_embedding("Sourdough bread fermentation baking oven recipe")

        norm = math.sqrt(sum(x * x for x in v_rust_a))
        self.assertAlmostEqual(norm, 1.0, places=3)

        sim_related = cosine_similarity(v_rust_a, v_rust_b)
        sim_unrelated = cosine_similarity(v_rust_a, v_cooking)
        self.assertGreater(sim_related, sim_unrelated)
        self.assertEqual(cosine_similarity([1.0, 0.0], [1.0]), 0.0)


if __name__ == "__main__":
    unittest.main()
