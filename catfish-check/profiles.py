"""More places where a username leads to a public profile: dating and friend sites, and sites that show a name, a place or a start date.

sources.py runs these next to its own, with the same rules: None means there is no such account, and no answer raises, so it shows as not checked.
Each was tried in December 2026 with an account that exists and with a made-up name.
"""

import json
import re
import urllib.parse
from datetime import datetime, timezone

import sources
from sources import born_with, day, got, meta, plain, script_json


def years(stamp):
    """Whole years since a birth date like 1991-12-26T04:25:49Z, or None."""
    m = re.match(r"(\d{4})-(\d\d)-(\d\d)", str(stamp or ""))
    if not m:
        return None
    born, now = tuple(map(int, m.groups())), datetime.now(timezone.utc)
    n = now.year - born[0] - ((now.month, now.day) < born[1:])
    return n if 18 <= n <= 100 else None


def age(text):
    n = int(re.sub(r"\D", "", str(text or "")) or 0)
    return n if 18 <= n <= 100 else None


def shown(value):
    """A name out of Tinder's lists of jobs and schools."""
    return " ".join(str((value or {}).get("name") or "").split()) if isinstance(value, dict) else ""


def tinder(u):
    """The page Tinder makes for people who set a username. It gives an age, not a birthday, and nobody can search it by name or place."""
    def pick(html):
        at = html.find('"webProfile":')
        try:
            found = json.JSONDecoder().raw_decode(html[at + 13:])[0] if at >= 0 else None
        except (ValueError, RecursionError):
            found = None
        return json.dumps(found)
    page = json.loads(got("https://tinder.com/@" + urllib.parse.quote(u), as_json=False, timeout=20, pick=pick) or "{}")
    if not isinstance(page, dict):
        raise RuntimeError("the page came without a profile in it")
    who = page.get("user")
    if not isinstance(who, dict) or not who.get("name"):
        return None
    job = next((j for j in who.get("jobs") or [] if isinstance(j, dict)), {})
    work = " at ".join(x for x in (shown(job.get("title")), shown(job.get("company"))) if x)
    checked = any(isinstance(b, dict) and "selfie" in str(b.get("type")) for b in who.get("badges") or [])
    photo = next((p.get("url") for p in who.get("photos") or [] if isinstance(p, dict)), "")
    return dict(url="https://tinder.com/@" + u, name=who["name"], age=years(who.get("birth_date")), created=born_with(who.get("_id")), bio=who.get("bio"), image=photo, place=(who.get("city") or {}).get("name") if isinstance(who.get("city"), dict) else "",
                facts=[("Job", work), ("School", ", ".join(x for x in map(shown, who.get("schools") or []) if x)), ("Photos", len(who.get("photos") or [])), ("Checked by Tinder", "Yes, a selfie was compared with the photos" if checked else "")],
                dating=True)


def interpals(u):
    """A pen pal site with 8 million members, where many romance scams start. The page without a login shows age and place."""
    def pick(html):
        body = html[html.find("<h1"):]
        name, numbers, place = re.search(r"<h1[^>]*>(.*?)</h1>", body, re.S), re.search(r"<span[^>]*>\s*(\d{2,3})\s*<i", body), re.search(r'map-pin.*?<span[^>]*>(.*?)</span>', body, re.S)
        return json.dumps([plain(m.group(1)) if m else "" for m in (name, numbers, place)])
    text = got("https://interpals.net/" + urllib.parse.quote(u), as_json=False, pick=pick)
    if text is None:
        return None
    name, old, place = json.loads(text)
    if not name or not (old or place):
        raise RuntimeError("the page came without a profile in it")
    return dict(url="https://interpals.net/" + u, name="" if name.lower() == u.lower() else name, age=age(old), place=place, dating=True)


def date_in_asia(u):
    def pick(html):
        rows = {plain(k).rstrip(":").lower(): plain(v) for k, v in re.findall(r"<div>\s*([A-Z][\w ]{2,24}:)\s*</div>\s*<div[^>]*>(.*?)</div>", html, re.S)}
        return json.dumps([rows, meta(html, "description"), (re.search(r'https://static\.dateinasia\.com/Members/Photos/[^"\s]+_profile_[^"\s]+', html) or [""])[0]])
    text = got("https://www.dateinasia.com/" + urllib.parse.quote(u.lower()), as_json=False, pick=pick)
    if text is None:
        return None
    rows, about, photo = json.loads(text)
    if "age" not in rows:
        raise RuntimeError("the page came without a profile in it")
    return dict(url="https://www.dateinasia.com/" + u.lower(), age=age(rows["age"]), place=rows.get("location"), bio=about, image=photo,
                facts=[("Married or single", rows.get("relationship status")), ("Children", rows.get("has children")), ("Education", rows.get("education"))], dating=True)


