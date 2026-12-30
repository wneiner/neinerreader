"""Bank numbers and tokens: whose bank a routing number, SWIFT code or sort code belongs to, and whether a coin can be sold again.

enrich.py calls bank_numbers() for what was written in the chat, and jobs() for every crypto address.
"""

import csv
import io
import json
import re
from datetime import datetime, timezone

from common import country_name, country_of, plural, the_country, true_iban
from sources import got, kept
from traces import routing

E = None   # enrich.py puts itself here

# ---------------------------------------------------------------- bank numbers

# Banks that hold the money of apps and prepaid cards. An app is only named where its own pages name the bank. Whole names, because "Southern Bancorp Bank" and "Sun Community Federal Credit Union" are something else.
APPS = ((r"sutton bank", "Cash App"), (r"the bancorp bank", "Chime"), (r"stride bank|central national bank & trust(?: co\w*)?$", "Chime"), (r"community federal savings bank", "Wise"), (r"lead bank", "Wise"), (r"(?:gobank, a division of )?green dot bank", ""), (r"choice financial group", ""),
        (r"column\b", ""), (r"pathward", ""), (r"metabank", ""), (r"evolve bank", ""), (r"coastal community bank", ""), (r"cross river bank", ""), (r"thread bank", ""), (r"varo bank", ""), (r"sofi bank", ""))
RENAMED = {"metabank": "Pathward", "central national bank & trust": "Stride Bank"}
SORT_CODES = {**dict.fromkeys(("040003", "040004", "040005", "040006", "040007", "040008"), "Monzo"), "608371": "Starling", "040075": "Revolut", "042909": "Revolut", "608407": "Chase UK", "608400": "Zopa", "608312": "Atom Bank"}
SORT_RANGES = {"20": "Barclays", "30": "Lloyds", "40": "HSBC", "07": "Nationwide", "09": "Santander", "11": "Halifax", "80": "Bank of Scotland", "87": "TSB"}   # with some small banks in between, so "usually"
QUICK = "That is an account someone can open online in minutes, also with papers that aren't theirs"


def nice(name):
    name = " ".join(str(name).split()).title() if str(name).isupper() else " ".join(str(name).split())
    name = re.sub(r"\bJpmorgan\b", "JPMorgan", name)
    return re.sub(r"\b(Na|N\.a\.?|Fcu|Fsb|Usa|Plc|Ag|Sa|Nv|Hsbc|Ing|Tsb|Td|Pnc|Bmo|Ssb|Llc|Cu)\b", lambda m: m.group(0).upper(), name)


def us_banks():
    """{routing number: bank}, from the last copy of the Federal Reserve's directory that was open to everyone. It is from 2018."""
    def tidy(body):
        found = {r[:9]: r[35:71].strip() for r in body.decode("latin-1").splitlines() if re.match(r"\d{9}", r) and len(r) > 130}
        if len(found) < 5000:
            raise RuntimeError("the list has a new layout, so it wasn't used")
        return json.dumps(found)
    with open(kept("routing.json", "https://raw.githubusercontent.com/moov-io/fed/master/data/FedACHdir.txt", tidy), encoding="utf-8") as f:
        return json.load(f)


def swift_banks(country):
    """{first eight letters: bank} for one country."""
    def tidy(body):
        found = {str(r.get("swift_code"))[:8]: str(r.get("bank") or "") for r in json.loads(body).get("list") or [] if r.get("swift_code")}
        if not found:
            raise RuntimeError("the list has a new layout, so it wasn't used")
        return json.dumps(found)
    with open(kept(f"swift-{country}.json", f"https://raw.githubusercontent.com/PeterNotenboom/SwiftCodes/master/AllCountries/{country}.json", tidy), encoding="utf-8") as f:
        return json.load(f)


def place(r, cc, home):
    if home and home != cc:
        r["signals"].append(E.sig("warn", f"The account is in {the_country(cc)}, but they say they live in {the_country(home)}", "place"))


