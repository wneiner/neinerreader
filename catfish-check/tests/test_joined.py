"""Tests for the fifth round: every claim next to what speaks for and against it, new sources, and the mistakes a second reader found."""

import email
import json
import os
import re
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
import claims  # noqa: E402
import clues  # noqa: E402
import common  # noqa: E402
import correlate  # noqa: E402
import dashboard  # noqa: E402
import enrich  # noqa: E402
import profiles  # noqa: E402
import selfcheck  # noqa: E402
import sites  # noqa: E402
import sources  # noqa: E402
import traces  # noqa: E402
from mock_services import dns_reply  # noqa: E402
from test_checks import levels, mock_net, text_of  # noqa: E402
from test_deeper import LONG_AGO  # noqa: E402
from test_sources import page  # noqa: E402

RULES = {"independent": dashboard.independent, "rare": dashboard.rare_handle}


def day_ago(n):
    return (datetime.now() - timedelta(days=n)).date().isoformat()


def build(case, enrich_=None, chat_=None, phone=None, email=None, images=(), identity=None, linked=()):
    """The claim table, through the same collectors the page uses."""
    e = enrich_ or {}
    rows = claims.build(case, e, chat_, phone, email, list(images), identity or {}, list(linked), dashboard.collect_names(case, e, phone), dashboard.collect_places(case, e, phone, chat_, images), RULES)
    return {r["claim"]: r for r in rows}


def account(platform, handle="mark_w88", **more):
    return dict({"platform": platform, "handle": handle, "url": "", "name": "", "place": "", "country": "", "created": "", "links": [], "proven": [], "bio": "", "zone": "", "job": ""}, **more)


