#!/usr/bin/env python3
"""Build dashboards for catfish-check cases.

Usage:
  dashboard.py CASE_DIR          build CASE_DIR/dashboard.html (and refresh linked cases)
  dashboard.py --all CASES_HOME  rebuild every case plus CASES_HOME/overview.html
  dashboard.py --answered RESULTS_DIR TOOL [HANDLE]  site checks TOOL got an answer to (0 if it was mostly blocked)

Reads case.json and results/*, writes flipped image copies, results/index.json
(used to cross-check cases), evidence/sha256.txt and dashboard.html. Pillow and
phonenumbers are optional; without them flips, photo matching and phone analysis
are skipped.
"""

import csv
import functools
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, quote_plus
from zoneinfo import ZoneInfo

import aliases
import claims
import clues
import correlate
import kit
import money
import photolist
import scamlist
from common import (MAJOR_SITES, tidy_link, SHARED_SITES, SHORTENERS, caller_kind, country_name, country_of, home_zone, land_with_clock, host_of, is_stock, km_outside, load_case, mail_country, name_relation, numbers_in, names_match, only_surname_differs, parse_gps, phone_text, plural, sha256,
                    the_country, us_state, write_atomic)

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "dashboard_template.html")
OVERVIEW_TEMPLATE = os.path.join(HERE, "overview_template.html")
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".heic", ".jfif", ".avif"}
DHASH_MATCH = 12   # max differing bits (of 256) to call two photos visually the same
SAME_FACE, OTHER_FACE = 0.48, 0.68   # distance between two faces. Under the first they look like one person, over the second like two. In between nobody can say
DHASH_FLAT = 40    # hashes with fewer set (or unset) bits come from near-blank images and match anything
THUMB = (480, 600)
GPS_MARGIN_KM = 100  # country outlines are rough, so ignore anything near a border
THIRD_PARTY = "This may be an unrelated person, or someone whose details were stolen. Don't contact them"

try:
    from PIL import Image, ImageOps
    Image.MAX_IMAGE_PIXELS = 40_000_000   # twice that is refused. A small file can hold a picture that fills all memory
except ImportError:
    Image = ImageOps = None

EXIF_FIELDS = [
    ("Make", "Camera make"),
    ("Model", "Camera model"),
    ("DateTimeOriginal", "Taken"),
    ("CreateDate", "Created"),
    ("ModifyDate", "Modified"),
    ("Software", "Software"),
    ("ImageSize", "Size"),
    ("GPSPosition", "GPS"),
    ("Artist", "Artist"),
    ("Copyright", "Copyright"),
    ("ImageDescription", "Description"),
    ("UserComment", "Comment"),
]
EDITORS = ("photoshop", "lightroom", "gimp", "snapseed", "facetune", "picsart",
           "canva", "remini", "faceapp", "meitu", "stable diffusion", "midjourney", "dall")

# Byte strings that generators and Content Credentials leave in files.
AI_GENERATOR_MARKERS = [
    (b"Midjourney", "Midjourney"), (b"DALL-E", "DALL-E"), (b"DALL\xc2\xb7E", "DALL-E"),
    (b"Adobe Firefly", "Adobe Firefly"), (b"Stable Diffusion", "Stable Diffusion"),
    (b"stable-diffusion", "Stable Diffusion"), (b"ComfyUI", "ComfyUI"), (b"NovelAI", "NovelAI"),
    (b"Bing Image Creator", "Bing Image Creator"), (b"Microsoft Designer", "Microsoft Designer"),
    (b"Leonardo.Ai", "Leonardo"), (b"Ideogram", "Ideogram"), (b"Google Imagen", "Google Imagen"),
    (b"GPT-4o", "OpenAI GPT-4o"), (b"gpt-image", "OpenAI gpt-image"), (b"OpenAI", "OpenAI"),
]
SD_PNG_KEYS = ("parameters", "prompt", "workflow", "Dream", "sd-metadata", "invokeai_metadata",
               "generation_data")
GENERATOR_SIZES = {(512, 512), (768, 768), (832, 1216), (1216, 832), (896, 1152), (1152, 896),
                   (1344, 768), (768, 1344), (1024, 1536), (1536, 1024), (1792, 1024), (1024, 1792)}
LEVEL_RANK = {"info": 0, "warn": 1, "bad": 2}


def load_json(path, default=None, kind=None):
    """The contents of a JSON file, or the default if it's missing, damaged or not the kind of thing expected (that of the default)."""
    kind = kind or (type(default) if default is not None else object)
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError, RecursionError):
        return default
    return data if isinstance(data, kind) else default


def fooled_sites(results, tool):
    """Sites a tool said yes for when asked about a name nobody has."""
    sites = load_json(os.path.join(results, tool, "decoy.json"), {}).get("sites")
    return {s for s in sites if isinstance(s, str)} if isinstance(sites, list) else set()



_WIN_BASE = {}


def win_path(path):
    """The path as Windows sees it, starting with wsl.localhost, so it can be pasted into upload dialogs.
    wslpath is called once per folder; the rest is string work."""
    folder, name = os.path.split(path)
    if folder not in _WIN_BASE:
        base = ""
        if shutil.which("wslpath"):
            try:
                base = subprocess.run(["wslpath", "-w", folder], capture_output=True, text=True, timeout=5).stdout.strip()
            except (OSError, subprocess.SubprocessError):
                base = ""
        _WIN_BASE[folder] = base
    return _WIN_BASE[folder] + "\\" + name if _WIN_BASE[folder] else ""


def google(q):
    return "https://www.google.com/search?q=" + quote_plus(q)


def case_usernames(case):
    users = list(case.get("usernames") or [])
    if case.get("username") and case["username"] not in users:  # cases from older versions
        users.insert(0, case["username"])
    return users


# ---------------------------------------------------------------- images


def dhash_pair(im, n=16):
    """256-bit difference hashes of an image and of its mirror image. Survives resizing and re-saving.
    The mirror is taken from the shrunken copy, which gives the same bits as mirroring the original."""
    g = im.convert("L").resize((n + 1, n), Image.LANCZOS)

    def bits(img):
        px = img.tobytes()
        v = 0
        for row in range(n):
            for col in range(n):
                v = (v << 1) | (px[row * (n + 1) + col] > px[row * (n + 1) + col + 1])
        return f"{v:0{n * n // 4}x}"
    return bits(g), bits(ImageOps.mirror(g))


def same_picture(a, b):
    """The same photo, also when resized, saved again or flipped. Near-blank ones never count."""
    if not (usable_hash(a.get("dhash")) and usable_hash(b.get("dhash"))):
        return False
    return a.get("sha256") == b.get("sha256") or min(hamming(a["dhash"], h) for h in (b["dhash"], b.get("dhash_mirror")) if h) <= DHASH_MATCH


def hamming(a, b):
    return bin(_bits(a) ^ _bits(b)).count("1")


@functools.lru_cache(maxsize=None)   # comparing every case with every other asks for the same few hashes over and over
def _bits(h):
    return int(h, 16)


@functools.lru_cache(maxsize=None)
def usable_hash(h):
    """False for hashes of near-blank or flat images, which sit close to every other flat image."""
    if not h:
        return False
    ones = bin(_bits(h)).count("1")
    return DHASH_FLAT <= ones <= len(h) * 4 - DHASH_FLAT



def scan_markers(path):
    """Byte-level markers in a file. Cached per image, since it reads the whole file."""
    try:
        with open(path, "rb") as f:
            raw = f.read(40 << 20)
    except OSError:
        raw = b""
    return {
        "composite": b"compositeWithTrainedAlgorithmicMedia" in raw,
        "trained": b"trainedAlgorithmicMedia" in raw,
        "c2pa": b"c2pa" in raw or b"jumb" in raw,
        "generators": sorted({label for marker, label in AI_GENERATOR_MARKERS if marker in raw}),
    }


def ai_signals(markers, size, png_keys, software, model, made_by=""):
    """Signs that a photo was generated. Positive markers are strong; their absence proves nothing."""
    sig = []
    if made_by:
        sig.append({"level": "bad", "text": f"The file has the name that {made_by} gives to pictures it makes"})
    if markers.get("composite"):
        sig.append({"level": "warn", "text": "A label in the file says it was edited with generative AI"})
    elif markers.get("trained"):
        sig.append({"level": "bad", "text": "A label in the file says the image is AI-generated"})

    names = markers.get("generators") or []
    in_software = [g for g in names if g.lower() in (software or "").lower()]
    if names and markers.get("composite"):   # one corner filled in is not a made-up person
        sig.append({"level": "warn", "text": "The tool it names is " + ", ".join(names)})
    elif names and (markers.get("c2pa") or in_software or png_keys):
        sig.append({"level": "bad", "text": "The file names an AI image tool: " + ", ".join(names)})
    elif names:
        sig.append({"level": "info", "text": "The file's text mentions " + ", ".join(names) + ". That could be a caption or a file name"})
    if markers.get("c2pa"):
        sig.append({"level": "info", "text": "Has Content Credentials, a record of how the image was made. Inspect it at contentcredentials.org/verify"})
    if png_keys:
        sig.append({"level": "bad", "text": "Contains AI image generation settings (" + ", ".join(png_keys) + ")"})

    if size and tuple(size) == (1024, 1024):
        sig.append({"level": "info", "text": "1024×1024 square. AI face generators default to this size, and so do many ordinary crops"})
    elif size and tuple(size) in GENERATOR_SIZES:
        sig.append({"level": "info", "text": f"{size[0]}×{size[1]} is a size AI generators often output. Ordinary photos can be this size too"})

    if model:
        p = model.get("ai_probability")
        if model.get("error"):
            sig.append({"level": "info", "text": "Detector model failed on this file"})
        elif p is not None:
            pct = round(p * 100)
            level = "warn" if p >= 0.6 else "info"   # a detector score alone is never treated as proof
            sig.append({"level": level, "text": f"Detector model: {pct}% likely AI", "model_pct": pct})

    if not any(s["level"] != "info" for s in sig):
        sig.append({"level": "info", "text": "No AI markers found. Apps strip them, so this doesn't clear the photo"})
    level = max((s["level"] for s in sig), key=LEVEL_RANK.get)
    return sig, level



def photo_day(stamp):
    """The day a photo was taken as 2019-06-14, or "" when the camera's clock was never set (0000:00:00, 1970 or a date to come)."""
    try:
        d = datetime.strptime(str(stamp or "")[:10].replace("-", ":"), "%Y:%m:%d")
    except ValueError:
        return ""
    return d.date().isoformat() if 1990 <= d.year and d <= datetime.now() + timedelta(days=1) else ""


def readable_names(case_dir):
    """Rename photos and documents whose names hold bytes no web page can show. They come out of old zip files."""
    for sub in ("images", "documents"):
        folder = os.path.join(case_dir, sub)
        for f in os.listdir(folder) if os.path.isdir(folder) else []:
            clean = re.sub(r"[\x00-\x1f\x7f\udc80-\udcff]", "_", f)
            if clean != f and os.path.isfile(os.path.join(folder, f)):
                while os.path.exists(os.path.join(folder, clean)):
                    clean = "_" + clean
                os.rename(os.path.join(folder, f), os.path.join(folder, clean))


def photo_answers(results):
    """What photos.py found: {"towns": {position: name}, "web": {photo: pages that use it}, "checks": [...]}."""
    d = load_json(os.path.join(results, "photos.json"), {})
    part = lambda key, kind: d[key] if isinstance(d, dict) and isinstance(d.get(key), kind) else kind()   # noqa: E731
    web = {}
    for photo, w in part("web", dict).items():
        if isinstance(w, dict) and isinstance(w.get("pages"), list):
            pages = [{"url": p["url"], "title": str(p.get("title") or ""), "whole": bool(p.get("whole"))} for p in w["pages"] if isinstance(p, dict) and isinstance(p.get("url"), str)]
            web[photo] = {"pages": pages, "more": w["more"] if isinstance(w.get("more"), int) else 0, "guess": str(w.get("guess") or "")}
    read = {k: v for k, v in part("read", dict).items() if isinstance(v, dict)}
    people = part("people", dict)
    pairs = [p for p in people.get("pairs") or [] if isinstance(p, list) and len(p) == 3 and isinstance(p[0], str) and isinstance(p[1], str) and isinstance(p[2], (int, float))] if isinstance(people.get("pairs"), list) else []
    return {"read": read, "faces": people.get("faces") if isinstance(people.get("faces"), dict) else {}, "pairs": pairs, "towns": {k: v["name"] for k, v in part("towns", dict).items() if isinstance(v, dict) and isinstance(v.get("name"), str)}, "web": web,
            "lands": {k: str(v.get("country") or "").upper() for k, v in part("towns", dict).items() if isinstance(v, dict)},
            "checks": [c for c in part("checks", list) if isinstance(c, dict)]}


def read_flags(r, case):
    """What was written in a picture they sent."""
    out, known = [], {u.lower() for u in case_usernames(case)}
    lst = lambda key: [str(x) for x in r.get(key) or [] if isinstance(x, str)] if isinstance(r.get(key), list) else []   # noqa: E731
    if r.get("mark"):
        out.append({"level": "bad", "tag": "stock", "text": f"The watermark of {r['mark']} is on the picture. It is a preview of a photo that is for sale there"})
    for q in lst("qr")[:3]:
        out.append({"level": "warn", "tag": "qr", "text": f"There is a QR code in it that holds \"{q[:120]}\". Don't scan it with your phone" + (". The link was checked with the others they sent" if re.match(r"https?://", q, re.I) else "")})
    others = [h for h in lst("handles") if h.lower() not in known]
    if others:
        out.append({"level": "info", "tag": "written", "text": f"\"@{others[0]}\" is written on it, which isn't a username they gave you. The picture may come from that account, so check it"})
    return out + clues.paper(str(r.get("text") or ""))   # a photo of a "fund release order"


def face_signals(images, looked):
    """Whether the photos show one person, and whether a profile picture found online shows the same one. Never a name: faces are only compared with each other."""
    kind = {im["file"]: im["origin"] for im in images}
    alone = {f for f, n in looked["faces"].items() if n == 1 and f in kind}
    sent = sorted(f for f in alone if kind[f] == "provided")
    apart = [(a, b) for a, b, d in looked["pairs"] if a in sent and b in sent and d >= OTHER_FACE]
    out = []
    if apart:
        a, b = apart[0]
        out.append({"level": "warn", "tag": "faces", "cards": ["photos-card"], "text": f"The photos they sent don't seem to show one person: the faces in {a} and {b} are very different" + (f", and so {'is' if len(apart) == 2 else 'are'} {plural(len(apart) - 1, 'other pair')}" if len(apart) > 1 else "") +
                    ". Look for yourself. Age, sunglasses, filters and poor light fool this check, and it makes more mistakes with some people's faces than with others"})
    elif len(sent) >= 3 and sum(1 for a, b, d in looked["pairs"] if a in sent and b in sent and d <= SAME_FACE) == len(sent) * (len(sent) - 1) // 2:
        out.append({"level": "info", "tag": "faces", "cards": ["photos-card"], "text": f"The {len(sent)} photos they sent seem to show the same person. That doesn't say it is the person writing to you"})
    return out


def web_flag(web, case):
    """What Google's image search says about a photo, in one line."""
    names = [u.lower() for u in case_usernames(case)]
    others = [p for p in web.get("pages") or [] if not any(n in p["url"].lower() for n in names)]   # not their own pages
    whole = [p for p in others if p.get("whole")]
    sites = list(dict.fromkeys(h for h in (host_of(p["url"]) for p in whole) if h))
    stock = [s for s in sites if is_stock(s)]
    if stock:
        return {"level": "bad", "tag": "stock", "text": f"Google found this photo on {stock[0]}, which sells or gives away stock photos. Anyone can download it there"}
    if whole:
        shown = ", ".join(sites[:3]) + (f" and {len(sites) - 3} more" if len(sites) > 3 else "")
        return {"level": "warn", "tag": "elsewhere", "text": f"Google found this photo on {plural(len(whole), 'other web page')} ({shown}). Open them below and see whose name is with it"}
    if others:
        return {"level": "info", "text": f"Google found {plural(len(others), 'page')} with part of this photo or a changed copy. Look at them below"}
    return {"level": "info", "text": "Google found no other pages with this photo. It misses many, so try the searches below too"}


