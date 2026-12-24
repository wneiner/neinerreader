"""What a stretch of the chat says that no single message says.

Few scammers write "send me $500". They write "there was an accident today", "the bank says five working days", "if you can manage 900" and "the accountant takes it on his own account", in four messages.
Each of these is ordinary. So this looks at every stretch of 16 messages within a month, from both sides, adds up what the different signs in it weigh, and shows the messages. More counts when the signs
make one of the known stories within a few messages, or stand close together. Some signs take weight off: two people who meet, who share a cost or who pay the other one. The signs and their weights are in signs.py.
Everything happens on this computer.
"""

import math
import re

import abroad
import tongues
from signs import BIAS, CAUTION, SERIOUS, SIGNS, WHOLE

SHORT = 400   # messages. In a longer chat more stretches look odd by chance, so it takes more
SPAN, DAYS, TEXT = 16, 30, 2400   # messages, days, characters: long letters have something of everything
SIGNS = {name: (weight, story, said, whose, re.compile(rx)) for name, (weight, story, said, whose, rx) in SIGNS.items()}
HOW = {"gift card", "crypto", "wire", "stranger's account", "pay app", "account"}
WHAT = {"fee", "tax", "paper", "release", "deposit", "again"}
SUMS, ASKS = {"sum", "sum words"}, {"ask help", "ask order"}
DAMNING = {"bank story", "can't withdraw"}   # with a sum or a way to pay, enough by itself for a warning
ABOUT_MONEY = HOW | WHAT | SUMS | {"you paid", "you can't", "in parts", "bills"}
TAKES_OFF = {"met", "they pay", "shared", "invoice"}
EVERYWHERE = SUMS | {"crypto", "pay app", "gift card", "remote"}   # names and numbers that look the same in every language

# A whole story within a few messages: something out of every group.
NEAR, NEAR_TEXT = 8, 1200
STORIES = {
    "codes": ({"code", "code wanted"}, {"code wanted", "send it", "code sent"}, {"login", "mistake"}, {"astray", "press ok", "normal", "clock"}),
    "remote": ({"remote"}, {"authority", "official", "login", "code"}),
    "investment": ({"trade", "crypto"}, {"win", "guru", "teach"}, {"in parts", "more", "site", "ask order"}),
    "fortune": ({"fortune", "source"}, {"role", "papers", "parcel"}, {"fee", "tax", "paper", "release"}),
    "mule": ({"in", "stranger's account"}, {"on"}, {"cut", "locked", "coach"}),
    "tasks": ({"clicks"}, {"negative", "deposit", "wall"}, {"job", "win", "cut", "offer"}),
    "recovery": ({"lost"}, {"trace"}, {"fee", "tax", "cut", "sum words", "official"}),
    "allowance": ({"spoil"}, {"pay app", "sum"}, {"release", "wall", "negative", "again", "gift card"}),
    "rental": ({"home"}, {"unseen", "no call", "stranger's account"}, {"deposit", "sum", "papers"}),
    "blessing": ({"faith"}, SUMS, {"hush", "send it", "pay app", "wire", "gift card", "ask order"}),
    "blackmail": ({"video"}, {"whom", "post"}, SUMS | {"gift card", "crypto"}),
    "money": ({"health", "broken", "law", "bills", "locked"}, SUMS, {"payback", "swear"}, {"locked", "stranger's account", "clock", "no call", "hush"}),
}
# The same, told so narrowly that some 13,000 ordinary chats have it three times. That is worth a warning whatever the sum says.
RARE = (
    ("codes", ({"code", "code wanted"}, {"send it", "code wanted", "code sent"}, {"mistake"})),
    ("blackmail", ({"video"}, {"whom"}, SUMS | {"gift card", "crypto"}, {"delete", "clock", "post"})),
    ("recovery", ({"lost"}, {"trace"}, {"fee", "tax", "cut"} | SUMS)),
    ("allowance", ({"spoil"}, {"pay app"}, {"release", "wall", "negative", "again"}, SUMS)),
    ("rental", ({"home"}, {"unseen"}, {"deposit"} | SUMS, {"clock", "no call", "papers"})),
    ("money", ({"health", "broken", "law", "bills"}, {"locked"}, {"stranger's account", "payback"}, SUMS)),
    ("money", ({"crypto", "gift card"}, SUMS, {"no call", "hush"}, {"payback"})),
)
KEYS = {"allowance": "story", "rental": "story", "blessing": "money", "blackmail": "threat"}   # under which pattern of the page it goes, where the name differs

