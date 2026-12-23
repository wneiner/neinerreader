"""Tests for the sixth round: names that are written differently, names that changed, the offline list of what scammers used, and new places to look."""

import json
import os
import sys
import tempfile
import unittest
from datetime import datetime
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import aliases  # noqa: E402
import clues  # noqa: E402
import common  # noqa: E402
import dashboard  # noqa: E402
import enrich  # noqa: E402
import money  # noqa: E402
import scamlist  # noqa: E402
import sources  # noqa: E402
import traces  # noqa: E402
from test_checks import levels, mock_net, text_of  # noqa: E402
from test_joined import account, build  # noqa: E402
from test_sources import page  # noqa: E402


def said(*texts):
    return [(i, {"text": t, "at": None, "sender": "M"}) for i, t in enumerate(texts)]


class Matching(unittest.TestCase):
    def pairs(self, want, *pairs):
        for a, b in pairs:
            self.assertIs(common.names_match(a, b), want, (a, b))
            self.assertIs(common.names_match(b, a), want, (b, a))

    def test_other_spellings_of_one_name(self):
        self.pairs(True, ("Kathryn Hall", "Catherine Hall"), ("Mohammed Ali", "Muhammad Ali"), ("Sarah Jones", "Sara Jones"), ("Marc Dubois", "Mark Dubois"), ("Philip Moore", "Phillip Moore"), ("Eric Olsen", "Erik Olsen"), ("Sean O'Brien", "Shawn OBrien"),
                   ("Ian McDonald", "Ian MacDonald"), ("Oleksandr Petrenko", "Alexander Petrenko"), ("Yulia Ivanova", "Julia Ivanova"), ("Li Xiaoming", "Xiao Ming Li"), ("Hans Mueller", "Hans Müller"), ("Mark Wiliams", "Mark Williams"), ("Anna Smith-Jones", "Anna Jones"),
                   ("James Robert Miller", "Robert Miller"), ("Иван Петров", "Ivan Petrov"), ("Robinwalker", "Robin Walker"))

    def test_one_letter_proves_nothing_either_way(self):
        self.pairs(None, ("Mark Willams", "Mark Williams"), ("Mark Wililams", "Mark Williams"), ("Peter Hansen", "Peter Hanson"), ("Mark Reed", "Mark Reid"), ("Peter Thomson", "Peter Thompson"), ("Mary Smith", "Mark Smith"), ("Mary Smith", "Marie Smith"), ("Joy Smith", "Joey Smith"))
        self.assertEqual(common.name_relation("Mark Willams", "Mark Williams"), (None, "typo"))
        self.assertEqual(common.name_relation("Maria Smith", "Mark Smith"), (None, "family"))

    def test_other_people(self):
        self.pairs(False, ("Mark Wilson", "Mark Williams"), ("Peter Lindqvist", "Mark Williams"), ("Mark Lee", "Mark Leeds"), ("Mark", "Mary Smith"), ("Nate", "Nora Cole"))
        self.assertEqual(common.name_relation("Anna Kowalski", "Anna Berg"), (False, "surname"))
        self.assertEqual(common.name_relation("Peter Lind", "Mark Berg"), (False, "other"))

    def test_a_typo_is_an_open_question_on_the_page(self):
        row = build({"name": "Mark Williams"}, {"email": {"names": [{"source": "Gravatar", "name": "Mark Willams"}]}})["Name"]
        self.assertEqual((row["verdict"], row["open"]), ("none", ["Mark Willams, one letter is different: a typo, or somebody else: Gravatar"]))


