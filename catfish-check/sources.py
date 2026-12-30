"""More places to look things up: profiles on other sites, data leaks, phone complaints, scam lists, sanctions lists and licence registers.

enrich.py runs these. Each one was tried against the live service before it was added (December 2026). SOURCES.md lists them all, with the ones
that were looked at and left out.

The rules are the same as in enrich.py: a lookup that isn't answered raises, so it shows as not checked, and a finding says what was seen,
never what it proves.
"""

import functools
import gzip
import hashlib
import html as html_lib
import ipaddress
import json
import os
import re
import urllib.parse
import urllib.request
from datetime import datetime, timezone

import aliases
from common import country_name, country_of, fold, forms, looks_like_name, names_match, phone_text, plural, registry_spelling, us_state, US_STATE_NAMES

E = None   # enrich.py puts itself here, so both share one connection check, one cache and one run list


def day(seconds):
    """A date from a Unix time in seconds or milliseconds, or None if it isn't one."""
    try:
        n = float(seconds)
        return datetime.fromtimestamp(n / 1000 if n > 1e11 else n, timezone.utc) if n > 0 else None
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def written_day(text, *formats):
    for f in formats:
        try:
            d = datetime.strptime(str(text or "").strip(), f)
            return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def plain(text):
    """Words only, from a piece of HTML."""
    return re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"<[^>]+>", " ", str(text or "")))).strip()


def loads(text):
    try:
        return json.loads(text)
    except (ValueError, RecursionError, TypeError):
        return None