def build_images(case_dir, case):
    img_dir = os.path.join(case_dir, "images")
    flip_dir = os.path.join(img_dir, "flipped")
    thumb_dir = os.path.join(img_dir, "thumbs")
    results = os.path.join(case_dir, "results")
    exif = {os.path.basename(e.get("SourceFile", "")): e
            for e in load_json(os.path.join(results, "exif.json"), []) if isinstance(e, dict)}
    looked = photo_answers(results)
    model_out = load_json(os.path.join(results, "ai_model.json"), {}) or {}
    model_results = {k: v for k, v in model_out["results"].items() if isinstance(v, dict)} if isinstance(model_out.get("results"), dict) else {}
    cache_path = os.path.join(results, "imgcache.json")
    cache = load_json(cache_path, {}) or {}
    fresh = {}

    images = []
    files = sorted(f for f in os.listdir(img_dir)
                   if os.path.isfile(os.path.join(img_dir, f))
                   and os.path.splitext(f)[1].lower() in IMAGE_EXT) if os.path.isdir(img_dir) else []
    for name in files:
        path = os.path.join(img_dir, name)
        st = os.stat(path)
        key = [st.st_size, st.st_mtime_ns]
        thumb_name = name + ".jpg"  # keeps a.jpg and a.png apart
        flip_path, thumb_path = os.path.join(flip_dir, name), os.path.join(thumb_dir, thumb_name)
        c = cache.get(name) if isinstance(cache.get(name), dict) else None
        readable = os.path.splitext(name)[1].lower() != ".heic" and Image is not None
        hit = bool(c and c.get("key") == key and (not readable or not c.get("ok") or (os.path.exists(flip_path) and os.path.exists(thumb_path))))
        if not hit:  # decode once: hashes, mirrored copy and thumbnail
            c = {"key": key, "sha256": sha256(path), "markers": scan_markers(path), "size": None, "png_keys": [], "ok": False}
            if readable:
                try:
                    with Image.open(path) as im:
                        c["size"] = list(im.size)
                        c["png_keys"] = [k for k in SD_PNG_KEYS if k in (im.info or {})]
                        upright = ImageOps.exif_transpose(im)
                        if upright.mode.startswith("I;16"):   # else everything but the darkest parts turns white
                            upright = upright.convert("I").point(lambda v: v / 256).convert("L")
                        c["dhash"], c["dhash_mirror"] = dhash_pair(upright)
                        os.makedirs(flip_dir, exist_ok=True)
                        os.makedirs(thumb_dir, exist_ok=True)
                        mirrored = ImageOps.mirror(upright)   # always redone: a different photo can have taken over this name
                        (mirrored.convert("RGB") if flip_path.lower().endswith((".jpg", ".jpeg", ".jfif")) else mirrored).save(flip_path)
                        small = upright.convert("RGB")
                        small.thumbnail(THUMB)
                        small.save(thumb_path, quality=82)
                        c["ok"] = True
                except Exception as exc:  # unreadable or unsupported format
                    print(f"  ! could not process {name}: {exc}", file=sys.stderr)
        fresh[name] = c
        broken = readable and not c.get("ok")

        meta = exif.get(name, {})
        fields = [{"label": label, "value": str(meta[key_])}
                  for key_, label in EXIF_FIELDS if meta.get(key_) not in (None, "")]
        flags = []
        if broken:
            flags.append({"level": "info", "text": "The picture is damaged, not complete or of a kind this can't open, or it is far larger than any phone makes them, so it wasn't compared with other photos. Save it again and add it once more"})
        elif not any(meta.get(k) for k in ("Make", "Model", "DateTimeOriginal", "GPSPosition")):
            flags.append({"level": "info", "text": "No camera details in the file. Normal for photos saved from apps or social media"})
        origin = ("found" if re.match(r"found-[a-z0-9]+-", name)
                  else "video" if re.match(r"video-.*-frame\d+\.jpg$", name) else "provided")
        marks, made_by = clues.photo_file(name, meta) if origin == "provided" else ([], "")
        if origin == "provided" and (whose := clues.owner(meta, case.get("name") or "")):
            marks.append(whose)
        flags += marks + (read_flags(looked["read"][c["sha256"]], case) if origin != "found" and c["sha256"] in looked["read"] else [])
        known = photolist.find(c.get("dhash") or "", c.get("dhash_mirror") or "")
        if known:
            flags.append(photolist.flag(known, found=origin == "found"))
        gps = parse_gps(meta.get("GPSPosition"))
        if gps:
            away = km_outside(gps, country_of(case.get("location", "")))
            town = looked["towns"].get(f"{gps[0]:.2f},{gps[1]:.2f}")
            flags.append({"level": "info", "text": f"The file says where it was taken: {f'{town} ({gps[0]:.4f}, {gps[1]:.4f})' if town else f'{gps[0]:.4f}, {gps[1]:.4f}'}. " + ("Compare that with where they say they live" if town and (away is None or away <= GPS_MARGIN_KM) else
                "Paste that into a map and compare it with where they say they live" if away is None or away <= GPS_MARGIN_KM else
                f"That is about {away:,.0f} km outside {the_country(country_of(case.get('location', '')))}, where they say they live. A trip explains this")})
        software = str(meta.get("Software", ""))
        if any(e in software.lower() for e in EDITORS):
            flags.append({"level": "warn", "text": "Edited with " + software + ". Filters and retouching are common on dating photos", "tag": "edited"})
        if origin == "found":
            flags.insert(0, {"level": "info", "text": "Profile picture found online by the tool, not one they sent you. " + THIRD_PARTY})
        elif origin == "video":
            flags.insert(0, {"level": "info", "text": "Frame taken from a video they sent"})

        web = looked["web"].get(c["sha256"])
        if web and origin != "found":
            flags.append(web_flag(web, case))

        ai, ai_level = ai_signals(c.get("markers") or {}, c.get("size"), c.get("png_keys"), software, model_results.get(name), made_by)
        ok = c.get("ok")
        images.append({
            "file": name, "origin": origin,
            "src": "images/" + quote(name),
            "thumb": "images/thumbs/" + quote(thumb_name) if ok else "images/" + quote(name),
            "flipped": "images/flipped/" + quote(name) if ok else "",
            "win_path": win_path(path),
            "win_path_flipped": win_path(flip_path) if ok else "",
            "sha256": c["sha256"], "bytes": st.st_size, "gps": list(gps) if gps else None,
            "web": web if origin != "found" else None, "exif": fields, "flags": flags, "ai": ai, "ai_level": ai_level, "url": "",
            "taken": photo_day(meta.get("DateTimeOriginal")), "camera": clues.camera_name(meta) if origin == "provided" else "", "ids": clues.camera_ids(meta) if origin == "provided" else [],
            "clock": clues.camera_clock(meta) if origin == "provided" else None, "land": looked["lands"].get(f"{gps[0]:.2f},{gps[1]:.2f}", "") if gps else "", "listed": known["last"][1] if known and known["distance"] <= photolist.SAME and origin != "found" else "", "text": str(looked["read"].get(c["sha256"], {}).get("text") or "") if origin != "found" else "",
            "dhash": c.get("dhash", ""), "dhash_mirror": c.get("dhash_mirror", ""),
        })
    if fresh != cache:
        write_atomic(cache_path, json.dumps(fresh))
    for folder, wanted in ((flip_dir, set(files)), (thumb_dir, {f + ".jpg" for f in files})):   # copies of photos taken out of the case
        for f in os.listdir(folder) if os.path.isdir(folder) else []:
            if f not in wanted:
                os.remove(os.path.join(folder, f))

    # A picture found on their own profiles that matches one they sent ties the accounts together.
    sent = [im for im in images if im["origin"] == "provided" and usable_hash(im["dhash"])]
    for im in images:
        if im["origin"] != "found" or not usable_hash(im["dhash"]) or not sent:
            continue
        same = next((p for p in sent if same_picture(im, p)), None)
        if same:
            im["flags"].insert(1, {"level": "info", "text": f"Looks like the same picture as {same['file']}, so this account uses the photos they sent you"})

    images.sort(key=lambda im: {"provided": 0, "video": 1}.get(im["origin"], 2))   # what they sent comes first
    first = {}
    for im in images:   # one profile picture used on five sites is shown once
        if im["origin"] == "found":
            top = first.setdefault(im["sha256"], im)
            if top is not im:
                im["same_as"] = top["file"]
                top.setdefault("also", []).append(im["file"])
    for url in case.get("image_urls", []):
        images.append({"file": url.rsplit("/", 1)[-1][:60] or url, "origin": "provided", "src": url, "thumb": url, "flipped": "",
                       "win_path": "", "win_path_flipped": "", "sha256": "", "bytes": 0, "taken": "",
                       "exif": [], "flags": [{"level": "info", "text": "Remote image (not downloaded)"}],
                       "ai": [], "ai_level": "info", "url": url, "dhash": "", "dhash_mirror": ""})
    return images, model_out.get("model", "")


# ---------------------------------------------------------------- usernames

def socialscan_rows(results):
    data = load_json(os.path.join(results, "socialscan.json"))
    if isinstance(data, dict):
        return [dict(r, query=r.get("query", q)) for q, lst in data.items() if isinstance(lst, list) for r in lst if isinstance(r, dict)]
    return [r for r in data if isinstance(r, dict)] if isinstance(data, list) else []


def socialscan_hits(results):
    """Queries socialscan found to be taken (an account exists) on a platform."""
    out = []
    for r in socialscan_rows(results):
        if _true(r.get("success")) and _true(r.get("valid")) and not _true(r.get("available", True)):
            q = str(r.get("query", ""))
            out.append({"platform": str(r.get("platform", "")), "query": q, "link": r.get("link") or "",
                        "type": "email" if "@" in q else "username"})
    fooled = {(h["platform"], h["type"]) for h in out if h["query"].startswith(NOBODY)}
    return [h for h in out if (h["platform"], h["type"]) not in fooled]


def _true(v):
    return str(v).strip().lower() == "true"


def _csv_rows(pattern):
    for path in glob.glob(pattern):
        with open(path, newline="", encoding="utf-8", errors="replace") as f:
            yield from csv.DictReader(f)


def sherlock_state(row):
    """claimed, available, illegal or unknown. Sherlock reads some refusals ("403 forbidden", "429 too many requests", server
    errors) as yes or no, depending on the site. A refusal is no answer."""
    state = (row.get("exists") or "").strip().lower()
    code = str(row.get("http_status") or "").strip()
    if code.isdigit() and state in ("claimed", "available"):
        code = int(code)
        if code in (401, 403, 407, 408, 429) or code >= 500 or (state == "claimed" and code >= 400):
            return "unknown"
    return state


# Measured by feeding every Holehe check a refusal or an empty page. These say "no account" whatever comes back, so their "no"
# isn't an answer. bodybuilding.com says "yes" to anyone.
HOLEHE_EMPTY_NO = {"amazon", "archive", "armurerieauxerre", "axonaut", "blip", "bodybuilding", "caringbridge", "devrant", "diigo", "docker", "dominosfr", "envato", "fanpop",
                   "flickr", "freelancer", "gravatar", "laposte", "office365", "parler", "sevencups", "sporcle", "taringa", "tellonym", "wattpad"}
HOLEHE_ALWAYS_YES = {"bodybuilding"}
CSV_TOOLS = {"sherlock": "Sherlock", "whatsmyname": "WhatsMyName"}   # both write the same kind of file
NOBODY = "zqxjkv"   # how the nonsense names start


def holehe_answered(row):
    if _true(row.get("rateLimit")) or _true(row.get("error")):
        return False
    return _true(row.get("exists")) or (row.get("name") or "").lower() not in HOLEHE_EMPTY_NO


def holehe_is_for(path, address):
    """Holehe names its file holehe_<time>_<email>_results.csv. A file for an earlier address must not describe this one."""
    return not address or f"_{address.lower()}_results" in os.path.basename(path).lower()


def coverage(results, tool, kind="", address="", handle=""):
    """How many site checks a tool got an answer to, as {answered, total}, or None if it left no results.
    Sites block these tools all the time, and a blocked check must never read as "nothing found"."""
    if tool in CSV_TOOLS:
        states = [sherlock_state(r) for r in _csv_rows(os.path.join(results, tool, (glob.escape(handle) or "*") + ".csv"))]
        states = [s for s in states if s != "illegal"]   # the site doesn't allow such a username, so there is nothing to check
        answered = sum(1 for s in states if s in ("claimed", "available"))
        return {"answered": answered, "total": len(states)} if states else None
    if tool == "holehe":
        rows = [r for p in glob.glob(os.path.join(results, "holehe", "*.csv")) if holehe_is_for(p, address) for r in _csv_rows(glob.escape(p))]
        answered = sum(1 for r in rows if holehe_answered(r))
        return {"answered": answered, "total": len(rows)} if rows else None
    if tool == "socialscan":
        rows = [r for r in socialscan_rows(results) if not str(r.get("query", "")).startswith(NOBODY) and ("@" in str(r.get("query", ""))) == (kind == "email")
                and (not address or str(r.get("query", "")).lower() == address.lower())]
        return {"answered": sum(1 for r in rows if _true(r.get("success"))), "total": len(rows)} if rows else None
    if tool == "maigret":
        # Its report lists only the accounts it found; the share of failed checks is in its log.
        if not glob.glob(os.path.join(results, "maigret", "*_simple.json")):
            return None
        text = ""
        for path in (glob.glob(os.path.join(results, "maigret", (glob.escape(handle) or "*") + ".log"))
                     or [os.path.join(results, "maigret.log")]):
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    text += f.read()
            except OSError:
                return None
        runs = len(re.findall(r"Search by username .* returned", text)) or 1
        failed = sum(float(x) for x in re.findall(r'Too many errors of type "[^"]*" \(([\d.]+)%\)', text)) / runs
        return {"answered": max(0, round(100 - failed)), "total": 100, "percent": True}
    return None


def combine(parts):
    """Overall reading of several tools: 'ok', 'partial' (under half answered) or 'blocked' (hardly any did)."""
    parts = [p for p in parts if p]
    if not parts:
        return None
    best = max(p["answered"] / p["total"] for p in parts if p["total"])
    return "blocked" if best < 0.1 else "partial" if best < 0.5 else "ok"


def coverage_text(c):
    return f"{c['answered']}% of sites answered" if c.get("percent") else f"{c['answered']} of {c['total']} site checks got an answer"


TOOL_JOB = {"sherlock": "Username scan (Sherlock)", "whatsmyname": "Second username scan (WhatsMyName)", "maigret": "Deep username scan (Maigret)",
            "holehe": "Email account check (Holehe)", "socialscan": "Big-platform check (socialscan)"}


def still_true(enrich, case):
    """(the answers without those about something that has been changed or removed since, what was changed). A check that was stopped halfway leaves the earlier answers behind."""
    about = enrich.get("about")
    if not isinstance(about, dict):
        return enrich, []
    value = lambda x: sorted(map(str, x)) if isinstance(x, list) else str(x or "")   # noqa: E731
    changed = [k for k in about if value(about[k] or "") != value(case.get(k) or ("" if not isinstance(about[k], list) else []) or "")]
    if not changed:
        return enrich, []
    e = dict(enrich)
    gone = [re.sub(r"\D", "", str(about["phone"]))] if "phone" in changed and about.get("phone") else []
    gone += [str(about["email"]).lower()] if "email" in changed and about.get("email") else []
    for part, keys in (("phone", ("phone",)), ("email", ("email",)), ("story", ("name", "occupation", "employer", "location", "phone", "email")), ("whatsapp", ("phone",))):
        if set(keys) & set(changed):
            e[part] = None
    if "usernames" in changed or "variants" in changed:
        now = {str(u).lower() for u in (case.get("usernames") or []) + (case.get("variants") or [])}
        e["profiles"] = [p for p in e.get("profiles") or [] if isinstance(p, dict) and str(p.get("handle") or "").lower() in now | {""}]
    for part, key, field in (("links", "links", "input"), ("wallets", "wallets", "address"), ("ibans", "ibans", "iban")):
        if key in changed:
            old = {re.sub(r"\W", "", str(x)).lower() for x in (about.get(key) or [])} - {re.sub(r"\W", "", str(x)).lower() for x in case.get(key) or []}
            e[part] = [x for x in e.get(part) or [] if not (isinstance(x, dict) and x.get("source") == "you" and re.sub(r"\W", "", str(x.get(field))).lower() in old)]
    for part in ("known", "listed", "history"):
        if isinstance(e.get(part), list):
            e[part] = [x for x in e[part] if not any(g and (g in str(x).lower() or g.isdigit() and g in re.sub(r"[^\d]", "", str(x))) for g in gone)]
    return e, changed


def left_open(case_dir, case, enrich, changed):
    """What was given but never looked at, because a check was stopped or broke off, and saved answers that can't be read."""
    out, results = [], os.path.join(case_dir, "results")
    broken = [f for f in ("chat.json", "enrich.json", "photos.json", "twilio.json") if os.path.isfile(os.path.join(results, f)) and load_json(os.path.join(results, f)) is None]
    if broken:
        out.append({"text": f"Saved answers are damaged and couldn't be read ({', '.join(broken)}). What was in them is missing on this page. Run the check again", "card": "evidence-card"})
    folder = os.path.join(case_dir, "input")
    chats = [os.path.join(folder, f) for f in (os.listdir(folder) if os.path.isdir(folder) else []) if f.startswith("chat.")]
    answer = os.path.join(results, "chat.json")
    if chats and "chat.json" not in broken and (not os.path.isfile(answer) or os.path.getmtime(answer) < max(map(os.path.getmtime, chats)) - 1) and not case.get("demo"):
        out.append({"text": "The chat you added hasn't been read yet, because the last check stopped before that. Run the check again", "card": "chat-card"})
    words = {"phone": "phone number", "email": "email address", "usernames": "usernames", "links": "links", "wallets": "wallets", "ibans": "bank accounts", "name": "name", "occupation": "job", "employer": "employer", "location": "place they live"}
    if not enrich and "enrich.json" not in broken:
        given = [w for k, w in words.items() if case.get(k)]
        if given:
            out.append({"text": f"The last check stopped before the lookups, so these weren't checked: {', '.join(given)}. Run the check again", "card": "evidence-card"})
    elif new := [words[k] for k in changed if k in words and case.get(k)]:
        out.append({"text": f"Changed since the last full check, and not checked yet: {', '.join(new)}. Run the check again", "card": "evidence-card"})
    return out


