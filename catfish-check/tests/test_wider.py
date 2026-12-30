"""Tests for the fourth round of sources: known scammer photos, bank numbers, coins that can't be sold, ships, engineers, clocks, documents and more profile sites."""

import gzip
import json
import os
import re
import shutil
import struct
import sys
import tempfile
import unittest
from datetime import datetime
from unittest import mock
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import chat  # noqa: E402
import clues  # noqa: E402
import dashboard  # noqa: E402
import enrich  # noqa: E402
import photolist  # noqa: E402
import traces  # noqa: E402
from test_checks import levels, mock_net, text_of  # noqa: E402
from test_deeper import LONG_AGO  # noqa: E402
from test_sources import ACCOUNTS, page  # noqa: E402

COIN = "0x742d35Cc6634C0532925a3b844Bc454e4438f44e"


class ScammerPhotos(unittest.TestCase):
    A, B = "f0" * 32, "0f3c" * 16

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        path = os.path.join(d.name, "list.gz")
        with gzip.open(path, "wb") as f:
            f.write(b'{"from": "test"}\n2017-05-06 /2017/05/a.html\n2024-01-02 /2024/01/b.html\n\n')
            f.write(bytes.fromhex(self.A) + struct.pack(">HHB", 0, 1, 3) + bytes.fromhex(self.B) + struct.pack(">HHB", 1, 1, 1))
        patch = mock.patch.object(photolist, "FILE", path)
        patch.start()
        photolist.table.cache_clear()
        self.addCleanup(photolist.table.cache_clear)
        self.addCleanup(patch.stop)

    def flip(self, h, n):
        return f"{int(h, 16) ^ ((1 << n) - 1):064x}"

    def test_finds_copies_and_nothing_else(self):
        self.assertEqual(photolist.find(self.A)["posts"], 3)
        self.assertEqual(photolist.find("00" * 32, self.A), photolist.find(self.A))   # the mirrored picture counts, the flat one doesn't
        for changed, level in ((10, "bad"), (30, "bad"), (33, "warn")):
            self.assertEqual(photolist.flag(photolist.find(self.flip(self.A, changed)))["level"], level, changed)
        self.assertIsNone(photolist.find(self.flip(self.A, 40)))
        for junk in ("", "zz", "00" * 32, "ff" * 32):
            self.assertIsNone(photolist.find(junk), junk)

    def test_the_words(self):
        sent, found = photolist.flag(photolist.find(self.A)), photolist.flag(photolist.find(self.B), found=True)
        self.assertIn("3 posts, the last on 2024-01-02", sent["text"])
        self.assertIn("victim too", sent["text"])
        self.assertEqual(sent["url"], "https://www.scamhatersunited.com/2024/01/b.html")
        self.assertTrue(found["text"].startswith("This profile picture"))

    def test_it_reaches_the_photo_card(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            for sub in ("images", "results"):
                os.makedirs(os.path.join(d, sub))
            img = Image.effect_noise((300, 400), 90)
            img.save(os.path.join(d, "images", "a.png"))
            with mock.patch.object(photolist, "find", return_value=photolist.find(self.A)):
                flags = dashboard.build_images(d, {})[0][0]["flags"]
            self.assertEqual([f["level"] for f in flags if f.get("tag") == "stolen"], ["bad"])


class RealList(unittest.TestCase):
    def test_the_list_that_comes_with_it(self):
        head, posts, prints, where = photolist.table()
        self.assertGreater(len(prints), 60_000)
        self.assertEqual((len(prints), len(posts)), (head["pictures"], len(posts)))
        self.assertTrue(all(first <= last < len(posts) or first < len(posts) for first, last, _ in where))
        self.assertTrue(all(re.match(r"\d{4}-\d\d-\d\d$", day) and url.startswith("https://www.scamhatersunited.com/") for day, url in posts))


class BankNumbers(unittest.TestCase):
    def look(self, found, routes=None, **case):
        with mock_net(routes):
            return enrich.iban_checks(case, found), {c["name"]: c["status"] for c in enrich.CHECKS}

    def test_routing_numbers(self):
        (green, chase, wrong, unknown), _ = self.look({"routings": ["061120000", "021000021", "061120001", "011000015"]}, location="Houston, TX")
        self.assertEqual((green["bank"], green["cc"], levels(green)), ("Green Dot Bank", "US", ["warn"]))
        self.assertIn("stands behind money apps and prepaid cards", text_of(green))
        self.assertEqual((chase["bank"], levels(chase)), ("JPMorgan Chase", ["info"]))
        self.assertEqual((wrong["valid"], levels(wrong)), (False, ["warn"]))
        self.assertIn("list of 2018, the last one", text_of(unknown))
        self.assertIn("they say they live in the United Kingdom", text_of(self.look({"routings": ["021000021"]}, location="Leeds, UK")[0][0]))

    def test_swift_and_sort_codes(self):
        (known, other, monzo, barclays, strange), _ = self.look({"swifts": ["DEUTDEFF500", "ABCDDEFF"], "sortcodes": ["04-00-04", "20 45 77", "99-00-00"]}, location="Berlin, Germany")
        self.assertEqual((known["bank"], levels(known)), ("Deutsche Bank AG", ["info"]))
        self.assertIn("isn't on an open list", text_of(other))
        self.assertEqual((monzo["bank"], levels(monzo)), ("Monzo", ["warn", "warn"]))
        self.assertEqual((barclays["bank"], strange["valid"]), ("Barclays", False))

    def test_accounts_in_the_chat_are_checked_and_accidents_left_out(self):
        rows, _ = self.look({"ibans": ["DE89 3704 0044 0532 0130 00", "AB12 CDEF 1234 5678", "DE88 3704 0044 0532 0130 00"]}, ibans=["DE89370400440532013000"])
        self.assertEqual([(r["iban"][:4], r["source"]) for r in rows], [("DE89", "you")])
        rows, _ = self.look({"ibans": ["DE89 3704 0044 0532 0130 00", "AB12 CDEF 1234 5678"]})
        self.assertEqual([r["source"] for r in rows], ["chat"])

    def test_a_list_that_moved_is_not_an_answer(self):
        rows, checks = self.look({"routings": ["021000021"]}, {"list:FedACHdir": "<html>moved</html>"})
        self.assertEqual(checks["US routing number 02100002"], "error")
        self.assertIn("couldn't be looked up", text_of(rows[0]))

    def test_what_counts_in_a_chat(self):
        def picks(kind, text):
            return re.findall(chat.FOUND[kind], text)
        self.assertEqual(picks("routings", "Routing number: 021000021, account 12345678"), ["021000021"])
        self.assertEqual(picks("routings", "my order 021000021 arrives"), [])
        self.assertEqual(picks("swifts", "SWIFT code: CHASUS33XXX") + picks("swifts", "Bic is DEUTDEFF"), ["CHASUS33XXX", "DEUTDEFF"])
        self.assertEqual(picks("swifts", "taylor swift BIRTHDAY party") + picks("swifts", "a bic pen and SOMETHING"), [])
        self.assertEqual(picks("sortcodes", "sort code 04-00-04") + picks("sortcodes", "Sortcode: 200000") + picks("sortcodes", "sort 04-00-04"), ["04-00-04", "200000"])


class Coins(unittest.TestCase):
    def look(self, token=None, chain="1", address=COIN, **routes):
        url = f"https://api.gopluslabs.io/api/v1/token_security/{chain}?"
        with mock_net({**({url: page({"code": 1, "result": {address.lower(): dict({"token_symbol": "MOON", "token_name": "Moon", "holder_count": "5000"}, **token)}})} if token is not None else {}), **routes}):
            return enrich.wallet_checks({"wallets": [address]})[0], {c["name"]: c["status"] for c in enrich.CHECKS}

    def test_traps(self):
        for token, level, words in (({}, None, ""), ({"is_honeypot": "1"}, "bad", "but not sell it"), ({"cannot_sell_all": "1"}, "bad", "but not sell it"), ({"honeypot_with_same_creator": "1"}, "bad", "made others"), ({"sell_tax": "0.45"}, "bad", "costs 45%"),
                                    ({"sell_tax": ""}, None, ""), ({"holder_count": "12"}, "warn", "Only 12 wallets"), ({"is_open_source": "0"}, "warn", "code is hidden"), ({"token_symbol": "USDT", "token_name": "Tether USD"}, "bad", "isn't the real one"),
                                    ({"token_symbol": "USDC.e"}, "bad", "isn't the real one")):
            w, _ = self.look(token)
            mine = [s for s in w["signals"] if re.search(r"coin|Selling|wallets? in the world|real one|code is", s["text"])]
            self.assertEqual([s["level"] for s in mine], [level] if level else [], token)
            self.assertIn(words, text_of(w))
            self.assertIn("This is a coin, not a wallet", [f["label"] for f in w["facts"]])

    def test_the_real_dollar_coin_and_an_ordinary_wallet(self):
        w, _ = self.look({"token_symbol": "USDT", "token_name": "Tether USD"}, address="0xdAC17F958D2ee523a2206206994597C13D831ec7")
        self.assertIn("Money sent to it is lost", text_of(w))
        self.assertNotIn("isn't the real one", text_of(w))
        w, checks = self.look()
        self.assertNotIn("coin", " ".join(f["label"] for f in w["facts"] if f["label"].startswith("This is")))
        self.assertEqual(checks["Is it a coin 0x742d35"], "ok")
        self.assertIn("on BNB Chain", str(self.look({}, chain="56")[0]["facts"]))

    def test_too_many_questions_is_not_a_no(self):
        _, checks = self.look(**{"https://api.gopluslabs.io/api/v1/token_security/": page({"code": 4029, "message": "too many requests"})})
        self.assertEqual(checks["Is it a coin 0x742d35"], "error")

    def test_reports_about_a_bitcoin_address(self):
        site, addr = "https://www.bitcoinwhoswho.com/", "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa"
        w, _ = self.look(address=addr, **{site: page("<h3>BITCOIN ADDRESS REPORT <span>Scam Alert: This address has been reported as fraudulent (4 times)</span></h3>")})
        self.assertEqual([s["level"] for s in w["signals"] if "Who's Who" in s["text"]], ["warn"])
        self.assertNotIn("Who's Who", text_of(self.look(address=addr)[0]))
        self.assertEqual(self.look(address=addr, **{site: page("<html>one moment</html>")})[1]["Bitcoin Who's Who 1A1zP1eP"], "error")

    def test_other_chains(self):
        stellar, cardano, doge = "GAWXCFSCW4TLARABMJ6KT65MGL24QUYPWGIDZRG3AISYOF4SDJEID4FK", "addr1vpu5vlrf4xkxv2qpwngf6cjhtw542ayty80v8dyr49rf5eg0yu80w", "DH5yaieqoZN36fDVciNyRueRGvGLR3mr7L"
        w, _ = self.look(address=stellar, **{"https://horizon.stellar.org/": page({"balances": [{"asset_type": "credit", "asset_code": "USDC", "asset_issuer": "GFAKE", "balance": "999999"}, {"asset_type": "native", "balance": "12.5"}]})})
        self.assertEqual((w["chain"], [f["value"] for f in w["facts"]]), ("Stellar", ["12.50 XLM"]))   # anyone can make a coin called USDC there
        self.assertIn("no record", text_of(self.look(address=stellar)[0]))
        w, _ = self.look(address=cardano, **{"https://api.koios.rest/": page([{"address": cardano, "balance": "2500000"}])})
        self.assertEqual((w["chain"], [f["value"] for f in w["facts"]]), ("Cardano", ["2.50 ADA"]))
        self.assertIn("no record", text_of(self.look(address=cardano)[0]))
        w, _ = self.look(address=doge)
        self.assertEqual((w["chain"], w["first_used"]), ("Dogecoin", "2026-06-11"))


class Story(unittest.TestCase):
    def items(self, routes=None, ships=(), **case):
        with mock_net(routes):
            return {i["title"]: i for i in enrich.story_checks(case, ships=list(ships))["items"]}, {c["name"]: c["status"] for c in enrich.CHECKS}

    ROW = ('<table><tbody><tr> <td class="v2"><a class="ship-link" href="/vessels/details/9811000"><div class="flag-icon" title="Liberia"></div><div class="sli"><div class="slna">EVER GIVEN</div><div class="slty">Container Ship</div></div></a></td>'
           '<td class="v3 hidden-mobile">2018</td></tr><tr><td><a href="/vessels/details/1"><div class="slna">EVER GIVEN II</div><div class="slty">Tug</div></a></td></tr></tbody></table>')

    def test_ships(self):
        said = [{"value": "Ever Given", "when": "2 Dec 2026", "n": 4}]
        got = self.items({"https://www.vesselfinder.com/": page(self.ROW)}, said)[0]['Ship "Ever Given"']
        self.assertEqual([(r["label"], r["sub"], r["url"]) for r in got["results"]], [("EVER GIVEN", "Container Ship · built 2018 · flag of Liberia", "https://www.vesselfinder.com/vessels/details/9811000")])
        got = self.items(None, said)[0]['Ship "Ever Given"']
        self.assertEqual((got["status"], got["level"]), ("not_found", "warn"))
        self.assertEqual(self.items({"https://www.vesselfinder.com/": page("<html>Just a moment</html>")}, said)[1]["Ship Ever Given"], "error")

    def test_ship_names_in_a_chat(self):
        def names(text):
            return [s["value"] for s in clues.ships([(0, {"text": text, "at": None})], lambda m: "")]
        self.assertEqual(names("I work on the MV Ocean Star now") + names("our vessel is called Blue Horizon, dear") + names("M/T Gulf Pearl leaves today"), ["Ocean Star", "Blue Horizon", "Gulf Pearl"])
        self.assertEqual(names("the vessel is late") + names("my mv is broken") + names("I love the MTV Awards") + names("I climbed MT Everest") + names("on MS Word and MSC Cruises"), [])

    ENGINEER = {"https://qrqyjzdil7.execute-api.us-east-1.amazonaws.com/": page({"results": [{"f_name": "MARK", "m_name": "A", "l_name": "WEBB", "pe_status": "INACTIVE", "disc_1": "Civil"},
                {"f_name": "MARK", "l_name": "WEBB", "pe_status": "ACTIVE", "disc_1": "Petroleum", "granted_on": "01/02/2009", "employer1": "Rig Co"}, {"f_name": "MARKUS", "l_name": "WEBBER", "pe_status": "ACTIVE"}]})}

    def test_texas_engineers(self):
        who = dict(name="Mark Webb", occupation="petroleum engineer", location="Houston, TX")
        got = self.items(self.ENGINEER, **who)[0]["Texas professional engineers"]
        self.assertEqual([(r["label"], r["sub"]) for r in got["results"]], [("Mark Webb", "Petroleum · Active · Rig Co · since 2009"), ("Mark A Webb", "Civil · Inactive")])
        self.assertEqual(self.items(None, **who)[0]["Texas professional engineers"]["level"], "info")   # most oil engineers don't need the licence
        for other in (dict(who, location="Denver, CO"), dict(who, occupation="teacher"), dict(who, name="Mark")):
            self.assertNotIn("Texas professional engineers", self.items(self.ENGINEER, **other)[0], other)

    PRISON = ('<table class="tdcj_table"><tr><th>Name</th></tr><tr><th class="rowHeader"><a href="x">WEBB,MARK LEE</a></th><td>01</td><td>W</td><td>M</td><td>2032-04-13</td><td> WHEELER </td><td>33</td></tr>'
              '<tr><th><a>WEBBER,MARK</a></th><td>02</td><td>W</td><td>M</td><td>2040-01-01</td><td>X</td><td>50</td></tr></table>')

    def test_texas_prisons_only_when_asked_and_without_race(self):
        routes, who = {"https://inmate.tdcj.texas.gov/": page(self.PRISON)}, dict(name="Mark Webb", location="Houston, TX")
        got = self.items(routes, records=True, **who)[0]["Texas prison records"]
        self.assertEqual([(r["label"], r["sub"]) for r in got["results"]], [("Mark Lee Webb", "age 33 · in Wheeler · until 2032-04-13")])
        self.assertEqual((got["level"], got["badge"]), ("info", "Same name"))
        self.assertEqual(self.items(records=True, **who)[0]["Texas prison records"]["status"], "not_found")
        self.assertNotIn("Texas prison records", self.items(routes, **who)[0])
        self.assertNotIn("Texas prison records", self.items(routes, records=True, name="Mark Webb", location="Denver, CO")[0])
        self.assertEqual(self.items({"https://inmate.tdcj.texas.gov/": page("<html>maintenance</html>")}, records=True, **who)[1]["Texas prison records"], "error")

    def test_imdb_when_wikipedia_has_nothing(self):
        def known(*rows, **more):
            items, checks = self.items({"https://v3.sg.media-imdb.com/": page({"d": list(rows)}), **more}, name="Mark Webb", location="Paris, France")
            return items.get("Someone well known has this name"), checks["Well-known people"]
        star = {"id": "nm001", "l": "Mark Webb", "rank": 200, "s": "Actor, Some Film (2009)"}
        self.assertIn("Some Film", known(star)[0]["detail"])
        for other in (dict(star, rank=90000), dict(star, id="tt001"), dict(star, l="Mark Webber"), {"id": "nm1"}, dict(star, rank=None)):
            self.assertIsNone(known(other)[0], other)
        self.assertEqual(known(star, **{"https://en.wikipedia.org/": (429, None, {})})[1], "error")


class Clues(unittest.TestCase):
    NY, TX = ZoneInfo("America/New_York"), ZoneInfo("America/Chicago")

    def clock(self, *rows, home="TX"):
        theirs = [(i, {"text": t, "at": datetime.fromisoformat(at), "sender": "x"}) for i, (at, t) in enumerate(rows)]
        return clues.clock_here(theirs, self.TX if home else None, self.NY)

    def test_the_time_where_they_are(self):
        lagos = ("2026-12-01T12:00", "it's 6 pm here already"), ("2026-12-02T13:05", "It is 7:05pm over here my dear")
        self.assertEqual([s["level"] for s in self.clock(lagos[0])], ["warn"])
        both = self.clock(*lagos)
        self.assertEqual(both[0]["level"], "bad")
        self.assertIn("UTC+1", both[0]["text"])
        self.assertEqual([s["level"] for s in self.clock(("2026-12-01T12:00", "it's 11am here"))], ["info"])   # noon in New York is eleven in Texas
        self.assertIn("a time zone around UTC+1", self.clock(lagos[0], home="")[0]["text"])
        self.assertEqual(self.clock(("2026-12-01T00:10", "it's already midnight here"))[0]["level"], "info")
        for t in ("let's meet at 6 pm", "it's 6 pm there right?", "it's 45 pm here", "my flight is at 6pm", "I'll be here at 6 pm"):
            self.assertEqual(self.clock(("2026-12-01T12:00", t)), [], t)

    def test_money_of_another_country(self):
        def says(country, *texts):
            return clues.other_money([(i, {"text": t, "at": None}) for i, t in enumerate(texts)], country)
        self.assertIn("naira", says("US", "it costs 50,000 naira", "₦20,000 more")[0]["text"])
        self.assertEqual(says("US", "it costs 50,000 naira") + says("GB", "£20 please", "£30 please") + says("NG", "₦20", "₦30") + says("US", "a grand", "the brand 5"), [])

    def test_the_day_of_a_post(self):
        for url, day in (("https://x.com/a/status/440322224407314432", "2014-03-03"), ("https://www.tiktok.com/@x/video/7106594312292453675", "2022-06-07"), ("https://www.instagram.com/p/CUbHfhpswxt/", "2021-09-29"),
                         ("https://discord.com/channels/1/2/1085634562340622387", "2023-03-15"), ("https://www.linkedin.com/posts/x_activity-7012345678901234567-abcd", "2022-12-24")):
            self.assertEqual(clues.posted(url).date().isoformat(), day, url)
        for url in ("https://x.com/jack/status/20", "https://x.com/jack", "https://example.com/status/440322224407314432", "", None, "https://x.com/a/status/99999999999999999999"):
            self.assertIsNone(clues.posted(url), url)
        with mock_net():
            r = enrich.link_checks({"links": ["https://www.instagram.com/p/CUbHfhpswxt/"]})[0]
        self.assertIn("2021-09-29", str(r["facts"]))

    def test_numbers_from_films(self):
        for n in ("+12125550123", "+447700900123", "+442079460000", "+61491570156"):
            self.assertTrue(clues.film_number(n), n)
        for n in ("+12125551234", "+12125550200", "+447700800123", "+14155552671", "", None):
            self.assertFalse(clues.film_number(n), n)
        with tempfile.TemporaryDirectory() as d:
            self.assertIn("bad", [f["level"] for f in dashboard.build_phone({"phone": "+1 212 555 0123", "region": "US"}, d)["flags"]])


class Papers(unittest.TestCase):
    def test_what_a_document_says(self):
        self.assertEqual([s["level"] for s in clues.paper("UNITED NATIONS. Fund Release Order. The clearance fee is $500")], ["bad"])
        self.assertEqual([s["level"] for s in clues.paper("Please fill in the fund release form")], ["warn"])
        self.assertEqual([s["level"] for s in clues.paper("FBI\nOffice of the director\nA letter")], ["info"])
        for ordinary in ("Pizza House. A delivery fee of $3.99 is included", "Lease agreement. Tenant to provide IRS Form W-9. A delivery charge of $25", "Acme employee handbook. Vacation request form and leave request form",
                         "Jane Doe\nEconomist\n2017 research intern, World Bank\n2015 United Nations volunteer", "An activation fee of $35 is due", "Invoice 12 for the kitchen", "The un head start programme", "Beneficiary name and address: Mark Webb", "Next of kin form", "Certificate of ownership for the car", "an inheritance", ""):
            self.assertEqual(clues.paper(ordinary), [], ordinary)

    @unittest.skipUnless(shutil.which("pdftotext"), "needs pdftotext")
    def test_words_in_a_pdf(self):
        words = "(UNITED NATIONS fund release order, write to un.payments@gmail.com or +44 7911 123456 see https://un-release.example/pay)"
        body = f"BT /F1 8 Tf 20 700 Td {words} Tj ET".encode()
        parts = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>", b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 900 800]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
                 b"<</Length " + str(len(body)).encode() + b">>stream\n" + body + b"\nendstream", b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
        pdf = b"%PDF-1.4\n" + b"".join(b"%d 0 obj%s\nendobj\n" % (i + 1, p) for i, p in enumerate(parts)) + b"trailer<</Root 1 0 R/Size 6>>\n%%EOF\n%%EOF\n%%EOF\n"
        with tempfile.TemporaryDirectory() as d, mock_net(LONG_AGO):
            os.makedirs(os.path.join(d, "documents"))
            with open(os.path.join(d, "case.json"), "w") as f:
                json.dump({"name": "Mark Webb"}, f)
            with open(os.path.join(d, "documents", "a.pdf"), "wb") as f:
                f.write(pdf)
            with open(os.path.join(d, "documents", "empty.pdf"), "wb") as f:
                f.write(b"%PDF-1.4 nothing")
            got = {x["file"]: x for x in enrich.document_checks(d)}
        self.assertEqual(got["a.pdf"]["urls"], ["https://un-release.example/pay"])
        self.assertIn("un.payments@gmail.com", str(got["a.pdf"]["facts"]))
        self.assertEqual(levels(got["a.pdf"]).count("bad"), 2)
        self.assertIn("saved in 3 steps", text_of(got["a.pdf"]))
        self.assertNotIn("bad", levels(got["empty.pdf"]))

    def test_pictures_of_documents_use_what_was_read(self):
        with tempfile.TemporaryDirectory() as d, mock_net():
            for sub in ("documents", "results"):
                os.makedirs(os.path.join(d, sub))
            with open(os.path.join(d, "documents", "id.jpg"), "wb") as f:
                f.write(b"picture")
            for name, what in (("case.json", {}), ("results/photos.json", {"read": {enrich.sha256(os.path.join(d, "documents", "id.jpg")): {"text": "Interpol fund release order"}}})):
                with open(os.path.join(d, name), "w") as f:
                    json.dump(what, f)
            self.assertIn("bad", levels(enrich.document_checks(d)[0]))
        self.assertEqual([f["level"] for f in dashboard.read_flags({"text": "Interpol fund release order"}, {})], ["bad"])


class Warnings(unittest.TestCase):
    def test_france_and_belgium(self):
        with mock_net(LONG_AGO):
            on, read = traces.official_lists(["french-fake-7.example", "belgian-fake-9.example", "second-3.example", "scam-mail.example", "gmail.com", "shop.example"])
        self.assertEqual({h: [n.split(" (")[1][:4] for n in names] for h, names in on.items() if names}, {"french-fake-7.example": ["AMF)"], "scam-mail.example": ["AMF)"], "belgian-fake-9.example": ["FSMA"], "second-3.example": ["FSMA"]})
        self.assertEqual(read, len(traces.OFFICIAL))

    def test_norton_and_surbl_count_with_the_other_filters(self):
        surbl = "https://dns.google/resolve?name=shop.example.multi.surbl.org&type=A"
        for routes, level in (({"https://safeweb.norton.com/": page({"rating": "b"})}, "warn"), ({surbl: page({"Answer": [{"data": "127.0.0.8"}]})}, "warn"),
                              ({"https://safeweb.norton.com/": page({"rating": "b"}), surbl: page({"Answer": [{"data": "127.0.0.72"}]})}, "bad"), ({surbl: page({"Answer": [{"data": "127.0.0.1"}]})}, None), ({}, None)):
            with mock_net({**LONG_AGO, **routes}):
                r = enrich.link_checks({"links": ["shop.example"]})[0]
                checks = {c["name"]: c["status"] for c in enrich.CHECKS}
            self.assertEqual([s["level"] for s in r["signals"] if "safety filter" in s["text"]], [level] if level else [], routes)
            self.assertEqual(checks["SURBL shop.example"], "error" if "127.0.0.1'" in str(routes) else "ok")


class Compressed(unittest.TestCase):
    def test_answers_that_come_compressed(self):
        squeezed, big = gzip.compress(b'{"a": 1}'), gzip.compress(b"0" * 100_000)
        self.assertEqual(enrich.unpacked(squeezed, {"Content-Encoding": "gzip"}, 1000), b'{"a": 1}')
        self.assertEqual(enrich.unpacked(squeezed, {}, 1000), squeezed)
        self.assertEqual(enrich.unpacked(b"not really", {"Content-Encoding": "gzip"}, 1000), b"not really")
        self.assertEqual(len(enrich.unpacked(big, {"Content-Encoding": "gzip"}, 1000)), 1000)   # never more than was asked for


class MoreProfiles(unittest.TestCase):
    def look(self, site, user="markw"):
        with tempfile.TemporaryDirectory() as d, mock_net({"https://api.github.com/users/": (404, {}, {}), "https://www.reddit.com/user/": (404, {}, {}), **ACCOUNTS[site]}):
            os.makedirs(os.path.join(d, "images"))
            return enrich.profile_checks({"usernames": [user]}, d)[0]

    def test_places_and_countries(self):
        for site, place, country in (("Disqus", "Leeds, UK", "GB"), ("Untappd", "Leeds, UK", "GB"), ("osu!", "Leeds", "GB"), ("DeviantArt", None, "GB")):
            p = self.look(site)
            self.assertEqual(p["country"], country, site)
            if place:
                self.assertEqual(p["place"], place, site)
        self.assertEqual(self.look("DeviantArt")["age"], 45)

    def test_a_first_post_is_not_the_day_the_account_was_made(self):
        self.assertEqual(self.look("WordPress")["created"], "2009-05-05")
        self.assertNotIn("Created", [f["label"] for f in self.look("WordPress")["facts"]])


if __name__ == "__main__":
    unittest.main()
