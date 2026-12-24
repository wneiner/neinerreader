"""Tests for the sixteenth round: more registers of people at work, firms by owner, bank codes, ZIP codes, freight and ship numbers, earthquakes, Sucuri, DexScreener and a second web archive."""

import json
import os
import re
import sys
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import clues  # noqa: E402
import common  # noqa: E402
import enrich  # noqa: E402
import sources  # noqa: E402
import traces  # noqa: E402
from test_checks import levels, mock_net, text_of  # noqa: E402
from test_sources import ACCOUNTS, page  # noqa: E402

COIN = "0x742d35Cc6634C0532925a3b844Bc454e4438f44e"


class Registers(unittest.TestCase):
    def look(self, routes=None, name="Mark Webb", **case):
        with mock_net(routes):
            return {i["title"]: i for i in enrich.story_checks({"name": name, **case})["items"]}, {c["name"]: c["status"] for c in enrich.CHECKS}

    # what each table answers about somebody called Mark Webb, in the words of that table
    ROWS = {
        "rwbv-mz6z": ("notary public", "Buffalo, NY", {"commission_holder_name": "MARK A WEBB", "commissioned_county": "Erie", "term_expiration_date": "2030-07-25T00:00:00.000"}, "Notary · Expires 2030-07-25 · Erie"),
        "bu6a-ty84": ("crane operator", "Buffalo, NY", {"first_name": "MARK", "last_name": "WEBB", "class": "Class B", "certificate_status": "Active"}, "Crane operator, Class B · Active"),
        "65tz-hymq": ("blaster in a quarry", "Buffalo, NY", {"first_name": "MARK", "last_name": "WEBB", "class": "Class A", "certificate_status": "Active"}, "Blaster, Class A · Active"),
        "83wd-skw3": ("pyrotechnician", "Buffalo, NY", {"first_name": "Mark", "last_name": "Webb", "class": "Class B", "license_status": "Active"}, "Pyrotechnician, Class B · Active"),
        "cxfs-ya8e": ("elevator mechanic", "Buffalo, NY", {"first_name": "Mark", "last_name": "Webb", "license_type": "Elevator Mechanic License (SH132)", "license_status": "Active"}, "Elevator Mechanic · Active"),
        "95bk-87hc": ("asbestos removal", "Buffalo, NY", {"first_name": "MARK", "last_name": "WEBB", "endorsement_type": "Asbestos Endorsement - Supervisor", "certificate_status": "Active"}, "Asbestos Endorsement - Supervisor · Active"),
        "h6jr-vxqt": ("mold remediation", "Buffalo, NY", {"first_name": "Mark", "last_name": "WEBB", "license_type": "Mold Assessor License", "license_status": "Active"}, "Mold Assessor · Active"),
        "r9fr-48vu": ("home inspector", "Buffalo, NY", {"first_name": "MARK", "last_name": "WEBB", "hi_business_name": "WEBB LLC", "business_city": "LOWVILLE", "current_expire_date": "2028-10-06T00:00:00.000", "original_issue_date": "2006-05-01"}, "Home inspector, Webb LLC · Expires 2028-10-06 · Lowville · since 2006"),
        "3nr4-s9yt": ("real estate appraiser", "Buffalo, NY", {"applicant_name": "WEBB MARK A", "license_type": "CERTIFIED GENERAL REAL ESTATE APPRAISER", "business_city": "NEW YORK", "exp_date": "2027-11-18", "org_date": "1991-11-18"}, "Certified General Real Estate Appraiser · Expires 2027-11-18 · New York · since 1991"),
        "q9d5-zxbn": ("fishing guide", "Buffalo, NY", {"last_name": "Webb, Jr.", "name": "Mark", "activity_type_desc": "Fishing", "city": "Inlet", "expiration_date": "2027-05-13"}, "Guide, Fishing · Expires 2027-05-13 · Inlet"),
        "cz9u-yj7m": ("jockey", "Buffalo, NY", {"name": "MARK J. WEBB", "occupation": "JOCKEY", "eligibility": "ABLE TO PARTICIPATE"}, "Jockey · Able to participate"),
        "gmd3-bnrd": ("notary", "Houston, TX", {"first_name": "Mark", "last_name": "Webb", "expire_date": "09/23/2030"}, "Notary · Expires 09/23/2030"),
        "pkr9-9isv": ("home inspector", "Houston, TX", {"first_name": "MARK", "last_name": "WEBB", "license_type": "Professional", "status": "Active", "county": "HARRIS", "original_license_date": "2019-12-23"}, "Professional inspector · Active · Harris · since 2019"),
        "2bw4-yv8x": ("racehorse owner", "Houston, TX", {"first_name": "MARK", "last_name": "WEBB", "badge_desc": "1 - OWNER", "status_code": "ACTV"}, "Owner · Active"),
        "k4uv-yvnk": ("notary", "Denver, CO", {"firstname": "MARK", "lastname": "WEBB", "commissionexpire": "2029-06-10"}, "Notary · Expires 2029-06-10"),
        "q8dr-mj6p": ("notary", "Dover, DE", {"full_name": "Mark Alan Webb", "expiration": "2028-07-10", "city": "Newark"}, "Notary · Expires 2028-07-10 · Newark"),
        "ngcw-h7p4": ("EMT", "Dover, DE", {"first_name": "Mark", "last_name": "Webb", "emt": "Yes", "emt_status": "Active", "emr": "No"}, "Emergency medical technician · Active"),
        "vhbr-cuaq": ("electrician", "Portland, OR", {"full_name": "MARK A WEBB", "lictype": "J-General Journeyman", "city": "KELSO", "lic_status": "Active"}, "General Journeyman · Active · Kelso"),
        "j2pk-zk6z": ("notary", "Portland, OR", {"first_name": "MARK", "last_name": "WEBB", "city": "PORTLAND", "effective_date": "2022-12-29", "expiration_date": "2026-12-28"}, "Notary · Expires 2026-12-28 · Portland · since 2022"),
        "cy8e-89cz": ("plumber", "Burlington, VT", {"first_name": "MARK R.", "last_name": "WEBB", "type_desc": "Plumber", "level_desc": "Master", "city": "ESSEX", "license_exp_date": "2029-01-31"}, "Plumber, Master · Expires 2029-01-31 · Essex"),
    }

    def test_every_new_register_is_read(self):
        new = {re.search(r"/([a-z0-9]{4}-[a-z0-9]{4})\.json", w[2]).group(1): w for w in sources.WORK if re.search(r"/([a-z0-9]{4}-[a-z0-9]{4})\.json", w[2]).group(1) in self.ROWS}
        self.assertEqual(set(new), set(self.ROWS))
        for key, (job, place, row, shows) in self.ROWS.items():
            what, url = new[key][1:3]
            found = self.look({url: page([row, {k: "Somebody Else" for k in row}])}, occupation=job, location=place)[0][what]
            self.assertEqual((found["status"], [r["sub"] for r in found["results"]]), ("found", [shows]), what)
            self.assertIn("Don't contact them", found["detail"])
            none, checks = self.look({url: page([])}, occupation=job, location=place)
            self.assertEqual((none[what]["status"], none[what]["level"]), ("not_found", "info"), what)
            self.assertTrue(none[what]["links"][0]["url"].startswith("https://"), what)
            self.assertNotIn(what, self.look({url: (503, None, {})}, occupation=job, location=place)[0])   # no answer is no finding
            self.assertEqual(self.look({url: (503, None, {})}, occupation=job, location=place)[1]["Licence register " + what], "error")
            self.assertNotIn(what, self.look({url: page([row])}, occupation=job, location="Miami, FL")[0])

    def test_only_for_that_job(self):
        for job in ("nurse", "tour guide", "teacher", "horse lover and nurse", "bartender"):
            self.assertEqual([t for t in self.look(occupation=job, location="Buffalo, NY")[0] if any(w in t for w in ("notar", "crane", "guides", "racing", "blast"))], [], job)

    def test_home_addresses_are_not_asked_for(self):
        asked = " ".join(w[3] for w in sources.WORK) + " ".join(o[1] for o in sources.OWNERS.values())
        self.assertNotRegex(asked, r"address|street|zip|phone|email|birth|gender|race")

    def test_firms_in_their_name(self):
        firms = {"https://data.ny.gov/resource/n9v6-gdp6.json": page([{"chairman_name": "MARK A WEBB", "current_entity_name": "WEBB'S OFFSHORE LLC", "location_city": "BALDWIN", "initial_dos_filing_date": "1990-09-18"},
                                                                      {"chairman_name": "MARK A WEBB", "current_entity_name": "WEBB'S OFFSHORE LLC", "location_city": "BALDWIN", "initial_dos_filing_date": "1990-09-18"}, {"chairman_name": "MARKUS WEBBER", "current_entity_name": "OTHER INC."}])}
        found = self.look(firms, occupation="business owner", location="Buffalo, NY", employer="Webb's Offshore")[0]["Firms in their name, New York"]
        self.assertEqual([(r["label"], r["sub"]) for r in found["results"]], [("Webb's Offshore LLC", "Mark A Webb · Baldwin · since 1990")])
        self.assertIn("One of them is the employer they gave, which fits", found["detail"])
        self.assertIn("isn't among them", self.look(firms, occupation="business owner", location="Buffalo, NY", employer="Exxon Mobil")[0]["Firms in their name, New York"]["detail"])
        self.assertEqual(self.look(occupation="entrepreneur", location="Portland, OR")[0]["Firms in their name, Oregon"]["status"], "not_found")
        self.assertNotIn("Firms in their name, New York", self.look(firms, occupation="nurse", location="Buffalo, NY")[0])
        colorado = {"https://data.colorado.gov/resource/4ykn-tg5h.json": page([{"agentfirstname": "Mark", "agentlastname": "Webb", "entityname": "BARLA CORPORATION, Delinquent July 1, 2005", "entitystatus": "Delinquent", "entityformdate": "1978-05-01"}])}
        self.assertEqual(self.look(colorado, occupation="contractor", location="Denver, CO")[0]["Firms in their name, Colorado"]["results"][0]["label"], "Barla Corporation")

    def test_a_company_in_oregon_is_counted_once(self):
        rows = [{"business_name": "POWELL'S BOOKS, INC.", "entity_type": "DOMESTIC BUSINESS CORPORATION", "registry_date": "1981-08-05", "associated_name_type": t} for t in ("REGISTERED AGENT", "MAILING ADDRESS")]
        found = self.look({"https://data.oregon.gov/resource/tckn-sxa6.json": page(rows)}, occupation="clerk", location="Portland, OR", employer="Powell's Books")[0]["Their employer"]
        self.assertEqual((found["status"], len(found["results"])), ("found", 1))

    def test_model_agencies(self):
        real = {"https://data.ny.gov/resource/hder-iq9y.json": page([{"business_name": "Ford Models, Inc.", "dba": "Ford Models", "city": "NEW YORK", "status": "Active"}])}
        found = self.look(real, occupation="model scout", location="New York, NY", employer="Ford Models")[0]["New York model agencies"]
        self.assertEqual((found["status"], found["results"][0]["sub"]), ("found", "Ford Models, Inc. · New York · Active"))
        made_up = self.look(occupation="agent", location="New York, NY", employer="Starlight Modeling Agency")[0]["New York model agencies"]
        self.assertEqual((made_up["status"], made_up["level"]), ("not_found", "warn"))
        for job, place, firm in (("model scout", "Houston, TX", "Ford Models"), ("nurse", "New York, NY", "Mount Sinai"), ("model scout", "New York, NY", "")):
            self.assertNotIn("New York model agencies", self.look(occupation=job, location=place, employer=firm)[0])