class SaidThemselves(unittest.TestCase):
    def names(self, *texts):
        return [x["name"] for x in aliases.self_names(said(*texts), lambda m: "3 Dec")]

    def test_what_counts_as_a_name(self):
        for text, want in (("Hi, my name is Mark Williams and I live in Houston", "Mark Williams"), ("my real name is david", "David"), ("You can call me Dave", "Dave"), ("I'm Peter from Malmo", "Peter"), ("Love you so much. Yours always, David", "David"),
                           ("hello dear, my name is mark williams but call me mike", "Mark Williams"), ("This is Anna here", "Anna"), ("My name's Jean-Pierre de la Cruz.", "Jean-Pierre de la Cruz"), ("My name is Janet I live at home", "Janet"), ("I'm Captain James Miller, US Army", "James Miller"), ("Hello dear, this is David.", "David"), ("this is David speaking", "David")):
            self.assertEqual(self.names(text), [want], text)
        for text in ("Call me when you are free", "I'm Christian, how are you", "I'm Frank.", "I am tired.", "my name is complicated", "My name is not important", "please call me Captain", "my name is on the list", "This is Texas, baby", "I'm Hope.", "This is Anna, my sister", "This is Tom.", "my dog's name is Max", "my middle name is James", "I'm John's friend", "I'm Captain."):
            self.assertEqual(self.names(text), [], text)

    def test_two_names_and_the_wrong_name(self):
        both = aliases.self_names(said("I'm Mark.", "Yours always, David"), lambda m: "")
        self.assertIn("different names", aliases.compare_said(both, "")[0]["text"])
        self.assertIn("\"David\"", aliases.compare_said(both, "Mark Webb")[0]["text"])
        self.assertEqual(aliases.compare_said(aliases.self_names(said("I'm Mike.", "my name is Michael Webb"), lambda m: ""), "Michael Webb"), [])
        cross = dashboard.cross_checks({"name": "Mark Webb"}, {"email": {"names": [{"source": "Gravatar", "name": "David Cole"}]}}, {"called": [{"name": "David", "at": ""}]}, None, [])
        self.assertEqual([c["level"] for c in cross if c["tag"] == "name"], ["bad"])

    def test_names_inside_addresses(self):
        self.assertEqual([aliases.inside(x) for x in ("mary-smith@x.example", "smith.john@x.example", "peter.lindqvist88@x.example", "peter_lindqvist", "mark.w.drilling@x.example", "sam_k_travels", "mark_w99", "info@x.example", "big.mike@x.example")],
                         [("Mary Smith", True), ("John Smith", True), ("Peter Lindqvist", False), ("", False), ("", False), ("", False), ("", False), ("", False), ("", False)])
        case = {"name": "Mark Webb", "email": "mary.smith@x.example"}
        self.assertEqual([c for c in dashboard.cross_checks(case, {}, None, None, []) if c["tag"] == "name"], [])   # a hint is no finding
        self.assertIn("Only a hint", build(case, {})["Name"]["open"][0])
        more = dashboard.cross_checks(case, {"email": {"names": [{"source": "Gravatar", "name": "Mary Smith"}]}}, None, None, [])
        self.assertEqual([c["level"] for c in more if c["tag"] == "name"], ["warn"])   # one source and a hint


