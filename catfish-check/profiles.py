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
        return dict(url="https://x.com/" + now, earlier=[(k, max(v) if v else "", True) for k, v in sorted(names.items(), key=lambda kv: max(kv[1] or ["0"]), reverse=True) if k.lower() != u.lower()], facts=rows[:8], signals=[("warn" if len(others) >= 3 and now.lower() == u.lower() else "info", said)])
    return None


def disqus(u):
    """The comment system under news sites and blogs. Old accounts, often with a place. The address its own page asks is in the WhatsMyName list, which is here anyway."""
    with open(sources.kept("whatsmyname.json", sources.WHATSMYNAME), encoding="utf-8") as f:
        ask = next((str(s.get("uri_check")) for s in json.load(f).get("sites") or [] if s.get("name") == "Disqus"), "")
    if not ask.startswith("https://disqus.com/api/") or "{account}" not in ask:
        raise RuntimeError("the WhatsMyName list no longer says how to ask Disqus")
    status, d, _ = sources.E.look(ask.replace("{account}", urllib.parse.quote(u)), also=(400,))
    if status == 400 and "does not exist" in str((d or {}).get("response")):
        return None
    sources.E.answered(status, 200)
    who = (d or {}).get("response")
    if not isinstance(who, dict) or not who.get("username"):
        raise RuntimeError("the answer couldn't be read")
    name, photo = str(who.get("name") or ""), who.get("avatar") if isinstance(who.get("avatar"), dict) else {}
    return dict(url="https://disqus.com/by/" + u, name="" if name.lower() == u.lower() else name, created=sources.E.parse_date(who.get("joinedAt")), place=who.get("location"), bio=who.get("about"), links=[who.get("url")],
                image="" if photo.get("isCustom") is False else (photo.get("large") or {}).get("cache") if isinstance(photo.get("large"), dict) else "", facts=[("Comments", who.get("numPosts"))])


def gettr(u):
    status, d, _ = sources.E.look("https://api.gettr.com/s/uinf/" + urllib.parse.quote(u.lower()), also=(400,))
    if status == 400 and "NOTFOUND" in json.dumps(d or {}):
        return None
    sources.E.answered(status, 200)
    who = ((d or {}).get("result") or {}).get("data")
    if not isinstance(who, dict) or not who.get("username"):
        raise RuntimeError("the answer couldn't be read")
    return dict(url="https://gettr.com/user/" + u.lower(), name="" if str(who.get("nickname")).lower() == u.lower() else who.get("nickname"), created=day(who.get("cdate")), place=who.get("location"), bio=who.get("dsc"), links=[who.get("website")])


def wordpress(u):
    site = f"https://public-api.wordpress.com/rest/v1.1/sites/{urllib.parse.quote(u.lower())}.wordpress.com"
    d = got(site)
    if not d:
        return None
    first = next(iter((got(site + "/posts?number=1&order=ASC&fields=date") or {}).get("posts") or []), {})
    return dict(url=f"https://{u.lower()}.wordpress.com", created=sources.E.parse_date(first.get("date")), created_is="post", bio=plain(d.get("description")), facts=[("Blog", plain(d.get("name")))], links=[d.get("URL")])


def imgur(u):
    who = got("https://api.imgur.com/account/v1/accounts/" + urllib.parse.quote(u) + "?client_id=546c25a59c58ad7")
    return who and dict(url="https://imgur.com/user/" + u, created=sources.E.parse_date(who.get("created_at")), bio=who.get("bio"))


def deviantart(u):
    def pick(html):
        flat = html.replace('\\"', '"')
        value = lambda key, rx: (re.search(rf'"{key}":{rx}', flat) or ["", ""])[1]   # noqa: E731
        return json.dumps([value("joinDate", '"([^"]+)"'), value("countrycode", '"([A-Z]{2})"'), value("age", r"(\d+)"), value("tagline", '"([^"]*)"'), meta(html, "og:title")])
    text = got(f"https://www.deviantart.com/{urllib.parse.quote(u.lower())}/about", as_json=False, timeout=20, pick=pick)
    if text is None:
        return None
    joined, country, old, tagline, title = json.loads(text)
    if not joined:
        raise RuntimeError("the page came without a profile in it")
    return dict(url="https://www.deviantart.com/" + u.lower(), created=sources.written_day(joined, "%Y-%m-%dT%H:%M:%S%z"), country=country, age=age(old), bio=tagline)


