import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from assets import preview

ROOT = Path(__file__).resolve().parents[1]


def choose(name, keys, tags=(), *, mono=False, extra=(), limit=4):
    chars = {ord(ch) for key in keys for ch in preview.SAMPLES[key]}
    face = preview.Face(name, "", set(tags), chars.union(extra), mono, 0)
    return preview.choose(face, preview.DEFAULT.split(","), preview.SAMPLES, limit)


class SelectionTests(unittest.TestCase):
    def test_name_ranks_shared_coverage(self):
        keys = ["zh-cn", "zh-tw", "ja", "kana", "ko", "en"]
        for suffix, language in [
            ("SC", "zh-cn"),
            ("TC", "zh-tw"),
            ("JP", "ja"),
            ("KR", "ko"),
        ]:
            rows = choose("Noto Sans CJK " + suffix, keys, keys, limit=2)
            self.assertEqual(rows[0][0], language)
            self.assertEqual(len(rows), 2)
            if language == "ja":
                self.assertEqual(rows[1][0], "kana")

    def test_coverage_beats_language_hint(self):
        rows = choose("Example JP", ["zh-cn", "en"], ["ja"])
        self.assertEqual([key for key, _ in rows], ["zh-cn", "en"])

    def test_language_hint_breaks_tie(self):
        rows = choose("Mincho", ["ja", "zh-cn", "kana"], ["ja"])
        self.assertEqual(rows[0][0], "ja")

    def test_nerd_font(self):
        rows = choose(
            "Test Nerd Font", ["code", "en"], mono=True, extra=range(0xE000, 0xE100)
        )
        self.assertEqual([key for key, _ in rows], ["code", "en", "icons"])

    def test_icons_and_color_emoji(self):
        for family, key, start in [
            ("Font Awesome", "icons", 0xE000),
            ("Emoji", "emoji", 0x1F600),
        ]:
            points = range(start, start + 80)
            rows = choose(family, ["en"], extra=points)
            self.assertEqual(rows[0][0], key)
            self.assertTrue(all(ord(c) in points for c in rows[0][1]))

    def test_subset(self):
        self.assertEqual(choose("Subset", [], extra=[65, 66]), [("glyphs", "AB")])
        with self.assertRaises(ValueError):
            choose("Empty", [])


class RendererTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.output = self.root / "cache"

    def run_helper(self, path, index, *args):
        return subprocess.run(
            [
                sys.executable,
                "-I",
                ROOT / "assets/preview.py",
                path,
                self.output,
                str(index),
                *args,
            ],
            timeout=10,
            check=False,
            text=True,
            capture_output=True,
        )

    def test_collection_end(self):
        path = self.root / "sample.otc"
        path.write_bytes(struct.pack(">4sII", b"ttcf", 0x10000, 3))
        result = self.run_helper(path, 3)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "2")
        self.assertFalse(self.output.exists())

    def test_invalid_file(self):
        path = self.root / "invalid.ttf"
        path.write_bytes(b"invalid")
        result = self.run_helper(path, 0)
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(result.stderr)
        self.assertFalse(self.output.exists())

    def test_custom_sample_and_colors(self):
        path, index = subprocess.check_output(
            ["fc-match", "-f", "%{file}\n%{index}", "sans-serif:lang=en"], text=True
        ).splitlines()
        face = preview.query(path, int(index))
        self.assertTrue(face.covers("Hello"))
        for text in ["Hello", "Hello\nHello"]:
            result = self.run_helper(
                path,
                index,
                "--sample=en=" + text,
                "--languages=en",
                "--max-languages=1",
                "--background=#102030",
                "--foreground=#ffffff",
                "--hide-name",
                "--hide-language",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            with Image.open(self.output) as image:
                self.assertEqual(image.format, "PNG")
                self.assertEqual(image.getpixel((0, 0)), (16, 32, 48))
                self.assertEqual(image.getextrema()[0][1], 255)
                if "\n" not in text:
                    height = image.height
                else:
                    self.assertGreater(image.height, height)
