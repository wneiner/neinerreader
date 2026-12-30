"""Clues that are already in the files and the chat, found on this computer without asking anyone.

Photos: what the file name and the marks inside say about where a picture came from, a phone that didn't exist yet on the day of the photo, the
camera's clock, and how many different cameras took "their" photos.
Chat: "good morning" at the wrong time of day, blanks from a template, another person's name, text that arrived faster than anyone types, and
things they said about themselves that can't both be true.

A clue says what was seen and gives the ordinary explanation too. People take screenshots, dictate messages and mistype names.
"""

import base64
import binascii
import functools
import hashlib
import os
import math
import re
import unicodedata
from collections import Counter
from datetime import datetime, timedelta, timezone

import scamlist
import tongues
from common import land_with_clock, COUNTRY, MORE_COUNTRIES, PLACE_ALIASES, country_name, country_of, fold, looks_like_name, names_match, plural, the_country

HERE = os.path.dirname(os.path.abspath(__file__))


# ---------------------------------------------------------------- names

_names = {}


def names():
    """{"last": {surname: Americans with it}, "first": {first name: per million Americans}} from the table that comes with the program."""
    if not _names:
        with open(os.path.join(HERE, "names.txt"), encoding="utf-8") as f:
            for line in f:
                kind, _, rest = line.strip().partition(" ")
                if kind in ("LAST", "FIRST"):
                    _names[kind.lower()] = {k: int(v) for k, v in (pair.split(":") for pair in rest.split())}
    return _names


def how_common(first, last):
    """Roughly how many Americans have this name, or None when either half isn't in the table."""
    table = names()
    a, b = table["first"].get(fold(first)), table["last"].get(fold(last))
    return round(a * b / 1e6) if a and b else None


# ---------------------------------------------------------------- photo files

STOCK_NAMES = (("shutterstock", "Shutterstock"), ("istock", "iStock"), ("gettyimages", "Getty Images"), ("depositphotos", "Depositphotos"), ("dreamstime", "Dreamstime"), ("adobestock", "Adobe Stock"),
               ("alamy", "Alamy"), ("123rf", "123RF"), ("pexels", "Pexels"), ("unsplash", "Unsplash"), ("pixabay", "Pixabay"), ("freepik", "Freepik"), ("vecteezy", "Vecteezy"), ("bigstock", "Bigstock"),
               ("stock-photo", "a stock photo site"))
AI_NAMES = (("chatgpt image", "ChatGPT"), ("chatgpt_image", "ChatGPT"), ("dall-e", "DALL-E"), ("dall·e", "DALL-E"), ("dall_e", "DALL-E"), ("midjourney", "Midjourney"), ("ideogram", "Ideogram"), ("leonardo_", "Leonardo"),
            ("firefly", "Adobe Firefly"), ("gemini_generated", "Gemini"), ("comfyui", "ComfyUI"), ("stable-diffusion", "Stable Diffusion"), ("stable_diffusion", "Stable Diffusion"), ("thispersondoesnotexist", "This Person Does Not Exist"))
SAVED_FROM = (   # how apps and browsers name the pictures people save
    (r"fb_img_(\d{13})", "The Facebook app gave it this name when it was saved{day}"),
    (r"\d{6,}_\d{10,}_\d{10,}_[a-z]\b", "This is how Facebook and Instagram name their files, so it was downloaded from a page there"),
    (r"(images|download|unnamed)( ?\(\d+\))?$", "This is the name a browser gives to a picture saved from a search or a web page"),
    (r"(screenshot|screen shot|bildschirmfoto|captura|simulator screen)", "It is a screenshot, so a picture of a picture"),
    (r"received_\d{10,}", "It was received in Facebook Messenger"),
    (r"^\d{8,12}_[0-9a-f]{10}(?:_[a-z0-9]{1,2})?$", "This is how Flickr names its files, so it was downloaded from there"),
    (r"^photo_20\d\d-\d\d-\d\d_\d\d-\d\d-\d\d", "This is the name Telegram gives to a picture when it is saved on a computer"),
    (r"^snapchat-\d{6,}", "The Snapchat app gave it this name when it was saved"),
    (r"tumblr_\w{10,}", "This is how Tumblr names its files, so it was saved from a page there"),
    (r"pinterest", "The name is from Pinterest, so it was saved from there"),
    (r"(ssstik|snaptik|tikdownloader|savefrom|snapinsta|instadownloader)", "The name is from a tool for downloading other people's posts"),
)
RELEASED = (   # when phones first went on sale: (pattern for the model name, year, month)
    (r"iphone 8|iphone x\b", 2017, 9), (r"iphone x[rs]", 2018, 9), (r"iphone 11", 2019, 9), (r"iphone se \(2", 2020, 4), (r"iphone 12", 2020, 10), (r"iphone 13", 2021, 9), (r"iphone se \(3", 2022, 3), (r"iphone 14", 2022, 9),
    (r"iphone 15", 2023, 9), (r"iphone 16", 2024, 9), (r"iphone 17|iphone air", 2025, 9), (r"sm-g97", 2019, 3), (r"sm-g98", 2020, 3), (r"sm-g99", 2021, 1), (r"sm-s90", 2022, 2), (r"sm-s91", 2023, 2), (r"sm-s92", 2024, 1), (r"sm-s93", 2025, 2),
    (r"pixel 4", 2019, 10), (r"pixel 5", 2020, 10), (r"pixel 6", 2021, 10), (r"pixel 7", 2022, 10), (r"pixel 8", 2023, 10), (r"pixel 9", 2024, 8), (r"pixel 10", 2025, 8))


def exif_time(stamp):
    try:
        return datetime.strptime(str(stamp or "")[:19].replace("-", ":").replace("T", " "), "%Y:%m:%d %H:%M:%S")
    except ValueError:
        return None


def x_photo(stem):
    """The day a picture was put on X, from the name X gave it, or None. The first letters of the name are a clock."""
    if not re.fullmatch(r"[\w-]{15}(?:[-_](?:large|orig|small|medium))?", stem, re.A):
        return None
    try:
        n = int.from_bytes(base64.urlsafe_b64decode(stem[:15] + "=")[:8], "big")
        day = datetime.fromtimestamp(((n >> 22) + 1288834974657) / 1000, timezone.utc)
    except (binascii.Error, ValueError, OverflowError, OSError):
        return None
    return day if n & 4095 < 40 and 2011 <= day.year and day <= datetime.now(timezone.utc) else None   # the middle of a real one is nearly empty


def owner(meta, claimed):
    """Whose camera or picture it is, when the file says so and it isn't the name they gave."""
    for key, what in (("OwnerName", "The camera is set up for"), ("CameraOwnerName", "The camera is set up for"), ("Artist", "The file names as its maker"), ("By-line", "The file names as its maker"), ("Creator", "The file names as its maker"),
                      ("Copyright", "The file says it is the property of"), ("CopyrightNotice", "The file says it is the property of")):
        who = re.sub(r"(?i)\bcopyright\b|\(c\)|©|\b(19|20)\d\d\b|all rights reserved\.?|photography|photo(s|grapher)?\b", " ", str(meta.get(key) or ""))
        who = " ".join(who.split()).strip(" ,.-:|/")
        if who and len(who.split()) >= 2 and looks_like_name(who) and not (claimed and names_match(who, claimed) is not False):
            return {"level": "info", "tag": "saved", "text": f"{what} {who}" + (f", not {claimed}" if claimed else "") + ". That can be the photographer, a friend, or the person the photo was taken from. Ask who that is"}
    return None


ORIGINALS = (   # the number in a file name leads back to the page the picture is from: (pattern, address, what it is called)
    (r"^\d{6,}_(\d{10,})_\d{10,}_[a-z]\b", "https://www.facebook.com/photo/?fbid={}", "Try the original on Facebook"), (r"^(\d{8,12})_[0-9a-f]{10}(?:_[a-z0-9]{1,2})?$", "https://www.flickr.com/photo.gne?id={}", "See whose photo it is on Flickr"),
    (r"pexels(?:-photo)?-(?:[a-z-]+-)?(\d{4,})", "https://www.pexels.com/photo/{}/", "See the original"), (r"-([A-Za-z0-9_-]{11})-unsplash", "https://unsplash.com/photos/{}", "See the original"), (r"-(\d{5,8})_(?:640|960|1280|1920)$", "https://pixabay.com/photos/id-{}/", "See the original"),
    (r"shutterstock_(\d{6,})", "https://www.shutterstock.com/image-photo/x-{}", "See the original"), (r"adobestock_(\d{6,})", "https://stock.adobe.com/images/x/{}", "See the original"), (r"istock(?:photo)?-(\d{6,})", "https://www.istockphoto.com/photo/x-gm{}", "See the original"),
    (r"gettyimages-(\d{6,})", "https://www.gettyimages.com/detail/photo/x/{}", "See the original"), (r"depositphotos_(\d{6,})", "https://depositphotos.com/{}/", "See the original"))


def original(stem, name):
    """The page a downloaded picture came from, as {"url", "label"}, when its file name has the number of that page in it."""
    for rx, url, label in ORIGINALS:
        m = re.search(rx, os.path.splitext(name)[0] if "unsplash" in rx else stem)
        if m:
            return {"url": url.format(m.group(1)), "label": label}
    return {}


def photo_file(name, meta):
    """What the name and the marks in one picture file say about where it came from, as flags. The second value is the AI maker, if the name gives one."""
    stem, out, posted = os.path.splitext(name)[0].lower(), [], x_photo(os.path.splitext(name)[0])
    stock = next((label for key, label in STOCK_NAMES if key in stem.replace("_", "-") or key in stem), "")
    ai = next((label for key, label in AI_NAMES if key in stem), "")
    origin = original(stem, name)
    if stock:
        out.append({"level": "bad", "tag": "stock", "text": f"The file has a name from {stock}, where anyone can download pictures of models", **origin})
    mark = str(meta.get("SpecialInstructions") or meta.get("Instructions") or "")
    if mark.startswith("FBMD"):
        out.append({"level": "info", "tag": "saved", "text": "Facebook's hidden mark is in the file, so it was downloaded from Facebook or Instagram. If they sent it to you as their own snapshot, ask whose page it was on", **origin})
    elif posted:
        out.append({"level": "info", "tag": "saved", "text": f"The file has a name from X (Twitter), and that name says it was put there on {posted:%Y-%m-%d}. If they sent it to you as their own snapshot, ask which account it was on"})
    elif not stock and not ai:
        for rx, text in SAVED_FROM:
            m = re.search(rx, stem)
            if m:
                day = ""
                if m.groups() and "day" in text:
                    try:
                        day = f" on {datetime.fromtimestamp(int(m.group(1)) / 1000):%Y-%m-%d}"
                    except (ValueError, OverflowError, OSError):
                        pass
                out.append({"level": "info", "tag": "saved", "text": text.format(day=day) + ". Fine if you saved it yourself; if they sent it, it isn't straight from their camera", **origin})
                break
    taken, model = exif_time(meta.get("DateTimeOriginal")), str(meta.get("Model") or "")
    if taken and taken.year >= 1990:
        for rx, year, month in RELEASED:
            if re.search(rx, model, re.I) and taken < datetime(year, month, 1):
                out.append({"level": "warn", "tag": "edited", "text": f"It says it was taken on {taken:%Y-%m-%d} with a {model}, but that phone only went on sale in {year}. The details in the file were changed, or the phone's clock was wrong"})
                break
    return out, ai


def camera_ids(meta):
    """Numbers that belong to one camera or one original file. The same one in two cases means the same source."""
    out = []
    for key, what in (("SerialNumber", "camera"), ("BodySerialNumber", "camera"), ("InternalSerialNumber", "camera"), ("OriginalDocumentID", "original"), ("DocumentID", "original")):
        value = str(meta.get(key) or "").strip()
        if len(re.sub(r"\W", "", value)) >= 8 and len(set(value)) >= 5:   # not 00000000 or a placeholder
            out.append(f"{what}:{value.lower()}")
    return sorted(set(out))


