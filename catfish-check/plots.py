"""Well-known scams that are told over several messages: "I have a new number" on Monday, "can you pay a bill for me" on Tuesday.

tricks.py finds a trick in one sentence. Here a scam is made of two to four parts that can stand in different messages, in any words that fit. Each part is ordinary: people get new phones and people ask for
favours. Only all the parts of one plot, close together, count. The words for the parts are in plots.txt, in seven languages, and the plots are the same in all of them.
Everything happens on this computer.
"""

import functools
import re
from pathlib import Path

import abroad
import tongues
import tricks

SPAN, DAYS = 14, 14   # messages, days
# name: (level, kind on the page, label, advice, the parts that all have to be there, parts of which one makes it serious). A part is one block of plots.txt or several that say the same.
PLOTS = {
    "new number": ("warn", "money", "A new number, and soon after a bill to pay", "The best-known trick on parents and friends. Ring the old number, or ask something only they can know, before you pay anything",
                   (("new number",), ("asks to pay",)), ("no bank", "no call", "somebody else's account")),
    "bank on the line": ("bad", "codes", "Somebody from \"the bank\" who needs you to do something", "Banks never ask for codes or a PIN, never have you move money to protect it and never send somebody round. Hang up and call the number on your card",
                         (("bank desk",), ("approve it", "digits", "pin", "fetched", "move money")), ()),
    "police on the line": ("bad", "money", "\"The police\" or a court, and your money", "No police force takes money, cards or jewellery into safe keeping, and nobody is freed for cash over the phone. Hang up and call the police yourself",
                           (("police",), ("trouble with the law", "accident"), ("fetched", "move money", "bail", "pin")), ()),
    "buyer with a link": ("bad", "codes", "A buyer who needs your card to pay you", "To be paid you only give your account number. Card numbers, a PIN or a code are for paying. Take cash, or the payment inside the site's own app",
                          (("buyer",), ("pay link",), ("card in", "digits", "pin")), ()),
    "boss with vouchers": ("bad", "money", "A \"boss\" or colleague who needs gift cards", "Walk over or call the number you already had. No company pays with gift cards",
                           (("boss",), ("vouchers",), ("scratched", "asks to pay", "hush")), ()),
    "check before a date": ("bad", "money", "A \"safety check\" before you can meet", "There is no such check. The site wants your card, a voucher or your papers. Meet in a public place without it",
                            (("date",), ("safety check",), ("vouchers", "card in", "up front")), ()),
    "sure tips": ("warn", "investment", "Winning tips for money", "Nobody sells a sure win. They give half the people one result and half the other, and keep the lucky ones",
                  (("tips",), ("up front",)), ()),
    "home nobody can see": ("warn", "story", "A home you can't see before you pay", "Don't pay for a home that you, or somebody you trust, hasn't been inside. Look for the pictures elsewhere on the internet",
                            (("home",), ("no viewing",), ("hold it",)), ("somebody else's account",)),
    "pet with extra costs": ("warn", "story", "A pet that costs more before it arrives", "First the deposit, then a crate, then insurance. Go and see the animal with its mother before you pay anything",
                             (("pet",), ("hold it",), ("pet costs",)), ()),
    "account for them": ("bad", "mule", "Has you open an account for them", "The account is in your name, and so is the crime. Tell the bank today that somebody else has the letter or the login",
                         (("opens an account",), ("say no", "access letter")), ()),
    "your card for them": ("bad", "mule", "Wants to use your card or account", "Stolen money goes through it, and you are the one the police and the bank come to. Don't, whatever they pay",
                           (("lends the card",), ("cut for you", "pin")), ()),
    "job that costs": ("warn", "tasks", "A job that costs money before the first day", "Employers don't have you pay for training, papers or equipment. Look up the company and call the number on its own site",
                       (("job",), ("job costs",), ("asks to pay", "up front", "hold it", "somebody else's account")), ()),
    "leave to pay for": ("bad", "story", "You have to ask for their leave, and pay", "No army, ship or mission lets a partner ask or pay for leave. The office you write to is the scammer too",
                         (("leave",), ("only family",)), ()),
    "love in trouble": ("warn", "story", "Warm words, bad luck, and money missing", "The oldest plot there is. Send nothing to somebody you haven't met, and tell someone you trust about it",
                        (("love",), ("disaster",), ("short of money",), ("somebody else's account", "hush", "no call", "no bank")), ()),
    "somebody else's account": ("warn", "money", "The money goes to an account in another name", "Scammers use other people's accounts, so the money can't be followed to them. Ask why, and look at whose name your bank shows",
                                (("somebody else's account",), ("asks to pay", "hold it", "short of money")), ()),
    "parcel fee": ("warn", "identity", "A small fee for a parcel", "The fee is small because they want your card. Look the parcel up on the carrier's own site, never over a link in a message",
                   (("parcel",), ("small fee",), ("pay link", "card in")), ()),
}
READER_TOO = {"card in", "vouchers", "digits", "approve it", "pay link", "home", "pet", "job", "date", "only family", "up front", "opens an account", "access letter", "small fee", "parcel"}   # what a page asks of the reader, or what the talk is about


