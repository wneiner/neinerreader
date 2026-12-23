#!/usr/bin/env python3
"""Look for a username on the sites in the WhatsMyName list (about 650), as a second opinion on Sherlock and Maigret.

Usage: whatsmyname.py USERNAME FOLDER

Writes FOLDER/USERNAME.csv with the same columns as Sherlock. A site counts as "Claimed" or "Available" only when both its status code and its
text match what the list says to expect; anything else is "Unknown", because a refusal is no answer. Adult sites are left out.
The list is made by volunteers: https://github.com/WebBreacher/WhatsMyName
"""

import csv
import http.client
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import enrich
import sources

LIST = "WebBreacher/WhatsMyName/main/wmn-data.json"
TIMEOUT = 12
WORKERS = 40
SKIP = ("xx NSFW xx", "archived")


def sites():
    with open(sources.kept("whatsmyname.json", LIST), encoding="utf-8") as f:
        data = json.load(f)
    return [s for s in data["sites"] if s.get("cat") not in SKIP and s.get("valid") is not False and str(s.get("uri_check")).startswith(("http://", "https://")) and s.get("e_string")
            and not ("/api" in s["uri_check"] and not s.get("uri_pretty"))]   # a link to raw data is no use to anyone


def verdict(site, status, text):
    """Claimed, Available or Unknown. Both the code and the words have to fit."""
    if status == site.get("e_code") and site["e_string"] in text and not (site.get("m_string") and site["m_string"] in text):
        return "Claimed"
    if status == site.get("m_code") and (site.get("m_string") or "") in text and (site.get("m_string") or status in (404, 410)):
        return "Available"
    return "Unknown"


def ask(site, name):
    if site.get("strip_bad_char"):
        for c in site["strip_bad_char"]:
            name = name.replace(c, "")
    quoted = urllib.parse.quote(name)
    url = site["uri_check"].replace("{account}", quoted)
    body = site.get("post_body")
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Safari/537.36", "Accept-Language": "en", **(site.get("headers") or {})}
    start, status, text = time.time(), 0, ""
    try:
        req = urllib.request.Request(url, data=body.replace("{account}", name).encode() if body else None, headers=headers)
        with urllib.request.build_opener(enrich.NoRedirect).open(req, timeout=TIMEOUT) as r:
            status, text = r.status, r.read(3 << 20).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        try:
            status, text = e.code, e.read(1 << 20).decode("utf-8", "replace")
        except (OSError, http.client.HTTPException):
            status = e.code
    except (OSError, ValueError, http.client.HTTPException):
        pass
    page = (site.get("uri_pretty") or site["uri_check"]).replace("{account}", quoted)
    return [name, site["name"], page, page, verdict(site, status, text) if status else "Unknown", status or "", round(time.time() - start, 2)]


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    name, folder = sys.argv[1:]
    todo = sites()
    with ThreadPoolExecutor(WORKERS) as pool:
        rows = list(pool.map(lambda s: ask(s, name), todo))
    for r in rows:
        r[0] = name
    path = os.path.join(folder, name + ".csv")
    with open(path + ".tmp", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow("username,name,url_main,url_user,exists,http_status,response_time_s".split(","))
        w.writerows(rows)
    os.replace(path + ".tmp", path)
    print(f"{sum(r[4] == 'Claimed' for r in rows)} found, {sum(r[4] == 'Unknown' for r in rows)} of {len(rows)} sites gave no clear answer")


if __name__ == "__main__":
    main()
