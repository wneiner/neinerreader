"""Helpers shared by the catfish-check modules: name matching, countries, wording."""

import functools
import hashlib
import json
import math
import os
import re
import threading
import unicodedata
from datetime import datetime
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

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
CITY_ZONES = (   # for countries with more than one time zone. Whole words, and only in their own country: La Rioja in Spain is not Rio
    ("CA", r"toronto|ottawa|montreal|ontario|quebec|qc|on", "America/Toronto"), ("CA", r"vancouver|british columbia|bc", "America/Vancouver"), ("CA", r"victoria", "America/Vancouver"),
    ("CA", r"calgary|edmonton|alberta|ab", "America/Edmonton"), ("CA", r"winnipeg|manitoba|mb", "America/Winnipeg"), ("CA", r"saskatchewan|regina|saskatoon|moose jaw|sk", "America/Regina"), ("CA", r"halifax|nova scotia|new brunswick|moncton|ns|nb", "America/Halifax"),
    ("AU", r"sydney|melbourne|canberra|new south wales|nsw|victoria|vic|act|hobart|tasmania", "Australia/Sydney"), ("AU", r"brisbane|queensland|gold coast|cairns|qld", "Australia/Brisbane"), ("AU", r"perth|western australia", "Australia/Perth"), ("AU", r"adelaide|south australia", "Australia/Adelaide"),
    ("AU", r"darwin|northern territory", "Australia/Darwin"), ("RU", r"moscow|st\.? petersburg|saint petersburg|petersburg", "Europe/Moscow"), ("BR", r"sao paulo|rio|rio de janeiro|brasilia|belo horizonte|salvador|curitiba|porto alegre|fortaleza|recife", "America/Sao_Paulo"),
    ("MX", r"tijuana|mexicali|ensenada|baja california(?! sur)", "America/Tijuana"), ("MX", r"cancun|quintana roo|playa del carmen|tulum|cozumel", "America/Cancun"), ("MX", r"hermosillo|sonora", "America/Hermosillo"), ("MX", r"mazatlan|sinaloa|cabo san lucas|los cabos|baja california sur|la paz", "America/Mazatlan"),
    ("ID", r"bali|denpasar|lombok|makassar", "Asia/Makassar"), ("ID", r"jayapura|papua", "Asia/Jayapura"), ("ES", r"tenerife|canary islands|canaria|gran canaria|las palmas|lanzarote|fuerteventura", "Atlantic/Canary"), ("PT", r"azores|acores|ponta delgada", "Atlantic/Azores"))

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

_SHORT = (   # the name on papers first
    "michael mike mikey mick micky", "robert rob bob bobby", "william will bill billy liam", "james jim jimmy jamie", "john jack johnny jon jonathan",
    "richard rick rich dick ricky", "thomas tom tommy", "charles charlie chuck", "joseph joe joey", "daniel dan danny", "matthew matt",
    "anthony tony", "christopher chris", "steven stephen steve", "andrew andy drew", "edward ed eddie ted", "benjamin ben", "samuel sam",
    "alexander alex aleksandr oleksandr alejandro alessandro alexandre sasha sandro alec", "nicholas nick", "gregory greg", "kenneth ken", "david dave", "patrick pat paddy", "timothy tim", "joshua josh",
    "lawrence larry", "gerald jerry gerry", "jeffrey jeff geoffrey geoff", "ronald ron ronnie", "donald don donnie", "francis frank", "frederick fred freddie", "philip phil", "raymond ray", "nathaniel nate nathan nat", "terrence terry terence", "henry harry hank", "walter walt", "leonard leo len lenny",
    "douglas doug", "bradley brad", "peter pete", "stanley stan", "vincent vince vinny", "eugene gene", "albert al bert", "alfred al fred alfie", "arthur art", "harold hal harry", "theodore ted teddy theo", "oliver ollie", "gabriel gabe", "calvin cal", "clifford cliff", "russell russ", "maxwell max", "dominic dom",
    "stephanie steph", "cynthia cindy", "kimberly kim", "amanda mandy", "barbara barb barbie", "sandra sandy", "pamela pam", "jacqueline jackie", "theresa teresa terry tess", "valerie val", "veronica ronnie vero", "melissa mel missy", "michelle shelly", "gabrielle gabby", "isabella bella izzy", "caroline carrie", "cassandra cassie",
    "angela angie", "judith judy", "dorothy dot dottie", "penelope penny", "josephine josie jo", "charlotte charlie lottie", "eleanor ellie nell", "olivia liv livvy", "madeline maddie",
    "elizabeth liz beth eliza lizzy betty", "katherine catherine kate katie kathy cathy", "jennifer jen jenny", "margaret maggie meg peggy",
    "rebecca becky", "susan sue suzanne", "patricia pat patty trish", "jessica jess", "samantha sam", "alexandra alex aleksandra sasha ola", "deborah debbie deb",
    "victoria vicky tori", "christina christine chris tina", "chukwuemeka emeka", "abigail abby", "natalie nat", "jacob jake", "zachary zach",
    "jose pepe", "francisco paco pancho fran", "ignacio nacho", "enrique kike quique", "eduardo edu lalo", "roberto beto", "alberto beto", "fernando nando", "manuel manolo manu", "guadalupe lupe", "dolores lola", "rosario charo", "antonio tony toni toño", "sebastian seb basti", "maximilian max",
    "giuseppe beppe", "luigi gigi", "johannes hannes", "friedrich fritz", "heinrich heinz", "wilhelm willi", "nikolaos nick nikos", "ioannis yannis yiannis giannis john", "georgios george giorgos yorgos", "konstantinos kostas costas", "dimitrios dimitris jimmy", "eleni lena helen",
    "dmitry dima dmitri dmytro", "mikhail misha mykhailo", "vladimir vova volodya vlad volodymyr", "nikolai kolya nikolay", "ivan vanya", "ekaterina katya katia yekaterina kateryna", "anastasia nastya", "natalia natasha nataliya", "tatiana tanya", "maria masha", "daria dasha", "svetlana sveta", "yuri yura", "evgeny zhenya evgenia yevgeny",
    "wojciech wojtek", "katarzyna kasia", "malgorzata gosia", "tomasz tomek", "krzysztof krzys krzysiek", "agnieszka aga", "olusegun segun", "oluwaseun seun", "babatunde tunde", "oluwadamilola dami damilola", "chidiebere chidi", "chinedu nedu", "mohammed mo", "rajesh raj", "siddharth sid", "harpreet harry")
