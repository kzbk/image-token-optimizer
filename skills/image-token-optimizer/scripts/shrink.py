#!/usr/bin/env python3
"""Make a smaller copy of an image, so that Claude spends fewer tokens on it.

Uses Pillow if it is installed, or the built-in `sips` on macOS.
Prints one line per image: `COPY <path> | ...` or `ORIGINAL <path> | <reason>`.
The original file is only ever read.
"""
import argparse
import hashlib
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

PATCH = 28  # Claude counts one token for each 28x28 px square
SHOWN_LONGEST = 2576  # larger images are reduced to these two limits
SHOWN_TOKENS = 4784  # (Claude 4.7 and later models)
SMALL_ENOUGH = 1000  # px, not worth an extra step
MIN_SHORT_SIDE = 200  # px, below this Claude starts to misread images
KEEP_COPIES = 24 * 3600  # seconds
KEEPS_PNG = {".png", ".gif", ".webp"}  # may be transparent or hold sharp text
OPENS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}  # what Claude Code can open itself
IMAGES = OPENS | {".heic", ".heif", ".bmp", ".tif", ".tiff"}


def tokens(w, h):
    return math.ceil(w / PATCH) * math.ceil(h / PATCH)


def scaled(w, h, scale):
    return max(1, round(w * scale)), max(1, round(h * scale))


def shown_size(w, h):
    """The size at which Claude sees the original."""
    longest = min(max(w, h), SHOWN_LONGEST)
    while True:
        size = scaled(w, h, longest / max(w, h))
        if tokens(*size) <= SHOWN_TOKENS:
            return size
        longest -= 1


def target_size(w, h, longest):
    scale = max(longest / max(w, h), MIN_SHORT_SIDE / min(w, h))
    return scaled(w, h, min(scale, 1))


def crop_box(size, crop):
    """Percentages of the upright image to pixels: left, top, right, bottom."""
    w, h = size
    left, top = int(w * crop[0] / 100), int(h * crop[1] / 100)
    right, bottom = math.ceil(w * crop[2] / 100), math.ceil(h * crop[3] / 100)
    return left, top, max(right, left + 1), max(bottom, top + 1)


class Pillow:
    @staticmethod
    def available():
        try:
            import PIL  # noqa: F401
        except ImportError:
            return False
        return True

    def __init__(self, source, work):
        from PIL import Image, ImageOps

        # Phone cameras reach 200 megapixels, above Pillow's default limit.
        Image.MAX_IMAGE_PIXELS = 300_000_000
        with Image.open(source) as opened:
            self.image = ImageOps.exif_transpose(opened)
            self.image.load()
        self.size = self.image.size

    def crop(self, box):
        self.image = self.image.crop(box)
        self.size = self.image.size

    def save(self, size, copy):
        from PIL import Image

        image = self.image
        if image.mode not in ("RGB", "RGBA", "L"):
            image = image.convert("RGBA" if "transparency" in image.info or "A" in image.mode else "RGB")
        if copy.suffix == ".jpg":
            image = image.convert("RGB")
        if image.size != size:
            image = image.resize(size, Image.LANCZOS)
        image.save(copy, **({"quality": 88} if copy.suffix == ".jpg" else {}))


class Sips:
    @staticmethod
    def available():
        return shutil.which("sips") is not None

    def __init__(self, source, work):
        self.path, self.work = source, work
        if source.suffix.lower() not in KEEPS_PNG:
            # Writing BMP makes sips turn a sideways photo the right way up.
            self.path = work / "upright.bmp"
            self.run(source, self.path, "-s", "format", "bmp")
        self.size = self.measure(self.path)

    @staticmethod
    def run(source, target, *options):
        done = subprocess.run(
            ["sips", *options, str(source), "--out", str(target)],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )
        if done.returncode or not target.exists():
            raise OSError("sips could not read or write the image")

    @staticmethod
    def measure(path):
        out = subprocess.run(
            ["sips", "-g", "pixelWidth", "-g", "pixelHeight", str(path)],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        ).stdout.decode("utf-8", "replace")
        found = dict(line.split(":", 1) for line in out.splitlines() if line.startswith("  pixel"))
        try:
            return int(found["  pixelWidth"]), int(found["  pixelHeight"])
        except (KeyError, ValueError):
            raise OSError("sips could not read the image")

    def crop(self, box):
        left, top, right, bottom = box
        target = self.work / ("crop" + self.path.suffix)
        # sips treats an offset of 0 as "centre", so the smallest offset is 1.
        self.run(
            self.path, target, "-c", str(bottom - top), str(right - left),
            "--cropOffset", str(max(top, 1)), str(max(left, 1)),
        )
        self.path, self.size = target, self.measure(target)

    def save(self, size, copy):
        w, h = size
        kind = ["-s", "format", "png"] if copy.suffix == ".png" else ["-s", "format", "jpeg", "-s", "formatOptions", "88"]
        self.run(self.path, copy, *kind, "-z", str(h), str(w))


