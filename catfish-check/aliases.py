"""Every name somebody went by: what they call themselves in the chat, the name inside an email address or username, what an account was called before, and what changed since the last check.

Used by clues.py (chat), enrich.py (accounts and changes) and dashboard.py (the table of names). How two names compare is in common.name_relation.
"""

import re
from datetime import datetime

import clues
import tongues
from common import HOW, PARTICLES, TITLES, fold, looks_like_name, name_relation, names_match

# ---------------------------------------------------------------- the name they use for themselves

_WORDS = r"(?:(?:dr|mr|mrs|ms|sgt|capt|gen|col|lt|maj|rev|engr|prof|sir|hon)\.? )?([^\W\d_][^\W\d_.'’-]*(?:['’-][^\W\d_]+)*(?:(?:(?<=\W[A-Za-z])\.)? [^\W\d_][^\W\d_.'’-]*(?:['’-][^\W\d_]+)*){0,4})"   # up to five words. How many of them are a name is worked out below
_KINDS = r"(?:(?:full|real|first|legal|birth|given|actual|complete|official|proper) ){0,2}"
SELF = (   # (pattern, kind): "says so" when the sentence says that it is a name, "is" for I'm ..., which can be anything, "nick" for what others call them, "sign" for the name under a message, which can be the reader's: "Lots of love, Anna"
    (re.compile(rf"(?<![\"“'‘])\bmy {_KINDS}names?(?: is|'s|’s)?[: ]+(?:really |actually |just |also )?" + _WORDS, re.I), "says so"),
    (re.compile(rf"(?<![\"“'‘])(?<!\w){tongues.NAME_IS}[: ]+" + _WORDS, re.I), "says so"),
    (re.compile(r"\b(?:you can|please|just|friends|family|people|everyone|everybody|they)(?: all| can| usually)? call me " + _WORDS, re.I), "nick"),
    (re.compile(r"\b(?:I'm|I’m|I am|Im) (?:called )?" + _WORDS + r"(?=\s*(?:[^\w\s'’]|$|\n|from\b|here\b|and\b|but\b|by the way\b|btw\b|nice to\b|pleased\b))", re.I), "is"),
    (re.compile(r"(?:^|[.!\n]\s*)(?:(?:hi|hey|hello)[,! ]+)?(?:the )?names?(?: is| are|'s|’s| ?:) ?" + _WORDS, re.I), "says so"),
    (re.compile(r"\bi go by (?:the name (?:of )?)?" + _WORDS + r"(?=\s*(?:[^\w\s'’]|$|\n|from\b|here\b|and\b|but\b))", re.I), "is"),
    (re.compile(r"\b(?:this is|it(?:'s|’s| is)) " + _WORDS + r" from (?:tinder|bumble|hinge|badoo|okcupid|match|facebook|instagram|whats ?app|telegram|the (?:app|dating \w+|site|group))\b", re.I), "is"),
    (re.compile(r"\bit(?:'s|’s| is) me,? " + _WORDS + r"(?=\s*(?:[^\w\s'’]|$|\n|from\b))", re.I), "is"),
    (re.compile(r"^\W*(?:(?:hi|hey|hello|good (?:morning|evening|afternoon))[^.!?\n]{0,15}[,! ]+)?" + _WORDS + r" here\b(?=\s*(?:[^\w\s'’]|$|\n|from\b))", re.I), "is"),
    (re.compile(r"(?:^|\n|[.!?] )love(?: always)?, ?" + _WORDS + r"\s*[^\w\s]*\s*$", re.I), "sign"),
    (re.compile(r"^(?:hi|hello|hey|good (?:morning|evening|afternoon|day))[^.!?\n]{0,25}[,.! ]+this is " + _WORDS + r"(?=\s*(?:[.!:)]|$|\n| from\b| here\b))", re.I), "is"),
    (re.compile(r"\b(?:it(?:'s|’s| is)|this is) " + _WORDS + r" (?:here|speaking|again)\b", re.I), "is"),
    (re.compile(r"(?:^|\n|[.!,] )(?:yours(?: truly| sincerely| always| forever)?|with (?:all my )?love|lots of love|sincerely|kind regards|best regards|regards|kisses|hugs|your (?:love|man|husband|wife|king|queen))[ ,!.\n-]+" + _WORDS + r"\s*[^\w\s]*\s*$", re.I), "sign"),
)
FILMS = re.compile(r"\b(?:inigo montoya|forrest gump|slim shady|james bond|maximus decimus|walter hartwell|tyler durden|jack sparrow|groot|spartacus|homer simpson|harry potter|batman|bruce wayne|tony stark|peter parker|clark kent|jason bourne|james t\.? kirk|luke skywalker|darth vader|michael scott)\b", re.I)   # "My name is ... You killed my father"
SOMEBODY_ELSE = re.compile(r"\b(?:his|her|their|sister|brother|daughter|son|mother|father|mom|mum|dad|wife|husband|friend|cousin|neighbou?r|assistant|secretary|nurse)\b", re.I)   # "this is Emma, Mark's daughter"
QUOTED = re.compile(r"(?:\b(?:says?|said|film|movie|song|book|show|quote|character|like|goes|went|go|starbucks|xbox|discord|roblox)\b[^.!?\n]{0,30}|[\"“‘:] ?)$", re.I)
# Names that are as often a town, a star sign or a word. After "I'm" they say nothing.
UNCLEAR = set("""leo aries virgo gemini austin dallas houston paris london jordan brooklyn madison chelsea florence charlotte sydney georgia virginia savannah phoenix denver orlando israel india asia africa america china chad kenya kingston lincoln jackson
    joy faith hope grace patience precious blessing buddy sonny junior sunny happy angel honey princess prince king duke rich art guy will bill mark? chase hunter trace destiny heaven""".replace("mark?", "").split())
