"""Helpers shared by the catfish-check modules: name matching, countries, wording."""

import hashlib
import json
import math
import os
import re
import threading
import unicodedata
from urllib.parse import urlsplit

# Every state: its code, its name and the time zone most people there live in.
_STATES = """AL alabama Chicago, AK alaska Anchorage, AZ arizona Phoenix, AR arkansas Chicago, CA california Los_Angeles, CO colorado Denver, CT connecticut New_York,
DE delaware New_York, DC district_of_columbia New_York, FL florida New_York, GA georgia New_York, HI hawaii Honolulu, ID idaho Denver, IL illinois Chicago,
IN indiana New_York, IA iowa Chicago, KS kansas Chicago, KY kentucky New_York, LA louisiana Chicago, ME maine New_York, MD maryland New_York, MA massachusetts New_York,
MI michigan New_York, MN minnesota Chicago, MS mississippi Chicago, MO missouri Chicago, MT montana Denver, NE nebraska Chicago, NV nevada Los_Angeles,
NH new_hampshire New_York, NJ new_jersey New_York, NM new_mexico Denver, NY new_york New_York, NC north_carolina New_York, ND north_dakota Chicago, OH ohio New_York,
OK oklahoma Chicago, OR oregon Los_Angeles, PA pennsylvania New_York, RI rhode_island New_York, SC south_carolina New_York, SD south_dakota Chicago,
TN tennessee Chicago, TX texas Chicago, UT utah Denver, VT vermont New_York, VA virginia New_York, WA washington Los_Angeles, WV west_virginia New_York,
WI wisconsin Chicago, WY wyoming Denver"""
_STATES = [row.split() for row in _STATES.replace("\n", " ").split(",")]
US_STATES = {code for code, _, _ in _STATES}
US_STATE_NAMES = {name.replace("_", " "): code for code, name, _ in _STATES}
STATE_ZONES = {code: "Pacific/Honolulu" if code == "HI" else "America/" + zone for code, _, zone in _STATES}

# The usual clock of countries that keep to one, or nearly. Those as wide as Russia or Australia depend on the city.
COUNTRY_ZONES = dict(row.split() for row in """AE Asia/Dubai, AT Europe/Vienna, BE Europe/Brussels, BG Europe/Sofia, CH Europe/Zurich, CI Africa/Abidjan, CM Africa/Douala,
CN Asia/Shanghai, CO America/Bogota, CY Asia/Nicosia, CZ Europe/Prague, DE Europe/Berlin, DK Europe/Copenhagen, EE Europe/Tallinn, EG Africa/Cairo, ES Europe/Madrid,
FI Europe/Helsinki, FR Europe/Paris, GB Europe/London, GE Asia/Tbilisi, GH Africa/Accra, GR Europe/Athens, HK Asia/Hong_Kong, HR Europe/Zagreb, HU Europe/Budapest,
ID Asia/Jakarta, IE Europe/Dublin, IL Asia/Jerusalem, IN Asia/Kolkata, IT Europe/Rome, JP Asia/Tokyo, KE Africa/Nairobi, KH Asia/Phnom_Penh, KR Asia/Seoul,
LT Europe/Vilnius, LU Europe/Luxembourg, LV Europe/Riga, MA Africa/Casablanca, MM Asia/Yangon, MT Europe/Malta, MX America/Mexico_City, MY Asia/Kuala_Lumpur,
NG Africa/Lagos, NL Europe/Amsterdam, NO Europe/Oslo, NZ Pacific/Auckland, OM Asia/Muscat, PH Asia/Manila, PK Asia/Karachi, PL Europe/Warsaw, PT Europe/Lisbon,
RO Europe/Bucharest, SA Asia/Riyadh, SC Indian/Mahe, SE Europe/Stockholm, SG Asia/Singapore, TH Asia/Bangkok, TR Europe/Istanbul, UA Europe/Kyiv,
VN Asia/Ho_Chi_Minh, ZA Africa/Johannesburg""".replace("\n", " ").split(","))
CITY_ZONES = ((r"toronto|ottawa|montreal|ontario|quebec|\bqc\b|\bon\b", "America/Toronto"), (r"vancouver|british columbia|\bbc\b", "America/Vancouver"),
              (r"calgary|edmonton|alberta|\bab\b", "America/Edmonton"), (r"winnipeg|manitoba|\bmb\b", "America/Winnipeg"),
              (r"sydney|melbourne|canberra|new south wales|\bnsw\b|victoria", "Australia/Sydney"), (r"brisbane|queensland", "Australia/Brisbane"),
              (r"perth|western australia", "Australia/Perth"), (r"adelaide|south australia", "Australia/Adelaide"),
              (r"moscow|petersburg", "Europe/Moscow"), (r"sao paulo|rio|brasilia", "America/Sao_Paulo"))