ENGINES = {"pillow": Pillow, "sips": Sips}


def make_copy(source, longest, crop, engine, folder):
    """Return the output line for one image. Raises if no engine can read it."""
    with tempfile.TemporaryDirectory(dir=str(folder)) as work:
        image = engine(source, Path(work))
        original = image.size
        before = tokens(*shown_size(*original))
        if crop:
            image.crop(crop_box(original, crop))
        size = target_size(*image.size, longest)
        can_open = source.suffix.lower() in OPENS
        if can_open and not crop and (max(original) <= SMALL_ENOUGH or size == original):
            return f"ORIGINAL {source} | already small ({original[0]}x{original[1]}, about {before} tokens)"
        key = f"{source.resolve()}|{source.stat().st_mtime_ns}|{longest}|{crop}|{engine.__name__}"
        code = hashlib.sha256(key.encode("utf-8", "surrogateescape")).hexdigest()[:8]
        name = re.sub(r"\W+", "_", source.stem).strip("_")[:40]
        copy = folder / (f"{name}-{code}" + (".png" if source.suffix.lower() in KEEPS_PNG else ".jpg"))
        ready = Path(work) / copy.name
        image.save(size, ready)
        os.replace(ready, copy)  # in one step, so nobody can read half a file
    return (
        f"COPY {copy} | {size[0]}x{size[1]}, about {tokens(*size)} tokens"
        f" (original {original[0]}x{original[1]}, about {before})"
    )


def outside_project(path):
    real = path.resolve()
    return Path.cwd().resolve() not in (real, *real.parents)


def handle(source, args, folder):
    if args.project_only and outside_project(source):
        return f"ORIGINAL {source} | outside the project, run again without --project-only"
    if source.is_dir():
        return f"ORIGINAL {source} | no images in this folder"
    if not source.is_file():
        return f"ORIGINAL {source} | file not found"
    engines = [ENGINES[args.engine]] if args.engine != "auto" else list(ENGINES.values())
    engines = [engine for engine in engines if engine.available()]
    if not engines:
        return f"ORIGINAL {source} | could not shrink: install Pillow with `python3 -m pip install Pillow`"
    for engine in engines:
        try:
            return make_copy(source, args.max, args.crop, engine, folder)
        except Exception as error:  # any failure means: use the original
            reason = " ".join(str(error).split()) or type(error).__name__
    return f"ORIGINAL {source} | could not shrink: {reason}"


def delete_old_copies(folder):
    for old in folder.iterdir():
        try:
            if time.time() - old.stat().st_mtime > KEEP_COPIES:
                shutil.rmtree(old) if old.is_dir() else old.unlink()
        except OSError:
            pass  # another session has already deleted it


def expand(paths, project_only):
    """Replace each folder with the images directly inside it."""
    for path in paths:
        found = []
        if path.is_dir() and not (project_only and outside_project(path)):
            found = sorted(p for p in path.iterdir() if p.suffix.lower() in IMAGES and p.is_file())
        yield from found or [path]


def parse_crop(text):
    try:
        crop = tuple(float(part) for part in text.split(","))
        left, top, right, bottom = crop
    except ValueError:
        raise argparse.ArgumentTypeError("use four percentages: left,top,right,bottom")
    if not (0 <= left < right <= 100 and 0 <= top < bottom <= 100):
        raise argparse.ArgumentTypeError("percentages must be 0-100, with left < right and top < bottom")
    return crop


def main():
    parser = argparse.ArgumentParser(description="Make smaller copies of images for Claude.")
    parser.add_argument("images", nargs="+", type=Path, metavar="IMAGE", help="image files or folders")
    parser.add_argument("--project-only", action="store_true", help="refuse files outside the current folder")
    parser.add_argument("--max", type=int, default=640, help="longest side in pixels (default: 640)")
    parser.add_argument("--crop", type=parse_crop, metavar="L,T,R,B", help="keep only this part, in percent")
    parser.add_argument("--engine", choices=["auto", *ENGINES], default="auto")
    args = parser.parse_args()
    if args.max < MIN_SHORT_SIDE:
        parser.error(f"--max must be at least {MIN_SHORT_SIDE}")

    sys.stdout.reconfigure(encoding="utf-8")
    folder = Path.home() / ".cache" / "image-token-optimizer"
    folder.mkdir(parents=True, exist_ok=True)
    folder.chmod(0o700)
    delete_old_copies(folder)
    for source in expand(args.images, args.project_only):
        print(handle(source, args, folder))


if __name__ == "__main__":
    main()