def us_number(r, home):
    if not routing(r["iban"]):
        r["signals"].append(E.sig("warn", "This can't be a US routing number, because the check digit is wrong. Compare it with the message, digit by digit"))
        return
    r["valid"] = True
    r["links"] = [{"label": "Look it up at the Federal Reserve", "url": "https://www.frbservices.org/EPaymentsDirectory/searchACH.html"}]
    hit = us_banks().get(r["iban"])
    if not hit:
        r["signals"].append(E.sig("info", "The number has the right form, but it isn't in the Federal Reserve's list of 2018, the last one that was open to everyone. Look up newer numbers there"))
        return
    r["bank"], now = nice(hit), RENAMED.get(hit.lower().strip())
    app = next((a for rx, a in APPS if re.match(rx, hit.lower())), None)
    r["signals"].append(E.sig("warn" if app is not None else "info", f"The account is at {r['bank']}" + (f", now called {now}" if now else "") + " (list of 2018)" + (f". This bank stands behind {app + ' and other money apps' if app else 'money apps and prepaid cards'}. {QUICK}" if app is not None else "")))
    place(r, "US", home)


def swift(r, home):
    code, cc = r["iban"], r["cc"]
    hit = swift_banks(cc).get(code[:8])
    if not hit:
        r["signals"].append(E.sig("info", "This SWIFT code isn't on an open list of banks. The list isn't complete, so look the code up before you believe it"))
        return
    r["valid"], r["bank"] = True, nice(hit)
    r["signals"].append(E.sig("info", f"A SWIFT code of {r['bank']}, {country_name(cc)}"))
    place(r, cc, home)


def sort_code(r, home):
    digits = re.sub(r"\D", "", r["iban"])
    quick, name = SORT_CODES.get(digits), SORT_RANGES.get(digits[:2])
    if quick or name:
        r["valid"], r["bank"] = True, quick or name
        r["signals"].append(E.sig("warn" if quick else "info", f"The account is at {quick}. {QUICK}" if quick else f"Numbers that start like this usually belong to {name}"))
        place(r, "GB", home)
    else:
        r["signals"].append(E.sig("info", "A British sort code. The bank isn't one this tool knows from the number"))


def ifsc(r, home):
    """The branch behind an Indian bank code, from the open list Razorpay keeps."""
    d = got("https://ifsc.razorpay.com/" + r["iban"])
    if not isinstance(d, dict) or not d.get("BANK"):
        r["signals"].append(E.sig("info", "No Indian bank branch has this code. Compare it with the message, letter by letter"))
        return
    r["valid"], r["bank"] = True, nice(d["BANK"])
    r["signals"].append(E.sig("info", f"The account is at {r['bank']}, branch {nice(d.get('BRANCH') or '')} in {nice(d.get('CITY') or d.get('STATE') or 'India')}, India"))
    place(r, "IN", home)


def asked(look, r, home):
    """The lookup. If it fails, the entry says so instead of standing there without a word."""
    try:
        look(r, home)
    except Exception:
        r["signals"].append(E.sig("info", "The bank couldn't be looked up this time. Run the check again later"))
        raise


def card_banks(first):
    """{first digits: [bank, country, kind]} for the cards that start with the same digit, from an open list of 370,000 card ranges."""
    def tidy(body):
        found = {}
        for row in csv.DictReader(io.StringIO(body.decode("utf-8", "replace"))):
            b = str(row.get("BIN") or "")
            if b.isdigit() and len(b) in (6, 8):
                found.setdefault(b[0], {})[b] = [str(row.get("Issuer") or "")[:60], str(row.get("isoCode2") or ""), " ".join(str(row.get(k) or "") for k in ("Type", "Category")).strip()[:40]]
        if sum(map(len, found.values())) < 50_000:
            raise RuntimeError("the list has a new layout, so it wasn't used")
        return json.dumps(found)
    with open(kept("cards.json", "https://raw.githubusercontent.com/venelinkochev/bin-list-data/master/bin-list-data.csv", tidy), encoding="utf-8") as f:
        return json.load(f).get(first, {})