COUNTRY = {"AE": "United Arab Emirates", "AT": "Austria", "AU": "Australia", "BE": "Belgium", "BG": "Bulgaria", "BR": "Brazil",
           "CA": "Canada", "CH": "Switzerland", "CI": "Ivory Coast", "CM": "Cameroon", "CN": "China", "CO": "Colombia",
           "CY": "Cyprus", "CZ": "Czechia", "DE": "Germany", "DK": "Denmark", "EE": "Estonia", "EG": "Egypt", "ES": "Spain",
           "FI": "Finland", "FR": "France", "GB": "United Kingdom", "GE": "Georgia", "GH": "Ghana", "GR": "Greece",
           "HK": "Hong Kong", "HR": "Croatia", "HU": "Hungary", "ID": "Indonesia", "IE": "Ireland", "IL": "Israel",
           "IN": "India", "IT": "Italy", "JP": "Japan", "KE": "Kenya", "KH": "Cambodia", "KR": "South Korea", "LT": "Lithuania",
           "LU": "Luxembourg", "LV": "Latvia", "MA": "Morocco", "MM": "Myanmar", "MT": "Malta", "MX": "Mexico", "MY": "Malaysia",
           "NG": "Nigeria", "NL": "Netherlands", "NO": "Norway", "NZ": "New Zealand", "OM": "Oman", "PH": "Philippines",
           "PK": "Pakistan", "PL": "Poland", "PT": "Portugal", "RO": "Romania", "RU": "Russia", "SA": "Saudi Arabia",
           "SC": "Seychelles", "SE": "Sweden", "SG": "Singapore", "TH": "Thailand", "TR": "Türkiye", "UA": "Ukraine",
           "US": "United States", "VN": "Vietnam", "ZA": "South Africa"}
# Extra spellings and a few cities that show up constantly in profiles.
PLACE_ALIASES = {"uk": "GB", "u.k.": "GB", "england": "GB", "scotland": "GB", "wales": "GB", "britain": "GB", "great britain": "GB",
                 "london": "GB", "manchester": "GB", "leeds": "GB", "usa": "US", "u.s.a.": "US", "u.s.": "US", "america": "US",
                 "united states of america": "US", "uae": "AE", "dubai": "AE", "turkey": "TR", "istanbul": "TR",
                 "lagos": "NG", "abuja": "NG", "accra": "GH", "nairobi": "KE", "johannesburg": "ZA", "cape town": "ZA",
                 "paris": "FR", "berlin": "DE", "munich": "DE", "madrid": "ES", "rome": "IT", "amsterdam": "NL",
                 "toronto": "CA", "vancouver": "CA", "sydney": "AU", "melbourne": "AU", "mumbai": "IN", "delhi": "IN",
                 "manila": "PH", "kuala lumpur": "MY", "bangkok": "TH", "phnom penh": "KH", "moscow": "RU", "kyiv": "UA",
                 "cote d'ivoire": "CI", "korea": "KR", "holland": "NL", "czech republic": "CZ", "montreal": "CA", "ottawa": "CA",
                 "hamburg": "DE", "frankfurt": "DE", "cologne": "DE", "stuttgart": "DE", "dusseldorf": "DE", "leipzig": "DE",
                 "bangalore": "IN", "bengaluru": "IN", "hyderabad": "IN", "chennai": "IN", "kolkata": "IN", "pune": "IN", "goa": "IN",
                 "jakarta": "ID", "bali": "ID", "surabaya": "ID", "casablanca": "MA", "marrakech": "MA", "marrakesh": "MA", "rabat": "MA",
                 "bogota": "CO", "medellin": "CO", "tel aviv": "IL", "jerusalem": "IL", "haifa": "IL", "milan": "IT", "barcelona": "ES"}

