"""What a site or a Telegram channel says about itself: promised profits, how old it claims to be, licences, company numbers and the numbers and addresses on it.

The program never opens the site. The words come from copies others made: the picture on urlscan.io, the web archives, and the saved page on urlscan.io with a free key.
"""

import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import urllib.parse
from datetime import date

from common import plural

E = None   # enrich.py puts itself here

MOST = 60_000   # letters of a page that are read

# Said to warn people, or to say the opposite
WARNS = re.compile(r"\b(?:not|never|no|nobody|no one|cannot|can't|don't|doesn't|isn't|aren't|beware|avoid|warning|scams?|scammers?|fraud\w*|false\w*|illegal\w*|anyone (?:who|that)|if (?:someone|anyone|somebody|a (?:site|broker|firm))|promis(?:es|ing) (?:you )?|unrealistic|too good|red flags?|claims?)\b[^.!?\n]{0,60}$", re.I)
_GAIN = r"(?:profits?|returns?|roi|income|earnings?|interest|gains?|payouts?|yields?)"
_EACH = r"(?:daily|weekly|hourly|(?:per|a|each|every) (?:day|week|hour)|(?:after|in|within|for) \d{1,3} (?:hours?|hrs?|days?))"
PROMISES = (   # (words, what to call it, how serious)
    (rf"\bguarante\w+ (?:(?:daily|weekly|monthly|high|fixed|passive|stable|minimum|steady|100%) )*{_GAIN}\b|\b{_GAIN} (?:is |are )?(?:100 ?% )?guaranteed\b", "guaranteed profit", "bad"),
    (rf"\b\d{{1,4}}(?:[.,]\d+)? ?% (?:(?:guaranteed|fixed|net|total|{_GAIN}) ){{0,2}}{_EACH}(?: {_GAIN})?\b", "a fixed profit every day or week", "bad"),
    (r"\bdouble (?:your|ur) (?:money|bitcoins?|btc|crypto\w*|coins?|investments?|deposits?|usdt|eth|capital)\b|\b(?:send|deposit) [\w.$]{1,12} ?(?:btc|eth|usdt|bitcoins?)? (?:and|to) (?:get|receive) [\w.$]{1,12} ?(?:btc|eth|usdt|bitcoins?)? back\b", "doubling your money", "bad"),
    (rf"\b(?:risk[- ]?free|zero[- ]risk|no[- ]risk|without (?:any )?risk) (?:\w+ )?(?:invest\w+|trad\w+|{_GAIN})\b|\b(?:invest\w*|trad\w+|{_GAIN}) (?:with|at) (?:no|zero) risk\b", "profit without risk", "warn"),
    (r"\b(?:pay|settle|clear|deposit) (?:the |your |a |an )?(?:\d+ ?% )?(?:withdrawal|release|verification|tax|clearance|unlock\w*|upgrade) (?:fee|tax|charge|deposit)s?\b[^.!?\n]{0,40}\b(?:before|to|in order to)\b[^.!?\n]{0,20}\bwithdraw\w*", "a fee before you can take money out", "bad"),
    (r"\b(?:our|contact|message|dm|text|ask) (?:\w+ ){0,2}(?:account|expert|professional|senior|personal) (?:account )?(?:managers?|traders?|mentors?) (?:will |to |can )?(?:trade|help you (?:trade|earn|invest)|start (?:earning|trading|investing))", "a manager who trades for you", "warn"),
)
# The wording of ready-made investment sites. One of these is on many honest pages, several together are not.
KIT_WORDS = {name: re.compile(rx, re.I) for name, rx in (
    ("investment plans", r"\b(?:investment|mining|trading|our|starter|basic|silver|gold|vip|premium) (?:plans?|packages?)\b[^.!?]{0,60}(?:\d ?%|[$€£] ?\d|\bdays?\b|\bhours?\b|\bmin(?:imum)?\b)|\b(?:our )?(?:investment|mining) (?:plans|packages)\b"),
    ("a percentage after so many days", r"\d ?% ?(?:roi )?(?:daily|weekly|hourly|after|for|in|every|per|x) ?(?:\d+ )?(?:days?|hours?|weeks?|day)?\b|\b(?:duration|term|period)\b[ :]{0,3}\d+ ?(?:days?|hours?|weeks?)"),
    ("a commission for bringing others", r"\b(?:referral|affiliate|level|partner) (?:commissions?|bonus(?:es)?|rewards?|earnings?)\b|\b\d+ ?% (?:referral|affiliate)|\brefer(?:ral)? (?:program|link)\b"),
    ("payment by Perfect Money or Payeer", r"\bperfect ?money\b|\bpayeer\b|\bepay\b"),
    ("cloud mining", r"\bcloud ?mining\b|\bstart mining\b|\bmining (?:farm|power|contracts?)\b"),
    ("instant withdrawals", r"\b(?:instant|automatic|fast|quick|unlimited) (?:withdraw\w*|payouts?|payments?)\b"),
    ("a count of investors and payouts", r"\b(?:total|last|latest|recent) (?:invest(?:ors|ments?|ed)|deposit(?:s|ed)?|withdraw(?:als?|n)|payouts?|members|paid)\b|\b(?:days online|running days|active investors|members? online|people invested)\b"),
    ("profit for doing nothing", r"\bpassive (?:income|earnings?)\b|\bearn (?:money )?(?:while you sleep|\d+ ?%)|\b(?:daily|weekly|stable|steady|high|maximum) (?:profits?|income|returns?|earnings?)\b|\bstart earning\b"),
    ("our investors", r"\bour (?:valued |esteemed )?investors\b|\b(?:professional|expert|experienced) traders\b|\baccount managers?\b"),
    ("deposit first", r"\b(?:make|minimum|min\.?|first|your) (?:a )?(?:deposit|investment)\b[^.!?\n]{0,25}[$€£]? ?\d|\bfund your account\b|\bminimum (?:deposit|investment|invest)\b"),
)}
MONEY_TALK = re.compile(rf"\b(?:invest\w*|trad(?:e|es|ing|ers?)|plans?|{_GAIN}|crypto\w*|bitcoins?|btc|usdt|forex|min(?:ing|ers?)|stak(?:e|ing)|capital)\b", re.I)
SALE = re.compile(r"\b(?:off|discount|sale|cash ?back|apr|apy|loans?|mortgages?|savings account|commission|vat|battery|charge)\b", re.I)
SINCE = re.compile(r"\b(?:(?:we|company|firm|team|trusted|serving|operating|business|brokers?|leaders?|trading|traders|investors|clients|customers|experience|online|excellence|services?)\b[^.!?\n\d]{0,30}\bsince|(?:was |were )?(?:founded|established|launched|incorporated|est\.?|estd\.?)(?: in| on)?(?: [A-Z][a-z]+)?(?: \d{1,2},?)?) ((?:19|20)\d\d)\b", re.I)
REGULATORS = {"FCA": "the UK's FCA", "Financial Conduct Authority": "the UK's FCA", "CySEC": "Cyprus's CySEC", "ASIC": "Australia's ASIC", "FINRA": "the US body FINRA", "CFTC": "the US regulator CFTC", "NFA": "the US body NFA", "SEC": "the US regulator SEC", "FinCEN": "the US agency FinCEN", "BaFin": "Germany's BaFin",
              "FINMA": "Switzerland's FINMA", "MAS": "Singapore's MAS", "FSCA": "South Africa's FSCA", "IFSC": "Belize's IFSC", "CBI": "Ireland's central bank", "DFSA": "Dubai's DFSA", "VARA": "Dubai's VARA"}