def tumblr(u):
    text = got("https://www.tumblr.com/" + urllib.parse.quote(u.lower()), as_json=False, timeout=20, pick=lambda h: json.dumps([meta(h, "og:title"), meta(h, "og:description"), meta(h, "og:image")]))
    if text is None:
        return None
    title, about, photo = json.loads(text)
    m = re.match(r"(.*?) \(@", title)
    if not m:
        raise RuntimeError("the page came without a profile in it")
    return dict(url="https://www.tumblr.com/" + u.lower(), name="" if m.group(1).lower() == u.lower() else m.group(1), bio="" if about.startswith("Follow @") else about, image=photo)


def osu(u):
    """A music game with 20 million players. Its page shows a country, and often other accounts."""
    def pick(html):
        m = re.search(r'data-initial-data="([^"]+)"', html)
        try:
            who = json.loads(plain(m.group(1)) if m else "null")
        except (ValueError, RecursionError):
            who = None
        who = (who or {}).get("user") if isinstance(who, dict) else None
        return json.dumps({k: who.get(k) for k in ("username", "join_date", "location", "occupation", "country_code", "website", "twitter", "avatar_url", "previous_usernames")} if isinstance(who, dict) else None)
    text = got("https://osu.ppy.sh/users/@" + urllib.parse.quote(u), as_json=False, timeout=20, pick=pick)
    if text is None:
        return None
    who = json.loads(text)
    if not who or not who.get("username"):
        raise RuntimeError("the page came without a profile in it")
    return dict(url="https://osu.ppy.sh/users/@" + u, earlier=[(n, "", True) for n in reversed(who.get("previous_usernames") or [])], created=sources.E.parse_date(who.get("join_date")), place=who.get("location"), country=str(who.get("country_code") or ""), links=[who.get("website"), who.get("twitter") and "https://x.com/" + str(who["twitter"]).lstrip("@")],
                image="" if "guest" in str(who.get("avatar_url")) else who.get("avatar_url"), facts=[("Job", who.get("occupation"))])


def untappd(u):
    """People log the beers they drink, with a date. The place is the one they typed in."""
    def pick(html):
        rows = re.findall(r'<abbr[^>]*class="date-time"[^>]*title="([^"]+)"|data-gregtime="([^"]+)"', html)
        return json.dumps([meta(html, "og:title"), plain((re.search(r'<p class="location">(.*?)</p>', html, re.S) or ["", ""])[1]), next((a or b for a, b in rows), "")])
    text = got("https://untappd.com/user/" + urllib.parse.quote(u), as_json=False, pick=pick)
    if text is None:
        return None
    name, place, last = json.loads(text)
    if not name:
        raise RuntimeError("the page came without a profile in it")
    when = sources.written_day(last, "%a, %d %b %Y %H:%M:%S %z")
    name = name.rstrip(" .")
    return dict(url="https://untappd.com/user/" + u, name="" if name.lower() == u.lower() else name, place=place, facts=[("Last drink logged", sources.E.iso_day(when) if when else "")])


def tradingview(u):
    """Charts and trading ideas. Fake trading mentors like to point at a page here, so its age matters."""
    text = got(f"https://www.tradingview.com/u/{urllib.parse.quote(u)}/", as_json=False, timeout=20, pick=lambda h: json.dumps([(re.search(rf'"{k}":(\d+)', h) or ["", ""])[1] for k in ("date_joined", "last_login", "ideas_total")]))
    if text is None:
        return None
    joined, last, _ = json.loads(text)
    if not joined:
        raise RuntimeError("the page came without a profile in it")
    return dict(url=f"https://www.tradingview.com/u/{u}/", created=day(joined), facts=[("Last there", sources.E.iso_day(day(last)) if day(last) else "")])