def unchecked(accounts, email, enrich, chat=None):
    """Checks that were blocked or failed, so their silence isn't mistaken for good news."""
    out = []
    for section, card in ((accounts, "accounts-card"), (email, "contact-card")):
        for tool, c in ((section or {}).get("coverage") or {}).items():
            if combine([c]) != "ok":
                out.append({"text": f"{TOOL_JOB[tool]}{' for the ' + ('email' if card == 'contact-card' else 'usernames') if tool == 'socialscan' else ''}: only {coverage_text(c)}", "card": card})
    old = [c["name"] for c in (enrich or {}).get("checks", []) if c.get("status") == "saved"]
    failed = [c["name"] for c in (enrich or {}).get("checks", []) if c.get("status") == "error"]
    skipped = [c["name"] for c in (enrich or {}).get("checks", []) if c.get("status") == "skipped"]
    if (enrich or {}).get("network_down"):
        out.append({"text": "Online lookups: the internet couldn't be reached", "card": "evidence-card"})
    elif failed or skipped:
        names = failed + skipped
        out.append({"text": f"{plural(len(names), 'online lookup')} didn't get an answer: " + "; ".join(n.replace(", ", " and ") for n in names[:5])
                            + (f" and {len(names) - 5} more" if len(names) > 5 else ""), "card": "evidence-card"})
    if old:
        out.append({"text": f"{plural(len(old), 'lookup')} didn't answer this time, so {'its earlier answer is' if len(old) == 1 else 'their earlier answers are'} shown: " + "; ".join(n.replace(", ", " and ") for n in old[:5])
                            + (f" and {len(old) - 5} more" if len(old) > 5 else ""), "card": "evidence-card"})
    v = (chat or {}).get("voices") or {}
    if v.get("all", 0) > v.get("heard", 0):
        left = v["all"] - v["heard"]
        out.append({"text": (f"{plural(left, 'voice message')} in the chat {'was' if left == 1 else 'were'} not listened to. " + ("Run: ./catfish-check.sh setup --with-voice, then this check again" if v.get("files") else
                             "Add the whole .zip file of the export instead of only its text" if not v.get("heard") else "They are too many, too long or damaged")), "card": "chat-card"})
    out += [{"text": t, "card": "sent-card" if "chat" in t else "accounts-card"} for t in (enrich or {}).get("limits", [])]
    return out


def always_yes(results, tool, name):
    """Sites that claimed to have a nonsense username, so their "yes" means nothing."""
    if tool in CSV_TOOLS:
        sites = [r.get("name") for r in _csv_rows(os.path.join(results, tool, glob.escape(name) + ".csv")) if sherlock_state(r) == "claimed"]
    elif tool == "holehe":
        sites = [r.get("name") for p in glob.glob(os.path.join(results, "holehe", "*.csv")) if holehe_is_for(p, name) for r in _csv_rows(glob.escape(p)) if _true(r.get("exists"))]
    else:
        sites = list(load_json(os.path.join(results, "maigret", f"report_{name}_simple.json"), {}) or {})
    return sorted({s for s in sites if s})


def build_accounts(results, case):
    accounts, doubtful = {}, {}
    fooled = {n: fooled_sites(results, t) for t, n in (*CSV_TOOLS.items(), ("maigret", "Maigret"))}
    handles = case_usernames(case) + [v for v in case.get("variants", []) if v not in case_usernames(case)]
    current = {h.lower() for h in handles}

    def add(site, url, source, username, tags=None):
        if not url or username.lower() not in current:  # results for a handle since removed from the case
            return
        who = correlate.account(url)
        key = f"{who[0]}:{who[1]}" if who and who[0] != "web" else re.sub(r"^https?://(www\.)?|\?lang=\w+$|/$", "", url.lower()).rstrip("/")   # the tools write the same address in different ways
        if site in fooled.get(source, ()):
            doubtful.setdefault(key, {"site": site, "url": url, "username": username})
            return
        a = accounts.setdefault(key, {"site": site, "url": url, "username": username,
                                      "sources": [], "tags": []})
        if source not in a["sources"]:
            a["sources"].append(source)
        for t in tags or []:
            if t not in a["tags"]:
                a["tags"].append(t)

    ran = {"sherlock": False, "maigret": False, "whatsmyname": False}
    for tool, shown in CSV_TOOLS.items():
        for path in glob.glob(os.path.join(results, tool, "*.csv")):
            ran[tool] = True
            fallback = os.path.splitext(os.path.basename(path))[0]
            with open(path, newline="", encoding="utf-8", errors="replace") as f:
                for row in csv.DictReader(f):
                    if sherlock_state(row) == "claimed":
                        add(row.get("name") or "", row.get("url_user") or "", shown, row.get("username") or fallback)

    for path in glob.glob(os.path.join(results, "maigret", "*_simple.json")):
        ran["maigret"] = True
        m = re.match(r"report_(.+)_simple\.json$", os.path.basename(path))
        fallback = m.group(1) if m else ""
        data = load_json(path, {}) or {}
        for site, d in data.items():
            if not isinstance(d, dict):
                continue
            status = d.get("status") if isinstance(d.get("status"), dict) else {}
            if str(status.get("status", "Claimed")).lower() != "claimed":
                continue
            tags = status.get("tags") or (d.get("site") or {}).get("tags") or []
            add(site, d.get("url_user") or status.get("url") or "", "Maigret",
                d.get("username") or fallback, [t for t in tags if isinstance(t, str)])

    for hit in socialscan_hits(results):
        if hit["type"] != "email" and hit.get("link"):
            ran["socialscan"] = True
            add(hit["platform"], hit["link"], "socialscan", hit["query"])

    rows = sorted(accounts.values(), key=lambda a: (-len(a["sources"]), a["site"].lower()))
    counts = {h: sum(1 for r in rows if r["username"].lower() == h.lower()) for h in handles}
    cov = {t: c for t in ("sherlock", "whatsmyname", "maigret", "socialscan") if (c := coverage(results, t, "username"))}
    ran["socialscan"] = "socialscan" in cov
    left_out = sorted((d for k, d in doubtful.items() if k not in accounts), key=lambda d: (d["site"].lower(), d["username"].lower()))
    return {"ran": ran, "rows": rows, "doubtful": left_out, "coverage": cov, "reach": combine(cov.values()),
            "handles": [{"name": h, "variant": h in case.get("variants", []), "hits": counts[h]}
                        for h in handles]}


# ---------------------------------------------------------------- email / phone

def build_email(case, results, enrich=None):
    address = case.get("email", "")
    if not address:
        return None
    hits, left_out = [], []
    fooled = HOLEHE_ALWAYS_YES | fooled_sites(results, "holehe")
    for path in glob.glob(os.path.join(results, "holehe", "*.csv")):
        if not holehe_is_for(path, address):
            continue
        with open(path, newline="", encoding="utf-8", errors="replace") as f:
            for row in csv.DictReader(f):
                if _true(row.get("exists")) and row.get("name") in fooled:
                    left_out.append(row.get("domain") or row["name"])
                elif _true(row.get("exists")):
                    hits.append({"name": row.get("name", ""), "domain": row.get("domain", ""),
                                 "recovery": row.get("emailrecovery") or "",
                                 "phone": row.get("phoneNumber") or ""})
    domain = address.split("@")[-1].lower() if "@" in address else ""
    free = {"gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "icloud.com", "aol.com",
            "proton.me", "protonmail.com", "gmx.com", "mail.com", "yandex.com", "live.com"}
    flags = []
    if domain in free:
        flags.append({"level": "info", "text": "Free webmail provider. Most people use one"})
    seen = {h["name"].lower() for h in hits}
    for hit in socialscan_hits(results):
        if hit["type"] == "email" and hit["query"].lower() == address.lower() and hit["platform"].lower() not in seen:
            hits.append({"name": hit["platform"], "domain": "", "recovery": "", "phone": ""})
    extra = (enrich or {}).get("email") or {}
    cov = {t: c for t in ("holehe", "socialscan") if (c := coverage(results, t, "email", address))}
    ran = bool(cov)
    return {"coverage": cov, "reach": combine(cov.values()), "address": address, "domain": domain, "probe_ran": ran, "services": hits, "left_out": sorted(set(left_out)),
            "facts": extra.get("facts", []), "flags": extra.get("signals", []) + flags}


TWILIO_TYPES = {
    "mobile": "Mobile", "landline": "Landline", "fixedVoip": "Fixed VoIP",
    "nonFixedVoip": "Non-fixed VoIP (app number)", "personal": "Personal", "tollFree": "Toll free",
    "premium": "Premium rate", "sharedCost": "Shared cost", "uan": "UAN", "voicemail": "Voicemail",
    "pager": "Pager", "unknown": "Unknown",
}



GENERIC_NOTE = "Caller-name records are often out of date, shared on a family plan, or blank"


def apply_twilio(out, case, results):
    tw = load_json(os.path.join(results, "twilio.json"), {})
    if not tw:
        return
    if out.get("e164") and tw.get("phone_number") and tw["phone_number"] != out["e164"]:
        return  # that lookup was for a number this case used earlier
    lti = tw.get("line_type_intelligence") or {}
    cn = tw.get("caller_name") or {}
    t = lti.get("type") or ""
    out["twilio"] = {
        "line_type": TWILIO_TYPES.get(t, t or "Unknown"),
        "raw_type": t,
        "carrier": lti.get("carrier_name") or "",
        "caller_name": cn.get("caller_name") or "",
        "caller_type": (cn.get("caller_type") or "").title(),
        "errors": [e for e in (lti.get("error_code"), cn.get("error_code")) if e],
    }
    if t:
        out["type"] = TWILIO_TYPES.get(t, t)
    if lti.get("carrier_name"):
        out["carrier"] = lti["carrier_name"]
    answered = {"needs-twilio", "voip-range"} if t and t != "unknown" else set()   # an empty answer settles nothing
    answered |= {"no-carrier"} if lti.get("carrier_name") else set()
    out["flags"] = [f for f in out["flags"] if f.get("tag") not in answered]
    if t == "nonFixedVoip":
        out["voip"] = True
        out["flags"].append({"level": "warn", "tag": "voip", "text": "Internet phone number from an app (the Google Voice or TextNow kind). "
                             "Anyone can create one in minutes without ID. Scammers use them a lot, and so do people protecting their privacy"})
    elif t == "fixedVoip":
        out["voip"] = False
        out["flags"].append({"level": "info", "text": "Internet phone line tied to an address, like a home or office phone from a cable company"})
    elif t == "mobile":
        out["voip"] = False
        out["flags"].append({"level": "info", "text": "Mobile line registered with a carrier"})

    caller, claimed = out["twilio"]["caller_name"], case.get("name", "")
    kind = out["twilio"]["caller_kind"] = caller_kind(caller, cn.get("caller_type") or "", out.get("location", ""))
    match, how = name_relation(caller.replace(",", " "), claimed) if caller and claimed and kind in ("person", "company") else (None, "")
    say = lambda level, text, **more: out["flags"].append({"level": level, "text": text, **more})   # noqa: E731
    if match is True:
        say("info", f"The caller name on file (\"{caller}\") matches the name they gave")
    elif kind == "spam":
        say("warn", f"The caller name on file is \"{caller}\". Phone companies show that for numbers with many complaints. Callers can fake the number shown, so the owner isn't always to blame", tag="reports")
    elif kind == "company":
        say("info", f"The caller name on file is \"{caller}\", which looks like a company and not a person")
    elif kind == "place":
        say("info", f"The caller name on file is only a place, \"{caller}\"")
    elif kind == "person" and not claimed:
        say("info", f"The caller name on file is \"{caller}\". {GENERIC_NOTE}. {THIRD_PARTY}")
    elif kind == "person" and match is False:
        say("warn", f"The caller name on file is \"{caller}\", not {claimed}. {GENERIC_NOTE}. {THIRD_PARTY}", tag="name")
    elif kind == "person":
        say("info", f"The caller name on file is \"{caller}\". That is close to the name they gave, but not the same" + (". The surname fits, so it can be a relative who pays for the phone" if how == "family" else "") + f". {THIRD_PARTY}")
    elif cn.get("error_code"):
        say("info", "The caller name couldn't be looked up this time")
    elif cn and out.get("region") in ("US", "CA", "", None):
        say("info", f"No real caller name on file, only \"{caller}\"" if caller else "No caller name on file. Common for prepaid and internet numbers")


VIRTUAL = re.compile(r"\b(?:onoff\w*|twilio|message ?bird|voxbone|tismi|mobiweb|cardboardfish|core telecom|magrathea|simwood|aql|legos|lleida|telecoms cloud|infovoip|voip analysis|swiftnet|stour marine|wavecrest|monty uk|nexmo|vonage|sinch|telnyx|didww|plivo)\b", re.I)


def build_phone(case, results):
    raw = (case.get("phone") or "").strip()
    if not raw:
        return None
    out = {"input": raw, "parsed": False, "flags": [], "voip": False}
    try:
        import phonenumbers
        from phonenumbers import carrier, geocoder, timezone as ptz, PhoneNumberType as T
    except ImportError:
        out["flags"].append({"level": "info", "text": "Run setup to enable phone analysis"})
        apply_twilio(out, case, results)
        return out
    region = case.get("region", "US") or "US"
    text = phone_text(raw, region)
    typed = numbers_in(raw)
    if len({re.sub(r"\D", "", x)[-9:] for x in typed}) > 1:
        out["flags"].append({"level": "info", "text": f"More than one number was typed. Only the first, {typed[0]}, was checked. Make a second check for the other"})
    elif text.startswith("+") and typed and "+" not in raw and not typed[0].startswith("00") and "wa.me" not in raw and "phone=" not in raw:
        out["flags"].append({"level": "info", "text": f"It was typed without a country code. As a number of {the_country(region)} it can't exist, so it was read as {text}"})
    digits = re.sub(r"\D", "", text)
    if text.startswith("+") and digits.startswith("888") and len(digits) in (7, 11):   # sold by Telegram, not by a phone company. enrich.py says more
        out.update(parsed=False, type="Anonymous Telegram number", international="+" + digits)
        return out
    try:
        n = phonenumbers.parse(text, region)
    except phonenumbers.NumberParseException:
        out["flags"].append({"level": "info", "text": "Couldn't read this as a phone number. Add the country code, for example +1 or +44"})
        return out

    types = {T.MOBILE: "Mobile", T.FIXED_LINE: "Landline", T.FIXED_LINE_OR_MOBILE: "Mobile or landline",
             T.VOIP: "Internet phone (VoIP)", T.TOLL_FREE: "Toll free", T.PREMIUM_RATE: "Premium rate",
             T.PERSONAL_NUMBER: "Personal number", T.PAGER: "Pager", T.UAN: "Company number",
             T.VOICEMAIL: "Voicemail", T.SHARED_COST: "Shared cost"}
    t = phonenumbers.number_type(n)
    valid = phonenumbers.is_valid_number(n)
    num_region = phonenumbers.region_code_for_number(n) or ""
    out.update({
        "parsed": True,
        "valid": valid,
        "e164": phonenumbers.format_number(n, phonenumbers.PhoneNumberFormat.E164),
        "international": phonenumbers.format_number(n, phonenumbers.PhoneNumberFormat.INTERNATIONAL),
        "national": phonenumbers.format_number(n, phonenumbers.PhoneNumberFormat.NATIONAL),
        "region": num_region,
        "location": geocoder.description_for_number(n, "en") or "",
        "carrier": carrier.name_for_number(n, "en") or "",
        "type": types.get(t, "Unknown"),
        "voip": False,
        "timezones": [z for z in ptz.time_zones_for_number(n) if z != "Etc/Unknown"],
    })
    if not valid:
        guessed = not text.startswith("+")
        out["flags"].append({"level": "warn", "text": (f"This doesn't work as a {country_name(region)} number. If it is from another country, "
                             "add the country code (for example +44)") if guessed else "This number isn't valid for its country. Check it was typed correctly"})
    if clues.film_number(out["e164"]) and not case.get("demo"):   # the demo has to use one
        out["flags"].append({"level": "bad", "tag": "invented", "text": "This is a number that phone regulators keep free for films and books. Nobody can have it, so it was made up"})
    if t == T.VOIP:
        out["flags"].append({"level": "warn", "tag": "voip-range", "text": "The number is in a range used for internet phone lines. In many countries "
                             "(France, Japan, Germany) ordinary home phones use these too"})
    if t in (T.PREMIUM_RATE, T.TOLL_FREE):
        out["flags"].append({"level": "warn", "text": out["type"] + " number, not a personal line"})
    if num_region in ("US", "CA") and t == T.FIXED_LINE_OR_MOBILE:
        out["flags"].append({"level": "info", "tag": "needs-twilio", "text": "For US and Canadian numbers, only a paid lookup can tell an app number "
                             "from a real mobile. Twilio, a phone company, does that for about 2 cents. To set it up, run ./catfish-check.sh twilio-setup"})
    if t == T.PERSONAL_NUMBER:
        out["flags"].append({"level": "warn", "tag": "voip-range", "text": "This is a forwarding number, which can ring in any country" + (". British numbers that start with +44 70 look like mobiles, cost a lot to call, and have been used by scammers for twenty years" if num_region == "GB" else "")})
    if num_region not in ("US", "CA") and VIRTUAL.search(out["carrier"]):   # for those two the block of numbers is looked up online
        out["voip_block"] = out["carrier"]
        out["flags"].append({"level": "warn", "tag": "voip-range", "text": f"The number comes from a block that belongs to {out['carrier']}, a company that supplies numbers to apps and businesses. Anyone can rent one without living in "
                             f"{the_country(num_region) if num_region else 'that country'}. Numbers can move between companies, so this is a hint"})
    if not out["carrier"]:
        out["flags"].append({"level": "info", "tag": "no-carrier", "text": "Carrier unknown. Numbers move between carriers"})
    claimed = country_of(case.get("location", ""))
    if valid and claimed and num_region and claimed != num_region:
        out["flags"].append({"level": "info", "tag": "place", "text": f"The number is from {the_country(num_region)}; they say they live in "
                             f"{the_country(claimed)}. People do keep old numbers when they move"})
    apply_twilio(out, case, results)
    return out


