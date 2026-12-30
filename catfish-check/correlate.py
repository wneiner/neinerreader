"""Works out which of the accounts found belong together, and why, and what new leads they give.

The same username on two sites proves nothing: people share usernames. So accounts are only joined when something else ties them:
one links to the other, they use the same picture, the same words about themselves, or the same full name. Everything here comes from
what the lookups already found; nothing is asked online.
"""

import re
from datetime import datetime, timezone
from urllib.parse import unquote, urlsplit

import clues
import wording
from common import MAJOR_SITES, SHARED_SITES, SHORTENERS, US_STATE_NAMES, clean_person_name, country_name, fold, names_match, plural

# Where the account name sits in an address, for the sites people link to most.
SITES = {
    "instagram.com": ("Instagram", r"/([^/]+)"), "x.com": ("X", r"/([^/]+)"), "twitter.com": ("X", r"/([^/]+)"), "tiktok.com": ("TikTok", r"/@([^/]+)"), "facebook.com": ("Facebook", r"/([^/]+)"),
    "fb.com": ("Facebook", r"/([^/]+)"), "snapchat.com": ("Snapchat", r"/(?:add/|@)([^/]+)"), "youtube.com": ("YouTube", r"/(?:@|c/|user/)([^/]+)"), "t.me": ("Telegram", r"/([^/]+)"),
    "telegram.me": ("Telegram", r"/([^/]+)"), "threads.net": ("Threads", r"/@([^/]+)"), "threads.com": ("Threads", r"/@([^/]+)"), "linkedin.com": ("LinkedIn", r"/in/([^/]+)"),
    "github.com": ("GitHub", r"/([^/]+)/?$"), "reddit.com": ("Reddit", r"/(?:u|user)/([^/]+)"), "soundcloud.com": ("SoundCloud", r"/([^/]+)"), "twitch.tv": ("Twitch", r"/([^/]+)"),
    "pinterest.com": ("Pinterest", r"/([^/]+)"), "linktr.ee": ("Linktree", r"/([^/]+)"), "bsky.app": ("Bluesky", r"/profile/([^/]+)"), "steamcommunity.com": ("Steam", r"/id/([^/]+)"),
    "keybase.io": ("Keybase", r"/([^/]+)"), "medium.com": ("Medium", r"/@([^/]+)"), "onlyfans.com": ("OnlyFans", r"/([^/]+)"), "cash.app": ("Cash App", r"/\$([^/]+)"),
    "venmo.com": ("Venmo", r"/(?:u/)?([^/]+)"), "paypal.me": ("PayPal", r"/([^/]+)"), "mastodon.social": ("Mastodon", r"/@([^/]+)"), "about.me": ("about.me", r"/([^/]+)"),
    "dev.to": ("dev.to", r"/([^/]+)"), "news.ycombinator.com": ("Hacker News", r"/user\?id=([^&]+)"), "duolingo.com": ("Duolingo", r"/profile/([^/]+)"), "chess.com": ("Chess.com", r"/member/([^/]+)"),
    "lichess.org": ("Lichess", r"/@/([^/]+)"), "gravatar.com": ("Gravatar", r"/([^/]+)"), "vk.com": ("VK", r"/([^/]+)"), "discord.gg": ("Discord", r"/([^/]+)"), "hub.docker.com": ("Docker Hub", r"/u/([^/]+)"),
    "codeforces.com": ("Codeforces", r"/profile/([^/]+)"), "tinder.com": ("Tinder", r"/@([^/]+)"), "interpals.net": ("InterPals", r"/([^/]+)/?$"), "dateinasia.com": ("DateInAsia", r"/([^/]+)/?$"),
    "flickr.com": ("Flickr", r"/(?:people|photos)/([^/]+)"), "letterboxd.com": ("Letterboxd", r"/([^/]+)/?$"), "clubhouse.com": ("Clubhouse", r"/@([^/]+)"), "kick.com": ("Kick", r"/([^/]+)/?$"),
    "open.spotify.com": ("Spotify", r"/user/([^/]+)"), "gitlab.com": ("GitLab", r"/([^/]+)/?$"), "monzo.me": ("Monzo", r"/([^/]+)"),
    "disqus.com": ("Disqus", r"/by/([^/]+)"), "gettr.com": ("Gettr", r"/user/([^/]+)"), "imgur.com": ("Imgur", r"/user/([^/]+)"), "deviantart.com": ("DeviantArt", r"/([^/]+)/?$"), "tumblr.com": ("Tumblr", r"/([^/]+)/?$"),
    "untappd.com": ("Untappd", r"/user/([^/]+)"), "tradingview.com": ("TradingView", r"/u/([^/]+)"), "farcaster.xyz": ("Farcaster", r"/([^/]+)/?$"), "warpcast.com": ("Farcaster", r"/([^/]+)/?$"),
    "bandlab.com": ("BandLab", r"/([^/]+)/?$"), "fansly.com": ("Fansly", r"/([^/]+)"), "audiomack.com": ("Audiomack", r"/([^/]+)/?$"), "myspace.com": ("Myspace", r"/([^/]+)/?$"), "openstreetmap.org": ("OpenStreetMap", r"/user/([^/]+)"),
    "lemmy.world": ("Lemmy", r"/u/([^/]+)"), "instructables.com": ("Instructables", r"/member/([^/]+)"), "strava.com": ("Strava", r"/athletes/([^/]+)"), "allmylinks.com": ("AllMyLinks", r"/([^/]+)/?$"), "bio.site": ("Bio Site", r"/([^/]+)/?$")}