class Claims(unittest.TestCase):
    def test_a_name_backed_and_a_name_contradicted(self):
        good = build({"name": "Mark Webb"}, {"profiles": [account("X", name="Mark Webb")], "email": {"names": [{"source": "Gravatar", "name": "Mark Webb"}]}})["Name"]
        self.assertEqual((good["verdict"], good["against"], good["fits"]), ("quiet", [], []))   # they typed in both themselves
        caller = {"twilio": {"caller_name": "WEBB,MARK"}}
        self.assertEqual(build({"name": "Mark Webb"}, phone=caller)["Name"]["verdict"], "good")   # that one is kept by the phone company
        bad = build({"name": "Mark Webb"}, {"profiles": [account("X", name="Peter Lind")], "email": {"names": [{"source": "Gravatar", "name": "Peter L."}]}})["Name"]
        self.assertEqual((bad["verdict"], len(bad["against"])), ("bad", 1))   # one name, two sources
        self.assertTrue(bad["against"][0].startswith("Peter Lind: "))
        one = build({"name": "Mark Webb"}, {"profiles": [account("X", name="Peter Lind"), account("Steam", name="Peter Lind")]})["Name"]
        self.assertEqual(one["verdict"], "warn")   # one username is one source, on however many sites
        playful = build({"name": "Mark Webb"}, {"profiles": [account("Flickr", name="Night Owl"), account("Steam", name="Blue Sky")]})["Name"]
        self.assertEqual((playful["verdict"], len(playful["against"])), ("warn", 2))
        short = build({"name": "Michael Brown"}, {"profiles": [account("X", name="Mike"), account("Steam", "mbrown_77", name="Mikey")]})["Name"]
        self.assertEqual(short["verdict"], "quiet")
        papers = build({"name": "Mark Webb"}, {"documents": [{"file": f"{i}.pdf", "author": "Maria Lopez"} for i in range(3)]})["Name"]
        self.assertEqual((papers["verdict"], papers["against"]), ("warn", ["Maria Lopez: Documents (0.pdf, 1.pdf, 2.pdf)"]))   # one clerk

    def test_strangers_with_a_common_username_do_not_count(self):
        row = build({"name": "Jack Miller", "location": "Denver, CO"}, {"profiles": [account(s, "jack", name=n, place="x", country=c) for s, n, c in (("X", "Jack Neel", "GB"), ("Steam", "Jackie Wu", "CN"), ("Trello", "Jack Miller", "US"))]})
        self.assertEqual((row["Name"]["verdict"], row["Name"]["against"], row["Name"]["fits"]), ("none", [], []))
        self.assertIn("3 accounts with the same common username", row["Name"]["open"][0])
        self.assertEqual(row["Where they live"]["verdict"], "none")
        tied = build({"name": "Jack Miller"}, {"profiles": [account("X", "jack", name="Jack Neel")]}, identity={"tied": ["X @jack"]})["Name"]
        self.assertEqual(tied["verdict"], "warn")   # but the one with their photo does

    def test_age(self):
        said = {"told": [{"label": "Age", "quotes": [{"text": "I am 45 years old"}]}]}
        born = f"{datetime.now().year - 60}-01-01"
        passport = {"mrz": {"valid": True, "fields": [{"label": "Born", "value": born}]}}
        row = build({}, dict(passport, profiles=[account("Tinder", age=44)]), said)["Age"]
        self.assertEqual((row["said"], row["verdict"], len(row["fits"]), len(row["against"])), ("45", "warn", 0, 1))
        two = {"told": [{"label": "Age", "quotes": [{"text": "I am 45 years old"}, {"text": "I'm 52, my dear"}]}]}
        row = build({}, {"profiles": [account("Tinder", age=52)]}, two)["Age"]
        self.assertEqual((row["said"], row["verdict"], row["open"]), ("45 and 52", "warn", ["Tinder @mark_w88 says 52, which fits only one of them"]))
        past = {"told": [{"label": "Age", "quotes": [{"text": "I got divorced when I turned 30."}, {"text": "I'm 52"}]}]}
        self.assertEqual(build({}, {"profiles": [account("Tinder", age=52)]}, past)["Age"]["verdict"], "quiet")
        both = build({}, {"profiles": [account("Tinder", age=36), account("InterPals", age=36)]}, said)["Age"]
        self.assertEqual(both["verdict"], "warn")   # two sites, one username, one source
        self.assertEqual(build({}, dict(passport, mrz=dict(passport["mrz"], valid=False), profiles=[account("Tinder", age=44)]), said)["Age"]["verdict"], "quiet")   # a code that doesn't add up proves nothing
        self.assertEqual(build({}, {"profiles": [account("Tinder", age=44)]})["Age"]["verdict"], "none")
        self.assertNotIn("Age", build({}, {}, said))
        cross = dashboard.cross_checks({}, passport, said, None, [])
        self.assertIn("The birth date in the passport", " ".join(c["text"] for c in cross))

    def test_where_they_live(self):
        case = {"location": "Houston, TX"}
        weak = build(case, {"ibans": [{"valid": True, "country": "Nigeria", "cc": "NG"}]}, phone={"parsed": True, "valid": True, "region": "US", "e164": "+17135550100"})
        self.assertEqual((weak["Where they live"]["verdict"], weak["Where they live"]["against"]), ("quiet", []))   # a phone number or a bank account proves neither
        self.assertEqual(build(case, {"headers": {"ip_country": "US"}})["Where they live"]["verdict"], "good")
        far = build(case, {"profiles": [account("X", place="Lagos", country="NG")], "headers": {"ip_country": "NG"}})["Where they live"]
        self.assertEqual(far["verdict"], "bad")
        sky = build(case, {"weather": {"rows": [{"fits": True}, {"fits": True}, {"fits": False}]}})["Where they live"]
        self.assertEqual((sky["verdict"], sky["fits"], sky["against"]), ("good", ["What they wrote about the weather, the sun or holidays, 2 times"], []))   # one odd remark is a figure of speech
        self.assertIn("didn't fit 1 time", sky["open"][0])
        self.assertEqual(build(case, {"weather": {"rows": [{"fits": False}]}})["Where they live"]["verdict"], "none")
        rain = build(case, {"weather": {"rows": [{"fits": True}, {"fits": False}, {"fits": False}]}})["Where they live"]
        self.assertEqual((rain["verdict"], rain["against"]), ("warn", ["What they wrote about the weather, the sun or holidays, 2 times"]))

    def test_a_volunteer_who_draws_another_country(self):
        row = build({"location": "Munich, Germany"}, {"profiles": [account("OpenStreetMap", place="Kampala, Uganda", country="UG")]})["Where they live"]
        self.assertEqual((row["verdict"], row["open"]), ("none", ["Uganda: OpenStreetMap @mark_w88. Weak on its own"]))

    def test_photos_taken_in_several_countries_are_holidays(self):
        im = lambda f, land, on: {"file": f, "origin": "provided", "land": land, "taken": on, "flags": []}   # noqa: E731
        case, (one, two, old) = {"location": "Houston, TX"}, (day_ago(n) for n in (200, 180, 900))
        self.assertEqual(build(case, images=[im("a", "SE", one), im("b", "SE", two)])["Where they live"]["verdict"], "warn")
        self.assertEqual(build(case, images=[im("a", "SE", one), im("b", "ES", two)])["Where they live"]["verdict"], "none")
        self.assertEqual(build(case, images=[im("a", "SE", one), im("b", "SE", one)])["Where they live"]["verdict"], "none")   # one day out
        self.assertEqual(build(case, images=[im("a", "SE", one), im("b", "SE", old)])["Where they live"]["verdict"], "none")   # people move

    def test_photos_from_before_they_moved(self):
        case = {"location": "Houston, TX"}
        photo = lambda f, on: {"file": f, "origin": "provided", "land": "GB", "gps": [51.5, -0.12], "clock": 1, "taken": on, "flags": []}   # noqa: E731
        for days, want in ((900, []), (100, ["warn", "warn"])):
            ims = [photo("a", day_ago(days)), photo("b", day_ago(days + 20))]
            self.assertEqual([c["level"] for c in dashboard.cross_checks(case, {}, None, None, ims) if c["level"] != "info"], want)
            self.assertNotIn("bad", [r["verdict"] for r in build(case, {"profiles": [account("Flickr", place="London", country="GB")]}, images=ims).values()] if days > 500 else [])
        self.assertTrue(claims.recent({"taken": "2020-05-01"}, {"last": "2020-06-01T10:00:00"}))   # an old chat has photos of its own day
        self.assertFalse(claims.recent({"taken": ""}))

    def test_countries_off_the_short_list(self):
        for place, code, zone in (("Buenos Aires, Argentina", "AR", "America/Argentina/Buenos_Aires"), ("Kingston, Jamaica", "JM", "America/Jamaica"), ("Doha, Qatar", "QA", "Asia/Qatar"), ("Belgrade, Serbia", "RS", "Europe/Belgrade"), ("Santiago, Chile", "CL", ""), ("Jordan, Minnesota", "US", "America/Chicago")):
            self.assertEqual((common.country_of(place), common.home_zone(place)), (code, zone), place)
        far = build({"location": "Doha, Qatar"}, {"headers": {"ip_country": "NG"}, "profiles": [account("X", place="Lagos", country="NG")]})
        self.assertEqual(far["Where they live"]["verdict"], "bad")
        self.assertIn("country can't be told", build({"location": "Springfield"})["Where they live"]["open"][0])

    def test_clocks(self):
        case, summer = {"location": "Lagos, Nigeria"}, "2026-07-01"
        said = [{"offset": 1, "day": "1 Jul"}, {"offset": 1, "day": "2 Jul"}]
        chat_ = {"last": summer, "hours": {"inferred_offset": 1, "claimed_offset": 1, "night_share": 0.3}, "clock_said": said}
        self.assertEqual(build(case, {"headers": {"utc_offset": 1, "date": summer}}, chat_)["Their time zone"]["verdict"], "good")
        case["location"] = "Houston, TX"
        chat_["hours"]["claimed_offset"] = -5
        row = build(case, {"headers": {"utc_offset": 1, "date": summer}}, chat_)["Their time zone"]
        self.assertEqual((row["said"], row["verdict"], len(row["against"])), ("UTC-5", "bad", 3))
        cross = [c for c in dashboard.cross_checks(case, {"headers": {"utc_offset": 1, "date": summer}}, chat_, None, []) if c["level"] == "bad"]
        self.assertTrue(cross[0]["text"].startswith("Two separate clocks agree"))   # both chat clocks hang on one setting, so they count once

    def test_clocks_that_contradict_each_other(self):
        case, day = {"location": "Houston, TX"}, day_ago(20)
        photos = [{"file": f, "origin": "provided", "clock": 1, "taken": day_ago(n), "flags": []} for f, n in (("a", 30), ("b", 60))]
        self.assertEqual(build(case, {"headers": {"utc_offset": -11, "date": day}}, images=photos)["Their time zone"]["verdict"], "warn")
        night = {"last": day, "hours": {"inferred_offset": 3, "claimed_offset": -6, "night_share": 0.4}}
        self.assertEqual(build(case, {}, night, images=photos[:1])["Their time zone"]["verdict"], "warn")   # a night worker with one trip

    def test_a_trip_is_no_lie(self):
        case, day = {"location": "Houston, TX"}, "2026-07-01"
        photo = lambda f, on: {"file": f, "origin": "provided", "clock": 7, "taken": on, "flags": []}   # noqa: E731
        hours = {"inferred_offset": -5, "claimed_offset": -5, "night_share": 0.0}
        row = lambda e, c, ims=(): build(case, e, c, images=ims)["Their time zone"]   # noqa: E731
        trip = {"last": day, "hours": hours, "clock_said": [{"offset": 7, "day": "1 Jul"}]}
        self.assertEqual(row({"headers": {"utc_offset": -5, "date": day}}, trip, [photo("a", day)])["verdict"], "warn")
        wrong_clock = {"last": day, "hours": {"inferred_offset": 0, "claimed_offset": -5, "night_share": 0.4}, "clock_said": [{"offset": 0, "day": "1 Jul"}]}
        self.assertEqual(row({}, wrong_clock)["verdict"], "warn")   # the chat may have been saved on a computer set to another zone
        self.assertEqual(row({}, dict(trip, hours={}), [photo("a", day), photo("b", "2026-07-04")])["verdict"], "warn")   # nothing but the trip to go by
        self.assertEqual([c for c in dashboard.cross_checks(case, {}, trip, None, [photo("a", day), photo("b", "2026-01-04")]) if c["level"] == "bad"], [])
        self.assertNotIn("Their time zone", build(case, {}, {"last": day, "hours": {"inferred_offset": -10, "claimed_offset": -5, "night_share": 0.0}}))   # somebody who only writes in the evening
        apart = {"last": day, "hours": {"inferred_offset": 8, "claimed_offset": -5, "night_share": 0.4}}
        self.assertEqual(claims.agreeing(claims.clocks(case, {"headers": {"utc_offset": 1, "date": day}}, apart, [], set(), dashboard.rare_handle)), [])   # two that disagree with each other as well

    def test_work(self):
        case = {"occupation": "Nurse", "employer": "Rig Co"}
        items = [{"title": "Texas nurses", "status": "found"}, {"title": "US medical registry (NPI)", "status": "not_found", "level": "warn"}, {"title": "Their employer", "status": "not_found", "level": "info"}]
        row = build(case, {"story": {"items": items}, "profiles": [account("Tinder", job="Nurse at Rig Co")]})["Work"]
        self.assertEqual((row["verdict"], len(row["against"]), len(row["open"])), ("warn", 1, 3))
        self.assertIn("wrote themselves", " ".join(row["open"]))   # their own profile is no proof
        self.assertEqual(build(case, {"story": {"items": items[2:]}})["Work"]["verdict"], "none")
        self.assertEqual(build(case, {"story": {"items": items[:1]}})["Work"]["verdict"], "quiet")   # a nurse of that name, not this one

    def test_photos_phone_and_email(self):
        stolen = [{"file": "a.jpg", "origin": "provided", "flags": [{"level": "bad", "tag": "stolen", "text": "This photo is on the list. More"}]}]
        self.assertEqual(build({}, images=stolen)["The photos are of them"]["verdict"], "bad")
        self.assertEqual(build({}, images=[{"file": "a.jpg", "origin": "provided", "flags": []}])["The photos are of them"]["verdict"], "none")
        phone = {"parsed": True, "valid": True, "region": "GB", "e164": "+447911123456", "flags": [{"level": "warn", "tag": "name", "text": "The caller name differs"}]}
        row = build({"location": "Leeds, UK"}, phone=phone)["Phone number"]
        self.assertEqual((row["verdict"], row["thing"]), ("quiet", True))   # the caller's name belongs under "Name"
        row = build({}, email={"address": "a@b.example", "facts": [], "flags": [{"level": "bad", "text": "Email domain was registered 3 days ago"}]})["Email address"]
        self.assertEqual(row["verdict"], "bad")

    def test_a_number_that_turned_up_elsewhere(self):
        phone, name = {"parsed": True, "valid": True, "region": "US", "e164": "+17135550100", "flags": []}, {"name": "Mark Webb", "location": "Houston, TX"}
        listed = {"story": {"items": [{"title": "Scamhaters United: their phone number", "status": "found", "level": "bad", "detail": "1 post on this list of fake profiles mentions it. Look at the photos."}]}}
        row = build(name, listed, phone=phone)["Phone number"]
        self.assertEqual((row["verdict"], row["against"]), ("bad", ["Scamhaters United: 1 post on this list of fake profiles mentions it"]))
        self.assertEqual(dashboard.count_red({"story": listed["story"]}), 1)
        for other, verdict in (("James Carter", "bad"), ("Mark Webb", "warn")):
            row = build(name, phone=phone, linked=[{"title": "Old one", "name": other, "matches": [{"kind": "phone", "strength": "strong", "text": ""}]}])["Phone number"]
            self.assertEqual((row["verdict"], "James" in row["against"][0]), (verdict, other == "James Carter"))
        self.assertEqual(build(name, {"listed": [{"value": "x", "firm": "Fake Capital", "where": "their phone number"}]}, phone=phone)["Phone number"]["verdict"], "bad")

    def test_a_bank_account_does_not_vouch_for_a_stranger(self):
        found = {"ibans": [{"valid": True, "country": "Germany", "cc": "DE"}], "profiles": [account("Chess.com", "jack", country="DE", place="Germany", age=44)]}
        rows = build({"location": "Houston, TX"}, found)
        self.assertEqual((rows["Where they live"]["verdict"], "Age" in rows), ("none", False))
        self.assertEqual([c for c in dashboard.cross_checks({"location": "Houston, TX"}, found, None, None, []) if c["level"] != "info"], [])

    def test_their_own_page_at_work_is_no_proof_against_them(self):
        web = [{"file": f"{i}.jpg", "origin": "provided", "flags": [{"level": "warn", "tag": "elsewhere", "text": "Google found this photo on 1 other web page (linkedin.com). Open it"}]} for i in range(3)]
        row = build({"name": "Mark Webb"}, images=web)["The photos are of them"]
        self.assertEqual((row["verdict"], len(row["open"])), ("none", 3))
        same = [{"title": "old", "name": "Mark Webb", "matches": [{"kind": "photo", "strength": "strong"}]}]
        self.assertEqual(build({"name": "Mark Webb"}, images=web, linked=same)["The photos are of them"]["verdict"], "none")
        self.assertEqual(build({"name": "Mark Webb"}, images=web, linked=[dict(same[0], name="Peter Lind")])["The photos are of them"]["verdict"], "warn")

    def test_a_life_can_be_long(self):
        two = {"told": [{"label": "Marriage", "quotes": []}], "signals": [{"level": "warn", "tag": "story", "text": t} for t in ("They wrote about divorced and about widowed. Both can be true", "They wrote about never married and about a former wife. Both can be true")]}
        self.assertEqual(build({}, {}, two)["Their life"]["verdict"], "warn")

    def test_nothing_told_nothing_shown(self):
        self.assertEqual(build({}), {})
        self.assertEqual(build({"name": "Mark Webb", "location": "Leeds, UK", "occupation": "Nurse"}), {})

    def test_country_codes_of_passports(self):
        self.assertEqual({claims.A3[k] for k in ("USA", "GBR", "D", "NGA")}, {"US", "GB", "DE", "NG"})
        self.assertTrue(set(claims.A3.values()) <= set(common.COUNTRY))
        got = dashboard.collect_places({}, {"mrz": {"valid": True, "nationality": "NGA"}}, None)
        self.assertEqual([(p["country"], p["weak"]) for p in got], [("NG", True)])