# ---------------------------------------------------------------- links

def build_links(case, phone):
    groups = []
    e, n, loc = (case.get(k, "") for k in ("email", "name", "location"))

    for u in case_usernames(case):
        groups.append({"title": "@" + u, "links": [
            {"label": f'Google "{u}"', "url": google(f'"{u}"')},
            {"label": "Google + scam terms", "url": google(f'"{u}" scam OR scammer OR catfish OR fake')},
            {"label": "Reddit mentions", "url": "https://www.reddit.com/search/?q=" + quote_plus(f'"{u}"')},
            {"label": "Instagram", "url": f"https://www.instagram.com/{quote(u)}/"},
            {"label": "TikTok", "url": f"https://www.tiktok.com/@{quote(u)}"},
            {"label": "Snapchat", "url": f"https://www.snapchat.com/@{quote(u)}"},
            {"label": "Facebook", "url": f"https://www.facebook.com/{quote(u)}"},
        ]})
    if case_usernames(case):
        u = case_usernames(case)[0]
        groups.append({"title": "Username tools", "links": [
            {"label": "WhatsMyName (web)", "url": "https://whatsmyname.app/"},
            {"label": "Dating sites on Google", "url": google(f'"{u}" (site:pof.com OR site:okcupid.com OR site:match.com OR site:badoo.com OR site:zoosk.com OR site:tinder.com)')},
            {"label": "Telegram search (Lyzem)", "url": "https://lyzem.com/search?q=" + quote_plus(u)},
            {"label": "Dark web search (Ahmia)", "url": "https://ahmia.fi/search/?q=" + quote_plus(u)}]})
    if e:
        groups.append({"title": "Email", "links": [
            {"label": f'Google "{e}"', "url": google(f'"{e}"')},
            {"label": "Google + scam terms", "url": google(f'"{e}" scam OR scammer OR fraud')},
            {"label": "Have I Been Pwned", "url": "https://haveibeenpwned.com/"},
        ]})
    if phone and phone.get("parsed"):
        forms = [phone["e164"], phone["national"], phone["international"]]
        links = [
            {"label": "Google all formats", "url": google(" OR ".join(f'"{x}"' for x in forms))},
            {"label": "Google + scam terms", "url": google(f'"{phone["national"]}" scam OR scammer')},
            {"label": "Reddit r/scams", "url": "https://www.reddit.com/r/Scams/search/?q=" + quote_plus(phone["national"])},
        ]
        if phone.get("region") in ("US", "CA"):
            digits = phone["e164"].lstrip("+")
            if len(digits) == 11:
                links.append({"label": "800notes", "url":
                              f"https://800notes.com/Phone.aspx/{digits[0]}-{digits[1:4]}-{digits[4:7]}-{digits[7:]}"})
        groups.append({"title": "Phone", "links": links})
    if n:
        q = f'"{n}"' + (f' "{loc}"' if loc else "")
        groups.append({"title": "Claimed name", "links": [
            {"label": "Google name" + (" + location" if loc else ""), "url": google(q)},
            {"label": "Google Images", "url": "https://www.google.com/search?tbm=isch&q=" + quote_plus(q)},
            {"label": "LinkedIn people", "url": "https://www.linkedin.com/search/results/people/?keywords=" + quote_plus(n)},
            {"label": "Name + scam terms", "url": google(f'"{n}" romance scam OR scammer OR fake profile')},
        ]})
    if case.get("profile_url"):
        p = case["profile_url"]
        groups.append({"title": "Profile", "links": [
            {"label": "Open profile", "url": p},
            {"label": "Wayback Machine", "url": "https://web.archive.org/web/*/" + p},
        ]})
    if n:
        first, last = (n.split() + [""])[0], (n.split() + [""])[-1] if len(n.split()) > 1 else ""
        slug = "-".join(n.lower().split())
        m = re.match(r"\s*([^,]+),\s*([A-Za-z]{2})\b", loc or "")
        city, st = (m.group(1).strip(), m.group(2).upper()) if m else ("", "")
        where = f"{city}, {st}" if m else ""
        groups.append({"title": "People search (free, US)", "advanced": True, "links": [
            {"label": "TruePeopleSearch", "url": "https://www.truepeoplesearch.com/results?name=" + quote_plus(n) + ("&citystatezip=" + quote_plus(where) if where else "")},
            {"label": "FastPeopleSearch", "url": f"https://www.fastpeoplesearch.com/name/{quote(slug)}" + (f"_{quote('-'.join(city.lower().split()))}-{st.lower()}" if where else "")},
            {"label": "That's Them", "url": "https://thatsthem.com/name/" + quote("-".join(n.split())) + ("/" + quote("-".join(city.split()) + "-" + st) if where else "")},
            {"label": "CyberBackgroundChecks", "url": f"https://www.cyberbackgroundchecks.com/people/{quote(slug)}" + (f"/{st.lower()}/{quote('-'.join(city.lower().split()))}" if where else "")},
            {"label": "VoterRecords", "url": "https://voterrecords.com/voters/" + quote(slug) + "/1"},
            {"label": "FamilyTreeNow", "url": "https://www.familytreenow.com/search/genealogy/results?first=" + quote_plus(first) + "&last=" + quote_plus(last)},
        ]})
        groups.append({"title": "Records & safety", "advanced": True, "links": [
            {"label": "Sex offender registry (NSOPW)", "url": "https://www.nsopw.gov/search-public-sex-offender-registries"},
            {"label": "Court cases (CourtListener)", "url": "https://www.courtlistener.com/?q=" + quote_plus(f'"{n}"')},
            {"label": "Court records (JudyRecords)", "url": "https://www.judyrecords.com/getSearchResults/?search=" + quote_plus(f'"{n}"')},
            {"label": "Federal inmate locator", "url": "https://www.bop.gov/inmateloc/"},
            {"label": "State court websites", "url": "https://www.ncsc.org/information-and-resources/state-court-websites"},
            {"label": "VINELink custody status", "url": "https://vinelink.vineapps.com/search/persons"},
            {"label": "Obituaries (claims of a late spouse)", "url": google(f'"{last}" obituary {loc}'.strip())},
            {"label": "Facebook people search", "url": "https://www.facebook.com/search/people/?q=" + quote_plus(n)},
        ]})
    if phone and phone.get("parsed") and phone.get("region") in ("US", "CA"):
        d = phone["e164"].lstrip("+")[-10:]
        dash = f"{d[0:3]}-{d[3:6]}-{d[6:]}"
        groups.append({"title": "Who owns the number", "advanced": True, "links": [
            {"label": "TruePeopleSearch phone", "url": "https://www.truepeoplesearch.com/resultphone?phoneno=" + quote_plus(f"({d[0:3]}){d[3:6]}-{d[6:]}")},
            {"label": "FastPeopleSearch phone", "url": "https://www.fastpeoplesearch.com/" + dash},
            {"label": "That's Them phone", "url": "https://thatsthem.com/phone/" + dash},
            {"label": "Truecaller (sign-in)", "url": "https://www.truecaller.com/search/us/" + d},
            {"label": "Sync.me", "url": "https://sync.me/search/?number=" + phone["e164"].lstrip("+")},
            {"label": "Tellows", "url": "https://www.tellows.com/num/" + d},
            {"label": "WhoCallsMe", "url": "https://whocallsme.com/Phone-Number.aspx/" + d},
        ]})
    elif phone and phone.get("parsed"):
        num = phone["e164"].lstrip("+")
        groups.append({"title": "Who owns the number", "advanced": True, "links": [
            {"label": "Truecaller (sign-in)", "url": "https://www.truecaller.com/search/" + phone.get("region", "").lower() + "/" + num},
            {"label": "Sync.me", "url": "https://sync.me/search/?number=" + num},
            {"label": "Tellows", "url": "https://www.tellows.com/num/%2B" + num},
        ]})
    if phone:
        groups.append({"title": "Phone: check by hand", "links": [
            {"label": "How: WhatsApp / Telegram photo check", "url": google("check whatsapp profile photo by saving number as contact")},
            {"label": "How: Zelle / Cash App name preview", "url": google("zelle shows recipient name before sending")},
        ]})
    if e:
        groups.append({"title": "Who owns the email", "advanced": True, "links": [
            {"label": "That's Them email", "url": "https://thatsthem.com/email/" + quote(e)},
            {"label": "Epieos (free preview)", "url": "https://epieos.com/?q=" + quote_plus(e)},
            {"label": "OSINT Industries (paid)", "url": "https://www.osint.industries/"},
        ]})
    groups.append({"title": "Reverse image search", "links": [
        {"label": "Google Lens", "url": "https://lens.google.com/"},
        {"label": "Bing Visual Search", "url": "https://www.bing.com/visualsearch"},
        {"label": "Yandex Images", "url": "https://yandex.com/images/"},
        {"label": "TinEye", "url": "https://tineye.com/"},
        {"label": "Lenso.ai", "url": "https://lenso.ai/"},
        {"label": "Copyseeker", "url": "https://copyseeker.net/"},
        {"label": "Baidu Images", "url": "https://image.baidu.com/"},
    ]})
    groups.append({"title": "Face search", "advanced": True, "links": [
        {"label": "PimEyes (free tier)", "url": "https://pimeyes.com/"},
        {"label": "FaceCheck.ID (free tier)", "url": "https://facecheck.id/"},
        {"label": "Search4faces (VK, TikTok)", "url": "https://search4faces.com/"},
    ]})
    groups.append({"title": "Stock & edited photo checks", "links": [
        {"label": "Shutterstock reverse search", "url": "https://www.shutterstock.com/search-by-image"},
        {"label": "Getty Images search by image", "url": "https://www.gettyimages.com/search-by-image"},
        {"label": "Adobe Stock visual search", "url": "https://stock.adobe.com/search/images"},
        {"label": "Pinterest visual search", "url": "https://www.pinterest.com/"},
        {"label": "FotoForensics (edit detection)", "url": "https://fotoforensics.com/"},
        {"label": "Forensically", "url": "https://29a.ch/photo-forensics/"},
        {"label": "GeoSpy (where was it taken)", "url": "https://geospy.ai/"},
        {"label": "SunCalc (check shadows)", "url": "https://www.suncalc.org/"},
    ]})
    groups.append({"title": "Video & voice", "links": [
        {"label": "Deepware deepfake scanner", "url": "https://scanner.deepware.ai/"},
        {"label": "Hive AI detector", "url": "https://hivemoderation.com/ai-generated-content-detection"},
        {"label": "ElevenLabs AI speech classifier", "url": "https://elevenlabs.io/ai-speech-classifier"},
        {"label": "InVID verification plugin", "url": "https://www.invid-project.eu/tools-and-services/invid-verification-plugin/"},
    ]})
    groups.append({"title": "Account age & authenticity", "links": [
        {"label": "How: Instagram \"About this account\"", "url": google("instagram about this account date joined former usernames")},
        {"label": "How: Facebook Page transparency", "url": google("facebook page transparency name changes creation date")},
        {"label": "Social Blade (follower history)", "url": "https://socialblade.com/"},
        {"label": "HypeAuditor fake-follower check", "url": "https://hypeauditor.com/free-tools/instagram-audit/"},
    ]})
    groups.append({"title": "AI image checks", "links": [
        {"label": "Content Credentials verify", "url": "https://contentcredentials.org/verify"},
        {"label": "Hive AI detector", "url": "https://hivemoderation.com/ai-generated-content-detection"},
        {"label": "Illuminarty", "url": "https://illuminarty.ai/"},
        {"label": "AI or Not", "url": "https://www.aiornot.com/"},
        {"label": "Sightengine", "url": "https://sightengine.com/detect-ai-generated-images"},
    ]})
    groups.append({"title": "Scam databases", "links": [
        {"label": "ScamDigger", "url": "https://www.scamdigger.com/"},
        {"label": "SCARS photo galleries", "url": "https://www.scammerphotos.com/"},
        {"label": "ScamWarners forum", "url": "https://www.scamwarners.com/forum/"},
        {"label": "RomanceScam.org", "url": "https://www.romancescam.org/"},
        {"label": "ScamSurvivors", "url": "https://www.scamsurvivors.com/"},
        {"label": "Stop-Scammers", "url": "https://www.stop-scammers.com/"},
        {"label": "Scamalytics", "url": "https://scamalytics.com/"},
        {"label": "BBB Scam Tracker", "url": "https://www.bbb.org/scamtracker"},
        {"label": "Reddit r/Scams", "url": "https://www.reddit.com/r/Scams/"},
    ]})
    groups.append({"title": "Investment & crypto warnings", "links": [
        {"label": "California DFPI scam tracker", "url": "https://dfpi.ca.gov/consumers/crypto/crypto-scam-tracker/"},
        {"label": "CFTC RED list", "url": "https://www.cftc.gov/LearnAndProtect/Resources/Check/redlist.htm"},
        {"label": "SEC PAUSE list", "url": "https://www.sec.gov/enforcement-litigation/public-alerts-unregistered-soliciting-entities"},
        {"label": "UK FCA warning list", "url": "https://www.fca.org.uk/scamsmart/warning-list"},
        {"label": "Australia investor alert list", "url": "https://moneysmart.gov.au/check-and-report-scams/investor-alert-list"},
        {"label": "IOSCO I-SCAN (all regulators)", "url": "https://www.iosco.org/i-scan/"},
        {"label": "Chainabuse", "url": "https://www.chainabuse.com/"},
    ]})
    groups.append({"title": "Report it", "links": [
        {"label": "FTC (US)", "url": "https://reportfraud.ftc.gov/"},
        {"label": "FBI IC3 (US)", "url": "https://www.ic3.gov/"},
        {"label": "AARP Fraud Watch helpline", "url": "https://www.aarp.org/money/scams-fraud/helpline/"},
        {"label": "Report Fraud (UK)", "url": "https://www.reportfraud.police.uk/"},
        {"label": "Scamwatch (Australia)", "url": "https://www.scamwatch.gov.au/report-a-scam"},
        {"label": "Canadian Anti-Fraud Centre", "url": "https://antifraudcentre-centreantifraude.ca/report-signalez-eng.htm"},
    ]})
    return groups


# ---------------------------------------------------------------- cross-case index