def camera_clock(meta):
    """The offset from UTC the camera was set to, in hours, or None. Phones set it by themselves from the network."""
    m = re.match(r"([+-])(\d{2}):?(\d{2})$", str(meta.get("OffsetTimeOriginal") or meta.get("OffsetTime") or "").strip())
    return (1 if m.group(1) == "+" else -1) * (int(m.group(2)) + int(m.group(3)) / 60) if m else None


def camera_name(meta):
    make, model = str(meta.get("Make") or "").strip(), str(meta.get("Model") or "").strip()
    return model if not make or model.lower().startswith(make.lower()) else f"{make} {model}".strip()


# ---------------------------------------------------------------- chat

MORNING = re.compile(r"(?<!say )(?<!said )(?<!says )(?<!still )(?<!my )(?<!a )(?<!your )(?<!the )\bgood ?morning\b|^\W*gm\W*(?:$|(?:my |to you|babe|baby|beautiful|handsome|dear|love|honey|hun|sweet\w*|darling|gorgeous|sunshine|everyone|all|how|did|hope)\b)|^\W*morning\b(?! (shift|class|meeting|flight))", re.I)
LEFTOVERS = (
    (r"\bas an ai\b(?! (engineer|developer|researcher|artist|expert|consultant|person|trainer|guy|nerd|skeptic|fan|company|student|teacher|specialist|scientist))|\bas a (large )?language model\b|\bi('m| am) (just )?an ai (assistant|language model)\b|\bi can('?t|not) (assist|help) with (that|this) request\b", "words that chatbots say about themselves"),
    (r"^\W*(certainly|sure|of course|absolutely)[!,.] here('?s| is| are) (a|an|your|some|the|\d)\b(?:(?!\b(?:my|photo|picture|pic|screenshot|link|video)\b).){0,60}\b(message|reply|response|version|text|draft|options?)\b(?=\s*(?:[:!]|\n|$|(?:that )?you can|to send|for (?:him|her|them|your match)|based on|with a))|\bhere('?s| is) (a|an|your) (more |revised|rewritten|polished|romantic|casual|natural|improved)[\w ]{0,30}(message|reply|response|version|text)\b", "a chatbot's introduction"),
    (r"[\[{<](?:(?:insert|your|her|his|their|recipient'?s?|first|last)[ _]?)*(name|city|location|age|job|hobby|country)( here)?[\]}>]", "a blank from a template"),
)
VOCATIVE = re.compile(r"(?:^|[.!?]\s+)(?i:hi|hey|hello|hey there|good (?:morning|afternoon|evening|night)|dear|(?:i )?(?:love|miss) you(?: so much)?|thank you|thanks|sorry)[,]? (?i:my (?:dear|love|darling) )?([A-Z][a-z]{2,11})\b(?!['’]s|['’]ll|['’]d| (?:is|was|and|has|had|said|says|will|to|for|from|that|the|at|in|of|won['’]?t|can['’]?t|isn['’]?t|did|didn['’]?t|does|doesn['’]?t|wasn['’]?t|couldn['’]?t|just|never|called|told|came|comes|wants|wanted|got|gets|also|or|with|on|by|would|could|might|may|sends?|asked|asks|loves|likes|thinks|knows|needs)\b)")
NOT_NAMES = {"dear", "love", "angel", "honey", "sunday", "monday", "god", "joy", "hope", "faith", "grace", "christian", "princess", "queen", "king", "star", "rose", "sweet", "may", "april", "june", "august", "summer", "sunny", "destiny", "miss",
             "precious", "darling", "sugar", "baby", "man", "guy", "will", "mark", "jesus", "alexa", "siri", "jude", "mary", "santa", "cortana", "allah", "maria"}
FULL_WIDTH = re.compile(r"[，。！？：；（）「」、～]")
BRITISH = re.compile(r"\b(colou?r|favou?rite|neighbou?rs?|behaviou?r|humou?r|honou?r|mum|mummy|centre|theatre|programme|realis(?:e|ed|ing)|organis(?:e|ed|ing|ation)|apologis(?:e|ed)|recognis(?:e|ed)|cheque|tyres?|grey|jewellery|pyjamas|petrol|lorry|flatmate|whilst)\b", re.I)
AMERICAN_TOO = {"color", "favorite", "neighbor", "neighbors", "behavior", "humor", "honor", "theatre", "grey", "centre"}
AGE = re.compile(r"(?<!when )(?<!after )(?<!since )(?<!before )(?<!if )(?<!until )(?<!till )(?<!like )(?<!once )(?<!wish )(?<!say )(?<!he said )(?<!they said )(?<!he says )(?<!people say )(?<!think )(?<!thinks )(?<!thought )(?<!feel )\bi(?:'?m| am| just turned| turned| will be| turn)\s+(?:now |only |already )?(\d{2})(?:\s*(?:years? old(?! ?er)|yrs? old|y/?o)\b|\s*(?:years?|yrs?)\b(?!\s*(?:in |into|older|younger|sober|clean|married|divorced|widowed|single|of |ahead|behind|with |at |on |from|away|too|late|early|deep|out|past|free|cancer|strong|now))|\s*(?:now|this year|next (?:month|week|year)|and (?:single|divorced|widowed|never))\b|\s*[.!,](?!\s*(?:min|hour|km|mile|m\b))|\s*$)", re.I)
def ages(text):
    """The ages somebody gives for themselves in a message, in English or one of the languages in tongues.py."""
    return [int(n) for rx in (AGE, tongues.AGE) for n in rx.findall(text)]


BORN = re.compile(r"\bi was born (?:in|on)\b[^.\n]{0,24}\b(19[3-9]\d|200[0-8])\b", re.I)
TOLD = (   # (what it is about, pattern)
    ("Age", AGE.pattern + "|" + BORN.pattern + "|" + tongues.AGE.pattern),
    ("Where they live", r"\bi (?:live|stay|am based|reside) in\b[^.!?\n]{2,60}|\bi'?m based in\b[^.!?\n]{2,60}|" + tongues.LIVES),
    ("Where they are from", r"\bi(?:'m| am)? (?:originally )?(?:from|come from)\b(?! (?:work|the (?:shop|gym|store|office)|home))[^.!?\n]{2,60}|\bi (?:grew up|was born|was raised) in\b[^.!?\n]{2,60}|" + tongues.FROM),
    ("Children", r"\bmy (?:only |little |older |younger |oldest |youngest |\d+ |two |three )?(?:son|daughter|kids?|child|children)\b[^.!?\n]{0,60}|\bi (?:have|had|don'?t have|never had|want) (?:no |any |a |one |two |three |\d )?(?:kids?|child|children|sons?|daughters?)\b[^.!?\n]{0,40}"),
    ("Marriage", r"\b(?:i'?m|i am|i was|i have been|been) (?:a )?(?:never married|divorced|widowed|widow|widower|separated|single|married)\b[^.!?\n]{0,50}|\bmy (?:late|ex|former|first)[ -](?:wife|husband)\b[^.!?\n]{0,50}|\bi(?:'ve| have) never been married\b|\b(?:divorced|widowed|widower)\b"),
    ("Brothers and sisters", r"\bi(?:'?m| am) an only child\b|\bmy (?:only |little |older |younger |big |twin )?(?:brother|sister|siblings?)\b[^.!?\n]{0,50}"),
    ("Parents", r"\bmy (?:late )?(?:mother|father|mom|mum|dad|parents)\b[^.!?\n]{0,60}"),
    ("Work", r"\bi (?:work|am working) (?:as|for|at|with|in)\b[^.!?\n]{2,60}|\bmy (?:job|company|boss|contract|office)\b[^.!?\n]{2,60}"),
)
OPPOSITES = (   # things that can't both be true of the same person
    ("an only child", r"\bi(?:'?m| am) an only child\b", "a brother or sister", r"\bmy (?:only |little |older |younger |big |twin )?(?:brother|sister)\b(?!-in-law| in law| in christ| in the lord)"),
    ("no children", r"\bi (?:don'?t have|have no|never had)(?: any)? (?:kids?|children)\b", "a son or daughter", r"\bmy (?:only |little |older |younger |oldest |youngest )?(?:son|daughter)\b(?!-in-law| in law| (?:is|has) (?:an? )?(?:\w+ )?(?:dog|cat|puppy|kitten|retriever|labrador|poodle|husky|four legs|fur))"),
    ("never married", r"(?<!sister )(?<!brother )(?<!mother )(?<!father )(?<!mom )(?<!mum )(?<!dad )(?<!friend )(?<!cousin )(?<!aunt )(?<!uncle )(?<!son )(?<!daughter )(?<!he )(?<!she )(?<!they )(?<!who )(?<!has )(?<!'s )\bnever (?:been )?married\b", "a former husband or wife", r"\bmy (?:late|ex|former|first)[ -](?:wife|husband)\b"),
    ("divorced", r"\bi(?:'?m| am| got| was) divorced\b|\bmy ex[ -](?:wife|husband)\b", "widowed", r"\bmy late (?:wife|husband)\b|\bi(?:'?m| am) (?:a )?(?:widow|widower|widowed)\b"),
)
WEATHER = (("snow", r"\b(?:it'?s|it is|still|been|we have|so much|heavy) (?:snowing|snow)\b(?! ?white)"), ("rain", r"\b(?:it'?s|it is|still|been) (?:raining|pouring)\b|\bheavy rain (?:here|today|now)\b|\brainy (?:day|here|today)\b"),
           ("hot", r"\b(?:it'?s|it is) (?:so |very |really |too )?(?:hot|boiling)(?: here| today| outside| out| now)\b"), ("cold", r"\b(?:it'?s|it is) (?:so |very |really |too )?(?:cold|freezing)(?: here| today| outside| out| now)\b"))
SUN = (("sunset", r"\b(?:watching|enjoying|look at|such a beautiful|beautiful|lovely) (?:the |this |a )?sunset\b|\bthe sun is (?:just |already )?(?:setting|going down)\b"), ("sunrise", r"\b(?:watching|enjoying|beautiful|lovely) (?:the |this |a )?sunrise\b|\bthe sun is (?:just |already )?(?:rising|coming up)\b"),
       ("dark", r"\bit'?s already (?:so |very |pitch )?dark(?: here| outside| out)?\b|\bit'?s (?:pitch )?dark outside\b"), ("bright", r"\bthe sun is (?:shining|out)\b(?! (?:in|on|when|for|from) (?:my|your|me|you|us|we))"))
HOLIDAY = re.compile(r"\b(?:today|it)(?:'s| is) (?:a |our )?(?:public|national|bank) holiday\b|\b(?:public|national|bank) holiday (?:here )?today\b|\btoday is (?:a )?holiday (?:here|in my country)\b", re.I)
QUAKE = re.compile(r"\b(?:we|i|there|here)(?:'ve| have|'s| is| was)? (?:just )?(?:had|felt|been|got|was|is)? ?(?:a |an |another )?(?:big |small |strong |huge |massive |little |real )?(?:earthquake|earth quake|tremors?)\b(?! (?:proof|insurance|drill|relief|victims?|zone|area|survivors?))|\bearthquake (?:just now|right now|here)\b", re.I)
NOT_THIS_MOMENT = re.compile(r"\b(?:earlier|this morning|later|could|would|should|let'?s|we go|after|tonight we|miss|remember|love (?:to|watching)|want to|wish|imagine|with you|you sent|on my|my favou?rite|pictures?|photos?|videos?|song|movie|cinema|theat(?:er|re)|room|tunnel|storm|rain\w*|cloud\w*|heart|soul|life|we had|had|was|when we|one day|someday)\b", re.I)
# A house number, a street and what follows it, as people write them in the US, the UK, Canada and Australia.
STREET = re.compile(r"\b\d{1,6}[A-Za-z]? (?:[NSEW]\.? |North |South |East |West )?(?:[A-Z0-9][\w.'-]*\.? ){1,4}(?:Street|St|Avenue|Ave|Road|Rd|Drive|Dr|Lane|Ln|Boulevard|Blvd|Court|Ct|Way|Place|Pl|Terrace|Parkway|Pkwy|Highway|Hwy|Circle|Cir)\b\.?[^\n!?]{0,60}")
NOT_NOW = re.compile(r"\b(?:yesterday|tomorrow|last (?:night|week|year)|when i|used to|will be|going to|if it|your (?:side|end|place|city)|there\?|is it)\b|\?", re.I)


