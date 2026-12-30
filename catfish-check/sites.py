"""What others say about a website: the safety filters of five companies, Google's own safety page, how many people visit it, whether the name imitates a
well-known brand, and whether a trading site is a known exchange.

enrich.py runs these for every link, with the same rules as sources.py: no answer raises, so it shows as not checked.
"""

import base64
import csv
import io
import json
import os
import re
import struct
import time
import urllib.parse

from common import MAJOR_SITES, SHARED_SITES, country_name, host_of
from sources import got, kept

E = None   # enrich.py puts itself here


# ---------------------------------------------------------------- safety filters

FILTERS = (   # free name services that refuse to lead people to dangerous sites, and how each says no
    ("Cisco OpenDNS", "https://doh.opendns.com/dns-query", lambda ips: any(ip.startswith("146.112.61.") for ip in ips)),
    ("Control D", "https://freedns.controld.com/p1", lambda ips: bool(ips) and set(ips) == {"0.0.0.0"}))   # sources.py asks Cloudflare; Norton and SURBL are further down


def dns_question(host):
    head = struct.pack(">HHHHHH", 0, 256, 1, 0, 0, 0)
    name = b"".join(bytes([len(part)]) + part for part in host.encode("idna").split(b".") if part)
    return base64.urlsafe_b64encode(head + name + b"\0" + struct.pack(">HH", 1, 1)).decode().rstrip("=")


def dns_answer(body):
    """The addresses in a reply in the form name servers speak."""
    try:
        count, at = struct.unpack(">H", body[6:8])[0], 12
        if body[3] & 15 not in (0, 3):   # anything else than "here it is" and "no such name" is no answer
            raise RuntimeError("the service didn't give an answer")

        def skip(i):
            while body[i]:
                if body[i] >= 192:
                    return i + 2
                i += body[i] + 1
            return i + 1
        at, ips = skip(at) + 4, []
        for _ in range(count):
            at = skip(at)
            kind, _, _, size = struct.unpack(">HHIH", body[at:at + 10])
            if at + 10 + size > len(body):
                raise IndexError
            if kind == 1 and size == 4:
                ips.append(".".join(map(str, body[at + 10:at + 14])))
            at += 10 + size
        return ips
    except (IndexError, struct.error, TypeError):
        raise RuntimeError("the answer couldn't be read") from None


def filtered(host, name, url, says_no):
    """True if this filter blocks the site."""
    status, body, _ = E.look(f"{url}?dns={dns_question(host)}", headers={"Accept": "application/dns-message"}, raw=True, timeout=7)
    E.answered(status, 200)
    return says_no(dns_answer(body))


def norton(host):
    """True if Norton Safe Web calls it bad. Its "good" also covers sites it doesn't know, so that is never passed on."""
    d = got("https://safeweb.norton.com/safeweb/sites/v1/details?insert=0&url=" + urllib.parse.quote(host))
    if (d or {}).get("rating") not in ("g", "w", "b", "u", "r"):
        raise RuntimeError("the service didn't give an answer")
    return d["rating"] in ("b", "r")


def surbl(domain):
    """True if the site is on SURBL, the list that mail filters use for links in spam and phishing. It answers in the form of an address."""
    answers = [a for a in E.dns(f"{domain}.multi.surbl.org", "A") if a.startswith("127.0.0.")]
    codes = [int(a.rsplit(".", 1)[1]) for a in answers]
    if 1 in codes:   # it has had enough of whoever is asking
        raise RuntimeError("the service refused the request")
    return any(c & (8 | 16 | 64 | 128) for c in codes)


def filter_signal(names, asked):
    if not names:
        return []
    who = " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)
    if len(names) > 1:
        return [E.sig("bad", f"{len(names)} of {asked} safety filters block this site as malware or phishing: {who}", "reports")]
    others = "No other filter answered" if asked < 2 else "The other one asked does not" if asked == 2 else f"The other {asked - 1} asked do not"
    return [E.sig("warn", f"The safety filter of {who} blocks this site as malware or phishing. {others}, and one alone can be wrong", "reports")]