def collect_names(case, enrich, phone, chat=None):
    """Every personal name the checks turned up, with where it came from. Weak ones support others and prove nothing alone."""
    out = []
    e = enrich or {}
    out += [{"source": "What others call them, they say" if x.get("nick") else "What they called themselves in the chat", "name": x["name"], **({"weak": True} if x.get("nick") else {})} for x in (chat or {}).get("called") or [] if x.get("name") and not x.get("else")]
    shown = aliases.sender((e.get("headers") or {}).get("name"))
    if shown and not aliases.no_person(shown):   # not "Google Calendar"
        out.append({"source": "Email they sent (sender name)", "name": shown, **({"weak": True} if len(shown.split()) < 2 else {})})
    out += [{"source": f"WhatsApp account of {w['number']}", "name": w["name"], **({} if kind == "sure" else {"weak": True})} for w in e.get("whatsapp") or [] if (kind := aliases.person(w.get("name"))) and not w.get("official")]
    for address, what in ((case.get("email"), "The way their email address is written"), ((e.get("headers") or {}).get("reply_to"), "The way their reply address is written")):
        inside, _ = aliases.inside(address) if address else ("", False)
        if inside:
            out.append({"source": what, "name": inside, "handle": address.split("@")[0].split("+")[0], "site": "the email address itself", "weak": True})
    for u in case_usernames(case):
        inside, sure = aliases.inside(u)
        if sure:
            out.append({"source": f"The username @{u} itself", "name": inside, "handle": u, "site": "the username itself", "weak": True})
    out += (e.get("email") or {}).get("names", [])
    out += [{"source": f"{p['platform']} @{p['handle']}", "name": p["name"], "handle": p["handle"], "site": p["platform"]} for p in e.get("profiles", []) if p.get("name")]
    out += [{"source": "Document " + d["file"], "name": d["author"]} for d in e.get("documents", []) if d.get("author")]
    if (e.get("mrz") or {}).get("holder"):
        out.append({"source": "Passport / ID", "name": e["mrz"]["holder"]})
    caller = ((phone or {}).get("twilio") or {}).get("caller_name", "")
    last, comma, first = caller.partition(",")   # phone companies file names as LAST,FIRST
    caller = f"{first.strip()} {last.strip()}" if comma else caller
    if caller_kind(((phone or {}).get("twilio") or {}).get("caller_name", ""), ((phone or {}).get("twilio") or {}).get("caller_type", ""), (phone or {}).get("location", "")) == "person":
        out.append({"source": "Phone caller name", "name": caller.title()})
    return out


def collect_places(case, enrich, phone, chat=None, images=()):
    """Country evidence about where the person is, with its source."""
    e = enrich or {}
    out = [p for p in (e.get("email") or {}).get("places", []) if p.get("country")]
    out += [dict({"source": f"{p['platform']} @{p['handle']}", "text": p["place"], "country": p["country"], "handle": p["handle"], "site": p["platform"]}, **({"weak": True} if p["platform"] == "OpenStreetMap" else {}))
            for p in e.get("profiles", []) if p.get("country")]
    h = e.get("headers") or {}
    for address, what in ((case.get("email"), "Their email provider"), (h.get("reply_to"), "The provider of their reply address")):
        if address and (cc := mail_country(address)):
            out.append({"source": f"{what} ({address.rpartition('@')[2]})", "text": country_name(cc), "country": cc, "weak": True, "kind": "mail"})
    if h.get("ip_country"):
        out.append({"source": "Email they sent (IP address)", "text": country_name(h["ip_country"]), "country": h["ip_country"]})
    if phone and phone.get("parsed") and phone.get("valid") and phone.get("region"):
        out.append({"source": "Phone number", "text": country_name(phone["region"]), "country": phone["region"], "weak": True, "kind": "number"})
    for i in e.get("ibans", []):
        if i.get("valid"):
            out.append({"source": "Bank card" if i.get("what") == "Bank card" else "Bank account", "text": i["country"], "country": i["cc"], "weak": True, "kind": "account"})
    for s in (chat or {}).get("signals") or []:
        if s.get("land"):
            paying = s.get("tag") == "place"
            out.append({"source": f"Paying with {s.get('via')}" if paying else f"Amounts in {s.get('via')} in the chat", "text": country_name(s["land"]), "country": s["land"], "weak": True, "kind": "account" if paying else "money"})
    out += [{"source": f"The payment page {l['invite']}", "text": country_name(l["pays"]), "country": l["pays"], "weak": True, "kind": "account"} for l in e.get("links", []) if l.get("pays") and l.get("invite")]
    out += [{"source": f"A map link they sent ({l['pin']['place']})", "text": l["pin"]["place"], "country": l["pin"]["country"], "weak": True, "kind": "map"} for l in e.get("links", []) if isinstance(l.get("pin"), dict) and l["pin"].get("country")]
    lands = {im["land"] for im in images if im.get("origin") == "provided" and im.get("land")}
    days = {im.get("taken") for im in images if im.get("origin") == "provided" and im.get("land") and claims.recent(im, chat)}
    out += [{"source": "Photos they sent (place in the file)", "text": country_name(c), "country": c, "weak": len(lands) > 1 or len(days) < 2, "kind": "photo"} for c in sorted(lands)]   # one day, or several countries, is a holiday
    nation = claims.A3.get(str((e.get("mrz") or {}).get("nationality") or ""), "") if (e.get("mrz") or {}).get("valid") else ""
    if nation:
        out.append({"source": "Nationality in the passport or ID", "text": country_name(nation), "country": nation, "weak": True, "kind": "paper"})
    for d in e.get("documents", []):
        for number, region in chat_phones({"found": {"phones": [{"value": x} for x in d.get("phones") or []]}}):
            out.append({"source": f"Number in {d.get('file')} ({number})", "text": country_name(region), "country": region, "weak": True, "kind": "number"})
    main = re.sub(r"\D", "", (phone or {}).get("e164", ""))
    for number, region in chat_phones(chat):
        if re.sub(r"\D", "", number) != main:
            out.append({"source": f"Number in the chat ({number})", "text": country_name(region), "country": region, "weak": True, "kind": "number"})
    return out


def independent(members):
    """Sources that don't depend on each other, in words. One username on ten sites is one source: if it belongs to a stranger, all ten do."""
    out, sites = [], {}
    papers = sorted({m["source"] for m in members if str(m["source"]).startswith("Document ")})   # ten payslips saved by one clerk are one source
    if papers:
        out.append(papers[0] if len(papers) == 1 else f"Documents ({', '.join(p.partition(' ')[2] for p in papers[:3])})")
    for m in members:
        if m["source"] in papers:
            continue
        if m.get("handle"):   # mark_w99 and mark.w99 are one idea of one person
            plain = re.sub(r"[._-]", "", m["handle"].lower())
            bare = plain.rstrip("0123456789")
            sites.setdefault(bare if len(bare) >= 7 else plain, []).append((m["site"], m["handle"], m["source"]))   # peterlindqvist and peter.lindqvist88 are one idea too
        elif m["source"] not in out:
            out.append(m["source"])
    for named in sites.values():
        handle, where = named[0][1], sorted({w for w, *_ in named})
        out.append(named[0][2] if len(where) == 1 else f"accounts called @{handle} ({', '.join(where[:3])}{f' and {len(where) - 3} more' if len(where) > 3 else ''})")
    return sorted(out, key=str.lower)


def rare_handle(members):
    """A username that is unlikely to be shared by strangers, like markw_rig99. Plenty of people are called thibault."""
    return any(len(m["handle"]) >= 8 and re.search(r"[\d_.-]", m["handle"]) for m in members if m.get("handle"))


def chat_phones(chat):
    """(number, country) for numbers they wrote in the chat with a country code. Local ones could be from anywhere."""
    found = ((chat or {}).get("found") or {}).get("phones", [])
    try:
        import phonenumbers
    except ImportError:
        return []
    out = {}
    for x in found:
        if not x["value"].startswith("+"):
            continue
        try:
            n = phonenumbers.parse(x["value"], None)
        except phonenumbers.NumberParseException:
            continue
        region = phonenumbers.region_code_for_number(n)
        if region and region.isalpha() and phonenumbers.is_valid_number(n):
            out[phonenumbers.format_number(n, phonenumbers.PhoneNumberFormat.E164)] = region
    return list(out.items())


def every_name(case, enrich, chat, phone, tied_accounts=()):
    """The table of all names that came up, what accounts were called before, and what changed on them between checks."""
    profiles = (enrich or {}).get("profiles") or []
    names = collect_names(case, enrich, phone, chat)
    names += [{"source": "The account they want money on", "name": x["value"]} for x in ((chat or {}).get("found") or {}).get("payees", [])]
    names += [{"source": f"{x['site']} @{x['now']}" + (f", until {x['until']}" if x["until"] else ", earlier"), "name": x["was"], "handle": x["now"], "site": x["site"], "weak": True} for x in aliases.earlier_names(profiles) if not x["user"] and aliases.person(x["was"]) and " " in x["was"]]
    trusted = lambda m: not m.get("handle") or f"{m['site']} @{m['handle']}" in (tied_accounts or ()) or rare_handle([m])   # noqa: E731
    return {"claimed": case.get("name") or "", "rows": aliases.table(case.get("name") or "", names, trusted, independent), "earlier": aliases.earlier_names(profiles), "changes": list(reversed((enrich or {}).get("history") or []))}


def scam_posts(enrich, chat, images):
    """[(what, address, kind)] for everything of theirs that is in a post about scammers: photos, contacts, accounts and letters."""
    kind = lambda text: "contact" if re.search(r"email address|number|@.+\.|^\+?[\d ().-]{7,}$", text) else "account"   # noqa: E731
    out = [(f"the photo {im['file']}", im["listed"], "photo") for im in images if im.get("listed")]
    out += [(str(x.get("value")), x.get("url"), x.get("kind") or kind(str(x.get("value")))) for x in (enrich or {}).get("known") or []]
    for i in ((enrich or {}).get("story") or {}).get("items") or []:
        if str(i.get("title")).startswith("Scamhaters United: ") and i.get("status") == "found" and not str(i["title"]).endswith("their name"):
            what = i["title"].partition(": ")[2]
            out += [(what, r.get("url"), kind(what)) for r in (i.get("results") or [])[:5]]
    out += [("a letter they sent you", s["url"], "letter") for s in (chat or {}).get("signals") or [] if s.get("tag") == "script" and s.get("url") and s["url"] != scamlist.CLAIR]
    return [x for x in dict.fromkeys(out) if isinstance(x[1], str) and x[1]]


