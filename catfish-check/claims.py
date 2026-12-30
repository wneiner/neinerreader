"""Everything they told you, claim by claim, with each finding that fits it and each one that doesn't.

Nothing is looked up here. It takes what the other checks found and puts it next to what they said, by three rules:
- one username is one source, however many sites it is on, and an account only counts if it is tied to their photos or has an unusual username
- something that merely can't be confirmed is never "against" them, and what they typed in themselves somewhere else is never proof for them
- a claim is only called contradicted when two sources that don't depend on each other say so, or one that can't be explained away
- one trip explains one photo, one "it's 9 pm here" and one email, so clocks only count together when none of them fits home
"""

import re
from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo

import clues
from common import HOW, country_name, country_of, fold, home_zone, land_with_clock, name_relation, names_match, only_surname_differs, plural, the_country

A3 = dict(x.split(":") for x in ("ARE:AE AUT:AT AUS:AU BEL:BE BGR:BG BRA:BR CAN:CA CHE:CH CIV:CI CMR:CM CHN:CN COL:CO CYP:CY CZE:CZ D:DE DEU:DE DNK:DK EST:EE EGY:EG ESP:ES FIN:FI FRA:FR GBR:GB GEO:GE GHA:GH GRC:GR HKG:HK HRV:HR HUN:HU IDN:ID IRL:IE ISR:IL "
          "IND:IN ITA:IT JPN:JP KEN:KE KHM:KH KOR:KR LTU:LT LUX:LU LVA:LV MAR:MA MMR:MM MLT:MT MEX:MX MYS:MY NGA:NG NLD:NL NOR:NO NZL:NZ OMN:OM PHL:PH PAK:PK POL:PL PRT:PT ROU:RO RUS:RU SAU:SA SYC:SC SWE:SE SGP:SG THA:TH TUR:TR UKR:UA USA:US VNM:VN ZAF:ZA").split())
NOT_WORK = re.compile(r"^(?:How common|Someone well known|Scamhaters|Reports on|On Telegram|On the web|Flight |Ship |Federal|Texas prison|Justice|Court|The address)")   # every other finding about their story is about their job


OUTSIDE = {"Phone caller name"}   # names that somebody else keeps: the phone company


def gap(a, b):
    """Hours between two clocks, the short way round."""
    return abs((a - b + 12) % 24 - 12)


def recent(im, chat=None):
    """Whether a photo is from the year and a half before the chat. People move, so older ones say nothing about where they live now."""
    try:
        taken, now = datetime.fromisoformat(str(im.get("taken"))[:10]), datetime.fromisoformat(str((chat or {}).get("last") or datetime.now().isoformat())[:10])
    except ValueError:
        return False
    return -30 <= (now - taken).days <= 550


def offset_of(zone, on=None):
    try:
        return (on or datetime.now()).replace(tzinfo=ZoneInfo(zone)).utcoffset().total_seconds() / 3600 if zone else None
    except (ValueError, KeyError, OSError):
        return None


def small_clues(places, home, named=()):
    """{country: its clues} for a country that at least three different kinds of weak clues point to, like the money they count in, a bank account and a phone number. Each has an
    innocent explanation, and family there explains them all, so together they are a question and not a verdict. named holds the countries they wrote about themselves: who says that they
    grew up in Ghana hides nothing."""
    found = {}
    for p in places:
        if home and p.get("country") and p["country"] != home and p["country"] not in named:
            found.setdefault(p["country"], []).append(p)
    return {c: m for c, m in found.items() if all(p.get("weak") for p in m) and len({p["kind"] for p in m if p.get("kind")}) >= 3}


def label(p):
    return f"{p['platform']} @{p['handle']}"