def google_page(domain, r):
    """Google's public safety page about a site, the same list that makes Chrome show a red warning."""
    text = got("https://transparencyreport.google.com/transparencyreport/api/v3/safebrowsing/status?site=" + urllib.parse.quote(domain), as_json=False)
    m = re.search(r'\["sb\.ssr",(\d+),', text or "")
    if not m:
        raise RuntimeError("the answer couldn't be read")
    code = int(m.group(1))
    if code == 2:
        r["signals"].append(E.sig("bad", "Google marks this site as dangerous. Chrome shows a red warning before opening it", "reports"))
    elif code == 3:
        r["signals"].append(E.sig("warn", "Google marks some pages on this site as dangerous", "reports"))


HYIP = re.compile(r"[/?&]a=(signup|login|cust|support|faq|rules|forgot_password)\b")   # pages of GoldCoders HYIP Manager


def sitecheck(domain, r):
    """What the security company Sucuri sees when its own scanner opens the site: whether it is on a blacklist, where it leads, and what it is built with."""
    d = got("https://sitecheck.sucuri.net/api/v3/?scan=" + urllib.parse.quote(domain), timeout=35)
    if not isinstance(d, dict) or not isinstance(d.get("site"), dict) or "scan" not in d:
        raise RuntimeError("the service didn't give an answer")
    lists = sorted({str(b.get("vendor")) for b in d.get("blacklists") or [] if isinstance(b, dict) and b.get("vendor")})
    if lists:
        r["signals"].append(E.sig("bad", f"{', '.join(lists)} {'has' if len(lists) == 1 else 'have'} this site on {'its' if len(lists) == 1 else 'their'} blacklist, says the security company Sucuri", "reports"))
    elif any(isinstance(x, dict) and x.get("type") for x in ((d.get("warnings") or {}).get("security") or {}).get("malware") or []):
        r["signals"].append(E.sig("warn", "The security company Sucuri found harmful code on this site", "reports"))
    failed = bool((d.get("warnings") or {}).get("scan_failed"))
    pages = {m for u in (d.get("links") or {}).get("urls") or [] for m in HYIP.findall(str(u))}
    kit = len(pages) >= 2 and bool(pages & {"signup", "cust"})
    r["facts"].append(E.fact("Sucuri SiteCheck", ", ".join(lists) if lists else "Couldn't be opened" if failed else "Not on their blacklists" if kit else "No warning"))
    final = str(d["site"].get("final_url") or "")
    if "suspendedpage" in final:
        r["signals"].append(E.sig("info", "The company that hosts this site has switched it off. That happens after complaints, and also when a bill isn't paid"))
    elif host_of(final) and E.registrable(host_of(final)) != E.registrable(domain):
        r["signals"].append(E.sig("info", f"Whoever opens this site is sent on to {host_of(final)}. Check that one too"))
    if kit:
        r["signals"].append(E.sig("bad", "This site is built with a ready-made kit for \"high yield investment\" sites. Those promise daily profit and pay the first people with the money of the next ones, until they close"))


def visits(domain, r):
    """How well known a site is, from the Tranco list of the million most visited ones."""
    d = got("https://tranco-list.eu/api/ranks/domain/" + urllib.parse.quote(domain))
    if not isinstance((d or {}).get("ranks"), list):
        raise RuntimeError("the service didn't give an answer")
    rank = next((x.get("rank") for x in d["ranks"] if isinstance(x, dict) and isinstance(x.get("rank"), int)), None)
    r["rank"] = rank
    r["facts"].append(E.fact("How well known", f"Number {rank:,} of the most visited sites in the world" if rank else "Not one of the million most visited sites"))


def picture(domain, results, r, case_dir):
    """What the site looked like when somebody had it scanned on urlscan.io, so nobody has to open it to see. Their picture is fetched, never the site."""
    name = re.sub(r"[^a-z0-9.-]", "_", domain.lower())[:80] + ".png"
    if case_dir and os.path.isfile(os.path.join(case_dir, "sites", name)):   # from an earlier run, in case this time it fails
        r["shot"], r["shot_day"] = "sites/" + name, ""
    best = next((x for x in results if isinstance(x, dict) and re.fullmatch(r"[0-9a-f-]{36}", str(x.get("_id"))) and str((x.get("page") or {}).get("status")) == "200" and ("." + host_of(str((x.get("page") or {}).get("url") or ""))).endswith("." + domain)), None)
    if not best or not case_dir:
        return
    status, body, hdrs = E.look(f"https://urlscan.io/screenshots/{best['_id']}.png", raw=True, timeout=20)
    E.answered(status, 200, 404)
    if status == 200 and body[:4] == b"\x89PNG" and 3000 < len(body) < 6_000_000:
        os.makedirs(os.path.join(case_dir, "sites"), exist_ok=True)
        with open(os.path.join(case_dir, "sites", name), "wb") as f:
            f.write(body)
        r["shot"], r["shot_day"] = "sites/" + name, str((best.get("task") or {}).get("time") or "")[:10]


