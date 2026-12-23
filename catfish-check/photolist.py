"""Photos that scammers are known to use, compared on this computer.

scamphotos.gz holds fingerprints of 66,898 pictures from the posts of Scamhaters United, where volunteers have collected fake profiles since 2016. The
pictures themselves aren't in it. A fingerprint finds the same picture again, also when it was made smaller, saved again, flipped or written on. It can't
find another picture of the same person, so it is no face search.

Tried in December 2026 on 5,657 portraits that have nothing to do with scams: the nearest was 42 points away. Copies of one picture are up to about 38 apart.
"""

import functools
import gzip
import json
import os
import struct

FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "scamphotos.gz")
SAME, ALIKE = 30, 36   # of 256
SITE = "https://www.scamhatersunited.com"


@functools.lru_cache(maxsize=1)
def table():
    """(where it is from, [(date, address)] of the posts, [fingerprint], [(first post, last post, number of posts)])."""
    with gzip.open(FILE, "rb") as f:
        head = json.loads(f.readline())
        posts = []
        while (line := f.readline().rstrip(b"\n")):
            day, _, path = line.decode().partition(" ")
            posts.append((day, SITE + path if path.startswith("/") else path))
        body = f.read()
    size = 32 + struct.calcsize(">HHB")
    prints = [int.from_bytes(body[i:i + 32], "big") for i in range(0, len(body), size)]
    return head, posts, prints, [struct.unpack(">HHB", body[i + 32:i + size]) for i in range(0, len(body), size)]


def bits(n):
    return n.bit_count() if hasattr(n, "bit_count") else bin(n).count("1")


def find(dhash, mirror=""):
    """The nearest picture on the list, or None: {"distance", "posts", "first": (date, address), "last": (date, address)}. Hashes as dashboard.dhash_pair makes them."""
    try:
        asked = [int(h, 16) for h in (dhash, mirror) if h]
    except ValueError:
        return None
    asked = [h for h in asked if 60 <= bits(h) <= 196]   # flat pictures and screenshots of text sit close to each other
    if not asked:
        return None
    _, posts, prints, where = table()
    best, at = min((bits(p ^ h), i) for h in asked for i, p in enumerate(prints))
    if best > ALIKE:
        return None
    first, last, n = where[at]
    return {"distance": best, "posts": n, "first": posts[first], "last": posts[last]}


def flag(hit, found=False):
    """The finding for a hit, as a photo flag."""
    n, (day, url) = hit["posts"], hit["last"]
    posts = f"{n} posts, the last on {day}" if n > 1 else f"a post of {day}"
    if hit["distance"] <= SAME:
        text = (f"{'This profile picture' if found else 'This photo'} is on the list of photos that scammers use, kept by Scamhaters United ({posts}). The person in it is nearly always a victim too, whose pictures were stolen. "
                "If you think you know the real person, ask for a live video call")
        return {"level": "bad", "tag": "stolen", "text": text, "url": url, "label": "See the post"}
    return {"level": "warn", "tag": "stolen", "text": f"Looks a lot like a photo on Scamhaters United's list of photos that scammers use ({posts}). Compare the two yourself, because it isn't an exact match", "url": url, "label": "See the post"}