def cross_checks(case, enrich, chat, phone, images, tied_accounts=()):
    """Comparisons between findings from different sources. Each returns {level, text, tag, cards}."""
    out = []
    ours = lambda m: not m.get("handle") or f"{m['site']} @{m['handle']}" in (tied_accounts or ()) or rare_handle([m])   # noqa: E731  anyone can be thibault
    claimed_name = case.get("name", "")

    # 1. Names from independent sources that agree with each other but not with the name given.
    names = collect_names(case, enrich, phone, chat)
    groups = {}
    for n in names:
        if claimed_name and names_match(n["name"], claimed_name) is not False:
            continue
        key = next((k for k in groups if names_match(n["name"], k) is True or names_match(k, n["name"]) is True), n["name"])
        groups.setdefault(key, []).append(n)
    for key, members in groups.items():
        sources, strong = independent(members), independent([m for m in members if not m.get("weak")])
        key = max((m["name"] for m in members), key=len)
        shown = [m for m in members if not m.get("weak")]
        if len(sources) == 1 and len({m["source"] for m in shown}) >= 2 and len(key.split()) >= 2:
            rare, sources = rare_handle(shown), independent(shown)
            out.append({"level": "warn" if rare else "info", "tag": "name" if rare else "shared-name", "cards": ["accounts-card"], "text":
                        f"{sources[0][0].upper() + sources[0][1:]} go by \"{key}\"" + (f", not {claimed_name}" if claimed_name else "") + ". " +
                        ("The username is unusual, so they probably belong to one person. " + THIRD_PARTY if rare else "Many people share a username like this one, so it matters only if one of the accounts is really theirs")})
        if not any(ours(m) and not m.get("weak") for m in members):   # only strangers so far. One solid source with the same name makes them count
            continue
        if len(sources) >= 2:
            married = claimed_name and only_surname_differs(key, claimed_name)
            lone = len(key.split()) < 2   # only a first name: plenty of people go by another one
            out.append({"level": "info" if not claimed_name else "warn" if married or lone or len(strong) < 2 else "bad", "tag": "name", **({"mild": True} if married or lone else {}), "cards": ["contact-card", "accounts-card", "sent-card"], "text":
                        f"{plural(len(sources), 'separate source')} give the name \"{key}\"" +
                        (f", not {claimed_name}" if claimed_name else "") + f": {', '.join(sources)}. " + ("The first name is the same, so a marriage or a surname they kept to themselves explains it. Ask them" if married else "That is only a first name, and plenty of people go by a second one, a nickname or an English name. Ask them" if lone else THIRD_PARTY if claimed_name else "Add the name they gave you to compare it with")})

    # 2. Places.
    claimed_country = country_of(case.get("location", ""))
    places = collect_places(case, enrich, phone, chat, images)
    by_country = {}
    for p in places:
        by_country.setdefault(p["country"], []).append(p)
    for country, members in by_country.items():
        if not any(ours(m) and not m.get("weak") for m in members):   # a bank account or a number in the chat is too weak to vouch for a stranger's page
            continue
        strong, sources = independent([m for m in members if not m.get("weak")]), independent(members)
        if claimed_country and country != claimed_country and len(sources) >= 2 and strong:
            told = country in ((chat or {}).get("lands") or ())   # they wrote about it, so it is no secret
            out.append({"level": "warn" if told or len(strong) < 2 else "bad", **({"mild": True} if told else {}), "tag": "place", "cards": ["contact-card", "accounts-card"], "text":
                        f"{plural(len(sources), 'source')} point to {the_country(country)}, not {the_country(claimed_country)} "
                        f"where they say they live: {', '.join(sources)}. " + ("They wrote about that country themselves, so it can be a trip, a job or where they come from. Ask how it fits together" if told else "VPNs, travel and old profiles can explain one of these; several together are harder to explain")})
    for country, members in claims.small_clues(places, claimed_country, (chat or {}).get("lands") or ()).items():
        sources = independent(members)
        out.append({"level": "warn", "tag": "place", "mild": True, "cards": ["chat-card", "contact-card"], "text": f"{plural(len(sources), 'small clue')} point to {the_country(country)}, not {the_country(claimed_country)}: {', '.join(sources)}. "
                    "Each means little, and family or a past there explains them all" + (", but nothing in the chat mentions that country. Ask them" if (chat or {}).get("count") else ". If they never mentioned any, ask")})
    state = us_state(case.get("location", ""))
    if phone and phone.get("parsed") and phone.get("region") == "US" and state not in ("", "US") and phone.get("location"):
        loc = phone["location"]   # "San Francisco, CA" or just "Texas"
        if us_state(loc) not in ("", "US", state):
            out.append({"level": "info", "tag": "place", "cards": ["contact-card"], "text":
                        f"The phone number's area code is from {loc}; they say they live in {case.get('location')}. People keep numbers when they move"})

    # Where their own photos were taken. One is a holiday; several with none at home is worth a question.
    tagged = [im for im in images if im.get("origin") == "provided" and im.get("gps")]
    away = [im for im in tagged if (km_outside(im["gps"], claimed_country) or 0) > GPS_MARGIN_KM]
    if away:
        late = [im for im in tagged if claims.recent(im, chat)]   # where they were years ago is no contradiction
        nowhere_near = len(late) >= 2 and all(im in away for im in late) and not all(im.get("land") in ((chat or {}).get("lands") or ()) for im in late)
        out.append({"level": "warn" if nowhere_near else "info", "tag": "place", "cards": ["photos-card"], "text":
                    f"{len(away)} of {plural(len(tagged), 'photo')} with a location {'was' if len(away) == 1 else 'were'} taken outside "
                    f"{the_country(claimed_country)}, where they say they live. " + ("Trips explain this, so ask about the places" if late else "They are old or undated, and people move, so this alone says little")})

    # The clocks and cameras in their photos. A phone sets its own clock to where it is.
    sent = [im for im in images if im.get("origin") == "provided"]
    home = case.get("their_timezone") or home_zone(case.get("location", ""))
    clocks = [im for im in sent if im.get("clock") is not None and claims.recent(im, chat)]
    try:
        off = [im for im in clocks if abs((im["clock"] - datetime.fromisoformat(im["taken"]).replace(hour=12, tzinfo=ZoneInfo(home)).utcoffset().total_seconds() / 3600 + 12) % 24 - 12) >= 3] if home else []
    except (ValueError, KeyError, OSError):
        off = []
    if off:
        out.append({"level": "warn" if len(off) >= 2 and len(off) == len(clocks) and not land_with_clock(off[0]["clock"], [c for c in (chat or {}).get("lands") or [] if c != claimed_country], claims.day_of(off[0]["taken"])) else "info", "tag": "hours", "cards": ["photos-card"], "text":
                    f"{len(off)} of {plural(len(clocks), 'photo')} that hold a clock setting {'was' if len(off) == 1 else 'were'} taken with a phone set to UTC{off[0]['clock']:+g}, not to the time where they say they live. Trips explain this"})
    cameras = sorted({im["camera"] for im in sent if im.get("camera")})
    if len(cameras) >= 4:
        out.append({"level": "warn", "tag": "cameras", "cards": ["photos-card"], "text": f"Their photos were taken with {len(cameras)} different cameras ({', '.join(cameras[:5])}). Friends' pictures and new phones explain some of that. People who collect other people's photos end up with many"})

    # 3. Clocks: the email they sent, the chat pattern and the zone they claim.
    h = (enrich or {}).get("headers") or {}
    hours = (chat or {}).get("hours") or {}
    hdr, claimed_off = h.get("utc_offset"), hours.get("claimed_offset")

    if claimed_off is None and h.get("date"):   # no chat to take it from, but the place they gave has a clock too
        try:
            claimed_off = datetime.fromisoformat(h["date"]).replace(hour=12, tzinfo=ZoneInfo(case.get("their_timezone") or home_zone(case.get("location", "")))).utcoffset().total_seconds() / 3600
        except (ValueError, KeyError, OSError, AttributeError):
            pass

    def gap(a, b):
        return abs(((a - b) + 12) % 24 - 12)
    together = claims.agreeing(claims.clocks(case, enrich, chat, images, set(tied_accounts or ()), rare_handle))
    lands_told = [c for c in (chat or {}).get("lands") or [] if c != claimed_country]
    said_so = lambda offset: land_with_clock(offset, lands_told, claims.day_of((chat or {}).get("last")))   # noqa: E731
    if together and all(c.get("told") for c in together):
        out.append({"level": "warn", "mild": True, "tag": "hours", "cards": ["chat-card", "contact-card"], "text": f"{plural(len(together), 'clock')} of theirs show the time of {the_country(together[0]['told'])}, not of the place they gave ({', '.join(c['what'] + format(c['offset'], '+g').join((' UTC', '')) for c in together)}). They wrote about {the_country(together[0]['told'])} themselves, so if they told you they are there, it fits"})
    elif together:
        count = {2: "Two", 3: "Three", 4: "Four", 5: "Five"}.get(len(together), str(len(together)))
        told = [f"{c['what']} UTC{c['offset']:+g}" for c in together]
        out.append({"level": "bad", "tag": "hours", "cards": ["chat-card", "contact-card"], "text":
                    f"{count} separate clocks agree with each other and not with the place they gave: {', '.join(told[:-1])}, and {told[-1]}. Where they say they live is UTC{together[0]['home']:+g}"})
    if any(c["source"] == "email" for c in together):
        pass
    elif hdr is not None and claimed_off is not None and gap(hdr, claimed_off) >= 3:
        there = said_so(hdr)
        out.append({"level": "info" if there else "warn", "tag": "hours", "cards": ["contact-card"], "text":
                    f"The email they sent was written on a device set to UTC{hdr:+g}; where they say they live is UTC{claimed_off:+g}. " + (f"It fits {the_country(there)}, which they wrote about" if there else "Travel explains this too")})

    # Pages that keep the time zone they were set up in.
    for p in (enrich or {}).get("profiles") or []:
        try:
            there, here = (datetime.now(ZoneInfo(z)).utcoffset().total_seconds() / 3600 for z in (p.get("zone") or "", home))
        except (ValueError, KeyError, OSError, AttributeError):
            continue
        if gap(there, here) >= 3:
            sure = f"{p['platform']} @{p['handle']}" in (tied_accounts or ()) or rare_handle([p])
            out.append({"level": "warn" if sure else "info", "tag": "hours" if sure else "shared-hours", "cards": ["accounts-card"], "text": f"{'Their' if sure else 'The'} {p['platform']} page @{p['handle']} was set up in the time zone {p['zone']}, {gap(there, here):g} hours away from where they say they live. Check that the page is theirs"})

    # The hours at which their accounts post. Only an account that is tied to their photos can count against them.
    for p in (enrich or {}).get("profiles") or []:
        try:
            there = datetime.now(ZoneInfo(home)).utcoffset().total_seconds() / 3600 if home else None
        except (ValueError, KeyError, OSError):
            there = None
        if isinstance(p.get("clock"), (int, float)) and there is not None and gap(p["clock"], there) >= 5:
            tied = f"{p['platform']} @{p['handle']}" in (tied_accounts or ())
            out.append({"level": "warn" if tied else "info", "tag": "hours", "cards": ["accounts-card"], "text": f"{p['platform']} @{p['handle']} posts at hours that fit a clock around UTC{p['clock']:+g}, {gap(p['clock'], there):g} hours from where they say they live. "
                        + ("It uses the photos they sent you" if tied else "This matters only if the account is really theirs")})

    # The age on a dating profile against what they said in the chat.
    said = [a for t in (chat or {}).get("told") or [] if t.get("label") == "Age" for q in t.get("quotes") or [] for a in clues.ages(str(q.get("text")))]
    for p in (enrich or {}).get("profiles") or []:
        later = max(0, datetime.now().year - (claims.day_of((chat or {}).get("last")) or datetime.now()).year)   # the page shows their age today
        if isinstance(p.get("age"), int) and said and min(min(abs(p["age"] - a), abs(p["age"] - later - a)) for a in said) >= 3:
            if f"{p['platform']} @{p['handle']}" in (tied_accounts or ()) or rare_handle([p]):   # anyone can be called john there
                out.append({"level": "warn", "tag": "story", "cards": ["accounts-card", "chat-card"], "text": f"The {p['platform']} profile @{p['handle']} says {p['age']}, but in the chat they said they are {said[0]}. Ask about it"})

    # The birth date in a passport against the age they gave.
    by_passport = claims.passport_age((enrich or {}).get("mrz"), chat)
    if by_passport is not None and said and min(abs(by_passport - a) for a in said) >= 2:
        out.append({"level": "warn", "tag": "story", "cards": ["sent-card", "chat-card"], "text": f"The birth date in the passport or ID they sent makes them {by_passport}, but in the chat they said they are {said[0]}. Either the document isn't theirs, or the age isn't true"})

    # Somebody else's name on the account they want the money on.
    payees = [x["value"] for x in ((chat or {}).get("found") or {}).get("payees", [])]
    other = next((p for p in payees if claimed_name and names_match(p, claimed_name) is False), "")
    if other:
        asked = any(p.get("key") == "money" and p.get("level") != "info" for p in (chat or {}).get("patterns") or [])
        out.append({"level": "bad" if asked else "warn", "tag": "payee", "cards": ["chat-card"], "text": f"They {'want money on' if asked else 'wrote about'} an account in the name of {other}, not {claimed_name}. Scammers have victims' money sent through other people's accounts, so it can't be followed back to them"})

    # Numbers and addresses that a fake firm on the SEC's list used.
    for x in (enrich or {}).get("listed") or []:
        out.append({"level": "bad", "tag": "reports", "cards": ["contact-card" if "chat" not in x["where"] else "chat-card"], "text": x.get("text") or f"{x['value']} ({x['where']}) is on the warning list of {x['list']}, with addresses of people who sold loans and investments under false names" if x.get("list") else f"{x['value']} ({x['where']}) is on the US warning list of fake firms" + (f". Somebody used it while posing as the real firm \"{x['firm']}\"" if x.get("posing") else f", where it belongs to \"{x['firm']}\"")})

    for x in (enrich or {}).get("known") or []:
        out.append({"level": x["level"], "tag": "reports", "cards": ["chat-card" if "chat" in x["where"] or "sent" in x["where"] else "sent-card" if "document" in x["where"] else "accounts-card"], "text": x["text"], "url": x["url"], "label": "Read the post"})

    # Different things of theirs in one and the same post about a scammer, and a post about the very name they gave.
    same = {}
    for what, url, kind in scam_posts(enrich, chat, images):
        same.setdefault(url, {}).setdefault(kind, []).append(what)
    for url, found in same.items():
        # A photo and a page can both be those of the person whose pictures were stolen. An address, a number and a letter are the scammer's own.
        level, whats = "bad" if {"contact", "letter"} & set(found) else "warn", [w for kind in ("photo", "account", "contact", "letter") for w in found.get(kind, [])[:3]]
        if len(found) >= 2 or len(set(found.get("contact", []))) >= 2:
            out.append({"level": level, "tag": "reports", "cards": ["photos-card", "contact-card", "chat-card"], "url": url, "label": "Read the post", "text": f"One and the same post about a scammer has {', '.join(whats[:-1])} and {whats[-1]} in it" + (". It can also be the post of somebody whose photos were stolen, with a link to their real page, so read it" if level == "warn" else "")})
        if claimed_name and scamlist.about_the_name(url, claimed_name):
            out.append({"level": level, "tag": "reports", "cards": ["photos-card", "contact-card"], "url": url, "label": "Read the post", "text": f"The post about scammers that has {whats[0]} in it is about the name they gave you, {claimed_name}"})

    # Accounts that changed since the last check, and WhatsApp accounts behind other numbers.
    for x in ((enrich or {}).get("history") or [])[-12:]:
        if x.get("level") != "info" and ours({"handle": x.get("handle") or "", "site": x.get("platform")}):
            out.append({"level": "warn", "tag": "changed", "cards": ["accounts-card"], "text": x["text"]})
    for w in (enrich or {}).get("whatsapp") or []:
        if not w.get("main"):
            out.append({"level": "info", "tag": "whatsapp", "cards": ["chat-card"], "text": f"{w['number']} ({w['where']}) is the {'official account' if w.get('official') else 'WhatsApp Business account'} of \"{w['name']}\""})

    # 4. Their Reply-To address is a second email worth checking.
    if h.get("reply_to") and h["reply_to"] != (case.get("email") or "").lower():
        out.append({"level": "info", "cards": ["contact-card"], "text":
                    f"Their email asks for replies at a second address, {h['reply_to']}. Start a separate check with that address to look it up"})

    # 5. A photo's own date against the chat.
    first = ((chat or {}).get("first") or "")[:10]
    old = [im for im in images if im.get("origin") == "provided" and im.get("taken") and first and im["taken"][:4].isdigit()
           and int(first[:4]) - int(im["taken"][:4]) >= 4]
    if old:
        out.append({"level": "info", "cards": ["photos-card"], "text":
                    f"{plural(len(old), 'photo')} they sent {'was' if len(old) == 1 else 'were'} taken years before you met "
                    f"({', '.join(sorted({im['taken'][:4] for im in old}))}). Fine for old favourites; worth noticing if every photo is old"})
    return out


def whatsapp_flag(enrich, name):
    """What WhatsApp shows for their number, as a note on it."""
    w = next((w for w in (enrich or {}).get("whatsapp") or [] if w.get("main")), None)
    if not w:
        return []
    if w.get("official"):
        return [{"level": "warn", "text": f"WhatsApp says this number is the official account of \"{w['name']}\". If that isn't who they say they are, they gave you somebody else's number"}]
    kind = aliases.person(w["name"])
    other = kind and name and names_match(w["name"], name) is False
    return [{"level": "warn" if other and kind == "sure" else "info", **({"tag": "name"} if other else {}), "text": f"The number has a WhatsApp Business account called \"{w['name']}\"" + (f", not {name}" if other else "") + ". Anyone can start one for free, but few people do that for private chats"}]


def build_timeline(case, enrich, chat, images):
    """Dated events in one list, flagged when something was created just before first contact or used before it existed."""
    e = enrich or {}
    ev = [dict({"kind": "created"}, **x) for x in (e.get("email") or {}).get("events", [])]
    common = [p for p in e.get("profiles", []) if not rare_handle([p])]
    for p in e.get("profiles", []):
        if p.get("created") and not (len(common) > 4 and p in common):   # a popular username brings the lives of a dozen strangers
            ev.append({"date": p["created"], "what": f"{p['platform']} account @{p['handle']} created", "kind": "created"})
    for l in e.get("links", []):
        if l.get("registered") and l.get("source") != "email":   # the email check already has that one
            ev.append({"date": l["registered"], "what": f"Site {l['domain']} registered", "kind": "created", "domain": l["domain"]})
    for w in e.get("wallets", []):
        if w.get("first_used"):
            ev.append({"date": w["first_used"], "what": f"Wallet {w['address'][:8]}… first used", "kind": "created"})
    for d in e.get("documents", []):
        if d.get("created"):
            ev.append({"date": d["created"], "what": f"Document {d['file']} created", "kind": "doc"})
    if (e.get("headers") or {}).get("date"):
        ev.append({"date": e["headers"]["date"], "what": "Email they sent you", "kind": "contact"})
    for im in images:
        if im.get("origin") == "provided" and im.get("taken"):
            ev.append({"date": im["taken"], "what": f"Photo {im['file']} taken (per the file)", "kind": "photo"})
    ev += [{"date": x["on"], "what": x["text"].split(" since your check")[0], "kind": "changed"} for x in e.get("history") or [] if x.get("text")]
    first = ((chat or {}).get("first") or "")[:10]
    if first:
        ev.append({"date": first, "what": "First message in the chat", "kind": "contact", "anchor": True})
        ev.append({"date": chat["last"][:10], "what": "Last message in the chat", "kind": "contact"})
    sent = {}
    for x in ((chat or {}).get("found") or {}).get("links", []):
        sent[x["value"]] = x["at"][:10]
    signals = []
    valid = [x for x in ev if re.fullmatch(r"\d{4}-\d{2}-\d{2}", x.get("date", ""))]
    if first:
        f = datetime.fromisoformat(first)
        fresh = []
        for x in valid:
            if x["kind"] != "created":
                continue
            days = (f - datetime.fromisoformat(x["date"])).days
            if 0 <= days <= 30:
                x["flag"] = "new"
                fresh.append(x["what"])
        if len(fresh) >= 2:
            signals.append({"level": "warn", "tag": "young", "cards": ["timeline-card"], "text":
                            f"{plural(len(fresh), 'thing')} they use were created in the 30 days before your first message: {'; '.join(fresh)}"})
    for l in e.get("links", []):
        when = next((d for v, d in sent.items() if l.get("input") and l["input"] in v or v in (l.get("input") or "")), "")
        if when and l.get("registered") and l["registered"] > when:
            signals.append({"level": "info", "cards": ["timeline-card"], "text":
                            f"The link to {l['domain']} was sent on {when}, before the site's current registration date ({l['registered']}). "
                            "The domain may have been re-registered since"})
    return sorted(valid, key=lambda x: x["date"]), signals


NOT_A_FIRM = re.compile(r"(?:self[- ]?employ\w*|free ?lanc\w*|retired|unemployed|none|n/?a|private|business|my own \w+|own (?:business|company)|student|government|(?:the )?(?:us|u\.s\.|united states|british|uk|un|united nations|nato)?[ -]*"
                        r"(?:army|navy|marines?|marine corps|air ?force|military|special forces|peacekeep\w*|un|united nations|nato|unicef|red cross|doctors without borders)|"
                        r"shell|exxon\w*(?: mobil)?|chevron|bp|total(?:energies)?|equinor|aramco|saudi aramco|halliburton|schlumberger|transocean|maersk|msc|walmart|amazon|google|microsoft|apple|meta|facebook|tesla|uber|mcdonald'?s|starbucks|target|costco|ups|fedex|dhl|usps|nhs|boeing|ibm)\W*")
EVERYBODYS = {"0x" + "0" * 40, "0x000000000000000000000000000000000000dead", "0x" + "e" * 40} | {a for group in money.REAL.values() for a in group}   # nobody's wallet, and the coins themselves


TOLL_FREE = r"\+1(?:8(?:00|33|44|55|66|77|88))"


def plain_number(x):
    """Whether an account number is so short or simple that two people can come up with it: 123456, 20240101, 00000000."""
    return len(x) < 8 or len(set(x)) <= 2 or x in "01234567890123456789" or x in "98765432109876543210" or bool(re.fullmatch(r"(?:19|20)\d\d(?:0\d|1[0-2])[0-3]\d", x))