def script_json(html, pattern):
    m = re.search(pattern, html or "", re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except (ValueError, RecursionError):
        return None


def meta(html, prop):
    """The content of a page's <meta property=...> tag, whichever way round it is written."""
    for rx in (rf'<meta[^>]+(?:property|name)="{re.escape(prop)}"[^>]+content="([^"]*)"', rf'<meta[^>]+content="([^"]*)"[^>]+(?:property|name)="{re.escape(prop)}"'):
        m = re.search(rx, html or "")
        if m:
            return html_lib.unescape(m.group(1))
    return ""


# ---------------------------------------------------------------- profiles

PLACEHOLDER = re.compile(r"default|noavatar|no_avatar|missing\.png|placeholder|fef49e7fa7e1997310d705b2a6158ff8dc1cdfeb|initials", re.I)   # pictures a site hands to everyone
ALPHABET = {"Bluesky": r"[a-z0-9.-]{3,60}", "Mastodon": r"[a-z0-9_]{1,30}", "X": r"[a-z0-9_]{1,15}", "Duolingo": r"[a-z0-9_.-]{3,30}", "Keybase": r"[a-z0-9_]{2,16}",
            "Lichess": r"[a-z0-9_-]{2,30}", "Chess.com": r"[a-z0-9_-]{3,25}", "Docker Hub": r"[a-z0-9]{4,30}", "TikTok": r"[a-z0-9_.]{2,24}", "Twitch": r"[a-z0-9_]{3,25}", "PayPal.Me": r"[a-z0-9]{1,20}", "Pinterest": r"[a-z0-9_]{3,30}", "Calendly": r"[a-z0-9_-]{2,60}", "Dailymotion": r"[a-z0-9_.-]{3,40}", "Freelancer": r"[a-z][a-z0-9]{2,15}",
            "Trello": r"[a-z0-9_]{3,40}", "SoundCloud": r"[a-z0-9_-]{3,40}"}


def got(url, **kw):
    """The body of an answer, None if there is no such account. Raises if the site refused."""
    status, body, _ = E.look(url, **kw)
    E.answered(status, 200, 404, *kw.get("also", ()))
    if status == 200 and body is None and not kw.get("empty_ok"):   # like a "prove you're human" page where data should be
        raise RuntimeError("the answer couldn't be read")
    return body if status == 200 else None


def bluesky_names(did):
    """The usernames an account had before, from the public directory in which every Bluesky account is written down: [(name, until, True)], newest first."""
    if not did.startswith("did:plc:"):
        return []
    rows = got(f"https://plc.directory/{did}/log/audit")
    if not isinstance(rows, list):
        raise RuntimeError("the answer couldn't be read")
    names = [(next((str(a)[5:] for a in (r.get("operation") or {}).get("alsoKnownAs") or [(r.get("operation") or {}).get("handle") and "at://" + r["operation"]["handle"]] if str(a).startswith("at://")), ""), str(r.get("createdAt"))[:10]) for r in rows if isinstance(r, dict) and not r.get("nullified")]
    names = [(n.removesuffix(".bsky.social"), t) for n, t in names if n]
    out = [(a, t, True) for (a, _), (b, t) in zip(names, names[1:]) if a != b]
    return [x for x in reversed(out) if x[0] != names[-1][0]]


def bluesky(u):
    actor = u if "." in u else u + ".bsky.social"
    status, d, _ = E.look("https://public.api.bsky.app/xrpc/app.bsky.actor.getProfile?actor=" + urllib.parse.quote(actor), also=(400,))
    if status == 400 and "not found" in str((d or {}).get("message", "")).lower():
        return None
    E.answered(status, 200)
    earlier = E.check(f"Earlier names of Bluesky @{u}", lambda: bluesky_names(str(d.get("did") or ""))) or []
    return dict(url="https://bsky.app/profile/" + actor, earlier=earlier, name=d.get("displayName"), created=E.parse_date(d.get("createdAt")), bio=d.get("description"),
                image=d.get("avatar"), facts=[("Followers", d.get("followersCount"))])


def mastodon(u):
    d = got("https://mastodon.social/api/v1/accounts/lookup?acct=" + urllib.parse.quote(u))
    return d and dict(url=d.get("url"), name=d.get("display_name"), created=E.parse_date(d.get("created_at")), bio=plain(d.get("note")), image=d.get("avatar"),
                      links=[plain(f.get("value")) for f in d.get("fields") or []], facts=[("Followers", d.get("followers_count"))])


def keybase(u):
    d = got(f"https://keybase.io/_/api/1.0/user/lookup.json?usernames={urllib.parse.quote(u)}&fields=basics,profile,proofs_summary,pictures")
    who = next(iter((d or {}).get("them") or []), None)
    if not who:
        return None
    proofs = [p.get("service_url") for group in ((who.get("proofs_summary") or {}).get("by_presentation_group") or {}).values() for p in group if p.get("state") == 1]
    about = who.get("profile") or {}
    return dict(url="https://keybase.io/" + u, name=about.get("full_name"), created=day((who.get("basics") or {}).get("ctime")), place=about.get("location"), bio=about.get("bio"),
                image=((who.get("pictures") or {}).get("primary") or {}).get("url"), proven=proofs)


def duolingo(u):
    d = got("https://www.duolingo.com/2017-06-30/users?username=" + urllib.parse.quote(u))
    who = next(iter((d or {}).get("users") or []), None)
    if not who:
        return None
    speaks, learns = who.get("fromLanguage"), who.get("learningLanguage")
    pic = who.get("picture") or ""
    return dict(url="https://www.duolingo.com/profile/" + u, name=who.get("name"), created=day(who.get("creationDate")), place=who.get("location"), bio=who.get("bio"),
                image="https:" + pic + "/xlarge" if pic.startswith("//") and "/static/render/" not in pic else "",
                facts=[("Lessons", f"learning {LANGUAGES.get(learns, learns)}, taught in {LANGUAGES.get(speaks, speaks)}" if learns and speaks else "")])


LANGUAGES = {"en": "English", "es": "Spanish", "fr": "French", "de": "German", "pt": "Portuguese", "it": "Italian", "ru": "Russian", "uk": "Ukrainian", "tr": "Turkish", "zh": "Chinese",
             "zs": "Chinese", "zh-CN": "Chinese", "ja": "Japanese", "ko": "Korean", "ar": "Arabic", "hi": "Hindi", "id": "Indonesian", "vi": "Vietnamese", "th": "Thai", "pl": "Polish",
             "ro": "Romanian", "nl-NL": "Dutch", "dn": "Dutch", "hu": "Hungarian", "el": "Greek", "cs": "Czech", "sw": "Swahili", "sv": "Swedish"}


def x_twitter(u):
    if not re.fullmatch(r"\w{1,15}", u, re.A):   # X has no such names
        return None
    d = (got("https://api.fxtwitter.com/" + u) or {}).get("user")
    for again in (True, False):
        # When this service is over its limit it says "not found" about everybody, for some seconds at a time. An account that surely exists shows
        # which it is, and both are asked twice, so that a bad moment for one and a good one for the other doesn't hide a real account.
        if d:
            break
        if not (E.http("https://api.fxtwitter.com/nasa")[1] or {}).get("user"):
            raise RuntimeError("the service isn't answering properly right now")
        if again:
            d = (E.http("https://api.fxtwitter.com/" + u)[1] or {}).get("user")
    if not d:
        return None
    site = d.get("website") if isinstance(d.get("website"), dict) else {}
    return dict(url="https://x.com/" + u, name=d.get("name"), created=written_day(d.get("joined"), "%a %b %d %H:%M:%S %z %Y"), place=d.get("location"), bio=d.get("description"),
                image=re.sub(r"_normal(\.\w+)$", r"_400x400\1", d.get("avatar_url") or ""), links=[site.get("url")], facts=[("Followers", d.get("followers")), ("Posts", d.get("tweets"))])


def steam(u):
    text = got(f"https://steamcommunity.com/id/{urllib.parse.quote(u)}?xml=1", as_json=False)
    if text is not None and "<steamID64>" not in text and "could not be found" not in text:   # it also says "please try again later" at times
        raise RuntimeError("the service isn't answering properly right now")
    if "<steamID64>" not in (text or ""):
        return None

    def shown_before():
        """What the account was shown as before. The site keeps the last ten names."""
        rows = got(f"https://steamcommunity.com/id/{urllib.parse.quote(u)}/ajaxaliases/")
        if not isinstance(rows, list):
            raise RuntimeError("the answer couldn't be read")
        rows = [(plain(r.get("newname")), written_day(str(r.get("timechanged")).split(" @")[0], "%b %d, %Y")) for r in rows if isinstance(r, dict)]   # newest first, with the day each began
        return [(n, E.iso_day(rows[i - 1][1]) if i and rows[i - 1][1] else "", False) for i, (n, _) in enumerate(rows) if n and n != tag("steamID")]

    def tag(name):
        m = re.search(rf"<{name}>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</{name}>", text, re.S)
        return plain(m.group(1)) if m else ""
    return dict(url="https://steamcommunity.com/id/" + u, earlier=E.check(f"Earlier names of Steam @{u}", shown_before) or [], name=tag("realname"), place=tag("location"), created=written_day(tag("memberSince"), "%B %d, %Y"), bio=tag("summary"),
                image=tag("avatarFull"), facts=[("Shown as", tag("steamID"))])


def chess_com(u):
    d = got("https://api.chess.com/pub/player/" + urllib.parse.quote(u.lower()))
    if not d:
        return None
    code = str(d.get("country") or "").rsplit("/", 1)[-1]
    return dict(url=d.get("url"), name=d.get("name"), created=day(d.get("joined")), place=d.get("location"), country=code if re.fullmatch("[A-Z]{2}", code) and code != "XX" else "",
                image=d.get("avatar"), facts=[("Last seen", E.iso_day(day(d.get("last_online"))))])


def lichess(u):
    d = got("https://lichess.org/api/user/" + urllib.parse.quote(u))
    if not d:
        return None
    p = d.get("profile") or {}
    return dict(url="https://lichess.org/@/" + u, name=p.get("realName") or " ".join(x for x in (p.get("firstName"), p.get("lastName")) if x), created=day(d.get("createdAt")),
                place=p.get("location"), country=p.get("flag") if re.fullmatch("[A-Z]{2}", str(p.get("flag") or "")) else "", bio=p.get("bio"),
                links=str(p.get("links") or "").split(), facts=[("Last seen", E.iso_day(day(d.get("seenAt"))))])


def docker_hub(u):
    d = got(f"https://hub.docker.com/v2/users/{urllib.parse.quote(u.lower())}/")
    return d and dict(url="https://hub.docker.com/u/" + u.lower(), name=d.get("full_name"), created=E.parse_date(d.get("date_joined")), place=d.get("location"), links=[d.get("profile_url")],
                      image=d.get("gravatar_url"), facts=[("Company", d.get("company"))])


def hacker_news(u):
    text = got(f"https://hacker-news.firebaseio.com/v0/user/{urllib.parse.quote(u)}.json", as_json=False)
    try:
        d = json.loads(text or "null") if (text or "").strip() else {"id": 0}
    except ValueError:
        d = {"id": 0}
    if d is not None and not (isinstance(d, dict) and d.get("id")):
        raise RuntimeError("the service sent something else than an answer")
    return d and dict(url="https://news.ycombinator.com/user?id=" + u, created=day(d.get("created")), bio=plain(d.get("about")), facts=[("Karma", d.get("karma"))])


def dev_to(u):
    d = got("https://dev.to/api/users/by_username?url=" + urllib.parse.quote(u.lower()))
    if not d:
        return None
    links = [d.get("website_url")] + [base + str(d[k]) for k, base in (("twitter_username", "https://x.com/"), ("github_username", "https://github.com/")) if d.get(k)]
    return dict(url="https://dev.to/" + u.lower(), name=d.get("name"), created=written_day(d.get("joined_at"), "%b %d, %Y"), place=d.get("location"), bio=d.get("summary"),
                image=d.get("profile_image"), proven=links[1:], links=links[:1])


def codeforces(u):
    status, d, _ = E.look("https://codeforces.com/api/user.info?handles=" + urllib.parse.quote(u), also=(400,))
    if status == 400 and "not found" in str((d or {}).get("comment", "")).lower():
        return None
    E.answered(status, 200)
    if not isinstance(d, dict):
        raise RuntimeError("the answer couldn't be read")
    r = next(iter(d.get("result") or []), None)
    return r and dict(url="https://codeforces.com/profile/" + u, name=" ".join(x for x in (r.get("firstName"), r.get("lastName")) if x), created=day(r.get("registrationTimeSeconds")),
                      place=", ".join(x for x in (r.get("city"), r.get("country")) if x), image=r.get("titlePhoto"), facts=[("Organisation", r.get("organization"))])


def gravatar_name(u):
    d = got("https://api.gravatar.com/v3/profiles/" + urllib.parse.quote(u.lower()))
    return d and gravatar_card(d)


def gravatar_card(d):
    return dict(url=d.get("profile_url"), name=d.get("display_name"), place=d.get("location"), bio=d.get("description"), image=d.get("avatar_url"),
                proven=[a.get("url") for a in d.get("verified_accounts") or [] if isinstance(a, dict) and not a.get("is_hidden")],
                facts=[("Job", d.get("job_title")), ("Company", d.get("company"))])


def tiktok(u):
    def pick(html):   # the page is 400 KB; only the part about the person is kept
        d = script_json(html, r'<script id="__UNIVERSAL_DATA_FOR_REHYDRATION__"[^>]*>(.*?)</script>')
        d = ((d or {}).get("__DEFAULT_SCOPE__") or {}).get("webapp.user-detail") or {}
        info = d.get("userInfo") or {}
        who = {k: (info.get("user") or {}).get(k) for k in ("nickname", "signature", "createTime", "avatarLarger", "privateAccount", "bioLink")}
        return json.dumps({"code": d.get("statusCode"), "user": who if info.get("user") else None, "stats": info.get("stats") or {}})
    d = json.loads(got(f"https://www.tiktok.com/@{urllib.parse.quote(u)}", as_json=False, pick=pick) or "{}")
    if d.get("user"):
        w, stats = d["user"], d["stats"]
        link = w["bioLink"].get("link") if isinstance(w.get("bioLink"), dict) else ""
        return dict(url="https://www.tiktok.com/@" + u, name=w["nickname"], created=day(w["createTime"]), bio=w["signature"], image=w["avatarLarger"], links=[link and "https://" + link.split("://")[-1]],
                    facts=[("Followers", stats.get("followerCount")), ("Videos", stats.get("videoCount")), ("Private account", "yes" if w.get("privateAccount") else "")])
    if d.get("code") in (10221, 10202, 10223):   # no such user
        return None
    raise RuntimeError("the page came without the profile in it")


def youtube(u):
    def pick(html):
        found = {k: (re.search(rx, html) or [None, ""])[1] for k, rx in (("joined", r'"joinedDateText":\{"content":"(?:Joined )?([^"]+)"'), ("country", r'"country":"([^"]{2,60})"'), ("subs", r'"subscriberCountText":"([^"]+)"'))}
        return json.dumps(dict(found, name=meta(html, "og:title"), bio=meta(html, "og:description"), image=meta(html, "og:image")))
    text = got(f"https://www.youtube.com/@{urllib.parse.quote(u)}/about?hl=en", as_json=False, pick=pick)
    d = json.loads(text) if text else None
    if not d:
        return None
    if not d["name"]:
        raise RuntimeError("the page came without the channel in it")
    return dict(url="https://www.youtube.com/@" + u, name=d["name"], created=written_day(d["joined"], "%b %d, %Y"), place=d["country"], bio=d["bio"], image=d["image"], facts=[("Followers", d["subs"].replace(" subscribers", ""))])


def soundcloud(u):
    def pick(html):
        items = script_json(html, r"window\.__sc_hydration = (\[.*?\]);</script>") or []
        who = next((x.get("data") for x in items if isinstance(x, dict) and x.get("hydratable") == "user"), None)
        return json.dumps({k: who.get(k) for k in ("username", "full_name", "city", "country_code", "description", "avatar_url", "followers_count")} if who else None)
    text = got("https://soundcloud.com/" + urllib.parse.quote(u.lower()), as_json=False, pick=pick)
    d = json.loads(text) if text else None
    if text and not d:
        raise RuntimeError("the page came without the profile in it")
    return d and dict(url="https://soundcloud.com/" + u.lower(), name=d["full_name"] or d["username"], place=d["city"], country=d["country_code"] or "", bio=d["description"],
                      image=str(d["avatar_url"] or "").replace("-large.", "-t500x500."), facts=[("Followers", d["followers_count"])])


def linktree(u):
    def pick(html):
        d = script_json(html, r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>')
        page = (((d or {}).get("props") or {}).get("pageProps")) or {}
        a = page.get("account") or {}
        return json.dumps(dict({k: a.get(k) for k in ("pageTitle", "description", "createdAt", "timezone", "profilePictureUrl")}, there=bool(a),
                               links=[x.get("url") for x in [*(page.get("socialLinks") or []), *(page.get("links") or [])] if isinstance(x, dict) and x.get("url")][:40]))
    text = got("https://linktr.ee/" + urllib.parse.quote(u.lower()), as_json=False, pick=pick)
    d = json.loads(text) if text else None
    if not d:
        return None
    if not d["there"]:
        raise RuntimeError("the page came without the profile in it")
    return dict(url="https://linktr.ee/" + u.lower(), name=str(d["pageTitle"] or "").lstrip("@"), created=day(d["createdAt"]), bio=d["description"], image=d["profilePictureUrl"], proven=d["links"],
                zone=d["timezone"], facts=[("Set up in time zone", d["timezone"])])


def about_me(u):
    text = got("https://about.me/" + urllib.parse.quote(u.lower()), as_json=False, pick=lambda h: json.dumps([meta(h, "og:title"), meta(h, "og:description"), (re.search(r'"location":"([^"]{2,80})"', h) or ["", ""])[1]]))
    d = json.loads(text) if text else None
    if d and not d[0]:
        raise RuntimeError("the page came without the profile in it")
    return d and dict(url="https://about.me/" + u.lower(), name=re.sub(r"\s+on about\.me$", "", d[0]), bio=d[1], place=d[2])


def reddit_archive(u):
    """When a Reddit account was first and last active. Works when Reddit itself turns us away, and for deleted accounts."""
    d = got("https://arctic-shift.photon-reddit.com/api/users/search?limit=1&author=" + urllib.parse.quote(u))
    if d is None or d.get("error"):
        raise RuntimeError(str((d or {}).get("error") or "no answer")[:80])
    who = next((x for x in d.get("data") or [] if str(x.get("author", "")).lower() == u.lower()), None)
    if not who:
        return None
    m = who.get("_meta") or {}
    first = min((x for x in (m.get("earliest_post_at"), m.get("earliest_comment_at")) if x), default=None)
    last = max((x for x in (m.get("last_post_at"), m.get("last_comment_at")) if x), default=None)
    return dict(url="https://www.reddit.com/user/" + u, created=day(first), created_is="first post or comment seen",
                facts=[("Last active", E.iso_day(day(last))), ("Posts and comments", (m.get("num_posts") or 0) + (m.get("num_comments") or 0)), ("Karma", m.get("total_karma"))])


def born_with(object_id):
    """When an account was made, from an ID of the kind that starts with the time it was handed out."""
    return day(int(object_id[:8], 16)) if re.fullmatch("[0-9a-f]{24}", str(object_id or "")) else None


def freelancer(u):
    d = got(f"https://www.freelancer.com/api/users/0.1/users?usernames%5B%5D={urllib.parse.quote(u)}&compact=true&avatar=true&display_info=true&country_details=true")
    who = next(iter((((d or {}).get("result") or {}).get("users") or {}).values()), None)
    if not who:
        return None
    where, clock = who.get("location") or {}, who.get("timezone") or {}
    country = where.get("country") or {}
    return dict(url="https://www.freelancer.com/u/" + u, name=who.get("public_name") if " " in str(who.get("public_name") or "") and who.get("public_name") != "Closed User" else "", created=day(who.get("registration_date")),
                place=", ".join(x for x in (where.get("city"), country.get("name")) if x), country=str(country.get("code") or "").upper(), zone=clock.get("timezone"),
                image="https:" + who["avatar_large_cdn"] if str(who.get("avatar_large_cdn") or "").startswith("//") and "unknown" not in who["avatar_large_cdn"] else "", facts=[("Uses the site to", {"freelancer": "find work", "employer": "hire people"}.get(who.get("role")))])


def calendly(u):
    d = got("https://calendly.com/api/booking/profiles/" + urllib.parse.quote(u.lower()))
    return d and dict(url="https://calendly.com/" + u.lower(), name=d.get("name"), bio="" if str(d.get("description")).startswith("Welcome to my") else d.get("description"), image=d.get("avatar_url"), zone=d.get("timezone"),
                      facts=[("Set to time zone", d.get("timezone"))])


def hackerrank(u):
    d = (got(f"https://www.hackerrank.com/rest/contests/master/hackers/{urllib.parse.quote(u)}/profile") or {}).get("model")
    return d and dict(url="https://www.hackerrank.com/profile/" + u, name=d.get("name") or " ".join(x for x in (d.get("personal_first_name"), d.get("personal_last_name")) if x), created=E.parse_date(d.get("created_at")),
                      place=d.get("country"), bio=d.get("short_bio"), image=d.get("avatar"), links=[d.get(k) for k in ("website", "linkedin_url", "github_url")], facts=[("School", d.get("school")), ("Company", d.get("company"))])


def mixcloud(u):
    d = got(f"https://api.mixcloud.com/{urllib.parse.quote(u)}/")
    return d and dict(url=d.get("url"), name=d.get("name"), created=E.parse_date(d.get("created_time")), place=", ".join(x for x in (d.get("city"), d.get("country")) if x), bio=d.get("biog"),
                      image=(d.get("pictures") or {}).get("large"), facts=[("Followers", d.get("follower_count"))])


def dailymotion(u):
    d = got(f"https://api.dailymotion.com/user/{urllib.parse.quote(u)}?fields=id,username,screenname,description,avatar_720_url,country,created_time,url")
    return d and dict(url=d.get("url"), name=d.get("screenname"), created=day(d.get("created_time")), country=str(d.get("country") or "").upper(), bio=d.get("description"), image=d.get("avatar_720_url"))


def wattpad(u):
    status, d, _ = E.look("https://www.wattpad.com/api/v3/users/" + urllib.parse.quote(u), also=(400,))
    if status == 400 and "not found" in str((d or {}).get("message", "")).lower():
        return None
    E.answered(status, 200)
    return dict(url="https://www.wattpad.com/user/" + u, name=d.get("name"), created=E.parse_date(d.get("createDate")), place=d.get("location"), bio=d.get("description"), image=d.get("avatar"), links=[d.get("website")],
                facts=[("Followers", d.get("numFollowers"))])


def minds(u):
    d = got("https://www.minds.com/api/v1/channel/" + urllib.parse.quote(u))
    c = d.get("channel")
    if not c:
        if "NotFound" in str(d.get("type")):
            return None
        raise RuntimeError("the service didn't give an answer")
    return dict(url="https://www.minds.com/" + u, name=c.get("name"), created=day(c.get("time_created")), place=c.get("city"), bio=c.get("briefdescription"), links=[c.get("website")] + [p.get("value") for p in c.get("social_profiles") or [] if isinstance(p, dict)])


def etoro(u):
    d = got("https://www.etoro.com/api/logininfo/v1.1/users/" + urllib.parse.quote(u))
    return d and dict(url="https://www.etoro.com/people/" + u.lower(), name=" ".join(x for x in (d.get("firstName"), d.get("lastName")) if x) if d.get("allowDisplayFullName") else "", bio=d.get("aboutMe"), facts=[("Language", d.get("languageIsoCode"))])


def vivino(u):
    d = got("https://api.vivino.com/users/" + urllib.parse.quote(u))
    if not d:
        return None
    at = d.get("address") or {}
    return dict(url="https://www.vivino.com/users/" + u, name=d.get("alias"), place=", ".join(x for x in (at.get("city"), at.get("state")) if x), country=str(at.get("country") or "").upper(), bio=d.get("bio"), links=[d.get("website")])


def speedrun(u):
    d = got("https://www.speedrun.com/api/v1/users?lookup=" + urllib.parse.quote(u))
    r = next((x for x in (d or {}).get("data") or [] if isinstance(x, dict)), None)
    if not r:
        return None
    where = r.get("location") or {}
    best = where.get("region") or where.get("country") or {}
    return dict(url=r.get("weblink"), created=E.parse_date(r.get("signup")), place=(best.get("names") or {}).get("international"), country=str((where.get("country") or {}).get("code") or "")[:2].upper(),
                links=[(r.get(k) or {}).get("uri") for k in ("twitch", "youtube", "twitter")])


def trello(u):
    d = got("https://api.trello.com/1/members/" + urllib.parse.quote(u))
    return d and dict(url=d.get("url"), name=d.get("fullName"), created=born_with(d.get("id")), bio=d.get("bio"), image=d["avatarUrl"] + "/170.png" if d.get("avatarUrl") else "")


def substack(u):
    d = got(f"https://substack.com/api/v1/user/{urllib.parse.quote(u.lower())}/public_profile")
    return d and dict(url="https://substack.com/@" + u.lower(), name=d.get("name"), created=E.parse_date(d.get("profile_set_up_at")), bio=d.get("bio"), image=d.get("photo_url"), links=[x.get("value") or x.get("url") for x in d.get("userLinks") or [] if isinstance(x, dict)])


def hugging_face(u):
    d = got(f"https://huggingface.co/api/users/{urllib.parse.quote(u)}/overview")
    return d and dict(url="https://huggingface.co/" + u, name=d.get("fullname"), created=born_with(d.get("_id")) or E.parse_date(d.get("createdAt")), bio=d.get("details"), image=d.get("avatarUrl"))


def twitch(u):
    text = (got(f"https://decapi.me/twitch/creation/{urllib.parse.quote(u)}?format=Y-m-d", as_json=False) or "").strip()
    if text.startswith("User not found"):
        return None
    made = written_day(text, "%Y-%m-%d")
    if not made:
        raise RuntimeError("the answer couldn't be read")
    pic = (got("https://decapi.me/twitch/avatar/" + urllib.parse.quote(u), as_json=False) or "").strip()
    return dict(url="https://www.twitch.tv/" + u, created=made, image=pic if pic.startswith("https://") else "")


def inaturalist(u):
    d = got("https://api.inaturalist.org/v1/users/autocomplete?per_page=5&q=" + urllib.parse.quote(u))
    r = next((x for x in (d or {}).get("results") or [] if str(x.get("login", "")).lower() == u.lower()), None)
    return r and dict(url="https://www.inaturalist.org/people/" + u, name=r.get("name"), created=E.parse_date(r.get("created_at")), image=r.get("icon_url"), facts=[("Sightings", r.get("observations_count"))])


def pinterest(u):
    def pick(html):
        return json.dumps([meta(html, "og:title"), meta(html, "og:description"), meta(html, "og:image"), "User not found" in html])
    title, about, pic, nobody = json.loads(got(f"https://www.pinterest.com/{urllib.parse.quote(u.lower())}/", as_json=False, pick=pick) or '["", "", "", true]')
    if not re.search(rf"\({re.escape(u)}\)", title, re.I):
        if nobody:
            return None
        raise RuntimeError("the page came without the profile in it")
    return dict(url=f"https://www.pinterest.com/{u.lower()}/", name=title.split(" (")[0], bio=re.sub(r"^.*? \| ", "", about), image=pic)


def paypal_me(u):
    """The name on a PayPal.Me page. PayPal shows it to everyone, so people can see whom they are about to pay."""
    title = got("https://www.paypal.com/paypalme/" + urllib.parse.quote(u), as_json=False, pick=lambda h: meta(h, "og:title"))
    m = re.match(r"Pay (.{2,60}) using PayPal", title or "")
    if not m:
        if "your very own" in (title or "") or title is None:
            return None
        raise RuntimeError("the page came without a name in it")
    return dict(url="https://paypal.me/" + u, name=m.group(1))


PROFILES = (("Freelancer", freelancer), ("Calendly", calendly), ("HackerRank", hackerrank), ("Mixcloud", mixcloud), ("Dailymotion", dailymotion), ("Wattpad", wattpad), ("Minds", minds), ("eToro", etoro), ("Vivino", vivino),
            ("Speedrun", speedrun), ("Trello", trello), ("Substack", substack), ("Hugging Face", hugging_face), ("Twitch", twitch), ("iNaturalist", inaturalist), ("Pinterest", pinterest), ("PayPal.Me", paypal_me),
            ("Bluesky", bluesky), ("Mastodon", mastodon), ("Keybase", keybase), ("Duolingo", duolingo), ("X", x_twitter), ("Steam", steam), ("Chess.com", chess_com), ("Lichess", lichess),
            ("Docker Hub", docker_hub), ("Hacker News", hacker_news), ("dev.to", dev_to), ("Codeforces", codeforces), ("Gravatar name", gravatar_name), ("TikTok", tiktok), ("YouTube", youtube),
            ("SoundCloud", soundcloud), ("Linktree", linktree), ("about.me", about_me), ("Reddit archive", reddit_archive))


def profile(case_dir, case, u, platform, found):
    """One profile as the page wants it, from what a lookup returned."""
    made, shown = found.get("created"), str(found.get("name") or "").strip()
    p = {"handle": u, "platform": platform, "url": str(found.get("url") or ""), "facts": [], "signals": [], "name": "", "place": " ".join(str(found.get("place") or "").split()), "bio": str(found.get("bio") or "")[:500],
         "country": found.get("country") or country_of(str(found.get("place") or "")), "created": E.iso_day(made) if made else "", "zone": str(found.get("zone") or ""),
         "links": list(dict.fromkeys(str(x) for x in found.get("links") or [] if x))[:40], "proven": list(dict.fromkeys(str(x) for x in found.get("proven") or [] if x))[:40]}
    if shown:
        p["facts"].append(E.fact("Name", shown))
        if looks_like_name(shown):
            p["name"] = shown
            if case.get("name") and names_match(shown, case["name"]) is False:
                p["signals"].append(E.sig("info", f"Profile name \"{shown}\" differs from the name they gave", "name"))
    if made:
        what = found.get("created_is")
        p["facts"].append(E.fact("First post or comment seen" if what else "Created", f"{E.iso_day(made)} ({E.age_text(made)})"))
        if E.days_since(made) < 90 and not what:
            p["signals"].append(E.sig("warn", f"{platform} account is only {plural(max(0, E.days_since(made)), 'day')} old", "young"))
    if p["place"] or p["country"]:
        p["facts"].append(E.fact("Location", p["place"] or country_name(p["country"])))
    p["facts"] += [E.fact(k, f"{v:,}" if isinstance(v, int) else v) for k, v in found.get("facts") or [] if v not in (None, "", 0)]
    if found.get("earlier"):
        p["earlier"] = [[str(n)[:60], str(t or "")[:20], bool(user)] for n, t, user in found["earlier"]][:20]
        for user in (True, False) if platform != "Earlier X names" else ():   # that one says it itself
            told = aliases.renamed(platform, u, [(n, t) for n, t, k in p["earlier"] if k is user], case.get("name"), user)
            if told:
                p["signals"].append(E.sig(told[0], told[1], "renamed" if told[0] != "info" else None))
    p["job"] = next((str(v)[:80] for k, v in found.get("facts") or [] if k == "Job" and v), "")
    if found.get("wallets"):
        p["wallets"] = [str(w) for w in found["wallets"]][:10]
    if found.get("age"):
        p["age"] = found["age"]
        p["facts"].insert(0, E.fact("Age", f"{found['age']} on this profile"))
    if found.get("dating"):
        p["dating"] = True
    p["signals"] += [E.sig(level, text, "renamed" if level != "info" else None) for level, text in found.get("signals") or []]
    if p["bio"]:
        p["facts"].append(E.fact("Bio", p["bio"][:200]))
    pic = str(found.get("image") or "")
    if pic.startswith("https://") and not PLACEHOLDER.search(pic):
        p["image"] = E.save_image(case_dir, f"found-{re.sub(r'[^a-z0-9]', '', platform.lower())}-{u}", pic)
    return p


def profile_jobs(case, case_dir, handles, profiles):
    """Lookups of every username on every site above."""
    def one(name, fn, u):
        found = fn(u)
        if found:
            if not any(v and k != "url" and (k != "facts" or any(x[1] for x in v if len(x) > 1)) for k, v in found.items()):   # an address and nothing else: the answer wasn't about anybody
                raise RuntimeError("the answer had nothing about this account in it")
            profiles.append(profile(case_dir, case, u, re.sub(r" name$", "", name), found))
    import profiles as more   # it uses the helpers above
    jobs, alphabet = [], {**ALPHABET, **more.ALPHABET}
    for u in handles:
        for name, fn in (*PROFILES, *more.MORE):
            if name not in alphabet or re.fullmatch(alphabet[name], u, re.I):   # sites that don't allow such a username can't have it
                jobs.append((f"{name} @{u}", lambda name=name, fn=fn, u=u: one(name, fn, u)))
        jobs.append((f"Well-known people @{u}", lambda u=u: famous(u, profiles)))
    return jobs


def famous(u, profiles):
    """Whether a username is the official account of somebody well known, from Wikidata. Fake profiles borrow those."""
    q = "|".join(f"{p}={u}" for p in ("P2003", "P2002", "P7085", "P11245"))   # Instagram, X, TikTok, YouTube
    d = got("https://www.wikidata.org/w/api.php?action=query&list=search&format=json&srlimit=1&srsearch=" + urllib.parse.quote("haswbstatement:" + q))
    hit = next(iter(((d or {}).get("query") or {}).get("search") or []), None)
    if not hit:
        return
    e = got("https://www.wikidata.org/w/api.php?action=wbgetentities&format=json&languages=en&props=labels|descriptions&ids=" + hit["title"])
    e = ((e or {}).get("entities") or {}).get(hit["title"]) or {}
    name = ((e.get("labels") or {}).get("en") or {}).get("value") or ""
    about = ((e.get("descriptions") or {}).get("en") or {}).get("value") or ""
    if name:
        profiles.append({"handle": u, "platform": "Well-known people", "url": "https://www.wikidata.org/wiki/" + hit["title"], "facts": [E.fact("Official account of", name + (f", {about}" if about else ""))],
                         "name": "", "place": "", "country": "", "created": "", "links": [], "proven": [], "bio": "", "zone": "",
                         "signals": [E.sig("warn", f"Wikidata lists @{u} as an official account of {name}{f' ({about})' if about else ''}. Fake profiles often borrow a well-known person's name and pictures", "famous")]})


# ---------------------------------------------------------------- email

def leaks(addr, out):
    """How long an address has been in use, going by known data leaks. Only the number and the dates are kept: which sites leaked
    can say things about a person that are none of our business."""
    d = got("https://leakcheck.io/api/public?check=" + urllib.parse.quote(addr))
    dates = sorted(s["date"] for s in (d or {}).get("sources") or [] if re.fullmatch(r"\d{4}-\d{2}", str(s.get("date") or "")))
    if not (d or {}).get("success") and "not found" not in str((d or {}).get("error", "")).lower():
        raise RuntimeError("the service didn't give an answer")
    n = int((d or {}).get("found") or 0) if (d or {}).get("success") else 0
    if not n:
        out["signals"].append(E.sig("info", "Not in any known data leak. Common for new or little-used addresses, and for careful people"))
        return
    out["facts"].append(E.fact("Known data leaks", f"{plural(len(d.get('sources') or []) or n, 'leak')}" + (f", the first in {dates[0]}" if dates else "")))
    if dates:
        first = datetime.strptime(dates[0], "%Y-%m").replace(tzinfo=timezone.utc)
        out["events"].append({"date": dates[0] + "-01", "what": "Email address in a data leak for the first time", "kind": "seen"})
        if E.days_since(first) > 3 * 365:
            out["signals"].append(E.sig("info", f"The address has been in use since {dates[0][:4]} or earlier, which counts in their favour: scammers' addresses are usually new"))


def commits(addr, out):
    """Code published with this address, which gives a GitHub username and the name they used."""
    d = got("https://api.github.com/search/commits?per_page=5&q=" + urllib.parse.quote(f"author-email:{addr}"), headers={"Accept": "application/vnd.github+json"})
    hits = [i for i in (d or {}).get("items") or [] if str((((i.get("commit") or {}).get("author")) or {}).get("email", "")).lower() == addr]
    if not hits:
        return
    names = [i["commit"]["author"].get("name") or "" for i in hits]
    name, login = max(names, key=names.count), next(((i.get("author") or {}).get("login") for i in hits if (i.get("author") or {}).get("login")), "")
    if fold(name).strip() in ("your name", "name", "root", "user", "unknown", "test", "admin", "ubuntu"):   # nobody filled it in
        name = ""
    if not name and not login:
        return
    out["facts"].append(E.fact("Published code as", name + (f" (GitHub @{login})" if login else "")))
    if looks_like_name(name):
        out["names"].append({"source": "Code published with the email", "name": name})
    if login:
        out["alt_handles"].append(login.lower())
        out["accounts"].append("https://github.com/" + login)


def gravatar_email(addr, out):
    """The newer Gravatar profile: job, company and accounts whose ownership was checked."""
    d = got("https://api.gravatar.com/v3/profiles/" + hashlib.sha256(addr.encode()).hexdigest())
    if not d:
        return
    for label, key in (("Gravatar job", "job_title"), ("Gravatar company", "company")):
        if d.get(key):
            out["facts"].append(E.fact(label, d[key]))
    out["accounts"] += [u for u in gravatar_card(d)["proven"] if u]


# ---------------------------------------------------------------- phone

VOIP_COMPANY = re.compile(r"bandwidth|onvoy|inteliquent|sinch|peerless|twilio|telnyx|neutral tandem|google|ymax|magicjack|vonage|textnow|pinger|commio|thinq|ringcentral|broadvox|xcast|"
                          r"\bteli\b|telecom network|brightlink|plivo|voxbone|level 3|broadsoft|callcentric|flowroute|intelepeer|skype|ooma|grasshopper|dialpad|zoom voice|teltech", re.I)


def e164(case):
    raw = phone_text(case.get("phone"), case.get("region") or "US")
    try:
        import phonenumbers
        return phonenumbers.format_number(phonenumbers.parse(raw, case.get("region") or "US"), phonenumbers.PhoneNumberFormat.E164)
    except Exception:
        digits = re.sub(r"\D", "", raw)
        return "+" + digits if raw.startswith("+") else "+1" + digits if len(digits) == 10 else ""


def phone_jobs(case, out):
    number = e164(case)
    if not number:
        return []
    digits = number[1:]
    if digits.startswith("888") and len(digits) in (7, 11):
        return [("Telegram number", lambda: telegram_number(digits, out))]
    jobs = [("Throwaway phone numbers", lambda: throwaway(digits, out)), ("SpamCalls.net", lambda: spam_calls(digits, out))]
    if re.match(r"447\d{9}$", digits):
        jobs.append(("UK number register", lambda: uk_block(digits[2:], out)))
    if number.startswith("+1") and len(digits) == 11:
        area, prefix, line = digits[1:4], digits[4:7], digits[7:]
        jobs += [("FTC call complaints", lambda: ftc(area + prefix + line, out)), ("FCC call complaints", lambda: fcc(f"{area}-{prefix}-{line}", out)),
                 ("Phone number block", lambda: block(area, prefix, line, out)), ("RoboKiller", lambda: robokiller(area, prefix, line, out)), ("Should I Answer", lambda: should_i_answer(area + prefix + line, out))]
    return jobs


UK_NETWORKS = re.compile(r"telefonica|vodafone|hutchison|\bee limited|orange|t-mobile|virgin|\bsky uk|talktalk|lycamobile|vectone|truphone|manx telecom|\bjt \(|\bsure |airtel|british telecom|\bbt\b|tesco|gibtel", re.I)


def uk_block(national, out):
    """Which company the British regulator Ofcom gave a mobile number's block to. Anything but a mobile network rents its numbers to apps, businesses and call services."""
    def tidy(body):
        found = {}
        for line in body.decode("utf-8", "replace").splitlines():
            cells = [c.strip() for c in line.split(",")]
            block = cells[0].replace(" ", "")
            if block.isdigit() and block[0] == "7" and len(cells) > 2:
                found[block] = cells[2] if cells[1].startswith("Alloc") else "" if cells[1].lower().startswith(("free", "protected")) else None
        found = {k: v for k, v in found.items() if v is not None}
        if len(found) < 2000:
            raise RuntimeError("the list has a new layout, so it wasn't used")
        return json.dumps(found)
    with open(kept("ofcom-7.json", "https://static.ofcom.org.uk/static/numbering/S7.csv", tidy), encoding="utf-8") as f:
        table = json.load(f)
    company = next((table[national[:n]] for n in range(9, 2, -1) if national[:n] in table), None)
    if company is None:
        return
    if not company:
        out["signals"].append(E.sig("warn", "According to the British regulator's register, this block of numbers hasn't been given to any phone company. A call that shows it has a made-up number", "invented"))
        return
    shown = re.sub(r"\s*\((?:TM|Orange|C&W)\s*\)?|\s*\( ?TM\)", "", company).strip()
    out["facts"].append(E.fact("Number block given to", f"{shown} (Ofcom's register)"))
    out["voip_block"] = ""
    if not UK_NETWORKS.search(company):
        out["voip_block"] = shown
        out["signals"].append(E.sig("warn", f"According to the British regulator's register, the number comes from a block that belongs to {shown}, which isn't a mobile network. Such companies rent numbers to apps, businesses and call services. "
                                            "Numbers can move between companies, so this is a hint", "voip-range"))


def robokiller(area, prefix, line, out):
    """What an app that blocks unwanted calls has seen of a US number: how many calls, how many complaints, and the last day it rang somebody."""
    text = got(f"https://lookup.robokiller.com/p/{area}-{prefix}-{line}", as_json=False, pick=lambda h: json.dumps([plain((re.search(rf'id="{k}".*?<h3[^>]*>(.*?)</h3>', h, re.S) or ["", ""])[1]) for k in ("userReputation", "totalCall", "userReports", "lastCall")]))
    if text is None:
        return
    view, calls, reports, last = json.loads(text)
    if not view:
        raise RuntimeError("the page came without the number in it")
    calls, reports = int(re.sub(r"\D", "", calls) or 0), int(re.sub(r"\D", "", reports) or 0)
    if calls or reports:
        out["facts"].append(E.fact("RoboKiller", f"{plural(calls, 'call')} seen, {plural(reports, 'complaint')}" + (f", last on {last}" if last else "")))
    if reports >= 3 and view == "Negative":
        out["signals"].append(E.sig("warn", f"{plural(reports, 'person', 'people')} reported this number as unwanted in the app RoboKiller. Callers can fake the number shown, so the owner isn't always to blame", "reports"))


def should_i_answer(number, out):
    """Ratings by people who were called by a US number."""
    text = got("https://www.shouldianswer.com/phone-number/" + number, as_json=False, pick=lambda h: json.dumps([number in h, plain((re.search(r"((?:Positive|Negative|Neutral) ratings?: \d+ of \d+[^<]*)", h) or ["", ""])[1]), "Nobody has rated this number" in h,
        plain((re.search(r"most often <b>(.*?)</b>", h) or ["", ""])[1])]))
    if text is None:
        return
    real, votes, none, kind = json.loads(text)
    m = re.match(r"(\w+) ratings?: (\d+) of (\d+)(?:, (\d+) negative)?", votes)
    if not real or not (m or none):
        raise RuntimeError("the page came without the number in it")
    if not m:
        return
    total, bad = int(m.group(3)), int(m.group(2)) if m.group(1) == "Negative" else int(m.group(4) or 0)
    out["facts"].append(E.fact("Should I Answer", f"{plural(total, 'rating')}, {bad} of them negative" + (f", mostly \"{kind}\"" if kind else "")))
    if bad >= 5 and bad >= total * 0.7:
        out["signals"].append(E.sig("warn", f"{bad} of {plural(total, 'person', 'people')} who rated this number on Should I Answer had a bad experience" + (f", mostly \"{kind}\"" if kind else ""), "reports"))


def telegram_number(digits, out):
    """+888 numbers are sold by Telegram for crypto. Fragment is its shop, and shows which wallet bought one."""
    out["signals"].append(E.sig("warn", "+888 isn't a country. It is an anonymous number that Telegram sells for crypto, so that people can use Telegram without a phone number of their own. It can't be called", "voip-range"))
    status, text, _ = E.look("https://fragment.com/number/" + digits, as_json=False, follow=False, pick=lambda h: json.dumps([(re.search(r'tm-section-header-status[^>]*>([^<]+)', h) or ["", ""])[1], (re.search(r'gram\.org/address/([\w-]+)', h) or ["", ""])[1], (re.search(r'Purchased on <time datetime="([\d-]{10})', h) or ["", ""])[1]]))
    E.answered(status, 200, 302)
    state, wallet, bought = json.loads(text) if status == 200 and text else ("", "", "")
    out["facts"] += [E.fact("On Fragment", f"{state}{f', bought on {bought}' if bought else ''}"), E.fact("Owner's TON wallet", wallet)] if state else [E.fact("On Fragment", "Not known there")]


def spam_calls(digits, out):
    """A complaint site that takes reports from all countries, not just the US."""
    status, text, _ = E.look("https://spamcalls.net/en/num/" + digits, as_json=False, also=(410,), pick=lambda h: plain((re.search(r"<title>(.*?)</title>", h, re.S) or ["", ""])[1]))
    E.answered(status, 200, 404, 410)
    if status == 200 and digits not in re.sub(r"\D", "", text or ""):
        raise RuntimeError("the page came without the number in it")
    m = re.search(r"\((\d+) User Reports?\)", text or "") if status == 200 else None
    if m:
        n, what = int(m.group(1)), (re.search(r"☎\s*(.+?) from ", text) or ["", ""])[1]
        out["facts"].append(E.fact("SpamCalls.net", f"{plural(n, 'report')}{f', mostly {what.lower()}' if what else ''}"))
        out["signals"].append(E.sig("warn" if n >= 3 else "info", f"{plural(n, 'person', 'people')} reported this number on SpamCalls.net{f', mostly for {what.lower()}' if what else ''}. Anyone can report a number there, and callers can fake the number shown", "reports" if n >= 3 else None))


def throwaway(digits, out):
    try:
        if "+" + digits in kept_list("throwaway-now.txt"):
            out["signals"].append(E.sig("bad", "This number is one of the 1,000 throwaway numbers used most at the moment, on a list by the security company Castle. Anyone can read the messages sent to those, so nobody really owns it", "reports"))
            return
        missing = False
    except E.Offline:
        raise
    except Exception:   # the bigger list may still know it
        missing = True
    seen = kept_list("throwaway-numbers.json").get(digits)
    if not seen:
        if missing:
            raise RuntimeError("one of the two lists couldn't be read")
        return
    when = E.parse_date(seen)
    if when and E.days_since(when) > 730:   # long enough for the number to have been given to someone else
        out["signals"].append(E.sig("info", f"This number was on a public list of throwaway numbers in {seen[:4]}. It may belong to someone else by now"))
    else:
        out["signals"].append(E.sig("bad", f"This number is on a public list of throwaway numbers, last seen on {seen}. Anyone can read the messages sent to those, so nobody really owns it", "reports"))


def ftc(ten, out):
    d = got("https://www.usacallerlookup.com/wp-json/ucl/v1/number/" + ten)
    c = (d or {}).get("complaints")
    if not isinstance(c, dict):
        raise RuntimeError("the service didn't give an answer")
    n = int(c.get("total") or 0)
    if n:
        what = ", ".join(str(t.get("subject") if isinstance(t, dict) else t) for t in (c.get("top_subjects") or [])[:2])
        out["facts"].append(E.fact("FTC complaints", f"{n}, {str(c.get('first_seen') or '')[:10]} to {str(c.get('last_seen') or '')[:10]}" + (f" ({what})" if what else "")))
        out["complaints"] = max(n, out.get("complaints", 0))


def fcc(dashed, out):
    d = got("https://opendata.fcc.gov/resource/vakf-fz8e.json?" + urllib.parse.urlencode({"caller_id_number": dashed, "$select": "count(*) as n,max(issue_date) as last"}))
    n = int((d or [{}])[0].get("n") or 0) if isinstance(d, list) else 0
    if n:
        out["facts"].append(E.fact("FCC complaints", f"{n}, last on {str(d[0].get('last') or '')[:10]}"))
        out["complaints"] = max(n, out.get("complaints", 0))


def phone_summary(out):
    """One finding for both complaint records: many people complain to both."""
    n = out.get("complaints", 0)
    if n:
        text = f"{plural(n, 'person', 'people')} complained to US authorities about unwanted calls showing this number. Callers can fake the number shown, so the owner isn't always to blame"
        out["signals"].append(E.sig("warn", text, "reports") if n >= 3 else E.sig("info", text))
    return out


def block(area, prefix, line, out):
    """Which phone company the block of numbers was given to. Numbers can move between companies, so it's a hint."""
    text = got(f"https://www.localcallingguide.com/xmlprefix.php?npa={area}&nxx={prefix}", as_json=False, pick=lambda t: t[t.find("<root"):] if "<root" in t else "")
    if not text:
        raise RuntimeError("the service didn't give an answer")
    rows = {}
    for row in re.findall(r"<prefixdata>(.*?)</prefixdata>", text, re.S):
        get = lambda tag: html_lib.unescape((re.search(rf"<{tag}>(.*?)</{tag}>", row) or ["", ""])[1]).strip()   # noqa: B023, E731
        rows[get("x")] = (get("company-name"), get("rc"), get("region"))
    company = (rows.get(line[0]) or rows.get("A") or ("", "", ""))[0]
    if not company:
        return
    company = re.sub(r"\s*-\s*[A-Z]{2}$", "", company)
    shown = company.title() if company.isupper() else company
    out["facts"].append(E.fact("Number block given to", shown))
    if VOIP_COMPANY.search(company):
        out["voip_block"] = shown
        out["signals"].append(E.sig("warn", f"The number comes from a block that belongs to {shown}, a company that supplies internet phone numbers to apps and businesses. "
                                            "Numbers can move between companies, so this is a hint. Twilio can say for sure", "voip-range"))


# ---------------------------------------------------------------- lists kept on this computer

RAW = "https://raw.githubusercontent.com/"
SCAM_LISTS = (   # run by volunteers. Each has mistakes, so one alone is a caution and two are serious
    ("MetaMask", "MetaMask/eth-phishing-detect/main/src/config.json"), ("ScamSniffer", "scamsniffer/scam-database/main/blacklist/domains.json"),
    ("PhishDestroy", "phishdestroy/destroylist/main/list.txt"), ("Jarelllama", "jarelllama/Scam-Blocklist/main/lists/wildcard_domains/scams.txt"),
    ("Global Anti-Scam Org", "elliotwutingfeng/GlobalAntiScamOrg-blocklist/main/global-anti-scam-org-scam-urls.txt"), ("DurableNapkin", "durablenapkin/scamblocklist/master/hosts.txt"),
    ("Crypto Scam Feed", "spmedia/Crypto-Scam-and-Crypto-Phishing-Threat-Intel-Feed/main/detected_urls.txt"), ("Spam404", "Spam404/lists/master/main-blacklist.txt"), ("Chống Lừa Đảo, Vietnam's anti-scam project", "elliotwutingfeng/ChongLuaDao-Phishing-Blocklist/main/urls.txt"),
    ("OpenPhish", "openphish/public_feed/refs/heads/main/feed.txt"), ("Watchlist Internet, Austria's list of fake shops", "nice42q/watchlist-internet/main/blocklist-domains.txt"), ("Polkadot", "polkadot-js/phishing/master/all.json"), ("CryptoScamDB", "CryptoScamDB/blacklist/master/data/urls.yaml"),
    ("The DSP Project, sites found by Discord communities", "Discord-AntiScam/scam-links/main/list.txt"), ("SCAMA.NET", "scamaNet/blocklist/main/blocklist.txt"))
OFAC = "0xB10C/ofac-sanctioned-digital-currency-addresses/lists/sanctioned_addresses_"
OTHER_LISTS = {"throwaway-numbers.json": "iP1SMS/disposable-phone-numbers/master/number-list.json", "throwaway-now.txt": "castle/disposable-phone-numbers/main/disposable-phone-numbers.txt", "wallets-scamsniffer.json": "scamsniffer/scam-database/main/blacklist/address.json",
               "wallets-mew.json": "MyEtherWallet/ethereum-lists/master/src/addresses/addresses-darklist.json", "tor.txt": "SecOps-Institute/Tor-IP-Addresses/master/tor-exit-nodes.lst",
               "wallets-etherscan.csv": "forta-network/labelled-datasets/main/labels/1/phishing_scams.csv", "wallets-forta.csv": "forta-network/labelled-datasets/main/labels/1/etherscan_malicious_labels.csv",
               "vpn.txt": "X4BNet/lists_vpn/main/output/vpn/ipv4.txt", "hosting.txt": "X4BNet/lists_vpn/main/output/datacenter/ipv4.txt",
               **{f"case-{key}.json": f"https://data.opensanctions.org/datasets/latest/{key}/entities.ftm.json" for key in ("il_mod_crypto", "us_fbi_lazarus_crypto", "ransomwhere")},
               **{f"ofac-{c}.txt": OFAC + c + ".txt" for c in ("XBT", "ETH", "TRX", "USDT", "USDC")}}
LIST_DAYS = 7
LIST_LIMIT = 40 << 20


def fetch_list(url):
    if E.OFFLINE:
        raise E.Offline("offline")
    body, status, _ = E._open(urllib.request.Request(url, headers={"User-Agent": E.UA}), 60, limit=LIST_LIMIT)
    if status != 200 or len(body) < 40:
        raise RuntimeError(f"HTTP {status}")
    return body


STATE_NAMES = {code: name.title() for name, code in US_STATE_NAMES.items()}
WHATSMYNAME = "WebBreacher/WhatsMyName/main/wmn-data.json"   # used by whatsmyname.py, and for one address in profiles.py


def plain_list(name, text):
    """Raise when a download that needs no rewriting isn't the list it should be."""
    if name.endswith(".json"):
        fine = bool(json.loads(text))
    else:
        rows = [r.strip() for r in text.splitlines() if r.strip() and not r.startswith("#")]
        fine = bool(rows) and not text.lstrip().startswith(("<", "{")) and all(re.match(r"[\w+.:-]", r) for r in rows[:50])
    if not fine:
        raise RuntimeError("the list has a new layout, so it wasn't used")


def kept(name, path, tidy=None):
    """The path of a list kept on this computer, fetched again once a week. An old copy is better than none."""
    folder = os.path.join(E.CACHE, "lists")
    file = os.path.join(folder, name)
    fresh = os.path.isfile(file) and datetime.now().timestamp() - os.path.getmtime(file) < LIST_DAYS * 86400
    if not fresh:
        try:
            body = E.fetch_list(path if path.startswith("https://") else RAW + path)
            text = tidy(body) if tidy else body.decode("utf-8", "replace")
            if not tidy:
                plain_list(name, text)
            size = os.path.getsize(file) if os.path.isfile(file) else 0
            if len(text.encode()) < size / 2 and datetime.now().timestamp() - os.path.getmtime(file) < 90 * 86400:   # lists grow. Half of one is a download that broke off
                raise RuntimeError("the list came in much shorter than last time, so the earlier copy was kept")
            os.makedirs(folder, mode=0o700, exist_ok=True)
            E.write_atomic(file, text)
        except Exception:
            if not os.path.isfile(file):
                raise
    return file


def tidy_case(body):
    """The wallets out of a list by OpenSanctions, with the note that goes with each, if there is one."""
    rows = [json.loads(line) for line in body.decode("utf-8", "replace").splitlines() if '"CryptoWallet"' in line]
    found = {a.lower(): ", ".join(r["properties"].get("notes") or [])[:80] for r in rows for a in r["properties"].get("publicKey") or []}
    if len(found) < 10:
        raise RuntimeError("the list has a new layout, so it wasn't used")
    return json.dumps(found)


def kept_list(name):
    with open(kept(name, OTHER_LISTS[name], tidy_case if name.startswith("case-") else None), encoding="utf-8", errors="replace") as f:
        if name.endswith(".csv"):
            return {line.split(",")[0].strip().lower() for line in f if line.startswith("0x")}
        if name.endswith(".json"):
            return json.load(f)
        return {line.strip().lower() if not name.startswith("ofac") else line.strip() for line in f if line.strip() and not line.startswith("#")}


def tidy_domains(body):
    """Any of the formats the scam lists come in, as one address per line."""
    text = body.decode("utf-8", "replace")
    if text.lstrip()[:1] in "[{":
        data = json.loads(text)
        rows = data if isinstance(data, list) else data.get("blacklist") or data.get("deny") or []
    else:
        rows = [re.sub(r"^(?:- name: |0\.0\.0\.0\s+|127\.0\.0\.1\s+|\|\||\*\.)", "", line.strip()) for line in text.splitlines() if line.strip() and line[0] not in "#![ "]
    found = {re.sub(r"^https?://|[/?#:^].*$", "", str(r).strip().lower()).removeprefix("www.") for r in rows}
    found = {r for r in found if re.fullmatch(r"[a-z0-9_-]+(\.[a-z0-9_-]+)+", r)}
    if len(found) < 100:
        raise RuntimeError("the list has a new layout, so it wasn't used")
    return "\n" + "\n".join(sorted(found)) + "\n"


@functools.lru_cache(None)
def checked_sites():
    """Sites that researchers looked at one by one and judged to be scams. The list comes with the program."""
    with gzip.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "scamsites.gz"), "rt", encoding="utf-8") as f:
        return frozenset(line.strip() for line in f if line[0] != "#")


