"""Whether a message is worded like a letter that promises a stranger money or wants some: an inheritance, a box at the customs, a prize, a fee.

wording.gz holds words and pairs of words with a weight for each, worked out once from letters that scammers really sent and from several hundred thousand ordinary messages: private texts, small
talk, customer service and office email. The letters themselves aren't in it. Everything happens on this computer. Rules made by hand find the wordings somebody thought of. This finds the others.

Names, places, nationality, faith, family, illness and words of grammar were taken out before anything was learned: who somebody is and how well they write English is no sign of anything.
A word that isn't in the table is skipped as if it weren't there, so it makes no difference whether the message is about Kevin or about Ibrahim.
"""

import functools
import gzip
import math
import os
import re

FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wording.gz")
TOKEN = re.compile(r"[$€£]|\d[\d.,]*|[a-z]+(?:'[a-z]+)?")
ODD, SURE = 1.5, 3.0
SHORTEST = 6            # words that the table knows. Shorter ones say too little


@functools.lru_cache(maxsize=1)
def _table():
    """({word or pair: weight, None for a word of grammar}, bias)"""
    weights, bias = {}, 0.0
    with gzip.open(FILE, "rt", encoding="utf-8") as f:
        for line in f:
            if not line.startswith("#"):
                name, _, value = line.rstrip("\n").rpartition("\t")
                if name == "BIAS":
                    bias = int(value) / 100
                else:
                    weights[name] = None if value == "-" else int(value) / 100
    return weights, bias


def common(word):
    """Whether it is an ordinary English word, as far as the texts it learned from go."""
    return word in _table()[0]


def words(text):
    """The words of a text that the table knows, in small letters, and every number as its length in zeros."""
    out, weights = [], _table()[0]
    for w in TOKEN.findall(text.lower().replace("’", "'")):
        w = "0" * min(len(re.sub(r"\D", "", w)), 7) if w[0].isdigit() else w[:-2] if w.endswith("'s") else w
        if w in weights:
            out.append(w)
    return out


@functools.lru_cache(maxsize=20000)
def score(text):
    """How much the wording is like that of such letters. Ordinary messages are below zero, nearly always."""
    weights, bias = _table()
    found = words(text)
    if len(found) < SHORTEST:
        return -9.0
    known = [v for f in dict.fromkeys(found + [f"{a} {b}" for a, b in zip(found, found[1:])]) if (v := weights.get(f)) is not None]
    return bias + sum(known) / math.sqrt(len(known) + 3)


TO_YOU = re.compile(r"\b(?:you|your|yours|u|ur)\b", re.I)


def odd(text):
    """0 for an ordinary message, 1 when the wording is like that of such letters, 2 when it is very much so. Only what is said to the reader counts: somebody who works at a bank
    writes about funds and deposits too. Long messages are read in pieces as well."""
    parts = text.split()
    pieces = [text] if len(text) <= 700 else [text, *(" ".join(parts[i:i + 80]) for i in range(0, min(len(parts), 1600), 60))]
    best = max((score(p) for p in pieces if TO_YOU.search(p)), default=-9.0)
    return 2 if best > SURE else 1 if best > ODD else 0
