"""Run: python3 -m unittest discover -s tests -v

The test images are written without Pillow, so the tests also run on a Mac
that has only `sips`.
"""
import hashlib
import importlib.util
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import zlib
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills/image-token-optimizer/scripts/shrink.py"
spec = importlib.util.spec_from_file_location("shrink", SCRIPT)
shrink = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shrink)

RED, GREEN, BLUE, YELLOW = (255, 0, 0), (0, 128, 0), (0, 0, 255), (255, 255, 0)
HAS_PILLOW = importlib.util.find_spec("PIL") is not None
ENGINES = [name for name, ok in (("pillow", HAS_PILLOW), ("sips", shutil.which("sips"))) if ok]


def write_png(path, w, h):
    """Four coloured quarters: red, green / blue, yellow."""
    top = b"\0" + bytes(RED) * (w // 2) + bytes(GREEN) * (w - w // 2)
    low = b"\0" + bytes(BLUE) * (w // 2) + bytes(YELLOW) * (w - w // 2)
    raw = top * (h // 2) + low * (h - h // 2)

    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    Path(path).write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


def write_bmp(path, w, h):
    row = bytes((0, 0, 255)) * w
    row += b"\0" * (-len(row) % 4)
    head = struct.pack("<2sIHHI", b"BM", 54 + len(row) * h, 0, 0, 54)
    info = struct.pack("<IiiHHIIiiII", 40, w, h, 1, 24, 0, len(row) * h, 2835, 2835, 0, 0)
    Path(path).write_bytes(head + info + row * h)


def corners(path):
    from PIL import Image

    names = {RED: "red", GREEN: "green", BLUE: "blue", YELLOW: "yellow"}
    with Image.open(path) as opened:
        im = opened.convert("RGB")
    w, h = im.size

    def name(xy):
        p = im.getpixel(xy)
        return names[min(names, key=lambda c: sum((a - b) ** 2 for a, b in zip(c, p)))]

    return [name(xy) for xy in ((5, 5), (w - 6, 5), (5, h - 6), (w - 6, h - 6))]


class Sizes(unittest.TestCase):
    def test_tokens_match_the_documentation(self):
        self.assertEqual(shrink.tokens(200, 200), 64)
        self.assertEqual(shrink.tokens(1000, 1000), 1296)
        self.assertEqual(shrink.tokens(1920, 1080), 2691)
        self.assertEqual(shrink.tokens(640, 480), 414)

    def test_shown_size_matches_what_claude_code_shows(self):
        self.assertEqual(shrink.shown_size(2000, 1500), (2000, 1500))
        self.assertEqual(shrink.shown_size(3840, 2160), (2576, 1449))
        self.assertEqual(shrink.shown_size(4000, 3000), (2212, 1659))
        self.assertEqual(shrink.shown_size(3000, 4000), (1659, 2212))

    def test_target_size(self):
        self.assertEqual(shrink.target_size(4000, 3000, 640), (640, 480))
        self.assertEqual(shrink.target_size(3000, 4000, 1024), (768, 1024))
        self.assertEqual(shrink.target_size(500, 400, 640), (500, 400))

    def test_narrow_image_keeps_a_readable_short_side(self):
        self.assertEqual(shrink.target_size(390, 4000, 640), (200, 2051))
        self.assertEqual(shrink.target_size(150, 4000, 640), (150, 4000))


class Command(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = self.tmp / "home"
        self.project = self.tmp / "project"
        self.home.mkdir()
        self.project.mkdir()
        self.big = self.project / "big.png"
        write_png(self.big, 1600, 1200)

    def run_script(self, *args):
        env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home))
        done = subprocess.run(
            [sys.executable, str(SCRIPT), *map(str, args)],
            cwd=str(self.project), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        return done.returncode, done.stdout.decode("utf-8").splitlines(), done.stderr.decode("utf-8")

    def copy_path(self, line):
        self.assertTrue(line.startswith("COPY "), line)
        return Path(line[len("COPY "):].split(" | ")[0])

    def test_makes_a_small_copy_and_leaves_the_original_alone(self):
        before = hashlib.sha256(self.big.read_bytes()).hexdigest()
        for engine in ENGINES:
            with self.subTest(engine):
                code, out, err = self.run_script("--engine", engine, "--max", 640, self.big)
                self.assertEqual((code, len(out)), (0, 1), err)
                self.assertIn("640x480, about 414 tokens (original 1600x1200, about 2494)", out[0])
                copy = self.copy_path(out[0])
                self.assertEqual(copy.parent, self.home / ".cache" / "image-token-optimizer")
                self.assertGreater(copy.stat().st_size, 0)
        self.assertEqual(hashlib.sha256(self.big.read_bytes()).hexdigest(), before)

    def test_small_image_is_opened_as_it_is(self):
        small = self.project / "small.png"
        write_png(small, 1000, 750)
        _, out, _ = self.run_script("--max", 640, small)
        self.assertEqual(out, [f"ORIGINAL {small} | already small (1000x750, about 972 tokens)"])

    def test_format_that_claude_code_cannot_open_is_always_converted(self):
        photo = self.project / "scan.bmp"
        write_bmp(photo, 300, 240)
        for engine in ENGINES:
            with self.subTest(engine):
                _, out, err = self.run_script("--engine", engine, "--max", 640, photo)
                self.assertEqual(self.copy_path(out[0]).suffix, ".jpg", err)
                self.assertIn("300x240", out[0])

    def test_folder_means_every_image_in_it(self):
        write_png(self.project / "Another.PNG", 1600, 1200)
        (self.project / "notes.txt").write_text("text")
        (self.project / "sub").mkdir()
        write_png(self.project / "sub" / "deep.png", 1600, 1200)
        _, out, _ = self.run_script("--project-only", ".")
        self.assertEqual([self.copy_path(line).name.split("-")[0] for line in out], ["Another", "big"])
        (self.project / "empty").mkdir()
        _, out, _ = self.run_script("empty")
        self.assertEqual(out, ["ORIGINAL empty | no images in this folder"])

    def test_copy_is_named_after_the_original(self):
        path = self.project / "моё фото; $(x) 1.png"
        shutil.copy(self.big, path)
        _, out, _ = self.run_script(path)
        self.assertRegex(self.copy_path(out[0]).name, r"^моё_фото_x_1-[0-9a-f]{8}\.png$")

    def test_batch_keeps_going_after_a_broken_file(self):
        bad = self.project / "bad.jpg"
        bad.write_text("not an image")
        code, out, _ = self.run_script(bad, self.project / "missing.jpg", self.big)
        self.assertEqual(code, 0)
        self.assertTrue(out[0].startswith(f"ORIGINAL {bad} | could not shrink"), out[0])
        self.assertTrue(out[1].endswith("| file not found"), out[1])
        self.assertTrue(out[2].startswith("COPY "), out[2])

    def test_spaces_and_non_latin_names(self):
        path = self.project / "моё фото 1.png"
        shutil.copy(self.big, path)
        for engine in ENGINES:
            with self.subTest(engine):
                _, out, err = self.run_script("--engine", engine, path)
                self.assertTrue(self.copy_path(out[0]).exists(), err)

    def test_project_only_refuses_files_outside(self):
        outside = self.tmp / "outside.png"
        shutil.copy(self.big, outside)
        link = self.project / "link.png"
        link.symlink_to(outside)
        _, out, _ = self.run_script("--project-only", self.tmp)
        self.assertEqual(out, [f"ORIGINAL {self.tmp} | outside the project, run again without --project-only"])
        _, out, _ = self.run_script("--project-only", outside, link, self.big)
        self.assertTrue(out[0].endswith("| outside the project, run again without --project-only"), out[0])
        self.assertTrue(out[1].endswith("| outside the project, run again without --project-only"), out[1])
        self.assertTrue(out[2].startswith("COPY "), out[2])

    def test_same_names_do_not_overwrite_each_other(self):
        other = self.project / "sub" / "big.png"
        other.parent.mkdir()
        write_png(other, 2000, 1000)
        _, out, _ = self.run_script(self.big, other)
        self.assertNotEqual(self.copy_path(out[0]), self.copy_path(out[1]))

    def test_old_copies_are_deleted(self):
        _, out, _ = self.run_script(self.big)
        copy = self.copy_path(out[0])
        old = copy.with_name("old.png")
        old.write_bytes(b"x")
        os.utime(old, (time.time() - 25 * 3600,) * 2)
        self.run_script(self.big)
        self.assertFalse(old.exists())
        self.assertTrue(copy.exists())

    def test_parallel_runs_do_not_disturb_each_other(self):
        env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home))
        runs = [
            subprocess.Popen([sys.executable, str(SCRIPT), str(self.big)], env=env, stdout=subprocess.PIPE)
            for _ in range(6)
        ]
        lines = [run.communicate()[0].decode("utf-8") for run in runs]
        self.assertEqual(len(set(lines)), 1, lines)
        copy = self.copy_path(lines[0].strip())
        self.assertEqual([p.name for p in copy.parent.iterdir()], [copy.name])

    def test_bad_crop_is_rejected(self):
        for crop in ("50,0,40,100", "0,0,120,50", "a,b,c,d", "1,2,3"):
            with self.subTest(crop):
                code, out, _ = self.run_script("--crop", crop, self.big)
                self.assertEqual((code, out), (2, []))

    @unittest.skipUnless(HAS_PILLOW, "needs Pillow to look at the pixels")
    def test_crop_takes_the_right_part(self):
        want = {"0,0,50,50": "red", "50,0,100,50": "green", "0,50,50,100": "blue", "50,50,100,100": "yellow"}
        for engine in ENGINES:
            for crop, colour in want.items():
                with self.subTest(engine=engine, crop=crop):
                    _, out, err = self.run_script("--engine", engine, "--max", 1568, "--crop", crop, self.big)
                    self.assertIn("800x600", out[0], err)
                    self.assertEqual(corners(self.copy_path(out[0])), [colour] * 4)

    @unittest.skipUnless(HAS_PILLOW, "needs Pillow to write the photo")
    def test_sideways_phone_photo_comes_out_upright(self):
        from PIL import Image

        photo = self.project / "photo.jpg"
        exif = Image.Exif()
        exif[274] = 6
        with Image.open(self.big) as im:
            im.save(photo, quality=95, exif=exif)
        for engine in ENGINES:
            with self.subTest(engine):
                _, out, err = self.run_script("--engine", engine, "--max", 640, photo)
                self.assertIn("480x640", out[0], err)
                copy = self.copy_path(out[0])
                self.assertEqual(corners(copy), ["blue", "red", "yellow", "green"])
                with Image.open(copy) as im:
                    self.assertIn(im.getexif().get(274), (None, 1))
                _, out, err = self.run_script("--engine", engine, "--max", 1568, "--crop", "0,0,50,50", photo)
                self.assertEqual(corners(self.copy_path(out[0])), ["blue"] * 4, err)


if __name__ == "__main__":
    unittest.main()