class Between(unittest.TestCase):
    """What ties two cases to each other."""
    def index(self, case=None, enrich_=None, chat_=None, images=(), identity=None):
        return dashboard.build_index(dict({"id": "x"}, **(case or {})), list(images), None, {"rows": []}, enrich_, chat_, identity)

    def kinds(self, a, b):
        return sorted((m["kind"], m["strength"]) for m in dashboard.compare_index(a, b))

    def test_money_names_and_ships(self):
        found = {k: [{"value": v}] for k, v in {"accounts": "4412345678", "payees": "Gloria Hensley", "cashtags": "$gloriah7", "ibans": "DE89 3704 0044 0532 0130 00"}.items()}
        a, b = (self.index(chat_={"found": found, "ships": [{"value": "Nordic Crown"}]}) for _ in "ab")
        self.assertEqual(self.kinds(a, b), [("bank", "strong")] * 4 + [("script", "medium")])
        self.assertEqual(self.kinds(a, self.index()), [])

    def test_an_account_there_is_the_username_here(self):
        a = self.index({"usernames": ["mark_w88"]}, identity={"mentions": ["Instagram:peter.lind77", "web:peter.example"], "leads": []})
        self.assertEqual(self.kinds(a, self.index({"usernames": ["peter.lind77"]})), [("account", "medium")])

    def test_papers_and_photo_posts(self):
        a = self.index(enrich_={"documents": [{"emails": ["pay@un.example"], "phones": ["+447911123456"]}]}, images=[{"file": "a", "listed": "https://x.example/post"}])
        b = self.index({"email": "pay@un.example"}, images=[{"file": "b", "listed": "https://x.example/post"}])
        self.assertEqual(self.kinds(a, b), [("email", "strong"), ("photo", "medium")])
        ticket = {"documents": [{"file": "t.pdf", "emails": ["noreply@air.example"], "phones": ["+18002211212"]}]}
        both = [self.index(enrich_=ticket, identity=correlate.connect({}, ticket, [], lambda a, b: False)) for _ in "ab"]
        self.assertEqual(self.kinds(*both), [])
        paper = lambda *v: self.index(enrich_={"documents": [{"emails": [x for x in v if "@" in x], "phones": [x for x in v if "@" not in x]}]})   # noqa: E731
        self.assertEqual(self.kinds(paper("+18002211212", "noreply@air.example"), paper("+18002211212", "noreply@air.example")), [])   # the same airline
        self.assertEqual(self.kinds(paper("+447911123456"), paper("+447911123456")), [("document", "medium")])

    def test_a_first_name_ties_nobody(self):
        named = lambda n: self.index(enrich_={"profiles": [account("X", name=n)]})   # noqa: E731
        self.assertEqual(self.kinds(named("Mike"), named("Michael Chen")), [])
        self.assertEqual(self.kinds(named("Mike Chen"), named("Michael Chen")), [("name", "medium")])

    def test_the_same_small_site_behind_both_addresses(self):
        mail = lambda **more: self.index(enrich_={"links": [dict({"domain": "rig-co.example", "source": "email", "input": "rig-co.example"}, **more)]})   # noqa: E731
        self.assertEqual(self.kinds(mail(rank=None), mail(rank=None)), [("email", "medium")])
        self.assertEqual(self.kinds(mail(rank=900), mail(rank=900)) + self.kinds(mail(), mail()), [])   # known to many, or nobody could say

    def test_an_index_from_before(self):
        old = {k: v for k, v in self.index({"usernames": ["mark_w88"]}).items() if k not in ("payees", "tags", "parcels", "ships", "posts")}
        self.assertEqual(self.kinds(old, self.index()), [])