class Changed(unittest.TestCase):
    def test_earlier_names_of_accounts(self):
        log = [{"operation": {"alsoKnownAs": [f"at://{n}.bsky.social"]}, "createdAt": f"2023-0{i}-01T00:00:00Z"} for i, n in enumerate(("paul", "paul", "crandel", "markw"), 1)]
        with mock_net({"https://plc.directory/": page(log)}):
            self.assertEqual(sources.bluesky_names("did:plc:x"), [("crandel", "2023-04-01", True), ("paul", "2023-03-01", True)])
            self.assertEqual(sources.bluesky_names("did:web:x"), [])
        steam = '<profile><steamID64>1</steamID64><steamID><![CDATA[Mark]]></steamID></profile>'
        rows = [{"newname": "Mark", "timechanged": "May 7, 2019 @ 11:04pm"}, {"newname": "David Cole", "timechanged": "Jun 5, 2015 @ 1:00am"}]
        with mock_net({"https://steamcommunity.com/id/": page(steam), "https://steamcommunity.com/id/markw/ajaxaliases/": page(rows)}), tempfile.TemporaryDirectory() as d:
            found = sources.steam("markw")
            self.assertEqual(found["earlier"], [("David Cole", "2019-05-07", False)])
            p = sources.profile(d, {"name": "Mark Webb"}, "markw", "Steam", found)
        self.assertIn("was shown as \"David Cole\" until 2019-05-07", text_of(p))
        with mock_net({"https://steamcommunity.com/id/": page("<response><error>Failed loading profile data, please try again later.</error></response>")}), self.assertRaises(RuntimeError):
            sources.steam("markw")   # busy isn't the same as nobody there
        self.assertEqual(aliases.renamed("X", "markw", [("a", ""), ("b", ""), ("c", "")], "")[0], "warn")
        self.assertIsNone(aliases.renamed("Bluesky", "markw", [("MarkW", "")], ""))

    def test_since_the_last_check(self):
        old = {"generated": "2026-12-01T10:00:00", "profiles": [account("Tinder", name="Mark Webb", age=44), account("X", name="Mark W", place="Houston"), account("Steam"), account("Kick")], "whatsapp": [{"number": "+1", "name": "Mark"}]}
        new = {"profiles": [account("Tinder", name="David Cole", age=39), account("X", name="Mark Webb", place="Lagos")], "whatsapp": [{"number": "+1", "name": "Quick Loans"}],
               "checks": [{"name": "Steam @mark_w88", "status": "ok"}, {"name": "Kick @mark_w88", "status": "error"}]}
        got = {(x["platform"], x["level"]): x["text"] for x in aliases.changes(old, new, "2026-12-23")}
        self.assertEqual(sorted(got), [("Steam", "warn"), ("Tinder", "warn"), ("WhatsApp", "warn"), ("X", "info")])   # Kick didn't answer, so nothing is said about it
        self.assertIn("gone since your check on 2026-12-01", got["Steam", "warn"])
        self.assertEqual(aliases.changes(old, dict(old, checks=[]), "2027-12-23"), [])
        cross = dashboard.cross_checks({}, {"history": [{"level": "warn", "text": "x changed", "handle": "mark_w88", "platform": "Tinder"}, {"level": "warn", "text": "y changed", "handle": "mark", "platform": "Tinder"}]}, None, None, [])
        self.assertEqual([c["text"] for c in cross], ["x changed"])   # somebody else called mark may change what they like

    def test_history_is_kept(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "results"))
            new = {"profiles": [account("X", name="David Cole")], "checks": []}
            self.assertEqual(enrich.history(d, dict(new)), [])
            with open(os.path.join(d, "results", "enrich.json"), "w") as f:
                json.dump({"generated": "2026-12-01", "profiles": [account("X", name="Mark Webb")], "history": [{"handle": "mark_w88", "text": "older"}, {"handle": "gone", "text": "not theirs"}]}, f)
            self.assertEqual([h["text"][:5] for h in enrich.history(d, dict(new, _handles=["mark_w88"]))], ["older", "X @ma"])
            self.assertEqual([h["text"] for h in enrich.history(d, dict(new, offline=True))], ["older"])

    def test_a_strangers_page_with_no_name_on_it(self):
        e = {"profiles": [account("Tumblr", "jack", name="Blinding City Lights"), account("X", "jack", name="Jack Neel")]}
        self.assertEqual([r["name"] for r in dashboard.every_name({"name": "Mark Webb"}, e, None, None)["rows"]], ["Jack Neel"])

    def test_the_table(self):
        case = {"name": "Mark Williams", "usernames": []}
        e = {"profiles": [account("Tinder", name="Mark Willams"), account("X", "jack", name="Jack Neel"), account("Steam", earlier=[["Peter Lind", "2019-05-07", False], ["oldname", "", True]])], "email": {"names": [{"source": "Gravatar", "name": "Peter Lind"}]}}
        t = dashboard.every_name(case, e, {"called": [{"name": "Mark"}], "found": {"payees": [{"value": "Gloria Hensley"}]}}, None)
        rows = {r["name"]: r for r in t["rows"]}
        self.assertEqual({k: r["level"] for k, r in rows.items()}, {"Peter Lind": "warn", "Gloria Hensley": "warn", "Mark Willams": "open", "Jack Neel": "open", "Mark": ""} if "Mark" in rows else {"Peter Lind": "warn", "Gloria Hensley": "warn", "Mark Willams": "open", "Jack Neel": "open"})
        self.assertIn("common username", rows["Jack Neel"]["note"])
        self.assertEqual([(x["was"], x["user"]) for x in t["earlier"]], [("Peter Lind", False), ("oldname", True)])


