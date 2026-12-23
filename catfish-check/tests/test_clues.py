"""Tests for clues in the files and the chat, and for following wallets, links, sites, weather and posting hours one step further."""

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import chat  # noqa: E402
import clues  # noqa: E402
import dashboard  # noqa: E402
import enrich  # noqa: E402
import photos  # noqa: E402
import screens  # noqa: E402
import traces  # noqa: E402
from test_checks import levels, mock_net, text_of  # noqa: E402
from test_sources import page  # noqa: E402

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    Image = None

TESSERACT = shutil.which("tesseract") and Image


def tags(flags):
    return [f.get("tag") for f in flags]


class PhotoFiles(unittest.TestCase):
    def test_where_a_file_name_comes_from(self):
        for name, tag, level in (("shutterstock_1234567.jpg", "stock", "bad"), ("pexels-photo-220453.jpeg", "stock", "bad"), ("stock-photo-smiling-man-12345.jpg", "stock", "bad"), ("FB_IMG_1612345678901.jpg", "saved", "info"),
                                 ("123456789_1012345678901_1234567890123456_n.jpg", "saved", "info"), ("images (3).jpg", "saved", "info"), ("Screenshot_20260101-120000.png", "saved", "info"), ("IMG_4032.HEIC", None, None),
                                 ("IMG-20260101-WA0003.jpg", None, None), ("mark_beach.jpg", None, None), ("alexandra.jpg", None, None), ("PXL_20260101_120000.jpg", None, None)):
            flags, ai = clues.photo_file(name, {})
            self.assertEqual((tags(flags), [f["level"] for f in flags], ai), ([tag] if tag else [], [level] if level else [], ""), name)
        self.assertIn("2021-02-03", clues.photo_file("FB_IMG_1612345678901.jpg", {})[0][0]["text"])
        self.assertEqual(clues.photo_file("ChatGPT Image Mar 3 2026.png", {}), ([], "ChatGPT"))
        self.assertIn("Facebook's hidden mark", clues.photo_file("a.jpg", {"SpecialInstructions": "FBMD0a000a7001"})[0][0]["text"])

    def test_a_phone_that_did_not_exist_yet(self):
        meta = {"Model": "iPhone 13 Pro", "DateTimeOriginal": "2019:06:14 18:22:05"}
        self.assertEqual(tags(clues.photo_file("a.jpg", meta)[0]), ["edited"])
        for ok in ({"DateTimeOriginal": "2021:10:14 18:22:05"}, {"Model": "iPhone 6", "DateTimeOriginal": "2015:01:01 00:00:00"}, {"DateTimeOriginal": "0000:00:00 00:00:00"}, {"Model": "Pixel 45"}, {"DateTimeOriginal": ""}):
            if ok.get("Model") == "Pixel 45":
                continue
            self.assertEqual(clues.photo_file("a.jpg", dict(meta, **ok))[0], [], ok)

    def test_camera_numbers_and_clocks(self):
        self.assertEqual(clues.camera_ids({"SerialNumber": "0123-ABCD-99", "DocumentID": "00000000", "LensSerialNumber": "x"}), ["camera:0123-abcd-99"])
        self.assertEqual([clues.camera_clock({"OffsetTimeOriginal": t}) for t in ("+02:00", "-05:30", "", "Z")], [2, -5.5, None, None])

    def case(self, *metas, location="Houston, TX"):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "images")), os.makedirs(os.path.join(d, "results"))
            for i in range(len(metas)):
                with open(os.path.join(d, "images", f"p{i}.jpg"), "wb") as f:
                    f.write(b"\xff\xd8x%d" % i)
            with open(os.path.join(d, "results", "exif.json"), "w") as f:
                json.dump([dict(m, SourceFile=f"p{i}.jpg") for i, m in enumerate(metas)], f)
            with mock.patch("sys.stderr", io.StringIO()):   # they aren't real pictures, and it says so
                images, _ = dashboard.build_images(d, {"location": location})
        return images, dashboard.cross_checks({"location": location}, {}, None, None, images)

    def test_photo_clocks_and_many_cameras(self):
        year = datetime.now().year - (datetime.now().month < 7)   # last summer
        two = [{"DateTimeOriginal": f"{year}:06:14 18:22:05", "OffsetTimeOriginal": "+08:00"}] * 2
        _, out = self.case(*two)
        self.assertEqual([(c["tag"], c["level"]) for c in out], [("hours", "warn")])
        self.assertIn("UTC+8", out[0]["text"])
        self.assertEqual(self.case(*[dict(two[0], OffsetTimeOriginal="-05:00")] * 2)[1], [])   # Houston in summer
        self.assertEqual([c["level"] for c in self.case(two[0], dict(two[0], OffsetTimeOriginal="-05:00"))[1]], ["info"])
        cams = [{"Make": "Canon", "Model": f"Canon EOS {n}"} for n in (5, 6, 7, 80)]
        self.assertEqual(tags(self.case(*cams)[1]), ["cameras"])
        self.assertEqual(self.case(*cams[:3])[1], [])

    def test_the_same_camera_in_two_cases(self):
        images, _ = self.case({"SerialNumber": "0123-ABCD-99"})
        acc = {"rows": []}
        a, b = (dashboard.build_index({"id": i}, [dict(im, sha256=i) for im in images], None, acc) for i in ("a", "b"))
        self.assertEqual([(m["kind"], m["strength"]) for m in dashboard.compare_index(a, b)], [("photo", "strong")])


