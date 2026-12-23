"""Clues that are already in the files and the chat, found on this computer without asking anyone.

Photos: what the file name and the marks inside say about where a picture came from, a phone that didn't exist yet on the day of the photo, the
camera's clock, and how many different cameras took "their" photos.
Chat: "good morning" at the wrong time of day, blanks from a template, another person's name, text that arrived faster than anyone types, and
things they said about themselves that can't both be true.

A clue says what was seen and gives the ordinary explanation too. People take screenshots, dictate messages and mistype names.
"""

import os
import re
from collections import Counter
from datetime import datetime, timedelta

from common import country_of, fold, plural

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


def photo_file(name, meta):
    """What the name and the marks in one picture file say about where it came from, as flags. The second value is the AI maker, if the name gives one."""
    stem, out = os.path.splitext(name)[0].lower(), []
    stock = next((label for key, label in STOCK_NAMES if key in stem.replace("_", "-") or key in stem), "")
    ai = next((label for key, label in AI_NAMES if key in stem), "")
    if stock:
        out.append({"level": "bad", "tag": "stock", "text": f"The file has a name from {stock}, where anyone can download pictures of models"})
    mark = str(meta.get("SpecialInstructions") or meta.get("Instructions") or "")
    if mark.startswith("FBMD"):
        out.append({"level": "info", "tag": "saved", "text": "Facebook's hidden mark is in the file, so it was downloaded from Facebook or Instagram. If they sent it to you as their own snapshot, ask whose page it was on"})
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
                out.append({"level": "info", "tag": "saved", "text": text.format(day=day) + ". Fine if you saved it yourself; if they sent it, it isn't straight from their camera"})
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

MORNING = re.compile(r"\bgood ?morning\b|\bgm\b|^\W*morning\b(?! (shift|class|meeting|flight))", re.I)
LEFTOVERS = (
    (r"\bas an ai\b(?! (engineer|developer|researcher|artist|expert|consultant))|\bas a (large )?language model\b|\bi('m| am) (just )?an ai (assistant|language model)\b|\bi can('?t|not) (assist|help) with (that|this) request\b", "words that chatbots say about themselves"),
    (r"^\W*(certainly|sure|of course|absolutely)[!,.] here('?s| is| are) (a|an|your|some|the|\d)\b.{0,60}\b(message|reply|response|version|text|draft|options?)\b|\bhere('?s| is) (a|an|your) (more |revised|rewritten|polished|romantic|casual|natural|improved)[\w ]{0,30}(message|reply|response|version|text)\b", "a chatbot's introduction"),
    (r"[\[{<](?:(?:insert|your|her|his|their|recipient'?s?|first|last)[ _]?)*(name|city|location|age|job|hobby|country)( here)?[\]}>]", "a blank from a template"),
)
VOCATIVE = re.compile(r"(?:^|[.!?]\s+)(?i:hi|hey|hello|hey there|good (?:morning|afternoon|evening|night)|dear|(?:i )?(?:love|miss) you(?: so much)?|thank you|thanks|sorry)[,]? (?i:my (?:dear|love|darling) )?([A-Z][a-z]{2,11})\b(?! (?:is|was|and|has|said|will|to|for|from|that|the|at|in|of))")
NOT_NAMES = {"dear", "love", "angel", "honey", "sunday", "monday", "god", "joy", "hope", "faith", "grace", "christian", "princess", "queen", "king", "star", "rose", "sweet", "may", "april", "june", "august", "summer", "sunny", "destiny", "miss",
             "precious", "darling", "sugar", "baby", "man", "guy", "will", "mark"}