GENERIC_CALLER = {"wireless caller", "wireless", "unknown", "unknown caller", "unavailable", "name unavailable", "private",
                  "private caller", "cell phone", "cellular", "toll free", "out of area", "anonymous", "spam", "scam likely",
                  "telemarketer", "caller", "no name", "restricted", "verizon wireless", "t-mobile", "at&t"}
TITLES = {"dr", "mr", "mrs", "ms", "miss", "prof", "sir", "engr", "eng", "capt", "sgt", "gen", "col", "rev", "pastor",
          "jr", "sr", "ii", "iii", "iv", "md", "phd", "esq"}

NICKNAMES = [set(g.split()) for g in (
    "michael mike mikey mick", "robert rob bob bobby", "william will bill billy liam", "james jim jimmy jamie", "john jack johnny jon jonathan",
    "richard rick rich dick ricky", "thomas tom tommy", "charles charlie chuck", "joseph joe joey", "daniel dan danny", "matthew matt",
    "anthony tony", "christopher chris", "steven stephen steve", "andrew andy drew", "edward ed eddie ted", "benjamin ben", "samuel sam",
    "alexander alex", "nicholas nick", "gregory greg", "kenneth ken", "david dave", "patrick pat", "timothy tim", "joshua josh",
    "elizabeth liz beth eliza lizzy betty", "katherine catherine kate katie kathy cathy", "jennifer jen jenny", "margaret maggie meg peggy",
    "rebecca becky", "susan sue suzanne", "patricia pat patty trish", "jessica jess", "samantha sam", "alexandra alex", "deborah debbie deb",
    "victoria vicky tori", "christina christine chris tina", "emeka chukwuemeka", "abigail abby", "natalie nat", "jacob jake", "zachary zach")]

# Sites so common that sharing them says nothing about who sent them.
MAJOR_SITES = {"instagram.com", "facebook.com", "fb.com", "twitter.com", "x.com", "tiktok.com", "youtube.com", "youtu.be",
               "google.com", "gmail.com", "whatsapp.com", "wa.me", "t.me", "telegram.org", "telegram.me", "snapchat.com",
               "linkedin.com", "reddit.com", "wikipedia.org", "amazon.com", "apple.com", "microsoft.com", "paypal.com",
               "venmo.com", "cash.app", "spotify.com", "netflix.com", "pinterest.com", "discord.com", "discord.gg",
               "zoom.us", "yahoo.com", "outlook.com", "live.com", "icloud.com", "github.com", "tinder.com", "bumble.com",
               "hinge.co", "match.com", "binance.com", "coinbase.com", "kraken.com", "crypto.com", "blockchain.com"}

# Links that hide where they go.
SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd", "buff.ly", "rebrand.ly", "cutt.ly",
              "shorturl.at", "rb.gy", "t.ly", "tiny.cc", "lnkd.in", "s.id", "v.gd", "bitly.com", "tr.ee", "linktr.ee", "amzn.to", "tiny.one", "shorturl.gg"}