WHERE_TO_ASK = {"the UK's FCA": "https://register.fca.org.uk/", "Cyprus's CySEC": "https://www.cysec.gov.cy/en-GB/entities/", "Australia's ASIC": "https://connectonline.asic.gov.au/", "the US body FINRA": "https://brokercheck.finra.org/", "the US body NFA": "https://www.nfa.futures.org/basicnet/",
                "the US regulator CFTC": "https://www.nfa.futures.org/basicnet/", "the US regulator SEC": "https://www.sec.gov/check-your-investment-professional", "the US agency FinCEN": "https://www.fincen.gov/msb-state-selector", "Germany's BaFin": "https://portal.mvp.bafin.de/database/InstInfo/",
                "Switzerland's FINMA": "https://www.finma.ch/en/finma-public/authorised-institutions-individuals-and-products/", "Singapore's MAS": "https://eservices.mas.gov.sg/fid", "South Africa's FSCA": "https://www.fsca.co.za/Fais/Search_FSP.htm"}
REGULATED = re.compile(r"\b(?i:regulated|licen[cs]ed|authori[sz]ed|registered|supervised|approved)\b[^.!?\n]{0,60}?\b(?:by|with|under|By|With|Under)\b[^.!?\n]{0,60}?(" + "|".join(sorted(map(re.escape, REGULATORS), key=len, reverse=True)) + r")\b")
UK_NUMBER = re.compile(r"\b(?:company|registration|registered|reg\.?|companies house)(?: (?:registration|registered|house|in (?:england|scotland|wales)(?: (?:and|&) wales)?))*(?: ?(?:number|no|nr|num)\.?| ?#)?[ :.#]{0,4}((?:SC|NI|OC|SO|NC)?\d{6,8})\b", re.I)
UK_TALK = re.compile(r"\b(?:england|wales|scotland|london|united kingdom|uk|companies house|ltd|limited)\b", re.I)
EMAIL = re.compile(r"(?<![\w.@/-])[\w.+-]{2,40}@[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,12}\b", re.I)
PHONE = re.compile(r"(?<![\w/.=-])\+\d[\d ().-]{8,18}\d(?![\w/-])")
WALLET = re.compile(r"(?<![\w/])(?:0x[0-9a-fA-F]{40}|T[1-9A-HJ-NP-Za-km-z]{33}|bc1[a-z0-9]{25,60}|[13][1-9A-HJ-NP-Za-km-z]{25,34})(?![\w])")
HANDLE = re.compile(r"(?<![\w.@/])@[A-Za-z][A-Za-z0-9_]{4,31}\b(?!\.)|(?<=t\.me/)[A-Za-z][A-Za-z0-9_]{4,31}\b")


