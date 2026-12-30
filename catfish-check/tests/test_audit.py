#!/usr/bin/env python3
"""Faults an audit found: names a phone company makes up, notes behind a phone number, halves of emoji. Run: python3 tests/test_audit.py"""

import io
import json
import os
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]

import app  # noqa: E402
import claims  # noqa: E402
import common  # noqa: E402
import dashboard  # noqa: E402
import scamlist  # noqa: E402
import sources  # noqa: E402


ZONES = {   # where honest people live, and what their clocks show
    "Denver, CO": "America/Denver", "El Paso, TX": "America/Denver", "Boise, ID": "America/Boise", "Pensacola, FL": "America/Chicago", "Knoxville, TN": "America/New_York",
    "Honolulu, HI": "Pacific/Honolulu", "Anchorage, AK": "America/Anchorage", "Phoenix, AZ": "America/Phoenix", "London, UK": "Europe/London", "Madrid, Spain": "Europe/Madrid",
    "Las Palmas, Spain": "Atlantic/Canary", "Lisbon, Portugal": "Europe/Lisbon", "Ponta Delgada, Azores, Portugal": "Atlantic/Azores", "Perth, Australia": "Australia/Perth",
    "Sydney, Australia": "Australia/Sydney", "Adelaide, Australia": "Australia/Adelaide", "Darwin, Australia": "Australia/Darwin", "Brisbane, Australia": "Australia/Brisbane",
    "Vancouver, BC": "America/Vancouver", "Toronto, Canada": "America/Toronto", "St. John's, Newfoundland, Canada": "America/St_Johns", "Halifax, Canada": "America/Halifax",
    "Winnipeg, Canada": "America/Winnipeg", "Manaus, Brazil": "America/Manaus", "Rio de Janeiro, Brazil": "America/Sao_Paulo", "Fernando de Noronha, Brazil": "America/Noronha",
    "Tijuana, Mexico": "America/Tijuana", "Cancun, Mexico": "America/Cancun", "Mexico City": "America/Mexico_City", "Mumbai, India": "Asia/Kolkata",
    "Kathmandu, Nepal": "Asia/Kathmandu", "Tehran, Iran": "Asia/Tehran", "Auckland, New Zealand": "Pacific/Auckland", "Santiago, Chile": "America/Santiago",
    "Punta Arenas, Chile": "America/Punta_Arenas", "Easter Island, Chile": "Pacific/Easter", "Vladivostok, Russia": "Asia/Vladivostok",
    "Kaliningrad, Russia": "Europe/Kaliningrad", "Moscow, Russia": "Europe/Moscow", "Jakarta, Indonesia": "Asia/Jakarta", "Jayapura, Indonesia": "Asia/Jayapura",
    "Almaty, Kazakhstan": "Asia/Almaty", "Paris, France": "Europe/Paris", "Reunion, France": "Indian/Reunion", "Papeete, Tahiti, French Polynesia": "Pacific/Tahiti",
    "Guadeloupe, France": "America/Guadeloupe", "Nuuk, Greenland": "America/Nuuk", "Copenhagen, Denmark": "Europe/Copenhagen", "Quito, Ecuador": "America/Guayaquil",
    "Galapagos, Ecuador": "Pacific/Galapagos", "Buenos Aires, Argentina": "America/Argentina/Buenos_Aires", "Cairo, Egypt": "Africa/Cairo",
    "Casablanca, Morocco": "Africa/Casablanca", "Lagos, Nigeria": "Africa/Lagos", "Kinshasa, Congo": "Africa/Kinshasa", "Seoul, South Korea": "Asia/Seoul",
    "Curacao, Netherlands": "America/Curacao",}
WHERE = {   # what people write, and the country that means ("" is: can't tell)
    "living in Spain, from Colombia": "ES", "Spain (originally from Colombia)": "ES", "Born in Ghana, living in London, UK": "GB", "from Texas but living in Berlin": "DE",
    "Madrid, but born in Peru": "ES", "offshore, Gulf of Mexico": "", "Black Sea": "", "North Sea, Norway": "NO", "London / Lagos": "", "Paris and New York": "",
    "Ontario, CA": "", "Ontario, California": "US", "Ontario, CA 91761": "US", "Ontario, OR": "US", "Ontario, Oregon": "US", "London, Ontario": "CA",
    "Toronto, Ontario, Canada": "CA", "Toronto, CA": "CA", "Ontario": "CA", "British Columbia": "CA", "Alberta, VA": "US", "Trinidad and Tobago": "TT",
    "Bosnia and Herzegovina": "BA", "New Mexico": "US", "Mexico": "MX", "Dallas/Fort Worth, TX": "US", "from Colombia": "CO", "From Spain": "ES", "originally from Peru": "PE",
    "Germany, from work": "DE", "Seattle by the sea, WA": "US", "Texas": "US", "Moved to Italy": "IT", "Netherlands / Holland": "NL", "Kingston, Jamaica": "JM",
    "Staten Island and Brooklyn, NY": "US", "Based in Dubai": "AE", "Los Angeles, CA": "US", "Red Sea, Egypt": "EG", "Chelsea, London, UK": "GB", "Winter Haven, Florida": "US",}