class Connections(unittest.TestCase):
    def test_the_same_wallet_ties_an_account_to_them(self):
        wallet = "0x742d35Cc6634C0532925a3b844Bc454e4438f44e"
        e = {"profiles": [account("Farcaster", name="Dan R", wallets=[wallet.lower()], url="https://farcaster.xyz/mark_w88")], "wallets": [{"address": wallet}]}
        got = correlate.connect({}, e, [], lambda a, b: False)
        self.assertEqual(len(got["groups"]), 1)
        self.assertIn("have the same crypto wallet", got["groups"][0]["why"][0])
        self.assertEqual(correlate.connect({}, dict(e, wallets=[{"address": "0x" + "1" * 40}]), [], lambda a, b: False)["groups"], [])

    def test_contacts_in_papers_are_leads(self):
        got = correlate.connect({"email": "a@b.example"}, {"documents": [{"file": "x.pdf", "emails": ["a@b.example", "c@d.example"], "phones": ["+447911123456"]}]}, [], lambda a, b: False)
        self.assertEqual([(x["kind"], x["value"], x["from"]) for x in got["leads"]], [("phone", "+447911123456", ["in the document x.pdf"]), ("email", "c@d.example", ["in the document x.pdf"])])


class InTheChat(unittest.TestCase):
    def found(self, *texts):
        rows = "\n".join(f"2026-12-0{i + 1} 09:00 Mark: {t}" for i, t in enumerate(texts))
        out, _ = chat.analyse(chat.parse_text("2026-11-30 09:00 Me: hi\n" + rows), {"chat_them": "Mark", "my_timezone": "America/New_York"})
        return {k: [x["value"] for x in v] for k, v in out["found"].items()}, out

    def test_accounts_and_the_names_on_them(self):
        got, _ = self.found("Routing number 021000021 account number: 4412345678, account name: Gloria M. Hensley", "cash app $gloriah7", "IFSC code SBIN0000001")
        self.assertEqual((got["routings"], got["accounts"], got["payees"], got["cashtags"], got["ifscs"]), (["021000021"], ["4412345678"], ["Gloria M. Hensley"], ["$gloriah7"], ["SBIN0000001"]))
        got, _ = self.found("it costs $20 and $USD", "on account of the rain", "my account 12", "in the name of love")
        self.assertEqual({k for k in got if k in ("accounts", "payees", "cashtags")}, set())
        got, _ = self.found("The house is still in the name of Linda Carter", "I sent flowers, recipient name: Jane Miller", "make the check payable to Memorial Hospital", "The bank said the account is in the name of Linda Carter, my late wife", "Account Name: Coinbase Global, account no 12", "My account name is Mister Funny on Steam", "I have in my account 500000 now", "I hold $BTC on Cash App", "we met on a platform called Hinge")
        self.assertEqual({k for k in got if k in ("accounts", "payees", "cashtags")}, set())
        self.assertEqual(clues.ships([(0, {"text": "we met on a platform called Hinge", "at": None})], lambda m: ""), [])
        mine = clues.payees([(0, {"text": "wire it back, account name: Jane Miller", "sender": "Mark"})], {"Mark": 1, "Jane Miller": 2}, lambda m: "")
        self.assertEqual(mine, [])   # that is you

    def test_an_iban_loses_the_words_behind_it_and_is_no_phone_number(self):
        got, _ = self.found("my account IBAN ES91 2100 0418 4502 0005 1332 BIC CAIXESBBXXX")
        self.assertEqual((got["ibans"], got["swifts"], got.get("phones")), (["ES91 2100 0418 4502 0005 1332"], ["CAIXESBBXXX"], None))
        self.assertEqual((common.true_iban("DE88 3704 0044 0532 0130 00"), common.true_iban("AB12"), common.true_iban(None)), ("", "", ""))

    def test_somebody_elses_account(self):
        says = lambda payee, name="Mark Webb", asked=True: [c["level"] for c in dashboard.cross_checks({"name": name}, {}, {"found": {"payees": [{"value": payee}]}, "patterns": [{"key": "money"}] if asked else []}, None, []) if c.get("tag") == "payee"]   # noqa: E731
        self.assertEqual(says("Gloria Hensley"), ["bad"])
        self.assertEqual(says("Gloria Hensley", asked=False), ["warn"])
        for fine in ("Mark Webb", "Mark A. Webb"):
            self.assertEqual(says(fine), [], fine)
        self.assertEqual(says("Gloria Hensley", ""), [])

    def test_innocent_words(self):
        rx = {p[0]: re.compile(p[3], re.I) for p in chat.PATTERNS}
        for key, texts in {"money": ("I need money to donate to animal groups", "Anything, I need money lol", "I will lend you some money", "Please, I don't need money, I just want to talk", "I could never lend anyone money again", "My brother asked me to lend him some money", "I would never borrow money from a friend", "Could you lend your sister money?", "I need the money for my rent too, everyone does", "Don't send money to anyone"), "investment": ("my passive income lets me go with the flow", "if I make 180 bucks a week I am alright", "I can coach you", "I made 2 friends trading cards at school", "We make 200 pizzas a day", "you make me smile 100 times a day", "You will earn 10 points a day", "Let me guide you through the old town", "start with a book about passive income"),
                           "novideo": ("anything that is classified as country", "I am classified as a genius")}.items():
            for t in texts:
                self.assertFalse(rx[key].search(t), t)
        for key, texts in {"money": ("i need money urgently", "please I need some money", "can you lend me $200", "I need money for my flight", "why don't you send me $300", "please lend my daughter some money", "can I borrow some money"), "investment": ("you can earn 300 daily", "start earning passive income with me", "I made 5000 trading gold", "we make $500 a day", "I will guide you through the platform"), "novideo": ("my location is classified", "that's classified")}.items():
            for t in texts:
                self.assertTrue(rx[key].search(t), t)

    def test_when_it_is_eight_here(self):
        ny, tx = ZoneInfo("America/New_York"), ZoneInfo("America/Chicago")
        clock = lambda *rows: clues.clock_here([(i, {"text": t, "at": datetime.fromisoformat(at)}) for i, (at, t) in enumerate(rows)], tx, ny)   # noqa: E731
        for t in ("It's 10 am here now and I'm in Paris this week", "When it's 8 pm here call me", "Call me when it's 8 pm my time", "if it's 5 pm here what time is it there?", "It's 7 pm here in London"):
            self.assertEqual(clock(("2026-03-02T09:00", t)), [], t)
        home = [(f"2026-03-{d:02d}T21:00", "It's 8 pm here") for d in range(1, 9)]
        self.assertEqual([s["level"] for s in clock(*home, ("2026-04-02T14:00", "it's 7 pm here"), ("2026-04-02T15:00", "it's 8 pm here"))], ["info"])   # a trip after a month at home

    def test_flights_and_ships(self):
        row = lambda t: [(0, {"text": t, "at": datetime(2026, 3, 2)})]   # noqa: E731
        for t in ("I love flying on the Airbus A320", "flying to LA 15 March", "We were boarding a B737", "my flight is in CO 12 days"):
            self.assertEqual(clues.flights(row(t), chat.stamp), [], t)
        self.assertEqual([f["value"] for f in clues.flights(row("My flight is BA 283"), chat.stamp)], ["BA283"])
        for t in ("The vessel I've been on is huge", "I did my MSC Economics", "I ride an MV Agusta", "I joined the vessel Monday"):
            self.assertEqual(clues.ships(row(t), chat.stamp), [], t)
        self.assertEqual([s["value"] for s in clues.ships(row("The captain of the MSC Loreto says hello"), chat.stamp)], ["MSC Loreto"])


