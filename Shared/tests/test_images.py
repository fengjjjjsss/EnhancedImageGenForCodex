import contextlib
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[2]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "Shared/scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


postprocess = load("postprocess")
environment = load("environment_check")


class ImageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "source.png"
        image = Image.new("RGBA", (100, 80))
        image.paste((255, 0, 0, 255), (20, 10, 80, 70))
        image.save(self.source)

    def call(self, *args):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return postprocess.main([str(arg) for arg in args])

    def size(self, path):
        with Image.open(path) as image:
            return image.size

    def test_resize_and_preserve_original(self):
        before = self.source.read_bytes()
        output = self.root / "small.png"
        self.assertEqual(self.call("resize", self.source, output, "--width", 50, "--height", 50), 0)
        self.assertEqual(self.size(output), (50, 40))
        self.assertEqual(self.source.read_bytes(), before)
        self.assertEqual(self.call("resize", self.source, output, "--width", 50, "--height", 50), 1)

    def test_pad_trim_convert_and_check(self):
        trimmed = self.root / "trimmed.png"
        self.assertEqual(self.call("trim", self.source, trimmed), 0)
        self.assertEqual(self.size(trimmed), (60, 60))
        padded = self.root / "padded.png"
        self.assertEqual(self.call("pad", trimmed, padded, "--width", 120, "--height", 100, "--background", "white"), 0)
        self.assertEqual(self.size(padded), (120, 100))
        jpeg = self.root / "result.jpg"
        self.assertEqual(self.call("convert", padded, jpeg), 0)
        self.assertEqual(self.call("check", jpeg, "--width", 120, "--height", 100), 0)
        self.assertEqual(self.call("check", jpeg, "--width", 999), 1)
        self.assertEqual(self.call("convert", self.source, self.root / "alpha.jpg"), 1)

    def test_sheet_overflow_and_transparency(self):
        output = self.root / "sheet.png"
        self.assertEqual(self.call("sheet", self.source, self.source, "--output", output, "--cell-width", 110, "--cell-height", 90, "--columns", 2), 0)
        self.assertEqual(self.size(output), (220, 90))
        self.assertEqual(self.call("sheet", self.source, "--output", self.root / "bad.png", "--cell-width", 10, "--cell-height", 10), 1)
        with Image.open(output) as image:
            self.assertEqual(image.getpixel((0, 0))[3], 0)

    def test_model_review_is_small_and_preserves_sources(self):
        first = self.root / "first.png"
        second = self.root / "second.png"
        Image.effect_noise((1600, 1200), 80).convert("RGB").save(first)
        Image.effect_noise((1200, 1600), 80).convert("RGB").save(second)
        first_before = first.read_bytes()
        second_before = second.read_bytes()
        output = self.root / "review.jpg"
        self.assertEqual(
            self.call(
                "review", first, second,
                "--output", output,
                "--columns", 2,
                "--cell-size", 512,
                "--max-bytes", 90_000,
            ),
            0,
        )
        self.assertLessEqual(output.stat().st_size, 90_000)
        with Image.open(output) as review:
            self.assertEqual(review.format, "JPEG")
            self.assertLessEqual(max(review.size), 1024)
        self.assertEqual(first.read_bytes(), first_before)
        self.assertEqual(second.read_bytes(), second_before)
        self.assertEqual(
            self.call("review", first, "--output", output),
            1,
        )

    def test_invalid_inputs(self):
        self.assertEqual(self.call("trim", self.root / "missing.png", self.root / "x.png"), 1)
        empty = self.root / "empty.png"
        Image.new("RGBA", (10, 10)).save(empty)
        self.assertEqual(self.call("trim", empty, self.root / "x.png"), 1)
        self.assertEqual(self.call("pad", self.source, self.root / "x.png", "--width", 10, "--height", 10), 1)

    def test_local_mirror_is_exact_and_scoped(self):
        image = Image.new('RGB', (12, 10))
        for y in range(10):
            for x in range(12):
                image.putpixel((x, y), (x * 20, y * 20, x + y))
        before = image.tobytes()
        box = (2, 2, 10, 8)
        mirrored = postprocess.mirror_region(image, box, feather=0)
        for y in range(10):
            for x in range(12):
                expected = image.getpixel((11 - x, y)) if 2 <= x < 10 and 2 <= y < 8 else image.getpixel((x, y))
                self.assertEqual(mirrored.getpixel((x, y)), expected)
        self.assertEqual(image.tobytes(), before)

    def test_slanted_mirror_feather_and_invalid_selection(self):
        image = postprocess.read_image(self.source)
        box = (15, 5, 85, 75)
        mirrored = postprocess.mirror_region(image, box, 60, 40, 2)
        difference = ImageChops.difference(image, mirrored)
        self.assertEqual(difference.crop((0, 0, 100, 5)).getbbox(), None)
        self.assertEqual(difference.crop((0, 75, 100, 80)).getbbox(), None)
        self.assertEqual(difference.crop((0, 0, 15, 80)).getbbox(), None)
        self.assertEqual(difference.crop((85, 0, 100, 80)).getbbox(), None)
        self.assertEqual(self.call('mirror-region', self.source, self.root / 'mirror.jpg', '--box', 15, 5, 85, 75), 1)
        with self.assertRaises(ValueError):
            postprocess.mirror_region(image, (-1, 5, 50, 70))
        with self.assertRaises(ValueError):
            postprocess.mirror_region(image, box, 60, None)
        mask = Image.new('L', image.size, 0)
        mask.paste(255, (30, 20, 60, 50))
        masked = postprocess.mirror_region(image, box, 60, 40, 0, mask)
        for y in range(image.height):
            for x in range(image.width):
                if mask.getpixel((x, y)) == 0:
                    self.assertEqual(image.getpixel((x, y)), masked.getpixel((x, y)))

    def test_masked_object_mirror_keeps_background_and_original(self):
        image = Image.new('RGB', (40, 30), 'white')
        image.paste('black', (14, 10, 18, 20))
        mask = Image.new('L', image.size, 0)
        mask.paste(255, (14, 10, 18, 20))
        result = postprocess.mirror_object(image, (5, 5, 35, 25), mask, feather=0)
        self.assertEqual(result.getpixel((15, 15)), (255, 255, 255))
        self.assertEqual(result.getpixel((24, 15)), (0, 0, 0))
        self.assertEqual(image.getpixel((15, 15)), (0, 0, 0))
        for y in range(30):
            for x in range(40):
                if not (5 <= x < 35 and 5 <= y < 25):
                    self.assertEqual(result.getpixel((x, y)), image.getpixel((x, y)))

    def test_environment_is_honest_and_root_scoped(self):
        report = environment.inspect_environment(self.root)
        self.assertFalse(report["ok"])
        self.assertEqual(report["imagegen"]["status"], "requires_session_verification")
        self.assertEqual(report["skill"]["session_discovery"], "not_verified_by_script")
        for directory in environment.REQUIRED_DIRECTORIES:
            (self.root / directory).mkdir(parents=True, exist_ok=True)
        skill = self.root / ".agents/skills/enhanced-imagegen/SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_text("test", encoding="utf-8")
        report = environment.inspect_environment(self.root)
        self.assertTrue(all(report["directories"].values()))
        self.assertTrue(report["skill"]["file_exists"])


if __name__ == "__main__":
    unittest.main()