def talk(*rows, them="Mark", me="Jamie", gap=60):
    """A chat: (minutes since the start or a datetime, who, text)."""
    start = datetime(2026, 11, 2, 9, 0, 1)
    return [{"at": t if isinstance(t, datetime) or t is None else start + timedelta(seconds=t), "sender": them if who == "T" else me, "text": text} for t, who, text in rows]


class ChatClues(unittest.TestCase):
    def read(self, messages, **case):
        case = dict({"my_timezone": "America/Chicago"}, **case)
        home = chat.zone(chat.home_zone(case.get("location", "")))
        return clues.read_chat(messages, "Mark", case, home, ZoneInfo("America/Chicago"), chat.stamp)

    def test_good_morning_at_night(self):
        at = lambda d, h: datetime(2026, 11, d, h, 5)   # noqa: E731
        night = talk(*[(at(d, 23), "T", "Good morning my dear") for d in range(1, 5)], (at(6, 9), "J", "hi"))
        signals, _, _ = self.read(night, location="Houston, TX")
        self.assertEqual(tags(signals), ["hours"])
        self.assertIn("UTC+3", signals[0]["text"])
        day = talk(*[(at(d, 8), "T", "Good morning my dear") for d in range(1, 5)], (at(6, 9), "J", "hi"))
        self.assertEqual(self.read(day, location="Houston, TX")[0], [])
        self.assertEqual(self.read(night, location="Lagos, Nigeria")[0], [])   # it is morning where they say they are
        self.assertEqual(self.read(night[:2], location="Houston, TX")[0], [])

    def test_leftovers_of_programs_and_templates(self):
        for text in ("Hello [Name], how are you", "Hi {first_name}! I saw your profile", "As an AI language model I can't love", "Certainly! Here is a more romantic version of your message:", "Sure, here's a polished reply: I miss you"):
            self.assertEqual(tags(self.read(talk((0, "T", text), (60, "J", "?")))[0]), ["script"], text)
        for text in ("I work as an AI engineer", "Sure, here is my number", "array[index] is wrong", "Here's a picture of my dog", "Certainly! See you at 8", "My name is Mark"):
            self.assertEqual(self.read(talk((0, "T", text), (60, "J", "?")))[0], [], text)

    def test_another_persons_name(self):
        self.assertIn('"Susan"', text_of({"signals": self.read(talk((0, "T", "Good morning Susan, I miss you"), (60, "J", "who?")))[0]}))
        for text in ("Good morning Jamie", "Good morning James", "Hello Dear", "Hi Sunday is good", "Thanks Mark said yes", "Hello Beautiful", "I love you so much", "Dear God"):
            self.assertEqual(self.read(talk((0, "T", text), (60, "J", "ok")))[0], [], text)
        self.assertEqual(self.read(talk((0, "T", "Good morning Susan"), (60, "J", "ok"), me="Me"))[0], [])   # we don't know your name
        self.assertEqual(self.read(talk(*[(i * 60, "T", "Good morning Susan") for i in range(8)], (999, "J", "ok")))[0], [])   # a nickname by now

    def test_faster_than_anyone_types(self):
        long = "This is a rather long message that somebody would need a minute or two to type on a phone, and it goes on and on until it has more than one hundred and fifty characters in it. "
        fast = talk(*[x for i in range(3) for x in ((i * 600 + 1, "J", "hey"), (i * 600 + 7, "T", long + str(i)))])
        self.assertIn("faster than anyone can type", text_of({"signals": self.read(fast)[0]}))
        slow = talk(*[x for i in range(3) for x in ((i * 600 + 1, "J", "hey"), (i * 600 + 97, "T", long + str(i)))])
        self.assertEqual(self.read(slow)[0], [])
        minutes = [dict(m, at=m["at"].replace(second=0)) for m in fast]   # an export without seconds can't show it
        self.assertEqual(self.read(minutes)[0], [])

    def test_the_same_text_twice(self):
        text = "I have been thinking about you all day and I believe God has a plan for the two of us together"
        self.assertIn("more than once", text_of({"signals": self.read(talk((0, "T", text), (500, "J", "ok"), (9000, "T", text.upper() + "!!")))[0]}))
        self.assertEqual(self.read(talk((0, "T", "good night"), (500, "J", "ok"), (9000, "T", "good night")))[0], [])

    def test_stories_that_do_not_fit(self):
        def story(*texts):
            signals, told, _ = self.read(talk(*[(i * 100, "T", t) for i, t in enumerate(texts)], (9999, "J", "ok")))
            return [s for s in signals if s.get("tag") == "story"], {t["label"]: [q["text"] for q in t["quotes"]] for t in told}
        hit, told = story("I am 45 years old and divorced", "my son is 12", "I'm 52, still young at heart")
        self.assertIn("45", hit[0]["text"])
        self.assertIn("52", hit[0]["text"])
        self.assertEqual(sorted(told), ["Age", "Children", "Marriage"])
        for texts in (("I'm 45 minutes away", "I am 30 years old"), ("I am 44", "I turn 45 next month"), ("I'm 20 km from home", "I'm 33"), ("I have a daughter", "my daughter is 5"), ("my sister in law is here", "I am an only child")):
            self.assertEqual(story(*texts)[0], [], texts)
        self.assertEqual(len(story("I am an only child", "my brother called")[0]), 1)
        self.assertEqual(len(story("I don't have kids", "my son is sick, he needs surgery")[0]), 1)
        self.assertEqual(len(story("my late wife died in 2019", "my ex-wife took everything")[0]), 1)

    def test_keyboards_and_spelling_are_only_mentioned(self):
        signals, _, _ = self.read(talk(*[(i * 60, "T", "Hello my dear，how are you today。") for i in range(4)], (999, "J", "ok")))
        self.assertEqual([s["level"] for s in signals], ["info"])
        uk = talk((0, "T", "What is your favourite colour?"), (60, "T", "My mum lives there"), (99, "J", "ok"))
        self.assertEqual([s["level"] for s in self.read(uk, location="Dallas, TX")[0]], ["info"])
        self.assertEqual(self.read(uk, location="Leeds, UK")[0], [])

    def test_what_they_said_about_the_weather(self):
        texts = {"It's snowing here": "snow", "it is raining outside": "rain", "It's so hot today": "hot", "it's freezing here": "cold", "Is it snowing there?": None, "It was raining yesterday": None, "you are hot": None, "It's hot gossip": None, "it's cold in your city": None}
        for text, kind in texts.items():
            self.assertEqual([w["kind"] for w in self.read(talk((0, "T", text), (60, "J", "ok")))[2]], [kind] if kind else [], text)

    def test_a_chat_without_dates(self):
        out, _ = chat.analyse(talk((None, "T", "I am 45 years old"), (None, "J", "ok"), (None, "T", "Hello [Name]")), {"chat_them": "Mark"})
        self.assertEqual(out["told"][0]["quotes"][0]["n"], 1)
        self.assertIn("script", tags(out["signals"]))
        self.assertEqual(out["weather"], [])

    def test_how_common_a_name_is(self):
        self.assertGreater(clues.how_common("James", "Smith"), 20000)
        self.assertLess(clues.how_common("Mark", "Webb"), 3000)
        self.assertIsNone(clues.how_common("Xqz", "Smith"))


