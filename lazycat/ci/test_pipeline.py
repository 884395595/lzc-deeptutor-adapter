"""Checks for rejecting baseline regressions and delivery/test mismatches."""
import copy
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("pipeline", Path(__file__).with_name("pipeline.py"))
pipeline = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pipeline)


class DeliveryGuards(unittest.TestCase):
    def test_initial_upgrade_uses_the_tested_public_digest(self):
        image = pipeline.upgrade_baseline_image(pipeline.BASELINE["images"]["deeptutor"], {})
        self.assertEqual(image, pipeline.BASELINE["public_pull_images"]["deeptutor"])
        self.assertIn("@sha256:", image)

    def test_later_upgrade_matches_runtime_to_immutable_source(self):
        runtime = "registry.lazycat.cloud/example/deeptutor:next"
        source = "ghcr.io/884395595/lzc-deeptutor:1.7.6-123456789abc"
        digest = "sha256:" + "a" * 64
        state = {"images": [{"id": "deeptutor", "runtime_ref": runtime,
                             "source_ref": source, "source_digest": digest}]}
        self.assertEqual(pipeline.upgrade_baseline_image(runtime, state), source + "@" + digest)
        with self.assertRaises(ValueError):
            pipeline.upgrade_baseline_image(runtime + "-mismatch", state)
        state["images"][0]["source_digest"] = ""
        with self.assertRaises(ValueError):
            pipeline.upgrade_baseline_image(runtime, state)

    def test_stable_floor(self):
        for value in ("1.5.8", "1.7.4", "1.7.5"):
            self.assertFalse(pipeline.eligible({"version": value}))
        for value in ("1.7.6", "1.8.0", "2.0.0"):
            self.assertTrue(pipeline.eligible({"version": value}))
        with self.assertRaises(ValueError):
            pipeline.eligible({"version": "1.7.6-rc.1"})

    def test_delivery_must_match_both_tested_digests(self):
        images = {
            "deeptutor": "ghcr.io/884395595/lzc-deeptutor@sha256:" + "a" * 64,
            "runner": "ghcr.io/884395595/lzc-deeptutor-runner@sha256:" + "b" * 64,
        }
        text = "services:\n"
        for key, service in (("deeptutor", "deeptutor"), ("runner", "sandbox-runner")):
            repo, digest = images[key].split("@")
            text += f"  {service}:\n    # upstream: {repo}:1.7.6-123456789abc@{digest}\n    image: registry.lazycat.cloud/test/{key}:copied\n"
        pipeline.verify_delivery(text, {"images": images})
        wrong = copy.deepcopy(images)
        wrong["runner"] = wrong["runner"].replace("b" * 64, "c" * 64)
        with self.assertRaises(ValueError):
            pipeline.verify_delivery(text, {"images": wrong})
        with self.assertRaises(ValueError):
            pipeline.verify_delivery(text.replace("registry.lazycat.cloud/", "ghcr.io/"), {"images": images})
        with self.assertRaises(ValueError):
            pipeline.verify_delivery(text.replace("# upstream:", "# removed:"), {"images": images})


if __name__ == "__main__":
    unittest.main()
