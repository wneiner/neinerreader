"""Every name somebody went by: what they call themselves in the chat, the name inside an email address or username, what an account was called before, and what changed since the last check.

Used by clues.py (chat), enrich.py (accounts and changes) and dashboard.py (the table of names). How two names compare is in common.name_relation.
"""

import re
from datetime import datetime

import clues
from common import HOW, TITLES, fold, looks_like_name, name_relation, names_match

# ---------------------------------------------------------------- the name they use for themselves

_NAME = r"([A-Z][a-zA-ZÀ-ž'’-]+(?: (?:(?:de|la|van|von|der|den|al|bin|del|di|da|dos) ){0,2}(?:[A-Z]\.|[A-Z][a-zA-ZÀ-ž'’-]+)){0,3})"
_ANY_CASE = r"([A-Za-zÀ-ž'’-]+(?: [A-Za-zÀ-ž'’-]+){0,2})"
SELF = (   # (pattern, whether any word will do as a name because the sentence says that it is one)
    (re.compile(r"\b[Mm]y (?:(?:full|real|first|legal|birth|given|actual|complete|official|proper) ){0,2}names?(?: is|'s|’s| was)?[: ]+(?:really |actually |just |also )?" + _NAME), True),
    (re.compile(r"\bmy (?:(?:full|real|first|legal|birth|given|actual|complete|official|proper) ){0,2}name(?: is|'s|’s)[: ]+(?:really |actually |just |also )?" + _ANY_CASE, re.I), False),
    (re.compile(r"\b(?:[Yy]ou can|[Pp]lease|[Jj]ust|[Ff]riends|[Ff]amily|[Pp]eople|[Ee]veryone|[Ee]verybody|[Tt]hey)(?: all| can| usually)? call me " + _NAME), False),
    (re.compile(r"(?:\b(?:I'm|I’m|I am|Im|i'm|i am)|^(?:[Hh]i|[Hh]ello|[Hh]ey|[Gg]ood (?:morning|evening|afternoon|day))[^.!?\n]{0,25}[,.! ]+[Tt]his is) " + _NAME + r"(?=\s*(?:[,.!:)]|$|\n| from\b| here\b| by the way\b| btw\b))"), False),
    (re.compile(r"\b(?:[Ii]t(?:'s|’s| is)|[Tt]his is) " + _NAME + r" (?:here|speaking|again)\b"), False),
    (re.compile(r"(?:^|\n|[.!,] )(?:[Yy]ours(?: truly| sincerely| always| forever)?|[Ww]ith (?:all my )?love|[Ll]ots of love|[Ss]incerely|[Kk]ind regards|[Bb]est regards|[Rr]egards|[Kk]isses|[Hh]ugs|[Yy]our (?:love|man|husband|wife|king|queen))[ ,!.\n-]+" + _NAME + r"\s*[^\w\s]*\s*$"), False),
)
NOT_NAMES = set("""christian catholic muslim jewish german english french irish american african asian british dutch swedish italian spanish single married divorced widowed happy sorry sure ready home fine free blessed lucky busy bored tired
    frank honest serious glad good great okay ok well back here there now just not so very really still also always never going from in at on the a an your my his her baby honey angel dear darling love babe king queen prince princess daddy mommy maybe crazy
    tomorrow later soon asap when if anytime whenever anything whatever sir madam doctor dr captain sergeant general colonel engineer nurse soldier army military god jesus christ lord sunday monday tuesday wednesday thursday friday saturday
    summer spring autumn winter may june april august january february march july september october november december christmas santa what who how why it its that this too very all hope faith joy grace will can and but or for with about interesting complicated
    i whats nice who have is was he she we you they are am had has do did special important beautiful common unique unusual weird funny hard difficult easy spelled pronounced kinda actually unknown private secret taken""".split())


RANKS = {"captain", "sergeant", "sgt", "general", "gen", "colonel", "col", "major", "lieutenant", "lt", "doctor", "dr", "engineer", "engr", "nurse", "officer", "commander", "pastor", "reverend", "mr", "mrs", "miss", "ms", "sir", "prince", "princess"}


def self_names(theirs, stamp):
    """[{"name", "text", "at", "n"}] for each name they gave themselves in the chat, the first time they did."""
    first_names, found = clues.names()["first"], {}
    for i, m in theirs:
        text = m["text"][:4000]
        for rx, says_so in SELF:
            for hit in rx.finditer(text):
                loose = rx is SELF[1][0]   # typed without care for capitals: only as far as the words can be names
                words = hit.group(1).replace("’", "'").split()
                while len(words) > 1 and fold(words[0]).strip(".") in RANKS:   # "I'm Captain James Miller"
                    words.pop(0)
                while words and fold(words[-1]) in NOT_NAMES:   # "my name is Mark and", "I'm David From"
                    words.pop()
                words = words[:next((k for k, w in enumerate(words) if fold(w) in NOT_NAMES), len(words))]
                if not words or len(words[0]) < 2 or (fold(words[0]).strip("'") not in first_names and not (says_so and looks_like_name(" ".join(words)))):
                    continue
                if loose:
                    last = clues.names()["last"]
                    words = [w.title() for w in words[:1] + [w for w in words[1:2] if fold(w) in last and len(w) > 2 and fold(w) not in ("but", "you", "her", "him")]]
                name = " ".join(words).strip(" .'-")
                if looks_like_name(name) and not any(fold(k) == fold(name) for k in found):
                    found[name] = {"name": name, "text": clues.quote(text, hit, 30), "at": stamp(m), "n": i + 1}
    return list(found.values())[:12]