def scam_lists(targets):
    """{host: [names of the lists it is on]}. Reads each list once and looks for all hosts, without loading a million of them."""
    wanted = {t: f"\n{t}\n".encode() for t in targets if t}
    on = {t: [] for t in wanted}
    checked = []

    def one(name, path):
        with open(kept("scam-" + re.sub(r"\W+", "-", name.lower()) + ".txt", path, tidy_domains), "rb") as f:
            data = f.read()
        checked.append(name)
        for t, needle in wanted.items():
            if needle in data:
                on[t].append(name)
    E.run_parallel([(f"Scam list: {n}", lambda n=n, p=p: one(n, p)) for n, p in SCAM_LISTS], workers=5)
    known = checked_sites()
    checked.append("ScamWeb")
    for t in wanted:
        if t in known:
            on[t].append("ScamWeb")
    return {t: sorted(names) for t, names in on.items()}, len(checked)


def scam_list_signal(names):
    shown = " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)
    if len(names) >= 2:
        return E.sig("bad", f"On {len(names)} separate scam lists ({shown})", "reports")
    if names == ["ScamWeb"]:
        return E.sig("warn", "Researchers who study scam sites have it in their collection (ScamWeb). One list alone can be wrong", "reports")
    return E.sig("warn", f"On a scam list run by volunteers ({shown}). One list alone can be wrong", "reports")