_SHORT = (*_SHORT, "jose joey ze zeca chepe", "jose maria chema", "maria jose majo", "jesus chuy chucho", "eduarda duda", "filippo pippo", "giovanni gianni nanni", "josef sepp jupp", "ulrich uli", "jakub kuba", "anna ania anya anka anushka", "jiri jirka", "laszlo laci", "guillermo memo", "mohamed mido",
          "ibrahim ibo", "beatrix beatrice trixie bea", "margaret peg", "august augustus gus", "alexandra lexi", "maria mia", "moshe moishe", "yitzhak itzik", "abraham avraham avi", "yosef yossi", "fernanda fernando fer nando", "johannes hans hansi", "ikechukwu ik", "sridevi sree devi")
NICKNAMES = [set(g.split()) for g in _SHORT]
_SPELLINGS = (   # one name, written in different ways. Names that only sound foreign to each other, like Juan and John, aren't here: they can be two people
    "john jon", "sean shawn shaun", "stephen steven stefan", "brian bryan bryon", "alan allan allen", "aaron aron arron", "anne ann", "katherine catherine kathryn katharine kathrin cathryn", "lewis louis luis", "lawrence laurence",
    "mohammed muhammad mohamed mohammad muhammed mohamad mohd", "ahmed ahmad achmed", "hussein hussain husain hossein", "yusuf youssef yousef yusof", "abdullah abdallah abdulla", "aisha ayesha aicha", "fatima fatimah fatma", "hassan hasan", "omar umar", "osman usman uthman", "khalid khaled",
    "alexander aleksandr oleksandr alexandr aleksander alexandre", "alexandra aleksandra oleksandra", "alexei alexey aleksei oleksiy", "sergei sergey serhiy", "dmitry dmitri dmytro", "yulia julia iuliia yuliya", "yuri yury iurii", "evgeny evgeni yevgeny", "ekaterina yekaterina", "elena yelena olena",
    "natalia natalya nataliya", "tatiana tatyana tetiana", "volodymyr vladimir", "mykola nikolai nikolay", "andriy andrei andrey", "maksim maxim maksym", "olga olha", "svetlana svitlana", "anastasia anastasiya", "daria darya", "xenia ksenia kseniya", "sofia sophia sofiya",
    "lindsey lindsay lyndsey", "tracy tracey", "jeffrey jeffery geoffrey", "jerome gerome", "gregory gregor", "zachary zackary zachery", "nicholas nicolas nickolas", "frederick fredrick frederic", "raymond raymund", "rodney rodnie", "russell russel", "terrence terence terrance",
    "michele michelle", "michael micheal mikael", "lakshmi laxmi", "abubakar abubakr", "olusegun olushegun", "rachel rachael", "rebecca rebekah", "deborah debra debora", "megan meghan meagan", "kristen kristin kirsten", "christine kristine", "christina kristina", "christopher kristopher", "isabel isabelle ysabel isobel", "caroline carolyn", "teresa theresa", "elisabeth elizabeth",
    "ashley ashleigh", "haley hailey hayley", "kaitlyn caitlin katelyn", "jasmine jazmin yasmin", "madeline madeleine madelyn", "margaret margret margarete", "joanne joann", "adrian adrien", "leonid leonyd", "matthew mathew", "philip philippe phillip", "tobias tobiah", "vincent vincente",
    "emmanuel emanuel", "nathaniel nathanael", "samuel samuell", "gabriel gabriele", "marcus markus", "oscar oskar", "victor viktor", "hector hektor", "conor connor", "neil neal niall", "graham graeme grahame", "stewart stuart", "leslie lesley", "bjorn bjoern", "soren soeren")
SPELLINGS = [set(g.split()) for g in _SPELLINGS]
NOT_THE_SAME = [set(p.split()) for p in ("mary marie", "maria mariah", "casey cassie", "kasey cassie", "carey carrie", "cary carrie", "joan joann", "gary gari", "marian maryann")]   # sound alike, but are names of their own


def forms(first):
    """The ways a first name can stand in a register: as they gave it, and the full name if that is a short one. Mike is on the roll as Michael."""
    full = [g.split()[0] for g in _SHORT if fold(first) in g.split()[1:]]
    return [first, *(f.title() for f in full if f != fold(first))][:3]

# Sites so common that sharing them says nothing about who sent them.
MAJOR_SITES = {"instagram.com", "facebook.com", "fb.com", "twitter.com", "x.com", "tiktok.com", "youtube.com", "youtu.be",
               "google.com", "gmail.com", "whatsapp.com", "wa.me", "t.me", "telegram.org", "telegram.me", "snapchat.com",
               "linkedin.com", "reddit.com", "wikipedia.org", "amazon.com", "apple.com", "microsoft.com", "paypal.com",
               "venmo.com", "cash.app", "spotify.com", "netflix.com", "pinterest.com", "discord.com", "discord.gg",
               "zoom.us", "yahoo.com", "outlook.com", "live.com", "icloud.com", "github.com", "tinder.com", "bumble.com",
               "hinge.co", "match.com", "binance.com", "coinbase.com", "kraken.com", "crypto.com", "blockchain.com"}

