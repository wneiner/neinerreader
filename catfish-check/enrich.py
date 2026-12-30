#!/usr/bin/env python3
"""Extra checks for a catfish-check case: email, profile intel, story verification,
links, crypto wallets, IBANs, documents, passport MRZ lines and email headers.

Usage: enrich.py CASE_DIR [--offline]

Writes results/enrich.json. Only the Python standard library is required. Every
network lookup is optional: a failure is recorded in the run list and the rest
carries on. --offline runs only the checks that need no network.

Findings are leads, not verdicts. Each signal has a level (info / warn / bad) and
the wording says what was observed, not what it proves.

Optional API keys (environment): IPQS_KEY, VT_API_KEY, CHAINABUSE_KEY.
"""

import base64
import email
import email.policy
import email.utils
import hashlib
import html as html_lib
import http.client as http_client
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import aliases
import chat
import clues
import coins
import money
import onpage
import records
import sites
import sources
import traces
import warned
from common import (IBAN_LEN, IP_LOGGERS, MAJOR_SITES, SHARED_SITES, SHORTENERS, clean_person_name, country_name, country_of, fold, host_of, load_case, looks_like_name, names_match, plural, registry_spelling, sha256,
                    tidy_link, true_iban, us_state, the_country, write_atomic)

UA = "Mozilla/5.0 (compatible; catfish-check/3.0; personal safety research)"
CACHE = os.path.join(os.environ.get("CATFISH_TOOLS", os.path.expanduser("~/.local/share/catfish-check")), "cache")
CACHE_HOURS = 24
PROTON_REAL = 730   # days. For addresses that don't exist, Proton makes up a key up to about 15 months old
# Lookups whose answers barely change within a day; cached so reruns are fast.
CACHED_HOSTS = ("rdap.org", "dns.google", "ipinfo.io", "urlscan.io", "api.blockchair.com", "api.trongrid.io", "mempool.space",
                "web.archive.org", "npiregistry.cms.hhs.gov", "pub.orcid.org", "api.brokercheck.finra.org")
OFFLINE = False
CHECKS = []  # run list shown in the dashboard: {name, status, detail}
LIMITS = []  # what was left unchecked because there was too much of it
SAVED = {"dir": "", "used": set()}   # answers kept with the case, for when a site doesn't answer next time
_turn = threading.local()   # .saved_on: the date of a saved answer used by the check running in this thread
MAX_LINKS, MAX_WALLETS, MAX_HANDLES = 12, 8, 8
_net = {"answered": False, "failed": {}, "lock": threading.Lock()}
NET_FAIL_LIMIT = 4  # different hosts that must fail, with none answering, before we suspect the connection itself
HOST_FAIL_LIMIT = 2  # failures before we give up on one host
PROBES = ("https://dns.google/", "https://example.com/", "https://raw.githubusercontent.com/")

FREE_MAIL = {"gmail.com", "googlemail.com", "yahoo.com", "ymail.com", "outlook.com", "hotmail.com", "live.com",
             "msn.com", "icloud.com", "me.com", "aol.com", "proton.me", "protonmail.com", "pm.me", "gmx.com",
             "gmx.net", "mail.com", "yandex.com", "yandex.ru", "zoho.com", "tutanota.com", "tuta.io"}
PROTON = {"proton.me", "protonmail.com", "pm.me", "protonmail.ch"}
# Hosts where each customer gets a subdomain, so the subdomain is the "site".
HOSTED = {"zendesk.com", "freshdesk.com", "intercom.help", "gitbook.io", "notion.site", "substack.com", "bigcartel.com", "square.site", "teachable.com",
          "blogspot.com", "wordpress.com", "wixsite.com", "weebly.com", "github.io", "netlify.app", "vercel.app",
          "web.app", "firebaseapp.com", "pages.dev", "herokuapp.com", "godaddysites.com", "square.site", "carrd.co",
          "webflow.io", "myshopify.com", "sites.google.com", "notion.site", "glitch.me", "repl.co", "onrender.com",
          "workers.dev", "r2.dev", "ngrok-free.app", "ngrok.io", "ngrok.app", "trycloudflare.com", "duckdns.org", "azurewebsites.net", "azurestaticapps.net", "windows.net", "cloudfront.net", "framer.app", "framer.website", "lovable.app",
          "surge.sh", "no-ip.org", "ddns.net", "fly.dev", "up.railway.app", "replit.app", "replit.dev", "bubbleapps.io", "wixstudio.com", "webnode.page", "mystrikingly.com", "softr.app", "typedream.app", "bitballoon.com", "s3.amazonaws.com", "gitlab.io", "blogspot.co.uk", "blogspot.de"}
OPEN_ENDINGS = {"me.uk", "org.uk", "uk.com", "us.com", "eu.com", "co.com", "de.com", "gb.net", "eu.org", "my.id", "web.id", "biz.id", "in.net", "com.co", "za.com", "ru.com", "sa.com", "br.com", "cn.com", "jpn.com"}   # sold like an ending of their own
SECOND_LEVEL = {"co", "com", "net", "org", "ac", "gov", "edu", "or", "ne", "go", "gob", "mil", "nom", "sch", "ltd", "plc"}
MAIL_RELAYS = re.compile(r"google\.com|googlemail\.com|outlook\.com|protection\.outlook|hotmail\.com|yahoo\.com|yahoodns|"
                         r"icloud\.com|apple\.com|amazonses\.com|protonmail|proton\.me|sendgrid|mailgun|mailchimp|zoho\.|"
                         r"messagingengine|fastmail|secureserver\.net|gmx\.|\bme\.com|\.me\.com|\[17\.\d+\.\d+\.\d+\]|web\.de|kundenserver|mail\.ru|yandex|qq\.com|163\.com|mimecast|pphosted|"
                         r"\b(?:smtp|asmtp|mail|mailout|mout|mx|mta|omta|resqmta|resomta|relay|outbound)[\w-]*\.(?:[\w-]+\.)*(?:t-online\.de|orange\.fr|wanadoo\.fr|free\.fr|laposte\.net|libero\.it|comcast\.net|btinternet\.com|sky\.com|virginmedia\.com|telenet\.be|ziggo\.nl|kpnmail\.nl|bluewin\.ch|seznam\.cz|wp\.pl|onet\.pl|cox\.net|charter\.net|verizon\.net|att\.net|rogers\.com|bigpond\.com)", re.I)
# Names that servers have and people's own connections don't, and the words for "this person signed in to send it"
SERVER_NAME = re.compile(r"smtp|mail|relay|sender|server|filter|gateway|^(?:mx|mta|mout|out|srv|vps|web|mo|post)\d*(?:-|$)", re.I)
SIGNED_IN = re.compile(r"\bwith (?:e?smtps?a|http\w*|asmtp)\b|via http|authenticated|\bauth=", re.I)
HOME_LINE = re.compile(r"\d{1,3}[-.]\d{1,3}[-.]\d{1,3}(?!\d)|(?:^|[.-])(?:dsl|adsl|cable|dyn|dynamic|pool|dhcp|broadband|mobile)", re.I)   # c-73-1-2-3.hsd1.tx.comcast.net


def server_name(text, own=""):
    """"server", "home" or "" for the computer that a line of an email's trail names."""
    kind = ""
    for host in re.findall(r"[\w.-]{4,255}", text[:1000]):
        host = host.lower().strip(".")
        if "." not in host or host == "smtpclient.apple" or not re.search(r"\.[a-z]{2,}$", host):   # what an iPhone calls itself, and bare numbers
            continue
        if any(SERVER_NAME.search(x) for x in host.split(".")[:-1]) or own and (host == own or host.endswith("." + own)):
            return "server"
        kind = "home" if HOME_LINE.search(host) else kind
    return kind


# Regulator pages listing unregistered or scam "investment" sites.
WATCHLISTS = [
    ("California DFPI Crypto Scam Tracker", "https://dfpi.ca.gov/consumers/crypto/crypto-scam-tracker/"),
    ("CFTC RED list", "https://www.cftc.gov/LearnAndProtect/Resources/Check/redlist.htm?items_per_page=All"),
    ("SEC PAUSE list", ""),   # read from a copy, see traces.sec_list
]
WATCHLIST_MIN = 50   # fewer entries than this means the page wasn't read properly
OFFICIAL_PAPER = re.compile(r"\b(?:bank\w*|statement|court|judge|ministry|embassy|consulate|customs|police|army|military|federal|government|pay ?slip|salary|payroll|passport|visa|identity card|licen[cs]e|certificate|insurance|hospital|contract|loan|lottery|inheritance|united nations|irs|hmrc)\b", re.I)
DOC_EDITORS = ("photoshop", "illustrator", "canva", "gimp", "ilovepdf", "smallpdf", "sejda", "pdfescape",
               "pixelmator", "affinity", "inkscape", "pdffiller", "dochub", "online2pdf")
THIRD_PARTY = "This may be an unrelated person, or someone whose details were stolen. Don't contact them"


# ---------------------------------------------------------------- plumbing

class Offline(RuntimeError):
    """Nothing was asked, because there is no connection or --offline was given."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _cache_path(url):
    return os.path.join(CACHE, "http", hashlib.sha256(url.encode()).hexdigest()[:32] + ".json")


def _open(req, timeout, follow=True, limit=8 << 20):
    opener = urllib.request.build_opener() if follow else urllib.request.build_opener(NoRedirect)
    try:
        with opener.open(req, timeout=timeout) as r:
            body = r.read(limit)
            whole = str(r.headers.get("Content-Length") or "")
            if whole.isdigit() and len(body) < min(int(whole), limit) and req.get_method() != "HEAD":   # Python says nothing about this
                raise ConnectionError(f"the answer was cut off after {len(body):,} of {int(whole):,} bytes")
            return unpacked(body, r.headers, limit), r.status, dict(r.headers)
    except urllib.error.HTTPError as e:
        return unpacked(e.read(1 << 20), e.headers, 1 << 20), e.code, dict(e.headers)


def unpacked(body, headers, limit):
    """Some services send a compressed answer although nobody asked for one."""
    if str(headers.get("Content-Encoding", "")).lower() != "gzip":
        return body
    try:
        return zlib.decompressobj(31).decompress(body, limit)
    except zlib.error:
        return body


def internet_down():
    """True only if none of a few dependable sites answers. A handful of blocked hosts is not an outage."""
    for url in PROBES:
        try:
            _open(urllib.request.Request(url, headers={"User-Agent": UA}), 5)
            return False
        except OSError:
            continue
    return True


def answered(status, *ok):
    """Raise unless the service gave a real answer. A refusal (403, 429, 5xx) is "couldn't check", not "nothing found"."""
    if status not in (ok or (200, 404)):
        raise RuntimeError("the service refused the request (HTTP 429, too many requests)" if status == 429
                           else f"the service didn't give an answer (HTTP {status})")


PACE = {"wa.me": 0.5, "api.trongrid.io": 1.0, "tranco-list.eu": 1.1, "www.scamhatersunited.com": 0.5, "lyzem.com": 0.5, "api.mainnet-beta.solana.com": 1.0, "nominatim.openstreetmap.org": 1.1}   # seconds between questions, for services that ask for it
_pace = {"lock": threading.Lock(), "next": {}}


def wait_turn(host):
    if host in PACE:
        with _pace["lock"]:
            at = max(time.time(), _pace["next"].get(host, 0))
            _pace["next"][host] = at + PACE[host]
        time.sleep(max(0, at - time.time()))


def http(url, headers=None, timeout=12, as_json=True, method="GET", follow=True, raw=False, data=None):
    """GET a URL. Returns (status, body, response headers). Raises on network failure.
    A host that keeps failing is skipped, and if the whole connection is down everything stops,
    so a dead network costs seconds, not minutes."""
    global OFFLINE
    if OFFLINE:
        raise Offline("offline")
    host = urllib.parse.urlsplit(url).hostname or ""
    cacheable = as_json and not raw and method == "GET" and host in CACHED_HOSTS
    path = _cache_path(url) if cacheable else ""
    if cacheable:
        try:
            if time.time() - os.path.getmtime(path) < CACHE_HOURS * 3600:
                with open(path, encoding="utf-8") as f:
                    c = json.load(f)
                return c["status"], c["body"], {}
        except (OSError, ValueError, KeyError):
            pass
    if _net["failed"].get(host, 0) >= HOST_FAIL_LIMIT:
        raise RuntimeError(f"{host} isn't responding")
    wait_turn(host)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json, */*", **(headers or {})},
                                 data=data.encode() if data else None, method=method)
    try:
        body, status, hdrs = _open(req, timeout, follow)
        if status == 429 and host in PACE:   # asked too fast after all: once more, slowly
            time.sleep(3)
            body, status, hdrs = _open(req, timeout, follow)
    except OSError:  # URLError, timeouts and connection errors
        with _net["lock"]:
            _net["failed"][host] = _net["failed"].get(host, 0) + 1
            if not _net["answered"] and len(_net["failed"]) >= NET_FAIL_LIMIT:
                if internet_down():
                    OFFLINE = True
                else:
                    _net["answered"] = True
        raise
    _net["answered"] = True
    if raw:
        return status, body, hdrs
    text = body.decode("utf-8", "replace")
    if not as_json:
        return status, text, hdrs
    try:
        data = json.loads(text)
    except ValueError:
        return status, None, hdrs
    if cacheable and status in (200, 404) and real_answer(url, (status, data)):
        try:
            os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
            write_atomic(path, json.dumps({"status": status, "body": data}))
        except OSError:
            pass
    return status, data, hdrs


NOT_THE_PAGE = re.compile(r"<title[^>]*>\s*(?:just a moment|attention required|access denied|access to this page|are you (?:a )?(?:human|robot)|verify(?:ing)? (?:that )?you|human verification|security (?:check|verification)|robot check|(?:re)?captcha|"
                          r"pardon our interruption|before you continue|checking your browser|request (?:blocked|rejected)|too many requests|service unavailable|ddos|log ?in\b|sign ?in\b|sign ?up\b)[^<]{0,60}</title>", re.I)
NO_SUCH = re.compile(r"not[ _-]?found|no such|n[o']t exist|unknown (?:user|account|name|address)|no (?:user|account|result|record|match)|invalid (?:user|name|handle)|never", re.I)


def refusal(body):
    """True for an answer that is only an error message, sent as if all was well: {"error": "rate limit exceeded"}."""
    if not isinstance(body, dict):
        return False
    says = next((v for k, v in body.items() if str(k).lower() in ("error", "errors", "errormessage", "error_message", "message", "fault") and v and not isinstance(v, bool)), None)
    if says is None:
        return False
    rest = {k: v for k, v in body.items() if str(k).lower() not in ("error", "errors", "errormessage", "error_message", "message", "fault", "status", "statuscode", "code", "errorcode", "success", "ok", "timestamp", "path", "requestid", "request_id") and v not in (None, [], {}, "", 0, False)}
    return not rest and not re.fullmatch(r"\W*(?:ok|success\w*|done|fine)\W*", str(says), re.I) and not NO_SUCH.search(json.dumps(says) if not isinstance(says, str) else says)


def real_answer(url, got, as_json=True, raw=False, also=(), empty_ok=False):
    """False for refusals, server errors and pages that aren't an answer at all, like a "prove you're human" page."""
    status, body = got[0], got[1]
    if status not in (200, 301, 302, 303, 307, 308, 404, *also):
        return False
    if raw or status == 404:
        return True
    if not as_json:
        return not (status == 200 and isinstance(body, str) and NOT_THE_PAGE.search((body or "")[:20_000]))
    if body is None:
        return empty_ok
    if isinstance(body, dict):
        if refusal(body) or url.startswith("https://api.blockchair.com/") and not body.get("data"):
            return False
        if (body.get("success") in (False, 0) and "success" in body and "not found" not in str(body.get("error", "")).lower()) or body.get("Errors") or (url.startswith("https://dns.google/") and body.get("Status", 0) not in (0, 3)):
            return False
    return True