def build_index(case, images, phone, accounts, enrich=None, chat=None, identity=None):
    e = enrich or {}
    h = e.get("headers") or {}
    domains = {l.get("domain") for l in e.get("links", [])
               if l.get("domain") and l.get("expanded", True) and not l.get("invite") and l.get("source") != "email" and l["domain"] not in MAJOR_SITES | SHARED_SITES and l["domain"] not in SHORTENERS}
    short = {l["input"].lower().split("://")[-1].rstrip("/") for l in e.get("links", []) if not l.get("expanded", True)} | {l["invite"].lower() for l in e.get("links", []) if l.get("invite")}
    said = lambda kind: [str(x.get("value") or "") for x in ((chat or {}).get("found") or {}).get(kind) or []]   # noqa: E731
    said_words = [s["text"] for s in (chat or {}).get("signals") or [] if "parcel number" in str(s.get("text"))]
    busy = {l["domain"] for l in e.get("links", []) if l.get("domain") and (l.get("rank") or 10**9) <= 100_000}   # a newspaper, a shop: anybody links to those
    scripts = {re.sub(r"\W+", " ", s["text"].lower()).strip() for s in (chat or {}).get("scripts", [])}
    return {
        "id": case.get("id"),
        "title": case.get("title") or case.get("id"),
        "platform": case.get("platform", ""),
        "name": case.get("name", ""),
        "updated": case.get("updated") or case.get("created", ""),
        "created": case.get("created", ""),
        "usernames": [u.lower() for u in case_usernames(case)],
        "alt_handles": sorted(set((e.get("email") or {}).get("alt_handles", [])) | {v.lower() for v in case.get("variants", [])}),
        "email": (case.get("email") or "").lower(),
        "reply_to": h.get("reply_to", ""),
        "origin_ip": h.get("origin_ip", ""),
        "phone": (phone or {}).get("e164") or "".join(ch for ch in (case.get("phone") or "") if ch.isdigit() or ch == "+"),
        "profile_url": (case.get("profile_url") or "").rstrip("/").lower(),
        "images": [{k: im.get(k) for k in ("file", "src", "thumb", "sha256", "dhash", "dhash_mirror", "origin")}
                   for im in images if im.get("sha256")],
        "account_urls": [r["url"].rstrip("/").lower() for r in accounts["rows"]],
        "wallets": [a for a in [w["address"] for w in e.get("wallets", [])] or [w.strip() for w in case.get("wallets", [])] if a.lower() not in EVERYBODYS],
        "shared_wallets": sorted(w["address"].lower() for w in e.get("wallets", []) if re.match(r"0x|T", w["address"]) and any("This address belongs to" in str(s.get("text")) for s in w.get("signals") or [])),   # a Bitcoin address at an exchange is one customer's own
        "next": sorted({a for w in e.get("wallets", []) for a in w.get("next") or []}),
        "twins": sorted({t for l in e.get("links", []) for t in l.get("twins") or []}),
        "sources": sorted({i for im in images for i in im.get("ids") or []} | {i for d in e.get("documents", []) for i in d.get("ids") or []}),
        "ibans": sorted({v for kind, v in money.all_typed({"ibans": case.get("ibans", []) + said("ibans")}) if kind == "ibans" and v}),
        "accounts": sorted(set(said("accounts")) | {v for kind, v in money.all_typed(case) if kind == "accounts" and len(v) >= 6}),
        "mail_sites": sorted({l["domain"] for l in e.get("links", []) if l.get("source") == "email" and l.get("domain") and "rank" in l and not l["rank"]}),   # only when it is known to be small
        "payees": sorted({p.lower() for p in said("payees")}),
        "tags": sorted({t.lower() for t in said("cashtags") + said("payments")}),
        "cards": sorted({str(c.get("value")) for c in (chat or {}).get("cards") or [] if c.get("value")}),
        "parcels": sorted({n for m in said_words for n, *_ in clues.tracking(m)}),
        "ships": sorted({str(s.get("value")).upper() for s in (chat or {}).get("ships") or []}),
        "posts": sorted({url for _, url, _ in scam_posts(e, chat, images) if scamlist.crowds().get(url, 0) <= 25}),   # not the long lists of addresses
        "domains": sorted(domains - busy),
        "small": sorted({l["domain"] for l in e.get("links", []) if l.get("domain") in domains and "rank" in l and not l["rank"]}),
        "full_links": sorted({tidy_link(l["input"]).lower().split("://")[-1].removeprefix("www.").rstrip("/") for l in e.get("links", []) if l.get("domain") in domains and l.get("input")}),
        "said": sorted({x["value"].lower() for x in ((chat or {}).get("found") or {}).get("emails", [])} | {n for n, _ in chat_phones(chat)}),
        "profile_names": sorted({str(p.get("name")) for p in e.get("profiles") or [] if isinstance(p, dict) and p.get("name")}),
        "short_links": sorted(short),
        "voices": sorted({v["sha256"] for v in ((chat or {}).get("voices") or {}).get("sums") or [] if v.get("sha256")}),
        "doc_hashes": [d["sha256"] for d in e.get("documents", []) if d.get("sha256")],
        "mrz_number": (e.get("mrz") or {}).get("number", "") if (e.get("mrz") or {}).get("valid") else "",
        "found_names": sorted({n["name"] for n in collect_names(case, e, phone, chat) if not n.get("weak")}),
        "employer": (case.get("employer") or "").strip().lower(),
        "scripts": sorted(s for s in scripts if len(s.split()) >= 9),
        "linked": (identity or {}).get("mentions", []),
        "seen": sorted({x["value"].lower() for x in ((chat or {}).get("found") or {}).get("emails", [])} | {n for n, _ in chat_phones(chat)}
                       | {x["value"] for x in (identity or {}).get("leads", []) if x["kind"] in ("email", "phone") and not all(str(f).startswith("in the document") for f in x.get("from") or [""])}),
        "papers": sorted({v for d in e.get("documents", []) for k in ("emails", "phones") for v in d.get(k) or [] if not re.match(TOLL_FREE + r"|no-?reply@|donotreply@", v)}),
        "registered": sorted({f"{l['registered']} {f['value']}|{l['domain']}" for l in e.get("links", []) if l.get("registered") for f in l.get("facts", []) if f["label"] == "Registrar"}),
        "hits": len(accounts["rows"]),
        "voip": bool(phone and phone.get("voip")),
        "ai_flag": any(im.get("ai_level") == "bad" for im in images),
        "red": 0,
    }


OFFICE_MAIL = re.compile(r"@(?:[\w-]+\.)*(?:" + "|".join(re.escape(s) for s in sorted(MAJOR_SITES - {"gmail.com", "outlook.com", "live.com", "yahoo.com", "icloud.com"})) + r")$|^(?:no-?reply|do-?not-?reply|support|info|help|service|customer\w*|contact|billing|security|notifications?)@", re.I)


def mail_key(address):
    """What an address comes down to: Gmail takes no notice of dots, and what stands behind a + is the owner's own note."""
    name, _, site = str(address or "").lower().strip().partition("@")
    site = {"googlemail.com": "gmail.com"}.get(site, site)
    name = name.split("+")[0]
    return f"{name.replace('.', '') if site == 'gmail.com' else name}@{site}" if name and site else ""


def profile_key(url):
    """One form for every way to write the address of a profile, or '' when it isn't somebody's own page, like tinder.com/app/matches."""
    who = correlate.account(url) if url else None
    if who and who[0] != "web":
        return f"{who[0]}:{who[1]}"
    host = host_of(url if "://" in str(url) else f"https://{url}") if url else ""
    if not host or not who:
        return ""
    page = tidy_link(url).lower().split("://")[-1].removeprefix("www.").split("?")[0].split("#")[0].rstrip("/")
    return page if "/" in page else ""


COMPARED = "27"   # goes up when compare_index() changes
KEYS = ("title", "usernames", "email", "phone", "profile_url", "images", "account_urls")


def usable(index):
    """Whether a case's summary has what a comparison needs. One that was damaged is left out instead of stopping the others."""
    return isinstance(index, dict) and all(k in index for k in KEYS) and isinstance(index["images"], list) and all(isinstance(im, dict) and im.get("file") and im.get("sha256") for im in index["images"])


def compare_index(a, b):
    """Everything two cases have in common, strongest evidence first."""
    m = []

    def add(kind, strength, text, **extra):
        m.append(dict(kind=kind, strength=strength, text=text, **extra))
    both_users = set(a["usernames"]) & set(b["usernames"])   # then the lookups found the same pages for both, and those count once, as the username
    seen_a, seen_b = set(), set()   # the same picture saved twice in one case is one match, not two
    sent_first = lambda im: im.get("origin", "provided") != "provided"   # noqa: E731
    same_page = lambda x, y: bool(both_users) and x.get("origin") == y.get("origin") == "found"   # noqa: E731
    for ia in a["images"]:   # identical files first, or a near copy takes the place of one
        for ib in b["images"]:
            if ia["file"] not in seen_a and ib["file"] not in seen_b and ia["sha256"] == ib["sha256"] and not same_page(ia, ib) and (usable_hash(ia.get("dhash")) or not ia.get("dhash") or "found" not in (ia.get("origin"), ib.get("origin"))):   # not a picture a site gives to everyone
                add("photo", "strong", f"Identical photo file ({ia['file']} and {ib['file']})", a=ia["file"], b=ib["file"])
                seen_a.add(ia["file"])
                seen_b.add(ib["file"])
    for ia in sorted(a["images"], key=sent_first):
        for ib in sorted(b["images"], key=sent_first):
            if ia["file"] in seen_a or ib["file"] in seen_b:
                continue
            if same_page(ia, ib) or ia["sha256"] == ib["sha256"]:
                continue
            if usable_hash(ia.get("dhash")) and usable_hash(ib.get("dhash")):
                d = hamming(ia["dhash"], ib["dhash"])
                dm = hamming(ia["dhash"], ib["dhash_mirror"]) if ib.get("dhash_mirror") else 999
                if min(d, dm) <= DHASH_MATCH:
                    how = "mirrored" if dm < d else "resized or re-saved"
                    add("photo", "strong" if min(d, dm) <= 4 else "medium",
                        f"Looks like the same photo, {how} ({ia['file']} and {ib['file']}). Compare them by eye", a=ia["file"], b=ib["file"])
                    seen_a.add(ia["file"])
                    seen_b.add(ib["file"])
    seen_a, seen_b = (set(x.get("said" if both_users else "seen", [])) for x in (a, b))
    for x in sorted((seen_a & (seen_b | {b["phone"], b["email"]})) | (seen_b & {a["phone"], a["email"]})):
        if x and re.match(TOLL_FREE, x) and x not in (a["phone"], b["phone"]):
            add("phone", "medium", f"{x} came up in both cases. A toll-free number belongs to a company, such as a bank, so look whose it is")
        elif "@" in x and OFFICE_MAIL.search(x):   # support@paypal.com
            continue
        elif x:
            add("email" if "@" in x else "phone", "strong", f"{x} came up in both cases, in a chat or on a profile")
    for x, y in ((a, b), (b, a)):
        for v in sorted(set(x.get("papers", [])) & ({y["phone"], y["email"]} - {""}))[:3]:
            add("email" if "@" in v else "phone", "strong", f"{v} is theirs in one case and in a document in the other")
    for v in sorted(set(a.get("papers", [])) & set(b.get("papers", [])))[:3]:
        add("document", "medium", f"{v} is in documents in both cases. An airline's or a bank's own number can be in many")
    for x in sorted(set(a.get("linked", [])) & set(b.get("linked", [])))[:0 if both_users else 5]:
        site, _, name = x.partition(":")
        add("account", "medium", f"Accounts in both cases link to {name if site == 'web' else site + ' @' + name}")
    for x, y in ((a, b), (b, a)):
        for u in sorted({str(l).partition(":")[2] for l in x.get("linked", []) if not str(l).startswith("web:")} & set(y["usernames"]) - set(x["usernames"]))[:3]:
            add("account", "medium", f"An account in one case links to @{u}, the username in the other")
    for i in sorted(set(a.get("sources", [])) & set(b.get("sources", []))):
        add("photo" if i.startswith("camera") else "document", "strong" if i.startswith("camera") else "medium", "Files in both cases were made with the same camera (same serial number)" if i.startswith("camera") else "Files in both cases were edited from the same original (same document ID)")
    paid_a, paid_b = ({w.lower() for w in x.get("wallets", [])} for x in (a, b))
    for w in sorted({w.lower(): w for w in a.get("next", []) if w.lower() in {n.lower() for n in b.get("next", [])} | paid_b}.values())[:3] or sorted(w for w in b.get("next", []) if w.lower() in paid_a)[:3]:
        add("wallet", "medium", f"Money from the wallets in these cases went on to the same address, {w[:10]}…{w[-6:]}. It can be an exchange that many people use")
    for x, y in ((a, b), (b, a)):
        for d in sorted(set(x.get("twins", [])) & set(y.get("domains", [])))[:3]:
            add("link", "medium", f"{d} has exactly the same page title as a site in the other case")
    for x in a.get("registered", []):
        when, _, mine = x.partition("|")
        for other in (y.partition("|")[2] for y in b.get("registered", []) if y.partition("|")[0] == when):
            if other != mine:
                add("link", "medium", f"{mine} and {other} were registered on the same day ({when[:10]}) through the same company")
    if a["phone"] and a["phone"] == b["phone"]:
        add("phone", "strong", "Same phone number " + a["phone"])
    if mail_key(a["email"]) and mail_key(a["email"]) == mail_key(b["email"]) and a["email"] != b["email"]:
        add("email", "strong", f"{a['email']} and {b['email']} are one and the same mailbox")
    if a["email"] and a["email"] in (b["email"], b.get("reply_to")) or (a.get("reply_to") and a["reply_to"] in (b["email"], b.get("reply_to"))):
        add("email", "strong", "Same email address")
    theirs = {w.lower() for w in b.get("wallets", [])}
    for w in sorted(w for w in a.get("wallets", []) if w.lower() in theirs):
        shared = w.lower() in {*a.get("shared_wallets", []), *b.get("shared_wallets", [])}
        add("wallet", "medium" if shared else "strong", "Same crypto wallet " + w[:10] + "…" + w[-6:] + (". It belongs to an exchange, and many customers can use one like that" if shared else ""))
    for i in sorted(set(a.get("ibans", [])) & set(b.get("ibans", []))):
        add("bank", "strong", "Same bank account " + i[:4] + "…" + i[-4:])
    for x in sorted(set(a.get("mail_sites", [])) & (set(b.get("mail_sites", [])) | set(b.get("domains", []))) | set(b.get("mail_sites", [])) & set(a.get("domains", []))):
        add("email", "medium", f"Both have to do with {x}, a small site: an email address in one case, and an address or a link in the other")
    for x in sorted(set(a.get("accounts", [])) & set(b.get("accounts", []))):
        add("bank", *(("medium", f"Same number in both, {x}. It is so simple that it can be chance") if plain_number(x) else ("strong", f"Same account number, ending in {x[-4:]}")))
    for x in sorted(set(a.get("payees", [])) & set(b.get("payees", []))):
        many = clues.how_common(x.split()[0], x.split()[-1]) or 0
        add("bank", "medium" if many >= 500 else "strong", f"Both wanted money on an account in the name of {x.title()}" + (f". About {many:,} Americans have that name" if many >= 500 else ""))
    for x in sorted(set(a.get("tags", [])) & set(b.get("tags", []))):
        add("bank", "strong", f"Both gave the Cash App name {x}")
    for x in sorted(set(a.get("cards", [])) & set(b.get("cards", []))):
        add("bank", "strong", f"The same bank card, {x}, was sent in both chats")
    for x in sorted(set(a.get("parcels", [])) & set(b.get("parcels", []))):
        add("script", "strong", f"The same parcel number, {x}, was sent in both chats")
    for x in sorted(set(a.get("ships", [])) & set(b.get("ships", []))):
        add("script", "medium", f"Both named the ship {x.title()}")
    for x in sorted(set(a.get("posts", [])) & set(b.get("posts", [])))[:2]:
        add("photo", "medium", "Something in both cases, a photo, an address or a letter, is in the same post about a scammer on Scamhaters United")
    for d in sorted(set(a.get("domains", [])) & set(b.get("domains", []))):
        whole = {x for x in set(a.get("full_links", [])) & set(b.get("full_links", [])) if x.split("/")[0].endswith(d)}
        sure = whole or d in {*a.get("small", []), *b.get("small", [])}
        add("link", "strong" if sure else "medium", f"Both cases include a link to {d}" + ("" if sure else ". It wasn't checked how well known that site is, so it can be chance"))
    for d in sorted(set(a.get("short_links", [])) & set(b.get("short_links", []))):
        add("link", "strong", f"Both cases include the same link ({d})")
    for d in sorted(set(a.get("doc_hashes", [])) & set(b.get("doc_hashes", []))):
        add("document", "strong", "The same document file was sent in both cases")
    if set(a.get("voices", [])) & set(b.get("voices", [])):
        add("script", "medium", "The same voice recording was sent in both chats. Unless it is a clip that everybody passes on, the same people are behind both")
    if a.get("mrz_number") and a["mrz_number"] == b.get("mrz_number"):
        add("document", "strong", "The same passport or ID number appears in both cases")
    if a.get("origin_ip") and a["origin_ip"] == b.get("origin_ip"):
        add("email", "strong", "Emails in both cases came from the same IP address")
    for s in sorted(set(a.get("scripts", [])) & set(b.get("scripts", [])))[:3]:
        once = len(set(a.get("scripts", [])) & set(b.get("scripts", []))) == 1
        add("script", "medium" if once else "strong", f"The same sentence appears word for word in both chats: \"{s[:90]}…\"" + (". It can also be a saying, a song or a well-known wish" if once else ""))
    for u in sorted(both_users):
        add("username", "medium", "Same username @" + u + ("" if rare_handle([{"handle": u}]) else ". It is an ordinary one, so they can be two people"))
    for u in sorted((set(a["usernames"]) & set(b.get("alt_handles", []))) | (set(b["usernames"]) & set(a.get("alt_handles", [])))):
        if u not in both_users:
            add("username", "medium", f"@{u} is the username in one case and a close variant or linked account in the other")
    plain = lambda u: re.sub(r"[._-]", "", u)   # noqa: E731
    for u in sorted(set(a["usernames"]) - both_users):
        twin = next((v for v in sorted(set(b["usernames"]) - both_users) if plain(u) == plain(v) and len(plain(u)) >= 5), "")
        if twin:
            add("username", "medium", f"@{u} and @{twin} differ only in a dot, a dash or an underscore")
    found = lambda x: [n for n in x.get("found_names", []) if not both_users or n not in x.get("profile_names", [])]   # noqa: E731
    shared_names = [n for n in found(a) if len(n.split()) >= 2   # half the world is called Mike
                    if any(len(x.split()) >= 2 and names_match(n, x) is True and names_match(x, n) is True for x in found(b))]
    if shared_names:
        add("name", "medium", f"The name \"{max(shared_names, key=len)}\" turned up in the checks for both cases")
    if a.get("employer") and len(a["employer"]) > 4 and a["employer"] == b.get("employer") and not NOT_A_FIRM.fullmatch(a["employer"]):
        add("name", "medium", f"Both claim to work for \"{a['employer']}\"")
    if profile_key(a["profile_url"]) and profile_key(a["profile_url"]) == profile_key(b["profile_url"]):
        add("profile", "strong", "Same profile URL")
    shared = set(a["account_urls"]) & set(b["account_urls"])
    if shared and not both_users:
        add("account", "medium", f"{plural(len(shared), 'shared account URL')}")
    return m