class Money(unittest.TestCase):
    def iban(self, number, routes=None):
        asked = []
        with mock_net(routes):
            http = enrich.http
            enrich.http = lambda url, *a, **k: asked.append(url) or http(url, *a, **k)
            r = {"iban": number, "signals": [], "facts": []}
            enrich.check("Bank of " + number[:4], traces.bank, r)
            return r, asked, enrich.CHECKS[-1]["status"]

    def test_banks_without_asking_anyone(self):
        for number, name in (("PL61 1090 1014 0000 0712 1981 2874", "Bank of Testing"), ("DE89 3704 0044 0532 0130 00", "Commerzbank"), ("UA21 3000 1200 0002 6007 2335 6600 1", "Old Bank (closed)")):
            r, asked, _ = self.iban(number)
            self.assertEqual((r["bank"], asked), (name, []))
        self.assertIn("online in minutes", text_of(self.iban("LT12 3250 0111 0100 1000")[0]))
        self.assertEqual(self.iban("GB29 NWBK 6016 1331 9268 19")[0]["bank"], "NatWest")

    def test_when_the_list_is_missing_or_does_not_know(self):
        gone = {"list:/schwifty-": OSError("gone")}
        self.assertEqual(self.iban("DE89 3704 0044 0532 0130 00", gone)[0]["bank"], "Commerzbank")   # asks openIBAN then
        r, _, status = self.iban("PL61 1090 1014 0000 0712 1981 2874", gone)
        self.assertEqual((r["signals"], status), ([], "error"))
        r, asked, status = self.iban("PL61 9999 9999 0000 0712 1981 2874")
        self.assertEqual((r["signals"], asked, status), ([], [], "ok"))

    def coin(self, pairs, address=COIN):
        with mock_net({"https://api.gopluslabs.io/api/v1/token_security/1?": page({"code": 1, "result": {address.lower(): {"token_symbol": "MOON", "token_name": "Moon", "holder_count": "5000"}}}), "https://api.dexscreener.com/": page(pairs)}):
            return enrich.wallet_checks({"wallets": [address]})[0], {c["name"]: c["status"] for c in enrich.CHECKS}

    def test_the_market_of_a_coin(self):
        now = datetime.now().timestamp() * 1000
        pair = lambda usd, days, address=COIN: {"baseToken": {"address": address}, "liquidity": {"usd": usd}, "pairCreatedAt": now - days * 86400000}   # noqa: E731
        w, _ = self.coin({"pairs": [pair(4_000_000, 900), pair(1_000_000, 200)]})
        self.assertIn({"label": "Money in its markets", "value": "$5,000,000"}, w["facts"])
        self.assertNotIn("coin", text_of(w))
        w, _ = self.coin({"pairs": [pair(900, 12)]})
        self.assertIn("only been traded since", text_of(w))
        self.assertIn("Only about $900 is in the markets", text_of(w))
        self.assertIn("nobody to sell it to", text_of(self.coin({"pairs": None})[0]))
        self.assertIn("nobody to sell it to", text_of(self.coin({"pairs": [pair(9e6, 900, "0xother")]})[0]))   # there it is only what others are paid with
        w, checks = self.coin("busy")
        self.assertEqual((checks["Market of the coin"], "nobody to sell" in text_of(w)), ("error", False))

    def test_throwaway_numbers_in_use_now(self):
        def look(number, routes=None):
            with mock_net(routes):
                out = {"signals": [], "facts": []}
                enrich.check("Throwaway phone numbers", sources.throwaway, number, out)
                return out, enrich.CHECKS[-1]["status"]
        out, _ = look("15005550007")
        self.assertEqual(levels(out), ["bad"])
        self.assertIn("Castle", text_of(out))
        self.assertEqual(look("15005550199"), ({"signals": [], "facts": []}, "ok"))
        gone = {"list:disposable-phone-numbers.txt": OSError("gone")}
        self.assertEqual(look("15005550199", gone)[1], "error")
        self.assertEqual(levels(look("15005550006", gone)[0]), ["bad"])