# Shops, forms and pages that anyone can open under one address. A scam page there says nothing about the site itself.
SHARED_SITES = {"gumroad.com", "medium.com", "notion.so", "linktr.ee", "ko-fi.com", "patreon.com", "etsy.com", "ebay.com", "eventbrite.com", "calendly.com",
                "typeform.com", "jotform.com", "scribd.com", "issuu.com", "tumblr.com", "steamcommunity.com", "archive.org", "trustpilot.com", "change.org", "gofundme.com",
                "surveymonkey.com", "docs.google.com", "drive.google.com", "forms.gle", "bing.com", "storage.googleapis.com", "about.me", "wix.com", "canva.com", "airtable.com", "beacons.ai"}


def fold(s):
    """Lowercase ASCII skeleton, so José matches JOSE and Müller matches MUELLER."""
    s = (s or "").lower().replace("ß", "ss")
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def _words(s):
    return [t for t in re.findall(r"[a-z]+", fold(s)) if len(t) > 1 and t not in TITLES]


def name_tokens(s):
    toks = set(_words(s))
    # German transliterations: Mueller ~ Muller
    return toks | {re.sub(r"(?<=[aou])e", "", t) for t in toks if re.search(r"[aou]e", t)}


def looks_like_name(s):
    """False for handles, carrier placeholders and "CITY ST" caller IDs."""
    s = (s or "").strip()
    if not s or re.search(r"[\d_@/#]", s) or fold(s).strip(" .") in GENERIC_CALLER:
        return False
    words = re.findall(r"[A-Za-z]+", fold(s))
    if not _words(s) or len(words) > 5:
        return False
    if len(words) >= 2 and words[-1].upper() in US_STATES and len(words[-1]) == 2 and s.upper() == s:
        return False  # "DALLAS TX"
    if len(words) == 1 and s == s.lower():
        return False  # a lowercase single word is a handle, not a name
    return True


# Cyrillic and Greek letters to rough Latin ones, enough to see that Иван and Ivan are the same name.
_LETTERS = dict(zip("абвгґдеєжзиіїйклмнопрстуфхцчшщъыьэюя",
                    "a b v g g d e e zh z i i i i k l m n o p r s t u f kh ts ch sh shch - y - e yu ya".replace("-", "_").split()))
_LETTERS.update({"ё": "e", "ў": "u", "ј": "j", "љ": "l", "њ": "n", "ћ": "c", "ђ": "d", "џ": "dz", "ѓ": "g", "ќ": "k", "ѕ": "z"})
_LETTERS.update(zip("αβγδεζηθικλμνξοπρσςτυφχψω", "a v g d e z i th i k l m n x o p r s s t i f ch ps o".split()))
_OTHER_ALPHABET = re.compile(r"[\u0370-\u03ff\u0400-\u052f]")


def to_latin(s):
    """Spell Cyrillic and Greek letters in Latin ones; everything else is left alone."""
    out = []
    s = re.sub("ο[υύ]", "ou", re.sub("Ο[υύΥΎ]", "Ou", unicodedata.normalize("NFC", s or "")))   # one Greek sound, two letters
    for c in s:
        t = _LETTERS.get(c.lower())
        if t is None and _OTHER_ALPHABET.match(c):   # accented Greek: ά -> α
            t = _LETTERS.get(unicodedata.normalize("NFD", c.lower())[0])
        out.append(c if t is None else "" if t == "_" else t.capitalize() if c.isupper() else t)
    return "".join(out)


def _sound(s):
    """One spelling for the ways a transliterated name gets written: Yulia, Julia, Iuliia."""
    s = fold(to_latin(s))
    for a, b in (("shch", "sh"), ("sch", "sh"), ("kh", "h"), ("ph", "f"), ("tz", "ts"), ("ks", "x"), ("ck", "k"),
                 ("w", "v"), ("j", "i"), ("y", "i")):
        s = s.replace(a, b)
    s = re.sub(r"\bie", "e", s)            # Yelena, Elena
    s = re.sub(r"([a-z])\1+", r"\1", s)     # Anna, Ana
    return s.title()