NOT_A_NAME = {"share", "sharer", "intent", "home", "p", "reel", "reels", "explore", "watch", "channel", "hashtag", "search", "pages", "groups", "profile.php", "login", "company", "status", "stories", "music", "playlist", "about", "legal", "help", "people", "public", "photo", "photo.php", "story.php", "permalink.php", "events", "marketplace", "media", "embed", "gaming", "policies", "settings",
              "joinchat", "addstickers", "addlist", "addtheme", "proxy", "socks", "pin", "pins", "ideas", "i", "accounts", "plugins", "compose", "dialog", "tr", "l.php", "sharer.php", "messages", "notifications", "directory", "tv", "oauth", "privacy", "terms", "ads", "business", "download"}
NO_HANDLE = {"same", "none", "no", "never", "me", "below", "link", "in", "see", "dm", "soon", "here", "above", "banned", "deleted", "off", "not", "private", "ask", "inbox", "yes", "add", "born", "raised", "based", "native", "living", "made", "follow", "and", "the", "coming", "free", "live", "only", "videos", "donations", "nurse", "mom", "dad", "realtor", "teacher", "new", "my", "your", "find", "check", "official", "subscribe", "message", "username", "handle", "available", "business", "personal", "family", "friends", "music", "photos", "same as", "same_as"}
IN_WORDS = re.compile(r"(?<![\w@])(instagram|insta|ig|snapchat|snap|sc|tiktok|tik tok|tt|twitter|telegram|tg|youtube|yt|facebook|fb|threads|twitch|onlyfans|cash ?app|venmo|paypal)(?:\s*:\s*[@$]?|\s*[\-–>|]+\s*[@$]|(?<!\bsc)\s*[\-–>]\s*(?=\w*[\d._]\w)|\s+is\s+@|\s*[@$])(?!https?:|www\.|[\w.+-]+@|(?:[\w-]+\.)+(?:com|net|ee|gg)\b|(?:[\w-]+\.)+(?:me|tv|be)/)([A-Za-z0-9_][\w.]{2,29})", re.I)   # "Greenville, SC | Nurse" names no account
WORD_SITE = {"ig": "Instagram", "insta": "Instagram", "instagram": "Instagram", "snap": "Snapchat", "sc": "Snapchat", "snapchat": "Snapchat", "tt": "TikTok", "tiktok": "TikTok", "tik tok": "TikTok", "twitter": "X",
             "tg": "Telegram", "telegram": "Telegram", "yt": "YouTube", "youtube": "YouTube", "fb": "Facebook", "facebook": "Facebook", "threads": "Threads", "twitch": "Twitch", "onlyfans": "OnlyFans",
             "cashapp": "Cash App", "cash app": "Cash App", "venmo": "Venmo", "paypal": "PayPal"}