# Links that hide where they go.
SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "maps.app.goo.gl", "ow.ly", "is.gd", "buff.ly", "rebrand.ly", "cutt.ly",
              "shorturl.at", "rb.gy", "t.ly", "tiny.cc", "lnkd.in", "s.id", "v.gd", "bitly.com", "tr.ee", "linktr.ee", "amzn.to", "tiny.one", "shorturl.gg", "gofund.me",
              "wa.link", "j.mp", "dub.sh", "bl.ink", "short.gy", "b.link", "kutt.it", "snip.ly", "clck.ru", "vk.cc", "goo.su", "u.to", "x.gd", "surl.li", "n9.cl", "acortar.link", "urlz.fr", "lc.cx", "t1p.de", "tiny.pl", "1url.cz",
              "reurl.cc", "ppt.cc", "lurl.cc", "pse.is", "lihi.cc", "lihi1.com", "myppt.cc", "t.cn", "qrco.de", "qrs.ly", "smarturl.it", "geni.us", "urlgeni.us", "okt.to", "ln.run", "urlr.me", "hubs.ly", "hubs.la", "hubs.li", "ift.tt", "dlvr.it",
              "trib.al", "spr.ly", "flip.it", "alturl.com", "shorl.com", "budurl.com", "shorturl.com", "shorturl.asia", "shorten.asia", "abre.ai", "migre.me", "dy.fi", "goo.by", "t2m.io", "loom.ly", "ibit.ly", "vo.la", "da.gd", "2u.pw", "zurl.co", "s.ee",
              "swiy.co", "lnk.ua", "cli.re", "tidd.ly", "onelink.to", "eepurl.com", "conta.cc", "shp.ee", "shope.ee", "temu.to", "a.co", "amzn.asia", "ebay.to", "etsy.me", "fb.me", "fb.watch", "pin.it", "redd.it", "spoti.fi", "spotify.link",
              "wp.me", "flic.kr", "aka.ms", "1drv.ms", "abnb.me", "yelp.to", "lin.ee"}

# Shops, forms and pages that anyone can open under one address. A scam page there says nothing about the site itself.
IP_LOGGERS = {"grabify.link", "iplogger.org", "iplogger.com", "iplogger.ru", "2no.co", "yip.su", "blasze.com",
              "blasze.tk", "ps3cfw.com", "iplis.ru", "02ip.ru", "ezstat.ru", "whatstheirip.com", "ipgrabber.ru",
              "grabify.org", "lovebird.guru", "trulove.guru", "dateing.club", "shrekis.life", "headshot.monster",
              "gaming-at-my.best", "progaming.monster", "yourmy.monster", "imageshare.best", "screenshot.best",
              "gamingfun.me", "catsnthing.com", "catsnthings.fun", "curiouscat.club", "joinmy.site",
              "fortnitechat.site", "fortnight.space", "stopify.co", "leancoding.co", "screenshare.host"}
SHARED_SITES = {"gumroad.com", "medium.com", "notion.so", "linktr.ee", "ko-fi.com", "patreon.com", "etsy.com", "ebay.com", "eventbrite.com", "calendly.com",
                "typeform.com", "jotform.com", "scribd.com", "issuu.com", "tumblr.com", "steamcommunity.com", "archive.org", "trustpilot.com", "change.org", "gofundme.com",
                "surveymonkey.com", "docs.google.com", "drive.google.com", "forms.gle", "bing.com", "storage.googleapis.com", "about.me", "wix.com", "canva.com", "airtable.com", "beacons.ai"}


_BARE = str.maketrans({"ß": "ss", "ø": "o", "æ": "ae", "œ": "oe", "ł": "l", "ı": "i", "ð": "d", "đ": "d", "þ": "th", "ŋ": "ng", "ə": "a", "ħ": "h"})   # letters that aren't a plain one with a mark on it


def fold(s):
    """Lowercase ASCII skeleton, so José matches JOSE, Müller matches MUELLER and Søren matches Soren."""
    s = (s or "").lower().translate(_BARE)
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def _words(s):
    s = re.sub(r"(?<=[a-z])['’`´](?=[a-z])", "", fold(s))   # O'Brien is one word
    return [t for t in re.findall(r"[a-z]+", re.sub(r"\b(o|d) (?=[a-z]{4})", r"\1", s) if re.match(r".*\bo [a-z]{4}", s) else s) if len(t) > 1 and t not in TITLES]


def name_tokens(s):
    toks = set(_words(s))
    # German transliterations: Mueller ~ Muller
    return toks | {re.sub(r"(?<=[aou])e", "", t) for t in toks if re.search(r"[aou]e", t)}


_NO_CALLER = re.compile(r"\b(?:unknown|unavailable|caller|private|anonymous|restricted|out of area|no name|prepaid|toll free|not provided|withheld|blocked)\b")
_SPAM_CALLER = re.compile(r"\b(?:spam|scam|fraud|telemarket\w*|robocall\w*)\b")
_COMPANY = re.compile(r"\b(?:wireless|cellular|cell phone|mobile phone|verizon|t[ -]mobile|at&t|sprint|google|bandwidth|twilio|textnow|onvoy|vonage|comcast|voip|telecom\w*|communications?|llc|inc|corp|ltd|gmbh|company|"
                      r"plumbing|auto|automotive|construction|restaurant|realty|insurance|dental|clinic|hospital|university|college|services|solutions|systems|hotel|salon|foundation|department|dept|office|enterprises?|associates)\b"
                      r"|\b(?:church|bank|school|store|shop|market|center|centre|group|service|county|city|usa|com|co)\W*$")   # these are surnames too, so only at the end


def caller_kind(caller, listed="", place=""):
    """What a phone company's caller name is: "person", or "none", "spam", "place" or "company", which say nothing about who somebody is.
    listed is how the company files it, place where the number is from. "LAST,FIRST" is always a person."""
    low = " ".join(fold(caller).split())
    if not low or low.strip(" .") in GENERIC_CALLER - {"spam", "scam likely", "telemarketer"} or _NO_CALLER.search(low):
        return "none"
    if _SPAM_CALLER.search(low):
        return "spam"
    if re.fullmatch(r"[a-z' -]{2,},\s*[a-z][a-z' .-]*", low) and not re.search(r"\b(?:llc|inc|corp|ltd)\b", low):
        return "person"
    town = fold(place).partition(",")[0].strip()
    if low in US_STATE_NAMES or re.fullmatch(r"(?:los|las|san|santa|fort|mount|new|north|south|saint) [a-z]{3,}", low) or town and low in (town, fold(place)) or re.fullmatch(r"\S.*\s[a-z]{2}", low) and caller == caller.upper() and low[-2:].upper() in US_STATES:
        return "place"
    if fold(listed) == "business" or _COMPANY.search(low):
        return "company"
    return "person" if looks_like_name(caller) else "none"