# ---- parcels and flights

CARGO = re.compile(r"\b(parcel|package|track\w*|ship\w*|deliver\w*|courier|consignment|customs|box|mail(?:ed)?|sent you|containers?|way ?bills?|awb|freight)\b", re.I)
UPS, POST, USPS = re.compile(r"\b1Z[0-9A-Z]{16}\b", re.I), re.compile(r"\b([A-Z]{2})(\d{8})(\d)([A-Z]{2})\b"), re.compile(r"(?<!\d)9[1-5]\d{2}(?:[ -]?\d{4}){4}[ -]?\d{2}(?!\d)")
AIRLINES = set("AA DL UA WN B6 AS NK F9 HA G4 SY MX AC WS PD TS F8 AM Y4 VB CM AV LA AR G3 AD JA BA VS LH AF KL EI IB VY UX I2 TP AZ LX OS SN SK AY DY D8 FR U2 W6 W9 LS BY X3 DE EW LO OK RO BT PS SU S7 U6 TK PC XQ JU OU A3 LG FI WK HV TO"
               " EK QR EY FZ G9 WY GF KU SV XY RJ ME LY IZ MS AT TU AH ET KQ SA FA WB TC DT W3 P4 QI AW VK AI IX 6E SG QP UK PK PA PF UL BG BS 8M SQ TR CX UO HX KA MH AK D7 OD TG FD PG VZ VN VJ QH GA QZ ID JT PR 5J Z2 CA MU CZ HU ZH MF 3U 9C HO FM CI BR IT JL NH MM GK KE OZ 7C LJ TW BX ZE QF VA JQ NZ FJ SB PX MK MD UU HM".split())
FLIGHT = re.compile(r"\b([A-Z]{2}|[A-Z]\d|\d[A-Z])[ -]?(\d{2,4})\b(?!\s?(?:st|nd|rd|th|[ap]\.?m|%|min|hour|hrs?|days?|weeks?|months?|years?|km|miles|usd|dollars|euros?|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\b|\s?(?:january|february|march|april|june|july|august|september|october|november|december)\b)", re.I)
FLYING = re.compile(r"\b(flight|fly(?:ing)?|boarding|plane|airport|gate|landed|landing|departure|layover)\b", re.I)


AIR_WAYBILL, WAYBILL = re.compile(r"(?<![\d-])(\d{3})[- ](\d{4}) ?(\d{3})(\d)(?![\d-])"), re.compile(r"\b(?:air ?way ?bills?|awb|way ?bills?|air ?(?:freight|cargo))\b", re.I)
AIR_FREIGHT = {"001": "American Airlines", "006": "Delta", "014": "Air Canada", "016": "United Airlines", "020": "Lufthansa", "023": "FedEx", "045": "LATAM", "057": "Air France", "065": "Saudia", "071": "Ethiopian Airlines", "074": "KLM", "077": "EgyptAir",
               "083": "South African Airways", "098": "Air India", "112": "China Eastern", "117": "SAS", "125": "British Airways", "131": "Japan Airlines", "157": "Qatar Airways", "160": "Cathay Pacific", "172": "Cargolux", "176": "Emirates",
               "180": "Korean Air", "205": "ANA", "217": "Thai Airways", "232": "Malaysia Airlines", "235": "Turkish Airlines", "297": "China Airlines", "406": "UPS", "607": "Etihad", "618": "Singapore Airlines", "695": "EVA Air", "706": "Kenya Airways",
               "724": "Swiss", "784": "China Southern", "988": "Asiana", "999": "Air China"}
CONTAINER = re.compile(r"\b([A-Z]{3}[UJZ])[ -]?(\d{6})[ -]?(\d)\b")
IMO = re.compile(r"\bIMO(?: ?(?:number|no\.?|nr\.?|#))?(?: is)?[ :#.-]{0,3}(\d{7})(?!\d)", re.I)
LETTERS = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", (n for n in range(10, 39) if n % 11)))   # what the letters of a container number count for


def tracking(text):
    """[(number, who it belongs to, whether the last digit fits, country)] for the parcel numbers in a text. A made-up number nearly always has a wrong last digit."""
    out = []
    for m in UPS.finditer(text):
        n = m.group(0).upper()
        values = [int(c) if c.isdigit() else (ord(c) - 63) % 10 for c in n[2:]]
        out.append((n, "UPS", str((10 - (sum(values[0:15:2]) + 2 * sum(values[1:15:2])) % 10) % 10) == n[-1], ""))
    for m in USPS.finditer(text):
        n = re.sub(r"\D", "", m.group(0))
        out.append((n, "the US Postal Service", (10 - sum(int(c) * (3 if i % 2 == 0 else 1) for i, c in enumerate(reversed(n[:-1]))) % 10) % 10 == int(n[-1]), "US"))
    for m in POST.finditer(text):
        s = 11 - sum(int(c) * w for c, w in zip(m.group(2), (8, 6, 4, 2, 3, 5, 9, 7))) % 11
        country = country_name(m.group(4))
        if country and country != m.group(4):
            out.append((m.group(0), f"the post office of {the_country(m.group(4))}", {10: 0, 11: 5}.get(s, s) == int(m.group(3)), m.group(4)))
    for m in AIR_WAYBILL.finditer(text) if WAYBILL.search(text) else ():
        out.append((f"{m.group(1)}-{m.group(2)}{m.group(3)}{m.group(4)}", f"the air freight of {AIR_FREIGHT[m.group(1)]}" if m.group(1) in AIR_FREIGHT else "air freight", int(m.group(2) + m.group(3)) % 7 == int(m.group(4)), ""))
    for m in CONTAINER.finditer(text):
        total = sum((LETTERS[c] if c.isalpha() else int(c)) << i for i, c in enumerate(m.group(1) + m.group(2)))
        out.append((m.group(1) + m.group(2) + m.group(3), "a shipping container", total % 11 % 10 == int(m.group(3)), ""))
    return out


def parcels(theirs):
    out = []
    for i, m in theirs:
        if not CARGO.search(m["text"]):
            continue
        for number, who, fits, _ in tracking(m["text"]):
            if any(number in s["text"] for s in out):
                continue
            kind = "container" if who == "a shipping container" else "parcel"
            form = f"a real one of {who}" if "freight" in who or kind == "container" else f"the numbers of {who}"
            out.append({"level": "info", "text": f"They sent the {kind} number {number} ({when(m, i)}). It has the form of {form}. Look it up on the carrier's own site, not through a link they send"} if fits else
                       {"level": "warn", "tag": "story", "n": i + 1, "short": f"Sends a {kind} number that can't be real", "text": f"The {kind} number {number} ({when(m, i)}) looks like {'the number' if 'freight' in who or kind == 'container' else 'one'} of {who}, but it can't be real: the last digit doesn't fit the others. Made-up parcels are used to ask for customs or delivery fees. A typing mistake does the same"})
    return out[:4]


def ship_numbers(theirs):
    """Every big ship has a number for life, whose last digit is worked out from the others."""
    out = {}
    for i, m in theirs:
        for d in IMO.findall(m["text"]) if AT_SEA.search(m["text"]) else ():
            if sum(int(c) * w for c, w in zip(d, range(7, 1, -1))) % 10 == int(d[6]):
                out.setdefault(d, {"level": "info", "text": f"They sent the ship number IMO {d} ({when(m, i)}). It has the form of a real one. vesselfinder.com shows which ship it belongs to and where it is"})
            else:
                out.setdefault(d, {"level": "warn", "tag": "story", "n": i + 1, "short": "Gives a ship number that can't be real", "text": f"The ship number IMO {d} ({when(m, i)}) can't be real: the last digit doesn't fit the others. Someone who works on a ship has it on their papers. A typing mistake does the same"})
    return list(out.values())[:2]


# "vessel" alone is not enough: "the vessel I'll join" and "I joined the vessel Monday" name nothing.
SHIP = re.compile(r"\b(?:(?:M/?V|M/T)\s+(?!Agusta)|(?:vessel|ship|tanker|boat|rig|(?:oil|gas|drilling|production) platform)(?:'s name)?(?: is)?(?: called| named)\s+|(?:aboard|on board|on) the (?:M/?V|vessel|ship|tanker)\s+)[\"'“]?((?:[A-Z][A-Za-z0-9-]+)(?: [A-Z][A-Za-z0-9-]+){0,3})")
MSC = re.compile(r"\b(MSC(?: [A-Z][A-Za-z-]+){1,2})\b")
AT_SEA = re.compile(r"\b(?:vessel|ship|container|captain|crew|sail\w*|on board|aboard|port|deck|voyage)\b", re.I)


