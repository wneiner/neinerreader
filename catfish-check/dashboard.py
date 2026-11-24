#!/usr/bin/env python3
"""Build dashboards for catfish-check cases.

Usage:
  dashboard.py CASE_DIR          build CASE_DIR/dashboard.html (and refresh linked cases)
  dashboard.py --all CASES_HOME  rebuild every case plus CASES_HOME/overview.html

Reads case.json and results/*, writes flipped image copies, results/index.json
(used to cross-check cases), evidence/sha256.txt and dashboard.html. Pillow and
phonenumbers are optional; without them flips, photo matching and phone analysis
are skipped.
"""

import csv
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from urllib.parse import quote, quote_plus

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "dashboard_template.html")
OVERVIEW_TEMPLATE = os.path.join(HERE, "overview_template.html")
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".heic"}
DHASH_MATCH = 28  # max differing bits (of 256) to call two photos the same picture

try:
    from PIL import Image, ImageOps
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


def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def win_path(path):
    """Windows-visible path (\\\\wsl.localhost\\...) so it can be pasted into upload dialogs."""
    if not shutil.which("wslpath"):
        return ""
    try:
        return subprocess.run(["wslpath", "-w", path], capture_output=True, text=True,
                              timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def google(q):
    return "https://www.google.com/search?q=" + quote_plus(q)


def case_usernames(case):
    users = list(case.get("usernames") or [])
    if case.get("username") and case["username"] not in users:  # cases from older versions
        users.insert(0, case["username"])
    return users


# ---------------------------------------------------------------- images

def dhash(im, n=16):
    """256-bit difference hash: survives resizing, recompression and small edits.
    (A 64-bit hash confuses different head-and-shoulders portraits too easily.)"""
    g = im.convert("L").resize((n + 1, n), Image.LANCZOS)
    px = g.tobytes()
    bits = 0
    for row in range(n):
        for col in range(n):
            bits = (bits << 1) | (px[row * (n + 1) + col] > px[row * (n + 1) + col + 1])
    return f"{bits:0{n * n // 4}x}"


def hamming(a, b):
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def ai_signals(path, size, png_info, model):
    """Signs that a photo was generated. Positive markers are strong; their absence proves nothing."""
    sig = []
    try:
        with open(path, "rb") as f:
            raw = f.read(40 << 20)
    except OSError:
        raw = b""

    if b"compositeWithTrainedAlgorithmicMedia" in raw:
        sig.append({"level": "warn", "text": "IPTC tag: edited with generative AI (composite)"})
    elif b"trainedAlgorithmicMedia" in raw:
        sig.append({"level": "bad", "text": "IPTC tag: AI-generated image (trainedAlgorithmicMedia)"})

    found = sorted({label for marker, label in AI_GENERATOR_MARKERS if marker in raw})
    if found:
        sig.append({"level": "bad", "text": "Generator name in file: " + ", ".join(found)})
    if b"c2pa" in raw or b"jumb" in raw:
        sig.append({"level": "warn" if found else "info",
                    "text": "Has Content Credentials (C2PA). Inspect at contentcredentials.org/verify"})

    keys = [k for k in SD_PNG_KEYS if k in (png_info or {})]
    if keys:
        sig.append({"level": "bad", "text": "Contains AI generation settings (" + ", ".join(keys) + ")"})

    if size == (1024, 1024):
        sig.append({"level": "warn", "text": "Exactly 1024×1024: the StyleGAN / thispersondoesnotexist face size"})
    elif size in GENERATOR_SIZES:
        sig.append({"level": "info", "text": f"{size[0]}×{size[1]} is a common AI generator output size"})

    if model:
        p = model.get("ai_probability")
        if model.get("error"):
            sig.append({"level": "info", "text": "Detector model failed on this file"})
        elif p is not None:
            pct = round(p * 100)
            level = "bad" if p >= 0.85 else "warn" if p >= 0.6 else "info"
            sig.append({"level": level, "text": f"Detector model: {pct}% likely AI", "model_pct": pct})

    if not any(s["level"] != "info" for s in sig):
        sig.append({"level": "info", "text": "No AI markers found. Apps strip them, so this doesn't clear the photo"})
    level = max((s["level"] for s in sig), key=LEVEL_RANK.get)
    return sig, level


def build_images(case_dir, case):
    img_dir = os.path.join(case_dir, "images")
    flip_dir = os.path.join(img_dir, "flipped")
    results = os.path.join(case_dir, "results")
    exif = {os.path.basename(e.get("SourceFile", "")): e
            for e in (load_json(os.path.join(results, "exif.json"), []) or [])}
    model_out = load_json(os.path.join(results, "ai_model.json"), {}) or {}
    model_results = model_out.get("results", {})

    images = []
    files = sorted(f for f in os.listdir(img_dir)
                   if os.path.isfile(os.path.join(img_dir, f))
                   and os.path.splitext(f)[1].lower() in IMAGE_EXT) if os.path.isdir(img_dir) else []
    for name in files:
        path = os.path.join(img_dir, name)
        meta = exif.get(name, {})
        fields = [{"label": label, "value": str(meta[key])}
                  for key, label in EXIF_FIELDS if meta.get(key) not in (None, "")]
        flags = []
        if not any(meta.get(k) for k in ("Make", "Model", "DateTimeOriginal", "GPSPosition")):
            flags.append({"level": "info", "text": "No camera metadata (normal for app or social downloads)"})
        if meta.get("GPSPosition"):
            flags.append({"level": "warn", "text": "Contains GPS location"})
        software = str(meta.get("Software", "")).lower()
        if any(e in software for e in EDITORS):
            flags.append({"level": "warn", "text": "Edited or generated with " + str(meta.get("Software"))})

        size, png_info, hashes, flipped = None, {}, {}, ""
        if Image is not None and os.path.splitext(name)[1].lower() != ".heic":
            try:
                with Image.open(path) as im:
                    size, png_info = im.size, dict(im.info or {})
                    upright = ImageOps.exif_transpose(im)
                    mirrored = ImageOps.mirror(upright)
                    hashes = {"dhash": dhash(upright), "dhash_mirror": dhash(mirrored)}
                    os.makedirs(flip_dir, exist_ok=True)
                    out = os.path.join(flip_dir, name)
                    if not os.path.exists(out):
                        (mirrored.convert("RGB") if out.lower().endswith((".jpg", ".jpeg")) else mirrored).save(out)
                    flipped = name
            except Exception as exc:  # unreadable or unsupported format
                print(f"  ! could not process {name}: {exc}", file=sys.stderr)

        ai, ai_level = ai_signals(path, size, png_info, model_results.get(name))
        images.append({
            "file": name,
            "src": "images/" + quote(name),
            "flipped": "images/flipped/" + quote(flipped) if flipped else "",
            "win_path": win_path(path),
            "win_path_flipped": win_path(os.path.join(flip_dir, name)) if flipped else "",
            "sha256": sha256(path),
            "bytes": os.path.getsize(path),
            "exif": fields,
            "flags": flags,
            "ai": ai,
            "ai_level": ai_level,
            "url": "",
            **hashes,
        })

    for url in case.get("image_urls", []):
        images.append({"file": url.rsplit("/", 1)[-1][:60] or url, "src": url, "flipped": "",
                       "win_path": "", "win_path_flipped": "", "sha256": "", "bytes": 0,
                       "exif": [], "flags": [{"level": "info", "text": "Remote image (not downloaded)"}],
                       "ai": [], "ai_level": "info", "url": url})
    return images, model_out.get("model", "")


# ---------------------------------------------------------------- usernames

def build_accounts(results, case):
    accounts = {}

    def add(site, url, source, username, tags=None):
        if not url:
            return
        key = url.rstrip("/").lower()
        a = accounts.setdefault(key, {"site": site, "url": url, "username": username,
                                      "sources": [], "tags": []})
        if source not in a["sources"]:
            a["sources"].append(source)
        for t in tags or []:
            if t not in a["tags"]:
                a["tags"].append(t)

    ran = {"sherlock": False, "maigret": False}
    for path in glob.glob(os.path.join(results, "sherlock", "*.csv")):
        ran["sherlock"] = True
        fallback = os.path.splitext(os.path.basename(path))[0]
        with open(path, newline="", encoding="utf-8", errors="replace") as f:
            for row in csv.DictReader(f):
                if (row.get("exists") or "").strip().lower() == "claimed":
                    add(row.get("name") or "", row.get("url_user") or "", "Sherlock",
                        row.get("username") or fallback)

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

    rows = sorted(accounts.values(), key=lambda a: (-len(a["sources"]), a["site"].lower()))
    handles = case_usernames(case) + [v for v in case.get("variants", []) if v not in case_usernames(case)]
    counts = {h: sum(1 for r in rows if r["username"].lower() == h.lower()) for h in handles}
    return {"ran": ran, "rows": rows,
            "handles": [{"name": h, "variant": h in case.get("variants", []), "hits": counts[h]}
                        for h in handles]}


# ---------------------------------------------------------------- email / phone

def build_email(case, results):
    address = case.get("email", "")
    if not address:
        return None
    hits, ran = [], False
    for path in glob.glob(os.path.join(results, "holehe", "*.csv")):
        ran = True
        with open(path, newline="", encoding="utf-8", errors="replace") as f:
            for row in csv.DictReader(f):
                if str(row.get("exists", "")).strip().lower() == "true":
                    hits.append({"name": row.get("name", ""), "domain": row.get("domain", ""),
                                 "recovery": row.get("emailrecovery") or "",
                                 "phone": row.get("phoneNumber") or ""})
    domain = address.split("@")[-1].lower() if "@" in address else ""
    free = {"gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "icloud.com", "aol.com",
            "proton.me", "protonmail.com", "gmx.com", "mail.com", "yandex.com", "live.com"}
    flags = []
    if domain in free:
        flags.append({"level": "info", "text": "Free webmail provider (common, not suspicious by itself)"})
    return {"address": address, "domain": domain, "probe_ran": ran, "services": hits, "flags": flags}


TWILIO_TYPES = {
    "mobile": "Mobile", "landline": "Landline", "fixedVoip": "Fixed VoIP",
    "nonFixedVoip": "Non-fixed VoIP (app number)", "personal": "Personal", "tollFree": "Toll free",
    "premium": "Premium rate", "sharedCost": "Shared cost", "uan": "UAN", "voicemail": "Voicemail",
    "pager": "Pager", "unknown": "Unknown",
}


def name_tokens(s):
    return {t for t in re.findall(r"[a-z]+", (s or "").lower()) if len(t) > 1}


def apply_twilio(out, case, results):
    tw = load_json(os.path.join(results, "twilio.json"))
    if not tw:
        return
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
    out["flags"] = [f for f in out["flags"] if "can't show VoIP offline" not in f["text"]
                    and "carrier unknown" not in f["text"]]
    if t == "nonFixedVoip":
        out["voip"] = True
        out["flags"].append({"level": "bad", "text": "Non-fixed VoIP (Google Voice, TextNow, TextFree style). "
                             "Anyone can create these in minutes; very common with scammers"})
    elif t == "fixedVoip":
        out["voip"] = True
        out["flags"].append({"level": "warn", "text": "Fixed VoIP (tied to an address, e.g. Vonage or cable phone)"})
    elif t == "mobile":
        out["voip"] = False
        out["flags"].append({"level": "info", "text": "Carrier-registered mobile line"})

    caller = out["twilio"]["caller_name"]
    claimed = case.get("name", "")
    if caller and claimed:
        if name_tokens(caller) & name_tokens(claimed):
            out["flags"].append({"level": "info", "text": f"Caller name \"{caller}\" overlaps the claimed name"})
        else:
            out["flags"].append({"level": "warn", "text": f"Caller name \"{caller}\" doesn't match the claimed "
                                 f"name \"{claimed}\" (could be a family plan or old listing)"})
    elif not caller and (out.get("region") in ("US", "CA") or not out.get("region")):
        out["flags"].append({"level": "info", "text": "No caller name on file (common for prepaid and VoIP)"})


def build_phone(case, results):
    raw = case.get("phone", "")
    if not raw:
        return None
    out = {"input": raw, "parsed": False, "flags": [], "voip": False}
    try:
        import phonenumbers
        from phonenumbers import carrier, geocoder, timezone as ptz, PhoneNumberType as T
    except ImportError:
        out["flags"].append({"level": "info", "text": "Install phonenumbers (run setup) for offline analysis"})
        apply_twilio(out, case, results)
        return out
    try:
        n = phonenumbers.parse(raw, case.get("region", "US") or "US")
    except phonenumbers.NumberParseException as exc:
        out["flags"].append({"level": "bad", "text": f"Could not parse number: {exc}"})
        return out

    types = {T.MOBILE: "Mobile", T.FIXED_LINE: "Landline", T.FIXED_LINE_OR_MOBILE: "Mobile or landline",
             T.VOIP: "VoIP / virtual", T.TOLL_FREE: "Toll free", T.PREMIUM_RATE: "Premium rate",
             T.PERSONAL_NUMBER: "Personal number", T.PAGER: "Pager", T.UAN: "UAN",
             T.VOICEMAIL: "Voicemail", T.SHARED_COST: "Shared cost"}
    t = phonenumbers.number_type(n)
    valid = phonenumbers.is_valid_number(n)
    region = phonenumbers.region_code_for_number(n) or ""
    out.update({
        "parsed": True,
        "valid": valid,
        "e164": phonenumbers.format_number(n, phonenumbers.PhoneNumberFormat.E164),
        "international": phonenumbers.format_number(n, phonenumbers.PhoneNumberFormat.INTERNATIONAL),
        "national": phonenumbers.format_number(n, phonenumbers.PhoneNumberFormat.NATIONAL),
        "region": region,
        "location": geocoder.description_for_number(n, "en") or "",
        "carrier": carrier.name_for_number(n, "en") or "",
        "type": types.get(t, "Unknown"),
        "voip": t == T.VOIP,
        "timezones": list(ptz.time_zones_for_number(n)),
    })
    if not valid:
        out["flags"].append({"level": "bad", "text": "Not a valid number for its country"})
    if t == T.VOIP:
        out["flags"].append({"level": "bad", "text": "VoIP / virtual number range (common with scammers)"})
    if t in (T.PREMIUM_RATE, T.TOLL_FREE):
        out["flags"].append({"level": "warn", "text": out["type"] + " number"})
    if region in ("US", "CA") and t == T.FIXED_LINE_OR_MOBILE:
        out["flags"].append({"level": "info", "text": "US/CA ranges can't show VoIP offline. "
                             "Re-run with --twilio for real line type and caller name"})
    if not out["carrier"]:
        out["flags"].append({"level": "info", "text": "Original carrier unknown (numbers get ported)"})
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
        ]})
    if case_usernames(case):
        groups.append({"title": "Username tools", "links": [
            {"label": "WhatsMyName (web)", "url": "https://whatsmyname.app/"}]})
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
    groups.append({"title": "Reverse image & face search", "links": [
        {"label": "Google Lens", "url": "https://lens.google.com/"},
        {"label": "Bing Visual Search", "url": "https://www.bing.com/visualsearch"},
        {"label": "Yandex Images", "url": "https://yandex.com/images/"},
        {"label": "TinEye", "url": "https://tineye.com/"},
        {"label": "PimEyes (free tier)", "url": "https://pimeyes.com/"},
        {"label": "FaceCheck.ID (free tier)", "url": "https://facecheck.id/"},
    ]})
    groups.append({"title": "AI image checks", "links": [
        {"label": "Content Credentials verify", "url": "https://contentcredentials.org/verify"},
        {"label": "Hive AI detector", "url": "https://hivemoderation.com/ai-generated-content-detection"},
        {"label": "Illuminarty", "url": "https://illuminarty.ai/"},
        {"label": "AI or Not", "url": "https://www.aiornot.com/"},
    ]})
    groups.append({"title": "Scam databases & reporting", "links": [
        {"label": "ScamWarners forum", "url": "https://www.scamwarners.com/forum/"},
        {"label": "RomanceScam.org", "url": "https://www.romancescam.org/"},
        {"label": "Report to FTC", "url": "https://reportfraud.ftc.gov/"},
        {"label": "Report to FBI IC3", "url": "https://www.ic3.gov/"},
    ]})
    return groups