NOT_NAMES = set("""christian catholic muslim jewish german english french irish american african asian british dutch swedish italian spanish single married divorced widowed happy sorry sure ready home fine free blessed lucky busy bored tired
    frank honest serious glad good great okay ok well back here there now just not so very really still also always never going from in at on the a an your my his her baby honey angel dear darling love babe king queen prince princess daddy mommy maybe crazy
    tomorrow later soon asap when if anytime whenever anything whatever sir madam doctor dr captain sergeant general colonel engineer nurse soldier army military god jesus christ lord sunday monday tuesday wednesday thursday friday saturday
    summer spring autumn winter may june april august january february march july september october november december christmas santa what who how why it its that this too very all hope faith joy grace will can and but or for with about interesting complicated
    i whats nice who have is was he she we you they are am had has do did special important beautiful common unique unusual weird funny hard difficult easy spelled pronounced kinda actually unknown private secret taken""".split())


NOT_NAMES |= set("""polish greek ukrainian russian turkish indian chinese japanese korean arabic arab hebrew latin romanian hungarian czech slovak croatian serbian bulgarian portuguese brazilian mexican colombian cuban nigerian ghanaian kenyan ethiopian egyptian moroccan
    lebanese syrian iranian persian iraqi pakistani bangladeshi vietnamese thai filipino indonesian malaysian norwegian danish finnish icelandic scottish welsh australian canadian scandinavian european celtic gaelic slavic
    gay lesbian bi bisexual trans straight queer dom chef mormon lutheran buddhist hindu royal lonely mad pro
    lol haha hehe thanks thank pleased lovely living been love looking working new please yes no yeah hey hello hi trying bond nobody somebody someone anybody nothing something""".split())
RANKS = {"captain", "sergeant", "sgt", "general", "gen", "colonel", "col", "major", "lieutenant", "lt", "doctor", "dr", "engineer", "engr", "nurse", "officer", "commander", "pastor", "reverend", "mr", "mrs", "miss", "ms", "sir", "prince", "princess"}


