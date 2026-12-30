#!/usr/bin/env python3
"""Reads chat screenshots into a text chat, for apps like Hinge, Tinder and Bumble that have no export.

Usage: screens.py OUT.txt THEIR_NAME PICTURE...

What starts at the left edge was written by them, what is set in from the left was written by you. Everything stays on this computer (Tesseract).
The result is a plain text file that can be read and corrected before it is trusted.
"""

import csv
import difflib
import io
import os
import re
import subprocess
import sys
import tempfile

from PIL import Image, ImageChops, ImageFilter, ImageOps
Image.MAX_IMAGE_PIXELS = 40_000_000   # twice that is refused. A small file can hold a picture that fills all memory

CLOCK = r"\d{1,2}[:.]\d{2}\s?(?:[AaPp]\.?[Mm]\.?)?"
DAY = r"(?:mon|tues?|wed(?:nes)?|thu(?:rs)?|fri|sat(?:ur)?|sun)(?:day)?|today|yesterday|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? \d{1,2}|\d{1,2} (?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
NOISE = re.compile(rf"^\W*(?:(?:{DAY})\W*(?:,? ?\d{{4}})?\W*(?:at )?(?:{CLOCK})?|{CLOCK}|sent|delivered|seen|read|read {CLOCK}|liked|type a message.*|send a message.*|message\W*|you matched.*|new messages?|gif|online|active (?:now|today).*|typing.*|chat|profile|send)\W*$", re.I)


