import json
import tempfile
import unittest
from pathlib import Path

from scripts.her_content_package import (
    PackageValidationError, create_package, discover_slides, load_package,
    validate_package,
)


class ContentPackageTests(unittest.TestCase):
    def test_variable_slide_count_and_explicit_order(self):
        package = create_package("HER-TEST", ["cover.png", "detail.jpg", "map.webp"])
        self.assertEqual([x["index"] for x in package["slides"]], [1, 2, 3])
        self.assertEqual(len(package["slides"]), 3)

    def test_rejects_non_contiguous_order(self):
        data = create_package("HER-TEST", ["a.png", "b.png"])
        data["slides"][1]["index"] = 3
        with self.assertRaises(PackageValidationError):
            validate_package(data)

    def test_rejects_path_traversal(self):
        data = create_package("HER-TEST", ["a.png"])
        data["slides"][0]["file"] = "../a.png"
        with self.assertRaises(PackageValidationError):
            validate_package(data)

    def test_manifest_controls_asset_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in ("intro.png", "map.png", "detail.png"):
                (folder / name).write_bytes(b"asset")
            manifest = create_package("HER-08", ["map.png", "intro.png", "detail.png"])
            (folder / "package.json").write_text(json.dumps(manifest))
            self.assertEqual(
                [p.name for p in discover_slides(folder)],
                ["map.png", "intro.png", "detail.png"],
            )
            self.assertEqual(load_package(folder)["content_id"], "HER-08")

    def test_legacy_numbered_slides_remain_supported(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in ("slide-1.png", "slide-2.jpg", "slide-3.png"):
                (folder / name).write_bytes(b"asset")
            self.assertEqual(
                [p.name for p in discover_slides(folder)],
                ["slide-1.png", "slide-2.jpg", "slide-3.png"],
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