def _name_in(words, after, kind):
    """The name at the start of these words, or "". after is what comes next in the sentence. "Peter Lindqvist and" is a full name, "Peter Thanks for" is not."""
    table = clues.names()
    while len(words) > 1 and fold(words[0]).strip(".") in RANKS:   # "I'm Captain James Miller"
        words = words[1:]
    first = fold(words[0]).strip(".'") if words else ""
    known = first in table["first"]
    surname = len(words) > 1 and words[1][:1].isupper() and fold(words[1]).strip(".'") in table["last"] and known and kind == "says so"   # "My name is Frank Miller"
    if len(first) < 2 or first in NOT_NAMES and not surname or first.endswith("'s") or kind != "says so" and (not known or not words[0][0].isupper() or first in UNCLEAR and len(words) < 2):
        return ""
    if not known and not words[0][0].isupper():   # "my name is complicated"
        return ""
    keep = [words[0]]
    closed = not re.match(r"\s*[^\W\d_]", after)
    if kind == "says so" and closed and 1 < len(words) <= 4 and all(w[0].isupper() and (fold(w).strip(".'") not in NOT_NAMES or not "".join(words).isascii()) and not fold(w).endswith("'s") for w in words):
        return " ".join(words).strip(" .'-")   # "My name is Nguyễn Văn An."
    for k, w in enumerate(words[1:], 1):
        plain, nxt = fold(w).strip(".'"), words[k + 1] if k + 1 < len(words) else ""
        after_small = next((x for x in words[k + 1:] if fold(x).strip(".'") not in PARTICLES), "")
        if plain in PARTICLES and after_small[:1].isupper() or re.fullmatch(r"[A-Z]\.?", w) and w != "I":
            keep.append(w)
            continue
        listed = plain in table["last"] or plain in table["first"]
        ends = k + 1 == len(words) and closed or fold(nxt) in {"and", "but", "from", "i"} | tongues.AND or k + 1 == len(words) and fold((re.match(r"\s*([^\W\d_]+)", after) or ["", ""])[1]) in {"and", "but", "from", "i"} | tongues.AND
        if plain in NOT_NAMES or plain.endswith("'s") or not (w[0].isupper() and (listed or ends) or not words[0][0].isupper() and listed and len(plain) > 3 and ends):
            break
        keep.append(w)
    while len(keep) > 1 and fold(keep[-1]).strip(".") in PARTICLES:
        keep.pop()
    if kind == "is" and len(keep) < len(words) and fold(words[len(keep)]) not in ("from", "here", "by", "btw", "again"):   # "I'm Austin based"
        return ""
    return " ".join(w if w[0].isupper() or fold(w) in PARTICLES else w.title() for w in keep).strip(" .'-")


def sender(name):
    """The name in the sender of an email, without what a program or a phone puts around it: "Mark via LinkedIn", "Mark's iPhone", "Mark (work)"."""
    name = re.sub(r"\s+(?:via|on behalf of|from|at)\s.*$|\s*[(\[|].*$", "", str(name or ""), flags=re.I).strip()
    name = re.sub(r"['’]s? (?:iphone|ipad|galaxy|phone|android|mac\w*|laptop)\b.*$", "", name, flags=re.I)
    return "" if re.search(r"(?i)\b(?:no[- ]?reply|reply|user|meetings?|webinars?|customer|gmail|outlook|icloud|yahoo)\b", name) else name.strip()


MYSELF = {"me", "you", "i", "myself", "ich", "yo", "moi", "eu", "io", "ik"}   # how a chat that was typed up by hand names the reader


def self_names(theirs, stamp, readers=None):
    """[{"name", "text", "at", "n", "nick"}] for each name they gave themselves in the chat, the first time they did. nick marks what others call them, which can be anything.
    readers: how the chat names everybody else, so that "Good night, Anna" isn't taken for their own name."""
    found, called = {}, [r for r in readers or [] if looks_like_name(r) and fold(r) not in MYSELF]
    for i, m in theirs:
        text = m["text"][:4000].replace("’", "'")
        for rx, kind in SELF:
            for hit in rx.finditer(text):
                if QUOTED.search(text[:hit.start()]) or kind == "is" and re.match(r"(?:.*\b)?(?:this is|it'?s|it is)\b", hit.group(0), re.I | re.S) and SOMEBODY_ELSE.search(text):
                    continue
                whose = kind == "sign" and readers is not None and not called   # nobody knows whether that is the reader
                name = _name_in(hit.group(1).split(), text[hit.end(1):], "is" if kind == "sign" else kind)
                if name and kind != "says so" and any(name_relation(name, r)[0] is True or fold(name.split()[0]) == fold(r.split()[0]) or kind == "sign" and fold(name)[:3] == fold(r)[:3] for r in called):
                    continue
                if name and looks_like_name(name) and not FILMS.search(name) and not any(fold(k) == fold(name) for k in found):
                    found[name] = {"name": name, "text": clues.quote(text, hit, 30), "at": stamp(m), "day": clues.when(m, i) if m.get("at") else "", "n": i + 1, "nick": kind == "nick", "aside": kind in ("is", "sign"), **({"whose": True} if whose else {})}
    return list(found.values())[:12]