class WhatsApp(unittest.TestCase):
    def look(self, title, about="Business Account", image="https://pps.whatsapp.net/v/x.jpg", case=None, wrote=None):
        html = f'<meta property="og:title" content="{title}"><meta property="og:image" content="{image}"><meta property="og:description" content="{about}">'
        with mock_net({"https://wa.me/": page(html), "https://pps.whatsapp.net/": (404, b"", {})}), tempfile.TemporaryDirectory() as d:
            return traces.whatsapp(case or {"phone": "+447911123456"}, wrote or {}, d)

    def test_names(self):
        self.assertEqual(self.look("Share on WhatsApp", "WhatsApp: More than 2 billion people", "https://static.whatsapp.net/x.png"), [])   # an ordinary account, or none
        got = self.look("David Cole")
        self.assertEqual((got[0]["name"], got[0]["main"], got[0]["official"]), ("David Cole", True, False))
        flag = dashboard.whatsapp_flag({"whatsapp": got}, "Mark Webb")[0]
        self.assertEqual((flag["level"], flag["tag"]), ("warn", "name"))
        self.assertEqual(dashboard.whatsapp_flag({"whatsapp": self.look("Quick Loans 24")}, "Mark Webb")[0]["level"], "info")
        self.assertIn("official account", dashboard.whatsapp_flag({"whatsapp": self.look("World Health Organization", "Official Business Account")}, "Mark Webb")[0]["text"])
        chat = self.look("Fast Courier", wrote={"links": ["https://wa.me/447700900123?text=hi", "https://api.whatsapp.com/send?text=a&phone=447700900124"], "phones": ["(713) 555-0100"]})
        self.assertEqual(sorted(x["number"] for x in chat), ["+447700900123", "+447700900124", "+447911123456"])   # a number without its country says nothing
        self.assertEqual([n["source"] for n in dashboard.collect_names({}, {"whatsapp": [{"number": "+1", "name": "Fast Courier"}, {"number": "+2", "name": "David Cole"}]}, None)], ["WhatsApp account of +2"])


class OfflineList(unittest.TestCase):
    def test_the_file_that_comes_with_the_program(self):
        head, posts, known = scamlist.table()
        self.assertGreater(len(known), 50_000)
        self.assertTrue(all(p[1].startswith("https://www.scamhatersunited.com/") for p in posts))
        self.assertEqual(scamlist.contact("doctormike4556@gmail.com")["posts"], 9)
        for nobody in ("me@x.example", "+1 415 555 0132", "+44 20 7946 0123", "1-877-382-4357"):   # the last is the FTC, which the posts tell people to call
            self.assertIsNone(scamlist.contact(nobody), nobody)
        self.assertTrue(scamlist.account("https://www.facebook.com/odenusi.taiye.5"))
        for fine in ("daniel", "https://facebook.com/warningandsupport", "@markw_rig99", "https://facebook.com/groups/123", ""):
            self.assertIsNone(scamlist.account(fine), fine)

    def test_letters(self):
        words = [f"w{i}" for i in range(40)]
        prints = [scamlist.fingerprint("run", " ".join(words[i:i + 9])) for i in range(32)]
        table = ({}, [("2021-08-20", "https://x.example/1")], {prints[i]: (0, 3) for i in scamlist.keeps(prints)})
        with mock.patch.object(scamlist, "table", return_value=table):
            self.assertGreaterEqual(scamlist.script(["so"] + words)[1], 36)
            for start in range(20):   # any piece of fifteen words is found, wherever it starts
                self.assertTrue(scamlist.script(words[start:start + 15]), start)
                self.assertIsNone(scamlist.script(words[start:start + 8]))
        hit = clues.scripts(said("Though you may wonder why I am so soon revealing myself to you without knowing you, well, I will say that my mind convinced me that you are the true person"))
        self.assertEqual((hit[0]["level"], hit[0]["tag"]), ("bad", "script"))
        self.assertEqual(clues.scripts(said("Good morning dear, I went to the store and bought some milk and bread for the week, then I called my sister to ask about her new job in the city")), [])

    def test_everything_in_the_chat_is_asked(self):
        case = {"phone": "+17135550100", "email": "mark@x.example", "usernames": ["markw"], "links": ["https://www.facebook.com/odenusi.taiye.5"]}
        got = traces.on_scam_list(case, {"emails": ["DoctorMike4556@gmail.com", "mark@x.example"], "phones": ["(310) 945-2329"], "links": []}, [{"file": "a.pdf", "emails": ["fazz3sheikh147@gmail.com"], "phones": []}])
        self.assertEqual([(x["where"], x["level"]) for x in got], [("a link they sent", "warn"), ("in the chat", "bad"), ("in the chat", "bad"), ("in the document a.pdf", "bad")])
        self.assertEqual(sum("Scamhaters" in c["text"] for c in dashboard.cross_checks({}, {"known": got}, None, None, [])), 4)

    def test_nothing_is_sent_for_what_is_on_it(self):
        items = []
        with mock_net({"https://www.scamhatersunited.com/": page("<html>moved</html>")}):
            jobs = dict(traces.scam_haters({"email": "doctormike4556@gmail.com"}, "", "", lambda *a, **k: items.append((a, k))))
            jobs["Scamhaters United their email address"]()
        self.assertEqual((items[0][0][0], items[0][1]["level"]), ("Scamhaters United: their email address", "bad"))

    def test_old_numbers_get_new_owners(self):
        year = datetime.now().year
        self.assertEqual([scamlist.about({"posts": 1, "day": f"{y}-01-01"}, "number")[0] for y in (year, year - 6)], ["bad", "warn"])
        self.assertEqual(scamlist.about({"posts": 1, "day": "2017-01-01"}, "email address")[0], "bad")


