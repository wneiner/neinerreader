"""Court and prison records under the name they gave. Only with --records, because a name is all there is to go by.

A fake profile often has an invented or a borrowed name, so whoever turns up here may be an innocent stranger. Nothing here counts as a red flag. Each
result says how many people share the name and what to compare.
"""

import json
import os
import re
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

import clues
from common import fold, forms, names_match, plural, registry_spelling, us_state
from sources import day, got, kept, plain

E = None   # enrich.py puts itself here
PRESS = "https://www.justice.gov/api/v1/press_releases.json?pagesize=50&fields=title,date,url,body&parameters%5Btitle%5D="


def worth(first, last):
    n = clues.how_common(first, last)
    if n is None:
        return "Compare the age and the place before you believe it is them. "
    if n < 5:
        return "Few people in the US have this name. Still compare the age and the place. "
    return f"About {round(n, -2) if n >= 1000 else round(n, -1) if n >= 100 else n:,} people in the US have this name, so it is probably somebody else unless the age and the place fit. "


def prison(first, last, item):
    """Everyone who has been in a US federal prison since 1982. State and county jails aren't in it."""
    listed = []
    for called in forms(first):
        d = got("https://www.bop.gov/PublicInfo/execute/inmateloc?" + urllib.parse.urlencode({"todo": "query", "output": "json", "nameFirst": called, "nameLast": last}))
        if not isinstance((d or {}).get("InmateLocator"), list) or (d.get("Captcha") and not d["InmateLocator"]):
            raise RuntimeError("the service didn't give an answer")
        listed += d["InmateLocator"]
    rows = [r for r in listed if names_match(f"{r.get('nameFirst')} {r.get('nameLast')}", f"{first} {last}") is True]
    page = "https://www.bop.gov/inmateloc/"
    if not rows:
        item("Federal prison records", "not_found", f"Nobody called \"{first} {last}\" has been in a US federal prison since 1982. State prisons and county jails keep their own lists.", links=[{"label": "Search yourself", "url": page}])
        return

    def about(r):
        out = str(r.get("actRelDate") or "").strip()
        where = str(r.get("faclName") or "").strip()
        until = str(r.get("projRelDate") or "").strip()
        return " · ".join(x for x in (f"age {r['age']} now" if str(r.get("age") or "").isdigit() else "", f"released {out}" if out else ("being moved" if where.upper() == "IN TRANSIT" else f"in {where}") + (f" until {until}" if re.search(r"\d", until) else "") if where else "") if x)
    rows.sort(key=lambda r: bool(str(r.get("actRelDate") or "").strip()))
    item("Federal prison records", "found", f"{plural(len(rows), 'person', 'people')} with this name {'is' if len(rows) == 1 else 'are'} or {'was' if len(rows) == 1 else 'were'} in a US federal prison. {worth(first, last)}{E.THIRD_PARTY}.",
         [{"label": " ".join(str(r[k]) for k in ("nameFirst", "nameMiddle", "nameLast") if r.get(k)).title(), "sub": about(r), "url": page} for r in rows[:8]], badge="Same name")


def texas(first, last, item):
    """Who is in a Texas state prison now. Race and sex are in the answer too, and aren't used."""
    form = {"page": "index", "lastName": last, "firstName": forms(first)[-1], "tdcj": "", "sid": "", "gender": "ALL", "race": "ALL", "btnSearch": "Search"}
    status, page, _ = E.look("https://inmate.tdcj.texas.gov/InmateSearch/search.action", headers={"Content-Type": "application/x-www-form-urlencoded"}, as_json=False, method="POST", data=urllib.parse.urlencode(form), timeout=25)
    links = [{"label": "Search yourself", "url": "https://inmate.tdcj.texas.gov/InmateSearch/start"}]
    if status != 200 or not re.search(r"tdcj_table|(?i:no matches found|no (?:offender|inmate|record))", str(page)):
        raise RuntimeError(f"HTTP {status}" if status != 200 else "the page has a new layout")
    rows = []
    for row in re.findall(r"(?s)<tr\b.*?</tr>", page):
        cells = [plain(c) for c in re.findall(r"(?s)<t[dh]\b.*?</t[dh]>", row)]
        if len(cells) >= 7 and "," in cells[0] and names_match(" ".join(reversed(cells[0].split(",", 1))), f"{first} {last}") is True:
            rows.append({"label": " ".join(x.strip() for x in reversed(cells[0].split(",", 1))).title(), "sub": " · ".join(x for x in (f"age {cells[6]}" if cells[6].isdigit() else "", f"in {cells[5].title()}" if cells[5] else "", f"until {cells[4]}" if re.match(r"\d{4}-", cells[4]) else "") if x), "url": links[0]["url"]})
    if rows:
        item("Texas prison records", "found", f"{plural(len(rows), 'person', 'people')} with this name {'is' if len(rows) == 1 else 'are'} in a Texas state prison now. {worth(first, last)}{E.THIRD_PARTY}.", rows[:8], badge="Same name")
    else:
        item("Texas prison records", "not_found", f"Nobody called \"{first} {last}\" is in a Texas state prison now. County jails and people who were released aren't in it.", links=links)