def security_dns(host):
    """True if Cloudflare's protective name service blocks the site as malware or phishing."""
    _, d, _ = E.look("https://security.cloudflare-dns.com/dns-query?type=A&name=" + urllib.parse.quote(host), headers={"Accept": "application/dns-json"})
    if not isinstance(d, dict) or "Status" not in d:
        raise RuntimeError("the service didn't give an answer")
    return any("Censored" in str(c) or "Blocked" in str(c) for c in ([d["Comment"]] if isinstance(d.get("Comment"), str) else d.get("Comment") or [])) \
        and all(a.get("data") == "0.0.0.0" for a in d.get("Answer") or [])


def first_certificate(domain):
    """The oldest security certificate of a site. For address endings that don't publish when a name was registered."""
    status, d, _ = E.look("https://crt.sh/?output=json&q=" + urllib.parse.quote(domain), timeout=30)
    if status != 200 or not isinstance(d, list):
        raise RuntimeError(f"HTTP {status}")
    return min((x for x in (E.parse_date(c.get("not_before")) for c in d if isinstance(c, dict)) if x), default=None)


def hidden_connection(ip):
    """"Tor", "VPN" or "hosting company" if an address belongs to one, else "". Compared on this computer."""
    if ip in kept_list("tor.txt"):
        return "Tor"
    addr = ipaddress.ip_address(ip)
    for name, kind in (("vpn.txt", "VPN"), ("hosting.txt", "hosting company")):
        head = ip.split(".")[0] + "."
        for line in kept_list(name):
            if (line.startswith(head) or int(line.split("/")[-1]) < 8) and addr in ipaddress.ip_network(line, strict=False):
                return kind
    return ""


