"""Canned responses in each service's documented format, for tests and demo builds.

install(enrich) replaces enrich.http and enrich.fetch_list so no test touches the network. A key that starts with "list:" stands for
one of the lists that are kept on this computer.
"""

import bz2
import functools
import io
import json
import struct
import tarfile
import tempfile
import time
import zipfile

NOW = int(time.time())


class Folder(str):
    made_up = True


KEPT = []   # the folders below, removed when Python stops


def install(enrich, overrides=None):
    if not getattr(enrich.CACHE, "made_up", False):   # made-up lists must never end up among the real ones on this computer
        KEPT.append(tempfile.TemporaryDirectory())
        enrich.CACHE = Folder(KEPT[-1].name)
    routes = {**ROUTES, **(overrides or {})}
    order = sorted(routes, key=len, reverse=True)   # the most exact address wins
    pages, lists = {k: routes[k] for k in order if not k.startswith("list:")}, {k[5:]: routes[k] for k in order if k.startswith("list:")}

    def fake_http(url, headers=None, timeout=12, as_json=True, method="GET", follow=True, raw=False, data=None):
        for prefix, (status, body, hdrs) in pages.items():
            if url.startswith(prefix):
                if raw:
                    return status, body if isinstance(body, bytes) else json.dumps(body).encode(), hdrs
                if as_json:
                    return status, body if not isinstance(body, (bytes, str)) else None, hdrs
                return status, body.decode() if isinstance(body, bytes) else body if isinstance(body, str) else json.dumps(body), hdrs
        raise OSError("unmocked URL: " + url)

    def fake_list(url):
        for part, body in lists.items():
            if part in url:
                if isinstance(body, Exception):
                    raise body
                body = body() if callable(body) else body
                return body if isinstance(body, bytes) else body.encode() if isinstance(body, str) else json.dumps(body).encode()
        raise OSError("unmocked list: " + url)

    enrich.http = fake_http
    enrich.fetch_list = fake_list
    enrich.OFFLINE = False
    enrich.CHECKS.clear()


def old_excel(rows, cut=None):
    """An Excel file in the format of before 2007 with these cells, all of them text. cut: after how many bytes the shared texts go on in a second record."""
    def rec(kind, data):
        return struct.pack("<HH", kind, len(data)) + data
    texts = [c for row in rows for c in row]
    table = b"".join(struct.pack("<HB", len(t), 0 if t.isascii() else 1) + (t.encode("ascii") if t.isascii() else t.encode("utf-16-le")) for t in texts)
    shared = struct.pack("<II", len(texts), len(texts)) + table
    pieces = [shared[i:i + 8000] for i in range(0, len(shared), 8000)] if cut is None else [shared[:cut], b"\x01" + shared[cut:]]
    if cut is None and len(pieces) > 1:
        raise ValueError("too long for one record")
    book = rec(0x809, b"\0" * 16) + rec(0xFC, pieces[0]) + b"".join(rec(0x3C, p) for p in pieces[1:]) + rec(0x0A, b"") + rec(0x809, b"\0" * 16)
    n = 0
    for r, row in enumerate(rows):
        for c in range(len(row)):
            book += rec(0xFD, struct.pack("<HHHI", r, c, 0, n))
            n += 1
    book += rec(0x203, struct.pack("<HHHd", len(rows), 0, 0, 58620183833.0)) + rec(0x27E, struct.pack("<HHHI", len(rows), 1, 0, 1234567 << 2 | 2)) + rec(0x0A, b"")
    size = len(book)
    book += b"\0" * (-size % 512)
    count = len(book) // 512
    fat = [0xFFFFFFFD, 0xFFFFFFFE] + [i + 3 for i in range(count - 1)] + [0xFFFFFFFE]
    if len(fat) > 128:
        raise ValueError("too long for this small writer")
    name = "Workbook".encode("utf-16-le")
    entry = name.ljust(64, b"\0") + struct.pack("<H", len(name) + 2) + b"\0" * 50 + struct.pack("<IQ", 2, size)[:12]
    head = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 22 + struct.pack("<H", 9) + b"\0" * 16 + struct.pack("<I", 1) + b"\0" * 24 + struct.pack("<I", 0) + b"\xff" * 432
    return head + struct.pack("<128I", *(fat + [0xFFFFFFFF] * (128 - len(fat)))) + entry[:128].ljust(512, b"\0") + book


