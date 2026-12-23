#!/usr/bin/env python3
"""Things about the photos that need the internet: the town a photo was taken in, and other web pages that use it.

Usage: photos.py CASE_FOLDER [--offline] [--image-search] [--refresh]

Towns come from OpenStreetMap, which is sent the position rounded to about a kilometre, never the photo.
--image-search sends the photos themselves to Google (Cloud Vision, web detection) and needs GOOGLE_VISION_KEY. The first 1,000 photos a month
are free. It runs only when asked for. Answers are kept in results/photos.json, so a photo is never sent twice.
"""

import base64
import io
import json
import os
import re
import sys
import time
import urllib.request

import enrich
import sources
from common import load_case, parse_gps, plural, sha256, write_atomic

try:
    from PIL import Image, ImageOps
except ImportError:
    Image = None

MAX_PLACES = 20
MAX_SEARCHES = 25    # photos sent per run
PHOTO_TYPES = {".jpg", ".jpeg", ".jfif", ".png", ".webp", ".gif", ".bmp"}


def spot(gps):
    """A position rounded to about a kilometre. The town is all we want to know."""
    return f"{gps[0]:.2f},{gps[1]:.2f}"


def plain_copy(path):
    """The picture as a fresh JPEG: no larger than needed, and without the location and camera details in the file."""
    if Image is None:
        raise RuntimeError("Pillow isn't installed")
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((1600, 1600))
        out = io.BytesIO()
        im.save(out, "JPEG", quality=88)
    return out.getvalue()


def web_pages(path, key):
    """Pages that show this photo, from Google. [{"url", "title", "whole"}], and Google's guess at what it shows."""
    body = {"requests": [{"image": {"content": base64.b64encode(plain_copy(path)).decode()}, "features": [{"type": "WEB_DETECTION", "maxResults": 30}]}]}
    req = urllib.request.Request("https://vision.googleapis.com/v1/images:annotate", data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "X-Goog-Api-Key": key, "User-Agent": enrich.UA})
    raw, status, _ = enrich._open(req, 60)
    try:
        d = json.loads(raw)
    except ValueError:
        d = {}
    answer = next(iter(d.get("responses") or []), None) if isinstance(d, dict) else None
    problem = (d.get("error") or (answer or {}).get("error") or {}) if isinstance(d, dict) else {}
    if status != 200 or answer is None or problem:
        raise RuntimeError(str(problem.get("message") or f"HTTP {status}")[:160])
    found = answer.get("webDetection") or {}
    pages = [{"url": p["url"], "title": sources.plain(p.get("pageTitle"))[:140], "whole": bool(p.get("fullMatchingImages"))}
             for p in found.get("pagesWithMatchingImages") or [] if isinstance(p, dict) and str(p.get("url", "")).startswith(("http://", "https://"))]
    pages.sort(key=lambda p: not p["whole"])
    return {"pages": pages[:20], "more": max(0, len(pages) - 20), "guess": str(next((g.get("label") for g in found.get("bestGuessLabels") or [] if isinstance(g, dict) and g.get("label")), ""))[:80]}


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, type(default)) else default
    except (OSError, ValueError, RecursionError):
        return default


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        sys.exit(__doc__)
    case_dir = os.path.abspath(args[0])
    if load_case(os.path.join(case_dir, "case.json")) is None:
        sys.exit("case.json is missing or damaged")
    enrich.OFFLINE = "--offline" in sys.argv
    out_path, images = os.path.join(case_dir, "results", "photos.json"), os.path.join(case_dir, "images")
    kept = load(out_path, {})
    towns, web = {k: kept.get(k) if isinstance(kept.get(k), dict) else {} for k in ("towns", "web")}.values()
    enrich.CHECKS.clear()

    # Towns. OpenStreetMap asks for no more than one question a second.
    wanted = {spot(g) for e in load(os.path.join(case_dir, "results", "exif.json"), []) if isinstance(e, dict) for g in [parse_gps(e.get("GPSPosition"))] if g}
    towns = {k: v for k, v in towns.items() if k in wanted}
    for i, where in enumerate(sorted(wanted - set(towns))[:MAX_PLACES]):
        if i and not enrich.OFFLINE:
            time.sleep(1.1)
        got = enrich.check(f"Photo places {i + 1}", sources.place_name, *map(float, where.split(",")))
        if got and got["name"]:
            towns[where] = got

    # Other pages with the same photo.
    names = sorted(f for f in os.listdir(images) if os.path.splitext(f)[1].lower() in PHOTO_TYPES and not re.match(r"found-[a-z0-9]+-", f)) if os.path.isdir(images) else []
    ids = {f: sha256(os.path.join(images, f)) for f in names}
    web = {k: v for k, v in web.items() if k in ids.values()}
    if "--image-search" in sys.argv:
        key = os.environ.get("GOOGLE_VISION_KEY", "").strip()
        todo = [f for f in dict((ids[f], f) for f in reversed(names)).values() if "--refresh" in sys.argv or ids[f] not in web]
        if len(todo) > MAX_SEARCHES:
            print(f"  {plural(len(todo), 'photo')} to search, so the first {MAX_SEARCHES} are done now. Run it again for the rest")

        def one(f):
            if not key:
                raise RuntimeError("needs GOOGLE_VISION_KEY")
            if enrich.OFFLINE:
                raise enrich.Offline("offline")
            web[ids[f]] = dict(web_pages(os.path.join(images, f), key), at=time.strftime("%Y-%m-%d"))
        enrich.run_parallel([(f"Image search {f}", lambda f=f: one(f)) for f in sorted(todo)[:MAX_SEARCHES]], workers=4)
    if towns or web or enrich.CHECKS or os.path.exists(out_path):
        write_atomic(out_path, json.dumps({"towns": towns, "web": web, "checks": list(enrich.CHECKS)}, indent=1))
    bad = [c for c in enrich.CHECKS if c["status"] == "error"]
    if enrich.CHECKS:
        print(f"  {plural(len(enrich.CHECKS), 'photo lookup')}, {len(bad)} failed" + (": " + bad[0]["detail"].split(": ", 1)[-1] if bad else ""))


if __name__ == "__main__":
    main()
