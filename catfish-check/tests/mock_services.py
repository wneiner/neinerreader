"""Canned responses in each service's documented format, for tests and demo builds.

install(enrich) replaces enrich.http and enrich.fetch_list so no test touches the network. A key that starts with "list:" stands for
one of the lists that are kept on this computer.
"""

import json
import time

NOW = int(time.time())


def install(enrich, overrides=None):
    routes = {**ROUTES, **(overrides or {})}
    order = sorted(routes, key=len, reverse=True)   # the most exact address wins
    pages, lists = {k: routes[k] for k in order if not k.startswith("list:")}, {k[5:]: routes[k] for k in order if k.startswith("list:")}

    def fake_http(url, headers=None, timeout=12, as_json=True, method="GET", follow=True, raw=False):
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
                return body if isinstance(body, bytes) else body.encode() if isinstance(body, str) else json.dumps(body).encode()
        raise OSError("unmocked list: " + url)

    enrich.http = fake_http
    enrich.fetch_list = fake_list
    enrich.OFFLINE = False
    enrich.CHECKS.clear()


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
    "https://api.gleif.org/": (200, {"data": []}, {}),
    "https://nominatim.openstreetmap.org/": (200, {"address": {"city": "Malmo", "country": "Sweden", "country_code": "se"}}, {}),
    "list:number-list.json": {"15005550006": "2026-11-30"},
    "list:MetaMask/": {"blacklist": [f"fake-wallet-{i}.example" for i in range(200)]}, "list:polkadot-js/": {"deny": [f"fake-dot-{i}.example" for i in range(200)]},
    "list:CryptoScamDB/": "".join(f"- name: old-scam-{i}.example\n  url: http://old-scam-{i}.example\n" for i in range(200)),
    "list:durablenapkin/": "# hosts\n" + "".join(f"0.0.0.0 shady-shop-{i}.example\n" for i in range(200)),
    "list:scam-database/main/blacklist/domains.json": [f"drainer-{i}.example" for i in range(200)],
    "list:scam-database/main/blacklist/address.json": ["0x00000000000000000000000000000000000bad01"],
    "list:addresses-darklist.json": [{"address": "0x00000000000000000000000000000000000bad01", "comment": "Fake giveaway", "date": "2024-01-01"}],
    "list:ofac-sanctioned": "0x8589427373D6D84E98730D7795D8f6f8731FDA16\n1P5ZEDWTKTFGxQjZphgWPQUpe554WKDfHQ\n",
    "list:tor-exit-nodes": "198.51.100.7\n", "list:output/vpn/": "192.0.2.0/24\n", "list:output/datacenter/": "198.18.0.0/15\n",
    "list:wmn-data.json": {"sites": []},
    "list:": "".join(f"known-scam-{i}.example\n" for i in range(200)),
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