def look(url, headers=None, timeout=12, as_json=True, method="GET", follow=True, raw=False, also=(), empty_ok=False, pick=None, data=None):
    """http(), plus a memory. also: other status codes that are an answer. pick: takes the part that matters out of a big page.
     Every real answer is kept with the case. If a site refuses, breaks or can't be reached next time,
    the kept answer is used, so findings don't vanish because a check was run again on a bad day. check() notes its date."""
    path = ""
    if SAVED["dir"]:
        path = os.path.join(SAVED["dir"], hashlib.sha256(f"{method} {url}{' ' + data if data else ''}".encode()).hexdigest()[:32] + ".json")
        SAVED["used"].add(os.path.basename(path))
    got = problem = None
    try:
        if OFFLINE:
            raise Offline("offline")
        got = http(url, headers=headers, timeout=timeout, as_json=as_json, method=method, follow=follow, raw=raw, **({"data": data} if data else {}))
    except Exception as exc:
        problem = exc
    if got is not None and pick and got[0] == 200 and not (isinstance(got[1], str) and NOT_THE_PAGE.search(got[1][:20_000])):
        got = got[0], pick(got[1] or ""), got[2]
    if got is not None and real_answer(url, got, as_json, raw, also, empty_ok):
        if path:
            hdrs = {k: v for k, v in (got[2] or {}).items() if k.lower() in ("location", "content-type")}
            try:
                write_atomic(path, json.dumps({"on": datetime.now().date().isoformat(), "status": got[0], "body": None if raw else got[1], "headers": hdrs}))
            except (OSError, TypeError, ValueError):
                pass
        return got
    try:
        with open(path, encoding="utf-8") as f:
            old = json.load(f)
        kept = old["status"], b"" if raw else old["body"], old["headers"]
        _turn.saved_on = min(filter(None, (getattr(_turn, "saved_on", ""), old["on"])))
        return kept
    except (OSError, ValueError, KeyError, TypeError):
        pass
    if problem:
        raise problem
    if got[0] == 200:   # a page came, but not the answer
        raise RuntimeError("the service sent something else than an answer")
    return got


def check(name, fn, *args):
    """Run one lookup, record how it went, never raise."""
    start = time.time()
    _turn.saved_on = ""
    try:
        out = fn(*args)
        saved = getattr(_turn, "saved_on", "") if getattr(fn, "needs_network", True) else ""
        CHECKS.append({"name": name, "status": "saved" if saved else "ok", "detail": f"No answer this time, so this is the one from {saved}" if saved else "",
                       "seconds": round(time.time() - start, 1)})
        return out
    except Offline:
        CHECKS.append({"name": name, "status": "skipped", "detail": "offline or network unreachable"})
        return None
    except Exception as exc:  # a failed lookup must not sink the report
        CHECKS.append({"name": name, "status": "error", "detail": f"{type(exc).__name__}: {exc}"[:200],
                       "seconds": round(time.time() - start, 1)})
        return None


def offline_ok(fn):
    fn.needs_network = False
    return fn


def run_parallel(jobs, workers=6):
    if not jobs:
        return
    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(lambda j: check(j[0], j[1]), jobs))


def cached_text(name, url, max_age_days=7, good=lambda text: True):
    """A list that changes slowly, kept for a week. Only a page that passes good() replaces the copy we have."""
    os.makedirs(CACHE, mode=0o700, exist_ok=True)
    path = os.path.join(CACHE, name)
    if os.path.exists(path) and time.time() - os.path.getmtime(path) < max_age_days * 86400:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    try:
        if OFFLINE:
            raise Offline("offline")
        status, text, _ = http(url, as_json=False, timeout=15)
        if status != 200 or not text:
            raise RuntimeError(f"HTTP {status}")
        if not good(text):
            raise RuntimeError("the list has a new layout, so it wasn't used")
    except Exception:
        if os.path.exists(path):  # stale copy beats nothing
            with open(path, encoding="utf-8", errors="replace") as f:
                return f.read()
        raise
    write_atomic(path, text)
    return text


def sig(level, text, tag=None):
    s = {"level": level, "text": text}
    if tag:
        s["tag"] = tag
    return s


def settle(o):
    """Put findings in a fixed order, most serious first. They come from lookups running side by side, so they arrive in any order."""
    o["signals"].sort(key=lambda s: ({"bad": 0, "warn": 1}.get(s["level"], 2), s["text"]))
    o["facts"].sort(key=lambda f: f["label"])
    return o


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
    d = max(0, days_since(dt))
    if d < 60:
        return f"{plural(d, 'day')} ago"
    if d < 730:
        return f"{plural(d // 30, 'month')} ago"
    return f"{plural(d // 365, 'year')} ago"


def iso_day(dt):
    return dt.date().isoformat() if dt else ""


def registrable(host):
    """The part of a host that someone registered: shop.example.co.uk -> example.co.uk, a.blogspot.com stays whole."""
    host = (host or "").lower().strip(".")
    parts = host.split(".")
    if len(parts) <= 2 or re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", host):
        return host
    for n in (3, 2):
        if ".".join(parts[-n:]) in HOSTED and len(parts) > n:
            return ".".join(parts[-(n + 1):])
    if len(parts[-1]) == 2 and parts[-2] in SECOND_LEVEL or ".".join(parts[-2:]) in OPEN_ENDINGS:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def save_image(case_dir, name, url):
    """Keep a profile picture found online so it joins reverse search and cross-case matching."""
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", name)[:60]
    have = next((stem + e for e in (".jpg", ".png") if os.path.isfile(os.path.join(case_dir, "images", stem + e))), "")
    try:
        status, body, hdrs = look(url, raw=True, timeout=15)
    except (OSError, RuntimeError, ValueError, http_client.HTTPException):   # losing the picture mustn't lose the profile it belongs to
        return have
    if status != 200 or len(body) < 2000 or "image" not in hdrs.get("Content-Type", "image"):
        return have
    safe = stem + (".png" if body[:4] == b"\x89PNG" else ".jpg")
    if os.path.exists(os.path.join(case_dir, "images", safe)) and safe not in saved_pictures(case_dir):   # not one that was downloaded here
        return have
    try:
        with open(os.path.join(case_dir, "images", safe), "wb") as f:
            f.write(body)
    except OSError:
        return have
    try:
        with _net["lock"]:   # noted, so that only pictures saved here are ever removed again
            write_atomic(os.path.join(case_dir, "results", ".found.json"), json.dumps(sorted(saved_pictures(case_dir) | {safe})))
    except OSError:
        pass
    return safe


def saved_pictures(case_dir):
    try:
        with open(os.path.join(case_dir, "results", ".found.json"), encoding="utf-8") as f:
            names = json.load(f)
        return {n for n in names if isinstance(n, str)} if isinstance(names, list) else set()
    except (OSError, ValueError):
        return set()


def drop_old_pictures(case_dir, case):
    """Remove profile pictures of a username or email that has since been taken out of the case: they show somebody else."""
    addr = (case.get("email") or "").strip().lower()
    names = [re.sub(r"[^A-Za-z0-9._-]+", "_", u) for u in case.get("usernames") or []] + ([hashlib.md5(addr.encode()).hexdigest()[:8]] if addr else []) + ([re.sub(r"\D", "", sources.e164(case))] if sources.e164(case) else [])
    for f in saved_pictures(case_dir):
        path = os.path.join(case_dir, "images", os.path.basename(f))
        stem = os.path.splitext(f)[0]
        if not any(stem == (re.match(r"found-[a-z0-9]+-", stem) or [""])[0] + n[:60] or (len(stem) == 60 and n.startswith(re.sub(r"^found-[a-z0-9]+-", "", stem))) for n in names) and os.path.isfile(path):
            os.remove(path)


def rdap_domain(domain):
    status, data, ending = 0, None, domain.rsplit(".", 1)[-1]
    if ending in ("com", "net"):   # straight to the registry, which is quicker and never busy
        try:
            status, data, _ = look(f"https://rdap.verisign.com/{ending}/v1/domain/{urllib.parse.quote(domain)}")
        except Exception:   # also when offline: the other service's answer may have been kept
            status = 0
    if status not in (200, 404):
        status, data, _ = look(f"https://rdap.org/domain/{urllib.parse.quote(domain)}", timeout=15)
    if status == 404:
        return {"unknown": True}  # not every domain ending publishes registration data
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
            for who in ent.get("entities") or []:   # who takes complaints there
                if isinstance(who, dict) and "abuse" in (who.get("roles") or []):
                    for item in (who.get("vcardArray") or [None, []])[1]:
                        if isinstance(item, list) and len(item) > 3 and item[0] in ("email", "tel"):
                            value = str(item[3]).removeprefix("tel:").strip()
                            if re.fullmatch(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+" if item[0] == "email" else r"\+?[\d ().-]{6,24}", value):
                                out.setdefault("abuse", {}).setdefault("email" if item[0] == "email" else "phone", value)
    return out


def dns(name, rtype):
    status, data, _ = look(f"https://dns.google/resolve?name={urllib.parse.quote(name)}&type={rtype}")
    if status != 200 or not isinstance(data, dict):
        raise RuntimeError(f"HTTP {status}")
    if data.get("Status", 0) not in (0, 3):  # 0 = answered, 3 = no such name; anything else is a server problem
        raise RuntimeError(f"DNS lookup failed (code {data['Status']})")
    found = [str(a["data"]) for a in data.get("Answer") or [] if isinstance(a, dict) and a.get("data")]
    if not found and "Status" not in data:   # an answer that says nothing isn't "there is none"
        raise RuntimeError("the service didn't give an answer")
    return found


def ip_info(ip):
    status, data, _ = look(f"https://ipinfo.io/{ip}/json")
    if status != 200 or not isinstance(data, dict):
        raise RuntimeError(f"HTTP {status}")
    return data


def domain_age_signals(domain, info, what="Site"):
    facts, signals = [], []
    if not info:
        return facts, signals
    if info.get("unknown"):
        signals.append(sig("info", f"No registration record found for {domain}. The lookup doesn't cover every domain ending"))
        return facts, signals
    reg = info.get("registered")
    if reg:
        facts.append(fact("Registered", f"{iso_day(reg)} ({age_text(reg)})"))
        d = days_since(reg)
        if d < 30:
            signals.append(sig("bad", f"{what} was registered {plural(d, 'day')} ago"))
        elif d < 180:
            signals.append(sig("warn", f"{what} is only {plural(max(1, d // 30), 'month')} old"))
    if info.get("registrar"):
        facts.append(fact("Registrar", info["registrar"]))
    return facts, signals


# ---------------------------------------------------------------- email

def email_checks(case, case_dir):
    addr = (case.get("email") or "").strip().lower()
    if "@" not in addr:
        return None
    domain = addr.split("@")[-1]
    out = {"facts": [], "signals": [], "found_image": "", "names": [], "places": [], "events": [], "alt_handles": [], "accounts": []}
    md5 = hashlib.md5(addr.encode()).hexdigest()
    claimed = case.get("name", "")
    local = re.sub(r"[^a-z0-9]", "", addr.split("@")[0])
    for u in case.get("usernames") or []:
        if len(u) >= 5 and re.sub(r"[^a-z0-9]", "", u.lower()) in local:
            out["signals"].append(sig("info", f"The email address contains their username @{u}, so the two likely belong to the same person"))

    def gravatar():
        status, picture, hdrs = look(f"https://www.gravatar.com/avatar/{md5}?d=404&s=400", raw=True)
        answered(status)
        if status != 200:
            return
        if (picture or b"").lstrip()[:1] in (b"<", b"{") or "text/" in str((hdrs or {}).get("Content-Type", "")):
            raise RuntimeError("the service sent something else than a picture")
        out["facts"].append(fact("Gravatar", "Has a profile picture"))
        out["found_image"] = save_image(case_dir, f"found-gravatar-{md5[:8]}", f"https://www.gravatar.com/avatar/{md5}?s=600&d=404")
        st, prof, _ = look(f"https://www.gravatar.com/{md5}.json")
        entry = ((prof or {}).get("entry") or [{}])[0] if st == 200 and isinstance(prof, dict) else {}
        shown = entry.get("displayName") or (entry.get("name") or {}).get("formatted")
        if shown:
            out["facts"].append(fact("Gravatar name", shown))
            if looks_like_name(shown):
                out["names"].append({"source": "Gravatar", "name": shown})
                if claimed and names_match(shown, claimed) is False:
                    out["signals"].append(sig("warn", f"The Gravatar profile for this email is named \"{shown}\", not {claimed}. "
                                                      "People do use nicknames and old profiles", "name"))
        if entry.get("currentLocation"):
            out["facts"].append(fact("Gravatar location", entry["currentLocation"]))
            out["places"].append({"source": "Gravatar", "text": entry["currentLocation"], "country": country_of(entry["currentLocation"])})
        for acct in (entry.get("accounts") or [])[:5]:
            out["facts"].append(fact("Linked " + str(acct.get("shortname", "account")), acct.get("url", "")))
            out["alt_handles"].append(str(acct.get("url", "")).rstrip("/").rsplit("/", 1)[-1].lower())

    def disposable():
        text = cached_text("disposable_domains.txt", "https://raw.githubusercontent.com/disposable-email-domains/"
                           "disposable-email-domains/main/disposable_email_blocklist.conf", good=lambda t: not re.search(r"[<{\[\"]", t[:500]) and "." in t)
        if domain in set(text.split()):
            out["signals"].append(sig("bad", "Disposable (throwaway) email provider"))

    def mx():
        records = dns(domain, "MX")
        if domain not in FREE_MAIL:
            traces.mail_setup(domain, records, out)
        if all(r.split()[-1:] == ["."] for r in records):   # none, or the "0 ." that means "no email here"
            out["signals"].append(sig("bad", f"{domain} has no mail servers, so this address can't receive email"))

    def age():
        info = rdap_domain(domain)
        f, s = domain_age_signals(domain, info, "Email domain")
        out["facts"] += f
        out["signals"] += s
        if info.get("registered"):
            out["events"].append({"date": iso_day(info["registered"]), "what": f"Email domain {domain} registered"})

    def proton():
        status, text, _ = look("https://api.protonmail.ch/pks/lookup?op=index&search=" + urllib.parse.quote(addr), as_json=False)
        answered(status)
        if status == 200 and "info:" not in (text or "") and "pub:" not in (text or ""):
            raise RuntimeError("the service sent something else than an answer")
        m = re.search(r"^pub:[^:]*:[^:]*:[^:]*:(\d{9,11}):", text or "", re.M)
        if m:
            made = datetime.fromtimestamp(int(m.group(1)), timezone.utc)
            if days_since(made) < PROTON_REAL:
                out["signals"].append(sig("info", "Proton gives the same kind of answer for new addresses and for ones that don't exist, so its age can't be told"))
                return
            out["facts"].append(fact("Proton address created", f"{iso_day(made)} ({age_text(made)})"))
            out["events"].append({"date": iso_day(made), "what": "Proton email address created"})
        elif status == 200 and "info:1:0" in (text or ""):
            out["signals"].append(sig("info", "Proton has no public key for this address. It may not exist, or may be mistyped"))

    def forum_spam():
        status, data, _ = look("https://api.stopforumspam.org/api?json&email=" + urllib.parse.quote(addr))
        answered(status, 200)
        rec = (data or {}).get("email") or {}
        if rec.get("appears"):
            out["signals"].append(sig("bad", f"Listed on StopForumSpam ({plural(int(rec.get('frequency') or 0), 'report')}, "
                                             f"last seen {str(rec.get('lastseen', 'unknown'))[:10]})", "reports"))

    def ipqs():
        status, d, _ = look(f"https://ipqualityscore.com/api/json/email/{os.environ['IPQS_KEY']}/{urllib.parse.quote(addr)}")
        if not (d or {}).get("success"):
            raise RuntimeError((d or {}).get("message", f"HTTP {status}"))
        out["facts"].append(fact("IPQS fraud score", f"{d.get('fraud_score')} / 100"))
        if (d.get("first_seen") or {}).get("human"):
            out["facts"].append(fact("First seen online", d["first_seen"]["human"]))
        if d.get("fraud_score", 0) >= 75 or d.get("recent_abuse"):
            out["signals"].append(sig("bad", "IPQS rates this address as high fraud risk", "reports"))
        if d.get("disposable"):
            out["signals"].append(sig("bad", "IPQS: disposable address"))

    jobs = [("Gravatar", gravatar), ("Disposable email list", disposable), ("Email MX records", mx),
            ("StopForumSpam email", forum_spam), ("Known data leaks", lambda: sources.leaks(addr, out)), ("Code published with the email", lambda: sources.commits(addr, out)),
            ("Gravatar accounts", lambda: sources.gravatar_email(addr, out))]
    if domain not in FREE_MAIL:
        jobs += [("Email domain age (RDAP)", age), ("Microsoft company name", lambda: traces.microsoft(domain, out))]
        jobs += [("University addresses", lambda: traces.university(domain, out)), ("Kickbox throwaway check", lambda: traces.throwaway_mail(domain, out))]
    if traces.MICROSOFT_MAIL.fullmatch(domain):
        jobs.append(("Microsoft address check", lambda: traces.outlook(addr, out)))
    if domain in PROTON:
        jobs.append(("Proton key date", proton))
    if os.environ.get("IPQS_KEY"):
        jobs.append(("IPQS email", ipqs))
    run_parallel(jobs)
    if any(s["text"].startswith("Disposable (throwaway)") for s in out["signals"]):   # said once, whichever of the two answers first
        out["signals"] = [s for s in out["signals"] if not s["text"].startswith("Kickbox")]
    out["names"].sort(key=lambda n: n["source"])
    out["events"].sort(key=lambda e: (e["date"], e["what"]))
    return settle(out)


# ---------------------------------------------------------------- email headers

def plain_mail_text(raw):
    """The source of an email as it was, whatever saving and copying did to it."""
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):   # Notepad calls this "Unicode"
        raw = raw.decode("utf-16", "replace").encode()
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        if exc.end < len(raw) - 4:   # not just a letter cut in half at the end
            raw = raw.decode("cp1252", "replace").encode()
    raw = raw.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    raw = re.sub(rb"^(?:\xef\xbb\xbf|\s*\n)+", b"", raw)   # what copying leaves in front
    if re.match(rb"\s*<(?:!doctype|html|body|pre|div)\b", raw, re.I):   # the page with the source, saved as a page
        raw = html_lib.unescape(re.sub(rb"(?i)<(?:/?(?:!doctype|html|head|body|pre|div|span|p|table|tbody|tr|td|th|title|meta|link|a|b|code)\b[^<>]*)>", b"", raw).decode("utf-8", "replace")).lstrip().encode()
    if re.match(rb"[\w-]+:.*(?:\n[ \t]*\n(?:[\w-]+:|[ \t]).*){3}", raw):   # an empty line after every line
        raw = re.sub(rb"\n[ \t]*\n", b"\n", raw)
    top, gap, rest = raw.partition(b"\n\n")
    lines = top.replace(b"\xc2\xa0", b" ").split(b"\n")
    if sum(bool(re.match(rb"[\w-]+:", x)) for x in lines) >= 3 and re.match(rb"[\w-]+:", lines[0]):   # long lines that were broken without the space in front
        lines = lines[:1] + [x if not x.strip() or re.match(rb"[\w-]+:|[ \t]", x) else b" " + x for x in lines[1:]]
    return b"\n".join(lines) + gap + rest