class HonestPeople(unittest.TestCase):
    def test_where_they_live_now(self):
        for text, country in WHERE.items():
            self.assertEqual(common.country_of(text), country, text)
        self.assertEqual([common.us_state(x) for x in ("from Texas but living in Berlin", "Ontario, Oregon", "Ontario, CA", "living in Denver, CO")], ["", "OR", "", "CO"])
        self.assertEqual([common.home_zone(x) for x in ("Bonaire, GA", "Curaçao", "Guam, USA", "living in Spain, from Colombia")], ["America/New_York", "America/Curacao", "Pacific/Guam", "Europe/Madrid"])

    def test_their_clocks_never_count_against_them(self):
        """Photos, an email and a page, all with the clock of the place they really live in, in every season."""
        rules, tied = {"independent": dashboard.independent, "rare": dashboard.rare_handle}, ["Linktree @mwebb_unusual88"]
        for place, zone in ZONES.items():
            for back in (3, 95, 190, 300):
                at = datetime.now().replace(microsecond=0) - timedelta(days=back)
                clock = at.replace(tzinfo=ZoneInfo(zone)).utcoffset().total_seconds() / 3600
                case = {"id": "h", "name": "Mark Webb", "location": place, "usernames": ["mwebb_unusual88"]}
                photos = [{"file": f"{i}.jpg", "origin": "provided", "clock": clock, "taken": at.isoformat(), "sha256": str(i)} for i in range(2)]
                e = {"headers": {"date": at.isoformat(), "utc_offset": clock}, "profiles": [{"platform": "Linktree", "handle": "mwebb_unusual88", "zone": zone, "name": "Mark Webb"}]}
                against = [x["text"] for x in dashboard.cross_checks(case, e, None, None, photos, tied) if x["level"] in ("warn", "bad")]
                rows = claims.build(case, e, None, None, None, photos, {"tied": tied}, [], dashboard.collect_names(case, e, None), dashboard.collect_places(case, e, None, None, photos), rules)
                self.assertEqual(against + [r["against"] for r in rows if r["verdict"] in ("warn", "bad")], [], (place, back))

    def test_letters_of_the_north(self):
        self.assertIs(common.names_match("Bjørn Åse", "Bjorn Aase"), True)


class Strangers(unittest.TestCase):
    """What two people who have nothing to do with each other can have in common."""
    def ties(self, case=None, found=None, enrich=None):
        make = lambda: dashboard.build_index({"id": "x", **(case or {})}, [], None, {"rows": []}, enrich or {}, {"found": {k: [{"value": x} for x in v] for k, v in (found or {}).items()}})   # noqa: E731
        return [(m["kind"], m["strength"]) for m in dashboard.compare_index(make(), make())]

    def test_ordinary_things_prove_nothing(self):
        for employer in ("Self-employed", "retired", "US Army", "Shell", "United Nations", "Walmart"):
            self.assertEqual(self.ties({"employer": employer}), [], employer)
        for wallet in ("0x" + "0" * 40, "0xdAC17F958D2ee523a2206206994597C13D831ec7"):
            self.assertEqual(self.ties({"wallets": [wallet]}), [], wallet)
        for address, strength in (("0x" + "ab" * 20, "medium"), ("bc1q" + "x" * 38, "strong")):   # a Bitcoin address at an exchange is one customer's own
            exchange = {"address": address, "signals": [{"level": "info", "text": "This address belongs to Binance, an exchange or payment service."}]}
            self.assertEqual(self.ties(enrich={"wallets": [exchange]}), [("wallet", strength)])

    def test_weak_ones_are_called_weak(self):
        for found in ({"phones": ["+18002255288"]}, {"payees": ["John Smith"]}, {"accounts": ["123456"]}, {"accounts": ["20240101"]}, {"accounts": ["12345678"]}):
            self.assertEqual([s for _, s in self.ties(found=found)], ["medium"], found)

    def test_real_ties_stay_strong(self):
        for found in ({"phones": ["+15055550123"]}, {"payees": ["Gloria Hensley"]}, {"accounts": ["7000100200"]}):
            self.assertEqual([s for _, s in self.ties(found=found)], ["strong"], found)
        self.assertEqual(self.ties({"employer": "Gulf Deepwater Services"}), [("name", "medium")])
        self.assertEqual(self.ties({"wallets": ["0x" + "ab" * 20]}), [("wallet", "strong")])