class SunAndHolidays(unittest.TestCase):
    def test_the_height_of_the_sun(self):
        for lat, lon, at, height in ((51.48, 0, (2026, 6, 21, 12, 0), 61.96), (29.76, -95.36, (2026, 12, 21, 23, 27), -0.9), (-33.87, 151.2, (2026, 12, 20, 18, 41), -0.8), (6.5, 3.4, (2026, 3, 20, 11, 53), 83.45)):   # noon in Greenwich, sunset in Houston, sunrise in Sydney, noon in Lagos
            self.assertAlmostEqual(clues.sun_height(lat, lon, datetime(*at, tzinfo=timezone.utc))[0], height, delta=0.6)

    def test_verdicts(self):
        for kind, height, climbing, fits in (("sunset", 2, False, True), ("sunset", 2, True, None), ("sunset", 40, False, False), ("sunset", -30, False, False), ("sunrise", 1, True, True), ("dark", -20, False, True), ("dark", 30, True, False), ("dark", 2, False, None),
                                             ("bright", 20, True, True), ("bright", -30, True, False)):
            self.assertIs(clues.sun_verdict(kind, height, climbing), fits, (kind, height))

    def look(self, text, at, routes=None, location="Houston, TX"):
        theirs = [(0, {"text": text, "at": datetime.fromisoformat(at)})]
        seen = clues.the_sky(theirs, ZoneInfo("America/New_York"))
        with mock_net(routes):
            return traces.weather({"location": location}, [], seen), seen

    def test_the_sun_where_they_say_they_live(self):
        out, _ = self.look("watching the sunset, so beautiful", "2026-12-21T18:25")   # 17:25 in Houston
        self.assertEqual((out["rows"][0]["fits"], out["signals"]), (True, []))
        out, _ = self.look("watching the sunset, so beautiful", "2026-12-21T13:00")
        self.assertEqual([s["level"] for s in out["signals"]], ["warn"])
        self.assertIn("above the horizon", text_of(out))
        self.assertIsNone(self.look("watching the sunset, so beautiful", "2026-12-21T13:00", {"https://geocoding-api.open-meteo.com/": page({"results": [{"name": "Birmingham", "latitude": 52.5, "longitude": -1.9, "country_code": "GB", "country": "United Kingdom", "population": 1100000},
            {"name": "Birmingham", "latitude": 33.5, "longitude": -86.8, "country_code": "US", "country": "United States", "population": 200000}]})}, "Birmingham")[0])   # which one?
        for t in ("I am in Spain, the sun is setting", "Enjoying the sunset from the plane", "The sun is shining in my heart", "It's so dark here, a big storm is coming", "it's dark here in the cinema", "Such a beautiful sunset we had on the beach", "we could watch the sunset", "Watching the sunset photos you sent", "my favourite is a beautiful sunrise", "the sun is going down on my career", "I miss watching the sunset with you", "is it dark outside?", "it was dark here yesterday"):
            self.assertEqual(self.look(t, "2026-12-21T13:00")[1], [], t)

    def test_holidays(self):
        days = {"https://date.nager.at/": page([]), "https://date.nager.at/api/v3/PublicHolidays/2026/NG": page([{"date": "2026-10-01", "name": "Independence Day"}]), "https://date.nager.at/api/v3/PublicHolidays/2026/US": page([{"date": "2026-12-25", "name": "Christmas Day"}])}
        out, _ = self.look("Today is a public holiday here", "2026-10-01T09:00", days)
        self.assertEqual((levels(out), out["rows"][0]["fits"]), (["warn"], False))
        self.assertIn("It was one in Nigeria", text_of(out))
        for t in ("It's a public holiday in India today", "It is a bank holiday on Monday", "It's a national holiday next week"):
            self.assertEqual(self.look(t, "2026-10-01T09:00", days)[1], [], t)
        out, _ = self.look("It's a public holiday, so no work", "2026-12-24T22:00", days)   # already Christmas for them, or nearly
        self.assertEqual((levels(out), out["rows"][0]["fits"]), ([], True))
        out, _ = self.look("Today is a public holiday here", "2026-10-01T09:00", {"https://date.nager.at/": page(None), "https://date.nager.at/api/v3/PublicHolidays/2026/US": page([])})
        self.assertEqual(levels(out), ["warn"])   # not knowing about the others changes nothing
        out, _ = self.look("Today is a public holiday here", "2026-10-01T09:00", {"https://date.nager.at/": page(None)})
        self.assertIsNone(out)