def shrink(path, folder, side=2000, flat=False):
    """A grey copy that Tesseract reads well: upright, and neither tiny nor huge.
    flat: every letter becomes dark on white, whatever colour its bubble has, by comparing each spot with what is around it."""
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im).convert("L")
        scale = side / max(im.size)
        if not 0.8 < scale < 1.25:
            im = im.resize((max(1, round(im.width * scale)), max(1, round(im.height * scale))), Image.LANCZOS)
        if flat:
            small = im.resize((max(1, im.width // 4), max(1, im.height // 4)), Image.NEAREST)   # what is behind the letters, with sharp edges where a bubble ends
            small = small.filter(ImageFilter.MedianFilter(11))
            rims = ImageChops.difference(small.filter(ImageFilter.MaxFilter(3)), small.filter(ImageFilter.MinFilter(3))).point(lambda v: 255 if v > 12 else 0)
            im = ImageChops.difference(im, small.resize(im.size, Image.NEAREST)).point(lambda v: 255 - min(255, v * 2))
            im.paste(255, mask=rims.resize(im.size, Image.NEAREST))   # no letter sits on the rim of a bubble
        out = os.path.join(folder, "page.png")
        im.save(out)
        return out, im.size


def words(path, mode="11", sure=50, patience=40):
    """Every word Tesseract is fairly sure of: (line key, left, top, right, bottom, text). A picture full of fine grain can keep it busy
    for minutes, so it gets a number of seconds and then counts as having no text."""
    run = subprocess.run(["tesseract", path, "-", "--psm", mode, "tsv"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=patience, env=dict(os.environ, OMP_THREAD_LIMIT="1"))
    if run.returncode:
        raise RuntimeError(run.stderr.strip()[:120] or "Tesseract failed")
    out = []
    for r in csv.DictReader(io.StringIO(run.stdout), delimiter="\t", quoting=csv.QUOTE_NONE):
        try:
            if float(r["conf"]) >= sure and (r["text"] or "").strip():
                x, y, w, h = (int(r[k]) for k in ("left", "top", "width", "height"))
                out.append(((r["block_num"], r["par_num"], r["line_num"]), x, y, x + w, y + h, r["text"].strip()))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def lines(path):
    """[(left, top, right, bottom, text)] from top to bottom, with every measure as a share of the picture."""
    with tempfile.TemporaryDirectory() as tmp:
        page, (width, height) = shrink(path, tmp, flat=True)
        rows = {}
        found = max((words(page, mode, 25) for mode in ("4", "11")), key=lambda w: sum(len(x[-1]) for x in w))   # columns suit a full screen, loose words a nearly empty one
        for key, x0, y0, x1, y1, text in found:
            rows.setdefault(key, []).append((x0, y0, x1, y1, "I" if text in ("|", "l", "1") else text))
    out = []
    for parts in rows.values():
        parts.sort()
        tall = sorted(p[3] - p[1] for p in parts)[len(parts) // 2]
        # Rounded corners and pictures beside a bubble are read as stray signs. They stand alone, away from the words.
        while len(parts) > 1 and (not re.search(r"\w", parts[0][4]) or len(parts[0][4]) == 1 and parts[1][0] - parts[0][2] > tall):
            parts.pop(0)
        while len(parts) > 1 and (not re.search(r"\w", parts[-1][4]) and len(parts[-1][4]) == 1 and parts[-1][4] not in "!?.…" or len(parts[-1][4]) == 1 and parts[-1][0] - parts[-2][2] > tall):
            parts.pop()
        text = " ".join(p[4] for p in parts)
        if re.search(r"\w", text):
            out.append((parts[0][0] / width, min(p[1] for p in parts) / height, parts[-1][2] / width, max(p[3] for p in parts) / height, text))
    return sorted(out, key=lambda r: r[1])


def bubbles(rows):
    """[("them" or "me", text)] from the lines of one screenshot."""
    groups = []
    for x0, y0, x1, y1, text in rows:
        if not 0.09 < y0 < 0.93:   # the bar with their name, and the box to type in
            continue
        g = groups[-1] if groups else None
        if g and y0 - g["y1"] < (y1 - y0) * 0.95:   # the lines of one message are close together
            g.update(x0=min(g["x0"], x0), y1=max(g["y1"], y1), text=g["text"] + " " + text)
        else:
            groups.append({"x0": x0, "y1": y1, "text": text})
    groups = [dict(g, text=re.sub(rf"\s+{CLOCK}\W*$", "", g["text"]).strip()) for g in groups if not NOISE.match(g["text"])]
    if not groups:
        return []
    for g in groups:
        g["text"] = re.sub(r"^[Tl1|](?=\s?am\b|'m\b)\s?", "I", g["text"]).replace("Iam", "I am", 1)   # a letter and a word it often runs together
    left = min(g["x0"] for g in groups)
    if left > 0.3:   # nothing from them on this screen
        return [("me", g["text"]) for g in groups]
    return [("them" if g["x0"] <= left + 0.06 else "me", g["text"]) for g in groups if g["text"]]


def join(screens):
    """One chat from several screenshots, without the messages that two of them both show."""
    chat = []
    same = lambda a, b: a[0] == b[0] and difflib.SequenceMatcher(None, a[1].lower(), b[1].lower()).ratio() > 0.85   # noqa: E731
    for screen in screens:
        cut = next((n for n in range(min(len(chat), len(screen)), 0, -1) if all(same(a, b) for a, b in zip(chat[-n:], screen[:n]))), 0)
        chat += screen[cut:]
    return chat


def main():
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    out, them, paths = sys.argv[1], re.sub(r"[:\n]", " ", sys.argv[2]).strip() or "Them", sys.argv[3:]
    if them.lower() in ("me", "you", "i"):
        them = "Them"
    screens = []
    for p in paths:
        try:
            found = bubbles(lines(p))
        except Exception as exc:   # a damaged picture mustn't stop the others
            print(f"  ! {os.path.basename(p)} couldn't be read: {type(exc).__name__}")
            continue
        print(f"  {os.path.basename(p)}: {len(found)} messages")
        screens.append(found)
    chat = join(screens)
    if not chat:
        sys.exit("No messages could be read from the screenshots")
    with open(out, "w", encoding="utf-8") as f:
        f.write("".join(f"{'Me' if who == 'me' else them}: {text}\n" for who, text in chat))


if __name__ == "__main__":
    main()
