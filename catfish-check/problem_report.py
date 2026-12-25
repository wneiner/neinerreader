#!/usr/bin/env python3
"""A short report on which checks worked for a case, safe to paste into a chat or a bug report.

Usage: problem_report.py CASE_DIR

It is built only from fixed words, numbers and known service names. Nothing is copied from the case itself: anything not on
the lists below is counted as "other", so a name, handle, link or file name can't slip through.
"""

import json
import os
import platform
import re
import sys
from collections import Counter, defaultdict

from dashboard import coverage

TOOLS = ("sherlock", "whatsmyname", "maigret", "socialscan", "holehe", "exiftool", "ffmpeg", "ai-model", "twilio", "llm")
SERVICES = ("GitHub", "Reddit", "Telegram", "Gravatar", "Email MX records", "StopForumSpam email", "Disposable email list", "Email domain age (RDAP)", "Email origin IP",
            "Email headers", "Domain age", "Hosting", "Short link", "urlscan", "Wayback", "Tron wallet", "Bitcoin wallet", "Blockchair", "Chainabuse", "VirusTotal", "IPQS phone", "IPQS email", "IPQS",
            "Watchlist: California DFPI Crypto Scam Tracker", "Watchlist: CFTC RED list", "Watchlist: SEC PAUSE list", "Proton", "NPI", "ORCID", "FINRA",
            "Bluesky", "Mastodon", "Keybase", "Duolingo", "X", "Steam", "Chess.com", "Lichess", "Docker Hub", "Hacker News", "dev.to", "Codeforces", "Gravatar name", "Gravatar accounts", "TikTok", "YouTube",
            "SoundCloud", "Linktree", "about.me", "Reddit archive", "Well-known people", "Known data leaks", "Code published with the email", "Throwaway phone numbers", "FTC call complaints",
            "FCC call complaints", "Phone number block", "Scam list", "Cloudflare safety filter", "Sanctioned wallets", "Scam wallet lists", "GoPlus", "Blockscout", "Web3 profile", "TON wallet",
            "Licence register", "New York lawyers", "OpenAlex", "Company register", "Photo places", "Image search", "Web search",
            "Freelancer", "Calendly", "HackerRank", "Mixcloud", "Dailymotion", "Wattpad", "Minds", "eToro", "Vivino", "Speedrun", "Trello", "Substack", "Hugging Face", "Twitch", "iNaturalist", "Pinterest", "PayPal.Me",
            "Posting hours", "Microsoft company name", "StopForumSpam address", "Copies of", "FDIC banks", "Artists Against 419", "Official list", "Australian list", "Fake giveaway wallets", "Register of institutions", "Accounts reported to Taiwan's police", "Frozen by Tether", "Where the money went", "Litecoin wallet", "XRP wallet",
            "Solana wallet", "Bank of", "Reddit reports", "Wikipedia", "Address check", "Weather", "Discord invite", "Telegram link", "WhatsApp group", "App Store", "Google Play", "PayPal page",
            "Tinder", "InterPals", "DateInAsia", "Threads", "Flickr", "Letterboxd", "Clubhouse", "Kick", "Spotify", "GitLab", "Earlier X names", "Seized and ransom wallets", "BNB Chain", "Blocked by Circle", "SpamCalls.net", "Telegram number",
            "Cisco OpenDNS safety filter", "Control D safety filter", "Google safety page", "Popularity", "Known exchanges", "University addresses", "Kickbox throwaway check", "Microsoft address check",
            "Scamhaters United", "Telegram search", "Flight", "Monzo page", "Viber group", "KakaoTalk chat", "LINE group", "Federal prison records", "Justice Department cases", "Federal court cases",
            "Disqus", "Gettr", "WordPress", "Imgur", "DeviantArt", "Tumblr", "osu!", "Untappd", "TradingView", "Farcaster", "Norton Safe Web", "SURBL", "US routing number", "SWIFT code", "UK sort code", "Is it a coin", "Bitcoin Who's Who",
            "AllMyLinks", "Bio Site", "Matrix", "US charity register", "US health register", "WhatsApp", "UK number register", "Bank card", "GoFundMe page", "Map link", "Offline list of what scammers used", "Earlier names of Bluesky", "Earlier names of Steam",
            "BandLab", "Fansly", "Audiomack", "Myspace", "OpenStreetMap", "Lemmy", "Fandom", "Instructables", "Strava", "RoboKiller", "Should I Answer", "Indian bank code", "Screenshot", "Site behind their email address", "Licensed crypto firms", "SEC list", "Public holidays", "Weather archive",
            "Dogecoin wallet", "Cardano wallet", "Stellar wallet", "Ship", "Texas engineers", "Texas prison records",
            "crates.io", "RubyGems", "npm", "Sucuri SiteCheck", "Market of the coin", "Firms in their name", "New York model agencies", "ZIP code", "Earthquakes", "Words on", "Company number on", "Posts of t.me",
            "Links", "Story", "Wallets", "IBAN", "Documents", "MRZ")