def compare_said(said, claimed):
    """Signals when the names they used for themselves don't fit together, or don't fit the one you were given."""
    out, unsure, said = [], [x for x in said if x.get("whose")], [x for x in said if not x.get("nick") and not x.get("whose")]
    shown = lambda x: f"\"{x['name']}\"" + (f" ({x['day']})" if x.get("day") else "")   # noqa: E731
    for x in said:
        verdict, how = name_relation(x["name"], claimed) if claimed else (None, "")
        first = fold(claimed.split()[0]) if claimed else ""
        if verdict is False and x.get("aside") and first and re.search(rf"\b{re.escape(first)}\b", fold(x["text"])):   # "this is Emma. Mark is sleeping"
            x["else"] = True
            out.append({"level": "info", "text": f"Somebody wrote \"{x['text']}\"" + (f" ({x['day']})" if x.get("day") else "") + ", so perhaps another person had the phone. Ask about it"})
        elif verdict is False:
            out.append({"level": "warn", "tag": "name", "n": x.get("n"), "short": f"Calls themselves \"{x['name']}\"", "text": f"In the chat they called themselves {shown(x)}, but the name you were given is {claimed}." + (" The first name is the same, so ask about the surname" if how == "surname" else " A nickname, a second first name or an English name explains it, so read the message and ask")})
    for x in unsure:
        if claimed and name_relation(x["name"], claimed)[0] is False:
            out.append({"level": "info", "text": f"A message ends with the name \"{x['name']}\"" + (f" ({x['day']})" if x.get("day") else "") + f". If that isn't you, ask who {x['name']} is. People who write to many others mix up their names"})
    if not out:
        for i, a in enumerate(said):
            b = next((b for b in said[i + 1:] if name_relation(a["name"], b["name"])[0] is False), None)
            if b:
                out.append({"level": "warn", "tag": "name", "n": b.get("n"), "short": f"Calls themselves \"{b['name']}\"", "text": f"They gave themselves different names in the chat: {shown(a)} and {shown(b)}. Read both messages"})
                break
    return out[:3]


# ---------------------------------------------------------------- the name inside an address or username

WORDS = set("""travel travels drilling photo photos music fitness trading trader crypto invest investment shop store design designs studio studios world group online global art life style home family love lover official business work office support sales team
    coach gaming games gamer sports football soccer cars bikes food kitchen garden beauty hair nails media marketing agency consulting services solutions engineer doctor nurse army navy marine lawyer teacher pilot captain""".split())


def inside(text):
    """(name, sure) for the name in peter.lindqvist88@mail.example or mary_smith, or ("", False). Sure means that both halves are on the lists of American names. A surname from
    elsewhere isn't, so in an email address a well-known first name is enough for a guess."""
    table, parts = clues.names(), [p for p in re.split(r"[._-]+", re.sub(r"\d+", "", str(text or "").split("@")[0].split("+")[0].lower())) if p]
    parts = [p for p in parts if p not in ("the", "mr", "mrs", "ms", "dr", "real", "official", "private", "personal", "mail", "email", "contact", "info", "sail", "life", "fit")]
    if not 2 <= len(parts) <= 3 or len(parts[0]) < 3 or len(parts[-1]) < 3 or any(p in WORDS or p in NOT_NAMES for p in parts):
        return "", False
    first, last = parts[0], parts[-1]
    if first not in table["first"] and last in table["first"] and first in table["last"]:
        first, last = last, first
    sure = first in table["first"] and last in table["last"]
    guess = "@" in str(text) and len(last) >= 5 and table["first"].get(first, 0) >= 100
    return (f"{first} {last}".title(), sure) if sure or guess else ("", False)