# ---------------------------------------------------------------- cross-case index

def build_index(case, images, phone, accounts):
    return {
        "id": case.get("id"),
        "title": case.get("title") or case.get("id"),
        "platform": case.get("platform", ""),
        "name": case.get("name", ""),
        "updated": case.get("updated") or case.get("created", ""),
        "usernames": [u.lower() for u in case_usernames(case)],
        "email": (case.get("email") or "").lower(),
        "phone": (phone or {}).get("e164") or "".join(ch for ch in (case.get("phone") or "") if ch.isdigit() or ch == "+"),
        "profile_url": (case.get("profile_url") or "").rstrip("/").lower(),
        "images": [{k: im.get(k) for k in ("file", "src", "sha256", "dhash", "dhash_mirror")}
                   for im in images if im.get("sha256")],
        "account_urls": [r["url"].rstrip("/").lower() for r in accounts["rows"]],
        "hits": len(accounts["rows"]),
        "voip": bool(phone and phone.get("voip")),
        "ai_flag": any(im.get("ai_level") == "bad" for im in images),
    }


def compare_index(a, b):
    """Everything two cases have in common, strongest evidence first."""
    m = []
    for ia in a["images"]:
        for ib in b["images"]:
            if ia["sha256"] == ib["sha256"]:
                m.append({"kind": "photo", "strength": "strong", "text": f"Identical photo file ({ia['file']} = {ib['file']})",
                          "a": ia["file"], "b": ib["file"]})
            elif ia.get("dhash") and ib.get("dhash"):
                d = hamming(ia["dhash"], ib["dhash"])
                dm = hamming(ia["dhash"], ib["dhash_mirror"]) if ib.get("dhash_mirror") else 99
                if d <= DHASH_MATCH:
                    m.append({"kind": "photo", "strength": "strong", "text": f"Same photo, resized or re-saved ({ia['file']} ≈ {ib['file']})",
                              "a": ia["file"], "b": ib["file"]})
                elif dm <= DHASH_MATCH:
                    m.append({"kind": "photo", "strength": "strong", "text": f"Same photo, mirrored ({ia['file']} ≈ flipped {ib['file']})",
                              "a": ia["file"], "b": ib["file"]})
    if a["phone"] and a["phone"] == b["phone"]:
        m.append({"kind": "phone", "strength": "strong", "text": "Same phone number " + a["phone"]})
    if a["email"] and a["email"] == b["email"]:
        m.append({"kind": "email", "strength": "strong", "text": "Same email " + a["email"]})
    for u in sorted(set(a["usernames"]) & set(b["usernames"])):
        m.append({"kind": "username", "strength": "medium", "text": "Same username @" + u})
    if a["profile_url"] and a["profile_url"] == b["profile_url"]:
        m.append({"kind": "profile", "strength": "strong", "text": "Same profile URL"})
    shared = set(a["account_urls"]) & set(b["account_urls"])
    if shared and not set(a["usernames"]) & set(b["usernames"]):
        m.append({"kind": "account", "strength": "medium", "text": f"{len(shared)} shared account URL(s)"})
    return m