_NUMBER = re.compile(r"[+\uff0b]?\s?\(?[+\uff0b]?\d(?:[\s().\-\u2010-\u2015\u2212\u200b\u2060]|/(?=\d)|\d)*\d(?!\d)")


def numbers_in(text):
    """The phone numbers in what somebody typed, as typed. Fewer than 7 digits are an extension or part of a word number like 1-800-FLOWERS."""
    out = []
    for m in _NUMBER.finditer(text):
        runs = [m.group(0)]
        if len(re.sub(r"\D", "", runs[0])) > 15:   # two with only a space in between
            runs = next(([runs[0][:gap.start()], runs[0][gap.end():]] for gap in re.finditer(r"\s+", runs[0]) if len(re.sub(r"\D", "", runs[0][:gap.start()])) >= 10), runs)
        if not re.match(r"[A-Za-z]", text[m.end():m.end() + 1]):
            out += [run.strip() for run in runs if len(re.sub(r"\D", "", run)) >= 7]
    return out


@functools.lru_cache(maxsize=256)
def phone_text(raw, region="US"):
    """A phone number as somebody typed it, ready to be read: only the first when there are more, without the words around it, and with the + that was forgotten."""
    text = str(raw or "").strip()
    if (link := re.search(r"(?:wa\.me/|[?&]phone=)\+?(\d{7,15})(?!\d)", text)):
        return "+" + link.group(1)
    text = re.sub(r"(?<=\d)[oO](?=\d)", "0", text)
    text = next(iter(numbers_in(text)), text)
    if text.startswith("00"):
        text = "+" + text[2:]
    digits = re.sub(r"\D", "", text)
    if re.match(r"\+\D*5\D*2\D*1", text) and len(digits) == 13:   # WhatsApp still shows Mexican numbers with the 1 that was dropped in 2019
        return "+52" + digits[3:]
    if not re.match(r"\W*\+", text) and len(digits) >= 10:
        try:
            import phonenumbers
            fits = lambda t, r: phonenumbers.is_valid_number(phonenumbers.parse(t, r))   # noqa: E731
            if not fits(text, region or "US"):
                for guess in ("+" + digits, "+52" + digits[3:] if digits.startswith("521") and len(digits) == 13 else ""):
                    if guess and fits(guess, None):
                        return guess
        except Exception:   # not installed, or nothing it can read
            pass
    return text


# What a site or a program writes where a name would be.
_PLACEHOLDER = re.compile(r"(?:(?:private|deleted|suspended|deactivated|banned|removed|new|guest|default|registered|test|unknown|anonymous|unnamed|instagram|facebook|telegram|whatsapp|tiktok|snapchat|tinder|discord|reddit|twitter|youtube|windows|lenovo|preferred|valued|your) "
                          r"(?:user|account|profile|member|owner|customer|name|channel)s?|(?:page|user|account|profile|name) (?:not found|unavailable|deleted|suspended|removed)|(?:first|last|full|your|user|my) ?name|name surname|(?:first|full) name last name|"
                          r"account|user|username|author|student|pc|laptop|guest|python-docx|openpyxl|docusign|google docs|google sheets|libreoffice|openoffice\S*|apache (?:poi|fop)|wkhtmltopdf|tcpdf|itext\S*|reportlab|"
                          r"(?:my )?(?:i?phone|ipad|imac|macbook(?: pro| air)?|galaxy|desktop)|just me|its me|it's me|n/a|undefined|null|none|nan)")


def looks_like_name(s):
    """False for handles, placeholders of sites, programs and phone companies, and "CITY ST" caller IDs."""
    s = (s or "").strip()
    if _PLACEHOLDER.fullmatch(" ".join(fold(s).split())):
        return False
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


@functools.lru_cache(maxsize=20000)
def _plain_spelling(word):
    """What stays the same when a name is written down by ear: Smith and Smyth, Erik and Eric, MacDonald and McDonald, Müller and Mueller, Åse and Aase."""
    w = re.sub(r"^mac(?=[bcdfghjklmnpqrstvwz])", "mc", word)
    for a, b in (("aa", "a"), (r"(?<=[aou])e(?=[b-df-hj-np-tv-xz])", ""), (r"ah$", "a"), ("ph", "f"), ("ck", "k"), (r"c(?=[aoulrt]|$)", "k"), (r"th", "t"), ("z", "s"), ("y", "i"), (r"(?<=[a-z]{3})(?:ie|ey|ei|ii)$", "i"), (r"([b-df-hj-np-tv-z])\1+", r"\1"),
                 (r"(?<=[a-z]{3})(ov|ev)a$", r"\1"), (r"(?<=[a-z]{2})(sk)(?:a|i|ii|ai|aia)$", r"\1"), (r"poulou$", "poulos")):   # a woman's form of a Slavic or Greek surname
        w = re.sub(a, b, w)
    return w


