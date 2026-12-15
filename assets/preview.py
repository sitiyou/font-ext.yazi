"""Choose covered specimen strings and render a single font face for Yazi."""

import argparse
import os
import re
import struct
import subprocess
import sys
import tempfile
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw, ImageFont

SAMPLES = {
    "zh-cn": "永和九年，岁在癸丑",
    "zh-tw": "雲開月明，風過長橋",
    "ja": "春の風に花が舞う",
    "kana": "あいうえお　カキクケコ",
    "ko": "한글 글꼴 미리보기",
    "en": "The quick brown fox",
    "digits": "0123456789  !?&@",
    "code": "0O 1Il  =>  !=  {}",
    "ru": "Съешь ещё этих мягких булок",
    "el": "Καλημέρα κόσμε",
    "ar": "أبجد هوز حطي كلمن",
    "he": "שלום עולם",
    "hi": "नमस्ते दुनिया",
    "th": "สวัสดีชาวโลก",
}
DEFAULT = "zh-cn,ja,zh-tw,ko,en,ru,el,ar,he,hi,th"
LABELS = {
    "zh-cn": "Simplified Chinese",
    "zh-tw": "Traditional Chinese",
    "ja": "Japanese",
    "kana": "Kana",
    "ko": "Korean",
    "en": "Latin",
    "code": "Code",
    "ru": "Cyrillic",
    "el": "Greek",
    "ar": "Arabic",
    "he": "Hebrew",
    "hi": "Devanagari",
    "th": "Thai",
    "icons": "Icons",
    "emoji": "Emoji",
    "glyphs": "Glyphs",
    "digits": "Numerals",
}
REGIONS = {
    "sc": "zh-cn",
    "cn": "zh-cn",
    "gb": "zh-cn",
    "tc": "zh-tw",
    "tw": "zh-tw",
    "hc": "zh-tw",
    "hk": "zh-tw",
    "jp": "ja",
    "j": "ja",
    "kr": "ko",
    "k": "ko",
    "arabic": "ar",
    "hebrew": "he",
    "thai": "th",
    "devanagari": "hi",
    "greek": "el",
    "cyrillic": "ru",
}


@dataclass
class Face:
    name: str
    style: str
    languages: set[str]
    chars: set[int]
    mono: bool
    strike: int

    def covers(self, text):
        return all(ord(ch) in self.chars or ch == "\n" for ch in text)


def face_count(path):
    with open(path, "rb") as file:
        header = file.read(12)
    if header[:4] != b"ttcf":
        return 1
    if len(header) != 12:
        raise ValueError("Incomplete TTC header")
    count = struct.unpack(">I", header[8:])[0]
    if not 1 <= count <= 65535:
        raise ValueError("Invalid TTC face count")
    return count


def query(path, index):
    fields = ["family[0]", "style[0]", "lang", "charset", "spacing", "pixelsize[0]"]
    fmt = "\n".join("%{" + key + "}" for key in fields)
    raw = subprocess.check_output(
        ["fc-query", "-i", str(index), "-f", fmt, "--", path], text=True
    )
    name, style, langs, charset, spacing, size = raw.split("\n")
    chars = set()
    for block in charset.split():
        bounds = block.split("-")
        chars.update(range(int(bounds[0], 16), int(bounds[-1], 16) + 1))
    return Face(
        name,
        style,
        set(langs.split("|")),
        chars,
        spacing in {"100", "110"},
        int(float(size or 0)),
    )