def farcaster(u):
    """A social network for crypto people. It says which X account the same person proved to own, and which wallets."""
    d = got("https://api.warpcast.com/v2/user-by-username?username=" + urllib.parse.quote(u.lower()))
    d = (d or {}).get("result") or {}
    who, more = d.get("user") or {}, d.get("extras") or {}
    if not who:
        return None
    about = who.get("profile") or {}
    tied = ["https://x.com/" + a["username"] for a in who.get("connectedAccounts") or [] if isinstance(a, dict) and a.get("platform") == "x" and a.get("username")]
    wallets = [w for k in ("ethWallets", "solanaWallets") for w in more.get(k) or [] if isinstance(w, str)]
    return dict(url="https://farcaster.xyz/" + u.lower(), name=who.get("displayName"), place=(about.get("location") or {}).get("description"), bio=(about.get("bio") or {}).get("text"), image=(who.get("pfp") or {}).get("url"), links=[about.get("url")], proven=tied,
                wallets=wallets, facts=[("Their wallets", ", ".join(wallets[:4]))])


def bandlab(u):
    """Where people record and share their own music."""
    d = got("https://www.bandlab.com/api/v1.3/users/" + urllib.parse.quote(u.lower()))
    if not d:
        return None
    if not d.get("username"):
        raise RuntimeError("the answer couldn't be read")
    place = d.get("place")
    return dict(url="https://www.bandlab.com/" + u.lower(), name="" if str(d.get("name")).lower() == u.lower() else d.get("name"), created=sources.E.parse_date(d.get("createdOn")), place=place.get("name") if isinstance(place, dict) else place, bio=d.get("about"),
                image="" if (d.get("picture") or {}).get("isDefault") else str((d.get("picture") or {}).get("url") or ""), links=list(d["links"].values()) if isinstance(d.get("links"), dict) else [])


def fansly(u):
    """A site where people sell pictures of themselves. Fake profiles are often made with pictures from there, so the links back to the real person matter."""
    d = got("https://apiv3.fansly.com/api/v1/account?ngsw-bypass=true&usernames=" + urllib.parse.quote(u))
    if not isinstance((d or {}).get("response"), list):
        raise RuntimeError("the service didn't give an answer")
    who = next((x for x in d["response"] if isinstance(x, dict) and str(x.get("username")).lower() == u.lower()), None)
    if not who:
        return None
    social = [s.get("handle") for s in who.get("profileSocials") or [] if isinstance(s, dict)]
    return dict(url="https://fansly.com/" + u, name=who.get("displayName"), place=who.get("location"), bio=who.get("about"), links=[x for x in social if str(x).startswith("http")], facts=[("What the site is for", "Selling pictures and videos of oneself"), ("Followers", who.get("followCount")), ("Last seen", sources.E.iso_day(day(who.get("lastSeenAt"))) if day(who.get("lastSeenAt")) else "")])


def audiomack(u):
    """Music, with most of its people in Nigeria and Ghana."""
    def pick(html):
        rows = [r for r in (sources.loads(plain(x)) for x in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)) if isinstance(r, dict) and r.get("@type") in ("MusicGroup", "Person", "ProfilePage")]
        since = (re.search(r"Member Since:</span>.{0,120}?([A-Z][a-z]{2}) (?:&#x27;|')(\d\d)<", html, re.S) or ["", "", ""])
        month = f"{since[1]} 20{since[2]}" if since[1] else ""
        exact = next((s for s in re.findall(r'\\"created\\":\\"(\d{9,10})', html) if day(s) and day(s).strftime("%b %Y") == month), "")
        town = (re.search(r'\\"hometown\\":\\"([^"\\]*)', html) or ["", ""])[1]
        return json.dumps([meta(html, "og:title"), rows[0] if rows else {}, exact, town])
    text = got("https://audiomack.com/" + urllib.parse.quote(u.lower()), as_json=False, timeout=20, pick=pick)
    if text is None:
        return None
    title, who, since, town = json.loads(text)
    if title.startswith("Audiomack"):   # it shows its front page for names nobody has
        return None
    if " - Listen" not in title:
        raise RuntimeError("the page came without a profile in it")
    name, place = title.split(" - Listen")[0], who.get("location")
    return dict(url="https://audiomack.com/" + u.lower(), name="" if name.lower() == u.lower() else name, created=day(since) if since else None, place=(place.get("name") if isinstance(place, dict) else "") or town, bio=who.get("description"), links=[x for x in who.get("sameAs") or [] if isinstance(x, str)] if isinstance(who.get("sameAs"), list) else [],
                image=who.get("image"))