@offline_ok
def header_checks(case, case_dir):
    path = os.path.join(case_dir, "input", "headers.eml")
    if not os.path.isfile(path):
        return None
    with open(path, "rb") as f:
        raw = plain_mail_text(f.read(4 << 20))
    if (edge := re.match(rb"([ \t]+|(?:> ?)+)[\w-]+:", raw)):   # copied with an indent, or quoted in another email
        raw = re.sub(rb"(?m)^" + re.escape(edge.group(1)), b"", raw)
    if (real := re.search(rb"(?m)^(?:Delivered-To|Return-Path|Received|ARC-Seal|DKIM-Signature|X-Received|Authentication-Results|Received-SPF|X-Original-To|MIME-Version|Message-ID): ", raw[:20000])) and real.start() and not re.search(rb"(?m)^(?:From|Date|Subject|To): ?.*\n(?:[\w-]+: |[ \t])", raw[:real.start()]):
        raw = raw[real.start():]   # "Show original" at Gmail has a table above the source
    # The modern parser decodes names properly but can fail on deliberately broken headers; the old one never does.
    try:
        return forwarded(case, _read_headers(email.message_from_bytes(shorter(raw), policy=email.policy.default)), raw)
    except Exception:
        return forwarded(case, _read_headers(email.message_from_bytes(shorter(raw))), raw)


def forwarded(case, out, raw):
    """An email that the reader passed on to themself carries their own name, clock and address. When that is certain, nothing of it is held against him. When it only may be so, everything stays and a line says so: he can write "FW:" too, and Outlook puts "Original Message" under every answer."""
    top = re.split(rb"\r?\n\r?\n", raw[:200_000], maxsplit=1)[0].decode("utf-8", "replace").replace("\r\n", "\n")
    subject = re.search(r"(?mi)^Subject: *(?:fwd?|wg|tr|rv|i|enc|doorst|vs) ?: ", top)
    inside = re.search(rb"(?i)(?:-{3,} ?(?:forwarded|weitergeleitete|mensaje reenviado|message transf\w+) ?(?:message|nachricht)?|begin forwarded message)", raw[:400_000])
    if not (subject or inside) or re.search(r"(?mi)^Subject: *(?:re|aw|sv|antw|res?p?) ?: ", top):
        return out
    known, sender = str(case.get("email") or "").lower(), out.get("from")
    if known and known == sender:
        return out
    arrived = re.findall(r"(?mi)^(?:Delivered-To|X-Original-To): .*", top) or re.findall(r"(?mi)^To: .*(?:\n[ \t].*)*", top)   # "To" can be his own address, with everybody else in Bcc
    to_self = sender and any(sender in line.lower() for line in arrived)
    his_inside = known and known != sender and re.search(rb"(?i)(?:from|von|de|da|van|fr\xc3\xa5n)\W{1,8}[^\n]{0,80}" + re.escape(known.encode()), raw[len(top):400_000])
    if not (to_self or his_inside):
        out["signals"].insert(0, sig("info", "This looks like an email that somebody passed on. If that was you, what is said about it here is about you and not about the person who wrote it first. Then open the first email itself and copy its headers"))
        out.update(name="", utc_offset=None, unsure=True)   # nobody can tell whose clock and place these are, so they are shown and not compared with him
        return out
    kept = [f for f in out["facts"] if f["label"] in ("From",)]
    return {"facts": kept, "hops": [], "name": "", "forwarded": True, "signals": [sig("warn", "This email was passed on by you, so its headers are about you and not about the person who wrote it first. Open the first email itself, choose \"Show original\" or \"View source\" there, and copy that")]}


def shorter(raw):
    """The headers without the endless ones: Python's reader takes minutes over a Reply-To of 100 KB, and no real one is that long."""
    head, gap, body = raw.partition(b"\r\n\r\n" if b"\r\n\r\n" in raw[:4 << 20] and raw.find(b"\r\n\r\n") < (raw.find(b"\n\n") if b"\n\n" in raw else 1 << 40) else b"\n\n")
    lines = re.split(rb"\n(?![ \t])", head)
    return b"\n".join(line[:4000] if re.match(rb"(?i)(?:from|to|cc|bcc|reply-to|return-path|sender|delivered-to|date|message-id|subject|x-original-to):", line) else line[:20_000] for line in lines[:600]) + gap + body