def one_letter_off(a, b):
    """Whether two words differ by a single letter that was changed, dropped, added or swapped with its neighbour."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    i = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    return a[i + 1:] == b[i + 1:] or a[i + 1:] == b[i:] or a[i:] == b[i + 1:] or (a[i:i + 2] == b[i:i + 2][::-1] and a[i + 2:] == b[i + 2:])


@functools.lru_cache(maxsize=20000)
def _same_word(a, b, short=4):
    """3 for the same word, 2 for another way to write it, 1 when a single letter is off, 0 for another word. In first names one letter makes another name (Mary, Mark), so those need six letters."""
    if a == b:
        return 3
    if (_plain_spelling(a) == _plain_spelling(b) and {a, b} not in NOT_THE_SAME) or any(a in g and b in g for g in SPELLINGS):
        return 2
    return 1 if min(len(a), len(b)) >= short and a[0] == b[0] and one_letter_off(a, b) else 0


@functools.lru_cache(maxsize=20000)
def _nickname(a, b):
    """Whether one first name is a short form of the other, also when the long one is spelled in another way (Mike, Micheal)."""
    a, b = {a, _plain_spelling(a)}, {b, _plain_spelling(b)}
    return any(a & n and b & n for n in _wide_nicknames())


@functools.lru_cache(maxsize=1)
def _wide_nicknames():
    """Every group of short forms, with the other ways to spell each of its names."""
    wide = [g | {w for s in SPELLINGS if s & g for w in s} for g in NICKNAMES]
    return [g | {_plain_spelling(w) for w in g} for g in wide]


def names_match(found, claimed):
    """True / False, or None when it can't be told. See name_relation."""
    return name_relation(found, claimed)[0]


HOW = {"same": "the same name", "short": "a short form of it", "spelling": "another spelling of it", "part": "part of the full name", "typo": "one letter is different: a typo, or somebody else", "short?": "may be a short form of it",
       "surname": "the same first name with another surname. A marriage, or a surname they keep to themselves, explains it", "family": "the same surname with another first name, so perhaps a relative", "other": "another name", "": "can't be compared"}


def name_relation(found, claimed):
    """(verdict, how) for two names. The verdict is True, False, or None when one side isn't a comparable personal name or it can't be told; how is a key of HOW.
    Two-part names need the surname or two parts in common: sharing only "John" is not a match."""
    if _OTHER_ALPHABET.search((found or "") + (claimed or "")):
        # There are many ways to spell a name in another alphabet: say when they agree, never that they don't.
        return (True, "spelling") if _relation(_sound(found), _sound(claimed))[0] else (None, "")
    return _relation(found, claimed)


def _relation(found, claimed):
    if not looks_like_name(found) or not looks_like_name(claimed):
        return None, ""
    wf, wc = _words(found), _words(claimed)
    if not wf or not wc:
        return None, ""
    if len(wf) != len(wc) and "".join(wf) == "".join(wc):   # Robinwalker, as a username that stands in for a name
        return True, "spelling"
    if len(wf) == 1 or len(wc) == 1:
        # Just an initial and a surname, or a single name: enough to agree, not enough to be sure.
        best = max(_same_word(a, b, 6) for a in wf for b in wc)
        if best >= 2:
            return True, "spelling" if best == 2 else "same" if len(wf) == len(wc) else "part"
        if _nickname(wf[0], wc[0]):   # "Mike" and Michael Brown
            return True, "short"
        one, many = (wf[0], wc) if len(wf) == 1 else (wc[0], wf)
        if len(many) > 1 and any(_same_word(one, "".join(many[i:j]), 6) >= 2 for i in range(len(many)) for j in range(i + 2, len(many) + 1)):   # Yejin, Ye-jin Park
            return True, "part"
        if len(one) in (2, 3) and "".join(w[0] for w in many).startswith(one) or len(one) >= 4 and any(len(w) > len(one) and w.endswith(one) for w in many):   # JP Dupont, Femi for Oluwafemi
            return None, "short?"
        if best == 1:
            return None, "typo"
        close = len(wf[0]) >= 3 and len(wc[0]) >= 3 and wf[0][:3] == wc[0][:3] and abs(len(wf[0]) - len(wc[0])) > 1   # Thibs may be short for Thibault
        return (None, "short?") if close else (False, "other")
    if sorted(wf) == sorted(wc):
        return True, "same"
    ways = lambda w: {"".join(w), "".join(w[1:] + w[:1]), "".join(w[-1:] + w[:-1])}   # noqa: E731
    if ways(wf) & ways(wc):
        return True, "spelling"   # Xiao Ming Li, Li Xiaoming
    # Pair every word of one name with the word of the other it resembles most. "de la" and "van der" are in too many names to say anything.
    small = PARTICLES | {"thi"}
    wf, wc = [w for k, w in enumerate(wf) if not k or w not in small], [w for k, w in enumerate(wc) if not k or w not in small]   # Al Green, Van Nguyen: there it is the first name
    pairs, left = [], list(wf)
    for level in (3, 2, 1):
        for b in [w for w in wc if w not in {p[1] for p in pairs}]:
            a = next((a for a in left if _same_word(a, b, 6 if a == wf[0] or b == wc[0] else 4) == level), None)
            if a:
                pairs.append((a, b, level))
                left.remove(a)
    sure, typo = [p for p in pairs if p[2] >= 2], any(p[2] == 1 for p in pairs)
    over = [w for w in wc if w not in {b for _, b, _ in pairs}]
    initials = lambda a, b: len(a[0]) == 2 and len(b) > 2 and a[0] == "".join(w[0] for w in b[:-1])[:2]   # noqa: E731  JP Dupont
    if len(sure) >= 2:
        if left and over:   # each has a word that the other hasn't: Muhammad Ali Khan, Muhammad Saeed Khan
            return (True, "short") if any(_nickname(a, b) for a in left for b in over) else (None, "family")
        return (None, "typo") if typo else (True, "spelling" if any(p[2] == 2 for p in sure) else "same" if len(wf) == len(wc) == len(sure) else "part")
    matched = {b for _, b, _ in sure}
    if wc[-1] in matched:
        # Same surname. Agree on Mike/Michael, stay undecided on Maria/Mark: relatives share a surname and a phone plan.
        first_a = next((w for w in wf if w not in {a for a, _, _ in sure}), "")
        first_b = next((w for w in wc if w not in matched), "")
        if not first_a or not first_b:
            return True, "part"
        return (True, "short") if _nickname(first_a, first_b) or initials(wf, wc) or initials(wc, wf) else (None, "typo") if typo else (None, "family")
    if len(wf) == len(wc) == 2 and any(_same_word(a, "".join(w), 6) >= 2 for a in wf for w in (wc,)) or any(_same_word("".join(x), b, 6) >= 2 for x, y in ((wf, wc), (wc, wf)) if len(x) == 2 for b in y):   # Raj Kumar, Rajkumar Singh
        return True, "part"
    if wf[-1] == wc[0] and wc[0] in FAMILY_FIRST or wf[0] == wc[-1] and wf[0] in FAMILY_FIRST:   # Kevin Li and Li Xiaoming
        return None, "family"
    first = bool(sure) or _nickname(wf[0], wc[0])
    if first and typo or min(len("".join(wf)), len("".join(wc))) >= 9 and one_letter_off("".join(_words(found)), "".join(_words(claimed))):
        return None, "typo"
    return False, "surname" if wf[0] == wc[0] or _nickname(wf[0], wc[0]) or _same_word(wf[0], wc[0]) == 2 or wc[0] in matched else "other"