CODE = re.compile(r"(?i)<(script|style|noscript|svg|template)\b|<!--")
CODE_ENDS = {t: re.compile(rf"(?i)</{t}\s*>") for t in ("script", "style", "noscript", "svg", "template")} | {"!": re.compile("-->")}


def without_code(page):
    """Goes through the page once. The people who make these pages could otherwise write one that keeps this busy for minutes."""
    out, at, open_ended = [], 0, set()
    for m in CODE.finditer(page):
        kind = (m.group(1) or "!").lower()
        if m.start() < at or kind in open_ended:
            continue
        end = CODE_ENDS[kind].search(page, m.end())
        if not end:
            open_ended.add(kind)
            continue
        out.append(page[at:m.start()])
        at = end.end()
    return " ".join(out + [page[at:]])


def plain(page):
    """The words of a page, without its code."""
    text = without_code(str(page or "")[:3_000_000])
    links = " ".join(re.findall(r"(?i)href=[\"'](?:mailto:|tel:|https?://(?:t\.me|wa\.me)/)[^\"']{3,80}", text))   # an address can be behind a button
    text = html.unescape(re.sub(r"(?i)</?(?:p|div|br|li|h\d|tr|td|section|footer|header|title)\b[^<>]*>", "\n", text) if "<" in text else text)
    text = re.sub(r"<[^<>]{0,2000}>", " ", text)
    links = re.sub(r"(?i)href=[\"'](mailto:|tel:|https?://(?=t\.me/)|https?://wa\.me/)", lambda m: " +" if "wa.me" in m.group(1) else " ", urllib.parse.unquote(links))
    return re.sub(r" ?\n[ \n]*", "\n", re.sub(r"[^\S\n]+", " ", text + "\n" + links)).strip()[:MOST]