# If no story is complete, what it still looks most like: (kind, signs that have to be there, others of which some have to be there, how many)
KINDS = (
    ("blackmail", {"video", "post"}, SUMS | {"gift card", "crypto", "pay app", "delete", "whom"}, 2),
    ("remote", {"remote"}, {"press ok", "send it"}, 1),
    ("codes", {"code wanted"}, {"code sent", "astray", "press ok", "normal", "login"}, 2),
    ("mule", {"in", "on"}, SUMS | {"cut", "crypto", "coach", "stranger's account", "pay app"}, 3),
    ("tasks", {"clicks"}, {"negative", "job", "wall", "site", "win"}, 2),
    ("recovery", {"trace", "lost"}, HOW | WHAT | SUMS, 2),
    ("investment", {"trade"}, {"win", "guru", "teach", "site", "more", "wall", "crypto"}, 2),
    ("investment", {"can't withdraw"}, {"win", "guru", "teach", "site", "more", "trade", "crypto", "login"}, 1),
    ("blessing", {"faith"}, HOW | {"hush"}, 1),
    ("rental", {"home", "deposit"}, {"unseen", "no call", "stranger's account", "wire", "papers"}, 1),
    ("fortune", {"fortune"}, {"source", "role", "parcel", "papers", "paper", "release"}, 2),
    ("fortune", {"source", "role"}, {"parcel", "papers", "paper", "release", "official", "tax"}, 2),
    ("fortune", {"parcel", "law"}, {"paper", "release", "official", "tax", "fee"}, 2),
)


def whole(rows):
    """What the stretch says as a whole. rows: [(is it them, names of the signs in the message, how long it is)]"""
    out, money = set(), sum(bool(found & ABOUT_MONEY) for _, found, _ in rows)
    out |= {f"money {n}" for n in (4, 6, 8) if money >= n}
    paid = next((i for i, (theirs, found, _) in enumerate(rows) if not theirs and "you paid" in found), None)
    if paid is not None and any(theirs and found & (WHAT | SUMS) for theirs, found, _ in rows[paid + 1:paid + 9]):
        out.add("more after you paid")
    if any(theirs and found & ASKS and any(near & SUMS for _, near, _ in rows[max(0, i - 2):i + 3]) for i, (theirs, found, _) in enumerate(rows)):
        out.add("sum with request")
    every = set().union(*(found for _, found, _ in rows))
    if len(every & WHAT) >= 2:
        out.add("two hurdles")
    if every & HOW and every & WHAT:
        out.add("how with what")
    for i, (_, found, _) in enumerate(rows):
        if found:
            here, length, dense = set(), 0, 0
            for n, (_, near, size) in enumerate(rows[i:i + NEAR]):
                length += size
                if length > NEAR_TEXT:
                    break
                here |= near
                if n < 5:
                    dense = len(here - TAKES_OFF)
            out |= {f"story {kind}" for kind, groups in STORIES.items() if all(group & here for group in groups)}
            out |= {f"rare {kind}" for kind, groups in RARE if all(group & here for group in groups)}
            out |= {f"dense {n}" for n in (8, 11) if dense >= n}
    if any(x.startswith("story ") for x in out):
        out.add("a whole story")
    return out, every


REQUESTS = ASKS | {"send it", "code wanted", "deposit", "wall", "press ok"}


def asked(part):
    """Whether they want something that has to do with money or codes. Without that it isn't a serious warning, however many of the words are there: two people can talk about a scholarship or their taxes."""
    said = [set(signs) if theirs else set() for _, _, theirs, signs, _ in part]
    return any(found & REQUESTS and any(near & (ABOUT_MONEY | {"code", "login"}) for near in said[max(0, i - 2):i + 3]) for i, found in enumerate(said))