LINK = re.compile(r"(?:https?://|www\.)[^\s<>\"')\]]+|(?<![\w@.])(?:" + "|".join(re.escape(s) for s in SITES) + r")/[^\s<>\"')\]]+", re.I)
EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63}){1,4}\b")
PHONE = re.compile(r"(?<![\w/])\+\d[\d ().-]{8,16}\d(?!\w)")


NO_BIO = re.compile(r"\b(?:(?:account|user|profile|person|channel) (?:doesn t|does not|hasn t|has not|has no|didn t)|no (?:bio|description)|bio yet|hey there i am using|nothing here|write (?:a|your) bio)\b")   # the site's words, not theirs


PROOF = ("have the same crypto wallet", "use the same picture", "seem to show the same person in different pictures")


def account(url):
    """("Instagram", "bob") for a link to a profile, ("web", "example.com") for another site, or None."""
    if not isinstance(url, str):
        return None
    try:
        u = urlsplit(url if "://" in url else "https://" + url)
        host = (u.hostname or "").lower().removeprefix("www.").removeprefix("m.")
    except ValueError:
        return None
    if host.endswith(".tumblr.com") and host.count(".") == 2:   # bob.tumblr.com
        return ("Tumblr", host.split(".")[0]) if host.split(".")[0] not in ("assets", "media", "static", "api", "64", "at") else None
    short = host.split(".", 1)[-1]
    if host not in SITES and short in SITES and re.fullmatch(r"[a-z]{2}|[a-z]{2}-[a-z]{2}|old|new|np|mobile|web|touch|mbasic|business|es-la", host.split(".")[0]) and short.count("."):   # uk.linkedin.com, old.reddit.com
        host = short
    path = unquote(u.path) + ("?" + u.query if u.query and "ycombinator" in host else "")
    if host in SITES:
        site, rx = SITES[host]
        m = re.match(rx, path)
        name = m.group(1).strip("@ ") if m else ""
        if site == "Telegram" and name == "s" and (channel := re.match(r"/s/(\w+)", path)):   # the public view of a channel
            name = channel.group(1)
        if site == "Telegram" and name.startswith("+"):   # an invitation
            return None
        if name == "profile.php" and (number := re.search(r"(?:^|&)id=(\d{5,})", u.query or "")):
            name = number.group(1)
        if name == "people" and (number := re.match(r"/people/[^/]+/(\d{5,})", path)):   # facebook.com/people/Mark-Webb/1000123
            name = number.group(1)
        return (site, name.lower()) if name and name.lower() not in NOT_A_NAME else None
    if not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", host) or any(host == s or host.endswith("." + s) for s in MAJOR_SITES | SHARED_SITES | SHORTENERS):
        return None
    return "web", host


NOT_THEIRS = re.compile(r"\b(?:fan(?:s|page)? (?:of|for)|i love|we love|stan(?:ning)?|ft\.?|feat\.?|repost(?:ed)? from|credits?|shot by|photos? by|partner(?:ed)? (?:of|with)|sponsored by|ambassador (?:of|for)|works? (?:at|for)|employee (?:at|of)|wife of|husband of|married to|follow my (?:friend|wife|husband|brother|sister|son|daughter)(?: at)?|(?:pictures?|pics?|photos?|art|video|edit|made|collab|in love|married) (?:by|with|via))[ :@]{0,3}$", re.I)
ADMIRED = re.compile(r"^\W{0,3}(?:is (?:life|bae|love|the best|my (?:idol|hero|queen|king))|rocks|rules|fan\b|forever)", re.I)