def words_of(text, m, around=45):
    lo = max(text.rfind("\n", 0, m.start()) + 1, m.start() - around)
    end = text.find("\n", m.end())
    hi = min(len(text) if end < 0 else end, m.end() + around)
    return ("…" if lo and text[lo - 1] != "\n" else "") + " ".join(text[lo:hi].split()) + ("…" if hi < len(text) and text[hi] != "\n" else "")


def promises(text):
    """[(what is promised, how serious, the words)], each kind once."""
    out = []
    for rx, what, level in PROMISES:
        for m in re.finditer(rx, text, re.I):
            before, near = text[max(0, m.start() - 80):m.start()], text[max(0, m.start() - 60):m.end() + 60]
            if WARNS.search(before.split("\n")[-1]) or re.search(r"^[^.!?\n]{0,30}\b(?:scams?|fraud|not|isn't|aren't)\b", text[m.end():], re.I):
                continue
            if what.startswith("a fixed") and (not MONEY_TALK.search(near) or SALE.search(near)):
                continue
            out.append((what, level, words_of(text, m)))
            break
    return out


def real_wallet(a):
    """Old Bitcoin and Tron addresses carry a checksum, which tells them from the other long codes in a page."""
    if a.startswith(("0x", "bc1")):
        return True
    n = 0
    for ch in a:
        n = n * 58 + "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz".index(ch)
    raw = n.to_bytes(25, "big") if n < 1 << 200 else b""
    return len(raw) == 25 and hashlib.sha256(hashlib.sha256(raw[:21]).digest()).digest()[:4] == raw[21:]


def digits(s):
    return re.sub(r"\D", "", str(s or ""))


def uk_company(number):
    """(name, active or not, year) of the British company with this number, or None when there is none."""
    n = number.upper() if number[:2].isalpha() else number.zfill(8)
    status, page, _ = E.look("https://find-and-update.company-information.service.gov.uk/company/" + n, as_json=False, timeout=20, pick=plain)
    if status == 404:
        return None
    text = str(page)
    name, state = re.search(r"([^\n]{2,160})\n+Company number", text), re.search(r"Company status\s+(Active|Open|Registered|Dissolved|Closed|Removed|Liquidation|Receivership|Converted ?/ ?Closed|In Administration|Voluntary Arrangement|Insolvency Proceedings)\b", text)
    if status != 200 or not name or n not in text:
        raise RuntimeError(f"HTTP {status}" if status != 200 else "the answer couldn't be read")
    year = re.search(r"Incorporated on\s+\d{1,2} \w+ (\d{4})", text)
    return " ".join(name.group(1).split()), (state.group(1) if state else ""), year.group(1) if year else ""


def same_firm(name, text, domain):
    """Whether the name in the register is also on the page, or in its address."""
    parts = [w for w in re.findall(r"[a-z0-9]{3,}", name.lower()) if w not in ("ltd", "limited", "plc", "llp", "the", "and", "company", "group", "uk", "services", "holdings", "international", "global")]
    page = text.lower() + " " + domain.lower()
    return not parts or sum(p in page for p in parts) >= max(1, len(parts) * 0.6)