def ships(theirs, stamp):
    """Ships and rigs they named, for enrich.py to look up."""
    found = {}
    for i, m in theirs:
        text = m["text"][:3000]
        line = [n for n in MSC.findall(text) if n.split()[1] not in ("Cruises", "Cruise", "Shipping", "Mediterranean", "Degree", "Economics", "Finance", "Science", "Student", "Programme", "Program")] if AT_SEA.search(text) else []
        for name in SHIP.findall(text) + line:
            if len(name) >= 4 and name.lower() not in ("captain", "company", "there", "here", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"):
                found.setdefault(name.upper(), {"value": name, "at": stamp(m), "n": i + 1, "when": when(m, i)})
    return list(found.values())[:3]


PAYEE = re.compile(r"((?i:\b(?:account (?:holder|name)|name on (?:the )?account|beneficiary(?: name)?|recipient(?:'?s)? name|receiver(?:'?s)? name|in the name of|payable to)))(?i:[ :.-]|is|name){1,8}([A-Z][a-zA-Z'-]+(?: [A-Z][a-zA-Z.'-]*){1,3})")
PAYING = re.compile(r"\b(?:bank|routing|iban|swift|zelle|sort code|account (?:number|no)|wire|deposit|western union|money ?gram|ria|transfer|che(?:ck|que)|send (?:it|the money|the funds))\b|\b\d{8,}\b", re.I)
NO_PERSON = re.compile(r"\b(?:Jesus|God|Christ|Lord|Allah|Love|Holy|Father|Bank|Ltd|Limited|Inc|LLC|Company|Corp|Hospital|Clinic|Church|University|College|School|Court|Services?|Group|Foundation|Cross|Trust|Steam|Customs|Department|Agency|Insurance|Mister|The|Big|Little|Global|Coinbase|Binance|Kraken|Exchange|Capital|Trading|Invest\w*|International|Enterprises?|Ventures|Store|Shop|Holdings?|Solutions|Express|Zelle|Paypal|PayPal)\b")


def payees(theirs, senders, stamp):
    """People whose account the money should go to. Only where the message is about paying, and never the user's own name."""
    found, mine = {}, [s for s in senders]
    for i, m in theirs:
        text = m["text"][:3000]
        for how, name in PAYEE.findall(text) if PAYING.search(text) else []:
            name = name.strip(" .'-")
            if how.lower() == "in the name of" and not re.search(r"\d{6,}|\bIBAN\b", text):   # people also say that of a house, or of their late wife's account
                continue
            if looks_like_name(name) and not NO_PERSON.search(name) and not any(names_match(name, s) is True for s in mine if s != m["sender"]):
                found.setdefault(name, {"value": name, "at": stamp(m), "n": i + 1})
    return list(found.values())[:10]


def flights(theirs, stamp):
    """Flight numbers they named, for enrich.py to look up."""
    found = {}
    for i, m in theirs:
        if FLYING.search(m["text"]) and len(m["text"]) < 1500:
            for a, n in FLIGHT.findall(m["text"]):
                if a in AIRLINES and not re.fullmatch(r"A[23]\d\d", a + n) and not re.search(rf"[$€£]\s?{n}\b", m["text"]):
                    found.setdefault(f"{a}{int(n)}", {"value": f"{a}{int(n)}", "at": stamp(m), "n": i + 1, "when": when(m, i)})
    return list(found.values())[:5]


# ---- the time where they are

CLOCK_HERE = re.compile(r"\b(?:it'?s|it is|its)\s+(?:already |now |just |almost |about |around |only |past )?(\d{1,2})(?:[:.](\d{2}))?\s?([ap])\.?m\b\.?\s*(?:over |right |now )*(?:here|where i am|at my (?:end|side|place)|my time)\b"
                        r"|\b(?:here (?:it'?s|it is)|(?:my|local) time(?: here)?(?: is|:)?)\s*(?:already |now |just |about |around )?(\d{1,2})(?:[:.](\d{2}))?\s?([ap])\.?m\b|\b(?:it'?s|it is|its)\s+(?:already |now |just |almost |past )?(midnight|noon|midday)\s+(?:over |right |now )*here\b", re.I)


def clock_statements(theirs, their_tz, my_tz):
    """[(hours from UTC, the same where they say they live, their words, day, time there, number of the message)] for every "it's 10 pm here"."""
    seen = []
    for i, m in theirs:
        hit = CLOCK_HERE.search(m["text"]) if m["at"] and len(m["text"]) < 400 else None
        if not hit or re.match(r"\W*(?:every|when|whenever|by the time|on (?:weekdays|weekends|\w+days)|in (?:the )?(?:winter|summer)|that i)\b", m["text"][hit.end():], re.I) or re.search(r"\b(?:when(?:ever)?|if|until|till|once|by the time|before|after|unless|say|imagine|since)\b[^.!?]{0,12}$", m["text"][:hit.start()], re.I) or re.search(r"\b(?:in|from|at|to) (?!the )[A-Z][a-z]+", m["text"]):
            continue   # "call me when it's 8 pm here" is not about now, and "it's 7 pm here in London" names the place itself
        h, mm, half = (hit.group(1), hit.group(2), hit.group(3)) if hit.group(1) else (hit.group(4), hit.group(5), hit.group(6))
        if hit.group(7):
            hour = 0.0 if hit.group(7).lower() == "midnight" else 12.0
        elif 1 <= int(h) <= 12 and int(mm or 0) < 60:
            hour = int(h) % 12 + (12 if half.lower() == "p" else 0) + int(mm or 0) / 60
        else:
            continue
        here = m["at"].replace(tzinfo=my_tz)
        utc = here.utctimetuple().tm_hour + here.minute / 60
        off = (hour - utc + 12) % 24 - 12
        off = round(off * 2) / 2 if (hit.group(2) or hit.group(5)) else round(off + 0.2)   # "it's 6 pm" is mostly said a little after six
        claimed = here.astimezone(their_tz).utcoffset().total_seconds() / 3600 if their_tz else None
        seen.append((off, claimed, quote(m["text"], hit, 20), when(m, i), here.astimezone(their_tz) if their_tz else None, i + 1))
    return seen


def clock_here(theirs, their_tz, my_tz, country=""):
    """What "it's 10 pm here" says about their time zone. A direct statement, so two that agree are enough."""
    seen = clock_statements(theirs, their_tz, my_tz)
    if not seen:
        return []
    apart = [s for s in seen if s[1] is not None and abs((s[0] - s[1] + 12) % 24 - 12) >= 2]
    off, claimed, text, day, there, place = (apart or seen)[0]
    zone = f"UTC{'+' if off >= 0 else '−'}{abs(off):g}"
    if claimed is None:
        return [{"level": "info", "text": f"They wrote \"{text}\" ({day}). That puts them in a time zone around {zone}"}]
    if not apart:
        return [{"level": "info", "text": f"They wrote \"{text}\" ({day}), which fits the time where they say they live"}]
    if len(apart) * 2 <= len(seen) and len(seen) > 2:
        return [{"level": "info", "text": f"{len(seen) - len(apart)} of the {len(seen)} times they said what time it was, it fits where they say they live. On {day} they wrote \"{text}\", which fits a place around {zone}. A trip explains that"}]
    if (land := land_with_clock(off, [c for c in lands(theirs) if c != country], there)):
        return [{"level": "info", "text": f"They wrote \"{text}\" ({day}), when it was {there:%H:%M} where they say they live. That fits {the_country(land)}, which they wrote about too"}]
    return [{"level": "bad" if len(apart) >= 2 else "warn", "tag": "hours", "n": place, "short": f"Writes \"{text}\" when it's {there:%H:%M} where they say they live", "text": f"They wrote \"{text}\" ({day}), when it was {there:%H:%M} where they say they live. That fits a place around {zone}" + (f". It happened {len(apart)} times" if len(apart) > 1 else ". A trip, a joke or a typing mistake explains one of these")}]


# ---- money of another country

MONEY_OF = (("NG", r"₦\s?\d|(?<![\d,.])\d[\d,.]{0,20}\s?(?:k )?naira\b", "naira"), ("GH", r"gh[₵c]\s?\d|(?<![\d,.])\d[\d,.]{0,20}\s?cedis?\b", "cedi"), ("MY", r"(?<!in )(?<!at )(?<!to )(?:\brm\d{2}|(?-i:\bRM \d{2}))|(?<![\d,.])\d[\d,.]{0,20}\s?ringgit\b", "ringgit"), ("PH", r"₱\s?\d|\bphp\s?\d", "Philippine pesos"), ("ZA", r"(?<![\d,.])\d[\d,.]{0,20}\s?rands?\b(?! (?:paul|report|corp\w*|study|studies))", "rand"),
            ("IN", r"₹\s?\d|(?<![\d,.])\d[\d,.]{0,20}\s?rupees\b", "rupees"), ("KE", r"\bksh\.?\s?\d", "Kenyan shillings"), ("CI", r"\bf?cfa\s?\d|(?<![\d,.])\d[\d,.]{0,20}\s?f?cfa\b", "CFA francs"), ("CN", r"(?<![\d,.])\d[\d,.]{0,20}\s?(?:rmb|yuan)\b", "yuan"), ("TR", r"₺\s?\d|(?<![\d,.])\d[\d,.]{0,20}\s?(?:turkish )?lira\b", "lira"),
            ("TH", r"฿\s?\d|(?<![\d,.])\d[\d,.]{0,20}\s?baht\b", "baht"), ("AE", r"\baed\s?\d|(?<![\d,.])\d[\d,.]{0,20}\s?dirhams?\b", "dirhams"), ("GB", r"£\s?\d|(?<![\d,.])\d[\d,.]{0,20}\s?quid\b", "pounds"), ("EU", r"€\s?\d|(?<![\d,.])\d[\d,.]{0,20}\s?euros?\b", "euros"))


# Ways to pay that belong to certain countries: (countries, others where it exists or the word means something else, pattern, name).
SERVICES = (
    ("NG", "EG PK", r"\bopay\b", "OPay"), ("NG GH", "TZ BD", r"\bpalmpay\b", "PalmPay"), ("NG", "GB", r"\bkuda(?: bank)?\b", "Kuda"), ("NG", "GB KE", r"\bmoniepoint\b", "Moniepoint"),
    ("NG GH", "GB GM SL LR CI KE UG RW TZ AE", r"\b(?:gt ?bank|guaranty trust bank|zenith bank)\b", ""), ("NG", "GB GH", r"\b(?:first bank of nigeria|access bank plc|fidelity bank nigeria|union bank of nigeria|fcmb)\b", ""),
    ("KE TZ MZ CD LS GH EG ET", "RO AL IN ZA UG RW", r"\bm-?pesa\b", "M-Pesa"), ("GH EG", "QA", r"\bvodafone cash\b", "Vodafone Cash"), ("GH", "", r"\b(?:telecel cash|airteltigo money)\b", ""),
    ("GH UG CI CM RW BJ ZM NG ZA CG GN GW LR SZ SS", "SD", r"\bmtn (?:momo|mobile money)\b", "MTN Mobile Money"), ("CI SN ML CM BF MA GN SL LR MG CD CF BW EG JO GW", "TN NE MU KE FR RO", r"\borange money\b", "Orange Money"),
    ("PH", "", r"\b(?:g-?cash|pay ?maya|palawan (?:express|pawnshop)|cebuana lhuillier)\b", ""), ("IN", "AE SG NP", r"\b(?:paytm|phone ?pe|bhim upi|upi id)\b|(?<![\w.@-])[\w.-]{3,40}@(?:ok(?:axis|hdfcbank|icici|sbi)|ybl|paytm|upi|apl|ibl|axl)\b(?![.-]?\w)", ""),
    ("PK", "", r"\b(?:easy ?paisa|jazz ?cash)\b", ""), ("BD", "", r"\b(?:bkash|nagad)\b", ""), ("ID", "SG VN TH PH CZ SK", r"\bgo-?pay\b", "GoPay"), ("MY", "SG", r"\btouch ?['n]+ ?go (?:e-?wallet|account|card)\b", "Touch 'n Go"),
    ("TH", "KH MM VN PH ID SG", r"\b(?:prompt ?pay|true ?money(?= (?:wallet|account)))\b", ""), ("ZA", "", r"\bcapitec\b", "Capitec"), ("RU", "KZ BY UA AT DE CZ HU HR SI BA RS CH TR IN", r"\b(?:sber(?:bank)?|yoomoney|tinkoff)\b", ""), ("UA", "DE AT CH LV LI LU IT PT", r"\b(?:privat ?bank|privat24|monobank)\b", ""),
    ("KZ", "", r"\bkaspi\b", "Kaspi"), ("TR", "", r"\bpapara\b", "Papara"), ("TR", "DE NL GB BG GR BA RS ME XK GE AZ UZ KZ RU IQ BH SA", r"\bziraat\b", "Ziraat"), ("BR", "", r"\bchave pix\b|\bpix key\b", "Pix"), ("MX", "CO CL PE BR", r"\boxxo\b", "OXXO"))
# Naming one is not the point. It counts when money should go there. Problems with the usual way to pay ("my bank don't work, so ...") are the common excuse, so only the part of the
# sentence around the service is read.
CLAUSE = re.compile(r"[.!?\n;:,]|\b(?:so|but|because|cos|then|please|pls|plz|kindly|instead)\b", re.I)
SENDING = r"(?:send|transfer|deposit|wire|forward|remit|put|load|drop|pay|top ?up|sending|paying)"
SOMEBODY_SENDS = re.compile(rf"\b(?:i|we|they|he|she|people|everybody|everyone|who|my \w+)(?:'ve|'d|'ll| have| will| can| could| used to| always| usually| often| sometimes| just| still| also){{0,2}} (?:(?:need|have|had|want|going|got|trying|about|able) to |gonna |gotta )?(?:{SENDING}|sent|paid|sends|pays|use|uses|used|bought|got|had)\b", re.I)


def asks_with(text, hit):
    """2 when a message asks for money through this service, 1 when they say that they have an account there, 0 for everything else."""
    before, after = CLAUSE.split(text[max(0, hit.start() - 160):hit.start()])[-1], CLAUSE.split(text[hit.end():hit.end() + 90])[0]
    begging = re.search(r"(?:please|pls|plz|kindly)\W*$", text[max(0, hit.start() - len(before) - 9):hit.start() - len(before)] or "", re.I)
    number = re.match(r"(?:\W|account|acct|number|no\b|is|to|at|on){0,8}(?:\+?\d[\d -]{6,}\d)", text[hit.end():hit.end() + 60], re.I)
    if re.match(r"\s*(?:if|when|whenever) (?:you|we)\b", after, re.I):   # advice for a trip
        return 0
    if re.search(r"(?<!not a )(?<!no )(?<!not )\bscam", text, re.I) or re.search(r"\b(?:wants?|wanted|asks?|asked|asking|makes?|made|told|needs?|needed|lets?) me (?:to )?(?:\w+ ){0,6}$", before, re.I):   # somebody else asks them
        return 0
    if re.search(r"\b(?:can|could|do) (?:you|i|we|people)\b", before, re.I) and re.match(r"\s*(?:in|at|abroad|outside|from|over there|there)\b", after, re.I):   # "can you use GCash in the US?"
        return 0
    rest = text[hit.end():hit.end() + 110]
    if re.search(r"\b(?:pay|send|transfer|deposit|forward|put)\b(?:(?!\bif\b)[^.!?\n]){0,25}\b(?:there|through (?:it|that)|with (?:it|that)|in it)\b", rest, re.I) and not re.search(r"\b(?:i|we|they|he|she|don'?t|never|used to) (?:\w+ )?(?:pay|send|transfer|deposit|put)\b", rest, re.I) or re.match(r"\s+(?:it|that|the money|\d+)\s+(?:to|over to) (?:me|my|him|her)\b", rest, re.I) \
            or re.search(r"\bmake the (?:transfer|payment|deposit)\b", rest, re.I):
        return 2
    if "@" in hit.group(0) or number and not re.search(r"\b(?:mom|mum|mother|brother|sister|friend)'?s\s*$", before, re.I):
        return 2
    if re.match(r"\s+me\b", after, re.I) or begging and re.match(r"\s+(?:[$\u20b1\u20a6\u20ac\u00a3]\s?)?\d{2,}", after):   # gcash me 50, pls gcash 500
        return 2
    if re.search(r"\b(?:never|don'?t|do not|not|used to|grew up|years? ago)\b", before, re.I) or re.search(r"\b(?:documentary|scam\w*|refused|works? (?:at|for))\b", before + after, re.I):
        return 0
    if re.search(r"\b(?:i will|i'?ll|let me|i have|i'?ve) (?:send|sent|give|given) you (?:my|the|his|her)\b[^,]*$", before, re.I):
        return 2
    if not SOMEBODY_SENDS.search(before):
        there = r"\b(?:my|this|his|her|agent'?s?|me|it|money|funds|rest|balance|payment|\d{2,})\b"
        if begging and re.search(rf"\b{SENDING}\b", before, re.I) or re.match(r"\W*(?:use|try)\s*$", before, re.I) or re.search(r"\bmake (?:the |a |your )?payment\b", before, re.I):
            return 2
        if re.search(r"\b(?:send|transfer|deposit|wire|forward|remit|load|sending)\b", before, re.I) or re.search(rf"\b{SENDING}\b", before, re.I) and re.search(there, before, re.I) or re.search(r"\buse (?:my|this|his|her|the agent'?s?)\b[^,]*$", before, re.I) \
                or re.search(r"\b(?:can|could|will) (?:you|u) (?:do|use)\s*$", before, re.I) or re.search(r"\b(?:you|u) can (?:do|use)\s*$", before, re.I) and re.match(r"\s*\?", text[hit.end():]) or re.search(r"\b(?:can|could|will) (?:you|u) (?:download|get|install|open)\s*$", before, re.I) and re.search(r"\bsend\b", after, re.I):
            return 2
    owns = re.search(r"\bi (?:(?:only |just |also )?(?:use|accept|prefer|have an?|opened an?)|(?:only|just) have)\s*$", before, re.I) or re.search(r"\bmy\s*$", before, re.I) and re.match(r"\s*(?:account|acct|number|wallet|id|tag)\b", after, re.I)
    return 1 if owns else 0


def local_services(theirs, country):
    """Ways to pay in countries they never said they live in, when they ask for money that way or say the account is theirs."""
    if not country:
        return []
    found = []
    for codes, silent, rx, name in SERVICES:
        if country in (codes + " " + silent).split():
            continue
        for i, m in theirs:
            for h in re.finditer(rx, m["text"][:3000], re.I):
                asks = asks_with(m["text"], h)
                if not asks or asks == 1 and name == "OXXO":   # a shop, nobody has an account there
                    continue
                where, more = [the_country(c) for c in codes.split()], ""
                if len(where) > 3:
                    where, more = where[:3], f" and {len(where) - 3} other countries"
                places = (", ".join(where) + more) if more else where[0] if len(where) == 1 else ", ".join(where[:-1]) + " and " + where[-1]
                shown = name or (h.group(0).title() if h.group(0).islower() and "@" not in h.group(0) else h.group(0))
                said = f"(\"{quote(m['text'], h, 30)}\", {when(m, i)}). That is used in {places}, though they say they live in {the_country(country)}"
                found.append((-asks, {"level": "warn" if asks == 2 else "info", "tag": "place", "text": f"They wrote about paying {'to' if '@' in h.group(0) else 'with'} {shown} {said}. Ask whose account it is" if asks == 2 else
                                      f"They have an account at {shown} {said}. People who lived there or have family there often keep one. If they never mentioned that, ask", **({"land": codes, "via": shown} if " " not in codes else {})}))
    return [x for _, x in sorted(found, key=lambda f: f[0])[:1]]


# ---- what must not end up in the results: card numbers, their codes, passwords

_GAP = r"[ \t\u00a0\u202f\u200b./–—_,|:·*-]{0,3}\n?"
CARD = re.compile(rf"(?<!\d)(?<!\d{{3}}[ .-])(?:\d{{4}}(?:{_GAP}\d{{4}}){{3}}(?:{_GAP}\d{{3}}(?!\d))?|3\d{{3}}{_GAP}(?:\d{{6}}{_GAP}\d{{4,5}}|\d{{4}}{_GAP}\d{{4}}{_GAP}\d{{3}})|\d{{18}})(?!\d)")
CARD_TALK = re.compile(r"\b(?:card|visa|master ?card|amex|debit|credit|prepaid|deposit|top ?up|transfer|send|pay|load|cvv|cvc|expir\w*|exp)\b", re.I)
NO_CARD = re.compile(r"\b(?:track\w*|parcel|shipment|waybill|package|courier|order|reference|ref|imei|serial)\b", re.I)
AFTER_CARD = re.compile(r"(?:\s+[A-Z][A-Za-z.'-]+){0,3}[\s,;|/]*(?:(?:(?i:exp\w*|valid (?:thru|until|till|to)|good thru))?[\s:.]*(?:0[1-9]|1[0-2])\s?[/.|-]?\s?(?:20)?[23]\d\b)?[\s,;|/]*(?:(?i:cvv2?|cvc2?|security code|code|pin)\W{0,3}(?:is\s)?\s*)?(?<!\d)(?:\d{3,4}\b(?!\s?\d\d\*))?")
CARD_CODE = re.compile(r"\b(cvv2?|cvc2?|(?:cid|csc)(?=\W{0,3}(?:is\b|code\b|number\b|[:=]))|card code|security (?:code|number)|(?:three|3) digits(?: (?:on|at|from) the back)?|(?:code|number) (?:on|at) the back|(?:card|atm) pin|clave(?= (?:es|de la tarjeta)\b(?!\s\S*[a-z]\S*\d))|pin(?: ?code| number)?(?=\D{0,30}\d{4}(?!\d)))((?: (?:for|of|to|on|de|della|del|da|der) (?:the |my |this |la |mi |minha |meine[rn]? )?(?!map\b|board\b|wall\b)\w+)?\W{0,3}(?:(?:is|are|its|it's|number|code|no|the|è|é|es|est|ist|lautet)(?!\w)\W{0,3}){0,2})(\d{3,6})\b(?!-\d)", re.I)
PASSWORD = re.compile(r"\b(pass ?(?:word|code|phrase)|(?<!boarding )(?<!mountain )(?<!ski )(?<!bus )(?<!day )(?<!guest )(?<!season )(?<!vip )(?<!hall )(?<!free )(?<!train )(?<!travel )(?<!will )(?<!can )(?<!to )(?<!the )pass|pwd|passwd|pw|passwort|kennwort|contrase[ñn]a|clave|mot de passe|mdp|senha|wachtwoord)((?: (?:to|for|of|do|da|del|della|de la|de|du|vom|van)(?: [\w'-]+){1,4}?\s*(?:\b(?:is|was|es|est|ist)\b|(?<!\w)[èé](?!\w)|=|:)\s*|\s*(?:(?<!\w)(?:is|was|ist|lautet|es|est|c'est|c’est|é|è)(?!\w):?|=|:|\s-\s)\s*|['’]s\s+|\s+)[\"'“]?)([^\s\"'”]{4,60})", re.I)
NO_PASSWORD = set("""wrong correct right incorrect expired still easy hard long short weak strong needed required invalid changed same different saved secret private safe lost gone forgotten that this what here there your something always never very also just only
    being case important hacked with about because stolen compromised reset attached below above simple complicated under written first last mine ours theirs known unknown protected stored sent coming okay fine good better stupid incorrecta correcta falsch richtig""".split())
SSN = re.compile(r"(?<![\d-])\d{3}[-–]\d{2}[-–](\d{4})(?![\d-])")
SSN_SAID = re.compile(r"\b(ssn|ss ?(?:#|no\b|number)|social(?: security)?(?: number| no\b| card)?)(\D{0,20})\d{3}[ .–-]?\d{2}[ .–-]?(\d{4})(?!\d)", re.I)
WEB = re.compile(r"\bhttps?://\S+|(?<![\w@.-])(?:[a-z0-9-]{1,63}\.)+[a-z]{2,24}(?:/\S*)?", re.I)


def card_numbers(text):
    """[(start, end, digits)] of the bank card numbers in a text: the right first digit, the right length and a last digit that fits the others."""
    text = text if text.isascii() else "".join(str(unicodedata.digit(c)) if c.isdigit() and not c.isascii() else c for c in text)
    out, pos, base = [], 0, 0
    while (hit := CARD.search(text[base:], pos)):
        whole = re.sub(r"\D", "", hit.group(0))
        pos = hit.end()
        for n in dict.fromkeys((len(whole), 16)):   # sixteen digits and the three of the code behind them look like nineteen
            d = whole[:n]
            if len(d) == n and re.match(r"3[47]\d{13}$|3[0689]\d{12}$|(?:[456]\d|2[2-7]|35)\d{14}$|(?:5[06-8]|6\d)\d{16,17}$", d) and len(set(d)) > 2 and sum(int(c) if k % 2 == 0 else sum(divmod(2 * int(c), 10)) for k, c in enumerate(reversed(d))) % 10 == 0:
                start = base + hit.start()
                end = start + next(p for p in range(len(hit.group(0)) + 1) if sum(ch.isdigit() for ch in hit.group(0)[:p]) == n)
                if not re.search(r"\b[A-Z]{2}\d\d[ -]?(?:[A-Z0-9]{4}[ -]?)*$", text[:start]):   # a piece of an IBAN
                    out.append((start, end, d))
                    base, pos = end, 0   # the next one can stand right behind it
                break
    return out


def masked(d):
    return f"{d[:4]} {d[4:6]}** **** {d[-4:]}"


def is_card(text, start, end):
    """A number of the right form is a card's, unless it is about a parcel or an order."""
    return not NO_CARD.search(text) or bool(CARD_TALK.search(text[max(0, start - 60):end + 40])) or bool(re.match(r"\s*(?:0[1-9]|1[0-2])\s?/\s?\d\d\b", text[end:]))


def hide(text):
    """The same text without what somebody could take money with. The eight first digits of a card say which bank it is from, so cards() reads them before this. Links stay whole, or they
    couldn't be checked any more: only a password that is passed on in one is taken out."""
    text, out, at = _dotted(text), [], 0
    for link in WEB.finditer(text):
        out += [_hide(text[at:link.start()]), re.sub(r"(?i)([?&](?:password|passwd|pwd|pass|token)=)[^&\s]+", r"\1•••", link.group(0))]
        at = link.end()
    return "".join(out) + _hide(text[at:])


def _dotted(text):
    """Passwords with a dot in them, which look like a link: "my password is sunny.day22"."""
    links = [m.span() for m in WEB.finditer(text) if re.match(r"https?:|www\.", m.group(0), re.I) or "/" in m.group(0)]

    def secret(m):
        value = m.group(3).rstrip(".,!?;:)")
        if not re.search(r"[.@]", value) or re.search(r"@[\w-]+\.[a-z]{2,}$", value) or "/" in value or any(a <= m.start(3) < b for a, b in links) or not re.search(r"\b(?:is|was|ist|es|est|lautet)\b|(?<!\w)[éè](?!\w)|c['’]est|[=:]", m.group(2)) and not re.search(r"\d", value) or re.fullmatch(r"(?:[a-z0-9-]+\.)+(?:com|net|org|io|co|app|me|info|de|fr|es|it|nl|uk|br|xyz|site|online)", value) or re.fullmatch(r"[\d.]+", value):
            return m.group(0)
        return m.group(1) + m.group(2) + "•••"
    text = re.sub(r"(?i)\b(private key\W{0,3}(?:is|:)?\W{0,3})(?:[5KL][1-9A-HJ-NP-Za-km-z]{50,51}|(?:0x)?[0-9a-f]{64})\b", r"\1•••", text)
    text = WALLET_WORDS.sub(lambda m: m.group(0) if len(words := re.findall(r"[a-z]+", m.group(2).lower())) < 12 or not all(3 <= len(w) <= 8 for w in words) or {"the", "and", "are", "was", "his", "has", "not", "but", "every"} & set(words) else m.group(1) + "•••", text)
    return PASSWORD.sub(secret, text)


def _hide(text):
    for start, end, d in reversed(card_numbers(text)):
        if not is_card(text, start, end):
            continue
        rest = AFTER_CARD.match(text[end:])
        rest = rest if rest and re.search(r"\d", rest.group(0)) else None
        text = text[:start] + masked(d) + (" •••" if rest else "") + text[end + (rest.end() if rest else 0):]
    text = CARD_CODE.sub(lambda m: m.group(1) + m.group(2) + "•••", text)

    def secret(m):
        value, said = m.group(3).rstrip(".,!?;:)"), m.group(2)
        odd = re.search(r"\d|[_@#$%&*!^+=]", m.group(3).rstrip(".,?;:)")) and re.search(r"[A-Za-z]", value) or re.fullmatch(r"\d{4,}", value) or re.search(r"[a-z][A-Z]", value)
        typed = re.search(r"[=:]", said)
        told = re.search(r"(?<!\w)(?:is|was|ist|lautet|es|est|c['’]est|é|è)(?!\w)|\s-\s", said)
        ends = re.match(r"[.,!?;:]|\s*$|\s*\n|\s+(?:and|but|please|so|then|ok)\b", m.string[m.end() - (len(m.group(3)) - len(value)):])
        if m.group(1).lower() in ("pass", "clave") and not odd:   # "the pass is closed", "la clave es paciencia"
            return m.group(0)
        sure = typed or odd and (told or re.search(r"\d", value)) or told and ends and value.lower() not in NO_PASSWORD
        return m.group(1) + said + "•••" if sure and "@" not in value[1:-1] and not re.match(r"[+(]?\d[\d ().-]{8,}$|0x", value) else m.group(0)
    text = PASSWORD.sub(secret, text)
    text = SSN_SAID.sub(lambda m: f"{m.group(1)}{m.group(2)}***-**-{m.group(3)}", text)
    return SSN.sub(r"***-**-\1", text)


WALLET_WORDS = re.compile(r"(?i)\b((?:(?:recovery|seed|secret|backup) (?:phrase|words)|(?:12|24|twelve|twenty[- ]four) words)\W{0,3}(?:is|are|:)?\W{0,3})((?:(?:\d{1,2}[.):]? ?)?[a-z]{1,8}[ ,;\n]+){11,23}(?:\d{1,2}[.):]? ?)?[a-z]{1,8})\b")   # all of them have three to eight letters, and small words are not among them


def without_secrets(messages):
    """The messages as everything else reads them. The export itself stays as it is."""
    return [dict(m, text=clean) if (clean := hide(re.sub(r"\n{3,}", "\n\n", m["text"]))) != m["text"] else m for m in messages]


def cards(theirs, stamp):
    """Bank card numbers they sent. Only the first eight digits, which say which bank it is from, and the last four are kept."""
    found = {}
    for i, m in theirs:
        for start, end, d in card_numbers(m["text"]):
            if is_card(m["text"], start, end) and not any(link.start() <= start < link.end() for link in WEB.finditer(m["text"])):
                found.setdefault(d, {"value": masked(d), "bin": d[:8], "at": stamp(m), "n": i + 1})
    return list(found.values())[:4]


@functools.lru_cache(maxsize=1)
def _lands():
    """A pattern for every country and well-known town, and the country of each."""
    words = {fold(name): code for code, name in {**COUNTRY, **MORE_COUNTRIES}.items() if len(name) > 3}
    words.update({fold(town): code for town, code in PLACE_ALIASES.items() if len(town) > 3})
    words.update({"filipino": "PH", "filipina": "PH", "pinoy": "PH", "nigerian": "NG", "ghanaian": "GH", "kenyan": "KE", "indian": "IN", "german": "DE", "mexican": "MX", "russian": "RU", "ukrainian": "UA", "turkish": "TR", "thai": "TH", "south african": "ZA", "accra": "GH", "kumasi": "GH", "cebu": "PH", "davao": "PH",
                  "mindanao": "PH", "luzon": "PH", "abuja": "NG", "ibadan": "NG", "benin city": "NG", "port harcourt": "NG", "mombasa": "KE", "durban": "ZA", "pretoria": "ZA", "punjab": "IN", "kerala": "IN", "gujarat": "IN"})
    return re.compile(r"\b(?:" + "|".join(sorted(map(re.escape, words), key=len, reverse=True)) + r")\b"), words


NOT_A_LAND = re.compile(r"\s+(?:food|restaurants?|massages?|curry|curries|cuisine|take ?(?:away|out)|dish|dishes|shepherds?|cars?|beers?|wines?|movies?|films?|series|rice|tea|spices?|chicken|pizza|salads?|coffee|music|summer|sandwich|dinner|bread|soap|bath|carpets?|rugs?)\b")


def lands(theirs):
    """The countries they wrote about, by name or by a town in them. Dinner isn't one: "Indian food", "Thanksgiving turkey"."""
    (rx, words), out = _lands(), set()
    for _, m in theirs:
        text = fold(m["text"][:3000])
        for hit in rx.finditer(text):
            if NOT_A_LAND.match(text, hit.end()) or hit.group() in ("turkey", "jordan") and re.search(r"\b(?:thanksgiving|christmas|roast\w*|the|a|some|cold|eat\w*|ate|cook\w*|stuffed|michael|air|my|and|ham|chicken)\s+$", text[:hit.start()]):
                continue
            out.add(words[hit.group()])
    return sorted(out)


def other_money(theirs, country):
    """Amounts in the money of a country they never said they live in. Only asked of people who say they live where another money is used."""
    if country not in ("US", "CA", "AU", "NZ", "GB"):
        return []
    for code, rx, name in MONEY_OF:
        if code == country:
            continue
        hits = [(i, m, h) for i, m in theirs if (h := re.search(rx, m["text"][:4000], re.I))]
        if len(hits) >= 2:
            i, m, h = hits[0]
            return [{"level": "info", "text": f"{len(hits)} of their messages have amounts in {name} (\"{quote(m['text'], h, 25)}\", {when(m, i)}), though they say they live in {the_country(country)}. Travel, family or work abroad explain that. If they never mentioned any, ask", **({"land": code, "via": name} if code not in ("EU", "GB", "IN", "AE", "CI") else {})}]
    return []


# ---- the day something was posted

INSTAGRAM = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"


def posted(url):
    """The time a post was put online, from the number in its address, or None. X, TikTok, Instagram, Discord and LinkedIn count time in those numbers."""
    rules = ((r"(?:x|twitter)\.com/[^/]+/status/(\d{17,20})", lambda n: ((int(n) >> 22) + 1288834974657) / 1000), (r"tiktok\.com/@[^/]+/(?:video|photo)/(\d{18,20})", lambda n: int(n) >> 32),
             (r"discord(?:app)?\.com/channels/\d+/\d+/(\d{17,20})", lambda n: ((int(n) >> 22) + 1420070400000) / 1000), (r"linkedin\.com/.*?(?:activity|share|ugcPost)[:-](\d{19})", lambda n: (int(n) >> 22) / 1000),
             (r"instagram\.com/(?:[^/]+/)?(?:p|reel|reels|tv)/([\w-]{11})(?:[/?]|$)", lambda n: ((shortcode(n) >> 23) + 1314220021721) / 1000))
    for rx, clock in rules:
        m = re.search(rx, str(url or ""))
        if m:
            try:
                day = datetime.fromtimestamp(clock(m.group(1)), timezone.utc)
            except (ValueError, OverflowError, OSError):
                return None
            return day if 2008 <= day.year and day <= datetime.now(timezone.utc) + timedelta(days=1) else None
    return None


def shortcode(code):
    n = 0
    for ch in code:
        n = n * 64 + INSTAGRAM.index(ch)
    return n


# ---- documents

# Papers and fees that only exist in scams. "Delivery fee" and "leave request form" are on honest receipts and forms, so they don't count.
PAID_PAPERS = re.compile(r"\b(?:payment release form|inheritance claim|release (?:order|form)|claim (?:form|certificate)|clearance (?:form|certificate))\b", re.I)   # these exist, but nobody pays for them
A_FEE = re.compile(r"\b(?:fees?|pay|charges?|cost)\b[^\n]{0,25}\d{2,}", re.I)
FAKE_PAPERS = re.compile(r"\b(?:anti[- ]?terroris[mt] (?:certificate|clearance)|fund release (?:order|form|certificate|code)|payment release (?:order|certificate)|certificate of deposit of consignment|consignment (?:box|trunk) (?:delivery|release)|diplomatic (?:courier|box|consignment|delivery|agent(?=[^.\n]{0,60}\b(?:deliver|box|trunk|consignment|package|fee|funds|airport)\w*))|"
                         r"non[- ]inspection (?:fee|certificate)|leave (?:(?:request|application|permit|processing|form|clearance) ){0,3}fee|(?:vacation|marriage) (?:leave|permit|request|clearance) (?:\w+ )?fee|(?:leave|vacation) (?:request|application) form for (?:sgt|sergeant|general|captain|major|colonel)|next of kin claim|inheritance (?:fund|release)|"
                         r"unclaimed inheritance|atm (?:master)?card (?:payment|department|delivery)|yellow tag (?:fee|certificate)|ownership certificate fee|certificate of (?:clean money|money laundering clearance)|money laundering clearance|"
                         r"(?:paquete|pacote|pacco) diplom[aá]tico|colis diplomatique|diplomatisches paket|(?:tasa|taxa|tassa|frais|geb[uü]hr) (?:de|di|f[uü]r) (?:la )?(?:liberaci[oó]n|libera[cç][aã]o|sblocco|d[ée]blocage|lib[ée]ration|freigabe) (?:del?|do|dos|des|du|dei|der) (?:paquete|pacote|pacco|colis|fondos?|fundos?|fondi|fonds)|"
                         r"certificad[oa] anti[- ]?terroris(?:mo|ta)|certificat anti[- ]?terroris(?:me|te)|certificato anti[- ]?terrorismo|anti[- ]?terror[- ]?zertifikat|certifi(?:cado|cat|cato) (?:de|di) (?:no|non)[- ]?(?:lavado|blanchiment|riciclaggio))\b", re.I)
BIG_NAMES = re.compile(r"\b((?i:United Nations|Federal Bureau of Investigation|Interpol|Internal Revenue Service|World Bank|International Monetary Fund|Department of the Army|Pentagon|Central Bank of [a-z]+|Homeland Security|Naciones Unidas|Na[cç][oõ]es Unidas|Nations Unies|Vereinte Nationen|Nazioni Unite|Verenigde Naties|Banco Mundial|Banque mondiale|Weltbank|Customs (?:and|&) Border)|U\.?N\.? (?:Peace|Head)\w*|FBI|IMF|IRS)\b")


def sender_of(text):
    """The large organisation a document says it is from: one of its first lines starts with the name. A résumé that mentions the World Bank isn't from the World Bank."""
    lines = [x for x in str(text or "")[:5000].splitlines() if x.strip()][:4]
    lines = lines[:next((k for k, x in enumerate(lines) if re.match(r"\W*(?:(?:invoice|bill(?:ed)?|sold|ship(?:ped)?|deliver(?:ed)?|quot(?:e|ation)|attn|attention|customer|client|to|dear)\b[\w ]{0,12}(?:to|for)?\s*:|(?:invoice|bill(?:ed)?|sold) (?:to|for)\b|(?:invoice|rechnung|facture|factura) ?(?:no\.?|nr\.?|#)? ?\d)", x, re.I)), 4)]   # who a bill goes to didn't write it
    person = lambda x: 2 <= len(x.split()) <= 4 and looks_like_name(x.strip()) and fold(x.split()[0]) in names()["first"] and fold(x.split()[-1]) in names()["last"]   # noqa: E731
    lines = lines[:next((k for k, x in enumerate(lines) if person(x) or re.search(r"\b(?:thesis|essay|seminar|model (?:un|conference)|conference|party (?:at|on)|bbq|lecture|course (?:work|on|in)|project (?:by|on|group)|term paper|policy (?:paper|essay|on))\b|\band (?:\w+ )?policy\b", x, re.I)), 4)]   # what comes under a name is about that person: "World Bank, intern 2010"
    m = next((m for m in (re.match(r"\W*(?i:(?:the|u\.?s\.?|united states|from|office of|confidential|official|subject|federal|department of)\W+){0,3}" + BIG_NAMES.pattern[2:], x) for x in lines) if m), None)
    if m and re.match(r"\W*(?:[\w&]+ ){0,2}(?:association|club|society|union|veterans|retirees|alumni|supporters|fans?|museum|credit union|day|cup|road|street|avenue)\b", m.string[m.end(1):], re.I):   # the Army Bowling Club isn't the army
        m = None
    name = " ".join(m.group(1).split()) if m else ""
    return name if len(name) <= 3 else name.title().replace(" Of ", " of ").replace(" And ", " and ").replace(" The ", " the ")


def paper(text):
    """What the words of a document say, as signals."""
    papers, name = sorted({" ".join(m.group(0).lower().split()) for rx in ((FAKE_PAPERS, PAID_PAPERS) if A_FEE.search(text) else (FAKE_PAPERS,)) for m in rx.finditer(text)}), sender_of(text)
    if papers:
        said = " and ".join(f'"{p}"' for p in papers[:3])
        return [{"level": "bad" if len(papers) > 1 or name else "warn", "tag": "edited", "text": f"It talks about {said}" + (f" and says it is from {name}" if name else "") + ". Papers like that are invented for scams: no army, bank, court or customs office asks a private person for them"}]
    if name:
        return [{"level": "info", "text": f"It says it is from {name}. Offices like that don't send papers through somebody you met online. Call them on a number you find yourself"}]
    return []


# ---- phone numbers from films

def film_number(e164):
    """True for numbers that phone regulators keep free for films and books. Nobody can have one."""
    return bool(re.fullmatch(r"\+1\d{3}55501\d\d|\+447700900\d{3}|\+44(?:113|114|115|116|117|118|121|131|141|151|161)4960\d{3}|\+442079460\d{3}|\+44(?:2890180|2920180|1914980|1632960)\d{3}|\+61491570(?:006|156|157|158|159|110|313|737)|\+6125550\d{4}", str(e164 or "")))


# ---- copied quotes

_quotes = {}


def quote_words(text):
    text = unicodedata.normalize("NFKD", text.replace("’", "'")).encode("ascii", "ignore").decode().lower().replace("'", "")
    return re.findall("[a-z]+", text)


def fingerprint(words):
    return base64.b85encode(hashlib.blake2b(" ".join(words).encode(), digest_size=5).digest()).decode()[:7]


def known_quotes():
    """{fingerprint of eight words: who said it} from the table that comes with the program."""
    if not _quotes:
        with open(os.path.join(HERE, "quotes.txt"), encoding="ascii") as f:
            for line in f:
                who, _, rest = line.rstrip("\n").partition("|")
                if rest and not line.startswith("# "):
                    for prints in rest.split(" "):
                        for i in range(0, len(prints), 7):
                            _quotes[prints[i:i + 7]] = who
    return _quotes


def scripts(theirs):
    """Messages that go word for word like a letter a scammer sent to somebody else, from the list that comes with the program."""
    hits = []
    for i, m in theirs:
        found = scamlist.script(quote_words(m["text"][:6000]))
        if found:
            hits.append((found[1], " ".join(m["text"].split())[:140], when(m, i), found[2], i + 1))
    if not hits:
        return []
    length, text, day, post, place = max(hits, key=lambda h: h[0])
    many = f"{len(hits)} of their messages go" if len(hits) > 1 else "A message of theirs goes"
    return [{"level": "bad" if len(hits) > 1 or length >= 16 else "warn", "tag": "script", "url": post["url"], "label": "Read the post", "n": place, "short": "Sends a letter that a scammer used before",
             "text": f"{many} word for word like a letter that a scammer sent to somebody else, for at least {length} words in a row: \"{text}\" ({day}). {'That letter was already going round before 2008' if post['url'] == scamlist.CLAIR else 'That letter is in a post of ' + post['day'] + ' on Scamhaters United'}. People don't write the same long sentence by chance"}]


def copied(theirs):
    """Messages with the words of a known love quote in them, when they didn't say whose it is."""
    hits, seen = [], set()
    for i, m in theirs:
        words = quote_words(m["text"][:3000])
        if len(words) < 8:
            continue
        for k in range(len(words) - 7):
            who = known_quotes().get(fingerprint(words[k:k + 8]))
            if who:
                names_it = any(part in words for part in quote_words(who) if len(part) > 3)
                if not names_it and " ".join(words[k:k + 8]) not in seen:
                    seen.add(" ".join(words[k:k + 8]))
                    hits.append((who, " ".join(m["text"].split())[:110], when(m, i)))
                break
    if not hits:
        return []
    who, text, day = hits[0]
    by = "an unknown writer" if "unknown" in who.lower() or "anonym" in who.lower() else who
    if len(hits) >= 3:
        return [{"level": "warn", "tag": "script", "text": f"{len(hits)} of their messages use the words of known quotes without saying so, like \"{text}\" ({day}), which is from {by}. Scammers paste love quotes to many people. So do some romantics, so ask them to tell you something in their own words"}]
    return [{"level": "info", "text": f"{'A message uses' if len(hits) == 1 else 'Two messages use'} the words of a known quote: \"{text}\" ({day}) is from {by}. Many people do that. It matters if they say they wrote it for you"}]


def quote(text, m, room=60, after=None):
    """The words around a match, cut between words. A few words more are no reason to cut."""
    lo, hi = max(0, m.start() - room), min(len(text), m.end() + (after or room))
    lo, hi = 0 if lo <= 20 else lo, len(text) if len(text) - hi <= 20 else hi
    while 0 < lo < m.start() and not text[lo - 1].isspace():
        lo += 1
    while m.end() < hi < len(text) and not text[hi].isspace():
        hi -= 1
    return ("…" if lo else "") + " ".join(text[lo:hi].split()) + ("…" if hi < len(text) else "")


def when(m, i):
    return f"{m['at'].day} {m['at']:%b %Y}" if m["at"] else f"message {i + 1}"


def spread(numbers):
    return max(numbers) - min(numbers) if numbers else 0


def read_chat(messages, them, case, their_tz, my_tz, stamp):
    """(signals, what they said about themselves, what they said about the weather) from the chat. stamp() turns a message into its shown date."""
    theirs = [(i, m) for i, m in enumerate(messages) if m["sender"] == them]
    mine = next((m["sender"] for m in messages if m["sender"] != them), "")
    signals = []

    # "Good morning" is said in someone's morning: theirs, or yours. When it is neither, their clock is somewhere else.
    if theirs and theirs[0][1]["at"] and their_tz:
        hours, off = [], 0
        for _, m in theirs:
            if len(m["text"]) < 200 and MORNING.search(m["text"]):
                here = m["at"].replace(tzinfo=my_tz)
                there = here.astimezone(their_tz)
                hours.append(here.utctimetuple().tm_hour + here.minute / 60)
                off += not (4 <= there.hour < 13) and not (4 <= here.hour < 13)
        if off >= 3 and off >= len(hours) * 0.6:
            shift = sorted((8 - h + 12) % 24 - 12 for h in hours)[len(hours) // 2]
            sign = "+" if shift >= 0 else "−"
            signals.append({"level": "warn", "tag": "hours", "text": f"{off} of their {len(hours)} \"good morning\" messages came when it was afternoon or night, both where they say they live and where you are. "
                            f"It would be morning around UTC{sign}{abs(round(shift))}. Late sleepers and night workers say it at odd hours too"})

    seen = {}
    for i, m in theirs:
        for rx, what in LEFTOVERS:
            hit = re.search(rx, m["text"], re.I | re.M)
            if hit:
                seen.setdefault(what, []).append(f"\"{quote(m['text'], hit, 25)}\" ({when(m, i)})")
    for what, quotes in seen.items():
        signals.append({"level": "warn", "tag": "script", "text": f"{'A message has' if len(quotes) == 1 else f'{len(quotes)} messages have'} {what} in {'it' if len(quotes) == 1 else 'them'}: {quotes[0]}. "
                        "They were written by a program or copied from a script, not to you"})

    # Another person's name. Yours comes from the chat itself, so without it nothing is said.
    first = fold(re.split(r"[\s_]+", mine.strip())[0]) if mine else ""
    if first in names()["first"]:
        called, place = Counter(), 0
        for i, m in theirs:
            for n in VOCATIVE.findall(m["text"]):
                n = fold(n)
                if n in names()["first"] and n not in NOT_NAMES and names_match(f"{n} smith", f"{first} smith") is not True and n[:3] != first[:3] and n not in fold(mine) and n not in fold(case.get("name")) and n not in fold(them):
                    called[n] += 1
                    place = place or i + 1
        if called and sum(called.values()) <= 5:   # more than that is a nickname
            who = " and ".join(f"\"{n.title()}\"" for n, _ in called.most_common(2))
            signals.append({"level": "warn", "tag": "script", "n": place, "short": f"Calls you {who}", "text": f"They called you {who}, which isn't your name in this chat ({mine}). People who write to many others at once mix them up. Ignore this if it's a nickname"})

    # Long messages that came faster than anyone types. Only exports that keep the seconds can show this.
    if messages[0]["at"] and sum(1 for m in messages if m["at"].second) > len(messages) * 0.3:
        quick, example, in_a_row, long = 0, "", 0, 0
        for i, m in theirs:
            gap = (m["at"] - messages[i - 1]["at"]).total_seconds() if i else 0
            long += len(m["text"]) >= 150
            if len(m["text"]) >= 150 and 0 < gap and len(m["text"]) / gap > 15:
                quick += 1
                in_a_row += messages[i - 1]["sender"] == them   # nobody types the second while the first isn't sent
                example = example or f"{len(m['text'])} characters {plural(int(gap), 'second')} after the message before"
        if quick >= 3 and (in_a_row >= 2 or quick * 2 >= long):   # finishing a draft while the other one writes happens to everybody now and then
            signals.append({"level": "warn", "tag": "script", "text": f"{quick} long messages came faster than anyone can type (one had {example}), so they were pasted. Dictating or finishing a draft can look like this too"})

    # The same long text sent twice.
    counts = Counter(re.sub(r"\W+", " ", fold(t)).strip() for _, m in theirs if len(t := WEB.sub(" ", m["text"]).strip()) >= 80)   # a link sent again is only a link
    twice = [t for t, n in counts.items() if n >= 2]
    if twice:   # one text that is sent again is a slip of the phone or a joke passed on twice. That happens to every twentieth real person
        signals.append({"level": "warn" if len(twice) >= 3 and len(theirs) < 400 else "info", "tag": "script", "text": f"They sent you the same long message more than once: \"{twice[0][:80]}…\". " + (f"{len(twice)} different ones came twice, as happens when messages are copied from a list" if len(twice) >= 3 else "Phones do that by themselves now and then, and people pass a joke on twice")})

    wide = sum(1 for _, m in theirs if FULL_WIDTH.search(m["text"]) and re.search(r"[A-Za-z]{3}", m["text"]))
    if wide >= 3:
        signals.append({"level": "info", "text": f"{plural(wide, 'message')} in English use the punctuation of a Chinese or Japanese keyboard (，。！). Normal for people who write those languages. If they never mentioned it, ask"})
    if country_of(case.get("location", "")) == "US":
        uk = Counter(w.lower() for _, m in theirs for w in BRITISH.findall(m["text"]) if w.lower() not in AMERICAN_TOO)
        if len(uk) >= 3:
            signals.append({"level": "info", "text": "They say they live in the United States but use British spelling and words (" + ", ".join(w for w, _ in uk.most_common(4)) + "). That is what schools teach in the UK and in many countries of Africa, Asia and Oceania. Ask where they grew up"})

    signals += parcels(theirs) + ship_numbers(theirs) + scripts(theirs) + copied(theirs) + clock_here(theirs, their_tz, my_tz, country_of(case.get("location", ""))) + other_money(theirs, country_of(case.get("location", ""))) + local_services(theirs, country_of(case.get("location", "")))
    told, weather = tell(theirs, stamp)
    given = {}
    for i, m in theirs:
        year = m["at"].year if m["at"] else None
        for n in ages(m["text"]):
            if 18 <= n <= 90 and not re.search(r"\b(?:in my (?:head|heart|mind)|next (?:year|month|week|birthday)|party|haha\w*|lol|joking|kidding|feels? like|basically|mentally|spiritually|soon|tomorrow|again)\b|[😂🤣😅😜😉]", m["text"], re.I):
                given.setdefault(n, (when(m, i), i + 1))
        for hit in BORN.finditer(m["text"]):
            if year:
                given.setdefault(year - int(hit.group(1)), (when(m, i), i + 1))
    if spread(given) >= 2 + (abs(messages[-1]["at"].year - messages[0]["at"].year) if messages[0]["at"] else 0):
        place, now = max((n, a) for a, (_, n) in given.items())
        signals.append({"level": "warn", "tag": "story", "n": place, "short": f"Says they are {now}, and gave another age before", "text": f"They gave different ages: {', '.join(f'{a} ({day})' for a, (day, _) in sorted(given.items()))}. Check the quotes below"})
    for one, rx1, other, rx2 in OPPOSITES:
        a, b = (next(((quote(m["text"], hit, 30), when(m, i), i + 1) for i, m in theirs if (hit := re.search(rx, m["text"], re.I)) and not re.search(r"\b(?:said|says|told me|asked)\b[^.!?]{0,20}$", m["text"][:hit.start()], re.I)), None) for rx in (rx1, rx2))
        if a and b:
            signals.append({"level": "warn", "tag": "story", "n": max(a[2], b[2]), "short": f"Speaks of {one} and of {other}" if a[2] == b[2] else f"Speaks of {other if a[2] > b[2] else one}, and later of {one if a[2] > b[2] else other}", "text": f"Two things they wrote don't go together: {one} (\"{a[0]}\", {a[1]}) and {other} (\"{b[0]}\", {b[1]}). Both can be true, for example in a second marriage or after a joke, so ask"})
    return signals, told, weather


def tell(theirs, stamp):
    """What they said about themselves, sorted by subject with the date of each quote, and what they said about the weather where they are."""
    told, weather = [], []
    for label, rx in TOLD:
        quotes, seen = [], set()
        for i, m in theirs:
            hit = re.search(rx, m["text"], re.I)
            if hit:
                text = quote(m["text"], hit, 40)
                key = re.sub(r"\W+", " ", hit.group(0).lower())[:40]
                if key not in seen:
                    seen.add(key)
                    quotes.append({"at": stamp(m), "text": text, "n": i + 1})
        if quotes:
            told.append({"label": label, "quotes": quotes[:6], "more": max(0, len(quotes) - 6)})
    for i, m in theirs:
        if m["at"] and len(m["text"]) < 300 and not NOT_NOW.search(m["text"]) and not ELSEWHERE.search(m["text"]) and not HEARSAY.search(m["text"]):
            for kind, rx in WEATHER:
                hit = re.search(rx, m["text"], re.I)
                if hit:
                    weather.append({"at": m["at"].isoformat(), "kind": kind, "text": quote(m["text"], hit, 25), "n": i + 1, "here": bool(HERE_NOW.search(m["text"]))})
    return told, weather[:40]


# The message itself names a place or another day, so it says nothing about home and now.
ELSEWHERE = re.compile(r"\b(?:in|from|at|to|near|over) (?!the )[A-Z][a-z]+|(?i:\b(?:on |next |this |last )?(?:mon|tues|wednes|thurs|fri|satur|sun)day\b|\b(?:next|this) (?:week|month)\b|\b(?:plane|flight|airport|cruise|vacation|holidays|trip|beach)\b)")


# Somebody else's weather, a film, or how it is in general: "my brother told me it's snowing", "I love when it's snowing".
HEARSAY = re.compile(r"\b(?:says?|said|saying|told|tells|heard|texted|when(?:ever)?|if|because of|movie|film|series|show|song|mood|remember|imagine|wish|dream\w*|every(?:where| time| winter| year)|there|my (?:mom|mum|mother|dad|father|parents|brother|sister|son|daughter|friend|cousin|aunt|uncle)(?:'s)?)\b", re.I)
HERE_NOW = re.compile(r"\b(?:here|outside|out there|my (?:window|street|yard|garden|town|city|place|area))\b", re.I)


# "There was an earthquake last night" counts, one of long ago, somewhere else or in a manner of speaking doesn't.
NO_QUAKE = re.compile(r"\?|\b(?:says?|said|saying|told|tells|heard|news|when|if|because|movie|film|series|show|song|remember|imagine|dream\w*|like|years?|weeks?|months?|ago|once|before|never|always|often|sometimes|used to|would|could|might|will|your|you|heart|soul|life|love"
                      r"|my (?:mom|mum|mother|dad|father|parents|brother|sister|son|daughter|friend|cousin|aunt|uncle))\b", re.I)


def the_sky(theirs, my_tz):
    """What they wrote about the sun, about holidays and earthquakes, with the exact moment, for enrich.py to compare with the place they say they live."""
    out = []
    for i, m in theirs:
        if m["at"] and len(m["text"]) < 200 and (hit := QUAKE.search(m["text"])) and not ELSEWHERE.search(m["text"]) and not NO_QUAKE.search(m["text"]):
            out.append({"at": m["at"].isoformat(), "utc": m["at"].replace(tzinfo=my_tz).astimezone(timezone.utc).isoformat(), "kind": "earthquake", "text": quote(m["text"], hit, 25), "n": i + 1})
            continue
        if m["at"] and len(m["text"]) < 200 and not NOT_NOW.search(m["text"]) and not ELSEWHERE.search(m["text"]) and not HEARSAY.search(m["text"]):
            for kind, rx in (*SUN, ("holiday", HOLIDAY)):
                hit = re.search(rx, m["text"], 0 if kind == "holiday" else re.I)
                if hit and (kind == "holiday" or not NOT_THIS_MOMENT.search(m["text"])):
                    out.append({"at": m["at"].isoformat(), "utc": m["at"].replace(tzinfo=my_tz).astimezone(timezone.utc).isoformat(), "kind": kind, "text": quote(m["text"], hit, 25), "n": i + 1})
                    break
    return out[:20]


def sun_height(lat, lon, at):
    """How many degrees the sun stands above the horizon, below zero at night, and whether it is climbing. Good to about half a degree."""
    def height(t):
        n = (t - datetime(2000, 1, 1, 12, tzinfo=timezone.utc)).total_seconds() / 86400
        mean, far = math.radians((280.460 + 0.9856474 * n) % 360), math.radians((357.528 + 0.9856003 * n) % 360)
        path, tilt = mean + math.radians(1.915 * math.sin(far) + 0.020 * math.sin(2 * far)), math.radians(23.439 - 0.0000004 * n)
        up, across = math.asin(math.sin(tilt) * math.sin(path)), math.atan2(math.cos(tilt) * math.sin(path), math.cos(path))
        turn = math.radians((280.46061837 + 360.98564736629 * n + lon) % 360) - across
        return math.degrees(math.asin(math.sin(math.radians(lat)) * math.sin(up) + math.cos(math.radians(lat)) * math.cos(up) * math.cos(turn)))
    now = height(at)
    return now, height(at + timedelta(minutes=10)) > now


def sun_verdict(kind, height, climbing):
    """True if it fits, False if it can't be, None in between. Wide limits: people are slow to write, and hills hide the sun."""
    if kind == "dark":
        return True if height < -3 else False if height > 10 else None
    if kind == "bright":
        return True if height > 0 else False if height < -8 else None
    right_way = climbing == (kind == "sunrise")
    if -8 <= height <= 14:
        return True if right_way else None
    return False if height > 25 or height < -18 else None


def weather_verdict(said, day):
    """True if what they said fits a day's weather, False if it can't, None if it could be either. day: min, max, rain (mm), snow (cm)."""
    if None in (day.get("max"), day.get("min")):
        return None
    if said == "snow":
        return False if day["min"] > 6 and not day.get("snow") else True if day.get("snow") else None
    if said == "rain":
        return False if (day.get("rain") or 0) < 0.1 else True
    if said == "hot":
        return False if day["max"] < 14 else True if day["max"] >= 24 else None
    return False if day["min"] > 17 else True if day["min"] <= 10 else None