def card(r, home):
    """A card number in the chat: which bank gave it out, in which country, and whether it is a prepaid card, which anybody can buy."""
    table = card_banks(r["bin"][0])
    hit = table.get(r["bin"]) or table.get(r["bin"][:6])
    if not hit:
        r["signals"].append(E.sig("info", "The number has the right form for a bank card, but its bank isn't on the open list"))
        return
    bank, cc, kind = hit
    r.update(valid=True, bank=nice(bank), cc=cc, country=country_name(cc) if cc else "")
    prepaid = "PREPAID" in kind.upper()
    r["signals"].append(E.sig("warn", f"They sent the number of a {'prepaid card' if prepaid else kind.split()[0].lower() + ' card' if kind.split()[:1] in (['DEBIT'], ['CREDIT']) else 'bank card'}" + (f" from {r['bank']}" if bank else "") + (f" in {the_country(cc)}" if cc else "")
                              + (". Anyone can buy a prepaid card without showing papers" if prepaid else "") + ". Money sent to a card is gone, and a card they give you to use can be stolen"))
    if cc:
        place(r, cc, home)


def typed(raw):
    """(kind, value) of what somebody typed in the bank account field: "ibans", "accounts", or the code of a whole bank: "routings", "swifts", "ifscs"."""
    raw = re.sub(r"^\W*(?:iban|swift(?:/bic)?|bic|routing|account|acct|acc)\b(?: ?(?:number|no|code))?\W*", "", str(raw), flags=re.I)
    if whole := true_iban(raw):   # words behind it, like the name of the bank
        return "ibans", whole
    if m := re.fullmatch(r"\W*(?:sort[ -]?code\W*)?(\d\d)-(\d\d)-(\d\d)\W*|\W*sort[ -]?code\W*(\d\d)[ -]?(\d\d)[ -]?(\d\d)\W*", raw, re.I):
        return "sortcodes", "-".join(x for x in m.groups() if x)
    v = re.sub(r"[^A-Za-z0-9]", "", re.sub(r"\([^)]*\)", "", raw)).upper()
    if re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", v) and re.search(r"\d{4}", v):
        return "ifscs", v
    if re.fullmatch(r"[A-Z]{6}[A-Z0-9]{2}(?:[A-Z0-9]{3})?", v):
        return "swifts", v
    if re.fullmatch(r"(?:0\d|1[0-2]|2[1-9]|3[0-2])\d{7}", v) and routing(v):
        return "routings", v
    return ("accounts" if v.isdigit() else "ibans"), v


def all_typed(case):
    """typed() for everything in the field. A sort code and an account number written together are two things."""
    out = []
    for raw in case.get("ibans") or []:
        both = re.fullmatch(r"\W*(?:sort[ -]?code\W*)?(\d\d[- ]\d\d[- ]\d\d)\D+(\d{6,10})\W*", str(raw), re.I)
        out += [("sortcodes", both.group(1).replace(" ", "-")), ("accounts", both.group(2))] if both else [typed(raw)]
    return out


def bank_numbers(case, found, cards=()):
    """Entries for the bank numbers in the chat, in the form iban_checks() makes, and the lookups that fill them in. found: {"routings": [...], ...}"""
    home, out, jobs = country_of(case.get("location", "")), [], []
    mine = all_typed(case)
    for key, what, look in (("routings", "US routing number", us_number), ("ifscs", "Indian bank code", ifsc), ("swifts", "SWIFT code", swift), ("sortcodes", "UK sort code", sort_code)):
        for value in list(dict.fromkeys([v for k, v in mine if k == key] + found.get(key, [])))[:4]:
            cc = {"routings": "US", "sortcodes": "GB", "ifscs": "IN"}.get(key) or value[4:6]
            r = {"iban": value, "what": what, "country": country_name(cc), "cc": cc, "valid": False, "signals": [], "source": "you" if (key, value) in mine else "chat"}
            out.append(r)
            jobs.append((f"{what} {value[:8]}", lambda r=r, look=look: asked(look, r, home)))
    for c in cards[:3]:
        r = {"iban": c["value"], "bin": c["bin"], "what": "Bank card", "country": "", "cc": "", "valid": False, "signals": [], "source": "chat"}
        out.append(r)
        jobs.append((f"Bank card {c['bin'][:4]}", lambda r=r: asked(card, r, home)))
    return out, jobs


# ---------------------------------------------------------------- tokens