class Weather(unittest.TestCase):
    def look(self, said, days, **case):
        first = datetime(2026, 11, 2)
        daily = {"time": [(first + timedelta(days=i)).date().isoformat() for i in range(len(days))], **{k: [d[i] for d in days] for i, k in enumerate(("temperature_2m_min", "temperature_2m_max", "precipitation_sum", "snowfall_sum"))}}
        rows = [{"at": (first + timedelta(days=d, hours=12)).isoformat(), "kind": k, "text": f"it is {k} here", "n": i + 1, "here": True} for i, (d, k) in enumerate(said)]
        with mock_net({"https://archive-api.open-meteo.com/": page({"daily": daily})}):
            return traces.weather(dict({"location": "Houston, TX"}, **case), rows)

    def test_snow_that_was_not_there(self):
        warm = [(18, 25, 0, 0)] * 6
        self.assertEqual(levels(self.look([(2, "snow")], warm)), ["warn"])
        self.assertEqual(levels(self.look([(2, "rain")], warm)), [])          # a single shower proves nothing
        self.assertEqual(levels(self.look([(1, "rain"), (4, "rain")], warm)), ["warn"])
        self.assertEqual(self.look([(2, "rain")], [(18, 25, 0, 0)] * 3 + [(18, 25, 9, 0)] * 3)["rows"], [])   # it rained the next day, and their day may differ from ours
        self.assertEqual(levels(self.look([(1, "hot"), (2, "hot"), (3, "hot")], warm)), ["info"])
        cold = self.look([(1, "hot"), (3, "hot")], [(-3, 4, 0, 1)] * 6)
        self.assertEqual((levels(cold), [r["fits"] for r in cold["rows"]]), (["warn"], [False, False]))

    def test_only_a_town_can_be_compared(self):
        for place in ("Texas", "United States", "", "Atlantis, TX"):
            with mock_net():
                self.assertIsNone(traces.weather({"location": place}, [{"at": "2026-11-04T10:00:00", "kind": "snow", "text": "x", "n": 1}]), place)
        self.assertIsNone(self.look([], []))


ME, SHOP = "TQn9Y2khEsLJW1ChVWFMSMeRDow5KcbLSE", "TV6MuMXfmLbBqPZvBHdwFsDnQeVfnmiuSi"