def names_match(found, claimed):
    """True / False, or None when one side isn't a comparable personal name.
    Two-part names need the surname or two parts in common: sharing only "John" is not a match."""
    if _OTHER_ALPHABET.search((found or "") + (claimed or "")):
        # There are many ways to spell a name in another alphabet: say when they agree, never that they don't.
        return True if _names_match(_sound(found), _sound(claimed)) else None
    return _names_match(found, claimed)


def _names_match(found, claimed):
    if not looks_like_name(found) or not looks_like_name(claimed):
        return None
    a, b = name_tokens(found), name_tokens(claimed)
    if not a or not b:
        return None
    common = a & b
    wf, wc = _words(found), _words(claimed)
    if len(wf) == 1 or len(wc) == 1:
        # Just an initial and a surname, or a single name: enough to agree, not enough to be sure.
        return bool(common)
    if len({w for w in wc if w in common or name_tokens(w) & common}) >= 2:
        return True
    if not common & name_tokens(wc[-1]):
        return False
    # Same surname. Agree on Mike/Michael, stay undecided on Maria/Mark: relatives share a surname and a phone plan.
    first_a = next((w for w in wf if not name_tokens(w) & common), "")
    first_b = next((w for w in wc if not name_tokens(w) & common), "")
    if not first_a or not first_b or any(first_a in n and first_b in n for n in NICKNAMES):
        return True
    return None


PARTICLES = {"de", "la", "las", "los", "del", "della", "di", "da", "dos", "das", "van", "von", "der", "den", "ter", "le", "el", "al", "bin", "ibn", "st", "san", "o"}


def clean_person_name(name):
    """(first, last) with titles and suffixes removed: "Dr. John Smith Jr." -> ("John", "Smith"), "Maria de la Cruz" -> ("Maria", "de la Cruz")."""
    parts = [p for p in re.split(r"[\s,]+", (name or "").strip()) if p and fold(p).strip(".") not in TITLES]
    if len(parts) < 2:
        return (parts[0] if parts else "", "")
    at = len(parts) - 1
    while at > 1 and fold(parts[at - 1]).strip(".") in PARTICLES:
        at -= 1
    return parts[0], " ".join(parts[at:])


def registry_spelling(name):
    """A name as US registries write it: José García -> Jose Garcia, Иван -> Ivan. Empty if nothing is left of it."""
    return re.sub(r"\s+", " ", re.sub(r"[^A-Za-z' -]", "", fold(to_latin(name)).replace("’", "'"))).strip(" '-").title()


def _city_abroad(loc):
    """The country code in "Berlin, DE" or "Mumbai, IN": two letters that are also a US state, after a city we know is elsewhere."""
    m = re.match(r"\s*([^,]+),\s*([A-Za-z]{2})\.?\s*$", loc)
    return m.group(2).upper() if m and PLACE_ALIASES.get(fold(m.group(1)).strip()) == m.group(2).upper() else ""


def us_state(location):
    """Two-letter state code, "US" if it is in the US but the state isn't clear, or '' if it isn't clearly in the US."""
    loc = location or ""
    low = fold(loc)
    if re.search(r"\b(toronto|vancouver|montreal|calgary|ottawa|edmonton|winnipeg|quebec)\b.*\bca\.?\s*$", low):
        return ""   # "Toronto, CA" is Canada, not California
    if _city_abroad(loc):
        return ""
    m = re.search(r"(?:,\s*|[a-z]\s+)([A-Za-z]{2})\b\.?\s*(?:\d{5})?\s*(?:,?\s*(USA?|United States))?\s*$", loc)
    if m and m.group(1).upper() in US_STATES and (m.group(1).isupper() or m.group(2)):
        return m.group(1).upper()
    if re.search(r"\bgeorgia\b", low) and not re.search(r"\b(atlanta|savannah|augusta|macon|athens|columbus|usa?|united states)\b", low):
        return ""   # the state or the country: can't tell
    if re.search(r"\bwashington,?\s*d\.?\s*c\b", low):
        return "DC"
    # The last one named counts ("Wyoming, Michigan"), and the longer name where two overlap ("West Virginia").
    found = [(m.end(), len(name), code) for name, code in US_STATE_NAMES.items() for m in re.finditer(rf"\b{name}\b", low)]
    if not found:
        return ""
    code = max(found)[2]
    # The capital or the state, and a Kansas City on each side of the border.
    return "US" if low.strip(" .,") == "washington" or (code == "KS" and re.search(r"kansas city\W*$", low)) else code