def _read_headers(msg):
    out = {"facts": [], "signals": [], "hops": []}
    frm = email.utils.parseaddr(str(msg.get("From", "")))
    if not frm[1] and (loose := re.fullmatch(r"\s*(.{0,120}?)\s*<([^<>\s@]+@[^<>\s@]+)>\s*(.{0,120})", str(msg.get("From", "")))):   # Mark, Webb <m@example.com>
        frm = ((loose.group(1) or loose.group(3)).strip(' "'), loose.group(2))
    passed_by = re.search(r"\s*\(?\bvia\b.*$", frm[0], re.I)   # "Mark Webb via LinkedIn"
    shown = frm[0][:passed_by.start()].strip(" '\"") if passed_by else frm[0]
    reply = email.utils.parseaddr(str(msg.get("Reply-To", "")))
    rpath = email.utils.parseaddr(str(msg.get("Return-Path", "")))
    out["name"] = shown if looks_like_name(shown) else ""
    if not any(msg.get(k) for k in ("From", "Received", "Date", "Return-Path")):
        out["signals"].append(sig("warn", "No email headers were found in that text, so nothing about the email was checked. Copy everything that \"Show original\" or \"View source\" shows"))
        return out
    if frm[1]:
        out["facts"].append(fact("From", f"{frm[0]} <{frm[1]}>".strip()))
        out["from"] = frm[1].lower()
    def alike(a):
        user, _, host = re.sub(r"\+[^@]*(?=@)", "", a.lower()).replace("@googlemail.com", "@gmail.com").rpartition("@")
        return (user.replace(".", "") if host == "gmail.com" else user) + "@" + host
    pretend = re.search(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", frm[0])
    if pretend and frm[1] and not passed_by and alike(pretend.group(0)) != alike(frm[1]):
        out["signals"].append(sig("warn", f"The sender's name is written as another address, {pretend.group(0)[:80]}, but the email is from {frm[1][:80]}. On a phone you only see the first", "spoof"))
    if reply[1] and alike(reply[1]) != alike(frm[1]):
        out["facts"].append(fact("Reply-To", reply[1]))
        out["reply_to"] = reply[1].lower()
        ends = [registrable(a.split("@")[-1]) for a in (reply[1], frm[1])]
        out["signals"].append(sig("info", f"Replies go to another address of {ends[0]}") if ends[0] == ends[1] and ends[0] not in FREE_MAIL else sig("warn", "Replies go to a different address than the sender"))
    if rpath[1] and frm[1] and registrable(rpath[1].split("@")[-1]) != registrable(frm[1].split("@")[-1]):
        out["signals"].append(sig("info", f"Envelope sender domain ({rpath[1].split('@')[-1]}) differs from the From domain. "
                                          "Normal for mailing services"))
    auth = [str(v) for v in msg.get_all("Authentication-Results", [])]   # the first is from the server closest to you
    server = lambda line: line.split(";")[0].split()[:1]   # noqa: E731
    res = {}
    for mech in ("spf", "dkim", "dmarc"):
        found = next((hits for line in auth if server(line) == server(auth[0]) and (hits := re.findall(rf"\b{mech}=(\w+)([^;]*)", line, re.I))), [])   # Proton writes a line for each check. Those of other servers, further down, can be written by the sender
        if found:   # a mailing list adds a signature of its own, so the one of the sender's own domain counts
            own = [r for r, rest in found if frm[1] and registrable(frm[1].split("@")[-1]) in rest.lower()] if mech == "dkim" else []
            res[mech] = ("pass" if "pass" in map(str.lower, own) else own[0].lower()) if own else "pass" if "pass" in map(str.lower, (r for r, _ in found)) and mech != "dkim" else found[0][0].lower()
            out["facts"].append(fact(mech.upper(), res[mech]))
    if res.get("dmarc") == "fail":
        out["signals"].append(sig("bad", "DMARC failed: the From address may be forged", "spoof"))
    elif res.get("dmarc") != "pass":
        if res.get("spf") == "fail":
            out["signals"].append(sig("warn", "SPF did not pass. The sender may be forged, though forwarding also causes this", "spoof"))
        elif res.get("spf") == "softfail":
            out["signals"].append(sig("info", "SPF soft-failed, which is common with forwarding"))
        if res.get("dkim") == "fail":
            out["signals"].append(sig("warn", "DKIM signature failed: the message may have been altered or forged", "spoof"))
    if msg.get("Date"):
        try:
            d = email.utils.parsedate_to_datetime(str(msg["Date"]))
            off = d.utcoffset()
            if off is not None:
                hours = off.total_seconds() / 3600
                out["facts"].append(fact("Sender clock", f"UTC{hours:+g} ({d.strftime('%Y-%m-%d %H:%M')})"))
                out["utc_offset"] = hours if hours else None   # Yahoo, Outlook.com and Proton write UTC for everyone, so zero says nothing
                out["date"] = d.astimezone(timezone.utc).date().isoformat()
        except (TypeError, ValueError):
            pass
    for key in ("X-Mailer", "User-Agent"):
        if msg.get(key):
            out["facts"].append(fact("Mail client", str(msg[key])[:80]))

    def public(ip):
        try:
            return ipaddress.ip_address(ip).is_global
        except ValueError:
            return False
    ips = []
    xo = re.search(r"\[?(\d{1,3}(?:\.\d{1,3}){3})\]?", str(msg.get("X-Originating-IP", "")))
    if xo:
        ips.append(xo.group(1))
    trail, own_site = msg.get_all("Received", []), registrable(frm[1].split("@")[-1]) if frm[1] else ""
    for n, rcv in enumerate(reversed(trail)):  # last header is the first hop
        text = " ".join(str(rcv).split())
        out["hops"].append(text[:220])
        sender_part = text.split(" by ", 1)[0]
        if MAIL_RELAYS.search(sender_part):
            continue  # a provider's relay, not the person's connection
        kind = server_name(sender_part, own_site)
        if kind == "server" or n == len(trail) - 1 and not (kind == "home" or SIGNED_IN.search(text) or sender_part.startswith("from [")):
            continue  # a mail server. The last step is always from one server to yours, unless the person signed in there
        ips += re.findall(r"\[(?:IPv6:)?(\d{1,3}(?:\.\d{1,3}){3}|(?=[0-9a-fA-F:]*:[0-9a-fA-F:]*:)[0-9a-fA-F:]{6,45})\]", sender_part)
    origin = next((ip for ip in ips if public(ip)), None)
    if origin:
        out["facts"].append(fact("First public IP", origin))
        out["origin_ip"] = origin
    else:
        out["signals"].append(sig("info", "No sender IP in the headers. Most mail services, such as Gmail, Outlook and Proton, hide it") if out["hops"] else sig("info", "These headers have no \"Received\" lines, so where the email came from can't be read. Copy everything that \"Show original\" or \"View source\" shows"))
    return out


def header_reputation(headers):
    if headers.get("origin_ip"):
        traces.spam_address(headers)


def header_geo(headers):
    if not headers or not headers.get("origin_ip"):
        return
    d = ip_info(headers["origin_ip"])
    place = ", ".join(x for x in (d.get("city"), d.get("region"), country_name(d.get("country"))) if x)
    headers["facts"].append(fact("IP location", place or "unknown"))
    headers["ip_country"] = "" if headers.get("unsure") else (d.get("country") or "").upper()
    if d.get("org"):
        headers["facts"].append(fact("Network", d["org"]))
    try:
        hidden = sources.hidden_connection(headers["origin_ip"])
    except Exception:
        hidden = ""
    if hidden:   # then the place is that of the service, and must not count as where they are
        headers["ip_country"] = ""
        headers["facts"].append(fact("Connection", hidden))
        headers["signals"].append(sig("info", f"The email was sent through {'Tor' if hidden == 'Tor' else 'a VPN' if hidden == 'VPN' else 'a hosting company'}, so {place or 'that place'} says nothing about where they are"))
    else:
        headers["signals"].append(sig("info", f"The email entered the internet from {place or 'an unknown place'}. "
                                              "VPNs and mail providers can mask the real location"))


# ---------------------------------------------------------------- profiles

def profile_checks(case, case_dir):
    profiles = []
    claimed = case.get("name", "")

    def base(u, platform, url, created=None):
        p = {"handle": u, "platform": platform, "url": url, "facts": [], "signals": [], "name": "", "place": "", "country": "", "links": [], "proven": [], "bio": "", "zone": "",
             "created": iso_day(created) if created else ""}
        if created:
            p["facts"].append(fact("Created", f"{iso_day(created)} ({age_text(created)})"))
            if days_since(created) < 90:
                p["signals"].append(sig("warn", f"{platform} account is only {plural(days_since(created), 'day')} old", "young"))
        return p

    def set_name(p, shown):
        if not shown:
            return
        p["facts"].insert(0, fact("Name", shown))
        if looks_like_name(shown):
            p["name"] = shown
            if claimed and names_match(shown, claimed) is False:
                p["signals"].append(sig("info", f"Profile name \"{shown}\" differs from the name they gave", "name"))

    def github(u):
        status, d, _ = look(f"https://api.github.com/users/{urllib.parse.quote(u)}", headers={"Accept": "application/vnd.github+json"})
        answered(status)
        if status != 200 or not isinstance(d, dict):
            return
        p = base(u, "GitHub", d.get("html_url", ""), parse_date(d.get("created_at")))
        for label, key in (("Location", "location"), ("Bio", "bio"), ("Company", "company"),
                           ("Public repos", "public_repos"), ("Followers", "followers")):
            if d.get(key) not in (None, ""):
                p["facts"].append(fact(label, d[key]))
        set_name(p, d.get("name"))
        p["bio"], p["links"] = str(d.get("bio") or ""), [x for x in (d.get("blog"), d.get("twitter_username") and "https://x.com/" + d["twitter_username"]) if x]
        if d.get("location"):
            p["place"], p["country"] = d["location"], country_of(d["location"])
        if d.get("avatar_url"):
            p["image"] = save_image(case_dir, f"found-github-{u}", d["avatar_url"])
        profiles.append(p)

    def reddit(u):
        status, d, _ = look(f"https://www.reddit.com/user/{urllib.parse.quote(u)}/about.json")
        answered(status)
        data = (d or {}).get("data") if status == 200 and isinstance(d, dict) else None
        if not data:
            return
        if data.get("is_suspended"):
            p = base(u, "Reddit", f"https://www.reddit.com/user/{u}")
            p["signals"].append(sig("warn", "Reddit account is suspended"))
            profiles.append(p)
            return
        created = datetime.fromtimestamp(data["created_utc"], timezone.utc) if data.get("created_utc") else None
        p = base(u, "Reddit", f"https://www.reddit.com/user/{u}", created)
        p["facts"].append(fact("Karma", data.get("total_karma", (data.get("link_karma", 0) + data.get("comment_karma", 0)))))
        profiles.append(p)

    def telegram(u):
        status, html, _ = look(f"https://t.me/{urllib.parse.quote(u)}", as_json=False, headers={"Accept": "text/html"})
        answered(status)
        if status == 200 and "tgme_" not in (html or "") and "telegram" not in (html or "").lower():
            raise RuntimeError("the page wasn't Telegram's")
        if status != 200 or "tgme_page_title" not in (html or ""):
            return

        def meta(prop):
            m = re.search(rf'<meta property="{prop}" content="([^"]*)"', html)
            return (m.group(1) if m else "").replace("&amp;", "&").replace("&quot;", '"').replace("&#39;", "'")
        p = base(u, "Telegram", f"https://t.me/{u}")
        desc = meta("og:description")
        if desc and not desc.lower().startswith("you can contact"):
            p["facts"].append(fact("Bio", desc[:200]))
            p["bio"] = desc
        set_name(p, meta("og:title"))
        img = meta("og:image")
        if img and "telegram.org/img" not in img:
            p["image"] = save_image(case_dir, f"found-telegram-{u}", img)
        profiles.append(p)

    jobs = []
    handles = case.get("usernames") or []
    if len(handles) > MAX_HANDLES:
        LIMITS.append(f"Profile details were looked up for the first {MAX_HANDLES} of {len(handles)} usernames")
    for u in handles[:MAX_HANDLES]:
        jobs += [(f"GitHub @{u}", lambda u=u: github(u)), (f"Reddit @{u}", lambda u=u: reddit(u)),
                 (f"Telegram @{u}", lambda u=u: telegram(u))]
    jobs += sources.profile_jobs(case, case_dir, handles[:MAX_HANDLES], profiles)
    run_parallel(jobs, workers=12)
    if any(p["platform"] == "Reddit" for p in profiles):   # Reddit itself knows better than the archive
        profiles[:] = [p for p in profiles if p["platform"] != "Reddit archive"]
    run_parallel([(f"Posting hours {p['platform']} @{p['handle']}", lambda p=p: traces.rhythm(p)) for p in profiles if p["platform"] in traces.RHYTHM], workers=5)
    return sorted(profiles, key=lambda p: (p["handle"], p["platform"]))


def wayback_checks(case, links):
    targets = [case["profile_url"]] if case.get("profile_url") else []
    targets += [l["domain"] for l in links if l.get("domain") and l["domain"] not in IP_LOGGERS
                and l["domain"] not in MAJOR_SITES and l["domain"] not in SHORTENERS][:4]
    out = []

    def first_capture(target):
        try:
            return at_wayback(target)
        except Offline:
            raise
        except Exception as exc:   # the Wayback Machine turns many away. Portugal's archive keeps sites from all over the world too, but far fewer, so only what it has says something
            status, d, _ = look("https://arquivo.pt/wayback/cdx?output=json&limit=1&fl=timestamp&url=" + urllib.parse.quote(target, safe=""), timeout=20)
            ts = str((d or {}).get("timestamp") or "") if status == 200 and isinstance(d, dict) else ""
            if not re.fullmatch(r"\d{14}", ts):
                raise exc
            when = datetime.strptime(ts[:8], "%Y%m%d").replace(tzinfo=timezone.utc)
            out.append({"url": target, "first": iso_day(when), "age": age_text(when), "by": "Arquivo.pt, Portugal's web archive", "link": f"https://arquivo.pt/wayback/{ts}/{target}"})

    def at_wayback(target):
        status, d, _ = look("https://web.archive.org/cdx/search/cdx?output=json&limit=1&fl=timestamp&url="
                            + urllib.parse.quote(target, safe=""), timeout=20)
        if status != 200 or not isinstance(d, list):
            raise RuntimeError(f"HTTP {status}")
        if len(d) > 1:
            ts = d[1][0]
            when = datetime.strptime(ts[:8], "%Y%m%d").replace(tzinfo=timezone.utc)
            out.append({"url": target, "first": iso_day(when), "age": age_text(when),
                        "link": f"https://web.archive.org/web/{ts}/{target}"})
        else:
            out.append({"url": target, "first": "", "age": "", "link": ""})
    run_parallel([(f"Wayback {t[:40]}", lambda t=t: first_capture(t)) for t in dict.fromkeys(targets)])
    return sorted(out, key=lambda w: targets.index(w["url"]))


# ---------------------------------------------------------------- story verification

CLAIMS = [
    ("medical", r"\b(doctor|physician|surgeon|dentist|anesthesiologist|pediatrician|cardiologist|orthopedic|psychiatrist|"
                r"pharmacist|chiropractor|nurse practitioner|registered nurse|nurse|paramedic|medic)\b|\bdr\.|\bm\.d\.?\b"),
    ("military", r"\b(army|navy seal|air force|marine corps|us marines?|soldier|sergeant|military|deployed|peacekeep\w*|"
                 r"special forces|lieutenant|colonel|major general|brigadier|general in the|army general|navy officer|in the navy)\b"),
    ("pilot", r"\b(pilot|first officer|aviator|airline captain|flight captain)\b"),
    ("oil", r"\b(oil rig|offshore|petroleum|oil and gas|oil & gas|drilling|rig worker|subsea)\b"),
    ("engineer", r"\b(civil|structural|mechanical|electrical|marine|chemical|petroleum|construction) engineer\b|\barchitect\b|"
                 r"\b(building|general) contractor\b|\bsurveyor\b"),
    ("finance", r"\b(stock ?broker|financial advis[eo]r|investment (advis[eo]r|banker|manager)|wealth manager|hedge fund|"
                r"crypto (trader|investor|analyst)|forex trader|day trader|fund manager)\b"),
    ("legal", r"\b(lawyer|attorney|solicitor|barrister|judge)\b"),
    ("academic", r"\b(professor|lecturer|research scientist|scientist|postdoc|ph\.?d)\b"),
    ("business", r"\b(business owner|ceo|founder|co-founder|entrepreneur|managing director|import(er)? ?(and|/|&) ?export(er)?|"
                 r"(gold|gem|diamond|art|antique|car) dealer|own(s)? (a|my own) (business|company))\b"),
    ("sea", r"\b(sailor|seaman|seafarer|merchant navy|cargo ship|cruise ship|ship captain|sea captain|marine engineer|"
            r"chief officer|on a (ship|vessel))\b"),
]
# Which entries in the medical registry fit the job they claim, by the start of the registry's own specialty codes.
MEDICAL_JOBS = (("physician assistant", r"\bphysician'?s?'? (assistant|associate)\b", ("363A",)), ("nurse", r"\bnurse\b", ("163W", "164", "363L", "364S", "3675")), ("dentist", r"\bdentist\b", ("122",)), ("pharmacist", r"\bpharmacist\b", ("1835",)),
                ("chiropractor", r"\bchiropractor\b", ("111N",)), ("paramedic", r"\b(paramedic|medic)\b", ("146",)), ("doctor", r"", ("20", "1223S")))
NOT_THE_JOB = re.compile(r"\b(?:retired|former(?:ly)?|ex|was|secretary|assistant|receptionist|student|trainee|intern|(?:works?|working|assistant|secretary) (?:to|for)|(?:to|for) an? )\b", re.I)
FINRA_CLAIM = r"\b(stock ?broker|financial advis[eo]r|investment advis[eo]r|wealth manager|registered rep)"


def story_checks(case, flights=(), ships=()):
    occupation = (case.get("occupation") or "").lower()
    first, last = clean_person_name(case.get("name", ""))
    reg_first, reg_last = registry_spelling(first), registry_spelling(last)   # the US registries only take plain letters
    kinds = [k for k, rx in CLAIMS if re.search(rx, occupation)]
    out = {"occupation": case.get("occupation", ""), "employer": case.get("employer", ""), "kinds": kinds, "items": []}
    if not flights and not ships and not any(case.get(k) for k in ("occupation", "employer", "name", "address", "phone", "email", "usernames", "wallets")):
        return out
    full = case.get("name", "")
    state = us_state(case.get("location", ""))
    loc_country = country_of(case.get("location", ""))
    in_us = bool(state) or loc_country in ("US", "")
    q = urllib.parse.quote_plus

    def item(title, status, detail, results=None, links=None, level="info", badge=""):
        out["items"].append({"title": title, "status": status, "detail": detail, "results": results or [],
                             "links": links or [], "level": level, "badge": badge})

    def same_name(*names):
        """The registries also return near names (Marcus for Mark, Garceau for García). Those are other people."""
        return any(names_match(n, f"{reg_first} {reg_last}") is True for n in names)

    def npi():
        def ask(where):
            params = {"version": "2.1", "first_name": reg_first, "last_name": reg_last, "limit": 200, **where}
            status, d, _ = look("https://npiregistry.cms.hhs.gov/api/?" + urllib.parse.urlencode(params), timeout=20)
            if status != 200 or not isinstance(d, dict) or d.get("Errors") or "results" not in d:
                raise RuntimeError(str((d or {}).get("Errors") or f"HTTP {status}")[:120])
            found = [r for r in d.get("results") or [] if same_name(*(f"{x.get('first_name', '')} {x.get('last_name', '')}" for x in [r.get("basic") or {}, *(r.get("other_names") or [])]))]
            return found, len(d.get("results") or []) >= 200

        job, _, codes = next(j for j in MEDICAL_JOBS if re.search(j[1], occupation))
        fits = lambda r: any(str(t.get("code", "")).startswith(codes) for t in r.get("taxonomies") or [])   # noqa: E731
        in_state = {"state": state} if state not in ("", "US") else {}
        hits, more = ask(in_state)
        hits.sort(key=lambda r: not fits(r))
        fitting = sum(1 for r in hits if fits(r))
        res = []
        for r in hits[:8]:
            b = r.get("basic", {})
            tax = next((t for t in r.get("taxonomies", []) if t.get("primary")), (r.get("taxonomies") or [{}])[0])
            addr = next((a for a in r.get("addresses", []) if a.get("address_purpose") == "LOCATION"), (r.get("addresses") or [{}])[0])
            res.append({"label": f"{b.get('first_name', '')} {b.get('last_name', '')} {b.get('credential', '')}".strip(),
                        "sub": " · ".join(x for x in (tax.get("desc"), f"{addr.get('city', '').title()}, {addr.get('state', '')}".strip(", "),
                                                      "since " + b.get("enumeration_date", "")[:4] if b.get("enumeration_date") else "") if x),
                        "url": f"https://npiregistry.cms.hhs.gov/provider-view/{r.get('number')}"})
        where = f" and an address in {state}" if in_state else " in the US"
        if res:
            shown = f"The first {len(res)} are listed here. " if len(hits) > len(res) else ""
            job_note = f"{fitting} of them {'is' if fitting == 1 else 'are'} listed as a {job}. " if fitting and not more else f"None of them is listed as a {job}. " if not more else ""
            job_note += "Many nurses aren't in this registry, so also try the nurse lookup below. " if job == "nurse" and not fitting else ""
            item("US medical registry (NPI)", "found", f"{'At least ' if more else ''}{plural(len(hits), 'provider')} with this name{where}. {job_note}{shown}"
                 "A matching name is not confirmation: compare the specialty and city with what they told you. " + THIRD_PARTY + ".", res)
        else:
            elsewhere = ""
            if in_state:
                others, more = ask({})
                elsewhere = f"There {'is' if len(others) == 1 and not more else 'are'} {'at least ' if more else ''}{len(others) or 'none'} with this name elsewhere in the US. "
            item("US medical registry (NPI)", "not_found", f"No match for \"{reg_first} {reg_last}\"{where.replace(' and', ' with')}. {elsewhere}"
                 "Clinicians who are retired, trained abroad, or registered under another name won't appear, and neither do many nurses.")

    def orcid():
        status, d, _ = look("https://pub.orcid.org/v3.0/expanded-search/?rows=6&q=" +
                            urllib.parse.quote('given-names:"{}" AND family-name:"{}"'.format(*(re.sub(r'["\\\\]', "", n) for n in (first, last)))), timeout=20)
        if status != 200 or not isinstance(d, dict) or not ("expanded-result" in d or "num-found" in d):
            raise RuntimeError(f"HTTP {status}")
        res = [{"label": f"{r.get('given-names', '')} {r.get('family-names', '')}".strip(),
                "sub": ", ".join((r.get("institution-name") or [])[:3]), "url": "https://orcid.org/" + r.get("orcid-id", "")}
               for r in (d.get("expanded-result") or [])[:6]]
        item("Researcher record (ORCID)", "found" if res else "not_found",
             f"{plural(d.get('num-found', len(res)), 'researcher profile')} with this name. A matching name is not confirmation." if res else
             "No ORCID researcher profile with this name. Many academics have one, but not all.", res)

    def brokercheck():
        status, d, _ = look("https://api.brokercheck.finra.org/search/individual?" + urllib.parse.urlencode(
            {"query": f"{reg_first} {reg_last}", "hl": "true", "includePrevious": "true", "nrows": 100, "start": 0, "r": 25, "wt": "json"}), timeout=20)
        if status != 200 or not isinstance(d, dict) or not isinstance(d.get("hits"), dict):
            raise RuntimeError(f"HTTP {status}")
        answer = d["hits"]
        people = lambda s: [f"{s.get('ind_firstname', '')} {s.get('ind_lastname', '')}", *map(str, s.get("ind_other_names") or [])]   # noqa: E731
        hits = [h for h in answer.get("hits") or [] if same_name(*people(h.get("_source") or {}))]
        active = lambda h: "Active" in (h.get("_source", {}).get("ind_bc_scope"), h.get("_source", {}).get("ind_ia_scope"))   # noqa: E731
        hits.sort(key=lambda h: not active(h))
        total = answer.get("total") if isinstance(answer.get("total"), int) else 0
        now = sum(1 for h in hits if active(h))
        res = []
        for h in hits[:6]:
            s = h.get("_source", {})
            emp = (s.get("ind_current_employments") or [{}])[0]
            res.append({"label": f"{s.get('ind_firstname', '')} {s.get('ind_lastname', '')}".strip().title(),
                        "sub": " · ".join(x for x in (emp.get("firm_name"), emp.get("branch_city"), emp.get("branch_state"), "registered now" if active(h) else "not registered now") if x),
                        "url": f"https://brokercheck.finra.org/individual/summary/{s.get('ind_source_id')}"})
        if res:
            item("US broker / adviser registry (FINRA)", "found", f"{'At least ' if total > 100 else ''}{plural(len(hits), 'person', 'people')} with this name {'has' if len(hits) == 1 else 'have'} been registered, "
                 f"{now or 'none'} of them now. " + (f"The first {len(res)} are listed here. " if len(hits) > len(res) else "") +
                 "A matching name is not confirmation. " + THIRD_PARTY + ".", res)
        else:
            item("US broker / adviser registry (FINRA)", "not_found", f"No FINRA registration under \"{reg_first} {reg_last}\". This matters only "
                 "if they say they are a US broker or adviser: people who sell investments in the US have to be registered, under the name they had then.", level="warn" if loc_country == "US" or state else "info")

    jobs = []
    can_lookup = bool(reg_first and reg_last)
    if "medical" in kinds:
        if can_lookup and in_us:
            jobs.append(("NPI Registry", npi))
        elif first and last and in_us:
            item("US medical registry (NPI)", "manual", "It only holds names in Latin letters. Ask how they spell theirs, and add it as their name.", links=[
                {"label": "Search the registry", "url": "https://npiregistry.cms.hhs.gov/search"}])
        elif first and last:
            item("Medical registries", "manual", f"The automatic lookup only covers the US. Search the medical council of "
                 f"{the_country(loc_country) or 'their country'} for their name.", links=[
                     {"label": "Find a medical regulator", "url": "https://www.google.com/search?q=" + q(f"{country_name(loc_country)} medical council register search")}])
        item("Medical claims", "manual", "\"UN doctor\" and \"army surgeon abroad\" are personas scammers often use. The UN and the military "
             "never ask partners to pay for leave, flights or medical fees.", links=[
                 {"label": "State medical boards (DocInfo)", "url": "https://www.docinfo.org/"},
                 {"label": "Nurse license lookup (Nursys)", "url": "https://www.nursys.com/LQC/LQCSearch.aspx"}])
    if "military" in kinds:
        item("Military service", "manual", "Service members never need money for leave, satellite phones, or to ship belongings home. "
             "Ask for an email from a .mil address. The SCRA site confirms active duty if you know their date of birth.", links=[
                 {"label": "DMDC SCRA active-duty lookup", "url": "https://scra.dmdc.osd.mil/scra/"},
                 {"label": "Army CID romance scam warning", "url": "https://www.cid.army.mil/Resources/Romance-Scams/"}])   # advice, like for doctors and oil workers. Being a soldier is no evidence
    if "pilot" in kinds:
        item("Pilot license", "manual", "US pilots are in the public FAA airmen database, searchable by name.", links=[
            {"label": "FAA Airmen Inquiry", "url": "https://amsrvs.registry.faa.gov/airmeninquiry/"}])
    if "oil" in kinds:
        item("Offshore / oil rig work", "manual", "\"Engineer on an oil rig\" is a job scammers often claim: it explains "
             "bad connections, no video and sudden equipment or customs fees. Real rigs have internet and workers rotate home every few weeks. "
             "Plenty of real people work offshore too.",
             links=[{"label": "Search the employer", "url": "https://www.google.com/search?q=" + q(f'"{case.get("employer") or full}" offshore')}], level="warn")
    if "engineer" in kinds:
        item("Engineering / contractor license", "manual", "Professional engineers and contractors are licensed by state boards.", links=[
            {"label": "Find the state PE board (NCEES)", "url": "https://ncees.org/state-licensing-boards/"},
            {"label": "Search name + license", "url": "https://www.google.com/search?q=" + q(f'"{full}" professional engineer license')}])
    if "finance" in kinds:
        if can_lookup and in_us and re.search(FINRA_CLAIM, occupation) and not NOT_THE_JOB.search(occupation):
            jobs.append(("FINRA BrokerCheck", brokercheck))
        item("Investment claims", "manual", "An offer to teach you trading or to share an \"insider\" platform matches the "
             "pig-butchering pattern. Add any site they send you to this check.", links=[
                 {"label": "SEC adviser search (IAPD)", "url": "https://adviserinfo.sec.gov/search/genericsearch/grid?query=" + q(full)},
                 {"label": "FINRA BrokerCheck", "url": "https://brokercheck.finra.org/search/genericsearch/grid?query=" + q(full)}], level="warn")
    if "legal" in kinds:
        item("Law license", "manual", "Lawyers are listed in their state bar's public directory.", links=[
            {"label": "State bar directories", "url": "https://www.americanbar.org/groups/legal_services/flh-home/flh-lawyer-licensing/"},
            {"label": "Search name + bar", "url": "https://www.google.com/search?q=" + q(f'"{full}" attorney state bar')}])
    if "academic" in kinds:
        if first and last:
            jobs.append(("ORCID", orcid))
        item("Academic record", "manual", "Academics usually have publications and a university staff page.", links=[
            {"label": "Google Scholar", "url": "https://scholar.google.com/scholar?q=" + q(f'author:"{full}"')}])
    if "business" in kinds or case.get("employer"):
        target = case.get("employer") or full
        item("Company records", "manual", "Registered companies and their officers are public record in most countries.", links=[
            {"label": "OpenCorporates companies", "url": "https://opencorporates.com/companies?q=" + q(target)},
            {"label": "OpenCorporates officers", "url": "https://opencorporates.com/officers?q=" + q(full)},
            {"label": "UK Companies House", "url": "https://find-and-update.company-information.service.gov.uk/search?q=" + q(target)},
            {"label": "LinkedIn company search", "url": "https://www.linkedin.com/search/results/companies/?keywords=" + q(target)}])
    if "sea" in kinds:
        item("Ship or vessel", "manual", "Ask for the vessel name, then check where it really is.", links=[
            {"label": "MarineTraffic", "url": "https://www.marinetraffic.com/"}, {"label": "VesselFinder", "url": "https://www.vesselfinder.com/"}])
    if not kinds and occupation:
        item("Occupation", "manual", "There is no automatic registry for this job. Look for them on the employer's site and on LinkedIn.", links=[
            {"label": "Search name + job", "url": "https://www.google.com/search?q=" + q(f'"{full}" {case.get("occupation", "")}')}])
    jobs += sources.story_jobs(case, kinds, first, last, item)
    jobs += traces.name_jobs(case, first, last, kinds, item) + traces.foreign_register(case, item) + traces.address(case, item) + traces.zip_code(case, item) + traces.reddit_reports(case, item)
    jobs += traces.scam_haters(case, first, last, item) + traces.telegram_posts(case, item) + traces.flights(flights, item) + traces.ships(ships, item) + traces.fake_firm(case, item) + warned.fake_firm(case, item) + traces.institution(case, item) + records.jobs(case, first, last, item)
    run_parallel(jobs)
    order = {"found": 0, "not_found": 0, "manual": 1}
    out["items"].sort(key=lambda i: (order.get(i["status"], 2), i["badge"] == "Estimate", i["title"] if i["status"] != "manual" else ""))
    return out


# ---------------------------------------------------------------- links

def expand(url):
    """Follow redirects only through known shorteners. Never requests the final site,
    so the sender can't see that the link was opened."""
    hops = [url]
    for _ in range(5):
        host = host_of(hops[-1])
        if host not in SHORTENERS:
            break
        status, _, hdrs = look(hops[-1], method="HEAD", follow=False, raw=True, timeout=5)
        loc = hdrs.get("Location") or hdrs.get("location")
        if status not in (301, 302, 303, 307, 308) or not loc:
            break
        hops.append(urllib.parse.urljoin(hops[-1], loc))
    return hops


def has_table(html):
    return bool(re.search(r"(?i)<tr\b", html))


def _cells(html):
    """Table rows as lists of plain text."""
    rows = []
    for row in re.findall(r"(?is)<tr\b.*?</tr>", html):
        rows.append([re.sub(r"\s+", " ", re.sub(r"(?s)<[^>]+>", " ", c)).strip() for c in re.findall(r"(?is)<t[dh]\b.*?</t[dh]>", row)])
    return [r for r in rows if r]


def domains_in(text):
    found = {registrable(h.lower().removeprefix("www.")) for h in re.findall(r"\b(?:[a-z0-9-]+\.)+[a-z]{2,}\b", text, re.I)}
    return {d for d in found if d not in MAJOR_SITES and d not in SHARED_SITES and d not in HOSTED and not d.endswith((".gov", ".mil"))}


def company_key(name):
    """"24 Option Forex, Ltd." -> "24optionforex", to compare with a site's address."""
    name = re.sub(r"\b(ltd|limited|llc|inc|incorporated|corp|corporation|co|plc|gmbh|sa|ag)\b\.?", " ", fold(html_lib.unescape(name)))
    return re.sub(r"[^a-z0-9]", "", name)


def load_dfpi(name, url):
    """Only the Website column counts. The other columns also name the honest companies that scammers imitate."""
    rows = _cells(cached_text(name + ".html", url, good=has_table))
    head = next((r for r in rows if "Website" in r), None)
    if not head:
        raise RuntimeError("the list has a new layout, so it wasn't used")
    col = head.index("Website")
    return {"domains": set().union(*(domains_in(r[col]) for r in rows if len(r) > col and r is not head)), "names": {}}


def load_names(name, urls):
    """Lists of company names. A site matches when its address is the name, so this is a hint, not proof."""
    with ThreadPoolExecutor(max_workers=4) as pool:
        pages = list(pool.map(lambda iu: cached_text(f"{name}_{iu[0]}.html", iu[1], good=has_table), enumerate(urls)))
    out = {"domains": set(), "names": {}}
    for row in (r for p in pages for r in _cells(p)):
        shown = next((c for c in row if c and not re.fullmatch(r"\d\d/\d\d/\d{4}", c)), "")
        if len(row) < 2 or not shown or row[0] in ("Date Entered", "Name") or len(shown) > 120:
            continue
        out["domains"] |= domains_in(shown)
        if len(company_key(shown)) >= 6:
            out["names"][company_key(shown)] = html_lib.unescape(shown)
    return out


def load_watchlist(name, url):
    key = re.sub(r"\W+", "_", name) + "_v2"
    if "DFPI" in name:
        got = load_dfpi(key, url)
    elif "SEC" in name:
        listed = traces.sec_list()
        got = {"domains": set(listed["domains"]), "names": listed["names"]}
    else:
        got = load_names(key, [url])
    if len(got["domains"]) + len(got["names"]) < WATCHLIST_MIN:   # a cut-off or redesigned page must not pass for "not on the list"
        raise RuntimeError("the list has a new layout, so it wasn't used")
    return got


def foreign_letters(host):
    """What to say about an address with letters outside a-z. münchen.de is ordinary. A Cyrillic "а" in аpple.com is a trick."""
    labels = []
    for part in host.split("."):
        try:
            labels.append(part.encode("ascii").decode("idna") if part.startswith("xn--") else part)
        except UnicodeError:
            labels.append(part)
    shown = ".".join(labels)
    for part in labels:
        scripts = {unicodedata.name(c, "?").split()[0] for c in part if c.isalpha()}
        latin_like = all(c in "aeopcyxisjhkmtbnuvwdqglrzf0123456789-" + "асеорхуіѕјһкмтвԁԛԝӏոυνοαρτικ" for c in part)
        if len(scripts & {"LATIN", "CYRILLIC", "GREEK", "ARMENIAN", "CHEROKEE"}) > 1 or (scripts & {"CYRILLIC", "GREEK"} and latin_like and labels[-1].isascii()):
            return sig("warn", f"The address ({shown}) uses look-alike letters from another alphabet, a way to imitate another site")
    return sig("info", f"The address has letters outside a to z: {shown}. Normal for sites in many languages. Check it isn't a copy of a name you know")


def onward(url):
    """The address a big site's own forwarding link leads to, or ''."""
    host = host_of(url)
    if not host:
        return ""
    parts = urllib.parse.urlsplit(url)
    if (host, parts.path.rstrip("/")) not in {("google.com", "/url"), ("l.facebook.com", "/l.php"), ("lm.facebook.com", "/l.php"), ("l.instagram.com", ""), ("youtube.com", "/redirect"), ("l.messenger.com", "/l.php"), ("vk.com", "/away.php"), ("steamcommunity.com", "/linkfilter")}:
        return ""
    query = urllib.parse.parse_qs(parts.query)
    return next((v[0] for k in ("q", "url", "u", "to") if (v := query.get(k)) and re.match(r"https?://", v[0], re.I) and host_of(v[0])), "")


def link_checks(case, extra=(), pictured=(), case_dir="", mailed=()):
    """Every link they sent, the ones in the chat (extra) and in pictures and documents (pictured), and the site behind their email address (mailed)."""
    watch, scam, official, opened, lists_read, official_read = {}, {}, {}, {}, 0, 0

    def load_one(name, url):
        watch[name] = load_watchlist(name, url)

    def open_short(raw):
        """Where a short link goes: (the steps, or None, what went wrong, the date of an earlier answer)."""
        _turn.saved_on = ""
        try:
            return expand(raw if re.match(r"^https?://", raw, re.I) else "http://" + raw), None, _turn.saved_on
        except Exception as exc:
            return None, exc, ""

    def one(raw, source):
        url = tidy_link(raw)
        url = url if re.match(r"^https?://", url, re.I) else "http://" + url
        for _ in range(3):   # google.com/url?q=... and the like: the real address is in the link itself
            inside = onward(url)
            if not inside:
                break
            url = inside
        r = {"input": raw, "final": url, "domain": "", "hops": [], "facts": [], "signals": [], "links": [], "source": source,
             "country": "", "registered": "", "expanded": True}
        host = host_of(url)
        if not host:
            r["signals"].append(sig("info", "This isn't a complete web address, so it couldn't be checked"))
            return r
        if re.match(r"https?://[^/?#]*@", url, re.I):
            r["signals"].append(sig("bad", f"The link is written to look like another site. The part before the @ means nothing: it opens {host}", "copies"))
        if registrable(host) in IP_LOGGERS:
            r["domain"] = registrable(host)
            r["signals"].append(sig("bad", "This is an IP-logger link. Opening it shows them your IP address and rough location. Don't open it"))
            return r
        if host in SHORTENERS:
            r["expanded"] = False
            hops, problem, saved_on = opened.get(raw) or open_short(raw)
            try:
                if problem:
                    raise problem
                r["hops"] = hops
                if saved_on:
                    CHECKS.append({"name": f"Short link {host}", "status": "saved", "detail": f"No answer this time, so this is the one from {saved_on}"})
                r["final"] = r["hops"][-1]
                new = host_of(r["final"])
                if len(r["hops"]) > 1 and new and new not in SHORTENERS:
                    host, r["expanded"] = new, True
                    r["signals"].append(sig("info", f"Short link points to {host}"))
                if registrable(host) in IP_LOGGERS:
                    r["signals"].append(sig("bad", "The short link hides an IP-logger. Don't open it"))
            except Offline:
                pass
            except Exception as exc:
                r["signals"].append(sig("info", f"Could not see where the short link goes ({type(exc).__name__})"))
            if not r["expanded"]:
                r["domain"] = host
                r["signals"].append(sig("info", "Short link not expanded, so the real site wasn't checked"))
                return r
        domain = registrable(host)
        r["domain"] = domain
        if traces.invite(host, r["final"], r, case):
            return settle(r)
        if "xn--" in host:
            r["signals"].append(foreign_letters(host))
        if re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", host):
            r["signals"].append(sig("warn", "The link goes to a bare IP address instead of a named site"))
            return r
        if made := clues.posted(r["final"]):
            r["facts"].append(fact("Put online", f"{iso_day(made)} ({age_text(made)})"))
        if domain in MAJOR_SITES and (shared := next((s for s in SHARED_SITES | HOSTED if host == s or host.endswith("." + s)), "")):
            domain = r["domain"] = shared
        if domain in MAJOR_SITES:
            r["signals"].append(sig("info", f"{domain} is a well-known site. The page on it could still be anything"))
            return r
        if domain in SHARED_SITES or domain in HOSTED:
            r["signals"].append(sig("info", f"Anyone can open a page on {domain}, so the site being genuine says nothing about this page"))
            return r
        r["links"] = [{"label": "urlscan.io", "url": "https://urlscan.io/search/#" + urllib.parse.quote("page.domain:" + domain)},
                      {"label": "VirusTotal", "url": "https://www.virustotal.com/gui/domain/" + domain},
                      {"label": "ScamAdviser", "url": "https://www.scamadviser.com/check-website/" + domain},
                      {"label": "Wayback Machine", "url": "https://web.archive.org/web/*/" + domain}]

        def age():
            info = rdap_domain(domain)
            f, s = domain_age_signals(domain, info, "Site")
            r["facts"] += f
            r["signals"] += s
            r["registered"] = iso_day(info.get("registered")) if info.get("registered") else ""
            if info.get("abuse"):
                r["abuse"] = dict(info["abuse"], name=info.get("registrar") or "")
            if not r["registered"]:   # this address ending keeps no public dates, so the oldest security certificate has to do
                old = sources.first_certificate(domain)
                if old:
                    r["facts"].append(fact("Oldest certificate", f"{iso_day(old)} ({age_text(old)})"))
                    r["signals"].append(sig("warn" if days_since(old) < 180 else "info", f"The oldest security certificate for this site is from {iso_day(old)}, so it probably went online around then"))

        blocks, asked = [], []

        def blocked(name, says_no):
            if says_no():
                blocks.append(name)
            asked.append(name)

        def hosting():
            ips = [a for a in dns(host, "A") if re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", a)]
            if not ips:
                r["signals"].append(sig("info", "The address doesn't lead to a server right now"))
                return
            d = ip_info(ips[0])
            r["country"] = (d.get("country") or "").upper()
            r["facts"].append(fact("Hosted", " · ".join(x for x in (country_name(d.get("country")), d.get("org")) if x)))

        def urlscan():
            status, d, _ = look("https://urlscan.io/api/v1/search/?size=20&q=" + urllib.parse.quote("page.domain:" + domain), timeout=20)
            if status != 200 or not isinstance(d, dict):
                raise RuntimeError(f"HTTP {status}")
            total, days = d.get("total", 0), d.get("search_date_limit_days")
            since = f" in the last {plural(days, 'day')}" if isinstance(days, int) and days > 0 else ""
            r["facts"].append(fact("urlscan.io scans", f"{total}{since}"))
            title = next((str(x["page"]["title"]) for x in d.get("results") or [] if isinstance(x, dict) and (x.get("page") or {}).get("title") and ("." + str(x["page"].get("domain"))).endswith("." + domain)), "")
            if title:
                r["facts"].append(fact("Page title", title[:90]))
            r["scans"] = d.get("results") or []
            check(f"Screenshot {domain}", sites.picture, domain, d.get("results") or [], r, case_dir)
            check(f"Copies of {domain}", traces.copies, domain, title, r)
            check(f"FDIC banks {domain}", traces.real_bank, domain, title, r)
            r["title"] = title
            if total == 0:
                r["signals"].append(sig("info", f"Nobody has scanned this site on urlscan.io{since}, which is typical of new or obscure sites"))

        def virustotal():
            status, d, _ = look("https://www.virustotal.com/api/v3/domains/" + domain, headers={"x-apikey": os.environ["VT_API_KEY"]})
            stats = (((d or {}).get("data") or {}).get("attributes") or {}).get("last_analysis_stats") or {}
            if status != 200:
                raise RuntimeError(f"HTTP {status}")
            bad = stats.get("malicious", 0) + stats.get("suspicious", 0)
            r["facts"].append(fact("VirusTotal", f"{bad} of {sum(stats.values()) or '?'} engines flag it"))
            if bad >= 3:
                r["signals"].append(sig("bad", f"{bad} security vendors flag this site", "reports"))
            elif bad:
                r["signals"].append(sig("warn", f"{plural(bad, 'security vendor')} flag this site", "reports"))

        jobs = [(f"Domain age {domain}", age), (f"Hosting {domain}", hosting), (f"urlscan {domain}", urlscan), (f"Sucuri SiteCheck {domain}", lambda: sites.sitecheck(domain, r)),
                (f"Cloudflare safety filter {domain}", lambda: blocked("Cloudflare", lambda: sources.security_dns(host))), (f"Google safety page {domain}", lambda: sites.google_page(domain, r)),
                (f"Popularity {domain}", lambda: sites.visits(domain, r)), (f"Artists Against 419 {domain}", lambda: traces.fake_site(domain, r))]
        if os.environ.get("VT_API_KEY"):
            jobs.append((f"VirusTotal {domain}", virustotal))
        jobs += [(f"Norton Safe Web {domain}", lambda: blocked("Norton", lambda: sites.norton(host))), (f"SURBL {domain}", lambda: blocked("SURBL", lambda: sites.surbl(domain)))]
        jobs += [(f"{name} safety filter {domain}", lambda name=name, url=url, no=no: blocked(name, lambda: sites.filtered(host, name, url, no))) for name, url, no in sites.FILTERS]
        run_parallel(jobs, workers=6)
        r["signals"] += sites.filter_signal(sorted(blocks), len(asked))
        scans = r.pop("scans", [])
        if not (r.get("rank") or 10**9) <= 200_000:   # strangers mark banks and big shops too
            traces.scan_tags(scans, r)
        check(f"Licensed crypto firms {domain}", sites.licence, host, domain, r)
        fake = sites.imitates(host, domain)
        if fake and (r.get("rank") or (r["registered"] and days_since(parse_date(r["registered"])) > 8 * 365)):   # fakes are new and nobody visits them
            fake = None if fake["level"] != "bad" else sig("warn", fake["text"] + ". It is " + ("one of the million most visited sites" if r.get("rank") else "an old site") + ", so it may be a firm of its own", "copies")
        if fake:
            r["signals"].append(fake)
        check(f"Known exchanges {domain}", sites.exchange, host, domain, r.pop("title", ""), r)
        if not (r.get("rank") or 10**9) <= 200_000:   # a newspaper writes about guaranteed profit too
            check(f"Words on {domain}", onpage.site, r, scans, case_dir, case, onpage.known_about(case))
        checked = [n for n, _ in WATCHLISTS if watch.get(n)]
        label = re.sub(r"[^a-z0-9]", "", domain.split(".")[0])
        for name in checked:
            if domain in watch[name]["domains"]:
                r["signals"].append(sig("bad", f"Listed on the {name}", "reports"))
            elif label in watch[name]["names"]:
                r["signals"].append(sig("warn", f"The {name} has a company called \"{watch[name]['names'][label]}\". The list doesn't give its address, so check it's the same one"))
        if checked or official_read:
            r["facts"].append(fact("Official warning lists checked", len(checked) + official_read))
        if lists_read:
            r["facts"].append(fact("Scam lists checked", lists_read))
        for name in sorted(set(official.get(host, []) + official.get(domain, []))):
            if (r.get("rank") or 10**9) <= 100_000:   # regulators also list one bad page on a site everyone uses
                r["signals"].append(sig("warn", f"On the warning list of {name}. It is also one of the 100,000 most visited sites, so the warning may be about one page on it, or about a service that isn't licensed there", "reports"))
                continue
            if "rank" not in r and not (r["registered"] and days_since(parse_date(r["registered"])) < 5 * 365):   # couldn't see how well known it is
                r["signals"].append(sig("warn", f"On the warning list of {name}. How well known the site is couldn't be checked, and regulators sometimes list one bad page on a site everyone uses", "reports"))
                continue
            settled = r.get("rank") or (r["registered"] and days_since(parse_date(r["registered"])) > 3 * 365)
            if name.startswith("Turkey"):
                r["signals"].append(sig("warn", f"On the warning list of {name}. Ordinary sites that were hacked for a while are on it too, so this alone isn't proof", "reports"))
                continue
            abroad = name.startswith("Malaysia") or name.startswith(("Russia",) + warned.ABROAD) and settled   # brokers with a licence in other countries are on those as well
            r["signals"].append(sig("warn", f"On the warning list of {name}. Large companies that are licensed in other countries are on it too", "reports") if abroad else sig("bad", f"On the warning list of {name}", "reports"))
        on = sorted(set(scam.get(host, []) + scam.get(domain, [])))
        if on:
            r["signals"].append(sources.scam_list_signal(on))
        return settle(r)

    mine = list(case.get("links") or [])
    others = [l for l in extra if l not in mine]
    room = max(0, MAX_LINKS - len(mine))   # the ones typed in are always checked
    if len(others) > room:
        LIMITS.append(f"{plural(len(others) - room, 'more link')} from the chat {'was' if len(others) - room == 1 else 'were'} not checked. Add the ones that matter yourself")
    todo = [(l, "you") for l in mine] + [(l, "photo") for l in pictured if l not in mine and l not in others][:MAX_LINKS] + [(l, "chat") for l in others[:room]]
    there = {registrable(host_of(l if re.match(r"^https?://", l, re.I) else "http://" + l)) for l, _ in todo}
    todo += [(d, "email") for d in mailed if registrable(d) not in there]
    if todo:
        run_parallel([(f"Watchlist: {n}", lambda n=n, u=u: load_one(n, u)) for n, u in WATCHLISTS], workers=3)
        hosts = {l: host_of(l if re.match(r"^https?://", l, re.I) else "http://" + l) for l, _ in todo}
        short = [l for l, h in hosts.items() if h in SHORTENERS]   # opened first, or the lists would be searched for "bit.ly"
        with ThreadPoolExecutor(max_workers=4) as pool:
            opened.update(zip(short, pool.map(open_short, short)))
        hosts = set(hosts.values()) | {host_of(hops[-1]) for hops, _, _ in opened.values() if hops}
        hosts |= {registrable(h) for h in hosts if h}
        hosts = {h for h in hosts if h and h not in MAJOR_SITES | SHARED_SITES | HOSTED | SHORTENERS}
        scam, lists_read = sources.scam_lists(hosts)
        official, official_read = traces.official_lists(hosts)
    def safe(item):
        """One link that trips something up must not take the other results down with it."""
        try:
            return one(*item)
        except Exception as exc:
            CHECKS.append({"name": f"Link {item[0][:40]}", "status": "error", "detail": f"{type(exc).__name__}: {exc}"[:200]})
            return {"input": item[0], "final": item[0], "domain": "", "hops": [], "facts": [], "links": [], "source": item[1], "country": "",
                    "registered": "", "expanded": True, "signals": [sig("info", "This link couldn't be checked")]}
    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(safe, todo))


# ---------------------------------------------------------------- money

HIGH_TURNOVER = "High turnover with a low balance. Scam collection wallets look like this, and so do exchange and everyday wallets"
USDT = "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t"   # the Tether contract on Tron


def wallet_checks(case, extra=()):
    def usd(n):
        return f"${n:,.0f}" if isinstance(n, (int, float)) else "?"

    def one(addr, source):
        addr = coins.tidy(addr)
        w = {"address": addr, "chain": "", "facts": [], "signals": [], "source": source, "first_used": "", "links": [
            {"label": "Chainabuse reports", "url": "https://www.chainabuse.com/address/" + addr}]}
        w["chain"], right = coins.coin(addr)
        if not w["chain"]:
            w["signals"].append(sig("info", "Not the format of a Bitcoin, Ethereum, Tron, TON, Solana, XRP, Litecoin, Dogecoin, Cardano or Stellar address. Check it was copied in full"))
            return w
        if right is False and w["chain"].startswith("Eth"):   # it still leads to the same wallet, so the lookups go on
            w["wrong"] = True
            w["signals"].append(sig("info", "The capital letters in this address don't fit together, so a character in it may be wrong. Compare it with the message it came from"))
        elif right is False:
            w["wrong"] = True
            w["signals"].append(sig("info", f"This address has a mistake in it: the check built into {w['chain'].split(' /')[0]} addresses doesn't come out right, so a character is wrong or missing. It wasn't looked up. Compare it with the message it came from"))
            return w
        if w["chain"] == "Monero":
            w["signals"].append(sig("info", "Monero keeps every payment secret, so nobody can look up what this wallet did. Exchanges in many countries stopped selling it for that reason"))

        def blockchair(chain):
            status, d, _ = look(f"https://api.blockchair.com/{chain}/dashboards/address/{addr}?limit=0", timeout=20)
            if status != 200 or not isinstance(d, dict):
                raise RuntimeError(f"HTTP {status}")
            a = (next(iter((d.get("data") or {}).values()), None) or {}).get("address")
            if not isinstance(a, dict) or a.get("transaction_count") is None:
                raise RuntimeError("the answer had no numbers in it")
            txs = a.get("transaction_count") or 0
            # Its Ethereum answers can say 0 transactions for a wallet full of money, so a 0 is only believed for Bitcoin.
            sure = chain == "bitcoin" or chain == "dogecoin" and a.get("balance_usd") is not None
            if txs or chain == "bitcoin":
                w["facts"].append(fact("Transactions", f"{txs:,}"))
            if a.get("received_usd") is not None and (txs or sure):
                w["facts"].append(fact("Total received", usd(a["received_usd"])))
            if a.get("balance_usd") is not None and sure:   # for Ethereum, Blockscout says it better
                w["facts"].append(fact("Balance now", usd(a["balance_usd"])))
            first = parse_date((a.get("first_seen_receiving") or "").replace(" ", "T"))
            if first:
                w["facts"].append(fact("First used", f"{iso_day(first)} ({age_text(first)})"))
                w["first_used"] = iso_day(first)
            if txs == 0 and sure and not a.get("received_usd"):
                w["signals"].append(sig("info", "This wallet has never been used"))
            elif txs == 0 and not sure:
                w["signals"].append(sig("info", "Its activity isn't in the free data. Open it on Etherscan to see it"))
            if txs > 50 and (a.get("balance_usd") or 0) < 0.05 * (a.get("received_usd") or 0):
                w["signals"].append(sig("info", HIGH_TURNOVER))
            w["links"].append({"label": "Blockchair", "url": f"https://blockchair.com/{chain}/address/{addr}"})

        def bitcoin():
            """Blockchair knows when it was first used, but turns people away quickly. Mempool.space is the backup."""
            try:
                return blockchair("bitcoin")
            except RuntimeError:
                pass
            status, d, _ = look(f"https://mempool.space/api/address/{addr}", timeout=20)
            c = (d or {}).get("chain_stats") if status == 200 and isinstance(d, dict) else None
            if not c:
                raise RuntimeError(f"HTTP {status}")
            txs, got, spent = c.get("tx_count", 0), c.get("funded_txo_sum", 0), c.get("spent_txo_sum", 0)
            w["facts"] += [fact("Transactions", f"{txs:,}"), fact("Total received", f"{got / 1e8:,.4f} BTC"), fact("Balance now", f"{(got - spent) / 1e8:,.4f} BTC")]
            if txs == 0:
                w["signals"].append(sig("info", "This wallet has never been used"))
            if txs > 50 and got - spent < 0.05 * got:
                w["signals"].append(sig("info", HIGH_TURNOVER))
            w["links"].append({"label": "Mempool.space", "url": f"https://mempool.space/address/{addr}"})

        def tron():
            status, d, _ = look("https://api.trongrid.io/v1/accounts/" + addr, timeout=20)
            if status != 200 or not isinstance(d, dict) or not isinstance(d.get("data"), list):
                raise RuntimeError(f"HTTP {status}")
            w["links"].append({"label": "Tronscan", "url": "https://tronscan.org/#/address/" + addr})
            if not d["data"]:
                w["signals"].append(sig("info", "Tron has no record of this wallet ever being used"))
                return
            d = d["data"][0]
            usdt = next((t[USDT] for t in d.get("trc20") or [] if USDT in t), None)
            if str(usdt or "").isdigit():
                w["facts"].append(fact("USDT balance now", f"${int(usdt) / 1e6:,.2f}"))
            if d.get("create_time"):
                made = datetime.fromtimestamp(d["create_time"] / 1000, timezone.utc)
                w["facts"].append(fact("Created", f"{iso_day(made)} ({age_text(made)})"))
                w["first_used"] = iso_day(made)

        def chainabuse():
            token = base64.b64encode(f"{os.environ['CHAINABUSE_KEY']}:{os.environ['CHAINABUSE_KEY']}".encode()).decode()
            status, d, _ = look("https://api.chainabuse.com/v0/reports?address=" + addr, headers={"Authorization": "Basic " + token})
            if status != 200:
                raise RuntimeError(f"HTTP {status}")
            n = sum(1 for x in d if isinstance(x, dict)) if isinstance(d, list) else int((d or {}).get("count") or 0)
            w["facts"].append(fact("Chainabuse reports", n))
            if n:
                w["signals"].append(sig("bad", f"Reported {plural(n, 'time')} on Chainabuse as a scam address", "reports"))

        jobs = []
        if w["chain"] == "Bitcoin":
            jobs.append(("Bitcoin wallet", bitcoin))
        elif w["chain"].startswith("Ethereum"):
            jobs.append(("Blockchair ETH", lambda: blockchair("ethereum")))
            w["links"].append({"label": "Etherscan", "url": "https://etherscan.io/address/" + addr})
        elif w["chain"] == "Dogecoin":
            jobs.append(("Dogecoin wallet", lambda: blockchair("dogecoin")))
        elif w["chain"] in ("Litecoin", "XRP", "Solana", "Cardano", "Stellar"):
            name, page = {"Cardano": ("Cardanoscan", "https://cardanoscan.io/address/"), "Stellar": ("StellarExpert", "https://stellar.expert/explorer/public/account/"), "Litecoin": ("Litecoin explorer", "https://litecoinspace.org/address/"), "XRP": ("XRPScan", "https://xrpscan.com/account/"), "Solana": ("Solscan", "https://solscan.io/account/")}[w["chain"]]
            w["links"].append({"label": name, "url": page + addr})
        elif w["chain"] == "TON":
            w["links"].append({"label": "Tonviewer", "url": "https://tonviewer.com/" + addr})
        else:
            jobs.append(("Tron wallet", tron))
            w["signals"].append(sig("info", "Tron (usually USDT) is the chain most often used for pig-butchering payments, and for ordinary transfers too"))
        if os.environ.get("CHAINABUSE_KEY"):
            jobs.append(("Chainabuse", chainabuse))
        jobs += sources.wallet_jobs(w)
        run_parallel(jobs, workers=4)
        if any(f["label"] == "Dollar coins received" for f in w["facts"]):
            w["signals"] = [s for s in w["signals"] if "isn't in the free data" not in s["text"]]
        w["signals"].append(sig("warn", "Crypto payments can't be reversed or traced back to a person"))
        return settle(w)

    mine = list(dict.fromkeys(filter(None, map(coins.tidy, case.get("wallets") or []))))
    others = [a for a in extra if a not in mine]
    room = max(0, MAX_WALLETS - len(mine))
    if len(others) > room:
        LIMITS.append(f"{plural(len(others) - room, 'more crypto address', 'more crypto addresses')} from the chat {'was' if len(others) - room == 1 else 'were'} not checked. Add the ones that matter yourself")
    todo = [(a, "you") for a in mine] + [(a, "chat") for a in others[:room]]
    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(lambda t: one(*t), todo))