def find_links(case_dir, index):
    home = os.path.dirname(case_dir)
    links = []
    for other in sorted(os.listdir(home)):
        odir = os.path.join(home, other)
        if odir == case_dir:
            continue
        oi = load_json(os.path.join(odir, "results", "index.json"))
        if not oi:
            continue
        matches = compare_index(index, oi)
        if matches:
            links.append({"id": oi["id"], "title": oi["title"], "platform": oi.get("platform", ""),
                          "href": "../" + quote(other) + "/dashboard.html", "matches": matches})
    return links


# ---------------------------------------------------------------- evidence

def build_evidence(case_dir):
    rows = []
    for sub in ("images", "results"):
        base = os.path.join(case_dir, sub)
        for root, _, files in os.walk(base):
            for f in sorted(files):
                p = os.path.join(root, f)
                if os.path.relpath(p, case_dir) == os.path.join("results", "index.json"):
                    continue  # derived and rewritten on every build
                rows.append({"file": os.path.relpath(p, case_dir), "sha256": sha256(p),
                             "bytes": os.path.getsize(p)})
    rows.sort(key=lambda r: r["file"])
    os.makedirs(os.path.join(case_dir, "evidence"), exist_ok=True)
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with open(os.path.join(case_dir, "evidence", "sha256.txt"), "w", encoding="utf-8") as f:
        f.write(f"# catfish-check evidence hashes, generated {stamp}\n")
        for r in rows:
            f.write(f"{r['sha256']}  {r['file']}\n")
    return rows