TRADES = set("""academy accounting agency apparel appliances architects art arts auto autos automotive bakery balloons banking bar barber barbers barbershop beauty benz bikes bistro bookings booking books boutique boutiques brands bridal builders building burger burgers
    cab cabs cafe cakes calendar candles care cars carpet carpets cars cash catering center centre ceramics chocolates church clean cleaners cleaning clinic closet clothes clothing club coaching coffee collection company computers concierge confirmation construction consultancy
    consultant consulting contractor contractors cosmetics couture crafts creations creative creatives crypto cuisine customer cuts dance deals decor delivery deliveries deli dental dentist dentistry department design designer designs desk detailing diamonds digital diner direct
    donuts driving drycleaning education electric electrical electronics email engineering entertainment estate estates events exchange exports fabrics family farm farms fashion fashions finance financial fitness flooring florist flowers foods foto fotografie freight fruit funeral
    furniture gallery games garage garden gardens gifts glam glass global gold graphics grill grocery grooming gym hair haircare hairdresser handmade handyman hardware health healthcare holidays home homes hotel hotels housekeeping imports info innovations insurance interiors
    invitation it jewellers jewellery jewelry juice kennels kitchen kitchens lab laboratory landscaping lash lashes laundry leather legal lighting limo limousine lingerie loans logistics lounge luxury mail maintenance management manager market marketing marketplace massage
    mechanic media medical meals mexicano mobile mobiles motors movers moving music nail nails news newsletter nursery office online optical optics organic organics outlet painting paints paper parties party pastries paving peach performance perfume perfumes pets petshop pharmacy
    phones photo photobooth photography photos physio pictures pizza pizzeria planner planning plumbing pools press print printing printers prints productions products properties property quilts radio realtor realty records recovery recruiting recruitment removals rental rentals repair
    repairs restaurant resort roofing rugs sales salon salons sandwiches school scrubs security sender service services shoes shop shoppe shopping sign signs skincare smile snacks soap soaps software solar solution solutions spa sport sports staff staffing stationery stitch storage
    store stores studio studios style styles styling support supplies supply sweets system systems tailor tailoring tailors tattoo tattoos taxi taxis tea team tech technologies technology textiles therapy tickets tires tours towing toys trade traders trading trainer training transport transportation
    travel travels treats trucking tutoring tutor upholstery valet vape veterinary videos videography village vintage wallpaper warehouse watches web wedding weddings welding wellness wholesale wigs windows wines wood woodwork works workshop yoga
    account alert alerts notification notifications noreply notice update updates verification invoice billing payment payments reminder admin administrator webmaster newsletters info contact helpdesk reservations reception headquarters embassy command unit
    boutique rabbit crystal clean mom mum dad daddy mommy mama papa grandma grandpa auntie uncle hubby wifey boy girl guy man woman lady kids baby""".split())


PLACES_AND_FLOWERS = UNCLEAR | {"victoria", "lily", "rose", "ruby", "jade", "pearl", "amber", "crystal", "daisy", "ivy", "jasmine", "mercedes", "bella", "luna", "stella", "royal", "star", "sky", "iris", "violet", "ginger", "coco", "eden"}


def no_person(name):
    """Whether a name on a message or a business account is that of a shop, a service or a team: "Lily Boutique", "Google Calendar", "Riverside Dental"."""
    words = [fold(w).strip(".,'") for w in re.split(r"[\s/&|-]+", str(name or "")) if w]
    odd = lambda w: len(w) > 6 and re.search(r"(?:ing|tion|tions|ment|ments|ology|wear|ware|shop|store|works)$", w) and w not in clues.names()["last"] and w not in clues.names()["first"]   # noqa: E731
    if len(words) == 2 and words[0] in clues.names()["first"] and words[1] in clues.names()["last"] and words[0] not in PLACES_AND_FLOWERS:   # Kevin Wood, Linda Church
        return False
    return bool(clues.NO_PERSON.search(str(name or "")) or words and words[0] == "the" or any(w in TRADES and (k or len(words) == 1) or odd(w) for k, w in enumerate(words)))


def person(name):
    """How sure it is that a name on a business account is a person's: "sure" for Mark Webb, "maybe" for one word or a surname that isn't on the list, "" for a shop or an organisation."""
    words = [w for w in str(name or "").split() if fold(w).strip(".,") not in TITLES | {"jr", "sr", "ii", "iii", "md", "phd"}]
    if not looks_like_name(name) or not 1 <= len(words) <= 4 or no_person(name):
        return ""
    table, first, last = clues.names(), fold(words[0]).strip(".,'"), fold(words[-1]).strip(".,'")
    if first not in table["first"]:
        return ""
    if len(words) == 2 and no_person(" ".join(words)):
        return ""
    if len(words) > 1 and (last in table["last"] or re.fullmatch(r"[A-Z]\.?", words[-1])):
        return "sure"
    return "" if first in NOT_NAMES or len(words) > 1 and first in UNCLEAR else "maybe"