class Money(unittest.TestCase):
    def wallet(self, address, routes=None):
        with mock_net(routes):
            return enrich.wallet_checks({"wallets": [address]})[0]

    def flow(self, moves, tag=""):
        rows = [{"type": "Transfer", "from": a, "to": b, "value": str(int(v * 1e6)), "block_timestamp": 1} for a, b, v in moves]
        return self.wallet(ME, {f"https://api.trongrid.io/v1/accounts/{ME}/transactions/": page({"data": rows}), f"https://apilist.tronscanapi.com/api/account/tag?address={SHOP}": page({"publicTag": "Binance-Hot 2"}),
                                f"https://apilist.tronscanapi.com/api/account/tag?address={ME}": page({"publicTag": tag})})

    def test_where_the_money_went(self):
        w = self.flow([(f"Tvictim{i}", ME, 500) for i in range(12)] + [(ME, SHOP, 5000), (ME, "TnextHop1", 900), ("Tdust", ME, 0.01)])
        self.assertIn("$6,000 from 12 wallets", [f["value"] for f in w["facts"]])
        self.assertIn("went on to an account at Binance", text_of(w))
        self.assertIn("12 different wallets paid into this one", text_of(w))
        self.assertEqual(w["next"], ["TnextHop1"])   # the exchange's own wallet would tie strangers together
        own = self.flow([("Ta", ME, 500)], tag="Binance-Hot 5")
        self.assertIn("This address belongs to Binance", text_of(own))
        self.assertNotIn("Dollar coins received", [f["label"] for f in own["facts"]])

    def test_a_frozen_wallet(self):
        self.assertIn("Tether has frozen", text_of(self.wallet(ME, {"https://api.trongrid.io/wallet/triggerconstantcontract": page({"constant_result": ["0" * 63 + "1"]})})))
        self.assertNotIn("frozen", text_of(self.wallet(ME)))
        self.assertEqual(traces.tron_hex("TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t"), "a614f803b6fd780986a42c78ec9c7f77e6ded13c")
        with mock_net({"https://api.trongrid.io/wallet/triggerconstantcontract": page({"result": {"code": "BANDWITH_ERROR"}})}):
            enrich.wallet_checks({"wallets": [ME]})
            self.assertEqual([c["status"] for c in enrich.CHECKS if c["name"].startswith("Frozen")], ["error"])

    def test_ethereum_counts_only_real_dollar_coins(self):
        eth, other = "0x742d35Cc6634C0532925a3b844Bc454e4438f44e", "0x" + "1" * 40
        coin = lambda addr: {"token": {"symbol": "USDT", "address_hash": addr}, "total": {"value": "900000000", "decimals": "6"}, "from": {"hash": other}, "to": {"hash": eth}}   # noqa: E731
        w = self.wallet(eth, {f"https://eth.blockscout.com/api/v2/addresses/{eth}/token-transfers": page({"items": [coin("0xdAC17F958D2ee523a2206206994597C13D831ec7"), coin("0x" + "9" * 40)]})})
        self.assertIn("$900 from 1 wallet", [f["value"] for f in w["facts"]])

    def test_bitcoin_owner_and_other_coins(self):
        btc = "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa"
        self.assertIn("belongs to Kraken", text_of(self.wallet(btc, {"https://www.walletexplorer.com/": page({"found": True, "label": "Kraken.com"})})))
        self.assertIn("1.5000 LTC", [f["value"] for f in self.wallet("LcHKx7oEb2GbiMZPGmbgt4D1VnZRZHwkbh")["facts"]])
        self.assertIn("2.0000 SOL", [f["value"] for f in self.wallet("9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM")["facts"]])
        self.assertIn("no record", text_of(self.wallet("rEb8TK3gBgk5auZkwc6sHnwrGVJH8DuaLh")))

    def test_the_bank_behind_an_iban(self):
        with mock_net():
            out = {r["cc"]: text_of(r) for r in enrich.iban_checks({"ibans": ["DE89370400440532013000", "NL91 ABNA 0417 1643 00", "GB33BUKB20201555555555", "DE00"]})}
        self.assertIn("The account is at ABN AMRO", out["NL"])
        self.assertTrue(traces.routing("021000021"))
        self.assertFalse(traces.routing("123456789"))

    def test_two_cases_that_pay_the_same_place(self):
        base = dashboard.build_index({"id": "a"}, [], None, {"rows": []})
        a, b = dict(base, wallets=["Tone"], next=["Tshared"]), dict(base, wallets=["Ttwo"], next=["Tshared"])
        self.assertEqual([(m["kind"], m["strength"]) for m in dashboard.compare_index(a, b)], [("wallet", "medium")])
        self.assertEqual([(m["kind"]) for m in dashboard.compare_index(dict(base, wallets=["Tshared"]), b)], ["wallet"])