# ---------------------------------------------------------------- wallets

GOPLUS = {"phishing_activities": "phishing", "cybercrime": "cybercrime", "money_laundering": "money laundering", "financial_crime": "financial crime", "darkweb_transactions": "dark web trade",
          "stealing_attack": "theft", "blackmail_activities": "blackmail", "sanctioned": "sanctions", "fake_kyc": "fake identity checks", "mixer": "hiding where money came from"}


def wallet_jobs(w):
    """Extra checks for one crypto address. Adds to it in place."""
    import money
    import traces
    import warned
    addr, chain = w["address"], w["chain"]
    jobs = [("Sanctioned wallets", lambda: sanctioned(w)), ("Seized and ransom wallets", lambda: in_a_case(w))]
    if chain.startswith("Ethereum"):
        jobs += [("Frozen by Tether", lambda: traces.frozen(w)), ("Blocked by Circle", lambda: traces.circle(w)), ("Where the money went", lambda: traces.eth_flow(w)), ("Scam wallet lists", lambda: listed_wallet(w)), ("GoPlus", lambda: goplus(w, "1")), ("Blockscout", lambda: blockscout(w)), ("BNB Chain", lambda: traces.bnb(w)), ("Web3 profile", lambda: web3_name(w))]
    elif chain == "Tron":
        jobs += [("GoPlus", lambda: goplus(w, "tron")), ("Frozen by Tether", lambda: traces.frozen(w)), ("Where the money went", lambda: traces.tron_flow(w))]
    elif chain == "Bitcoin":
        jobs.append(("Where the money went", lambda: traces.btc_owner(w)))
    elif chain == "TON":
        jobs = [("TON wallet", lambda: ton(w))]
    elif chain in ("Litecoin", "XRP", "Solana"):
        jobs = [(f"{chain} wallet", lambda: {"Litecoin": traces.litecoin, "XRP": traces.ripple, "Solana": traces.solana}[chain](w))]
    if chain in ("Bitcoin", "Tron", "XRP", "Cardano") or chain.startswith("Ethereum"):
        jobs.append(("Fake giveaway wallets", lambda: warned.giveaway(w)))
    return [(f"{n} {addr[:8]}", fn) for n, fn in jobs] + money.jobs(w)


def sanctioned(w):
    coins = ("XBT",) if w["chain"] == "Bitcoin" else ("TRX", "USDT") if w["chain"] == "Tron" else ("ETH", "USDT", "USDC")
    want = w["address"].lower()
    if any(want in {a.lower() for a in kept_list(f"ofac-{c}.txt")} for c in coins):
        w["signals"].append(E.sig("bad", "On the US sanctions list. Sending money to it is illegal for people in the US", "reports"))


CASES = (("il_mod_crypto", "bad", "Israel's government seized it. Its list is about paying for terrorism, and many wallets on it belong to money changers who also move money for scammers"),
         ("us_fbi_lazarus_crypto", "bad", "The FBI says it belongs to North Korea's hackers"), ("ransomwhere", "bad", "Victims of computer blackmail paid ransom to it"))


def in_a_case(w):
    want, read = w["address"].lower(), 0
    for key, level, text in CASES:
        try:
            found = kept_list(f"case-{key}.json")
        except E.Offline:
            raise
        except Exception as exc:
            problem = exc
            continue
        read += 1
        if want in found:
            w["signals"].append(E.sig(level, text + (f" ({found[want]})" if found[want] else ""), "reports"))
    if read < len(CASES):
        raise problem


def listed_wallet(w):
    want, names = w["address"].lower(), []
    if want in kept_list("wallets-etherscan.csv") or want in kept_list("wallets-forta.csv"):
        names.append("Etherscan")
    if want in {str(a).lower() for a in kept_list("wallets-scamsniffer.json")}:
        names.append("ScamSniffer")
    hit = next((x for x in kept_list("wallets-mew.json") if isinstance(x, dict) and str(x.get("address", "")).lower() == want), None)
    if hit:
        names.append("MyEtherWallet")
        if hit.get("comment"):
            w["facts"].append(E.fact("Reported for", str(hit["comment"])[:160]))
    if names:
        w["signals"].append(E.sig("bad", f"On the {' and '.join([', '.join(names[:-1]), names[-1]] if len(names) > 1 else names)} list{'' if len(names) == 1 else 's'} of scam wallets", "reports"))


def goplus(w, chain):
    status, d, _ = E.look(f"https://api.gopluslabs.io/api/v1/address_security/{w['address']}?chain_id={chain}")
    r = (d or {}).get("result")
    if status != 200 or not isinstance(r, dict):
        raise RuntimeError(f"HTTP {status}")
    why = [words for key, words in GOPLUS.items() if str(r.get(key)) == "1"]
    if why:
        w["signals"].append(E.sig("bad", f"The security service GoPlus links it to {', '.join(why)}" + (f" (reported by {r['data_source']})" if r.get("data_source") else ""), "reports"))
    elif str(r.get("blacklist_doubt")) == "1":
        w["signals"].append(E.sig("warn", "The security service GoPlus has it as suspicious", "reports"))


def blockscout(w):
    status, d, _ = E.look("https://eth.blockscout.com/api/v2/addresses/" + w["address"], timeout=20)
    if status == 404:
        return
    if status != 200 or not isinstance(d, dict):
        raise RuntimeError(f"HTTP {status}")
    try:
        eth = int(d.get("coin_balance") or 0) / 1e18
        w["facts"].append(E.fact("Balance now", f"{eth:,.4f} ETH" + (f" (${eth * float(d['exchange_rate']):,.0f})" if d.get("exchange_rate") and eth else "")))
    except (TypeError, ValueError):
        pass
    tags = [t.get("display_name") or t.get("label") for t in [*(d.get("public_tags") or []), *((d.get("metadata") or {}).get("tags") or [])] if isinstance(t, dict)]
    known = d.get("name") or next((t for t in tags if t), "")
    if known:
        w["facts"].append(E.fact("Known as", known))
    if d.get("is_scam") or d.get("reputation") == "scam":
        w["signals"].append(E.sig("bad", "The block explorer Blockscout marks it as a scam", "reports"))


def web3_name(w):
    """A name someone registered for their wallet, and the accounts they tied to it."""
    d = got("https://api.web3.bio/profile/" + w["address"])
    cards = [c for c in d or [] if isinstance(c, dict) and c.get("platform") not in ("ethereum", None)]
    if not cards:
        return
    w["facts"].append(E.fact("Wallet name", ", ".join(dict.fromkeys(str(c.get("identity")) for c in cards[:3]))))
    links = [v.get("link") for c in cards for v in (c.get("links") or {}).values() if isinstance(v, dict) and v.get("link")]
    w["accounts"] = list(dict.fromkeys(links))[:20]
    if w["accounts"]:
        w["signals"].append(E.sig("info", "Its owner tied public accounts to this wallet: " + ", ".join(w["accounts"][:4]) + ". Compare them with who they say they are"))


def ton(w):
    status, d, _ = E.look("https://tonapi.io/v2/accounts/" + w["address"])
    if status != 200 or not isinstance(d, dict):
        raise RuntimeError(f"HTTP {status}")
    w["facts"].append(E.fact("Balance now", f"{int(d.get('balance') or 0) / 1e9:,.2f} TON"))
    if d.get("name"):
        w["facts"].append(E.fact("Known as", d["name"]))
    if day(d.get("last_activity")):
        w["facts"].append(E.fact("Last used", E.iso_day(day(d["last_activity"]))))
    if d.get("is_scam"):
        w["signals"].append(E.sig("bad", "The TON network's own service marks it as a scam", "reports"))


# ---------------------------------------------------------------- their story

def quoted(s):
    return "'" + s.upper().replace("'", "''") + "'"


def any_form(where, first, last):
    """The question for a register, for the name as they gave it and for its full form."""
    return " OR ".join(f"({where(f, last)})" for f in forms(first))


def by_two(first_col, last_col):
    return lambda f, l: f"upper({last_col})={quoted(l)} AND upper({first_col}) like {quoted(f + '%')}"


