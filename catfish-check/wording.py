"""Whether a message is worded like a letter that promises a stranger money or wants some: an inheritance, a box at the customs, a prize, a fee.

wording.gz holds words and pairs of words with a weight for each, worked out once from letters that scammers really sent and from several hundred thousand ordinary messages. The letters
themselves aren't in it. Everything happens on this computer. Rules made by hand find the wordings somebody thought of. This finds the others.

Countries, religion, greetings, family and grief were left out on purpose: where somebody is from and how they pray is no sign of anything.
"""

import functools
import gzip
import math
import os
import re

FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wording.gz")
TOKEN = re.compile(r"[$€£]|\d[\d.,]*|[a-z]+(?:'[a-z]+)?")
ODD, SURE = 1.5, 3.07   # about one ordinary message in 12,000 scores above the first, one in 100,000 above the second
SHORTEST = 6            # words. Shorter ones say too little


@functools.lru_cache(maxsize=1)
def _table():
    """(weights, bias, the words that are left out)"""
    weights, bias, out = {}, 0.0, set()
    with gzip.open(FILE, "rt", encoding="utf-8") as f:
        for line in f:
            if line.startswith("#"):
                continue
            name, _, value = line.rstrip("\n").rpartition("\t")
            if name == "BIAS":
                bias = int(value) / 100
            elif name == "OUT":
                out = set(value.split(" "))
            else:
                weights[name] = int(value) / 100
    return weights, bias, out


def words(text):
    """The words of a text the way the table has them: small letters, and every number as its length in zeros."""
    out, left = [], _table()[2]
    for w in TOKEN.findall(text.lower().replace("’", "'")):
        if w[0].isdigit():
            w = "0" * min(len(re.sub(r"\D", "", w)), 7)
        if w and w not in left and len(w) <= 16:
            out.append(w)
    return out


@functools.lru_cache(maxsize=20000)
def score(text):
    """How much the wording is like that of such letters. Ordinary messages are below zero, nearly always."""
    weights, bias, _ = _table()
    found = words(text)
    if len(found) < SHORTEST:
        return -9.0
    seen = dict.fromkeys(found + [f"{a} {b}" for a, b in zip(found, found[1:])])
    known = [weights[f] for f in seen if f in weights]
    return bias + sum(known) / math.sqrt(len(known) + 3)


def odd(text):
    """0 for an ordinary message, 1 when the wording is like that of such letters, 2 when it is very much so. Long ones are read in pieces as well."""
    best = score(text)
    if len(text) > 700:
        parts = text.split()
        best = max(best, *(score(" ".join(parts[i:i + 80])) for i in range(0, min(len(parts), 1600), 60)))
    return 2 if best > SURE else 1 if best > ODD else 0