def read(text, r, case, what="site", ours=()):
    """Adds what the words of a site or channel say about it to r. ours: (kind, value) of everything known about the person."""
    domain, found, signals = r.get("domain") or "", {}, r["signals"]
    said = promises(text)
    if said:
        worst = "bad" if any(level == "bad" for _, level, _ in said) else "warn"
        names = " and ".join([", ".join(w for w, _, _ in said[:-1]), said[-1][0]] if len(said) > 1 else [said[0][0]])
        signals.append(E.sig(worst, f"The {what} promises {names}: \"{said[0][2]}\". No honest investment can promise that", "reports" if worst == "bad" else ""))
    kit = [name for name, rx in KIT_WORDS.items() if rx.search(text)] if what == "site" else []
    if (len(kit) >= 4 or len(kit) == 3 and any("Payeer" in k for k in kit)) and not said:
        signals.append(E.sig("warn", f"The site reads like the ready-made investment sites that fraudsters use: {', '.join(kit[:4])}. Some honest firms use a few of these words too, so look at who stands behind it", "young"))
    # how old it claims to be
    if what == "site" and re.match(r"\d{4}", r.get("registered") or ""):
        born, claims = int(r["registered"][:4]), [(int(m.group(1)), m) for m in SINCE.finditer(text)]
        early = min(((y, m) for y, m in claims if 1900 <= y <= date.today().year), default=None, key=lambda x: x[0])
        if early and born - early[0] >= 2 and date.today().year - born <= 2:
            signals.append(E.sig("warn", f"The site says \"{words_of(text, early[1], 30)}\", but its address was only registered on {r['registered']}. A firm can change its address, so ask what the old one was", "young"))
    # who watches over it
    seen = {}
    for m in REGULATED.finditer(text):
        who = REGULATORS[next(k for k in REGULATORS if k.lower() == m.group(1).lower())]
        if not WARNS.search(text[max(0, m.start() - 60):m.start()].split("\n")[-1]) and not re.search(r"\b(?:not|isn't|un)\b", m.group(0), re.I):
            seen.setdefault(who, m)
    if seen:
        who = list(seen)[:3]
        signals.append(E.sig("info", f"The {what} says it is licensed or registered with {who[0] if len(who) == 1 else ', '.join(who[:-1]) + ' and ' + who[-1]}. Anyone can write that. Look the firm up there, and compare the web address in the register with this one"))
        r.setdefault("links", []).extend({"label": "Ask " + re.sub(r"^(?:the )?(?:\w+'s |US \w+ )", "", w), "url": WHERE_TO_ASK[w]} for w in who if w in WHERE_TO_ASK)
    if what == "site" and UK_TALK.search(text) and (m := next((m for m in UK_NUMBER.finditer(text) if UK_TALK.search(text[max(0, m.start() - 160):m.end() + 160])), None)):
        E.check(f"Company number on {domain}", number_on_page, m.group(1), text, domain, r)
    # how to reach them
    own = {(k, digits(v)[-9:] if k == "phone" else str(v).lower().lstrip("@")) for k, v in ours if v}
    mails = [x.lower().strip(".") for x in dict.fromkeys(EMAIL.findall(text)) if not re.search(r"\.(?:png|jpe?g|gif|svg|webp|css|js)$|@(?:example|sentry|domain|email|yourdomain|2x)\b", x, re.I)]
    phones = [p for p in dict.fromkeys(" ".join(x.split()) for x in PHONE.findall(text)) if 10 <= len(digits(p)) <= 15]
    phones = [p for i, p in enumerate(phones) if digits(p) not in [digits(q) for q in phones[:i]]]
    wallets = [w for w in dict.fromkeys(WALLET.findall(text)) if real_wallet(w)]
    handles = [h.lstrip("@") for h in {h.lstrip("@").lower(): h for h in reversed(HANDLE.findall(text))}.values() if h.lstrip("@").lower() not in ("joinchat", "share", "addstickers", "username", "gmail", "everyone", "channel", "here", (r.get("channel") or "").lower())]
    for kind, label, rows in (("email", "Email on it", mails), ("phone", "Number on it", phones), ("wallet", "Wallet on it", wallets), ("handle", "Telegram on it", handles if what != "site" or "t.me" in text else [])):
        if rows:
            found[kind] = rows[:5]
            r["facts"].append(E.fact(label, ", ".join(rows[:3]) + (f" and {len(rows) - 3} more" if len(rows) > 3 else "")))
            theirs = [x for x in rows if (kind, digits(x)[-9:] if kind == "phone" else x.lower()) in own]
            if theirs:
                signals.append(E.sig("warn", f"The {what} has the same {dict(email='email address', phone='phone number', wallet='wallet', handle='Telegram name')[kind]} on it as the person you are checking: {theirs[0]}. So they run it, or work with whoever does", "trail"))
    if what == "site" and said and (free := next((x for x in mails if x.split("@")[1] in E.FREE_MAIL), None)):
        signals.append(E.sig("warn", f"It wants people to invest, but its address for questions is a free one, {free}. A real firm writes from its own site", "young"))
    if found:
        r["on_it"] = found
    return said, found