FULL_WIDTH = re.compile(r"[，。！？：；（）「」、～]")
BRITISH = re.compile(r"\b(colou?r|favou?rite|neighbou?rs?|behaviou?r|humou?r|honou?r|mum|mummy|centre|theatre|programme|realis(?:e|ed|ing)|organis(?:e|ed|ing|ation)|apologis(?:e|ed)|recognis(?:e|ed)|cheque|tyres?|grey|jewellery|pyjamas|petrol|lorry|flatmate|whilst)\b", re.I)
AMERICAN_TOO = {"color", "favorite", "neighbor", "neighbors", "behavior", "humor", "honor", "theatre", "grey", "centre"}
AGE = re.compile(r"\bi(?:'?m| am| just turned| turned| will be| turn)\s+(?:now |only |already )?(\d{2})(?:\s*(?:years?(?: old)?|yrs?(?: old)?|y/?o)\b|\s*(?:now|this year|next (?:month|week|year)|and (?:single|divorced|widowed|never))\b|\s*[.!,]|\s*$)", re.I)
BORN = re.compile(r"\bi was born (?:in|on)\b[^.\n]{0,24}\b(19[3-9]\d|200[0-8])\b", re.I)
TOLD = (   # (what it is about, pattern)
    ("Age", AGE.pattern + "|" + BORN.pattern),
    ("Where they live", r"\bi (?:live|stay|am based|reside) in\b[^.!?\n]{2,60}|\bi'?m based in\b[^.!?\n]{2,60}"),
    ("Where they are from", r"\bi(?:'m| am)? (?:originally )?(?:from|come from)\b(?! (?:work|the (?:shop|gym|store|office)|home))[^.!?\n]{2,60}|\bi (?:grew up|was born|was raised) in\b[^.!?\n]{2,60}"),
    ("Children", r"\bmy (?:only |little |older |younger |oldest |youngest |\d+ |two |three )?(?:son|daughter|kids?|child|children)\b[^.!?\n]{0,60}|\bi (?:have|had|don'?t have|never had|want) (?:no |any |a |one |two |three |\d )?(?:kids?|child|children|sons?|daughters?)\b[^.!?\n]{0,40}"),
    ("Marriage", r"\b(?:i'?m|i am|i was|i have been|been) (?:a )?(?:never married|divorced|widowed|widow|widower|separated|single|married)\b[^.!?\n]{0,50}|\bmy (?:late|ex|former|first)[ -](?:wife|husband)\b[^.!?\n]{0,50}|\bi(?:'ve| have) never been married\b|\b(?:divorced|widowed|widower)\b"),
    ("Brothers and sisters", r"\bi(?:'?m| am) an only child\b|\bmy (?:only |little |older |younger |big |twin )?(?:brother|sister|siblings?)\b[^.!?\n]{0,50}"),
    ("Parents", r"\bmy (?:late )?(?:mother|father|mom|mum|dad|parents)\b[^.!?\n]{0,60}"),
    ("Work", r"\bi (?:work|am working) (?:as|for|at|with|in)\b[^.!?\n]{2,60}|\bmy (?:job|company|boss|contract|office)\b[^.!?\n]{2,60}"),
)
OPPOSITES = (   # things that can't both be true of the same person
    ("an only child", r"\bi(?:'?m| am) an only child\b", "a brother or sister", r"\bmy (?:only |little |older |younger |big |twin )?(?:brother|sister)\b(?!-in-law| in law| in christ| in the lord)"),
    ("no children", r"\bi (?:don'?t have|have no|never had)(?: any)? (?:kids?|children)\b", "a son or daughter", r"\bmy (?:only |little |older |younger |oldest |youngest )?(?:son|daughter)\b(?!-in-law| in law)"),
    ("never married", r"\bnever (?:been )?married\b", "a former husband or wife", r"\bmy (?:late|ex|former|first)[ -](?:wife|husband)\b"),
    ("divorced", r"\bi(?:'?m| am| got| was) divorced\b|\bmy ex[ -](?:wife|husband)\b", "widowed", r"\bmy late (?:wife|husband)\b|\bi(?:'?m| am) (?:a )?(?:widow|widower|widowed)\b"),
)
WEATHER = (("snow", r"\b(?:it'?s|it is|still|been|we have|so much|heavy) (?:snowing|snow)\b(?! ?white)"), ("rain", r"\b(?:it'?s|it is|still|been) (?:raining|pouring)\b|\bheavy rain (?:here|today|now)\b|\brainy (?:day|here|today)\b"),
           ("hot", r"\b(?:it'?s|it is) (?:so |very |really |too )?(?:hot|boiling)(?: here| today| outside| out| now)\b"), ("cold", r"\b(?:it'?s|it is) (?:so |very |really |too )?(?:cold|freezing)(?: here| today| outside| out| now)\b"))
# A house number, a street and what follows it, as people write them in the US, the UK, Canada and Australia.
STREET = re.compile(r"\b\d{1,6}[A-Za-z]? (?:[NSEW]\.? |North |South |East |West )?(?:[A-Z0-9][\w.'-]*\.? ){1,4}(?:Street|St|Avenue|Ave|Road|Rd|Drive|Dr|Lane|Ln|Boulevard|Blvd|Court|Ct|Way|Place|Pl|Terrace|Parkway|Pkwy|Highway|Hwy|Circle|Cir)\b\.?[^\n!?]{0,60}")
NOT_NOW = re.compile(r"\b(?:yesterday|tomorrow|last (?:night|week|year)|when i|used to|will be|going to|if it|your (?:side|end|place|city)|there\?|is it)\b|\?", re.I)