def spread(points, limit):
    points = sorted(points)
    if len(points) > limit:
        points = [points[i * (len(points) - 1) // (limit - 1)] for i in range(limit)]
    return "".join(chr(cp) for cp in points)


def choose(face, languages, samples, limit):
    name = face.name.lower()
    pua = [
        cp for cp in face.chars if 0xE000 <= cp <= 0xF8FF or 0xF0000 <= cp <= 0x10FFFD
    ]
    icons = bool(
        re.search(
            r"awesome|material (?:icons|symbols)|icon[s ]|symbol[s ]|wingdings", name
        )
    )
    if "und-zsye" in face.languages or "emoji" in name:
        emoji = spread((cp for cp in face.chars if 0x1F300 <= cp <= 0x1FAFF), 15)
        if emoji:
            return [("emoji", emoji)]
    if pua and icons:
        return [("icons", spread(pua, 18))]

    order = list(dict.fromkeys(languages))
    preferred = next(
        (REGIONS[t] for t in re.findall("[a-z]+", name) if t in REGIONS), None
    )
    if (
        "ja" in order
        and "kana" not in order
        and ("ja" in face.languages or preferred == "ja")
    ):
        order.insert(order.index("ja") + 1, "kana")
    if face.mono and "code" not in order and "en" in order:
        order.insert(order.index("en"), "code")

    def priority(key):
        if key == preferred:
            return 0
        if key == "code" and face.mono:
            return 1
        if key == "kana" and preferred == "ja":
            return 2
        if key in {"zh-cn", "zh-tw", "ja", "ko"} and key in face.languages:
            return 3
        if key == "kana":
            return 4
        return 5

    # Language metadata ranks candidates. Coverage decides whether they can be drawn.
    rows = [
        (key, samples[key])
        for key in sorted(order, key=priority)
        if face.covers(samples[key])
    ]
    if pua and "nerd font" in name:
        rows.insert(2, ("icons", spread(pua, 10)))
    if rows:
        if (
            len(rows) < 3
            and "en" in order
            and "digits" not in order
            and face.covers(samples["digits"])
        ):
            rows.append(("digits", samples["digits"]))
        return rows[:limit]

    # Symbol and subset fonts can have no complete language sample.
    if len(pua) > len(face.chars) * 0.8:
        return [("icons", spread(pua, 18))]
    points = [cp for cp in face.chars if unicodedata.category(chr(cp))[0] in "LNPS"]
    text = spread(points or pua, 18)
    if not text:
        raise ValueError("No printable glyphs for this face")
    return [("glyphs", text)]


def metadata_font():
    file, index = subprocess.check_output(
        ["fc-match", "-f", "%{file}\n%{index}", "sans-serif"], text=True
    ).splitlines()
    return ImageFont.truetype(file, 32, index=int(index))


def specimen(path, index, total, face, rows, args):
    width, margin = 960, 46
    ink, paper = ImageColor.getrgb(args.foreground), ImageColor.getrgb(args.background)

    def tint(amount):
        return tuple(round(a * amount + b * (1 - amount)) for a, b in zip(ink, paper))

    ui = metadata_font()
    font = ImageFont.truetype(str(path), face.strike or args.font_size, index=index)
    header = 115 if not args.hide_name else 0
    if args.hide_name and total > 1:
        header = 68
    sections = []
    for i, (key, text) in enumerate(rows):
        if key in {"glyphs", "icons", "emoji"}:
            lines = [text[j : j + 6] for j in range(0, len(text), 6)]
        else:
            lines = text.splitlines()
        size = args.font_size if not i else round(args.font_size * 0.72)
        height = round(size * 1.45)
        sections.append((key, lines, size, height))
    label_h = 0 if args.hide_language else 40
    canvas = Image.new(
        "RGB",
        (
            width,
            header
            + sum(label_h + len(lines) * h + 44 for _, lines, _, h in sections)
            + 12,
        ),
        paper,
    )
    draw = ImageDraw.Draw(canvas)

    def put(text, source, x, y, w, h, color, align="left"):
        # Measure real ink bounds, including negative bearings and descenders.
        left, top, right, bottom = draw.textbbox((0, 0), text, font=source)
        tw, th = right - left, bottom - top
        if tw <= 0 or th <= 0:
            return
        if tw * th > 16_000_000:
            raise ValueError("Font metrics exceed the preview size limit")
        tile = Image.new("RGB", (tw, th), paper)
        ImageDraw.Draw(tile).text(
            (-left, -top), text, font=source, fill=color, embedded_color=True
        )
        tile.thumbnail((w, h), Image.Resampling.LANCZOS)
        if align == "right":
            x += w - tile.width
        elif align == "center":
            x += (w - tile.width) // 2
        canvas.paste(tile, (x, y + (h - tile.height) // 2))

    usable = width - 2 * margin
    if header:
        if not args.hide_name:
            put(face.name, ui.font_variant(size=46), margin, 20, usable - 178, 52, ink)
            put(face.style, ui, margin, 72, usable - 178, 34, tint(0.68))
        if total > 1:
            put(
                f"{index + 1} / {total}",
                ui,
                margin,
                18,
                usable,
                44,
                tint(0.76),
                "right",
            )
    y = header
    for key, lines, size, height in sections:
        if y:
            draw.line((margin, y, width - margin, y), fill=tint(0.18), width=2)
        y += 22
        if label_h:
            put(
                LABELS.get(key, key).upper(),
                ui.font_variant(size=27),
                margin,
                y,
                usable,
                30,
                tint(0.64),
            )
            y += label_h
        current = (
            font
            if face.strike or size == args.font_size
            else font.font_variant(size=size)
        )
        for line in lines:
            if key in {"glyphs", "icons", "emoji"}:
                cell = usable // 6
                for col, char in enumerate(line):
                    put(
                        char,
                        current,
                        margin + col * cell,
                        y,
                        cell - 16,
                        height - 14,
                        ink,
                        "center",
                    )
            else:
                put(line, current, margin, y, usable, height - 12, ink)
            y += height
        y += 22
    return canvas


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("font", type=Path)
    parser.add_argument("cache", type=Path)
    parser.add_argument("index", type=int)
    parser.add_argument("--languages", default=DEFAULT)
    parser.add_argument("--max-languages", type=int, default=4)
    parser.add_argument("--sample", action="append", default=[])
    parser.add_argument("--hide-name", action="store_true")
    parser.add_argument("--hide-language", action="store_true")
    parser.add_argument("--font-size", type=int, default=104)
    parser.add_argument("--background", default="#faf9f6")
    parser.add_argument("--foreground", default="#192023")
    args = parser.parse_args()
    if not (1 <= args.max_languages <= 10 and 24 <= args.font_size <= 180):
        parser.error("max_languages must be 1..10 and font_size 24..180")
    samples = SAMPLES.copy()
    for pair in args.sample:
        key, text = pair.split("=", 1)
        if not text.strip() or len(text) > 120 or len(text.splitlines()) > 4:
            parser.error("Each sample needs 1..120 characters and at most four lines")
        samples[key] = text
    languages = args.languages.split(",")
    if any(language in {"icons", "emoji", "glyphs"} for language in languages):
        parser.error("icons, emoji and glyphs are reserved for automatic detection")
    if not set(languages) <= samples.keys():
        parser.error("Missing sample for " + ", ".join(set(languages) - samples.keys()))
    count = face_count(args.font)
    if not 0 <= args.index < count:
        print(count - 1)
        return
    face = query(args.font, args.index)
    rows = choose(face, languages, samples, args.max_languages)
    image = specimen(args.font, args.index, count, face, rows, args)
    # Yazi may preview and preload the same file concurrently.
    with tempfile.NamedTemporaryFile(dir=args.cache.parent, delete=False) as tmp:
        try:
            image.save(tmp, "PNG", compress_level=2)
            tmp.flush()
            os.replace(tmp.name, args.cache)
        except Exception:
            os.unlink(tmp.name)
            raise


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