# State registers of licensed people, free to search. where() takes first and last name; row() gives name, licence, status, city, first issued.
LICENCES = {
    "CO": ("Colorado", "https://data.colorado.gov/resource/7s5z-vewr.json", by_two("firstname", "lastname"),
           lambda r: (f"{r.get('firstname', '')} {r.get('lastname', '')}", r.get("licensetype"), r.get("licensestatusdescription"), r.get("city"), r.get("licensefirstissuedate"))),
    "CT": ("Connecticut", "https://data.ct.gov/resource/ngch-56tr.json", lambda f, l: f"upper(name) like {quoted(f + '% ' + l)}",
           lambda r: (r.get("name"), r.get("credential"), r.get("status"), r.get("city"), r.get("issuedate"))),
    "DE": ("Delaware", "https://data.delaware.gov/resource/pjnv-eaih.json", by_two("first_name", "last_name"),
           lambda r: (f"{r.get('first_name', '')} {r.get('last_name', '')}", r.get("license_type"), r.get("license_status"), r.get("city"), r.get("issue_date"))),
    "IL": ("Illinois", "https://data.illinois.gov/resource/pzzh-kp68.json", by_two("first_name", "last_name"),
           lambda r: (f"{r.get('first_name', '')} {r.get('last_name', '')}", r.get("description") or r.get("license_type"), r.get("license_status"), r.get("city"), r.get("original_issue_date"))),
    "WA": ("Washington", "https://data.wa.gov/resource/qxh8-f4bd.json", by_two("firstname", "lastname"),
           lambda r: (f"{r.get('firstname', '')} {r.get('lastname', '')}", r.get("credentialtype"), r.get("status"), "", r.get("firstissuedate"))),
    "TX": ("Texas", "https://data.texas.gov/resource/7358-krk7.json", lambda f, l: f"upper(owner_name) like {quoted(l + ', ' + f + '%')}",
           lambda r: (r.get("owner_name"), r.get("license_type"), "expires " + str(r.get("license_expiration_date_mmddccyy") or "")[:10], str(r.get("business_county") or "").title(), "")),
}
def by_name(col):
    """For tables that keep the whole name in one column, first name first."""
    return lambda f, l: f"upper({col}) like {quoted(f + '% ' + l)}"


def by_last(col, comma=""):
    return lambda f, l: f"(upper({col}) like {quoted(l + comma + ' ' + f + '%')} OR upper({col}) like {quoted(l + comma + '  ' + f + '%')})"   # some have two spaces


def turned(name):
    """"SMITH JOHN A" and "Smith, John A" as "JOHN A SMITH"."""
    last, _, rest = " ".join(str(name or "").replace(",", " ").split()).partition(" ")
    return f"{rest} {last}".strip()


def nice(text):
    """Without the shouting that registers are written in."""
    text = " ".join(str(text or "").split())
    if not text.isupper():
        return text
    return re.sub(r"\b(?:Llc|Llp|Lp|Pllc|Usa|Ny|Nyc|Ii|Iii)\b", lambda m: m.group(0).upper(), re.sub(r"(?<=[a-z])'S\b", "'s", text.title()))


NOTARY, RACING = r"\bnotary", r"\b(?:jockey|race ?horses?|horse (?:racing|trainer|breeder|owner)|horse ?racer|exercise rider)\b"
# Registers for one kind of work: (state, what it lists, table, the columns asked for, where(), row() as above, which jobs it fits, page to search by hand or "" for the table itself). The gender, race and birth year some of them publish aren't asked for.
WORK = (
    ("TX", "Texas nurses (RN)", "https://data.texas.gov/resource/tgb2-j935.json", "first_name,last_name,license_status,texas_license_issuance_date", by_two("first_name", "last_name"),
     lambda r: (f"{r.get('first_name')} {r.get('last_name')}", "Registered nurse", r.get("license_status"), "", r.get("texas_license_issuance_date")), r"\bnurse|\brn\b", "https://txbn.boardsofnursing.org/licenselookup"),
    ("TX", "Texas nurses (LVN)", "https://data.texas.gov/resource/yjie-tuwv.json", "first_name,last_name,license_status,county_of_residence,texas_license_issuance_date", by_two("first_name", "last_name"),
     lambda r: (f"{r.get('first_name')} {r.get('last_name')}", "Vocational nurse", r.get("license_status"), r.get("county_of_residence"), r.get("texas_license_issuance_date")), r"\bnurse|\blvn\b", "https://txbn.boardsofnursing.org/licenselookup"),
    ("TX", "Texas doctors", "https://data.texas.gov/resource/tm3v-pfq9.json", "first_name,last_name,license_type,registration_status,license_issue_date", by_two("first_name", "last_name"),
     lambda r: (f"{r.get('first_name')} {r.get('last_name')}", r.get("license_type"), r.get("registration_status"), "", r.get("license_issue_date")), r"\b(doctor|surgeon|physician|cardiologist|psychiatrist|pediatrician|anesthesiologist|dermatolog|neurolog|oncolog|orthop)", "https://profile.tmb.state.tx.us/"),
    ("TX", "Texas real-estate agents", "https://data.texas.gov/resource/s7ft-44qi.json", "first_name,last_name,license_type,status,county,original_license_date", by_two("first_name", "last_name"),
     lambda r: (f"{r.get('first_name')} {r.get('last_name')}", r.get("license_type"), r.get("status"), r.get("county"), r.get("original_license_date")), r"\breal ?estate|\brealtor", "https://www.trec.texas.gov/apps/license-holder-search/"),
    ("TX", "Texas insurance agents", "https://data.texas.gov/resource/kxv3-diwf.json", "name,license_type,expiration_date,city,license_issue_date", by_name("name"),
     lambda r: (r.get("name"), r.get("license_type"), "expires " + str(r.get("expiration_date"))[:10], r.get("city"), r.get("license_issue_date")), r"\binsurance|\badjuster", "https://www.sircon.com/ComplianceExpress/Inquiry/consumerInquiry.do?nonSscrb=Y"),
    ("NY", "New York real-estate agents", "https://data.ny.gov/resource/yg7h-zjbf.json", "license_holder_name,license_type,business_name,business_city,license_expiration_date", by_last("license_holder_name"),
     lambda r: (turned(r.get("license_holder_name")), f"{nice(r.get('license_type'))} at {nice(r.get('business_name'))}", "expires " + str(r.get("license_expiration_date"))[:10], r.get("business_city"), ""), r"\breal ?estate|\brealtor", "https://appext20.dos.ny.gov/nydos/selSearchType.do"),
    ("NY", "New York hairdressers, barbers and beauticians", "https://data.ny.gov/resource/ucu3-8265.json", "license_holder_name,license_type,license_expiration_date,license_effective_term", by_last("license_holder_name"),
     lambda r: (turned(r.get("license_holder_name")), r.get("license_type"), "expires " + str(r.get("license_expiration_date"))[:10], "", ""), r"\b(hair|barber|beautician|cosmet|nail tech|esthetician)", "https://appext20.dos.ny.gov/nydos/selSearchType.do"),
    ("CO", "Colorado real-estate agents", "https://data.colorado.gov/resource/4zse-6bnw.json", "firstname,lastname,licensetype,licensestatus,city,licensefirstissuedate", by_two("firstname", "lastname"),
     lambda r: (f"{r.get('firstname')} {r.get('lastname')}", r.get("licensetype"), r.get("licensestatus"), r.get("city"), r.get("licensefirstissuedate")), r"\breal ?estate|\brealtor|\bappraiser", "https://apps2.colorado.gov/dre/licensing/Lookup/LicenseLookup.aspx"),
    ("WA", "Washington contractors", "https://data.wa.gov/resource/4xk5-x9j6.json", "principalname,businessname,contractorlicensetypecodedesc,startdate", by_last("principalname", ","),
     lambda r: (turned(r.get("principalname")), f"{nice(r.get('contractorlicensetypecodedesc'))}, {nice(r.get('businessname'))}", "", "", r.get("startdate")), r"\b(contractor|builder|electrician|plumber|roofer|construction|carpenter)", "https://secure.lni.wa.gov/verify/"),
    ("WA", "Washington accountants", "https://data.wa.gov/resource/6du3-3h9e.json", "firstname,lastname,city,status,originalissue", by_two("firstname", "lastname"),
     lambda r: (f"{r.get('firstname')} {r.get('lastname')}", "Certified public accountant", r.get("status"), r.get("city"), r.get("originalissue")), r"\baccountant|\bcpa\b", "https://acb.wa.gov/licensee-search"),
    ("OR", "Oregon contractors", "https://data.oregon.gov/resource/g77e-6bhs.json", "rmi_name,full_name,license_type,city,lic_exp_date,orig_regis_date", by_name("rmi_name"),
     lambda r: (r.get("rmi_name"), f"Contractor, {nice(r.get('full_name'))}", "expires " + str(r.get("lic_exp_date"))[:10], r.get("city"), r.get("orig_regis_date")), r"\b(contractor|builder|roofer|construction|carpenter|plumber)", "https://search.ccb.state.or.us/search/"),
    ("OR", "Oregon electricians, plumbers and other building trades", "https://data.oregon.gov/resource/vhbr-cuaq.json", "full_name,lictype,lic_status,city", by_name("full_name"),
     lambda r: (r.get("full_name"), re.sub(r"^[\w ]{1,4}-", "", str(r.get("lictype") or "")), r.get("lic_status"), r.get("city"), ""), r"\b(electrician|plumber|elevator|boiler|building inspector)", ""),
    ("OR", "Oregon notaries", "https://data.oregon.gov/resource/j2pk-zk6z.json", "first_name,last_name,city,effective_date,expiration_date", by_two("first_name", "last_name"),
     lambda r: (f"{r.get('first_name')} {r.get('last_name')}", "Notary", "expires " + str(r.get("expiration_date"))[:10], r.get("city"), r.get("effective_date")), NOTARY, ""),
    ("VT", "Vermont electricians, plumbers and other building trades", "https://data.vermont.gov/resource/cy8e-89cz.json", "first_name,last_name,type_desc,level_desc,city,license_exp_date", by_two("first_name", "last_name"),
     lambda r: (f"{r.get('first_name')} {r.get('last_name')}", f"{r.get('type_desc')}, {r.get('level_desc')}", "expires " + str(r.get("license_exp_date"))[:10], r.get("city"), ""), r"\b(electrician|plumber|elevator|boiler|gas (?:fitter|installer|technician))", ""),
    ("NY", "New York notaries", "https://data.ny.gov/resource/rwbv-mz6z.json", "commission_holder_name,commissioned_county,term_issue_date,term_expiration_date", by_name("commission_holder_name"),
     lambda r: (r.get("commission_holder_name"), "Notary", "expires " + str(r.get("term_expiration_date"))[:10], r.get("commissioned_county"), ""), NOTARY, "https://appext20.dos.ny.gov/nydos/selSearchType.do"),
    ("NY", "New York crane operators", "https://data.ny.gov/resource/bu6a-ty84.json", "first_name,last_name,class,certificate_status,issued_date", by_two("first_name", "last_name"),
     lambda r: (f"{r.get('first_name')} {r.get('last_name')}", f"Crane operator, {r.get('class')}", r.get("certificate_status"), "", ""), r"\bcrane\b", ""),
    ("NY", "New York blasters", "https://data.ny.gov/resource/65tz-hymq.json", "first_name,last_name,class,certificate_status", by_two("first_name", "last_name"),
     lambda r: (f"{r.get('first_name')} {r.get('last_name')}", f"Blaster, {r.get('class')}", r.get("certificate_status"), "", ""), r"\bblast(?:er|ing)\b|\bexplosives?\b", ""),
    ("NY", "New York pyrotechnicians", "https://data.ny.gov/resource/83wd-skw3.json", "first_name,last_name,class,license_status", by_two("first_name", "last_name"),
     lambda r: (f"{r.get('first_name')} {r.get('last_name')}", f"Pyrotechnician, {r.get('class')}", r.get("license_status"), "", ""), r"\bpyrotech|\bfireworks?\b", ""),
    ("NY", "New York elevator mechanics and inspectors", "https://data.ny.gov/resource/cxfs-ya8e.json", "first_name,last_name,license_type,license_status", by_two("first_name", "last_name"),
     lambda r: (f"{r.get('first_name')} {r.get('last_name')}", re.sub(r" License(?: \(\w+\))?$", "", str(r.get("license_type") or "")), r.get("license_status"), "", ""), r"\belevator", ""),
    ("NY", "New York asbestos workers", "https://data.ny.gov/resource/95bk-87hc.json", "first_name,last_name,endorsement_type,certificate_status", by_two("first_name", "last_name"),
     lambda r: (f"{r.get('first_name')} {r.get('last_name')}", r.get("endorsement_type"), r.get("certificate_status"), "", ""), r"\basbestos", ""),
    ("NY", "New York mold assessors and removers", "https://data.ny.gov/resource/h6jr-vxqt.json", "first_name,last_name,license_type,license_status", by_two("first_name", "last_name"),
     lambda r: (f"{r.get('first_name')} {r.get('last_name')}", re.sub(r" License(?: \(\w+\))?$", "", str(r.get("license_type") or "")), r.get("license_status"), "", ""), r"\bmold\b", ""),
    ("NY", "New York home inspectors", "https://data.ny.gov/resource/r9fr-48vu.json", "first_name,last_name,hi_business_name,business_city,current_expire_date,original_issue_date", by_two("first_name", "last_name"),
     lambda r: (f"{r.get('first_name')} {r.get('last_name')}", f"Home inspector, {nice(r.get('hi_business_name'))}", "expires " + str(r.get("current_expire_date"))[:10], r.get("business_city"), r.get("original_issue_date")), r"\b(?:home|house|property) inspect", "https://appext20.dos.ny.gov/nydos/selSearchType.do"),
    ("NY", "New York appraisers", "https://data.ny.gov/resource/3nr4-s9yt.json", "applicant_name,license_type,business_city,exp_date,org_date", by_last("applicant_name"),
     lambda r: (turned(r.get("applicant_name")), nice(r.get("license_type")), "expires " + str(r.get("exp_date"))[:10], r.get("business_city"), r.get("org_date")), r"\bappraiser", "https://appext20.dos.ny.gov/nydos/selSearchType.do"),
    ("NY", "New York licensed guides", "https://data.ny.gov/resource/q9d5-zxbn.json", "last_name,name,activity_type_desc,city,expiration_date", lambda f, l: f"upper(last_name) like {quoted(l + '%')} AND upper(name) like {quoted(f + '%')}",
     lambda r: (f"{r.get('name')} {re.sub(r',.*$', '', str(r.get('last_name') or ''))}", f"Guide, {r.get('activity_type_desc')}", "expires " + str(r.get("expiration_date"))[:10], r.get("city"), ""), r"\b(?:fishing|hunting|hiking|climbing|rafting|wilderness|outdoors?|river|mountain|camping|adventure) guide", ""),
    ("NY", "New York horse racing", "https://data.ny.gov/resource/cz9u-yj7m.json", "name,occupation,eligibility,expires", by_name("name"),
     lambda r: (r.get("name"), nice(r.get("occupation")), str(r.get("eligibility") or ""), "", ""), RACING, ""),
    ("TX", "Texas notaries", "https://data.texas.gov/resource/gmd3-bnrd.json", "first_name,last_name,effective_date,expire_date", by_two("first_name", "last_name"),
     lambda r: (f"{r.get('first_name')} {r.get('last_name')}", "Notary", "expires " + str(r.get("expire_date") or ""), "", ""), NOTARY, ""),
    ("TX", "Texas home inspectors", "https://data.texas.gov/resource/pkr9-9isv.json", "first_name,last_name,license_type,status,county,original_license_date", by_two("first_name", "last_name"),
     lambda r: (f"{r.get('first_name')} {r.get('last_name')}", f"{r.get('license_type')} inspector", r.get("status"), r.get("county"), r.get("original_license_date")), r"\b(?:home|house|property|real estate) inspect", "https://www.trec.texas.gov/apps/license-holder-search/"),
    ("TX", "Texas horse and greyhound racing", "https://data.texas.gov/resource/2bw4-yv8x.json", "first_name,last_name,badge_desc,status_code,end_date", by_two("first_name", "last_name"),
     lambda r: (f"{r.get('first_name')} {r.get('last_name')}", re.sub(r"^\d+ - ", "", str(r.get("badge_desc") or "")), {"ACTV": "active", "EXPD": "expired"}.get(r.get("status_code"), str(r.get("status_code") or "")), "", ""), RACING, ""),
    ("CO", "Colorado notaries", "https://data.colorado.gov/resource/k4uv-yvnk.json", "firstname,lastname,commissionstart,commissionexpire", by_two("firstname", "lastname"),
     lambda r: (f"{r.get('firstname')} {r.get('lastname')}", "Notary", "expires " + str(r.get("commissionexpire"))[:10], "", ""), NOTARY, ""),
    ("DE", "Delaware notaries", "https://data.delaware.gov/resource/q8dr-mj6p.json", "full_name,city,expiration", by_name("full_name"),
     lambda r: (r.get("full_name"), "Notary", "expires " + str(r.get("expiration"))[:10], r.get("city"), ""), NOTARY, ""),
    ("DE", "Delaware ambulance crews", "https://data.delaware.gov/resource/ngcw-h7p4.json", "first_name,last_name,emt,emt_status,emr,emr_status", by_two("first_name", "last_name"),
     lambda r: (f"{r.get('first_name')} {r.get('last_name')}", "Emergency medical technician" if r.get("emt") == "Yes" else "First responder" if r.get("emr") == "Yes" else "Fire school certificate", r.get("emt_status") or r.get("emr_status"), "", ""),
     r"\bemt\b|\bemergency medical|\bambulance|\bfirst responder", ""),
)
WORK_NOTES = {"New York crane operators": "New York City licenses its own.", "New York elevator mechanics and inspectors": "New York City licenses its own.", "Delaware ambulance crews": "Paramedics are on another list.",
              "New York horse racing": "It has everyone who works with racehorses at a track, and the owners.", "Texas horse and greyhound racing": "It has everyone who works at a track, and the owners."}