@offline_ok
def iban_checks(case, found=None, cards=()):
    """The accounts they typed in, and with found (what the chat has, by kind) the ones from the chat."""
    found = found or {}
    loc_country = country_of(case.get("location", ""))
    mine = [v for kind, v in money.all_typed(case) if v and kind in ("ibans", "accounts")]
    # In a chat, letters and digits can look like an IBAN by accident. Those fail the checksum.
    theirs = [i for i in dict.fromkeys(map(true_iban, found.get("ibans", []))) if i and i not in mine]
    out, more = money.bank_numbers(case, found, cards)
    numbers, out = out, []
    for iban in (mine + theirs)[:8]:
        cc = iban[:2]
        r = {"iban": " ".join(iban[i:i + 4] for i in range(0, len(iban), 4)), "country": country_name(cc), "cc": cc, "valid": False, "signals": [], "source": "chat" if iban in theirs else "you"}
        out.append(r)
        if iban.isdigit():
            r.update(iban=iban, cc="", country="", what="Account number")
            r["signals"].append(sig("info", "A plain account number doesn't say which bank or country it is from. It is compared with the accounts on warning lists, and with your other cases"))
            continue
        if cc not in IBAN_LEN:
            r["signals"].append(sig("info", f"\"{cc}\" isn't a country code we know for IBANs. The US, Canada, Australia and much of "
                                            "Africa and Asia use other account formats"))
            continue
        if len(iban) != IBAN_LEN[cc]:
            r["signals"].append(sig("warn", f"Wrong length for {the_country(cc)}: {len(iban)} characters, should be {IBAN_LEN[cc]}. Check it was copied in full"))
            continue
        digits = "".join(str(int(ch, 36)) for ch in iban[4:] + iban[:4])
        r["valid"] = int(digits) % 97 == 1
        if not r["valid"]:
            r["signals"].append(sig("warn", "The checksum fails, so the number is mistyped or invalid"))
        else:
            r["signals"].append(sig("info", f"Valid format. The account is held in {the_country(cc)}"))
            if loc_country and loc_country != cc:
                r["signals"].append(sig("warn", f"The account is in {the_country(cc)}, but they say they live in {the_country(loc_country)}", "place"))
    run_parallel([(f"Bank of {r['iban'][:9]}", lambda r=r: traces.bank(r)) for r in out if r["valid"]] + more, workers=3)
    return out + numbers