class Listed(unittest.TestCase):
    def test_numbers_as_people_write_them(self):
        for text, want in (("+44 (0)20 7946 0123", ["442079460123"]), ("800-555-0147 888-555-0148", ["8005550147", "8885550148"]), ("1 (800) 555-0147, +44 20 7946 0123", ["18005550147", "442079460123"]),
                           ("+1 800 555 0147 +1 888 555 0148", ["18005550147", "18885550148"]), ("8005550147", ["8005550147"]), ("+852 5555 0123", ["85255550123"]), ("none", [])):
            self.assertEqual(traces.phone_numbers(text), want, text)

    def test_the_real_firm_is_not_to_blame(self):
        with mock_net():
            got = traces.on_sec_list({"phone": "+1 646 555 0007"}, {}, [])
        self.assertTrue(got[0]["posing"])
        self.assertIn('posing as the real firm "Fake Capital 7"', dashboard.cross_checks({}, {"listed": got}, None, None, [])[0]["text"])

    def test_contacts_of_fake_firms(self):
        with mock_net():
            got = traces.on_sec_list({"phone": "+1 646 555 0003", "email": "nobody@x.example"}, {"phones": ["(646) 555-0009", "+44 7911 123456"], "emails": ["Info@sec-warned-4.example"]}, [{"file": "a.pdf", "phones": ["+16465550011"], "emails": []}])
        self.assertEqual([(x["firm"], x["where"]) for x in got], [("Fake Capital 3", "their phone number"), ("Fake Capital 9", "a number in the chat"), ("Fake Capital 4", "an email address in the chat"), ("Fake Capital 11", "in the document a.pdf")])
        self.assertEqual([c["level"] for c in dashboard.cross_checks({}, {"listed": got}, None, None, [])], ["bad"] * 4)

    def test_addresses_on_the_french_list(self):
        with mock_net():
            got = traces.on_french_list({"email": "Cheap.Loans+a@gmail.com"}, {"emails": ["someone@scam-mail.example", "honest@real-bank.example", "prenom.nom@gmail.com"]}, [{"file": "a.pdf", "emails": ["desk7@french-fake-7.example"]}], "cheaploans@gmail.com")
            self.assertEqual([(x["value"], x["where"]) for x in got], [("Cheap.Loans+a@gmail.com", "their email address"), ("someone@scam-mail.example", "an email address in the chat"), ("desk7@french-fake-7.example", "in the document a.pdf")])
            self.assertEqual(traces.on_french_list({}, {}, []), [])
        self.assertIn("on the warning list of France's financial regulator (AMF)", dashboard.cross_checks({}, {"listed": got}, None, None, [])[0]["text"])

    def test_their_employer(self):
        with mock_net():
            items = {i["title"]: i for i in enrich.story_checks({"name": "Mark Webb", "employer": "Fake Capital 5, LLC"})["items"]}
            none = {i["title"] for i in enrich.story_checks({"name": "Mark Webb", "employer": "Fake Capital 7"})["items"]}   # the name of an honest firm that somebody posed as
        self.assertEqual(items["US warning list: their employer"]["level"], "warn")
        self.assertNotIn("US warning list: their employer", none)

    def links(self, *urls, routes=None, **more):
        with mock_net({**LONG_AGO, **(routes or {})}):
            return enrich.link_checks({"links": list(urls)}, **more), {c["name"]: c["status"] for c in enrich.CHECKS}

    def test_new_lists(self):
        (eu, bnm, sec, licensed), _ = self.links("eu-warned-3.example", "bnm-warned-3.example", "sec-warned-3.example", "eu-licensed-3.example")
        self.assertIn("(ESMA)", text_of(eu))
        self.assertIn("(BNM)", text_of(bnm))
        self.assertIn("SEC PAUSE list", text_of(sec))
        self.assertIn("licensed crypto firms as Licensed 3 (Austria)", text_of(licensed))

    def test_the_site_behind_their_email_address(self):
        with mock_net():
            theirs = enrich.own_site({"email": "Mark@Rig-Co.example"})
        got, _ = self.links("shop.example", mailed=theirs)
        self.assertEqual([(l["domain"], l["source"]) for l in got], [("shop.example", "you"), ("rig-co.example", "email")])
        with mock_net():
            self.assertEqual([enrich.own_site({"email": x}) for x in ("a@gmail.com", "nonsense", "a@", None, "a@hotmail.co.uk", "a@comcast.net", "a@privaterelay.appleid.com")], [[]] * 7)
        with mock_net({"list:free-email-domains": RuntimeError("gone")}):
            with self.assertRaises(RuntimeError):   # no list, no guessing, and the page says it wasn't checked
                enrich.own_site({"email": "a@rig-co.example"})
        self.assertEqual(len(self.links("https://www.rig-co.example/x", mailed=["rig-co.example"])[0]), 1)

    def test_strangers_marks_on_a_big_site_say_nothing(self):
        marked = {"https://urlscan.io/api/v1/search/?size=20": page({"total": 1, "results": [{"_id": "x", "task": {"tags": ["phishing"]}, "page": {"domain": "shop.example", "title": "Shop"}}]})}
        known = {"https://tranco-list.eu/": page({"ranks": [{"date": "2026-12-22", "rank": 1500}]})}
        self.assertIn("marked it as", text_of(self.links("shop.example", routes=marked)[0][0]))
        self.assertNotIn("marked it as", text_of(self.links("shop.example", routes={**marked, **known})[0][0]))

    def test_a_picture_of_the_site(self):
        uid = "01a29618-a461-74d8-8c98-43e632195709"
        row = lambda **p: {"_id": uid, "task": {"time": "2026-12-21T00:55:34.816Z", "tags": []}, "page": dict({"domain": "shop.example", "url": "https://shop.example/", "status": "200", "title": "Shop"}, **p)}   # noqa: E731
        shot = {"https://urlscan.io/screenshots/": (200, b"\x89PNG" + b"0" * 5000, {})}
        for results, want in (([row()], "sites/shop.example.png"), ([row(status="403")], None), ([row(url="https://elsewhere.example/")], None), ([row(url="https://www.fake-shop.example/")], None), ([{"_id": "../../x"}], None)):
            with tempfile.TemporaryDirectory() as d:
                r = {}
                with mock_net(shot):
                    sites.picture("shop.example", results, r, d)
                self.assertEqual(r.get("shot"), want)
                self.assertEqual(os.path.isdir(os.path.join(d, "sites")), bool(want))
                if want:
                    again = {}
                    sites.picture("shop.example", [], again, d)
                    self.assertEqual(again["shot"], want)   # still there when nobody scanned it lately
                    enrich.tidy_sites(d, [r])
                    self.assertEqual(os.listdir(os.path.join(d, "sites")), ["shop.example.png"])
                    enrich.tidy_sites(d, [])
                    self.assertEqual(os.listdir(os.path.join(d, "sites")), [])

    def test_a_registry_that_knows_no_such_name(self):
        with mock_net({"https://rdap.verisign.com/": (404, {}, {})}):
            self.assertEqual(enrich.rdap_domain("gone.com"), {"unknown": True})
        event = {"events": [{"eventAction": "registration", "eventDate": "1997-09-15T04:00:00Z"}]}
        with mock_net({"https://rdap.verisign.com/": (503, None, {}), "https://rdap.org/domain/": page(event)}):   # busy, so the other one is asked
            self.assertEqual(enrich.rdap_domain("google.com")["registered"].year, 1997)


class Phones(unittest.TestCase):
    def look(self, routes):
        with mock_net(routes):
            out = enrich.phone_checks({"phone": "+1 415 555 2671", "region": "US"})
            return out, {c["name"]: c["status"] for c in enrich.CHECKS}

    def kill(self, view, calls, reports):
        return {"https://lookup.robokiller.com/": page(f'<div id="userReputation"><h3 class="x"> {view} </h3></div><div id="lastCall"><h3>October 3, 2025</h3></div><div id="totalCall"><h3>{calls}</h3></div><div id="userReports"><h3>{reports}</h3></div>')}

    def test_robokiller(self):
        out, _ = self.look(self.kill("Negative", "1,093", 16))
        self.assertIn("1093 calls seen, 16 complaints, last on October 3, 2025", str(out["facts"]))
        self.assertEqual(levels(out), ["warn"])
        self.assertEqual(levels(self.look(self.kill("Positive", "8", 0))[0]), [])
        self.assertEqual(self.look({"https://lookup.robokiller.com/": page("<html>wait</html>")})[1]["RoboKiller"], "error")

    def test_should_i_answer(self):
        rated = lambda words: {"https://www.shouldianswer.com/": page(f"<p>4155552671</p><p>{words}</p><b>9 ratings</b> · most often <b>Scam call</b> (7×)")}   # noqa: E731
        self.assertEqual(levels(self.look(rated("Negative ratings: 8 of 9."))[0]), ["warn"])
        self.assertEqual(levels(self.look(rated("Positive ratings: 18 of 22, 4 negative."))[0]), [])
        self.assertEqual(self.look({"https://www.shouldianswer.com/": page("<p>4155552671</p>new layout")})[1]["Should I Answer"], "error")