def only_surname_differs(found, claimed):
    """Anna Kowalski and Anna Berg: a marriage, or a surname kept private on a dating site, explains that. Peter Lind and Mark Berg have no such excuse."""
    return name_relation(found, claimed) == (False, "surname")


# Family names that stand in front of the first name where they come from.
FAMILY_FIRST = set("""li wang zhang liu chen yang huang zhao wu zhou xu sun ma zhu hu guo he lin gao luo zheng liang xie tang deng cheung chan wong lau ng kim lee park choi jung jeong kang cho yoon jang lim han shin seo kwon hwang ahn song yoo
    nguyen tran le pham hoang phan vu vo dang bui do ho ngo duong ly truong nagy kovacs toth szabo horvath""".split())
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


_NOW = re.compile(r"\b(?:liv(?:e|es|ing)|based|resid(?:e|es|ing)|stay(?:s|ing)?|(?:moved|relocated)(?= to))\s+(?:now\s+|currently\s+)?(?:in|at|near|to)\s+(.+)$", re.I)
_BEFORE = re.compile(r"(?:[,;/(-]\s*(?:but\s+)?|\s(?:but\s+)?(?=originally|born))(?:(?:i am|i'm|im)\s+)?(?:originally(?:\s+from)?|from|born(?: and raised)?(?: in)?|native of|grew up in)\s.*$", re.I)
_AT_SEA = re.compile(r"\b(?:the\s+)?gulf of [a-z]+\b|\b(?!(?:at|by|the|to|on|in|over|deep)\b)[a-z]+ (?:sea|ocean)\b", re.I)


@functools.lru_cache(maxsize=20000)
def where_now(text):
    """What a free-text place says about where they live now: "living in Spain, from Colombia" is Spain, and the Gulf of Mexico isn't Mexico."""
    text = str(text or "")
    now = _NOW.search(text)
    text = now.group(1) if now else text
    text = re.sub(r"^\W*(?:originally\s+)?(?:from|born in)\s+", "", text, flags=re.I) if not _BEFORE.search(text) else text
    kept = _BEFORE.sub("", text)
    return _AT_SEA.sub(" ", kept if kept.strip(" ,;(-") else text)


def us_state(location):
    """Two-letter state code, "US" if it is in the US but the state isn't clear, or '' if it isn't clearly in the US."""
    loc = where_now(location)
    low = fold(loc)
    if re.fullmatch(r"\W*ontario,?\s+ca\W*", low):
        return ""   # a city in California, or the province in Canada
    if re.search(r"\b(toronto|vancouver|montreal|calgary|ottawa|edmonton|winnipeg|quebec)\b.*\bca\.?\s*$", low):
        return ""   # "Toronto, CA" is Canada, not California
    if _city_abroad(loc) or re.search(r"\bbaja california\b|\bnew mexico,? mexico\b", low):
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


# Places that are part of a country but far from its clock: "Guadeloupe, France".
FAR_AWAY = (("guadeloupe", "America/Guadeloupe"), ("martinique", "America/Martinique"), ("french guiana|guyane|cayenne", "America/Cayenne"), ("(?:la )?reunion", "Indian/Reunion"), ("mayotte", "Indian/Mayotte"),
            ("new caledonia|nouvelle[- ]caledonie|noumea", "Pacific/Noumea"), ("french polynesia|tahiti|papeete|bora bora", "Pacific/Tahiti"), ("curacao|aruba|bonaire|sint maarten|saint martin|st\\.? maarten", "America/Curacao"),
            ("greenland|nuuk", "America/Nuuk"), ("faroe\\w*(?: islands)?", "Atlantic/Faroe"), ("guam|saipan", "Pacific/Guam"), ("american samoa|pago pago", "Pacific/Pago_Pago"), ("(?:us |u\\.s\\. )?virgin islands", "America/St_Thomas"),
            ("bermuda", "Atlantic/Bermuda"), ("cayman islands", "America/Cayman"), ("falkland islands", "Atlantic/Stanley"), ("puerto rico", "America/Puerto_Rico"))


def home_zone(location):
    """The time zone name of a place someone says they live, or '' when it can't be told from the text."""
    state, far = us_state(location), fold(where_now(location))
    if state in ("", "US"):   # there is a Bonaire in Georgia
        zone = next((zone for rx, zone in FAR_AWAY if re.search(rf"(?<![a-z])(?:{rx})(?![a-z])", far)), "")
        if zone:
            return zone
    if state:
        return STATE_ZONES.get(state, "")
    code = country_of(location)
    if code in ("CA", "AU", "RU", "BR", "MX", "ID", "ES", "PT"):   # more than one time zone
        return next((zone for land, rx, zone in CITY_ZONES if land == code and re.search(rf"\b(?:{rx})\b", far)), COUNTRY_ZONES.get(code, ""))
    return COUNTRY_ZONES.get(code) or _zone_table().get(code, "")


