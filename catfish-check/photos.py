#!/usr/bin/env python3
"""A closer look at the photos: what is written in them, the town they were taken in, whether they show one person, and other web pages that use them.

Usage: photos.py CASE_FOLDER --read
       photos.py CASE_FOLDER [--offline] [--faces] [--image-search] [--refresh]

--read finds QR codes, watermarks, usernames, links and numbers in the pictures and documents (ZBar and Tesseract, on this computer), so the other
checks can use them. --faces compares the faces in the photos with each other and with the profile pictures found online (dlib, on this computer).
Only how alike two pictures are is kept, no face data. It never looks anyone up by their face.

Towns come from OpenStreetMap, which is sent the position rounded to about a kilometre, never the photo.
--image-search sends the photos themselves to Google (Cloud Vision, web detection) and needs GOOGLE_VISION_KEY. The first 1,000 photos a month
are free. It runs only when asked for. Answers are kept in results/photos.json, so a photo is never sent twice.
"""

import base64
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import coins
import enrich
import sources
from common import load_case, parse_gps, plural, sha256, write_atomic

try:
    from PIL import Image, ImageOps
    Image.MAX_IMAGE_PIXELS = 40_000_000   # twice that is refused. A small file can hold a picture that fills all memory
except ImportError:
    Image = None

FACES = {".jpg", ".jpeg", ".jfif", ".png", ".webp", ".bmp"}
MAX_READ = 60        # pictures read per run
MAX_FACES = 60
SAME_FACE, OTHER_FACE = 0.48, 0.68   # distance between two faces. Under the first they look like one person, over the second like two. In between nobody can say
WATERMARKS = re.compile(r"\b(shutterstock|getty ?images|istock(?:photo)?|alamy|depositphotos|dreamstime|123rf|adobe ?stock|freepik|vecteezy|bigstock)\b", re.I)
HANDLE = re.compile(r"(?<![\w@.])@([A-Za-z0-9_](?:[A-Za-z0-9_.]{1,28}[A-Za-z0-9_]))(?![\w@])")
MAX_PLACES = 20
MAX_SEARCHES = 25    # photos sent per run
PHOTO_TYPES = {".jpg", ".jpeg", ".jfif", ".png", ".webp", ".gif", ".bmp", ".avif"}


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


def read_picture(path):
    """What is written in a picture: {"qr": [...], "handles": [...], "links": [...], "emails": [...], "phones": [...], "wallets": [...], "mark": stock site, "text": ...}."""
    import chat
    import screens
    out = {"qr": [], "handles": [], "links": [], "emails": [], "phones": [], "wallets": [], "mark": "", "text": ""}
    if shutil.which("zbarimg"):
        run = subprocess.run(["zbarimg", "-q", "--raw", "-Sdisable", "-Sqrcode.enable", path], capture_output=True, timeout=30)
        out["qr"] = [x[:500] for x in run.stdout.decode("utf-8", "replace").splitlines() if x.strip()][:5]
    if shutil.which("tesseract") and Image is not None:
        with tempfile.TemporaryDirectory() as tmp:
            seen = []
            for flat in (False, True):   # dark letters, and pale ones laid over a picture
                rows = {}
                try:
                    for key, *_, word in screens.words(screens.shrink(path, tmp, 1600, flat)[0], "11", 70, patience=10):
                        rows.setdefault(key, []).append(word)
                except subprocess.TimeoutExpired:
                    break
                seen.append("\n".join(" ".join(w) for w in rows.values()))
        text = "\n".join(seen)
        for kind in ("links", "emails", "phones", "wallets"):
            hits = coins.in_text(text, chat.FOUND[kind]) if kind == "wallets" else (h.rstrip(".,;:!?") for h in re.findall(chat.FOUND[kind], text, re.I if kind in ("links", "emails") else 0))
            out[kind] = list(dict.fromkeys(h for h in hits if kind != "phones" or len(re.sub(r"\D", "", h)) >= 10))[:5]
        out["handles"] = list(dict.fromkeys(h for h in HANDLE.findall(text) if not h.isdigit()))[:5]
        mark = WATERMARKS.search(text)
        out["mark"] = mark.group(1).title() if mark else ""
        best = max(seen or [""], key=lambda t: len(re.findall(r"[A-Za-z']{3,}", t)))
        out["text"] = " ".join(best.split())[:2000] if len(re.findall(r"[A-Za-z']{3,}", best)) >= 6 else ""   # a few stray words in a landscape are nothing
    return out