USDC_STELLAR = "GA5ZSEJYB37JRC5AVCIA5MOP4RHTM335X2KGX3IHOJAPP5RE34K4KZVN"   # Circle, the only one whose USDC is real
REAL = {"USDT": ("0xdac17f958d2ee523a2206206994597c13d831ec7", "0x55d398326f99059ff775485246999027b3197955"), "USDC": ("0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48", "0x8ac76a51cc950d9822d68b83fe1ad97b32cd580d")}
CHAINS = (("1", "Ethereum"), ("56", "BNB Chain"))


def token(w):
    """Whether the address is a coin of its own, and whether you can get out of it again."""
    for chain, name in CHAINS:
        d = got(f"https://api.gopluslabs.io/api/v1/token_security/{chain}?contract_addresses={w['address'].lower()}")
        if not isinstance(d, dict) or d.get("code") not in (1, "1"):
            raise RuntimeError("the service didn't give an answer")
        t = (d.get("result") or {}).get(w["address"].lower()) if isinstance(d.get("result"), dict) else None
        if isinstance(t, dict) and t.get("token_symbol"):
            judge(w, t, name)
            if not any(w["address"].lower() in a for a in REAL.values()):
                E.check("Market of the coin", market, w)
            return


def market(w):
    """How old a coin is and how much money is in its markets, from DexScreener. A coin nobody can be paid out for is worth nothing, whatever its price says."""
    d = got("https://api.dexscreener.com/latest/dex/tokens/" + w["address"])
    if not isinstance(d, dict) or "pairs" not in d:
        raise RuntimeError("the service didn't give an answer")
    pairs = [p for p in d["pairs"] or [] if isinstance(p, dict) and str((p.get("baseToken") or {}).get("address") or "").lower() == w["address"].lower()]
    if not pairs:
        w["signals"].append(E.sig("warn", "No market DexScreener follows trades this coin, so there may be nobody to sell it to"))
        return
    pool, first = sum(share((p.get("liquidity") or {}).get("usd")) for p in pairs), min((share(p.get("pairCreatedAt")) for p in pairs if p.get("pairCreatedAt")), default=0)
    since = datetime.fromtimestamp(first / 1000, timezone.utc) if first else None
    w["facts"].append(E.fact("Money in its markets", f"${pool:,.0f}"))
    if since:
        w["facts"].append(E.fact("Traded since", f"{E.iso_day(since)} ({E.age_text(since)})"))
        if E.days_since(since) < 60:
            w["signals"].append(E.sig("warn", f"This coin has only been traded since {E.iso_day(since)}. Most coins that new are worth nothing a few months later"))
    if pool < 20_000:
        w["signals"].append(E.sig("warn", f"Only about ${pool:,.0f} is in the markets of this coin. That is all its owners together could get out, whatever the price says"))


def share(value):
    try:
        return float(value or 0)
    except ValueError:
        return 0.0


def judge(w, t, chain):
    symbol, holders = str(t["token_symbol"])[:20], str(t.get("holder_count") or "")
    w["facts"].append(E.fact("This is a coin, not a wallet", f"{str(t.get('token_name') or symbol)[:40]} ({symbol}) on {chain}" + (f", {plural(int(holders), 'owner')}" if holders.isdigit() else "")))
    letters = re.sub(r"[^A-Z]", "", symbol.upper())
    fake = next((s for s in REAL if letters in (s, s + "E") or (s == "USDT" and str(t.get("token_name") or "").lower().startswith("tether"))), "")
    if fake and w["address"].lower() not in REAL[fake]:
        w["signals"].append(E.sig("bad", f"It calls itself {fake}, but it isn't the real one. Fake dollars show up in your wallet and can't be spent", "reports"))
    elif fake:
        w["signals"].append(E.sig("warn", f"This is the address of the real {fake} itself, not of a person's wallet. Money sent to it is lost"))
    if any(str(t.get(k)) == "1" for k in ("is_honeypot", "cannot_sell_all")):
        w["signals"].append(E.sig("bad", "You can buy this coin but not sell it again. It was made as a trap", "reports"))
    elif str(t.get("honeypot_with_same_creator")) == "1":
        w["signals"].append(E.sig("bad", "Whoever made this coin has made others that can't be sold", "reports"))
    tax = share(t.get("sell_tax"))
    if tax >= 0.2:
        w["signals"].append(E.sig("bad", f"Selling it costs {round(tax * 100)}% of your money, which goes to whoever made it", "reports"))
    if holders.isdigit() and int(holders) < 100 and not fake:
        w["signals"].append(E.sig("warn", f"Only {plural(int(holders), 'wallet')} in the world {'has' if holders == '1' else 'have'} it. Its price can be anything its maker wants"))
    if str(t.get("is_open_source")) == "0":
        w["signals"].append(E.sig("warn", "Its code is hidden, so nobody can see what it does with your money"))


