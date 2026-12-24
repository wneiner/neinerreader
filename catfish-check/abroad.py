"""The small signs of signs.py in six other languages. stretch.py uses a list only for messages written in that language.

The words are in abroad.txt, one line per sign: what it is called in signs.py, then the words, as regular expressions that have to match whole words. The weights are those of signs.py, so a sign has to mean the same here.
They were written for this program from general knowledge of the languages. Everything happens on this computer.
"""

import functools
import re
import unicodedata
from pathlib import Path

LANGUAGES = ("es", "pt", "fr", "de", "it", "nl")
# How people shorten the small words in chats
_SHORT = {
    "en": {"you": "u", "your": "ur", "please": "pls|plz", "tomorrow": "tmrw", "because": "bc|cuz"},
    "es": {"que": "q|k", "por": "x", "porque": "xq|pq|xk", "te": "t", "tambien": "tb"},
    "pt": {"que": "q", "voce": "vc|ce|oce", "voces": "vcs", "nao": "n|num", "para": "p|pra", "pra": "p", "esta": "ta", "hoje": "hj", "porque": "pq", "por que": "pq"},
    "fr": {"que": "q|ke", "vous": "vs", "pour": "pr", "pas": "pa", "ca": "sa", "c'est": "ct|cest", "je suis": "chui|jsuis|chuis", "tu es": "tes", "quand": "qd", "beaucoup": "bcp"},
    "de": {"nicht": "nich|net|ned", "ist": "is", "ein": "n", "eine": "ne", "einen": "nen", "etwas": "was", "mir": "mia"},
    "it": {"non": "nn", "che": "ke", "per": "x", "perche": "xke|xche|perke", "sono": "so", "comunque": "cmq"},
    "nl": {"het": "t", "een": "n", "ik": "k", "mijn": "mn", "niet": "nie|ni", "even": "ff|effe", "jij": "gij|ge", "je": "ge|u|jou", "dat": "da", "zijn": "zn"},
}


def plain(rx, code):
    """The words as tongues.bare() leaves a text, in every way people type them: ae for a with dots, ss for a sharp s, no apostrophes, "vc" for "voce"."""
    if code == "de":
        rx = re.sub("\u00df|ss", "(?:\u00df|ss)", rx).replace("\u00e4", "ae?").replace("\u00f6", "oe?").replace("\u00fc", "ue?")
    if code == "fr":
        rx = re.sub("\u0153|oe", "(?:\u0153|oe)", rx)
    for word, short in sorted(_SHORT[code].items(), key=lambda x: -len(x[0])):
        rx = re.sub(rf"(?<![\w\\'.-]){word}(?![\w'?*+{{.-])", f"(?:{word}|{short})", rx)
    rx = re.sub(r"'(?!\?)", "'?", rx)
    return "".join(c if c in "\u00df\u0153" else unicodedata.normalize("NFD", c)[0] for c in rx)


@functools.lru_cache(maxsize=None)
def _words():
    """{language: {name of the sign: words}}"""
    out = {}
    for line in (Path(__file__).parent / "abroad.txt").read_text(encoding="utf-8").splitlines():
        if line.startswith("["):
            here = out[line.strip("[]")] = {}
        elif ": " in line and not line.startswith("#"):
            name, rx = line.split(": ", 1)
            here[name] = rx
    return out


@functools.lru_cache(maxsize=None)
def signs(code):
    """{name of the sign: pattern} for a language, or nothing for one that has no list."""
    return {name: re.compile(rf"(?<!\w)(?:{plain(rx, code)})(?:(?<=\s)|(?!\w))") for name, rx in _words().get(code, {}).items()}
