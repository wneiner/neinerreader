"""Canned responses in each service's documented format, for tests and demo builds.

install(enrich) replaces enrich.http so no test touches the network.
"""

import json
import time

NOW = int(time.time())


def install(enrich, overrides=None):
    routes = dict(ROUTES)
    routes.update(overrides or {})

    def fake_http(url, headers=None, timeout=12, as_json=True, method="GET", follow=True, raw=False):
        for prefix, (status, body, hdrs) in routes.items():
            if url.startswith(prefix):
                if raw:
                    return status, body if isinstance(body, bytes) else json.dumps(body).encode(), hdrs
                if as_json:
                    return status, body if not isinstance(body, (bytes, str)) else None, hdrs
                return status, body.decode() if isinstance(body, bytes) else body if isinstance(body, str) else json.dumps(body), hdrs
        raise OSError("unmocked URL: " + url)

    enrich.http = fake_http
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
    "https://dns.google/resolve?name=some-company.co.th&type=MX": (200, {"Answer": [{"data": "10 mx.some-company.co.th."}]}, {}),
    "https://api.stopforumspam.org/": (200, {"success": 1, "email": {"appears": 1, "frequency": 12, "lastseen": "2026-10-02 11:20:11"}}, {}),
    "https://api.github.com/users/mark.w.drilling": (404, {"message": "Not Found"}, {}),
    "https://api.github.com/users/": (200, {"html_url": "https://github.com/markw_rig99", "name": "Emeka Obi", "location": "Lagos, Nigeria",
                                            "created_at": time.strftime("%Y-%m-%dT00:00:00Z", time.gmtime(NOW - 30 * 86400)),
                                            "public_repos": 0, "followers": 1, "avatar_url": "https://avatars.githubusercontent.com/u/1"}, {}),
    "https://avatars.githubusercontent.com/": (200, PNG, {"Content-Type": "image/png"}),
    "https://www.reddit.com/user/": (200, {"data": {"created_utc": NOW - 45 * 86400, "total_karma": 3}}, {}),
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