def read_log(results):
    latest = {}
    try:
        with open(os.path.join(results, "runlog.jsonl"), encoding="utf-8") as f:
            for line in f:
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                latest[entry.get("tool")] = entry  # keep the most recent run of each tool
    except OSError:
        pass
    return list(latest.values())


# ---------------------------------------------------------------- render

def render(template_path, out_path, data, title):
    with open(template_path, encoding="utf-8") as f:
        html = f.read()
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    html = (html.replace("/*__CATFISH_DATA__*/null", payload)
                .replace("__CATFISH_TITLE__", title.replace("&", "&amp;").replace("<", "&lt;")))
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)


def build_case(case_dir):
    """Build one case. Returns ids of cases it shares evidence with."""
    case = load_json(os.path.join(case_dir, "case.json"))
    if not case:
        raise SystemExit(f"no case.json in {case_dir}")
    case.setdefault("id", os.path.basename(case_dir))
    case["usernames"] = case_usernames(case)
    results = os.path.join(case_dir, "results")
    os.makedirs(results, exist_ok=True)

    phone = build_phone(case, results)
    images, ai_model = build_images(case_dir, case)
    accounts = build_accounts(results, case)
    index = build_index(case, images, phone, accounts)
    with open(os.path.join(results, "index.json"), "w", encoding="utf-8") as f:
        json.dump(index, f)
    linked = find_links(case_dir, index)

    data = {
        "generated": datetime.now().astimezone().isoformat(timespec="seconds"),
        "case": case,
        "images": images,
        "ai_model": ai_model,
        "accounts": accounts,
        "email": build_email(case, results),
        "phone": phone,
        "links": build_links(case, phone),
        "linked": linked,
        "other_cases": sum(1 for d in os.listdir(os.path.dirname(case_dir))
                           if d != os.path.basename(case_dir)
                           and os.path.isfile(os.path.join(os.path.dirname(case_dir), d, "case.json"))),
        "log": read_log(results),
    }
    data["evidence"] = build_evidence(case_dir)
    render(TEMPLATE, os.path.join(case_dir, "dashboard.html"), data, case.get("title") or case["id"])
    return [l["id"] for l in linked]