class Links(unittest.TestCase):
    def look(self, link, routes=None, **case):
        with mock_net({"https://rdap.org/domain/": page({"events": [{"eventAction": "registration", "eventDate": "2015-01-01T00:00:00Z"}]}), **(routes or {})}):
            return enrich.link_checks(dict({"links": [link]}, **case))[0]

    def test_invites_and_app_links(self):
        young = str(int((datetime.now(timezone.utc) - timedelta(days=9)).timestamp() * 1000 - 1420070400000) << 22)
        d = self.look("https://discord.gg/abc", {"https://discord.com/": page({"guild": {"id": young, "name": "Crypto Signals VIP"}, "approximate_member_count": 1200})})
        self.assertIn("only 9 days old", text_of(d))
        self.assertIn("about trading, crypto or investing", text_of(d))
        self.assertIn("expired", text_of(self.look("https://discord.com/invite/abc")))
        self.assertIn("isn't the number they gave you", text_of(self.look("https://wa.me/447700900123", phone="+14155550132")))
        self.assertIn("same number they gave you", text_of(self.look("https://api.whatsapp.com/send?phone=14155550132", phone="(415) 555-0132", region="US")))
        self.assertEqual(levels(self.look("https://testflight.apple.com/join/abc")), ["bad"])
        self.assertIn("no longer in the App Store", text_of(self.look("https://apps.apple.com/us/app/x/id123")))
        app = {"trackName": "FX Pro", "sellerName": "Li", "releaseDate": (datetime.now() - timedelta(days=20)).strftime("%Y-%m-%dT00:00:00Z"), "userRatingCount": 3, "primaryGenreName": "Finance"}
        self.assertEqual(levels(self.look("https://apps.apple.com/us/app/x/id123", {"https://itunes.apple.com/": page({"results": [app]})})), ["warn", "warn"])
        self.assertIn("belongs to Peter Lind, not Mark Webb", text_of(self.look("paypal.me/bob", {"https://www.paypal.com/": page('<meta property="og:title" content="Pay Peter Lind using PayPal.Me">')}, name="Mark Webb")))
        self.assertIn("bad", levels(self.look("https://trade.example/app.apk")))

    def test_the_same_invite_in_two_cases_but_not_the_same_app(self):
        def index(link):
            r = self.look(link)
            return dashboard.build_index({"id": link}, [], None, {"rows": []}, {"links": [r]})
        a, b, c = index("https://t.me/fxgroup"), index("https://t.me/fxgroup/"), index("https://t.me/knitting")
        self.assertEqual([m["kind"] for m in dashboard.compare_index(a, b)], ["link"])
        self.assertEqual(dashboard.compare_index(a, c), [])

    def test_official_lists(self):
        for host, who in (("polish-fake-3.example", "CERT Polska"), ("mas-warned-3.example", "(MAS)"), ("mas-second-3.example", "(MAS)"), ("hk-fake-3.example", "(HKMA)"), ("hk-two-3.example", "(HKMA)"), ("phish-3.example", "OpenPhish")):
            r = self.look(host)
            self.assertIn(who, text_of(r), host)
            self.assertEqual("bad" in levels(r), host != "phish-3.example")
        self.assertNotIn("list", text_of(self.look("shop.example")))
        self.assertIn(len(traces.OFFICIAL) + 3, [int(f["value"]) for f in self.look("shop.example")["facts"] if f["label"] == "Official warning lists checked"])

    def test_fake_companies(self):
        row = "Quick Search Url Site Name Status https://www.{}.example Aurevanta Bank Aurevanta Bank active 2026-12-21 23:34 Records 1 to 1 of 1"
        self.assertIn('as "Aurevanta Bank"', text_of(self.look("aurevanta.example", {"https://db.aa419.org/": page(row.format("aurevanta"))})))
        self.assertNotIn("Artists", text_of(self.look("aurevanta.example", {"https://db.aa419.org/": page(row.format("another"))})))

    def scan(self, title, domain="northbank.example"):
        return {"https://urlscan.io/api/v1/search/?size=20": page({"total": 1, "results": [{"page": {"title": title, "domain": domain}, "task": {"tags": ["advance fee fraud", "bank"]}}]})}

    def test_banks_and_copies(self):
        r = self.look("northbank.example", self.scan("North Bank Online"))
        self.assertIn("no US bank insured by the FDIC", text_of(r))
        self.assertIn('marked it as "advance fee fraud"', text_of(r))
        self.assertIn("real address of Bank 7", text_of(self.look("realbank7.example", self.scan("Bank 7 Online", "realbank7.example"))))
        self.assertNotIn("FDIC", text_of(self.look("foodbank.example", self.scan("Leeds Foodbank", "foodbank.example"))))
        twins = {"https://urlscan.io/api/v1/search/?size=100": page({"results": [{"page": {"domain": f"www.copy{i}.example", "title": "North Bank Online"}} for i in range(5)] + [{"page": {"domain": "northbank.example", "title": "North Bank Online"}}]})}
        r = self.look("northbank.example", {**self.scan("North Bank Online"), **twins})
        self.assertIn("5 other sites have exactly the same page title", text_of(r))
        self.assertNotIn("same page title", text_of(self.look("northbank.example", {**self.scan("Just a moment..."), **twins})))

    def test_links_in_photos_are_checked_too(self):
        with mock_net():
            out = enrich.link_checks({"links": ["a-shop.example"]}, ["b-shop.example"], ["https://c-shop.example/x", "a-shop.example"])
        self.assertEqual([(r["domain"], r["source"]) for r in out], [("a-shop.example", "you"), ("c-shop.example", "photo"), ("b-shop.example", "chat")])