class Sites(unittest.TestCase):
    def link(self, body=None, status=200, url="https://shop.example", **routes):
        with mock_net({**({"https://sitecheck.sucuri.net/": (status, body, {})} if body is not None or status != 200 else {}), **routes}):
            return enrich.link_checks({"links": [url]})[0], {c["name"]: c["status"] for c in enrich.CHECKS}

    def scan(self, final="https://www.shop.example/", urls=(), **more):
        return {"site": {"input": "http://shop.example/", "final_url": final}, "scan": {"duration": 1}, "links": {"urls": list(urls)}, **more}

    def test_what_sucuri_sees(self):
        r, _ = self.link()
        self.assertIn({"label": "Sucuri SiteCheck", "value": "No warning"}, r["facts"])
        r, _ = self.link(self.scan(blacklists=[{"vendor": "McAfee"}, {"vendor": "ESET"}, {"vendor": "ESET"}]))
        self.assertIn("ESET, McAfee have this site on their blacklist", text_of(r))
        self.assertIn("sent on to bad-shop.example", text_of(self.link(self.scan("https://www.bad-shop.example/x"))[0]))
        self.assertIn("switched it off", text_of(self.link(self.scan("http://shop.example/cgi-sys/suspendedpage.cgi"))[0]))
        self.assertIn({"label": "Sucuri SiteCheck", "value": "Couldn't be opened"}, self.link(self.scan(warnings={"scan_failed": [{"msg": "Host not found"}]}))[0]["facts"])

    def test_the_kit_for_daily_profit(self):
        self.assertIn("ready-made kit", text_of(self.link(self.scan(urls=["/", "/?a=signup", "/?a=login", "/?a=cust&page=about"]))[0]))
        for urls in (["/?a=signup"], ["/?area=signup", "/?pa=login"], ["/login", "/signup", "/faq"], ["/?a=faq", "/?a=support"]):
            self.assertNotIn("ready-made kit", text_of(self.link(self.scan(urls=urls))[0]), urls)

    def test_no_answer_is_no_all_clear(self):
        for body, status in (({"error": "busy"}, 200), (None, 429), ("<html>", 200)):
            r, checks = self.link(body, status)
            self.assertEqual(checks["Sucuri SiteCheck shop.example"], "error")
            self.assertNotIn("Sucuri", str(r["facts"]))

    def test_two_more_scam_lists_and_britain(self):
        r, _ = self.link(url="https://uk-warned-7.example")
        self.assertIn("Britain's financial regulator (FCA)", text_of(r))
        with mock_net({"list:scamaNet/": "! Title: x\n" + "".join(f"||bad-{i}.example^\n" for i in range(150)), "list:Discord-AntiScam/": "".join(f"nitro-{i}.example\n" for i in range(150))}):
            on, read = sources.scam_lists(["bad-3.example", "nitro-3.example", "good.example"])
        self.assertEqual((on, read), ({"bad-3.example": ["SCAMA.NET"], "nitro-3.example": ["The DSP Project, sites found by Discord communities"], "good.example": []}, len(sources.SCAM_LISTS) + 1))   # and the one that comes with the program

    def test_more_short_links_are_opened(self):
        r, _ = self.link(url="https://wa.link/abc123", **{"https://wa.link/": (302, b"", {"Location": "https://api.whatsapp.com/send?phone=447700900123"})})
        self.assertIn("api.whatsapp.com", r["final"])
        self.assertFalse(common.SHORTENERS & (common.MAJOR_SITES - {"t.co"}))

    def archive(self, **routes):
        with mock_net(routes):
            return enrich.wayback_checks({"profile_url": "https://houston.example"}, [])

    def test_a_second_archive_when_the_first_is_busy(self):
        busy = {"https://web.archive.org/cdx/": (429, None, {})}
        self.assertEqual([(w["first"], w["by"]) for w in self.archive(**busy, **{"https://arquivo.pt/": page({"timestamp": "20080224014232", "status": "200"})})], [("2008-02-24", "Arquivo.pt, Portugal's web archive")])
        self.assertEqual(self.archive(**busy, **{"https://arquivo.pt/": page("")}), [])   # that it isn't there says nothing
        self.assertEqual([w["first"] for w in self.archive()], [""])