def find_links(case_dir, index):
    home = os.path.dirname(case_dir)
    links = []
    for other in sorted(os.listdir(home)):
        odir = os.path.join(home, other)
        if odir == case_dir:
            continue
        oi = load_json(os.path.join(odir, "results", "index.json"), {})
        if not usable(oi) or not os.path.isfile(os.path.join(odir, "case.json")):
            continue
        matches = compare_index(index, oi)
        if matches:
            links.append({"id": other, "title": oi["title"], "platform": oi.get("platform", ""), "name": oi.get("name", ""),
                          "href": "../" + quote(other) + "/dashboard.html", "matches": matches})
    return links


# ---------------------------------------------------------------- evidence


def build_evidence(case_dir, images=()):
    """SHA-256 of everything the user supplied and every raw result. Derived files are left out
    so the hashes only change when the evidence does."""
    known = {"images/" + im["file"]: im["sha256"] for im in images if im.get("sha256")}
    derived = {os.path.join("results", n) for n in ("index.json", "imgcache.json", "enrich.json", "chat.json")}
    rows = []
    for sub in ("images", "documents", "input", "sites", "results"):
        base = os.path.join(case_dir, sub)
        for root, dirs, files in os.walk(base):
            dirs[:] = [d for d in dirs if d not in ("flipped", "thumbs", "answers")]
            for f in sorted(files):
                p = os.path.join(root, f)
                rel = os.path.relpath(p, case_dir)
                if rel in derived:
                    continue
                rows.append({"file": rel, "sha256": known.get(rel.replace(os.sep, "/")) or sha256(p), "bytes": os.path.getsize(p)})
    rows.sort(key=lambda r: r["file"])
    os.makedirs(os.path.join(case_dir, "evidence"), exist_ok=True)
    body = "".join(f"{r['sha256']}  {r['file']}\n" for r in rows)
    path = os.path.join(case_dir, "evidence", "sha256.txt")
    old = ""
    try:
        with open(path, encoding="utf-8") as f:
            old = "".join(l for l in f if not l.startswith("#"))
    except OSError:
        pass
    if old != body:  # keep the timestamp of the last real change
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        write_atomic(path, f"# catfish-check evidence hashes, generated {stamp}\n" + body)
    return rows


def read_log(results):
    latest = {}
    try:
        with open(os.path.join(results, "runlog.jsonl"), encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    entry = json.loads(line)
                except (ValueError, RecursionError):
                    continue
                if isinstance(entry, dict):
                    latest[str(entry.get("tool"))] = entry  # keep the most recent run of each tool
    except OSError:
        pass
    return list(latest.values())


# ---------------------------------------------------------------- render


def _partials():
    out = {}
    for key, name in (("/*__SHARED_CSS__*/", "shared.css"), ("/*__SHARED_JS__*/", "shared.js")):
        with open(os.path.join(HERE, name), encoding="utf-8") as f:
            out[key] = f.read()
    return out


def render(template_path, out_path, data, title):
    with open(template_path, encoding="utf-8") as f:
        html = f.read()
    for key, text in _partials().items():
        html = html.replace(key, text)
    html = html.replace("__CATFISH_TITLE__", title.replace("&", "&amp;").replace("<", "&lt;"))
    # Case text is written by strangers. With every "<" escaped, no message or file name can close the
    # script or open an HTML comment inside it, either of which would blank the page. Inserted last so
    # nothing inside it is treated as a placeholder.
    payload = (re.sub("[\ud800-\udfff]", "\ufffd", json.dumps(data, ensure_ascii=False)).replace("<", "\\u003c")
               .replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))
    html = html.replace("/*__CATFISH_DATA__*/null", payload)
    old = None
    try:
        with open(out_path, encoding="utf-8") as f:
            old = f.read()
    except OSError:
        pass
    if old != html:
        write_atomic(out_path, html)


def count_red(data):
    """How many serious findings a case has, for the overview before anyone has opened it."""
    n = 0

    def walk(node):
        nonlocal n
        if isinstance(node, dict):
            for key in ("signals", "flags", "ai"):
                for s in node.get(key) or []:
                    if isinstance(s, dict) and s.get("level") == "bad":
                        n += 1
            for k, v in node.items():
                if k not in ("signals", "flags", "ai", "evidence", "links", "log", "lookups"):
                    walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
    walk(data)
    n += sum(1 for c in data.get("cross") or [] if c.get("level") == "bad")
    n += sum(1 for i in (data.get("story") or {}).get("items") or [] if i.get("level") == "bad" and i.get("status") == "found")
    return n + sum(1 for l in data.get("linked", []) if any(m.get("strength") == "strong" for m in l["matches"]))


def build_case(case_dir, index_only=False):
    """Build one case. Returns ids of cases it shares evidence with."""
    case = load_case(os.path.join(case_dir, "case.json"))
    if case is None:
        raise SystemExit(f"case.json in {case_dir} is missing or damaged")
    case["id"] = os.path.basename(case_dir)   # the folder name is what every command uses, also after someone renames the folder
    readable_names(case_dir)
    case["usernames"] = case_usernames(case)
    results = os.path.join(case_dir, "results")
    os.makedirs(results, exist_ok=True)

    enrich, changed = still_true(load_json(os.path.join(results, "enrich.json"), {}) or {}, case)
    chat = load_json(os.path.join(results, "chat.json"), kind=dict)
    phone = build_phone(case, results)
    if phone and enrich.get("phone"):
        phone["facts"] = enrich["phone"].get("facts", [])
        phone["flags"] += enrich["phone"].get("signals", [])
        phone["flags"] += whatsapp_flag(enrich, case.get("name") or "")
        phone["voip"] = phone.get("voip") or bool(enrich["phone"].get("voip"))
        looked_up = "voip_block" in enrich["phone"] or any(f.get("label") == "Number block given to" for f in enrich["phone"].get("facts", []))
        phone["voip_block"] = "" if phone.get("twilio") else enrich["phone"].get("voip_block", "") if looked_up else phone.get("voip_block", "")
        if looked_up:   # the regulator's own list knows better than the table that comes with the program
            phone["flags"] = [f for i, f in enumerate(phone["flags"]) if f.get("tag") != "voip-range" or "register" in f["text"] or "block that belongs to" not in f["text"] or phone.get("region") in ("US", "CA")]
        if phone.get("twilio"):   # the phone company's own answer beats a guess from the block of numbers
            phone["flags"] = [f for f in phone["flags"] if f.get("tag") != "voip-range"]
    images, ai_model = build_images(case_dir, case)
    accounts = build_accounts(results, case)
    looked = photo_answers(results)
    lookups = sorted(enrich.get("checks", []) + looked["checks"], key=lambda c: str(c.get("name")))
    alike = {frozenset(p[:2]) for p in looked["pairs"] if p[2] <= SAME_FACE}
    identity = correlate.connect(case, enrich, images, same_picture, alike, {im["file"]: looked["read"][im["sha256"]] for im in images if im["origin"] != "found" and im["sha256"] in looked["read"]})
    index = build_index(case, images, phone, accounts, enrich, chat if chat and not chat.get("error") else None, identity)
    index_path = os.path.join(results, "index.json")
    if index_only:
        if load_json(index_path) != index:
            write_atomic(index_path, json.dumps(index))
        return []
    linked = find_links(case_dir, index)
    usable_chat = chat if chat and not chat.get("error") and not chat.get("needs_them") else None
    email = build_email(case, results, enrich)
    said = enrich.get("weather") if isinstance(enrich.get("weather"), dict) else {}
    if usable_chat and said.get("signals"):
        chat = usable_chat = dict(usable_chat, signals=usable_chat.get("signals", []) + said["signals"])
    timeline, time_signals = build_timeline(case, enrich, usable_chat, images)
    home = os.path.dirname(case_dir)
    data = {
        "generated": datetime.now().astimezone().isoformat(timespec="seconds"),
        "case": case,
        "images": images,
        "ai_model": ai_model,
        "accounts": accounts,
        "email": email,
        "unchecked": left_open(case_dir, case, enrich, changed) + unchecked(accounts, email, dict(enrich, checks=lookups), usable_chat),
        "enriched": bool(enrich) and "email" not in changed,
        "headers": enrich.get("headers"),
        "profiles": enrich.get("profiles", []),
        "wayback": enrich.get("wayback", []),
        "story": enrich.get("story"),
        "sent_links": enrich.get("links", []),
        "wallets": enrich.get("wallets", []),
        "ibans": enrich.get("ibans", []),
        "documents": enrich.get("documents", []),
        "mrz": enrich.get("mrz"),
        "chat": chat,
        "claims": claims.build(case, enrich, usable_chat, phone, email, images, identity, linked, collect_names(case, enrich, phone, usable_chat), collect_places(case, enrich, phone, usable_chat, images), {"independent": independent, "rare": rare_handle}),
        "names": every_name(case, enrich, usable_chat, phone, identity["tied"]),
        "cross": cross_checks(case, enrich, usable_chat, phone, images, identity["tied"]) + face_signals(images, looked) + time_signals,
        "timeline": timeline,
        "identity": identity,
        "weather": said,
        "lookups": lookups,
        "kit": kit.build(case, usable_chat, enrich),
        "network_down": bool(enrich.get("network_down")),
        "phone": phone,
        "links": build_links(case, phone),
        "linked": linked,
        "other_cases": sum(1 for d in os.listdir(home) if d != os.path.basename(case_dir)
                           and os.path.isfile(os.path.join(home, d, "case.json"))),
        "log": read_log(results),
        "command": "./catfish-check.sh run --case " + case["id"],
    }
    data["evidence"] = build_evidence(case_dir, images)
    index["red"] = count_red(data)
    if load_json(index_path) != index:
        write_atomic(index_path, json.dumps(index))
    # Keep the "built" stamp stable when nothing else changed, so rebuilds don't rewrite identical pages.
    old = load_json(os.path.join(results, ".last_build.json"), {}) or {}
    probe = json.dumps({k: v for k, v in data.items() if k != "generated"}, sort_keys=True, default=str)
    digest = hashlib.sha256(probe.encode()).hexdigest()
    if old.get("digest") == digest and old.get("generated"):
        data["generated"] = old["generated"]
    write_atomic(os.path.join(results, ".last_build.json"), json.dumps({"digest": digest, "generated": data["generated"], "linked": [l["id"] for l in linked]}))
    render(TEMPLATE, os.path.join(case_dir, "dashboard.html"), data, case.get("title") or case["id"])
    return [l["id"] for l in linked]


def case_dirs(home):
    """Case folders with a readable case file. One damaged case must not stop the others from building."""
    good = []
    for d in sorted(os.listdir(home)):
        path = os.path.join(home, d, "case.json")
        if os.path.isfile(path):
            if isinstance(load_json(path), dict):
                good.append(os.path.join(home, d))
            else:
                print(f"  ! skipped \"{d}\": its case.json is damaged", file=sys.stderr)
    return good



def build_overview(home):
    dirs = case_dirs(home)
    idx = {}
    for d in dirs:
        i = load_json(os.path.join(d, "results", "index.json"), {})
        if usable(i):
            i["dir"] = i["id"] = os.path.basename(d)
            idx[i["id"]] = i
    ids = sorted(idx)
    pairs = []
    known_path = os.path.join(home, ".compared.json")   # what earlier comparisons gave, or 300 cases take minutes each time
    known, kept = load_json(known_path, {}), {}
    marks = {i: hashlib.sha256((COMPARED + json.dumps({k: v for k, v in idx[i].items() if k not in ("updated", "red", "hits", "dir", "id")}, sort_keys=True, default=str)).encode()).hexdigest()[:20] for i in ids}
    for x in range(len(ids)):
        for y in range(x + 1, len(ids)):
            key = marks[ids[x]] + marks[ids[y]]
            m = known[key] if isinstance(known.get(key), list) else compare_index(idx[ids[x]], idx[ids[y]])
            kept[key] = m
            if m:
                pairs.append({"a": ids[x], "b": ids[y], "matches": m})
    if len(ids) >= 20 and kept != known:   # with a few cases it isn't worth a file
        write_atomic(known_path, json.dumps(kept))
    cases = []
    for cid in ids:
        i = idx[cid]
        thumb = next((im for im in i["images"] if im.get("origin", "provided") == "provided"), None) or next(iter(i["images"]), None)
        cases.append({
            "id": cid, "title": i["title"], "platform": i.get("platform", ""), "name": i.get("name", ""),
            "updated": i.get("updated", ""), "created": i.get("created", ""), "usernames": i["usernames"], "phone": i["phone"], "email": i["email"],
            "photos": len(i["images"]), "hits": i.get("hits", 0), "voip": i.get("voip", False),
            "ai_flag": i.get("ai_flag", False), "red": i.get("red", 0),
            "thumb": f"{quote(i['dir'])}/{thumb.get('thumb') or thumb['src']}" if thumb else "",
            "href": f"{quote(i['dir'])}/dashboard.html",
            "links": sum(1 for p in pairs if cid in (p["a"], p["b"])),
        })
    data = {"generated": datetime.now().astimezone().isoformat(timespec="seconds"),
            "home": home, "cases": cases, "pairs": pairs, "demo": os.path.exists(os.path.join(home, ".catfish-demo"))}
    render(OVERVIEW_TEMPLATE, os.path.join(home, "overview.html"), data, "All cases")
    return data



def build_safely(case_dir, **how):
    """build_case() for a case that isn't the one being checked. If something in it is broken, that is said and the rest goes on."""
    try:
        build_case(case_dir, **how)
        return True
    except (SystemExit, Exception) as exc:
        print(f"  ! the case \"{os.path.basename(case_dir)}\" couldn't be built and was left as it is ({str(exc)[:120] or type(exc).__name__}). Run a check on it again to repair it")
        return False


def main():
    args = sys.argv[1:]
    if len(args) == 2 and args[0] == "--all":
        home = os.path.abspath(args[1])
        dirs = case_dirs(home)
        dirs = [d for d in dirs if build_safely(d, index_only=True)]  # first write every index (cheap: photos are cached), then render with all of them visible
        for d in dirs:
            build_safely(d)
        data = build_overview(home)
        print(f"  {plural(len(data['cases']), 'case')}, {plural(len(data['pairs']), 'linked pair')}")
        for p in data["pairs"]:
            print(f"  {p['a']} <-> {p['b']}: " + "; ".join(m["text"] for m in p["matches"]))
        return
    if len(args) in (3, 4) and args[0] == "--answered":  # used by the shell script to decide whether a scan is worth keeping
        c = coverage(args[1], args[2], "email" if args[2] == "holehe" else "username",
                     handle=args[3] if len(args) == 4 else "")
        print(c["answered"] if c and combine([c]) != "blocked" else 0)
        return
    if len(args) == 4 and args[0] == "--always-yes":
        email = args[2] == "holehe"
        c = coverage(args[1], args[2], "email" if email else "username", address=args[3] if email else "", handle="" if email else args[3])
        if not c or not c["answered"]:
            sys.exit(1)
        print(json.dumps({"sites": always_yes(args[1], args[2], args[3])}))
        return
    if len(args) != 1:
        sys.exit(__doc__)
    case_dir = os.path.abspath(args[0])
    build_path = os.path.join(case_dir, "results", ".last_build.json")
    before = (load_json(build_path, {}) or {}).get("linked") or []
    linked = build_case(case_dir)
    home = os.path.dirname(case_dir)
    for other in dict.fromkeys(linked + [str(x) for x in before if os.path.basename(str(x)) == str(x)]):  # so the other side shows the link too, or no longer
        od = os.path.join(home, other)
        if os.path.isfile(os.path.join(od, "case.json")):
            build_safely(od)
    build_overview(home)
    if linked:
        print("  ! shares evidence with: " + ", ".join(linked))


if __name__ == "__main__":
    main()