CO_CODES = {"RN": "Registered nurse", "PN": "Practical nurse", "DR": "Physician", "DEN": "Dentist", "PHA": "Pharmacist", "PE": "Professional engineer", "PLS": "Land surveyor", "COS": "Cosmetologist",
            "JW": "Journeyman electrician", "ME": "Master electrician", "CPA": "Accountant", "NA": "Nurse aide", "VET": "Veterinarian", "PSY": "Psychologist", "PA": "Physician assistant"}
SYNONYMS = ((r"\b(doctor|surgeon|physician|cardiologist|psychiatrist|pediatrician|anesthesiologist)", ("physician", "medical doctor", "surgeon")), (r"\bnurse", ("nurse",)), (r"\breal estate|\brealtor", ("real estate", "broker", "salesperson")),
            (r"\baccountant", ("accountant", "cpa")), (r"\belectrician", ("electric",)), (r"\bengineer", ("engineer",)), (r"\b(hairdresser|barber|beautician)", ("cosmet", "barber")))
TEXAS_TRADES = r"\b(electrician|hairdress|barber|beautician|cosmet|hair ?stylist|nail tech|esthetician|massage|tow truck|hvac|air condition|auctioneer|midwife|dietit)"
LICENSED_JOBS = TEXAS_TRADES + (r"|\b(real estate|realtor|accountant|cpa\b|plumber|roofer|therapist|psycholog|counsell?or|social worker|pharmac|veterinar|optometrist|chiropract|physio|surveyor|architect|"
                                r"contractor|security guard|private investigator|locksmith|funeral|insurance agent|appraiser|tattoo|home inspector)")
LICENCE_SCOPE = {"WA": "health workers", "TX": "trades such as electricians, hairdressers and tow operators"}
NY_LAWYERS = "https://data.ny.gov/resource/eqw2-r5nb.json"
COMPANIES = {
    "NY": ("New York", "https://data.ny.gov/resource/n9v6-gdp6.json", "current_entity_name", lambda r: (r.get("current_entity_name"), r.get("entity_type"), r.get("initial_dos_filing_date"))),
    "TX": ("Texas", "https://data.texas.gov/resource/9cir-efmm.json", "taxpayer_name", lambda r: (r.get("taxpayer_name"), r.get("taxpayer_city"), r.get("sos_charter_date") or r.get("responsibility_beginning_date"))),
    "CO": ("Colorado", "https://data.colorado.gov/resource/4ykn-tg5h.json", "entityname", lambda r: (r.get("entityname"), r.get("entitystatus"), r.get("entityformdate"))),
    "CT": ("Connecticut", "https://data.ct.gov/resource/n7gp-d28j.json", "name", lambda r: (r.get("name"), r.get("status"), r.get("date_registration"))),
    "OR": ("Oregon", "https://data.oregon.gov/resource/tckn-sxa6.json", "business_name", lambda r: (r.get("business_name"), nice(r.get("entity_type")), r.get("registry_date"))),
}
# The same registers asked the other way round, for people who say they have a firm: (columns, where(), row() giving person, firm, what is known about it, since when). Home addresses some of them publish aren't asked for.
OWNERS = {
    "NY": ("https://data.ny.gov/resource/n9v6-gdp6.json", "chairman_name,current_entity_name,location_city,initial_dos_filing_date", by_name("chairman_name"),
           lambda r: (r.get("chairman_name"), r.get("current_entity_name"), nice(r.get("location_city")), r.get("initial_dos_filing_date")), "head of a corporation"),
    "TX": ("https://data.texas.gov/resource/jrea-zgmq.json", "taxpayer_name,outlet_name,outlet_city,outlet_permit_issue_date", by_name("taxpayer_name"),
           lambda r: (r.get("taxpayer_name"), r.get("outlet_name"), nice(r.get("outlet_city")), r.get("outlet_permit_issue_date")), "owner of a shop or business that pays sales tax"),
    "CO": ("https://data.colorado.gov/resource/4ykn-tg5h.json", "agentfirstname,agentlastname,entityname,entitystatus,entityformdate", by_two("agentfirstname", "agentlastname"),
           lambda r: (f"{r.get('agentfirstname')} {r.get('agentlastname')}", re.sub(r", (?:Dissolved|Delinquent|Withdrawn|Colorado Authority)\b.*$", "", str(r.get("entityname") or "")), r.get("entitystatus"), r.get("entityformdate")), "contact of a company"),
    "OR": ("https://data.oregon.gov/resource/tckn-sxa6.json", "first_name,last_name,business_name,city,registry_date", by_two("first_name", "last_name"),
           lambda r: (f"{r.get('first_name')} {r.get('last_name')}", r.get("business_name"), nice(r.get("city")), r.get("registry_date")), "contact of a company"),
}
HAS_A_FIRM = r"\b(?:owner|own (?:a|my|business)|entrepreneur|business ?(?:man|woman|person)|self[- ]employed|founder|co-?founder|ceo|president|proprietor|freelance\w*|contractor|builder|restaurateur|landlord|property developer|trader|importer|exporter|consultant)\b"
MODELS = "https://data.ny.gov/resource/hder-iq9y.json"
FINDER = {"CO": "https://apps2.colorado.gov/dora/licensing/lookup/licenselookup.aspx", "CT": "https://www.elicense.ct.gov/Lookup/LicenseLookup.aspx", "DE": "https://delpros.delaware.gov/OH_VerifyLicense",
          "IL": "https://online-dfpr.micropact.com/lookup/licenselookup.aspx", "WA": "https://fortress.wa.gov/doh/providercredentialsearch/", "TX": "https://www.tdlr.texas.gov/LicenseSearch/"}


def register(url, where, limit=50, columns=""):
    status, d, _ = E.look(url + "?" + urllib.parse.urlencode({"$where": where, "$limit": limit, **({"$select": columns} if columns else {})}), timeout=25)
    if status != 200 or not isinstance(d, list):
        raise RuntimeError(f"HTTP {status}")
    return [r for r in d if isinstance(r, dict)]


def year(text):
    m = re.search(r"\b(19|20)\d{2}\b", str(text or "")) or re.match(r"(?:19|20)\d{2}(?=\d{4}$)", str(text or ""))   # also 19271210
    return m.group(0) if m else ""


def how_many(first, last):
    """What a hit under this name is worth."""
    import clues
    n = clues.how_common(first, last)
    return f"About {round(n, -2) if n >= 1000 else round(n, -1) if n >= 100 else n:,} people in the US share it, so compare the town and the dates. " if n and n >= 20 else "A matching name is not confirmation. "


