"""Accounts, addresses, phone numbers and sentences that scammers used, compared on this computer.

scamlist.gz holds fingerprints of what stands in the 12,339 posts of Scamhaters United up to December 2026, where volunteers have collected fake profiles since
2016: fake accounts, email addresses, phone numbers, and pieces of nine words from the letters scammers sent. The pieces of letters that were reused before 2008
are from the CLAIR collection of fraud email (Dragomir Radev, CC BY 3.0). Sentences from the Bible, poems and well-known quotes were taken out: scammers send those too,
and so does everybody else. None of it can be read back from the file. It only answers whether something you already have is in there, and in which post. Because nothing is sent, it can also be asked about everything in a chat.

A post can also link to the real page of the person whose photos were stolen, so an account on the list is a reason to read the post, not a verdict.
"""

import functools
import gzip
import hashlib
import json
import os
import re
import struct
from collections import Counter
from datetime import datetime

from common import _same_word, _words, phone_text

FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "scamlist.gz")
SITE = "https://www.scamhatersunited.com"
RUN = 9        # words in one fingerprint of a sentence
ENOUGH = 11    # words in a row before a sentence counts as the same


def fingerprint(kind, value):
    return hashlib.blake2b(f"{kind}:{value}".encode(), digest_size=5).digest()


@functools.lru_cache(maxsize=1)
def table():
    """(what it holds, [(date, address)] of the posts, {fingerprint: (last post, number of posts)})."""
    with gzip.open(FILE, "rb") as f:
        head = json.loads(f.readline())
        posts = []
        while (line := f.readline().rstrip(b"\n")):
            day, _, path = line.decode().partition(" ")
            posts.append((day, SITE + path if path.startswith("/") else path))
        body = f.read()
    return head, posts, {k: (post, n) for k, post, n in struct.iter_unpack(">5sHB", body)}


def find(kind, value):
    """{"posts", "day", "url"} for something on the list, or None."""
    _, posts, known = table()
    hit = known.get(fingerprint(kind, value))
    return {"posts": hit[1], "day": posts[hit[0]][0], "url": posts[hit[0]][1]} if hit else None


CLAIR = "https://aclweb.org/aclwiki/CLAIR_collection_of_fraud_email_(Repository)"


@functools.lru_cache(maxsize=1)
def crowds():
    """{address of a post: how many things on the list were last seen in it}. Some posts are long lists of addresses that have nothing to do with each other."""
    _, posts, known = table()
    counted = Counter(post for post, _ in known.values())
    return {posts[i][1]: n for i, n in counted.items()}


def about_the_name(url, name):
    """Whether the address of a post has this first and last name in it, like /2020/05/michael-stewart-attorney.html."""
    words = re.findall(r"[a-z]{2,}", url.rsplit("/", 1)[-1].lower().removesuffix(".html"))
    parts = [p for p in _words(name)]
    return len(parts) >= 2 and all(any(_same_word(w, p, 99) >= 2 for w in words) for p in (parts[0], parts[-1]))


def plain_mail(address):
    """The address as the provider reads it. Gmail ignores dots and everything after a plus sign, so mark.webb+a@gmail.com gets the mail of markwebb@gmail.com."""
    name, _, host = str(address or "").strip(" .,;:<>\"'\n\t").lower().rpartition("@")
    return name.split("+")[0].replace(".", "") + "@gmail.com" if host in ("gmail.com", "googlemail.com") else f"{name}@{host}"


def account_keys(url_or_name):
    """[(kind, name)] for an account, from its link or its username. Facebook ignores dots in a name. A username has to be an unusual one, or it would be found for everybody called John."""
    text = str(url_or_name or "").strip()
    m = re.search(r"(?i)(?:facebook|fb)\.com/(?:profile\.php\?(?:\S*&)?id=(\d{6,})|people/[^/]+/(\d{6,})|([\w.]{5,60}))", text)
    if m:
        number = m.group(1) or m.group(2)
        return [("fbid", number) if number else ("fb", m.group(3).lower().replace(".", ""))]
    for rx, kind in ((r"instagram\.com/([\w.]{3,30})", "ig"), (r"(?:twitter|x)\.com/(\w{3,15})\b", "tw"), (r"tiktok\.com/@([\w.]{3,24})", "tk")):
        m = re.search(rx, text, re.I)
        if m:
            return [(kind, m.group(1).lower().strip("."))]
    name = text.lstrip("@").lower()
    if not re.fullmatch(r"[\w.]{5,60}", name) or not (re.search(r"[\d._]", name) or len(name) >= 12):
        return []
    return [("ig", name), ("fb", name.replace(".", "")), ("tw", name), ("tk", name)]


def account(url_or_name):
    """A Facebook, Instagram, X or TikTok account."""
    return next((hit for kind, name in account_keys(url_or_name) if (hit := find(kind, name))), None)


def contact_key(value, region="US"):
    """(kind, value) for an email address or a phone number, however it is written, or None."""
    value = str(value or "").strip()
    if "@" in value:
        return "mail", plain_mail(value)
    try:
        import phonenumbers
        n = phonenumbers.parse(phone_text(value, region or "US"), region or "US")
        return ("tel", phonenumbers.format_number(n, phonenumbers.PhoneNumberFormat.E164)) if phonenumbers.is_valid_number(n) else None
    except Exception:   # not a number, or the program was set up without that library
        return ("tel", re.sub(r"[^\d+]", "", value)) if value.startswith("+") else None


def contact(value, region="US"):
    """An email address or a phone number."""
    key = contact_key(value, region)
    return find(*key) if key else None


def about(hit, kind):
    """(level, sentence) for a hit. kind is "account", "email address" or "number"."""
    n, day = hit["posts"], hit["day"]
    where = f"{n} posts on Scamhaters United, the last of {day}" if n > 1 else f"a post of {day} on Scamhaters United"
    if kind == "account":
        return "warn", f"is in {where}. Its posts show fake accounts, and now and then the real page of somebody whose photos were stolen, so read it"
    old = kind == "number" and int(datetime.now().strftime("%Y")) - int(day[:4]) >= 4
    return "warn" if old else "bad", f"is in {where}, where volunteers list what scammers use" + (". That is a while ago, and numbers get new owners" if old else "")


def script(words):
    """The longest stretch of these words that stands in a scammer's letter: (first word, number of words, post), or None. The list keeps one fingerprint in three,
    chosen by its value, so a copied stretch of twelve words is always seen."""
    _, posts, known = table()
    best, start, last = None, None, None
    for i in range(len(words) - RUN + 1):
        hit = known.get(fingerprint("run", " ".join(words[i:i + RUN])))
        if hit is None:
            continue
        if start is None or i - last > 3:   # in a copied stretch one of every three is on the list
            start = i
        last = i
        if best is None or last + RUN - start > best[1]:
            best = (start, last + RUN - start, hit)
    if not best or best[1] < ENOUGH:
        return None
    return best[0], best[1], {"posts": best[2][1], "day": posts[best[2][0]][0], "url": posts[best[2][0]][1]}


def keeps(prints):
    """Which fingerprints of a sentence go on the list: in every window of three, the smallest."""
    return sorted({min(range(i, min(i + 3, len(prints))), key=lambda k: prints[k]) for i in range(max(1, len(prints) - 2))})
