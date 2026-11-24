#!/usr/bin/env python3
"""Extra checks for a catfish-check case: email, profile intel, story verification,
links, crypto wallets, IBANs, documents, passport MRZ lines and email headers.

Usage: enrich.py CASE_DIR [--offline]

Writes results/enrich.json. Only the Python standard library is required. Every
network lookup is optional: a failure is recorded in the run list and the rest
carries on. --offline runs only the checks that need no network.

Optional API keys (environment): IPQS_KEY, VT_API_KEY, CHAINABUSE_KEY.
"""

import base64
import email
import email.policy
import email.utils
import hashlib
import ipaddress
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

UA = "Mozilla/5.0 (compatible; catfish-check/2.0; personal safety research)"
CACHE = os.path.join(os.environ.get("CATFISH_TOOLS", os.path.expanduser("~/.local/share/catfish-check")), "cache")
OFFLINE = False
CHECKS = []  # run list shown in the dashboard: {name, status, detail}

FREE_MAIL = {"gmail.com", "googlemail.com", "yahoo.com", "ymail.com", "outlook.com", "hotmail.com", "live.com",
             "msn.com", "icloud.com", "me.com", "aol.com", "proton.me", "protonmail.com", "pm.me", "gmx.com",
             "gmx.net", "mail.com", "yandex.com", "yandex.ru", "zoho.com", "tutanota.com", "tuta.io"}
PROTON = {"proton.me", "protonmail.com", "pm.me", "protonmail.ch"}
SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd", "buff.ly", "rebrand.ly", "cutt.ly",
              "shorturl.at", "rb.gy", "t.ly", "tiny.cc", "lnkd.in", "s.id", "v.gd", "bitly.com", "tr.ee", "linktr.ee"}
IP_LOGGERS = {"grabify.link", "iplogger.org", "iplogger.com", "iplogger.ru", "2no.co", "yip.su", "blasze.com",
              "blasze.tk", "ps3cfw.com", "iplis.ru", "02ip.ru", "ezstat.ru", "whatstheirip.com", "ipgrabber.ru",
              "grabify.org", "lovebird.guru", "trulove.guru", "dateing.club", "shrekis.life", "headshot.monster",
              "gaming-at-my.best", "progaming.monster", "yourmy.monster", "imageshare.best", "screenshot.best",
              "gamingfun.me", "catsnthing.com", "catsnthings.fun", "curiouscat.club", "joinmy.site",
              "fortnitechat.site", "fortnight.space", "stopify.co", "leancoding.co", "screenshare.host"}
TWO_LEVEL_TLDS = {"co.uk", "org.uk", "ac.uk", "com.au", "net.au", "org.au", "co.za", "com.ng", "com.gh", "co.ke",
                  "com.br", "com.mx", "co.in", "co.jp", "com.cn", "com.hk", "com.sg", "com.my", "com.ph", "co.nz",
                  "com.tr", "com.ua", "co.id", "com.pk", "com.eg", "com.sa", "com.ar", "com.co", "com.vn"}
# Regulator pages listing unregistered or scam "investment" sites. Matched as plain text.
WATCHLISTS = [
    ("California DFPI Crypto Scam Tracker", "https://dfpi.ca.gov/consumers/crypto/crypto-scam-tracker/"),
    ("CFTC RED list", "https://www.cftc.gov/RED"),
    ("SEC PAUSE list", "https://www.sec.gov/enforce/public-alerts"),
]
DOC_EDITORS = ("photoshop", "illustrator", "canva", "gimp", "ilovepdf", "smallpdf", "sejda", "pdfescape",
               "pdf-xchange", "foxit phantom", "nitro", "pixelmator", "affinity", "inkscape", "pdfsam",
               "pdffiller", "dochub", "xodo", "wondershare", "soda pdf", "online2pdf")
IBAN_LEN = {"AD": 24, "AE": 23, "AL": 28, "AT": 20, "AZ": 28, "BA": 20, "BE": 16, "BG": 22, "BH": 22, "BR": 29,
            "BY": 28, "CH": 21, "CR": 22, "CY": 28, "CZ": 24, "DE": 22, "DK": 18, "DO": 28, "EE": 20, "EG": 29,
            "ES": 24, "FI": 18, "FO": 18, "FR": 27, "GB": 22, "GE": 22, "GI": 23, "GL": 18, "GR": 27, "GT": 28,
            "HR": 21, "HU": 28, "IE": 22, "IL": 23, "IQ": 23, "IS": 26, "IT": 27, "JO": 30, "KW": 30, "KZ": 20,
            "LB": 28, "LC": 32, "LI": 21, "LT": 20, "LU": 20, "LV": 21, "LY": 25, "MC": 27, "MD": 24, "ME": 22,
            "MK": 19, "MR": 27, "MT": 31, "MU": 30, "NL": 18, "NO": 15, "PK": 24, "PL": 28, "PS": 29, "PT": 25,
            "QA": 29, "RO": 24, "RS": 22, "SA": 24, "SC": 31, "SE": 24, "SI": 19, "SK": 24, "SM": 27, "ST": 25,
            "SV": 28, "TL": 23, "TN": 24, "TR": 26, "UA": 29, "VA": 22, "VG": 24, "XK": 20}
COUNTRY = {"AE": "United Arab Emirates", "AT": "Austria", "BE": "Belgium", "BG": "Bulgaria", "CH": "Switzerland",
           "CY": "Cyprus", "CZ": "Czechia", "DE": "Germany", "DK": "Denmark", "EE": "Estonia", "ES": "Spain",
           "FI": "Finland", "FR": "France", "GB": "United Kingdom", "GE": "Georgia", "GR": "Greece", "HR": "Croatia",
           "HU": "Hungary", "IE": "Ireland", "IT": "Italy", "LT": "Lithuania", "LU": "Luxembourg", "LV": "Latvia",
           "MT": "Malta", "NL": "Netherlands", "NO": "Norway", "PK": "Pakistan", "PL": "Poland", "PT": "Portugal",
           "RO": "Romania", "SA": "Saudi Arabia", "SE": "Sweden", "TR": "Türkiye", "UA": "Ukraine", "EG": "Egypt",
           "NG": "Nigeria", "GH": "Ghana", "US": "United States", "CA": "Canada", "IN": "India", "PH": "Philippines",
           "CN": "China", "RU": "Russia", "ZA": "South Africa", "KE": "Kenya", "MY": "Malaysia", "AU": "Australia"}