def myspace(u):
    """Old pages, often forgotten: a name, a town and a picture from years ago."""
    text = got("https://myspace.com/" + urllib.parse.quote(u.lower()), as_json=False, timeout=20, pick=lambda h: json.dumps([plain((re.search(r"<title>(.*?)</title>", h, re.S) or ["", ""])[1]), (re.search(r'class="location[^>]*data-display-text="([^"]*)"', h) or ["", ""])[1],
        plain((re.search(r'id="aboutMe".*?<div[^>]*>(.*?)</div>', h, re.S) or ["", ""])[1]), meta(h, "og:image")]))
    if text is None:
        return None
    title, place, about, photo = json.loads(text)
    m = re.match(r"(.*?) \(([^)]*)\) on Myspace", title)
    if not m:
        raise RuntimeError("the page came without a profile in it")
    return dict(url="https://myspace.com/" + u.lower(), name="" if m.group(1).lower() == u.lower() else m.group(1), place=plain(place), bio="" if about.startswith("Write something") else about, image=photo)


def openstreetmap(u):
    """People who draw the open map do it mostly where they live, though many volunteers draw countries they help from home, so dashboard.py counts it as weak. The page says since when, the list of edits where and at which hours."""
    text = got("https://www.openstreetmap.org/user/" + urllib.parse.quote(u), as_json=False, pick=lambda h: json.dumps([plain((re.search(r"Mapper since:</dt>\s*<dd[^>]*>(.*?)</dd>", h, re.S) or ["", ""])[1]), "OpenStreetMap" in h]))
    if text is None:
        return None
    since, real = json.loads(text)
    if not since:
        raise RuntimeError("the page came without a profile in it")
    rows = [c for c in (got("https://api.openstreetmap.org/api/0.6/changesets.json?limit=100&display_name=" + urllib.parse.quote(u)) or {}).get("changesets") or [] if isinstance(c, dict)]
    spots = [((c["min_lat"] + c["max_lat"]) / 2, (c["min_lon"] + c["max_lon"]) / 2) for c in rows if all(isinstance(c.get(k), (int, float)) for k in ("min_lat", "max_lat", "min_lon", "max_lon")) and c["max_lat"] - c["min_lat"] < 1]
    place, country = "", ""
    if len(spots) >= 5:
        near = lambda a: [b for b in spots if abs(a[0] - b[0]) < 0.5 and abs(a[1] - b[1]) < 0.7]   # noqa: E731
        home = max(spots, key=lambda a: len(near(a)))
        if len(near(home)) >= len(spots) * 0.6:
            spot = got(f"https://nominatim.openstreetmap.org/reverse?format=json&zoom=10&accept-language=en&lat={home[0]:.2f}&lon={home[1]:.2f}") or {}
            where = spot.get("address") or {}
            town = next((where[k] for k in ("city", "town", "village", "municipality", "county", "state") if where.get(k)), "")
            place, country = ", ".join(x for x in (town, where.get("country")) if x), str(where.get("country_code") or "").upper()
    return dict(url="https://www.openstreetmap.org/user/" + urllib.parse.quote(u), created=sources.written_day(since, "%B %d, %Y"), place=place, country=country, facts=[("Draws the map mostly around", place), ("Map edits", "100 or more" if len(rows) >= 100 else len(rows))])