class Story(unittest.TestCase):
    def items(self, routes=None, **case):
        with mock_net(routes):
            return {i["title"]: i for i in enrich.story_checks(case)["items"]}

    def test_names(self):
        many, few = (self.items(name=n, location="Houston, TX")["How common the name is"]["detail"] for n in ("James Smith", "Pedro Webb"))
        self.assertIn("says little by itself", many)
        self.assertNotIn("says little by itself", few)
        self.assertNotIn("How common the name is", self.items(name="James Smith", location="Oslo, Norway"))
        general = {"https://en.wikipedia.org/": page({"type": "standard", "title": "Mark Webb", "description": "American general (born 1960)", "extract": "Mark Webb is an American general."})}
        got = self.items(general, name="Mark Webb", occupation="Army general")["Someone well known has this name"]
        self.assertEqual(got["level"], "warn")
        self.assertEqual(self.items(general, name="Mark Webb", occupation="Baker")["Someone well known has this name"]["level"], "info")
        song = {"https://en.wikipedia.org/": page({"type": "standard", "title": "Mark Webb", "description": "Song by a band", "extract": "Mark Webb is a song."})}
        self.assertNotIn("Someone well known has this name", self.items(song, name="Mark Webb"))

    def test_addresses(self):
        where = "99 Nowhere Street, Houston, TX 77001"
        self.assertEqual(self.items(address=where)["The address they gave"]["status"], "not_found")
        found = {"https://geocoding.geo.census.gov/": page({"result": {"addressMatches": [{"matchedAddress": "99 NOWHERE ST", "coordinates": {"x": -95.1, "y": 29.1}}]}})}
        self.assertEqual(self.items(found, address=where)["The address they gave"]["level"], "info")
        depot = {**found, "https://nominatim.openstreetmap.org/search": page([{"type": "post_office", "category": "amenity", "place_rank": 30, "display_name": "Post office", "lat": "1", "lon": "2"}])}
        self.assertIn("a post office there, not a home", self.items(depot, address=where)["The address they gave"]["detail"])
        got = chat.re.findall(chat.FOUND["addresses"], "Send it to 1200 Main Street, Houston TX 77002 please. I have 20 dollars, see 3 Dr Smith")
        self.assertEqual([g[:16] for g in got], ["1200 Main Street"])

    def test_registers_of_other_countries(self):
        rows = {"https://data.brreg.no/": page({"_embedded": {"enheter": [{"navn": "GULF SUBSEA AS", "organisasjonsnummer": "1", "stiftelsesdato": "2001-02-03", "forretningsadresse": {"poststed": "BERGEN"}}]}})}
        got = self.items(rows, employer="Gulf Subsea", location="Bergen, Norway")["Company register of Norway"]
        self.assertEqual(got["results"][0]["sub"], "Bergen · since 2001")
        self.assertEqual(self.items(employer="Gulf Subsea", location="Helsinki, Finland")["Company register of Finland"]["status"], "not_found")
        self.assertFalse(any(t.startswith("Company register of") for t in self.items(employer="Gulf Subsea", location="Houston, TX")))

    def test_reports_on_reddit(self):
        post = {"id": "1", "title": "Scammer using 415-555-0132", "selftext": "", "permalink": "/r/Scams/1", "created_utc": 1700000000}
        near = {"id": "2", "title": "415 call", "selftext": "555", "permalink": "/r/Scams/2"}
        for routes in ({"https://arctic-shift.photon-reddit.com/api/posts/": page({"data": [post, near]})}, {"https://arctic-shift.photon-reddit.com/api/posts/": (500, None, {}), "https://api.pullpush.io/": page({"data": [post, near]})}):
            got = self.items(routes, phone="+1 415 555 0132")["Reports on r/Scams: their phone number"]
            self.assertEqual((got["level"], [r["label"] for r in got["results"]]), ("warn", ["Scammer using 415-555-0132"]))
        self.assertEqual(self.items(phone="+1 415 555 0132"), {})