def compare_said(said, claimed):
    """Signals when the names they used for themselves don't fit together, or don't fit the one you were given."""
    out = []
    shown = lambda x: f"\"{x['name']}\"" + (f" ({x['at']})" if x.get("at") else "")   # noqa: E731
    for x in said:
        verdict, how = name_relation(x["name"], claimed) if claimed else (None, "")
        if verdict is False:
            out.append({"level": "warn", "tag": "name", "text": f"In the chat they called themselves {shown(x)}, but the name you were given is {claimed}." + (" The first name is the same, so ask about the surname" if how == "surname" else " A joke or a nickname explains it, so read the message")})
    if not out:
        for i, a in enumerate(said):
            b = next((b for b in said[i + 1:] if name_relation(a["name"], b["name"])[0] is False), None)
            if b:
                out.append({"level": "warn", "tag": "name", "text": f"They gave themselves different names in the chat: {shown(a)} and {shown(b)}. Read both messages"})
                break
    return out[:3]


# ---------------------------------------------------------------- the name inside an address or username

WORDS = set("""travel travels drilling photo photos music fitness trading trader crypto invest investment shop store design designs studio studios world group online global art life style home family love lover official business work office support sales team
    coach gaming games gamer sports football soccer cars bikes food kitchen garden beauty hair nails media marketing agency consulting services solutions engineer doctor nurse army navy marine lawyer teacher pilot captain""".split())


def inside(text):
    """(name, sure) for the name in peter.lindqvist88@mail.example or mary_smith, or ("", False). Sure means that both halves are on the lists of American names. A surname from
    elsewhere isn't, so in an email address a well-known first name is enough for a guess."""
    table, parts = clues.names(), [p for p in re.split(r"[._-]+", re.sub(r"\d+", "", str(text or "").split("@")[0].split("+")[0].lower())) if p]
    parts = [p for p in parts if p not in ("the", "mr", "mrs", "ms", "dr", "real", "official", "private", "personal", "mail", "email", "contact", "info", "sail", "life", "fit")]
    if not 2 <= len(parts) <= 3 or len(parts[0]) < 3 or len(parts[-1]) < 3 or any(p in WORDS or p in NOT_NAMES for p in parts):
        return "", False
    first, last = parts[0], parts[-1]
    if first not in table["first"] and last in table["first"] and first in table["last"]:
        first, last = last, first
    sure = first in table["first"] and last in table["last"]
    guess = "@" in str(text) and len(last) >= 5 and table["first"].get(first, 0) >= 100
    return (f"{first} {last}".title(), sure) if sure or guess else ("", False)


def person(name):
    """Whether a name on a business account can be a person's: "Mark Webb", not "World Health Organization"."""
    words = str(name or "").split()
    return bool(looks_like_name(name) and 1 <= len(words) <= 4 and fold(words[0]) in clues.names()["first"] and fold(words[0]) not in NOT_NAMES and not clues.NO_PERSON.search(name))


# ---------------------------------------------------------------- what an account was called before

def renamed(site, u, earlier, claimed, usernames=True):
    """(level, sentence) about the names an account had before. earlier is [(name, until)], newest first."""
    was = [(n, t) for n, t in earlier if n and fold(n) != fold(u)]
    if not was:
        return None
    if usernames:
        shown = ", ".join(f"@{n}" + (f" (until {t})" if t else "") for n, t in was[:4]) + (f" and {len(was) - 4} more" if len(was) > 4 else "")
        return ("warn" if len(was) >= 3 else "info", f"The {site} account @{u} was called {shown} before. People do rename accounts, but accounts that are sold or taken over change their name too")
    other = [(n, t) for n, t in was if len(n.split()) >= 2 and looks_like_name(n) and fold(n.split()[0]) in clues.names()["first"] and claimed and names_match(n, claimed) is False]
    if other:
        return "info", f"The {site} account @{u} was shown as \"{other[0][0]}\"" + (f" until {other[0][1]}" if other[0][1] else "") + " before. Names on this site are often made up"
    return None


# ---------------------------------------------------------------- what changed since the last check