SAFE_DETAIL = re.compile(r"\d+ handle\(s\), \d+ failed(, \d+ blocked)?|exit \d+|HTTP (\d{3}|none)|\d+ file\(s\)|not installed( \(setup --with-ai\))?|not requested \(--email-probe\)"
                         r"|--quick|no local images|no phone number|unparseable number")
REASONS = ((r"timed? ?out", "timed out"), (r"Name or service not known|getaddrinfo|name resolution", "address not found"), (r"CERTIFICATE|SSL", "certificate problem"),
           (r"refused", "connection refused"), (r"reset|disconnected", "connection dropped"), (r"proxy|Tunnel", "blocked by a proxy"), (r"Expecting value|JSONDecode", "unreadable answer"))


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError, RecursionError):
        return None


def service(name):
    return next((s for s in sorted(SERVICES, key=len, reverse=True) if str(name).lower().startswith(s.lower())), "other lookup")


def reason(detail):
    detail = str(detail or "")
    code = re.search(r"\bHTTP (?:Error )?(\d{3})\b", detail)
    if code:
        return "HTTP " + code.group(1)
    found = next((words for rx, words in REASONS if re.search(rx, detail, re.I)), None)
    kind = re.match(r"([A-Z][A-Za-z]{2,30}(?:Error|Exception))\b", detail)
    return found or (kind.group(1) if kind else "failed")


def levels(node, out):
    """Counts findings by how serious they are. The words of a finding are never read."""
    if isinstance(node, dict):
        for key in ("signals", "flags"):
            for s in node.get(key) or []:
                if isinstance(s, dict) and s.get("level") in ("bad", "warn", "info"):
                    out[s["level"]] += 1
        for value in node.values():
            levels(value, out)
    elif isinstance(node, list):
        for value in node:
            levels(value, out)


def report(case_dir):
    results = os.path.join(case_dir, "results")
    lines = ["catfish-check problem report (no names, handles, links or messages in here)",
             f"Python {platform.python_version()}, {'WSL' if 'microsoft' in platform.release().lower() else platform.system()}"]
    last = {}
    try:
        with open(os.path.join(results, "runlog.jsonl"), encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    entry = json.loads(line)
                    last[entry["tool"]] = entry
                except (ValueError, KeyError, TypeError, RecursionError):
                    continue
    except OSError:
        lines.append("No run log: the check may not have got that far")
    lines.append("\nTools")
    for tool in TOOLS:
        if tool not in last:
            continue
        e = last[tool]
        detail = str(e.get("detail") or "")
        m = SAFE_DETAIL.match(detail)
        status = e.get("status") if e.get("status") in ("ok", "error", "skipped") else "unknown"
        text = f"  {tool}: {status}, {int(e['seconds']) if isinstance(e.get('seconds'), (int, float)) else '?'}s" + (f", {m.group(0)}" if m else "")
        kinds = {"sherlock": [""], "whatsmyname": [""], "maigret": [""], "socialscan": ["username", "email"], "holehe": ["email"]}.get(tool, [])
        for kind in kinds:
            c = coverage(results, tool, kind)
            if c:
                fooled = load(os.path.join(results, tool, "decoy.json"))
                if isinstance(fooled, dict) and isinstance(fooled.get("sites"), list):
                    text += f"; {len(fooled['sites'])} sites say yes to any name"
                text += f"; {kind + ' ' if len(kinds) > 1 else ''}answered {c['answered']}{'%' if c.get('percent') else ' of ' + str(c['total'])}"
        lines.append(text)
    enrich = load(os.path.join(results, "enrich.json"))
    enrich = enrich if isinstance(enrich, dict) else {}
    seen = defaultdict(Counter)
    photos = load(os.path.join(results, "photos.json"))
    photo_checks = photos.get("checks") if isinstance(photos, dict) else None
    for c in [*(enrich.get("checks") or []), *(photo_checks if isinstance(photo_checks, list) else [])]:
        if isinstance(c, dict):
            seen[service(c.get("name"))]["ok" if c.get("status") == "ok" else "earlier answer used" if c.get("status") == "saved" else "skipped" if c.get("status") == "skipped" else reason(c.get("detail"))] += 1
    lines.append("\nOnline lookups")
    lines += [f"  {name}: " + ", ".join(f"{what} x{n}" if n > 1 else what for what, n in sorted(counts.items())) for name, counts in sorted(seen.items())] or ["  none"]
    lines.append("\nFindings (how many, not what)")
    chat = load(os.path.join(results, "chat.json"))
    for label, node in (("lookups", enrich), ("chat", chat)):
        n = Counter()
        levels(node, n)
        lines.append(f"  {label}: {n['bad']} serious, {n['warn']} caution, {n['info']} notes")
    if isinstance(chat, dict):
        lines.append("  chat file: " + ("could not be read" if chat.get("error") else "couldn't tell who is who" if chat.get("needs_them") else f"{int(chat.get('count') or 0)} messages, "
                                        + ("with dates" if chat.get("first") else "no dates")))
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    if len(sys.argv) != 2 or not os.path.isdir(sys.argv[1]):
        sys.exit(__doc__)
    print(report(os.path.abspath(sys.argv[1])), end="")