def lemmy(u):
    """The largest server of Lemmy, a Reddit without a company."""
    d = got("https://lemmy.world/api/v3/user?limit=1&username=" + urllib.parse.quote(u))
    who = ((d or {}).get("person_view") or {}).get("person")
    if d and not isinstance(who, dict):
        raise RuntimeError("the answer couldn't be read")
    return who and dict(url="https://lemmy.world/u/" + u, name=who.get("display_name"), created=sources.E.parse_date(who.get("published")), bio=who.get("bio"), image=who.get("avatar"))


def fandom(u):
    """Wikis about films, games and series. People fill in where they live and what they do."""
    d = got("https://community.fandom.com/api.php?action=query&list=users&usprop=registration%7Ceditcount&format=json&ususers=" + urllib.parse.quote(u))
    if not isinstance(((d or {}).get("query") or {}).get("users"), list):
        raise RuntimeError("the service didn't give an answer")
    who = next((x for x in d["query"]["users"] if isinstance(x, dict) and x.get("userid")), None)
    if not who:
        return None
    said = ((got(f"https://services.fandom.com/user-attribute/user/bulk?id={int(who['userid'])}") or {}).get("users") or {}).get(str(who["userid"])) or {}
    return dict(url="https://community.fandom.com/wiki/User:" + urllib.parse.quote(str(who.get("name") or u)), name=said.get("name"), created=sources.E.parse_date(who.get("registration")), place=said.get("location"), bio=plain(said.get("bio")), image=said.get("avatar"),
                links=[said.get("website"), said.get("twitter") and "https://x.com/" + str(said["twitter"]).rstrip("/").split("/")[-1].lstrip("@"), said.get("fbPage") and "https://www.facebook.com/" + str(said["fbPage"]).rstrip("/").split("/")[-1]], facts=[("Job", said.get("occupation")), ("Edits", who.get("editcount"))])


def instructables(u):
    """How-to pages by people who make things."""
    def pick(html):
        m = re.search(r'"socialHandles":(\[[^\]]*\]),"location":"((?:[^"\\]|\\.)*)"', html)
        return json.dumps([meta(html, "og:title"), meta(html, "og:description"), meta(html, "og:image"), sources.loads(m.group(1)) if m else [], m.group(2) if m else ""])
    text = got(f"https://www.instructables.com/member/{urllib.parse.quote(u)}/", as_json=False, timeout=20, pick=pick)
    if text is None:
        return None
    title, about, photo, social, place = json.loads(text)
    if title.lower() != u.lower():
        raise RuntimeError("the page came without a profile in it")
    at = {"Instagram": "https://www.instagram.com/", "Facebook": "https://www.facebook.com/", "X": "https://x.com/", "Twitter": "https://x.com/", "TikTok": "https://www.tiktok.com/@", "YouTube": "https://www.youtube.com/@"}
    return dict(url=f"https://www.instructables.com/member/{u}/", place=place, bio=about, image=photo, links=[at[s["title"]] + str(s.get("handle")) for s in social or [] if isinstance(s, dict) and s.get("title") in at])


def strava(u):
    """Running and cycling. The page shows a full name and a place, also to people without an account."""
    def pick(html):
        m = re.search(r'"athlete":(\{"id":"?\d+"?,"firstName".{0,900}?"location":(?:\{[^{}]*\}|null)\})', html)
        return json.dumps(sources.loads(m.group(1)) if m else None)
    text = got("https://www.strava.com/athletes/" + urllib.parse.quote(u), as_json=False, timeout=20, pick=pick)
    if text is None:
        return None
    who = json.loads(text)
    if not isinstance(who, dict):
        raise RuntimeError("the page came without a profile in it")
    where = who.get("location") if isinstance(who.get("location"), dict) else {}
    return dict(url="https://www.strava.com/athletes/" + u, name=f"{who.get('firstName') or ''} {who.get('lastName') or ''}".strip().title(), place=", ".join(str(where[k]) for k in ("city", "state", "country") if where.get(k)), image="" if who.get("hasDefaultProfileImage") else who.get("profileImageUrl"))