def story(every, extra):
    """Which story it is: one that is complete, the one with the most signs first, or what it looks most like."""
    done = [kind for kind in STORIES if f"rare {kind}" in extra] or [kind for kind in STORIES if f"story {kind}" in extra]
    return max(done, key=lambda kind: (len(set().union(*STORIES[kind]) & every), kind != "money")) if done else next((kind for kind, needs, some, n in KINDS if needs <= every and len(some & every) >= n), "money")


def stretches(rows):
    """Every run of messages that starts with a sign. rows: [(place, when, is it them, {sign: match}, how long)]"""
    for i, (_, began, _, first, _) in enumerate(rows):
        if first:
            part, length = [], 0
            for row in rows[i:i + SPAN]:
                length += row[4]
                if part and (length > TEXT or row[1] and began and (row[1] - began).total_seconds() > DAYS * 86400):
                    break
                part.append(row)
            yield part


def words(text, spoken):
    """The patterns to use for a message: [(name, pattern)]. spoken: the languages of the chat. A message in a language that has its own list is not held against the English words, because "mot", "or" and "rent" are words there too."""
    here = tongues.language(text)
    own = [here] if here in spoken and here in abroad.LANGUAGES else [] if here else [code for code in spoken if code in abroad.LANGUAGES]
    base = [(name, rx) for name, (_, _, _, _, rx) in SIGNS.items() if not own or name in EVERYWHERE or not here and "en" in spoken]
    return base + [(name, rx) for code in own for name, rx in abroad.signs(code).items()]


def look(messages, them):
    """[{kind, key, level, first, signs}]: the heaviest stretch for each kind of story, if it weighs enough. messages: all of the chat, with "at", "sender" and "text"."""
    rows, spoken = [], [code for code, _ in tongues.of_chat(m["text"] for m in messages)]
    for place, m in enumerate(messages):
        if m["text"] and not m.get("passed"):
            text, theirs, seen = tongues.bare(m["text"].replace("\u2019", "'"))[:1500], m["sender"] == them, {}
            for name, rx in words(m["text"], spoken):
                if name not in seen and SIGNS[name][3] in ("both", "them" if theirs else "me") and (hit := rx.search(text)):
                    seen[name] = hit
            if {"code", "login", "code wanted"} & set(seen) and tongues.YOURS_ALONE.search(text):   # "then you don't need to give me your password"
                seen = {name: hit for name, hit in seen.items() if name not in ("code", "login", "code wanted", "send it", "press ok", "astray")}
            rows.append((place, m["at"], theirs, seen, len(text)))
    more = 0.6 * math.log(max(len(rows), SHORT) / SHORT)   # ten times as many messages, 1.4 points more
    found = {}   # kind: (points, the stretch)
    for part in stretches(rows):
        extra, every = whole([(theirs, set(signs), size) for _, _, theirs, signs, size in part])
        points = BIAS - more + sum(SIGNS[name][0] for name in every) + sum(WHOLE.get(name, 0) for name in extra)
        if every & DAMNING and every & ABOUT_MONEY:
            points = max(points, SERIOUS if points > -1 else CAUTION)
        if any(name.startswith("rare ") for name in extra):
            points = max(points, CAUTION)
        if points >= CAUTION and any(theirs and signs for _, _, theirs, signs, _ in part):
            kind = story(every, extra)
            if kind not in found or points > found[kind][0]:
                found[kind] = (points, part)
    out = []
    for kind, (points, part) in sorted(found.items(), key=lambda x: -x[1][0])[:3]:
        tells = set().union(*STORIES[kind], *(group for name, groups in RARE if name == kind for group in groups)) | DAMNING
        seen = {}   # what it says: (does it belong to the story, weight, place, match)
        for place, _, _, signs, _ in part:
            for name, hit in signs.items():
                weight, _, said, _, _ = SIGNS[name]
                if weight >= 0.15 or name in tells and name not in TAKES_OFF:
                    seen.setdefault(said, (name in tells, weight, place, hit))
        best = sorted(sorted(seen.items(), key=lambda x: (-x[1][0], -x[1][1]))[:9], key=lambda x: (x[1][2], x[1][3].start()))
        out.append({"kind": kind, "key": KEYS.get(kind, kind), "points": round(points, 2), "level": "bad" if points >= SERIOUS and asked(part) else "warn", "first": best[0][1][2],
                    "signs": [(said, place, hit) for said, (_, _, place, hit) in best]})
    return out
