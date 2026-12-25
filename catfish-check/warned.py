"""Official warnings that name more than a site: the phone numbers, email addresses and bank accounts that swindlers gave their victims.

Australia's financial regulator publishes all of these. Taiwan's police publish the accounts outside Taiwan that victims were told to pay into,
with the kind of scam. Both are fetched once a week and compared on this computer, so no number or account is sent anywhere.
"""

import csv
import html
import io
import json
import re
import struct
import zipfile
from concurrent.futures import ThreadPoolExecutor

import onpage
from common import MAJOR_SITES, SHARED_SITES, plural, true_iban
from sources import e164, kept

E = None   # enrich.py puts itself here

ASIC = "https://static.moneysmart.gov.au/_data/investor-alert-list.json"
CIB = "https://www.cib.npa.gov.tw/ch/app/data/"
CIB_NOW = CIB + "view?id=18382&module=wg138&serno=66a7c879-36d5-42b8-b770-45eabac72fbb"   # its files are replaced when there is news
CIB_OLDER = ("1114000114831069184", "934015316810272768", "887138826202386432")   # up to June 2023, 2021 and 2020
NEW_LAYOUT = "the list has a new layout, so it wasn't used"


# ---------------------------------------------------------------- files

def xlsx_column(body, letter="B"):
    """The text in one column of the first sheet of an Excel file."""
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        def part(name):
            if name not in z.namelist():
                return ""
            if z.getinfo(name).file_size > 50 << 20:
                raise RuntimeError("the file is too large")
            return z.read(name).decode("utf-8", "replace")
        shared = [html.unescape("".join(re.findall(r"<t\b[^>]*>([^<]*)</t>", s))) for s in part("xl/sharedStrings.xml").split("<si>")[1:]]
        sheet = part("xl/worksheets/sheet1.xml")
    out = []
    for about, value in re.findall(rf'<c r="{letter}\d+"([^>]*)><v>([^<]*)</v>', sheet):
        kind = next(iter(re.findall(r' t="(\w+)"', about)), "")
        if kind == "s" and value.isdigit() and int(value) < len(shared):
            out.append(shared[int(value)])
        elif kind == "str":
            out.append(html.unescape(value))
    return out