def allmylinks(u):
    """A page with all of somebody's links. Popular with models, whose photos and link pages get copied."""
    def pick(html):
        m = next((x for x in re.findall(r'<script type="application/ld\+json">\s*(\{.*?\})\s*</script>', html, re.S) if "ProfilePage" in x), "null")
        links = [plain(x) for x in re.findall(r'<a [^>]*href="(https?://[^"]+)"', html)]
        return json.dumps([m, [x for x in links if not re.search(r"//(?:[\w-]+\.)*allmylinks\.(?:com|help)", x)][:40], meta(html, "og:description")])
    text = got("https://allmylinks.com/" + urllib.parse.quote(u.lower()), as_json=False, pick=pick)
    if text is None:
        return None
    page, links, about = json.loads(text)
    page = sources.loads(page) or {}
    who = page.get("mainEntity") if isinstance(page.get("mainEntity"), dict) else {}
    if not who:
        raise RuntimeError("the page came without a profile in it")
    return dict(url="https://allmylinks.com/" + u.lower(), name="" if str(who.get("name")).lower() == u.lower() else who.get("name"), created=sources.E.parse_date(page.get("dateCreated")), links=links, image=who.get("image"),
                bio="" if about.startswith("All my links") else about)


def bio_site(u):
    """Squarespace's page with all of somebody's links."""
    def pick(html):
        links = re.findall(r'"url":"(https?:(?:\\u002F|/){2}[^"]+)"', html)
        return json.dumps([meta(html, "og:title"), meta(html, "og:image"), [x.replace("\\u002F", "/") for x in links]])
    text = got("https://bio.site/" + urllib.parse.quote(u.lower()), as_json=False, pick=pick)
    if text is None:
        return None
    title, image, links = json.loads(text)
    if "Bio Sites" not in title:
        raise RuntimeError("the page came without a profile in it")
    name = re.sub(r"\s*[—-]\s*Bio Sites$", "", title).strip()
    return dict(url="https://bio.site/" + u.lower(), name="" if name.lower() in (u.lower(), "bio sites") else name, image=image, links=[x for x in links if "bio.site" not in x][:40])


def matrix(u):
    """Matrix, the network behind the chat app Element. Scammers move there when other apps ban them."""
    d = got("https://matrix.org/_matrix/client/v3/profile/" + urllib.parse.quote(f"@{u.lower()}:matrix.org"))
    if d is None:
        return None
    if not isinstance(d, dict):
        raise RuntimeError("the answer couldn't be read")
    name = str(d.get("displayname") or "")
    return dict(url=f"https://matrix.to/#/@{u.lower()}:matrix.org", name="" if name.lower() == u.lower() else name)


def crates(u):
    """crates.io, where people who program in Rust publish. Everybody signs in there with GitHub, so that link is certain."""
    who = (got("https://crates.io/api/v1/users/" + urllib.parse.quote(u)) or {}).get("user")
    if not isinstance(who, dict) or not who.get("login"):
        return None
    name = str(who.get("name") or "")
    return dict(url="https://crates.io/users/" + who["login"], name="" if name.lower() == u.lower() else name, created=sources.E.parse_date(who.get("created_at")), image=who.get("avatar"), proven=[who["url"]] if str(who.get("url")).startswith("https://github.com/") else [])


def rubygems(u):
    d = got("https://rubygems.org/api/v1/profiles/" + urllib.parse.quote(u) + ".json")
    if not isinstance(d, dict) or not d.get("handle"):
        return None
    gems = [x for x in got(f"https://rubygems.org/api/v1/owners/{urllib.parse.quote(u)}/gems.json") or [] if isinstance(x, dict)]
    return dict(url="https://rubygems.org/profiles/" + d["handle"], bio=str(d.get("email") or ""), facts=[("Programs published", len(gems) or "")])