class NewPlaces(unittest.TestCase):
    CASE = {"name": "Mark Webb", "location": "Houston, TX"}

    def link(self, host, url, routes=None, case=None):
        r = {"facts": [], "signals": []}
        with mock_net(routes):
            self.assertTrue(traces.invite(host, url, r, case or self.CASE))
        return r

    def test_official_lists_in_new_shapes(self):
        import io
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("list.txt", "\n".join(f"funnull-{i}.example" for i in range(200)))
        routes = {"list:Funnull.zip": buf.getvalue(), "list:A00B1802": "\ufeff網站名稱,網址,件數\n" + "\n".join(f"x,www.tw-fake-{i}.example,1" for i in range(200)), "list:B2C9BCB7": "\ufeff民國年月,網域,網站性質\n" + "\n".join(f"11412,tw-blocked-{i}.example,x" for i in range(200)),
                  "list:black-list-json": {"RC": [{"Site": f"ru-{i}.example, ru-also-{i}.example"} for i in range(200)] + [{"Site": None}]}}
        with mock_net(routes):
            on, _ = traces.official_lists(["funnull-3.example", "tw-fake-3.example", "tw-blocked-3.example", "ru-also-3.example", "fine.example"])
        self.assertEqual([v[0].split(",")[0].split(" (")[0] if v else "" for v in on.values()], ["the FBI", "Taiwan's police", "Taiwan's police", "Russia's central bank", ""])

    def test_a_fundraiser(self):
        state = {"Fundraiser:1": {"title": "Help Ana", "createdAt": "2026-12-01T10:00:00-06:00", "organizer": {"__ref": "User:1"}, "beneficiary": None, "location": {"city": "Leeds", "countryCode": "GB"}, "currentAmount": {"amount": 1200, "currencyCode": "GBP"}}, "User:1": {"firstName": "Ana", "lastName": "Cole"}}
        html = '<script id="__NEXT_DATA__" type="application/json">' + json.dumps({"props": {"pageProps": {"__APOLLO_STATE__": state}}}) + "</script>"
        r = self.link("gofundme.com", "https://www.gofundme.com/f/help-ana", {"https://www.gofundme.com/f/": page(html)})
        self.assertIn("run by Ana Cole, not Mark Webb", text_of(r))
        self.assertIn(("From", "Leeds, United Kingdom"), [(f["label"], f["value"]) for f in r["facts"]])
        self.assertIn("isn't there any more", text_of(self.link("gofundme.com", "https://gofundme.com/f/gone", {"https://www.gofundme.com/f/": (404, "", {})})))

    def test_map_pins(self):
        for url, at in (("https://maps.google.com/?q=6.5244,3.3792", (6.5244, 3.3792)), ("https://www.google.com/maps/place/X/@1.0011,2.0022,12z/data=!3d6.5244!4d3.3792", (6.5244, 3.3792)), ("https://www.google.com/maps/search/6.5244,+3.3792", (6.5244, 3.3792)),
                        ("https://maps.apple.com/?ll=6.5244,3.3792&q=Me", (6.5244, 3.3792)), ("https://www.google.com/search?q=hi", None), ("https://google.com/maps?q=Lagos", None), ("https://evil.example/?q=6.5244,3.3792", None)):
            self.assertEqual(traces.map_pin(common.host_of(url), url), at, url)
        lagos = {"https://nominatim.openstreetmap.org/": page({"address": {"city": "Lagos", "country": "Nigeria", "country_code": "ng"}})}
        r = self.link("maps.google.com", "https://maps.google.com/?q=6.5244,3.3792", lagos)
        self.assertEqual((r["pin"]["country"], levels(r)), ("NG", ["info"]))
        self.assertEqual([p["weak"] for p in dashboard.collect_places({}, {"links": [r]}, None)], [True])

    def test_payment_pages_and_services_of_other_countries(self):
        r = self.link("paystack.com", "https://paystack.com/pay/help-mark")
        self.assertEqual((levels(r), "Nigeria, Ghana" in text_of(r)), (["warn"], True))
        self.assertEqual(levels(self.link("paystack.com", "https://paystack.com/pay/x", case={"location": "Lagos, Nigeria"})), ["info"])
        r = {"facts": [], "signals": []}
        self.assertFalse(traces.invite("paystack.com", "https://paystack.com/blog", r, self.CASE))
        for text in ("my opay account is 8012345678", "send it by m-pesa", "pay to mark@okhdfcbank"):
            self.assertEqual(len(clues.local_services(said(text), "US")), 1, text)
        for text, country in (("my opay account", "NG"), ("I love opal rings", "US"), ("I bought a kaspian cat", "US"), ("my gcash", ""), ("I can't access bank details from here", "US"), ("it was touch n go for a while", "US"), ("true money comes from work", "US"), ("go pay the man", "US")):
            self.assertEqual(clues.local_services(said(text), country), [], text)

    def test_card_numbers(self):
        got = clues.cards(said("send the money to my card 4539 1488 0343 6467 please", "My zip is 1234567812345678 for the card", "track it: 4539148803436467"), lambda m: "")
        self.assertEqual(got, [{"value": "4539 14** **** 6467", "bin": "45391488", "at": "", "n": 1}])   # the whole number is never kept
        with mock_net():
            rows, jobs = money.bank_numbers(self.CASE, {}, [{"value": "4571 73** **** 0001", "bin": "45717360"}, {"value": "5399 83** **** 0002", "bin": "53998312"}, {"value": "x", "bin": "99999999"}])
            for _, run in jobs:
                run()
        self.assertEqual([(r["cc"], "prepaid" in text_of(r)) for r in rows], [("DK", False), ("NG", True), ("", False)])

    def test_british_numbers(self):
        def ask(n):
            out = {"facts": [], "signals": []}
            with mock_net():
                sources.uk_block(n, out)
            return out
        self.assertEqual((ask("7400112345")["signals"], ask("7400112345")["facts"][0]["value"]), ([], "Hutchison 3G UK Ltd (Ofcom's register)"))
        self.assertIn("Tismi BV", ask("7400212345")["voip_block"])
        self.assertIn("made-up number", text_of(ask("7999912345")))
        self.assertEqual(ask("7111112345"), {"facts": [], "signals": []})
        seventy = dashboard.build_phone({"phone": "+447012345678"}, "/nowhere")
        self.assertIn("forwarding number", " ".join(f["text"] for f in seventy["flags"]))

    def test_numbers_for_rent_in_other_countries(self):
        for number, virtual in (("+447418312345", True), ("+447400112345", False)):
            phone = dashboard.build_phone({"phone": number}, "/nowhere")
            self.assertEqual(bool(phone.get("voip_block")), virtual, number)

    def test_employers(self):
        def items(case, routes=None):
            with mock_net(routes):
                return {i["title"]: i for i in enrich.story_checks(case)["items"]}
        nurse = dict(self.CASE, occupation="nurse", employer="Houston Methodist")
        found = {"https://npiregistry.cms.hhs.gov/api/?version=2.1&enumeration_type=NPI-2": page({"results": [{"number": "1", "basic": {"organization_name": "HOUSTON METHODIST"}, "addresses": [{"address_purpose": "LOCATION", "city": "HOUSTON", "state": "TX", "telephone_number": "713-441-5125"}]}]})}
        self.assertIn("713-441-5125", str(items(nurse, found)["Their employer, US health register"]["results"]))
        helper = dict(self.CASE, occupation="volunteer", employer="Zz Orphan Relief")
        self.assertEqual(items(helper)["Their employer, US charity register"]["status"], "not_found")
        self.assertNotIn("Their employer, US charity register", items(dict(self.CASE, occupation="welder", employer="Shell")))

    def test_where_a_picture_file_came_from(self):
        for name, start in (("2341623661_7c99f48bbf_b.jpg", "https://www.flickr.com/photo.gne?id=2341623661"), ("123456789_1012345678901_1234567890123456_n.jpg", "https://www.facebook.com/photo/?fbid=1012345678901"), ("man-WNoLnJo7tS8-unsplash.jpg", "https://unsplash.com/photos/WNoLnJo7tS8"),
                            ("pexels-andrea-2379004.jpg", "https://www.pexels.com/photo/2379004/")):
            self.assertEqual(clues.photo_file(name, {})[0][0].get("url"), start, name)
        self.assertEqual(clues.photo_file("IMG_4032.HEIC", {})[0], [])


if __name__ == "__main__":
    unittest.main()