def read_all(case_dir, kept):
    """Reads every photo and pictured document once."""
    files = {}
    for sub in ("images", "documents"):
        folder = os.path.join(case_dir, sub)
        for f in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
            if os.path.splitext(f)[1].lower() in PHOTO_TYPES and not re.match(r"found-[a-z0-9]+-", f):
                files.setdefault(sha256(os.path.join(folder, f)), os.path.join(folder, f))
    kept = {k: v for k, v in kept.items() if k in files}
    todo, unread = [k for k in files if k not in kept][:MAX_READ], []

    def one(k):
        try:
            return k, read_picture(files[k])
        except Exception as exc:   # Pillow has many ways to fail on a damaged or booby-trapped picture, and the other pictures still have to be read
            print(f"  ! {os.path.basename(files[k])}: {type(exc).__name__}", file=sys.stderr)
            unread.append(os.path.basename(files[k]))
            return k, None
    with ThreadPoolExecutor(3) as pool:
        kept.update((k, v) for k, v in pool.map(one, todo) if v)
    if todo:
        n = sum(1 for k in todo if (kept.get(k) or {}).get("qr"))
        print(f"  Read {plural(len(todo), 'picture')}" + (f", {plural(n, 'QR code')} found" if n else ""))
    return kept


def face_vectors(path, tools):
    """One list of 128 numbers per face that is large enough to compare, the largest face first."""
    detect, shape, describe, np = tools
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((900, 900))
        pixels = np.array(im)
    boxes = sorted((b for b in detect(pixels, 1) if b.width() >= 50), key=lambda b: -b.area())
    return [np.array(describe.compute_face_descriptor(pixels, shape(pixels, b))) for b in boxes[:6]]


def face_tools():
    import dlib
    import numpy as np
    spec = importlib.util.find_spec("face_recognition_models")   # only its two files are needed, and importing it needs parts newer Pythons lack
    if spec is None or not spec.submodule_search_locations:
        raise ImportError("face_recognition_models")
    folder = os.path.join(list(spec.submodule_search_locations)[0], "models")
    return dlib.get_frontal_face_detector(), dlib.shape_predictor(os.path.join(folder, "shape_predictor_5_face_landmarks.dat")), \
        dlib.face_recognition_model_v1(os.path.join(folder, "dlib_face_recognition_resnet_model_v1.dat")), np


def compare_faces(vectors, distance):
    """{"faces": {file: how many}, "pairs": [[file, file, distance]]}. With several faces in a picture, the closest pair counts."""
    names = [f for f, v in vectors.items() if v]
    pairs = [[a, b, round(min(float(distance(x, y)) for x in vectors[a] for y in vectors[b]), 2)] for i, a in enumerate(names) for b in names[i + 1:]]
    return {"faces": {f: len(v) for f, v in vectors.items()}, "pairs": pairs}


def faces(images_dir):
    tools = face_tools()
    vectors = {}
    for f in sorted(os.listdir(images_dir), key=lambda f: (f.startswith("found-"), f))[:MAX_FACES]:
        if os.path.splitext(f)[1].lower() in FACES:
            try:
                vectors[f] = face_vectors(os.path.join(images_dir, f), tools)
            except (OSError, ValueError, Image.DecompressionBombError):
                continue
    return compare_faces(vectors, lambda x, y: tools[3].linalg.norm(x - y))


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
    towns, web, read, people = {k: kept.get(k) if isinstance(kept.get(k), dict) else {} for k in ("towns", "web", "read", "people")}.values()
    enrich.CHECKS.clear()
    if "--read" in sys.argv:
        read = read_all(case_dir, read)
        if read or os.path.exists(out_path):
            write_atomic(out_path, json.dumps(dict(kept, read=read), indent=1))
        return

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
    if "--faces" in sys.argv and os.path.isdir(images):
        try:
            people = faces(images)
            print(f"  Compared the faces in {plural(sum(1 for n in people['faces'].values() if n), 'picture')}")
        except ImportError:
            print("  ! Comparing faces needs an extra part. Install it with: ./catfish-check.sh setup --with-faces")
    if towns or web or read or people or enrich.CHECKS or os.path.exists(out_path):
        write_atomic(out_path, json.dumps({"towns": towns, "web": web, "read": read, "people": people, "checks": list(enrich.CHECKS)}, indent=1))
    bad = [c for c in enrich.CHECKS if c["status"] == "error"]
    if enrich.CHECKS:
        print(f"  {plural(len(enrich.CHECKS), 'photo lookup')}, {len(bad)} failed" + (": " + bad[0]["detail"].split(": ", 1)[-1] if bad else ""))


if __name__ == "__main__":
    main()