def licensed():
    """{site: (name, country)} for the crypto firms with a licence in the EU, from its market authority ESMA."""
    def tidy(body):
        rows = csv.DictReader(io.StringIO(body.decode("utf-8-sig", "replace")))
        found = {h.removeprefix("www."): [(row.get("ae_commercial_name") or row.get("ae_lei_name") or "").strip(), (row.get("ae_homeMemberState") or "").strip()] for row in rows for h in [host_of((row.get("ae_website") or "").split()[0] if (row.get("ae_website") or "").split() else "")] if h}
        if len(found) < 100:
            raise RuntimeError("the list has a new layout, so it wasn't used")
        return json.dumps(found)
    with open(kept("eu-crypto-firms.json", "https://www.esma.europa.eu/sites/default/files/2024-12/CASPS.csv", tidy), encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------- names that imitate a brand

BRANDS = {   # the name people know, and the addresses that belong to it
    "coinbase": "coinbase.com", "binance": "binance.com binance.us", "kraken": "kraken.com", "kucoin": "kucoin.com", "bybit": "bybit.com", "bitfinex": "bitfinex.com", "bitstamp": "bitstamp.net", "bitget": "bitget.com bitgetapps.com",
    "metamask": "metamask.io", "trustwallet": "trustwallet.com", "blockchain": "blockchain.com blockchain.info", "uniswap": "uniswap.org", "ledger": "ledger.com ledgerwallet.com", "robinhood": "robinhood.com", "etrade": "etrade.com", "etoro": "etoro.com",
    "paypal": "paypal.com paypal.me", "venmo": "venmo.com", "zelle": "zellepay.com zelle.com", "cashapp": "cash.app cashapp.com", "westernunion": "westernunion.com", "moneygram": "moneygram.com", "revolut": "revolut.com revolut.me",
    "wellsfargo": "wellsfargo.com", "bankofamerica": "bankofamerica.com bofa.com", "citibank": "citibank.com citi.com", "capitalone": "capitalone.com capitalonebank.com", "santander": "santander.com santanderbank.com santander.co.uk", "barclays": "barclays.co.uk barclays.com", "hsbc": "hsbc.com hsbc.co.uk",
    "facebook": "facebook.com fb.com", "instagram": "instagram.com", "whatsapp": "whatsapp.com whatsapp.net wa.me", "telegram": "telegram.org telegram.me t.me telegra.ph telegram.dog graph.org", "tiktok": "tiktok.com", "snapchat": "snapchat.com", "tinder": "tinder.com gotinder.com",
    "bumble": "bumble.com", "netflix": "netflix.com", "amazon": "amazon.com payments-amazon.com", "walmart": "walmart.com", "microsoft": "microsoft.com microsoftonline.com microsoftonline.us microsoft365.com microsoftapp.net s-microsoft.com", "google": "google.com", "icloud": "icloud.com", "steam": "steampowered.com steamcommunity.com",
    "fedex": "fedex.com", "dhl": "dhl.com dhl.de", "usps": "usps.com usps.gov", "airbnb": "airbnb.com airbnbpayments.com", "tdameritrade": "tdameritrade.com", "schwab": "schwab.com", "fidelity": "fidelity.com", "tradingview": "tradingview.com", "metatrader": "metatrader5.com metatrader4.com",
    "apple": "apple.com", "chase": "chase.com", "ups": "ups.com", "wise": "wise.com", "royalmail": "royalmail.com", "dpd": "dpd.com dpd.co.uk dpd.de"}
OWNED = {d: b for b, ds in BRANDS.items() for d in ds.split()}
BAIT = (r"(?:log-?in|sign-?in|secur\w*|support|wallets?|pay(?:ments?)?|help(?:desk)?|online|verif\w*|apps?|trad(?:e|es|er|ing)|pro|exchange|crypto|coins?|vip|official|accounts?|service|giftcards?|gift|refund|claim|bonus|reward|earn|invest\w*|global|web|"
        r"update|alert|unlock|center|centre|customer|care|connect|dapp|defi|swap|market|fx|btc|usdt|eth|h5|m|us|uk|asia|id|kyc|tracking|parcel|package|delivery|express|billing|card|bank|cash|re-?delivery|find|jobs|careers|track|id-?verify)")
WORDS = {"ledger", "steam", "blockchain", "fidelity", "bumble", "tinder", "kraken", "telegram", "apple", "chase", "ups", "wise"}   # also ordinary words, so coinledger.io and investorsteam.com say nothing
CLOSE_BAIT = r"(?:log-?in|sign-?in|secur\w*|support|wallets?|verif\w*|official|gift\w*|claim|bonus|reward|recovery|live|start)"
INNOCENT = {"citicbank", "finance", "telegraf", "telegraph", "revolt", "barclay", "stearn", "robinwood", "coinbox", "uniswamp"}   # names of their own that happen to be one letter away
LOOKS_LIKE = str.maketrans("0135", "oles")
CHEAP_ENDINGS = set("top vip xyz cc shop online site club pro live icu cyou win bid buzz lol life world fun store website space tech ltd company fit rest bond sbs cfd click link work today asia one mobi biz ws pw tk ml ga cf gq".split())
CARRIERS = {"edgekey.net", "akadns.net", "edgesuite.net", "akamaized.net", "cloudfront.net", "trafficmanager.net", "azureedge.net", "fastly.net", "cdn77.org", "cloudflare.net", "b-msedge.net", "ttdns2.com"}   # they put a customer's address in front of their own


def shown(brand):
    """A brand the way it writes itself."""
    return {"paypal": "PayPal", "bankofamerica": "Bank of America", "wellsfargo": "Wells Fargo", "capitalone": "Capital One", "westernunion": "Western Union", "moneygram": "MoneyGram", "trustwallet": "Trust Wallet", "tradingview": "TradingView",
            "metamask": "MetaMask", "cashapp": "Cash App", "etrade": "E*Trade", "etoro": "eToro", "tdameritrade": "TD Ameritrade", "tiktok": "TikTok", "whatsapp": "WhatsApp", "hsbc": "HSBC", "dhl": "DHL", "usps": "USPS", "fedex": "FedEx",
            "icloud": "iCloud", "kucoin": "KuCoin", "metatrader": "MetaTrader"}.get(brand, brand.title())


def one_off(a, b):
    """True if one letter was added, left out, changed, or two neighbours swapped."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    i = next((k for k, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    return a[i + 1:] == b[i + 1:] or a[i:] == b[i + 1:] or a[i + 1:] == b[i:] or (a[i:i + 2] == b[i:i + 2][::-1] and a[i + 2:] == b[i + 2:])


def imitates(host, domain):
    """The finding for an address made to look like a brand's, or None. Compared on this computer."""
    if domain in OWNED or domain in CARRIERS or re.search(r"(?:^|\.)(?:gov|edu|mil|int)(?:\.[a-z]{2})?$", domain):
        return None
    if domain.split(".")[0] in BRANDS and domain.split(".", 1)[-1] not in CHEAP_ENDINGS and re.fullmatch(r"[a-z]{2}|(?:com?|net|org)\.[a-z]{2}", domain.split(".", 1)[-1]):
        brand, ending = domain.split(".", 1)
        real = BRANDS[brand].split()[0]
        if brand in WORDS or len(brand) < 5:
            return None
        if ending in ("cm", "om", "co", "com.co", "sx"):   # one slip of the finger from .com
            return E.sig("warn", f"It has the name {shown(brand)} but ends in .{ending}. The real site is {real}, and this ending is often used to catch people who read too fast", "copies")
        return None   # like amazon.de
    for real in OWNED:
        if re.search(rf"(?:^|\.){re.escape(real)}[.-]", host):
            return E.sig("bad", f"The address starts like {real}, but the real owner is the last part, {domain}. That is a trick to look like {real}", "copies")
    label, ending = domain.split(".")[0], domain.split(".", 1)[-1]
    bare, spelled = label.replace("-", ""), label.replace("-", "").translate(LOOKS_LIKE).replace("rn", "m").replace("vv", "w")
    if bare in INNOCENT:
        return None
    for brand, real in BRANDS.items():
        real = real.split()[0]
        if spelled == brand and bare != brand:
            return E.sig("bad", f"The name is {shown(brand)} written with lookalike letters. The real site is {real}", "copies")
        if len(brand) < 5:
            if re.fullmatch(rf"(?:{BAIT}-)*{brand}(?:-{BAIT})+|(?:{BAIT}-)+{brand}", label):
                return E.sig("warn", f"The name uses \"{shown(brand)}\", but the real site is {real}. Fake sites add words like this to a brand people trust", "copies")
        elif re.fullmatch(rf"(?:{BAIT}-)*{brand}(?:-{BAIT}|-?{CLOSE_BAIT}|\d{{1,4}})+|(?:{BAIT}-)+{brand}" if brand in WORDS else rf"(?:{BAIT}-?)*{brand}(?:-?{BAIT}|\d{{1,4}})+|(?:{BAIT}-?)+{brand}", label):
            return E.sig("warn", f"The name uses \"{shown(brand)}\", but the real site is {real}. Fake sites add words like this to a brand people trust. Some fan and partner sites do too", "copies")
        if bare == brand and (brand not in WORDS or ending in CHEAP_ENDINGS):
            return E.sig("warn", f"It has the name {shown(brand)} but a different ending than the real site, {real}. Companies own some of the other endings, so type {real} yourself instead of following the link", "copies")
        if len(brand) >= 7 and one_off(bare, brand) and bare != "citicbank":
            return E.sig("warn", f"The name is one letter away from {shown(brand)}, whose real site is {real}", "copies")
    return None


# ---------------------------------------------------------------- exchanges

MONEY_SITE = re.compile(r"(?=.*(?:crypto|btc|bitcoin|\beth\b|ethereum|usdt|blockchain|\bdefi\b|web3|\b(?:alt|meme|stable)coins?\b))(?=.*(?:exchange|trad(?:e|ing)|swap|futures|invest|mining|staking|earn|profit|pro\b|fx))", re.I | re.S)


def exchanges():
    """{site: [name, founded, trust]} for every exchange CoinGecko lists. Fetched once a week, in a few pages."""
    page = "https://api.coingecko.com/api/v3/exchanges?per_page=250&page="

    def tidy(body):
        rows, n = json.loads(body), 1
        while len(rows) == 250 * n and n < 8:
            n += 1
            time.sleep(2.5)   # it allows only a few questions a minute
            rows += json.loads(E.fetch_list(page + str(n)))
        found = {host_of(x.get("url") or ""): [x.get("name"), x.get("year_established"), x.get("trust_score")] for x in rows if isinstance(x, dict)}
        found = {h: v for h, v in found.items() if h and h not in MAJOR_SITES | SHARED_SITES}
        if len(found) < 200:
            raise RuntimeError("the list has a new layout, so it wasn't used")
        return json.dumps(found)
    with open(kept("exchange-sites.json", page + "1", tidy), encoding="utf-8") as f:
        return json.load(f)


def licence(host, domain, r):
    firms = licensed()
    firm = firms.get(host.removeprefix("www.")) or firms.get(domain)
    if firm:
        r["licensed"] = True
        r["signals"].append(E.sig("info", f"It is on the EU's list of licensed crypto firms as {firm[0]} ({country_name(firm[1])}). A real firm doesn't make the person real: many victims are told to buy there and send the coins on"))


def exchange(host, domain, title, r):
    """For a site that is about trading crypto: whether it is one of the exchanges that people really use."""
    if not MONEY_SITE.search(f"{domain.replace('.', ' ')} {title}"):
        return
    if r.get("licensed"):
        return
    known = exchanges()
    hit = known.get(host) or known.get(domain)
    if hit:
        r["signals"].append(E.sig("info", f"CoinGecko lists it as the exchange {hit[0]}{f', running since {hit[1]}' if hit[1] else ''}. A real exchange doesn't make the person real: many victims are told to buy there and send the coins on"))
    elif "rank" in r and not r["rank"]:   # if nobody could say how well known it is, neither can this
        r["signals"].append(E.sig("warn", f"It presents itself as a crypto trading site, but isn't one of the {len(known):,} exchanges on CoinGecko, where nearly every real one is. Don't put money in", "app"))
