"""Helpers shared by the catfish-check modules: name matching, countries, wording."""

import re
import unicodedata

US_STATES = {"AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL", "GA", "HI", "ID", "IL", "IN", "IA", "KS", "KY",
             "LA", "ME", "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ", "NM", "NY", "NC", "ND", "OH",
             "OK", "OR", "PA", "RI", "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY"}
US_STATE_NAMES = {"alabama", "alaska", "arizona", "arkansas", "california", "colorado", "connecticut", "delaware", "florida",
                  "georgia", "hawaii", "idaho", "illinois", "indiana", "iowa", "kansas", "kentucky", "louisiana", "maine",
                  "maryland", "massachusetts", "michigan", "minnesota", "mississippi", "missouri", "montana", "nebraska",
                  "nevada", "new hampshire", "new jersey", "new mexico", "new york", "north carolina", "north dakota", "ohio",
                  "oklahoma", "oregon", "pennsylvania", "rhode island", "south carolina", "south dakota", "tennessee", "texas",
                  "utah", "vermont", "virginia", "washington", "west virginia", "wisconsin", "wyoming"}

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
                 "cote d'ivoire": "CI", "korea": "KR", "holland": "NL", "czech republic": "CZ"}

GENERIC_CALLER = {"wireless caller", "wireless", "unknown", "unknown caller", "unavailable", "name unavailable", "private",
                  "private caller", "cell phone", "cellular", "toll free", "out of area", "anonymous", "spam", "scam likely",
                  "telemarketer", "caller", "no name", "restricted", "verizon wireless", "t-mobile", "at&t"}
TITLES = {"dr", "mr", "mrs", "ms", "miss", "prof", "sir", "engr", "eng", "capt", "sgt", "gen", "col", "rev", "pastor",
          "jr", "sr", "ii", "iii", "iv", "md", "phd", "esq"}

# Sites so common that sharing them says nothing about who sent them.
MAJOR_SITES = {"instagram.com", "facebook.com", "fb.com", "twitter.com", "x.com", "tiktok.com", "youtube.com", "youtu.be",
               "google.com", "gmail.com", "whatsapp.com", "wa.me", "t.me", "telegram.org", "telegram.me", "snapchat.com",
               "linkedin.com", "reddit.com", "wikipedia.org", "amazon.com", "apple.com", "microsoft.com", "paypal.com",
               "venmo.com", "cash.app", "spotify.com", "netflix.com", "pinterest.com", "discord.com", "discord.gg",
               "zoom.us", "yahoo.com", "outlook.com", "live.com", "icloud.com", "github.com", "tinder.com", "bumble.com",
               "hinge.co", "match.com", "binance.com", "coinbase.com", "kraken.com", "crypto.com", "blockchain.com"}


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


def names_match(found, claimed):
    """True / False, or None when one side isn't a comparable personal name.
    Two-part names need the surname or two parts in common: sharing only "John" is not a match."""
    if not looks_like_name(found) or not looks_like_name(claimed):
        return None
    a, b = name_tokens(found), name_tokens(claimed)
    if not a or not b:
        return None
    common = a & b
    if len(_words(found)) == 1 or len(_words(claimed)) == 1:
        return bool(common)
    surname = name_tokens(_words(claimed)[-1])
    return len(common) >= 2 or bool(common & surname)


def clean_person_name(name):
    """(first, last) with titles and suffixes removed: "Dr. John Smith Jr." -> ("John", "Smith")."""
    parts = [p for p in re.split(r"[\s,]+", (name or "").strip()) if p and fold(p).strip(".") not in TITLES]
    return (parts[0], parts[-1]) if len(parts) >= 2 else (parts[0] if parts else "", "")


def us_state(location):
    """Two-letter state code if the location is clearly in the US, else ''."""
    loc = location or ""
    m = re.search(r",\s*([A-Za-z]{2})\b\.?\s*(?:,?\s*(USA?|United States))?\s*$", loc)
    if m and m.group(1).upper() in US_STATES and (m.group(1).isupper() or m.group(2)):
        return m.group(1).upper()
    low = fold(loc)
    for name in US_STATE_NAMES:
        if re.search(rf"\b{name}\b", low):
            return "US"
    return ""


def country_of(text):
    """ISO country code for a free-text place, or '' when it can't be told."""
    low = fold(text).strip()
    if not low:
        return ""
    if us_state(text) or re.search(r"\b(usa|u\.s\.a?\.?|united states)\b", low):
        return "US"
    for code, name in COUNTRY.items():
        if re.search(rf"\b{re.escape(fold(name))}\b", low):
            return code
    for alias, code in PLACE_ALIASES.items():
        if re.search(rf"(?<![a-z]){re.escape(alias)}(?![a-z])", low):
            return code
    return ""


def country_name(code):
    return COUNTRY.get((code or "").upper(), code or "")


def plural(n, word, many=None):
    return f"{n} {word if n == 1 else (many or word + 's')}"
