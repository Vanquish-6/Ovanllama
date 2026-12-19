"""Registry fit ratings and profile rules. No Ollama process required."""

from __future__ import annotations

import unittest

from agents import suggest_profile
from ovanllama.hardware import match_tier
from ovanllama.models import (
    curated_models,
    hardware_tiers,
    model_by_id,
    profile_runtime,
    pull_decision,
    rate_fit,
    registry_profiles,
    render_modelfile,
)


class FitTests(unittest.TestCase):
    def test_laptop_card_colors(self) -> None:
        self.assertEqual(rate_fit(5.2, 32, 6), "fits_gpu")
        self.assertEqual(rate_fit(0.99, 32, 6), "fits_gpu")
        self.assertEqual(rate_fit(6.6, 32, 6), "fits_ram")
        self.assertEqual(rate_fit(22, 32, 6), "fits_ram")
        self.assertEqual(rate_fit(37, 32, 6), "too_large")

    def test_small_model_without_gpu_still_runs(self) -> None:
        self.assertEqual(rate_fit(1.5, 8, None), "fits_gpu")
        self.assertEqual(rate_fit(9, 8, None), "too_large")

    def test_qwen4_fits_by_resident_memory_not_download_size(self) -> None:
        hardware = {"ram_gb": 32, "vram_gb": 6}
        self.assertIsNone(pull_decision("qwen4:35b-a3b", hardware))
        self.assertEqual(rate_fit(37, 32, 6), "too_large")
        self.assertEqual(rate_fit(23, 32, 6), "fits_ram")

    def test_missing_tags_cannot_be_pulled(self) -> None:
        decision = pull_decision("qwen3-coder:8b", {"ram_gb": 32, "vram_gb": 6})
        self.assertEqual(decision["replacement"], "qwen3.5:9b")
        bare = pull_decision("qwen4:35b", {"ram_gb": 64, "vram_gb": 24})
        self.assertEqual(bare["replacement"], "qwen4:35b-a3b")

    def test_unknown_tags_stay_pullable(self) -> None:
        self.assertIsNone(pull_decision("some-custom:tag", {"ram_gb": 32, "vram_gb": 6}))


class RegistryTests(unittest.TestCase):
    def test_picker_keeps_the_old_sidebar_ids(self) -> None:
        ids = {row["id"] for row in curated_models()}
        self.assertIn("qwen2.5-coder:3b", ids)
        self.assertIn("qwen3:8b", ids)
        self.assertNotIn("qwen3-coder:8b", ids)
        self.assertNotIn("qwen4:35b", ids)

    def test_every_profile_points_at_a_real_base(self) -> None:
        for profile in registry_profiles():
            base = model_by_id(profile["base"])
            self.assertIsNotNone(base, profile["name"])
            self.assertNotEqual(base["status"], "not_found")

    def test_modelfile_does_not_bake_think(self) -> None:
        profile = profile_runtime("re-qwen4-fast")
        self.assertFalse(profile["think"])
        text = render_modelfile(
            {"name": "re-qwen4-fast", "num_ctx": 16384, "num_gpu": 12, "temperature": 0.2, "think": False, "system": "Hi"},
            "qwen3.5:35b-a3b",
        )
        self.assertIn("FROM qwen3.5:35b-a3b", text)
        self.assertNotIn("PARAMETER think", text)
        self.assertNotIn("PARAMETER num_gpu", text)
        self.assertIn("think is not a Modelfile parameter", text)

    def test_chat_options_leave_gpu_placement_to_ollama(self) -> None:
        runtime = profile_runtime("re-qwen4-fast", {"profiles": {"re-qwen4-fast": {"num_gpu": 10}}})
        self.assertNotIn("num_gpu", runtime["options"])
        self.assertEqual(runtime["options"]["num_ctx"], 16384)


class TierTests(unittest.TestCase):
    def test_laptop_tier(self) -> None:
        tiers = hardware_tiers()
        self.assertEqual(match_tier(32, 6, tiers), "laptop-32gb-6gb")
        self.assertEqual(match_tier(16, 0, tiers), "integrated-16gb")
        self.assertEqual(match_tier(64, 24, tiers), "desktop-high")

    def test_vram_keeps_a_32gb_laptop_out_of_the_heavy_bucket(self) -> None:
        self.assertEqual(suggest_profile(32, None, 6), "balanced")
        self.assertEqual(suggest_profile(32, None, 24), "heavy")
        self.assertEqual(suggest_profile(32, "heavy", 6), "heavy")


if __name__ == "__main__":
    unittest.main()