class CallerName(unittest.TestCase):
    def look(self, caller, name="John Smith", listed="CONSUMER", **more):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "twilio.json"), "w") as f:
                json.dump({"phone_number": "", "caller_name": {"caller_name": caller, "caller_type": listed, **more}, "line_type_intelligence": {"type": "mobile"}}, f)
            out = {"flags": [], "region": "US", "location": "Los Lunas, NM"}
            dashboard.apply_twilio(out, {"name": name}, tmp)
        return out

    def names(self, caller, **kw):
        return [n["name"] for n in dashboard.collect_names({}, {}, self.look(caller, **kw))]

    def test_what_is_not_a_person_is_no_other_name(self):
        for caller, kind in (("UNKNOWN NAME", "none"), ("PREPAID CALLER", "none"), ("TOLL FREE CALL", "none"), ("WIRELESS CALLER", "none"), ("", "none"), ("SPAM RISK", "spam"), ("SCAM LIKELY", "spam"), ("T-MOBILE USA", "company"),
                             ("GOOGLE VOICE", "company"), ("BANDWIDTH COM", "company"), ("GARCIA AUTO", "company"), ("NEW MEXICO", "place"), ("LOS LUNAS", "place"), ("SANTA ROSA", "place"), ("DALLAS  TX", "place")):
            self.assertEqual(self.look(caller)["twilio"]["caller_kind"], kind, caller)
            self.assertNotIn("name", [f.get("tag") for f in self.look(caller)["flags"]], caller)
            self.assertEqual(self.names(caller), [], caller)

    def test_people_are_still_people(self):
        for caller, name in (("LINDQVIST,PETER", "Peter Lindqvist"), ("CHURCH,MARY", "Mary Church"), ("BANK,TOM", "Tom Bank"), ("CHURCH MARY", "Church Mary")):
            out = self.look(caller)
            self.assertEqual([f["level"] for f in out["flags"] if f.get("tag") == "name"], ["warn"], caller)
            self.assertEqual(self.names(caller), [name])

    def test_without_a_name_to_compare_the_name_is_shown(self):
        text = " ".join(f["text"] for f in self.look("SMITH,JOHN", name="")["flags"])
        self.assertIn('is "SMITH,JOHN"', text)
        self.assertNotIn("isn't a personal name", text)

    def test_a_relative(self):
        out = self.look("SMITH,MARY")
        self.assertIn("a relative who pays", " ".join(f["text"] for f in out["flags"]))
        self.assertNotIn("warn", [f["level"] for f in out["flags"]])

    def test_a_failed_lookup_is_not_an_empty_one(self):
        text = " ".join(f["text"] for f in self.look(None, error_code=60600)["flags"])
        self.assertIn("couldn't be looked up", text)
        self.assertNotIn("No caller name", text)


class Placeholders(unittest.TestCase):
    def test_what_programs_write_for_a_name(self):
        for junk in ("Private Account", "Deleted User", "Instagram User", "Page not found", "MacBook Pro", "PC", "python-docx", "DocuSign", "Google Docs", "Student", "Preferred Customer", "First Name", "Undefined", "iPhone", "Apache POI", "Null"):
            self.assertFalse(common.looks_like_name(junk), junk)
            self.assertIsNone(common.names_match(junk, "John Smith"), junk)

    def test_real_names_stay(self):
        for name in ("Mary Jones", "Christopher Null", "Jennifer Null", "Guest Edgar", "Paige Turner", "Nan Goldin", "Mac Miller", "Page Smith", "Student Mbeki", "Li Na", "Al Pacino", "Bo", "User Friendly Bob"):
            self.assertTrue(common.looks_like_name(name), name)


class PhoneText(unittest.TestCase):
    def test_notes_are_no_digits(self):
        for raw in ("505-555-0123 (cell)", "505-555-0123 cell", "(505) 555-0123 - Home", "505 555 0123, WhatsApp", "0015055550123", "+1 505 555 0123 (work)"):
            self.assertEqual(sources.e164({"phone": raw}), "+15055550123", raw)
            self.assertEqual(dashboard.build_phone({"phone": raw}, "/nowhere").get("e164"), "+15055550123", raw)
        self.assertEqual(scamlist.contact_key("212-736-5000 (office)"), ("tel", "+12127365000"))
        self.assertEqual(common.phone_text("1-800-FLOWERS"), "1-800-FLOWERS")
        self.assertEqual(common.phone_text(None), "")


class Form(unittest.TestCase):
    def test_half_an_emoji(self):
        form = app.whole({"title": "Mark \ud83d", "chat_text": "Mark: hi \ud83d\nMe: 😀", "links": ["a\udc00"], "quick": True})
        self.assertEqual(form, {"title": "Mark ", "chat_text": "Mark: hi \nMe: 😀", "links": ["a"], "quick": True})
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIn("--chat", app.build_args(form, tmp))

    def test_photos_of_the_same_name_at_once(self):
        class Fake:
            def __init__(self, body):
                self.rfile, self.app = io.BytesIO(body), box
            def send(self, status, body=b""):
                return status, body
        with tempfile.TemporaryDirectory() as tmp:
            box = type("Box", (), {"batch": lambda self, b: tmp})()
            with ThreadPoolExecutor(12) as pool:
                got = list(pool.map(lambda i: app.Handler.upload(Fake(bytes([i]) * 50000), {"kind": ["images"], "name": ["image.jpg"], "batch": ["a"]}, 50000), range(1, 13)))
            self.assertEqual([s for s, _ in got], [200] * 12)
            kept = []
            for name in os.listdir(os.path.join(tmp, "images")):
                with open(os.path.join(tmp, "images", name), "rb") as f:
                    kept.append(f.read())
            self.assertEqual(sorted(kept), [bytes([i]) * 50000 for i in range(1, 13)])


if __name__ == "__main__":
    unittest.main()