def threads(u):
    """Threads uses the Instagram username, so this shows a little of an Instagram account that is closed to people without a login."""
    def page(name):
        url = "https://www.threads.com/@" + urllib.parse.quote(name)
        status, text, _ = sources.E.look(url, as_json=False, follow=False, timeout=20, pick=lambda h: json.dumps([meta(h, "og:title"), meta(h, "og:description"), meta(h, "og:image")]))
        sources.E.answered(status, 200, 302)
        return json.loads(text) if status == 200 and text else None
    found = page(u)
    if not found:
        # It sends people to the login page both for names that don't exist and when it has had enough of us. An account that surely exists shows which it is.
        if not page("nasa"):
            raise RuntimeError("the site only shows its login page right now")
        return None
    title, about, photo = found
    m = re.match(r"(.*?) \(@", title)
    if not m:
        raise RuntimeError("the page came without a profile in it")
    parts = about.split(" • ")
    bio = " • ".join(parts[2:]) if len(parts) > 2 and "Follower" in parts[0] else ""
    return dict(url="https://www.threads.com/@" + u, name=m.group(1), bio=re.sub(r"\s*See the latest conversations with @\S+$", "", bio), image=photo,
                facts=[("Followers", parts[0].split()[0] if "Follower" in parts[0] else "")], links=["https://www.instagram.com/" + u])


def flickr(u):
    """The "About" page, with where they say they live and work. Many people forgot they ever made one."""
    def pick(html):
        at = html.find('"person-public-profile-models":[')
        part = html[at:at + 6000] if at >= 0 else ""
        value = lambda key: script_json(part, rf'"{key}":("(?:[^"\\]|\\.)*")') or ""   # noqa: E731
        return json.dumps([meta(html, "og:title"), (re.search(r'"joinedDate":\{"data":"(\d+)"', part) or ["", ""])[1], bool(part),
                           {k: value(k) for k in ("city", "country", "hometown", "occupation", "profileDescription", "facebook", "instagram", "twitter", "tumblr", "pinterest", "website")}])
    text = got(f"https://www.flickr.com/people/{urllib.parse.quote(u)}/", as_json=False, timeout=20, pick=pick)
    if text is None:
        return None
    name, joined, there, d = json.loads(text)
    if not there:
        raise RuntimeError("the page came without a profile in it")
    sites = {"facebook": "https://www.facebook.com/", "instagram": "https://www.instagram.com/", "twitter": "https://x.com/", "tumblr": "", "pinterest": "https://www.pinterest.com/"}
    links = [d[k] if "." in d[k] else base + d[k] for k, base in sites.items() if d[k] and ("." in d[k] or base)] + [d["website"]]
    return dict(url=f"https://www.flickr.com/people/{u}/", name="" if name.lower() == u.lower() else name, created=day(joined), place=", ".join(x for x in (d["city"], d["country"]) if x), bio=plain(d["profileDescription"]), links=links,
                facts=[("Job", d["occupation"]), ("From", d["hometown"])])


def letterboxd(u):
    text = got(f"https://letterboxd.com/{urllib.parse.quote(u.lower())}/rss/", as_json=False, pick=lambda t: json.dumps([plain(x) for x in ((re.search(r"<title>(.*?)</title>", t, re.S) or ["", ""])[1], (re.search(r"<pubDate>(.*?)</pubDate>", t) or ["", ""])[1])]))
    if text is None:
        return None
    title, last = json.loads(text)
    if not title.startswith("Letterboxd - "):
        raise RuntimeError("the answer couldn't be read")
    when = sources.written_day(last, "%a, %d %b %Y %H:%M:%S %z")
    return dict(url=f"https://letterboxd.com/{u.lower()}/", name="" if title[13:].lower() == u.lower() else title[13:], facts=[("Last film entry", sources.E.iso_day(when) if when else "")])


def clubhouse(u):
    text = got("https://www.clubhouse.com/@" + urllib.parse.quote(u.lower()), as_json=False, pick=lambda h: json.dumps(((((script_json(h, r'__NEXT_DATA__"[^>]*>(.*?)</script>') or {}).get("props") or {}).get("pageProps") or {}).get("routeProps") or {}).get("user")))
    if text is None:
        return None
    who = json.loads(text)
    if not isinstance(who, dict) or not who.get("full_name"):
        raise RuntimeError("the page came without a profile in it")
    links = [base + who[k] for k, base in (("twitter_username", "https://x.com/"), ("instagram_username", "https://www.instagram.com/")) if who.get(k)]
    return dict(url="https://www.clubhouse.com/@" + u.lower(), name=who["full_name"], bio=who.get("bio"), image=who.get("photo_url"), proven=links)