# ---------------------------------------------------------------- documents & MRZ

def _doc_time(s):
    """Parse an ExifTool or PDF date to (datetime in UTC when a zone is given, has_zone)."""
    m = re.match(r"(\d{4})[:\-](\d{2})[:\-](\d{2})[ T](\d{2}):(\d{2})(?::(\d{2}))?\s*(Z|[+\-]\d{2}:?\d{2})?", str(s or ""))
    if not m:
        return None, False
    y, mo, d, h, mi, sec, tz = m.groups()
    try:
        dt = datetime(int(y), int(mo), int(d), int(h), int(mi), int(sec or 0))
    except ValueError:
        return None, False
    if tz and tz != "Z":
        minutes = int(tz[1:3]) * 60 + int(tz[-2:])
        if minutes > 14 * 60:   # no clock on earth shows that
            return dt, False
        try:
            return dt - (1 if tz[0] == "+" else -1) * timedelta(minutes=minutes), True
        except OverflowError:
            return None, False
    return dt, bool(tz)


class Locked(Exception):
    pass


def kind_of(path, start):
    """What a document is by its content, since the name can say anything: "pdf", "office" (Word, LibreOffice and the like), "rtf", "text" or ""."""
    if b"%PDF-" in start[:1024]:
        return "pdf"
    if start[:4] == b"PK\x03\x04":
        return "office"
    if start[:5] == b"{\\rtf":
        return "rtf"
    return "text" if path.lower().endswith((".txt", ".md", ".csv")) and b"\0" not in start else ""