class PostingHours(unittest.TestCase):
    def clock(self, hours, days=20):
        """An account that posts at these UTC hours every day."""
        start = datetime(2026, 11, 1, tzinfo=timezone.utc)
        posts = [{"created_at": (start + timedelta(days=d, hours=h, minutes=7)).isoformat()} for d in range(days) for h in hours]
        p = {"platform": "Mastodon", "handle": "bob", "url": "https://mastodon.social/@bob", "facts": []}
        with mock_net({"https://mastodon.social/api/v1/accounts/lookup": page({"id": "5"}), "https://mastodon.social/api/v1/accounts/5/statuses": page(posts)}):
            traces.rhythm(p)
        return p.get("clock")

    def test_the_night_gives_the_zone_away(self):
        self.assertAlmostEqual(self.clock([0, 2, 4, 6, 8, 10, 12, 14]), 8, delta=2)    # quiet from 15 to 23 UTC: night in China
        self.assertAlmostEqual(self.clock([14, 16, 18, 20, 22, 0, 2, 3]), -6, delta=2)
        self.assertIsNone(self.clock(range(24)))        # a bot never sleeps
        self.assertIsNone(self.clock([12], days=20))    # too few posts
        self.assertIsNone(self.clock(range(8, 20), days=5))

    def test_only_a_tied_account_counts_against_them(self):
        e = {"profiles": [{"platform": "X", "handle": "bob", "clock": 8.0}]}
        for tied, level in ((["X @bob"], "warn"), ([], "info")):
            out = dashboard.cross_checks({"location": "Houston, TX"}, e, None, None, [], tied)
            self.assertEqual([c["level"] for c in out], [level])
        self.assertEqual(dashboard.cross_checks({"location": "Houston, TX"}, {"profiles": [{"platform": "X", "handle": "bob", "clock": -5.0}]}, None, None, [], []), [])


class Companies(unittest.TestCase):
    def test_who_runs_the_mail(self):
        with tempfile.TemporaryDirectory() as d, mock_net({"https://dns.google/resolve": page({"Status": 0, "Answer": [{"data": "10 mx1.privateemail.com."}]}), "https://login.microsoftonline.com/": page({"NameSpaceType": "Managed", "FederationBrandName": "Acme Oil"})}):
            facts = {f["label"]: f["value"] for f in enrich.email_checks({"email": "x@acme-oil.example"}, d)["facts"]}
            self.assertIn("Namecheap", facts["Email runs on"])
            self.assertEqual(facts["Company name at Microsoft"], "Acme Oil")
            self.assertNotIn("Email runs on", {f["label"] for f in enrich.email_checks({"email": "x@gmail.com"}, d)["facts"]})

    def test_an_address_reported_for_spam(self):
        h = {"origin_ip": "203.0.113.50", "facts": [], "signals": []}
        with mock_net({"https://api.stopforumspam.org/api?json&ip=": page({"success": 1, "ip": {"appears": 1, "frequency": 86, "lastseen": "2026-12-22 01:13:45"}})}):
            enrich.header_reputation(h)
        self.assertEqual(levels(h), ["warn"])


class Faces(unittest.TestCase):
    IMAGES = [{"file": f, "origin": "found" if f.startswith("found") else "provided", "sha256": f} for f in ("a.jpg", "b.jpg", "c.jpg", "found-x-bob.jpg")]

    def test_only_distances_are_kept(self):
        got = photos.compare_faces({"a.jpg": [1.0, 5.0], "b.jpg": [5.2], "c.jpg": []}, lambda x, y: abs(x - y))
        self.assertEqual(got, {"faces": {"a.jpg": 2, "b.jpg": 1, "c.jpg": 0}, "pairs": [["a.jpg", "b.jpg", 0.2]]})

    def test_what_the_distances_say(self):
        one = {"a.jpg": 1, "b.jpg": 1, "c.jpg": 1, "found-x-bob.jpg": 1}
        same = dashboard.face_signals(self.IMAGES, {"faces": one, "pairs": [["a.jpg", "b.jpg", 0.3], ["a.jpg", "c.jpg", 0.4], ["b.jpg", "c.jpg", 0.4]]})
        self.assertEqual(levels({"signals": same}), ["info"])
        other = dashboard.face_signals(self.IMAGES, {"faces": one, "pairs": [["a.jpg", "b.jpg", 0.3], ["a.jpg", "c.jpg", 0.8], ["b.jpg", "c.jpg", 0.58]]})
        self.assertEqual(levels({"signals": other}), ["warn"])
        self.assertIn("Look for yourself", other[0]["text"])
        for looked in ({"faces": dict(one, **{"c.jpg": 2}), "pairs": [["a.jpg", "c.jpg", 0.9]]}, {"faces": one, "pairs": [["a.jpg", "found-x-bob.jpg", 0.9]]}, {"faces": one, "pairs": [["a.jpg", "b.jpg", 0.6]]}):   # a group photo, a stranger's profile, a doubtful one
            self.assertEqual(dashboard.face_signals(self.IMAGES, looked), [])

    def test_a_face_ties_an_account_to_them(self):
        import correlate
        e = {"profiles": [{"platform": "X", "handle": "bob", "url": "https://x.com/bob", "image": "found-x-bob.jpg", "name": "Peter Lind", "created": "2012-01-01"}]}
        got = correlate.connect({"usernames": ["bob"], "name": "Mark Webb"}, e, [dict(im, dhash="", dhash_mirror="") for im in self.IMAGES], dashboard.same_picture, {frozenset(("a.jpg", "found-x-bob.jpg"))}, {"a.jpg": {"handles": ["peter.sails"]}})
        self.assertEqual(got["tied"], ["X @bob"])
        self.assertIn("goes by Peter Lind", text_of(got))
        self.assertEqual([(x["value"], x["from"]) for x in got["leads"]], [("peter.sails", ["written on a.jpg"])])