def npm(u):
    """npm, where people who program in JavaScript publish. Its search only knows people with at least one package, and shows the address they publish with."""
    d = got("https://registry.npmjs.org/-/v1/search?size=20&text=" + urllib.parse.quote("maintainer:" + u.lower()))
    if not isinstance(d, dict) or not isinstance(d.get("objects"), list):
        raise RuntimeError("the answer couldn't be read")
    rows = [x["package"] for x in d["objects"] if isinstance(x, dict) and isinstance(x.get("package"), dict)]
    mails = {str(m.get("email")) for p in rows for m in p.get("maintainers") or [] if isinstance(m, dict) and str(m.get("username")).lower() == u.lower() and m.get("email")}
    if not any(str(m.get("username")).lower() == u.lower() for p in rows for m in p.get("maintainers") or [] if isinstance(m, dict)):
        return None
    return dict(url="https://www.npmjs.com/~" + u.lower(), bio=", ".join(sorted(mails)[:2]), facts=[("Programs published", d.get("total")), ("One of them", rows[0].get("name"))])


MORE = (("crates.io", crates), ("RubyGems", rubygems), ("npm", npm), ("AllMyLinks", allmylinks), ("Bio Site", bio_site), ("Matrix", matrix), ("BandLab", bandlab), ("Fansly", fansly), ("Audiomack", audiomack), ("Myspace", myspace), ("OpenStreetMap", openstreetmap), ("Lemmy", lemmy), ("Fandom", fandom), ("Instructables", instructables), ("Strava", strava),
        ("Disqus", disqus), ("Gettr", gettr), ("WordPress", wordpress), ("Imgur", imgur), ("DeviantArt", deviantart), ("Tumblr", tumblr), ("osu!", osu), ("Untappd", untappd), ("TradingView", tradingview), ("Farcaster", farcaster),
        ("Tinder", tinder), ("InterPals", interpals), ("DateInAsia", date_in_asia), ("Threads", threads), ("Flickr", flickr), ("Letterboxd", letterboxd), ("Clubhouse", clubhouse), ("Kick", kick), ("Spotify", spotify),
        ("GitLab", gitlab), ("Earlier X names", x_names))
ALPHABET = {"crates.io": r"[a-z0-9-]{1,39}", "RubyGems": r"[a-z0-9_-]{2,40}", "npm": r"[a-z0-9._-]{2,40}", "AllMyLinks": r"[a-z0-9_.-]{3,40}", "Bio Site": r"[a-z0-9_-]{3,40}", "Matrix": r"[a-z0-9_.=/-]{3,60}", "Tinder": r"[a-z0-9._-]{3,30}", "InterPals": r"[a-z0-9_-]{2,30}", "DateInAsia": r"[a-z0-9_-]{2,30}", "Threads": r"[a-z0-9_.]{1,30}", "Flickr": r"[a-z0-9_-]{3,40}", "Letterboxd": r"[a-z0-9_]{2,15}", "Clubhouse": r"[a-z0-9_.]{2,20}",
            "Kick": r"[a-z0-9_-]{3,25}", "Spotify": r"[a-z0-9_.-]{3,30}", "GitLab": r"[a-z0-9_.-]{2,60}", "Disqus": r"[a-z0-9_-]{2,40}", "Gettr": r"[a-z0-9_]{3,30}", "WordPress": r"[a-z0-9]{4,50}", "Imgur": r"[a-z0-9]{4,63}", "DeviantArt": r"[a-z0-9-]{3,20}", "Tumblr": r"[a-z0-9-]{1,32}",
            "osu!": r"[a-z0-9_\[\]-]{3,15}", "Untappd": r"[a-z0-9_.-]{3,30}", "TradingView": r"[a-z0-9_-]{3,30}", "Farcaster": r"[a-z0-9.-]{1,20}", "Earlier X names": r"[a-z0-9_]{1,15}",
            "BandLab": r"[a-z0-9_.-]{3,40}", "Fansly": r"[a-z0-9_-]{4,30}", "Audiomack": r"[a-z0-9_-]{3,50}", "Myspace": r"[a-z0-9_.-]{3,40}", "OpenStreetMap": r"[^/;?#]{3,60}", "Lemmy": r"[a-z0-9_]{3,20}", "Fandom": r"[a-z0-9_.-]{3,40}",
            "Instructables": r"[a-z0-9_.-]{3,40}", "Strava": r"[a-z0-9_.-]{3,40}"}
DATING = {"Tinder", "InterPals", "DateInAsia"}
