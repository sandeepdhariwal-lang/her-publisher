import json
import tempfile
import shutil
import unittest
from pathlib import Path
from PIL import Image

from scripts.her_render import render_package
from her_platform.editorial import EditorialLifecycle, EditorialError


class HERRenderTests(unittest.TestCase):
    def test_reference_story_renders_ordered_4x5_jpegs_with_diagrams(self):
        root = Path(__file__).resolve().parents[1]
        package = root / "examples" / "reference-story"
        with tempfile.TemporaryDirectory() as tmp:
            approved_package = Path(tmp) / "reference-story"
            shutil.copytree(package, approved_package)
            EditorialLifecycle(approved_package).approve_content("CI test reviewer")
            output = Path(tmp) / "ready_slides"
            paths = render_package(approved_package, output)
            self.assertEqual(
                ["slide-1.jpg", "slide-2.jpg", "slide-3.jpg", "slide-4.jpg"],
                [path.name for path in paths],
            )
            for path in paths:
                with Image.open(path) as image:
                    self.assertEqual((1080, 1350), image.size)
                    self.assertEqual("JPEG", image.format)
                    # The schematic visual band must contain more than its caption.
                    crop = image.convert("RGB").crop((90, 970, 990, 1170))
                    pixels = list(crop.getdata())
                    non_background = sum(pixel != (244, 243, 239) for pixel in pixels)
                    self.assertGreater(non_background, 1200)
                self.assertLess(path.stat().st_size, 8 * 1024 * 1024)
            manifest = json.loads((output / "package.json").read_text())
            self.assertEqual([1, 2, 3, 4], [s["index"] for s in manifest["slides"]])
            self.assertEqual("original_schematic_diagrams", manifest["visual_mode"])

    def test_draft_package_cannot_be_rendered(self):
        root = Path(__file__).resolve().parents[1]
        package = root / "examples" / "reference-story"
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(EditorialError):
                render_package(package, Path(tmp) / "out")

    def test_rejects_non_contiguous_slide_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp)
            (package / "content.json").write_text(json.dumps({
                "content_id": "HER-TEST", "revision": 1,
                "slides": [{"slide_number": 2, "headline": "Title", "body": "Body"}]
            }))
            with self.assertRaises(EditorialError):
                render_package(package, package / "out")

    def test_rejects_unsupported_slide_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp)
            (package / "content.json").write_text(json.dumps({
                "content_id": "HER-TEST", "revision": 1,
                "slides": [
                    {"slide_number": i, "headline": "Title", "body": "Body"}
                    for i in range(1, 6)
                ]
            }))
            with self.assertRaises(EditorialError):
                render_package(package, package / "out")


if __name__ == "__main__":
    unittest.main()