def changes(old, new, today):
    """What is different on their accounts since the last run: [{"on", "since", "level", "text", "platform", "handle", "url"}]. Only answers count: an account whose
    check failed this time isn't called gone."""
    out, since = [], str(old.get("generated") or "")[:10]
    before = {(p.get("platform"), str(p.get("handle")).lower()): p for p in old.get("profiles") or [] if isinstance(p, dict)}
    now = {(p.get("platform"), str(p.get("handle")).lower()): p for p in new.get("profiles") or [] if isinstance(p, dict)}
    fine = {str(c.get("name")).lower() for c in new.get("checks") or [] if c.get("status") == "ok"}

    def add(p, level, text):
        out.append({"on": today, "since": since, "level": level, "text": text, "platform": p.get("platform"), "handle": p.get("handle"), "url": p.get("url") or ""})

    for key, a in before.items():
        b, who = now.get(key), f"{a.get('platform')} @{a.get('handle')}"
        if a.get("platform") in ("Well-known people", "Earlier X names", "Reddit archive"):
            continue
        if b is None:
            if f"{a.get('platform')} @{a.get('handle')}".lower() in fine:
                add(a, "warn", f"{who} is gone since your check on {since}. It was closed, renamed or banned" if since else f"{who} is gone. It was closed, renamed or banned")
            continue
        for field, what in (("name", "the name"), ("place", "the place")):
            x, y = str(a.get(field) or "").strip(), str(b.get(field) or "").strip()
            if x and y and fold(x) != fold(y):
                same = field == "name" and names_match(x, y) is True
                add(b, "info" if same or field == "place" else "warn", f"{who} changed {what} from \"{x}\" to \"{y}\" since your check on {since}")
        x, y = a.get("age"), b.get("age")
        if isinstance(x, int) and isinstance(y, int) and not 0 <= y - x <= 1 + max(0, (datetime.fromisoformat(today) - datetime.fromisoformat(since)).days // 365 if since else 0):
            add(b, "warn", f"{who} changed the age from {x} to {y} since your check on {since}")
    whats = {w.get("number"): str(w.get("name") or "") for w in old.get("whatsapp") or []}
    for w in new.get("whatsapp") or []:
        x, y = whats.get(w.get("number")), str(w.get("name") or "")
        if x and y and fold(x) != fold(y):
            add({"platform": "WhatsApp", "handle": w["number"], "url": ""}, "info" if names_match(x, y) is True else "warn", f"The WhatsApp account of {w['number']} changed its name from \"{x}\" to \"{y}\" since your check on {since}")
    return out


# ---------------------------------------------------------------- the table

def fullness(name):
    """How much of a name is written out: "Peter Lindqvist" more than "Peter L." and "Engr Mark W."."""
    words = [w for w in name.replace(".", " ").split() if fold(w) not in TITLES]
    return sum(len(w) > 1 for w in words), len("".join(words)), -len(name)


def table(claimed, names, trusted, independent):
    """Every name that came up, one row for each person it can be: [{"name", "also", "how", "level", "from", "note"}]. trusted says whether a source can be tied to them,
    independent puts sources in words. The ones that don't fit come first."""
    groups = []
    for n in names:
        if not looks_like_name(n.get("name")) or not trusted(n) and not person(re.sub(r"(?<=[a-z])(?=[A-Z])", " ", n["name"])):   # "Blinding City Lights" on a stranger's page is no name
            continue
        home = next((g for g in groups if name_relation(n["name"], g["name"])[0] is True and name_relation(g["name"], n["name"])[0] is True), None)
        if home is None:
            groups.append({"name": n["name"], "members": [n]})
            continue
        home["members"].append(n)
        home["name"] = max(home["name"], n["name"], key=fullness)
    rows = []
    for g in groups:
        verdict, how = name_relation(g["name"], claimed) if claimed else (None, "")
        sure = [m for m in g["members"] if trusted(m) and not m.get("weak")]
        spelled = sorted({m["name"] for m in g["members"]} - {g["name"]}, key=str.lower)
        rows.append({"name": g["name"], "also": spelled[:6], "how": HOW[how] if claimed and how not in ("other", "same") else "", "level": "" if verdict is True else "open" if verdict is None or not sure else "warn" if how == "surname" or len(independent(sure)) < 2 else "bad",
                     "from": [f[:1].upper() + f[1:] for f in independent(g["members"])[:6]], "note": "" if sure or verdict is True else "That is only a guess from the way an address is written" if all(m.get("weak") for m in g["members"]) else "Only accounts with a common username say this, and strangers share those"})
    order = {"bad": 0, "warn": 1, "open": 2, "": 3}
    return sorted(rows, key=lambda r: (order[r["level"]], -len(r["from"]), r["name"].lower()))[:20]


def earlier_names(profiles):
    """[{"now", "was", "site", "until"}] for every account that had another username or shown name before."""
    return [{"now": p["handle"], "site": p["platform"], "was": str(w[0]), "until": str(w[1] or ""), "user": bool(w[2])} for p in profiles or [] for w in p.get("earlier") or [] if len(w) == 3][:40]