def office_text(path):
    """The words in a Word or LibreOffice file."""
    try:
        with zipfile.ZipFile(path) as z:
            part = next((n for n in ("word/document.xml", "content.xml") if n in z.namelist()), "")
            raw = z.open(part).read(20 << 20).decode("utf-8", "replace") if part else ""
    except (zipfile.BadZipFile, zlib.error, NotImplementedError, RuntimeError, EOFError):   # RuntimeError: it has a password
        return ""
    raw = re.sub(r"<(?:/w:p|/text:p|/text:h|w:br|w:cr|text:line-break)\b[^<>]*>", "\n", raw)
    return html_lib.unescape(re.sub(r"<[^<>]*>", "", re.sub(r"<(?:w:tab|text:tab|text:s)\b[^<>]*>", " ", raw)))[:200_000]


def rtf_text(raw):
    raw = re.sub(r"\{\\(?:fonttbl|colortbl|stylesheet|info|\*)[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", "", raw.decode("latin-1"))
    raw = re.sub(r"\\'([0-9a-f]{2})", lambda m: bytes.fromhex(m.group(1)).decode("cp1252", "replace"), raw)
    return re.sub(r"[{}]|\\[a-z]+-?\d* ?|\\\W", "", re.sub(r"\\(?:par|line)\b ?", "\n", raw))[:200_000]


def document_text(path):
    """The words in a PDF. A scanned one has none, so then its first two pages are read as pictures."""
    if not shutil.which("pdftotext"):
        return ""
    run = subprocess.run(["pdftotext", "-l", "10", path, "-"], capture_output=True, timeout=30)
    if b"password" in run.stderr.lower():
        raise Locked
    text = run.stdout.decode("utf-8", "replace")
    if len(re.findall(r"[A-Za-z]{3,}", text)) >= 6 or not (shutil.which("pdftoppm") and shutil.which("tesseract")):
        return text[:200_000]
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["pdftoppm", "-l", "2", "-r", "150", "-png", path, os.path.join(tmp, "p")], capture_output=True, timeout=60)
        return "\n".join(subprocess.run(["tesseract", os.path.join(tmp, f), "-"], capture_output=True, timeout=60).stdout.decode("utf-8", "replace") for f in sorted(os.listdir(tmp)))


def read_document(d, text, claimed="", own=""):
    """What the words of a document say: phrases from invented papers, and the addresses, numbers and links in it. claimed and own: the name and address they gave, which are on real papers too."""
    d["signals"] += clues.paper(text)
    clean = lambda kind, flags=0: list(dict.fromkeys(h.rstrip(".,;:!?") for h in re.findall(chat.FOUND[kind], text[:50_000], flags)))   # noqa: E731
    mails, phones = clean("emails", re.I)[:4], [p for p in clean("phones") if p.startswith("+") and 9 <= len(re.sub(r"\D", "", p)) <= 15][:4]
    d["emails"], d["phones"] = [m.lower() for m in mails], ["+" + re.sub(r"\D", "", p) for p in phones]
    d["banks"] = ([i for i in map(true_iban, clean("ibans")) if i] + clean("accounts"))[:6]
    d["urls"] = [u for u in clean("links", re.I) if re.match(r"https?://|www\.", u, re.I)][:5]
    d["facts"] += [fact(label, ", ".join(found)) for label, found in (("Email addresses in it", mails), ("Phone numbers in it", phones), ("Links in it", d["urls"])) if found]
    parts = [fold(p) for p in claimed.split() if len(p) > 2]
    plain = lambda m: re.sub(r"[^a-z]", "", fold(m.split("@")[0]))   # noqa: E731
    theirs = lambda m: m.lower() == own.lower() or len(parts) > 1 and plain(m) in ("".join(parts), "".join(parts[::-1]), parts[0] + parts[-1], parts[-1] + parts[0], parts[0][:1] + parts[-1])   # noqa: E731
    free = next((m for m in mails if m.rsplit("@", 1)[1].lower() in FREE_MAIL and not theirs(m)), "")
    if free and (office := clues.sender_of(text)):
        d["signals"].append(sig("bad", f"It says it is from {office}, but the address in it is {free}. Real ones write from their own address, never from a free one", "edited"))


def pdf_words(raw, coded=None):
    """A string from inside a PDF as text: with its escapes taken out, and read as UTF-16 when it says so."""
    if coded is not None:
        digits = re.sub(rb"\s", b"", coded)
        raw = bytes.fromhex((digits + b"0" * (len(digits) % 2)).decode())
    else:
        raw = re.sub(rb"\\([0-7]{1,3}|.)", lambda m: bytes([int(m.group(1), 8) & 255]) if m.group(1)[:1] in b"01234567" else {b"n": b"\n", b"r": b"\r", b"t": b"\t"}.get(m.group(1), m.group(1)), raw, flags=re.S)
    return " ".join((raw[2:].decode("utf-16-be", "ignore") if raw.startswith(b"\xfe\xff") else raw.decode("latin-1")).split())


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
        case = json.load(f)
        claimed, own = str(case.get("name") or ""), str(case.get("email") or "")
    try:
        with open(os.path.join(case_dir, "results", "photos.json"), encoding="utf-8") as f:   # pictures of documents have been read already
            pictured = json.load(f).get("read") or {}
    except (OSError, ValueError, AttributeError):
        pictured = {}
    out = []
    def one(name):
        m = meta.get(name)
        path = os.path.join(doc_dir, name)
        with open(path, "rb") as f:
            blob = f.read(32 << 20)
        kind, locked = kind_of(path, blob[:2048]), False
        if m and kind == "office" or m and str(m.get("FileType")) in ("DOC", "XLS", "PPT"):   # there "Creator" is a person and not a program
            m = dict(m)
            m["Author"], m["Creator"] = m.get("Author") or m.pop("Creator", ""), m.get("Application") or m.get("Generator") or ""
        elif m is None or not any(m.get(k) for k in ("Author", "Creator", "Producer", "Software", "CreatorTool")):
            # No ExifTool, or a file it couldn't follow (often a sign of odd editing): read the PDF info dictionary directly.
            m = dict(m or {})
            for key in ("Producer", "Creator", "Author", "Title", "CreationDate", "ModDate") if b"/Encrypt" not in blob else ():   # in a locked one they are scrambled
                hit = re.search(rb"/" + key.encode() + rb"\s*(?:\(((?:\\.|[^\\)]){1,400})\)|<([0-9A-Fa-f\s]{2,800})>)", blob[:8 << 20], re.S)
                if hit:
                    val = pdf_words(hit.group(1), hit.group(2))
                    stamp = re.match(r"D:(\d{4})(\d{2})(\d{2})(\d{2})?(\d{2})?(\d{2})?([Z+\-][\d']*)?", val)
                    if stamp:  # PDF date, e.g. D:20261020101500+02'00'
                        g = [x or "00" for x in stamp.groups()[:6]]
                        tz = (stamp.group(7) or "").replace("'", ":").rstrip(":")
                        val = "{}-{}-{} {}:{}:{}".format(*g) + tz
                    m.setdefault({"CreationDate": "CreateDate", "ModDate": "ModifyDate"}.get(key, key), val)
        d = {"file": name, "facts": [], "signals": [], "sha256": sha256(path), "author": "", "created": "", "ids": clues.camera_ids(m)}
        for label, keys in (("Author", ("Author", "Artist")), ("Made with", ("CreatorTool", "Creator", "Software")),
                            ("PDF producer", ("Producer",)), ("Title", ("Title",)), ("Last saved by", ("LastModifiedBy",)), ("Company", ("Company",)), ("Created", ("CreateDate", "DateTimeOriginal")),
                            ("Modified", ("ModifyDate", "MetadataDate"))):
            val = next((str(m[k]) for k in keys if m.get(k)), "")
            if val and not any(f["value"] == val for f in d["facts"]):
                d["facts"].append(fact(label, val[:120]))
        tools = " ".join(str(m.get(k, "")) for k in ("CreatorTool", "Creator", "Producer", "Software", "HistorySoftwareAgent")).lower()
        hit = next((e for e in DOC_EDITORS if re.search(rf"\b{e}(?![a-z])", tools)), None)   # Canvas is a school's program
        c, c_zone = _doc_time(m.get("CreateDate"))
        mod, m_zone = _doc_time(m.get("ModifyDate"))
        if c:
            d["created"] = c.date().isoformat()
        if c and mod and c_zone == m_zone:  # mixing zoned and unzoned stamps gives false gaps
            gap = abs((mod - c).total_seconds())
            if gap > 120:
                when = f"{plural(int(gap // 86400), 'day')} after it was created" if gap >= 86400 else "later the same day"
                d["signals"].append(sig("warn" if gap >= 86400 and kind == "pdf" else "info",   # letters and forms in Word are saved many times
                                        f"Saved again {when}. Scanning or re-saving does this, and so does editing"))
        author = next((str(m[k]) for k in ("Author", "Artist") if m.get(k)), "")
        if looks_like_name(author) and not aliases.no_person(author) and not re.search(r"\b(?:user|admin\w*|department|dept|office|scanner|owner|guest|default|system|service|support|team|author|unknown|microsoft|windows|adobe|canva|apple|hp|dell|lenovo|acer|asus|canon|epson|xerox|ricoh|payroll|accounting|human resources)\b", author, re.I):
            d["author"] = author
            if claimed and names_match(author, claimed) is False:
                d["signals"].append(sig("info", f"The file's author field says \"{author}\". That is whoever's software saved it", "name"))
        try:
            words = document_text(path) if kind == "pdf" else office_text(path) if kind == "office" else rtf_text(blob[:4 << 20]) if kind == "rtf" else blob[:200_000].decode("utf-8", "replace") if kind == "text" else ""
        except Locked:
            words, locked = "", True
            d["signals"].append(sig("info", "The PDF is locked with a password, so the words in it weren't checked. Open it with the password, print it to a new PDF and add that one"))
        except (OSError, subprocess.SubprocessError):
            words = ""
            d["signals"].append(sig("info", "The words in it couldn't be read"))
        if not d["facts"] and not locked and not words.strip():
            readable = os.path.getsize(path) > 0 and not m.get("Error") and (m.get("FileType") or kind)
            d["signals"].append(sig("info", "No metadata (removed, or a plain scan or screenshot)" if readable else "The file is empty, so there was nothing to check" if not os.path.getsize(path) else
                                    "The details inside couldn't be read. Either the file is damaged, or ExifTool isn't installed (./catfish-check.sh setup)"))
        if kind == "pdf":
            saves = blob.count(b"%%EOF") - (b"/Linearized" in blob[:2048])
            if saves >= 2:
                d["signals"].append(sig("info", f"The file was saved in {saves} steps, so something was added after it was first made. Signing or filling in a form does that too"))
        if words.strip():
            read_document(d, words, claimed, own)
        elif isinstance(pictured, dict) and isinstance(pictured.get(d["sha256"]), dict):
            read_document(d, str(pictured[d["sha256"]].get("text") or ""), claimed, own)
        if hit:
            read = words if words.strip() else str((pictured.get(d["sha256"]) or {}).get("text") or "") if isinstance(pictured.get(d["sha256"]), dict) else ""
            home_made = hit in ("canva", "affinity", "inkscape") and read.strip() and not OFFICIAL_PAPER.search(name.replace("_", " ") + " " + read)   # a CV or a plumber's bill is made there every day
            d["signals"].append(sig("info", f"Made with {hit.title()}, like many CVs, invitations and bills of small firms. A bank, a court or an office wouldn't use it", "edited") if home_made else
                                sig("warn", f"Made or edited with {hit.title()}. Banks, courts and government offices rarely issue documents from this kind of tool", "edited"))
        return d

    for name in files:
        try:
            out.append(one(name))
        except Exception as exc:   # one damaged or booby-trapped file mustn't take the findings about the others with it
            print(f"  ! {name}: {type(exc).__name__}", file=sys.stderr)
            out.append({"file": name, "facts": [], "signals": [sig("warn", "This file couldn't be read, because something in it is damaged or was made to break programs. Ask for it again as a PDF or a photo", "edited")], "sha256": "", "author": "", "created": "", "ids": [], "unread": True})
    return out


def mrz_digit(s):
    total = 0
    for i, ch in enumerate(s):
        v = 0 if ch == "<" else int(ch) if ch.isdigit() else ord(ch) - 55
        total += v * (7, 3, 1)[i % 3]
    return str(total % 10)