class Places(unittest.TestCase):
    def zip(self, address, location="", routes=None):
        with mock_net(routes):
            found = [i for i in enrich.story_checks({"address": address, "location": location})["items"] if "ZIP" in i["title"]]
            return (found[0]["badge"] or found[0]["status"], found[0]["level"], found[0]["detail"]) if found else None

    def test_zip_codes(self):
        self.assertEqual(self.zip("1600 Smith St, Houston, TX 77002", "Houston, TX")[:2], ("Fits", "info"))
        self.assertEqual(self.zip("9 Oak Ave, Katy, TX 77450-1234 USA", "Houston, TX")[:2], ("Fits", "info"))   # next to it
        self.assertEqual(self.zip("5 Elm St, Manhattan, NY 10001")[:2], ("Fits", "info"))
        self.assertEqual(self.zip("12 Main St, Houston, TX 90210", "Houston, TX")[:2], ("Doesn't fit", "warn"))
        far = self.zip("5 Elm St, Beverly Hills, CA 90210", "Houston, TX")
        self.assertEqual(far[:2], ("Far from home", "warn"))
        self.assertIn("about 2220 km (1380 miles) from Houston, TX", far[2])
        self.assertIn("the town in the address", self.zip("5 Elm St, Beverly Hills, CA 90210", "Buffalo, NY")[2])   # Buffalo isn't in this short list
        self.assertEqual(self.zip("5 Elm St, Dallas TX 00001", "Dallas, TX")[:2], ("not_found", "warn"))
        self.assertEqual(self.zip("5 Elm St, Dallas TX 77002")[:2], ("found", "info"))

    def test_postal_codes_elsewhere_are_left_alone(self):
        for address, home in (("Musterweg 3, Berlin 10115", "Berlin, Germany"), ("12 Rue X, Paris 75001", ""), ("PO Box 12345", ""), ("12 Main St", "Houston, TX"), ("call 77002", "")):
            self.assertIsNone(self.zip(address, home), address)
        self.assertIsNone(self.zip("1600 Smith St, Houston, TX 77002", "Houston, TX", {"list:/zipcodes-": OSError("gone")}))

    def quake(self, text, routes=None, location="Houston, TX"):
        seen = clues.the_sky([(0, {"text": text, "at": datetime.fromisoformat("2026-12-21T13:00")})], ZoneInfo("America/New_York"))
        with mock_net(routes):
            return (traces.weather({"location": location}, [], seen) or {"signals": [], "rows": []}), seen

    def test_earthquakes(self):
        def event(mag, lon, lat):
            return {"https://earthquake.usgs.gov/": page({"features": [{"properties": {"mag": mag, "place": "somewhere"}, "geometry": {"coordinates": [lon, lat, 5]}}]})}
        out, _ = self.quake("OMG we just had an earthquake!")
        self.assertEqual((levels(out), out["rows"][0]["fits"]), (["warn"], False))
        self.assertIn("lists none then that people in Houston", text_of(out))
        self.assertEqual(self.quake("There was an earthquake last night", event(5.5, -95.0, 30.5))[0]["signals"], [])
        self.assertEqual(levels(self.quake("There was a small earthquake here", event(2.5, -98.5, 28.8))[0]), ["warn"])   # 300 km away nobody feels that
        self.assertEqual(self.quake("We felt a tremor just now", (event(6.8, -98.5, 28.8)))[0]["rows"][0]["was"], "Magnitude 6.8, somewhere")
        abroad = {"https://geocoding-api.open-meteo.com/": page({"results": [{"name": "Lagos", "latitude": 6.45, "longitude": 3.39, "country_code": "NG", "country": "Nigeria", "population": 9000000}]})}
        self.assertEqual(levels(self.quake("we just had an earthquake", abroad, "Lagos, Nigeria")[0]), ["info"])   # small ones there aren't listed

    def test_other_earthquakes(self):
        for t in ("There was an earthquake in Japan", "we had an earthquake years ago", "my mom said there was an earthquake", "Was there an earthquake?", "your love is an earthquake", "it felt like an earthquake", "if we had an earthquake I would run", "we have earthquake insurance", "I love the movie about an earthquake"):
            self.assertEqual(self.quake(t)[1], [], t)
        self.assertEqual(self.quake("we just had an earthquake", {"https://earthquake.usgs.gov/": (503, None, {})})[0]["signals"], [])