@functools.lru_cache(maxsize=None)
def _blocks():
    """{language: {name of the block: pattern}}"""
    out, here = {}, None
    for line in (Path(__file__).parent / "plots.txt").read_text(encoding="utf-8").splitlines():
        if line.startswith("["):
            code = line.strip("[]")
            here = out[code] = {}
        elif ": " in line and not line.startswith("#"):
            name, rx = line.split(": ", 1)
            rx = abroad.plain(rx.strip(), code).replace(" ~~ ", r"\b.{0,150}?\b").replace(" ~ ", r"\b.{0,60}?\b")
            here[name] = f"{here[name]}|{rx}" if name in here else rx
    return {code: {name: re.compile(rf"(?<!\w)(?:{rx})(?!\w)", re.S) for name, rx in here.items()} for code, here in out.items()}


OWN_JOB = re.compile(r"\b(?:my|our|mein\w*|unser\w*|mis?|nuestr[oa]s?|meus?|minhas?|noss[oa]s?|mon|ma|mes|notre|nos|mi[oae]i?|miei|nostr[oaie]|mijn|ons|onze) (?:\w+ )?$")


def parts(text, codes, theirs=True):
    """{block: match} for one message."""
    plain, out = tongues.bare(text.replace("\u2019", "'"))[:3000], {}
    if len(plain) < 6 or tricks.warns(plain, codes):
        return {}
    for code in codes:
        for name, rx in _blocks().get(code, {}).items():
            if name in out or not (theirs or name in READER_TOO) or not (hit := rx.search(plain)):
                continue
            if name in ("job", "job costs"):   # "I just finished my shift" and "they hold my equipment" offer nobody a job
                hit = next((h for h in rx.finditer(plain) if not OWN_JOB.search(plain[:h.start()])), None)
            if hit:
                out[name] = hit
    if {"digits", "pin"} & set(out) and tongues.YOURS_ALONE.search(plain):
        out = {name: hit for name, hit in out.items() if name not in ("digits", "pin", "card in")}
    return out


def look(messages, them, codes):
    """[(name, level, [(place, match)])] for each plot whose parts are all there. messages: the chat, with "at", "sender" and "text". codes: its languages."""
    rows = []
    for place, m in enumerate(messages):
        if m["text"] and not m.get("passed"):
            here = tongues.language(m["text"])
            rows.append((place, m["at"], parts(m["text"], [here] if here in codes else codes, m["sender"] == them)))
    out = []
    for name, (level, _, _, _, needs, worse) in PLOTS.items():
        for i, (_, began, first) in enumerate(rows):
            if not any(b in first for need in needs for b in need):
                continue
            near = [r for r in rows[i:i + SPAN] if not (r[1] and began and (r[1] - began).total_seconds() > DAYS * 86400)]
            hits = [next(((place, seen[b]) for place, _, seen in near for b in need if b in seen), None) for need in needs]
            if name == "new number" and "new number" not in first or not all(hits):
                continue
            more = next(((place, seen[b]) for place, _, seen in near for b in worse if b in seen), None)
            out.append((name, "bad" if more else level, sorted({p: (p, h) for p, h in [*hits, *([more] if more else [])]}.values(), key=lambda x: x[0])))
            break
    return out