class Writing(unittest.TestCase):
    def test_flags(self):
        flags = dashboard.read_flags({"mark": "Gettyimages", "qr": ["https://x.example"], "handles": ["bob", "peter.sails"]}, {"usernames": ["Bob"]})
        self.assertEqual([(f["level"], f["tag"]) for f in flags], [("bad", "stock"), ("warn", "qr"), ("info", "written")])
        self.assertEqual(dashboard.read_flags({"handles": ["bob"], "qr": None, "mark": ""}, {"usernames": ["bob"]}), [])

    @unittest.skipUnless(TESSERACT, "needs Tesseract and Pillow")
    def test_reading_a_picture(self):
        with tempfile.TemporaryDirectory() as d:
            im = Image.new("RGB", (900, 700), (30, 60, 90))
            draw = ImageDraw.Draw(im)
            draw.text((40, 40), "@peter.sails", fill="white", font=ImageFont.load_default(40))
            draw.text((300, 500), "gettyimages", fill="white", font=ImageFont.load_default(50))
            im.save(os.path.join(d, "a.png"))
            got = photos.read_picture(os.path.join(d, "a.png"))
            self.assertEqual((got["handles"], got["mark"]), (["peter.sails"], "Gettyimages"))
            Image.radial_gradient("L").save(os.path.join(d, "n.png"))
            self.assertFalse(any(photos.read_picture(os.path.join(d, "n.png")).values()))
            with mock.patch.object(screens, "words", side_effect=subprocess.TimeoutExpired("tesseract", 10)):   # a grainy photo mustn't hold everything up
                self.assertEqual(photos.read_picture(os.path.join(d, "a.png"))["handles"], [])


class Screenshots(unittest.TestCase):
    def test_sides_and_noise(self):
        rows = [(0.4, 0.03, 0.6, 0.05, "Mark"), (0.4, 0.12, 0.6, 0.13, "Today 10:42 AM"), (0.07, 0.15, 0.6, 0.165, "Good morning beautiful"), (0.07, 0.172, 0.5, 0.187, "how are you today"), (0.45, 0.22, 0.93, 0.235, "Fine, thanks! 10:43 AM"),
                (0.08, 0.28, 0.4, 0.295, "Today"), (0.08, 0.301, 0.4, 0.316, "I need $500"), (0.7, 0.33, 0.93, 0.34, "Delivered"), (0.1, 0.95, 0.4, 0.96, "Type a message")]
        self.assertEqual(screens.bubbles(rows), [("them", "Good morning beautiful how are you today"), ("me", "Fine, thanks!"), ("them", "Today I need $500")])
        self.assertEqual(screens.bubbles([(0.5, 0.3, 0.9, 0.32, "hi there")]), [("me", "hi there")])
        self.assertEqual(screens.bubbles([]), [])

    def test_overlapping_screens(self):
        a, b, c, d = ("them", "one is here"), ("me", "two is here"), ("them", "three is here"), ("me", "four is here")
        self.assertEqual(screens.join([[a, b, c], [("me", "two is hexe"), c, d]]), [a, b, c, d])
        self.assertEqual(screens.join([[a, b], [c, d]]), [a, b, c, d])

    @unittest.skipUnless(TESSERACT, "needs Tesseract and Pillow")
    def test_a_whole_screenshot(self):
        with tempfile.TemporaryDirectory() as d:
            im = Image.new("RGB", (780, 1600), "white")
            draw, font = ImageDraw.Draw(im), ImageFont.load_default(32)
            for y, x, fill, ink, text in ((250, 40, (235, 235, 235), "black", "I am on the oil rig until March"), (400, 330, (110, 40, 140), "white", "When do you get home?"), (550, 40, (235, 235, 235), "black", "Please send me gift cards today")):
                box = draw.textbbox((x + 20, y), text, font=font)
                draw.rounded_rectangle((box[0] - 20, box[1] - 16, box[2] + 20, box[3] + 16), 30, fill=fill)
                draw.text((x + 20, y), text, fill=ink, font=font)
            im.save(os.path.join(d, "s.png"))
            out = os.path.join(d, "chat.txt")
            with mock.patch.object(sys, "argv", ["", out, "Mark: x", os.path.join(d, "s.png")]), mock.patch("sys.stdout", io.StringIO()):
                screens.main()
            with open(out, encoding="utf-8") as f:
                self.assertEqual(f.read().splitlines(), ["Mark  x: I am on the oil rig until March", "Me: When do you get home?", "Mark  x: Please send me gift cards today"])


class Script(unittest.TestCase):
    def test_new_options(self):
        script = os.path.join(os.path.dirname(HERE), "catfish-check.sh")
        text = subprocess.run([script, "run", "--help"], capture_output=True, text=True).stdout
        for flag in ("--address", "--chat-image", "--faces", "--image-search"):
            self.assertIn(flag, text)
        self.assertIn("--with-faces", subprocess.run([script, "setup", "--help"], capture_output=True, text=True).stdout)


if __name__ == "__main__":
    unittest.main()
