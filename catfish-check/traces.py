"""Following things one step further: where money sent to a wallet went next, what an invite link leads to, whether a site is one of many copies,
whether the weather was what they said, and at which hours an account posts.

enrich.py runs these, with the same rules as sources.py: no answer raises, so it shows as not checked, and a finding says what was seen.
Each was tried against the live service in December 2026, except where SOURCES.md says otherwise.
"""

import bz2
import csv
import io
import json
import math
import re
import tarfile
import urllib.parse
import urllib.request
import zipfile
from collections import Counter
from datetime import date, datetime, timedelta, timezone

import clues
import onpage
import scamlist
import warned
from chat import fmt_offset, infer_offset
from common import MAJOR_SITES, SHARED_SITES, SHORTENERS, country_name, country_of, fold, host_of, names_match, plural, the_country, us_state, US_STATE_NAMES
from sources import day, e164, got, kept, meta, place_name, plain

E = None   # enrich.py puts itself here


def usd(n):
    return f"${n:,.0f}" if n >= 100 else f"${n:,.2f}"


# ---------------------------------------------------------------- money

EXCHANGE = re.compile(r"binance|coinbase|kraken|kucoin|okx|okex|huobi|\bhtx\b|bybit|gate\.?io|bitfinex|crypto\.?com|gemini|bitstamp|mexc|bitget|poloniex|upbit|bithumb|bittrex|bitmart|whitebit|bitvavo|bitpanda|nexo|paxful|"
                      r"changenow|fixedfloat|sideshift|simpleswap|letsexchange|cash ?app|robinhood|hitbtc|lbank|coinex|bitso|luno|remitano|noones", re.I)
STABLE = ("USDT", "USDC", "DAI", "BUSD", "TUSD")
USDT_TRON, USDT_ETH = "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t", "0xdAC17F958D2ee523a2206206994597C13D831ec7"
BASE58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def tron_hex(address):
    n = 0
    for ch in address:
        n = n * 58 + BASE58.index(ch)
    return n.to_bytes(25, "big")[1:21].hex()


def ask(url, body):
    """A question that has to be sent as a form of its own. Kept with the case like every other answer."""
    status, d, _ = E.look(url, headers={"Content-Type": "application/json"}, method="POST", data=json.dumps(body))
    if status != 200 or not isinstance(d, dict):
        raise RuntimeError(f"HTTP {status}")
    return d