# ---------------------------------------------------------------- what an account was called before

def renamed(site, u, earlier, claimed, usernames=True):
    """(level, sentence) about the names an account had before. earlier is [(name, until)], newest first."""
    was = [(n, t) for n, t in earlier if n and fold(n) != fold(u)]
    if not was:
        return None
    if usernames:
        was = list({n.lower(): (n, t) for n, t in reversed(was)}.values())[::-1]   # going back to an old name and forth again adds none
        shown = ", ".join(f"@{n}" + (f" (until {t})" if t else "") for n, t in was[:4]) + (f" and {len(was) - 4} more" if len(was) > 4 else "")
        root = lambda n: re.sub(r"[\W_]", "", re.sub(r"^www\.", "", n.lower()).split(".")[0])   # noqa: E731  markwebb.com and markwebb.dev
        return ("warn" if len({root(n) for n, _ in was} - {root(u)}) >= 3 else "info", f"The {site} account @{u} was called {shown} before. People do rename accounts, but accounts that are sold or taken over change their name too")
    other = [(n, t) for n, t in was if len(n.split()) >= 2 and looks_like_name(n) and fold(n.split()[0]) in clues.names()["first"] and claimed and names_match(n, claimed) is False]
    if other:
        return "info", f"The {site} account @{u} was shown as \"{other[0][0]}\"" + (f" until {other[0][1]}" if other[0][1] else "") + " before. Names on this site are often made up"
    return None


# ---------------------------------------------------------------- what changed since the last check

DATING = {"Tinder", "Bumble", "Hinge", "OkCupid", "Badoo", "Plenty of Fish", "Match", "Lovoo", "Taimi", "Grindr", "Feeld"}   # people close those when they met somebody


NO_OWNER = set("""merry out off back closed bye gone fishing proud father mother dad mum mom grandpa grandma rip vibes only good team number soon santa birthday the big little mama papa daddy mister lady boss moving sold sale available busy sleeping working offline vacation holiday photography
    blessed forever always never life world dream dreams believe strong warrior king queen angel baby""".split())


def another(x, y, shop=False):
    """Whether a new name is somebody else's. A nickname, a joke for the holidays, a short form or a marriage isn't."""
    x, y = (" ".join(re.sub(r"[^\w\s.'’&-]", " ", re.sub(r"\s*[|(@/•·~].*$", "", n)).split()) for n in (x, y))
    verdict, how = name_relation(x, y) if x and y else (None, "")
    if not shop and any(fold(w).strip(".,!'") in NOT_NAMES | NO_OWNER for w in y.split()):   # Happy New Year, On vacation, Gone Fishing
        return False
    return verdict is False and how != "surname" and (len(x.split()) > 1 or shop) and len(y.split()) > 1