def quote(text, m, room=60):
    """The words around a match, cut between words."""
    lo, hi = max(0, m.start() - room), min(len(text), m.end() + room)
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
        called = Counter()
        for _, m in theirs:
            for n in VOCATIVE.findall(m["text"]):
                n = fold(n)
                if n in names()["first"] and n not in NOT_NAMES and n[:3] != first[:3] and n not in fold(mine) and n not in fold(case.get("name")) and n not in fold(them):
                    called[n] += 1
        if called and sum(called.values()) <= 5:   # more than that is a nickname
            who = " and ".join(f"\"{n.title()}\"" for n, _ in called.most_common(2))
            signals.append({"level": "warn", "tag": "script", "text": f"They called you {who}, which isn't your name in this chat ({mine}). People who write to many others at once mix them up. Ignore this if it's a nickname"})

    # Long messages that came faster than anyone types. Only exports that keep the seconds can show this.
    if messages[0]["at"] and sum(1 for m in messages if m["at"].second) > len(messages) * 0.3:
        quick, example = 0, ""
        for i, m in theirs:
            gap = (m["at"] - messages[i - 1]["at"]).total_seconds() if i else 0
            if len(m["text"]) >= 150 and 0 < gap and len(m["text"]) / gap > 15:
                quick += 1
                example = example or f"{len(m['text'])} characters {plural(int(gap), 'second')} after the message before"
        if quick >= 3:
            signals.append({"level": "warn", "tag": "script", "text": f"{quick} long messages came faster than anyone can type (one had {example}), so they were pasted. Dictating or finishing a draft can look like this too"})

    # The same long text sent twice.
    counts = Counter(re.sub(r"\W+", " ", fold(m["text"])).strip() for _, m in theirs if len(m["text"]) >= 80)
    twice = [t for t, n in counts.items() if n >= 2]
    if twice:
        signals.append({"level": "warn", "tag": "script", "text": f"They sent you the same long message more than once: \"{twice[0][:80]}…\". That happens when messages are copied from a list"})

    wide = sum(1 for _, m in theirs if FULL_WIDTH.search(m["text"]) and re.search(r"[A-Za-z]{3}", m["text"]))
    if wide >= 3:
        signals.append({"level": "info", "text": f"{plural(wide, 'message')} in English use the punctuation of a Chinese or Japanese keyboard (，。！). Normal for people who write those languages. If they never mentioned it, ask"})
    if country_of(case.get("location", "")) == "US":
        uk = Counter(w.lower() for _, m in theirs for w in BRITISH.findall(m["text"]) if w.lower() not in AMERICAN_TOO)
        if len(uk) >= 3:
            signals.append({"level": "info", "text": "They say they live in the United States but use British spelling and words (" + ", ".join(w for w, _ in uk.most_common(4)) + "). That is what schools teach in the UK and in many countries of Africa, Asia and Oceania. Ask where they grew up"})

    told, weather = tell(theirs, stamp)
    ages = {}
    for i, m in theirs:
        year = m["at"].year if m["at"] else None
        for hit in AGE.finditer(m["text"]):
            if 18 <= int(hit.group(1)) <= 90:
                ages.setdefault(int(hit.group(1)), when(m, i))
        for hit in BORN.finditer(m["text"]):
            if year:
                ages.setdefault(year - int(hit.group(1)), when(m, i))
    if spread(ages) >= 2 + (messages[-1]["at"].year - messages[0]["at"].year if messages[0]["at"] else 0):
        signals.append({"level": "warn", "tag": "story", "text": f"They gave different ages: {', '.join(f'{a} ({day})' for a, day in sorted(ages.items()))}. Check the quotes below"})
    for one, rx1, other, rx2 in OPPOSITES:
        a, b = (next(((quote(m["text"], hit, 30), when(m, i)) for i, m in theirs if (hit := re.search(rx, m["text"], re.I))), None) for rx in (rx1, rx2))
        if a and b:
            signals.append({"level": "warn", "tag": "story", "text": f"They wrote about {one} (\"{a[0]}\", {a[1]}) and about {other} (\"{b[0]}\", {b[1]}). Both can be true, for example in a second marriage or after a joke, so ask"})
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
        if m["at"] and len(m["text"]) < 300 and not NOT_NOW.search(m["text"]):
            for kind, rx in WEATHER:
                hit = re.search(rx, m["text"], re.I)
                if hit:
                    weather.append({"at": m["at"].isoformat(), "kind": kind, "text": quote(m["text"], hit, 25), "n": i + 1})
    return told, weather[:40]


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


def days_between(first, last):
    return [(first + timedelta(days=n)).isoformat() for n in range((last - first).days + 1)]