class Mistakes(unittest.TestCase):
    """Found by reading the code against ordinary people and ordinary days."""
    def test_two_lists_with_one_file_name(self):
        with mock_net():
            self.assertIn("realexchange1.example", sites.exchanges())
            self.assertIn("0x" + f"{1000:040x}", traces.exchange_names())

    def test_a_username_is_not_a_name(self):
        for words, text, there in (("john.williams", "He called himself John Williams", False), ("john.williams", "his name there is John.Williams, careful", True), ("mark_w88", "ig: mark_w88", True), ("mark_w88", "mark_w880", False),
                                   ("415-555-0132", "call +1 (415) 555 0132 now", True), ("4155550132", "14155550132", True), ("4155550132", "94155550132", False), ("+447911123456", "+44 7911 123456", True), ("a@b.example", "write to a@b.example.", True), ("a@b.example", "aa@b.example", False), ("jw@mail.example", "jw@mail.example.ph", False), ("mark_99", "mark_99-x", False), ("info@x.example", "re-info@x.example", False), ("mark_99", "(mark_99).", True)):
            self.assertIs(traces.holds(words, text), there, (words, text))

    def test_a_filter_that_has_no_answer(self):
        with mock_net({"https://doh.opendns.com/": (200, dns_reply(2), {})}):
            with self.assertRaises(RuntimeError):
                sites.filtered("shop.example", *sites.FILTERS[0])
        self.assertIn("No other filter answered", sites.filter_signal(["Norton"], 1)[0]["text"])
        self.assertIn("The other one asked does not", sites.filter_signal(["Norton"], 2)[0]["text"])

    def test_real_firms_that_sound_like_a_brand(self):
        for d in ("finance.gov.au", "finance.com", "stearn.com", "revolt.tv", "coinledger.io", "steamtrades.com", "investorsteam.com", "telegra.ph", "barclay.com", "whatsapp.net", "amazon.co.uk"):
            self.assertIsNone(sites.imitates(d, enrich.registrable(d)), d)
        for d in ("coinbase.cc", "paypal.ws", "binance.top", "ledger-live.com", "steam-login.com"):
            self.assertEqual(sites.imitates(d, enrich.registrable(d))["level"], "warn", d)

    def test_an_old_or_busy_site_is_no_copy(self):
        for registered, rank, level in (("2005-01-01", None, []), ("2026-11-01", None, ["warn"]), ("2026-11-01", 5000, [])):
            routes = {"https://rdap.org/domain/": page({"events": [{"eventAction": "registration", "eventDate": registered + "T00:00:00Z"}]}), "https://tranco-list.eu/": page({"ranks": [{"rank": rank}] if rank else []})}
            with mock_net(routes):
                r = enrich.link_checks({"links": ["tradingviews.example"]})[0]
            self.assertEqual([s["level"] for s in r["signals"] if "one letter away" in s["text"]], level, (registered, rank))

    def test_coin_collectors_are_no_exchange(self):
        for title in ("Coin collecting for beginners: learn to grade old coins and trade them", "US coins and bullion, market prices"):
            r = {"signals": [], "rank": None}
            with mock_net():
                sites.exchange("coins.example", "coins.example", title, r)
            self.assertEqual(r["signals"], [], title)
        for r, level in (({"signals": [], "rank": None}, ["warn"]), ({"signals": []}, [])):   # without knowing how popular it is, nothing is said
            with mock_net():
                sites.exchange("x.example", "x.example", "Crypto exchange", r)
            self.assertEqual(levels(r), level)

    def test_banks_with_nearly_the_same_name(self):
        import money
        for name, app in (("SOUTHERN BANCORP BANK", None), ("SUN COMMUNITY FEDERAL CREDIT UNION", None), ("THE BANCORP BANK", "Chime"), ("COMMUNITY FEDERAL SAVINGS BANK", "Wise"), ("METABANK", "")):
            self.assertEqual(next((a for rx, a in money.APPS if re.match(rx, name.lower())), None), app, name)

    def test_zones_of_big_countries(self):
        for place, zone in (("Tijuana, Mexico", "America/Tijuana"), ("Guadalajara, Mexico", "America/Mexico_City"), ("Bali, Indonesia", "Asia/Makassar"), ("Cabo San Lucas, Baja California Sur, Mexico", "America/Mazatlan"), ("Tijuana, Baja California, Mexico", "America/Tijuana"), ("Tenerife, Spain", "Atlantic/Canary"), ("Madrid, Spain", "Europe/Madrid"), ("Toronto, Canada", "America/Toronto"), ("Moose Jaw, Canada", "America/Regina"), ("Whitehorse, Canada", ""),
                            ("Logrono, La Rioja, Spain", "Europe/Madrid"), ("Rio Maior, Portugal", "Europe/Lisbon"), ("Ciudad Victoria, Mexico", "America/Mexico_City"), ("Rio de Janeiro, Brazil", "America/Sao_Paulo"), ("Victoria, Australia", "Australia/Sydney")):
            self.assertEqual(common.home_zone(place), zone, place)


class Spelling(unittest.TestCase):
    def test_records_get_plain_letters(self):
        import records
        asked, items = [], []
        with mock_net(), mock.patch.object(enrich, "http", side_effect=lambda url, *a, **k: (asked.append(url), (200, {"Captcha": False, "InmateLocator": []}, {}))[1]):
            for _, run in records.jobs({"records": True}, "José", "García", lambda *a, **k: items.append(a))[:1]:
                run()
            self.assertIn("nameFirst=Jose&nameLast=Garcia", asked[0])
            self.assertEqual(records.jobs({"records": True}, "愛", "山田", lambda *a, **k: items.append(a)), [])
        self.assertEqual((items[-1][0], items[-1][1]), ("Court and prison records", "manual"))

    def test_accents_in_an_announcement(self):
        import records
        rows, items = [["Man charged", "1700000000", "https://www.justice.gov/1", "José García, 52, of Houston"]], []
        with mock.patch.object(records, "announcements", return_value=rows):
            records.press("Jose", "Garcia", {}, lambda *a, **k: items.append(a))
        self.assertEqual(items[0][1], "found")


class Names(unittest.TestCase):
    def test_webmail_writes_no_clock(self):
        for zone, want in (("+0000", None), ("-0600", -6)):
            out = enrich._read_headers(email.message_from_string(f"From: Mark <mark@yahoo.com>\nDate: Tue, 3 Mar 2026 09:12:44 {zone}\nSubject: hi\n\nhello"))
            self.assertEqual(out["utc_offset"], want)

    def test_a_married_name(self):
        found = {"mrz": {"valid": True, "holder": "Anna Kowalski", "fields": []}, "email": {"names": [{"source": "Gravatar", "name": "Anna Kowalski"}]}}
        for name, level, verdict in (("Anna Berg", "warn", "warn"), ("Julia Berg", "bad", "bad")):
            cross = [c for c in dashboard.cross_checks({"name": name}, found, None, None, []) if c["tag"] == "name"]
            self.assertEqual(([c["level"] for c in cross], build({"name": name}, found)["Name"]["verdict"]), ([level], verdict), name)

    def test_first_names_on_a_dating_site(self):
        for a, b in (("Larry", "Lawrence Smith"), ("Nate", "Nathaniel Cole"), ("Frank", "Francis Bell"), ("Hank", "Henry Ford"), ("Mandy", "Amanda Ross"), ("Sandy", "Sandra Webb"), ("Steph", "Stephanie Hall")):
            self.assertIs(common.names_match(a, b), True, a)
        self.assertIsNone(common.names_match("Thibs", "Thibault Roy"))
        for a, b in (("Mark", "Peter Lind"), ("Mark", "Mary Smith"), ("Nate", "Nora Cole")):
            self.assertIs(common.names_match(a, b), False, a)
        for n in common.NICKNAMES:   # every group has its full name first, or the registers are asked for the wrong one
            self.assertGreaterEqual(len(n), 2)