@functools.lru_cache(maxsize=None)
def _zones_in():
    zones = {}
    try:
        with open("/usr/share/zoneinfo/zone.tab", encoding="utf-8") as f:
            for line in f:
                if not line.startswith("#") and line.count("\t") >= 2:
                    code, _, zone = line.rstrip("\n").split("\t")[:3]
                    zones.setdefault(code, []).append(zone)
    except OSError:
        pass
    return zones


def land_with_clock(offset, countries, on=None):
    """The first of these countries where clocks show this many hours from UTC on that day, or ''."""
    when = (on or datetime.now()).replace(tzinfo=None)
    for code in countries:
        for zone in _zones_in().get(code) or ([_zone_table()[code]] if code in _zone_table() else []):
            try:
                if abs(when.replace(tzinfo=ZoneInfo(zone)).utcoffset().total_seconds() / 3600 - offset) <= 1:
                    return code
            except (ValueError, KeyError, OSError):
                continue
    return ""


@functools.lru_cache(maxsize=1)
def _zone_table():
    """{country: time zone} for every country whose clocks all show the same time, from the table that comes with Linux."""
    zones = {}
    try:
        with open("/usr/share/zoneinfo/zone.tab", encoding="utf-8") as f:
            for line in f:
                if not line.startswith("#") and line.count("\t") >= 2:
                    code, _, zone = line.rstrip("\n").split("\t")[:3]
                    zones.setdefault(code, []).append(zone)
        winter, summer = datetime(2026, 1, 15), datetime(2026, 7, 15)
        same = lambda z: tuple(d.replace(tzinfo=ZoneInfo(z)).utcoffset() for d in (winter, summer))   # noqa: E731
        return {code: names[0] for code, names in zones.items() if len({same(z) for z in names}) == 1}
    except (OSError, ValueError, KeyError):
        return {}


def country_of(text):
    """ISO country code for a free-text place, or '' when it can't be told."""
    text = re.sub(r"\bnorthern ireland\b(?:,?\s*(?:uk|united kingdom))?", "United Kingdom", re.sub(r"\bnew south wales\b(?:,?\s*australia)?", "Australia", where_now(text), flags=re.I), flags=re.I)
    low = fold(text).strip()
    if not low or re.fullmatch(r"\W*ontario,?\s+ca\W*", low):   # a city in California, or the province in Canada
        return ""
    parts = [p for p in re.split(r"\s*(?:/|&|\band\b|\bor\b)\s*", low) if p]
    if len(parts) > 1 and len({c for c in map(country_of, parts) if c}) > 1:   # "London / Lagos": either
        return ""
    if re.search(r"\b(ontario|quebec|british columbia|alberta|manitoba|saskatchewan|nova scotia|new brunswick)\b", low) and us_state(text) in ("", "US", *(["CA"] if not re.search(r"california|\d{5}", low) else [])) \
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
    last = low.rsplit(",", 1)[-1].strip(" .")   # the rarer ones only as the last word, like "Kingston, Jamaica": there is a Jordan in Minnesota
    return next((code for code, name in MORE_COUNTRIES.items() if fold(name) == last), "")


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


_MAIL_AT = (   # providers that nearly only people in one country use, many of them because the address comes with an internet line there
    "RU mail.ru bk.ru inbox.ru list.ru yandex.ru ya.ru rambler.ru", "CN qq.com 163.com 126.com sina.com foxmail.com", "KR naver.com daum.net hanmail.net", "DE web.de gmx.de t-online.de freenet.de arcor.de", "IT libero.it virgilio.it alice.it tiscali.it tin.it",
    "FR orange.fr wanadoo.fr laposte.net free.fr sfr.fr neuf.fr", "PL wp.pl o2.pl interia.pl onet.pl op.pl", "CZ seznam.cz centrum.cz email.cz", "IN rediffmail.com", "BR uol.com.br bol.com.br terra.com.br ig.com.br", "UA ukr.net i.ua meta.ua", "BG abv.bg", "HU freemail.hu citromail.hu",
    "GB btinternet.com talktalk.net sky.com virginmedia.com ntlworld.com blueyonder.co.uk tiscali.co.uk", "AU bigpond.com bigpond.net.au optusnet.com.au", "US comcast.net verizon.net att.net sbcglobal.net bellsouth.net cox.net charter.net earthlink.net frontier.com", "CA shaw.ca rogers.com sympatico.ca telus.net",
    "NL ziggo.nl kpnmail.nl home.nl planet.nl hetnet.nl", "BE telenet.be skynet.be proximus.be", "TR mynet.com", "IL walla.co.il walla.com", "PT sapo.pt", "SE telia.com spray.se", "NO online.no", "FI luukku.com", "VN vnn.vn", "ZA mweb.co.za telkomsa.net vodamail.co.za", "JP docomo.ne.jp ezweb.ne.jp softbank.ne.jp")
MAIL_AT = {domain: row.split()[0] for row in _MAIL_AT for domain in row.split()[1:]}


def mail_country(address):
    """The country whose people use this mail provider, or "". yahoo.com.ph is Yahoo for the Philippines, hotmail.fr Hotmail for France."""
    domain = str(address or "").lower().rpartition("@")[2]
    if domain in MAIL_AT:
        return MAIL_AT[domain]
    m = re.fullmatch(r"(?:yahoo|ymail|hotmail|live|outlook|msn|gmx)\.(?:com?\.)?([a-z]{2})", domain)
    code = {"uk": "GB"}.get(m.group(1), m.group(1).upper()) if m and m.group(1) != "co" else ""
    return code if code in COUNTRY or code in MORE_COUNTRIES else ""


def the_country(code):
    """Country name as it reads mid-sentence: "outside the United States"."""
    return ("the " if code in ("US", "GB", "AE", "NL", "PH") else "") + country_name(code)