def frozen(w):
    """Whether Tether has frozen the wallet, from its own contract. It does so at the request of the police or a court."""
    addr = w["address"]
    if addr.lower() == USDT_ETH.lower():   # the coin itself, which is on its own list
        return
    if w["chain"] == "Tron":
        d = ask("https://api.trongrid.io/wallet/triggerconstantcontract", {"owner_address": "T9yD14Nj9j7xAB4dbGeiX9h8unkKHxuWwb", "contract_address": USDT_TRON, "function_selector": "isBlackListed(address)",
                                                                          "parameter": tron_hex(addr).rjust(64, "0"), "visible": True})
        answer = next(iter(d.get("constant_result") or []), None)
    else:
        d = ask("https://eth.blockscout.com/api/eth-rpc", {"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [{"to": USDT_ETH, "data": "0xe47d6060" + addr[2:].lower().rjust(64, "0")}, "latest"]})
        answer = d.get("result")
    if not re.fullmatch(r"(0x)?[0-9a-fA-F]{64}", str(answer or "")):
        raise RuntimeError("the network didn't give an answer")
    if int(answer, 16):
        w["signals"].append(E.sig("bad", "Tether has frozen this wallet. It does that when the police or a court ask, or after a known theft", "reports"))


USDC_ETH, USDT_BNB = "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48", "0x55d398326f99059fF775485246999027B3197955"


def number(answer):
    try:
        return int(str((answer or {}).get("result")), 16)
    except ValueError:
        raise RuntimeError("the service didn't give an answer") from None


def bnb(w):
    """The same address on BNB Chain, where many scams collect because fees are low. A wallet that is empty on Ethereum can be busy there."""
    node = "https://bsc-dataseed.binance.org/"
    sent = number(ask(node, {"jsonrpc": "2.0", "id": 1, "method": "eth_getTransactionCount", "params": [w["address"], "latest"]}))
    usdt = number(ask(node, {"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [{"to": USDT_BNB, "data": "0x70a08231" + w["address"][2:].lower().rjust(64, "0")}, "latest"]})) / 1e18
    if sent or usdt >= 0.01:
        w["facts"].append(E.fact("On BNB Chain", f"{usd(usdt)} in USDT, {plural(sent, 'payment')} sent"))


def circle(w):
    """Whether Circle, the company behind USDC, has blocked the wallet. It does so for the police and the courts, like Tether."""
    if number(ask("https://eth.blockscout.com/api/eth-rpc", {"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [{"to": USDC_ETH, "data": "0xfe575a87" + w["address"][2:].lower().rjust(64, "0")}, "latest"]})):
        w["signals"].append(E.sig("bad", "Circle, the company behind USDC, has blocked this wallet. That happens when the police or a court ask for it", "reports"))


def exchange_names():
    """{address: name} of Ethereum wallets known to belong to exchanges, from a public copy of Etherscan's labels."""
    def tidy(body):
        rows = json.loads(body)
        found = {a.lower(): v["name"] for a, v in rows.items() if isinstance(v, dict) and EXCHANGE.search(str(v.get("name") or ""))}
        if len(found) < 100:
            raise RuntimeError("the list has a new layout, so it wasn't used")
        return json.dumps(found)
    with open(kept("exchange-wallets.json", "brianleect/etherscan-labels/main/data/etherscan/combined/combinedAllLabels.json", tidy), encoding="utf-8") as f:
        return json.load(f)


def trail(w, moves, label):
    """Says who paid in and where it went. moves: [(from, to, dollars, when)], newest first. label(address) gives a known owner or ""."""
    me = w["address"].lower()
    came, went, payers = 0.0, Counter(), set()
    for a, b, amount, _ in moves:
        if amount < 5:   # dust that strangers send to be noticed
            continue
        if b.lower() == me and a.lower() != me:
            came += amount
            payers.add(a.lower())
        elif a.lower() == me and b.lower() != me:
            went[b] += amount
    scope = f" in the last {len(moves)} transfers" if len(moves) >= 50 else ""
    if came:
        w["facts"].append(E.fact("Dollar coins received", f"{usd(came)} from {plural(len(payers), 'wallet')}{scope}"))
    if len(payers) >= 10:
        w["signals"].append(E.sig("warn", f"{len(payers)} different wallets paid into this one{scope}. That fits a wallet that collects from many people, and also a shop or an exchange"))
    total = sum(went.values())
    if not total:
        return
    known = [(addr, amount, label(addr) if i < 5 else "") for i, (addr, amount) in enumerate(went.most_common(8))]
    w["next"] = [a for a, _, name in known if not name][:5]   # an exchange's own wallet links strangers to each other, so it isn't kept
    w["facts"].append(E.fact("Went on to", ", ".join(f"{name or a[:8] + '…' + a[-4:]} ({round(100 * amount / total)}%)" for a, amount, name in known[:4])))
    owner = next((name for _, amount, name in known if name and EXCHANGE.search(name) and amount >= total * 0.2), "")
    if owner:
        brand = EXCHANGE.search(owner).group(0).title()
        w["signals"].append(E.sig("info", f"Money from here went on to an account at {brand}. {brand} knows who owns that account and can tell the police, so give them this address if you paid", "trail"))


def its_owner(w, name):
    """For a wallet that is known to be an exchange's own. Then who paid in and where it went says nothing about one person."""
    brand = EXCHANGE.search(name).group(0).title()
    w["signals"].append(E.sig("info", f"This address belongs to {brand}, an exchange or payment service. It knows whose account is behind a payment and can tell the police, so report it there too if you paid", "trail"))


def tron_flow(w):
    own = tron_label(w)
    if EXCHANGE.search(own):
        return its_owner(w, own)
    rows = got(f"https://api.trongrid.io/v1/accounts/{w['address']}/transactions/trc20?limit=200&contract_address={USDT_TRON}", timeout=20)
    if not isinstance(rows, dict) or not isinstance(rows.get("data"), list):
        raise RuntimeError("the service didn't give an answer")
    moves = [(str(t.get("from")), str(t.get("to")), int(t.get("value") or 0) / 1e6, t.get("block_timestamp")) for t in rows["data"] if t.get("type") == "Transfer"]

    def label(addr):
        try:
            d = got("https://apilist.tronscanapi.com/api/account/tag?address=" + addr) or {}
        except Exception:
            return ""
        return str(d.get("redTag") or d.get("publicTag") or d.get("blueTag") or "")
    trail(w, moves, label)


def tron_label(w):
    """The name the block explorer Tronscan gives to the wallet itself."""
    d = got("https://apilist.tronscanapi.com/api/account/tag?address=" + w["address"])
    if not isinstance(d, dict):
        raise RuntimeError("the service didn't give an answer")
    if d.get("redTag"):
        w["signals"].append(E.sig("bad", f"The block explorer Tronscan marks it as \"{plain(d['redTag'])}\"", "reports"))
    elif d.get("publicTag"):
        w["facts"].append(E.fact("Known as", plain(d["publicTag"])))
    return plain(d.get("publicTag"))


def eth_flow(w):
    names = exchange_names()
    own = names.get(w["address"].lower(), "")
    if own:
        w["facts"].append(E.fact("Known as", own))
        return its_owner(w, own)
    d = got(f"https://eth.blockscout.com/api/v2/addresses/{w['address']}/token-transfers?type=ERC-20", timeout=25)
    if d is None:
        return
    moves = []
    for t in d.get("items") or []:
        coin, total = t.get("token") or {}, t.get("total") or {}
        if coin.get("symbol") in STABLE and str(coin.get("address_hash") or coin.get("address") or "").lower() in STABLE_CONTRACTS:   # anyone can make a coin called USDT
            try:
                amount = int(total.get("value") or 0) / 10 ** int(total.get("decimals") or 18)
            except (TypeError, ValueError):
                continue
            moves.append((str((t.get("from") or {}).get("hash")), str((t.get("to") or {}).get("hash")), amount, t.get("timestamp")))
    trail(w, moves, lambda a: names.get(a.lower(), ""))


STABLE_CONTRACTS = {USDT_ETH.lower(), "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48", "0x6b175474e89094c44da98b954eedeac495271d0f"}   # USDT, USDC, DAI


def btc_owner(w):
    """Which exchange or service a Bitcoin address belongs to, from WalletExplorer, and where its money went."""
    def owner(addr):
        d = got("https://www.walletexplorer.com/api/1/address-lookup?caller=catfish-check&address=" + addr)
        return str((d or {}).get("label") or "")
    label = owner(w["address"])
    if label:
        w["facts"].append(E.fact("Belongs to", label))
        return its_owner(w, label) if EXCHANGE.search(label) else None
    went = Counter()
    rows = got(f"https://mempool.space/api/address/{w['address']}/txs", timeout=20)
    if not isinstance(rows, list):
        raise RuntimeError("the service didn't give an answer")
    for t in rows:
        if any(((i.get("prevout") or {}).get("scriptpubkey_address")) == w["address"] for i in t.get("vin") or []):
            for o in t.get("vout") or []:
                if o.get("scriptpubkey_address") not in (None, w["address"]):
                    went[o["scriptpubkey_address"]] += int(o.get("value") or 0)
    names = {}
    for addr, _ in went.most_common(4):
        names[addr] = owner(addr)
    w["next"] = [a for a, _ in went.most_common(8) if not names.get(a)][:5]
    seen = sorted({n for n in names.values() if n})
    if seen:
        w["facts"].append(E.fact("Went on to", ", ".join(seen)))
        w["signals"].append(E.sig("info", f"Money from here went on to {' and '.join(seen)}. That service knows who owns the account and can tell the police, so give them this address if you paid", "trail"))


def litecoin(w):
    d = got("https://litecoinspace.org/api/address/" + w["address"])
    stats = (d or {}).get("chain_stats")
    if not isinstance(stats, dict):
        raise RuntimeError("the service didn't give an answer")
    received = int(stats.get("funded_txo_sum") or 0) / 1e8
    w["facts"] += [E.fact("Transactions", f"{int(stats.get('tx_count') or 0):,}"), E.fact("Total received", f"{received:,.4f} LTC")]


def solana(w):
    d = ask("https://api.mainnet-beta.solana.com", {"jsonrpc": "2.0", "id": 1, "method": "getBalance", "params": [w["address"]]})
    if "result" not in d:
        if "invalid" in str((d.get("error") or {}).get("message", "")).lower():
            w["signals"].append(E.sig("info", "It has the look of a Solana address, but the network doesn't accept it. Check it was copied in full"))
            return
        raise RuntimeError("the network didn't give an answer")
    w["facts"].append(E.fact("Balance now", f"{int((d['result'] or {}).get('value') or 0) / 1e9:,.4f} SOL"))
    d = ask("https://api.mainnet-beta.solana.com", {"jsonrpc": "2.0", "id": 1, "method": "getSignaturesForAddress", "params": [w["address"], {"limit": 1000}]})
    rows = [r for r in d.get("result") or [] if isinstance(r, dict)]
    if rows:
        first = day(rows[-1].get("blockTime"))
        w["facts"].append(E.fact("Transactions", "1,000 or more" if len(rows) >= 1000 else str(len(rows))))
        if first and len(rows) < 1000:
            w["facts"].append(E.fact("First used", f"{E.iso_day(first)} ({E.age_text(first)})"))
            w["first_used"] = E.iso_day(first)


def ripple(w):
    d = got("https://api.xrpscan.com/api/v1/account/" + w["address"])
    if not d:
        w["signals"].append(E.sig("info", "XRP has no record of this account ever being used"))
        return
    w["facts"].append(E.fact("Balance now", f"{float(d.get('xrpBalance') or 0):,.2f} XRP"))
    made = E.parse_date(d.get("inception"))
    if made:
        w["facts"].append(E.fact("Created", f"{E.iso_day(made)} ({E.age_text(made)})"))
        w["first_used"] = E.iso_day(made)
    who = d.get("accountName") or d.get("parentName") or {}
    if isinstance(who, dict) and who.get("name"):
        w["facts"].append(E.fact("Belongs to" if d.get("accountName") else "Opened by", plain(who["name"])))
    if (d.get("advisory") or {}) if isinstance(d.get("advisory"), dict) else d.get("advisory"):
        w["signals"].append(E.sig("bad", "The XRP explorer has a fraud warning on this account", "reports"))


BANKS = {   # the four letters in a British, Irish or Dutch IBAN, for the ones that open accounts online in minutes, and the big ordinary ones
    "REVO": "Revolut", "MONZ": "Monzo", "SRLG": "Starling", "TRWI": "Wise", "MODR": "Modulr, which runs accounts for apps", "CLRB": "ClearBank, which runs accounts for apps", "PRTX": "Barclays Prepaid", "BUNQ": "bunq", "SAPY": "Equals Money",
    "BARC": "Barclays", "NWBK": "NatWest", "LOYD": "Lloyds", "HBUK": "HSBC", "MIDL": "HSBC", "ABBY": "Santander", "NAIA": "Nationwide", "RBOS": "Royal Bank of Scotland", "TSBS": "TSB", "BOFI": "Bank of Ireland", "AIBK": "AIB",
    "ABNA": "ABN AMRO", "INGB": "ING", "RABO": "Rabobank"}
ONLINE_BANK = re.compile(r"revolut|monzo|starling|wise|modulr|clearbank|prepaid|bunq|equals|n26|solaris|paysera|pfs|payoneer|vivid|sumup|fire financial|swan|treezor|olky|satispay|lunar|qonto|fidor|c24|trade republic|holvi", re.I)


SCHWIFTY = "https://files.pythonhosted.org/packages/a9/0e/919e6dd22cb322cfd3519dbc989e0d5f2a10bfc0a4e88f349463f37aa789/schwifty-2026.11.4-py3-none-any.whl"


def bank_codes():
    """{"banks": {country and bank code: name}, "where": {country: [from, to]}} for the banks of 45 countries, out of the free library schwifty. With it an IBAN doesn't have to be sent to anyone."""
    def tidy(body):
        banks, where = {}, {}
        with zipfile.ZipFile(io.BytesIO(body)) as z:
            files = [i for i in z.infolist() if re.fullmatch(r"schwifty/(?:bank|iban)_registry/\w+(?:\.v2)?\.json", i.filename) and i.file_size < 20 << 20]
            for i in sorted(files, key=lambda i: "manual" not in i.filename):   # what people added by hand has the better names
                d = json.loads(z.read(i))
                if "iban_registry" in i.filename:
                    for cc, x in d.items():
                        spot = (x.get("positions") or {}).get("bank_code")
                        if isinstance(spot, list) and len(spot) == 2 and spot[1] > spot[0]:
                            where.setdefault(cc, spot)
                    continue
                for x in d if isinstance(d, list) else d.get("entries") or []:
                    for code in x.get("bank_codes") or [x.get("bank_code")]:
                        if code and x.get("name"):
                            banks.setdefault(x["country_code"] + code, " ".join(str(x["name"]).split())[:80] + (" (closed)" if x.get("status") == "closed" else ""))
        if len(banks) < 10_000 or len(where) < 50:
            raise RuntimeError("the list has a new layout, so it wasn't used")
        return json.dumps({"banks": banks, "where": where}, ensure_ascii=False)
    with open(kept("bank-codes.json", SCHWIFTY, tidy), encoding="utf-8") as f:
        return json.load(f)


def bank(r):
    """Which bank an IBAN belongs to."""
    iban = r["iban"].replace(" ", "")
    name, failed = BANKS.get(iban[4:8], "") if iban[:2] in ("GB", "IE", "NL") else "", None
    if not name:
        try:
            codes = bank_codes()
            a, b = codes["where"].get(iban[:2]) or (0, 0)
            name = codes["banks"].get(iban[:2] + iban[4 + a:4 + b], "") if b else ""
        except E.Offline:
            raise
        except Exception as exc:   # openIBAN may still know it
            failed = exc
    if not name and iban[:2] in ("DE", "AT", "CH", "LI", "BE", "LU", "NL"):
        d = got(f"https://openiban.com/validate/{iban}?getBIC=true&validateBankCode=true")
        name = str(((d or {}).get("bankData") or {}).get("name") or "")
    if failed and not name:
        raise failed
    if name:
        r["bank"] = name
        r["signals"].append(E.sig("info", f"The account is at {name}" + (". That is an account someone can open online in minutes, also from abroad" if ONLINE_BANK.search(name) else "")))


def routing(number):
    """Whether nine digits can be a US bank's routing number, by the check digit."""
    d = [int(c) for c in number]
    return sum(a * b for a, b in zip(d, (3, 7, 1) * 3)) % 10 == 0 and number[:2] in {f"{n:02d}" for n in (*range(1, 13), *range(21, 33), *range(61, 73), 80)}


# ---------------------------------------------------------------- invite and message links

def whatsapp(case, wrote, case_dir):
    """The name and picture WhatsApp shows to anyone who opens a link to a number. Only business accounts have that, and anyone can start one: [{"number", "name", "official", "image", "where"}].
    An ordinary account looks the same as no account, so for those nothing is said."""
    main, numbers = e164(case), {}
    for n, where in [(main, "their phone number")] + [("+" + d, "a WhatsApp link in the chat") for u in wrote.get("links", []) for d in re.findall(r"(?:wa\.me/|whatsapp\.com/send/?\?(?:\S*&)?phone=)\+?(\d{7,15})\b", u)] + [(x, "a number in the chat") for x in wrote.get("phones", [])]:
        digits = re.sub(r"\D", "", n or "")
        if str(n).strip().startswith("+") and 7 <= len(digits) <= 15:
            numbers.setdefault(digits, where)
    found = []

    def one(digits, where):
        text = got("https://wa.me/" + digits, as_json=False, timeout=20, pick=lambda h: json.dumps([meta(h, "og:title"), meta(h, "og:image"), meta(h, "og:description")]))
        name, image, about = json.loads(text) if text else ("", "", "")
        if not name:
            raise RuntimeError("the page came without a title in it")
        if name.strip().lower() in ("share on whatsapp", "whatsapp", "whatsapp.com") or "pps.whatsapp.net" not in str(image) and "business account" not in str(about).lower():
            return
        found.append({"number": "+" + digits, "name": name[:80], "official": "official" in str(about).lower(), "where": where, "main": "+" + digits == main,
                      "image": E.save_image(case_dir, f"found-whatsapp-{digits}", image) if "+" + digits == main and "pps.whatsapp.net" in str(image) else ""})
    E.run_parallel([(f"WhatsApp {'their number' if '+' + d == main else 'number in the chat ' + str(i)}", lambda d=d, w=w: one(d, w)) for i, (d, w) in enumerate(list(numbers.items())[:5])], workers=5)
    return sorted(found, key=lambda x: (not x["main"], x["number"]))


def invite(host, url, r, case):
    """What a link into an app leads to. True if it was one of those, so the site itself needn't be judged."""
    path, query = urllib.parse.urlsplit(url).path, urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    parts = [p for p in path.split("/") if p]
    if host in ("discord.gg", "discord.com", "discordapp.com") and parts and (host == "discord.gg" or parts[0] == "invite"):
        job = ("Discord invite", lambda: discord(parts[-1], r))
    elif host in ("t.me", "telegram.me", "telegram.dog") and parts:
        job = ("Telegram link", lambda: telegram_group(parts, r))
    elif host in ("wa.me", "api.whatsapp.com", "whatsapp.com") and (host == "wa.me" or "phone" in query):
        digits = re.sub(r"\D", "", (query.get("phone") or [parts[-1] if parts else ""])[0])
        if 8 <= len(digits) <= 15:
            r["phone"], r["invite"] = "+" + digits, "wa.me/" + digits
            mine = e164(case)[1:]
            r["facts"].append(E.fact("WhatsApp number", "+" + digits))
            r["signals"].append(E.sig("info", "It opens a WhatsApp chat with the same number they gave you" if mine == digits else f"It opens a WhatsApp chat with +{digits}" + (", which isn't the number they gave you" if mine else ". Start a check with that number")))
        return True
    elif host == "chat.whatsapp.com" and parts:
        job = ("WhatsApp group", lambda: whatsapp_group(parts[-1], r))
    elif host == "testflight.apple.com":
        r["signals"].append(E.sig("bad", "It installs an app through TestFlight, Apple's system for unfinished apps. Those aren't checked like the ones in the App Store, and fake trading apps are often handed out this way", "app"))
        r["invite"] = host + path.rstrip("/")
        return True
    elif host in ("apps.apple.com", "itunes.apple.com") and re.search(r"/id\d+", path):
        job = ("App Store", lambda: apple_app(re.search(r"/id(\d+)", path).group(1), r))
    elif host == "play.google.com" and query.get("id"):
        job = ("Google Play", lambda: google_app(query["id"][0], r))
    elif host in ("paypal.me", "paypal.com") and parts and (host == "paypal.me" or parts[0] == "paypalme"):
        job = ("PayPal page", lambda: paypal(parts[1] if parts[0] == "paypalme" and len(parts) > 1 else parts[0], r, case))
    elif host == "gofundme.com" and "f" in parts[:2] and len(parts) > parts.index("f") + 1:   # some have the language first, /en-gb/f/
        job = ("GoFundMe page", lambda: gofundme(parts[parts.index("f") + 1], r, case))
    elif (spot := map_pin(host, url)):
        job = ("Map link", lambda: pinned(spot, r, case))
    elif host == "monzo.me" and parts:
        job = ("Monzo page", lambda: monzo(parts[0], r, case))
    elif host == "chats.viber.com" and parts:
        job = ("Viber group", lambda: titled("https://chats.viber.com/" + urllib.parse.quote(parts[0]), r, "Viber group", ("", "Rakuten Viber")))
    elif host == "open.kakao.com" and len(parts) > 1:
        job = ("KakaoTalk chat", lambda: titled("https://open.kakao.com/" + "/".join(urllib.parse.quote(p) for p in parts[:2]), r, "KakaoTalk chat", ("", "KakaoTalk Open Chat")))
    elif host == "line.me" and len(parts) > 2 and parts[:2] == ["ti", "g2"]:
        job = ("LINE group", lambda: titled("https://line.me/ti/g2/" + urllib.parse.quote(parts[2]), r, "LINE group", ("", "LINE OPENCHAT")))
    elif re.search(r"\.(apk|xapk|mobileconfig|ipa|exe|msi|scr|dmg)$", path, re.I):
        r["signals"].append(E.sig("bad", "It downloads a program or a settings file straight from a website, outside the app stores. Don't open it: that is how fake trading apps and spyware get onto phones", "app"))
        return False
    else:
        for rx, who, codes in PAY_PAGES:
            if re.match(rx, host + path, re.I):
                where, home = [country_name(c) for c in codes.split()], country_of(case.get("location", ""))
                r["signals"].append(E.sig("warn" if home and home not in codes.split() else "info", f"This is a payment page of {who}, which pays out to accounts in {where[0] if len(where) == 1 else ', '.join(where[:-1]) + ' and ' + where[-1]}"
                                                                                                    + (f". They say they live in {the_country(home)}, so ask whose account it is" if home and home not in codes.split() else ""), "place"))
                r["invite"] = host + path.rstrip("/")
                r["pays"] = codes if " " not in codes else ""
                return True
        return False
    r["invite"] = host + urllib.parse.urlsplit(url).path.rstrip("/")
    E.check(*job)
    return True


def discord(code, r):
    status, d, _ = E.look(f"https://discord.com/api/v9/invites/{urllib.parse.quote(code)}?with_counts=true")
    if status == 404:
        r["signals"].append(E.sig("info", "The Discord invite has expired or was taken down"))
        return
    if status != 200 or not isinstance(d, dict):
        raise RuntimeError(f"HTTP {status}")
    g = d.get("guild") or {}
    r["facts"] += [E.fact("Discord server", plain(g.get("name"))), E.fact("Members", f"{int(d.get('approximate_member_count') or 0):,}")]
    if str(g.get("id") or "").isdigit():
        made = day((int(g["id"]) >> 22) + 1420070400000)   # the number of a server holds the time it was made
        r["facts"].append(E.fact("Made on", f"{E.iso_day(made)} ({E.age_text(made)})"))
        if E.days_since(made) < 90:
            r["signals"].append(E.sig("warn", f"The Discord server is only {plural(max(0, E.days_since(made)), 'day')} old", "young"))
    pitch(f"{g.get('name')} {g.get('description')}", r)


def pitch(text, r):
    if re.search(r"\b(crypto|bitcoin|btc|usdt|forex|trading|trader|signals?|invest\w*|profits?|mining|staking|airdrop)\b", str(text or ""), re.I):
        r["signals"].append(E.sig("warn", "The group is about trading, crypto or investing. In fake investment groups, most of the happy members are the scammers", "app"))


def telegram_group(parts, r, case):
    name = parts[1] if parts[0] == "s" and len(parts) > 1 else parts[0]
    text = got("https://t.me/" + urllib.parse.quote(name, safe="+"), as_json=False, pick=lambda h: json.dumps([meta(h, "og:title"), meta(h, "og:description"), plain((re.search(r'tgme_page_extra">(.*?)</div>', h, re.S) or ["", ""])[1])]))
    title, about, extra = json.loads(text) if text else ["", "", ""]
    if not title or title.startswith(("Telegram: Contact", "Telegram – ")):
        r["signals"].append(E.sig("info", "Telegram shows nothing public behind this link"))
        return
    r["facts"].append(E.fact("On Telegram", title))
    if re.search(r"member|subscriber", extra):
        r["facts"].append(E.fact("Size", extra))
    pitch(f"{title} {about}", r)
    if "subscriber" in extra and re.fullmatch(r"\w{4,32}", name):   # a channel shows its posts to everyone, a group doesn't
        E.check(f"Posts of t.me/{name}", onpage.channel, name, r, case, onpage.known_about(case))


def whatsapp_group(code, r):
    title = got("https://chat.whatsapp.com/" + urllib.parse.quote(code), as_json=False, pick=lambda h: json.dumps([meta(h, "og:title"), "whatsapp" in h.lower()]))
    title, theirs = json.loads(title) if title else ("", True)
    if not theirs:
        raise RuntimeError("the page wasn't WhatsApp's")
    if not title:
        r["signals"].append(E.sig("info", "The WhatsApp group invite no longer works, or WhatsApp doesn't show its name"))
        return
    r["facts"].append(E.fact("WhatsApp group", title))
    pitch(title, r)


def titled(url, r, what, nothing):
    """The name of a group, from the page behind its invite link."""
    text = got(url, as_json=False, pick=lambda h: json.dumps([meta(h, "og:title"), meta(h, "og:description")]))
    title, about = json.loads(text) if text else ("", "")
    if title in nothing:
        r["signals"].append(E.sig("info", f"The {what} behind this link is closed, or its name isn't shown"))
        return
    r["facts"].append(E.fact(what, title))
    pitch(f"{title} {about}", r)


PAY_PAGES = (   # pages to pay somebody on, by services that only serve a few countries
    (r"(?:[\w-]+\.)?paystack\.(?:com/(?:pay|buy)/|shop/)", "Paystack", "NG GH KE ZA CI"), (r"(?:[\w-]+\.)?flutterwave\.com/(?:pay|donate|store|v3/hosted/pay)/", "Flutterwave", "NG GH KE UG TZ ZA RW"), (r"(?:[\w-]+\.)?selar\.(?:co|com)/(?!(?:blog|about|pricing|login|register|features|help|support|contact|terms|privacy|explore|discover)\b)\w", "Selar", "NG GH KE UG TZ ZA"),
    (r"(?:razorpay\.me|rzp\.io|pages\.razorpay\.com)/", "Razorpay", "IN"), (r"(?:pm\.link|paymongo\.page)/", "PayMongo", "PH"), (r"send\.monobank\.ua/", "monobank", "UA"), (r"(?:yoomoney\.ru|money\.yandex\.ru)/(?:to|quickpay)", "YooMoney", "RU"),
    (r"(?:tinkoff\.ru|tbank\.ru)/(?:rm|cf|collectmoney)/", "T-Bank", "RU"), (r"pay\.kaspi\.kz/", "Kaspi", "KZ"), (r"(?:toyyibpay|billplz)\.com/\w", "toyyibPay or Billplz", "MY"), (r"mpago\.(?:la|li)/|link\.mercadopago\.com", "Mercado Pago", "AR BR CL CO MX PE UY"))


def map_pin(host, url):
    """(latitude, longitude) of the place a map link shows, or None."""
    if not re.search(r"(?:^|\.)google\.[a-z.]{2,6}$|^maps\.apple\.com$|(?:^|\.)waze\.com$|^(?:www\.)?openstreetmap\.org$", host):
        return None
    text = urllib.parse.unquote(url)
    n = r"(-?\d{1,3}\.\d{2,})"
    for rx in (rf"!3d{n}!4d{n}", rf"[?&](?:q|query|ll|center|destination|daddr|coordinate|navigate)=(?:loc:)?{n},\s*\+?{n}", rf"/(?:search|place|dir)/(?:[^/@]*/)?{n},\s*\+?{n}", rf"mlat={n}&mlon={n}", rf"/@{n},{n}", rf"#map=\d+/{n}/{n}"):
        m = re.search(rx, text)
        if m and abs(float(m.group(1))) <= 90 and abs(float(m.group(2))) <= 180:
            return float(m.group(1)), float(m.group(2))
    return None


def pinned(spot, r, case):
    """Where a map link they sent points. Somebody who shares "my location" shares it to the metre."""
    found = place_name(*spot)
    cc, shown = found["country"], found["name"]
    if not cc:
        r["facts"].append(E.fact("The map shows", f"{spot[0]:.4f}, {spot[1]:.4f}"))
        return
    r["facts"].append(E.fact("The map shows", shown))
    r["pin"] = {"country": cc, "place": shown}
    home = country_of(case.get("location", ""))
    if home and home != cc:
        r["signals"].append(E.sig("info", f"The map link points to {shown}, but they say they live in {the_country(home)}. If they sent it as where they are, ask. If it is a place to visit, it means nothing", "place"))


def gofundme(slug, r, case):
    """A campaign to raise money: who runs it, from where, since when."""
    def pick(h):
        m = re.search(r'id="__NEXT_DATA__"[^>]*>(.*?)</script>', h, re.S)
        try:
            state = json.loads(m.group(1))["props"]["pageProps"]["__APOLLO_STATE__"] if m else {}
        except (ValueError, KeyError, TypeError, RecursionError):
            state = {}
        run = next((v for k, v in state.items() if k.startswith("Fundraiser:") and isinstance(v, dict) and v.get("title")), None) if isinstance(state, dict) else None
        if not run:
            return json.dumps(None)
        who = lambda x: " ".join(str((state.get((x or {}).get("__ref")) or {}).get(k) or "") for k in ("firstName", "lastName")).strip() if isinstance(x, dict) else ""   # noqa: E731
        kept_keys = {k: run.get(k) for k in ("title", "createdAt", "donationCount", "state")}
        return json.dumps(dict(kept_keys, by=who(run.get("organizer")), to=who(run.get("beneficiary")), place=run.get("location") or {}, amount=run.get("currentAmount") or {}))
    text = got("https://www.gofundme.com/f/" + urllib.parse.quote(slug), as_json=False, timeout=20, pick=pick)
    d = json.loads(text) if text else None
    if text is None:
        r["signals"].append(E.sig("info", "The GoFundMe campaign isn't there any more"))
        return
    if not d:
        raise RuntimeError("the page came without a campaign in it")
    place, amount, made = d["place"], d["amount"], E.parse_date(d.get("createdAt"))
    where = ", ".join(x for x in (str(place.get("city") or ""), country_name(place["countryCode"]) if place.get("countryCode") else "") if x)
    r["facts"] += [E.fact("Campaign", plain(d["title"])), *([E.fact("Run by", d["by"])] if d["by"] else []), *([E.fact("For", d["to"])] if d["to"] and d["to"] != d["by"] else []), *([E.fact("From", where)] if where else []),
                   *([E.fact("Started", f"{E.iso_day(made)} ({E.age_text(made)})")] if made else []), *([E.fact("Raised", f"{int(float(amount['amount'])):,} {amount.get('currencyCode') or ''}".strip())] if str(amount.get("amount") or "").replace(".", "", 1).isdigit() else [])]
    names = [n for n in (d["by"], d["to"]) if n and " " in n]
    if case.get("name") and names and not any(names_match(n, case["name"]) is not False for n in names):
        r["signals"].append(E.sig("warn", f"The campaign is run by {names[0]}" + (f" for {names[1]}" if len(names) > 1 else "") + f", not {case['name']}. Scammers copy the campaigns of real people in need, so ask how they know them", "name"))
    if made and E.days_since(made) < 60:
        r["signals"].append(E.sig("info", f"The campaign was started {plural(max(0, E.days_since(made)), 'day')} ago", "young"))


def monzo(name, r, case):
    """Monzo is a British bank. Its payment pages show the account holder's name."""
    def pick(h):
        return json.dumps([meta(h, "og:title"), (re.search(rf">([^<>]{{3,60}})</[^>]+>(?:\s*<[^>]+>)*\s*@(?:<!-- -->)?{re.escape(name)}\b", h, re.I) or ["", ""])[1]])
    title, full = json.loads(got("https://monzo.me/" + urllib.parse.quote(name), as_json=False, pick=pick) or '["", ""]')
    if not title and not full:
        raise RuntimeError("the page wasn't one of Monzo's")
    shown = plain(full) or re.sub(r"^Pay ", "", title) if title.startswith("Pay ") else ""
    if not shown:
        r["signals"].append(E.sig("info", "There is no Monzo page under this name"))
        return
    r["facts"].append(E.fact("Monzo shows the name", shown))
    if case.get("name") and " " in shown and names_match(shown, case["name"]) is False:
        r["signals"].append(E.sig("warn", f"The Monzo account belongs to {shown}, not {case['name']}. Asking you to pay somebody else is a common sign of a scam", "name"))


def app_facts(r, name, seller, made, ratings, what):
    r["facts"] += [E.fact("App", name), E.fact("From", seller)]
    if made:
        r["facts"].append(E.fact(what, f"{E.iso_day(made)} ({E.age_text(made)})"))
        if what == "First released" and E.days_since(made) < 180:
            r["signals"].append(E.sig("warn", f"The app has only been in the store for {plural(max(1, E.days_since(made)), 'day')}. Fake trading apps slip into the stores for a few weeks at a time", "young"))
    if ratings:
        r["facts"].append(E.fact("Popularity", ratings))


def apple_app(app_id, r):
    d = got("https://itunes.apple.com/lookup?id=" + app_id)
    if not isinstance((d or {}).get("results"), list):
        raise RuntimeError("the service sent something else than an answer")
    a = next(iter(d["results"]), None)
    if not a:
        r["signals"].append(E.sig("warn", "This app is no longer in the App Store. Apple may have removed it"))
        return
    n = int(a.get("userRatingCount") or 0)
    app_facts(r, a.get("trackName"), a.get("sellerName"), E.parse_date(a.get("releaseDate")), f"{n:,} ratings", "First released")
    if n < 50 and re.search(r"finance|business|utilities", str(a.get("primaryGenreName") or ""), re.I):
        r["signals"].append(E.sig("warn", f"Almost nobody has rated this {str(a['primaryGenreName']).lower()} app ({n} ratings). Real money apps have thousands", "app"))


def google_app(app_id, r):
    def pick(html):
        return json.dumps([plain((re.search(r'itemprop="name">([^<]{1,80})', html) or ["", ""])[1]) or re.sub(r" - Apps on Google Play$", "", meta(html, "og:title")),
                           plain((re.search(r'/store/apps/dev(?:eloper)?\?id=[^"]*"[^>]*><span>([^<]*)', html) or ["", ""])[1]), (re.search(r'"([\d,]+\+)"', html) or ["", ""])[1]])
    text = got(f"https://play.google.com/store/apps/details?hl=en&gl=US&id={urllib.parse.quote(app_id)}", as_json=False, pick=pick)
    if not text:
        r["signals"].append(E.sig("warn", "This app is no longer on Google Play. Google may have removed it"))
        return
    name, seller, installs = json.loads(text)
    if not name:
        raise RuntimeError("the page came without the app in it")
    app_facts(r, name, seller, None, f"{installs} downloads" if installs else "", "")
    if installs and int(re.sub(r"\D", "", installs)) <= 1000:
        r["signals"].append(E.sig("warn", f"Hardly anyone has installed this app ({installs} downloads)", "app"))


def paypal(name, r, case):
    from sources import paypal_me
    page = paypal_me(name)
    if not page:
        r["signals"].append(E.sig("info", "There is no PayPal page under this name"))
        return
    r["facts"].append(E.fact("PayPal shows the name", page["name"]))
    if case.get("name") and names_match(page["name"], case["name"]) is False:
        r["signals"].append(E.sig("warn", f"The PayPal page belongs to {page['name']}, not {case['name']}. Asking you to pay somebody else is a common sign of a scam", "name"))


# ---------------------------------------------------------------- sites

NOT_THEIRS = {"mail.com", "protonmail.com", "tuta.com", "tutanota.com", "pm.me", "gmx.fr", "aol.com", "calendly.com", "amf-france.org", "email.pandadoc.net", "fsma.be", "amf.org",
              "dr.com", "europe.com", "consultant.com", "accountant.com", "financier.com", "lawyer.com", "email.com", "usa.com", "post.com", "engineer.com", "execs.com", "representative.com", "asia.com", "writeme.com", "myself.com", "doctor.com"}   # named in the lists of France and Belgium for what someone did with them. The last ones are given out by mail.com
AMF = "https://data.opensanctions.org/datasets/latest/fr_illegal_financial_services/entities.ftm.json"   # the regulator's own server drops the connection now and then
OFFICIAL = (("CERT Polska, Poland's national computer security team", "official-certpl.txt", "https://hole.cert.pl/domains/v2/domains.txt"),
            ("Singapore's financial regulator (MAS)", "official-mas.txt", "https://www.mas.gov.sg/api/v1/ialsearch?wt=json&rows=3000&q=*:*&fl=website_s"),
            ("Switzerland's financial regulator (FINMA)", "official-finma.txt", "https://data.opensanctions.org/datasets/latest/ch_finma_warnings/entities.ftm.json"),
            ("France's financial regulator (AMF)", "official-france-2.txt", AMF),
            ("Belgium's financial regulator (FSMA)", "official-belgium.txt", "https://www.fsma.be/en/warnings/de-companies-operating-unlawfully-in-belgium?page&_format=csv"),
            ("the EU's market authority (ESMA), as a crypto firm without a licence", "official-esma.txt", "https://www.esma.europa.eu/sites/default/files/2024-12/NCASP.csv"),
            ("Malaysia's central bank (BNM), as not licensed there", "official-malaysia-bank.txt", "https://data.opensanctions.org/datasets/latest/my_consumer_alert_list/entities.ftm.json"),
            ("Malaysia's securities regulator (SC), as not licensed there", "official-malaysia.txt", "https://data.opensanctions.org/datasets/latest/my_investor_alert_list/entities.ftm.json"),
            ("the FBI, as part of a network that runs investment scams (Funnull, 2025)", "official-funnull.txt", "https://www.ic3.gov/CSA/2025/Complete_List_of_Domains_Attributed_to_Funnull.zip"),
            ("Taiwan's police, as a fake investment or betting site", "official-taiwan.txt", "https://opdadm.moi.gov.tw/api/v1/no-auth/resource/api/dataset/033197D4-70F4-45EB-9FB8-6D83532B999A/resource/A00B1802-6A4A-42B4-B842-B66A2D937DAE/download"),
            ("Taiwan's police, as a scam site they had blocked", "official-taiwan-blocked.txt", "https://opdadm.moi.gov.tw/api/v1/no-auth/resource/api/dataset/29E8E643-88ED-4952-B21E-BD42A3B7108C/resource/B2C9BCB7-D254-4D91-B169-908B706A9CD2/download"),
            ("Russia's central bank, as a pyramid scheme or a firm without a licence", "official-russia.txt", "https://www.cbr.ru/inside/warning-list/black-list-json"),
            ("Lithuania's central bank, as an illegal financial service", "official-lithuania.txt", "https://data.opensanctions.org/datasets/latest/lt_illegal_websites/entities.ftm.json"),
            ("Turkey's cyber security agency", "official-turkey.txt", "https://raw.githubusercontent.com/elliotwutingfeng/USOM-Blocklists/main/urls.txt"),   # through a copy made every day
            ("Britain's financial regulator (FCA), as a firm without a licence (list of November 2026)", "official-fca-2026-11.txt", "https://huggingface.co/datasets/ocodata/fca-warning-list-2026-11/resolve/main/fca-warning-list-2026-11.csv"),
            ("Hong Kong's bank regulator (HKMA), as a fake bank site", "official-hkma.txt", "https://api.hkma.gov.hk/public/bank-svf-info/fraudulent-bank-scams?lang=en&pagesize=1000")) + warned.SITE_LISTS
FDIC = "https://api.fdic.gov/banks/institutions?filters=ACTIVE:1&fields=NAME,WEBADDR&limit=10000&format=json"


def hosts_in(text):
    """Every site named in a text, also when written so that it can't be clicked: hxxps://bad[.]example."""
    text = str(text or "").replace("[.]", ".").replace("(.)", ".").replace("[:]", ":").replace("hxxp", "http")
    return {h for h in (host_of(u if "://" in u else "http://" + u) for u in re.split(r"[\s;,|<>\"']+", text) if "." in u) if h}


def official_lists(targets):
    """{host: [names of official warning lists it is on]}, and how many lists could be read."""
    on, read = {t: [] for t in targets if t}, []

    def tidy(body):
        if body[:2] == b"PK" and b"xl/worksheets" not in body:
            with zipfile.ZipFile(io.BytesIO(body)) as z:
                names = [i for i in z.infolist() if i.filename.lower().endswith(".txt") and i.file_size < 50 << 20]
                body = b"\n".join(z.read(i) for i in names[:3])
        text = body.decode("utf-8", "replace")
        if (listed := warned.sites_in(body, hosts_in)) is not None:
            found = listed
        elif text.lstrip("\ufeff").startswith("Title;"):   # the list of Belgium
            found = {h.removeprefix("www.") for h in re.findall(r"(?<![\w.-])(?:[a-z0-9-]+\.)+[a-z]{2,24}(?![\w-])", re.sub(r"[^\s\";,]+@", " ", text.lower()))} - MAJOR_SITES - SHARED_SITES - E.FREE_MAIL - NOT_THEIRS
        elif "ae_website" in text[:600]:   # the EU's list has a column for the address
            found = {h for row in csv.DictReader(io.StringIO(text.lstrip("\ufeff"))) for h in hosts_in(row.get("ae_website"))} - MAJOR_SITES - SHARED_SITES
        elif '"ftm' in text[:400] or '"schema":' in text[:2000]:   # a list by OpenSanctions, one record per line
            found = {h for line in text.splitlines() if '"website"' in line for x in json.loads(line)["properties"].get("website") or [] for h in hosts_in(x)} - MAJOR_SITES - SHARED_SITES - E.FREE_MAIL - NOT_THEIRS   # the French one has email addresses too
        elif ",fca_url," in text[:400]:   # Britain: everything the FCA warned about in three months, as published by OCODATA
            found = {h for row in csv.DictReader(io.StringIO(text)) for h in hosts_in(row.get("site")) if "*" not in h} - MAJOR_SITES - SHARED_SITES - E.FREE_MAIL - NOT_THEIRS
        elif text.lstrip("\ufeff").startswith(("網站名稱", "民國年月")):   # Taiwan: the address is in the second column
            found = {h for row in csv.reader(io.StringIO(text.lstrip("\ufeff"))) if len(row) > 1 for h in hosts_in(row[1])} - MAJOR_SITES - SHARED_SITES
        elif text.lstrip().startswith('{"RC"'):   # Russia: one firm can have many sites
            found = {h for x in json.loads(text)["RC"] if isinstance(x, dict) for h in hosts_in(x.get("Site"))} - MAJOR_SITES - SHARED_SITES
        elif text.lstrip().startswith("{"):
            d = json.loads(text)
            rows = [x.get("website_s") for x in (d.get("response") or {}).get("docs") or []] + [x.get("fraud_website_address") for x in (d.get("result") or {}).get("records") or []]
            found = {h for x in rows for h in hosts_in(x)} - MAJOR_SITES - SHARED_SITES
        else:
            found = {x.strip().lower().removeprefix("www.") for x in text.splitlines() if re.fullmatch(r"[\w-]+(\.[\w-]+)+", x.strip())} - MAJOR_SITES - SHARED_SITES - SHORTENERS
        if len(found) < 80:
            raise RuntimeError("the list has a new layout, so it wasn't used")
        return "\n" + "\n".join(sorted(found)) + "\n"

    def one(name, file, url):
        with open(kept(file, url, tidy), "rb") as f:
            data = f.read()
        read.append(name)
        for t in on:
            if f"\n{t}\n".encode() in data:
                on[t].append(name)
    E.run_parallel([(f"Official list: {n.split(',')[0].split(' (')[0]}", lambda n=n, f=f, u=u: one(n, f, u)) for n, f, u in OFFICIAL], workers=5)
    return on, len(read)


def phone_numbers(text):
    """The digits of each number in "800-555-0147 888-555-0148, +44 (0)20 7946 0123"."""
    found, text = [], text.replace("(0)", "")
    us = r"(?<![\d+])(?:\+?1[ .-]{0,2})?\(?\d{3}\)?[ .-]{0,2}\d{3}[ .-]{0,2}\d{4}(?!\d)"
    for part in re.split(r"(?=\+)|[,;/]", text):
        if not part.startswith("+") or re.match(r"\+1(?!\d{11})", part):
            found += re.findall(us, part)
            part = re.sub(us, " , ", part)
        found += re.findall(r"\+?\d[\d ().-]{7,18}\d", part)
    return [re.sub(r"\D", "", n) for n in found]


def sec_list():
    """The US SEC's public alert of firms that sell investments without being registered, invented regulators, and people posing as real firms: {"domains": {site: name},
    "names": {...}, "phones": {digits: name}, "emails": {...}}. The SEC refuses programs, so it is read from the copy OpenSanctions makes every day."""
    def tidy(body):
        rows = [json.loads(line) for line in body.decode("utf-8", "replace").splitlines() if line.strip()]
        kind = {r["properties"]["entity"][0]: (r["properties"].get("program") or [""])[0] for r in rows if r.get("schema") == "Sanction" and r["properties"].get("entity")}
        out = {"domains": {}, "names": {}, "phones": {}, "emails": {}, "posing": []}
        for r in rows:
            p, name = r["properties"], next(iter(r["properties"].get("name") or []), "")
            if r.get("schema") == "Sanction" or not name:
                continue
            for x in p.get("website") or []:
                out["domains"].update({h: name for h in hosts_in(x) if h not in MAJOR_SITES | SHARED_SITES})
            for x in p.get("phone") or []:
                for digits in phone_numbers(x):
                    out["phones"]["1" + digits if len(digits) == 10 else digits] = name
            out["emails"].update({x.strip().lower(): name for x in p.get("email") or [] if "@" in x})
            if not kind.get(r.get("id"), "").startswith("Impersonators"):   # those have the name of the honest firm
                out["names"].update({E.company_key(n): n for n in p.get("name") or [] if len(E.company_key(n)) >= 6})
            else:
                out["posing"].append(name)
        if len(out["domains"]) < 500 or len(out["phones"]) < 300:
            raise RuntimeError("the list has a new layout, so it wasn't used")
        return json.dumps(out)
    with open(kept("sec-pause-2.json", "https://data.opensanctions.org/datasets/latest/us_sec_pause/entities.ftm.json", tidy), encoding="utf-8") as f:
        return json.load(f)


def french_mail():
    """The email addresses on the French regulator's list of people who sold loans and investments under false names. Those with "prénom.nom" in them are patterns, not addresses."""
    def tidy(body):
        found = {x.strip().lower() for line in body.decode("utf-8", "replace").splitlines() if '"email"' in line for x in json.loads(line)["properties"].get("email") or []}
        found = {x for x in found if re.fullmatch(r"[\w.+-]+@[\w.-]+\.[a-z]{2,24}", x) and not re.match(r"(?:.*[._-])?(?:pr[ée]nom|nom|initiales?|xx+)(?:[._-].*)?@", x)}
        if len(found) < 100:
            raise RuntimeError("the list has a new layout, so it wasn't used")
        return json.dumps(sorted(found))
    with open(kept("amf-mail.json", AMF, tidy), encoding="utf-8") as f:
        return {scamlist.plain_mail(x): x for x in json.load(f)}


def on_french_list(case, wrote, papers, reply_to=""):
    """The same for email addresses that France's regulator warns about."""
    asked = [(case.get("email"), "their email address"), (reply_to, "the address their email asks replies to")] + [(x, "an email address in the chat") for x in wrote.get("emails", [])] + [(x, f"in the document {d.get('file')}") for d in papers for x in d.get("emails") or []]
    if not any(x for x, _ in asked):
        return []
    listed, out = french_mail(), {}
    for value, where in asked:
        if value and scamlist.plain_mail(value) in listed:
            out.setdefault(scamlist.plain_mail(value), {"value": value, "firm": "", "where": where, "posing": False, "list": "France's financial regulator (AMF)"})
    return list(out.values())


def on_sec_list(case, wrote, papers):
    """Every number and email address they used, in the case, the chat or a document, that a fake firm on the SEC's list used too: [{"value", "firm", "where"}]."""
    listed, out = sec_list(), []
    asked = [(e164(case), "phone", "their phone number"), ((case.get("email") or "").lower(), "email", "their email address")]
    asked += [(x, "phone", "a number in the chat") for x in wrote.get("phones", [])] + [(x.lower(), "email", "an email address in the chat") for x in wrote.get("emails", [])]
    asked += [(x, kind, f"in the document {d.get('file')}") for d in papers for kind, key in (("phone", "phones"), ("email", "emails")) for x in d.get(key) or []]
    for value, kind, where in asked:
        digits = re.sub(r"\D", "", value)
        firm = listed["emails"].get(value) if kind == "email" else listed["phones"].get(digits) or (listed["phones"].get("1" + digits) if len(digits) == 10 else None)
        if value and firm and not any(o["value"] == value for o in out):
            out.append({"value": value, "firm": firm, "where": where, "posing": firm in listed.get("posing", [])})
    return out


def fake_firm(case, item):
    """Whether the company they say they work for has the name of a firm on the SEC's list."""
    name = (case.get("employer") or "").strip()
    if not name:
        return []

    def one():
        hit = sec_list()["names"].get(E.company_key(name))
        if hit:
            item("US warning list: their employer", "found", f"The SEC warns about a firm called \"{hit}\", which isn't registered or doesn't exist. Honest firms can have the same name, so compare the address and the phone number.",
                 [{"label": hit, "sub": "SEC public alert (PAUSE)", "url": "https://www.sec.gov/enforcement-litigation/public-alerts-unregistered-soliciting-entities"}], level="warn", badge="Same name")
    return [("SEC list, their employer", one)]


def fake_site(domain, r):
    """The list of fake banks, couriers and companies that the volunteers of Artists Against 419 have kept since 2003. One question per site."""
    text = got("https://db.aa419.org/fakebankslist.php?Submit=Go&psearch=" + urllib.parse.quote(domain), as_json=False, timeout=20, pick=lambda h: plain(h[h.find("Quick Search"):])[:3000])
    if "No records found" in (text or ""):
        return
    m = re.search(rf"https?://(?:www\.)?{re.escape(domain)}\S*\s+(.{{2,80}}?)\s+(?:active|dead|inactive|suspended|closed|down|\d{{4}}-)", text or "", re.I)
    if not m:
        if "Records" in (text or ""):
            return   # it matched some other address
        raise RuntimeError("the page came without a result in it")
    words = m.group(1).split()
    name = " ".join(words[:len(words) // 2]) if len(words) % 2 == 0 and words[:len(words) // 2] == words[len(words) // 2:] else m.group(1)   # the page shows each name twice
    r["signals"].append(E.sig("bad", f"On the list of fake companies kept by Artists Against 419, as \"{name}\"", "reports"))


def real_bank(domain, title, r):
    """For a site that calls itself a bank: whether a US bank that is insured by the FDIC uses this address."""
    words = f"{domain} {title}".lower()
    if not re.search(r"\bbank|bank\b|bank[a-z]*\.|credit union|\btrust\b.*\b(bank|finance|savings)", words) or re.search(r"foodbank|bloodbank|powerbank|databank|banksy", words):
        return

    def tidy(body):
        rows = [x["data"] for x in json.loads(body)["data"]]
        found = {h: str(x.get("NAME")) for x in rows for h in hosts_in(x.get("WEBADDR"))}
        if len(found) < 1000:
            raise RuntimeError("the list has a new layout, so it wasn't used")
        return json.dumps(found)
    with open(kept("fdic.json", FDIC, tidy), encoding="utf-8") as f:
        banks = json.load(f)
    if domain in banks:
        r["signals"].append(E.sig("info", f"It is the real address of {banks[domain]}, a US bank insured by the FDIC. A real bank is no proof that a message comes from it"))
    else:
        r["signals"].append(E.sig("warn", "It calls itself a bank, but no US bank insured by the FDIC uses this address. Credit unions and banks in other countries aren't on that list, so look the bank up yourself and call the number on your card"))


PLAIN_TITLES = re.compile(r"^(home|login|log in|sign in|index( of.*)?|welcome.*|untitled.*|just a moment.*|attention required.*|access denied|\d{3}\b.*|.*not found.*|.*forbidden.*|account suspended|coming soon|under construction|"
                          r"website.*(sale|expired|suspended|unavailable)|.*parked.*|.*domain.*|error.*|loading.*|dashboard|test.*|my site|default.*|apache.*|nginx.*)$", re.I)


def copies(domain, title, r):
    """Other sites with exactly the same page title. Scam sites are sold as kits and put up again under a new name when one is closed."""
    title = str(title or "").strip()
    if len(title) < 12 or len(title.split()) < 2 or PLAIN_TITLES.match(title):
        return
    q = 'page.title.keyword:"' + title.replace('"', "") + '" AND NOT page.domain:' + domain
    status, d, _ = E.look("https://urlscan.io/api/v1/search/?size=100&q=" + urllib.parse.quote(q), timeout=20, also=(400,))
    if status == 400:   # a title it can't search for
        return
    if status != 200 or not isinstance(d, dict):
        raise RuntimeError(f"HTTP {status}")
    pages = [(x.get("page") or {}) for x in d.get("results") or [] if isinstance(x, dict)]
    others = sorted({E.registrable(p["domain"]) for p in pages if p.get("domain") and str(p.get("title") or "").strip().lower() == title.lower()} - {domain})
    r["twins"] = others[:40]
    if len(others) >= 3:
        shown = ", ".join(others[:4]) + (f" and {len(others) - 4} more" if len(others) > 4 else "")
        r["signals"].append(E.sig("warn", f"{len(others)} other sites have exactly the same page title, \"{title[:70]}\": {shown}. Scam sites are copied like this. A company with many addresses can look the same", "copies"))


def scan_tags(results, r):
    """What people who scanned the site on urlscan.io wrote on it."""
    tags = Counter(str(t).lower() for x in results for t in ((x.get("task") or {}).get("tags") or []) if isinstance(x, dict))
    bad = [t for t, _ in tags.most_common() if re.search(r"phish|scam|fraud|malicious|malware|fake|advance.fee|pig.?butcher|impersonat", t)]
    if bad:
        r["signals"].append(E.sig("warn", "People who scanned it on urlscan.io marked it as " + " and ".join(f"\"{t}\"" for t in bad[:3]) + ". Anyone can add such a mark", "reports"))


def mail_setup(domain, records, out):
    """Who runs a company's email, and the name the company gave Microsoft, if it uses Microsoft 365."""
    hosts = " ".join(records).lower()
    who = next((name for key, name in (("google.com", "Google Workspace"), ("googlemail", "Google Workspace"), ("outlook.com", "Microsoft 365"), ("zoho", "Zoho Mail"), ("privateemail", "Namecheap Private Email, the cheap one that comes with a domain name"),
                                       ("hostinger", "Hostinger, the cheap one that comes with a website"), ("titan.email", "Titan, the cheap one that comes with a website"), ("secureserver", "GoDaddy"), ("protonmail", "Proton"), ("ionos", "IONOS"),
                                       ("yandex", "Yandex"), ("mail.ru", "Mail.ru"), ("pphosted", "Proofpoint, used by large companies"), ("mimecast", "Mimecast, used by large companies"), ("cloudflare", "Cloudflare forwarding")) if key in hosts), "")
    if who:
        out["facts"].append(E.fact("Email runs on", who))


def microsoft(domain, out):
    d = got(f"https://login.microsoftonline.com/getuserrealm.srf?json=1&login=user@{urllib.parse.quote(domain)}")
    if not isinstance(d, dict):
        raise RuntimeError("the service didn't give an answer")
    if d.get("NameSpaceType") in ("Managed", "Federated") and d.get("FederationBrandName"):
        out["facts"].append(E.fact("Company name at Microsoft", plain(d["FederationBrandName"])))
        out["company"] = plain(d["FederationBrandName"])


MICROSOFT_MAIL = re.compile(r"(outlook|hotmail|live)\.[a-z.]{2,6}|msn\.com|passport\.com")


def outlook(addr, out):
    """Whether Microsoft knows the address. It is the question its sign-in page asks after you type one, and nobody gets a message."""
    d = ask("https://login.microsoftonline.com/common/GetCredentialType", {"username": addr, "isOtherIdpSupported": True})
    code = d.get("IfExistsResult")
    if d.get("ThrottleStatus") == 1 or code not in (0, 1, 5, 6):
        raise RuntimeError("the service didn't give an answer")
    if code == 1:
        out["signals"].append(E.sig("warn", "Microsoft has no account with this address, so mail to it won't arrive. Check the spelling. It may also have been closed"))
    else:
        out["facts"].append(E.fact("Account at Microsoft", "Exists"))


def throwaway_mail(domain, out):
    """A second opinion on throwaway addresses, for providers that are newer than the list."""
    d = got("https://open.kickbox.com/v1/disposable/" + urllib.parse.quote(domain))
    if not isinstance((d or {}).get("disposable"), bool):
        raise RuntimeError("the service didn't give an answer")
    if d["disposable"]:
        out["signals"].append(E.sig("bad", "Kickbox, a company that checks email addresses, lists it as a disposable (throwaway) provider"))


def university(domain, out):
    """Which university an address belongs to. From a list kept on this computer."""
    def tidy(body):
        found = {d.lower(): [x.get("name"), x.get("alpha_two_code")] for x in json.loads(body) for d in x.get("domains") or []}
        if len(found) < 5000:
            raise RuntimeError("the list has a new layout, so it wasn't used")
        return json.dumps(found)
    with open(kept("universities.json", "Hipo/university-domains-list/master/world_universities_and_domains.json", tidy), encoding="utf-8") as f:
        known = json.load(f)
    parts = domain.split(".")
    hit = next((known[d] for d in (".".join(parts[i:]) for i in range(len(parts) - 1)) if d in known), None)
    if hit:
        name, country = hit[0], country_name(hit[1])
        out["facts"].append(E.fact("University", f"{name}, {country}"))
        out["company"] = out.get("company") or name
        out["signals"].append(E.sig("info", f"The address is from {name} in {the_country(hit[1])}. Such an address is hard to fake, but students, staff and many former students have one. Write to it and see who answers"))


INSTITUTION = re.compile(r"universit|\bcollege\b|polytechnic|hospital|\bh[oô]pital\b|klinik|\bclinic\b|medical (?:cent|school)|health (?:system|cent)|institut|laborator|academy of|research|observatory|\bmuseum\b", re.I)


def institution(case, item):
    """A university, hospital or institute they say they work for, in the open register ROR: its real site, town and age, and whether their email address belongs to it."""
    full = " ".join((case.get("employer") or "").split())
    if not INSTITUTION.search(full) or len(full) < 8:
        return []

    def bare(name):
        return " ".join(w for w in re.findall(r"[^\W_]+", fold(str(name)).replace("'", "").replace("\u2019", "")) if w not in ("the", "of", "and", "at", "for"))

    def one():
        status, d, _ = E.look("https://api.ror.org/v2/organizations?affiliation=" + urllib.parse.quote(full))
        if status != 200 or not isinstance(d, dict) or not isinstance(d.get("items"), list):
            raise RuntimeError(f"HTTP {status}")
        rows, near = [], []
        for o in (x.get("organization") or {} for x in d["items"]):
            names = o.get("names") or []
            shown = next((n["value"] for n in names if "ror_display" in (n.get("types") or [])), full)
            if o.get("status") == "active" and set(bare(full).split()) <= set(bare(shown).split()):
                near.append({"label": shown, "sub": "", "url": str(o.get("id") or "https://ror.org/")})
            if o.get("status") != "active" or not any(bare(n.get("value")) == bare(full) for n in names):
                continue
            site = next((x.get("value") for x in o.get("links") or [] if x.get("type") == "website"), "")
            place = next((g.get("geonames_details") or {} for g in o.get("locations") or []), {})
            rows.append({"name": shown, "site": site, "since": o.get("established"), "place": ", ".join(x for x in (place.get("name"), place.get("country_name")) if x),
                         "domains": {h.lower() for h in o.get("domains") or []} | ({host_of(site)} if site else set())})
        if not rows and near:
            item("Their employer, register of institutions", "found", f"Nothing is called exactly \"{full}\" in ROR, the open register of research institutions, but {'one name has' if len(near) == 1 else 'some names have'} all its words. Ask which one it is.", near[:5])
            return
        if not rows:
            item("Their employer, register of institutions", "not_found", f"No university, hospital or institute called \"{full}\" is in ROR, the open register of 120,000 research institutions. Small hospitals and colleges without research are often missing, so look for its own site.")
            return
        links = [{"label": r["name"], "sub": " · ".join(str(x) for x in (r["place"], f"since {r['since']}" if r["since"] else "") if x), "url": r["site"] or "https://ror.org/"} for r in rows[:5]]
        text = f"{'It exists' if len(rows) == 1 else f'{len(rows)} have this name'}. That doesn't mean they work there. The link goes to the official site: call the number on it and ask for them."
        mail = (case.get("email") or "").lower().rpartition("@")[2]
        known = set().union(*(r["domains"] for r in rows)) - {""}
        level = badge = None
        if mail and mail not in E.FREE_MAIL and known:
            if any(mail == h or mail.endswith("." + h) or h.endswith("." + mail) for h in known):
                text += f" Their email address is at {mail}, which belongs to it. Write to it and see who answers."
            else:
                words = [w for w in bare(full).split() if len(w) >= 4 and not INSTITUTION.search(w) and w not in ("medical", "general", "state", "national", "health", "school", "center", "centre")]
                copy = any(w in mail for w in words) and not re.search(r"\.(?:edu|gov|mil|int)(?:\.[a-z]{2})?$|\.(?:ac|nhs|gov)\.[a-z]{2}$|\.nhs\.uk$", "." + mail)   # those endings aren't given to just anybody
                text += f" Their email address is at {mail}, not at {' or '.join(sorted(known)[:2])}" + (", although it has the name in it. Fake addresses are made that way." if copy else ".")
                level, badge = ("warn", "Other address") if copy else (None, None)
        item("Their employer, register of institutions", "found", text, links, **({"level": level, "badge": badge} if level else {}))
    return [("Register of institutions", one)]


def spam_address(headers):
    d = got("https://api.stopforumspam.org/api?json&ip=" + urllib.parse.quote(headers["origin_ip"]))
    hit = (d or {}).get("ip")
    if not isinstance(hit, dict):
        raise RuntimeError("the service didn't give an answer")
    if hit.get("appears"):
        headers["signals"].append(E.sig("warn", f"The internet address the email came from was reported for spam {plural(int(hit.get('frequency') or 1), 'time')}, last on {str(hit.get('lastseen') or '')[:10]}. Many people can share one address", "reports"))


# ---------------------------------------------------------------- reports on Reddit

def reddit_reports(case, item):
    """Posts on r/Scams and its neighbours that mention their number, email address, usernames or wallets."""
    number = e164(case)
    asks = []
    if number.startswith("+1") and len(number) == 12:
        asks.append(("their phone number", [f"{number[2:5]}-{number[5:8]}-{number[8:]}", number[2:]]))
    elif number:
        asks.append(("their phone number", [number]))
    if case.get("email"):
        asks.append(("their email address", [case["email"]]))
    asks += [(f"@{u}", [u]) for u in (case.get("usernames") or []) if len(u) >= 7 and re.search(r"[\d_.-]", u)][:3]   # a plain word would find anything
    asks += [("their crypto wallet", [w]) for w in (case.get("wallets") or [])[:2]]

    def posts(words):
        """Two archives hold the same posts. The second is asked when the first is down."""
        try:
            d = got("https://arctic-shift.photon-reddit.com/api/posts/search?subreddit=Scams&limit=10&query=" + urllib.parse.quote(f'"{words}"'), timeout=20)
        except Exception:
            d = got("https://api.pullpush.io/reddit/search/submission/?subreddit=Scams&size=10&q=" + urllib.parse.quote(f'"{words}"'), timeout=25)
        if not isinstance(d, dict) or not isinstance(d.get("data"), list):
            raise RuntimeError("the service didn't give an answer")
        return [p for p in d["data"] if isinstance(p, dict) and holds(words, f"{p.get('title')} {p.get('selftext')}")]   # both also return near matches

    def one(what, forms):
        found = {}
        for words in forms:
            for p in posts(words):
                found[p.get("id") or p.get("title")] = p
        if found:
            item(f"Reports on r/Scams: {what}", "found", f"{plural(len(found), 'post')} on Reddit's r/Scams {'mentions' if len(found) == 1 else 'mention'} it. Read what happened to the people who wrote them.",
                 [{"label": plain(p.get("title"))[:120], "sub": E.iso_day(day(p.get("created_utc"))) if day(p.get("created_utc")) else "", "url": "https://www.reddit.com" + str(p.get("permalink") or "/r/Scams/")} for p in list(found.values())[:5]],
                 level="warn", badge="Reported")
    return [(f"Reddit reports {what}", lambda what=what, forms=forms: one(what, forms)) for what, forms in asks]


def asks_for(case):
    """[(what it is, [ways to write it])] for everything about them that is unusual enough to search for."""
    number, asks = e164(case), []
    if number.startswith("+1") and len(number) == 12:
        a, b, c = number[2:5], number[5:8], number[8:]
        asks.append(("their phone number", [f"{a}-{b}-{c}", f"({a}) {b}-{c}", number[2:]]))
    elif number:
        asks.append(("their phone number", [number, number[1:]]))
    if case.get("email"):
        asks.append(("their email address", [case["email"]]))
    asks += [(f"@{u}", [u]) for u in (case.get("usernames") or []) if len(u) >= 7 and re.search(r"[\d_.-]", u)][:3]
    asks += [("their crypto wallet", [w]) for w in (case.get("wallets") or [])[:2]]
    return asks


def holds(words, text):
    """Whether a text really has this number, address or username in it. Numbers may be written with spaces and dashes. In everything else the signs count,
    so john.williams isn't found in a post about somebody called John Williams."""
    digits = re.sub(r"\D", "", words)
    if re.fullmatch(r"[\d\s().+-]+", words) and digits:
        rx = r"(?<!\d)(?:\+?1[\s().-]{0,3})?" + r"[\s().-]{0,3}".join(digits) + r"(?!\d)"
    else:
        rx = r"(?<![\w.@+-])" + re.escape(words) + r"(?!\w|[.@-]\w)"
    return bool(re.search(rx, str(text or ""), re.I))


def scam_haters(case, first, last, item):
    """Scamhaters United, where volunteers have posted fake profiles, stolen photos, numbers and email addresses since 2016."""
    def posts(words, really):
        def pick(d):   # the posts are long, so only whether each one really has the words is kept
            feed = d.get("feed") if isinstance(d, dict) else None
            if not isinstance(feed, dict):
                return None
            out = []
            for e in feed.get("entry") or []:
                title, text = plain((e.get("title") or {}).get("$t")), plain((e.get("content") or e.get("summary") or {}).get("$t"))
                url = next((l.get("href") for l in e.get("link") or [] if l.get("rel") == "alternate"), "")
                out.append([title[:100] or "Post without a title", str((e.get("published") or {}).get("$t"))[:10], url, really(f"{title} {text}")])
            return out
        return got("https://www.scamhatersunited.com/feeds/posts/default?alt=json&max-results=6&q=" + urllib.parse.quote(f'"{words}"'), timeout=25, pick=pick)

    def one(what, forms):
        kind = "number" if "number" in what else "email address" if "email" in what else "account"
        hit = scamlist.contact(forms[-1] if kind == "email address" else e164(case)) if kind != "account" else scamlist.account(what) if what.startswith("@") else None
        if hit:   # on the list that comes with the program, so nobody has to be asked
            level, text = scamlist.about(hit, kind)
            item(f"Scamhaters United: {what}", "found", f"It {text}.", [{"label": "The post", "sub": hit["day"], "url": hit["url"]}], level=level, badge="Reported")
            return
        found = {}
        for words in forms:
            for title, on, url, real in posts(words, lambda text: holds(words, text)):   # the search also returns near matches
                if real:
                    found[url] = (title, on)
            if found:
                break
        if found:
            item(f"Scamhaters United: {what}", "found", f"{plural(len(found), 'post')} on this list of fake profiles {'mentions' if len(found) == 1 else 'mention'} it. Look at the photos and the story there.",
                 [{"label": t, "sub": on, "url": url} for url, (t, on) in list(found.items())[:5]], level="bad", badge="Reported")

    def name():
        rx = re.compile(rf"\b{re.escape(first)}\s+{re.escape(last)}\b", re.I)
        found = {url: (t, on) for t, on, url, real in posts(f"{first} {last}", lambda text: bool(rx.search(text))) if real}
        if found:
            item("Scamhaters United: their name", "found", f"{plural(len(found), 'post')} on this list of fake profiles {'has' if len(found) == 1 else 'have'} the name {first} {last}. Scammers reuse names, and real people share them, so compare the photos.",
                 [{"label": t, "sub": on, "url": url} for url, (t, on) in list(found.items())[:5]], badge="Same name")
    jobs = [(f"Scamhaters United {what}", lambda what=what, forms=forms: one(what, forms)) for what, forms in asks_for(case)]
    return jobs + ([("Scamhaters United name", name)] if first and last else [])


def on_scam_list(case, wrote, papers, reply_to=""):
    """What came up besides their own number, email address and unusual usernames, on the offline list of what scammers used: [{"value", "where", "level", "text", "url"}]."""
    own = {what for what, _ in asks_for(case)}
    asked = [("@" + u, "account", "their username") for u in case.get("usernames") or [] if "@" + u not in own]
    asked += [(case["profile_url"], "account", "the profile link you gave")] if case.get("profile_url") else []
    asked += [(x, "account", "a link they sent") for x in (case.get("links") or []) + wrote.get("links", [])]
    asked += [(reply_to, "email address", "the address their email asks replies to")] if reply_to else []
    asked += [(x, "email address", "in the chat") for x in wrote.get("emails", [])] + [(x, "number", "in the chat") for x in wrote.get("phones", [])]
    asked += [(x, kind, f"in the document {d.get('file')}") for d in papers for kind, key in (("number", "phones"), ("email address", "emails")) for x in d.get(key) or []]
    region = case.get("region") or "US"
    seen, mine = {}, {scamlist.contact_key(case.get("email")), scamlist.contact_key(e164(case))}
    for value, kind, where in asked:   # one address in capitals, in the chat and in a document is one thing
        key = next(iter(scamlist.account_keys(value)), None) if kind == "account" else scamlist.contact_key(value, region)
        if key and key not in mine and (hit := scamlist.account(value) if kind == "account" else scamlist.contact(value, region)):
            seen.setdefault(key, (value[:120], kind, hit, []))[3].append(where)
    out = []
    for value, kind, hit, places in seen.values():
        where, (level, text) = " and ".join(list(dict.fromkeys(places))[:2]), scamlist.about(hit, kind)
        out.append({"value": value, "kind": "account" if kind == "account" else "contact", "where": where, "level": level, "text": f"{value} ({where}) {text}", "url": hit["url"]})
    return out[:20]


def telegram_posts(case, item):
    """Public Telegram groups and channels that mention something of theirs, through the search engine Lyzem."""
    def one(what, words):
        text = got("https://lyzem.com/search?q=" + urllib.parse.quote(words), as_json=False, timeout=20, pick=lambda h: json.dumps([len(re.findall("search-result-title", h)), "0 results" in h, [
            [plain(t), plain(a), u] for u, t, a in re.findall(r'search-result-title">\s*<a href="(https://t\.me/[^"]+)">(.*?)</a>.*?search-result-descr">(.*?)</p>', h, re.S)]]))
        n, none, rows = json.loads(text) if text else (0, False, [])
        if not n and not none:
            raise RuntimeError("the page came without results in it")
        rows = [r for r in rows if holds(words, " ".join(r))]
        if rows:
            item(f"On Telegram: {what}", "found", f"{plural(len(rows), 'public Telegram post')} or group{'s' if len(rows) > 1 else ''} with it. See whether people warn about it, or whether they advertise it themselves.",
                 [{"label": t[:100] or u, "sub": a[:160], "url": u} for t, a, u in rows[:5]], badge="On Telegram")
    return [(f"Telegram search {what}", lambda what=what, forms=forms: one(what, forms[-1])) for what, forms in asks_for(case)]


# ---------------------------------------------------------------- names, addresses, companies

def name_jobs(case, first, last, kinds, item):
    """What the name itself says: how many people share it, and whether one of them is well known."""
    jobs = []
    if not (first and last):
        return jobs
    if country_of(case.get("location", "")) in ("US", ""):
        n = clues.how_common(first, last)
        if n is not None:
            text = (f"Roughly {round(n, -2) if n >= 1000 else round(n, -1) if n >= 100 else n:,} people in the US are called {first} {last}. " + ("A record under this name says little by itself." if n >= 200 else "That is few, so a record under this name means more than usual.")) if n >= 5 \
                else f"Fewer than 5 people in the US are likely to be called {first} {last}. A record under this name is probably about the same person."
            item("How common the name is", "found", text + " An estimate from Census and Social Security figures.", badge="Estimate")

    def on_screen():
        """The same question to IMDb, for actors and presenters, when Wikipedia has nothing or gives no answer."""
        d = got("https://v3.sg.media-imdb.com/suggestion/x/" + urllib.parse.quote(f"{first} {last}".lower()) + ".json")
        if not isinstance((d or {}).get("d"), list):
            raise RuntimeError("the service didn't give an answer")
        hit = next((r for r in d["d"] if isinstance(r, dict) and str(r.get("id")).startswith("nm") and 0 < int(r.get("rank") or 0) <= 5000 and names_match(r.get("l"), f"{first} {last}") is True), None)
        if hit:
            item("Someone well known has this name", "found", f"{hit['l']}: {hit.get('s') or 'known from film and television'}. Fake profiles often borrow well-known names and pictures. Compare the photos.",
                 [{"label": hit["l"], "sub": str(hit.get("s") or ""), "url": f"https://www.imdb.com/name/{hit['id']}/"}])

    def well_known():
        try:
            if known():
                return
        except E.Offline:
            raise
        except Exception:
            on_screen()
            raise
        on_screen()

    def known():
        d = got("https://en.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(f"{first} {last}".replace(" ", "_")))
        if not d or d.get("type") != "standard" or names_match(d.get("title"), f"{first} {last}") is not True:
            return
        about, text = str(d.get("description") or ""), str(d.get("extract") or "")
        if not re.search(r"\(born|\bborn\b|\b(1[89]|20)\d\d[–-]|\bis an? [\w ,-]*(general|officer|actor|actress|doctor|surgeon|businessman|businesswoman|singer|model|player|politician|entrepreneur|engineer|physician|journalist|host)", f"{about} {text[:400]}"):
            return
        job = fold(case.get("occupation", ""))
        same = any(w[:6] in fold(f"{about} {text[:300]}") for w in re.findall(r"[a-z]{5,}", job))
        item("Someone well known has this name", "found", f"{d.get('title')}: {about or text[:140]}. " + ("The job fits too. Scammers often pose as real officers, doctors and actors, and those people never message strangers." if same else
             "Fake profiles often borrow well-known names and pictures. Compare the photos."), [{"label": d.get("title"), "sub": about, "url": ((d.get("content_urls") or {}).get("desktop") or {}).get("page")}], level="warn" if same else "info", badge="Same name")
        return True
    return jobs + engineers(case, first, last, kinds, item) + [("Well-known people", well_known)]


COMPANY_FORMS = r"\b(ltd|limited|llc|inc|corp|co|company|plc|gmbh|as|asa|oy|oyj|ab|a\.?s\.?|s\.?r\.?o\.?|sas|sarl|sa)\b\.?"


def foreign_register(case, item):
    """Company registers of eight more countries that anyone may search."""
    country, name = country_of(case.get("location", "")), (case.get("employer") or "").strip()
    core = " ".join(re.sub(COMPANY_FORMS, " ", name, flags=re.I).split()).strip(" ,.")
    if country not in ("NO", "FI", "CZ", "FR", "GB", "EE", "AU", "SG") or len(E.company_key(name)) < 4:
        return []

    def norway():
        d = got("https://data.brreg.no/enhetsregisteret/api/enheter?size=20&navn=" + urllib.parse.quote(core))
        return [(x.get("navn"), ((x.get("forretningsadresse") or {}).get("poststed") or "").title(), x.get("stiftelsesdato") or x.get("registreringsdatoEnhetsregisteret"), "https://virksomhet.brreg.no/nb/oppslag/enheter/" + str(x.get("organisasjonsnummer")))
                for x in ((d or {}).get("_embedded") or {}).get("enheter") or []]

    def finland():
        d = got("https://avoindata.prh.fi/opendata-ytj-api/v3/companies?name=" + urllib.parse.quote(core))
        return [(next((n.get("name") for n in x.get("names") or [] if not n.get("endDate")), ""), "", (x.get("businessId") or {}).get("registrationDate"), "https://tietopalvelu.ytj.fi/yritys/" + str((x.get("businessId") or {}).get("value"))) for x in (d or {}).get("companies") or []]

    def czech():
        d = ask("https://ares.gov.cz/ekonomicke-subjekty-v-be/rest/ekonomicke-subjekty/vyhledat", {"obchodniJmeno": core, "pocet": 20})
        return [(x.get("obchodniJmeno"), (x.get("sidlo") or {}).get("nazevObce"), x.get("datumVzniku"), "https://ares.gov.cz/ekonomicke-subjekty?ico=" + str(x.get("ico"))) for x in d.get("ekonomickeSubjekty") or []]

    def france():
        d = got("https://recherche-entreprises.api.gouv.fr/search?per_page=20&q=" + urllib.parse.quote(core))
        return [(x.get("nom_complet"), (x.get("siege") or {}).get("libelle_commune"), x.get("date_creation"), "https://annuaire-entreprises.data.gouv.fr/entreprise/" + str(x.get("siren"))) for x in (d or {}).get("results") or []]

    def britain():
        d = got("https://find-and-update.company-information.service.gov.uk/search/companies?q=" + urllib.parse.quote(core))
        return [(x.get("title"), " · ".join(t for t in ((x.get("address") or {}).get("locality") or "", "closed" if "dissolved" in str(x.get("company_status")) else "") if t),
                 (re.search(r"(?:Incorporated|Registered) on \d{1,2} \w+ (\d{4})", str(x.get("description"))) or ["", ""])[1], "https://find-and-update.company-information.service.gov.uk" + str((x.get("links") or {}).get("self") or ""))
                for x in (d or {}).get("items") or []]

    def estonia():
        d = got("https://ariregister.rik.ee/eng/api/autocomplete?q=" + urllib.parse.quote(core))
        return [(x.get("name"), str(x.get("legal_address") or "").split(",")[0], "", x.get("url")) for x in (d or {}).get("data") or []]

    def australia():
        def pick(h):
            rows = re.findall(r'href="/ABN/View\?abn=(\d+)">.*?</td>\s*<td>(.*?)</td>\s*<td>(.*?)</td>\s*<td>(.*?)</td>', h, re.S)
            return json.dumps([[plain(n), plain(place), abn] for abn, n, _, place in rows[:200]])
        rows = json.loads(got("https://abr.business.gov.au/Search/ResultsActive?SearchText=" + urllib.parse.quote(core), as_json=False, timeout=20, pick=pick) or "[]")
        return [(n, place, "", "https://abr.business.gov.au/ABN/View?abn=" + abn) for n, place, abn in rows]

    def singapore():
        d = got("https://data.gov.sg/api/action/datastore_search?resource_id=d_3f960c10fed6145404ca7b821f263b87&limit=50&q=" + urllib.parse.quote(core))
        return [(x.get("entity_name"), "closed" if "eregister" in str(x.get("uen_status_desc")) else "", x.get("uen_issue_date"), "https://www.bizfile.gov.sg/") for x in ((d or {}).get("result") or {}).get("records") or []]

    where = the_country(country)

    def one():
        rows = [r for r in {"NO": norway, "FI": finland, "CZ": czech, "FR": france, "GB": britain, "EE": estonia, "AU": australia, "SG": singapore}[country]() if E.company_key(r[0] or "").startswith(E.company_key(name))]
        if rows:
            item(f"Company register of {where}", "found", f"{plural(len(rows), 'company', 'companies')} in {where} with this name. That the company is real doesn't mean they work there: call it on a number you find yourself.",
                 [{"label": n, "sub": " · ".join(x for x in (town, f"since {str(since)[:4]}" if since else "") if x), "url": url} for n, town, since, url in rows[:6]])
        else:
            item(f"Company register of {where}", "not_found", f"No company called \"{name}\" in the register of {where}. The firm may trade under another name, so look for a website and a phone number.")
    return [(f"Company register {country}", one)]


def flights(said, item):
    """Where a flight they named really goes, from the open list ADSBdb."""
    def one(code, when):
        status, d, _ = E.look("https://api.adsbdb.com/v0/callsign/" + urllib.parse.quote(code))
        E.answered(status, 200, 400, 404)
        route = ((d or {}).get("response") or {}) if status == 200 else {}
        route = route.get("flightroute") if isinstance(route, dict) else None
        if route:
            a, b = (f"{(route.get(k) or {}).get('municipality')} ({(route.get(k) or {}).get('iata_code')})" for k in ("origin", "destination"))
            item(f"Flight {code}", "found", f"They named this flight ({when}). {(route.get('airline') or {}).get('name')} uses that number for {a} to {b}. Numbers change with the season, so look it up on the airline's page if it matters.",
                 [{"label": f"{code} on FlightAware", "sub": "Past and coming flights", "url": "https://www.flightaware.com/live/flight/" + str(route.get("callsign_icao") or code)}], badge="Flight")
        else:
            item(f"Flight {code}", "not_found", f"They named this flight ({when}), but it isn't in an open list of routes. New and rare flights are missing there, so look it up on the airline's page.",
                 links=[{"label": "Look it up", "url": "https://www.google.com/search?q=" + urllib.parse.quote_plus(f"flight {code}")}])
    return [(f"Flight {f['value']}", lambda f=f: one(f["value"], str(f.get("when") or f"message {f.get('n')}"))) for f in said[:3]]


def ships(said, item):
    """Whether a ship they named exists, and what kind it is. From VesselFinder, which follows nearly every large ship."""
    def one(name, when):
        page_url = "https://www.vesselfinder.com/vessels?name=" + urllib.parse.quote_plus(name)
        status, page, _ = E.look(page_url, as_json=False, timeout=20)
        if status != 200 or not re.search(r"<tbody|No results", str(page)):
            raise RuntimeError(f"HTTP {status}" if status != 200 else "the page has a new layout")
        if "/vessels/details/" in page and 'class="slna"' not in page:
            raise RuntimeError("the page has a new layout")
        rows = []
        for row in re.findall(r"(?s)<tr>.*?</tr>", page):
            bit = lambda rx, row=row: plain(next(iter(re.findall(rx, row)), ""))   # noqa: E731
            if fold(bit(r'(?s)class="slna">(.*?)<')) == fold(name):
                year, flag = bit(r'class="v3[^"]*">(\d{4})<'), bit(r'title="([^"]+)"')
                rows.append({"label": bit(r'(?s)class="slna">(.*?)<'), "sub": " · ".join(x for x in (bit(r'(?s)class="slty">(.*?)<'), f"built {year}" if year else "", "flag of " + flag if flag else "") if x),
                             "url": "https://www.vesselfinder.com" + bit(r'href="(/vessels/details/\d+)"')})
        if rows:
            item(f"Ship \"{name}\"", "found", f"They named this ship ({when}). {plural(len(rows), 'ship has', 'ships have')} this name. Compare the kind of ship with what they told you, and open {'it' if len(rows) == 1 else 'them'} to see where {'it is' if len(rows) == 1 else 'they are'} now.", rows[:6], badge="Ship")
        else:
            item(f"Ship \"{name}\"", "not_found", f"They named this ship ({when}), but VesselFinder has none called that. It follows nearly every large ship in the world. Ask how the name is spelled.", links=[{"label": "Look it up", "url": page_url}], level="warn")
    return [(f"Ship {s['value']}", lambda s=s: one(str(s["value"]), str(s.get("when") or f"message {s.get('n')}"))) for s in said[:3]]


TEXAS_PE = "https://qrqyjzdil7.execute-api.us-east-1.amazonaws.com/eng-roster-pels-pro/pe"   # what the search page of pels.texas.gov asks


def engineers(case, first, last, kinds, item):
    """The Texas roster of professional engineers, for people who say they are an engineer there."""
    if not (first and last and ("engineer" in kinds or "oil" in kinds or "engineer" in fold(case.get("occupation", ""))) and us_state(case.get("location", "")) == "TX"):
        return []

    def one():
        d = ask(TEXAS_PE, {"lName": fold(last), "fName": fold(first)})
        if not isinstance(d.get("results"), list):
            raise RuntimeError("the service didn't give an answer")
        rows = [r for r in d["results"] if isinstance(r, dict) and names_match(f"{r.get('f_name')} {r.get('l_name')}", f"{first} {last}") is True]
        rows.sort(key=lambda r: "active" not in fold(str(r.get("pe_status"))) or "inactive" in fold(str(r.get("pe_status"))))
        page = [{"label": "Search the roster", "url": "https://pels.texas.gov/roster/pesearch.html"}]
        if rows:
            item("Texas professional engineers", "found", f"{plural(len(rows), 'engineer')} with this name {'is' if len(rows) == 1 else 'are'} on the state's roster. A matching name is not confirmation, so compare the kind of work and the employer. {E.THIRD_PARTY}.",
                 [{"label": " ".join(str(r[k]) for k in ("f_name", "m_name", "l_name") if r.get(k)).title(), "sub": " · ".join(str(x) for x in (r.get("disc_1"), str(r.get("pe_status") or "").capitalize(), r.get("employer1"), f"since {str(r.get('granted_on'))[-4:]}" if re.search(r"\d{4}$", str(r.get("granted_on") or "")) else "") if x),
                   "url": page[0]["url"]} for r in rows[:6]])
        else:
            item("Texas professional engineers", "not_found", f"Nobody called \"{first} {last}\" is on the state's roster. Many engineers at oil companies work without that licence, so this alone means little. Someone who signs plans or runs a firm of their own has to have it.", links=page)
    return [("Texas engineers", one)]


PLACES = {"post_office": "a post office", "parcel_locker": "a parcel locker", "storage": "a storage or freight building", "warehouse": "a warehouse", "hotel": "a hotel", "motel": "a motel", "hostel": "a hostel", "prison": "a prison", "vacant": "an empty lot",
          "coworking_space": "a shared office", "bank": "a bank", "embassy": "an embassy", "hospital": "a hospital", "airport": "an airport", "aerodrome": "an airport"}


ZIPCODES = "https://files.pythonhosted.org/packages/2f/85/07fcdff10102d240b0df9ca2cae2768ee889eb87594a5c4cf8e8c4805f94/zipcodes-3.0.1.tar.gz"


def zip_codes():
    """{ZIP code: [town, state, latitude, longitude, other names of the town]} for the US, out of the free library zipcodes."""
    def tidy(body):
        with tarfile.open(fileobj=io.BytesIO(body), mode="r:gz") as t:
            m = next(m for m in t.getmembers() if m.isfile() and m.name.endswith("/zips.json.bz2") and m.size < 20 << 20)
            rows = json.loads(bz2.BZ2Decompressor().decompress(t.extractfile(m).read(), 80 << 20))
        found = {r["zip_code"]: [r["city"], r["state"], float(r["lat"] or 0), float(r["long"] or 0), (r.get("acceptable_cities") or []) + (r.get("unacceptable_cities") or [])] for r in rows if r.get("country") == "US" and re.fullmatch(r"\d{5}", str(r.get("zip_code")))}
        if len(found) < 30_000:
            raise RuntimeError("the list has a new layout, so it wasn't used")
        return json.dumps(found)
    with open(kept("zip-codes.json", ZIPCODES, tidy), encoding="utf-8") as f:
        return json.load(f)


def zip_code(case, item):
    """Whether the ZIP code in an address they gave exists, and whether it lies in the town and state they named."""
    where, home = (case.get("address") or "").strip(), case.get("location") or ""
    m = re.search(r"(?:\b([A-Z]{2})\.?,? +)?\b(\d{5})(?:-\d{4})?(?:,? *(?:USA?|United States(?: of America)?)\.?)?\s*$", where)
    if not m or country_of(where) not in ("US", "") or not (m.group(1) in US_STATE_NAMES.values() or us_state(where) or us_state(home)):   # five digits at the end are a postal code in many countries
        return []

    def one():
        codes, code = zip_codes(), m.group(2)
        hit, said = codes.get(code), m.group(1) if m.group(1) in US_STATE_NAMES.values() else us_state(where)
        look_up = [{"label": "Look it up at the post office", "url": "https://tools.usps.com/zip-code-lookup.htm?citybyzipcode"}]
        if not hit:
            item("The ZIP code they gave", "not_found", f"The US has no ZIP code {code}. A slip while typing can explain that, and so can an address that was made up.", links=look_up, level="warn")
            return
        town, state, lat, lon, also = hit
        if said and said not in ("US", state):
            item("The ZIP code they gave", "found", f"{code} is in {town}, {state}, but the address says {said}. The two don't go together, so ask about it.", links=look_up, level="warn", badge="Doesn't fit")
            return
        names, live, st = [fold(x) for x in (town, *also)], fold(re.split(r"[,(]", home)[0].strip()), us_state(home)
        spots = [v for v in codes.values() if st == v[1] and live and live in (fold(v[0]), *map(fold, v[4]))]
        far = min((km(lat, lon, v[2], v[3]) for v in spots if v[2]), default=None) if lat else None
        if far is not None and far > 80:
            item("The ZIP code they gave", "found", f"{code} is in {town}, {state}. That is about {round(far, -1):.0f} km ({round(far * 0.621, -1):.0f} miles) from {home.strip()}, where they say they live. People do have addresses elsewhere, for work or for family.", links=look_up, level="warn", badge="Far from home")
        elif far is not None or any(n and n in fold(where) for n in names):
            item("The ZIP code they gave", "found", f"{code} is in {town}, {state}, which fits " + ("where they say they live." if far is not None else "the town in the address."), links=look_up, badge="Fits")
        else:
            item("The ZIP code they gave", "found", f"{code} is in {town}, {state}. Compare that with the town in the address.", links=look_up)
    return [("ZIP code", one)]


def km(lat1, lon1, lat2, lon2):
    a, b, c, d = map(math.radians, (lat1, lon1, lat2, lon2))
    return 12742 * math.asin(min(1, math.sqrt(math.sin((c - a) / 2) ** 2 + math.cos(a) * math.cos(c) * math.sin((d - b) / 2) ** 2)))


def address(case, item):
    """Whether an address they gave exists, and what is there. US addresses go to the Census Bureau, others to OpenStreetMap."""
    where = (case.get("address") or "").strip()
    if not where:
        return []

    def one():
        us = country_of(where) == "US" or bool(re.search(r"\b\d{5}(-\d{4})?\s*$", where) and country_of(case.get("location", "")) in ("US", ""))
        spot = None
        census_down = False
        if us:
            try:
                d = got("https://geocoding.geo.census.gov/geocoder/locations/onelineaddress?benchmark=Public_AR_Current&format=json&address=" + urllib.parse.quote(where), timeout=20)
            except Exception:   # the map may still know it
                d, census_down = None, True
            hit = next(iter(((d or {}).get("result") or {}).get("addressMatches") or []), None)
            spot = hit and (hit.get("matchedAddress"), (hit.get("coordinates") or {}).get("y"), (hit.get("coordinates") or {}).get("x"))
        d = got("https://nominatim.openstreetmap.org/search?format=jsonv2&addressdetails=1&limit=1&accept-language=en&q=" + urllib.parse.quote(where))
        place = next(iter(d or []), None) if isinstance(d, list) else None
        kind = PLACES.get(str((place or {}).get("type"))) or PLACES.get(str((place or {}).get("category")))
        if not spot and place and int(place.get("place_rank") or 0) >= 26:
            spot = (place.get("display_name"), place.get("lat"), place.get("lon"))
        if not spot and census_down:
            raise RuntimeError("the Census Bureau's address service didn't give an answer")
        if not spot:
            item("The address they gave", "not_found", f"\"{where}\" isn't in the {'US Census address file or on ' if us else ''}OpenStreetMap. New buildings and typing slips can explain that. Look it up on a map before you send anything there.",
                 links=[{"label": "Google Maps", "url": "https://www.google.com/maps/search/" + urllib.parse.quote(where)}], level="warn" if us else "info")
            return
        item("The address they gave", "found", f"The address exists: {spot[0]}." + (f" OpenStreetMap shows {kind} there, not a home." if kind else "") + " Look at the street view, and remember that scammers have parcels sent to people who pass them on.",
             links=[{"label": "Google Maps", "url": f"https://www.google.com/maps/search/{spot[1]},{spot[2]}"}, {"label": "Street View", "url": f"https://www.google.com/maps/@?api=1&map_action=pano&viewpoint={spot[1]},{spot[2]}"}], level="warn" if kind else "info", badge="Address exists")
    return [("Address check", one)]


# ---------------------------------------------------------------- weather

def home_spot(location):
    """(latitude, longitude, name) of the town they say they live in, or None. Only a town will do: weather differs across a state."""
    town = re.split(r"[,(]", location or "")[0].strip()
    if not town or fold(town) in US_STATE_NAMES or country_of(town) and not us_state(town) and fold(country_name(country_of(town))) == fold(town):
        return None
    d = got("https://geocoding-api.open-meteo.com/v1/search?count=20&language=en&format=json&name=" + urllib.parse.quote(town))
    rows = [x for x in (d or {}).get("results") or [] if isinstance(x, dict) and fold(x.get("name", "")) == fold(town)]
    country, state = country_of(location), us_state(location)
    rows = [x for x in rows if not country or x.get("country_code") == country]
    if not country and len({x.get("country_code") for x in rows}) > 1:   # Birmingham in England or in Alabama? Then nothing can be compared
        return None
    if country == "US" and state != "US":
        rows = [x for x in rows if US_STATE_NAMES.get(fold(x.get("admin1", ""))) == state]
    best = max(rows, key=lambda x: x.get("population") or 0, default=None)
    return best and (best["latitude"], best["longitude"], ", ".join(x for x in (best["name"], best.get("admin1") if country == "US" else best.get("country")) if x))


def sky(said, spot, out):
    """What they wrote about the sun, against where it stood over the town they say they live in. Worked out on this computer."""
    wrong = []
    for s in said:
        height, climbing = clues.sun_height(spot[0], spot[1], datetime.fromisoformat(s["utc"]))
        fits = clues.sun_verdict(s["kind"], height, climbing)
        if fits is None:
            continue
        was = f"The sun stood {height:.0f}° above the horizon" if height > 1 else f"It was night, with the sun {-height:.0f}° below the horizon" if height < -6 else "The sun was at the horizon"
        out["rows"].append({"at": s["at"][:10], "text": s["text"], "was": was, "fits": fits, "n": s["n"]})
        if not fits:
            wrong.append((s, was))
    right = sum(1 for r in out["rows"] if r["fits"] and "sun" in r["was"].lower())
    if len(wrong) > right:
        s, was = wrong[0]
        on = date.fromisoformat(s["at"][:10])
        out["signals"].append(E.sig("warn", f"What they wrote about the sun doesn't fit {spot[2]}{f' {len(wrong)} times' if len(wrong) > 1 else ''}. On {on.day} {on:%b %Y} they wrote \"{s['text']}\". {was} there at that moment. A trip explains one of these", "weather"))


HOLIDAYS_OF = ("NG", "GH", "CI", "CM", "ZA", "KE", "MA", "EG", "PH", "ID", "CN", "TR", "RU", "UA", "GB", "US", "CA", "AU", "DE", "FR", "NL", "BE", "ES", "IT")   # where the question "whose holiday was it then" usually ends


def holidays(case, said, out):
    """"It's a public holiday here", against the public holidays of the country they say they live in."""
    home = country_of(case.get("location", ""))
    if not (said and home):
        return

    def named(country, day_):
        rows = got(f"https://date.nager.at/api/v3/PublicHolidays/{day_[:4]}/{country}") if country else []
        if not isinstance(rows, list):
            raise RuntimeError("the service didn't give an answer")
        return next((str(r.get("name")) for r in rows if isinstance(r, dict) and r.get("date") == day_), "")
    for s in said[:3]:
        on, when = s["at"][:10], date.fromisoformat(s["at"][:10])
        around = {(when + timedelta(days=n)).isoformat() for n in (-1, 0, 1)}   # their day may not be yours
        own = next((h for d in sorted(around) if (h := named(home, d))), "")
        if own:
            out["rows"].append({"at": on, "text": s["text"], "was": f"{own}, a public holiday in {the_country(home)}", "fits": True, "n": s["n"]})
            continue
        others = []
        for c in HOLIDAYS_OF:
            try:
                if c != home and named(c, on):
                    others.append(country_name(c))
            except E.Offline:
                raise
            except Exception:   # not knowing this one doesn't change what is certain
                continue
        was = f"No public holiday in {the_country(home)}" + (f". It was one in {', '.join(others[:3])}" if others and len(others) <= 4 else "")
        out["rows"].append({"at": on, "text": s["text"], "was": was, "fits": False, "n": s["n"]})
        out["signals"].append(E.sig("warn", f"On {when.day} {when:%b %Y} they wrote \"{s['text']}\". {was}. Holidays of a single state, town or religion can be missing, so ask which one it was", "weather"))


def quakes(case, said, spot, out):
    """"We just had an earthquake", against the catalogue of the US Geological Survey, which is told the town and the day."""
    us, felt = country_of(case.get("location", "")) == "US", lambda m: 60 * 2.2 ** (m - 2.5)   # noqa: E731  roughly how many km away people still notice one
    for s in said[:3]:
        moment = datetime.fromisoformat(s["utc"])
        d = got("https://earthquake.usgs.gov/fdsnws/event/1/query?" + urllib.parse.urlencode({"format": "geojson", "latitude": f"{spot[0]:.2f}", "longitude": f"{spot[1]:.2f}", "maxradiuskm": 900, "minmagnitude": 2.5 if us else 4,
                "starttime": f"{moment - timedelta(hours=48):%Y-%m-%dT%H:%M:%S}", "endtime": f"{moment + timedelta(hours=2):%Y-%m-%dT%H:%M:%S}", "orderby": "magnitude", "limit": 200}), timeout=25)
        if not isinstance(d, dict) or not isinstance(d.get("features"), list):
            raise RuntimeError("the service didn't give an answer")
        on, best = date.fromisoformat(s["at"][:10]), None
        for x in d["features"]:
            at, about = (x.get("geometry") or {}).get("coordinates") or [], x.get("properties") or {}
            if len(at) >= 2 and isinstance(about.get("mag"), (int, float)) and km(spot[0], spot[1], at[1], at[0]) <= felt(about["mag"]):
                best = about
                break
        was = f"Magnitude {best.get('mag')}, {best.get('place')}" if best else "No earthquake people there could have felt in the two days before"
        out["rows"].append({"at": s["at"][:10], "text": s["text"], "was": was, "fits": bool(best), "n": s["n"]})
        if not best:
            out["signals"].append(E.sig("warn" if us else "info", f"On {on.day} {on:%b %Y} they wrote \"{s['text']}\". The US Geological Survey lists none then that people in {spot[2]} could have felt" + ("" if us else ", though it misses small ones outside the US") + ". Ask where they were that day", "weather"))


def weather(case, said, seen=()):
    """Compares what they wrote about the weather, the sun and holidays with what it was where they say they live. Open-Meteo is told the town and the dates."""
    if not said and not seen:
        return None
    out = {"signals": [], "rows": []}
    E.check("Public holidays", holidays, case, [s for s in seen if s["kind"] == "holiday"], out)
    spot = home_spot(case.get("location", "")) if said or any(s["kind"] != "holiday" for s in seen) else None
    if not spot:
        return out if out["rows"] else None
    E.check("Earthquakes", quakes, case, [s for s in seen if s["kind"] == "earthquake"], spot, out)
    sky([s for s in seen if s["kind"] not in ("holiday", "earthquake")], spot, out)
    if not said:
        return out
    try:
        return compare_days(case, said, spot, out)
    except E.Offline:
        raise
    except Exception:
        if out["rows"]:   # the sun and the holidays were still compared
            E.CHECKS.append({"name": "Weather archive", "status": "error", "detail": "the service didn't give an answer"})
            return out
        raise


def compare_days(case, said, spot, out):
    days = sorted({s["at"][:10] for s in said})
    last = min(date.fromisoformat(days[-1]), date.today() - timedelta(days=1))
    first = date.fromisoformat(days[0])
    if first > last or first.year < 1950:
        return out if out["rows"] else None
    first = max(first, last - timedelta(days=700))
    d = got(f"https://archive-api.open-meteo.com/v1/archive?latitude={spot[0]:.2f}&longitude={spot[1]:.2f}&start_date={first}&end_date={last}&daily=temperature_2m_max,temperature_2m_min,precipitation_sum,snowfall_sum&timezone=auto", timeout=25)
    table = (d or {}).get("daily")
    if not isinstance(table, dict) or not table.get("time"):
        raise RuntimeError("the service didn't give an answer")
    by_day = {t: {"max": a, "min": b, "rain": c, "snow": s} for t, a, b, c, s in zip(table["time"], *(table.get(k) or [None] * len(table["time"]) for k in ("temperature_2m_max", "temperature_2m_min", "precipitation_sum", "snowfall_sum")))}
    wrong, right = [], 0
    for s in said:
        was = by_day.get(s["at"][:10])
        fits = clues.weather_verdict(s["kind"], was) if was else None
        if fits is None:
            continue
        around = [by_day.get((date.fromisoformat(s["at"][:10]) + timedelta(days=n)).isoformat()) for n in (-1, 1)]
        if not fits and any(a and clues.weather_verdict(s["kind"], a) for a in around):   # their day may not be the calendar's
            continue
        text = f"{was['min']:.0f} to {was['max']:.0f}°C ({was['min'] * 1.8 + 32:.0f} to {was['max'] * 1.8 + 32:.0f}°F), " + (f"{was['snow']:.0f} cm of snow" if was.get("snow") else f"{was['rain']:.0f} mm of rain" if (was.get("rain") or 0) >= 1 else "dry")
        out["rows"].append({"at": s["at"][:10], "text": s["text"], "was": text, "fits": fits, "n": s["n"]})
        right += fits
        if not fits:
            wrong.append((s, text))
    if len(wrong) >= 2 or any(s["kind"] == "snow" and s.get("here") for s, _ in wrong):
        s, text = next(((s, t) for s, t in wrong if s["kind"] == "snow"), wrong[0])
        on = date.fromisoformat(s["at"][:10])
        out["signals"].append(E.sig("warn", f"What they wrote about the weather doesn't fit {spot[2]} on {plural(len(wrong), 'day')}" + (f" (and does on {right})" if right else "") + f". On {on.day} {on:%b %Y} they wrote \"{s['text']}\", and it was {text} there. They may have been away that day", "weather"))
    elif right >= 3 and not wrong:
        out["signals"].append(E.sig("info", f"What they wrote about the weather fits {spot[2]} on all {right} days it could be compared", "weather"))
    return out


# ---------------------------------------------------------------- at which hours an account posts

def post_times(platform, handle, url):
    """Times of public posts or games, newest first."""
    h = urllib.parse.quote(handle)
    if platform == "Bluesky":
        d = got(f"https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed?limit=100&filter=posts_with_replies&actor={urllib.parse.quote(url.rsplit('/', 1)[-1])}")
        return [((x.get("post") or {}).get("record") or {}).get("createdAt") for x in (d or {}).get("feed") or [] if not x.get("reason")]
    if platform == "Mastodon":
        who = got("https://mastodon.social/api/v1/accounts/lookup?acct=" + h) or {}
        return [x.get("created_at") for x in got(f"https://mastodon.social/api/v1/accounts/{who.get('id')}/statuses?limit=40") or []] if who.get("id") else []
    if platform == "Lichess":
        text = got(f"https://lichess.org/api/games/user/{h}?max=100&moves=false", as_json=False, timeout=25, pick=lambda t: " ".join(f"{d.replace('.', '-')}T{c}Z" for d, c in re.findall(r'\[UTCDate "([\d.]+)"\]\s*\[UTCTime "([\d:]+)"\]', t)))
        return (text or "").split()
    if platform == "Chess.com":
        months = (got(f"https://api.chess.com/pub/player/{h.lower()}/games/archives") or {}).get("archives") or []
        out = []
        for m in reversed(months[-3:]):
            if len(out) < 100 and str(m).startswith("https://api.chess.com/"):
                out += [x.get("end_time") for x in (got(m, timeout=25) or {}).get("games") or []]
        return out
    if platform == "GitHub":
        return [x.get("created_at") for x in got(f"https://api.github.com/users/{h}/events/public?per_page=100") or []]
    return []


RHYTHM = ("Bluesky", "Mastodon", "Lichess", "Chess.com", "GitHub")
MIN_POSTS = 40


def rhythm(p):
    """Adds the clock an account seems to live by. Needs about 40 posts spread over a week or more."""
    times = [t if isinstance(t, datetime) else E.parse_date(t) if isinstance(t, str) else day(t) for t in post_times(p["platform"], p["handle"], p["url"])]
    times = [t.astimezone(timezone.utc) for t in times if t]
    if len(times) < MIN_POSTS or (max(times) - min(times)).days < 7 or len({t.date() for t in times}) < 7:
        return
    half = [0] * 48
    for t in times:
        half[t.hour * 2 + t.minute // 30] += 1
    quiet = min(sum(half[(s + i) % 48] for i in range(12)) for s in range(48))
    if quiet > len(times) * 0.12:   # active around the clock, like a bot or a shared account, so there is no night to see
        return
    p["clock"] = infer_offset(half)
    p["facts"].append(E.fact("Hours suggest a clock around", f"{fmt_offset(p['clock'])}, give or take 2 hours ({len(times)} posts)"))