def home_zone(location):
    """The time zone name of a place someone says they live, or '' when it can't be told from the text."""
    state = us_state(location)
    if state:
        return STATE_ZONES.get(state, "")
    code = country_of(location)
    if code in ("CA", "AU", "RU", "BR"):
        return next((zone for rx, zone in CITY_ZONES if re.search(rx, fold(location))), "")
    return COUNTRY_ZONES.get(code, "")


def country_of(text):
    """ISO country code for a free-text place, or '' when it can't be told."""
    low = fold(text).strip()
    if not low:
        return ""
    if re.search(r"\b(ontario|quebec|british columbia|alberta|manitoba|saskatchewan|nova scotia|new brunswick)\b", low) \
            or (re.search(r"\bca\.?\s*$", low) and re.search(r"\b(toronto|vancouver|montreal|calgary|ottawa|edmonton|winnipeg)\b", low)):
        return "CA"
    if _city_abroad(text):
        return _city_abroad(text)
    if re.search(r"\bgeorgia\b", low) and not us_state(text):
        return "GE" if re.search(r"\b(tbilisi|batumi|kutaisi)\b", low) else ""
    if us_state(text) or re.search(r"\b(usa|u\.s\.a?\.?|united states)\b", low):
        return "US"
    for code, name in COUNTRY.items():
        if re.search(rf"\b{re.escape(fold(name))}\b", low):
            return code
    for alias, code in PLACE_ALIASES.items():
        if re.search(rf"(?<![a-z]){re.escape(alias)}(?![a-z])", low):
            return code
    return ""