def clocks(case, enrich, chat, images, tied, rare):
    """Every clock of theirs that was seen: [{"what", "source", "offset", "home", "once"}]. home is what the clock shows where they say they live, on that day.
    once marks the ones from a single day, which a trip explains."""
    out, e, chat = [], enrich or {}, chat or {}
    zone = case.get("their_timezone") or home_zone(case.get("location", ""))
    told_lands = [c for c in chat.get("lands") or [] if c != country_of(case.get("location", ""))]   # a soldier who writes "I'm in Germany until March" has a German clock
    now, hours, head = offset_of(zone), chat.get("hours") or {}, e.get("headers") or {}

    def add(what, source, offset, home, once=False):
        if isinstance(offset, (int, float)) and isinstance(home, (int, float)):
            out.append({"what": what, "source": source, "offset": offset, "home": home, "once": once, "told": land_with_clock(offset, told_lands, day_of(chat.get("last"))) if gap(offset, home) > 2 else ""})

    def that_day(stamp):
        try:
            return offset_of(zone, datetime.fromisoformat(str(stamp)[:10]).replace(hour=12))
        except ValueError:
            return now
    home_then = hours.get("claimed_offset") if hours.get("claimed_offset") is not None else that_day(chat.get("last"))
    quiet = hours.get("inferred_offset")
    if isinstance(quiet, (int, float)) and home_then is not None and (gap(quiet, home_then) <= 2 or hours.get("night_share", 1) >= 0.15 and gap(quiet, home_then) >= 4):   # the same test as in chat.py: people who only write in the evening have no night to see
        add("their quiet hours in the chat suggest about", "chat", quiet, home_then)
    said = {}
    for s in chat.get("clock_said") or []:
        if isinstance(s, dict) and isinstance(s.get("offset"), (int, float)):
            said.setdefault(s["offset"], set()).add(s.get("day"))
    if said:
        most = max(said, key=lambda o: len(said[o]))
        add("what they said the time was fits", "chat", most, that_day(chat.get("last")), once=len(said[most]) < 2)   # like the quiet hours, it hangs on the clock the chat was saved with
    add("the email they sent was written on a device set to", "email", head.get("utc_offset"), that_day(head.get("date")) if head.get("date") else now)
    cams = Counter(im["clock"] for im in images if im.get("origin") == "provided" and isinstance(im.get("clock"), (int, float)) and recent(im, chat))
    if cams:
        clock, _ = cams.most_common(1)[0]
        days = sorted({im["taken"] for im in images if im.get("origin") == "provided" and im.get("clock") == clock and recent(im, chat)})
        try:
            once = (datetime.fromisoformat(days[-1]) - datetime.fromisoformat(days[0])).days < 21
        except ValueError:
            once = True
        add("their photos were taken with a phone set to", "photos", clock, that_day(days[-1]), once=once)
    for p in e.get("profiles") or []:
        sure = label(p) in tied
        if p.get("zone") and (sure or rare([p])):
            add(f"their {p['platform']} page was set up in a place with", "@" + p["handle"], offset_of(p["zone"]), now)
        if isinstance(p.get("clock"), (int, float)) and sure:
            add(f"{label(p)} posts at hours that fit", "@" + p["handle"], p["clock"], now)
    return out


def agreeing(seen):
    """The largest group of clocks from different sources that agree with each other within two hours, but are four or more from home. None if one of them does fit home."""
    if any(gap(c["offset"], c["home"]) <= 2 for c in seen):
        return []
    off = [c for c in seen if gap(c["offset"], c["home"]) >= 4 and not c.get("once")]
    best = []
    for c in off:
        group = {}
        for x in off:
            if gap(c["offset"], x["offset"]) <= 2:
                group.setdefault(x["source"], x)
        if len(group) > len(best):
            best = list(group.values())
    return best if len(best) >= 2 else []


def day_of(stamp):
    try:
        return datetime.fromisoformat(str(stamp)[:10]).replace(hour=12)
    except ValueError:
        return None


def said_ages(chat):
    return [n for t in (chat or {}).get("told") or [] if isinstance(t, dict) and t.get("label") == "Age" for q in t.get("quotes") or [] for n in clues.ages(str(q.get("text"))) if 18 <= n <= 90]


def passport_age(mrz, chat=None):
    """Their age by the birth date in the code lines of a passport or ID card, or None. At the time of the chat, which can be a while ago."""
    born = next((f.get("value") for f in (mrz or {}).get("fields") or [] if f.get("label") == "Born"), "")
    m = re.fullmatch(r"(\d{4})-(\d\d)-(\d\d)", str(born))
    if not m or not (mrz or {}).get("valid"):
        return None
    today, (y, mo, d) = day_of((chat or {}).get("last")) or datetime.now(), map(int, m.groups())
    return today.year - y - ((today.month, today.day) < (mo, d))