def kick(u):
    d = got("https://kick.com/api/v2/channels/" + urllib.parse.quote(u.lower().replace("_", "-")))
    who = (d or {}).get("user") or {}
    if not who:
        return None
    links = [base + str(who[k]).strip("/ @") for k, base in (("instagram", "https://www.instagram.com/"), ("twitter", "https://x.com/"), ("youtube", "https://www.youtube.com/"), ("tiktok", "https://www.tiktok.com/@"), ("facebook", "https://www.facebook.com/")) if who.get(k)]
    return dict(url="https://kick.com/" + u.lower(), created=sources.E.parse_date((d.get("chatroom") or {}).get("created_at")), bio=who.get("bio"), image=who.get("profile_pic"), links=links, facts=[("Followers", d.get("followers_count"))])


def spotify(u):
    title = got("https://open.spotify.com/user/" + urllib.parse.quote(u.lower()), as_json=False, pick=lambda h: json.dumps([meta(h, "og:title"), meta(h, "og:image"), "Page not found" in h]))
    if title is None:
        return None
    name, photo, gone = json.loads(title)
    if not name:
        if gone:
            return None
        raise RuntimeError("the page came without a profile in it")
    return dict(url="https://open.spotify.com/user/" + u.lower(), name="" if name.lower() == u.lower() else name, image=photo)


def gitlab(u):
    who = next(iter(got("https://gitlab.com/api/v4/users?username=" + urllib.parse.quote(u)) or []), None)
    return who and dict(url="https://gitlab.com/" + u, name=who.get("name"), image=who.get("avatar_url") if "gravatar" not in str(who.get("avatar_url")) else "")


def x_names(u):
    """Names an X account had before, from the archive memory.lol. An account that used to be somebody else was often bought or taken over."""
    accounts = (got("https://api.memory.lol/v1/tw/" + urllib.parse.quote(u)) or {}).get("accounts")
    if not isinstance(accounts, list):
        raise RuntimeError("the answer couldn't be read")
    for a in accounts:
        names = {str(k): [str(x) for x in v if x] for k, v in (a.get("screen_names") or {}).items() if isinstance(v, list)}
        last = {k: max(v) for k, v in names.items() if v}
        if len(names) < 2 or u.lower() not in map(str.lower, names):
            continue
        now = max(last, key=last.get)
        rows = [("Name", f"@{k}, seen {' to '.join(dict.fromkeys((min(v), max(v))))}") for k, v in sorted(names.items(), key=lambda kv: min(kv[1] or ["9"]))]
        others = [k for k in names if k.lower() != u.lower()]
        many = f"{', '.join('@' + k for k in others[:5])}{f' and {len(others) - 5} more' if len(others) > 5 else ''}"
        said = (f"The X account @{u} also went by {many}. People do rename accounts, but accounts that are sold or taken over change their name too. Look at what it posted under the older ones" if now.lower() == u.lower() else
                f"The X account that was @{u} is now @{now}. Whoever has the name @{u} today may be somebody else")
        return dict(url="https://x.com/" + now, facts=rows[:8], signals=[("warn" if len(others) >= 3 and now.lower() == u.lower() else "info", said)])
    return None


MORE = (("Tinder", tinder), ("InterPals", interpals), ("DateInAsia", date_in_asia), ("Threads", threads), ("Flickr", flickr), ("Letterboxd", letterboxd), ("Clubhouse", clubhouse), ("Kick", kick), ("Spotify", spotify),
        ("GitLab", gitlab), ("Earlier X names", x_names))
ALPHABET = {"Tinder": r"[a-z0-9._-]{3,30}", "InterPals": r"[a-z0-9_-]{2,30}", "DateInAsia": r"[a-z0-9_-]{2,30}", "Threads": r"[a-z0-9_.]{1,30}", "Flickr": r"[a-z0-9_-]{3,40}", "Letterboxd": r"[a-z0-9_]{2,15}", "Clubhouse": r"[a-z0-9_.]{2,20}",
            "Kick": r"[a-z0-9_-]{3,25}", "Spotify": r"[a-z0-9_.-]{3,30}", "GitLab": r"[a-z0-9_.-]{2,60}", "Earlier X names": r"[a-z0-9_]{1,15}"}
DATING = {"Tinder", "InterPals", "DateInAsia"}