def solana_coin(w):
    """Whether a Solana address is a coin of its own, and what RugCheck warns about."""
    status, d, _ = E.look(f"https://api.rugcheck.xyz/v1/tokens/{w['address']}/report/summary", timeout=20, also=(400,))
    E.answered(status, 200, 400, 404)
    if status != 200:   # an ordinary wallet
        return
    if not isinstance(d, dict) or "risks" not in d:
        raise RuntimeError("the service didn't give an answer")
    w["facts"].append(E.fact("This is a coin, not a wallet", "on Solana"))
    E.check("Market of the coin", market, w)
    grave = [str(x.get("name")) for x in d.get("risks") or [] if isinstance(x, dict) and x.get("level") == "danger"]
    if grave:
        w["signals"].append(E.sig("warn", f"The checking service RugCheck sees serious risks in this coin: {', '.join(grave[:3]).lower()}. New coins are often made to take people's money", "reports"))


# ---------------------------------------------------------------- other coins

def bitcoin_reports(w):
    """What visitors of Bitcoin Who's Who wrote about it. Anyone can report there, so it is a caution."""
    status, page, _ = E.look("https://www.bitcoinwhoswho.com/address/" + w["address"], as_json=False, timeout=20)
    if status != 200 or "BITCOIN ADDRESS REPORT" not in str(page):
        raise RuntimeError(f"HTTP {status}" if status != 200 else "the page has a new layout")
    m = re.search(r"reported as fraudulent \((\d+) times?\)", page)
    if m:
        w["signals"].append(E.sig("warn", f"People reported it {plural(int(m.group(1)), 'time')} as a scam on Bitcoin Who's Who", "reports"))
        w["links"].append({"label": "Read the reports", "url": "https://www.bitcoinwhoswho.com/address/" + w["address"]})


def stellar(w):
    status, d, _ = E.look("https://horizon.stellar.org/accounts/" + w["address"])
    E.answered(status, 200, 404)
    if status == 404:
        w["signals"].append(E.sig("info", "Stellar has no record of this wallet ever being used"))
        return
    rows = {str(b.get("asset_code") or "XLM"): share(b.get("balance")) for b in (d or {}).get("balances") or [] if isinstance(b, dict) and (b.get("asset_type") == "native" or b.get("asset_issuer") == USDC_STELLAR)}
    w["facts"].append(E.fact("Balance now", ", ".join(f"{v:,.2f} {k}" for k, v in list(rows.items())[:3]) or "nothing"))


def cardano(w):
    d = ask_list("https://api.koios.rest/api/v1/address_info", {"_addresses": [w["address"]]})
    row = d[0] if d and isinstance(d[0], dict) else None
    if not row:
        w["signals"].append(E.sig("info", "Cardano has no record of this wallet ever being used"))
        return
    w["facts"].append(E.fact("Balance now", f"{share(row.get('balance')) / 1e6:,.2f} ADA"))


def ask_list(url, body):
    status, d, _ = E.look(url, headers={"Content-Type": "application/json"}, method="POST", data=json.dumps(body))
    if status != 200 or not isinstance(d, list):
        raise RuntimeError(f"HTTP {status}")
    return d


def jobs(w):
    """Extra lookups for one crypto address, by its kind."""
    out = {"Bitcoin": [("Bitcoin Who's Who", bitcoin_reports)], "Stellar": [("Stellar wallet", stellar)], "Cardano": [("Cardano wallet", cardano)], "Solana": [("Is it a coin", solana_coin)]}.get(w["chain"], [])
    if w["chain"].startswith("Ethereum"):
        out = [("Is it a coin", token)]
    return [(f"{name} {w['address'][:8]}", lambda fn=fn: fn(w)) for name, fn in out]