# ---------------------------------------------------------------- plumbing

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def http(url, headers=None, timeout=12, as_json=True, method="GET", follow=True, raw=False):
    """GET a URL. Returns (status, body, response headers). Raises on network failure."""
    if OFFLINE:
        raise RuntimeError("offline")
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json, */*", **(headers or {})},
                                 method=method)
    opener = urllib.request.build_opener() if follow else urllib.request.build_opener(NoRedirect)
    try:
        with opener.open(req, timeout=timeout) as r:
            body, status, hdrs = r.read(8 << 20), r.status, dict(r.headers)
    except urllib.error.HTTPError as e:
        body, status, hdrs = e.read(1 << 20), e.code, dict(e.headers)
    if raw:
        return status, body, hdrs
    text = body.decode("utf-8", "replace")
    if as_json:
        try:
            return status, json.loads(text), hdrs
        except ValueError:
            return status, None, hdrs
    return status, text, hdrs


def check(name, fn, *args):
    """Run one lookup, record how it went, never raise."""
    if OFFLINE and getattr(fn, "needs_network", True):
        CHECKS.append({"name": name, "status": "skipped", "detail": "offline"})
        return None
    start = time.time()
    try:
        out = fn(*args)
        CHECKS.append({"name": name, "status": "ok", "detail": "", "seconds": round(time.time() - start, 1)})
        return out
    except Exception as exc:  # a failed lookup must not sink the report
        CHECKS.append({"name": name, "status": "error", "detail": f"{type(exc).__name__}: {exc}"[:200],
                       "seconds": round(time.time() - start, 1)})
        return None


def offline_ok(fn):
    fn.needs_network = False
    return fn


def cached_text(name, url, max_age_days=7):
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, name)
    if os.path.exists(path) and time.time() - os.path.getmtime(path) < max_age_days * 86400:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    status, text, _ = http(url, as_json=False, timeout=25)
    if status != 200 or not text:
        if os.path.exists(path):  # stale copy beats nothing
            with open(path, encoding="utf-8", errors="replace") as f:
                return f.read()
        raise RuntimeError(f"HTTP {status}")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return text


def sig(level, text):
    return {"level": level, "text": text}


def fact(label, value):
    return {"label": label, "value": str(value)}


def days_since(dt):
    return (datetime.now(timezone.utc) - dt).days


def parse_date(s):
    if not s:
        return None
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def age_text(dt):
    d = days_since(dt)
    if d < 60:
        return f"{d} days ago"
    if d < 730:
        return f"{d // 30} months ago"
    return f"{d // 365} years ago"


def name_tokens(s):
    return {t for t in re.findall(r"[a-z]+", (s or "").lower()) if len(t) > 1}


def registrable(host):
    host = (host or "").lower().strip(".")
    parts = host.split(".")
    if len(parts) <= 2:
        return host
    return ".".join(parts[-3:]) if ".".join(parts[-2:]) in TWO_LEVEL_TLDS else ".".join(parts[-2:])


def save_image(case_dir, name, url):
    """Keep a profile picture found online so it joins reverse search and cross-case matching."""
    status, body, hdrs = http(url, raw=True, timeout=15)
    if status != 200 or len(body) < 2000 or "image" not in hdrs.get("Content-Type", "image"):
        return ""
    ext = ".png" if body[:4] == b"\x89PNG" else ".jpg"
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", name)[:60] + ext
    with open(os.path.join(case_dir, "images", safe), "wb") as f:
        f.write(body)
    return safe


def rdap_domain(domain):
    status, data, _ = http(f"https://rdap.org/domain/{urllib.parse.quote(domain)}", timeout=15)
    if status == 404:
        return {"missing": True}
    if status != 200 or not isinstance(data, dict):
        raise RuntimeError(f"HTTP {status}")
    out = {}
    for ev in data.get("events", []):
        if ev.get("eventAction") == "registration":
            out["registered"] = parse_date(ev.get("eventDate"))
        elif ev.get("eventAction") == "expiration":
            out["expires"] = parse_date(ev.get("eventDate"))
    for ent in data.get("entities", []):
        if "registrar" in (ent.get("roles") or []):
            for item in (ent.get("vcardArray") or [None, []])[1]:
                if item and item[0] == "fn":
                    out["registrar"] = item[3]
    return out


def dns(name, rtype):
    status, data, _ = http(f"https://dns.google/resolve?name={urllib.parse.quote(name)}&type={rtype}")
    if status != 200 or not isinstance(data, dict):
        raise RuntimeError(f"HTTP {status}")
    return [a.get("data", "") for a in data.get("Answer", []) if a.get("data")]


def ip_info(ip):
    status, data, _ = http(f"https://ipinfo.io/{ip}/json")
    if status != 200 or not isinstance(data, dict):
        raise RuntimeError(f"HTTP {status}")
    return data


def domain_age_signals(domain, info, what="Domain"):
    facts, signals = [], []
    if not info:
        return facts, signals
    if info.get("missing"):
        signals.append(sig("bad", f"{what} {domain} is not registered"))
        return facts, signals
    reg = info.get("registered")
    if reg:
        facts.append(fact("Registered", f"{reg.date()} ({age_text(reg)})"))
        d = days_since(reg)
        if d < 30:
            signals.append(sig("bad", f"{what} was registered {d} days ago"))
        elif d < 180:
            signals.append(sig("warn", f"{what} is only {d // 30 or 1} month(s) old"))
    if info.get("registrar"):
        facts.append(fact("Registrar", info["registrar"]))
    return facts, signals


# ---------------------------------------------------------------- email

def email_checks(case, case_dir):
    addr = (case.get("email") or "").strip().lower()
    if "@" not in addr:
        return None
    domain = addr.split("@")[-1]
    out = {"facts": [], "signals": [], "found_image": ""}
    md5 = hashlib.md5(addr.encode()).hexdigest()

    def gravatar():
        status, _, _ = http(f"https://www.gravatar.com/avatar/{md5}?d=404&s=400", raw=True)
        if status != 200:
            return
        out["facts"].append(fact("Gravatar", "Has a profile picture"))
        out["found_image"] = save_image(case_dir, f"found-gravatar-{md5[:8]}", f"https://www.gravatar.com/avatar/{md5}?s=600&d=404")
        st, prof, _ = http(f"https://www.gravatar.com/{md5}.json")
        entry = ((prof or {}).get("entry") or [{}])[0] if st == 200 and isinstance(prof, dict) else {}
        shown = entry.get("displayName") or (entry.get("name") or {}).get("formatted")
        if shown:
            out["facts"].append(fact("Gravatar name", shown))
            claimed = case.get("name", "")
            if claimed and not name_tokens(shown) & name_tokens(claimed):
                out["signals"].append(sig("warn", f"Gravatar name \"{shown}\" doesn't match the claimed name"))
        if entry.get("currentLocation"):
            out["facts"].append(fact("Gravatar location", entry["currentLocation"]))
        for acct in (entry.get("accounts") or [])[:5]:
            out["facts"].append(fact("Linked " + str(acct.get("shortname", "account")), acct.get("url", "")))

    def disposable():
        text = cached_text("disposable_domains.txt", "https://raw.githubusercontent.com/disposable-email-domains/"
                           "disposable-email-domains/main/disposable_email_blocklist.conf")
        if domain in set(text.split()):
            out["signals"].append(sig("bad", "Disposable / throwaway email provider"))

    def mx():
        if not dns(domain, "MX"):
            out["signals"].append(sig("bad", f"{domain} has no mail servers, so this address can't receive email"))

    def age():
        f, s = domain_age_signals(domain, rdap_domain(domain), "Email domain")
        out["facts"] += f
        out["signals"] += s

    def proton():
        status, text, _ = http("https://api.protonmail.ch/pks/lookup?op=index&search=" + urllib.parse.quote(addr), as_json=False)
        m = re.search(r"^pub:[^:]*:[^:]*:[^:]*:(\d{9,11}):", text or "", re.M)
        if m:
            made = datetime.fromtimestamp(int(m.group(1)), timezone.utc)
            out["facts"].append(fact("Proton address created", f"{made.date()} ({age_text(made)})"))
            if days_since(made) < 60:
                out["signals"].append(sig("warn", f"Proton address was created only {days_since(made)} days ago"))
        elif status == 200 and "info:1:0" in (text or ""):
            out["signals"].append(sig("bad", "Proton says this address does not exist"))

    def forum_spam():
        status, data, _ = http("https://api.stopforumspam.org/api?json&email=" + urllib.parse.quote(addr))
        rec = (data or {}).get("email") or {}
        if rec.get("appears"):
            out["signals"].append(sig("bad", f"Listed on StopForumSpam ({rec.get('frequency', '?')} reports, "
                                             f"last seen {rec.get('lastseen', 'unknown')})"))

    def ipqs():
        status, d, _ = http(f"https://ipqualityscore.com/api/json/email/{os.environ['IPQS_KEY']}/{urllib.parse.quote(addr)}")
        if not (d or {}).get("success"):
            raise RuntimeError((d or {}).get("message", f"HTTP {status}"))
        out["facts"].append(fact("IPQS fraud score", f"{d.get('fraud_score')} / 100"))
        if (d.get("first_seen") or {}).get("human"):
            out["facts"].append(fact("First seen online", d["first_seen"]["human"]))
        if d.get("fraud_score", 0) >= 75 or d.get("recent_abuse"):
            out["signals"].append(sig("bad", "IPQS rates this address as high fraud risk"))
        if d.get("disposable"):
            out["signals"].append(sig("bad", "IPQS: disposable address"))

    jobs = [("Gravatar", gravatar), ("Disposable email list", disposable), ("Email MX records", mx),
            ("StopForumSpam email", forum_spam)]
    if domain not in FREE_MAIL:
        jobs.append(("Email domain age (RDAP)", age))
    if domain in PROTON:
        jobs.append(("Proton key date", proton))
    if os.environ.get("IPQS_KEY"):
        jobs.append(("IPQS email", ipqs))
    run_parallel(jobs)
    return out


def run_parallel(jobs):
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(lambda j: check(j[0], j[1]), jobs))


# ---------------------------------------------------------------- email headers

@offline_ok
def header_checks(case, case_dir):
    path = os.path.join(case_dir, "input", "headers.eml")
    if not os.path.isfile(path):
        return None
    with open(path, "rb") as f:
        msg = email.message_from_binary_file(f, policy=email.policy.default)
    out = {"facts": [], "signals": [], "hops": []}
    frm = email.utils.parseaddr(str(msg.get("From", "")))
    reply = email.utils.parseaddr(str(msg.get("Reply-To", "")))
    rpath = email.utils.parseaddr(str(msg.get("Return-Path", "")))
    if frm[1]:
        out["facts"].append(fact("From", f"{frm[0]} <{frm[1]}>".strip()))
    if reply[1] and reply[1].lower() != frm[1].lower():
        out["facts"].append(fact("Reply-To", reply[1]))
        out["signals"].append(sig("warn", "Replies go to a different address than the sender"))
    if rpath[1] and frm[1] and registrable(rpath[1].split("@")[-1]) != registrable(frm[1].split("@")[-1]):
        out["signals"].append(sig("warn", f"Envelope sender domain ({rpath[1].split('@')[-1]}) differs from the From domain"))
    auth = " ".join(str(v) for v in msg.get_all("Authentication-Results", []))
    for mech in ("spf", "dkim", "dmarc"):
        m = re.search(rf"\b{mech}=(\w+)", auth, re.I)
        if m:
            out["facts"].append(fact(mech.upper(), m.group(1)))
            if m.group(1).lower() in ("fail", "softfail", "permerror"):
                out["signals"].append(sig("bad", f"{mech.upper()} check failed: the sender may be spoofed"))
    if msg.get("Date"):
        try:
            d = email.utils.parsedate_to_datetime(str(msg["Date"]))
            off = d.utcoffset()
            if off is not None:
                hours = off.total_seconds() / 3600
                out["facts"].append(fact("Sender clock", f"UTC{hours:+g} ({d.strftime('%Y-%m-%d %H:%M')})"))
                out["utc_offset"] = hours
        except (TypeError, ValueError):
            pass
    for key in ("X-Mailer", "User-Agent"):
        if msg.get(key):
            out["facts"].append(fact("Mail client", str(msg[key])[:80]))

    ips = []
    xo = re.search(r"\[?(\d{1,3}(?:\.\d{1,3}){3})\]?", str(msg.get("X-Originating-IP", "")))
    if xo:
        ips.append(xo.group(1))
    for rcv in reversed(msg.get_all("Received", [])):  # last header is the first hop
        text = " ".join(str(rcv).split())
        out["hops"].append(text[:220])
        ips += re.findall(r"\[(\d{1,3}(?:\.\d{1,3}){3})\]", text)
    def public(ip):
        try:
            return ipaddress.ip_address(ip).is_global
        except ValueError:
            return False
    origin = next((ip for ip in ips if public(ip)), None)
    if origin:
        out["facts"].append(fact("First public IP", origin))
        out["origin_ip"] = origin
    else:
        out["signals"].append(sig("info", "No sender IP in the headers (Gmail, Outlook and Proton hide it)"))
    return out


def header_geo(headers):
    if not headers or not headers.get("origin_ip"):
        return
    d = ip_info(headers["origin_ip"])
    place = ", ".join(x for x in (d.get("city"), d.get("region"), COUNTRY.get(d.get("country"), d.get("country"))) if x)
    headers["facts"].append(fact("IP location", place or "unknown"))
    if d.get("org"):
        headers["facts"].append(fact("Network", d["org"]))
    headers["signals"].append(sig("info", f"Email entered the internet from {place or 'an unknown place'}. "
                                          "Mail providers and VPNs can mask the real location"))


# ---------------------------------------------------------------- profiles

def profile_checks(case, case_dir):
    profiles = []
    claimed = case.get("name", "")

    def young(created, label):
        if created and days_since(created) < 90:
            return [sig("warn", f"{label} account is only {days_since(created)} days old")]
        return []

    def github(u):
        status, d, _ = http(f"https://api.github.com/users/{urllib.parse.quote(u)}", headers={"Accept": "application/vnd.github+json"})
        if status != 200 or not isinstance(d, dict):
            return
        created = parse_date(d.get("created_at"))
        p = {"handle": u, "platform": "GitHub", "url": d.get("html_url", ""), "facts": [], "signals": young(created, "GitHub")}
        for label, key in (("Name", "name"), ("Location", "location"), ("Bio", "bio"), ("Company", "company"),
                           ("Public repos", "public_repos"), ("Followers", "followers")):
            if d.get(key) not in (None, ""):
                p["facts"].append(fact(label, d[key]))
        if created:
            p["facts"].append(fact("Created", f"{created.date()} ({age_text(created)})"))
        if d.get("name") and claimed and not name_tokens(d["name"]) & name_tokens(claimed):
            p["signals"].append(sig("info", f"Profile name \"{d['name']}\" differs from the claimed name"))
        if d.get("avatar_url"):
            p["image"] = save_image(case_dir, f"found-github-{u}", d["avatar_url"])
        profiles.append(p)

    def reddit(u):
        status, d, _ = http(f"https://www.reddit.com/user/{urllib.parse.quote(u)}/about.json")
        data = (d or {}).get("data") if status == 200 and isinstance(d, dict) else None
        if not data or data.get("is_suspended"):
            if data:
                profiles.append({"handle": u, "platform": "Reddit", "url": f"https://www.reddit.com/user/{u}",
                                 "facts": [], "signals": [sig("warn", "Reddit account is suspended")]})
            return
        created = datetime.fromtimestamp(data.get("created_utc", 0), timezone.utc) if data.get("created_utc") else None
        p = {"handle": u, "platform": "Reddit", "url": f"https://www.reddit.com/user/{u}", "facts": [],
             "signals": young(created, "Reddit")}
        if created:
            p["facts"].append(fact("Created", f"{created.date()} ({age_text(created)})"))
        p["facts"].append(fact("Karma", data.get("total_karma", (data.get("link_karma", 0) + data.get("comment_karma", 0)))))
        profiles.append(p)

    def telegram(u):
        status, html, _ = http(f"https://t.me/{urllib.parse.quote(u)}", as_json=False, headers={"Accept": "text/html"})
        if status != 200 or "tgme_page_title" not in (html or ""):
            return

        def meta(prop):
            m = re.search(rf'<meta property="{prop}" content="([^"]*)"', html)
            return (m.group(1) if m else "").replace("&amp;", "&").replace("&quot;", '"').replace("&#39;", "'")
        p = {"handle": u, "platform": "Telegram", "url": f"https://t.me/{u}", "facts": [], "signals": []}
        if meta("og:title"):
            p["facts"].append(fact("Display name", meta("og:title")))
            if claimed and not name_tokens(meta("og:title")) & name_tokens(claimed):
                p["signals"].append(sig("info", f"Telegram name \"{meta('og:title')}\" differs from the claimed name"))
        desc = meta("og:description")
        if desc and not desc.lower().startswith("you can contact"):
            p["facts"].append(fact("Bio", desc[:200]))
        img = meta("og:image")
        if img and "telegram.org/img" not in img:
            p["image"] = save_image(case_dir, f"found-telegram-{u}", img)
        profiles.append(p)

    jobs = []
    for u in (case.get("usernames") or [])[:4]:
        jobs += [(f"GitHub @{u}", lambda u=u: github(u)), (f"Reddit @{u}", lambda u=u: reddit(u)),
                 (f"Telegram @{u}", lambda u=u: telegram(u))]
    run_parallel(jobs)
    return sorted(profiles, key=lambda p: (p["handle"], p["platform"]))


def wayback_checks(case, links):
    targets = [case["profile_url"]] if case.get("profile_url") else []
    targets += [l["domain"] for l in links if l.get("domain") and l["domain"] not in IP_LOGGERS][:4]
    out = []

    def first_capture(target):
        status, d, _ = http("https://web.archive.org/cdx/search/cdx?output=json&limit=1&fl=timestamp&url="
                            + urllib.parse.quote(target, safe=""), timeout=20)
        if status != 200:
            raise RuntimeError(f"HTTP {status}")
        if isinstance(d, list) and len(d) > 1:
            ts = d[1][0]
            when = datetime.strptime(ts[:8], "%Y%m%d").replace(tzinfo=timezone.utc)
            out.append({"url": target, "first": str(when.date()), "age": age_text(when),
                        "link": f"https://web.archive.org/web/{ts}/{target}"})
        else:
            out.append({"url": target, "first": "", "age": "", "link": ""})
    run_parallel([(f"Wayback {t[:40]}", lambda t=t: first_capture(t)) for t in targets])
    return out


# ---------------------------------------------------------------- story verification

CLAIMS = [
    ("medical", r"doctor|physician|surgeon|nurse|dentist|\bm\.?d\b|anesthesi|pediatric|cardiolog|orthop|psychiatr|pharmacist|therapist|chiropract|medic\b"),
    ("military", r"army|navy|marine corps|\bmarines?\b|air force|soldier|sergeant|military|deployed|peacekeep|special forces|\bgeneral\b|lieutenant|colonel"),
    ("pilot", r"pilot|airline|first officer|aviator"),
    ("oil", r"oil rig|offshore|petroleum|drilling|pipeline|rig worker"),
    ("engineer", r"engineer|architect|contractor|surveyor"),
    ("finance", r"broker|trader|financial advis|investment|wealth manag|hedge fund|crypto|forex|analyst"),
    ("legal", r"lawyer|attorney|solicitor|barrister|judge"),
    ("academic", r"professor|research|scientist|ph\.?d|lecturer|academic"),
    ("business", r"owner|ceo|founder|entrepreneur|business|director|import|export|dealer"),
    ("sea", r"ship|sailor|seaman|vessel|merchant navy|cruise|captain|marine engineer"),
]


def split_name(name):
    parts = [p for p in re.split(r"\s+", (name or "").strip()) if p]
    return (parts[0], parts[-1]) if len(parts) >= 2 else (parts[0] if parts else "", "")


def us_state(location):
    m = re.search(r",\s*([A-Z]{2})\b", location or "")
    return m.group(1) if m else ""


def story_checks(case):
    occupation = (case.get("occupation") or "").lower()
    first, last = split_name(case.get("name", ""))
    kinds = [k for k, rx in CLAIMS if re.search(rx, occupation)]
    out = {"occupation": case.get("occupation", ""), "employer": case.get("employer", ""), "kinds": kinds, "items": []}
    if not occupation:
        return out
    full = case.get("name", "")
    q = urllib.parse.quote_plus

    def item(title, status, detail, results=None, links=None, level="info"):
        out["items"].append({"title": title, "status": status, "detail": detail, "results": results or [],
                             "links": links or [], "level": level})

    def npi():
        params = {"version": "2.1", "first_name": first, "last_name": last, "limit": 10}
        if us_state(case.get("location", "")):
            params["state"] = us_state(case["location"])
        status, d, _ = http("https://npiregistry.cms.hhs.gov/api/?" + urllib.parse.urlencode(params), timeout=20)
        if status != 200 or not isinstance(d, dict):
            raise RuntimeError(f"HTTP {status}")
        res = []
        for r in d.get("results", [])[:8]:
            b = r.get("basic", {})
            tax = next((t for t in r.get("taxonomies", []) if t.get("primary")), (r.get("taxonomies") or [{}])[0])
            addr = next((a for a in r.get("addresses", []) if a.get("address_purpose") == "LOCATION"), (r.get("addresses") or [{}])[0])
            res.append({"label": f"{b.get('first_name', '')} {b.get('last_name', '')} {b.get('credential', '')}".strip(),
                        "sub": " · ".join(x for x in (tax.get("desc"), f"{addr.get('city', '').title()}, {addr.get('state', '')}".strip(", "),
                                                      "since " + b.get("enumeration_date", "")[:4] if b.get("enumeration_date") else "") if x),
                        "url": f"https://npiregistry.cms.hhs.gov/provider-view/{r.get('number')}"})
        where = f" in {params['state']}" if params.get("state") else " in the US"
        if res:
            item("US medical license (NPI Registry)", "found", f"{d.get('result_count', len(res))} provider(s) named {full}{where}. "
                 "Check the specialty and city against what they told you.", res)
        else:
            item("US medical license (NPI Registry)", "not_found", f"No US healthcare provider named {full}{where}. Every US doctor, "
                 "nurse practitioner and dentist who bills insurance has an NPI.", level="warn")

    def orcid():
        status, d, _ = http("https://pub.orcid.org/v3.0/expanded-search/?rows=6&q=" +
                            urllib.parse.quote(f'given-names:"{first}" AND family-name:"{last}"'), timeout=20)
        if status != 200 or not isinstance(d, dict):
            raise RuntimeError(f"HTTP {status}")
        res = [{"label": f"{r.get('given-names', '')} {r.get('family-names', '')}".strip(),
                "sub": ", ".join((r.get("institution-name") or [])[:3]), "url": "https://orcid.org/" + r.get("orcid-id", "")}
               for r in (d.get("expanded-result") or [])[:6]]
        item("Researcher record (ORCID)", "found" if res else "not_found",
             f"{d.get('num-found', len(res))} researcher profile(s) with this name." if res else
             "No ORCID researcher profile with this name. Many real academics have one, but not all.", res)

    def brokercheck():
        status, d, _ = http("https://api.brokercheck.finra.org/search/individual?" + urllib.parse.urlencode(
            {"query": full, "hl": "true", "includePrevious": "true", "nrows": 6, "start": 0, "r": 25, "wt": "json"}), timeout=20)
        if status != 200 or not isinstance(d, dict):
            raise RuntimeError(f"HTTP {status}")
        hits = ((d.get("hits") or {}).get("hits")) or []
        res = []
        for h in hits[:6]:
            s = h.get("_source", {})
            emp = (s.get("ind_current_employments") or [{}])[0]
            res.append({"label": f"{s.get('ind_firstname', '')} {s.get('ind_lastname', '')}".strip().title(),
                        "sub": " · ".join(x for x in (emp.get("firm_name"), emp.get("branch_city"), emp.get("branch_state"), s.get("ind_bc_scope")) if x),
                        "url": f"https://brokercheck.finra.org/individual/summary/{s.get('ind_source_id')}"})
        if res:
            item("US broker / adviser registration (FINRA)", "found", f"{len(res)} registered individual(s) with this name.", res)
        else:
            item("US broker / adviser registration (FINRA)", "not_found", f"No FINRA-registered broker or adviser named {full}. "
                 "Anyone legally selling investments in the US must be registered.", level="warn")

    jobs = []
    can_lookup = bool(first and last)
    if "medical" in kinds:
        if can_lookup:
            jobs.append(("NPI Registry", npi))
        item("Medical claims", "manual", "\"UN doctor\" and \"army surgeon abroad\" are standard scam personas. The UN and the military "
             "never ask partners to pay for leave, flights or medical fees.", links=[
                 {"label": "State medical boards (DocInfo)", "url": "https://www.docinfo.org/"},
                 {"label": "Nurse license lookup (Nursys)", "url": "https://www.nursys.com/LQC/LQCSearch.aspx"}])
    if "military" in kinds:
        item("Military service", "manual", "Service members never need money for leave, satellite phones, or to ship belongings home. "
             "Ask for an email from a .mil address. The SCRA site confirms active duty if you know their date of birth.", links=[
                 {"label": "DMDC SCRA active-duty lookup", "url": "https://scra.dmdc.osd.mil/scra/"},
                 {"label": "Army CID romance scam warning", "url": "https://www.cid.army.mil/Resources/Romance-Scams/"}], level="warn")
    if "pilot" in kinds:
        item("Pilot license", "manual", "Every US pilot is in the public FAA airmen database, searchable by name.", links=[
            {"label": "FAA Airmen Inquiry", "url": "https://amsrvs.registry.faa.gov/airmeninquiry/"}])
    if "oil" in kinds:
        item("Offshore / oil rig work", "manual", "\"Engineer on an oil rig\" is one of the most common romance-scam jobs: it explains "
             "bad connections, no video and sudden equipment or customs fees. Rigs have internet and workers rotate home every few weeks.",
             links=[{"label": "Search the claimed employer", "url": "https://www.google.com/search?q=" + q(f'"{case.get("employer") or full}" offshore')}], level="warn")
    if "engineer" in kinds:
        item("Engineering / contractor license", "manual", "Professional engineers and contractors are licensed by state boards.", links=[
            {"label": "Find the state PE board (NCEES)", "url": "https://ncees.org/state-licensing-boards/"},
            {"label": "Search name + license", "url": "https://www.google.com/search?q=" + q(f'"{full}" professional engineer license')}])
    if "finance" in kinds:
        if can_lookup:
            jobs.append(("FINRA BrokerCheck", brokercheck))
        item("Investment claims", "manual", "If they offer to teach you trading or share an \"insider\" platform, that is pig-butchering. "
             "Check any site they send with --link.", links=[
                 {"label": "SEC adviser search (IAPD)", "url": "https://adviserinfo.sec.gov/search/genericsearch/grid?query=" + q(full)},
                 {"label": "FINRA BrokerCheck", "url": "https://brokercheck.finra.org/search/genericsearch/grid?query=" + q(full)}], level="warn")
    if "legal" in kinds:
        item("Law license", "manual", "Lawyers are listed in their state bar's public directory.", links=[
            {"label": "State bar directories", "url": "https://www.americanbar.org/groups/legal_services/flh-home/flh-lawyer-licensing/"},
            {"label": "Search name + bar", "url": "https://www.google.com/search?q=" + q(f'"{full}" attorney state bar')}])
    if "academic" in kinds:
        if can_lookup:
            jobs.append(("ORCID", orcid))
        item("Academic record", "manual", "Real academics have publications and a university staff page.", links=[
            {"label": "Google Scholar", "url": "https://scholar.google.com/scholar?q=" + q(f'author:"{full}"')}])
    if "business" in kinds or case.get("employer"):
        target = case.get("employer") or full
        item("Company records", "manual", "Real companies are registered, and their officers are listed.", links=[
            {"label": "OpenCorporates companies", "url": "https://opencorporates.com/companies?q=" + q(target)},
            {"label": "OpenCorporates officers", "url": "https://opencorporates.com/officers?q=" + q(full)},
            {"label": "UK Companies House", "url": "https://find-and-update.company-information.service.gov.uk/search?q=" + q(target)},
            {"label": "LinkedIn company search", "url": "https://www.linkedin.com/search/results/companies/?keywords=" + q(target)}])
    if "sea" in kinds:
        item("Ship or vessel", "manual", "Ask for the vessel name, then check where it really is.", links=[
            {"label": "MarineTraffic", "url": "https://www.marinetraffic.com/"}, {"label": "VesselFinder", "url": "https://www.vesselfinder.com/"}])
    if not kinds:
        item("Occupation", "manual", "No automatic registry for this job. Search for them on the employer's site and on LinkedIn.", links=[
            {"label": "Search name + job", "url": "https://www.google.com/search?q=" + q(f'"{full}" {case.get("occupation", "")}')}])
    run_parallel(jobs)
    order = {"found": 0, "not_found": 0, "manual": 1}
    out["items"].sort(key=lambda i: order.get(i["status"], 2))
    return out


# ---------------------------------------------------------------- links

def expand(url):
    """Follow redirects only through known shorteners. Never requests the final site,
    so the sender can't see that the link was opened."""
    hops = [url]
    for _ in range(5):
        host = (urllib.parse.urlsplit(hops[-1]).hostname or "").lower().removeprefix("www.")
        if host not in SHORTENERS:
            break
        status, _, hdrs = http(hops[-1], method="HEAD", follow=False, raw=True)
        loc = hdrs.get("Location") or hdrs.get("location")
        if status not in (301, 302, 303, 307, 308) or not loc:
            break
        hops.append(urllib.parse.urljoin(hops[-1], loc))
    return hops


def link_checks(case):
    results = []
    watch = {}

    def load_lists():
        for name, url in WATCHLISTS:
            try:
                watch[name] = cached_text(re.sub(r"\W+", "_", name) + ".html", url).lower()
            except Exception as exc:
                watch[name] = None
                CHECKS.append({"name": f"Watchlist: {name}", "status": "error", "detail": str(exc)[:160]})

    def one(raw):
        url = raw if re.match(r"^https?://", raw, re.I) else "http://" + raw
        r = {"input": raw, "final": url, "domain": "", "hops": [], "facts": [], "signals": [], "links": []}
        results.append(r)
        host = (urllib.parse.urlsplit(url).hostname or "").lower().removeprefix("www.")
        if registrable(host) in IP_LOGGERS:
            r["domain"] = registrable(host)
            r["signals"].append(sig("bad", "This is an IP-logger link. Opening it shows them your IP address and rough location. Don't click it"))
            return
        if host in SHORTENERS and not OFFLINE:
            try:
                r["hops"] = expand(url)
                r["final"] = r["hops"][-1]
                host = (urllib.parse.urlsplit(r["final"]).hostname or "").lower().removeprefix("www.")
                if len(r["hops"]) > 1:
                    r["signals"].append(sig("info", f"Short link points to {host}"))
                if registrable(host) in IP_LOGGERS:
                    r["signals"].append(sig("bad", "Short link hides an IP-logger. Don't click it"))
            except Exception as exc:
                r["signals"].append(sig("info", f"Could not expand the short link ({type(exc).__name__})"))
        domain = registrable(host)
        r["domain"] = domain
        if re.search(r"xn--", host):
            r["signals"].append(sig("warn", "Domain uses look-alike (punycode) characters"))
        if re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", host):
            r["signals"].append(sig("warn", "Link goes to a bare IP address instead of a named site"))
            return
        r["links"] = [{"label": "urlscan.io", "url": "https://urlscan.io/search/#" + urllib.parse.quote("page.domain:" + domain)},
                      {"label": "VirusTotal", "url": "https://www.virustotal.com/gui/domain/" + domain},
                      {"label": "ScamAdviser", "url": "https://www.scamadviser.com/check-website/" + domain},
                      {"label": "Wayback Machine", "url": "https://web.archive.org/web/*/" + domain}]

        def age():
            f, s = domain_age_signals(domain, rdap_domain(domain), "Site")
            r["facts"] += f
            r["signals"] += s

        def hosting():
            ips = [a for a in dns(host, "A") if re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", a)]
            if not ips:
                r["signals"].append(sig("warn", "Domain doesn't resolve to any server right now"))
                return
            d = ip_info(ips[0])
            r["facts"].append(fact("Hosted", " · ".join(x for x in (COUNTRY.get(d.get("country"), d.get("country")), d.get("org")) if x)))

        def urlscan():
            status, d, _ = http("https://urlscan.io/api/v1/search/?size=3&q=" + urllib.parse.quote("page.domain:" + domain), timeout=20)
            if status != 200 or not isinstance(d, dict):
                raise RuntimeError(f"HTTP {status}")
            total = d.get("total", 0)
            r["facts"].append(fact("urlscan.io scans", total))
            first = (d.get("results") or [{}])[0].get("page", {})
            if first.get("title"):
                r["facts"].append(fact("Page title", first["title"][:90]))
            if total == 0:
                r["signals"].append(sig("info", "Nobody has scanned this site on urlscan.io, which is typical of new or obscure sites"))

        def virustotal():
            status, d, _ = http("https://www.virustotal.com/api/v3/domains/" + domain, headers={"x-apikey": os.environ["VT_API_KEY"]})
            stats = (((d or {}).get("data") or {}).get("attributes") or {}).get("last_analysis_stats") or {}
            if status != 200:
                raise RuntimeError(f"HTTP {status}")
            bad = stats.get("malicious", 0) + stats.get("suspicious", 0)
            r["facts"].append(fact("VirusTotal", f"{bad} of {sum(stats.values()) or '?'} engines flag it"))
            if bad >= 3:
                r["signals"].append(sig("bad", f"{bad} security vendors flag this domain"))
            elif bad:
                r["signals"].append(sig("warn", f"{bad} security vendor(s) flag this domain"))

        jobs = [(f"Domain age {domain}", age), (f"Hosting {domain}", hosting), (f"urlscan {domain}", urlscan)]
        if os.environ.get("VT_API_KEY"):
            jobs.append((f"VirusTotal {domain}", virustotal))
        run_parallel(jobs)
        checked = [n for n, t in watch.items() if t]
        for name in checked:
            if domain and re.search(r"(?<![a-z0-9-])" + re.escape(domain), watch[name]):
                r["signals"].append(sig("bad", f"Listed on the {name}"))
        if checked:
            r["facts"].append(fact("Regulator lists checked", len(checked)))

    links = case.get("links") or []
    if links and not OFFLINE:
        load_lists()
    for raw in links[:12]:
        one(raw)
    return results


# ---------------------------------------------------------------- money

def wallet_checks(case):
    out = []

    def usd(n):
        return f"${n:,.0f}" if isinstance(n, (int, float)) else "?"

    def one(addr):
        addr = addr.strip()
        w = {"address": addr, "chain": "", "facts": [], "signals": [], "links": [
            {"label": "Chainabuse reports", "url": "https://www.chainabuse.com/address/" + addr}]}
        out.append(w)
        if re.fullmatch(r"(bc1[a-z0-9]{20,80}|[13][a-km-zA-HJ-NP-Z1-9]{25,34})", addr):
            w["chain"] = "Bitcoin"
        elif re.fullmatch(r"0x[0-9a-fA-F]{40}", addr):
            w["chain"] = "Ethereum / EVM"
        elif re.fullmatch(r"T[1-9A-HJ-NP-Za-km-z]{33}", addr):
            w["chain"] = "Tron"
        else:
            w["signals"].append(sig("warn", "Not a recognised Bitcoin, Ethereum or Tron address format"))
            return

        def blockchair(chain):
            status, d, _ = http(f"https://api.blockchair.com/{chain}/dashboards/address/{addr}?limit=0", timeout=20)
            if status != 200 or not isinstance(d, dict):
                raise RuntimeError(f"HTTP {status}")
            a = next(iter((d.get("data") or {}).values()), {}).get("address", {})
            txs = a.get("transaction_count") or 0
            w["facts"].append(fact("Transactions", txs))
            if a.get("received_usd") is not None:
                w["facts"].append(fact("Total received", usd(a["received_usd"])))
            if a.get("balance_usd") is not None:
                w["facts"].append(fact("Balance now", usd(a["balance_usd"])))
            first = parse_date((a.get("first_seen_receiving") or "").replace(" ", "T"))
            if first:
                w["facts"].append(fact("First used", f"{first.date()} ({age_text(first)})"))
            if txs == 0:
                w["signals"].append(sig("info", "Wallet has never been used"))
            if txs > 50 and (a.get("balance_usd") or 0) < 0.05 * (a.get("received_usd") or 0):
                w["signals"].append(sig("warn", "Receives many payments and empties quickly: the pattern of a collection wallet"))
            w["links"].append({"label": "Blockchair", "url": f"https://blockchair.com/{chain}/address/{addr}"})

        def tron():
            status, d, _ = http("https://apilist.tronscanapi.com/api/accountv2?address=" + addr, timeout=20)
            if status != 200 or not isinstance(d, dict):
                raise RuntimeError(f"HTTP {status}")
            w["facts"].append(fact("Transactions", d.get("totalTransactionCount", "?")))
            if d.get("date_created"):
                made = datetime.fromtimestamp(d["date_created"] / 1000, timezone.utc)
                w["facts"].append(fact("Created", f"{made.date()} ({age_text(made)})"))
            w["links"].append({"label": "Tronscan", "url": "https://tronscan.org/#/address/" + addr})
            w["signals"].append(sig("info", "Tron (usually USDT) is the most common chain for pig-butchering payments"))

        def chainabuse():
            token = base64.b64encode(f"{os.environ['CHAINABUSE_KEY']}:{os.environ['CHAINABUSE_KEY']}".encode()).decode()
            status, d, _ = http("https://api.chainabuse.com/v0/reports?address=" + addr, headers={"Authorization": "Basic " + token})
            if status != 200:
                raise RuntimeError(f"HTTP {status}")
            n = len(d) if isinstance(d, list) else (d or {}).get("count", 0)
            w["facts"].append(fact("Chainabuse reports", n))
            if n:
                w["signals"].append(sig("bad", f"Reported {n} time(s) on Chainabuse as a scam address"))

        jobs = []
        if w["chain"] == "Bitcoin":
            jobs.append(("Blockchair BTC", lambda: blockchair("bitcoin")))
        elif w["chain"].startswith("Ethereum"):
            jobs.append(("Blockchair ETH", lambda: blockchair("ethereum")))
            w["links"].append({"label": "Etherscan", "url": "https://etherscan.io/address/" + addr})
        else:
            jobs.append(("Tronscan", tron))
        if os.environ.get("CHAINABUSE_KEY"):
            jobs.append(("Chainabuse", chainabuse))
        run_parallel(jobs)
        w["signals"].append(sig("warn", "Crypto payments can't be reversed. A real partner doesn't need you to send crypto"))

    for a in (case.get("wallets") or [])[:8]:
        one(a)
    return out


@offline_ok
def iban_checks(case):
    out = []
    for raw in (case.get("ibans") or [])[:8]:
        iban = re.sub(r"[^A-Za-z0-9]", "", raw).upper()
        cc = iban[:2]
        r = {"iban": " ".join(iban[i:i + 4] for i in range(0, len(iban), 4)), "country": COUNTRY.get(cc, cc), "valid": False, "signals": []}
        out.append(r)
        if cc not in IBAN_LEN:
            r["signals"].append(sig("warn", f"{cc} is not an IBAN country (the US, Canada and most of Africa and Asia don't use IBANs)"))
            continue
        if len(iban) != IBAN_LEN[cc]:
            r["signals"].append(sig("bad", f"Wrong length for {r['country']}: {len(iban)} characters, should be {IBAN_LEN[cc]}"))
            continue
        digits = "".join(str(int(ch, 36)) for ch in iban[4:] + iban[:4])
        r["valid"] = int(digits) % 97 == 1
        if not r["valid"]:
            r["signals"].append(sig("bad", "Checksum fails: this is not a real account number"))
        else:
            r["signals"].append(sig("info", f"Valid format. The account is held in {r['country']}"))
            if case.get("location") and r["country"].lower() not in case["location"].lower():
                r["signals"].append(sig("warn", f"Account country ({r['country']}) may not match where they say they live ({case['location']})"))
    return out


# ---------------------------------------------------------------- documents & MRZ

@offline_ok
def document_checks(case_dir):
    doc_dir = os.path.join(case_dir, "documents")
    files = sorted(f for f in os.listdir(doc_dir) if os.path.isfile(os.path.join(doc_dir, f))) if os.path.isdir(doc_dir) else []
    if not files:
        return []
    meta = {}
    if shutil.which("exiftool"):
        try:
            raw = subprocess.run(["exiftool", "-json", "-a", doc_dir], capture_output=True, text=True, timeout=60).stdout
            meta = {os.path.basename(e.get("SourceFile", "")): e for e in json.loads(raw or "[]")}
        except (OSError, ValueError, subprocess.SubprocessError):
            meta = {}
    with open(os.path.join(case_dir, "case.json"), encoding="utf-8") as f:
        claimed = name_tokens(json.load(f).get("name", ""))
    out = []
    for name in files:
        m = meta.get(name)
        if m is None:  # no exiftool: read the PDF info dictionary directly
            m = {}
            with open(os.path.join(doc_dir, name), "rb") as f:
                blob = f.read(8 << 20)
            for key in ("Producer", "Creator", "Author", "Title", "CreationDate", "ModDate"):
                hit = re.search(rb"/" + key.encode() + rb"\s*\(([^)]{1,200})\)", blob)
                if hit:
                    val = hit.group(1).decode("latin-1")
                    stamp = re.match(r"D:(\d{4})(\d{2})(\d{2})(\d{2})?(\d{2})?", val)
                    if stamp:  # PDF date, e.g. D:20261020101500
                        val = "{}-{}-{} {}:{}".format(*(g or "00" for g in stamp.groups()))
                    m[{"CreationDate": "CreateDate", "ModDate": "ModifyDate"}.get(key, key)] = val
        d = {"file": name, "facts": [], "signals": []}
        for label, keys in (("Author", ("Author", "Creator", "Artist")), ("Made with", ("CreatorTool", "Creator", "Software")),
                            ("PDF producer", ("Producer",)), ("Title", ("Title",)), ("Created", ("CreateDate", "DateTimeOriginal")),
                            ("Modified", ("ModifyDate", "MetadataDate"))):
            val = next((str(m[k]) for k in keys if m.get(k)), "")
            if val and not any(f["value"] == val for f in d["facts"]):
                d["facts"].append(fact(label, val[:120]))
        tools = " ".join(str(m.get(k, "")) for k in ("CreatorTool", "Creator", "Producer", "Software", "HistorySoftwareAgent")).lower()
        hit = next((e for e in DOC_EDITORS if e in tools), None)
        if hit:
            d["signals"].append(sig("bad", f"Made or edited with {hit.title()}. Banks, courts and governments don't produce documents this way"))
        created, modified = str(m.get("CreateDate", ""))[:16], str(m.get("ModifyDate", ""))[:16]
        if created and modified and created != modified:
            d["signals"].append(sig("warn", f"Modified after it was created ({created} → {modified})"))
        author = next((str(m[k]) for k in ("Author", "Artist") if m.get(k)), "")
        if author and claimed and not name_tokens(author) & claimed:
            d["signals"].append(sig("info", f"Document author is \"{author}\""))
        if not d["facts"]:
            d["signals"].append(sig("info", "No metadata (stripped, or a plain scan / screenshot)"))
        out.append(d)
    return out


def mrz_digit(s):
    total = 0
    for i, ch in enumerate(s):
        v = 0 if ch == "<" else int(ch) if ch.isdigit() else ord(ch) - 55
        total += v * (7, 3, 1)[i % 3]
    return str(total % 10)


@offline_ok
def mrz_checks(case):
    raw = re.sub(r"[^A-Z0-9<]", "", (case.get("mrz") or "").upper().replace("|", "").replace("«", "<"))
    if not raw:
        return None
    out = {"type": "", "fields": [], "signals": [], "valid": False}
    checks = []
    if len(raw) == 88:
        l1, l2 = raw[:44], raw[44:]
        out["type"] = "Passport (TD3)"
        names, issuer = l1[5:], l1[2:5]
        number, dob, sex, expiry, nationality = l2[0:9], l2[13:19], l2[20], l2[21:27], l2[10:13]
        checks = [("Document number", number, l2[9]), ("Date of birth", dob, l2[19]), ("Expiry date", expiry, l2[27]),
                  ("Overall", l2[0:10] + l2[13:20] + l2[21:43], l2[43])]
        if l2[28:42].strip("<"):
            checks.insert(3, ("Personal number", l2[28:42], l2[42]))
    elif len(raw) == 90:
        l1, l2, l3 = raw[:30], raw[30:60], raw[60:]
        out["type"] = "ID card (TD1)"
        names, issuer = l3, l1[2:5]
        number, dob, sex, expiry, nationality = l1[5:14], l2[0:6], l2[7], l2[8:14], l2[15:18]
        checks = [("Document number", number, l1[14]), ("Date of birth", dob, l2[6]), ("Expiry date", expiry, l2[14]),
                  ("Overall", l1[5:30] + l2[0:7] + l2[8:15] + l2[18:29], l2[29])]
    else:
        out["signals"].append(sig("warn", f"MRZ has {len(raw)} characters. A passport has 2 lines of 44 and an ID card 3 lines of 30. "
                                          "Retype it exactly, using < for the filler arrows"))
        return out
    surname, _, given = names.partition("<<")
    holder = f"{given.replace('<', ' ').strip()} {surname.replace('<', ' ').strip()}".strip().title()

    def ymd(s, future):
        if not s.isdigit():
            return s
        yy = int(s[:2])
        year = (2000 + yy) if (future or yy <= datetime.now().year % 100) else 1900 + yy
        return f"{year}-{s[2:4]}-{s[4:6]}"
    out["fields"] = [fact("Name", holder), fact("Issuing state", issuer.replace("<", "")), fact("Nationality", nationality.replace("<", "")),
                     fact("Document no.", number.replace("<", "")), fact("Born", ymd(dob, False)), fact("Sex", sex), fact("Expires", ymd(expiry, True))]
    failed = [label for label, data, digit in checks if mrz_digit(data) != digit]
    out["valid"] = not failed
    if failed:
        out["signals"].append(sig("bad", "Check digit fails for: " + ", ".join(failed) + ". Real passports never fail this. "
                                         "Either it was mistyped or the document is fake"))
    else:
        out["signals"].append(sig("info", "All check digits are correct. This rules out a crude fake, not a stolen or copied real passport"))
    claimed = name_tokens(case.get("name", ""))
    if claimed and not claimed & name_tokens(holder):
        out["signals"].append(sig("bad", f"Name on the document ({holder}) doesn't match the claimed name"))
    exp = ymd(expiry, True)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", exp) and exp < datetime.now().strftime("%Y-%m-%d"):
        out["signals"].append(sig("warn", f"Document expired on {exp}"))
    out["signals"].append(sig("info", "Scammers send passport photos stolen from other victims. Reverse-search the photo page too"))
    return out


# ---------------------------------------------------------------- phone

def phone_checks(case):
    raw = case.get("phone") or ""
    if not raw or not os.environ.get("IPQS_KEY"):
        return None
    out = {"facts": [], "signals": []}

    def ipqs():
        number = re.sub(r"[^0-9+]", "", raw)
        status, d, _ = http(f"https://ipqualityscore.com/api/json/phone/{os.environ['IPQS_KEY']}/{urllib.parse.quote(number)}"
                            f"?country[]={case.get('region', 'US')}")
        if not (d or {}).get("success"):
            raise RuntimeError((d or {}).get("message", f"HTTP {status}"))
        out["facts"].append(fact("IPQS fraud score", f"{d.get('fraud_score')} / 100"))
        for label, key in (("IPQS line type", "line_type"), ("IPQS carrier", "carrier"), ("Registered name", "name")):
            if d.get(key) and d[key] != "N/A":
                out["facts"].append(fact(label, d[key]))
        if d.get("fraud_score", 0) >= 75 or d.get("recent_abuse"):
            out["signals"].append(sig("bad", "IPQS rates this number as high fraud risk"))
        if d.get("VOIP"):
            out["signals"].append(sig("warn", "IPQS: VoIP number"))
            out["voip"] = True
    check("IPQS phone", ipqs)
    return out


# ---------------------------------------------------------------- main

def main():
    global OFFLINE
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    OFFLINE = "--offline" in sys.argv
    if len(args) != 1:
        sys.exit(__doc__)
    case_dir = os.path.abspath(args[0])
    with open(os.path.join(case_dir, "case.json"), encoding="utf-8") as f:
        case = json.load(f)
    if case.get("username") and case["username"] not in case.setdefault("usernames", []):
        case["usernames"].insert(0, case["username"])
    os.makedirs(os.path.join(case_dir, "images"), exist_ok=True)
    os.makedirs(os.path.join(case_dir, "results"), exist_ok=True)

    headers = check("Email headers", header_checks, case, case_dir)
    if headers:
        check("Email origin IP", header_geo, headers)
    links = check("Links", offline_ok(link_checks), case) or []
    out = {
        "generated": datetime.now().astimezone().isoformat(timespec="seconds"),
        "offline": OFFLINE,
        "email": None if OFFLINE else email_checks(case, case_dir),
        "headers": headers,
        "phone": None if OFFLINE else phone_checks(case),
        "profiles": [] if OFFLINE else profile_checks(case, case_dir),
        "story": check("Story", offline_ok(story_checks), case),
        "links": links,
        "wayback": [] if OFFLINE else wayback_checks(case, links),
        "wallets": check("Wallets", offline_ok(wallet_checks), case) or [],
        "ibans": check("IBAN", iban_checks, case) or [],
        "documents": check("Documents", document_checks, case_dir) or [],
        "mrz": check("MRZ", mrz_checks, case),
    }
    # Wrapper entries only matter when they fail; the per-lookup entries carry the detail.
    wrappers = {"Links", "Story", "Wallets", "IBAN", "Documents", "MRZ", "Email headers"}
    out["checks"] = [c for c in CHECKS if not (c["name"] in wrappers and c["status"] == "ok")]
    with open(os.path.join(case_dir, "results", "enrich.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, default=str)
    bad = sum(1 for c in out["checks"] if c["status"] == "error")
    print(f"  {len(out['checks'])} lookup(s), {bad} failed" + (" (offline mode)" if OFFLINE else ""))


if __name__ == "__main__":
    main()