def changes(old, new, today):
    """What is different on their accounts since the last run: [{"on", "since", "level", "text", "platform", "handle", "url"}]. Only answers count: an account whose
    check failed this time isn't called gone."""
    out, since = [], str(old.get("generated") or "")[:10]
    before = {(p.get("platform"), str(p.get("handle")).lower()): p for p in old.get("profiles") or [] if isinstance(p, dict)}
    now = {(p.get("platform"), str(p.get("handle")).lower()): p for p in new.get("profiles") or [] if isinstance(p, dict)}
    fine = {str(c.get("name")).lower() for c in new.get("checks") or [] if c.get("status") == "ok"}

    def add(p, level, text):
        out.append({"on": today, "since": since, "level": level, "text": text, "platform": p.get("platform"), "handle": p.get("handle"), "url": p.get("url") or ""})

    for key, a in before.items():
        b, who = now.get(key), f"{a.get('platform')} @{a.get('handle')}"
        if a.get("platform") in ("Well-known people", "Earlier X names", "Reddit archive"):
            continue
        if b is None:
            if f"{a.get('platform')} @{a.get('handle')}".lower() in fine:
                add(a, "info" if a.get("platform") in DATING else "warn", f"{who} is gone since your check on {since}. It was closed, renamed or banned" if since else f"{who} is gone. It was closed, renamed or banned")
            continue
        for field, what in (("name", "the name"), ("place", "the place")):
            x, y = str(a.get(field) or "").strip(), str(b.get(field) or "").strip()
            if x and y and fold(x) != fold(y):
                add(b, "warn" if field == "name" and another(x, y) else "info", f"{who} changed {what} from \"{x}\" to \"{y}\" since your check on {since}")
        x, y = a.get("age"), b.get("age")
        if isinstance(x, int) and isinstance(y, int) and not 0 <= y - x <= 1 + max(0, (datetime.fromisoformat(today) - datetime.fromisoformat(since)).days // 365 if since else 0):
            add(b, "warn", f"{who} changed the age from {x} to {y} since your check on {since}")
    whats = {w.get("number"): str(w.get("name") or "") for w in old.get("whatsapp") or []}
    for w in new.get("whatsapp") or []:
        x, y = whats.get(w.get("number")), str(w.get("name") or "")
        if x and y and fold(x) != fold(y):
            add({"platform": "WhatsApp", "handle": w["number"], "url": ""}, "warn" if another(x, y, shop=True) else "info", f"The WhatsApp account of {w['number']} changed its name from \"{x}\" to \"{y}\" since your check on {since}")
    return out


# ---------------------------------------------------------------- the table

def fullness(name):
    """How much of a name is written out: "Peter Lindqvist" more than "Peter L." and "Engr Mark W."."""
    words = [w for w in name.replace(".", " ").split() if fold(w) not in TITLES]
    return sum(len(w) > 1 for w in words), len("".join(words)), -len(name)


def table(claimed, names, trusted, independent):
    """Every name that came up, one row for each person it can be: [{"name", "also", "how", "level", "from", "note"}]. trusted says whether a source can be tied to them,
    independent puts sources in words. The ones that don't fit come first."""
    groups = []
    for n in names:
        if not looks_like_name(n.get("name")) or not trusted(n) and not person(re.sub(r"(?<=[a-z])(?=[A-Z])", " ", n["name"])):   # "Blinding City Lights" on a stranger's page is no name
            continue
        home = next((g for g in groups if name_relation(n["name"], g["name"])[0] is True and name_relation(g["name"], n["name"])[0] is True), None)
        if home is None:
            groups.append({"name": n["name"], "members": [n]})
            continue
        home["members"].append(n)
        home["name"] = max(home["name"], n["name"], key=fullness)
    rows = []
    for g in groups:
        verdict, how = name_relation(g["name"], claimed) if claimed else (None, "")
        sure = [m for m in g["members"] if trusted(m) and not m.get("weak")]
        spelled = sorted({m["name"] for m in g["members"]} - {g["name"]}, key=str.lower)
        rows.append({"name": g["name"], "also": spelled[:6], "how": HOW[how] if claimed and how not in ("other", "same") else "", "level": "" if verdict is True else "open" if verdict is None or not sure else "warn" if how == "surname" or len(independent(sure)) < 2 else "bad",
                     "from": [f[:1].upper() + f[1:] for f in independent(g["members"])[:6]], "note": "" if sure or verdict is True else "They said that others call them that" if all(str(m["source"]).startswith("What others call them") for m in g["members"]) else "That is only a guess from the way an address is written" if all("itself" in str(m.get("site")) for m in g["members"]) else "One word, so it can be a nickname, a shop or somebody else" if all(m.get("weak") for m in g["members"]) else "Only accounts with a common username say this, and strangers share those"})
    order = {"bad": 0, "warn": 1, "open": 2, "": 3}
    return sorted(rows, key=lambda r: (order[r["level"]], -len(r["from"]), r["name"].lower()))[:20]


def earlier_names(profiles):
    """[{"now", "was", "site", "until"}] for every account that had another username or shown name before."""
    return [{"now": p["handle"], "site": p["platform"], "was": str(w[0]), "until": str(w[1] or ""), "user": bool(w[2])} for p in profiles or [] for w in p.get("earlier") or [] if len(w) == 3][:40]