def mentions(p):
    """{(site, name): how} for every account and site a profile points to. "proven" ones were checked by the site itself, or are the page's own list of links."""
    out, bio = {}, p.get("bio") or ""
    own = lambda m: not NOT_THEIRS.search(bio[max(0, m.start() - 40):m.start()]) and not ADMIRED.search(bio[m.end():m.end() + 30])   # noqa: E731  "fan of instagram.com/..." is somebody else
    for how, links in (("proven", p.get("proven") or []), ("link", p.get("links") or []), ("bio", [m.group(0) for m in LINK.finditer(bio) if own(m)])):
        for link in links:
            a = account(str(link).rstrip(".,;:!?"))
            if a:
                out.setdefault(a, how)
    for word, name, end in ((*m.groups(), m.end()) for m in IN_WORDS.finditer(bio) if own(m)):
        site = WORD_SITE.get(re.sub(r"\s+", " ", word.lower()))
        if site and name.lower() not in WORD_SITE and name.lower().rstrip(".") not in NO_HANDLE and not re.fullmatch(r"\d+[km]?", name.lower()) and not (re.fullmatch(r"[A-Z][a-z]+", name) and re.match(r" [A-Z][a-z]+", bio[end:end + 20])):   # "Facebook: Mark Webb" is a name
            if name.isalpha() and bio[end - len(name) - 1:end - len(name)] not in ("@", "$") and (wording.common(name.lower()) or fold(name) in clues.names()["first"] or clues._lands()[0].fullmatch(fold(name)) or fold(name) in US_STATE_NAMES):   # "IG: photography", "IG: Texas" and "TikTok: Mark" name no account
                continue
            out.setdefault((site, name.lower().rstrip(".")), "bio")
    return out


def full_name(name):
    """The first and last name, in no order, or None. "Mark W" fits thousands of people, and "Mark Mark" is no name."""
    ends = {fold(part).strip(".") for part in clean_person_name(name)}
    return ends if len(ends) == 2 and min(map(len, ends)) >= 2 else None


def label(p):
    return f"{p['platform']} @{p['handle']}"


def reasons(ties):
    """The ties of one group in words. What several accounts share goes in one line."""
    shared, links = {}, []
    for t in ties:
        if isinstance(t, tuple):
            shared.setdefault(t[0], dict.fromkeys(())).update(dict.fromkeys(t[1:]))
        else:
            links.append(t)
    return [f"{', '.join(list(who)[:-1])} and {list(who)[-1]} {what}" for what, who in shared.items()] + list(dict.fromkeys(links))


