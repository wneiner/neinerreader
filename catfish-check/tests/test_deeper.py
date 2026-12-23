"""Tests for the third round of sources: dating profiles, safety filters, imitated brands, seized wallets, scam reports, records, copied quotes and parcels."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import app  # noqa: E402
import chat  # noqa: E402
import clues  # noqa: E402
import dashboard  # noqa: E402
import enrich  # noqa: E402
import records  # noqa: E402
import sites  # noqa: E402
from mock_services import dns_reply  # noqa: E402
from test_checks import levels, mock_net, text_of  # noqa: E402
from test_sources import ACCOUNTS, page  # noqa: E402

LONG_AGO = {"https://rdap.org/domain/": page({"events": [{"eventAction": "registration", "eventDate": "2015-01-01T00:00:00Z"}]})}


class Profiles(unittest.TestCase):
    def look(self, routes, user="markw", **case):
        with tempfile.TemporaryDirectory() as d, mock_net({"https://api.github.com/users/": (404, {}, {}), "https://www.reddit.com/user/": (404, {}, {}), **routes}):
            os.makedirs(os.path.join(d, "images"))
            return enrich.profile_checks(dict({"usernames": [user]}, **case), d), {c["name"]: c["status"] for c in enrich.CHECKS}

    def test_tinder(self):
        p = self.look(ACCOUNTS["Tinder"])[0][0]
        facts = {f["label"]: f["value"] for f in p["facts"]}
        self.assertEqual(p["age"], datetime.now().year - 1981 + ((datetime.now().month, datetime.now().day) >= (12, 26)))
        self.assertEqual((facts["Job"], facts["School"], facts["Photos"], facts["Created"][:7]), ("Welder at Rig Co", "Leeds", "1", "2019-10"))
        self.assertIn("selfie", facts["Checked by Tinder"])

    def test_other_dating_sites(self):
        p = self.look(ACCOUNTS["DateInAsia"])[0][0]
        self.assertEqual((p["age"], p["place"], p["country"]), (45, "Cebu, Philippines", "PH"))
        self.assertIn(("Married or single", "Married"), [(f["label"], f["value"]) for f in p["facts"]])
        p = self.look(ACCOUNTS["InterPals"])[0][0]
        self.assertEqual((p["age"], p["country"]), (45, "GB"))

    def test_threads_sends_everyone_to_its_login_page_when_it_has_had_enough(self):
        login = (302, "", {"Location": "https://www.threads.com/login/"})
        self.assertEqual(self.look({})[1]["Threads @markw"], "ok")
        self.assertEqual(self.look({"https://www.threads.com/@nasa": login})[1]["Threads @markw"], "error")

    def test_earlier_x_names(self):
        def names(**seen):
            found = self.look({"https://api.memory.lol/": page({"accounts": [{"id": 1, "screen_names": seen}]})})[0]
            return found[0] if found else None
        now, old = ["2024-05-05", "2026-07-15"], ["2015-01-01", "2020-02-02"]
        self.assertEqual(levels(names(kpopfan_99=old, markw=now)), ["info"])
        self.assertIn("@kpopfan_99", text_of(names(kpopfan_99=old, markw=now)))
        self.assertEqual(levels(names(a1=old, b2=old, c3=old, markw=now)), ["warn"])
        moved = names(markw=old, someone_else=now)
        self.assertIn("is now @someone_else", text_of(moved))
        self.assertEqual(levels(moved), ["info"])
        self.assertIsNone(names(markw=now))

    def test_an_age_that_does_not_fit_the_chat(self):
        profile = {"platform": "Tinder", "handle": "markw_rig99", "age": 29, "name": "", "place": "", "country": "", "facts": [], "signals": []}
        told = {"told": [{"label": "Age", "quotes": [{"text": "well I am 45 years old", "at": "", "n": 1}]}]}
        out = dashboard.cross_checks({}, {"profiles": [profile]}, told, None, [])
        self.assertIn("says 29, but in the chat they said they are 45", " ".join(s["text"] for s in out))
        self.assertEqual([s["level"] for s in out], ["warn"])
        self.assertEqual(dashboard.cross_checks({}, {"profiles": [dict(profile, handle="mark")]}, told, None, []), [])   # half the world is called that
        self.assertEqual(dashboard.cross_checks({}, {"profiles": [dict(profile, age=44)]}, told, None, []), [])


class Filters(unittest.TestCase):
    BLOCKED = {"https://doh.opendns.com/": (200, dns_reply(0, "146.112.61.108"), {}), "https://freedns.controld.com/": (200, dns_reply(0, "0.0.0.0"), {})}

    def look(self, *blocked, **more):
        routes = {**LONG_AGO, **{k: v for k, v in self.BLOCKED.items() if any(b in k for b in blocked)}, **more.pop("routes", {})}
        with mock_net(routes):
            return enrich.link_checks({"links": [more.get("link", "shop.example")]})[0], {c["name"]: c["status"] for c in enrich.CHECKS}

    def test_the_question_and_the_answer(self):
        self.assertEqual(sites.dns_question("a.example"), "AAABAAABAAAAAAAAAWEHZXhhbXBsZQAAAQAB")
        self.assertEqual(sites.dns_answer(dns_reply(0, "1.2.3.4", "5.6.7.8")), ["1.2.3.4", "5.6.7.8"])
        self.assertEqual(sites.dns_answer(dns_reply(3)), [])
        for junk in (b"", b"<html>", dns_reply(0, "1.2.3.4")[:-3], None):
            with self.assertRaises(RuntimeError):
                sites.dns_answer(junk)

    def test_one_is_a_caution_and_two_are_serious(self):
        for blocked, level, words in ((("opendns", "controld"), "bad", "2 of 5 safety filters"), (("controld",), "warn", "The safety filter of Control D"), ((), None, "")):
            r, _ = self.look(*blocked)
            hit = [s for s in r["signals"] if "safety filter" in s["text"]]
            self.assertEqual([s["level"] for s in hit], [level] if level else [])
            self.assertIn(words, text_of(r))

    def test_a_filter_that_fails_is_not_checked(self):
        r, checks = self.look("opendns", routes={"https://freedns.controld.com/": (200, b"<html>busy</html>", {})})
        self.assertEqual([checks[f"{n} safety filter shop.example"] for n in ("Cisco OpenDNS", "Control D")], ["ok", "error"])
        self.assertIn("The other 3 asked do not", text_of(r))

    def test_googles_page(self):
        for code, level in ((1, []), (2, ["bad"]), (3, ["warn"]), (6, [])):
            r, _ = self.look(routes={"https://transparencyreport.google.com/": (200, f')]}}\'\n[["sb.ssr",{code},false,"shop.example"]]', {})})
            self.assertEqual([s["level"] for s in r["signals"] if "Google" in s["text"]], level)
        self.assertEqual(self.look(routes={"https://transparencyreport.google.com/": page("<html>sorry</html>")})[1]["Google safety page shop.example"], "error")

    def test_how_well_known(self):
        self.assertIn("Number 17,667 of", str(self.look(routes={"https://tranco-list.eu/": page({"ranks": [{"date": "2026-12-22", "rank": 17667}]})})[0]["facts"]))
        self.assertIn("Not one of the million", str(self.look()[0]["facts"]))

    def test_names_that_imitate_a_brand(self):
        def says(host):
            hit = sites.imitates(host, enrich.registrable(host))
            return hit and hit["level"]
        for host in ("paypal.com.secure-login.example", "www.coinbase.com-verify.example", "c0inbase.com", "faceb00k.com"):
            self.assertEqual(says(host), "bad", host)
        for host in ("coinbase-support.com", "secure-paypal.net", "binance.top", "coinbasse.com", "usps-parcel.top", "tinder-verify.com", "binance88.com"):
            self.assertEqual(says(host), "warn", host)
        for host in ("coinbase.com", "www.paypal.com", "amazon.de", "amazon.co.uk", "google.com.br", "binance.us", "purchase.com", "steamboat.com", "ledgerwood.com", "pineapple.com", "whatsapp.net", "login.microsoftonline.com",
                     "santanderbank.com", "citicbank.cn", "dhlawson.com", "upspring.com", "shop.example"):
            self.assertIsNone(says(host), host)

    def test_exchanges(self):
        def look(host, title="", rank=None):
            r = {"facts": [], "signals": [], "rank": rank}
            with mock_net():
                sites.exchange(host, host, title, r)
            return r
        self.assertIn("lists it as the exchange Exchange 7, running since 2012", text_of(look("realexchange7.example", "Trade Bitcoin and crypto on our exchange")))
        self.assertEqual(levels(look("aurevanta.example", "Aurevanta | Crypto trading platform")), ["warn"])
        self.assertEqual(levels(look("aurevanta.example", "Aurevanta | Crypto trading platform", rank=5000)), [])   # a news site or a broker many people use
        self.assertEqual(levels(look("knitting.example", "Wool and patterns")), [])


class Wallets(unittest.TestCase):
    def look(self, address, routes=None):
        with mock_net(routes):
            return enrich.wallet_checks({"wallets": [address]})[0]

    def test_wallets_from_cases(self):
        with mock_net():
            import sources
            for key, wallet, words in (("il_mod_crypto", "TSeizedWalletNumber000000000000003", "Israel's government seized it"), ("us_fbi_lazarus_crypto", f"0x{0xfb1003:040x}", "North Korea"), ("ransomwhere", f"1Ransom{3:026d}", "(Locky)")):
                w = {"address": wallet, "signals": [], "facts": []}
                sources.in_a_case(w)
                self.assertIn(words, text_of(w), key)
                self.assertEqual(levels(w), ["bad"])
            w = {"address": "0x742d35Cc6634C0532925a3b844Bc454e4438f44e", "signals": [], "facts": []}
            sources.in_a_case(w)
            self.assertEqual(w["signals"], [])

    def test_a_list_that_cannot_be_read_is_not_checked(self):
        with mock_net({"list:ransomwhere": "<html>moved</html>"}), tempfile.TemporaryDirectory() as fresh, mock.patch.object(enrich, "CACHE", fresh):
            import sources
            w = {"address": f"0x{0xfb1003:040x}", "signals": [], "facts": []}
            with self.assertRaises(Exception):
                sources.in_a_case(w)
            self.assertEqual(levels(w), ["bad"])   # what the other lists said is kept

    def test_etherscans_marks(self):
        for n in ("2", "3"):
            self.assertIn("On the Etherscan list of scam wallets", text_of(self.look("0x00000000000000000000000000000000000eBad" + n)))

    def test_bnb_chain_and_circle(self):
        plain = "0x742d35Cc6634C0532925a3b844Bc454e4438f44e"
        self.assertNotIn("On BNB Chain", str(self.look(plain)["facts"]))
        w = self.look(plain, {"https://bsc-dataseed.binance.org/": page({"result": hex(2500 * 10**18)})})
        self.assertIn("$2,500 in USDT", str([f["value"] for f in w["facts"] if f["label"] == "On BNB Chain"]))
        blocked = self.look(plain, {"https://eth.blockscout.com/api/eth-rpc": page({"result": "0x" + "1".rjust(64, "0")})})
        self.assertIn("Circle, the company behind USDC, has blocked", text_of(blocked))


class PhoneAndEmail(unittest.TestCase):
    def phone(self, number, routes=None):
        with mock_net(routes):
            return enrich.phone_checks({"phone": number, "region": "US"})

    def email(self, address, routes=None):
        with tempfile.TemporaryDirectory() as d, mock_net({"https://www.gravatar.com/": (404, {}, {}), **LONG_AGO, **(routes or {})}):
            os.makedirs(os.path.join(d, "images"))
            return enrich.email_checks({"email": address}, d), {c["name"]: c["status"] for c in enrich.CHECKS}

    def test_a_number_sold_by_telegram(self):
        sold = page('<span class="tm-section-header-status x">Sold</span><a href="https://gram.org/address/EQAZ_x-1">w</a> Purchased on <time datetime="2022-12-13T21:57:18+00:00">')
        r = self.phone("+888 0123 4567", {"https://fragment.com/number/88801234567": sold})
        self.assertIn("isn't a country", text_of(r))
        self.assertEqual([f["value"] for f in r["facts"]], ["Sold, bought on 2022-12-13", "EQAZ_x-1"])
        with tempfile.TemporaryDirectory() as nothing:
            shown = dashboard.build_phone({"phone": "+888 0123 4567"}, nothing)
        self.assertEqual((shown["type"], shown["flags"]), ("Anonymous Telegram number", []))

    def test_complaints_from_other_countries(self):
        said = page("<title>+447700900123, +44 7700 900123 ☎ Nuisance Calls from United Kingdom (22 User Reports)</title>")
        self.assertIn("22 people reported this number on SpamCalls.net, mostly for nuisance calls", text_of(self.phone("+447700900123", {"https://spamcalls.net/": said})))
        self.assertEqual(self.phone("+447700900123")["signals"], [])
        self.phone("+447700900123", {"https://spamcalls.net/": page("<title>Just a moment</title>")})
        self.assertEqual({c["name"]: c["status"] for c in enrich.CHECKS}["SpamCalls.net"], "error")

    def test_an_address_microsoft_does_not_know(self):
        answer = lambda n, busy=0: {"https://login.microsoftonline.com/common/": page({"IfExistsResult": n, "ThrottleStatus": busy})}   # noqa: E731
        self.assertIn("no account with this address", text_of(self.email("mark.webb@outlook.com", answer(1))[0]))
        self.assertIn({"label": "Account at Microsoft", "value": "Exists"}, self.email("mark.webb@hotmail.co.uk", answer(5))[0]["facts"])
        for busy in (answer(1, 1), answer(2), answer(None)):
            out, checks = self.email("mark.webb@outlook.com", busy)
            self.assertEqual((checks["Microsoft address check"], "no account" in text_of(out)), ("error", False))
        self.assertNotIn("Microsoft address check", self.email("mark@gmail.com")[1])

    def test_throwaway_and_university_addresses(self):
        bad = {"https://open.kickbox.com/": page({"disposable": True})}
        self.assertIn("Kickbox", text_of(self.email("a@new-throwaway.example", bad)[0]))
        self.assertEqual(text_of(self.email("a@mailinator.com", bad)[0]).count("isposable"), 1)   # said once
        out = self.email("a@cs.uni7.ac.example")[0]
        self.assertIn("The address is from University 7 in the United Kingdom", text_of(out))


class Case(unittest.TestCase):
    def items(self, routes=None, flights=(), env=None, **case):
        with mock_net(routes), mock.patch.dict(os.environ, env or {}):
            out = {i["title"]: i for i in enrich.story_checks(dict({"name": "Mark Webb"}, **case), flights)["items"]}
            self.checks = {c["name"]: c["status"] for c in enrich.CHECKS}
            return out


class Story(Case):
    def feed(self, *texts):
        return {"https://www.scamhatersunited.com/": page({"feed": {"entry": [{"title": {"$t": f"Post {i}"}, "published": {"$t": "2023-10-31T00:00:00"}, "content": {"$t": t}, "link": [{"rel": "alternate", "href": f"https://x.example/{i}"}]} for i, t in enumerate(texts)]}})}

    def test_scam_haters(self):
        got = self.items(self.feed("<p>Numbers: +1 (415) 555-0132&nbsp;and more</p>", "415-555-0199"), phone="+14155550132")
        hit = got["Scamhaters United: their phone number"]
        self.assertEqual((hit["level"], len(hit["results"])), ("bad", 1))   # the second post has another number
        got = self.items(self.feed("Using the name Mark  Webb on Facebook", "Mark Webber"))["Scamhaters United: their name"]
        self.assertEqual((got["level"], len(got["results"])), ("info", 1))
        self.assertNotIn("Scamhaters United: their name", self.items(self.feed("Mark is here. Webb too")))
        self.assertNotIn("Scamhaters United: @markw", self.items(self.feed("markw"), usernames=["markw"]))   # too ordinary to search for
        self.items({"https://www.scamhatersunited.com/": page("<html>moved</html>")})
        self.assertEqual(self.checks["Scamhaters United name"], "error")

    def test_telegram_posts(self):
        row = '<p class="search-result-title"> <a href="https://t.me/warn">{}</a> </p> <p class="search-result-descr"> <a href="x"> {} </a> </p>'
        got = self.items({"https://lyzem.com/": page(row.format("Scam alerts", "avoid markw_rig99 !") + row.format("Oil", "rigs"))}, usernames=["markw_rig99"])
        self.assertEqual([r["label"] for r in got["On Telegram: @markw_rig99"]["results"]], ["Scam alerts"])
        self.items({"https://lyzem.com/": page("<html>hello</html>")}, usernames=["markw_rig99"])
        self.assertEqual(self.checks["Telegram search @markw_rig99"], "error")

    def test_flights(self):
        route = {"response": {"flightroute": {"callsign_icao": "BAW283", "airline": {"name": "British Airways"}, "origin": {"municipality": "London", "iata_code": "LHR"}, "destination": {"municipality": "Los Angeles", "iata_code": "LAX"}}}}
        got = self.items({"https://api.adsbdb.com/v0/callsign/BA283": page(route)}, [{"value": "BA283", "when": "1 Dec 2026", "n": 3}, {"value": "QQ999", "at": "", "n": 4}])
        self.assertIn("(1 Dec 2026)", got["Flight BA283"]["detail"])
        self.assertIn("(message 4)", got["Flight QQ999"]["detail"])
        self.assertIn("British Airways uses that number for London (LHR) to Los Angeles (LAX)", got["Flight BA283"]["detail"])
        self.assertEqual((got["Flight QQ999"]["status"], got["Flight QQ999"]["level"]), ("not_found", "info"))

    def test_company_registers(self):
        uk = {"items": [{"title": "RIGMORE LIMITED", "company_status": "active", "description": "0944 - Incorporated on 18 February 2015", "address": {"locality": "London"}, "links": {"self": "/company/0944"}}, {"title": "OTHER LTD"}]}
        got = self.items({"https://find-and-update.company-information.service.gov.uk/": page(uk)}, location="London, UK", employer="Rigmore")["Company register of the United Kingdom"]
        self.assertEqual([(r["label"], r["sub"]) for r in got["results"]], [("RIGMORE LIMITED", "London · since 2015")])
        au = '<tr> <td> <a href="/ABN/View?abn=80158929938"> 80 </a> <br /> <span>Active</span> </td> <td> RIGMORE PTY LTD </td> <td> Entity Name </td> <td>2010 NSW </td> </tr>'
        for place, host, answer in (("Sydney, Australia", "https://abr.business.gov.au/", au), ("Tallinn, Estonia", "https://ariregister.rik.ee/", {"data": [{"name": "Rigmore AS", "legal_address": "Harju maakond, Tallinn", "url": "https://x.example"}]}),
                                    ("Singapore", "https://data.gov.sg/", {"result": {"records": [{"entity_name": "RIGMORE PTE. LTD.", "uen_status_desc": "Registered", "uen_issue_date": "2017-01-14"}]}})):
            title = f"Company register of {place.split(', ')[-1]}"
            self.assertEqual(self.items({host: page(answer)}, location=place, employer="Rigmore")[title]["status"], "found", place)
            self.assertEqual(self.items(location=place, employer="Rigmore")[title]["status"], "not_found", place)

    def test_registers_for_one_kind_of_work(self):
        nurse = page([{"first_name": "MARK", "last_name": "WEBB", "license_status": "CURRENT (C)", "texas_license_issuance_date": "20130611"}])
        got = self.items({"https://data.texas.gov/resource/tgb2": nurse}, occupation="Nurse", location="Houston, TX")
        self.assertIn("1 licence under this name", got["Texas nurses (RN)"]["detail"])
        self.assertEqual(got["Texas nurses (RN)"]["results"][0]["sub"], "Registered nurse · Current · since 2013")
        self.assertEqual(got["Texas nurses (LVN)"]["status"], "not_found")
        ny = page([{"license_holder_name": "WEBB MARK A", "license_type": "ASSOCIATE BROKER", "business_name": "RIG REALTY", "business_city": "TROY", "license_expiration_date": "2028-02-24T00:00"}, {"license_holder_name": "WEBB MARY", "license_type": "X"}])
        got = self.items({"https://data.ny.gov/resource/yg7h": ny}, occupation="Real estate agent", location="Brooklyn, NY")["New York real-estate agents"]
        self.assertEqual([(r["label"], r["sub"]) for r in got["results"]], [("Mark A Webb", "Associate Broker at Rig Realty · Expires 2028-02-24 · Troy")])
        self.assertIn("not the people who work for them", self.items(occupation="Contractor", location="Portland, OR")["Oregon contractors"]["detail"])
        self.assertNotIn("Texas nurses (RN)", self.items(occupation="Welder", location="Houston, TX"))

    def test_only_what_is_needed_is_asked_for(self):
        import sources
        for _, what, _, columns, *_ in sources.WORK:
            self.assertFalse({"gender", "ethnicity", "race", "year_of_birth", "phone_number", "address"} & set(columns.split(",")), what)


class Records(Case):
    def test_nothing_is_searched_without_the_box(self):
        self.items()
        self.assertFalse([n for n in self.checks if "prison" in n or "Justice" in n or "court" in n])

    def test_prison(self):
        rows = [{"nameFirst": "MARK", "nameMiddle": "A", "nameLast": "WEBB", "age": "44", "faclName": "Lompoc I", "projRelDate": "12/15/2043", "actRelDate": ""}, {"nameFirst": "MARK", "nameLast": "WEBB", "age": "71", "actRelDate": "01/02/1999"},
                {"nameFirst": "MARY", "nameLast": "WEBB"}]
        got = self.items({"https://www.bop.gov/": page({"Captcha": False, "InmateLocator": rows})}, records=True)["Federal prison records"]
        self.assertEqual([r["sub"] for r in got["results"]], ["age 44 now · in Lompoc I until 12/15/2043", "age 71 now · released 01/02/1999"])
        self.assertIn("people in the US have this name", got["detail"])
        self.assertEqual(self.items(records=True)["Federal prison records"]["status"], "not_found")
        self.items({"https://www.bop.gov/": page({"Captcha": True, "InmateLocator": []})}, records=True)
        self.assertEqual(self.checks["Federal prison records"], "error")

    def test_justice_department(self):
        title = "Justice Department, romance scam cases"
        got = self.items(name="Victor Hale", records=True)[title]
        self.assertEqual((got["status"], [r["label"] for r in got["results"]]), ("found", ["Man 3 Sentenced In Romance Scam"]))
        self.assertEqual(self.items(records=True)[title]["status"], "not_found")

    def test_federal_courts_need_a_key(self):
        case = page({"count": 1, "results": [{"caseName": "Rig Co v. Webb", "court": "District Court, S.D. Texas", "dateFiled": "2019-03-04", "docket_absolute_url": "/docket/1/x/"}]})
        self.items(records=True)
        self.assertNotIn("Federal court cases", self.checks)
        got = self.items({"https://www.courtlistener.com/": case}, env={"COURTLISTENER_KEY": "k"}, records=True)["Federal court cases"]
        self.assertEqual(got["results"][0]["sub"], "District Court, S.D. Texas · 2019-03-04")
        self.items({"https://www.courtlistener.com/": (401, {"detail": "no"}, {})}, env={"COURTLISTENER_KEY": "k"}, records=True)
        self.assertEqual(self.checks["Federal court cases"], "error")

    def test_a_record_never_counts_against_them(self):
        rows = page({"Captcha": False, "InmateLocator": [{"nameFirst": "VICTOR", "nameLast": "HALE", "age": "44"}]})
        got = self.items({"https://www.bop.gov/": rows}, name="Victor Hale", env={"COURTLISTENER_KEY": "k"}, records=True)
        self.assertEqual({i["level"] for t, i in got.items() if "Federal" in t or "Justice" in t}, {"info"})
        for n in (records.worth("Mark", "Webb"), records.worth("Zbigniew", "Xqzv")):
            self.assertRegex(n, "Compare|unless")


class ChatClues(unittest.TestCase):
    def signals(self, *texts):
        rows = "\n".join(f"2026-12-0{i % 9 + 1} 10:00 Mark: {t}" for i, t in enumerate(texts))
        out, _ = chat.analyse(chat.parse_text("2026-12-01 09:00 Me: hello there\n" + rows), {"chat_them": "Mark"})
        return out

    def test_parcel_numbers(self):
        for number, who, fits in (("1Z999AA10123456784", "UPS", True), ("1Z999AA10123456785", "UPS", False), ("RR123456785GB", "the post office of the United Kingdom", True), ("RR123456784NG", "the post office of Nigeria", False),
                                  ("9400 1000 0000 0000 0000 00", "the US Postal Service", None)):
            got = clues.tracking("your code " + number)
            self.assertEqual((len(got), got[0][1]), (1, who), number)
            if fits is not None:
                self.assertEqual(got[0][2], fits, number)
        self.assertEqual(clues.tracking("call 415 555 0132 or 12345678901234567890"), [])
        said = text_of(self.signals("I sent you a parcel, the tracking number is 1Z999AA10123456785 my love"))
        self.assertIn("can't be real", said)
        self.assertNotIn("parcel number", text_of(self.signals("my code is 1Z999AA10123456785")))   # nothing about a parcel

    def test_copied_quotes(self):
        one = "I love you not because of who you are, but because of who I am when I am with you."
        two = "If I had a flower for every time I thought of you, I could walk through my garden forever"
        three = "The best and most beautiful things in the world cannot be seen or even touched. They must be felt with the heart"
        self.assertIn("is from Roy Croft", text_of(self.signals(one)))
        self.assertEqual([s["level"] for s in self.signals(one)["signals"] if "quote" in s["text"]], ["info"])
        self.assertEqual([s["level"] for s in self.signals(one, two, three)["signals"] if "quote" in s["text"]], ["warn"])
        self.assertNotIn("quote", text_of(self.signals(three + " (Helen Keller)")))   # they said whose it is
        self.assertNotIn("quote", text_of(self.signals("I went to the shop and bought some bread and then I came home again")))

    def test_flight_numbers(self):
        got = self.signals("My flight is BA 283 tomorrow", "flight UA0123 at 10 PM 30", "I weigh 80 KG 12", "BA 283 is nice")["flights"]
        self.assertEqual([f["value"] for f in got], ["BA283", "UA123"])

    def test_photo_from_x(self):
        self.assertEqual(f"{clues.x_photo('BhxWutnCEAAtEQ6'):%Y-%m-%d %H:%M}", "2014-03-03 03:06")
        self.assertIn("put there on 2014-03-03", clues.photo_file("BhxWutnCEAAtEQ6.jpg", {})[0][0]["text"])
        for name in ("screenshotabcde", "GXyzabcdefghijk", "IMG_20260101_12", "123456789012345"):
            self.assertIsNone(clues.x_photo(name), name)

    def test_whose_camera(self):
        self.assertIn("The camera is set up for Emeka Obi, not Mark Webb", clues.owner({"OwnerName": "Emeka Obi"}, "Mark Webb")["text"])
        self.assertIn("property of Jane Miller", clues.owner({"Copyright": "(c) 2019 Jane Miller Photography. All rights reserved."}, "Mark Webb")["text"])
        self.assertIsNone(clues.owner({"OwnerName": "Mark Webb"}, "Mark Webb"))
        self.assertIsNone(clues.owner({"Artist": "Picasa", "Copyright": "2019"}, "Mark Webb"))


class Invites(unittest.TestCase):
    def look(self, link, routes=None, **case):
        with mock_net({**LONG_AGO, **(routes or {})}):
            return enrich.link_checks(dict({"links": [link]}, **case))[0]

    def test_monzo(self):
        shown = page('<meta property="og:title" content="Pay Tom"/><h1><span>Tom Mannall</span></h1><p>@<!-- -->tom</p>')
        self.assertIn("belongs to Tom Mannall, not Mark Webb", text_of(self.look("monzo.me/tom", {"https://monzo.me/": shown}, name="Mark Webb")))
        self.assertIn("no Monzo page", text_of(self.look("https://monzo.me/tom")))

    def test_groups_in_other_apps(self):
        for link, host, what in (("https://chats.viber.com/fxgroup", "https://chats.viber.com/", "Viber group"), ("https://open.kakao.com/o/gAbC", "https://open.kakao.com/", "KakaoTalk chat"), ("https://line.me/ti/g2/AbC", "https://line.me/", "LINE group")):
            r = self.look(link, {host: page('<meta property="og:title" content="USDT Trading VIP">')})
            self.assertIn({"label": what, "value": "USDT Trading VIP"}, r["facts"])
            self.assertIn("about trading, crypto or investing", text_of(r))
            self.assertIn("closed, or its name isn't shown", text_of(self.look(link)), what)

    def test_a_regulator_listed_one_page_on_a_site_everyone_uses(self):
        for rank, level in ((900, "warn"), (400_000, "bad"), (None, "bad")):
            r = self.look("swiss-warned-3.example", {"https://tranco-list.eu/": page({"ranks": [{"rank": rank}] if rank else []})})
            self.assertEqual([s["level"] for s in r["signals"] if "warning list" in s["text"]], [level], rank)

    def test_new_official_lists(self):
        self.assertIn("(FINMA)", text_of(self.look("swiss-warned-3.example")))
        malay = self.look("https://www.malay-warned-3.example/x")
        self.assertIn("(SC), as not licensed there", text_of(malay))
        self.assertNotIn("bad", levels(malay))   # Plus500 and others that are licensed elsewhere are on that one


class Options(unittest.TestCase):
    def test_records_is_an_option_everywhere(self):
        script = os.path.join(os.path.dirname(HERE), "catfish-check.sh")
        self.assertIn("--records", subprocess.run([script, "run", "--help"], capture_output=True, text=True).stdout)
        self.assertEqual(app.SWITCHES["records"], "--records")
        with open(os.path.join(os.path.dirname(HERE), "app_template.html"), encoding="utf-8") as f:
            self.assertIn('id="records"', f.read())

    def test_the_quote_file_holds_no_quotes(self):
        with open(os.path.join(os.path.dirname(HERE), "quotes.txt"), encoding="ascii") as f:
            lines = [l for l in f.read().split("\n") if l and not l.startswith("# ")]
        self.assertGreater(len(lines), 10000)
        self.assertTrue(all(len(p) in (7, 14) for l in lines for p in l.split("|", 1)[1].split(" ")))


if __name__ == "__main__":
    unittest.main()