# How long an account number is in each country that uses IBANs.
IBAN_LEN = {"AD": 24, "AE": 23, "AL": 28, "AT": 20, "AZ": 28, "BA": 20, "BE": 16, "BG": 22, "BH": 22, "BI": 27,
            "BR": 29, "BY": 28, "CH": 21, "CR": 22, "CY": 28, "CZ": 24, "DE": 22, "DJ": 27, "DK": 18, "DO": 28,
            "EE": 20, "EG": 29, "ES": 24, "FI": 18, "FK": 18, "FO": 18, "FR": 27, "GB": 22, "GE": 22, "GI": 23,
            "GL": 18, "GR": 27, "GT": 28, "HR": 21, "HU": 28, "IE": 22, "IL": 23, "IQ": 23, "IS": 26, "IT": 27,
            "JO": 30, "KW": 30, "KZ": 20, "LB": 28, "LC": 32, "LI": 21, "LT": 20, "LU": 20, "LV": 21, "LY": 25,
            "HN": 28, "YE": 30, "MC": 27, "MD": 24, "ME": 22, "MK": 19, "MN": 20, "MR": 27, "MT": 31, "MU": 30, "NI": 28, "NL": 18,
            "NO": 15, "OM": 23, "PK": 24, "PL": 28, "PS": 29, "PT": 25, "QA": 29, "RO": 24, "RS": 22, "RU": 33,
            "SA": 24, "SC": 31, "SD": 18, "SE": 24, "SI": 19, "SK": 24, "SM": 27, "SO": 23, "ST": 25, "SV": 28,
            "TL": 23, "TN": 24, "TR": 26, "UA": 29, "VA": 22, "VG": 24, "XK": 20}


def true_iban(text):
    """The IBAN at the start of a text, without spaces, or '' when its length or check digits don't fit. Words that follow it are left off."""
    flat = re.sub(r"[^A-Za-z0-9]", "", str(text or "")).upper()
    flat = flat[:IBAN_LEN.get(flat[:2], 0)]
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,}", flat) or len(flat) != IBAN_LEN[flat[:2]]:
        return ""
    return flat if int("".join(str(int(ch, 36)) for ch in flat[4:] + flat[:4])) % 97 == 1 else ""


# Only for showing a name. A place is recognised in what people type by the shorter list above, where "Chad" and "Jordan" can't be somebody's name.
MORE_COUNTRIES = dict(x.split(":") for x in ("AD:Andorra,AF:Afghanistan,AG:Antigua and Barbuda,AL:Albania,AM:Armenia,AO:Angola,AR:Argentina,AZ:Azerbaijan,BA:Bosnia and Herzegovina,BB:Barbados,BD:Bangladesh,BF:Burkina Faso,BH:Bahrain,BI:Burundi,BJ:Benin,BN:Brunei,BO:Bolivia,BS:Bahamas,"
    "BT:Bhutan,BW:Botswana,BY:Belarus,BZ:Belize,CD:DR Congo,CF:Central African Republic,CG:Congo,CL:Chile,CR:Costa Rica,CU:Cuba,CV:Cape Verde,DJ:Djibouti,DM:Dominica,DO:Dominican Republic,DZ:Algeria,EC:Ecuador,ER:Eritrea,ET:Ethiopia,FJ:Fiji,GA:Gabon,GD:Grenada,GM:Gambia,GN:Guinea,"
    "GQ:Equatorial Guinea,GT:Guatemala,GW:Guinea-Bissau,GY:Guyana,HN:Honduras,HT:Haiti,IQ:Iraq,IR:Iran,IS:Iceland,JM:Jamaica,JO:Jordan,KG:Kyrgyzstan,KM:Comoros,KP:North Korea,KW:Kuwait,KZ:Kazakhstan,LA:Laos,LB:Lebanon,LI:Liechtenstein,LK:Sri Lanka,LR:Liberia,LS:Lesotho,LY:Libya,MC:Monaco,"
    "MD:Moldova,ME:Montenegro,MG:Madagascar,MK:North Macedonia,ML:Mali,MN:Mongolia,MO:Macau,MR:Mauritania,MU:Mauritius,MV:Maldives,MW:Malawi,MZ:Mozambique,NA:Namibia,NE:Niger,NI:Nicaragua,NP:Nepal,PA:Panama,PE:Peru,PG:Papua New Guinea,PR:Puerto Rico,PS:Palestine,PY:Paraguay,QA:Qatar,"
    "RS:Serbia,RW:Rwanda,SD:Sudan,SI:Slovenia,SK:Slovakia,SL:Sierra Leone,SM:San Marino,SN:Senegal,SO:Somalia,SR:Suriname,SS:South Sudan,SV:El Salvador,SY:Syria,SZ:Eswatini,TD:Chad,TG:Togo,TJ:Tajikistan,TL:Timor-Leste,TM:Turkmenistan,TN:Tunisia,TT:Trinidad and Tobago,TW:Taiwan,TZ:Tanzania,"
    "UG:Uganda,UY:Uruguay,UZ:Uzbekistan,VA:Vatican City,VE:Venezuela,XK:Kosovo,YE:Yemen,ZM:Zambia,ZW:Zimbabwe").split(","))


def country_name(code):
    code = (code or "").upper()
    return COUNTRY.get(code) or MORE_COUNTRIES.get(code, code)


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


def tidy_link(raw):
    """A link without what is pasted around it: quotes, a full stop, bold marks, and "hxxps://evil[.]com" as people write a dangerous one."""
    url = re.sub(r"[\u200b-\u200f\u2060\ufeff]", "", str(raw or "")).strip().strip("\"'`“”„‘’«»<>*…，。！）")
    url = re.sub(r"^hxxp", "http", url.strip(" _~"), flags=re.I).replace("[.]", ".").replace("(.)", ".")
    head = re.match(r"[^?#]*", url).group(0)
    return head.replace("\\", "/") + url[len(head):]   # browsers read evil.com\\@google.com as evil.com


def host_of(url):
    """Lowercase ASCII host of a link, or '' if it isn't a usable address. Never raises: links come from strangers."""
    try:
        host = (urlsplit(tidy_link(url)).hostname or "").strip(". ,;:!…”“„»*，。！）").removeprefix("www.")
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
