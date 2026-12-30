#!/usr/bin/env python3
"""Faults an audit found: names a phone company makes up, notes behind a phone number, halves of emoji. Run: python3 tests/test_audit.py"""

import io
import json
import os
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]

import app  # noqa: E402
import common  # noqa: E402
import dashboard  # noqa: E402
import scamlist  # noqa: E402
import sources  # noqa: E402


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