def number_on_page(number, text, domain, r):
    firm = uk_company(number)
    link = {"label": "Companies House", "url": "https://find-and-update.company-information.service.gov.uk/company/" + (number.upper() if number[:2].isalpha() else number.zfill(8))}
    if firm is None:
        r["signals"].append(E.sig("warn", f"The company number on the site ({number}) isn't in the British company register. Compare the number with the page: it was read from a copy", "reports"))
    else:
        name, state, year = firm
        r["facts"].append(E.fact("Company number on it", f"{number}: {name}" + (f", {state.lower()}" if state else "") + (f", since {year}" if year else "")))
        r.setdefault("links", []).append(link)
        if not same_firm(name, text, domain):
            r["signals"].append(E.sig("warn", f"The company number on the site ({number}) belongs to {name}, a name that isn't on the page. Fake firms borrow the numbers of real ones", "copies"))
        elif state and not state.lower()in ("active", "open", "registered"):
            r["signals"].append(E.sig("warn", f"The company on the site, {name}, is listed as \"{state.lower()}\" in the British company register"))


# ---------------------------------------------------------------- the words of a site, from copies others made


def from_urlscan(scans, domain):
    """The saved page on urlscan.io. Needs a free key since they ask for a login."""
    key = os.environ.get("URLSCAN_KEY")
    best = next((x for x in scans if isinstance(x, dict) and re.fullmatch(r"[0-9a-f-]{36}", str(x.get("_id"))) and str((x.get("page") or {}).get("status")) == "200" and ("." + str((x.get("page") or {}).get("domain") or "")).endswith("." + domain)), None)
    if not key or not best:
        return ""
    status, page, _ = E.look(f"https://urlscan.io/dom/{best['_id']}/", headers={"API-Key": key}, as_json=False, timeout=25, pick=plain)
    E.answered(status, 200, 404)
    return page if status == 200 else ""


def from_archive(domain, since=""):
    """(its words, which copy it was) of the newest copy of the front page in the Wayback Machine, or in Arquivo.pt when that one doesn't answer.
    since: when the address was registered. An older copy shows the site of somebody who had the address before."""
    where = urllib.parse.quote(domain, safe="")
    try:
        status, rows, _ = E.look(f"https://web.archive.org/cdx/search/cdx?output=json&limit=-1&fl=timestamp,original&filter=statuscode:200&filter=mimetype:text/html&url={where}", timeout=20)
        E.answered(status, 200)
        copy = ("https://web.archive.org/web/", rows[-1]) if isinstance(rows, list) and len(rows) > 1 else None
    except E.Offline:
        raise
    except Exception:
        status, rows, _ = E.look(f"https://arquivo.pt/wayback/cdx?output=json&sort=reverse&limit=20&filter=status:200&fl=timestamp,url,status,mime&url={where}", as_json=False, timeout=20)
        E.answered(status, 200)
        rows = [json.loads(line) for line in str(rows).splitlines() if line.startswith("{")]
        good = [(x["timestamp"], x["url"]) for x in rows if x.get("status") == "200" and "html" in str(x.get("mime"))]
        copy = ("https://arquivo.pt/wayback/", max(good)) if good else None
    if not copy or not re.fullmatch(r"\d{14}", str(copy[1][0])) or copy[1][0][:8] < since.replace("-", ""):
        return "", ""
    ts = copy[1][0]
    status, page, _ = E.look(f"{copy[0]}{ts}id_/{copy[1][1]}", as_json=False, timeout=25, pick=plain)   # id_: the page as it was, without the archive's own bar
    E.answered(status, 200, 404)
    who = "Arquivo.pt, Portugal's web archive" if "arquivo" in copy[0] else "the Wayback Machine"
    return (page, f"the copy that {who} made on {ts[:4]}-{ts[4:6]}-{ts[6:8]}") if status == 200 else ("", "")


def from_picture(path):
    if not path or not os.path.isfile(path) or not shutil.which("tesseract"):
        return ""
    run = subprocess.run(["tesseract", path, "-", "--psm", "3"], capture_output=True, timeout=60, env=dict(os.environ, OMP_THREAD_LIMIT="1"))
    text = run.stdout.decode("utf-8", "replace")
    return re.sub(r"[ \t]+", " ", text).strip()[:MOST] if len(re.findall(r"[A-Za-z]{3,}", text)) >= 8 else ""