class Numbers(unittest.TestCase):
    def say(self, *texts):
        return clues.parcels([(i, {"text": t, "at": None}) for i, t in enumerate(texts)]) + clues.ship_numbers([(i, {"text": t, "at": None}) for i, t in enumerate(texts)])

    def test_containers_and_air_freight(self):
        for text, level, words in (("the container number is CSQU3054383, it is at customs", "info", "a real one of a shipping container"), ("my container is MSKU 907032 3", "info", "container number MSKU9070323"), ("the container CSQU3054384 is at customs", "warn", "can't be real"),
                                   ("Air waybill 157-1234 5675 for the box", "info", "the air freight of Qatar Airways"), ("AWB 157-12345671 for your package", "warn", "can't be real"), ("your parcel, awb 999-12345675", "info", "Air China"), ("package air waybill 555-12345675", "info", "real one of air freight")):
            said = self.say(text)
            self.assertEqual([s["level"] for s in said], [level], text)
            self.assertIn(words, said[0]["text"], text)
        for text in ("call me on 010-12345678 about the package", "ship me 157-12345671", "my box is ABCD1234567", "parcel for flat ABCU 12"):
            self.assertEqual(self.say(text), [], text)

    def test_ship_numbers(self):
        self.assertEqual([s["level"] for s in self.say("I am captain of the vessel, IMO 9074729")], ["info"])
        wrong = self.say("our ship has IMO number: 9074720")
        self.assertEqual((wrong[0]["level"], wrong[0]["short"]), ("warn", "Gives a ship number that can't be real"))
        for text in ("add me on imo 5551234", "my imo number is +447700900123", "imo 9074720 is my number, call me"):
            self.assertEqual(self.say(text), [], text)


class Programmers(unittest.TestCase):
    def test_what_they_give_away(self):
        with mock_net({**ACCOUNTS["RubyGems"], **ACCOUNTS["npm"], **ACCOUNTS["crates.io"]}):
            people = {p["platform"]: p for p in enrich.profile_checks({"usernames": ["markw"]}, "") if p["platform"] in ("RubyGems", "npm", "crates.io")}
        self.assertEqual(set(people), {"RubyGems", "npm", "crates.io"})
        self.assertIn("mark@rig-co.example", people["npm"]["bio"])
        self.assertNotIn("other@else.example", json.dumps(people))   # somebody else who works on the same program
        self.assertIn("https://github.com/markw", str(people["crates.io"]["proven"]))

    def test_somebody_with_a_name_like_it(self):
        other = {"https://registry.npmjs.org/": page({"objects": [{"package": {"name": "x", "maintainers": [{"username": "markw2", "email": "x@y.example"}]}}], "total": 1})}
        with mock_net(other):
            self.assertNotIn("npm", [p["platform"] for p in enrich.profile_checks({"usernames": ["markw"]}, "")])


if __name__ == "__main__":
    unittest.main()