class Registers(unittest.TestCase):
    def test_mike_is_on_the_roll_as_michael(self):
        self.assertEqual([common.forms(n) for n in ("Mike", "Michael", "Zelda", "Bob")], [["Mike", "Michael"], ["Michael"], ["Zelda"], ["Bob", "Robert"]])
        asked = []
        with mock_net(), mock.patch.object(sources, "register", side_effect=lambda url, where, *a: (asked.append(where), [{"first_name": "MICHAEL", "last_name": "BROWN", "city": "Albany"}])[1]):
            items = {i["title"]: i for i in enrich.story_checks({"name": "Mike Brown", "occupation": "lawyer", "location": "Albany, NY"})["items"]}
        self.assertTrue(any("'MIKE%'" in w and "'MICHAEL%'" in w for w in asked))
        self.assertEqual(items["New York lawyers"]["status"], "found")

    def test_strangers_with_common_usernames_are_not_two_sources(self):
        case = {"name": "Jack Miller", "location": "Denver, CO"}
        found = {"profiles": [account("X", "thibault", name="Thibault Roy", country="FR"), account("Steam", "marcus", name="Thibault Roy", country="FR")]}
        self.assertEqual([c for c in dashboard.cross_checks(case, found, None, None, []) if c["level"] != "info"], [])
        one = {"profiles": [account("X", "mark_w99", name="Peter Lind", country="FR"), account("Steam", "mark.w99", name="Peter Lind", country="FR")]}
        self.assertEqual([c["level"] for c in dashboard.cross_checks(case, one, None, None, []) if c["level"] == "bad"], [])   # one username, written in two ways
        self.assertEqual(dashboard.independent([{"source": "a", "handle": "mark_w99", "site": "X"}, {"source": "b", "handle": "mark.w99", "site": "Steam"}]), ["accounts called @mark_w99 (Steam, X)"])


class RealCache(unittest.TestCase):
    def test_made_up_lists_stay_out_of_it(self):
        import mock_services
        with mock.patch.object(enrich, "CACHE", "/real/cache"), mock.patch.object(enrich, "http"), mock.patch.object(enrich, "fetch_list"), mock.patch.object(enrich, "OFFLINE"):
            mock_services.install(enrich)
            self.assertNotEqual(enrich.CACHE, "/real/cache")


class Keys(unittest.TestCase):
    RX = (r"-----BEGIN (RSA |EC |OPENSSH |DSA |PGP |)PRIVATE KEY", r"AKIA[0-9A-Z]{16}", r"sk-(ant-|proj-)?[A-Za-z0-9_\-]{20,}", r"gh[pousr]_[A-Za-z0-9]{36}", r"xox[baprs]-[A-Za-z0-9-]{10,}", r"AIza[0-9A-Za-z_\-]{35}",
          r"(?i)(api[_-]?key|secret|token|password|passwd)\s*[:=]\s*[\"']?[A-Za-z0-9_\-/+=]{16,}")

    def test_nothing_that_looks_like_a_key_in_the_code(self):
        root = os.path.dirname(HERE)
        for folder in (root, HERE):   # a sync or a host that guards against leaked keys would hold the file back
            for name in sorted(os.listdir(folder)):
                if name.endswith((".py", ".sh", ".html", ".js", ".css", ".md", ".txt")):
                    with open(os.path.join(folder, name), encoding="utf-8") as f:
                        text = f.read()
                    self.assertEqual([text[:m.start()].count("\n") + 1 for rx in self.RX for m in re.finditer(rx, text)], [], name)

    def test_the_address_for_disqus_comes_from_the_list(self):
        for sites_ in ([], [{"name": "Disqus", "uri_check": "https://elsewhere.example/{account}"}]):
            with mock_net({"list:wmn-data.json": {"sites": sites_}}), self.assertRaises(RuntimeError):
                profiles.disqus("markw")


class SelfCheck(unittest.TestCase):
    def test_every_site_has_a_known_account(self):
        self.assertEqual({n for n, _ in (*sources.PROFILES, *profiles.MORE)}, set(selfcheck.KNOWN))
        for name, (who, _) in selfcheck.KNOWN.items():
            rx = {**sources.ALPHABET, **profiles.ALPHABET}.get(name)
            if rx:
                self.assertRegex(who.lower(), "^(?:" + rx + ")$", name)
                self.assertRegex(selfcheck.NOBODY, "^(?:" + rx + ")$", name)

    def test_right_wrong_and_silent(self):
        day = datetime(2011, 9, 10, tzinfo=timezone.utc)
        reader = lambda made=day, nobody=None: lambda u: nobody if u == selfcheck.NOBODY else {"url": "x", "created": made, "name": "x"}   # noqa: E731
        self.assertIs(selfcheck.account_right("TradingView", reader()), True)
        self.assertIn("for an account of", selfcheck.account_right("TradingView", reader(day + timedelta(days=9))))
        self.assertIn("nobody has", selfcheck.account_right("TradingView", reader(nobody={"url": "x"})))
        self.assertIn("doesn't find", selfcheck.account_right("TradingView", lambda u: None))
        self.assertIn("another name", selfcheck.account_right("Threads", reader()))
        self.assertEqual([selfcheck.ask(("x", run))[1] for run in (lambda: True, lambda: "no", mock.Mock(side_effect=RuntimeError("busy")))], ["right", "wrong", "none"])

    def test_the_report(self):
        with mock.patch.object(enrich, "internet_down", return_value=False), mock.patch.object(selfcheck, "others", return_value=(("One", lambda: "abc", "b"), ("Two", lambda: "abc", "z"))), mock.patch.object(selfcheck, "KNOWN", {}), mock_net(), mock.patch("builtins.print") as out:
            self.assertEqual(selfcheck.main(), 1)
        text = " ".join(str(c.args[0]) for c in out.call_args_list)
        self.assertIn("✗ Two", text)
        self.assertIn("1 of 2 sources", text)


class Tables(unittest.TestCase):
    def test_the_page_says_both_sides(self):
        with open(os.path.join(os.path.dirname(HERE), "dashboard_template.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertLess(html.index('id="claims-card"'), html.index('id="cross-card"'))
        for verdict in ("bad", "warn", "good", "none", "quiet"):
            self.assertIn(f"{verdict}: [", html[html.index("const VERDICT"):][:340])

    def test_red_findings_between_sources_are_counted(self):
        self.assertEqual(dashboard.count_red({"cross": [{"level": "bad", "text": "x"}, {"level": "warn", "text": "y"}], "chat": {"signals": [{"level": "bad", "text": "z"}]}, "claims": [{"verdict": "bad"}]}), 2)
        json.dumps(build({"name": "Mark Webb"}, {"profiles": [account("X", name="Peter Lind")]}))


if __name__ == "__main__":
    unittest.main()