BLOCK_PAGE = re.compile(r"suspected phishing|fccn dns fw|attention required|just a moment|verify you are human|account suspended|domain (?:is )?for sale|this site can.t be reached|index of /|access denied|403 forbidden|404 not found|parked free", re.I)


def site(r, scans, case_dir, case, ours=()):
    """Reads what a site they sent says about itself, from every copy there is."""
    domain, texts, problems = r["domain"], [], []
    for name, make in (("the saved page on urlscan.io", lambda: from_urlscan(scans, domain)), ("a copy in a web archive", lambda: from_archive(domain, r.get("registered") or "")),
                       ("the picture of it", lambda: from_picture(os.path.join(case_dir, r["shot"]) if case_dir and r.get("shot") else ""))):
        try:
            text = make()
            if isinstance(text, tuple):
                text, name = text
        except E.Offline:
            raise
        except Exception as exc:
            problems.append(exc)
            continue
        if text and not (BLOCK_PAGE.search(text[:600]) and len(text) < 1500):
            texts.append((name, text))
    if not texts:
        if problems:
            raise problems[0]
        return
    r["facts"].append(E.fact("Its words were read from", " and ".join(n for n, _ in texts)))
    read("\n".join(t for _, t in texts), r, case, ours=ours)


# ---------------------------------------------------------------- Telegram channels


def channel(name, r, case, ours=()):
    """The newest and the oldest posts of a public Telegram channel, which Telegram shows to everyone."""
    def pick(h):
        posts = [[m.group(1), plain(m.group(2))[:3000]] for m in re.finditer(r'data-post="[^"/]+/(\d+)"(.*?)(?=data-post="|\Z)', h, re.S)]
        return json.dumps({"posts": posts, "days": re.findall(r'<time datetime="(\d{4}-\d\d-\d\d)', h), "made": "Channel created" in h})

    def page(before=""):
        status, text, _ = E.look(f"https://t.me/s/{urllib.parse.quote(name)}{before}", as_json=False, timeout=20, pick=pick)
        E.answered(status, 200, 404)
        return json.loads(text) if status == 200 else {"posts": [], "days": [], "made": False}
    new = page()
    if not new["posts"]:   # a person, a group, or a channel that shows nothing
        return
    first = page("?before=20") if int(new["posts"][0][0]) > 1 else new
    r["channel"] = name
    made = min(first["days"] or new["days"], default="")
    if made:
        when = E.parse_date(made)
        r["facts"].append(E.fact("Channel started" if first["made"] or first["posts"] and int(first["posts"][0][0]) <= 2 else "Oldest post still there", f"{made} ({E.age_text(when)})"))
        if E.days_since(when) < 90:
            r["signals"].append(E.sig("warn", f"The channel's oldest post is only {plural(max(0, E.days_since(when)), 'day')} old" if not first["made"] else f"The channel is only {plural(max(0, E.days_since(when)), 'day')} old", "young"))
    if new["days"]:
        r["facts"].append(E.fact("Newest post", max(new["days"])))
    text = "\n".join(t for _, t in {tuple(p) for p in new["posts"] + first["posts"]} if t)
    said, _ = read(text, r, case, "channel", ours)
    selling = [t for _, t in new["posts"] if MONEY_TALK.search(t)]
    if not said and len(selling) >= max(5, len(new["posts"]) * 0.6) and not any("about trading, crypto or investing" in s["text"] for s in r["signals"]):
        r["signals"].append(E.sig("info", f"{len(selling)} of its newest {len(new['posts'])} posts are about trading, crypto or investing"))


def known_about(case):
    """(kind, value) of everything the reader wrote down about the person."""
    out = [("email", case.get("email")), ("phone", case.get("phone"))] + [("handle", u) for u in case.get("usernames") or []] + [("wallet", w) for w in case.get("wallets") or []]
    return [(k, str(v).strip()) for k, v in out if v]