def case_dirs(home):
    return [os.path.join(home, d) for d in sorted(os.listdir(home))
            if os.path.isfile(os.path.join(home, d, "case.json"))]


def build_overview(home):
    dirs = case_dirs(home)
    idx = {}
    for d in dirs:
        i = load_json(os.path.join(d, "results", "index.json"))
        if i:
            i["dir"] = os.path.basename(d)
            idx[i["id"]] = i
    ids = sorted(idx)
    pairs = []
    for x in range(len(ids)):
        for y in range(x + 1, len(ids)):
            m = compare_index(idx[ids[x]], idx[ids[y]])
            if m:
                pairs.append({"a": ids[x], "b": ids[y], "matches": m})
    cases = []
    for cid in ids:
        i = idx[cid]
        thumb = next((im for im in i["images"]), None)
        cases.append({
            "id": cid, "title": i["title"], "platform": i.get("platform", ""), "name": i.get("name", ""),
            "updated": i.get("updated", ""), "usernames": i["usernames"], "phone": i["phone"], "email": i["email"],
            "photos": len(i["images"]), "hits": i.get("hits", 0), "voip": i.get("voip", False),
            "ai_flag": i.get("ai_flag", False),
            "thumb": f"{quote(i['dir'])}/{thumb['src']}" if thumb else "",
            "href": f"{quote(i['dir'])}/dashboard.html",
            "links": sum(1 for p in pairs if cid in (p["a"], p["b"])),
        })
    data = {"generated": datetime.now().astimezone().isoformat(timespec="seconds"),
            "home": home, "cases": cases, "pairs": pairs}
    render(OVERVIEW_TEMPLATE, os.path.join(home, "overview.html"), data, "All cases")
    return data


def main():
    args = sys.argv[1:]
    if len(args) == 2 and args[0] == "--all":
        home = os.path.abspath(args[1])
        dirs = case_dirs(home)
        for d in dirs:  # first pass writes every index, second pass sees all of them
            build_case(d)
        for d in dirs:
            build_case(d)
        data = build_overview(home)
        print(f"  {len(data['cases'])} case(s), {len(data['pairs'])} linked pair(s)")
        for p in data["pairs"]:
            print(f"  {p['a']} <-> {p['b']}: " + "; ".join(m["text"] for m in p["matches"]))
        return
    if len(args) != 1:
        sys.exit(__doc__)
    case_dir = os.path.abspath(args[0])
    linked = build_case(case_dir)
    home = os.path.dirname(case_dir)
    for other in linked:  # so the other side shows the link too
        od = os.path.join(home, other)
        if os.path.isfile(os.path.join(od, "case.json")):
            build_case(od)
    build_overview(home)
    if linked:
        print("  ! shares evidence with: " + ", ".join(linked))


if __name__ == "__main__":
    main()