def story_jobs(case, kinds, first, last, item):
    """Register lookups that fit the job and place they claim. item() adds a result to the page."""
    jobs, state = [], us_state(case.get("location", ""))
    f, l = registry_spelling(first), registry_spelling(last)
    job = fold(case.get("occupation", ""))

    def same(name):
        parts = str(name or "").split(",")
        return names_match(" ".join(reversed(parts)) if len(parts) == 2 else str(name or ""), f"{f} {l}") is True

    def licences():
        name, url, where, row = LICENCES[state]
        raw = register(url, any_form(where, f, l), 100)
        rows = [(r[0], CO_CODES.get(r[1], f"type {r[1]}") if state == "CO" else r[1], *r[2:]) for r in map(row, raw) if same(r[0])]
        words = [w[:6] for w in re.findall(r"[a-z]{4,}", job)] + [w for rx, more in SYNONYMS if re.search(rx, job) for w in more]
        fits = lambda r: any(w in fold(str(r[1])) for w in words)   # noqa: E731
        rows.sort(key=lambda r: (not fits(r), "activ" not in fold(str(r[2])) or "inactiv" in fold(str(r[2]))))
        scope, n = LICENCE_SCOPE.get(state, "many kinds of licensed work"), sum(1 for r in rows if fits(r))
        if rows:
            item(f"{name} licence register", "found", f"{'At least ' if len(raw) >= 100 else ''}{plural(len(rows), 'licence')} in {name} under this name. {n or 'None'} of them {'looks' if n < 2 else 'look'} like the job they gave. "
                 f"A matching name is not confirmation. {E.THIRD_PARTY}.",
                 [{"label": str(r[0]).title(), "sub": " · ".join(str(x) for x in (r[1], str(r[2] or "").capitalize(), str(r[3] or "").title(), f"since {year(r[4])}" if year(r[4]) else "") if x), "url": FINDER[state]} for r in rows[:6]])
        else:
            item(f"{name} licence register", "not_found", f"No licence under \"{f} {l}\" in {name}. It covers {scope}, and not everyone needs a licence, so ask which one they have.", links=[{"label": "Search the register", "url": FINDER[state]}])

    def work(what, url, columns, where, row, page):
        page = page or url.replace("/resource/", "/d/").removesuffix(".json")   # the table itself
        rows = [r for r in map(row, register(url, any_form(where, f, l), 100, columns)) if same(r[0])]
        rows.sort(key=lambda r: ("activ" not in fold(str(r[2])) and "current" not in fold(str(r[2])) and "expires" not in str(r[2]), "inactiv" in fold(str(r[2]))))
        if rows:
            item(what, "found", f"{plural(len(rows), 'licence')} under this name. {how_many(first, last)}{E.THIRD_PARTY}.",
                 [{"label": str(r[0]).title(), "sub": " · ".join(str(x) for x in (nice(r[1]), re.sub(r"\s*\([A-Z]\)$", "", str(r[2] or "")).capitalize(), str(r[3] or "").title(), f"since {year(r[4])}" if year(r[4]) else "") if x), "url": page} for r in rows[:6]])
        else:
            item(what, "not_found", f"Nobody called \"{f} {l}\" is on this list. " + ("It has the owners of licensed firms, not the people who work for them." if "contractors" in what else "Everyone who does this work there has to be, unless they are licensed under another name, like one from before a marriage.") + (" " + WORK_NOTES[what] if what in WORK_NOTES else ""), links=[{"label": "Search the register", "url": page}])

    def lawyers():
        rows = [r for r in register(NY_LAWYERS, any_form(by_two("first_name", "last_name"), f, l)) if same(f"{r.get('first_name')} {r.get('last_name')}")]
        if rows:
            item("New York lawyers", "found", f"{plural(len(rows), 'lawyer')} registered in New York under this name. A matching name is not confirmation. {E.THIRD_PARTY}.",
                 [{"label": f"{r.get('first_name', '')} {r.get('last_name', '')}".title(), "sub": " · ".join(str(x) for x in (r.get("company_name"), r.get("city"), f"admitted {r.get('year_admitted')}" if r.get("year_admitted") else "", r.get("status")) if x),
                   "url": "https://iapps.courts.state.ny.us/attorneyservices/search"} for r in rows[:6]])
        else:
            item("New York lawyers", "not_found", f"No lawyer registered in New York under \"{f} {l}\". Every lawyer who practises there has to be.", level="warn" if state == "NY" else "info")

    def scholars():
        status, d, _ = E.look("https://api.openalex.org/authors?per-page=25&search=" + urllib.parse.quote(f"{first} {last}"), timeout=20)
        if status != 200 or not isinstance(d, dict) or "results" not in d:
            raise RuntimeError(f"HTTP {status}")
        rows = [r for r in d.get("results") or [] if isinstance(r, dict) and same(r.get("display_name"))]
        rows.sort(key=lambda r: -(r.get("works_count") or 0))
        if rows:
            item("Published research (OpenAlex)", "found", f"{plural(len(rows), 'author')} with this name. Compare the field and the university with what they told you. {E.THIRD_PARTY}.",
                 [{"label": r.get("display_name"), "sub": " · ".join(x for x in (plural(r.get("works_count") or 0, "publication"), ", ".join(str(i.get("display_name")) for i in (r.get("last_known_institutions") or [])[:2])) if x),
                   "url": r.get("id")} for r in rows[:5]])
        else:
            item("Published research (OpenAlex)", "not_found", "No research published under this name. Unusual for a professor or scientist, normal for a lecturer or someone new.")

    def employer():
        full = case["employer"].strip()
        key = E.company_key(full)
        core = re.sub(r"[%_]", "", " ".join(re.sub(r"\b(ltd|limited|llc|inc|incorporated|corp|corporation|co|company|plc|gmbh)\b\.?", " ", full, flags=re.I).split())).strip(" ,.")
        rows = []
        if state in COMPANIES and len(key) >= 4:
            _, url, col, row = COMPANIES[state]
            rows += [(n, f"{COMPANIES[state][0]} register", extra, since) for n, extra, since in dict.fromkeys(map(row, register(url, f"upper({col}) like {quoted(core + '%')}", 100))) if E.company_key(n or "").startswith(key)]
        status, d, _ = E.look("https://api.gleif.org/api/v1/lei-records?page%5Bsize%5D=25&filter%5Bfulltext%5D=" + urllib.parse.quote(core))
        if status != 200 or not isinstance(d, dict):
            raise RuntimeError(f"HTTP {status}")
        for r in d.get("data") or []:
            e = ((r.get("attributes") or {}).get("entity")) or {}
            n = (e.get("legalName") or {}).get("name") or ""
            if E.company_key(n).startswith(key):
                rows.append((n, "international company register", country_name((e.get("legalAddress") or {}).get("country")), e.get("creationDate")))
        rows.sort(key=lambda r: (E.company_key(r[0]) != key, bool(re.search(r"dissol|delinq|reject|forfeit", f"{r[0]} {r[2]}", re.I))))
        where = f"the {COMPANIES[state][0]} and international company registers" if state in COMPANIES else "the international company register"
        if rows:
            item("Their employer", "found", f"{plural(len(rows), 'company', 'companies')} with this name in {where}. That the company is real doesn't mean they work there: call it on a number you find yourself.",
                 [{"label": str(n), "sub": " · ".join(str(x) for x in (src, extra, f"since {year(since)}" if year(since) else "") if x), "url": "https://www.google.com/search?q=" + urllib.parse.quote_plus(f'"{n}"')} for n, src, extra, since in rows[:6]])
        else:
            item("Their employer", "not_found", f"No company called \"{full}\" in {where}. Small firms and ones registered elsewhere won't be there, so look for a website and a phone number too.")

    def owner():
        """Firms that have this person as owner, head or contact, for people who say they have one."""
        url, columns, where, row, part = OWNERS[state]
        raw = register(url, any_form(where, f, l), 100, columns)
        rows = list(dict.fromkeys(r for r in map(row, raw) if r[1] and same(r[0])))
        place, key = STATE_NAMES.get(state, state), E.company_key(case.get("employer") or "")
        theirs = [r for r in rows if len(key) >= 4 and (E.company_key(r[1]).startswith(key) or key.startswith(E.company_key(r[1])) and len(E.company_key(r[1])) >= 6)]
        rows.sort(key=lambda r: (r not in theirs, bool(re.search(r"dissol|delinq|withdr|forfeit", str(r[2]), re.I)), -int(year(r[3]) or 0)))
        if rows:
            item(f"Firms in their name, {place}", "found", f"{'At least ' if len(raw) >= 100 else ''}{plural(len(rows), 'firm')} in {place} {'has' if len(rows) == 1 else 'have'} someone with this name as {part}. " + ("One of them is the employer they gave, which fits. " if theirs else "The employer they gave isn't among them. " if len(key) >= 4 else "")
                 + f"{how_many(first, last)}{E.THIRD_PARTY}.",
                 [{"label": nice(r[1]), "sub": " · ".join(str(x) for x in (str(r[0]).title(), r[2], f"since {year(r[3])}" if year(r[3]) else "") if x), "url": "https://www.google.com/search?q=" + urllib.parse.quote_plus(f'"{r[1]}"')} for r in rows[:6]])
        else:
            item(f"Firms in their name, {place}", "not_found", f"No firm in {place} has \"{f} {l}\" as {part}. Many firms are registered in another state or name somebody else there, so ask what theirs is called and look that up.")

    def model_agency():
        core = re.sub(r"[%_]", "", " ".join(re.sub(r"\b(ltd|limited|llc|inc|incorporated|corp|corporation|co|company|agency|management)\b\.?", " ", case["employer"], flags=re.I).split())).strip(" ,.")
        rows = register(MODELS, f"upper(business_name) like {quoted(core + '%')} OR upper(dba) like {quoted(core + '%')}", 20, "business_name,dba,city,status") if len(core) >= 3 else []
        page = [{"label": "Search the register", "url": "https://data.ny.gov/d/hder-iq9y"}]
        if rows:
            item("New York model agencies", "found", f"{plural(len(rows), 'agency', 'agencies')} with this name on the state's list. That the agency is real doesn't mean this person works there: call it on a number you find yourself.",
                 [{"label": str(r.get("dba") or r.get("business_name")), "sub": " · ".join(str(x) for x in (r.get("business_name") if r.get("dba") else "", nice(r.get("city")), r.get("status")) if x), "url": page[0]["url"]} for r in rows[:5]])
        else:
            item("New York model agencies", "not_found", f"No agency called \"{case['employer'].strip()}\" is on the state's list. Agencies that manage models in New York have to be on it. Made-up ones ask for photos first and for fees later.", links=page, level="warn")

    def charity():
        """Every American charity has to file with the tax office. ProPublica makes those files searchable."""
        full = case["employer"].strip()
        d = got("https://projects.propublica.org/nonprofits/api/v2/search.json?q=" + urllib.parse.quote(full))   # it says 404 when nothing fits
        every = [r for r in (d or {}).get("organizations") or [] if isinstance(r, dict) and r.get("name")]
        rows = [r for r in every if E.company_key(r["name"]).startswith(E.company_key(full))]
        words = lambda s: {re.sub(r"s$", "", {"saint": "st"}.get(w, w)) for w in re.findall(r"[a-z]{2,}", fold(s).replace("'", ""))} - {"the", "of", "for", "and", "in", "inc", "usa"}   # noqa: E731
        near = rows + [r for r in every if r not in rows and words(full) and words(full) <= words(r["name"])]
        if near and not any(E.company_key(r["name"]) == E.company_key(full) for r in rows):   # people say Red Cross, the register says American National Red Cross
            item("Their employer, US charity register", "found", f"No American charity has exactly the name \"{full}\", but {'one with a longer name has' if len(near) == 1 else f'{len(near)} with longer names have'} all its words. The register uses official names, so look whether it is one of these. Charities don't ask people for money in a private chat.",
                 [{"label": str(r["name"]), "sub": ", ".join(str(x) for x in (r.get("city"), r.get("state")) if x), "url": f"https://projects.propublica.org/nonprofits/organizations/{r.get('ein')}"} for r in near[:5]])
        elif rows:
            item("Their employer, US charity register", "found", f"{plural(len(rows), 'American charity', 'American charities')} with this name. That it is real doesn't mean they work there, and charities don't ask people for money in a private chat.",
                 [{"label": str(r["name"]), "sub": ", ".join(str(x) for x in (r.get("city"), r.get("state")) if x), "url": f"https://projects.propublica.org/nonprofits/organizations/{r.get('ein')}"} for r in rows[:5]])
        else:
            item("Their employer, US charity register", "not_found", f"No American charity called \"{full}\" files with the tax office. Churches, very small groups and charities from other countries don't have to.")

    def clinic():
        """Hospitals and clinics have a number in the same register as doctors."""
        full = case["employer"].strip()
        params = {"version": "2.1", "enumeration_type": "NPI-2", "organization_name": re.sub(r"[^\w &'.-]", "", full)[:60] + "*", "limit": 50, **({"state": state} if state not in ("", "US") else {})}
        d = got("https://npiregistry.cms.hhs.gov/api/?" + urllib.parse.urlencode(params), timeout=20)
        if not isinstance(d, dict) or "results" not in d:
            raise RuntimeError("the service didn't give an answer")
        rows = {}
        for r in d["results"]:
            place = next((a for a in r.get("addresses") or [] if a.get("address_purpose") == "LOCATION"), {})
            rows.setdefault((str((r.get("basic") or {}).get("organization_name") or "").title(), str(place.get("city") or "").title(), place.get("state")), (r.get("number"), place.get("telephone_number")))
        if rows:
            item("Their employer, US health register", "found", f"{plural(len(rows), 'hospital or clinic', 'hospitals and clinics')} with this name" + (f" in {STATE_NAMES.get(state, state)}" if state not in ("", "US") else " in the US") + ". Call the switchboard and ask for them. The number is below.",
                 [{"label": name, "sub": ", ".join(str(x) for x in (town, st, tel) if x), "url": f"https://npiregistry.cms.hhs.gov/provider-view/{n}"} for (name, town, st), (n, tel) in list(rows.items())[:5]])
        else:
            item("Their employer, US health register", "not_found", f"No hospital or clinic called \"{full}\"" + (f" in {STATE_NAMES.get(state, state)}" if state not in ("", "US") else " in the US") + " is in the register. Try its full official name.")

    if os.environ.get("BRAVE_KEY"):
        jobs += web_searches(case, item)
    if len(E.company_key(case.get("employer") or "")) >= 4 and state:
        if "medical" in kinds:
            jobs.append(("US health register, employer", clinic))
        if re.search(r"\b(charit\w*|volunteer\w*|missionar\w*|humanitarian|ngo|non-?profit|relief|foundation|orphan\w*|ministr\w*|mission(?= (?:work|trip|field|church|hospital|school))|red cross|salvation army|ymca|habitat|unicef)\b", f"{job} {case['employer']}", re.I):
            jobs.append(("US charity register", charity))
    licensed = {"WA": "medical" in kinds, "TX": bool(re.search(TEXAS_TRADES, job))}   # the first lists only health workers, the second only some trades
    if f and l and state in LICENCES and licensed.get(state, bool({"medical", "engineer"} & set(kinds) or re.search(LICENSED_JOBS, job))):
        jobs.append((f"Licence register {state}", licences))
    if f and l:
        jobs += [(f"Licence register {what}", lambda a=(what, url, columns, where, row, page): work(*a)) for where_, what, url, columns, where, row, rx, page in WORK if where_ == state and re.search(rx, job)]
    if f and l and "legal" in kinds and state in ("NY", "US"):
        jobs.append(("New York lawyers", lawyers))
    if f and l and state in OWNERS and ("business" in kinds or re.search(HAS_A_FIRM, job)):
        jobs.append((f"Firms in their name {state}", owner))
    if state == "NY" and len(E.company_key(case.get("employer") or "")) >= 4 and re.search(r"\bmodell?(?:ing|s)?\b", f"{job} {fold(case['employer'])}"):
        jobs.append(("New York model agencies", model_agency))
    if first and last and "academic" in kinds:
        jobs.append(("OpenAlex", scholars))
    if len(E.company_key(case.get("employer") or "")) >= 4:
        jobs.append(("Company register", employer))
    return jobs


def web_searches(case, item):
    """Pages that mention their phone number, email address, usernames or name with their job. Needs a Brave Search key, and sends those words to it."""
    number = e164(case)
    forms = [number] if number else []
    if number.startswith("+1") and len(number) == 12:
        a, b, c = number[2:5], number[5:8], number[8:]
        forms = [f"{a}-{b}-{c}", f"({a}) {b}-{c}", number]
    asks = [("their phone number", " OR ".join(f'"{x}"' for x in forms))] if forms else []
    asks += [("their email address", f'"{case["email"]}"')] if case.get("email") else []
    asks += [(f"@{u}", f'"{u}"') for u in (case.get("usernames") or [])[:3]]
    about = case.get("employer") or case.get("occupation")
    asks += [("their name and job", f'"{case["name"]}" "{about}"')] if case.get("name") and about else []

    def one(what, words):
        status, d, _ = E.look("https://api.search.brave.com/res/v1/web/search?count=10&q=" + urllib.parse.quote(words), headers={"X-Subscription-Token": os.environ["BRAVE_KEY"], "Accept": "application/json"})
        if status != 200 or not isinstance(d, dict):
            raise RuntimeError(f"HTTP {status}")
        rows = [r for r in (d.get("web") or {}).get("results") or [] if isinstance(r, dict) and str(r.get("url", "")).startswith("http")]
        if rows:
            item(f"On the web: {what}", "found", f"{plural(len(rows), 'page')} came up for this. Look for scam reports, another name, or a different place.",
                 [{"label": plain(r.get("title"))[:120], "sub": plain(r.get("description"))[:200], "url": r["url"]} for r in rows[:6]], badge="On the web")
        else:
            item(f"On the web: {what}", "found", "No page came up for this.", badge="Nothing on the web")
    return [(f"Web search {what}", lambda what=what, words=words: one(what, words)) for what, words in asks]


# ---------------------------------------------------------------- places

def place_name(lat, lon):
    """The town at a position, from OpenStreetMap. Rounded to about a kilometre first: the town is all we need."""
    d = got(f"https://nominatim.openstreetmap.org/reverse?format=jsonv2&zoom=10&accept-language=en&lat={lat:.2f}&lon={lon:.2f}")
    a = (d or {}).get("address") or {}
    town = a.get("city") or a.get("town") or a.get("village") or a.get("municipality") or a.get("county") or a.get("state") or ""
    return {"name": ", ".join(x for x in (town, a.get("country")) if x), "country": str(a.get("country_code") or "").upper()}