def new_excel(column):
    """An Excel file of today with these texts in column B."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/sharedStrings.xml", "<sst>" + "".join(f"<si><t>{x}</t></si>" for x in column) + "</sst>")
        z.writestr("xl/worksheets/sheet1.xml", "<sheetData>" + "".join(f'<row r="{i + 1}"><c r="A{i + 1}" s="4"><v>4{i}</v></c><c r="B{i + 1}" s="2" t="s"><v>{i}</v></c></row>' for i in range(len(column))) + "</sheetData>")
    return out.getvalue()


@functools.lru_cache(None)
def taiwan(start):
    kinds = ("假交友(徵婚詐財)", "假投資", "假網拍")
    return old_excel([["帳號", "手法"]] + [[f"{7000100200 + start * 1000 + i}", kinds[i % 3]] for i in range(150)])


ALERTS = [{"nameMandatory": f"Outback Wealth {i} (outback-{i}.example)", "dateAdded": "2025-01-02", "websites": [f"https://www.outback-{i}.example/login"], "emails": [f"desk@outback-{i}.example"], "phones": [f"+61 2 5550 {i:04d}"],
           "otherInformationAliases": None, "otherInformationAccounts": [{"otherInformationAccountNumbers": f"4455-66{i:05d}", "otherInformationAccountNames": "x"}], "realCompany": [], "investorAlertCategoryMandatory": "Unlicensed"} for i in range(520)]
ALERTS += [{"nameMandatory": "Impersonation of Honest Funds Pty Ltd", "dateAdded": "2025-01-02", "websites": ["https://honest-funds-login.example", "https://honestfunds.example"], "emails": ["help@honest-funds-login.example", "real@honestfunds.example"],
            "phones": ["(02) 5551 7777"], "investorAlertCategoryMandatory": "Imposter", "realCompany": [{"realCompanyName": "HONEST FUNDS PTY LTD", "realCompanyWebsite": "honestfunds.example"}]},
           {"nameMandatory": "Zenith", "dateAdded": None, "phones": ["+61 2 5552 8888"], "websites": None, "emails": None, "realCompany": [], "investorAlertCategoryMandatory": "Unlicensed (Legacy)"}]


@functools.lru_cache(None)
def bank_codes():
    """A small copy of the library schwifty: 10,020 made-up banks and a few with a name."""
    named = [("DE", "37040044", "Commerzbank"), ("PL", "10901014", "Bank of Testing"), ("LT", "32500", "Revolut Bank UAB")]
    data = {"schwifty/bank_registry/generated_xx.json": [{"country_code": "XX", "bank_code": f"{i:06d}", "name": f"Bank {i}"} for i in range(10_020)],
            "schwifty/bank_registry/generated_pl.v2.json": {"entries": [{"country_code": c, "bank_codes": [n], "name": name} for c, n, name in named]},
            "schwifty/bank_registry/manual_ua.json": [{"country_code": "UA", "bank_code": "300012", "name": "Old Bank", "status": "closed"}],
            "schwifty/iban_registry/generated.json": {**{f"{a}{b}": {"positions": {"bank_code": [0, 4]}} for a in "ABCDEF" for b in "ABCDEFGHIJ"}, "DE": {"positions": {"bank_code": [0, 8]}}, "PL": {"positions": {"bank_code": [0, 8]}},
                                                      "LT": {"positions": {"bank_code": [0, 5]}}, "UA": {"positions": {"bank_code": [0, 6]}}, "GB": {"positions": {"bank_code": [0, 4]}}}}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, body in data.items():
            z.writestr(name, json.dumps(body))
    return out.getvalue()


@functools.lru_cache(None)
def zip_codes():
    """A small copy of the library zipcodes: three real places and 30,000 made-up ones."""
    rows = [{"zip_code": z, "city": c, "state": s, "lat": a, "long": b, "country": "US", "acceptable_cities": [], "unacceptable_cities": more} for z, c, s, a, b, more in (
        ("77002", "Houston", "TX", "29.75", "-95.37", []), ("77450", "Katy", "TX", "29.75", "-95.74", []), ("90210", "Beverly Hills", "CA", "34.10", "-118.42", []), ("10001", "New York", "NY", "40.75", "-73.99", ["Manhattan"]),
        *((f"{n:05d}", "Nowhere", "ZZ", "0", "0", []) for n in range(20_000, 50_100)))]
    body, out = bz2.compress(json.dumps(rows).encode(), 1), io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as t:
        info = tarfile.TarInfo("zipcodes-1/src/zips.json.bz2")
        info.size = len(body)
        t.addfile(info, io.BytesIO(body))
    return out.getvalue()


def dns_reply(code, *ips):
    """An answer in the form name servers speak, for shop.example."""
    question = b"\x04shop\x07example\x00\x00\x01\x00\x01"
    return struct.pack(">HHHHHH", 0, 0x8180 | code, 1, len(ips), 0, 0) + question + b"".join(b"\xc0\x0c" + struct.pack(">HHIH", 1, 1, 60, 4) + bytes(map(int, ip.split("."))) for ip in ips)


def sanctioned(key, rows):
    """A list by OpenSanctions: one record per line."""
    return "\n".join(json.dumps({"id": f"{key}-{i}", "schema": schema, "datasets": [key], "properties": props}) for i, (schema, props) in enumerate(rows))


PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 4000
ROUTES = {
    "https://www.gravatar.com/avatar/": (200, PNG, {"Content-Type": "image/png"}),
    "https://www.gravatar.com/": (200, {"entry": [{"displayName": "Emeka O.", "currentLocation": "Lagos",
                                                   "accounts": [{"shortname": "twitter", "url": "https://twitter.com/emeka_o"}]}]}, {}),
    "https://raw.githubusercontent.com/disposable-email-domains": (200, "mailinator.com\n10minutemail.com\n", {}),
    "https://dns.google/resolve?name=quantum-fx-pro.com&type=A": (200, {"Answer": [{"data": "203.0.113.9"}]}, {}),
    "https://dns.google/resolve?name=rigmail-services.com&type=MX": (200, {"Answer": [{"data": "10 mx.rigmail-services.com."}]}, {}),
    "https://dns.google/resolve?name=some-company.co.th&type=MX": (200, {"Answer": [{"data": "10 mx.some-company.co.th."}]}, {}),
    "https://dns.google/resolve": (200, {"Status": 3}, {}),
    "https://rdap.org/domain/rigmail-services.com": (200, {"events": [
        {"eventAction": "registration", "eventDate": time.strftime("%Y-%m-%dT00:00:00Z", time.gmtime(NOW - 21 * 86400))}],
        "entities": [{"roles": ["registrar"], "vcardArray": ["vcard", [["version", {}, "text", "4.0"], ["fn", {}, "text", "NameCheap, Inc."]]]}]}, {}),
    "https://rdap.org/domain/quantum-fx-pro.com": (200, {"events": [
        {"eventAction": "registration", "eventDate": time.strftime("%Y-%m-%dT00:00:00Z", time.gmtime(NOW - 40 * 86400))}]}, {}),
    "https://rdap.org/domain/": (404, {}, {}),
    "https://api.stopforumspam.org/": (200, {"success": 1, "email": {"appears": 1, "frequency": 12, "lastseen": "2026-10-02 11:20:11"}}, {}),
    "https://api.github.com/users/mark.w.drilling": (404, {"message": "Not Found"}, {}),
    "https://api.github.com/users/": (200, {"html_url": "https://github.com/markw_rig99", "name": "Emeka Obi", "location": "Lagos, Nigeria",
                                            "created_at": time.strftime("%Y-%m-%dT00:00:00Z", time.gmtime(NOW - 30 * 86400)),
                                            "public_repos": 0, "followers": 1, "avatar_url": "https://avatars.githubusercontent.com/u/1"}, {}),
    "https://avatars.githubusercontent.com/": (200, PNG, {"Content-Type": "image/png"}),
    "https://www.reddit.com/user/": (200, {"data": {"created_utc": NOW - 45 * 86400, "total_karma": 3}}, {}),
    "https://public.api.bsky.app/": (400, {"error": "InvalidRequest", "message": "Profile not found"}, {}),
    "https://mastodon.social/": (404, {"error": "Record not found"}, {}),
    "https://keybase.io/": (200, {"status": {"code": 0}, "them": [None]}, {}),
    "https://www.duolingo.com/": (200, {"users": []}, {}),
    "https://api.fxtwitter.com/nasa": (200, {"code": 200, "user": {"name": "NASA", "joined": "Wed Dec 19 20:20:32 +0000 2007"}}, {}),
    "https://api.fxtwitter.com/": (404, {"code": 404, "message": "User not found", "user": None}, {}),
    "https://steamcommunity.com/": (200, "<?xml version=\"1.0\"?><response><error><![CDATA[The specified profile could not be found.]]></error></response>", {}),
    "https://api.chess.com/": (404, {"code": 0, "message": "User not found"}, {}),
    "https://lichess.org/": (404, {"error": "Not found"}, {}),
    "https://hub.docker.com/": (404, {"message": "User not found"}, {}),
    "https://hacker-news.firebaseio.com/": (200, None, {}),
    "https://dev.to/": (404, {"error": "not found", "status": 404}, {}),
    "https://codeforces.com/": (400, {"status": "FAILED", "comment": "handles: User with handle x not found"}, {}),
    "https://api.gravatar.com/": (404, {"error": "Profile not found"}, {}),
    "https://www.tiktok.com/": (200, '<script id="__UNIVERSAL_DATA_FOR_REHYDRATION__" type="application/json">{"__DEFAULT_SCOPE__":{"webapp.user-detail":{"statusCode":10221}}}</script>', {}),
    "https://www.youtube.com/": (404, "<html></html>", {}),
    "https://soundcloud.com/": (404, "<html></html>", {}),
    "https://linktr.ee/": (404, "<html></html>", {}),
    "https://about.me/": (404, "<html></html>", {}),
    "https://arctic-shift.photon-reddit.com/": (200, {"data": []}, {}),
    "https://www.wikidata.org/": (200, {"query": {"search": []}}, {}),
    "https://leakcheck.io/": (200, {"success": False, "error": "Not found"}, {}),
    "https://api.github.com/search/commits": (200, {"total_count": 0, "items": []}, {}),
    "https://www.usacallerlookup.com/": (200, {"number": "x", "complaints": {"total": 0, "top_subjects": []}}, {}),
    "https://opendata.fcc.gov/": (200, [{"n": "0"}], {}),
    "https://www.localcallingguide.com/": (200, "<?xml version=\"1.0\"?><root><prefixdata><npa>415</npa><nxx>555</nxx><x>A</x><rc>San Francisco</rc><region>CA</region>"
                                                "<company-name>PACIFIC BELL - CA</company-name></prefixdata></root>", {}),
    "https://security.cloudflare-dns.com/": (200, {"Status": 0, "Answer": [{"type": 1, "data": "203.0.113.9"}]}, {}),
    "https://crt.sh/": (200, [], {}),
    "https://api.gopluslabs.io/": (200, {"code": 1, "message": "ok", "result": {"phishing_activities": "0", "blacklist_doubt": "0", "data_source": ""}}, {}),
    "https://eth.blockscout.com/": (200, {"coin_balance": "2500000000000000000", "exchange_rate": "2000.0", "is_scam": False, "public_tags": [], "name": None}, {}),
    "https://api.web3.bio/": (404, {"error": "Not found"}, {}),
    "https://tonapi.io/": (200, {"balance": 3200000000, "last_activity": NOW - 86400, "status": "active"}, {}),
    **{f"https://data.{s}.gov/": (200, [], {}) for s in ("ny", "wa", "colorado", "ct", "delaware", "illinois", "texas")},
    "https://api.openalex.org/": (200, {"results": []}, {}),
    "https://api.gleif.org/": (200, {"data": []}, {}), "https://api.ror.org/": (200, {"number_of_results": 0, "items": []}, {}),
    "https://nominatim.openstreetmap.org/": (200, {"address": {"city": "Malmo", "country": "Sweden", "country_code": "se"}}, {}),
    "https://www.freelancer.com/": (200, {"status": "success", "result": {"users": {}}}, {}),
    "https://calendly.com/": (404, {"message": "not found"}, {}),
    "https://www.hackerrank.com/": (404, {"error": "Not Found"}, {}),
    "https://api.mixcloud.com/": (404, {"error": {"type": "ResourceNotFoundException"}}, {}),
    "https://api.dailymotion.com/": (404, {"error": {"code": 404}}, {}),
    "https://www.wattpad.com/": (400, {"error_code": 1014, "message": "User not found"}, {}),
    "https://www.minds.com/": (200, {"status": "error", "type": "ChannelNotFoundException"}, {}),
    "https://www.etoro.com/": (404, {"ErrorCode": "NotFound"}, {}),
    "https://api.vivino.com/": (404, {"error": {"message": "Record not found"}}, {}),
    "https://www.speedrun.com/": (200, {"data": []}, {}),
    "https://api.trello.com/": (404, "model not found", {}),
    "https://substack.com/": (404, {"error": "profile not found"}, {}),
    "https://huggingface.co/": (404, {"error": "This user does not exist"}, {}),
    "https://decapi.me/": (200, "User not found: x", {}),
    "https://api.inaturalist.org/": (200, {"total_results": 0, "results": []}, {}),
    "https://www.pinterest.com/": (200, "<html><head></head>User not found.</html>", {}),
    "https://www.paypal.com/": (200, '<meta property="og:title" content="Get your very own PayPal.Me link">', {}),
    "https://login.microsoftonline.com/": (200, {"NameSpaceType": "Unknown", "Login": "user@x"}, {}),
    "https://api.stopforumspam.org/api?json&ip=": (200, {"success": 1, "ip": {"value": "x", "appears": 0, "frequency": 0}}, {}),
    "https://db.aa419.org/": (200, "<b>Quick Search</b> No records found", {}),
    "https://urlscan.io/api/v1/search/?size=100": (200, {"total": 0, "results": []}, {}),
    "https://api.trongrid.io/wallet/triggerconstantcontract": (200, {"constant_result": ["0" * 64]}, {}),
    "https://api.trongrid.io/v1/accounts/TQn9Y2khEsLJW1ChVWFMSMeRDow5KcbLSE/transactions/": (200, {"data": []}, {}),
    "https://eth.blockscout.com/api/eth-rpc": (200, {"jsonrpc": "2.0", "id": 1, "result": "0x" + "0" * 64}, {}),
    "https://eth.blockscout.com/api/v2/addresses/0x742d35Cc6634C0532925a3b844Bc454e4438f44e/token-transfers": (200, {"items": []}, {}),
    "https://apilist.tronscanapi.com/": (200, {"redTag": "", "publicTag": "", "blueTag": ""}, {}),
    "https://www.walletexplorer.com/": (200, {"found": True, "wallet_id": "x"}, {}),
    "https://mempool.space/": (200, {"chain_stats": {"tx_count": 1, "funded_txo_sum": 100000, "spent_txo_sum": 0}}, {}),
    "https://litecoinspace.org/": (200, {"chain_stats": {"tx_count": 3, "funded_txo_sum": 150000000}}, {}),
    "https://api.mainnet-beta.solana.com": (200, {"result": {"value": 2000000000}}, {}),
    "https://api.xrpscan.com/": (404, {"error": "not found"}, {}),
    "https://openiban.com/": (200, {"valid": True, "bankData": {"name": "Commerzbank"}}, {}),
    "https://api.pullpush.io/": (200, {"data": []}, {}),
    "https://en.wikipedia.org/": (404, {"type": "Internal error"}, {}),
    "https://geocoding.geo.census.gov/": (200, {"result": {"addressMatches": []}}, {}),
    "https://nominatim.openstreetmap.org/search": (200, [], {}),
    "https://geocoding-api.open-meteo.com/": (200, {"results": [{"name": "Houston", "latitude": 29.76, "longitude": -95.36, "country_code": "US", "admin1": "Texas", "country": "United States", "population": 2300000}]}, {}),
    "https://data.brreg.no/": (200, {"page": {}}, {}), "https://avoindata.prh.fi/": (200, {"companies": []}, {}), "https://ares.gov.cz/": (200, {"ekonomickeSubjekty": []}, {}),
    "https://recherche-entreprises.api.gouv.fr/": (200, {"results": []}, {}),
    "https://discord.com/": (404, {"message": "Unknown Invite"}, {}),
    "https://chat.whatsapp.com/": (200, '<meta property="og:title" content="">', {}),
    "https://itunes.apple.com/": (200, {"resultCount": 0, "results": []}, {}),
    "https://play.google.com/": (404, "", {}),
    # a username nobody has
    "https://tinder.com/": (200, '<title>Tinder</title><script>window.__data={"webProfile":{}};</script>', {}), "https://interpals.net/": (404, "User not found", {}), "https://www.dateinasia.com/": (404, "gone", {}),
    "https://www.threads.com/": (302, "", {"Location": "https://www.threads.com/login/"}), "https://www.threads.com/@nasa": (200, '<meta property="og:title" content="NASA (&#064;nasa) &#x2022; Threads, Say more">', {}),
    "https://www.flickr.com/": (404, "gone", {}), "https://letterboxd.com/": (404, "gone", {}), "https://www.clubhouse.com/": (404, "404", {}), "https://kick.com/": (404, {"message": "Channel not found."}, {}),
    "https://open.spotify.com/": (404, "<title>Page not found</title>", {}), "https://gitlab.com/": (200, [], {}), "https://api.memory.lol/": (200, {"accounts": []}, {}),
    # an ordinary site
    "https://doh.opendns.com/": (200, dns_reply(0, "203.0.113.9"), {}), "https://freedns.controld.com/": (200, dns_reply(0, "203.0.113.9"), {}), "https://doh.cleanbrowsing.org/": (200, dns_reply(0, "203.0.113.9"), {}),
    "https://transparencyreport.google.com/": (200, ')]}\'\n\n[["sb.ssr",1,false,false,false,false,false,1796754822797,"shop.example",false]]', {}), "https://tranco-list.eu/": (200, {"ranks": [], "domain": "shop.example"}, {}),
    # nothing known about a number, an address, a wallet or a name
    "https://spamcalls.net/": (410, "<title>+447700900123</title>", {}), "https://fragment.com/": (302, "", {}), "https://login.microsoftonline.com/common/": (200, {"IfExistsResult": 5, "ThrottleStatus": 0}, {}),
    "https://open.kickbox.com/": (200, {"disposable": False}, {}), "https://bsc-dataseed.binance.org/": (200, {"jsonrpc": "2.0", "id": 1, "result": "0x0"}, {}), "https://api.adsbdb.com/": (404, {"response": "unknown callsign"}, {}),
    "https://www.scamhatersunited.com/": (200, {"feed": {"openSearch$totalResults": {"$t": "0"}}}, {}), "https://lyzem.com/": (200, "<p>0 results – 40ms</p>", {}),
    "https://www.bop.gov/": (200, {"Captcha": False, "InmateLocator": []}, {}), "https://www.courtlistener.com/": (200, {"count": 0, "results": []}, {}),
    "https://find-and-update.company-information.service.gov.uk/": (200, {"items": []}, {}), "https://ariregister.rik.ee/": (200, {"status": "OK", "data": []}, {}), "https://abr.business.gov.au/": (200, "No matching names found", {}),
    "https://data.gov.sg/": (200, {"success": True, "result": {"records": []}}, {}), "https://data.oregon.gov/": (200, [], {}),
    "https://monzo.me/": (200, '<meta property="og:title" content="Send money instantly through a link">', {}), "https://chats.viber.com/": (404, "gone", {}), "https://open.kakao.com/": (200, '<meta property="og:title" content="KakaoTalk Open Chat">', {}), "https://line.me/": (404, "gone", {}),
    "list:il_mod_crypto": sanctioned("il_mod_crypto", [("CryptoWallet", {"publicKey": [f"TSeizedWalletNumber{i:015d}"], "currency": ["USDT"]}) for i in range(20)] + [("Person", {"name": ["Somebody"]})]),
    "list:us_fbi_lazarus_crypto": sanctioned("us_fbi_lazarus_crypto", [("CryptoWallet", {"publicKey": [f"0x{i:040x}"]}) for i in range(0xfb1000, 0xfb1020)]),
    "list:ransomwhere": sanctioned("ransomwhere", [("CryptoWallet", {"publicKey": [f"1Ransom{i:026d}"], "notes": ["Locky"]}) for i in range(20)]),
    "list:ch_finma_warnings": sanctioned("ch_finma_warnings", [("LegalEntity", {"name": [f"Fund {i}"], "website": [f"https://swiss-warned-{i}.example/"]}) for i in range(150)]),
    "list:my_investor_alert_list": sanctioned("my_investor_alert_list", [("LegalEntity", {"name": [f"Fund {i}"], "website": [f"http://malay-warned-{i}.example", "https://t.me/somebody", "https://www.facebook.com/x"]}) for i in range(150)]),
    "list:phishing_scams.csv": "address,etherscan_tag,etherscan_labels,is_contract\n0x00000000000000000000000000000000000ebad2,Fake_Phishing1,phish-hack,False\n",
    "list:etherscan_malicious_labels.csv": "banned_address,wallet_tag,data_source\n0x00000000000000000000000000000000000ebad3,Fake_Phishing2,x\n",
    "list:api.coingecko.com": [{"name": f"Exchange {i}", "url": f"https://www.realexchange{i}.example/", "year_established": 2012, "trust_score": 9} for i in range(240)],
    "list:world_universities": [{"name": f"University {i}", "alpha_two_code": "GB", "domains": [f"uni{i}.ac.example"]} for i in range(5200)],
    "list:www.justice.gov": {"metadata": {"resultset": {"count": "60"}}, "results": [{"title": f"Man {i} Sentenced In Romance Scam", "date": "1700000000", "url": f"https://www.justice.gov/pr/{i}", "body": f"<p>Case {i}. The man called himself Victor Q. Hale.</p>" if i == 3 else "<p>Text</p>"} for i in range(50)]},
    # round four: nobody has this username, nothing is known about this
    "https://disqus.com/": (400, {"code": 2, "response": "Invalid argument, 'user': Username 'x' does not exist"}, {}), "https://api.gettr.com/": (400, {"error": {"code": "E_USER_NOTFOUND"}}, {}), "https://public-api.wordpress.com/": (404, {"error": "unknown_blog"}, {}),
    "https://api.imgur.com/": (404, {"errors": [{"code": "404"}]}, {}), "https://www.deviantart.com/": (404, "gone", {}), "https://www.tumblr.com/": (404, "gone", {}), "https://osu.ppy.sh/": (404, "gone", {}), "https://untappd.com/": (404, "gone", {}),
    "https://www.tradingview.com/": (404, "gone", {}), "https://api.warpcast.com/": (404, {"errors": [{"message": "No FID associated with username x"}]}, {}),
    "https://safeweb.norton.com/": (200, {"rating": "w", "url": "shop.example"}, {}), "https://v3.sg.media-imdb.com/": (200, {"d": [], "q": "x", "v": 1}, {}), "https://www.vesselfinder.com/": (200, "<p>No results</p>", {}),
    "https://qrqyjzdil7.execute-api.us-east-1.amazonaws.com/": (200, {"results": []}, {}), "https://inmate.tdcj.texas.gov/": (200, "<title>TDCJ Inmate Search -  No Matches Found</title>", {}),
    "https://www.bitcoinwhoswho.com/": (200, "<h3>BITCOIN ADDRESS REPORT</h3>", {}), "https://horizon.stellar.org/": (404, {"status": 404}, {}), "https://api.koios.rest/": (200, [], {}),
    "https://api.gopluslabs.io/api/v1/token_security/": (200, {"code": 1, "message": "OK", "result": {}}, {}),
    # round five
    "list:wmn-data.json": {"sites": [{"name": "Disqus", "uri_check": "https://disqus.com/api/3.0/users/details?user=username:{account}", "uri_pretty": "https://disqus.com/by/{account}/", "e_code": 200, "e_string": "x"}]},
    "list:numbering/S7.csv": "NMS Number Block: Number Block,Block Status,CP Name,Length,Date\n7000 0,Allocated,Nexus Telecommunications Limited,10 digit numbers,06/11/1995\n7999 9,Free,,10 digit numbers,\n" + "\n".join(f"7{n:04d},Allocated,{'Hutchison 3G UK Ltd' if n % 2 else 'Tismi BV'},10 digit numbers,x" for n in range(4000, 7500)),
    "list:bin-list-data.csv": "BIN,Brand,Type,Category,Issuer,IssuerPhone,IssuerUrl,isoCode2,isoCode3,CountryName\n45717360,VISA,DEBIT,,VESTJYSK BANK A/S,,,DK,DNK,DENMARK\n539983,MASTERCARD,DEBIT,PREPAID,GUARANTY TRUST BANK PLC,,,NG,NGA,NIGERIA\n" + "\n".join(f"{n},VISA,CREDIT,,BANK {n},,,US,USA,UNITED STATES" for n in range(400000, 460000)),
    "list:free-email-domains": ["comcast.net", "btinternet.com", "bigpond.com"],
    "https://allmylinks.com/": (404, "gone", {}), "https://bio.site/": (404, "gone", {}), "https://matrix.org/": (404, {"errcode": "M_UNKNOWN"}, {}), "https://wa.me/": (200, '<meta property="og:title" content="Share on WhatsApp"><meta property="og:image" content="https://static.whatsapp.net/x.png">', {}),
    "https://plc.directory/": (200, [], {}), "https://projects.propublica.org/": (404, {"organizations": []}, {}),
    "https://www.bandlab.com/": (404, {"errorCode": 404}, {}), "https://apiv3.fansly.com/": (200, {"success": True, "response": []}, {}), "https://audiomack.com/": (200, '<meta property="og:title" content="Audiomack - Music platform empowering artists">', {}), "https://myspace.com/": (404, "gone", {}),
    "https://www.openstreetmap.org/": (404, "gone", {}), "https://lemmy.world/": (404, {"error": "not_found"}, {}), "https://community.fandom.com/": (200, {"query": {"users": [{"name": "X", "missing": ""}]}}, {}), "https://www.instructables.com/": (404, "gone", {}), "https://www.strava.com/": (404, "gone", {}),
    "https://lookup.robokiller.com/": (200, '<div id="userReputation"><h3> Positive </h3></div><div id="userReports"><h3>0</h3></div>', {}), "https://www.shouldianswer.com/": (200, "<p>4155550132</p><p>Nobody has rated this number yet.</p>", {}),
    "https://urlscan.io/screenshots/": (404, b"", {}), "https://ifsc.razorpay.com/": (404, "Not Found", {}), "https://api.rugcheck.xyz/": (400, {"error": "unable to generate report"}, {}), "https://date.nager.at/": (200, [{"date": f"{time.gmtime().tm_year}-01-01", "name": "New Year's Day"}], {}),
    "list:NCASP.csv": "\ufeffae_competentAuthority,ae_commercial_name,ae_website\n" + "\n".join(f"FSMA,Firm {i},https://eu-warned-{i}.example/" for i in range(150)),
    "list:CASPS.csv": "\ufeffae_competentAuthority,ae_homeMemberState,ae_lei_name,ae_commercial_name,ae_website\n" + "\n".join(f"FMA,AT,Firm {i} GmbH,Licensed {i},https://www.eu-licensed-{i}.example (not yet operational)" for i in range(150)),
    "list:my_consumer_alert_list": sanctioned("my_consumer_alert_list", [("LegalEntity", {"name": [f"Fund {i}"], "website": [f"https://bnm-warned-{i}.example/"]}) for i in range(150)]),
    "list:us_sec_pause": "\n".join(json.dumps(x) for i in range(520) for x in (
        {"id": f"s{i}", "schema": "Company", "properties": {"name": [f"Fake Capital {i}"], "website": [f"http://www.sec-warned-{i}.example/ (down)"], "phone": [f"1-646-555-{i:04d}"], "email": [f"info@sec-warned-{i}.example"]}},
        {"id": f"p{i}", "schema": "Sanction", "properties": {"entity": [f"s{i}"], "program": ["Impersonators of Genuine Firms" if i == 7 else "Unregistered Soliciting Entities"]}})),
    "list:FedACHdir": "\n".join(f"{n:09d}O0110000150122415000000000{'FIRST TEST BANK':<36}{'1 MAIN ST':<36}{'ATLANTA':<20}GA303094470877372245711" for n in range(6000)) + f"\n061120000O0110000150122415000000000{'GREEN DOT BANK':<36}{'1 MAIN ST':<36}{'PASADENA':<20}CA303094470877372245711\n021000021O0110000150122415000000000{'JPMORGAN CHASE':<36}{'1 MAIN ST':<36}{'TAMPA':<20}FL303094470877372245711",
    "list:SwiftCodes/": {"country": "Germany", "list": [{"id": 1, "bank": "DEUTSCHE BANK AG", "city": "FRANKFURT", "branch": None, "swift_code": "DEUTDEFF500"}]},
    "list:fr_illegal_financial_services": sanctioned("fr_illegal_financial_services", [("LegalEntity", {"name": [f"french-fake-{i}.example"], "website": [f"http://french-fake-{i}.example/"]}) for i in range(150)]
                                                     + [("LegalEntity", {"email": [m], "website": [f"http://{m}/"]}) for m in ["someone@scam-mail.example", "cheap.loans@gmail.com", "prénom.nom@real-bank.example", "prenom.nom@gmail.com"] + [f"desk{i}@french-fake-{i}.example" for i in range(120)]]),
    "list:dan_dataset.csv": "website, domain, ip, a, b, crypto_address, type\n" + "".join(f"x{i}.example, x{i}.example, 192.0.2.1, 2022, 2022, 0x{i // 2 + 0xabc000:040x}, eth\n" for i in range(1200)) + "one.example, one.example, 192.0.2.1, 2022, 2022, 0x00000000000000000000000000000000000once, eth\n"
                             "one.example, one.example, 192.0.2.1, 2022, 2022, 1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNb, btc\none.example, one.example, 192.0.2.1, 2022, 2022, 1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa, btc\n"
                             + "".join(f"r{i}.example, r{i}.example, 192.0.2.1, 2022, 2022, rpAbLEBbko2XtmyYu4FwXUuAEHRFpfY8gQ, xrp\n" for i in range(4)),
    "list:investor-alert-list.json": ALERTS, "list:www.cib.npa.gov.tw/ch/app/data/view": '<a href="/ch/app/data/doc?module=wg138&detailNo=9001&type=s">xls</a>',
    "list:detailNo=9001": lambda: taiwan(0), "list:detailNo=1114000114831069184": lambda: taiwan(1), "list:detailNo=934015316810272768": lambda: taiwan(2), "list:detailNo=887138826202386432": lambda: taiwan(3),
    "list:sfc.hk/en/alert-list/suspicious": "".join(f'<tr> <td> <a href="https://www.sfc.hk/en/alert-list/{i}">https://sfc-warned-{i}.example/</a> </td> <td>Suspicious websites</td> <td data-date="2026-12-04">4 Dec 2026</td> </tr>' for i in range(120)),
    "list:non-approved-domains": "<th>Non Approved Domains</th>" + "".join(f'<tr> <td>{i}.</td> <td> cyprus-warned-{i}.example </td> <td> 31/01/2025 </td> </tr>' for i in range(120)),
    "list:storagespoofing.nl": "storagespoofing " + "".join(f'<tr><td class="column-1">Tank {i}</td><td class="column-2">https:// tank-fake-{i} .example (abuse of Real Tank, https://real-tank-{i}.example)</td></tr>' for i in range(120)),
    "list:listado_inversion": lambda: new_excel(["Link"] + [f"https://www.chile-fake-{i}.example/ y https://chile-two-{i}.example" for i in range(120)]), "list:listado_creditos": lambda: new_excel(["Link"] + [f"chile-loan-{i}.example" for i in range(120)]),
    "list:www.fsma.be": "Title;\"Company name\";Website;\"Type of fraude\";Date\n" + "\n".join(f'"Fund {i}";"Fund {i}";"https://www.belgian-fake-{i}.example, http://second-{i}.example";x;2026' for i in range(120)),
    "list:hole.cert.pl": "\n".join(f"polish-fake-{i}.example" for i in range(200)),
    "list:ialsearch": {"response": {"docs": [{"website_s": f"https://mas-warned-{i}.example/#/x ; www.mas-second-{i}.example"} for i in range(80)]}},
    "list:fraudulent-bank-scams": {"result": {"records": [{"fraud_website_address": f"hxxps://hk-fake-{i}[.]example/login/1;hxxp://hk-two-{i}[.]example"} for i in range(80)]}},
    "list:api.fdic.gov": {"data": [{"data": {"NAME": f"Bank {i}", "WEBADDR": f"www.realbank{i}.example"}} for i in range(1200)]},
    "list:etherscan-labels": {f"0x{i:040x}": {"name": f"Binance {i}", "labels": ["binance"]} for i in range(1000, 1200)},
    "list:openphish": "\n".join(f"https://phish-{i}.example/login?x=1" for i in range(200)),
    "list:number-list.json": {"15005550006": "2026-11-30"},
    "list:MetaMask/": {"blacklist": [f"fake-wallet-{i}.example" for i in range(200)]}, "list:polkadot-js/": {"deny": [f"fake-dot-{i}.example" for i in range(200)]},
    "list:CryptoScamDB/": "".join(f"- name: old-scam-{i}.example\n  url: http://old-scam-{i}.example\n" for i in range(200)),
    "list:durablenapkin/": "# hosts\n" + "".join(f"0.0.0.0 shady-shop-{i}.example\n" for i in range(200)),
    "list:scam-database/main/blacklist/domains.json": [f"drainer-{i}.example" for i in range(200)],
    "list:scam-database/main/blacklist/address.json": ["0x00000000000000000000000000000000000bad01"],
    "list:addresses-darklist.json": [{"address": "0x00000000000000000000000000000000000bad01", "comment": "Fake giveaway", "date": "2024-01-01"}],
    "list:ofac-sanctioned": "0x8589427373D6D84E98730D7795D8f6f8731FDA16\n1P5ZEDWTKTFGxQjZphgWPQUpe554WKDfHQ\n",
    "list:tor-exit-nodes": "198.51.100.7\n", "list:output/vpn/": "192.0.2.0/24\n", "list:output/datacenter/": "198.18.0.0/15\n",
    "list:": "".join(f"known-scam-{i}.example\n" for i in range(200)),
    # round sixteen
    "https://crates.io/": (404, "", {}), "https://rubygems.org/": (404, {"error": "Not Found"}, {}), "https://registry.npmjs.org/": (200, {"objects": [], "total": 0}, {}), "https://data.vermont.gov/": (200, [], {}),
    "https://sitecheck.sucuri.net/": (200, {"site": {"input": "http://shop.example/", "final_url": "https://www.shop.example/"}, "scan": {"duration": 1}, "links": {"urls": ["/", "/about"]}}, {}),
    "https://api.dexscreener.com/": (200, {"pairs": [{"baseToken": {"address": "0x742d35Cc6634C0532925a3b844Bc454e4438f44e"}, "liquidity": {"usd": 5000000.5}, "pairCreatedAt": 1681492871000}]}, {}), "https://arquivo.pt/": (200, "", {}), "https://earthquake.usgs.gov/": (200, {"type": "FeatureCollection", "features": []}, {}),
    "list:/schwifty-": bank_codes, "list:/zipcodes-": zip_codes, "list:disposable-phone-numbers.txt": "+15005550007\n+15005550008\n",
    "list:fca-warning-list": "added,status,type,clone_of,name,site,fca_url,state\n" + "\n".join(f"2026-11-01,live,unauthorised,,Firm {i},uk-warned-{i}.example,https://www.fca.org.uk/x,page" for i in range(120)) + "\n2026-11-01,live,clone,Real Bank,Fake,hid***.example,https://www.fca.org.uk/y,page\n",
    "https://t.me/markw_rig99": (200, '<div class="tgme_page_title">x</div><meta property="og:title" content="Engr Mark W.">'
                                      '<meta property="og:description" content="Offshore engineer. God first.">'
                                      '<meta property="og:image" content="https://cdn4.telesco.pe/file/abc.jpg">', {}),
    "https://cdn4.telesco.pe/": (200, PNG, {"Content-Type": "image/png"}),
    "https://t.me/": (200, '<meta property="og:title" content="Telegram: Contact @x">', {}),
    "https://web.archive.org/cdx/": (200, [["timestamp"]], {}),
    "https://npiregistry.cms.hhs.gov/api/": (200, {"result_count": 0, "results": []}, {}),
    "https://pub.orcid.org/": (200, {"num-found": 0, "expanded-result": None}, {}),
    "https://api.brokercheck.finra.org/": (200, {"hits": {"total": 0, "hits": []}}, {}),
    "https://bit.ly/": (301, b"", {"Location": "https://www.quantum-fx-pro.com/register?ref=mark"}),
    "https://ipinfo.io/203.0.113.9": (200, {"country": "SC", "org": "AS0000 Offshore Hosting Ltd"}, {}),
    "https://ipinfo.io/": (200, {"city": "Lagos", "region": "Lagos", "country": "NG", "org": "AS29465 MTN Nigeria"}, {}),
    "https://urlscan.io/api/v1/search/": (200, {"total": 2, "results": [{"page": {"title": "Quantum FX Pro | Smart Crypto Trading"}}]}, {}),
    "https://dfpi.ca.gov/": (200, "<table><tr><th>Primary Subject</th><th>Complaint Narrative</th><th>Website</th></tr>"
                             "<tr><td>Quantum FX Pro (impersonating honest-firm.com)</td><td>They copied honest-firm.com</td><td>https://quantum-fx-pro.com/</td></tr>"
                             + "".join(f"<tr><td>x</td><td>x</td><td>scam-{i}.top</td></tr>" for i in range(60)) + "</table>", {}),
    "https://www.cftc.gov/": (200, "<table><tr><th>Date Entered</th><th>Company</th></tr>"
                              + "".join(f"<tr><td>04/25/2017</td><td>Forex Broker {i} Ltd.</td></tr>" for i in range(60)) + "<tr><td>06/12/2023</td><td>24 OptionForex, Ltd.</td></tr></table>", {}),
    "https://www.sec.gov/": (403, "denied", {}),
    "https://api.blockchair.com/": (200, {"data": {"x": {"address": {"transaction_count": 412, "received_usd": 1843200.0, "balance_usd": 12.5,
                                                                  "first_seen_receiving": "2026-06-11 09:14:02"}}}}, {}),
    "https://api.trongrid.io/": (200, {"data": [{"create_time": (NOW - 90 * 86400) * 1000, "balance": 5, "trc20": [{"TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t": "1250000000"}]}]}, {}),
}