def build(case, enrich, chat, phone, email, images, identity, linked, names, places, helpers):
    """[{"claim", "said", "verdict", "fits": [...], "against": [...], "open": [...]}]. names and places come from dashboard.py, helpers are its rules for independent sources."""
    e, chat, tied = enrich or {}, chat or {}, set((identity or {}).get("tied") or [])
    independent, rare = helpers["independent"], helpers["rare"]
    rows = []

    def counts(x):
        return not x.get("handle") or f"{x['site']} @{x['handle']}" in tied or rare([x])

    def add(claim, said, fits=(), against=(), open_=(), serious=False, thing=False, soft=()):
        """fits is for what they couldn't have written themselves, soft for what agrees but proves nothing.
        against holds texts, or (text, the sources behind it) so that two lines from one source count once."""
        against = [x if isinstance(x, tuple) else (x, {x}) for x in against if x]
        behind = set().union(*(s for _, s in against)) if against else set()
        soft = [x for x in soft if x]
        fits, against, open_ = ([str(x) for x in dict.fromkeys(xs) if x] for xs in (fits, [t for t, _ in against], [*soft, *open_]))
        if said and (fits or against or open_):
            rows.append({"claim": claim, "said": str(said), "thing": thing, "fits": fits[:6], "against": against[:6], "open": open_[:4],
                         "verdict": "bad" if serious or len(behind) >= 2 and not fits else "warn" if against else "good" if fits else "quiet" if soft else "none"})

    def keys(xs):
        return {"@" + re.sub(r"[._-]", "", str(x["handle"]).lower()) if x.get("handle") else "documents" if str(x["source"]).startswith("Document ") else str(x["source"]) for x in xs}

    def sort_out(xs, same, show):
        """Sources that say the same as they did, and the others grouped by what they say."""
        fits, other, loose = [], {}, set()
        for x in sorted(xs, key=lambda x: not counts(x)):
            agrees = same(x)
            if agrees is None:
                continue
            if counts(x) and agrees:
                fits.append(x)
            elif counts(x):
                other.setdefault(show(x), []).append(x)
            elif not agrees and (key := next((k for k, solid in other.items() if any(counts(s) and not s.get("weak") for s in solid) and (k == show(x) or names_match(k, show(x)) is True)), None)):   # a solid source says the same, so it is no coincidence
                other[key].append(x)
            else:
                loose.add(f"{x['site']} @{x['handle']}")
        one = "it isn't" if len(loose) == 1 else "they aren't"
        note = f"{plural(len(loose), 'account')} with the same common username {'says' if len(loose) == 1 else 'say'} something too. Strangers share such names, so {one} counted" if loose else ""
        return fits, other, note

    # name
    name = case.get("name") or ""
    fits, other, note = sort_out([n for n in names if not n.get("weak")], lambda n: names_match(n["name"], name) if name else None, lambda n: n["name"])
    close = [f"{n['name']}, {HOW[how]}: {n['source']}" for n in names if name and counts(n) and not n.get("weak") for verdict, how in [name_relation(n["name"], name)] if verdict is None and how in ("typo", "family", "short?")]
    hints = [f"{n['name']}: {n['source'] if n['source'][1:2].isupper() or n['source'].startswith(('WhatsApp', 'Gravatar')) else n['source'][0].lower() + n['source'][1:]}. Only a hint" for n in names if name and n.get("weak") and counts(n) and names_match(n["name"], name) is False]
    merged = {}
    for shown, members in other.items():   # "Peter L." and "Peter Lindqvist" are one name
        key = next((k for k in merged if names_match(shown, k) is True or names_match(k, shown) is True), shown)
        merged.setdefault(max(key, shown, key=len), merged.pop(key, []) + members)
    paper = lambda m: all(str(x["source"]).startswith("Document ") for x in m)   # noqa: E731  a payslip is written by a clerk
    if len(merged) > 1:   # a clerk's name on one paper and the last owner of the phone number are two innocent things, not one lie told twice
        most = max(len(keys(m)) for m in merged.values())
        merged_keys = {s: {"one of the other names"} if most < 2 else keys(m) for s, m in merged.items()}
    else:
        merged_keys = {s: keys(m) for s, m in merged.items()}
    hints += [f"{shown}: {', '.join(independent(m))}. That can be whoever made the paper" for shown, m in merged.items() if paper(m) and len(merged) > 1]
    merged = {s: m for s, m in merged.items() if not (paper(m) and len(merged) > 1)}
    against = [(f"{shown}: {', '.join(independent(m))}" + (". The first name is the same, so it can be a married name" if (married := only_surname_differs(shown, name)) else ". Only a first name, so it can be a nickname or an English name" if (lone := len(shown.split()) < 2) else ""), {"surname"} if married or lone else merged_keys[shown]) for shown, m in merged.items()]
    solid, typed = [x for x in fits if x["source"] in OUTSIDE], [x for x in fits if x["source"] not in OUTSIDE]
    add("Name", name, [f"Same name: {', '.join(independent(solid))}"] if solid else [], against, [*dict.fromkeys(close), *hints, note], soft=[f"Same name: {', '.join(independent(typed))}. " + ("Scammers do send stolen papers" if any("Passport" in x["source"] for x in typed) else "They typed that in themselves")] if typed else [], serious=any(len(independent(m)) >= 2 and len(shown.split()) > 1 and not only_surname_differs(shown, name) for shown, m in merged.items()))

    # age
    ages = said_ages(chat)
    proofs = [(p["age"], f"{label(p)} says {p['age']}", {"handle": p["handle"], "site": p["platform"]}) for p in e.get("profiles") or [] if isinstance(p.get("age"), int)]
    if (by_passport := passport_age(e.get("mrz"), chat)) is not None:
        proofs.append((by_passport, f"The passport or ID they sent makes them {by_passport}", {}))
    if ages:
        since = max(0, datetime.now().year - (day_of(chat.get("last")) or datetime.now()).year)   # a profile shows their age today
        near = lambda n, x={}: min(min(abs(n - a), abs(n - since - a) if x else 99) for a in ages) <= 2   # noqa: E731,B006
        try:
            years = int(str(chat["last"])[:4]) - int(str(chat["first"])[:4])   # birthdays during a long chat
        except (KeyError, ValueError):
            years = 0
        several = [str(a) for a in dict.fromkeys(ages)] if max(ages) - min(ages) >= 2 + years else [str(ages[-1])]
        add("Age", " and ".join(several), [], ([(f"In the chat they said {' and '.join(several)}", {"chat"})] if len(several) > 1 else []) +
            [(t, keys([dict(x, source="passport")])) for n, t, x in proofs if counts(x) and not near(n, x)], [t + ", but the username is a common one" for n, t, x in proofs if not counts(x)],
            soft=[t + (", which fits only one of them" if len(several) > 1 else ". Compare the photo with their face" if not x else ". They typed that in themselves") for n, t, x in proofs if counts(x) and near(n, x)])
    elif proofs:
        add("Age", "They didn't say", open_=[t for _, t, x in proofs if counts(x)])

    # place
    home = country_of(case.get("location", ""))
    if case.get("location") and not home:
        add("Where they live", case["location"], open_=["The country can't be told from that, so nothing could be compared with it. Add it, like \"Paris, France\""])
    if home:
        fits, other, note = sort_out([p for p in places if not (p.get("weak") and p["country"] == home)], lambda p: p["country"] == home, lambda p: country_name(p["country"]))
        soft = independent([p for p in places if p.get("weak") and p["country"] == home])
        own = the_country(home)[0].upper() + the_country(home)[1:]
        solid, typed = [x for x in fits if not x.get("handle") and x["source"] != "Gravatar"], [x for x in fits if x.get("handle") or x["source"] == "Gravatar"]
        weather = (e.get("weather") or {}).get("rows") or [] if isinstance(e.get("weather"), dict) else []
        good, wrong = [r for r in weather if r.get("fits")], [r for r in weather if not r.get("fits")]
        doubt = len(wrong) >= 2 and len(wrong) * 3 > len(weather)   # one odd remark among many is a figure of speech
        named = {country_name(c) for c in (chat or {}).get("lands") or ()}   # who says that they are from there, or there now, hides nothing
        strong, small = [m for c, m in other.items() if c not in named and len(independent([x for x in m if not x.get("weak")])) >= 2], {country_name(c) for c in small_clues(places, home, (chat or {}).get("lands") or ())}
        apart = len([c for c, m in other.items() if c not in named and any(not x.get("weak") for x in m)]) > 1 and not strong   # one page from Portugal and one email from Italy is somebody who travels
        add("Where they live", case.get("location"), ([f"{own}: {', '.join(independent(solid))}"] if solid else []) + ([f"What they wrote about the weather, the sun or holidays, {plural(len(good), 'time')}"] if good else []),
            [(f"{country}: {', '.join(independent(m))}", {"places"} if apart else keys([x for x in m if not x.get("weak")])) for country, m in other.items() if country not in named and any(not x.get("weak") for x in m)] + [(f"{country}: {', '.join(independent(m))}. Small clues, but of different kinds", {"small clues"}) for country, m in other.items() if country in small] + ([f"What they wrote about the weather, the sun or holidays, {plural(len(wrong), 'time')}"] if doubt else []),
            [f"{country}: {', '.join(independent(m))}. Weak on its own" for country, m in other.items() if all(x.get("weak") for x in m) and country not in small] + [f"{country}: {', '.join(independent(m))}. They wrote about {country} themselves, so ask how it fits together" for country, m in other.items() if country in named and any(not x.get("weak") for x in m)] + ([f"What they wrote about the weather, the sun or holidays didn't fit {plural(len(wrong), 'time')}"] if wrong and not doubt else []) + [note], serious=bool(strong),
            soft=([f"{own}: {', '.join(independent(typed))}. They typed that in themselves"] if typed else []) + ([f"{own}: {', '.join(soft)}. Anyone can get those"] if soft else []))

    # clock
    seen = clocks(case, enrich, chat, images, tied, rare)
    if seen:
        off = [c for c in seen if gap(c["offset"], c["home"]) >= 3 and not c.get("told")]
        words = lambda c: f"{c['what'][0].upper() + c['what'][1:]} UTC{c['offset']:+g}"   # noqa: E731
        add("Their time zone", f"UTC{seen[0]['home']:+g}", [words(c) for c in seen if gap(c["offset"], c["home"]) <= 2], [(words(c), {"clocks"}) for c in off], [words(c) for c in seen if 2 < gap(c["offset"], c["home"]) < 3 and not c.get("told")] + [f"{words(c)}, which fits {the_country(c['told'])}. They wrote about that country" for c in seen if c.get("told")], serious=bool((group := agreeing(seen)) and not all(c.get("told") for c in group)))

    # work
    job = " at ".join(x for x in (case.get("occupation"), case.get("employer")) if x)
    if job:
        items = [i for i in ((e.get("story") or {}).get("items") or []) if not NOT_WORK.match(str(i.get("title"))) and i.get("status") in ("found", "not_found")]
        warned = [i for i in items if str(i["title"]).startswith(("US warning list", "Australian warning list"))]
        posing = [i for i in items if i.get("badge") == "Other address"]
        items = [i for i in items if i not in warned + posing]
        theirs = [p for p in e.get("profiles") or [] if p.get("job") and counts({"handle": p["handle"], "site": p["platform"]})]
        alike = lambda a: any(w[:6] in fold(job) for w in re.findall(r"[a-z]{4,}", fold(a)))   # noqa: E731
        add("Work", job, [],
            [f"{i['title']}: nobody of that name. " + ("Every lawyer who works there has to be on it" if "lawyers" in i["title"] else "People who hold that job in the US are normally on it, under the name they were registered with") for i in items if i["status"] == "not_found" and i.get("level") == "warn"] + [f"{i['title']}: a firm of that name" for i in warned] + ["Their email address has the name of the employer in it, but isn't at the employer's real site"] * bool(posing),
            [f"{i['title']}: nothing under that name, which happens to honest people too" for i in items if i["status"] == "not_found" and i.get("level") != "warn"] + [f"{label(p)} says {p['job']}, " + ("which they wrote themselves" if alike(p["job"]) else "which is something else. Ask about it") for p in theirs],
            soft=[f"{i['title']}: somebody of that name is on it, which can be another person" if "mployer" not in i["title"] and not i["title"].startswith("Company") else f"{i['title']}: the company exists, which says nothing about them" for i in items if i["status"] == "found"])

    # photos
    sent = [im for im in images if im.get("origin") == "provided"]
    if sent:
        first = lambda im, tags: [f"{im['file']}: {f['text'].split('. ')[0]}" for f in im.get("flags") or [] if f.get("tag") in tags and f.get("level") in ("bad", "warn")]   # noqa: E731
        found = [(t, {im["file"]}) for im in sent for t in first(im, ("stolen", "stock"))]
        found += [(f"{im['file']} carries a label that says it was made by AI", {im["file"]}) for im in sent if im.get("ai_level") == "bad"]
        unsure = [t + ". Look whose name is with it" for im in sent for t in first(im, ("elsewhere",))]   # it can be their own page at work
        for l in linked:
            if any(m.get("kind") == "photo" and m.get("strength") == "strong" and m.get("a", sent[0]["file"]) in {im["file"] for im in sent} for m in l.get("matches") or []):
                if name and l.get("name") and names_match(l["name"], name) is False:
                    found.append((f"The same photo is in your case \"{l['title']}\", where the name was {l['name']}", {"case"}))
                else:
                    unsure.append(f"The same photo is in your case \"{l['title']}\"")
        groups = [g for g in (identity or {}).get("groups") or [] if g.get("photo")]
        others = [n for g in groups for n in g.get("names") or [] if name and names_match(n, name) is False]
        same = [n for g in groups for n in g.get("names") or [] if name and names_match(n, name) is True]
        found += [(f"Accounts with their photo go by {n}", {"accounts"}) for n in others[:2]]
        sure = any(f.get("level") == "bad" and f.get("tag") in ("stolen", "stock") for im in sent for f in im.get("flags") or []) or any(im.get("ai_level") == "bad" for im in sent)
        add("The photos are of them", plural(len(sent), "photo"), [], found, unsure if same or found or unsure else ["Nothing found that speaks for or against it. Search each photo yourself, below"], serious=sure, soft=[f"Accounts with their photo go by {same[0]} too"] if same else [])

    # phone and email
    def reported(kind, what):
        """Where else this number or address turned up: lists of scams, and other cases where they had another name."""
        lines = [(str(i["title"]).split(":")[0] + ": " + str(i.get("detail")).split(". ")[0].rstrip("."), i["level"]) for i in (e.get("story") or {}).get("items") or []
                 if i.get("status") == "found" and i.get("level") in ("bad", "warn") and str(i.get("title")).endswith(what)]
        lines += [(f"The warning list of {x['list']}" if x.get("list") else f"The US warning list of fake firms: {x['firm']} used it", "bad") for x in e.get("listed") or [] if x.get("where") == what]
        for l in linked:
            if any(m.get("kind") == kind and m.get("strength") == "strong" for m in l.get("matches") or []):
                changed = name and l.get("name") and names_match(l["name"], name) is False
                lines.append((f"It is in your case \"{l['title']}\" too" + (f", where the name was {l['name']}" if changed else ""), "bad" if changed else "warn"))
        return lines

    if phone and phone.get("e164"):
        flags = phone.get("flags") or []
        region = phone.get("region") or ""
        here = f"It is a number from {the_country(region)}" + (f", {phone['location']}" if phone.get("location") and phone["location"] != country_name(region) else "")
        flags = [f for f in flags if f.get("tag") != "name"]   # that one is under "Name"
        more = reported("phone", "their phone number")
        add("Phone number", phone.get("international") or phone["e164"], [], [t for t, _ in more] + [f["text"].split(". ")[0] for f in flags if f.get("level") in ("bad", "warn")],
            [here] if region and region != home else [], serious=any(f.get("level") == "bad" for f in flags) or any(level == "bad" for _, level in more), thing=True, soft=[here] if region and region == home else [])
    if email and email.get("address"):
        flags = email.get("flags") or []
        flags = [f for f in flags if f.get("tag") != "name"]
        old = next((f["value"] for f in (email.get("facts") or []) if re.search(r"leak", str(f.get("label")), re.I)), "")
        more = reported("email", "their email address")
        add("Email address", email["address"], [f"Known leaks: {old}. An address with a past is a good sign"] if old and re.search(r"\d{4}", str(old)) else [], [t for t, _ in more] + [f["text"].split(". ")[0] for f in flags if f.get("level") in ("bad", "warn")], serious=any(f.get("level") == "bad" for f in flags) or any(level == "bad" for _, level in more), thing=True)

    # their life
    life = [s["text"].split(". ")[0] for s in chat.get("signals") or [] if s.get("tag") == "story" and s.get("level") in ("bad", "warn") and not re.match(r"They gave different ages|The parcel number", s["text"])]
    told = [t["label"].lower() for t in chat.get("told") or [] if isinstance(t, dict) and t.get("label") in ("Children", "Marriage", "Brothers and sisters", "Parents")]
    if told and life:
        add("Their life", "What they said about " + " and ".join([", ".join(told[:-1]), told[-1]] if len(told) > 1 else told), against=[(t, {"chat"}) for t in life])   # each can be true after all, so together they are a doubt and no more
    return rows