def connect(case, enrich, images, same_picture, same_face=(), written=None):
    """Groups of accounts that belong together, new leads, and what stands out. same_picture(a, b) compares two image records.
    same_face holds the pairs of files whose faces look alike, written what was read in each photo."""
    e = enrich or {}
    people = [p for p in e.get("profiles") or [] if isinstance(p, dict) and p.get("platform") not in ("Well-known people", "Earlier X names")]
    pics = {im["file"]: im for im in images}
    sent = [im for im in images if im.get("origin") == "provided" and not im.get("url")]
    nodes = []
    for p in people:
        nodes.append({"label": label(p), "url": p.get("url") or "", "at": account(p.get("url") or ""), "to": mentions(p), "name": p.get("name") or "", "place": p.get("country") or "", "wallets": {str(w).lower() for w in p.get("wallets") or []},
                      "bio": re.sub(r"\W+", " ", fold(p.get("bio") or "")).strip(), "pic": pics.get(p.get("image") or ""), "created": p.get("created") or ""})
    email = e.get("email") or {}
    if email.get("accounts"):
        nodes.append({"label": "Their email address", "url": "", "at": None, "to": {a: "proven" for a in map(account, email["accounts"]) if a}, "name": next((n["name"] for n in email.get("names") or []), ""),
                      "place": "", "bio": "", "pic": pics.get(email.get("found_image") or ""), "created": ""})
    for w in e.get("wallets") or []:
        if w.get("accounts") or any(str(w.get("address")).lower() in n.get("wallets", ()) for n in nodes):
            nodes.append({"label": "Crypto wallet " + w["address"][:8] + "…", "url": "", "at": None, "to": {a: "proven" for a in map(account, w.get("accounts") or []) if a}, "name": "", "place": "", "bio": "", "pic": None, "created": "", "wallets": {str(w["address"]).lower()}})

    parent = list(range(len(nodes)))

    def root(i):
        while parent[i] != i:
            i = parent[i]
        return i
    ties, found = [], []   # found: (one, the other, reasons, whether strangers could not have that in common)
    for i, a in enumerate(nodes):
        for j in range(i + 1, len(nodes)):
            b, why = nodes[j], []
            there, back = b["at"] and a["to"].get(b["at"]), a["at"] and b["to"].get(a["at"])
            if there and back:
                why.append(f"{a['label']} and {b['label']} link to each other")
            elif there or back:
                src, dst = (a, b) if there else (b, a)
                why.append(f"{src['label']} {'is confirmed as the owner of' if (there or back) == 'proven' and src['label'].startswith('Keybase') else 'links to'} {dst['label']}")
            shared = sorted(s for s in set(a["to"]) & set(b["to"]) if s not in (a["at"], b["at"]))
            if shared:
                why.append(f"{a['label']} and {b['label']} both link to " + (shared[0][1] if shared[0][0] == "web" else f"{shared[0][0]} @{shared[0][1]}"))
            if a.get("wallets") and b.get("wallets") and a["wallets"] & b["wallets"]:
                why.append(("have the same crypto wallet", a["label"], b["label"]))
            if a["pic"] and b["pic"] and same_picture(a["pic"], b["pic"]):
                why.append(("use the same picture", a["label"], b["label"]))
            elif a["pic"] and b["pic"] and frozenset((a["pic"]["file"], b["pic"]["file"])) in same_face:
                why.append(("seem to show the same person in different pictures", a["label"], b["label"]))
            if len(a["bio"]) >= 20 and a["bio"] == b["bio"] and not NO_BIO.search(a["bio"]):
                why.append(("describe themselves in the same words", a["label"], b["label"]))
            if full_name(a["name"]) and full_name(a["name"]) == full_name(b["name"]):
                why.append((f"use the name {a['name']}", a["label"], b["label"]))
            sure = there or back or any(isinstance(w, tuple) and w[0] in PROOF for w in why) or len(why) >= 2
            if why:
                found.append((i, j, why, bool(sure)))
    pictured = [bool(n["pic"]) and any(same_picture(n["pic"], s) or frozenset((n["pic"]["file"], s["file"])) in same_face for s in sent) for n in nodes]
    for i, j, why, sure in sorted(found, key=lambda t: not t[3]):   # the certain ones first
        if not sure and root(i) != root(j) and any(p and root(k) in (root(i), root(j)) for k, p in enumerate(pictured)):
            continue   # a site or a name in common is something strangers share too. It doesn't make their photo the other one's
        parent[root(j)] = root(i)
        ties.append((i, why))
    groups = {}
    for i in range(len(nodes)):
        groups.setdefault(root(i), []).append(i)
    known = {u.lower() for u in case.get("usernames") or []}
    out, theirs = [], set()
    for members in sorted(groups.values(), key=len, reverse=True):
        mine = [nodes[i] for i in members]
        photo = next((f"{n['label']} uses a photo they sent you" for n in mine if n["pic"] and any(same_picture(n["pic"], s) for s in sent)), "") or \
            next((f"The person in the picture of {n['label']} looks like the one in the photos they sent you" for n in mine if n["pic"] and any(frozenset((n["pic"]["file"], s["file"])) in same_face for s in sent)), "")
        if photo:
            theirs |= set(members)
        if len(members) < 2:
            continue
        out.append({"accounts": [{"label": n["label"], "url": n["url"]} for n in mine], "why": ([photo] if photo else []) + reasons([w for i, why in ties if i in members for w in why])[:8],
                    "names": sorted({n["name"] for n in mine if n["name"]}), "places": sorted({country_name(n["place"]) for n in mine if n["place"]}), "photo": bool(photo),
                    "since": min((n["created"] for n in mine if n["created"]), default="")})

    leads = {}
    have = {n["at"] for n in nodes if n["at"]} | {("web", x) for l in e.get("links") or [] for x in (l.get("domain"), l.get("host")) if x}
    for p, n in zip(people, nodes):
        for (site, name), how in n["to"].items():
            if (site, name) in have or name in known:
                continue
            kind = "website" if site == "web" else "username"
            leads.setdefault((kind, name), {"kind": kind, "value": name, "site": "" if site == "web" else site, "from": [], "sure": how == "proven"})["from"].append(label(p))
        for kind, rx in (("email", EMAIL), ("phone", PHONE)):
            for value in rx.findall(p.get("bio") or ""):
                value = value.lower() if kind == "email" else "+" + re.sub(r"\D", "", value)
                if value not in ((case.get("email") or "").lower(), re.sub(r"[^\d+]", "", case.get("phone") or "")):
                    leads.setdefault((kind, value), {"kind": kind, "value": value, "site": "", "from": [], "sure": False})["from"].append(label(p))
    for file, r in (written or {}).items():   # a watermark or a number in a photo
        for kind, key in (("username", "handles"), ("email", "emails"), ("phone", "phones")):
            for value in r.get(key) or [] if isinstance(r.get(key), list) else []:
                value = str(value).lower() if kind != "phone" else ("+" if str(value).strip().startswith("+") else "") + re.sub(r"\D", "", str(value))
                if value not in known and value not in ((case.get("email") or "").lower(), re.sub(r"[^\d+]", "", case.get("phone") or "")):
                    leads.setdefault((kind, value), {"kind": kind, "value": value, "site": "", "from": [], "sure": False})["from"].append(f"written on {file}")
    for d in e.get("documents") or []:   # addresses and numbers in the papers they sent
        for kind, key in (("email", "emails"), ("phone", "phones")):
            for value in d.get(key) or []:
                if value not in ((case.get("email") or "").lower(), re.sub(r"[^\d+]", "", case.get("phone") or "")):
                    leads.setdefault((kind, value), {"kind": kind, "value": value, "site": "", "from": [], "sure": False})["from"].append(f"in the document {d.get('file')}")
    rank = {"phone": 0, "email": 1, "username": 2, "website": 3}
    found = sorted(leads.values(), key=lambda x: (rank[x["kind"]], -len(x["from"]), x["value"]))
    for x in found:
        x["from"] = sorted(set(x["from"]))

    signals = []
    dated = sorted((p["created"], label(p)) for p in people if re.match(r"\d{4}-\d\d-\d\d", p.get("created") or "") and p["platform"] != "Reddit archive")
    if dated:
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(dated[0][0]).replace(tzinfo=timezone.utc)).days
        if len(dated) >= 3 and age < 180:
            signals.append({"level": "warn", "tag": "young", "text": f"All {len(dated)} accounts that show a date were made in the last {plural(max(1, age // 30), 'month')}. Most people have at least one that is years old"})
        mine = {nodes[i]["label"]: nodes[i]["name"] for i in theirs}
        other = next(((d, l) for d, l in dated if l in mine and case.get("name") and names_match(mine[l], case["name"]) is False), None)
        old = next(((d, l) for d, l in dated if l in mine), None)
        if other:
            signals.append({"level": "warn", "tag": "owner", "text": f"{other[1]} is tied to the photos they sent you, goes by {mine[other[1]]} and has existed since {other[0][:4]}. Either they gave you a different name, or the photos are somebody else's"})
        elif old and (datetime.now(timezone.utc) - datetime.fromisoformat(old[0]).replace(tzinfo=timezone.utc)).days > 3 * 365:
            signals.append({"level": "info", "text": f"{old[1]} is tied to the photos they sent you and has existed since {old[0][:4]}, which counts in their favour"})
    return {"tied": sorted({nodes[i]["label"] for i in theirs}), "groups": out[:6], "leads": found[:20], "more_leads": max(0, len(found) - 20), "signals": signals,
            "mentions": sorted({f"{s}:{n}" for node in nodes for s, n in node["to"]})[:200]}