def _workbook(body):
    """The stream with the cells out of an Excel file in the old format, which is a small file system of its own."""
    if body[:8] != b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        raise RuntimeError("not an old Excel file")
    size = 1 << struct.unpack_from("<H", body, 30)[0]
    if size not in (512, 4096):
        raise RuntimeError("a damaged Excel file")
    first = struct.unpack_from("<I", body, 48)[0]

    def sector(n):
        return body[size * (n + 1):size * (n + 2)]
    table = [n for s in struct.unpack_from("<109I", body, 76) if s < 0xFFFFFFFA for n in struct.unpack(f"<{len(sector(s)) // 4}I", sector(s)[:len(sector(s)) // 4 * 4])]

    def chain(n):
        out, seen = [], set()
        while n < len(table) and n not in seen:
            seen.add(n)
            out.append(sector(n))
            n = table[n]
        return b"".join(out)
    folder = chain(first)
    for at in range(0, len(folder) - 127, 128):
        name = folder[at:at + max(0, min(64, struct.unpack_from("<H", folder, at + 64)[0]) - 2)].decode("utf-16-le", "replace")
        if name in ("Workbook", "Book"):
            start, length = struct.unpack_from("<II", folder, at + 116)
            return chain(start)[:length]
    raise RuntimeError("no cells in the Excel file")


def _shared_strings(parts):
    """The texts all cells share. One text can run on in the next record, which then says again how its letters are stored."""
    count, out = struct.unpack_from("<I", parts[0], 4)[0], []
    part, at = 0, 8

    def take(n):
        nonlocal part, at
        got = b""
        while len(got) < n:
            if at >= len(parts[part]):
                part, at = part + 1, 0
            piece = parts[part][at:at + n - len(got)]
            got, at = got + piece, at + len(piece)
        return got
    while len(out) < count:
        length, flags = struct.unpack("<HB", take(3))
        runs = struct.unpack("<H", take(2))[0] if flags & 8 else 0
        extra = struct.unpack("<I", take(4))[0] if flags & 4 else 0
        text = ""
        while len(text) < length:
            if at >= len(parts[part]):
                part, at = part + 1, 1
                flags = parts[part][0]
            wide = 2 if flags & 1 else 1
            piece = parts[part][at:at + wide * (length - len(text))]
            if len(piece) < wide:
                raise RuntimeError("a damaged Excel file")
            at += len(piece)
            text += piece.decode("utf-16-le" if wide == 2 else "latin-1", "surrogatepass")
        take(4 * runs + extra)
        out.append(text)
    return out


def xls_rows(body):
    """[[text of each cell]] for the first sheet of an Excel file in the old format (.xls)."""
    data, at, strings, cells, sheets, last = _workbook(body), 0, [], {}, 0, 0
    pending = []
    while at + 4 <= len(data):
        kind, length = struct.unpack_from("<HH", data, at)
        rec = data[at + 4:at + 4 + length]
        at += 4 + length
        if kind == 0x3C and last == 0xFC:   # more of the shared texts
            pending.append(rec)
            continue
        if pending:
            strings, pending = _shared_strings(pending), []
        if kind == 0x809:
            sheets += 1
            if sheets > 2:   # the first is the book itself
                break
        elif kind == 0xFC:
            pending = [rec]
        elif kind == 0xFD and len(rec) >= 10:
            row, col, _, n = struct.unpack_from("<HHHI", rec)
            cells.setdefault(row, {})[col] = strings[n] if n < len(strings) else ""
        elif kind == 0x203 and len(rec) >= 14:
            row, col = struct.unpack_from("<HH", rec)
            cells.setdefault(row, {})[col] = f"{struct.unpack_from('<d', rec, 6)[0]:.0f}"
        elif kind == 0x27E and len(rec) >= 10:
            row, col, _, n = struct.unpack_from("<HHHI", rec)
            cells.setdefault(row, {})[col] = _small_number(n)
        elif kind == 0xBD and len(rec) >= 12:   # several numbers in a row
            row, col = struct.unpack_from("<HH", rec)
            for i in range((len(rec) - 6) // 6):
                cells.setdefault(row, {})[col + i] = _small_number(struct.unpack_from("<I", rec, 6 + 6 * i)[0])
        last = kind
    return [[c.get(i, "") for i in range(max(c) + 1)] for _, c in sorted(cells.items())]


def _small_number(n):
    value = (n - (1 << 32) if n & 0x80000000 else n) >> 2 if n & 2 else struct.unpack("<d", struct.pack("<Q", (n & 0xFFFFFFFC) << 32))[0]
    return f"{value / 100 if n & 1 else value:.0f}"


# ---------------------------------------------------------------- the lists

def plain_account(text):
    """An account number the way it is compared: capitals and digits only. "" if it is too short to say anything."""
    text = re.sub(r"[^0-9A-Z]", "", str(text or "").upper())
    return text if 8 <= len(text) <= 34 and sum(c.isdigit() for c in text) >= 7 and len(set(text)) > 2 else ""


def phone_key(text):
    """The digits of a number with its country in front, or "" when it isn't clear which country it is in."""
    digits = re.sub(r"\D", "", re.sub(r"\(0\)", "", str(text or "")))
    if re.fullmatch(r"0[2-478]\d{8}", digits):   # written the way Australians do
        return "61" + digits[1:]
    digits = re.sub(r"^00", "", digits)
    return digits if 11 <= len(digits) <= 15 and digits[0] != "0" or 10 <= len(digits) <= 15 and "+" in str(text) and digits[0] != "0" else ""


def australia():
    """What Australia's regulator (ASIC) warns about: {"phones": {digits: [name, posing]}, "emails": {...}, "accounts": {...}, "names": {key: name}}."""
    def tidy(body):
        rows = json.loads(body)
        out = {"phones": {}, "emails": {}, "accounts": {}, "names": {}}
        for r in rows if isinstance(rows, list) else []:
            real = [c.get("realCompanyName") for c in r.get("realCompany") or [] if c.get("realCompanyName")]
            name = re.sub(r"\s+", " ", str(real[0] if real else r.get("nameMandatory") or "")).strip()[:90]
            entry = [name, bool(real)]
            own = {str(c.get("realCompanyWebsite") or "").lower().removeprefix("www.") for c in r.get("realCompany") or []} - {""}
            for x in r.get("emails") or []:
                for mail in re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", str(x).lower()):
                    if mail.split("@")[1] not in own:
                        out["emails"].setdefault(mail, entry)
            for x in (r.get("phones") or []) if r.get("dateAdded") else []:   # those without a date are from before 2020, and phone numbers get new owners
                for part in re.split(r"[;/\n]| or ", str(x)):
                    if key := phone_key(part):
                        out["phones"].setdefault(key, entry)
            for x in r.get("otherInformationAccounts") or []:
                for part in re.split(r"[;,/\n]", str(x.get("otherInformationAccountNumbers") or "")):
                    if key := plain_account(part):
                        out["accounts"].setdefault(key, entry)
            if not real:
                for x in [r.get("nameMandatory")] + (r.get("otherInformationAliases") or []):
                    x = re.sub(r"\s*\([^)]*\)", "", str(x or "")).strip()
                    if "." not in x and "/" not in x and len(E.company_key(x)) >= (6 if " " in x else 9):   # "Zenith" and "Gemini" say nothing
                        out["names"].setdefault(E.company_key(x), x[:90])
        if min(len(out["emails"]), len(out["phones"]), len(out["accounts"]) * 5) < 500:
            raise RuntimeError(NEW_LAYOUT)
        return json.dumps(out)
    with open(kept("australia.json", ASIC, tidy), encoding="utf-8") as f:
        return json.load(f)


def reported_accounts():
    """{account: kind of scam} from Taiwan's police: "love", "invest" or "other"."""
    def tidy(body):
        now = re.findall(r"doc\?module=wg138&(?:amp;)?detailNo=(\d+)", body.decode("utf-8", "replace"))
        found, read = {}, 0

        def rows_of(number):
            try:
                return xls_rows(E.fetch_list(f"{CIB}doc?module=wg138&detailNo={number}&type=s"))
            except Exception:   # noqa: BLE001, some of the links on the page are the same list as another kind of file
                return []
        with ThreadPoolExecutor(max_workers=4) as pool:
            files = list(pool.map(rows_of, dict.fromkeys(now[:6] + list(CIB_OLDER))))
        if not files[-1] or not any(files[:-len(CIB_OLDER)]):   # half a list must not be kept for a week as if it were all of it
            raise RuntimeError("the newest or the oldest file couldn't be read")
        for rows in files:
            read += bool(rows)
            for row in rows:
                key = plain_account(row[0]) if len(row) >= 2 and re.search(r"[\u4e00-\u9fff]", row[1]) else ""
                if key:
                    kind = "love" if "徵婚" in row[1] or "交友" in row[1] else "invest" if "投資" in row[1] else "other"
                    if found.get(key) != "love":
                        found[key] = kind
        if len(found) < 500:
            raise RuntimeError(NEW_LAYOUT if read else "none of the files could be read")
        return json.dumps(found)
    with open(kept("taiwan-accounts.json", CIB_NOW, tidy), encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------- the checks

def accounts_of(case, wrote, papers):
    """Every number that could be a bank account: [(as written, compared as, where)]. A phone number never equals one of theirs by chance: they are compared whole."""
    asked = [(x, "the account you gave") for x in case.get("ibans") or []]
    asked += [(x, "in the chat") for kind in ("ibans", "accounts", "phones") for x in wrote.get(kind, [])]
    asked += [(x, f"in the document {d.get('file')}") for d in papers for x in d.get("banks") or []]
    out = {}
    for value, where in asked:
        if key := plain_account(true_iban(value) or value):
            out.setdefault(key, (value, key, where))
    return list(out.values())


SCAMS = {"love": "for a romance scam", "invest": "for an investment scam", "other": "for a scam"}


def on_taiwan_list(case, wrote, papers):
    """Accounts that victims in Taiwan reported to the police."""
    asked = accounts_of(case, wrote, papers)
    if not asked:
        return []
    listed = reported_accounts()
    return [{"value": value, "firm": "", "where": where, "posing": False, "list": "Taiwan's police",
             "text": f"The bank account {value} ({where}) is on the list of Taiwan's police: somebody reported that they were told to pay into it, {SCAMS[listed[key]]}. The holder can be a victim too, whose account is used by others"}
            for value, key, where in asked if key in listed]


def on_australian_list(case, wrote, papers):
    """The numbers, email addresses and accounts that Australia's regulator warns about."""
    asked = [(case.get("email"), "emails", "their email address"), (e164(case), "phones", "their phone number")]
    asked += [(x, kind, "a number in the chat" if kind == "phones" else "an email address in the chat") for kind in ("emails", "phones") for x in wrote.get(kind, [])]
    asked += [(x, kind, f"in the document {d.get('file')}") for d in papers for kind in ("emails", "phones") for x in d.get(kind) or []]
    asked = [(x, kind, phone_key(x) if kind == "phones" else str(x).strip().lower(), where) for x, kind, where in asked if x]
    asked += [(x, "accounts", key, where) for x, key, where in accounts_of(case, wrote, papers)]
    asked = [a for a in asked if a[2]]
    if not asked:
        return []
    listed, out = australia(), {}
    for value, kind, key, where in asked:
        if hit := listed[kind].get(key):
            firm, posing = hit
            thing = f"The bank account {value}" if kind == "accounts" else value
            out.setdefault((kind, key), {"value": value, "firm": firm, "where": where, "posing": posing, "list": "Australia's financial regulator (ASIC)",
                                         "text": f"{thing} ({where}) is on the warning list of Australia's financial regulator (ASIC)" + (f". Somebody used it while posing as the real firm \"{firm}\"" if posing else f", where it belongs to \"{firm}\"")})
    return list(out.values())


def giveaway_wallets():
    """{address in small letters: [how many sites, the first few]} of fake "send coins, get double back" pages, from the study "Double and Nothing" (January to June 2022)."""
    def tidy(body):
        found = {}
        for row in csv.reader(io.StringIO(body.decode("utf-8", "replace"))):
            row = [c.strip() for c in row]
            if len(row) < 6 or not (re.fullmatch(r"0x[0-9a-fA-F]{40}|bc1[a-z0-9]{20,80}|r[1-9A-HJ-NP-Za-km-z]{24,34}|addr1[a-z0-9]{50,110}", row[5]) or re.fullmatch(r"[13T][1-9A-HJ-NP-Za-km-z]{25,34}", row[5]) and onpage.real_wallet(row[5])):
                continue   # the study's program also picked up pieces of pictures and other codes
            sites = found.setdefault(row[5].lower(), [])
            if row[1] not in sites:
                sites.append(row[1])
        if len(found) < 500:
            raise RuntimeError(NEW_LAYOUT)
        return json.dumps({a: [len(s), s[:3]] for a, s in found.items()})
    with open(kept("giveaway-wallets.json", "https://double-and-nothing.github.io/paper/dan_dataset.csv", tidy), encoding="utf-8") as f:
        return json.load(f)


def giveaway(w):
    hit = giveaway_wallets().get(w["address"].lower())
    if hit:
        count, sites = hit
        shared = w["chain"] == "XRP"   # an exchange gives all its customers the same XRP address
        w["signals"].append(E.sig("bad" if count > 1 and not shared else "warn", f"Researchers found this address on {plural(count, 'fake giveaway site')} in 2022 ({', '.join(sites)}{' and others' if count > len(sites) else ''}), which promise to send back double"
                                  + (". On XRP, all customers of an exchange can have the same address, so this alone isn't proof" if shared else "" if count > 1 else ". It was seen once, so it could be a mix-up"), "reports"))


def fake_firm(case, item):
    """Whether the company they say they work for has the name of a firm Australia warns about."""
    name = (case.get("employer") or "").strip()
    if not name:
        return []

    def one():
        hit = australia()["names"].get(E.company_key(name))
        if hit:
            item("Australian warning list: their employer", "found", f"Australia's financial regulator warns about a firm called \"{hit}\", which has no licence there or doesn't exist. Honest firms can have the same name, so compare the address and the phone number.",
                 [{"label": hit, "sub": "ASIC investor alert list", "url": "https://moneysmart.gov.au/check-and-report-scams/investor-alert-list"}], level="warn", badge="Same name")
    return [("Australian list, their employer", one)]


# ---------------------------------------------------------------- sites

SITE_LISTS = (("Australia's financial regulator (ASIC)", "official-australia.txt", ASIC),
              ("Hong Kong's securities regulator (SFC), as a suspicious site", "official-sfc.txt", "https://www.sfc.hk/en/alert-list/suspicious"),
              ("Hong Kong's securities regulator (SFC), as a suspicious crypto platform", "official-sfc-crypto.txt", "https://www.sfc.hk/en/alert-list/suspicious-virtual-asset-trading-platforms"),
              ("Cyprus's financial regulator (CySEC), as not approved there", "official-cyprus.txt", "https://www.cysec.gov.cy/en-GB/investor-protection/non-approved-domains/"),
              ("Chile's financial regulator (CMF), as an investment firm that isn't supervised there", "official-chile.txt", "https://www.cmfchile.cl/portal/principal/623/articles-102490_listado_inversion.xlsx"),
              ("Chile's financial regulator (CMF), as a lender in its fraud alerts", "official-chile-loans.txt", "https://www.cmfchile.cl/portal/principal/623/articles-102481_listado_creditos.xlsx"),
              ("the port of Rotterdam's working group on invented oil storage and shipping firms", "official-rotterdam.txt", "https://storagespoofing.nl/en/blacklist"))
ABROAD = ("Australia", "Hong Kong's securities", "Cyprus", "Chile")   # they also name brokers with a licence in other countries
PRESS = {"crunchbase.com", "finanznachrichten.de", "newswire.com", "abc27.com", "techbullion.com", "accesswire.com", "ventsmagazine.com", "eqs-news.com", "valleycentral.com", "wicz.com", "lelezard.com",
         "acnnewswire.com", "jinshuju.net", "appadvice.com", "cmfchile.cl", "cysec.gov.cy", "sfc.hk", "novatek.ru", "bv.com", "inbox.ru"}   # named for one page on them, or as the real firm


def _cells(text):
    for row in re.split(r"<tr\b", text)[1:]:
        yield [html.unescape(re.sub(r"<[^>]*>", " ", c)).strip() for c in re.findall(r"<td\b[^>]*>([^\x00]*?)</td>", row[:6000])]


def sites_in(body, hosts_in):
    """The sites on one of the lists above, or None if it is some other list."""
    if body[:2] == b"PK" and b"xl/worksheets/sheet1.xml" in body:
        found = {h for x in xlsx_column(body) for h in hosts_in(x)}
    else:
        text = body.decode("utf-8", "replace")
        if '"investorAlertCategoryMandatory"' in text[:4000]:
            rows = json.loads(text)
            own = {h for r in rows for c in r.get("realCompany") or [] for h in hosts_in(c.get("realCompanyWebsite"))}
            found = {h for r in rows for x in r.get("websites") or [] for h in hosts_in(x)} - own
        elif "data-date=" in text and "/en/alert-list/" in text:
            found = {h for c in _cells(text) if len(c) == 3 for h in hosts_in(c[0])}
        elif "Non Approved Domains" in text:
            found = {h for c in _cells(text) if len(c) == 3 and re.fullmatch(r"\d+\.", c[0]) for h in hosts_in(c[1])}
        elif "storagespoofing" in text and "column-2" in text:   # "https:// name .com (abuse of the real name.nl)": what is in brackets is the real firm
            found = {h for c in _cells(text) if len(c) == 2 for h in hosts_in(re.sub(r"\s+\.", ".", re.sub(r"(//|www\.)\s+", r"\1", c[1].split("(")[0])))}
        else:
            return None
    return found - PRESS - MAJOR_SITES - SHARED_SITES - set(E.FREE_MAIL)