@offline_ok
def mrz_checks(case):
    raw = re.sub(r"[^A-Z0-9<]", "", (case.get("mrz") or "").upper().replace("«", "<"))
    if not raw:
        return None
    out = {"type": "", "fields": [], "signals": [], "valid": False, "holder": "", "number": ""}
    notes = []
    if len(raw) == 72 and raw.startswith("IDFRA") and raw[36:48].isdigit():   # French ID cards until 2021 have an order of their own
        l1, l2 = raw[:36], raw[36:]
        out["type"] = "French ID card (2 lines)"
        names, issuer, nationality = l1[5:30].rstrip("<") + "<<" + l2[13:27].replace("<<", "<"), "FRA", "FRA"
        number, dob, sex, expiry = l2[0:12], l2[27:33], l2[34], "<<<<<<"
        checks = [("Document number", number, l2[12]), ("Date of birth", dob, l2[33]), ("Overall", l1 + l2[:35], l2[35])]
    elif len(raw) in (72, 88) and raw[0] == "V":   # a visa has no check over everything, and the end is free for the country to use
        half = len(raw) // 2
        l1, l2 = raw[:half], raw[half:]
        out["type"] = "Visa"
        names, issuer = l1[5:], l1[2:5]
        number, dob, sex, expiry, nationality = l2[0:9], l2[13:19], l2[20], l2[21:27], l2[10:13]
        checks = [("Document number", number, l2[9]), ("Date of birth", dob, l2[19]), ("Expiry date", expiry, l2[27])]
    elif len(raw) == 88:
        l1, l2 = raw[:44], raw[44:]
        out["type"] = "Passport"
        names, issuer = l1[5:], l1[2:5]
        number, dob, sex, expiry, nationality = l2[0:9], l2[13:19], l2[20], l2[21:27], l2[10:13]
        checks = [("Document number", number, l2[9]), ("Date of birth", dob, l2[19]), ("Expiry date", expiry, l2[27]),
                  ("Overall", l2[0:10] + l2[13:20] + l2[21:43], l2[43])]
        if l2[28:42].strip("<"):
            checks.insert(3, ("Personal number", l2[28:42], l2[42]))
    elif len(raw) == 72:
        l1, l2 = raw[:36], raw[36:]
        out["type"] = "ID card (2 lines)"
        names, issuer = l1[5:], l1[2:5]
        number, dob, sex, expiry, nationality = l2[0:9], l2[13:19], l2[20], l2[21:27], l2[10:13]
        checks = [("Document number", number, l2[9]), ("Date of birth", dob, l2[19]), ("Expiry date", expiry, l2[27]),
                  ("Overall", l2[0:10] + l2[13:20] + l2[21:35], l2[35])]
    elif len(raw) == 90:
        l1, l2, l3 = raw[:30], raw[30:60], raw[60:]
        out["type"] = "ID card (3 lines)"
        names, issuer = l3, l1[2:5]
        number, dob, sex, expiry, nationality = l1[5:14], l2[0:6], l2[7], l2[8:14], l2[15:18]
        checks = [("Date of birth", dob, l2[6]), ("Expiry date", expiry, l2[14]),
                  ("Overall", l1[5:30] + l2[0:7] + l2[8:15] + l2[18:29], l2[29])]
        if l1[14] == "<":  # long document numbers continue into the optional field
            notes.append("This card has a long document number, which is covered by the overall check")
        else:
            checks.insert(0, ("Document number", number, l1[14]))
    else:
        out["signals"].append(sig("info", f"That is {len(raw)} characters. A passport has 2 lines of 44 and an ID card 3 lines of 30 "
                                          "or 2 lines of 36. Retype it exactly, using < for the filler arrows"))
        return out
    surname, _, given = names.partition("<<")
    holder = f"{given.replace('<', ' ').strip()} {surname.replace('<', ' ').strip()}".strip().title()
    out["holder"], out["number"] = holder, number.replace("<", "")
    today = datetime.now()

    def ymd(s, future):
        if not s.isdigit():
            return s
        year = 2000 + int(s[:2])
        if not future and (year, int(s[2:4]), int(s[4:6])) > (today.year, today.month, today.day):
            year -= 100  # nobody is born in the future
        return f"{year}-{s[2:4]}-{s[4:6]}"
    out["fields"] = [fact("Name", holder), fact("Issuing state", issuer.replace("<", "")), fact("Nationality", nationality.replace("<", "")),
                     fact("Document no.", out["number"]), fact("Born", ymd(dob, False)), fact("Sex", sex), fact("Expires", ymd(expiry, True))]
    out["nationality"] = nationality.replace("<", "")
    out["fields"] = [f for f in out["fields"] if f["value"].strip("<")]   # an ID card for an old person has no end date
    failed = [label for label, data, digit in checks if mrz_digit(data) != digit and not (digit == "<" and not data.strip("<"))]
    out["valid"] = not failed
    if failed:
        out["signals"].append(sig("warn", "The built-in check doesn't add up for: " + ", ".join(failed).lower() + ". This is usually a "
                                          "typing slip (O for 0, I for 1). If it still fails after retyping, treat the document as suspect", "edited"))
    else:
        out["signals"].append(sig("info", "The built-in checks add up. That rules out a crude fake, not a stolen or copied real passport"))
    for n in notes:
        out["signals"].append(sig("info", n))
    claimed = case.get("name", "")
    if claimed and names_match(holder, claimed) is False:
        out["signals"].append(sig("warn", f"The name in the document ({holder}) is not the name they gave you ({claimed}). "
                                          "Married and transliterated names can differ", "name"))
    exp = ymd(expiry, True)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", exp) and exp < today.strftime("%Y-%m-%d"):
        out["signals"].append(sig("info", f"The document expired on {exp}"))
    out["signals"].append(sig("info", "Scammers often send passport photos stolen from other victims. Reverse-search the photo page too"))
    return out


# ---------------------------------------------------------------- phone

def phone_checks(case):
    raw = case.get("phone") or ""
    if not raw:
        return None
    out = {"facts": [], "signals": []}
    run_parallel(sources.phone_jobs(case, out), workers=4)
    sources.phone_summary(out)
    if not os.environ.get("IPQS_KEY"):
        return settle(out)

    def ipqs():
        number = re.sub(r"[^0-9+]", "", raw)
        status, d, _ = look(f"https://ipqualityscore.com/api/json/phone/{os.environ['IPQS_KEY']}/{urllib.parse.quote(number)}"
                            f"?country[]={case.get('region', 'US')}")
        if not (d or {}).get("success"):
            raise RuntimeError((d or {}).get("message", f"HTTP {status}"))
        out["facts"].append(fact("IPQS fraud score", f"{d.get('fraud_score')} / 100"))
        for label, key in (("IPQS line type", "line_type"), ("IPQS carrier", "carrier")):
            if d.get(key) and d[key] != "N/A":
                out["facts"].append(fact(label, d[key]))
        if d.get("fraud_score", 0) >= 75 or d.get("recent_abuse"):
            out["signals"].append(sig("bad", "IPQS rates this number as high fraud risk", "reports"))
        if d.get("VOIP"):
            out["signals"].append(sig("warn", "IPQS: internet (VoIP) number"))
            out["voip"] = True
    check("IPQS phone", ipqs)
    return settle(out)


# ---------------------------------------------------------------- main

def chat_found(case_dir):
    """{kind: [what they wrote]} for the links, wallets, bank numbers and so on in the chat, so nothing has to be retyped."""
    try:
        with open(os.path.join(case_dir, "results", "chat.json"), encoding="utf-8") as f:
            found = json.load(f).get("found") or {}
        return {k: [str(x["value"]) for x in rows if isinstance(x, dict) and x.get("value")] for k, rows in found.items() if isinstance(rows, list)}
    except (OSError, ValueError, AttributeError):
        return {}


def own_site(case):
    """The site behind their email address, unless it is one that gives an address to everyone."""
    domain = str(case.get("email") or "").lower().partition("@")[2].strip()
    if not host_of("http://" + domain) or registrable(domain) in FREE_MAIL or re.match(r"(?:hotmail|live|outlook|yahoo|ymail|rocketmail|gmx|msn|aol|icloud|proton|tutanota|mail|email|web|relay|privaterelay)\.", domain):
        return []
    with open(sources.kept("free-mail.json", "https://raw.githubusercontent.com/Kikobeats/free-email-domains/master/domains.json"), encoding="utf-8") as f:   # without the list there is no telling, and a big provider mustn't pass for their own site
        everyone = set(json.load(f))
    return [] if domain in everyone or registrable(domain) in everyone else [domain]


def tidy_sites(case_dir, links):
    """Pictures of sites that are no longer in the case go, so nobody wonders where they belong."""
    folder, wanted = os.path.join(case_dir, "sites"), {os.path.basename(l["shot"]) for l in links if l.get("shot")}
    for f in os.listdir(folder) if os.path.isdir(folder) else []:
        if f.endswith(".png") and f not in wanted:
            os.remove(os.path.join(folder, f))


def photo_links(case_dir):
    """Links in QR codes and in writing on the pictures they sent."""
    try:
        with open(os.path.join(case_dir, "results", "photos.json"), encoding="utf-8") as f:
            read = json.load(f).get("read") or {}
        found = [str(x) for r in read.values() if isinstance(r, dict) for k in ("qr", "links") for x in r.get(k) or [] if k == "links" or re.match(r"https?://", str(x), re.I)]
    except (OSError, ValueError, AttributeError, TypeError):
        return []
    return list(dict.fromkeys(found))


def photo_wallets(case_dir):
    """Crypto addresses in QR codes and in writing on the pictures they sent."""
    try:
        with open(os.path.join(case_dir, "results", "photos.json"), encoding="utf-8") as f:
            read = json.load(f).get("read") or {}
        found = [coins.tidy(x) for r in read.values() if isinstance(r, dict) for k in ("qr", "wallets") for x in r.get(k) or [] if not re.match(r"https?:", str(x), re.I)]
    except (OSError, ValueError, AttributeError, TypeError):
        return []
    return [a for a in dict.fromkeys(found) if (got := coins.coin(a))[0] and got[1] is not False]   # a letter misread from a picture isn't their mistake


def chat_part(case_dir, part):
    try:
        with open(os.path.join(case_dir, "results", "chat.json"), encoding="utf-8") as f:
            return [x for x in json.load(f).get(part) or [] if isinstance(x, dict)]
    except (OSError, ValueError, AttributeError, TypeError):
        return []


def chat_weather(case_dir):
    """What the other person wrote about the weather, with dates."""
    return [s for s in chat_part(case_dir, "weather") if isinstance(s, dict) and re.match(r"\d{4}-\d\d-\d\d", str(s.get("at")))]


def chat_sky(case_dir):
    """What they wrote about the sun and holidays, with the moment."""
    return [s for s in chat_part(case_dir, "sky") if all(isinstance(s.get(k), str) for k in ("at", "utc", "kind", "text")) and isinstance(s.get("n"), int) and re.match(r"\d{4}-\d\d-\d\dT\d\d:\d\d", s["at"]) and parse_date(s["utc"])]


def history(case_dir, new):
    """What changed on their accounts since the last run, with what changed before that. Accounts of usernames no longer in the case are left out."""
    try:
        with open(os.path.join(case_dir, "results", "enrich.json"), encoding="utf-8") as f:
            old = json.load(f)
        assert isinstance(old, dict)
    except (OSError, ValueError, AssertionError):
        return []
    here = {str(p.get("handle")).lower() for p in new["profiles"]} | {u.lower() for u in new.pop("_handles", [])} | {str(w.get("number")) for w in new.get("whatsapp") or []}
    seen = [h for h in old.get("history") or [] if isinstance(h, dict) and str(h.get("handle")).lower() in here]
    if new.get("offline"):
        return seen
    return (seen + [h for h in aliases.changes(old, new, datetime.now().date().isoformat()) if str(h.get("handle")).lower() in here])[-60:]


def main():
    global OFFLINE
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    asked_offline = "--offline" in sys.argv
    OFFLINE = asked_offline
    if len(args) != 1:
        sys.exit(__doc__)
    socket.setdefaulttimeout(15)
    case_dir = os.path.abspath(args[0])
    case = load_case(os.path.join(case_dir, "case.json"))
    if case is None:
        sys.exit("case.json is missing or damaged")
    if case.get("username") and case["username"] not in case.setdefault("usernames", []):
        case["usernames"].insert(0, case["username"])
    os.makedirs(os.path.join(case_dir, "images"), exist_ok=True)
    os.makedirs(os.path.join(case_dir, "results"), exist_ok=True)
    wrote = chat_found(case_dir)
    if wrote.get("addresses") and not case.get("address"):
        case["address"] = wrote["addresses"][0]
    LIMITS.clear()
    SAVED.update(dir=os.path.join(case_dir, "results", "answers"), used=set())
    os.makedirs(SAVED["dir"], mode=0o700, exist_ok=True)
    drop_old_pictures(case_dir, case)

    headers = check("Email headers", header_checks, case, case_dir)
    if headers:
        check("Email origin IP", header_geo, headers)
        check("StopForumSpam address", header_reputation, headers)
    papers = check("Documents", document_checks, case_dir) or []
    behind = check("Site behind their email address", own_site, case) or []
    answer = check("Links", offline_ok(link_checks), case, wrote.get("links", []), photo_links(case_dir) + [u for d in papers for u in d.get("urls", [])], case_dir, behind)
    links = answer or []
    out = {
        "generated": datetime.now().astimezone().isoformat(timespec="seconds"),
        "about": {k: case.get(k) or "" for k in ("name", "phone", "email", "usernames", "variants", "links", "wallets", "ibans", "occupation", "employer", "location", "profile_url")},   # what these answers are about
        "email": email_checks(case, case_dir),
        "headers": headers,
        "phone": phone_checks(case),
        "profiles": profile_checks(case, case_dir),
        "story": check("Story", offline_ok(story_checks), case, [f for f in chat_part(case_dir, "flights") if re.fullmatch(r"\w{2}\d{1,4}", str(f.get("value")))], [s for s in chat_part(case_dir, "ships") if s.get("value")]),
        "links": links,
        "wayback": wayback_checks(case, links),
        "weather": check("Weather", traces.weather, case, chat_weather(case_dir), chat_sky(case_dir)) if chat_weather(case_dir) or chat_sky(case_dir) else None,
        "wallets": check("Wallets", offline_ok(wallet_checks), case, list(dict.fromkeys(wrote.get("wallets", []) + photo_wallets(case_dir)))) or [],
        "ibans": check("IBAN", iban_checks, case, wrote, [c for c in chat_part(case_dir, "cards") if re.fullmatch(r"\d{8}", str(c.get("bin")))]) or [],
        "documents": papers,
        "mrz": check("MRZ", mrz_checks, case),
        "whatsapp": traces.whatsapp(case, wrote, case_dir),
        "known": check("Offline list of what scammers used", offline_ok(traces.on_scam_list), case, wrote, papers, (headers or {}).get("reply_to") or "") or [],
        "listed": (check("SEC list, their contacts", offline_ok(traces.on_sec_list), case, wrote, papers) or []) + (check("French list, their email addresses", offline_ok(traces.on_french_list), case, wrote, papers, (headers or {}).get("reply_to") or "") or [])
        + (check("Australian list, their contacts", offline_ok(warned.on_australian_list), case, wrote, papers) or []) + (check("Accounts reported to Taiwan's police", offline_ok(warned.on_taiwan_list), case, wrote, papers) or []),
    }
    if answer is not None:   # not after a check that broke off
        tidy_sites(case_dir, links)
    out["offline"] = OFFLINE
    out["network_down"] = OFFLINE and not asked_offline
    # Wrapper entries only matter when they fail; the per-lookup entries carry the detail.
    wrappers = {"Links", "Story", "Wallets", "IBAN", "Documents", "MRZ", "Email headers"}
    out["checks"] = [c for c in sorted(CHECKS, key=lambda c: c["name"]) if not (c["name"] in wrappers and c["status"] == "ok")]
    out["limits"] = list(LIMITS)
    out["_handles"] = case.get("usernames") or []
    out["history"] = history(case_dir, out)
    out.pop("_handles", None)
    write_atomic(os.path.join(case_dir, "results", "enrich.json"), json.dumps(out, indent=1, default=str))
    for f in os.listdir(SAVED["dir"]):   # answers about something no longer in the case
        if f not in SAVED["used"]:
            os.remove(os.path.join(SAVED["dir"], f))
    SAVED["dir"] = ""
    bad = sum(1 for c in out["checks"] if c["status"] == "error")
    skipped = sum(1 for c in out["checks"] if c["status"] == "skipped")
    saved = sum(1 for c in out["checks"] if c["status"] == "saved")
    note = " (offline mode)" if asked_offline else " (network unreachable, stopped trying)" if out["network_down"] else ""
    print(f"  {plural(len(out['checks']), 'lookup')}: {len(out['checks']) - bad - skipped - saved} answered, {bad} failed, {skipped} skipped"
          + (f", {saved} using an earlier answer" if saved else "") + note)


sources.E = traces.E = sites.E = onpage.E = records.E = money.E = warned.E = sys.modules[__name__]   # they share one connection check, one cache and one run list
fetch_list = sources.fetch_list

if __name__ == "__main__":
    main()