# Rough outlines as (south, west, north, east) boxes. Deliberately generous: they overlap the neighbours, so
# being outside one means clearly outside the country, while being inside proves nothing.
BOXES = {
    "AE": [(22.6, 51.5, 26.1, 56.4)], "AT": [(46.4, 9.5, 49.0, 17.2)], "AU": [(-43.7, 112.9, -10.0, 153.7)], "BE": [(49.5, 2.5, 51.5, 6.4)],
    "BG": [(41.2, 22.3, 44.2, 28.6)], "BR": [(-33.8, -74.0, 5.3, -34.7)], "CA": [(41.7, -141.0, 83.1, -52.6)], "CH": [(45.8, 5.9, 47.8, 10.5)],
    "CI": [(4.3, -8.6, 10.7, -2.5)], "CM": [(1.6, 8.5, 13.1, 16.2)], "CN": [(18.1, 73.5, 53.6, 134.8)], "CO": [(-4.3, -81.8, 13.4, -66.8)],
    "CY": [(34.5, 32.2, 35.7, 34.6)], "CZ": [(48.5, 12.1, 51.1, 18.9)], "DE": [(47.2, 5.8, 55.1, 15.1)],
    "DK": [(54.5, 8.0, 57.8, 15.3), (61.3, -7.8, 62.5, -6.2), (59.7, -73.3, 83.7, -11.0)], "EE": [(57.5, 21.7, 59.7, 28.2)],
    "EG": [(21.9, 24.7, 31.7, 36.9)], "ES": [(35.1, -9.4, 43.8, 4.4), (27.6, -18.3, 29.5, -13.3)], "FI": [(59.7, 19.0, 70.1, 31.6)],
    "FR": [(41.3, -5.2, 51.1, 9.6), (-21.5, 55.1, -20.8, 55.9), (14.3, -61.9, 16.6, -60.7), (2.0, -54.7, 5.9, -51.5)],
    "GB": [(49.8, -8.7, 60.9, 1.8)], "GE": [(41.0, 39.9, 43.6, 46.8)], "GH": [(4.7, -3.3, 11.2, 1.2)], "GR": [(34.8, 19.3, 41.8, 29.7)],
    "HK": [(22.1, 113.8, 22.6, 114.5)], "HR": [(42.3, 13.4, 46.6, 19.5)], "HU": [(45.7, 16.1, 48.6, 22.9)], "ID": [(-11.1, 95.0, 6.1, 141.1)],
    "IE": [(51.4, -10.7, 55.5, -5.9)], "IL": [(29.4, 34.2, 33.4, 35.9)], "IN": [(6.7, 68.1, 35.6, 97.5)], "IT": [(35.4, 6.6, 47.1, 18.6)],
    "JP": [(24.0, 122.9, 45.6, 146.0)], "KE": [(-4.8, 33.9, 5.1, 41.9)], "KH": [(10.3, 102.3, 14.7, 107.7)], "KR": [(33.0, 124.5, 38.7, 131.0)],
    "LT": [(53.8, 20.9, 56.5, 26.9)], "LU": [(49.4, 5.7, 50.2, 6.6)], "LV": [(55.6, 20.9, 58.1, 28.3)], "MA": [(20.7, -17.2, 36.0, -0.9)],
    "MM": [(9.5, 92.1, 28.6, 101.2)], "MT": [(35.7, 14.1, 36.1, 14.6)], "MX": [(14.5, -118.5, 32.8, -86.7)], "MY": [(0.8, 99.6, 7.4, 119.3)],
    "NG": [(4.2, 2.6, 13.9, 14.7)], "NL": [(50.7, 3.3, 53.6, 7.3), (11.9, -70.1, 12.7, -68.0), (17.4, -63.3, 18.1, -62.9)],
    "NO": [(57.9, 4.0, 81.0, 31.5)], "NZ": [(-47.4, 166.3, -34.3, 178.7), (-44.6, -177.3, -43.5, -175.9)], "OM": [(16.6, 52.0, 26.5, 59.9)],
    "PH": [(4.5, 116.9, 21.2, 126.7)], "PK": [(23.6, 60.8, 37.1, 77.9)], "PL": [(48.9, 14.1, 55.0, 24.2)],
    "PT": [(36.9, -9.6, 42.2, -6.1), (32.3, -17.4, 33.2, -16.2), (36.8, -31.4, 39.8, -24.9)], "RO": [(43.6, 20.2, 48.3, 29.8)],
    "RU": [(41.1, 19.6, 82.0, 180.0), (62.0, -180.0, 72.0, -169.0)], "SA": [(16.3, 34.4, 32.2, 55.7)], "SC": [(-10.3, 46.1, -3.7, 56.4)],
    "SE": [(55.2, 10.9, 69.1, 24.2)], "SG": [(1.1, 103.6, 1.5, 104.1)], "TH": [(5.6, 97.3, 20.5, 105.7)], "TR": [(35.8, 25.6, 42.2, 44.9)],
    "UA": [(44.3, 22.1, 52.4, 40.3)], "VN": [(8.3, 102.1, 23.4, 109.5)], "ZA": [(-34.9, 16.4, -22.1, 33.0)],
    "US": [(24.4, -125.0, 49.5, -66.9), (51.0, -180.0, 71.5, -129.9), (51.0, 172.0, 53.5, 180.0), (18.5, -178.5, 28.6, -154.5),
           (17.6, -67.6, 18.6, -64.5), (13.1, 144.5, 20.6, 146.2)]}