def announcements():
    """[title, date, address, text] of every Justice Department announcement about romance scams and money mules. Fetched once a week, so nobody is told a name."""
    def page(word, n):
        return PRESS + urllib.parse.quote(word) + f"&page={n}"

    def tidy(body):
        first = json.loads(body)
        more = [page("romance", n) for n in range(1, min(12, -(-int(first["metadata"]["resultset"]["count"]) // 50)))] + [page("money mule", 0), page("money mule", 1)]
        with ThreadPoolExecutor(max_workers=4) as pool:
            found = first["results"] + [r for got_ in pool.map(lambda u: json.loads(E.fetch_list(u)), more) for r in got_["results"]]
        rows = {r["url"]: [plain(r.get("title")), r.get("date"), r["url"], plain(r.get("body"))] for r in found if isinstance(r, dict) and r.get("url")}
        if len(rows) < 50:
            raise RuntimeError("the list has a new layout, so it wasn't used")
        return json.dumps(list(rows.values()))
    with open(kept("justice.json", page("romance", 0), tidy), encoding="utf-8") as f:
        return json.load(f)


def press(first, last, case, item):
    """Who was charged with romance scams, and sometimes which names they used."""
    releases = announcements()
    asks = [("the name", rf"\b{re.escape(first)}\s+(?:[A-Z][\w.]*\s+)?{re.escape(last)}\b")] + ([("their email address", re.escape(case["email"]))] if case.get("email") else [])
    found = [(title, day(on), url, what) for title, on, url, text in releases for what in [next((w for w, rx in asks if re.search(rx, fold(f"{title} {text}"), re.I)), "")] if what]
    if found:
        item("Justice Department, romance scam cases", "found", f"{plural(len(found), 'announcement')} about romance scams or money mules {'has' if len(found) == 1 else 'have'} {found[0][3]} in {'it' if len(found) == 1 else 'them'}. "
             f"That can be the person charged, a victim, an official or the name on the fake profile, so read it. {worth(first, last)}",
             [{"label": t[:140], "sub": E.iso_day(on) if on else "", "url": u if u.startswith("http") else "https://www.justice.gov/news"} for t, on, u, _ in found[:5]], badge="Same name")
    else:
        item("Justice Department, romance scam cases", "not_found", f"The name isn't in any of {plural(len(releases), 'announcement')} about romance scams and money mules.")


def court(first, last, item):
    """Federal court cases with a party of this name, from the free archive CourtListener. Needs a free account there."""
    q = urllib.parse.quote(f'party_name:"{first} {last}"')
    status, d, _ = E.look(f"https://www.courtlistener.com/api/rest/v4/search/?type=r&q={q}&order_by=dateFiled+desc", headers={"Authorization": "Token " + os.environ["COURTLISTENER_KEY"]}, timeout=25)
    if status == 401 or status == 403:
        raise RuntimeError("CourtListener refused the key")
    if status != 200 or not isinstance((d or {}).get("results"), list):
        raise RuntimeError(f"HTTP {status}")
    rows, page = d["results"], "https://www.courtlistener.com/?type=r&q=" + q
    if rows:
        item("Federal court cases", "found", f"{plural(int(d.get('count') or len(rows)), 'case')} with someone of this name in it. Most court cases are about money, divorce or work, not crime. {worth(first, last)}{E.THIRD_PARTY}.",
             [{"label": plain(r.get("caseName")) or "Case without a name", "sub": " · ".join(str(x) for x in (r.get("court"), str(r.get("dateFiled") or "")[:10], r.get("suitNature") or r.get("cause")) if x), "url": "https://www.courtlistener.com" + str(r.get("docket_absolute_url") or "")} for r in rows[:6]],
             links=[{"label": "All of them", "url": page}], badge="Same name")
    else:
        item("Federal court cases", "not_found", f"No federal case in the archive with \"{first} {last}\" in it. It doesn't have every case, and state courts keep their own.", links=[{"label": "Search yourself", "url": page}])


def jobs(case, first, last, item):
    if not (case.get("records") and first and last):
        return []
    shown, first, last = f"{first} {last}", registry_spelling(first), registry_spelling(last)   # these lists only take plain letters, like JOSE GARCIA
    if not (first and last):
        item("Court and prison records", "manual", f"They only hold names in Latin letters, so \"{shown}\" couldn't be looked up. Ask how they spell it, and add that as their name.", links=[{"label": "Search the federal list yourself", "url": "https://www.bop.gov/inmateloc/"}])
        return []
    out = [("Federal prison records", lambda: prison(first, last, item)), ("Justice Department cases", lambda: press(first, last, case, item))]
    if us_state(case.get("location", "")) == "TX":
        out.append(("Texas prison records", lambda: texas(first, last, item)))
    if os.environ.get("COURTLISTENER_KEY"):
        out.append(("Federal court cases", lambda: court(first, last, item)))
    return out