def parse_gps(text):
    """(lat, lon) from ExifTool's "40 deg 42' 46.00\" N, 74 deg 0' 21.00\" W" or plain "40.7, -74.0". None if unusable."""
    vals = []
    parts = str(text or "").split(",")
    if len(parts) != 2:
        return None
    for part in parts:
        nums = re.findall(r"-?\d+(?:\.\d+)?", part)
        if not 1 <= len(nums) <= 3:
            return None
        v = sum(abs(float(n)) / 60 ** i for i, n in enumerate(nums))
        vals.append(-v if nums[0].startswith("-") or re.search(r"[SW]\s*$", part) else v)
    lat, lon = vals
    if abs(lat) > 90 or abs(lon) > 180 or (abs(lat) < 0.01 and abs(lon) < 0.01):   # 0,0 is what a phone without a fix writes
        return None
    return lat, lon


def km_outside(point, code):
    """Rough km from a point to a country's outline, 0 if inside it, None if the outline isn't known."""
    best = None
    for s, w, n, e in BOXES.get(code, []):
        lat, lon = point
        near = min(max(lat, s), n)
        dlon = 0 if w <= lon <= e else min(abs(lon - w) % 360, 360 - abs(lon - w) % 360, abs(lon - e) % 360, 360 - abs(lon - e) % 360)
        a, b = math.radians(lat), math.radians(near)
        h = math.sin((a - b) / 2) ** 2 + math.cos(a) * math.cos(b) * math.sin(math.radians(dlon) / 2) ** 2
        km = 2 * 6371 * math.asin(min(1, math.sqrt(h)))
        best = km if best is None else min(best, km)
    return best


def the_country(code):
    """Country name as it reads mid-sentence: "outside the United States"."""
    return ("the " if code in ("US", "GB", "AE", "NL", "PH") else "") + country_name(code)


def country_name(code):
    return COUNTRY.get((code or "").upper(), code or "")


def plural(n, word, many=None):
    return f"{n} {word if n == 1 else (many or word + 's')}"


def load_case(path):
    """case.json with every field in the type the code expects, so a hand-edited file can't stop a build. None if it's unreadable."""
    try:
        with open(path, encoding="utf-8") as f:
            case = json.load(f)
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(case, dict):
        return None
    for key in ("usernames", "variants", "links", "wallets", "ibans", "image_urls"):
        value = case.get(key)
        case[key] = [v for v in value if isinstance(v, str) and v] if isinstance(value, list) else [value] if isinstance(value, str) and value else []
    for key, value in case.items():
        if not isinstance(value, (str, list, bool)):
            case[key] = str(value) if isinstance(value, (int, float)) else ""
        elif isinstance(value, list) and key not in ("usernames", "variants", "links", "wallets", "ibans", "image_urls"):
            case[key] = ""
    return case


STOCK = {"shutterstock.com", "istockphoto.com", "gettyimages.com", "alamy.com", "depositphotos.com", "dreamstime.com", "123rf.com", "stock.adobe.com", "freepik.com", "pexels.com", "unsplash.com",
         "pixabay.com", "bigstockphoto.com", "stocksy.com", "vecteezy.com", "pond5.com", "canstockphoto.com", "agefotostock.com", "westend61.de", "stockfresh.com"}


def is_stock(host):
    return any(host == s or host.endswith("." + s) for s in STOCK)


def host_of(url):
    """Lowercase ASCII host of a link, or '' if it isn't a usable address. Never raises: links come from strangers."""
    try:
        host = (urlsplit(url).hostname or "").strip(". ").removeprefix("www.")
        if not host.isascii():
            host = host.encode("idna").decode("ascii")
    except (ValueError, UnicodeError):
        return ""
    return host if len(host) <= 253 and re.fullmatch(r"[a-z0-9-]{1,63}(\.[a-z0-9-]{1,63})+", host) else ""


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_atomic(path, text):
    """Write a file in one step, so a full disk or a second run never leaves half of one behind."""
    tmp = f"{path}.{os.getpid()}-{threading.get_ident()}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8", errors="replace") as f:
            f.write(text)
        os.replace(tmp, path)
    except OSError:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
